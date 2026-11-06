"""Structured task drafting contracts; synthetic model replies, no inference."""
import copy
import json

import pytest
from botocore.stub import Stubber

from app import ai, ai_runtime
from app.aws.providers import BedrockProposals
from test_aws_providers import MODEL, client, converse_response, grouped


SOURCE = {"createdAt": "2026-11-06T08:00:00Z"}
MEETING = "client wants to meetup at 17 December , will bring address proof and proof of income as well"
TITLE = "Arrange meeting about address and income proof"
DESCRIPTION = "Follow up on the requested client meeting and the planned address and income documents. Confirm the arrangement with the client."


def task(quote=MEETING, **changes):
    return {"sourceSentenceId": "sentence-0", "sourceQuote": quote, "title": TITLE,
            "description": DESCRIPTION, "dueDate": "2026-12-17", **changes}


def assemble(note=MEETING, tasks=None, **categories):
    return ai.assemble_output(grouped(taskSuggestions=tasks if tasks is not None else [task()], **categories), note, "fixture", SOURCE)


def test_reported_note_prefills_model_title_description_and_supported_date():
    result = assemble(requests=["sentence-0"])
    suggestion, = result["proposedUndatedTasks"]
    assert (suggestion["title"], suggestion["description"], suggestion["suggestedDueDate"]) == (TITLE, DESCRIPTION, "2026-12-17")
    assert suggestion["sourceQuote"] == MEETING and suggestion["draftMethod"] == "MODEL"
    assert suggestion["speaker"] == "UNKNOWN" and suggestion["clarificationRequired"]
    assert suggestion["dateProvenance"]["needsAgentConfirmation"]
    assert not result["proposedFollowUpTasks"] and not result["proposedClientFields"]
    assert ai.extraction_input(MEETING, SOURCE)["sourceReferenceDate"] == "2026-11-06"
    assert len([issue for issue in result["reviewIssues"] if issue["kind"] == "TASK_UNCERTAINTY"]) == 2


def test_deadline_only_meeting_is_missing_in_old_gate_but_structured_draft_survives():
    note = "Next meeting on 10 November"
    assert not assemble(note, tasks=[], deadlines=["sentence-0"])["proposedUndatedTasks"]
    result = assemble(note, [task(note, title="Prepare for the next client meeting",
        description="Prepare for and attend the next meeting noted in the source.", dueDate="2026-11-10")], deadlines=["sentence-0"])
    suggestion, = result["proposedUndatedTasks"]
    assert suggestion["title"] == "Prepare for the next client meeting"
    assert suggestion["suggestedDueDate"] == "2026-11-10"


def test_restore_retains_generated_fields_and_restores_only_exact_original_evidence():
    original = "Client Alex wants to meetup at 17 December and bring address proof and proof of income."
    masked, mapping = ai.minimize_mapped(original, {"firstName": "Alex"})
    result = assemble(masked, [task(masked)])
    restored = ai.restore_original_quotes(result, original, masked, mapping)
    suggestion, = restored["proposedUndatedTasks"]
    assert suggestion["sourceQuote"] == original
    assert suggestion["title"] == TITLE and suggestion["description"] == DESCRIPTION
    # A summary-only pass through restoration must not erase task wording either.
    again = ai.restore_original_quotes(restored, original, masked, mapping)
    assert again["proposedUndatedTasks"][0]["description"] == DESCRIPTION


@pytest.mark.parametrize("changes", [
    {"sourceSentenceId": "sentence-99"}, {"sourceQuote": "Invented source passage"},
    {"title": "Approve the address and income"}, {"description": "Transfer 9000 dollars to the client."},
    {"description": "A confirmed meeting was booked with the client."},
    {"title": "x"}, {"description": "x" * 601}, {"unexpected": "field"},
])
def test_bad_model_task_is_omitted_without_discarding_valid_facts(changes):
    result = assemble(tasks=[task(**changes)], requests=["sentence-0"])
    assert result["structuredFacts"][0]["quote"] == MEETING
    assert not any(t.get("draftMethod") == "MODEL" for t in result["proposedUndatedTasks"])
    assert result["aiDiagnostics"]["taskDraftsRejected"] == 1


@pytest.mark.parametrize("note", [
    "No follow-up needed on 10 November.", "Cancel the meeting on 10 November.",
    "The statement is dated 10 November.", "The statement was received on 10 November.",
    "Client asked Agent not to call on 10 November.",
])
def test_model_cannot_turn_negative_completed_or_document_dates_into_new_tasks(note):
    result = assemble(note, [task(note, title="Review the statement", description="Review the statement with the client.", dueDate="2026-11-10")])
    assert not result["proposedUndatedTasks"]


@pytest.mark.parametrize("note,due", [
    (MEETING, "2027-12-17"), ("Maybe meet on 17 December", "2026-12-17"),
    ("Next meeting tomorrow", "2026-11-07"), ("Next meeting on 1 November", "2026-11-01"),
    ("Next meeting on 17 December. Actually, cancel that meeting.", "2026-12-17"),
])
def test_unsupported_ai_due_date_is_left_for_confirmation(note, due):
    quote = ai.extraction_input(note)["untrustedSourceSentences"][0]["text"]
    result = assemble(note, [task(quote, title="Review the proposed meeting", description="Review the meeting proposal and confirm the intended arrangement.", dueDate=due)])
    suggestion, = result["proposedUndatedTasks"]
    assert suggestion["suggestedDueDate"] is None and suggestion["dateClarificationReason"]


def test_no_year_without_a_source_anchor_is_invented():
    result = ai.assemble_output(grouped(taskSuggestions=[task()]), MEETING, "fixture")
    assert result["proposedUndatedTasks"][0]["suggestedDueDate"] is None


def test_distinct_actions_are_kept_separate_and_duplicates_are_not_repeated():
    note = "Please send the statement on 14 December and call me on 15 December."
    first, second = "Please send the statement on 14 December", "call me on 15 December."
    drafts = [task(first, title="Send the statement", description="Send the requested statement to the client.", dueDate="2026-12-14"),
              task(second, title="Call the client", description="Make the requested follow-up call.", dueDate="2026-12-15")]
    result = assemble(note, [*drafts, copy.deepcopy(drafts[0])], requests=["sentence-0"])
    assert [t["suggestedDueDate"] for t in result["proposedUndatedTasks"]] == ["2026-12-14", "2026-12-15"]


def test_bedrock_two_calls_return_usable_fields_without_an_additional_inference_stage():
    source = {**SOURCE, "rawContent": MEETING}
    sdk = client("bedrock-runtime")
    params = {"modelId": MODEL, "system": [{"text": ai.EXTRACTION_INSTRUCTIONS}],
        "messages": [{"role": "user", "content": [{"text": json.dumps(ai.extraction_input(MEETING, source))}]}],
        "inferenceConfig": {"maxTokens": 2400, "temperature": 0}}
    with Stubber(sdk) as stub:
        stub.add_response("converse", converse_response(json.dumps(grouped(requests=["sentence-0"], taskSuggestions=[task()]))), params)
        stub.add_response("converse", converse_response(json.dumps({"summaryStatements": []})))
        result = BedrockProposals(MODEL, [MODEL], client=sdk).propose(source, {})
        stub.assert_no_pending_responses()
    suggestion, = result["proposedUndatedTasks"]
    assert suggestion["title"] == TITLE and suggestion["description"] == DESCRIPTION
    assert suggestion["suggestedDueDate"] == "2026-12-17"


def test_local_chunk_assembly_keeps_model_wording(monkeypatch):
    calls = []
    def answer(http, endpoint, payload, deadline, stages, stage):
        calls.append(stage)
        return grouped(taskSuggestions=[task()]) if stage == "extraction" else {"summaryStatements": []}
    monkeypatch.setattr(ai_runtime, "call", answer)
    result = ai_runtime.propose({**SOURCE, "rawContent": MEETING}, {})
    assert result["proposedUndatedTasks"][0]["title"] == TITLE
    assert result["proposedUndatedTasks"][0]["description"] == DESCRIPTION
    assert calls.count("extraction") == 1


def test_schema_bounds_task_fields_and_keeps_sentence_ids_server_bound():
    schema = ai.extraction_schema(MEETING)
    assert schema["properties"]["taskSuggestions"]["maxItems"] == 12
    assert schema["$defs"]["TaskSuggestion"]["properties"]["sourceSentenceId"]["enum"] == ["sentence-0"]
