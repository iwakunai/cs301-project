"""ai slice offline: Core request checks, the ai-worker consumer and its Bedrock failure handling.

Real Data API adapter over tests/cloud_harness (SQLite), the real Core HTTP routes and the real
BedrockProposals adapter over a fake Converse client. These are contract checks, not Bedrock, IAM,
SQS or Aurora acceptance, and say nothing about draft quality (docs/aws-ai/README.md, Phase 2).
"""
import json
import time

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError, ReadTimeoutError

from app import ai
from test_cloud_runtime import cloud, create_client  # noqa: F401  (fixture)

ACCOUNT = "123456789012"
MODEL = "arn:aws:bedrock:ap-southeast-1::foundation-model/example.model-v1:0"
QUOTE = "Agent: I'll send the renewal form by December 21, 2026."


def queue(name):
    return f"https://sqs.ap-southeast-1.amazonaws.com/{ACCOUNT}/g4t1-crm-prod-{name}"


def arn(name):
    return f"arn:aws:sqs:ap-southeast-1:{ACCOUNT}:g4t1-crm-prod-{name}"


def grouped(**changes):
    return {**{name: [] for name in ai.GroupedExtraction.model_fields}, **changes}


def converse(text, reason="end_turn", content=None):
    return {"output": {"message": {"role": "assistant", "content": content or [{"text": text}]}},
            "stopReason": reason, "usage": {"inputTokens": 10, "outputTokens": 10, "totalTokens": 20}}


GOOD = converse(json.dumps(grouped(agentCommitments=["I'll send the renewal form by December 21, 2026."],
    summaryStatements=[{"text": "A renewal form was promised by December 21, 2026.",
                        "evidenceQuotes": ["I'll send the renewal form by December 21, 2026."]}])))


def client_error(code):
    return ClientError({"Error": {"Code": code, "Message": "provider detail that must not be stored"}}, "Converse")


class FakeBedrock:
    """Converse client returning or raising each queued outcome in turn."""
    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), 0

    def converse(self, **params):
        self.calls += 1
        if not self.outcomes:
            raise AssertionError("Unexpected Bedrock call")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def env(cloud, monkeypatch):
    from app.aws import providers
    monkeypatch.setenv("AWS_QUEUE_URL_AI_Q", queue("ai-q"))
    monkeypatch.setenv("BEDROCK_MODEL_ARN", MODEL)
    monkeypatch.setattr(providers, "APPROVED_BEDROCK_MODELS", frozenset({MODEL}))
    cloud.bedrock = FakeBedrock()
    monkeypatch.setattr(providers, "make_client", lambda service, **kwargs: cloud.bedrock)
    return cloud


def answers(cloud, *outcomes):
    cloud.bedrock.outcomes.extend(outcomes)
    return cloud.bedrock


def make_source(cloud, client, text=QUOTE, who="agentA"):
    response = cloud.http.post(f"/api/v1/clients/{client['id']}/interaction-sources", headers=cloud.headers(who),
                               json={"channel": "INTERNAL_NOTE", "title": "Call notes", "rawContent": text})
    assert response.status_code == 201, response.text
    return response.json()


def request_ai(cloud, client, source, who="agentA"):
    return cloud.http.post(f"/api/v1/clients/{client['id']}/interaction-sources/{source['id']}/ai-jobs",
                           headers=cloud.headers(who),
                           json={"expectedVersion": source["version"], "expectedClientVersion": client["version"]})


def queued(cloud, text=QUOTE):
    client = create_client(cloud)
    source = make_source(cloud, client, text)
    response = request_ai(cloud, client, source)
    assert response.status_code == 202, response.text
    return client, source, response.json()["jobId"]


def job(cloud, job_id):
    return cloud.sql("SELECT status,attempts,error,lease_until FROM jobs WHERE id=?", (job_id,))[0]


def record(cloud, kind, id):
    rows = cloud.sql("SELECT data FROM records WHERE kind=? AND id=?", (kind, id))
    return json.loads(rows[0]["data"]) if rows else None


def proposals(cloud, client_id):
    return cloud.sql("SELECT id FROM records WHERE kind='proposal' AND client_id=?", (client_id,))


def audit_actions(cloud):
    return [json.loads(r["data"])["action"] for r in cloud.sql("SELECT data FROM audit_events")]


def sqs(job_id, *, kind="AI", queue_name="ai-q", message_id="m1"):
    return {"messageId": message_id, "eventSource": "aws:sqs", "eventSourceARN": arn(queue_name),
            "body": json.dumps({"schemaVersion": 1, "kind": kind, "jobId": job_id})}


def process(job_id, now=None):
    from app.lambda_handlers import ai_worker
    return ai_worker.process_one(job_id, now=now)


# ---------- publisher and Core ----------

def test_publisher_routes_ai_to_its_queue(env, monkeypatch):
    from app.lambda_handlers import publisher
    monkeypatch.setenv("ENABLED_JOB_KINDS", "AUDIT,AI")
    monkeypatch.setenv("AWS_QUEUE_URL_AUDIT_Q", queue("audit-q"))
    assert publisher.QUEUE_ENV["AI"] == "AWS_QUEUE_URL_AI_Q"
    sent = []

    class Sender:
        def send(self, kind, job_id):
            sent.append((kind, job_id))
    _, _, job_id = queued(env)
    publisher.publish(sender=Sender())
    assert ("AI", job_id) in sent


def test_cloud_request_is_queued_with_a_neutral_reply(env):
    client = create_client(env)
    source = make_source(env, client)
    response = request_ai(env, client, source)
    assert response.status_code == 202
    assert response.json()["message"].startswith("AI draft queued") and "Local" not in response.json()["message"]
    assert record(env, "source", source["id"])["aiStatus"] == "AI_REQUESTED"


def test_multi_chunk_source_is_refused_at_request_time_on_cloud(env):
    client = create_client(env)
    sentence = "The client asked about the fixed deposit renewal options for next quarter in some detail."
    source = make_source(env, client, " ".join([sentence] * 45))
    assert len(ai.preflight(ai.minimize(source["rawContent"], client))) > 1
    response = request_ai(env, client, source)
    assert response.status_code == 422
    assert "AI_INPUT_LIMIT" in response.text and ai.CLOUD_INPUT_LIMIT in response.text
    assert record(env, "source", source["id"])["aiStatus"] == "NONE"
    assert not env.sql("SELECT id FROM jobs WHERE kind='AI'")


def test_summary_retry_is_refused_on_cloud(env):
    client = create_client(env)
    response = env.http.post(f"/api/v1/clients/{client['id']}/ai-proposals/PROP-x/summary-jobs",
                             headers=env.headers("agentA"), json={"expectedVersion": 1, "expectedClientVersion": 1})
    assert response.status_code == 422 and "AI_SUMMARY_RETRY_UNAVAILABLE" in response.text


def test_execute_job_never_saves_the_fixture_on_cloud(env):
    from fastapi import HTTPException
    from app import db, features, jobs
    _, _, job_id = queued(env)
    with pytest.raises(HTTPException) as error:
        with db.tx() as c:
            features.execute_job(c, jobs.get(c, job_id))
    assert error.value.detail["code"] == "AI_RESULT_REQUIRED"


# ---------- worker: success, duplicates, envelopes ----------

def test_worker_drafts_once_from_bedrock_and_leaves_approval_to_the_agent(env, caplog):
    caplog.set_level("INFO")
    client, source, job_id = queued(env)
    bedrock = answers(env, GOOD)
    assert process(job_id) == "completed"
    assert bedrock.calls == 1
    saved = job(env, job_id)
    assert saved["status"] == "COMPLETED" and saved["error"] is None and saved["attempts"] == 1
    current = record(env, "source", source["id"])
    assert current["aiStatus"] == "PROPOSAL_READY"
    proposal = record(env, "proposal", current["aiProposalId"])
    assert proposal["status"] == "DRAFT" and proposal["provider"] == "BEDROCK_CONVERSE"
    assert proposal["model"] == MODEL and "Bedrock" in proposal["maskingNotice"]
    assert proposal["proposedFollowUpTasks"] == [] and proposal["proposedClientFields"] == {}
    assert "AI_COMPLETED" in audit_actions(env)
    outcome = [r.getMessage() for r in caplog.records if "AI draft outcome" in r.getMessage()]
    assert len(outcome) == 1 and "task_candidates=1" in outcome[0]
    assert QUOTE not in outcome[0] and "renewal form" not in outcome[0]
    # Agent A reads the draft; Agent B is refused.
    assert env.http.get(f"/api/v1/clients/{client['id']}/ai-proposals/{proposal['id']}", headers=env.headers("agentA")).status_code == 200
    assert env.http.get(f"/api/v1/clients/{client['id']}/ai-proposals/{proposal['id']}", headers=env.headers("agentB")).status_code in {403, 404}


def test_worker_persists_model_task_fields_with_existing_owner_and_approval_guards(env):
    note = "Please review the address proof with the client."
    client, source, job_id = queued(env, note)
    answers(env, converse(json.dumps(grouped(requests=["sentence-0"], taskSuggestions=[{
        "sourceSentenceId": "sentence-0", "sourceQuote": note, "title": "Review address proof",
        "description": "Review the supplied address proof with the client.", "dueDate": None}]))),
        converse(json.dumps({"summaryStatements": []})))
    assert process(job_id) == "completed"
    current = record(env, "source", source["id"])
    url = f"/api/v1/clients/{client['id']}/ai-proposals/{current['aiProposalId']}"
    response = env.http.get(url, headers=env.headers("agentA"))
    assert response.status_code == 200
    proposal = response.json()
    suggestion, = proposal["proposedUndatedTasks"]
    assert suggestion["title"] == "Review address proof"
    assert suggestion["description"] == "Review the supplied address proof with the client."
    assert suggestion["sourceQuote"] == note and suggestion["suggestedDueDate"] is None
    assert suggestion["draftMethod"] == "MODEL" and proposal["taskDraftStatus"] == "READY"
    assert proposal["status"] == "DRAFT" and proposal["proposedFollowUpTasks"] == []
    assert "aiDiagnostics" not in proposal
    assert env.http.get(url, headers=env.headers("agentB")).status_code in {403, 404}
    assert env.sql("SELECT count(*) AS n FROM records WHERE kind='task'")[0]["n"] == 0


def test_rejected_task_diagnostics_log_fixed_reasons_without_model_content(env, caplog):
    caplog.set_level("INFO")
    _, _, job_id = queued(env)
    response = json.loads(GOOD["output"]["message"]["content"][0]["text"])
    private_wording = "private-model-wording-" * 20
    response["taskSuggestions"] = [{"sourceSentenceId": "sentence-0", "sourceQuote": QUOTE,
        "title": private_wording, "description": "Send the renewal form.", "dueDate": "2026-12-21"}]
    answers(env, converse(json.dumps(response)))
    assert process(job_id) == "completed"
    outcome, = [record.getMessage() for record in caplog.records if "AI draft outcome" in record.getMessage()]
    assert "rejected_task_drafts=1" in outcome and "TASK_FIELDS" in outcome
    assert private_wording not in outcome and "private-model-wording" not in outcome and QUOTE not in outcome


def test_duplicate_and_replayed_deliveries_create_no_second_draft(env):
    from app.lambda_handlers import ai_worker
    client, _, job_id = queued(env)
    answers(env, GOOD)
    first = ai_worker.handler({"Records": [sqs(job_id)]}, None)
    replay = ai_worker.handler({"Records": [sqs(job_id, message_id="m2")]}, None)
    assert first == replay == {"batchItemFailures": []}
    assert env.bedrock.calls == 1 and len(proposals(env, client["id"])) == 1
    assert job(env, job_id)["attempts"] == 1


def test_handler_accepts_only_its_queue_and_kind_and_reports_partial_failures(env):
    from app.lambda_handlers import ai_worker
    _, _, job_id = queued(env)
    answers(env, GOOD)
    batch = {"Records": [sqs(job_id, message_id="ok"), sqs(job_id, queue_name="audit-q", message_id="foreign"),
                         sqs(job_id, kind="AUDIT", message_id="kind"),
                         {"messageId": "bad", "eventSource": "aws:sqs", "eventSourceARN": arn("ai-q"), "body": "{}"}]}
    result = ai_worker.handler(batch, None)
    assert sorted(f["itemIdentifier"] for f in result["batchItemFailures"]) == ["bad", "foreign", "kind"]
    assert job(env, job_id)["status"] == "COMPLETED"
    with pytest.raises(ValueError):
        ai_worker.handler({"mode": "SWEEP"}, None)


# ---------- stale work ----------

def test_changed_owner_fails_at_once_without_bedrock_and_frees_the_source(env):
    from app import db, records
    client, source, job_id = queued(env)
    with db.tx() as c:
        current = records.load(c, "client", client["id"])
        current["assignedAgentId"] = "usr-agent-b"
        records.save(c, "client", current)
    assert process(job_id) == "failed"
    assert env.bedrock.calls == 0
    saved = job(env, job_id)
    assert saved["status"] == "FAILED" and saved["error"].startswith("STALE_JOB_OWNER: ")
    assert record(env, "source", source["id"])["aiStatus"] == "FAILED"
    assert record(env, "source", source["id"])["aiError"] == saved["error"]
    assert "AI_FAILED" in audit_actions(env)


def test_source_changed_after_queueing_fails_without_touching_the_newer_source(env):
    from app import db, records
    _, source, job_id = queued(env)
    with db.tx() as c:
        current = records.load(c, "source", source["id"])
        current["title"] = "Edited"
        records.save(c, "source", current)
    assert process(job_id) == "failed"
    assert env.bedrock.calls == 0
    assert job(env, job_id)["error"].startswith("VERSION_CONFLICT: ")
    # The guard keeps the newer source as it is: only the queued version may be marked FAILED.
    assert record(env, "source", source["id"])["aiStatus"] == "AI_REQUESTED"


def test_source_changed_during_the_bedrock_call_saves_no_draft(env, monkeypatch):
    from app import db, records
    from app.lambda_handlers import ai_worker
    client, source, job_id = queued(env)

    class Moving:
        def propose(self, src, profile):
            with db.tx() as c:
                current = records.load(c, "source", source["id"])
                current["title"] = "Edited during the call"
                records.save(c, "source", current)
            return {"provider": "BEDROCK_CONVERSE"}
    monkeypatch.setattr(ai_worker, "make_provider", Moving)
    assert process(job_id) == "failed"
    assert not proposals(env, client["id"]) and job(env, job_id)["error"].startswith("VERSION_CONFLICT: ")


def test_replaced_lease_saves_nothing_and_leaves_the_job_to_its_new_holder(env, monkeypatch):
    from app import db
    from app.lambda_handlers import _jobs, ai_worker
    client, _, job_id = queued(env)

    class Reclaimed:
        def propose(self, src, profile):
            with db.tx() as c:
                c.execute("UPDATE jobs SET attempts=attempts+1 WHERE id=?", (job_id,))
            return {"provider": "BEDROCK_CONVERSE"}
    monkeypatch.setattr(ai_worker, "make_provider", Reclaimed)
    with pytest.raises(_jobs.ClaimHeld):
        process(job_id)
    assert not proposals(env, client["id"]) and job(env, job_id)["status"] == "RUNNING"


# ---------- Bedrock answers and errors ----------

@pytest.mark.parametrize("answer,code", [
    (converse("{}", reason="max_tokens"), "AI_INCOMPLETE_OUTPUT"),
    (converse("not json"), "AI_INVALID_OUTPUT"),
    (converse("", content=[{"toolUse": {"toolUseId": "t1", "name": "unsafe", "input": {}}}]), "AI_INCOMPLETE_OUTPUT")])
def test_unusable_answer_costs_one_call_and_frees_the_source(env, answer, code):
    _, source, job_id = queued(env)
    bedrock = answers(env, answer)
    assert process(job_id) == "failed"
    assert bedrock.calls == 1
    saved = job(env, job_id)
    assert saved["status"] == "FAILED" and saved["attempts"] == 1 and saved["error"].startswith(code + ": ")
    current = record(env, "source", source["id"])
    assert current["aiStatus"] == "FAILED" and current["aiError"] == saved["error"]


def test_throttling_is_retried_once_then_fails(env):
    _, source, job_id = queued(env)
    bedrock = answers(env, client_error("ThrottlingException"), client_error("ThrottlingException"))
    with pytest.raises(ai.AIError):
        process(job_id)                                     # SQS redelivers after the visibility timeout
    assert job(env, job_id)["status"] == "PENDING" and record(env, "source", source["id"])["aiStatus"] == "AI_REQUESTED"
    assert process(job_id) == "failed"
    assert bedrock.calls == 2
    saved = job(env, job_id)
    assert saved["status"] == "FAILED" and saved["attempts"] == 2 and saved["error"].startswith("AI_TRANSPORT: ")
    assert "provider detail" not in saved["error"]
    assert record(env, "source", source["id"])["aiStatus"] == "FAILED"


def test_throttling_then_success_drafts_on_the_second_attempt(env):
    _, source, job_id = queued(env)
    answers(env, client_error("ServiceUnavailableException"), GOOD)
    with pytest.raises(ai.AIError):
        process(job_id)
    assert process(job_id) == "completed"
    assert record(env, "source", source["id"])["aiStatus"] == "PROPOSAL_READY"


@pytest.mark.parametrize("code", ["AccessDeniedException", "ValidationException", "ResourceNotFoundException",
                                  "ModelErrorException", "SomethingNew"])
def test_permanent_refusal_fails_on_the_first_attempt(env, code):
    _, source, job_id = queued(env)
    answers(env, client_error(code))
    assert process(job_id) == "failed"
    saved = job(env, job_id)
    assert saved["attempts"] == 1 and saved["error"].startswith("AI_PROVIDER_REJECTED: ")
    assert "provider detail" not in saved["error"]
    assert record(env, "source", source["id"])["aiStatus"] == "FAILED"


@pytest.mark.parametrize("error,code", [
    (ReadTimeoutError(endpoint_url="https://bedrock-runtime.ap-southeast-1.amazonaws.com"), "AI_TIMEOUT"),
    (client_error("ModelTimeoutException"), "AI_TIMEOUT"),
    (EndpointConnectionError(endpoint_url="https://bedrock-runtime.ap-southeast-1.amazonaws.com"), "AI_TRANSPORT")])
def test_timeouts_and_connection_failures_are_transient(env, error, code):
    _, _, job_id = queued(env)
    answers(env, error)
    with pytest.raises(ai.AIError) as raised:
        process(job_id)
    assert raised.value.code == code
    assert job(env, job_id)["status"] == "PENDING" and job(env, job_id)["error"].startswith(code + ": ")


def test_unexpected_error_keeps_the_default_three_attempts(env, monkeypatch):
    from app.lambda_handlers import ai_worker

    class Broken:
        def propose(self, src, profile):
            raise RuntimeError("source text must not be stored")
    monkeypatch.setattr(ai_worker, "make_provider", Broken)
    _, _, job_id = queued(env)
    for _ in range(2):
        with pytest.raises(RuntimeError):
            process(job_id)
    assert process(job_id) == "failed"
    saved = job(env, job_id)
    assert saved["attempts"] == 3 and saved["error"] == ai_worker.GENERIC


@pytest.mark.parametrize("approved,arn", [(frozenset(), MODEL), (frozenset({MODEL}), "arn:aws:bedrock:us-east-1::foundation-model/example.model-v1:0")])
def test_bad_model_configuration_fails_the_job_and_frees_the_source(env, monkeypatch, approved, arn):
    from app.aws import providers
    from app.lambda_handlers import ai_worker
    monkeypatch.setattr(providers, "APPROVED_BEDROCK_MODELS", approved)
    monkeypatch.setenv("BEDROCK_MODEL_ARN", arn)
    client, source, job_id = queued(env)
    assert process(job_id) == "failed"
    assert env.bedrock.calls == 0
    assert job(env, job_id)["error"] == ai_worker.CONFIGURATION
    assert record(env, "source", source["id"])["aiStatus"] == "FAILED"
    # The Agent can ask again once the model is fixed.
    assert request_ai(env, client, record(env, "source", source["id"])).status_code == 202


def test_shipped_allowlist_holds_only_valid_models():
    from app.aws import providers
    assert all(providers.BEDROCK_MODEL_ARN.fullmatch(model) for model in providers.APPROVED_BEDROCK_MODELS)


# ---------- deliveries that die ----------

def test_reclaim_at_the_limit_fails_without_bedrock_and_frees_the_source(env):
    from app.lambda_handlers import _jobs, ai_worker
    client, source, job_id = queued(env)
    start = int(time.time())
    assert _jobs.claim(job_id, "AI", ai_worker.LEASE_SECONDS, now=start)               # delivery 1 dies
    assert _jobs.claim(job_id, "AI", ai_worker.LEASE_SECONDS, now=start + 300)         # delivery 2 dies
    with pytest.raises(_jobs.ClaimHeld):                                                # lease still held
        process(job_id, now=start + 400)
    assert process(job_id, now=start + 600) == "failed"                                 # delivery 3
    assert env.bedrock.calls == 0
    saved = job(env, job_id)
    assert saved["status"] == "FAILED" and saved["attempts"] == 2 and saved["lease_until"] is None
    assert saved["error"] == "AI_TIMEOUT: The worker stopped before finishing; request a new draft."
    current = record(env, "source", source["id"])
    assert current["aiStatus"] == "FAILED" and current["aiError"] == saved["error"]
    assert "AI_FAILED" in audit_actions(env)
    assert process(job_id, now=start + 900) == "duplicate"                              # DLQ replay
    assert request_ai(env, client, current).status_code == 202


def test_a_single_dead_delivery_is_reclaimed_and_run(env):
    from app.lambda_handlers import _jobs, ai_worker
    _, source, job_id = queued(env)
    answers(env, GOOD)
    start = int(time.time())
    _jobs.claim(job_id, "AI", ai_worker.LEASE_SECONDS, now=start)
    assert process(job_id, now=start + 300) == "completed"
    assert job(env, job_id)["attempts"] == 2 and record(env, "source", source["id"])["aiStatus"] == "PROPOSAL_READY"


def test_summary_jobs_fail_without_touching_the_source(env):
    from app import db, jobs
    client, source, job_id = queued(env)
    current = record(env, "source", source["id"])
    with db.tx() as c:
        summary = jobs.enqueue(c, "AI", client["id"], {"sourceId": source["id"], "sourceVersion": current["version"],
            "clientVersion": client["version"], "ownerId": "usr-agent-a",
            "summaryProposalId": "PROP-x", "proposalVersion": 2})["jobId"]
    assert process(summary) == "failed"
    assert job(env, summary)["error"].startswith("AI_SUMMARY_RETRY_UNAVAILABLE: ")
    assert record(env, "source", source["id"])["aiStatus"] == "AI_REQUESTED"
    assert env.bedrock.calls == 0


def test_lambda_entry_refuses_to_start_without_a_model(env, monkeypatch):
    import importlib
    import sys
    from app import runtime
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "g4t1-crm-prod-ai-worker")
    monkeypatch.delenv("BEDROCK_MODEL_ARN")
    sys.modules.pop("app.lambda_handlers.ai_worker", None)
    with pytest.raises(runtime.UnsafeRuntime, match="BEDROCK_MODEL_ARN"):
        importlib.import_module("app.lambda_handlers.ai_worker")
    sys.modules.pop("app.lambda_handlers.ai_worker", None)


# ---------- stuck sources: stale rule and recovery by an explicit Agent action ----------

STOPPED = "AI_TIMEOUT: The worker stopped before finishing; request a new draft."


def minutes_ago(minutes):
    from datetime import datetime, timedelta, timezone
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()


def aged(cloud, job_id, *, created, published=None):
    cloud.sql("UPDATE jobs SET created_at=? WHERE id=?", (minutes_ago(created), job_id))
    if published is not None:
        cloud.sql("UPDATE outbox SET status='PUBLISHED',published_at=? WHERE job_id=?", (minutes_ago(published), job_id))


def listed(cloud, client, source, who="agentA"):
    rows = cloud.http.get(f"/api/v1/clients/{client['id']}/interaction-sources", headers=cloud.headers(who)).json()
    return next(row for row in rows if row["id"] == source["id"])


def fetched(cloud, client, source):
    return cloud.http.get(f"/api/v1/clients/{client['id']}/interaction-sources/{source['id']}", headers=cloud.headers("agentA")).json()


def manual(cloud, client, source, who="agentA", decision="APPROVE"):
    return cloud.http.post(f"/api/v1/clients/{client['id']}/interaction-sources/{source['id']}/manual-decision",
                           headers=cloud.headers(who),
                           json={"decision": decision, "manualSummary": "Written by the Agent.",
                                 "expectedVersion": source["version"], "expectedClientVersion": client["version"]})


def ai_jobs(cloud, client):
    return cloud.sql("SELECT id FROM jobs WHERE kind='AI' AND client_id=?", (client["id"],))


def failed_audits(cloud, job_id):
    return [e for e in (json.loads(r["data"]) for r in cloud.sql("SELECT data FROM audit_events"))
            if e["action"] == "AI_FAILED" and e["entityId"] == job_id]


@pytest.mark.parametrize("created,published,stale", [
    (89, 89, False), (91, 91, True),      # either side of 90 minutes from publication
    (300, 1, False),                      # backlogged: old job, only just published
    (89, None, False), (91, None, True),  # never published: counted from creation
])
def test_stale_rule_counts_from_publication(env, created, published, stale):
    client, source, job_id = queued(env)
    aged(env, job_id, created=created, published=published)
    assert listed(env, client, source).get("aiStale", False) is stale
    assert fetched(env, client, source).get("aiStale", False) is stale


def test_a_live_lease_is_never_stale_and_an_expired_one_is(env):
    from app.lambda_handlers import _jobs, ai_worker
    client, source, job_id = queued(env)
    assert _jobs.claim(job_id, "AI", ai_worker.LEASE_SECONDS)
    aged(env, job_id, created=300, published=300)
    assert "aiStale" not in listed(env, client, source)
    env.sql("UPDATE jobs SET lease_until=? WHERE id=?", (int(time.time()) - 1, job_id))
    assert listed(env, client, source)["aiStale"] is True


def test_a_failed_job_on_a_newer_source_version_is_stale_at_once(env):
    from app import db, records
    client, source, job_id = queued(env)
    with db.tx() as c:
        current = records.load(c, "source", source["id"])
        current["title"] = "Edited"
        records.save(c, "source", current)
    assert process(job_id) == "failed"
    error = job(env, job_id)["error"]
    assert error.startswith("VERSION_CONFLICT: ")
    current = listed(env, client, source)
    assert current["aiStale"] is True and current["aiStatus"] == "AI_REQUESTED"
    assert len(failed_audits(env, job_id)) == 1
    assert request_ai(env, client, current).status_code == 202
    # The job had already failed: its error stays and no second event is recorded.
    assert job(env, job_id)["error"] == error and len(failed_audits(env, job_id)) == 1


def test_only_sources_waiting_on_ai_are_ever_stale(env, monkeypatch):
    from app import features
    client = create_client(env)
    source = make_source(env, client)
    monkeypatch.setattr(features, "_latest_ai_jobs", lambda *a: pytest.fail("a list with no waiting source must not query jobs"))
    assert "aiStale" not in listed(env, client, source)


def test_a_summary_job_does_not_decide_staleness(env):
    from app import db, jobs
    client, source, job_id = queued(env)
    aged(env, job_id, created=91, published=91)
    with db.tx() as c:
        jobs.enqueue(c, "AI", client["id"], {"sourceId": source["id"], "summaryProposalId": "PROP-1"})
    assert listed(env, client, source)["aiStale"] is True
    response = request_ai(env, client, listed(env, client, source))
    assert response.status_code == 202 and job(env, job_id)["status"] == "FAILED"


@pytest.mark.parametrize("act", [request_ai, manual])
def test_a_source_that_is_not_stale_still_gets_409(env, act):
    client, source, job_id = queued(env)
    current = record(env, "source", source["id"])
    response = act(env, client, current)
    assert response.status_code == 409 and response.json()["detail"]["code"] == "SOURCE_STATE_CONFLICT"
    assert job(env, job_id)["status"] == "PENDING" and len(ai_jobs(env, client)) == 1


def test_request_again_fails_the_old_job_keeps_its_row_and_gets_one_new_job(env):
    client, source, job_id = queued(env)
    aged(env, job_id, created=91, published=91)
    current = listed(env, client, source)
    response = request_ai(env, client, current)
    assert response.status_code == 202
    saved = job(env, job_id)
    assert saved["status"] == "FAILED" and saved["error"] == STOPPED and saved["lease_until"] is None
    assert len(ai_jobs(env, client)) == 2
    assert len(failed_audits(env, job_id)) == 1
    # A double-click repeats the same version; the fresh request is not stale either.
    assert request_ai(env, client, current).status_code == 409
    fresh = listed(env, client, source)
    assert "aiStale" not in fresh and request_ai(env, client, fresh).status_code == 409
    assert len(ai_jobs(env, client)) == 2 and len(failed_audits(env, job_id)) == 1
    # A redelivery of the old job is a duplicate, and the new job produces the only draft.
    assert process(job_id) == "duplicate" and env.bedrock.calls == 0 and not proposals(env, client["id"])
    answers(env, GOOD)
    assert process(response.json()["jobId"]) == "completed"
    assert len(proposals(env, client["id"])) == 1
    assert record(env, "source", source["id"])["aiStatus"] == "PROPOSAL_READY"


def test_a_late_result_from_the_old_job_cannot_save_a_draft(env, monkeypatch):
    from app.lambda_handlers import _jobs, ai_worker
    client, source, job_id = queued(env)

    class Recovered:
        """The Agent recovers the source while this delivery is still waiting on the model."""
        def propose(self, src, profile):
            env.sql("UPDATE jobs SET lease_until=? WHERE id=?", (int(time.time()) - 1, job_id))
            aged(env, job_id, created=91, published=91)
            assert request_ai(env, client, listed(env, client, source)).status_code == 202
            return {"provider": "BEDROCK_CONVERSE"}
    monkeypatch.setattr(ai_worker, "make_provider", Recovered)
    with pytest.raises(_jobs.ClaimHeld):
        process(job_id)
    assert not proposals(env, client["id"]) and job(env, job_id)["error"] == STOPPED
    assert record(env, "source", source["id"])["aiStatus"] == "AI_REQUESTED"
    assert process(job_id) == "duplicate"


@pytest.mark.parametrize("decision,status", [("APPROVE", "APPROVED"), ("REJECT", "REJECTED")])
def test_write_summary_takes_over_a_stale_source(env, decision, status):
    client, source, job_id = queued(env)
    aged(env, job_id, created=91)
    response = manual(env, client, listed(env, client, source), decision=decision)
    assert response.status_code == 200, response.text
    assert job(env, job_id)["status"] == "FAILED" and job(env, job_id)["error"] == STOPPED
    assert record(env, "source", source["id"])["aiStatus"] == status
    assert len(failed_audits(env, job_id)) == 1 and len(ai_jobs(env, client)) == 1
    assert process(job_id) == "duplicate" and not proposals(env, client["id"])


@pytest.mark.parametrize("act", [request_ai, manual])
def test_recovery_keeps_the_owner_and_version_guards(env, act):
    client, source, job_id = queued(env)
    aged(env, job_id, created=91, published=91)
    current = listed(env, client, source)
    assert act(env, client, current, who="agentB").status_code in {403, 404}
    assert act(env, {**client, "version": client["version"] + 5}, current).status_code == 409
    assert act(env, client, {**current, "version": current["version"] + 5}).status_code == 409
    # Refused requests roll back: the old job is untouched and still recoverable.
    assert job(env, job_id)["status"] == "PENDING" and listed(env, client, source)["aiStale"] is True
    assert not failed_audits(env, job_id)


@pytest.mark.parametrize("act,status", [(request_ai, "AI_REQUESTED"), (manual, "APPROVED")])
def test_a_new_action_clears_the_old_failure_message(env, act, status):
    client, source, job_id = queued(env)
    answers(env, converse("not json"))
    assert process(job_id) == "failed"
    current = record(env, "source", source["id"])
    assert current["aiError"] and listed(env, client, source)["aiError"]
    assert act(env, client, current).status_code in {200, 202}
    current = record(env, "source", source["id"])
    assert current["aiStatus"] == status and "aiError" not in current
    assert "aiError" not in listed(env, client, source)
