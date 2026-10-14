# Preserved history and fair measurements

Original application and course commits retain author/committer identities, dates, messages and parent relationships. [Import evidence](../docs/REPOSITORY-IMPORT-AND-CONTRIBUTIONS.md) and [commit inventory](../docs/CONTRIBUTION-HISTORY.json) document baselines. Use the final exact team/source heads and refreshed statistics, not stale historical counts.

`keane-and-srikar` identifies delivery, not ownership of every line. Srikar and all other original contributors retain recorded attribution. Never rewrite authors, backdate/split commits to inflate counts or invent coauthor trailers. Work not previously recorded separately cannot be reconstructed as individual authorship from a bulk import.

From the checkout:

```sh
git log --graph --oneline --decorate --all
git shortlog -sne HEAD
git log --no-merges --numstat --format="COMMIT %H %aN <%aE>" HEAD -- backend/app frontend/src
```

Separate non-merge commits from integration merges. Distinguish all tracked content from application-source paths. Report additions/deletions and measured range; do not silently call locks/generated files/assets/docs/tests product code. Binary files have no meaningful text count. Repeated edits make additions different from unique lines written, current ownership, quality, hours or grades.

Verify each original source head is an ancestor of the delivered team head with `git merge-base --is-ancestor SOURCE_HEAD TEAM_HEAD`. The delivery receipt binds exact heads and metadata checks. PR reviews/issues/Actions history do not transfer with Git; retain separate original evidence if needed.

Publishing this branch leaves main unchanged. GitHub profile credit requires associated author emails and eligible branch inclusion. Repository contributor graphs follow default-branch ancestry and exclude merge/empty commits. Charts may therefore wait for later integration even though commits are browsable now. Do not rewrite history to force a chart.

If the user later requests integration, use a normal merge preserving ancestry; do not squash/rebase this import. No PR/merge into default main is created for this delivery.

References: [profile contribution rules](https://docs.github.com/en/account-and-profile/reference/profile-contributions-reference), [repository contributor graph](https://docs.github.com/en/repositories/viewing-activity-and-data-for-your-repository/viewing-a-projects-contributors).

Refreshed calculations: [CSV additions/deletions](../docs/CONTRIBUTION-LINE-COUNTS.csv). Reproduce from the cloned checkout with `python scripts/contribution-report.py --ref 4b268b9c454a3294a028fd3baf1f324133cbeaf6`. This measures the implementation import; later packaging-only documentation is excluded.
