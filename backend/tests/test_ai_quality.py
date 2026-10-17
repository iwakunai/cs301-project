"""Semantic counterexamples and bounded recovery, not provider quality claims."""
import json
import time
import httpx
import pytest
from app import ai, ai_quality, ai_runtime


def summary(source, claim):
    original = ai.assemble(ai.Extraction(facts=[]), source, 'test')
    passage = ai.synthesis_input(original, source)['groundedFacts'][0]
    return ai.apply_synthesis(original, {'summaryStatements': [
        {'text': claim, 'sourceFactIds': [passage['factId']]}]}, source)


@pytest.mark.parametrize('source,claim', [
    ('I am free on Wednesday afternoon.', 'An appointment was arranged.'),
    ('I sent the bill yesterday.', 'A bill was not sent.'),
    ('I have not sent the bill.', 'A bill was sent.'),
    ('Please call tomorrow.', 'No follow-up is required.'),
    ('I have not sent the bill; please wait for the new bill.', 'A bill was requested but not sent.'),
    ('Cancel that submission. No date is agreed.', 'A submission was rescheduled.'),
])
def test_unsupported_meaning_is_not_ready(source, claim):
    result = summary(source, claim)
    assert result['summaryStatus'] == 'UNAVAILABLE'
    assert not result['proposedSummary']
    assert result['aiDiagnostics']['summaryReason']


@pytest.mark.parametrize('source,claim', [
    ('The address on file is outdated.', 'The address on file was described as outdated.'),
    ('Please send an updated address bill.', 'An updated address bill was requested.'),
    ('No further action is needed.', 'No follow-up is required.'),
    ('I have not sent the bill.', 'The bill has not been sent.'),
])
def test_faithful_natural_wording_is_accepted(source, claim):
    assert summary(source, claim)['summaryStatus'] == 'READY'


def test_greeting_does_not_remove_a_request_in_the_same_passage():
    text = 'Thanks for your help; please send the latest statement.'
    result = ai.assemble(ai.Extraction(facts=[]), text, 'test')
    assert any(text == fact['quote'] for fact in ai.synthesis_facts(result, text))


def test_repair_cannot_make_a_summary_ready_by_omitting_a_material_deadline():
    text = 'Please send a bill. I will send it by December 15, 2026.'
    result = summary(text, 'A bill was requested.')
    assert result['summaryStatus'] == 'UNAVAILABLE'
    assert result['aiDiagnostics']['summaryReason'] == 'MISSING_DEADLINE'


def test_empty_model_summary_is_not_misdiagnosed_as_failed_source_extraction():
    text='The address is outdated.'
    original=ai.assemble(ai.Extraction(facts=[]),text,'test')
    missing=ai.apply_summary(original,[],text)
    assert missing['aiDiagnostics']['summaryReason']=='MISSING_SUMMARY'
    original['unsupportedQuoteCount']=1
    assert ai.apply_summary(original,[],text)['aiDiagnostics']['summaryReason']=='SOURCE_COVERAGE'


def test_masking_map_restores_exact_source_anchors_without_sending_private_data():
    original = 'Please email Daniel at daniel@example.test with the new bill.'
    masked, mapping = ai.minimize_mapped(original, {'firstName': 'Daniel'})
    assert 'Daniel' not in masked and 'daniel@example.test' not in masked
    result = ai.assemble(ai.Extraction(facts=[ai.Fact(category='REQUEST', quote=masked)]), masked, 'test')
    restored = ai.restore_original_quotes(result, original, masked, mapping)
    assert restored['structuredFacts'][0]['quote'] == original
    assert restored['proposedUndatedTasks'][0]['sourceQuote'] == original
    assert 'mapping' not in restored


def test_too_many_passages_declines_before_inference_instead_of_dropping_middle():
    text = ' '.join('Short.' for _ in range(241))
    with pytest.raises(ai.AIError) as error:
        ai.preflight(text)
    assert error.value.code == 'AI_PASSAGE_LIMIT'


def test_repair_corrects_only_the_failed_summary_and_is_bounded(monkeypatch):
    source = 'I am free on Wednesday afternoon.'
    original = ai.assemble(ai.Extraction(facts=[]), source, 'test')
    responses = [
        {'summaryStatements': [{'text': 'An appointment was arranged.', 'sourceFactIds': ['F1']}]},
        {'summaryStatements': [{'text': 'Availability on Wednesday afternoon was mentioned.', 'sourceFactIds': ['F1']}]},
    ]
    calls = []
    def generate(http, endpoint, payload, deadline, stages, stage):
        calls.append(payload)
        return responses[len(calls)-1]
    monkeypatch.setattr(ai_runtime, 'call', generate)
    result = ai_runtime.synthesize(original, source, None, 'local', 'qwen2.5:3b', time.monotonic()+100, [])
    assert len(calls) == 2 and result['summaryStatus'] == 'READY'
    assert all(call['model'] == 'qwen2.5:3b' for call in calls)
    assert all('summaryStatements' in call['format']['properties'] for call in calls)
    assert 'UNSUPPORTED_ARRANGEMENT' in calls[1]['messages'][-1]['content']


def test_transport_failure_keeps_typed_reason_without_raw_provider_content():
    class Http:
        def post(self, *args, **kwargs):
            raise httpx.ReadTimeout('sensitive provider details')
    result = ai.assemble(ai.Extraction(facts=[]), 'Please send a statement.', 'test')
    result = ai_runtime.synthesize(result, 'Please send a statement.', Http(), 'local', 'qwen2.5:3b', time.monotonic()+100, [])
    assert result['aiDiagnostics']['modelSummaryReason'] == 'TIMEOUT'
    assert result['aiDiagnostics']['summaryMethod'] == 'SOURCE_BASED_DRAFT'
    assert result['proposedSummary'] == 'A statement was requested.'
    assert 'sensitive' not in json.dumps(result)


def test_length_limit_does_not_reject_a_three_sentence_short_summary():
    source = 'Please send the recent bill with the new address. I will send the bill on December 15, 2026. I will call after receipt.'
    text = 'A recent bill with the new address was requested. Submission of the bill was offered on December 15, 2026. A callback was offered after receipt.'
    result = ai.assemble(ai.Extraction(facts=[]), source, 'test')
    facts = ai.synthesis_facts(result, source)
    candidate = ai.apply_summary({**result, 'structuredFacts': facts}, [{'text': text, 'evidenceQuotes': [x['quote'] for x in facts]}], source)
    assert candidate['summaryStatus'] == 'READY'


@pytest.mark.parametrize('source,expected,forbidden', [
    ('The address on the bill does not match the address on file. Please send a recent bill. I will send it by December 15, 2026.', 'December 15, 2026', 'scheduled'),
    ('I have not sent the bill. Please wait for the updated bill.', 'has not been sent', 'bill was requested'),
    ('I will send the statement on December 15, 2026. Actually, cancel that. I cannot send it yet.', 'cancelled', 'was offered'),
])
def test_source_based_draft_preserves_known_meaning_without_repeating_dialogue(source, expected, forbidden):
    from app.ai_fallback import prepare
    original = ai.assemble(ai.Extraction(facts=[]), source, 'test')
    result = prepare(ai.unavailable(original,'UNSUPPORTED_CLAIM'),source)
    assert result['summaryStatus']=='READY'
    assert expected in result['proposedSummary'] and forbidden not in result['proposedSummary']
    assert result['summaryNotice'].startswith('A source-based draft')
    assert all(quote in source for quote in result['sourceEvidenceQuotes'])


def test_source_based_draft_does_not_guess_a_missing_object_or_appointment():
    from app.ai_fallback import prepare
    source='I will send it tomorrow. I am free on Wednesday.'
    original=ai.assemble(ai.Extraction(facts=[]),source,'test')
    assert prepare(original,source)['summaryStatus']=='UNAVAILABLE'


@pytest.mark.parametrize('source', [
    'Please send the report. I will send it tomorrow.',
    'Please send the report. I will send it on December 15.',
    'Please send the report. If it is ready, I will send it on December 15, 2026.',
])
def test_source_draft_cannot_hide_unresolved_deadline_to_appear_ready(source):
    from app.ai_fallback import prepare
    original=ai.assemble(ai.Extraction(facts=[]),source,'test')
    assert prepare(original,source)['summaryStatus']=='UNAVAILABLE'


@pytest.mark.parametrize('source', [
    'Please send the bill. Do not send the bill.',
    'Please send the bill. Please review the investment statement.',
    'Please send the bill. Please update the address.',
])
def test_source_draft_declines_if_a_separate_request_or_negation_would_be_omitted(source):
    from app.ai_fallback import prepare
    original=ai.assemble(ai.Extraction(facts=[]),source,'test')
    assert prepare(original,source)['summaryStatus']=='UNAVAILABLE'


def test_non_object_provider_envelope_is_a_typed_error_without_provider_text():
    class Response:
        def raise_for_status(self):pass
        def json(self):return ['unexpected private envelope']
    class Http:
        def post(self,*args,**kwargs):return Response()
    with pytest.raises(ai.AIError) as error:
        ai_runtime.call(Http(),'local',{'messages':[],'options':{'num_predict':100}},time.monotonic()+10,[],'summary')
    assert error.value.code=='AI_INVALID_OUTPUT' and 'private' not in error.value.message
