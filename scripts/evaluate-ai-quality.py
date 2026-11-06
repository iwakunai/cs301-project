"""Synthetic evaluation export. Model changes and automatic quality approval forbidden.

--live-bedrock MODEL_ARN is the cloud quality gate (docs/aws-ai/README.md, Phase 2): an operator runs it
by hand with deploy credentials and AWS_ADAPTERS_ENABLED=1. It calls the same BedrockProposals adapter
as the ai-worker and records latency and Bedrock token usage per record. CI never runs it.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app import ai


def cases():
    families = json.loads((ROOT / "backend/tests/fixtures/ai-quality-cases.json").read_text(encoding="utf-8"))
    variants = ["", "Source note: routine service discussion.\n", "Saved interaction:\n", "Conversation record:\n", "Staff review source:\n"]
    return [{**family, "id": family["family"] + "-" + str(index), "source": prefix + family["source"]}
            for family in families for index, prefix in enumerate(variants)]


def task_row(tasks, expected):
    """What the draft suggested against the agent-authored expected tasks. A record, not a pass or fail."""
    found = [{key: task.get(key) for key in ("sourceQuote", "suggestedDueDate", "sourceCategory", "extractionMethod")} for task in tasks]
    quotes = [task["sourceQuote"] for task in found]
    return {"tasks": found,
            "taskIndicators": {"missing": [item for item in expected if not any(item in quote for quote in quotes)],
                               "unexpected": [quote for quote in quotes if not any(item in quote for item in expected)]}}


class UsageRecorder:
    """Wraps the Converse client to keep the token counts Bedrock reports for each call."""
    def __init__(self, client):
        self.client, self.calls = client, []

    def converse(self, **params):
        response = self.client.converse(**params)
        usage = response.get("usage", {})
        self.calls.append({key: usage.get(key) for key in ("inputTokens", "outputTokens")})
        return response


def bedrock(model_arn):
    from app.aws import providers
    recorder = UsageRecorder(providers.make_client("bedrock-runtime", read_timeout=75))
    # Evaluating a candidate model comes before approving it, so this run's allowlist is the operator's
    # explicit choice; the ai-worker itself only accepts providers.APPROVED_BEDROCK_MODELS.
    return providers.BedrockProposals(model_arn, [model_arn], client=recorder), recorder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-local", action="store_true", help="Explicitly invoke the existing configured local model; no downloads or model overrides")
    parser.add_argument("--live-bedrock", metavar="MODEL_ARN", help="Explicitly call this Singapore Bedrock foundation model or APAC inference profile (billed; operator only, AWS_ADAPTERS_ENABLED=1)")
    parser.add_argument("--split", choices=["development", "holdout"], default="development")
    parser.add_argument("--limit", type=int, default=60)
    parser.add_argument("--repeat", type=int, choices=[1,2,3], default=1)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.live_local and args.live_bedrock:
        parser.error("Choose one live provider.")
    live = args.live_local or bool(args.live_bedrock)
    provider, recorder = bedrock(args.live_bedrock) if args.live_bedrock else (None, None)
    selected = [item for item in cases() if item["split"] == args.split][:max(0, min(args.limit,60))]
    report = {"kind": "synthetic-evaluation-not-semantic-acceptance", "records": len(selected),
              "distinctFamilies": len({item["family"] for item in selected}), "liveLocal": args.live_local,
              "liveBedrock": args.live_bedrock,
              "pipelineVersion": ai.PIPELINE_VERSION, "humanReleaseReview": "PENDING",
              "limits": "Agent-authored labels and lexical indicators, not independent human grading. Five variants share each family. Holdout has not been used for prompt tuning. No automatic model selection or approval.", "rows": []}
    for case in selected:
        ai.preflight(case["source"])
        for trial in range(args.repeat if live else 1):
            row = {"id": case["id"], "family":case["family"], "split":args.split, "trial":trial+1,
                   "inputSha256":hashlib.sha256(case["source"].encode()).hexdigest(), "expected": {key:case[key] for key in ("required","forbidden","expectedTasks")},
                   "humanReview": "PENDING"}
            if live:
                started = time.monotonic()
                if recorder:
                    recorder.calls = []
                    row["bedrockCalls"] = recorder.calls
                try:
                    if provider:
                        result = provider.propose({"rawContent":case["source"]}, {})
                    else:
                        result = ai.process({"rawContent":case["source"]}, {})
                    summary = result.get("proposedSummary", "")
                    row.update(seconds=round(time.monotonic()-started,3), summaryStatus=result.get("summaryStatus"),
                               summary=summary, diagnostics=result.get("aiDiagnostics"),
                               lexicalIndicators={"requiredGroupsPresent": all(any(term.lower() in summary.lower() for term in group) for group in case["required"]),
                                                  "forbiddenPhrasesAbsent":not any(term.lower() in summary.lower() for term in case["forbidden"])},
                               **task_row(result.get("proposedUndatedTasks", []), case["expectedTasks"]))
                except ai.AIError as exc:
                    row.update(errorCode=exc.code, seconds=round(time.monotonic()-started,3))
            report["rows"].append(row)
    output = json.dumps(report, ensure_ascii=False, indent=2)+"\n"
    if args.output:
        args.output.write_bytes(output.encode("utf-8"))
    else:
        print(output)


if __name__ == "__main__":
    main()
