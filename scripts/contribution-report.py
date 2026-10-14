"""Report recorded Git changes without rewriting authorship or estimating effort."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
CODE_SUFFIXES = {'.py', '.ts', '.tsx', '.js', '.mjs', '.css', '.html', '.sql'}


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True, encoding='utf-8').rstrip('\r\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ref', default='HEAD')
    parser.add_argument('--json', default='docs/CONTRIBUTION-HISTORY.json')
    parser.add_argument('--csv', default='docs/CONTRIBUTION-LINE-COUNTS.csv')
    args = parser.parse_args()
    head = git('rev-parse', args.ref)
    commits, authors = [], defaultdict(lambda: dict(non_merge_commits=0, merge_commits=0,
        all_text_added=0, all_text_deleted=0, application_source_added=0, application_source_deleted=0,
        binary_changes=0))
    for sha in git('rev-list', '--reverse', head).splitlines():
        values = git('show', '-s', '--format=%H%x1f%an%x1f%ae%x1f%aI%x1f%cn%x1f%ce%x1f%cI%x1f%P', sha).split('\x1f')
        # Commit messages remain in the original Git objects; do not copy them
        # into a current delivery document as application setup instructions.
        record = dict(zip(('sha', 'author', 'author_email', 'author_date', 'committer',
                           'committer_email', 'committer_date', 'parents'), values))
        record['parents'] = record['parents'].split()
        commits.append(record)
        total = authors[(record['author'], record['author_email'])]
        if len(record['parents']) > 1:
            total['merge_commits'] += 1
            continue
        total['non_merge_commits'] += 1
        for line in git('show', '--format=', '--numstat', '--no-renames', sha, '--').splitlines():
            if not line:
                continue
            added, deleted, name = line.split('\t', 2)
            if added == '-' or deleted == '-':
                total['binary_changes'] += 1
                continue
            total['all_text_added'] += int(added)
            total['all_text_deleted'] += int(deleted)
            if name.startswith(('backend/app/', 'frontend/src/')) and Path(name).suffix in CODE_SUFFIXES:
                total['application_source_added'] += int(added)
                total['application_source_deleted'] += int(deleted)
    rows = [dict(author=name, author_email=email, **counts) for (name, email), counts in sorted(authors.items())]
    source_heads = {'original_course_main': '28f9f2aaab2d0c11a050b29c167b344cc4ae06df',
                    'merged_application_main': '4670cf7a36c1cb80903b98f2e1512eee535795a2',
                    'dated_followup_application_head': '3ba54d87041868edf3a7c2a21b31bac0e598a86d',
                    'task_filter_application_head': '674eeb3fed6e739bd72c5d725ed451382ab33cc7'}
    for label, source in source_heads.items():
        subprocess.run(['git', 'merge-base', '--is-ancestor', source, head], cwd=ROOT, check=True)
    report = {'schema': 1, 'captured_through_commit': head, 'source_heads': source_heads,
        'all_source_heads_preserved_as_ancestors': True, 'commit_count': len(commits),
        'method': 'Exact Git authors/emails. Non-merge numstat with rename detection disabled. Application source is selected text-code suffixes under backend/app and frontend/src. Blank lines/comments count as text lines. Binary changes have no line count. Merge resolution changes are excluded from numstat.',
        'limits': 'Additions/deletions are recorded change volume, not unique lines personally written, hours, quality or task ownership. Imports retain the recorded importing author; unrecorded prior coauthorship cannot be recovered. Profile charts depend on account-email association and default-branch integration.',
        'authors': rows, 'commits': commits}
    for name in (args.json, args.csv):
        target = (ROOT / name).resolve()
        if not target.is_relative_to(ROOT) or target.suffix not in {'.json', '.csv'}:
            raise ValueError('Report output must be a JSON/CSV path in this checkout.')
        target.parent.mkdir(parents=True, exist_ok=True)
    (ROOT / args.json).write_bytes((json.dumps(report, indent=2) + '\n').encode())
    with (ROOT / args.csv).open('w', encoding='utf-8', newline='') as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    print(json.dumps({'captured_through_commit': head, 'commits': len(commits), 'authors': rows}, indent=2))


if __name__ == '__main__':
    main()
