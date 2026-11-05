"""Synthetic offline cloud contracts. Does not prove AWS permissions or PostgreSQL locks."""
import base64
import copy
import hashlib
import io
import json
import time
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError

from test_cloud_runtime import cloud, create_client  # noqa: F401

KMS = "arn:aws:kms:ap-southeast-1:123456789012:key/00000000-0000-0000-0000-000000000000"
WAV = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"synthetic-audio"
DIGEST = hashlib.sha256(WAV).hexdigest()


class Objects:
    def __init__(self):
        self.items, self.requests = {}, []

    def generate_presigned_url(self, operation, **kwargs):
        self.requests.append((operation, kwargs))
        return "https://crm-audio.s3.ap-southeast-1.amazonaws.com/synthetic-capability"

    def put_object(self, **params):
        key = (params["Bucket"], params["Key"])
        if key in self.items:
            raise ClientError({"Error": {"Code": "PreconditionFailed"}, "ResponseMetadata": {"HTTPStatusCode": 412}}, "PutObject")
        version = "v-" + str(uuid4())
        self.items[key] = {"ContentLength": len(params["Body"]), "ContentType": params["ContentType"],
            "ChecksumSHA256": params.get("ChecksumSHA256"), "VersionId": version,
            "ServerSideEncryption": "aws:kms", "SSEKMSKeyId": KMS, "data": params["Body"]}
        return {"VersionId": version}

    def head_object(self, **params):
        self.requests.append(("head_object", params))
        item = self.items.get((params["Bucket"], params["Key"]))
        if not item:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        if params.get("VersionId", item["VersionId"]) != item["VersionId"]:
            raise ClientError({"Error": {"Code": "NoSuchVersion"}}, "HeadObject")
        return {k: v for k, v in item.items() if k != "data"}

    def get_object(self, **params):
        metadata = self.head_object(**params)
        return {**metadata, "Body": io.BytesIO(self.items[(params["Bucket"], params["Key"])]["data"])}


class Speech:
    def __init__(self):
        self.requests, self.started, self.lose_ack = {}, 0, False

    def start_transcription_job(self, **request):
        self.started += 1
        self.requests[request["TranscriptionJobName"]] = {**request, "TranscriptionJobStatus": "IN_PROGRESS"}
        if self.lose_ack:
            from app.aws.providers import CloudProviderError
            raise CloudProviderError("PROVIDER_OUTCOME_UNKNOWN", "Synthetic lost acknowledgement")
        return {"TranscriptionJob": self.requests[request["TranscriptionJobName"]]}

    def get_transcription_job(self, TranscriptionJobName):
        if TranscriptionJobName not in self.requests:
            raise ClientError({"Error": {"Code": "BadRequestException", "Message": "Job couldn't be found"}}, "GetTranscriptionJob")
        item = self.requests[TranscriptionJobName]
        return {"TranscriptionJob": {k: item[k] for k in ("TranscriptionJobName", "LanguageCode", "MediaFormat", "Media", "TranscriptionJobStatus", "Transcript") if k in item}}


@pytest.fixture
def audio(cloud, monkeypatch):
    from app import audio_cloud, audio_transcribe
    from app.aws.storage import S3PrivateObjects, ProcessingAudio
    from app.aws.providers import TranscribeAudio
    from botocore.endpoint import Endpoint
    def forbidden(*args, **kwargs):
        raise AssertionError("Network forbidden in synthetic audio tests")
    monkeypatch.setattr(Endpoint, "make_request", forbidden)
    for name, value in {"AWS_BUCKET_AUDIO": "crm-audio", "AWS_BUCKET_TRANSCRIPT": "crm-transcripts", "AWS_KMS_KEY_ARN": KMS,
                        "TRANSCRIBE_INTAKE_ENABLED": "1", "TRANSCRIBE_MAX_INFLIGHT": "2"}.items():
        monkeypatch.setenv(name, value)
    objects, speech = Objects(), Speech()
    store = S3PrivateObjects("crm-audio", "audio/", KMS, client=objects)
    processing = ProcessingAudio("crm-audio", "processing/", KMS, client=objects)
    monkeypatch.setattr(audio_cloud, "audio_store", lambda: store)
    adapter = TranscribeAudio("crm-audio", "crm-transcripts", KMS, client=speech, s3_client=objects)
    def run(job_id, result=False):
        return audio_transcribe.process(job_id, result=result, provider_factory=lambda row: adapter,
            original_factory=lambda: store, processing_factory=lambda: processing, decoder=lambda data, mime: (WAV, 1.0))
    return cloud, objects, speech, store, run


def register(audio, *, accept=True, client=None):
    cloud, objects, speech, store, run = audio
    client = client or create_client(cloud)
    response = cloud.http.post(f"/api/v1/clients/{client['id']}/audio-uploads", headers=cloud.headers("agentA"),
        json={"fileName": "synthetic.wav", "fileSizeBytes": len(WAV), "mimeType": "audio/wav", "sha256": DIGEST})
    assert response.status_code == 202, response.text
    registration = response.json()
    if accept:
        store.write_once(registration["evidenceId"], WAV, mime_type="audio/wav")
        response = cloud.http.post(registration["completionUrl"], headers=cloud.headers("agentA"), json={})
        assert response.status_code == 200, response.text
    return registration, client


def complete_provider(audio, registration, *, text="Hello world."):
    cloud, objects, speech, store, run = audio
    row = cloud.sql("SELECT * FROM audio_provider_jobs WHERE job_id=?", (registration["jobId"],))[0]
    job = speech.requests[row["provider_job_name"]]
    job.update(TranscriptionJobStatus="COMPLETED", Transcript={"TranscriptFileUri": f"https://s3.ap-southeast-1.amazonaws.com/crm-transcripts/{row['output_key']}"})
    body = json.dumps({"jobName": row["provider_job_name"], "status": "COMPLETED", "results": {
        "transcripts": [{"transcript": text}], "audio_segments": [{"start_time": "0", "end_time": "1", "transcript": text}]}}).encode()
    objects.put_object(Bucket="crm-transcripts", Key=row["output_key"], Body=body, ContentType="application/json")
    return row


def test_registered_original_is_held_until_exact_bytes_and_completion_is_idempotent(audio):
    cloud, objects, speech, store, run = audio
    registration, client = register(audio, accept=False)
    job_id, evidence_id = registration["jobId"], registration["evidenceId"]
    assert cloud.sql("SELECT status FROM jobs WHERE id=?", (job_id,))[0]["status"] == "WAITING_UPLOAD"
    assert cloud.sql("SELECT status FROM outbox WHERE job_id=?", (job_id,))[0]["status"] == "HELD"
    response = cloud.http.post(registration["completionUrl"], headers=cloud.headers("agentA"), json={})
    assert response.status_code == 404
    store.write_once(evidence_id, WAV, mime_type="audio/wav")
    for _ in range(2):
        assert cloud.http.post(registration["completionUrl"], headers=cloud.headers("agentA"), json={}).status_code == 200
    assert len(cloud.sql("SELECT id FROM records WHERE kind='source' AND id=?", (evidence_id,))) == 1
    assert cloud.sql("SELECT version FROM records WHERE kind='source' AND id=?", (evidence_id,))[0]["version"] == 1
    assert cloud.sql("SELECT status FROM outbox WHERE job_id=?", (job_id,))[0]["status"] == "PENDING"
    assert speech.started == 0
    accepted_audit = [json.loads(row["data"]) for row in cloud.sql("SELECT data FROM audit_events")
                      if json.loads(row["data"])["action"] == "AUDIO_UPLOAD_ACCEPTED"]
    assert accepted_audit and all(row["clientReference"] == client["id"] for row in accepted_audit)
    assert cloud.http.post(registration["completionUrl"], headers=cloud.headers("agentB"), json={}).status_code == 403
    access = cloud.http.get(f"/api/v1/evidence/{evidence_id}/access", headers=cloud.headers("agentA"))
    assert access.status_code == 200
    assert "ExpectedBucketOwner" not in objects.requests[-1][1]["Params"]
    assert objects.requests[-1][1]["Params"]["VersionId"]


def test_complete_rejects_corrupt_bytes_even_with_matching_head_metadata(audio):
    cloud, objects, speech, store, run = audio
    registration, _ = register(audio, accept=False)
    store.write_once(registration["evidenceId"], WAV, mime_type="audio/wav")
    objects.items[(store.bucket, "audio/" + registration["evidenceId"])]["data"] = b"x" * len(WAV)
    response = cloud.http.post(registration["completionUrl"], headers=cloud.headers("agentA"), json={})
    assert response.status_code == 422
    assert cloud.sql("SELECT status FROM jobs WHERE id=?", (registration["jobId"],))[0]["status"] == "WAITING_UPLOAD"


def test_async_completion_is_atomic_duplicate_safe_and_does_not_approve_or_enqueue_ai(audio):
    cloud, objects, speech, store, run = audio
    registration, _ = register(audio)
    assert run(registration["jobId"]) == "WAITING_PROVIDER"
    complete_provider(audio, registration)
    assert run(registration["jobId"], result=True) == "COMPLETED"
    assert run(registration["jobId"], result=True) == "duplicate"
    source = json.loads(cloud.sql("SELECT data FROM records WHERE kind='source' AND id=?", (registration["evidenceId"],))[0]["data"])
    assert source["transcribedText"] == "Hello world." and source["transcriptSegments"] == [{"startSeconds": 0.0, "endSeconds": 1.0, "text": "Hello world."}]
    assert source["aiStatus"] == "NONE" and source["sourceVersion"].startswith("v-")
    assert len(cloud.sql("SELECT * FROM execution_results WHERE id=?", (registration["jobId"],))) == 1
    assert not cloud.sql("SELECT id FROM jobs WHERE kind='AI'")
    assert any("pg_advisory_xact_lock(3010401)" in q for q in cloud.rds.statements)


def test_lost_start_ack_reuses_saved_name_without_another_chargeable_start(audio):
    cloud, objects, speech, store, run = audio
    registration, _ = register(audio)
    speech.lose_ack = True
    with pytest.raises(ValueError):
        run(registration["jobId"])
    first = cloud.sql("SELECT provider_job_name,state FROM audio_provider_jobs")[0]
    assert first["state"] == "START_UNKNOWN" and speech.started == 1
    assert run(registration["jobId"]) == "WAITING_PROVIDER"
    assert cloud.sql("SELECT provider_job_name FROM audio_provider_jobs")[0]["provider_job_name"] == first["provider_job_name"]
    assert speech.started == 1


def test_stale_owner_keeps_admission_until_terminal_and_never_enrolls(audio):
    cloud, objects, speech, store, run = audio
    registration, client = register(audio)
    run(registration["jobId"])
    from app import db, records
    with db.tx() as c:
        current = records.load(c, "client", client["id"])
        current["assignedAgentId"] = "usr-agent-b"
        records.save(c, "client", current, expected=current["version"])
    assert run(registration["jobId"], result=True) == "WAITING_PROVIDER"
    row = cloud.sql("SELECT state,enrollment_suppressed FROM audio_provider_jobs")[0]
    assert row == {"state": "WAITING_PROVIDER", "enrollment_suppressed": 1}
    complete_provider(audio, registration)
    assert run(registration["jobId"], result=True) == "SUPPRESSED"
    source = json.loads(cloud.sql("SELECT data FROM records WHERE kind='source' AND id=?", (registration["evidenceId"],))[0]["data"])
    assert "transcribedText" not in source and source["version"] == 1


def test_provider_admission_is_distinct_from_short_worker_leases(audio):
    from app.audio_provider_jobs import ClaimHeld
    cloud, objects, speech, store, run = audio
    first, client = register(audio)
    second, _ = register(audio, client=client)
    third, _ = register(audio, client=client)
    run(first["jobId"]); run(second["jobId"])
    with pytest.raises(ClaimHeld):
        run(third["jobId"])
    assert speech.started == 2
    complete_provider(audio, first)
    run(first["jobId"], result=True)
    assert run(third["jobId"]) == "WAITING_PROVIDER"


def test_generation_fences_reclaimed_worker(audio):
    from app import audio_provider_jobs as repository
    cloud, objects, speech, store, run = audio
    registration, _ = register(audio)
    first = repository.claim(registration["jobId"], now=int(time.time()))
    with pytest.raises(repository.ClaimHeld):
        repository.claim(registration["jobId"])
    replacement = repository.claim(registration["jobId"], now=int(time.time()) + 151)
    assert replacement["generation"] == first["generation"] + 1
    with pytest.raises(repository.ClaimHeld):
        repository.update(first, "STARTING")


def test_unknown_sql_commit_stops_before_provider_start_and_recovers_saved_request(audio, monkeypatch):
    from app.aws.data_api import CommitOutcomeUnknown
    cloud, objects, speech, store, run = audio
    registration, _ = register(audio)
    original = cloud.rds.commit_transaction
    lost = []
    def lose_prepared_commit(**kwargs):
        raw = cloud.rds.open[kwargs["transactionId"]]
        saved = raw.execute("SELECT request_json FROM audio_provider_jobs WHERE job_id=?", (registration["jobId"],)).fetchone()
        response = original(**kwargs)
        if saved and saved[0] and not lost:
            lost.append(True)
            raise TimeoutError("synthetic lost commit acknowledgement after commit")
        return response
    monkeypatch.setattr(cloud.rds, "commit_transaction", lose_prepared_commit)
    with pytest.raises(CommitOutcomeUnknown):
        run(registration["jobId"])
    assert speech.started == 0
    row = cloud.sql("SELECT state,request_json FROM audio_provider_jobs WHERE job_id=?", (registration["jobId"],))[0]
    assert row["state"] == "STARTING" and row["request_json"]
    cloud.sql("UPDATE audio_provider_jobs SET lease_until=NULL WHERE job_id=?", (registration["jobId"],))
    assert run(registration["jobId"]) == "WAITING_PROVIDER" and speech.started == 1


def test_audio_only_publisher_readiness_filter_preserves_unaccepted_original(audio):
    from app.lambda_handlers.publisher import claim
    cloud, objects, speech, store, run = audio
    registration, _ = register(audio, accept=False)
    cloud.sql("UPDATE outbox SET status='PENDING' WHERE job_id=?", (registration["jobId"],))
    assert claim(["AUDIO"], int(time.time())) == []
    store.write_once(registration["evidenceId"], WAV, mime_type="audio/wav")
    assert cloud.http.post(registration["completionUrl"], headers=cloud.headers("agentA"), json={}).status_code == 200
    assert claim(["AUDIO"], int(time.time()))[0]["job_id"] == registration["jobId"]


def test_result_queue_rejects_forged_events_and_never_reads_event_urls(audio, monkeypatch):
    from app.lambda_handlers import audio_result
    from app import audio_provider_jobs, audio_transcribe
    cloud, objects, speech, store, run = audio
    arn = "arn:aws:sqs:ap-southeast-1:123456789012:audio-result-q"
    monkeypatch.setenv("AWS_QUEUE_URL_AUDIO_RESULT_Q", "https://sqs.ap-southeast-1.amazonaws.com/123456789012/audio-result-q")
    name, calls = "crm-" + "a" * 64, []
    monkeypatch.setattr(audio_provider_jobs, "by_name", lambda value: "saved-job" if value == name else None)
    monkeypatch.setattr(audio_transcribe, "process", lambda job_id, **kwargs: calls.append(job_id))
    event = {"source": "aws.transcribe", "detail-type": "Transcribe Job State Change", "account": "123456789012",
        "region": "ap-southeast-1", "detail": {"TranscriptionJobName": name, "TranscriptionJobStatus": "COMPLETED",
        "TranscriptFileUri": "https://untrusted.invalid/do-not-read"}}
    forged = {**event, "account": "000000000000"}
    def record(mid, body):
        return {"messageId": mid, "eventSource": "aws:sqs", "eventSourceARN": arn, "body": json.dumps(body)}
    result = audio_result.handler({"Records": [record("good", event), record("bad", forged), record("envelope", {"jobId": "saved-job"})]}, None)
    assert result == {"batchItemFailures": [{"itemIdentifier": "bad"}, {"itemIdentifier": "envelope"}]}
    assert calls == ["saved-job"]
    with pytest.raises(ValueError):
        audio_result.handler({"requestContext": {}, "body": json.dumps({"mode": "REPAIR_RESULT"})}, None)


@pytest.mark.parametrize("results", [{"items": [None]}, {"items": "bad"}, {"audio_segments": [{"start_time": "NaN", "end_time": "2", "transcript": "hello"}]},
    {"audio_segments": [{"start_time": "0", "end_time": "9", "transcript": "hello"}]},
    {"audio_segments": [{"start_time": "0", "end_time": "1", "transcript": "invented"}]}])
def test_bad_native_timings_never_invent_alignment(results):
    from app.audio_timings import native_segments
    assert native_segments(results, "hello", 2) == []


@pytest.mark.parametrize("alternatives", ["bad", [None], ["bad"], {"bad": "value"}, [], [{"content": None}]])
def test_malformed_word_alternatives_omit_timings(alternatives):
    from app.audio_timings import native_segments
    results = {"items": [{"type": "pronunciation", "start_time": "0", "end_time": "1", "alternatives": alternatives}]}
    assert native_segments(results, "hello", 2) == []
