"""Grounding/attribution rules; model usefulness is checked separately on Ollama."""
import pytest
from app import ai


def proposal(text, *facts):
    return ai.assemble(ai.Extraction(facts=[ai.Fact(**item) for item in facts]), text, "test-adapter")


def test_plain_transcript_cannot_establish_agent_or_client_identity():
    text = "I'll send you an update by Monday, October 12th."
    result = proposal(text, {"category": "AGENT_COMMITMENT", "quote": text, "speaker": "AGENT"})
    assert result["structuredFacts"][0]["category"] == "UNATTRIBUTED_COMMITMENT"
    assert result["structuredFacts"][0]["speaker"] == "UNKNOWN"
    assert not result["proposedFollowUpTasks"]
    assert result["proposedUndatedTasks"][0]["sourceQuote"] == text
    assert any("who requested or promised" in item for item in result["ambiguities"])


def test_explicit_role_label_and_iso_date_support_only_a_proposed_task():
    quote = "I'll call you on 2026-10-15."
    result = proposal("Agent: " + quote, {"category": "AGENT_COMMITMENT", "quote": quote, "speaker": "AGENT"})
    assert result["structuredFacts"][0]["speaker"] == "AGENT"
    assert not result["proposedFollowUpTasks"]
    assert result["proposedUndatedTasks"][0]["suggestedDueDate"] == "2026-10-15"
    assert result["proposedClientFields"] == {}
    assert len(result["proposedUndatedTasks"]) == 1


def test_relative_request_and_client_commitment_survive_for_agent_clarification():
    request = "Please call me next Tuesday."
    commitment = "I'll send the brokerage statement tomorrow."
    result = proposal("Client: " + request + "\nClient: " + commitment,
        {"category": "REQUEST", "quote": request, "speaker": "CLIENT"},
        {"category": "CLIENT_COMMITMENT", "quote": commitment, "speaker": "CLIENT"})
    assert len(result["proposedUndatedTasks"]) == 2
    assert not result["proposedFollowUpTasks"]
    assert all(item["clarificationRequired"] for item in result["proposedUndatedTasks"])


def test_role_in_another_line_or_multiple_role_labels_cannot_prove_speaker():
    quote = "I'll call tomorrow."
    result = proposal("Agent: Please upload the bill.\n" + quote,
        {"category": "AGENT_COMMITMENT", "quote": quote, "speaker": "AGENT"})
    assert result["structuredFacts"][0]["speaker"] == "UNKNOWN"
    repeated = proposal("Agent: " + quote + "\nClient: " + quote,
        {"category": "AGENT_COMMITMENT", "quote": quote, "speaker": "AGENT"})
    assert repeated["structuredFacts"][0]["speaker"] == "UNKNOWN"
    assert repeated["structuredFacts"][0]["category"] == "UNATTRIBUTED_COMMITMENT"


def test_invented_quote_and_extra_model_fields_are_rejected():
    with pytest.raises(ValueError):
        proposal("Please check my status.", {"category": "REQUEST", "quote": "Bank approval guaranteed."})
    with pytest.raises(ValueError):
        ai.Extraction.model_validate({"facts": [], "profileUpdates": {"status": "VERIFIED"}})


def test_partial_model_output_retains_only_grounded_quotes_with_visible_warning():
    quote = "Please check my status."
    result = proposal(quote, {"category": "REQUEST", "quote": quote},
        {"category": "AGENT_COMMITMENT", "quote": "Approval is guaranteed tomorrow.", "speaker": "AGENT"})
    assert result["unsupportedQuoteCount"] == 1
    assert result["sourceEvidenceQuotes"] == [quote]
    assert "guaranteed" not in result["proposedSummary"]
    assert any("unsupported quotes" in item for item in result["ambiguities"])


def test_role_label_inside_quote_and_tentative_category_are_not_lost():
    committed = "Agent: I will review your statement on 2026-10-15."
    tentative = "Agent: Friday might work, but I need to confirm."
    result = proposal(committed + "\n" + tentative,
        {"category": "UNATTRIBUTED_COMMITMENT", "quote": committed},
        {"category": "UNATTRIBUTED_COMMITMENT", "quote": tentative},
        {"category": "AMBIGUITY", "quote": tentative})
    assert result["structuredFacts"][0]["category"] == "AGENT_COMMITMENT"
    assert result["structuredFacts"][0]["speaker"] == "AGENT"
    assert not result["proposedFollowUpTasks"]
    assert result["proposedUndatedTasks"][0]["suggestedDueDate"] == "2026-10-15"
    assert len(result["structuredFacts"]) == 2
    assert len(result["proposedUndatedTasks"]) == 1
    assert result["proposedUndatedTasks"][0]["sourceQuote"] == committed


def test_quote_must_be_short_and_no_empty_success_is_fabricated():
    with pytest.raises(ValueError):
        ai.Fact(category="REQUEST", quote="x" * 281)
    result = proposal("There is no clear follow-up here.")
    assert "Review the source manually" in result["proposedSummary"]
    assert not result["proposedFollowUpTasks"] and not result["proposedUndatedTasks"]


@pytest.mark.parametrize("quote", ["I've been wondering where things stand.", "I'd like to check with you first.", "It was nice meeting you on 2026-10-15.", "Please do not call me on 2026-10-15."])
def test_general_and_prohibition_remarks_do_not_become_tasks(quote):
    result = proposal(quote, {"category": "REQUEST", "quote": quote})
    assert not result["proposedUndatedTasks"]
    assert not result["proposedFollowUpTasks"]
    assert quote in result["proposedSummary"]


@pytest.mark.parametrize("wording,expected", [("Monday, December 14th, 2026", "2026-12-14"), ("14 December 2026", "2026-12-14"), ("2026-12-14", "2026-12-14")])
def test_source_date_is_editable_optional_recommendation(wording,expected):
    quote = f"I'll send you a progress update by {wording}."
    result = proposal(quote, {"category": "AGENT_COMMITMENT", "quote": quote})
    assert not result["proposedFollowUpTasks"]
    candidate = result["proposedUndatedTasks"][0]
    assert candidate["suggestedDueDate"] == expected
    assert candidate["dateProvenance"]["yearSource"] == "EXPLICIT_IN_QUOTE"
    assert candidate["dateProvenance"]["needsAgentConfirmation"]
    assert candidate["speaker"] == "UNKNOWN"


@pytest.mark.parametrize("wording", ["Tuesday, December 14th, 2026", "December 32nd, 2026", "December 14th or December 15th, 2026", "next Tuesday", "maybe December 14th, 2026"])
def test_conflicting_invalid_multiple_relative_tentative_dates_need_review(wording):
    quote = f"Please call me {wording}."
    candidate = proposal(quote, {"category": "REQUEST", "quote": quote})["proposedUndatedTasks"][0]
    assert candidate["suggestedDueDate"] is None
    assert candidate["dateClarificationReason"]


def test_yearless_date_uses_visible_capture_year_without_rollover():
    quote = "I'll send an update by December 14th."
    extraction = ai.Extraction(facts=[ai.Fact(category="AGENT_COMMITMENT",quote=quote)])
    result = ai.assemble(extraction,quote,"test",{"sourceMetadata":{"timestamp":"2026-10-08T00:00:00Z"}})
    candidate = result["proposedUndatedTasks"][0]
    assert candidate["suggestedDueDate"] == "2026-12-14"
    assert candidate["dateProvenance"]["yearSource"] == "YEAR_FROM_CAPTURE_TIMESTAMP"
    assert "not proof" in candidate["dateProvenance"]["notice"]
    old = ai.assemble(extraction,quote,"test",{"createdAt":"2026-12-20T00:00:00Z"})
    assert old["proposedUndatedTasks"][0]["suggestedDueDate"] is None


def test_actual_whisper_memo_get_back_idiom_preserves_editable_deadline():
    quote = "Could you get back to me by Monday, December 14th, 2026?"
    candidate = proposal(quote, {"category":"REQUEST","quote":quote})["proposedUndatedTasks"][0]
    assert candidate["suggestedDueDate"] == "2026-12-14"


@pytest.mark.parametrize("boundary", ["after", "before", "around"])
def test_date_window_is_not_a_single_deadline(boundary):
    quote = f"Could you give me a call {boundary} December 15th, 2026?"
    candidate = proposal(quote, {"category":"REQUEST","quote":quote})["proposedUndatedTasks"][0]
    assert candidate["suggestedDueDate"] is None
    assert "boundary" in candidate["dateClarificationReason"]
