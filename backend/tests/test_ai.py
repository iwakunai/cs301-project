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


def test_actual_meeting_late_dates_recovered_when_model_only_returns_early_remarks():
    # Exact excerpts from the user's actual Whisper transcript. No reference
    # transcript is substituted into runtime transcription or model output.
    early = "Could you send a recent bill showing Democrescent so I can check the address and the issue day?"
    payslip = "I'll need to download the payslip from the employee portal. Could I get it to you by Tuesday, December 15th, 2026?"
    update = "Of course, I'll send you a progress update by Monday, December 14th, 2026."
    text = (early + " Yes, I've got the latest utility bill on my laptop. I'll send that over after this call. "
            + payslip + " Yes, December 15th, 2026 works. I'll make a note that you're sending the payslip by then. "
            + update + " That'll cover what's received, anything still missing, and the next step. "
            + "Could we also have a short call next week, maybe Tuesday afternoon?")
    result = proposal(text, {"category":"REQUEST", "quote":early})
    candidates = result["proposedUndatedTasks"]
    dated = [item for item in candidates if item["suggestedDueDate"]]
    assert {item["suggestedDueDate"] for item in dated} == {"2026-12-14", "2026-12-15"}
    assert {item["sourceQuote"] for item in dated} == {payslip, update}
    assert all(item["extractionMethod"] == "SOURCE_DATE_RECOVERY" for item in dated)
    assert all(item["speaker"] == "UNKNOWN" for item in dated)
    assert all(item["sourceQuote"] in text for item in candidates)
    assert not result["proposedFollowUpTasks"] and result["proposedClientFields"] == {}
    assert candidates[0]["suggestedDueDate"] and candidates[1]["suggestedDueDate"]


def test_deadline_category_is_actionable_without_recovery_claim():
    quote = "I'll send the payslip by December 15th, 2026."
    candidate = proposal(quote, {"category":"DEADLINE", "quote":quote})["proposedUndatedTasks"][0]
    assert candidate["suggestedDueDate"] == "2026-12-15"
    assert candidate["extractionMethod"] == "MODEL_EXTRACTED"
    assert not proposal("December 15th, 2026.")["proposedUndatedTasks"]


@pytest.mark.parametrize("text", [
    "If approved, I'll send the update on December 14th, 2026.",
    "I won't send the update on December 14th, 2026.",
    "I said I'll send the update on December 14th, 2026.",
    "I'll send the update on December 14th, 2026, or December 15th, 2026.",
    "I'll send the update on December 14th, 2026. Actually, cancel that.",
    "I'll send the update on December 14th, 2026. Please ignore that date; I'll confirm later.",
    "I'll send the update on December 14th, 2026. Do not send the update until I confirm.",
    "I'll send the update on December 14th, 2026. I can't promise that date.",
])
def test_recovery_and_short_model_quotes_cannot_hide_invalidating_context(text):
    quote = "I'll send the update on December 14th, 2026"
    quote = quote if quote in text else text.split(".")[0] + "."
    result = proposal(text, {"category":"UNATTRIBUTED_COMMITMENT", "quote":quote})
    assert not any(item["suggestedDueDate"] for item in result["proposedUndatedTasks"])


@pytest.mark.parametrize("text", [
    "Please send the statement. Could I get it to you by December 15th, 2026?",
    "Client: I'll download the payslip.\nAgent: Could I get it to you by December 15th, 2026?",
    "I'll download the payslip.\nCould I get it to you by December 15th, 2026?",
])
def test_pronoun_recovery_never_bridges_request_newline_or_new_role(text):
    quote = "Could I get it to you by December 15th, 2026?"
    result = proposal(text, {"category":"REQUEST", "quote":quote})
    assert not any(item["suggestedDueDate"] for item in result["proposedUndatedTasks"])


@pytest.mark.parametrize("quote", [
    "Please upload the passport issued December 15th, 2026.",
    "Please send the statement for December 15th, 2026.",
    "Please review the passport expiry December 15th, 2026.",
])
def test_evidence_dates_are_not_recovered_as_deadlines(quote):
    result = proposal(quote, {"category":"REQUEST", "quote":quote})
    assert not any(item["suggestedDueDate"] for item in result["proposedUndatedTasks"])


def test_repeated_identical_recap_and_model_substring_produce_one_candidate():
    quote = "I'll send the payslip by December 15th, 2026."
    text = quote + " Okay. " + quote
    result = proposal(text, {"category":"DEADLINE", "quote":quote[:-1]},
                      {"category":"UNATTRIBUTED_COMMITMENT", "quote":quote[:-1]})
    assert len(result["proposedUndatedTasks"]) == 1
    assert result["proposedUndatedTasks"][0]["sourceQuote"] == quote


def test_many_model_facts_and_recovered_actions_fit_review_api_bounds():
    quotes = [f"I'll send document {index} {'supporting ' * 12}by December 15th, 2026." for index in range(42)]
    text = " ".join(quotes)
    result = proposal(text, *[{"category":"UNATTRIBUTED_COMMITMENT", "quote":quote} for quote in quotes])
    assert len(result["proposedUndatedTasks"]) == 24
    assert len(result["proposedSummary"]) <= 8000
    assert result["coverageNotice"] and "complete" in result["coverageNotice"]
    assert len(result["structuredFacts"]) == 42
    assert not result["proposedFollowUpTasks"]


def test_source_recovery_itself_is_bounded_with_visible_notice():
    text = " ".join(f"I'll send document {index} by December 15th, 2026." for index in range(30))
    result = proposal(text)
    assert len(result["structuredFacts"]) == 24
    assert len(result["proposedUndatedTasks"]) == 24
    assert "source-recovered" in result["coverageNotice"]
    assert all(item["extractionMethod"] == "SOURCE_DATE_RECOVERY" for item in result["structuredFacts"])
