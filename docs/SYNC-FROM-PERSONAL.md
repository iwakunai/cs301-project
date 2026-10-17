# Update the team branch from the personal CRM

Use a separate clone of the course repository. This keeps unfinished personal work out of the transfer and preserves original authors and commits. These commands update a branch; they do not create a PR or deploy to AWS.

## 1. Check the course checkout

Run `git remote -v` and `git status --short`. Origin must point to https://github.com/cs301-itsa/project-2026-27T1-g4-t1.git. If status lists changes or an unfinished merge, stop and preserve or finish that work first.

Add the personal source once. Skip this if the remote already exists with this URL:

```powershell
git remote add personal https://github.com/kweeyf/Scrooge-Bank-CRM.git
```

## 2. Fetch and select the source commit

```powershell
git fetch origin
git switch keane-and-srikar
git pull --ff-only origin keane-and-srikar
git fetch personal main
git log -1 --oneline personal/main
```

Fetching downloads committed files; it does not copy uncommitted personal work. This transfer uses `49dc6fa9fcfc8439d698089d5fac8fc751fd0a5e`. For a future update, replace that hash with the intended source commit.

## 3. Prepare and review the merge

```powershell
git merge --no-ff --no-commit 49dc6fa9fcfc8439d698089d5fac8fc751fd0a5e
git status --short
git diff --name-only --diff-filter=U
```

If Git reports conflicts, resolve them before continuing. Open each conflicted file, keep the course repository/branch guidance and incorporate the new technical notes. Do not blindly choose an entire older migration guide over the incoming version. Remove conflict markers, then stage only resolved files, for example:

```powershell
git add -- docs/AWS-MIGRATION.md
```

Keep previously removed reporting documents deleted. Git normally retains those deletions when the incoming source did not change those paths. Inspect status and the staged diff before committing; do not restore deleted material automatically.

Keep current course documentation separate from personal knowledge-repository setup. Inspect changed Markdown, JSON receipts, links and paths for newly introduced references. Retain original Git history; do not rewrite authors or squash source commits to remove historical content.

## 4. Verify and publish the branch

```powershell
git diff --cached --check
python scripts/check-repository.py
python scripts/test-repository-check.py
```

From `frontend`, run `npm ci`, `npm run build`, `npm run test:uploads`, `npm run test:review` and `npm run test:demo-bundle`. From `backend`, use an isolated environment with `requirements-dev.txt` installed and run `python -m pytest tests -q`. From the root, `docker compose config --quiet` validates configuration without starting containers. CI additionally runs Linux OCR and isolated browser checks.

Review `git diff --cached`, stage intentional documentation changes individually, then finish the merge and push:

```powershell
git commit -m "Sync CRM updates"
git push origin keane-and-srikar
git status --short --branch
```

If push is rejected because another person updated the branch, fetch and inspect their changes; do not force push. If conflict resolution is uncertain, leave the merge uncommitted and ask for help.

## 5. Check GitHub

Open the course `keane-and-srikar` branch and check its commit and Actions result. Main is unchanged. Create the team PR yourself when ready. A push does not rebuild Docker containers, change downloaded models or reset demo data.
