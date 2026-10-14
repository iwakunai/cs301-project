# Preserved commits and recorded contribution changes — 15 October 2026

This branch joins the original course and application histories without rewriting commits, authors, timestamps or parents. The branch name identifies the delivery; it does not assign shared authorship.

## Exact implementation snapshots

- Course repository: https://github.com/cs301-itsa/project-2026-27T1-g4-t1
- Branch: `keane-and-srikar`; no course pull request is created and main remains unchanged.
- Original course main: `28f9f2aaab2d0c11a050b29c167b344cc4ae06df`.
- Merged application main with AWS adapters: `4670cf7a36c1cb80903b98f2e1512eee535795a2`.
- Dated-followup application head: `3ba54d87041868edf3a7c2a21b31bac0e598a86d`.
- Latest application source including task filters: `674eeb3fed6e739bd72c5d725ed451382ab33cc7`.
- Team implementation import: `4b268b9c454a3294a028fd3baf1f324133cbeaf6`.
- The report covers all37 commits reachable through this implementation import. The subsequent refresh of delivery metadata is excluded from these figures; use git rev-parse HEAD for the published branch head.

## Measured Git changes

| Recorded author | Non-merge commits | Merge commits | App source additions | App source deletions | All text additions | All text deletions |
|---|---:|---:|---:|---:|---:|---:|
| Chee Hao | 1 | 0 | 0 | 0 | 1 | 0 |
| iwakunai | 2 | 1 | 0 | 0 | 92 | 19 |
| kweeyf | 15 | 13 | 16614 | 42 | 47833 | 144 |
| srikartejab | 5 | 0 | 2264 | 3478 | 4833 | 3545 |

Application source means selected text-code suffixes under `backend/app` and `frontend/src`, including comments/blank lines. All-text figures also include documentation, tests and lock files. Binary files have no text-line count. Rename detection is disabled and merge-resolution changes are excluded. Repeated edits/imports mean these are additions/deletions, not unique lines personally written, hours, quality or grades. A bulk import retains its recorded author; previously unrecorded individual contributions cannot be reconstructed.

[Machine-readable metadata](CONTRIBUTION-HISTORY.json), [CSV calculations](CONTRIBUTION-LINE-COUNTS.csv) and [reproducible Git report script](../scripts/contribution-report.py) are included. The script verifies every named source head remains an ancestor. Original messages and full diffs remain in Git; no authorship is fabricated or reassigned.

## Assessment and future integration

Srikar's five recorded original commits remain unchanged, together with all other contributor commits. PR discussions, approvals and Actions history do not transfer as Git objects. Inspect the recorded commits and supporting tests/demo/task evidence together.

GitHub contributor/profile charts may wait for default-branch integration and associated author emails. A pushed feature branch is inspectable now but does not guarantee chart credit. When the user later requests integration, preserve ancestry with a normal merge; do not squash/rebase this history import.

[GitHub profile contribution rules](https://docs.github.com/en/account-and-profile/reference/profile-contributions-reference) and [repository contributor graph](https://docs.github.com/en/repositories/viewing-activity-and-data-for-your-repository/viewing-a-projects-contributors).

## Technical scope

Backend/frontend/Compose/architecture payload matches the tested application source head. SDK adapter code exists but current runtime uses local integrations. Existing OpenTofu starter files remain unchanged; they are not a deployed CRM stack or a settled infrastructure-owner decision. No AWS apply/destroy, shared demo reset, credentials or model weights are delivered.
