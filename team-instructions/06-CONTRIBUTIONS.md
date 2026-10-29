# Preserved Git history

Original application and course commits retain their author/committer identities, dates, messages and parent relationships. The branch name identifies this delivery; it does not assign authorship.

Inspect the history directly from the checkout:

```sh
git log --graph --oneline --decorate --all
```

PR discussions, reviews and Actions history do not transfer with Git. Publishing this branch leaves main unchanged. If the team later integrates this branch, use a normal merge to preserve the original history; do not squash or rewrite authors or dates.

No team pull request is created by this delivery. The author will create it separately.
