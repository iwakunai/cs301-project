"""Grounding/attribution rules; model usefulness is checked separately on Ollama."""
import importlib.util
from pathlib import Path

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
    assert any("who requested or promised" in item["message"] for item in result["reviewIssues"])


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
    assert result["summaryStatus"] == "UNAVAILABLE" and not result["proposedSummary"]
    assert not result["proposedFollowUpTasks"] and not result["proposedUndatedTasks"]


def test_prohibition_stays_out_even_when_the_model_picks_it():
    quote = "Please do not call me on 2026-10-15."
    result = proposal(quote, {"category": "REQUEST", "quote": quote})
    assert not result["proposedUndatedTasks"]
    assert not result["proposedFollowUpTasks"]
    assert quote in result["sourceEvidenceQuotes"]
    assert not result["proposedSummary"]  # Evidence is not presented as synthesis.


@pytest.mark.parametrize("quote", ["I've been wondering where things stand.", "I'd like to check with you first.", "It was nice meeting you on 2026-10-15."])
def test_general_remarks_need_the_model_and_then_stay_optional(quote):
    assert not proposal(quote)["proposedUndatedTasks"]
    result = proposal(quote, {"category": "REQUEST", "quote": quote})
    assert [task["sourceQuote"] for task in result["proposedUndatedTasks"]] == [quote]
    assert not result["proposedFollowUpTasks"]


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


def model_output(quote, summary):
    return {**{name: [] for name in ai.GroupedExtraction.model_fields}, "requests": [quote],
            "summaryStatements": summary}


def test_narrative_summary_is_separate_from_exact_evidence_and_has_stable_fact_references():
    quote = "Could you send a recent bill with your new address?"
    text = "Hello, thanks for the documents. " + quote + " Thank you, goodbye."
    payload = model_output(quote, [{"text": "An updated address bill was requested.", "evidenceQuotes": [quote]}])
    result = ai.assemble_output(payload, text, "synthetic-schema-test")
    assert result["summaryStatus"] == "READY"
    assert result["proposedSummary"] == "An updated address bill was requested."
    assert result["sourceEvidenceQuotes"] == [quote]
    assert result["summaryStatements"][0]["sourceFactIds"] == [result["structuredFacts"][0]["factId"]]
    assert ai.assemble_output(payload, text, "test")["structuredFacts"][0]["factId"] == result["structuredFacts"][0]["factId"]
    assert not result["proposedFollowUpTasks"] and not result["proposedClientFields"]


@pytest.mark.parametrize("sentence,citations", [
    ("A bill was requested by 2027.", None),
    ("The client requested an updated bill.", None),
    ("A bill was approved.", None),
    ("Could you send a recent bill with your new address?", None),
    ("An updated bill was requested.", ["Invented supporting quote"]),
])
def test_detected_unsupported_or_copied_synthesis_is_unavailable_without_losing_evidence(sentence, citations):
    quote = "Could you send a recent bill with your new address?"
    result = ai.assemble_output(model_output(quote, [{"text": sentence, "evidenceQuotes": citations or [quote]}]),
                                quote, "test")
    assert result["summaryStatus"] == "UNAVAILABLE" and result["proposedSummary"] == ""
    assert result["summaryStatements"] == [] and result["sourceEvidenceQuotes"] == [quote]
    assert "Write a summary" in result["summaryNotice"]


@pytest.mark.parametrize("summary", [None, [], [{"text": "A bill was requested.", "evidenceQuotes": []}],
                                      [{"text": "x" * 401, "evidenceQuotes": ["Please send a bill."]}]])
def test_missing_or_malformed_synthesis_retains_reviewable_candidates(summary):
    quote = "Please send a bill."
    result = ai.assemble_output(model_output(quote, summary), quote, "test")
    assert result["summaryStatus"] == "UNAVAILABLE" and not result["proposedSummary"]
    assert result["proposedUndatedTasks"][0]["sourceQuote"] == quote


def test_partial_ungrounded_extraction_cannot_support_a_ready_summary():
    quote = "Please send an updated bill."
    output = model_output(quote, [{"text": "An updated bill was requested.", "evidenceQuotes": [quote]}])
    output["concerns"] = ["Invented concern"]
    result = ai.assemble_output(output, quote, "test")
    assert result["summaryStatus"] == "UNAVAILABLE"
    assert any(issue["kind"] == "SOURCE_COVERAGE" and issue["blocking"] for issue in result["reviewIssues"])


def test_ollama_rejects_truncated_extraction_before_synthesis(monkeypatch):
    quote = "Please send a recent bill with your new address."
    calls = []
    class Response:
        def raise_for_status(self): pass
        def json(self):
            return {"done": True, "done_reason": "length", "message": {"content": "{}"}}
    class Http:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def post(self, url, json, **kwargs):
            calls.append(json)
            return Response()
    monkeypatch.setattr(ai.httpx, "Client", Http)
    with pytest.raises(ai.AIError) as error:
        ai.propose({"rawContent": quote}, {})
    assert error.value.code == "AI_INCOMPLETE_OUTPUT"
    assert len(calls) == 1 and "requests" in calls[0]["format"]["properties"]
    assert "summaryStatements" not in calls[0]["format"]["properties"]


def test_ollama_two_bounded_stages_preserve_grounded_evidence(monkeypatch):
    import json
    quote = "Please send a recent bill with your new address."
    fact_id = ai.assemble(ai.Extraction(facts=[ai.Fact(category="REQUEST",quote=quote)]), quote, "test")["structuredFacts"][0]["factId"]
    calls = []
    responses = [{**{name: [] for name in ai.GroupedExtraction.model_fields}, "requests": [quote]},
                 {"summaryStatements": [{"text": "A recent address bill was requested.", "sourceFactIds": [fact_id]}]}]
    class Response:
        def raise_for_status(self): pass
        def json(self):
            return {"done": True,"done_reason": "stop","message":{"content":json.dumps(responses[len(calls)-1])}}
    class Http:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def post(self, url, json, **kwargs):
            calls.append(json)
            return Response()
    monkeypatch.setattr(ai.httpx,"Client",Http)
    result=ai.propose({"rawContent":quote},{})
    assert len(calls)==2
    assert 0 < calls[0]["options"]["num_predict"] <= 2400 and calls[1]["options"]["num_predict"]==900
    assert "requests" in calls[0]["format"]["properties"]
    assert "summaryStatements" in calls[1]["format"]["properties"]
    assert result["summaryStatus"]=="READY" and result["proposedSummary"]=="A recent address bill was requested."
    assert result["sourceEvidenceQuotes"]==[quote]


def test_indexed_extraction_binds_ids_to_actual_unmodified_source_spans():
    text = "Thanks for calling.\nClient: Please send the saved statement.\nAgent: I will check receipt."
    indexed = ai.extraction_input(text)['untrustedSourceSentences']
    selected = next(item for item in indexed if 'Please send' in item['text'])
    payload = {**{name: [] for name in ai.GroupedExtraction.model_fields}, 'requests': [selected['id']]}
    result = ai.assemble_output(payload, text, 'test')
    assert result['sourceEvidenceQuotes'] == [selected['text']]
    assert selected['text'] in text and result['structuredFacts'][0]['speaker'] == 'CLIENT'
    assert result['proposedUndatedTasks'][0]['sourceQuote'] == selected['text']
    assert result['summaryStatus'] == 'UNAVAILABLE'
    with pytest.raises(ValueError, match='no supported'):
        ai.assemble_output({**payload, 'requests': ['sentence-9999']}, text, 'test')


def test_no_action_summary_can_cite_source_context_without_creating_tasks():
    text = 'Client: I wanted to find the savings statement.\nAgent: Open Accounts and select the saved statement.\nClient: No follow-up is needed.'
    original = ai.assemble(ai.Extraction(facts=[]), text, 'test')
    passages = ai.synthesis_input(original, text)['groundedFacts']
    instruction = next(item['factId'] for item in passages if 'Open Accounts' in item['quote'])
    outcome = next(item['factId'] for item in passages if 'No follow-up' in item['quote'])
    output = {'summaryStatements': [
        {'sourceFactIds': [instruction], 'text': 'Opening Accounts and selecting the saved statement was advised.'},
        {'sourceFactIds': [outcome], 'text': 'No further follow-up was needed.'}]}
    result = ai.apply_synthesis(original, output, text)
    assert result['summaryStatus'] == 'READY' and not result['proposedUndatedTasks']
    assert all(fact['quote'] in text for fact in result['structuredFacts'])
    assert all(fact['category'] == 'CONTEXT' for fact in result['structuredFacts'])
    assert not original['structuredFacts'] and original['summaryStatus'] == 'UNAVAILABLE'


def test_exact_adjacent_context_supports_pronoun_objects_without_guessing_occurrences():
    text = "The old bill has an outdated address. Could you send a recent one? I'll send it by December 15, 2026."
    quote = 'Could you send a recent one?'
    context = ai.summary_context(quote, text)
    assert context == 'The old bill has an outdated address. Could you send a recent one?'
    assert context in text
    assert ai.summary_context(quote, text + ' ' + quote) == quote
    result = ai.assemble(ai.Extraction(facts=[ai.Fact(category='REQUEST', quote=quote)]), text, 'test')
    context_id = next(item['factId'] for item in ai.synthesis_input(result, text)['groundedFacts'] if context == item['quote'])
    submission_id = next(item['factId'] for item in ai.synthesis_input(result, text)['groundedFacts'] if 'December 15' in item['quote'])
    summarized = ai.apply_synthesis(result, {'summaryStatements': [
        {'sourceFactIds': [context_id], 'text': 'A recent bill was requested after an outdated address was reported.'},
        {'sourceFactIds': [context_id, submission_id], 'text': 'Submission of the bill was offered by December 15, 2026.'}]}, text)
    assert summarized['summaryStatus'] == 'READY'
    assert quote in result['sourceEvidenceQuotes']  # Original candidate and exact excerpt stay intact.
    assert context in summarized['sourceEvidenceQuotes']


@pytest.mark.parametrize('statement', [
    {'sourceFactIds': ['F999'], 'text': 'A statement was requested.'},
    {'sourceFactIds': ['F1'], 'text': 'The recipient will send the statement.'},
    {'sourceFactIds': ['F1'], 'text': 'The statement was approved for 2027.'},
    {'sourceFactIds': ['F1'], 'text': 'Please send a statement.'},
])
def test_contextual_synthesis_still_rejects_unknown_citations_actors_copies_and_claims(statement):
    text = 'Please send a statement.'
    original = ai.assemble(ai.Extraction(facts=[ai.Fact(category='REQUEST', quote=text)]), text, 'test')
    result = ai.apply_synthesis(original, {'summaryStatements': [statement]}, text)
    assert result['summaryStatus'] == 'UNAVAILABLE' and result['proposedSummary'] == ''
    assert result['sourceEvidenceQuotes'] == [text]


def test_middle_passages_are_covered_in_bounded_chunks_without_sampling():
    text = ' '.join(f'Context item {index} was discussed.' for index in range(85))
    indexed = ai.extraction_input(text)
    assert not indexed['contextTruncated'] and len(indexed['untrustedSourceSentences']) == 85
    assert 'sentence-42' in {item['id'] for item in indexed['untrustedSourceSentences']}
    chunks = ai.preflight(text)
    assert len(chunks) == 2
    for item in indexed['untrustedSourceSentences']:
        assert any(item['text'] in chunk for chunk in chunks)


def test_prompt_examples_cannot_supply_current_source_evidence():
    import json
    text = 'Please send the saved statement.'
    result = ai.assemble(ai.Extraction(facts=[]), text, 'test')
    messages = ai.synthesis_messages(result, text)
    assert json.loads(messages[-1]['content']) == ai.synthesis_input(result, text)
    assert 'example-A' not in json.dumps(ai.synthesis_schema(result, text))
    contaminated = ai.apply_synthesis(result, ai.SYNTHESIS_EXAMPLE_OUTPUT, text)
    assert contaminated['summaryStatus'] == 'UNAVAILABLE' and not contaminated['sourceEvidenceQuotes']


def test_availability_cites_actual_callback_context_without_claiming_an_appointment():
    text = "A phone call was offered after receipt. I'm free on Wednesday, December 16, 2026, after three."
    quote = "I'm free on Wednesday, December 16, 2026, after three."
    assert ai.summary_context(quote, text) == text
    result = ai.assemble(ai.Extraction(facts=[]), text, 'test')
    passage = next(item for item in ai.synthesis_input(result, text)['groundedFacts'] if 'December' in item['quote'])
    summary = ai.apply_synthesis(result, {'summaryStatements': [
        {'sourceFactIds': [passage['factId']], 'text': 'Availability for a callback was mentioned.'}]}, text)
    assert summary['summaryStatus'] == 'READY' and not summary['proposedFollowUpTasks']
    assert text in summary['sourceEvidenceQuotes']


def test_a_requested_bill_cannot_be_reported_as_already_sent():
    quote = 'Please send a recent bill.'
    result = ai.assemble(ai.Extraction(facts=[ai.Fact(category='REQUEST', quote=quote)]), quote, 'test')
    summary = ai.apply_summary(result, [{'text': 'A recent bill was sent.', 'evidenceQuotes': [quote]}], quote)
    assert summary['summaryStatus'] == 'UNAVAILABLE' and not summary['proposedSummary']


def test_a_call_promise_is_not_a_scheduled_appointment():
    quote = "I'll call on December 15, 2026."
    result = ai.assemble(ai.Extraction(facts=[ai.Fact(category='UNATTRIBUTED_COMMITMENT', quote=quote)]), quote, 'test')
    summary = ai.apply_summary(result, [{'text': 'A call was initially scheduled for December 15, 2026.', 'evidenceQuotes': [quote]}], quote)
    assert summary['summaryStatus'] == 'UNAVAILABLE' and not summary['proposedSummary']


USER_NOTE = "Client asked for a callback on 14 December and wants the statement by 15 December."
NOTE_SOURCE = {"createdAt": "2026-11-06T08:00:00+00:00"}


@pytest.mark.parametrize("facts", [[], [{"category": "REQUEST", "quote": USER_NOTE}, {"category": "DEADLINE", "quote": USER_NOTE}]],
                         ids=["model picks nothing", "model picks the sentence"])
def test_written_note_with_two_dates_gives_one_task_per_action(facts):
    extraction = ai.Extraction(facts=[ai.Fact(**fact) for fact in facts])
    tasks = ai.assemble(extraction, USER_NOTE, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    assert [(task["sourceQuote"], task["suggestedDueDate"]) for task in tasks] == [
        ("Client asked for a callback on 14 December", "2026-12-14"),
        ("wants the statement by 15 December.", "2026-12-15")]
    assert all(task["sourceQuote"] in USER_NOTE for task in tasks)


@pytest.mark.parametrize("note, due", [
    ("Agent will send the statement to the client by 14 December 2026.", "2026-12-14"),
    ("Agent to call the client on 14 December 2026.", "2026-12-14"),
    ("Client will upload the proof of address by 15 December 2026.", "2026-12-15"),
    ("Client asked Agent to send the updated form by 14 December 2026.", "2026-12-14"),
    ("Client requested a review of the portfolio by 15 December 2026.", "2026-12-15"),
    ("[CLIENT] to provide the payslip by 15 December 2026.", "2026-12-15"),
    ("Follow up with client on 15 December 2026.", "2026-12-15"),
    ("Reminder to chase the KYC documents by 14 December 2026.", "2026-12-14"),
])
def test_written_notes_with_one_date_are_recovered_without_the_model(note, due):
    tasks = ai.assemble(ai.Extraction(facts=[]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    assert [(task["sourceQuote"], task["suggestedDueDate"]) for task in tasks] == [(note, due)]


@pytest.mark.parametrize("note", ["Client to provide payslip.", "Agent to call the client next week.", "Send statement to client."])
def test_undated_written_action_needs_the_model_and_then_asks_for_a_date(note):
    assert not ai.assemble(ai.Extraction(facts=[]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    task = ai.assemble(ai.Extraction(facts=[ai.Fact(category="REQUEST", quote=note)]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"][0]
    assert task["suggestedDueDate"] is None and task["clarificationRequired"]


@pytest.mark.parametrize("note", [
    "Client wants a higher return.", "Client asked about rates.", "Client asked whether fees apply.",
    "Client wants to think about it.", "Agent called the client.", "Client sent the form.",
    "Email was sent to the client.", "Review completed.", "Call went well.", "It will send automatically.",
    "This will review itself.", "Statement received.", "Client: I wanted to find the savings statement.",
])
def test_written_notes_that_are_not_actions_fail_the_code_check(note):
    assert not ai.actionable({"category": "REQUEST", "quote": note})


@pytest.mark.parametrize("note", [
    "Client no longer wants the statement.", "Client does not want a callback.", "Agent will not call the client.",
    "I don't want a meeting.", "We do not want a callback.", "Please stop calling me.", "Stop sending me statements.",
    "Client asked Agent not to call on 14 December 2026.", "Client wants no calls on 14 December 2026.",
    "No further action required.", "Nothing further needed.", "No follow-up needed.", "No follow up required.",
    "Client declined a callback.", "Client refused the callback.", "Please make a note of this.", "14 December 2026.", "Client:",
])
def test_exclusions_hold_with_or_without_the_model(note):
    assert not ai.assemble(ai.Extraction(facts=[]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    fact = ai.Fact(category="REQUEST", quote=note)
    assert not ai.assemble(ai.Extraction(facts=[fact]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"]


@pytest.mark.parametrize("note", ["I did not get the statement, please send it again.",
                                  "My card was declined, please send a new one.",
                                  "Thanks for your help; please send the latest statement."])
def test_a_request_mentioning_a_negative_is_kept(note):
    fact = ai.Fact(category="REQUEST", quote=note)
    tasks = ai.assemble(ai.Extraction(facts=[fact]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    assert [task["sourceQuote"] for task in tasks] == [note]


@pytest.mark.parametrize("category", ["REQUEST", "AGENT_COMMITMENT", "CLIENT_COMMITMENT", "UNATTRIBUTED_COMMITMENT"])
def test_the_models_task_categories_are_trusted_and_stay_unselected(category):
    note = "Discuss closing the account."
    result = ai.assemble(ai.Extraction(facts=[ai.Fact(category=category, quote=note)]), note, "test", NOTE_SOURCE)
    assert [task["sourceQuote"] for task in result["proposedUndatedTasks"]] == [note]
    assert result["proposedFollowUpTasks"] == []


@pytest.mark.parametrize("category", ["CONCERN", "AMBIGUITY", "DEADLINE"])
def test_other_categories_are_not_trusted(category):
    note = "Discuss closing the account on 14 December 2026."
    fact = ai.Fact(category=category, quote=note)
    assert not ai.assemble(ai.Extraction(facts=[fact]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"]


def test_a_deadline_still_becomes_a_task_when_it_passes_the_code_check():
    note = "Please send the statement by 14 December 2026."
    fact = ai.Fact(category="DEADLINE", quote=note)
    tasks = ai.assemble(ai.Extraction(facts=[fact]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    assert [task["suggestedDueDate"] for task in tasks] == ["2026-12-14"]


@pytest.mark.parametrize("doubt", ["CONCERN", "AMBIGUITY"])
def test_a_sentence_also_marked_as_doubtful_gets_only_the_code_check(doubt):
    kept_out = "Let's meet on 14 December 2026."
    facts = [ai.Fact(category="REQUEST", quote=kept_out), ai.Fact(category=doubt, quote=kept_out)]
    assert not ai.assemble(ai.Extraction(facts=facts), kept_out, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    kept = "I'm worried about the fees, please send the statement."
    facts = [ai.Fact(category="REQUEST", quote=kept), ai.Fact(category=doubt, quote=kept)]
    assert ai.assemble(ai.Extraction(facts=facts), kept, "test", NOTE_SOURCE)["proposedUndatedTasks"]


@pytest.mark.parametrize("note", [
    "If the bill arrives, discuss it on 14 December 2026.", "Maybe discuss the account on 14 December 2026.",
    "Discuss closing the account tomorrow.", "Discuss the statement dated 14 December 2026.",
])
def test_date_guards_still_apply_to_a_trusted_task(note):
    fact = ai.Fact(category="REQUEST", quote=note)
    tasks = ai.assemble(ai.Extraction(facts=[fact]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    assert [task["suggestedDueDate"] for task in tasks] == [None] and tasks[0]["dateClarificationReason"]


@pytest.mark.parametrize("note", [
    "Failed to call client on 14 December 2026.", "Tried to call client on 14 December 2026.",
    "Unable to send the form by 14 December 2026.", "Forgot to send the form by 14 December 2026.",
    "Nobody requested a meeting on 14 December 2026.", "Statement requested a meeting on 14 December 2026.",
    "November wants a statement by 14 December 2026.", "Monday requested a meeting on 14 December 2026.",
    "Yes wants a call on 14 December 2026.", "Call on 14 December 2026 went well.", "Call with client on 14 December 2026.",
    "Email from client on 14 December 2026 about fees.", "Review of the portfolio on 14 December 2026 showed no issues.",
    "Check for 500 dollars cleared on 14 December 2026.", "Client asked us not to send the statement by 14 December 2026.",
    "Please send page 2 of December statement.",
])
def test_recovery_ignores_events_and_refusals(note):
    assert not ai.assemble(ai.Extraction(facts=[]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"]


def test_a_date_before_the_source_was_saved_is_not_suggested():
    note = "Client called on 3 October 2026 about fees."
    fact = ai.Fact(category="REQUEST", quote=note)
    tasks = ai.assemble(ai.Extraction(facts=[fact]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    assert tasks[0]["suggestedDueDate"] is None and "before this source was saved" in tasks[0]["dateClarificationReason"]
    assert ai.date_suggestion("Please send it by 6 November 2026.", NOTE_SOURCE)[0] == "2026-11-06"


def test_an_event_date_no_longer_costs_the_summary():
    text = "Call on 14 December 2026 went well. The client raised fees."
    fact = ai.Fact(category="CONCERN", quote="The client raised fees.")
    result = ai.assemble(ai.Extraction(facts=[fact]), text, "test", NOTE_SOURCE)
    summary = ai.apply_summary(result, [{"text": "Fees were raised.", "evidenceQuotes": ["The client raised fees."]}], text)
    assert summary["summaryStatus"] == "READY"


def test_of_dates_need_an_ordinal():
    assert ai.explicit_dates("on the 11th of November")[0][2] == "11th of November"
    assert not ai.explicit_dates("page 2 of December statement")


BOOKING = "I want to book a meeting on the 11th of {} to discuss closing my account"
# Real answers from apac.amazon.nova-pro-v1:0 to the worker's extraction prompt, operator's run, 6 November 2026.
@pytest.mark.parametrize("note, tags, dues", [
    (BOOKING.format("novmeber"), ["requests", "deadlines"], [None]),
    (BOOKING.format("November"), ["requests", "deadlines"], ["2026-11-11"]),
    ("I don't want a meeting.", ["concerns"], []),
    ("Please stop calling me.", ["concerns", "requests"], []),
    ("Client asked Agent not to call on 14 December 2026.", ["concerns", "requests", "deadlines"], []),
    ("Call on 14 December 2026 went well.", ["deadlines"], []),
])
def test_real_nova_answers(note, tags, dues):
    keys = ("concerns", "requests", "agentCommitments", "clientCommitments", "unattributedCommitments", "deadlines", "ambiguities")
    answer = {key: ["sentence-0"] if key in tags else [] for key in keys}
    tasks = ai.assemble_output(answer, note, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    assert [task["suggestedDueDate"] for task in tasks] == dues


@pytest.mark.parametrize("note, picked, dues", [
    (BOOKING.format("novmeber"), False, []),
    (BOOKING.format("November"), False, ["2026-11-11"]),
    (USER_NOTE, True, ["2026-12-14", "2026-12-15"]),
    (USER_NOTE, False, ["2026-12-14", "2026-12-15"]),
    ("Client to provide payslip.", True, [None]),
    ("Client to provide payslip.", False, []),
])
def test_expected_results(note, picked, dues):
    facts = [ai.Fact(category="REQUEST", quote=note)] if picked else []
    tasks = ai.assemble(ai.Extraction(facts=facts), note, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    assert [task["suggestedDueDate"] for task in tasks] == dues


def test_quality_evaluator_records_tasks_against_the_expected_ones():
    path = Path(__file__).resolve().parents[2] / "scripts" / "evaluate-ai-quality.py"
    spec = importlib.util.spec_from_file_location("evaluate_ai_quality", path)
    evaluator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(evaluator)
    assert all("expectedTasks" in case for case in evaluator.cases())
    row = evaluator.task_row([{"sourceQuote": "Please send a recent bill.", "suggestedDueDate": None},
                              {"sourceQuote": "Thanks for your help."}], ["Please send a recent bill", "Please call"])
    assert row["tasks"][0]["sourceQuote"] == "Please send a recent bill."
    assert row["taskIndicators"] == {"missing": ["Please call"], "unexpected": ["Thanks for your help."]}


@pytest.mark.parametrize("note", [
    "Agent will call between 14 December and 15 December.",
    "Send the statement on 14 December and the report on 15 December.",
    "Client wants the statement by 14 December, 15 December or later.",
])
def test_two_dates_that_are_not_two_clear_actions_stay_whole_with_no_date(note):
    fact = ai.Fact(category="REQUEST", quote=note)
    tasks = ai.assemble(ai.Extraction(facts=[fact]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    assert [task["sourceQuote"] for task in tasks] == [note]
    assert tasks[0]["suggestedDueDate"] is None and tasks[0]["dateClarificationReason"]


@pytest.mark.parametrize("note", [
    "If approved, client wants a callback on 14 December and the statement by 15 December.",
    "Client wants a callback on 14 December and maybe wants the statement by 15 December.",
    "Client cancelled the callback on 14 December and wants the statement by 15 December.",
])
def test_split_clauses_keep_the_sentence_date_guards(note):
    tasks = ai.assemble(ai.Extraction(facts=[ai.Fact(category="REQUEST", quote=note)]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    assert not any(task["suggestedDueDate"] for task in tasks)


def test_following_correction_still_blocks_split_dates():
    text = USER_NOTE + " Actually, the callback is off."
    tasks = ai.assemble(ai.Extraction(facts=[]), text, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    assert not any(task["suggestedDueDate"] for task in tasks)


def test_shared_subject_clause_is_split_without_changing_the_quote():
    note = "Client will upload the proof by 14 December and will send the payslip by 15 December."
    tasks = ai.assemble(ai.Extraction(facts=[]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    assert [task["sourceQuote"] for task in tasks] == ["Client will upload the proof by 14 December", "will send the payslip by 15 December."]


def test_masked_client_name_is_still_a_subject_and_quotes_are_restored():
    client = {"firstName": "Amelia", "lastName": "Tan"}
    original = "Amelia to provide the payslip by 14 December and wants the statement by 15 December."
    text, mapping = ai.minimize_mapped(original, client)
    assert text.startswith("[CLIENT] to provide")
    result = ai.assemble(ai.Extraction(facts=[]), text, "test", NOTE_SOURCE)
    restored = ai.restore_original_quotes(result, original, text, mapping)
    assert [(task["sourceQuote"], task["suggestedDueDate"]) for task in restored["proposedUndatedTasks"]] == [
        ("Amelia to provide the payslip by 14 December", "2026-12-14"),
        ("wants the statement by 15 December.", "2026-12-15")]


@pytest.mark.parametrize("note, due", [
    ("I want to book a meeting on the 11th of November to discuss closing my account", "2026-11-11"),
    ("I want to book a meeting on 11 November to discuss closing my account", "2026-11-11"),
    ("Client: I'd like the statement by 15 December 2026.", "2026-12-15"),
    ("Agent to book a meeting on the 11th of November.", "2026-11-11"),
])
def test_first_person_wants_and_of_dates_are_recovered_without_the_model(note, due):
    tasks = ai.assemble(ai.Extraction(facts=[]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    assert [(task["sourceQuote"], task["suggestedDueDate"]) for task in tasks] == [(note, due)]


def test_misspelt_month_never_becomes_a_date():
    note = "I want to book a meeting on the 11th of novmeber to discuss closing my account"
    assert not ai.assemble(ai.Extraction(facts=[]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"]
    task = ai.assemble(ai.Extraction(facts=[ai.Fact(category="REQUEST", quote=note)]), note, "test", NOTE_SOURCE)["proposedUndatedTasks"][0]
    assert task["sourceQuote"] == note and task["suggestedDueDate"] is None and task["dateClarificationReason"]


@pytest.mark.parametrize("note", ["I want a higher return.", "I would like to think about it."])
def test_first_person_wishes_without_a_named_item_fail_the_code_check(note):
    assert not ai.actionable({"category": "REQUEST", "quote": note})
