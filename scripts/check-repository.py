"""Read-only tracked-file guard. Reports paths/rules, never matching secret values."""
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BLOCKED_PARTS = {'.venv', 'venv', 'node_modules', '__pycache__', '.pytest_cache', '.local', '.aws', '.sessions', '.terraform', '.aws-sam', 'cdk.out', 'models', 'model-cache'}
BLOCKED_SUFFIXES = {'.db', '.sqlite', '.sqlite3', '.key', '.pem', '.p12', '.pfx', '.zip', '.pyc', '.tfstate', '.tfvars', '.tfplan'}
BLOCKED_NAMES = {'credentials', 'credentials.json', 'cookies.json', 'auth.json'}
TEXT_SUFFIXES = {'.py', '.ts', '.tsx', '.js', '.mjs', '.cjs', '.md', '.txt', '.json', '.yml', '.yaml', '.html', '.conf', '.drawio', '.svg'}
PATTERNS = {
    'private-key': re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
    'aws-key': re.compile(r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b'),
    'github-token': re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b'),
    'provider-key': re.compile(r'\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{30,}\b'),
}


def main():
    tracked = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode('utf-8').split('\0')
    errors = []
    count = 0
    for name in filter(None, tracked):
        count += 1
        path = ROOT / name
        if (set(path.relative_to(ROOT).parts) & BLOCKED_PARTS or path.suffix.lower() in BLOCKED_SUFFIXES
                or path.name in BLOCKED_NAMES or (path.name.startswith('.env') and path.name != '.env.example')):
            errors.append(name + ': forbidden tracked runtime/secret path')
        if path.is_symlink() or not path.is_file():
            errors.append(name + ': missing or symbolic-link tracked file')
            continue
        if path.stat().st_size > 45 * 1024 * 1024:
            errors.append(name + ': oversized file; review separately')
        if path.suffix.lower() in TEXT_SUFFIXES or path.name in {'Dockerfile', '.env.example'}:
            content = path.read_text(encoding='utf-8-sig', errors='replace')
            for rule, pattern in PATTERNS.items():
                for match in pattern.finditer(content):
                    errors.append(f'{name}:{content.count(chr(10), 0, match.start()) + 1}: {rule}')
    print('\n'.join(errors) if errors else f'PASS: {count} tracked files; path/common-key checks only, not comprehensive security or PII certification')
    return bool(errors)


if __name__ == '__main__':
    sys.exit(main())
