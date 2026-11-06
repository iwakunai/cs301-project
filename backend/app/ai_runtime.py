"""Bounded local requests and summary repair; no database or approval access."""
import hashlib
import json
import os
import time
import httpx
from . import ai_quality as quality


def call(http, endpoint, payload, deadline, stages, stage):
    from .ai import AIError
    remaining = deadline - time.monotonic()
    if remaining <= 3:
        raise AIError("AI_TIMEOUT", "Processing ran out of time.")
    prompt = json.dumps(payload["messages"], ensure_ascii=False)
    if quality.token_estimate(prompt) + payload["options"]["num_predict"] > 7800:
        raise AIError("AI_TOKEN_LIMIT", "Use a shorter source or write a summary.")
    start = time.monotonic()
    try:
        response = http.post(endpoint + "/api/chat", json=payload,
                             timeout=httpx.Timeout(min(70, remaining), connect=5))
        response.raise_for_status()
        body = response.json()
        if not isinstance(body, dict):
            raise ValueError("Unexpected response envelope")
        metric = {"stage": stage, "elapsedMs": round((time.monotonic()-start)*1000)}
        for key in ("load_duration", "prompt_eval_count", "prompt_eval_duration", "eval_count", "eval_duration"):
            if type(body.get(key)) is int and body[key] >= 0:
                metric[key] = body[key]
        stages.append(metric)
        if body.get("done") is not True or body.get("done_reason", "stop") != "stop":
            raise AIError("AI_INCOMPLETE_OUTPUT", "The model stopped before completing this stage.")
        content = body["message"]["content"]
        if not isinstance(content, str) or len(content.encode()) > 32000:
            raise AIError("AI_OUTPUT_LIMIT", "Model output exceeded its bound.")
        return json.loads(content)
    except AIError:
        raise
    except httpx.TimeoutException:
        stages.append({"stage": stage, "reason": "TIMEOUT"})
        raise AIError("AI_TIMEOUT", "Summary processing ran out of time.") from None
    except httpx.HTTPError:
        stages.append({"stage": stage, "reason": "TRANSPORT"})
        raise AIError("AI_TRANSPORT", "The model service was temporarily unavailable.") from None
    except (ValueError, KeyError, TypeError):
        stages.append({"stage": stage, "reason": "MALFORMED"})
        raise AIError("AI_INVALID_OUTPUT", "The model response could not be read safely.") from None


def synthesize(result, text, http, endpoint, model, deadline, stages):
    from . import ai
    previous = None
    for attempt in range(2):
        if attempt and deadline - time.monotonic() < 12:
            break
        messages = ai.synthesis_messages(result, text)
        if attempt:
            code = result.get("aiDiagnostics", {}).get("summaryReason", "UNSUPPORTED_CLAIM")
            if previous is not None:
                messages.append({"role": "assistant", "content": json.dumps(previous)})
            guidance = {
                "UNSUPPORTED_ACTOR": "Remove sender/receiver, names and personal pronouns; describe the object and action impersonally.",
                "UNSUPPORTED_NUMERIC": "Copy dates and numbers exactly from current cited passages, never the example.",
                "UNSUPPORTED_OBJECT": "Cite the earlier passage naming the bill/document as well as the action, or omit the unsupported object.",
                "UNSUPPORTED_CERTAINTY": "Do not call a promise scheduled, agreed or confirmed. Say offered or mentioned. Keep cancellations explicit.",
                "UNSUPPORTED_NEGATION": "Cite the passage that explicitly negates sending; include all supporting passages, or omit the unsupported clause.",
                "UNSUPPORTED_REQUEST": "Describe only the actual request. Please wait is a request to wait, not to send a bill.",
                "MISSING_DEADLINE": "The summary omitted an explicit action deadline. Include these source-supported dates: " + ", ".join(ai.required_summary_dates(result, text)) + ". Cite the promise and its object context. Do not omit a deadline to avoid validation.",
            }.get(code, "Use shorter faithful sentences, with all qualifying context and no unsupported details.")
            messages.append({"role": "user", "content": "Correct this draft: " + code + ". " + guidance + " Keep supported content and return the corrected JSON. Availability is not an appointment. Preserve cancellation and negation."})
        payload = {"model": model, "stream": False, "format": ai.synthesis_schema(result, text), "keep_alive": "1m",
                   "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 900}, "messages": messages}
        try:
            output = call(http, endpoint, payload, deadline, stages, "summary" if not attempt else "summary_repair")
            previous = output
            result = ai.apply_synthesis(result, output, text)
            if result["summaryStatus"] != "READY" and stages:
                stages[-1]["reason"] = result.get("aiDiagnostics", {}).get("summaryReason", "UNSUPPORTED_CLAIM")
        except ai.AIError as exc:
            code = {"AI_TIMEOUT": "TIMEOUT", "AI_TRANSPORT": "TRANSPORT", "AI_INCOMPLETE_OUTPUT": "INCOMPLETE", "AI_TOKEN_LIMIT": "TOKEN_LIMIT"}.get(exc.code, "MALFORMED")
            result = ai.unavailable(result, code)
            break
        if result["summaryStatus"] == "READY":
            break
    result.setdefault("aiDiagnostics", {}).update(stages=stages, model=model,
        promptSha256=hashlib.sha256((ai.EXTRACTION_INSTRUCTIONS + ai.SYNTHESIS_INSTRUCTIONS).encode()).hexdigest())
    if result['summaryStatus'] != 'READY':
        from .ai_fallback import prepare
        result = prepare(result,text)
    return result


def propose(source, client):
    from . import ai
    started = time.monotonic()
    original = source.get("transcribedText") or source.get("rawContent", "")
    text, mapping = ai.minimize_mapped(original, client)
    chunks = ai.preflight(text)
    model = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
    endpoint = os.getenv("OLLAMA_URL", "http://ollama:11434")
    stages, facts, task_drafts, unsupported = [], [], [], 0
    with httpx.Client(timeout=httpx.Timeout(70, connect=5), follow_redirects=False) as http:
        for chunk in chunks:
            payload = {"model": model, "stream": False, "format": ai.extraction_schema(chunk), "keep_alive": "1m",
                       "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 2400},
                       "messages": [{"role": "system", "content": ai.EXTRACTION_INSTRUCTIONS},
                                    {"role": "user", "content": json.dumps(ai.extraction_input(chunk, source))}]}
            output = call(http, endpoint, payload, started + 165, stages, "extraction")
            part = ai.assemble_output(output, chunk, model, source)
            unsupported += part["unsupportedQuoteCount"]
            facts.extend(ai.Fact(category=f["category"], quote=f["quote"], speaker=f["speaker"]) for f in part["structuredFacts"])
            # Keep the chunk's validated wording; IDs are rebound to the complete
            # source below rather than incorrectly reusing chunk-local IDs.
            task_drafts.extend(task for task in part["proposedUndatedTasks"] if task.get("draftMethod") == "MODEL")
        result = ai.assemble(ai.Extraction(facts=facts), text, model, source)
        sentences = ai.extraction_input(text)["untrustedSourceSentences"]
        drafts = [{"sourceSentenceId": passage["id"], "sourceQuote": task["sourceQuote"],
                   "title": task["title"], "description": task["description"], "dueDate": task["suggestedDueDate"]}
                  for task in task_drafts for passage in sentences if task["sourceQuote"] in passage["text"]]
        ai.apply_task_suggestions(result, drafts[:12], text, source)
        result["unsupportedQuoteCount"] = unsupported
        if unsupported:
            result["reviewIssues"].append(ai.review_issue("SOURCE_COVERAGE", "Some extracted passages were unsupported. Review the complete source."))
            result = ai.unavailable(result, "SOURCE_COVERAGE")
        else:
            result = synthesize(result, text, http, endpoint, model, started + 165, stages)
        result.setdefault("aiDiagnostics", {}).update(stages=stages, chunkCount=len(chunks), coverageComplete=True,
            pipelineVersion=ai.PIPELINE_VERSION, validatorVersion=quality.VERSION, model=model,
            inputSha256=hashlib.sha256(text.encode()).hexdigest())
    return ai.restore_original_quotes(result, original, text, mapping)


def retry_summary(proposal, source, client):
    from . import ai
    original = source.get("transcribedText") or source.get("rawContent", "")
    text, mapping = ai.minimize_mapped(original, client)
    ai.preflight(text)
    result = json.loads(json.dumps(proposal))
    for fact in result.get("structuredFacts", []):
        fact["quote"] = ai.minimize(fact["quote"], client)
    result["sourceEvidenceQuotes"] = [ai.minimize(quote, client) for quote in result.get("sourceEvidenceQuotes", [])]
    with httpx.Client(timeout=httpx.Timeout(70, connect=5), follow_redirects=False) as http:
        result = synthesize(result, text, http, os.getenv("OLLAMA_URL", "http://ollama:11434"),
                            os.getenv("OLLAMA_MODEL", "qwen2.5:3b"), time.monotonic()+165, [])
    return ai.restore_original_quotes(result, original, text, mapping)
