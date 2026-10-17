"""HTTP review transitions; isolated provider fixture is not model-quality proof."""
import json
import pytest
from app import ai, db, records
from test_features import api, queued_proposal


def test_legacy_clarify_records_review_state_without_followup_dispatch_or_approval(api):
    _, _, proposal = queued_proposal(api)
    with db.tx() as conn:
        before = [(row['id'], row['kind']) for row in conn.execute("SELECT id,kind FROM jobs WHERE kind!='AUDIT' ORDER BY id").fetchall()]
    base = f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}"
    response = api.post(base + '/review', json={
        'expectedVersion': proposal['version'], 'expectedClientVersion': 1,
        'decision': 'CLARIFY', 'feedback': 'Confirm the actual action owner before approval.'})
    assert response.status_code == 200, response.text
    with db.tx() as conn:
        after = [(row['id'], row['kind']) for row in conn.execute("SELECT id,kind FROM jobs WHERE kind!='AUDIT' ORDER BY id").fetchall()]
        assert before == after  # Audit dispatch remains independent; no contact/model/handoff work is queued.
        assert not records.list_records(conn, 'task', 'client-1')
        assert not records.list_records(conn, 'approved', 'client-1')
        saved = records.load(conn, 'proposal', proposal['id'])
        source = records.load(conn, 'source', proposal['sourceId'])
        assert saved['status'] == 'CLARIFICATION_REQUESTED'
        assert source['aiStatus'] == 'PROPOSAL_READY'
        assert saved['sourceVersion'] == source['version']
        assert saved['staffFeedback'] == 'Confirm the actual action owner before approval.'
    edited = api.patch(base, json={'expectedVersion': saved['version'], 'proposedSummary': 'Staff reviewed the source and clarified the action.'})
    assert edited.status_code == 200, edited.text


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
    assert clarified['sourceVersion'] == original_source_version + 1
    with db.tx() as conn:
        source = records.load(conn, 'source', proposal['sourceId'])
        assert records.load(conn, 'proposal', proposal['id'])['generatedSourceVersion'] == original_source_version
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
        proposal.pop('reviewIssues', None)  # Historical drafts keep the legacy guard.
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


def test_unavailable_summary_allows_task_drafts_but_needs_manual_text_before_approval(api):
    _, _, proposal = queued_proposal(api, reviewable=False)
    base = f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}"
    assert proposal['summaryStatus'] == 'UNAVAILABLE' and proposal['proposedSummary'] == ''
    draft = api.patch(base, json={'expectedVersion': proposal['version'], 'proposedFollowUpTasks': [{
        'title': 'Confirm renewal needs', 'description': 'Staff-authored follow-up', 'dueDate': '2026-12-16', 'priority': 'LOW'}]})
    assert draft.status_code == 200, draft.text
    assert draft.json()['summaryStatus'] == 'UNAVAILABLE'
    decision = {'decision': 'APPROVE', 'expectedVersion': draft.json()['version'], 'expectedClientVersion': 1}
    response = api.post(base + '/review', json=decision)
    assert response.status_code == 422 and response.json()['detail']['code'] == 'SUMMARY_REQUIRED'
    assert api.patch(base, json={'expectedVersion': draft.json()['version'], 'proposedSummary': '   '}).status_code == 422
    manual = api.patch(base, json={'expectedVersion': draft.json()['version'],
                                  'proposedSummary': '  A renewal discussion was requested.  '}).json()
    assert manual['summaryStatus'] == 'MANUAL' and manual['summaryStatements'] == []
    assert manual['proposedSummary'] == 'A renewal discussion was requested.'
    response = api.post(base + '/review', json={**decision, 'expectedVersion': manual['version']})
    assert response.status_code == 200, response.text


@pytest.mark.parametrize('legacy', [False, True])
def test_empty_legacy_or_new_summary_cannot_create_an_approved_record(api, legacy):
    _, _, proposal = queued_proposal(api)
    with db.tx() as conn:
        proposal['proposedSummary'] = '  \n '
        if legacy:
            proposal.pop('reviewIssues', None)
            proposal.pop('summaryStatus', None)
        records.save(conn, 'proposal', proposal, 'client-1', expected=proposal['version'])
    response = api.post(f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}/review", json={
        'decision': 'APPROVE', 'expectedVersion': proposal['version'], 'expectedClientVersion': 1})
    assert response.status_code == 422 and response.json()['detail']['code'] == 'SUMMARY_REQUIRED'
    with db.tx() as conn:
        assert not records.list_records(conn, 'approved', 'client-1')


def test_manual_summary_whitespace_is_rejected_without_changing_source(api):
    source, _, _ = queued_proposal(api)
    source = api.get(f"/api/v1/clients/client-1/interaction-sources/{source['id']}").json()
    response = api.post(f"/api/v1/clients/client-1/interaction-sources/{source['id']}/manual-decision", json={
        'decision': 'APPROVE', 'manualSummary': ' \n ', 'tasks': [],
        'expectedVersion': source['version'], 'expectedClientVersion': 1})
    assert response.status_code == 422
    assert api.get(f"/api/v1/clients/client-1/interaction-sources/{source['id']}").json()['version'] == source['version']


def install_issues(proposal, *, coverage=False):
    quote = 'Please send the updated statement tomorrow.'
    result = ai.assemble(ai.Extraction(facts=[ai.Fact(category='REQUEST', quote=quote)]), quote, 'test')
    proposal.update({key: result[key] for key in ['reviewIssues', 'reviewIssueResolutions', 'proposedUndatedTasks', 'ambiguities']})
    if coverage:
        proposal['reviewIssues'].append(ai.review_issue('SOURCE_COVERAGE', 'Check the source for omitted facts.'))
    with db.tx() as conn:
        records.save(conn, 'proposal', proposal, 'client-1', expected=proposal['version'])
    return quote


@pytest.mark.parametrize('dismissed', [False, True])
def test_unselected_optional_task_uncertainty_does_not_force_filler_notes(api, dismissed):
    _, _, proposal = queued_proposal(api)
    quote = install_issues(proposal)
    base = f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}"
    if dismissed:
        proposal = api.patch(base, json={'expectedVersion': proposal['version'], 'dismissedUndatedTaskQuotes': [quote]}).json()
    response = api.post(base + '/review', json={'decision': 'APPROVE', 'expectedVersion': proposal['version'], 'expectedClientVersion': 1})
    assert response.status_code == 200, response.text
    with db.tx() as conn:
        assert not records.list_records(conn, 'task', 'client-1')


def test_selected_uncertainty_needs_specific_resolutions_and_records_them_with_decision(api):
    _, _, proposal = queued_proposal(api)
    quote = install_issues(proposal)
    base = f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}"
    proposal = api.patch(base, json={'expectedVersion': proposal['version'], 'proposedFollowUpTasks': [{
        'title': 'Check receipt of statement', 'description': 'Source excerpt: ' + quote,
        'dueDate': '2026-12-16', 'priority': 'MEDIUM'}]}).json()
    decision = {'decision': 'APPROVE', 'expectedVersion': proposal['version'], 'expectedClientVersion': 1,
                'feedback': 'A generic long note cannot substitute for individual checks.'}
    response = api.post(base + '/review', json=decision)
    assert response.status_code == 422 and response.json()['detail']['code'] == 'REVIEW_RESOLUTION_REQUIRED'
    resolutions = [{'issueId': issue['id'], 'disposition': 'RESOLVED',
                    'note': 'Confirmed the staff action and intended calendar date with the source.'}
                   for issue in proposal['reviewIssues'] if issue['kind'] == 'TASK_UNCERTAINTY']
    saved = api.patch(base, json={'expectedVersion': proposal['version'], 'reviewIssueResolutions': resolutions})
    assert saved.status_code == 200, saved.text
    response = api.post(base + '/review', json={**decision, 'expectedVersion': saved.json()['version'], 'feedback': ''})
    assert response.status_code == 200, response.text
    with db.tx() as conn:
        recorded = records.list_records(conn, 'decision', 'client-1')[0]
        assert recorded['reviewIssueResolutions'] == resolutions
        assert recorded['proposalVersion'] == saved.json()['version']
        assert len(records.list_records(conn, 'task', 'client-1')) == 1


def test_coverage_issue_cannot_be_bypassed_by_dismissing_tasks_or_unknown_resolution(api):
    _, _, proposal = queued_proposal(api)
    quote = install_issues(proposal, coverage=True)
    base = f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}"
    proposal = api.patch(base, json={'expectedVersion': proposal['version'], 'dismissedUndatedTaskQuotes': [quote]}).json()
    decision = {'decision': 'APPROVE', 'expectedVersion': proposal['version'], 'expectedClientVersion': 1}
    assert api.post(base + '/review', json=decision).status_code == 422
    resolution = {'issueId': 'unknown', 'disposition': 'EXCLUDED', 'note': 'Checked the complete original source.'}
    assert api.patch(base, json={'expectedVersion': proposal['version'], 'reviewIssueResolutions': [resolution]}).status_code == 422
    issue = next(issue for issue in proposal['reviewIssues'] if issue['kind'] == 'SOURCE_COVERAGE')
    resolution['issueId'] = issue['id']
    assert api.patch(base, json={'expectedVersion': proposal['version'], 'reviewIssueResolutions': [resolution, resolution]}).status_code == 422
    assert api.patch(base, json={'expectedVersion': proposal['version'], 'reviewIssueResolutions': [{**resolution, 'note': '    '}]}).status_code == 422
    saved = api.patch(base, json={'expectedVersion': proposal['version'], 'reviewIssueResolutions': [resolution]})
    assert saved.status_code == 200, saved.text
    assert api.post(base + '/review', json={**decision, 'expectedVersion': saved.json()['version']}).status_code == 200


def test_staff_responses_project_diagnostics_and_identifiers_without_mutating_internal_evidence(api):
    source, job_id, proposal = queued_proposal(api)
    with db.tx() as conn:
        stored = records.load(conn, 'source', source['id'])
        stored.update(provider='INTERNAL_PROVIDER', model='INTERNAL_MODEL', sourceSha256='a' * 64,
                      aiError='http://internal-provider:123/private/path',
                      transcriptionError='internal exception body',
                      sourceMetadata={**stored['sourceMetadata'], 'sender': 'private-sender', 'externalMessageId': 'private-message'})
        records.save(conn, 'source', stored, 'client-1', expected=stored['version'])
        conn.execute("UPDATE jobs SET result=?,error=? WHERE id=?", (json.dumps({
            'proposalId': proposal['id'], 'provider': 'INTERNAL_PROVIDER', 'inputSha256': 'a' * 64}),
            'internal exception body', job_id))
    base = '/api/v1/clients/client-1'
    listed = api.get(base + '/interaction-sources').json()[0]
    detail = api.get(base + '/interaction-sources/' + source['id']).json()
    for public in [source, listed, detail]:
        assert not {'provider', 'model', 'sourceSha256', 'ownerAtCapture', 'intakeAdapter'} & public.keys()
        assert not {'sender', 'recipient', 'externalMessageId'} & public['sourceMetadata'].keys()
    assert 'internal-provider' not in json.dumps(detail)
    job = api.get(base + '/interaction-jobs/' + job_id).json()
    assert job['proposalId'] == proposal['id'] and 'internal' not in json.dumps(job).lower()
    public_proposal = api.get(base + '/ai-proposals/' + proposal['id']).json()
    assert not {'provider', 'model', 'inputSha256', 'maskingNotice', 'unsupportedQuoteCount'} & public_proposal.keys()
    with db.tx() as conn:
        assert records.load(conn, 'source', source['id'])['sourceSha256'] == 'a' * 64
        assert records.load(conn, 'proposal', proposal['id'])['provider'] == 'DETERMINISTIC_LOCAL_FIXTURE'


def test_approved_timeline_exposes_staff_name_without_backend_actor_or_source_identifiers(api):
    _, _, proposal = queued_proposal(api)
    response = api.post(f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}/review", json={
        'decision': 'APPROVE', 'expectedVersion': proposal['version'], 'expectedClientVersion': 1})
    assert response.status_code == 200, response.text
    public = api.get('/api/v1/clients/client-1/approved-interactions').json()[0]
    assert public['approvedByStaffName'] == 'Agent One'
    assert not {'approvedByStaffId', 'sourceId'} & public.keys()
    with db.tx() as conn:
        assert records.load(conn, 'approved', public['id'])['approvedByStaffId'] == 'agent-1'
