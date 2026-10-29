"""Synthetic evaluation export. Model changes and automatic quality approval forbidden."""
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-local", action="store_true", help="Explicitly invoke the existing configured local model; no downloads or model overrides")
    parser.add_argument("--split", choices=["development", "holdout"], default="development")
    parser.add_argument("--limit", type=int, default=60)
    parser.add_argument("--repeat", type=int, choices=[1,2,3], default=1)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    selected = [item for item in cases() if item["split"] == args.split][:max(0, min(args.limit,60))]
    report = {"kind": "synthetic-evaluation-not-semantic-acceptance", "records": len(selected),
              "distinctFamilies": len({item["family"] for item in selected}), "liveLocal": args.live_local,
              "pipelineVersion": ai.PIPELINE_VERSION, "humanReleaseReview": "PENDING",
              "limits": "Agent-authored labels and lexical indicators, not independent human grading. Five variants share each family. Holdout has not been used for prompt tuning. No automatic model selection or approval.", "rows": []}
    for case in selected:
        ai.preflight(case["source"])
        for trial in range(args.repeat if args.live_local else 1):
            row = {"id": case["id"], "family":case["family"], "split":args.split, "trial":trial+1,
                   "inputSha256":hashlib.sha256(case["source"].encode()).hexdigest(), "expected": {key:case[key] for key in ("required","forbidden")},
                   "humanReview": "PENDING"}
            if args.live_local:
                started = time.monotonic()
                try:
                    result = ai.process({"rawContent":case["source"]}, {})
                    summary = result.get("proposedSummary", "")
                    row.update(seconds=round(time.monotonic()-started,3), summaryStatus=result.get("summaryStatus"),
                               summary=summary, diagnostics=result.get("aiDiagnostics"),
                               lexicalIndicators={"requiredGroupsPresent": all(any(term.lower() in summary.lower() for term in group) for group in case["required"]),
                                                  "forbiddenPhrasesAbsent":not any(term.lower() in summary.lower() for term in case["forbidden"])})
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
