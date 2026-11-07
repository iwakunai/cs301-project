"""Bounded asynchronous OCR. Provider/S3 calls never hold SQL transactions."""
import json
import os
import time

from . import document_provider_jobs as repository

SERVICE = {"id": "document-worker", "name": "Document worker", "role": "SERVICE"}


def provider(row=None):
    from .aws.providers import TextractDocuments
    return TextractDocuments(os.environ["AWS_BUCKET_EVIDENCE"], os.environ["TEXTRACT_SNS_TOPIC_ARN"],
                             os.environ["TEXTRACT_PUBLISH_ROLE_ARN"])


def process(job_id, *, result=False, provider_factory=provider, original_factory=None, decoder=None):
    from . import records
    from .document_cloud import document_store
    from .document_decode import dimensions
    from .aws.storage import ObjectIntegrityError
    from .aws.data_api import DataAPIError
    from .media import MediaError
    from .lambda_handlers import _jobs
    from fastapi import HTTPException
    row = None
    context = {"actor": SERVICE, "revisions": []}
    token = records.request_context.set(context)
    outcome = None
    try:
        row = repository.claim(job_id, result=result)
        if row is None:
            return "duplicate"
        try:
            adapter = provider_factory(row)
            if not row["request_json"]:
                store = (original_factory or document_store)()
                data = store.read_bytes(row["evidence_id"], row["original_version"], size=row["original_size"],
                                        mime_type=row["original_mime"], sha256=row["original_sha256"])
                measured = (decoder or dimensions)(data, row["original_mime"])
                request = adapter.plan_start(row["job_id"], row["original_key"], row["original_version"], row["original_sha256"])
                row = repository.update(row, "STARTING", dimensions_json=json.dumps(measured),
                    request_json=json.dumps(request, sort_keys=True), request_token=request["ClientRequestToken"])
                if row["state"] == "SUPPRESSED":
                    return row["state"]
            # Textract's start token/result retention is seven days. Never replay an expired request as a new charge.
            if int(time.time()) - row["created_at"] > 6 * 86400:
                outcome = repository.finish(row, error="OCR_RESULT_EXPIRED")
                return outcome
            if not row["provider_job_id"]:
                if result:
                    # Result role has GetDocumentAnalysis only. An early notification
                    # cannot grant it StartDocumentAnalysis/PassRole; start repair owns replay.
                    repository.update(row, "START_UNKNOWN", lease_until=None, next_check_at=int(time.time()) + 30)
                    return "START_UNKNOWN"
                if row["enrollment_suppressed"]:
                    # Do not risk starting a never-submitted stale request. Keep the admission
                    # slot until expiry when an earlier start's outcome cannot be recovered.
                    repository.update(row, "START_UNKNOWN", lease_until=None, next_check_at=int(time.time()) + 300)
                    return "START_UNKNOWN"
                expected = adapter.plan_start(row["job_id"], row["original_key"], row["original_version"], row["original_sha256"])
                if expected != json.loads(row["request_json"]):
                    raise ValueError("Saved OCR configuration differs; reconcile before retrying.")
                started = adapter.start(row["job_id"], row["original_key"], row["original_version"], row["original_sha256"])
                row = repository.update(row, "WAITING_PROVIDER", provider_job_id=started["jobId"])
            if not result:
                repository.update(row, "WAITING_PROVIDER", lease_until=None, next_check_at=int(time.time()) + 30)
                return "WAITING_PROVIDER"
            row = repository.update(row, "COLLECTING")
            sizes = {int(k): v for k, v in json.loads(row["dimensions_json"]).items()}
            prepared = adapter.collect(row["provider_job_id"], row["original_sha256"], page_dimensions=sizes)
            if prepared.get("status") == "PENDING":
                repository.update(row, "WAITING_PROVIDER", lease_until=None, next_check_at=int(time.time()) + 30)
                return "WAITING_PROVIDER"
            outcome = repository.finish(row, prepared)
            return outcome
        except (repository.ClaimHeld, DataAPIError):
            raise
        except (MediaError, ObjectIntegrityError, HTTPException) as error:
            if (getattr(error, "code", "") == "OCR_PROVIDER_REFUSED" and row["request_json"]
                    and not row["provider_job_id"] and row["attempts"] > 1):
                # A refusal now does not prove an earlier uncertain start never ran.
                repository.update(row, "START_UNKNOWN", lease_until=None, next_check_at=int(time.time()) + 300,
                                  last_error_code="RECONCILE_START")
                raise
            outcome = repository.finish(row, error=getattr(error, "code", "DOCUMENT_REVIEW_UNAVAILABLE"))
            return outcome
        except Exception:
            if not row["request_json"] and row["attempts"] >= 3:
                outcome = repository.finish(row, error="DOCUMENT_PREPARATION_FAILED")
                return outcome
            repository.update(row, "START_UNKNOWN" if row["request_json"] and not row["provider_job_id"] else row["state"],
                lease_until=None, next_check_at=int(time.time()) + 30, last_error_code="RETRY_REQUIRED")
            raise
    finally:
        records.request_context.reset(token)
        _jobs.capture_revisions(context, "DOCUMENT_STATE_RETAINED")
        if row and outcome in repository.TERMINAL:
            _jobs.audit(SERVICE, {"id": job_id, "kind": "DOCUMENT", "client_id": row["client_id"]}, outcome)


def repair(context, *, result=False):
    processed, failed = 0, 0
    for job_id in repository.due(result=result, limit=2):
        if context is None or context.get_remaining_time_in_millis() < 55000:
            break
        try:
            process(job_id, result=result)
            processed += 1
        except repository.ClaimHeld:
            # A queue delivery can claim the job or take the slot after the scan.
            continue
        except Exception:
            failed += 1
    if failed:
        raise RuntimeError("Document repair has retryable work; durable bindings retained.")
    return {"processed": processed}
