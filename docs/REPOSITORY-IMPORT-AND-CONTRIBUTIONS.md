# Repository import and recorded contribution evidence — 14 October 2026

The user requested that the existing CRM and contributor history be moved to the official course repository so recorded work can be inspected for assessment. This import preserves original commit objects, author/committer metadata, dates, messages and parent relationships; it does not fabricate or reattribute contributions.

## Exact baselines

- Destination: https://github.com/cs301-itsa/project-2026-27T1-g4-t1, original main `28f9f2aaab2d0c11a050b29c167b344cc4ae06df` (four commits).
- Source: https://github.com/kweeyf/Scrooge-Bank-CRM, imported main `e13eb65d6f125bb5f8b849164c4b7089592a422f` (thirteen commits).
- Current delivery branch: `keane-and-srikar`. The earlier `import/scrooge-crm-with-history` branch is historical. The two original histories have no common ancestor; a merge joins them without rewriting either one.

## Recorded authors before this import

Counts below separate ordinary commits from merge commits. A merge count is integration evidence; commit or line counts are not an assessment of effort, ownership, quality or hours.

| Recorded Git author | Original repository | Non-merge commits | Merge commits |
|---|---|---:|---:|
| kweeyf | CRM source | 5 | 3 |
| srikartejab | CRM source | 5 | 0 |
| Chee Hao | Course repository | 1 | 0 |
| iwakunai | Course repository | 2 | 1 |

[CONTRIBUTION-HISTORY.json](CONTRIBUTION-HISTORY.json) lists all seventeen original commits, timestamps, authors, subjects and parents. Original Git commits remain the authoritative metadata. Review each commit's diff and the team's task/demo/test evidence to assess actual contributions. Work that was never recorded in Git cannot be recovered as contributor commits by this import. The original pre-import application ZIP also cannot establish per-file authorship that was never recorded.

GitHub PR discussions, approvals, issues and Actions history do not move with a Git merge. Preserve the original repository and inspect its original [PR #1](https://github.com/kweeyf/Scrooge-Bank-CRM/pull/1), [PR #2](https://github.com/kweeyf/Scrooge-Bank-CRM/pull/2) and [PR #3](https://github.com/kweeyf/Scrooge-Bank-CRM/pull/3) for that separate evidence. GitHub account attribution/contributor charts depend on account/email mapping and branch inclusion; do not invent backdated commits or change other people's author identities to force a chart.

## How the reviewer must merge

If the user later requests integration, use **Create a merge commit** to preserve this history. Squash/rebase would prevent the original commit IDs/graph from becoming the direct preserved main ancestry in the intended way. This branch is published for inspection; no pull request is created and it is not self-merged. After any later approved merge, verify all recorded source and destination baselines remain ancestors of course main and refresh contribution evidence against the actual merged commit.

## Why tofu exists already

The destination's original `tofu/` starter was authored by iwakunai in commit `96ea061f7e7a93ce9b399b15645f6620aafde419` on 23 September and edited in `0d8a7178cb064533c1021bccfcc566256bcb460e` on 30 September, then merged in destination PR #1. Current main.tofu contains only the AWS provider's Singapore region, versions.tofu selects the AWS provider/OpenTofu constraints, and .terraform.lock.hcl records the provider version/checksums. No resource or module blocks remain in the current starter.

OpenTofu is an infrastructure-as-code tool and accepts .tofu/.tf configuration. The `terraform {}` language block and `.terraform.lock.hcl` name do not mean this app has already been deployed or force a Terraform CLI selection. The existing tofu files are preserved byte-for-byte in Git; no init/plan/apply/destroy or cloud API call is performed by this import. Presence of a starter alone is not a confirmed team-wide IaC ownership decision.

## Imported scope and validation limits

The app import includes frontend/backend, Docker Compose, tests, current architecture, synthetic demo documents/audio and dated evidence. Original source history was scanned for common key patterns and forbidden runtime/key-file paths: 400 unique candidate text blobs, no common-key hits or forbidden runtime paths. This is not comprehensive secret/PII certification. Synthetic local credentials remain intentionally documented; no runtime database, model weights, authenticated sessions or user-staged reset receipt is imported.

Only import documentation, active repository links and the combined README/.gitignore are adapted. Backend/frontend/Compose and existing tofu content are preserved. The source app's latest main CI already passed; destination CI must be checked independently after publication. The subsequent adapter integration adds prepared AWS service clients/offline tests while retaining local runtime defaults. Read AWS-ADAPTERS.md and TEST-EVIDENCE.md for its separate scope. This delivery does not deploy resources, reset the demo or rewrite historical author metadata.
