"""Conservative source-based draft for recognized service statements.

This is controlled paraphrase, never a transcript-copy or inferred identity.
Unsupported/ambiguous patterns retain the manual-summary path.
"""
import hashlib
import json
import re
from . import ai_quality as quality


OBJECT = r"\b(bill|statement|report|document|payslip)s?\b"


def prepare(result, text):
    from . import ai
    if result.get("unsupportedQuoteCount") or result.get("coverageNotice"):
        return result
    sentences = ai.source_sentences(text)
    # Controlled paraphrase must not hide an unresolved temporal condition to
    # obtain a READY result. Preserve the manual path for unsupported dates.
    for index, sentence in enumerate(sentences):
        future = re.search(r"\b(?:I|we)(?:['’]ll| will)\s+(?:send|submit|upload|provide)\b", sentence, re.I)
        temporal = any(pattern.search(sentence) for pattern in ai.NAMED_DATES) or re.search(r"\b(?:\d{4}-\d{2}-\d{2}|tomorrow|today|next\s+week)\b", sentence, re.I)
        if future and temporal:
            due, _, _ = ai.contextual_date_suggestion(sentence, text, {})
            cancelled = index+1 < len(sentences) and re.search(quality.CANCEL, sentences[index+1], re.I)
            if not due and not cancelled:
                return result
    draft = json.loads(json.dumps(result))
    candidates, kinds = [], set()
    def add(kind, wording, quote):
        if kind in kinds or len(candidates) >= 5:
            return
        kinds.add(kind)
        identity = "fact-" + hashlib.sha256(json.dumps(["CONTEXT", quote, "UNKNOWN"]).encode()).hexdigest()[:20]
        if not any(f.get('quote') == quote for f in draft['structuredFacts']):
            draft['structuredFacts'].append({'factId':identity,'category':'CONTEXT','quote':quote,'speaker':'UNKNOWN'})
        candidates.append({'text':wording,'evidenceQuotes':[quote]})
    def object_context(index):
        sentence = sentences[index]
        own = set(re.findall(OBJECT, sentence, re.I))
        start = index
        if not own and re.search(r"\b(?:it|one|that|this)\b", sentence, re.I):
            start = max(0,index-4)
        quote = ' '.join(sentences[start:index+1])
        # Match the exact original separator bytes, rather than the joined view.
        at = text.find(sentences[start]); end = text.find(sentence, at)+len(sentence)
        quote = text[at:end]
        objects = own or set(re.findall(OBJECT, quote, re.I))
        if len(objects) != 1 or len(quote) > 700 or text.count(sentence) != 1:
            return None, None
        return next(iter(objects)).lower(), quote
    for index, sentence in enumerate(sentences):
        obj, context = object_context(index)
        if re.search(r"\baddress\b", sentence, re.I) and re.search(r"\bbill\b",sentence,re.I) and re.search(r"does(?:n't| not) match|mismatch|outdated",sentence,re.I):
            add('problem','The bill showed an address mismatch.',sentence)
        if not obj:
            continue
        if re.search(quality.REQUEST,sentence,re.I):
            qualifier = 'recent ' if re.search(r"\b(?:recent|new|updated|latest|current)\b", sentence, re.I) else ''
            add('request',f"A {qualifier}{obj} was requested.",context)
        future_send = re.search(r"\b(?:I|we)(?:['’]ll| will)\s+(?:send|submit|upload|provide)\b",sentence,re.I)
        cancelled = index+1 < len(sentences) and re.search(quality.CANCEL,sentences[index+1],re.I)
        if future_send and cancelled:
            last = text.find(sentences[index+1], text.find(sentence))+len(sentences[index+1])
            first = text.find(context)
            add('cancelled',f"The proposed {obj} submission was cancelled.",text[first:last])
        elif future_send:
            due, provenance, reason = ai.contextual_date_suggestion(sentence,text,{})
            if due and provenance and not reason:
                add('submission',f"Submission of the {obj} was offered by {provenance['sourceText']}.",context)
            elif not re.search(r"\b(?:if|unless|might|maybe|perhaps|not|never)\b",sentence,re.I):
                add('submission',f"Submission of the {obj} was offered.",context)
        # Negative completed-action wording must be present, not inferred from
        # inability to perform a future action.
        if re.search(r"\b(?:not|haven['’]t|hasn['’]t)\s+(?:been\s+)?sent\b",sentence,re.I):
            add('pending',f"The {obj} has not been sent.",context)
    for index, sentence in enumerate(sentences):
        if re.search(r"\b(?:I|we)(?:['’]ll| will)\b",sentence,re.I) and re.search(r"\bcheck\b",sentence,re.I) and re.search(r"\bcall\b",sentence,re.I) and re.search(r"after.*recei|when.*comes in",sentence,re.I):
            add('callback','A check and callback were offered after receipt.',sentence)
        if re.search(quality.NO_ACTION,sentence,re.I):
            add('no-action','No further action is required.',sentence)
    if not candidates:
        return result
    checked = ai.apply_summary(draft,candidates,text)
    if checked['summaryStatus'] != 'READY':
        result.setdefault('aiDiagnostics',{})['sourceDraftReason']=checked.get('aiDiagnostics',{}).get('summaryReason')
        return result
    checked['summaryNotice']='A source-based draft is available. Check its meaning and dates against the full source before approval.'
    checked.setdefault('aiDiagnostics',{}).update(summaryMethod='SOURCE_BASED_DRAFT',
        modelSummaryReason=result.get('aiDiagnostics',{}).get('summaryReason'))
    return checked
