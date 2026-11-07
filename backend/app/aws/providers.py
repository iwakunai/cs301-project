"""Opt-in AWS providers; no database writes, approvals or long polling.

Callers must persist job/source bindings and recheck ownership, versions and job
leases before applying these results. A supplied source digest is registered
lineage, not proof that this adapter independently hashed the original bytes.
"""
import hashlib
import json
import math
import re
import time

from botocore.exceptions import BotoCoreError, ClientError, ConnectTimeoutError, ReadTimeoutError

from .. import ai, media
from .common import CloudConfigurationError, make_client, require_sg_arn


class CloudProviderError(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def _call(client, method, **params):
    try:
        return getattr(client, method)(**params)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code == "ConflictException":
            raise CloudProviderError("CONFLICT_RECONCILE_REQUIRED", "Provider job name exists; reconcile its saved binding before reuse.") from None
        raise CloudProviderError("PROVIDER_REQUEST_FAILED", "AWS provider request failed; reconcile saved state before retrying.") from None
    except BotoCoreError:
        raise CloudProviderError("PROVIDER_OUTCOME_UNKNOWN", "AWS request outcome is unknown; reconcile saved state before retrying.") from None


def _bucket(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", value):
        raise CloudConfigurationError("Expected a configured S3 bucket name.")
    return value


def _key(value):
    if not isinstance(value, str) or not value or len(value.encode()) > 1024 or any(ord(char) < 32 for char in value):
        raise CloudConfigurationError("Expected a bounded registered S3 object key.")
    return value


def _version(value):
    if not isinstance(value, str) or not value or value == "null" or len(value) > 1024:
        raise CloudConfigurationError("A registered non-null S3 object version is required.")
    return value


def _digest(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise CloudConfigurationError("Expected the registered SHA-256 digest.")
    return value


def _token(*parts):
    if any(not isinstance(part, str) or not part or len(part) > 2048 for part in parts):
        raise CloudConfigurationError("Stable provider identity requires bounded nonempty registered fields.")
    return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()


# Reviewed Bedrock models the AI worker may call: the trusted allowlist BedrockProposals checks. It is
# never built from BEDROCK_MODEL_ARN, so changing the model takes a reviewed code change here as well as
# the bedrock_model_arn tfvars change. Nova Pro through the APAC system profile (docs/aws-ai/README.md):
# called from Singapore, it may run in any of the profile's six APAC regions.
NOVA_PRO_APAC = "arn:aws:bedrock:ap-southeast-1:426909276917:inference-profile/apac.amazon.nova-pro-v1:0"
APPROVED_BEDROCK_MODELS = frozenset({NOVA_PRO_APAC})

# Same character set as tofu/workloads/variables.tofu bedrock_model_arn, so an ARN the plan accepts
# cannot fail when the Lambda starts. Only Singapore models and APAC profiles: never us., eu. or global.
BEDROCK_MODEL_ARN = re.compile(r"arn:aws:bedrock:ap-southeast-1:(?::foundation-model/[A-Za-z0-9._:-]+"
                               r"|\d{12}:inference-profile/apac\.[A-Za-z0-9._:-]+)")

# Nova wraps its JSON in a Markdown fence even when told to return only JSON (6 November test call).
_JSON_FENCE = re.compile(r"\A\s*```(?:json)?\s*\n(.*?)\n?\s*```\s*\Z", re.S)


def _model_json(content):
    """Parse a model answer, removing one fence around the whole answer. Anything else stays a ValueError."""
    fenced = _JSON_FENCE.match(content)
    return json.loads(fenced.group(1) if fenced else content)


# Converse errors a later attempt may get past. Every other Bedrock error is a refusal.
_BEDROCK_TRANSIENT = {"ThrottlingException", "ServiceUnavailableException", "ModelNotReadyException",
                      "InternalServerException", "ServiceQuotaExceededException"}
_TIMEOUT = "The model did not answer in time; retry later or review manually."


def _converse(client, **params):
    """The extraction call, with Bedrock failures mapped to AIError codes the worker can act on.

    Fixed messages only: never source text, and no "reconcile" advice, because Converse changes nothing.
    """
    try:
        return client.converse(**params)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code == "ModelTimeoutException":
            raise ai.AIError("AI_TIMEOUT", _TIMEOUT) from None
        if code in _BEDROCK_TRANSIENT:
            raise ai.AIError("AI_TRANSPORT", "The model service is busy or unavailable; retry later or review manually.") from None
        raise ai.AIError("AI_PROVIDER_REJECTED", "The model service refused the request; review manually.") from None
    except (ConnectTimeoutError, ReadTimeoutError):
        raise ai.AIError("AI_TIMEOUT", _TIMEOUT) from None
    except BotoCoreError:
        raise ai.AIError("AI_TRANSPORT", "The model service could not be reached; retry later or review manually.") from None


class BedrockProposals:
    """Explicit allowlist must come from trusted server config, never a browser."""
    def __init__(self, model_arn, allowed_models, *, max_tokens=2400, client=None):
        if (not isinstance(model_arn, str) or not BEDROCK_MODEL_ARN.fullmatch(model_arn)
                or not isinstance(allowed_models, (list, tuple, set, frozenset)) or model_arn not in allowed_models):
            raise CloudConfigurationError("Choose an explicitly allowlisted Singapore foundation model or APAC inference profile.")
        if type(max_tokens) is not int or not 256 <= max_tokens <= 2400:
            raise CloudConfigurationError("Bedrock output token limit must be 256–2400.")
        self.model, self.max_tokens = model_arn, max_tokens
        # Two stages, at most 75s read + 3s connect each, no SDK retries.
        # A cloud worker must also enforce its enclosing job/lease deadline.
        self.client = client if client is not None else make_client("bedrock-runtime", read_timeout=75)

    def propose(self, source, client_profile):
        started = time.monotonic()
        original = source.get("transcribedText") or source.get("rawContent", "")
        text, mapping = ai.minimize_mapped(original, client_profile)
        payload = ai.cloud_preflight(text, source)
        response = _converse(self.client, modelId=self.model,
            system=[{"text": ai.EXTRACTION_INSTRUCTIONS}],
            messages=[{"role": "user", "content": [{"text": json.dumps(payload)}]}],
            inferenceConfig={"maxTokens": self.max_tokens, "temperature": 0})
        blocks = response.get("output", {}).get("message", {}).get("content", [])
        if response.get("stopReason") != "end_turn" or not blocks or any(set(block) != {"text"} for block in blocks):
            raise ai.AIError("AI_INCOMPLETE_OUTPUT", "Model output was incomplete or unsupported; review manually or retry.")
        content = "".join(block["text"] for block in blocks)
        if len(content.encode()) > 32000:
            raise ai.AIError("AI_OUTPUT_LIMIT", "Model output exceeded its bound.")
        try:
            result = ai.assemble_output(_model_json(content), text, self.model, source)
        except ValueError:
            raise ai.AIError("AI_INVALID_OUTPUT", "Model output did not satisfy grounded proposal validation.") from None
        if result["summaryStatus"] != "READY" and not result["unsupportedQuoteCount"] and time.monotonic() - started < 85:
            try:
                result = self._summary(result, text)
            except ai.AIError as exc:
                # Preserve successful task extraction if optional synthesis fails.
                result = ai.unavailable(result, {"AI_TIMEOUT": "TIMEOUT", "AI_TOKEN_LIMIT": "TOKEN_LIMIT"}.get(exc.code, "TRANSPORT"))
        if result['summaryStatus'] != 'READY':
            from ..ai_fallback import prepare
            result = prepare(result, text)
        result.update(provider="BEDROCK_CONVERSE", maskingNotice="Known profile fields and identifier patterns were masked before Bedrock. This is minimization, not complete anonymization. All output requires Agent review.")
        return ai.restore_original_quotes(result, original, text, mapping)


    def _summary(self, result, text):
        messages = ai.synthesis_messages(result, text)
        system = messages[0]["content"] + "\nOutput schema: " + json.dumps(ai.synthesis_schema(result, text))
        ai.cloud_prompt_check([{"role": "system", "content": system}, *messages[1:]], min(900, self.max_tokens))
        response = _converse(self.client, modelId=self.model,
            system=[{"text": system}],
            messages=[{"role": message["role"], "content": [{"text": message["content"]}]} for message in messages[1:]],
            inferenceConfig={"maxTokens": min(900, self.max_tokens), "temperature": 0})
        blocks = response.get("output", {}).get("message", {}).get("content", [])
        if response.get("stopReason") != "end_turn" or not blocks or any(
                not isinstance(block, dict) or set(block) != {"text"} or not isinstance(block["text"], str) for block in blocks):
            return ai.unavailable(result, "INCOMPLETE")
        content = "".join(block["text"] for block in blocks)
        if len(content.encode()) > 12000:
            return ai.unavailable(result, "TOO_LONG")
        try:
            return ai.apply_synthesis(result, _model_json(content), text)
        except (ValueError, KeyError, TypeError):
            return ai.unavailable(result, "MALFORMED")

    def retry_summary(self, proposal, source, client_profile):
        """One synthesis call, preserving task choices and source originals."""
        original = source.get("transcribedText") or source.get("rawContent", "")
        text, mapping = ai.minimize_mapped(original, client_profile)
        ai.cloud_preflight(text, source)
        result = json.loads(json.dumps(proposal))
        result.setdefault("structuredFacts", [])
        for fact in result.get("structuredFacts", []):
            fact["quote"] = ai.minimize(fact["quote"], client_profile)
        result["sourceEvidenceQuotes"] = [ai.minimize(quote, client_profile) for quote in result.get("sourceEvidenceQuotes", [])]
        result = self._summary(result, text)
        return ai.restore_original_quotes(result, original, text, mapping)


def _textract_call(client, method, **params):
    try:
        return getattr(client, method)(**params)
    except ClientError as error:
        code = error.response.get("Error", {}).get("Code", "")
        if (code == "InvalidJobIdException" or (method == "start_document_analysis" and code in {
                "AccessDeniedException", "BadDocumentException", "DocumentTooLargeException", "UnsupportedDocumentException",
                "InvalidParameterException", "InvalidS3ObjectException", "IdempotentParameterMismatchException"})):
            raise media.MediaError("OCR_PROVIDER_REFUSED", "OCR configuration or document was refused. Review the original and provider permissions.") from None
        raise CloudProviderError("OCR_RETRY_REQUIRED", "OCR service is temporarily unavailable; retry the saved request.") from None
    except BotoCoreError:
        raise CloudProviderError("PROVIDER_OUTCOME_UNKNOWN", "OCR outcome is uncertain; reconcile the saved request.") from None


class TextractDocuments:
    def __init__(self, input_bucket, notification_topic_arn, notification_role_arn, *, client=None):
        self.bucket = _bucket(input_bucket)
        self.topic = require_sg_arn(notification_topic_arn, "sns")
        if not isinstance(notification_role_arn, str) or not re.fullmatch(r"arn:aws:iam::\d{12}:role/[A-Za-z0-9_+=,.@/-]+", notification_role_arn):
            raise CloudConfigurationError("Expected the Textract notification IAM role ARN.")
        self.role = notification_role_arn
        self.client = client if client is not None else make_client("textract", read_timeout=15)

    def plan_start(self, job_key, key, version, source_sha256):
        key, version, digest = _key(key), _version(version), _digest(source_sha256)
        token = _token("textract", job_key, self.bucket, key, version, digest, self.topic, self.role)
        return {"DocumentLocation": {"S3Object": {"Bucket": self.bucket, "Name": key, "Version": version}},
                "FeatureTypes": ["FORMS", "TABLES"], "ClientRequestToken": token, "JobTag": token,
                "NotificationChannel": {"SNSTopicArn": self.topic, "RoleArn": self.role}}

    def start(self, job_key, key, version, source_sha256):
        request = self.plan_start(job_key, key, version, source_sha256)
        response = _textract_call(self.client, "start_document_analysis", **request)
        job_id = response.get("JobId")
        if not isinstance(job_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", job_id):
            raise CloudProviderError("PROVIDER_OUTCOME_UNKNOWN", "OCR start returned no valid provider job identity; reconcile the saved request token before retrying.")
        return {"jobId": job_id, "requestToken": request["ClientRequestToken"], "status": "PENDING",
                "sourceSha256": source_sha256, "sourceBucket": self.bucket, "sourceKey": key, "sourceVersion": version}

    def collect(self, job_id, source_sha256, *, page_dimensions):
        """Dimensions come from the registered original's trusted render metadata."""
        _token(job_id)
        digest = _digest(source_sha256)
        pages, seen_tokens, block_ids, text_size = {}, set(), set(), 0
        blocks = {}
        deadline = time.monotonic() + 100
        next_token, expected_pages = None, None
        for _ in range(32):
            if time.monotonic() > deadline:
                raise CloudProviderError("OCR_COLLECTION_RETRY", "OCR collection exceeded this attempt's time bound; retry the saved job.")
            params = {"JobId": job_id, "MaxResults": 1000}
            if next_token is not None:
                params["NextToken"] = next_token
            response = _textract_call(self.client, "get_document_analysis", **params)
            status = response.get("JobStatus")
            if status == "IN_PROGRESS" and not pages and next_token is None:
                return {"jobId": job_id, "status": "PENDING"}
            if status != "SUCCEEDED" or response.get("Warnings"):
                raise media.MediaError("OCR_INCOMPLETE", "OCR failed, remains incomplete or has page warnings; no partial result was accepted.")
            page_count = response.get("DocumentMetadata", {}).get("Pages", 0)
            if type(page_count) is not int or not 1 <= page_count <= media.MAX_PAGES:
                raise media.MediaError("DOCUMENT_LIMIT", "OCR document exceeds the supported page bound.")
            if (not isinstance(page_dimensions, dict)
                    or any(type(number) is not int for number in page_dimensions)
                    or set(page_dimensions) != set(range(1, page_count + 1))):
                raise media.MediaError("OCR_INVALID_RESULT", "OCR page numbers/count disagree with registered rendered page dimensions.")
            if expected_pages is not None and expected_pages != page_count:
                raise media.MediaError("OCR_INVALID_RESULT", "OCR page count changed during collection.")
            expected_pages = page_count
            for number in range(1, page_count + 1):
                dimensions = page_dimensions.get(number) if isinstance(page_dimensions, dict) else None
                if not isinstance(dimensions, (list, tuple)) or len(dimensions) != 2 or any(type(size) is not int or size <= 0 for size in dimensions) or dimensions[0] * dimensions[1] > media.MAX_PIXELS:
                    raise media.MediaError("OCR_DIMENSIONS_REQUIRED", "Registered rendered page dimensions are required to map OCR coordinates.")
                pages.setdefault(number, {"pageNumber": number, "width": dimensions[0], "height": dimensions[1], "lines": []})
            for block in response.get("Blocks", []):
                identity = block.get("Id")
                if not identity or identity in block_ids or len(block_ids) >= 20000:
                    raise media.MediaError("OCR_INVALID_RESULT", "OCR returned duplicate, missing or excessive block identities.")
                block_ids.add(identity)
                blocks[identity] = block
                if block.get("BlockType") != "LINE":
                    continue
                number, text = block.get("Page"), block.get("Text", "")
                box, confidence = block.get("Geometry", {}).get("BoundingBox", {}), block.get("Confidence", 0)
                if number not in pages or not isinstance(text, str) or any(
                        type(box.get(key)) not in (float, int) or not math.isfinite(box[key]) or not 0 <= box[key] <= 1
                        for key in ("Left", "Top", "Width", "Height")):
                    raise media.MediaError("OCR_INVALID_RESULT", "OCR returned invalid line coordinates or page identity.")
                if type(confidence) not in (float, int) or not math.isfinite(confidence) or not 0 <= confidence <= 100:
                    raise media.MediaError("OCR_INVALID_RESULT", "OCR returned invalid confidence.")
                if box["Left"] + box["Width"] > 1.000001 or box["Top"] + box["Height"] > 1.000001:
                    raise media.MediaError("OCR_INVALID_RESULT", "OCR line exceeds its normalized page canvas.")
                text_size += len(text)
                if text_size > media.MAX_TEXT:
                    raise media.MediaError("DOCUMENT_LIMIT", "OCR text exceeds 64,000 characters.")
                pages[number]["lines"].append({"text": text, "blockId": identity, "confidencePercent": confidence,
                    "boundingBox": {name.lower(): box[name] * pages[number]["width" if name in {"Left", "Width"} else "height"] for name in ("Left", "Top", "Width", "Height")}})
            next_token = response.get("NextToken")
            if not next_token:
                break
            if next_token in seen_tokens:
                raise media.MediaError("OCR_INVALID_RESULT", "OCR repeated a pagination token; no partial result was accepted.")
            seen_tokens.add(next_token)
        else:
            raise media.MediaError("DOCUMENT_LIMIT", "OCR pagination exceeds the bounded collection limit.")
        ordered = [pages[number] for number in sorted(pages)]
        _ocr_relationship_lines(blocks, pages)
        for page in ordered:
            page["text"] = "\n".join(line["text"] for line in page["lines"])
        text = "\n\n".join(page["text"] for page in ordered)
        if len(text) > media.MAX_TEXT:
            raise media.MediaError("DOCUMENT_LIMIT", "OCR text including layout separators exceeds its bound.")
        if not text.strip():
            raise media.MediaError("NO_DOCUMENT_TEXT", "No readable OCR text; use clearer originals or manual review.")
        return {"provider": "AWS_TEXTRACT", "rawText": text, "pages": ordered, "sourceSha256": digest,
            "notice": "AWS OCR, not document authentication. Coordinates use supplied registered render dimensions; SHA-256 is supplied registered lineage. All candidates require human review."}


def _ocr_relationship_lines(blocks, pages):
    """Preserve printed form pairs/table rows; never infer missing values from the CRM."""
    def related(block, kind):
        ids = [identity for rel in block.get("Relationships", []) if rel.get("Type") == kind for identity in rel.get("Ids", [])]
        if len(ids) > 2000 or any(identity not in blocks for identity in ids):
            raise media.MediaError("OCR_INVALID_RESULT", "OCR has missing or excessive relationship references.")
        return [blocks[identity] for identity in ids]

    def words(block):
        return " ".join(child.get("Text", "") for child in related(block, "CHILD") if child.get("BlockType") == "WORD")

    def line(text, items):
        page = items[0].get("Page")
        if page not in pages or any(item.get("Page") != page for item in items):
            raise media.MediaError("OCR_INVALID_RESULT", "OCR relationship crosses page bounds.")
        boxes, scores = [], []
        for item in items:
            box = item.get("Geometry", {}).get("BoundingBox", {})
            score = item.get("Confidence")
            if (type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 100
                    or any(type(box.get(k)) not in (int, float) or not math.isfinite(box[k]) or not 0 <= box[k] <= 1 for k in ("Left", "Top", "Width", "Height"))
                    or box["Left"] + box["Width"] > 1.000001 or box["Top"] + box["Height"] > 1.000001):
                raise media.MediaError("OCR_INVALID_RESULT", "OCR relationship has invalid geometry/confidence.")
            boxes.append(box)
            scores.append(score)
        left, top = min(b["Left"] for b in boxes), min(b["Top"] for b in boxes)
        right, bottom = max(b["Left"] + b["Width"] for b in boxes), max(b["Top"] + b["Height"] for b in boxes)
        canvas = pages[page]
        return {"text": text, "confidencePercent": min(scores), "sourceBlockIds": [b["Id"] for b in items],
                "boundingBox": {"left": left * canvas["width"], "top": top * canvas["height"],
                                "width": (right-left) * canvas["width"], "height": (bottom-top) * canvas["height"]}}

    for block in blocks.values():
        if block.get("BlockType") == "KEY_VALUE_SET" and "KEY" in block.get("EntityTypes", []):
            key = words(block).strip().rstrip(":")
            for value in related(block, "VALUE"):
                text = words(value).strip()
                if key and text:
                    if len(key + text) > 1000:
                        raise media.MediaError("DOCUMENT_LIMIT", "OCR form field exceeds its bound.")
                    mapped = line(key + ": " + text, [block, value])
                    pages[block["Page"]].setdefault("formLines", []).append(mapped)
        if block.get("BlockType") == "TABLE":
            rows = {}
            for cell in related(block, "CHILD"):
                if cell.get("BlockType") == "CELL":
                    rows.setdefault(cell.get("RowIndex"), []).append(cell)
            for cells in rows.values():
                cells.sort(key=lambda c: c.get("ColumnIndex", 0))
                text = " ".join(words(c) for c in cells)
                if text:
                    if len(text) > 2000:
                        raise media.MediaError("DOCUMENT_LIMIT", "OCR table row exceeds its bound.")
                    mapped = line(text, cells)
                    # Retain column relationships: an earnings total is not the
                    # deduction in the next cell of the same printed row.
                    mapped["tableId"] = block["Id"]
                    mapped["cells"] = [{"column": cell.get("ColumnIndex"), "text": words(cell)} for cell in cells]
                    pages[cells[0]["Page"]].setdefault("tableLines", []).append(mapped)


class TranscribeAudio:
    """Processing keys MUST be immutable by IAM/bucket policy until completion.

    Transcribe MediaFileUri has no S3 VersionId field. Version preflight detects
    existing changes but cannot prevent concurrent replacement; production wiring
    must enforce immutable processing keys. Output event registration must bind
    this saved job to the exact output version before collect is called.
    """
    def __init__(self, input_bucket, output_bucket, kms_key_arn, *, language_code="en-GB", client=None, s3_client=None):
        self.input_bucket, self.output_bucket = _bucket(input_bucket), _bucket(output_bucket)
        self.kms_key = require_sg_arn(kms_key_arn, "kms", "key/")
        if language_code not in {"en-US", "en-GB"}:
            raise CloudConfigurationError("Choose a reviewed English transcription language.")
        self.language = language_code
        self.client = client if client is not None else make_client("transcribe")
        self.s3 = s3_client if s3_client is not None else make_client("s3")

    def plan_start(self, job_key, key, version, source_sha256, *, duration_seconds, media_format="wav"):
        key, version, digest = _key(key), _version(version), _digest(source_sha256)
        if type(duration_seconds) not in (float, int) or not math.isfinite(duration_seconds) or not 0 < duration_seconds <= media.MAX_AUDIO_SECONDS:
            raise media.MediaError("AUDIO_LIMIT", "Registered measured audio duration must be within ten minutes.")
        if not key.startswith("processing/" + digest + "/") or re.search(r"[^A-Za-z0-9_./-]", key):
            raise CloudConfigurationError("Transcribe requires a registered content-addressed processing key.")
        if media_format not in {"wav", "mp3", "mp4", "flac", "ogg", "amr", "webm", "m4a"}:
            raise CloudConfigurationError("Unsupported registered Transcribe media format.")
        token = _token("transcribe", job_key, self.input_bucket, key, version, digest,
            self.output_bucket, self.kms_key, self.language, media_format)
        name, output_key = "crm-" + token, "transcripts/" + token + ".json"
        return {"TranscriptionJobName": name, "LanguageCode": self.language, "MediaFormat": media_format,
            "Media": {"MediaFileUri": "s3://" + self.input_bucket + "/" + key}, "OutputBucketName": self.output_bucket,
            "OutputKey": output_key, "OutputEncryptionKMSKeyId": self.kms_key, "Settings": {"ShowSpeakerLabels": False}}

    def start(self, job_key, key, version, source_sha256, *, duration_seconds, media_format="wav"):
        request = self.plan_start(job_key, key, version, source_sha256, duration_seconds=duration_seconds, media_format=media_format)
        exact = _call(self.s3, "head_object", Bucket=self.input_bucket, Key=key, VersionId=version)
        latest = _call(self.s3, "head_object", Bucket=self.input_bucket, Key=key)
        if exact.get("VersionId") != version or latest.get("VersionId") != version:
            raise media.MediaError("STALE_MEDIA_SOURCE", "Registered processing version is no longer the current immutable input.")
        name, output_key, digest = request["TranscriptionJobName"], request["OutputKey"], source_sha256
        response = _call(self.client, "start_transcription_job", **request)
        started = response.get("TranscriptionJob")
        if (not isinstance(started, dict) or started.get("TranscriptionJobName") != name
                or started.get("TranscriptionJobStatus") not in {"QUEUED", "IN_PROGRESS", "COMPLETED", "FAILED"}):
            raise CloudProviderError("PROVIDER_OUTCOME_UNKNOWN", "Transcription start returned an invalid job binding or state; reconcile the saved job identity before retrying.")
        if started["TranscriptionJobStatus"] == "FAILED":
            raise media.MediaError("TRANSCRIPTION_FAILED", "Transcription start reported failure; inspect saved job state or use manual review.")
        return {"jobId": name, "status": "PENDING", "sourceSha256": digest, "sourceVersion": version,
            "sourceBucket": self.input_bucket, "sourceKey": key,
            "outputBucket": self.output_bucket, "outputKey": output_key}

    def describe_bound(self, request):
        """Reconcile a precommitted request. Only explicit not-found permits identical retry."""
        try:
            response = self.client.get_transcription_job(TranscriptionJobName=request["TranscriptionJobName"])["TranscriptionJob"]
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code")
            message = error.response.get("Error", {}).get("Message", "").lower()
            if code == "BadRequestException" and ("not found" in message or "couldn't be found" in message):
                return "ABSENT"
            raise CloudProviderError("PROVIDER_REQUEST_FAILED", "Provider status unavailable; saved identity retained.") from None
        except BotoCoreError:
            raise CloudProviderError("PROVIDER_OUTCOME_UNKNOWN", "Provider status unavailable; saved identity retained.") from None
        if any(response.get(k) != request[k] for k in ("TranscriptionJobName", "LanguageCode", "MediaFormat", "Media")):
            raise media.MediaError("TRANSCRIPT_BINDING_MISMATCH", "Provider job does not match the registered input.")
        state = response.get("TranscriptionJobStatus")
        if state not in {"QUEUED", "IN_PROGRESS", "COMPLETED", "FAILED"}:
            raise CloudProviderError("PROVIDER_OUTCOME_UNKNOWN", "Provider returned an unrecognised state.")
        if state == "COMPLETED":
            from urllib.parse import urlsplit, unquote
            uri = urlsplit(response.get("Transcript", {}).get("TranscriptFileUri", ""))
            path = unquote(uri.path)
            bucket, key = request["OutputBucketName"], request["OutputKey"]
            valid = (uri.scheme == "s3" and uri.netloc == bucket and path == "/" + key) or (
                uri.scheme == "https" and ((uri.netloc == f"s3.ap-southeast-1.amazonaws.com" and path == f"/{bucket}/{key}")
                or (uri.netloc == f"{bucket}.s3.ap-southeast-1.amazonaws.com" and path == "/" + key)))
            if not valid:
                raise media.MediaError("TRANSCRIPT_BINDING_MISMATCH", "Provider output does not match the registered location.")
        return state

    def status(self, job_id):
        if not isinstance(job_id, str) or not re.fullmatch(r"crm-[a-f0-9]{64}", job_id):
            raise CloudConfigurationError("Expected a saved stable transcription job identity.")
        response = _call(self.client, "get_transcription_job", TranscriptionJobName=job_id)["TranscriptionJob"]
        if response.get("TranscriptionJobName") != job_id:
            raise media.MediaError("TRANSCRIPT_INVALID_RESULT", "Provider returned a different job identity.")
        state = response.get("TranscriptionJobStatus")
        if state in {"QUEUED", "IN_PROGRESS"}:
            return {"jobId": job_id, "status": "PENDING"}
        if state != "COMPLETED":
            raise media.MediaError("TRANSCRIPTION_FAILED", "Transcription failed; inspect saved job state and retry or use manual review.")
        return {"jobId": job_id, "status": "COMPLETED"}

    def collect(self, job_id, output_key, output_version, source_sha256, *, duration_seconds=None):
        digest, version = _digest(source_sha256), _version(output_version)
        if not isinstance(job_id, str) or not re.fullmatch(r"crm-[a-f0-9]{64}", job_id) or output_key != "transcripts/" + job_id.removeprefix("crm-") + ".json":
            raise CloudConfigurationError("Transcript output key does not match the saved job.")
        state = self.status(job_id)
        if state["status"] != "COMPLETED":
            return state
        response = _call(self.s3, "get_object", Bucket=self.output_bucket, Key=output_key, VersionId=version,
                         ExpectedBucketOwner=self.kms_key.split(":")[4])
        body = response["Body"]
        try:
            size = response.get("ContentLength")
            if (type(size) is not int or not 0 < size <= 1_000_000
                    or response.get("VersionId") != version
                    or response.get("ServerSideEncryption") != "aws:kms" or response.get("SSEKMSKeyId") != self.kms_key):
                raise media.MediaError("TRANSCRIPT_INVALID_RESULT", "Transcript version or bounded positive declared size is invalid.")
            data = bytearray()
            # Read one byte beyond the declaration to prove EOF rather than
            # accepting a valid JSON prefix of an incomplete/oversized stream.
            while len(data) <= size:
                part = body.read(min(65536, size + 1 - len(data)))
                if not part:
                    break
                data.extend(part)
            if len(data) != size:
                raise media.MediaError("TRANSCRIPT_INVALID_RESULT", "Transcript bytes disagree with the declared size.")
        except (BotoCoreError, OSError):
            raise CloudProviderError("TRANSCRIPT_READ_FAILED", "Registered transcript could not be read completely; retry its exact version.") from None
        finally:
            body.close()
        try:
            value = json.loads(data)
            if value.get("jobName") != job_id or value.get("status") != "COMPLETED":
                raise ValueError()
            text = value["results"]["transcripts"][0]["transcript"]
            if not isinstance(text, str) or not text.strip() or len(text) > 32000:
                raise ValueError()
        except (ValueError, KeyError, TypeError, IndexError, AttributeError):
            raise media.MediaError("TRANSCRIPT_INVALID_RESULT", "Transcript JSON was invalid, empty, oversized or belonged to another job.") from None
        from ..audio_timings import native_segments
        segments = native_segments(value["results"], text, duration_seconds) if duration_seconds is not None else []
        return {"provider": "AWS_TRANSCRIBE", "transcribedText": text, "transcriptSegments": segments,
            "language": self.language, "model": "AWS_TRANSCRIBE", "sourceSha256": digest,
            "notice": "AWS speech recognition requires Agent review. No verified speaker identification; SHA-256 is supplied registered lineage. Output is bound to the registered S3 version."}
