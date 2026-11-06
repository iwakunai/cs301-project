import json
import pytest
from fastapi import HTTPException
from app import ai, db, features, jobs, records
from test_features import api, queued_proposal, create_source


def queue_retry(api, proposal):
    return api.post(f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}/summary-jobs",
                    json={'expectedVersion': proposal['version'], 'expectedClientVersion': 1})


def test_summary_retry_preserves_tasks_resolutions_and_original_source(api):
    _, _, proposal = queued_proposal(api, reviewable=False)
    with db.tx() as c:
        proposal.update(proposedFollowUpTasks=[{'title':'Reviewed action','description':'Staff edited this task',
            'dueDate':'2026-12-15','priority':'MEDIUM'}], dismissedUndatedTaskQuotes=['kept dismissal'],
            reviewIssueResolutions=[{'issueId':'retained','disposition':'RESOLVED','note':'Checked manually'}])
        proposal = records.save(c, 'proposal', proposal, 'client-1', expected=proposal['version'])
        source_before = records.load(c, 'source', proposal['sourceId'])
    accepted = queue_retry(api, proposal)
    assert accepted.status_code == 202, accepted.text
    base = f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}"
    pending = api.get(base).json()
    assert pending['summaryJobId'] == accepted.json()['jobId']
    assert queue_retry(api, pending).status_code == 409
    assert api.patch(base, json={'expectedVersion': pending['version'], 'proposedSummary':'Competing edit'}).status_code == 409
    assert api.post(base+'/review',json={'expectedVersion':pending['version'],'expectedClientVersion':1,'decision':'REJECT'}).status_code == 409
    with db.tx() as c:
        job = jobs.get(c, accepted.json()['jobId'])
        result = features.execute_job(c, job, ai_result={'proposedSummary':'A renewal discussion was requested.',
            'summaryStatus':'READY','summaryRetryable':False,'aiDiagnostics':{'summaryReason':None}})
        assert result['proposalId'] == proposal['id']
        c.execute("UPDATE jobs SET status='COMPLETED',result=? WHERE id=?",(json.dumps(result),job['id']))
        updated = records.load(c,'proposal',proposal['id'])
        for key in ('proposedFollowUpTasks','dismissedUndatedTaskQuotes','reviewIssueResolutions'):
            assert updated[key] == proposal[key]
        assert records.load(c,'source',proposal['sourceId']) == source_before
        assert not records.list_records(c,'approved','client-1') and not records.list_records(c,'task','client-1')
    public = api.get(base).json()
    assert public['proposedSummary'] == 'A renewal discussion was requested.'
    assert 'aiDiagnostics' not in public
    assert queue_retry(api, public).status_code == 409  # Never overwrite a saved summary.


@pytest.mark.parametrize('change', ['source','client','proposal','owner'])
def test_summary_result_is_fenced_against_intervening_changes(api, change):
    _, _, proposal = queued_proposal(api, reviewable=False)
    response = queue_retry(api,proposal); assert response.status_code == 202
    with db.tx() as c:
        job = jobs.get(c,response.json()['jobId'])
        kind = {'source':'source','client':'client','proposal':'proposal','owner':'client'}[change]
        id = proposal['sourceId'] if kind=='source' else proposal['id'] if kind=='proposal' else 'client-1'
        record=records.load(c,kind,id)
        if change=='owner':record['assignedAgentId']='agent-2'
        records.save(c,kind,record,'client-1',expected=record['version'])
    with pytest.raises(HTTPException) as error:
        with db.tx() as c:features.execute_job(c,job,ai_result={'proposedSummary':'Must not be applied.'})
    assert error.value.status_code == 409


def test_summary_endpoint_rejects_cross_client_and_existing_summary(api):
    _, _, proposal=queued_proposal(api)
    assert queue_retry(api,proposal).status_code==409
    path=f"/api/v1/clients/client-2/ai-proposals/{proposal['id']}/summary-jobs"
    assert api.post(path,json={'expectedVersion':proposal['version'],'expectedClientVersion':1}).status_code in {403,404}


def test_input_limit_is_rejected_before_saving_an_ai_job(api):
    source=create_source(api,content='x'*12001 + ' one two three four five six seven')
    with db.tx() as c:before=c.execute("SELECT count(*) AS n FROM jobs WHERE kind='AI'").fetchone()['n']
    response=api.post(f"/api/v1/clients/client-1/interaction-sources/{source['id']}/ai-jobs",json={'expectedVersion':source['version'],'expectedClientVersion':1})
    assert response.status_code==422
    with db.tx() as c:
        assert before==c.execute("SELECT count(*) AS n FROM jobs WHERE kind='AI'").fetchone()['n']
        assert records.load(c,'source',source['id'])['aiStatus']=='NONE'


def test_summary_retry_requires_a_fresh_profile_before_queueing(api):
    _,_,proposal=queued_proposal(api,reviewable=False)
    with db.tx() as c:
        client=records.load(c,'client','client-1')
        records.save(c,'client',client,'client-1',expected=client['version'])
    response=api.post(f"/api/v1/clients/client-1/ai-proposals/{proposal['id']}/summary-jobs",json={'expectedVersion':proposal['version'],'expectedClientVersion':2})
    assert response.status_code==409
    assert response.json()['detail']['code']=='STALE_CLIENT'
