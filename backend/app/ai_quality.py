"""Bounded, explainable checks on draft claims; never an entailment oracle."""
import re

VERSION = "2026-10-17.1"
MAX_INPUT = 12000
MAX_CHUNKS = 4


class Rejected(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def has(pattern, text):
    return bool(re.search(pattern, text, re.I))


NEGATIVE = r"\b(?:not|never|no\s+longer|haven['’]t|hasn['’]t|didn['’]t|wasn['’]t|weren['’]t|cannot|can['’]t|won['’]t|don['’]t)\b"
CANCEL = r"\b(?:cancel\w*|disregard|ignore\s+that|forget\s+that|no\s+longer)\b"
REQUEST = r"\b(?:(?:please|could\s+you|can\s+you|would\s+you|need\s+(?:you\s+to|a|an|the))\s+(?:(?:me|us|a|an|the|to)\s+){0,2}(?:send|provide|share|submit|upload|resend|forward)|request(?:ed)?\s+(?:a|an|the|for))\b"
NO_ACTION = r"\b(?:no\s+(?:further\s+)?(?:action|follow[- ]?up)\s+(?:is\s+|was\s+)?(?:needed|required|necessary)|no\s+need\s+to\s+follow\s+up)\b"
COMPLETED = r"\b(sent|received|submitted|uploaded|closed|deleted|activated|transferred)\b"
ACTION_FORMS = r"\b(send|sent|sending|receive|received|submit|submitted|upload|uploaded|close|closed|delete|deleted|activate|activated|transfer|transferred)\b"


def events(text):
    """Observable lexical signals with exact offsets, not inferred actors."""
    result = []
    forms = {'send':'sent','sending':'sent','receive':'received','submit':'submitted','upload':'uploaded','close':'closed','delete':'deleted','activate':'activated','transfer':'transferred'}
    for match in re.finditer(ACTION_FORMS, text, re.I):
        before = re.split(r"[.!?;]|\bbut\b", text[:match.start()])[-1][-65:]
        action = match.group().lower()
        result.append({"action": forms.get(action, action), "polarity": "NEGATIVE" if has(NEGATIVE, before) else "POSITIVE",
                       "offset": match.start()})
    return result


def signals(text):
    state = "CANCELLED" if has(CANCEL, text) else (
        "TENTATIVE" if has(r"\b(?:maybe|might|perhaps|available|availability|free|if|unless)\b", text) else (
        "REQUESTED" if has(REQUEST, text) else "UNCONFIRMED"))
    return {"state": state, "events": events(text)}


def validate_claim(claim, support, source):
    # A quotation/citation proves provenance, not that its paraphrase is true.
    if has(r"\b(?:appointment|meeting|call)\b.{0,35}\b(?:arranged|scheduled|agreed|confirmed|booked|set)\b|\b(?:arranged|scheduled|agreed|confirmed|booked)\b.{0,35}\b(?:appointment|meeting|call)\b", claim):
        if not has(r"\b(?:not|no|unconfirmed|not\s+yet)\b", claim) and not has(
                r"\b(?:agreed|confirmed|scheduled|booked|arranged)\b", support):
            raise Rejected("UNSUPPORTED_ARRANGEMENT")
    if has(NO_ACTION, claim) and not has(NO_ACTION, support):
        raise Rejected("UNSUPPORTED_NO_ACTION")
    if has(r"\breschedul\w*\b", claim) and not has(r"\breschedul\w*\b", support):
        raise Rejected("UNSUPPORTED_RESCHEDULE")
    if has(r"\brequest(?:ed)?\b", claim):
        # 'Please wait' is not evidence that a bill was requested.
        object_request = has(r"\b(?:bill|statement|report|document)s?\b.{0,25}\brequest|\brequest\w*\b.{0,35}\b(?:bill|statement|report|document)s?\b", claim)
        waiting = has(r"\bwait\w*\b", claim) and has(r"\b(?:please\s+wait|ask\w*\s+to\s+wait)\b", support)
        if object_request and not waiting and not has(REQUEST, support):
            raise Rejected("UNSUPPORTED_REQUEST")
    for event in events(claim):
        matching = [value for value in events(support) if value["action"] == event["action"]]
        if matching and matching[-1]["polarity"] != event["polarity"]:
            raise Rejected("CONTRADICTED_ACTION")
        if event["polarity"] == "NEGATIVE" and not matching:
            raise Rejected("UNSUPPORTED_NEGATION")
    # A cancelled promise must not survive in isolation as an active commitment.
    if has(CANCEL, source) and has(r"\b(?:will|offered|promised|to\s+be\s+sent|submission)\b", claim) and not has(CANCEL, support):
        raise Rejected("MISSING_CANCELLATION_CONTEXT")


def input_chunks(text, passages):
    """Cover every passage or decline. No silent first/last sampling."""
    if not text.strip() or len(text) > MAX_INPUT:
        raise Rejected("INPUT_LIMIT")
    chunks, current, size = [], [], 0
    for passage in passages:
        if current and (size + len(passage) > 3400 or len(current) >= 60):
            chunks.append("\n".join(current)); current, size = [], 0
        current.append(passage); size += len(passage) + 1
    if current:
        chunks.append("\n".join(current))
    if len(chunks) > MAX_CHUNKS:
        raise Rejected("PASSAGE_LIMIT")
    return chunks


def token_estimate(text):
    # Conservative preflight estimate, not a tokenizer measurement. The model's
    # own token counts are retained separately after inference.
    return sum(1 / 3 if ord(char) < 128 else 2 for char in text)


def task_title(quote):
    meeting = re.search(r"\b(arrange|schedule|book)\s+(?:(?:a|an|the|my|our|your|next|new|client|follow[ -]up|short|another)\s+){0,5}"
                        r"(meeting|appointment)\b", quote, re.I)
    if meeting:
        follow_up = "follow-up " if re.search(r"\bfollow[ -]up\b", meeting.group(), re.I) else ""
        return meeting.group(1).capitalize() + " " + follow_up + meeting.group(2).lower()
    objects = set(re.findall(r"\b(bill|statement|report|document|payslip)s?\b", quote, re.I))
    action = re.search(r"\b(send|submit|upload|provide|review|check|collect|download|resend)\b", quote, re.I)
    if len(objects) == 1 and action:
        return action.group().capitalize() + ' ' + next(iter(objects)).lower()
    return quote[:200]
