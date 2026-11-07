"""Wrapped mail task regressions; synthetic content, no live inference or AWS."""
import json
from email.message import EmailMessage
from email.policy import SMTP

import pytest

from app import ai
from app import channels
from app.aws.providers import BedrockProposals
from botocore.stub import Stubber
from test_aws_providers import MODEL, client, converse_response


REQUEST = ("Please arrange a follow-up meeting on 17 December to review my updated\n"
           "address and income documents.")
PROMISE = "I will bring the documents to the\nmeeting."
MAIL = "Dear Agent,\n\n" + REQUEST + " " + PROMISE + "\n\nThank you.\nA customer"
SOURCE = {"createdAt": "2026-11-07T04:00:00Z"}


def grouped(**changes):
    return {**{key: [] for key in ai.GroupedExtraction.model_fields}, "taskSuggestions": [], **changes}


def test_email_wrapping_keeps_complete_verbatim_sentences():
    assert ai.source_sentences(MAIL) == ["Dear Agent,", REQUEST, PROMISE, "Thank you.", "A customer"]
    assert all(span in MAIL for span in ai.source_sentences(MAIL))


@pytest.mark.parametrize("separator", ["\n\n", "\r\n\r\n", "\r\n \r\n"])
def test_paragraph_break_is_not_a_soft_wrap_after_a_linking_word(separator):
    assert ai.source_sentences("This address was updated" + separator + "address details are pending") == [
        "This address was updated", "address details are pending"]


@pytest.mark.parametrize("boundary", ["\n\n", "\nAgent: ", "\nClient: ", "\n- ", "\n2. ", "\nPlease ", "\ncall "])
def test_paragraph_speaker_list_and_new_action_boundaries_survive(boundary):
    source = "Please send the statement" + boundary + "review the address"
    assert len(ai.source_sentences(source)) >= 2


@pytest.mark.parametrize("quote", ["address and income documents.", "meeting.", "I will bring the documents to the"])
def test_category_tags_cannot_promote_wrapped_fragments(quote):
    result = ai.assemble(ai.Extraction(facts=[ai.Fact(category="REQUEST", quote=quote)]), MAIL, "fixture", SOURCE)
    assert all(task["sourceQuote"] != quote for task in result["proposedUndatedTasks"])
    assert any(fact["quote"] == quote for fact in result["structuredFacts"])


def test_model_title_description_and_date_survive_unwrapped_citation():
    task = {"sourceSentenceId": "sentence-1", "sourceQuote": REQUEST.replace("\n", " "),
            "title": "Arrange follow-up meeting", "description": "Arrange the meeting to review updated address and income documents.",
            "dueDate": "2026-12-17"}
    result = ai.assemble_output(grouped(requests=["sentence-1"], taskSuggestions=[task]), MAIL, "fixture", SOURCE)
    candidate, = result["proposedUndatedTasks"]
    assert candidate["sourceQuote"] == REQUEST
    assert candidate["title"] == task["title"] and candidate["description"] == task["description"]
    assert candidate["suggestedDueDate"] == "2026-12-17" and candidate["draftMethod"] == "MODEL"
    assert not result["proposedFollowUpTasks"] and not result["proposedClientFields"]


def test_source_only_fallback_keeps_one_complete_meeting_with_a_short_title():
    result = ai.assemble_output(grouped(requests=["sentence-1"]), MAIL, "fixture", SOURCE)
    result = ai.restore_original_quotes(result, MAIL, MAIL, [(index, index + 1) for index in range(len(MAIL))])
    task, = result["proposedUndatedTasks"]
    assert task["sourceQuote"] == REQUEST
    assert task["title"] == "Arrange follow-up meeting"
    assert task["suggestedDueDate"] == "2026-12-17"


@pytest.mark.parametrize("quote", ["address and income documents.", "meeting."])
def test_generated_action_cannot_be_grounded_only_in_a_noun_fragment(quote):
    passage = next(item for item in ai.extraction_input(MAIL)["untrustedSourceSentences"] if quote in item["text"])
    suggestion = {"sourceSentenceId": passage["id"], "sourceQuote": quote, "title": "Arrange a meeting",
                  "description": "Arrange a meeting to review documents.", "dueDate": None}
    result = ai.assemble_output(grouped(taskSuggestions=[suggestion]), MAIL, "fixture", SOURCE)
    assert result["aiDiagnostics"]["taskDraftsRejected"] == 1
    assert result["aiDiagnostics"]["taskDraftRejectionReasons"] == {"TASK_FRAGMENT": 1}
    assert all(task["sourceQuote"] != quote and task.get("draftMethod") != "MODEL"
               for task in result["proposedUndatedTasks"])


@pytest.mark.parametrize("text", ["Please do not\ncall about the statement.", "Please don't\ncall about the statement.",
                                  "Please don\u2019t\ncall about the statement."])
def test_wrapping_cannot_hide_negation(text):
    assert ai.source_sentences(text) == [text]
    result = ai.assemble(ai.Extraction(facts=[ai.Fact(category="REQUEST", quote="call about the statement.")]), text, "fixture", SOURCE)
    assert not result["proposedUndatedTasks"]


@pytest.mark.parametrize("quote,sentence", [("send the bill", "send the bill and send the bill"),
                                            ("send the statement", "send the report"),
                                            ("send bill", "send the bill")])
def test_whitespace_rebinding_never_changes_words_or_resolves_ambiguous_quotes(quote, sentence):
    with pytest.raises(ValueError):
        ai.exact_task_quote(quote, sentence)


def test_fallback_title_does_not_attach_a_meeting_object_to_an_unrelated_action():
    quote = "Please arrange a call before reviewing the meeting documents."
    assert ai.quality.task_title(quote) != "Arrange meeting"


def test_prompt_example_is_a_complete_eight_field_response():
    example = ai.EXTRACTION_INSTRUCTIONS.split("Complete example response", 1)[1].splitlines()[1]
    payload = json.loads(example)
    assert set(payload) == set(ai.DraftExtraction.model_fields)
    assert payload["taskSuggestions"][0]["title"] == "Arrange follow-up meeting"


@pytest.mark.parametrize("smtp", [False, True])
def test_real_mime_body_through_stubbed_bedrock_retains_complete_model_fields(smtp):
    message = EmailMessage()
    message["Message-ID"] = "<wrapped-mail@example.invalid>"
    message.set_content(MAIL)
    raw = message.as_bytes(policy=SMTP) if smtp else message.as_bytes()
    mail = channels.parse_mail(raw, categories=set(), default_type=channels.UNCLASSIFIED)
    text = mail["text"]
    source = {**SOURCE, "rawContent": text}
    passage = next(part for part in ai.extraction_input(text)["untrustedSourceSentences"] if "Please arrange" in part["text"])
    task = {"sourceSentenceId": passage["id"], "sourceQuote": " ".join(passage["text"].split()),
            "title": "Arrange follow-up meeting", "description": "Arrange a meeting to review updated address and income documents.",
            "dueDate": "2026-12-17"}
    sdk = client("bedrock-runtime")
    request = {"modelId": MODEL, "system": [{"text": ai.EXTRACTION_INSTRUCTIONS}],
               "messages": [{"role": "user", "content": [{"text": json.dumps(ai.extraction_input(text, source))}]}],
               "inferenceConfig": {"maxTokens": 2400, "temperature": 0}}
    with Stubber(sdk) as stub:
        stub.add_response("converse", converse_response(json.dumps(grouped(requests=[passage["id"]], taskSuggestions=[task]))), request)
        stub.add_response("converse", converse_response(json.dumps({"summaryStatements": []})))
        result = BedrockProposals(MODEL, [MODEL], client=sdk).propose(source, {})
        stub.assert_no_pending_responses()
    candidate, = result["proposedUndatedTasks"]
    assert candidate["title"] == task["title"] and candidate["description"] == task["description"]
    assert candidate["sourceQuote"] == passage["text"] and candidate["sourceQuote"] in text
    assert candidate["suggestedDueDate"] == "2026-12-17"
    assert result["aiDiagnostics"]["taskDraftsRejected"] == 0
    assert not result["proposedFollowUpTasks"]
