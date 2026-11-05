"""Asynchronous start, collection and bounded repair. SDK calls stay outside SQL."""
import json
import logging
import os
import time

from . import audio_provider_jobs as repository

SERVICE = {"id": "audio-worker", "name": "Audio worker", "role": "SERVICE"}


def provider(row=None):
    from .aws.providers import TranscribeAudio
    return TranscribeAudio(os.environ["AWS_BUCKET_AUDIO"], os.environ["AWS_BUCKET_TRANSCRIPT"], os.environ["AWS_KMS_KEY_ARN"],
                           language_code=row["language_code"] if row else os.getenv("TRANSCRIBE_LANGUAGE_CODE", "en-GB"))


def processing_store():
    from .aws.storage import ProcessingAudio
    return ProcessingAudio(os.environ["AWS_BUCKET_AUDIO"], "processing/", os.environ["AWS_KMS_KEY_ARN"])


def _prepare(row, adapter, original_factory, processing_factory, decoder):
    data = original_factory().read_bytes(row["evidence_id"], row["original_version"], size=row["original_size"],
                                         mime_type=row["original_mime"], sha256=row["original_sha256"])
    normalized, duration = decoder(data, row["original_mime"])
    key = f"processing/{row['original_sha256']}/{row['job_id']}.wav"
    receipt = processing_factory().write_once(key, normalized, mime_type="audio/wav")
    request = adapter.plan_start(row["job_id"], key, receipt["versionId"], row["original_sha256"], duration_seconds=duration)
    serialized = json.dumps(request, sort_keys=True)
    if len(serialized.encode()) > 16 * 1024:
        raise ValueError("Provider request exceeds bound.")
    return repository.update(row, "STARTING", processing_key=key, processing_version=receipt["versionId"],
        processing_sha256=receipt["sha256"], duration_seconds=duration, provider_job_name=request["TranscriptionJobName"],
        output_bucket=request["OutputBucketName"], output_key=request["OutputKey"], request_json=serialized)


def _start(row, adapter):
    request = json.loads(row["request_json"])
    status = adapter.describe_bound(request)
    if status == "ABSENT":
        row = repository.update(row, "STARTING")
        if row["enrollment_suppressed"]:
            return repository.finish(row, error="STALE_AUDIO")
        expected = adapter.plan_start(row["job_id"], row["processing_key"], row["processing_version"],
            row["original_sha256"], duration_seconds=row["duration_seconds"])
        if expected != request:
            raise ValueError("Saved transcription configuration differs; reconcile before retry.")
        adapter.start(row["job_id"], row["processing_key"], row["processing_version"], row["original_sha256"],
                      duration_seconds=row["duration_seconds"])
    elif status == "FAILED":
        return repository.finish(row, error="TRANSCRIPTION_FAILED")
    repository.update(row, "WAITING_PROVIDER", lease_until=None, next_check_at=int(time.time()) + 30)
    return "WAITING_PROVIDER"


def _collect(row, adapter):
    status = adapter.describe_bound(json.loads(row["request_json"]))
    if status == "ABSENT":
        if row["enrollment_suppressed"]:
            return repository.finish(row, error="STALE_AUDIO")
        repository.update(row, "START_UNKNOWN", lease_until=None, next_check_at=int(time.time()) + 30)
        return "START_UNKNOWN"
    if status in {"QUEUED", "IN_PROGRESS"}:
        repository.update(row, "WAITING_PROVIDER", lease_until=None, next_check_at=int(time.time()) + 30)
        return "WAITING_PROVIDER"
    if status == "FAILED" or row["enrollment_suppressed"]:
        return repository.finish(row, error="TRANSCRIPTION_FAILED" if status == "FAILED" else "STALE_AUDIO")
    from .aws.providers import CloudProviderError
    from .media import MediaError
    metadata = adapter.s3.head_object(Bucket=row["output_bucket"], Key=row["output_key"], ExpectedBucketOwner=adapter.kms_key.split(":")[4])
    version = row["output_version"] or metadata.get("VersionId")
    if (not isinstance(version, str) or not version or version == "null" or len(version) > 1024
            or type(metadata.get("ContentLength")) is not int or not 0 < metadata["ContentLength"] <= 1_000_000
            or metadata.get("ServerSideEncryption") != "aws:kms" or metadata.get("SSEKMSKeyId") != adapter.kms_key):
        raise MediaError("TRANSCRIPT_INVALID_RESULT", "Transcript output metadata failed validation.")
    row = repository.update(row, "COLLECTING", output_version=version)
    prepared = adapter.collect(row["provider_job_name"], row["output_key"], version, row["original_sha256"],
                               duration_seconds=row["duration_seconds"])
    if prepared.get("status") == "PENDING":
        raise CloudProviderError("PROVIDER_OUTCOME_UNKNOWN", "Provider completion is not confirmed.")
    try:
        return repository.finish(row, prepared)
    except ValueError:
        return repository.finish(row, error="TRANSCRIPT_STORAGE_LIMIT")


def process(job_id, *, result=False, provider_factory=provider, original_factory=None, processing_factory=processing_store, decoder=None):
    from . import audit, records
    from .audio_cloud import audio_store
    from .audio_decode import prepare_audio
    from .aws.storage import ObjectIntegrityError
    from .aws.data_api import DataAPIError
    from .media import MediaError
    original_factory, decoder = original_factory or audio_store, decoder or prepare_audio
    row = repository.claim(job_id, result=result)
    if row is None:
        return "duplicate"
    context = {"actor": SERVICE, "revisions": []}
    token = records.request_context.set(context)
    outcome = None
    try:
        adapter = provider_factory(row)
        try:
            if not row["request_json"]:
                row = _prepare(row, adapter, original_factory, processing_factory, decoder)
                if row["state"] == "SUPPRESSED":
                    return "SUPPRESSED"
            outcome = _collect(row, adapter) if result else _start(row, adapter)
            return outcome
        except repository.ClaimHeld:
            raise
        except DataAPIError:
            raise
        except (MediaError, ObjectIntegrityError) as error:
            if getattr(error, "code", "") == "TRANSCRIPT_BINDING_MISMATCH":
                repository.update(row, "START_UNKNOWN", lease_until=None, next_check_at=int(time.time()) + 60,
                                  last_error_code="BINDING_MISMATCH")
                raise
            outcome = repository.finish(row, error=getattr(error, "code", "ORIGINAL_INTEGRITY"))
            return outcome
        except Exception:
            # Commit uncertainty stops the attempt. Next delivery re-reads durable state.
            if not row["request_json"] and row["attempts"] >= 3:
                outcome = repository.finish(row, error="AUDIO_PREPARATION_FAILED")
                return outcome
            repository.update(row, "START_UNKNOWN" if row["request_json"] and row["state"] in {"STARTING", "START_UNKNOWN"} else row["state"],
                              lease_until=None, next_check_at=int(time.time()) + 30, last_error_code="RETRY_REQUIRED")
            raise
    finally:
        records.request_context.reset(token)
        try:
            audit.capture_revisions(context["revisions"], "AUDIO_STATE_RETAINED")
            if outcome in repository.TERMINAL:
                from .lambda_handlers import stable_event_id
                audit.capture(SERVICE, "AUDIO_" + outcome, "JOB", job_id, client_id=row["client_id"],
                    outcome="SUCCESS" if outcome == "COMPLETED" else "FAILED", event_id=stable_event_id(job_id, outcome))
        except Exception:
            logging.getLogger("crm.audit").error("Audio audit unavailable; retained revisions preserve repair provenance")


def repair(context, *, result=False):
    ids = repository.due(result=result, limit=5 if result else 2)
    processed, failed = 0, 0
    for job_id in ids:
        if context is None or context.get_remaining_time_in_millis() < 55000:
            break
        try:
            process(job_id, result=result)
            processed += 1
        except Exception:
            failed += 1
    if failed:
        raise RuntimeError("Audio repair has retryable work; durable bindings retained.")
    return {"processed": processed}
