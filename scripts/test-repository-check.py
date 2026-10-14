"""Isolated checks: forbid tracked secrets/runtime files without printing their values."""
import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('repository_check', Path(__file__).with_name('check-repository.py'))
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


class RepositoryCheck(unittest.TestCase):
    def check_file(self, name, content):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding='utf-8')
            subprocess.run(['git', 'add', '--', name], cwd=root, check=True)
            original = guard.ROOT
            guard.ROOT = root
            try:
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    failed = guard.main()
                return failed, output.getvalue()
            finally:
                guard.ROOT = original

    def test_safe_example(self):
        self.assertFalse(self.check_file('frontend/.env.example', 'VITE_API_BASE_URL=/api/v1\n')[0])

    def test_runtime_file_denied(self):
        self.assertTrue(self.check_file('.env', 'DO_NOT_PUBLISH=example\n')[0])

    def test_credential_is_reported_without_value(self):
        value = 'AK' + 'IA' + 'Q' * 16
        failed, output = self.check_file('config.txt', value)
        self.assertTrue(failed)
        self.assertIn('aws-key', output)
        self.assertNotIn(value, output)

    def test_example_file_is_also_scanned(self):
        value = 'AK' + 'IA' + 'R' * 16
        failed, output = self.check_file('.env.example', 'AWS_ACCESS_KEY_ID=' + value)
        self.assertTrue(failed)
        self.assertNotIn(value, output)


if __name__ == '__main__':
    unittest.main()
