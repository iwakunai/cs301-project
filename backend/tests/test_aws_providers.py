"""AWS service-shape contracts via Stubber: no network, credentials or inference."""
import io
import json

import boto3
from botocore.response import StreamingBody
from botocore.stub import Stubber
import pytest

from app import ai, media
from app.aws.providers import BedrockProposals, CloudProviderError, TextractDocuments, TranscribeAudio, _token
from app.aws.common import CloudConfigurationError


DIGEST = "a" * 64
MODEL = "arn:aws:bedrock:ap-southeast-1::foundation-model/amazon.nova-lite-v1:0"
TOPIC = "arn:aws:sns:ap-southeast-1:123456789012:textract-results"
ROLE = "arn:aws:iam::123456789012:role/TextractNotifications"
KMS = "arn:aws:kms:ap-southeast-1:123456789012:key/00000000-0000-0000-0000-000000000000"
KEY = "processing/" + DIGEST + "/meeting.wav"


def client(service):
    return boto3.client(service, region_name="ap-southeast-1", aws_access_key_id="testing",
        aws_secret_access_key="testing")


def grouped(**changes):
    value = {name: [] for name in ai.GroupedExtraction.model_fields}
    return {**value, **changes}


def converse_response(text, reason="end_turn"):
    return {"output": {"message": {"role": "assistant", "content": [{"text": text}]}},
        "stopReason": reason, "usage": {"inputTokens": 10, "outputTokens": 10, "totalTokens": 20},
        "metrics": {"latencyMs": 1}}


def test_bedrock_reuses_masking_grounding_dates_and_never_approves():
    sdk = client("bedrock-runtime")
    provider = BedrockProposals(MODEL, [MODEL], client=sdk)
    source = {"rawContent": "Client: My name is Amelia.\nAgent: I'll send the report by December 21, 2026."}
    masked = ai.minimize(source["rawContent"], {"firstName": "Amelia"})
    quote = "I'll send the report by December 21, 2026."
    params = {"modelId": MODEL, "system": [{"text": ai.EXTRACTION_INSTRUCTIONS}],
        "messages": [{"role": "user", "content": [{"text": json.dumps(ai.extraction_input(masked))}]}],
        "inferenceConfig": {"maxTokens": 2400, "temperature": 0}}
    with Stubber(sdk) as stub:
        stub.add_response("converse", converse_response(json.dumps(grouped(agentCommitments=[quote],
            summaryStatements=[{"text": "A report was promised by December 21, 2026.", "evidenceQuotes": [quote]}]))), params)
        result = provider.propose(source, {"firstName": "Amelia"})
        stub.assert_no_pending_responses()
    assert result["provider"] == "BEDROCK_CONVERSE"
    assert result["structuredFacts"][0]["speaker"] == "AGENT"
    assert result["proposedFollowUpTasks"] == [] and result["proposedClientFields"] == {}
    assert result["proposedUndatedTasks"][0]["suggestedDueDate"] == "2026-12-21"
    assert "complete anonymization" in result["maskingNotice"]
    assert result["summaryStatus"] == "READY"
    assert result["summaryStatements"][0]["sourceFactIds"] == [result["structuredFacts"][0]["factId"]]


def test_bedrock_plain_transcription_cannot_gain_speaker_identity_from_model():
    sdk = client("bedrock-runtime")
    quote = "I'll send the report by December 21, 2026."
    with Stubber(sdk) as stub:
        stub.add_response("converse", converse_response(json.dumps(grouped(agentCommitments=[quote]))))
        result = BedrockProposals(MODEL, [MODEL], client=sdk).propose({"transcribedText": quote}, {})
    assert result["structuredFacts"][0]["speaker"] == "UNKNOWN"
    assert result["structuredFacts"][0]["category"] == "UNATTRIBUTED_COMMITMENT"
    assert result["proposedFollowUpTasks"] == []


def test_bedrock_two_stages_share_indexed_extraction_and_synthesis_messages():
    sdk = client("bedrock-runtime")
    quote = "Please send a recent bill with the new address."
    extraction = grouped(requests=["sentence-0"])
    grounded = ai.assemble_output(extraction, quote, MODEL)
    messages = ai.synthesis_messages(grounded, quote)
    synthesis_params = {"modelId": MODEL,
        "system": [{"text": messages[0]["content"] + "\nOutput schema: " + json.dumps(ai.synthesis_schema(grounded, quote))}],
        "messages": [{"role": message["role"], "content": [{"text": message["content"]}]} for message in messages[1:]],
        "inferenceConfig": {"maxTokens": 900, "temperature": 0}}
    with Stubber(sdk) as stub:
        stub.add_response("converse", converse_response(json.dumps(extraction)), {
            "modelId": MODEL, "system": [{"text": ai.EXTRACTION_INSTRUCTIONS}],
            "messages": [{"role": "user", "content": [{"text": json.dumps(ai.extraction_input(quote))}]}],
            "inferenceConfig": {"maxTokens": 2400, "temperature": 0}})
        stub.add_response("converse", converse_response(json.dumps({"summaryStatements": [
            {"sourceFactIds": ["F1"], "text": "A recent address bill was requested."}]})), synthesis_params)
        result = BedrockProposals(MODEL, [MODEL], client=sdk).propose({"rawContent": quote}, {})
        stub.assert_no_pending_responses()
    assert result["summaryStatus"] == "READY"
    assert result["proposedSummary"] == "A recent address bill was requested."
    assert result["sourceEvidenceQuotes"] == [quote]
    assert not result["proposedFollowUpTasks"]


def test_bedrock_unsupported_synthesis_uses_labelled_source_draft_without_extra_provider_calls():
    sdk = client("bedrock-runtime")
    quote = "Please send an updated bill."
    with Stubber(sdk) as stub:
        stub.add_response("converse", converse_response(json.dumps(grouped(requests=[quote],
            summaryStatements=[{"text": "A bill was approved for 2027.", "evidenceQuotes": [quote]}]))))
        result = BedrockProposals(MODEL, [MODEL], client=sdk).propose({"rawContent": quote}, {})
        stub.assert_no_pending_responses()
    assert result["summaryStatus"] == "READY" and result["proposedSummary"] == "A recent bill was requested."
    assert result["aiDiagnostics"]["summaryMethod"] == "SOURCE_BASED_DRAFT"
    assert result["sourceEvidenceQuotes"] == [quote] and result["proposedUndatedTasks"]


def test_bedrock_rejects_tool_output_and_oversized_input_without_call():
    sdk = client("bedrock-runtime")
    provider = BedrockProposals(MODEL, [MODEL], client=sdk)
    with Stubber(sdk) as stub:
        response = converse_response("{}")
        response["output"]["message"]["content"] = [{"toolUse": {"toolUseId": "tool1", "name": "unsafe", "input": {}}}]
        stub.add_response("converse", response)
        with pytest.raises(ai.AIError, match="unsupported"):
            provider.propose({"rawContent": "Source text"}, {})
        with pytest.raises(ai.AIError, match="12,000"):
            provider.propose({"rawContent": "x" * 12001}, {})
        stub.assert_no_pending_responses()


@pytest.mark.parametrize("bad", ["us.amazon.nova-lite-v1:0",
    "arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-lite-v1:0",
    "arn:aws:bedrock:ap-southeast-1:123456789012:inference-profile/global.model",
    "arn:aws:bedrock:ap-southeast-1:123456789012:inference-profile/us.amazon.nova-pro-v1:0",
    "arn:aws:bedrock:ap-southeast-2:123456789012:inference-profile/apac.amazon.nova-pro-v1:0"])
def test_bedrock_disallows_non_apac_profiles_and_unreviewed_models(bad):
    with pytest.raises(CloudConfigurationError):
        BedrockProposals(bad, [bad], client=object())
    with pytest.raises(CloudConfigurationError):
        BedrockProposals(MODEL, [], client=object())


def test_nova_profile_requests_use_temperature_zero_and_accept_fenced_json():
    from app.aws.providers import APPROVED_BEDROCK_MODELS, NOVA_PRO_APAC
    assert APPROVED_BEDROCK_MODELS == {NOVA_PRO_APAC}
    sdk = client("bedrock-runtime")
    quote = "Please send a recent bill with the new address."
    extraction = grouped(requests=["sentence-0"])
    grounded = ai.assemble_output(extraction, quote, NOVA_PRO_APAC)
    messages = ai.synthesis_messages(grounded, quote)
    fenced = lambda value: "```json\n" + json.dumps(value, indent=2) + "\n```"
    with Stubber(sdk) as stub:
        stub.add_response("converse", converse_response(fenced(extraction)), {
            "modelId": NOVA_PRO_APAC, "system": [{"text": ai.EXTRACTION_INSTRUCTIONS}],
            "messages": [{"role": "user", "content": [{"text": json.dumps(ai.extraction_input(quote))}]}],
            "inferenceConfig": {"maxTokens": 2400, "temperature": 0}})
        stub.add_response("converse", converse_response(fenced({"summaryStatements": [
            {"sourceFactIds": ["F1"], "text": "A recent address bill was requested."}]})), {
            "modelId": NOVA_PRO_APAC,
            "system": [{"text": messages[0]["content"] + "\nOutput schema: " + json.dumps(ai.synthesis_schema(grounded, quote))}],
            "messages": [{"role": m["role"], "content": [{"text": m["content"]}]} for m in messages[1:]],
            "inferenceConfig": {"maxTokens": 900, "temperature": 0}})
        result = BedrockProposals(NOVA_PRO_APAC, APPROVED_BEDROCK_MODELS, client=sdk).propose({"rawContent": quote}, {})
        stub.assert_no_pending_responses()
    assert result["summaryStatus"] == "READY" and result["model"] == NOVA_PRO_APAC


@pytest.mark.parametrize("answer", ["```json\n{\"a\": 1}\n``` trailing", "before ```json\n{\"a\": 1}\n```", "```json\nnot json\n```", "not json"])
def test_only_one_fence_around_the_whole_answer_is_removed(answer):
    from app.aws.providers import _model_json
    with pytest.raises(ValueError):
        _model_json(answer)


@pytest.mark.parametrize("answer", ['{"a": 1}', '```json\n{"a": 1}\n```', '```\n{"a": 1}\n```', '  ```json\n{"a": 1}```\n'])
def test_plain_and_fenced_answers_parse(answer):
    from app.aws.providers import _model_json
    assert _model_json(answer) == {"a": 1}


@pytest.mark.parametrize("text", ["4111-1111-1111-1111", "4111 1111 1111 1111", "4111111111111111", "card4111111111111111",
                                  "4111111111111111ref", "3782 822463 10005"])
def test_card_numbers_never_reach_the_model(text):
    masked, mapping = ai.minimize_mapped(f"Client gave {text} on the call.", {})
    assert "[CARD]" in masked and "1111" not in masked and "10005" not in masked
    assert len(mapping) == len(masked)


def test_card_masking_leaves_dates_and_short_numbers_alone():
    text = "Due 2026-12-14 2026-12-15 and invoice 1234."
    assert ai.minimize(text, {}) == text


def test_bedrock_model_pattern_matches_the_tofu_validation():
    # tofu/workloads/variables.tofu bedrock_model_arn allows "_" too; an ARN the plan accepts must start.
    underscored = "arn:aws:bedrock:ap-southeast-1::foundation-model/vendor.model_name-v1:0"
    assert BedrockProposals(underscored, [underscored], client=object()).model == underscored


@pytest.mark.parametrize("error_code,code", [
    ("ThrottlingException", "AI_TRANSPORT"), ("ServiceUnavailableException", "AI_TRANSPORT"),
    ("ModelNotReadyException", "AI_TRANSPORT"), ("InternalServerException", "AI_TRANSPORT"),
    ("ServiceQuotaExceededException", "AI_TRANSPORT"), ("ModelTimeoutException", "AI_TIMEOUT"),
    ("AccessDeniedException", "AI_PROVIDER_REJECTED"), ("ValidationException", "AI_PROVIDER_REJECTED"),
    ("ResourceNotFoundException", "AI_PROVIDER_REJECTED"), ("ModelErrorException", "AI_PROVIDER_REJECTED")])
def test_bedrock_extraction_errors_become_ai_codes_with_fixed_text(error_code, code):
    sdk = client("bedrock-runtime")
    with Stubber(sdk) as stub:
        stub.add_client_error("converse", service_error_code=error_code, service_message="Original text.")
        with pytest.raises(ai.AIError) as error:
            BedrockProposals(MODEL, [MODEL], client=sdk).propose({"rawContent": "Original text."}, {})
        stub.assert_no_pending_responses()
    assert error.value.code == code
    assert "Original text" not in error.value.message and "reconcile" not in error.value.message


def test_bedrock_read_timeout_is_ai_timeout():
    from botocore.exceptions import ReadTimeoutError

    class Slow:
        def converse(self, **params):
            raise ReadTimeoutError(endpoint_url="https://bedrock-runtime.ap-southeast-1.amazonaws.com")
    with pytest.raises(ai.AIError) as error:
        BedrockProposals(MODEL, [MODEL], client=Slow()).propose({"rawContent": "Original text."}, {})
    assert error.value.code == "AI_TIMEOUT"


@pytest.mark.parametrize("text,reason,code", [
    (json.dumps(grouped(requests=["Invented quote"])), "end_turn", "AI_INVALID_OUTPUT"),
    ("{}", "max_tokens", "AI_INCOMPLETE_OUTPUT"),
    ("not json", "end_turn", "AI_INVALID_OUTPUT")])
def test_bedrock_fails_closed_for_ungrounded_truncated_and_invalid_output(text, reason, code):
    sdk = client("bedrock-runtime")
    with Stubber(sdk) as stub:
        stub.add_response("converse", converse_response(text, reason))
        with pytest.raises(ai.AIError) as error:
            BedrockProposals(MODEL, [MODEL], client=sdk).propose({"rawContent": "Original text."}, {})
    assert error.value.code == code


def textract(sdk):
    return TextractDocuments("crm-originals", TOPIC, ROLE, client=sdk)


def test_textract_start_is_version_pinned_and_replays_identical_token():
    sdk = client("textract")
    token = _token("textract", "job1", "crm-originals", "docs/a.pdf", "v1", DIGEST, TOPIC, ROLE)
    expected = {"DocumentLocation": {"S3Object": {"Bucket": "crm-originals", "Name": "docs/a.pdf", "Version": "v1"}},
        "FeatureTypes": ["FORMS", "TABLES"], "ClientRequestToken": token, "JobTag": token,
        "NotificationChannel": {"SNSTopicArn": TOPIC, "RoleArn": ROLE}}
    with Stubber(sdk) as stub:
        for _ in range(2):
            stub.add_response("start_document_analysis", {"JobId": "job-aws"}, expected)
        provider = textract(sdk)
        first = provider.start("job1", "docs/a.pdf", "v1", DIGEST)
        assert provider.start("job1", "docs/a.pdf", "v1", DIGEST) == first
        assert first["sourceVersion"] == "v1"
        stub.assert_no_pending_responses()


@pytest.mark.parametrize("response", [{}, {"JobId": "invalid/job"}, {"JobId": "x" * 65}])
def test_textract_start_invalid_job_identity_is_unknown_without_retry(response):
    sdk = client("textract")
    with Stubber(sdk) as stub:
        stub.add_response("start_document_analysis", response)
        with pytest.raises(CloudProviderError) as error:
            textract(sdk).start("job1", "docs/a.pdf", "v1", DIGEST)
        assert error.value.code == "PROVIDER_OUTCOME_UNKNOWN"
        stub.assert_no_pending_responses()


def test_textract_empty_start_identity_is_unknown(monkeypatch):
    sdk = client("textract")
    # Stubber enforces the response's minimum length, so simulate this malformed
    # wire response at the client method boundary instead.
    monkeypatch.setattr(sdk, "start_document_analysis", lambda **kwargs: {"JobId": ""})
    with pytest.raises(CloudProviderError) as error:
        textract(sdk).start("job1", "docs/a.pdf", "v1", DIGEST)
    assert error.value.code == "PROVIDER_OUTCOME_UNKNOWN"


def line(identity, text, page=1):
    return {"Id": identity, "BlockType": "LINE", "Page": page, "Text": text, "Confidence": 95,
        "Geometry": {"BoundingBox": {"Left": .1, "Top": .2, "Width": .5, "Height": .05}}}


def ocr_result(blocks, **changes):
    return {"JobStatus": "SUCCEEDED", "DocumentMetadata": {"Pages": 2}, "Blocks": blocks, **changes}


def test_textract_collects_all_pagination_and_coordinates_feed_existing_mapping():
    sdk = client("textract")
    with Stubber(sdk) as stub:
        stub.add_response("get_document_analysis", ocr_result([line("L1", "First name: Amelia")], NextToken="page2"),
            {"JobId": "job-aws", "MaxResults": 1000})
        stub.add_response("get_document_analysis", ocr_result([line("L2", "Address: 1 Demo Street", 2)]),
            {"JobId": "job-aws", "MaxResults": 1000, "NextToken": "page2"})
        result = textract(sdk).collect("job-aws", DIGEST, page_dimensions={1: (1000, 2000), 2: (1000, 2000)})
        stub.assert_no_pending_responses()
    assert len(result["pages"]) == 2 and result["sourceSha256"] == DIGEST
    assert result["pages"][0]["lines"][0]["boundingBox"] == {"left": 100, "top": 400, "width": 500, "height": 100}
    mapped = media.mapped_candidates(result, {}, {"sha256": DIGEST, "acceptedVersion": 1})
    assert [item["fieldKey"] for item in mapped] == ["firstName", "address"]
    assert all(item["disposition"] == "PENDING_REVIEW" for item in mapped)


@pytest.mark.parametrize("response", [
    {"JobStatus": "FAILED"}, {"JobStatus": "PARTIAL_SUCCESS"},
    ocr_result([], Warnings=[{"ErrorCode": "PARTIAL", "Pages": [2]}])])
def test_textract_never_accepts_failed_or_partial_outputs(response):
    sdk = client("textract")
    with Stubber(sdk) as stub:
        stub.add_response("get_document_analysis", response)
        with pytest.raises(media.MediaError, match="partial result"):
            textract(sdk).collect("job-aws", DIGEST, page_dimensions={1: (1000, 2000), 2: (1000, 2000)})


def test_textract_repeated_pagination_token_and_missing_versions_are_rejected():
    sdk = client("textract")
    with Stubber(sdk) as stub:
        stub.add_response("get_document_analysis", ocr_result([line("L1", "one")], NextToken="repeat"))
        stub.add_response("get_document_analysis", ocr_result([line("L2", "two")], NextToken="repeat"))
        with pytest.raises(media.MediaError, match="pagination"):
            textract(sdk).collect("job-aws", DIGEST, page_dimensions={1: (1000, 2000), 2: (1000, 2000)})
    with pytest.raises(CloudConfigurationError):
        textract(sdk).start("job1", "doc", "null", DIGEST)


def test_textract_pending_returns_without_waiting():
    sdk = client("textract")
    with Stubber(sdk) as stub:
        stub.add_response("get_document_analysis", {"JobStatus": "IN_PROGRESS"})
        assert textract(sdk).collect("job-aws", DIGEST, page_dimensions={1: (1000, 2000), 2: (1000, 2000)})["status"] == "PENDING"


def test_textract_requires_measured_dimensions_and_rejects_out_of_page_boxes():
    sdk = client("textract")
    with Stubber(sdk) as stub:
        stub.add_response("get_document_analysis", ocr_result([line("L1", "First name: Amelia")]))
        with pytest.raises(media.MediaError, match="dimensions"):
            textract(sdk).collect("job-aws", DIGEST, page_dimensions={})
    invalid = line("L2", "First name: Amelia")
    invalid["Geometry"]["BoundingBox"].update(Left=.9, Width=.5)
    with Stubber(sdk) as stub:
        stub.add_response("get_document_analysis", ocr_result([invalid]))
        with pytest.raises(media.MediaError, match="canvas"):
            textract(sdk).collect("job-aws", DIGEST, page_dimensions={1: (1000, 2000), 2: (1000, 2000)})


@pytest.mark.parametrize("dimensions", [
    {1: (1000, 2000), 2: (1000, 2000)}, {2: (1000, 2000)}, {True: (1000, 2000)}])
def test_textract_cannot_accept_provider_omitting_or_renumbering_registered_pages(dimensions):
    sdk = client("textract")
    with Stubber(sdk) as stub:
        stub.add_response("get_document_analysis", ocr_result([line("L1", "First name: Amelia")], DocumentMetadata={"Pages": 1}))
        with pytest.raises(media.MediaError, match="page numbers/count"):
            textract(sdk).collect("job-aws", DIGEST, page_dimensions=dimensions)


def test_textract_page_count_must_remain_consistent_across_paginated_responses():
    sdk = client("textract")
    with Stubber(sdk) as stub:
        stub.add_response("get_document_analysis", ocr_result([line("L1", "First name: Amelia")], NextToken="next"))
        stub.add_response("get_document_analysis", ocr_result([line("L2", "Address: Demo")], DocumentMetadata={"Pages": 1}))
        with pytest.raises(media.MediaError, match="page numbers/count|page count changed"):
            textract(sdk).collect("job-aws", DIGEST, page_dimensions={1: (1000, 2000), 2: (1000, 2000)})


def transcribe(sdk, s3):
    return TranscribeAudio("crm-processing", "crm-transcripts", KMS, client=sdk, s3_client=s3)


def transcribe_params():
    token = _token("transcribe", "job1", "crm-processing", KEY, "v1", DIGEST,
        "crm-transcripts", KMS, "en-GB", "wav")
    name = "crm-" + token
    return {"TranscriptionJobName": name, "LanguageCode": "en-GB", "MediaFormat": "wav",
        "Media": {"MediaFileUri": "s3://crm-processing/" + KEY},
        "OutputBucketName": "crm-transcripts", "OutputKey": "transcripts/" + token + ".json",
        "OutputEncryptionKMSKeyId": KMS, "Settings": {"ShowSpeakerLabels": False}}


def stub_input(stub, latest="v1"):
    stub.add_response("head_object", {"VersionId": "v1"}, {"Bucket": "crm-processing", "Key": KEY, "VersionId": "v1"})
    stub.add_response("head_object", {"VersionId": latest}, {"Bucket": "crm-processing", "Key": KEY})


def test_transcribe_start_preserves_stable_binding_and_conflict_requires_repair():
    sdk, s3 = client("transcribe"), client("s3")
    params = transcribe_params()
    with Stubber(sdk) as jobs, Stubber(s3) as objects:
        stub_input(objects)
        jobs.add_response("start_transcription_job", {"TranscriptionJob": {
            "TranscriptionJobName": params["TranscriptionJobName"], "TranscriptionJobStatus": "IN_PROGRESS"}}, params)
        result = transcribe(sdk, s3).start("job1", KEY, "v1", DIGEST, duration_seconds=60)
        assert result["jobId"] == params["TranscriptionJobName"] and result["sourceVersion"] == "v1"
        stub_input(objects)
        jobs.add_client_error("start_transcription_job", service_error_code="ConflictException",
            service_message="PRIVATE provider text", expected_params=params)
        with pytest.raises(CloudProviderError) as error:
            transcribe(sdk, s3).start("job1", KEY, "v1", DIGEST, duration_seconds=60)
        assert error.value.code == "CONFLICT_RECONCILE_REQUIRED" and "PRIVATE" not in str(error.value)
        jobs.assert_no_pending_responses()


@pytest.mark.parametrize("response", [{}, {"TranscriptionJob": {}},
    {"TranscriptionJob": {"TranscriptionJobName": "other-job", "TranscriptionJobStatus": "IN_PROGRESS"}},
    {"TranscriptionJob": {"TranscriptionJobName": transcribe_params()["TranscriptionJobName"], "TranscriptionJobStatus": "UNRECOGNIZED"}}])
def test_transcribe_start_missing_or_mismatched_identity_is_unknown_without_retry(response):
    sdk, s3 = client("transcribe"), client("s3")
    with Stubber(sdk) as jobs, Stubber(s3) as objects:
        stub_input(objects)
        jobs.add_response("start_transcription_job", response, transcribe_params())
        with pytest.raises(CloudProviderError) as error:
            transcribe(sdk, s3).start("job1", KEY, "v1", DIGEST, duration_seconds=60)
        assert error.value.code == "PROVIDER_OUTCOME_UNKNOWN"
        assert "other-job" not in str(error.value)
        jobs.assert_no_pending_responses()


def test_transcribe_start_recognized_failure_is_not_reported_pending():
    sdk, s3 = client("transcribe"), client("s3")
    params = transcribe_params()
    with Stubber(sdk) as jobs, Stubber(s3) as objects:
        stub_input(objects)
        jobs.add_response("start_transcription_job", {"TranscriptionJob": {
            "TranscriptionJobName": params["TranscriptionJobName"], "TranscriptionJobStatus": "FAILED",
            "FailureReason": "PRIVATE provider details"}}, params)
        with pytest.raises(media.MediaError) as error:
            transcribe(sdk, s3).start("job1", KEY, "v1", DIGEST, duration_seconds=60)
        assert error.value.code == "TRANSCRIPTION_FAILED" and "PRIVATE" not in str(error.value)


def test_transcribe_stale_or_nonprocessing_inputs_cannot_start():
    sdk, s3 = client("transcribe"), client("s3")
    with Stubber(sdk), Stubber(s3) as objects:
        stub_input(objects, latest="changed")
        with pytest.raises(media.MediaError, match="version"):
            transcribe(sdk, s3).start("job1", KEY, "v1", DIGEST, duration_seconds=60)
    with pytest.raises(CloudConfigurationError):
        transcribe(sdk, s3).start("job1", "uploads/meeting.wav", "v1", DIGEST, duration_seconds=60)
    with pytest.raises(media.MediaError, match="ten minutes"):
        transcribe(sdk, s3).start("job1", KEY, "v1", DIGEST, duration_seconds=601)


def completed(job):
    return {"TranscriptionJob": {"TranscriptionJobName": job, "TranscriptionJobStatus": "COMPLETED",
        "Transcript": {"TranscriptFileUri": "https://untrusted.invalid/do-not-fetch"}}}


def output_object(job, **changes):
    data = json.dumps({"jobName": job, "status": "COMPLETED", "results": {
        "transcripts": [{"transcript": "I'll send the report by December 21, 2026."}]}, **changes}).encode()
    return {"Body": StreamingBody(io.BytesIO(data), len(data)), "ContentLength": len(data), "VersionId": "out-v1", "ServerSideEncryption": "aws:kms", "SSEKMSKeyId": KMS}


def test_transcribe_reads_only_registered_output_version_and_has_no_speaker_claim():
    sdk, s3 = client("transcribe"), client("s3")
    job = transcribe_params()["TranscriptionJobName"]
    key = transcribe_params()["OutputKey"]
    with Stubber(sdk) as jobs, Stubber(s3) as objects:
        jobs.add_response("get_transcription_job", completed(job), {"TranscriptionJobName": job})
        objects.add_response("get_object", output_object(job), {"Bucket": "crm-transcripts", "Key": key, "VersionId": "out-v1", "ExpectedBucketOwner": "123456789012"})
        result = transcribe(sdk, s3).collect(job, key, "out-v1", DIGEST)
        objects.assert_no_pending_responses()
    assert result["provider"] == "AWS_TRANSCRIBE" and result["sourceSha256"] == DIGEST
    assert result["transcriptSegments"] == [] and "No verified speaker" in result["notice"]


def test_transcribe_rejects_wrong_output_key_version_and_cross_job_json():
    sdk, s3 = client("transcribe"), client("s3")
    job, key = transcribe_params()["TranscriptionJobName"], transcribe_params()["OutputKey"]
    provider = transcribe(sdk, s3)
    with pytest.raises(CloudConfigurationError):
        provider.collect(job, "other-job.json", "out-v1", DIGEST)
    for response in (output_object(job, jobName="another-job"), {**output_object(job), "VersionId": "changed"}):
        with Stubber(sdk) as jobs, Stubber(s3) as objects:
            jobs.add_response("get_transcription_job", completed(job))
            objects.add_response("get_object", response)
            with pytest.raises(media.MediaError, match="Transcript"):
                provider.collect(job, key, "out-v1", DIGEST)


def test_transcribe_pending_does_not_read_output_and_failures_are_sanitized():
    sdk, s3 = client("transcribe"), client("s3")
    job, key = transcribe_params()["TranscriptionJobName"], transcribe_params()["OutputKey"]
    with Stubber(sdk) as jobs, Stubber(s3):
        jobs.add_response("get_transcription_job", {"TranscriptionJob": {
            "TranscriptionJobName": job, "TranscriptionJobStatus": "IN_PROGRESS"}})
        assert transcribe(sdk, s3).collect(job, key, "out-v1", DIGEST)["status"] == "PENDING"
        jobs.add_client_error("get_transcription_job", service_error_code="AccessDeniedException", service_message="PRIVATE")
        with pytest.raises(CloudProviderError) as error:
            transcribe(sdk, s3).status(job)
        assert "PRIVATE" not in str(error.value)


@pytest.mark.parametrize("declared_delta,stream_delta", [(100, 100), (100, 0), (-1, 0)])
def test_transcribe_valid_json_does_not_hide_truncated_or_extra_stream_bytes(declared_delta, stream_delta):
    sdk, s3 = client("transcribe"), client("s3")
    job, key = transcribe_params()["TranscriptionJobName"], transcribe_params()["OutputKey"]
    response = output_object(job)
    data = response["Body"].read()
    raw = io.BytesIO(data)
    response.update(Body=StreamingBody(raw, len(data) + stream_delta), ContentLength=len(data) + declared_delta)
    with Stubber(sdk) as jobs, Stubber(s3) as objects:
        jobs.add_response("get_transcription_job", completed(job))
        objects.add_response("get_object", response)
        with pytest.raises((media.MediaError, CloudProviderError)):
            transcribe(sdk, s3).collect(job, key, "out-v1", DIGEST)
    assert raw.closed


@pytest.mark.parametrize("declared_size", [0, 1_000_001])
def test_transcribe_rejects_invalid_declared_lengths_before_reading(declared_size):
    sdk, s3 = client("transcribe"), client("s3")
    job, key = transcribe_params()["TranscriptionJobName"], transcribe_params()["OutputKey"]
    response = output_object(job)
    response["ContentLength"] = declared_size
    with Stubber(sdk) as jobs, Stubber(s3) as objects:
        jobs.add_response("get_transcription_job", completed(job))
        objects.add_response("get_object", response)
        with pytest.raises(media.MediaError, match="declared size"):
            transcribe(sdk, s3).collect(job, key, "out-v1", DIGEST)
