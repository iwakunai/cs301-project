"""HTTP review transitions; isolated provider fixture is not model-quality proof."""
from app import db, records
from test_features import api, queued_proposal


def test_dismissed_action_suggestion_is_retained_but_creates_no_task(api):
    _, _, proposal = queued_proposal(api)
    quote = proposal['sourceEvidenceQuotes'][0]
    with db.tx() as conn:
        proposal['proposedUndatedTasks'] = [{'sourceQuote':quote,'title':'Unneeded suggested action',
            'description':quote,'clarificationRequired':['Confirm the action and date']}]
        records.save(conn,'proposal',proposal,'client-1',expected=proposal['version'])
    base=f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}"
    updated=api.patch(base,json={'expectedVersion':proposal['version'],'dismissedUndatedTaskQuotes':[quote]})
    assert updated.status_code==200,updated.text
    assert updated.json()['dismissedUndatedTaskQuotes']==[quote]
    assert updated.json()['proposedUndatedTasks'][0]['sourceQuote']==quote
    invalid=api.patch(base,json={'expectedVersion':updated.json()['version'],'dismissedUndatedTaskQuotes':['Invented unrelated quote']})
    assert invalid.status_code==422
    assert api.patch(base,json={'expectedVersion':proposal['version'],'dismissedUndatedTaskQuotes':[]}).status_code==409
    with db.tx() as conn:
        assert not records.list_records(conn,'task','client-1')
    approved=api.post(base+'/review',json={'expectedVersion':updated.json()['version'],
        'expectedClientVersion':1,'decision':'APPROVE','feedback':'Excluded the unwanted action after reviewing source.'})
    assert approved.status_code==200,approved.text
    with db.tx() as conn:
        assert not records.list_records(conn,'task','client-1')


def test_clarification_can_be_edited_and_approved_with_preserved_lineage(api):
    _, _, proposal = queued_proposal(api)
    base = f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}"
    original_source_version = proposal['sourceVersion']
    response = api.post(base + '/review', json={"decision":"CLARIFY", "feedback":"Confirm the promised action with the client.",
        "expectedVersion":proposal['version'], "expectedClientVersion":1})
    assert response.status_code == 200, response.text
    clarified = api.get(base).json()
    assert clarified['status'] == 'CLARIFICATION_REQUESTED'
    assert clarified['generatedSourceVersion'] == original_source_version
    assert clarified['sourceVersion'] == original_source_version + 1
    with db.tx() as conn:
        source = records.load(conn, 'source', proposal['sourceId'])
        assert source['version'] == clarified['sourceVersion']
        decision = records.list_records(conn, 'decision', 'client-1')[0]
        assert decision['sourceVersion'] == original_source_version
        assert decision['sourceResultVersion'] == source['version']
        assert not records.list_records(conn, 'approved', 'client-1')
    response = api.patch(base, json={"expectedVersion":clarified['version'],
        "proposedSummary":"Agent confirmed the requested renewal discussion."})
    assert response.status_code == 200, response.text
    edited = response.json()
    response = api.post(base + '/review', json={"decision":"APPROVE", "feedback":"Action confirmed against the source.",
        "expectedVersion":edited['version'], "expectedClientVersion":1})
    assert response.status_code == 200, response.text
    with db.tx() as conn:
        approved = records.list_records(conn, 'approved', 'client-1')
        assert len(approved) == 1 and approved[0]['summary'] == edited['proposedSummary']


def test_clarification_does_not_allow_unrelated_source_content_change(api):
    _, _, proposal = queued_proposal(api)
    base = f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}"
    assert api.post(base + '/review', json={"decision":"CLARIFY", "feedback":"Please confirm the action.",
        "expectedVersion":proposal['version'], "expectedClientVersion":1}).status_code == 200
    clarified = api.get(base).json()
    with db.tx() as conn:
        source = records.load(conn, 'source', proposal['sourceId'])
        source['rawContent'] = 'Changed source text after clarification.'
        records.save(conn, 'source', source, expected=source['version'])
    response = api.patch(base, json={"expectedVersion":clarified['version'], "proposedSummary":"Untrusted replacement."})
    assert response.status_code == 409
    assert response.json()['detail']['code'] == 'STALE_SOURCE'


def test_ambiguous_approval_requires_resolution_and_task_patch_is_not_approval(api):
    _, _, proposal = queued_proposal(api)
    with db.tx() as conn:
        proposal['ambiguities'] = ['Confirm who promised the action and its date.']
        records.save(conn, 'proposal', proposal, 'client-1', expected=proposal['version'])
    base = f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}"
    response = api.patch(base, json={"expectedVersion":proposal['version'], "proposedFollowUpTasks":[{
        "title":"Check receipt of the statement", "description":"Agent confirmed this follow-up from the source.",
        "dueDate":"2026-10-16", "priority":"MEDIUM"}]})
    assert response.status_code == 200, response.text
    edited = response.json()
    with db.tx() as conn:
        assert not records.list_records(conn, 'task', 'client-1')
        assert not records.list_records(conn, 'approved', 'client-1')
    decision = {"decision":"APPROVE", "feedback":"     ", "expectedVersion":edited['version'], "expectedClientVersion":1}
    response = api.post(base + '/review', json=decision)
    assert response.status_code == 422
    assert response.json()['detail']['code'] == 'CLARIFICATION_REVIEW_REQUIRED'
    response = api.post(base + '/review', json={**decision, "feedback":"Confirmed Agent follow-up and the date against the source."})
    assert response.status_code == 200, response.text
    with db.tx() as conn:
        tasks = records.list_records(conn, 'task', 'client-1')
        assert len(tasks) == 1 and tasks[0]['title'] == 'Check receipt of the statement'
        assert tasks[0]['linkedInteractionId'] == response.json()['approvedInteractionId']


def test_whitespace_is_not_clarification_feedback(api):
    _, _, proposal = queued_proposal(api)
    response = api.post(f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}/review", json={
        "decision":"CLARIFY", "feedback":"     ", "expectedVersion":proposal['version'], "expectedClientVersion":1})
    assert response.status_code == 422
    assert response.json()['detail']['code'] == 'FEEDBACK_REQUIRED'
