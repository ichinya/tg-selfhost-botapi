"""Ensure diagnostic files cannot pass the rendered-site checker."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class DiagnosticPublicationTest(unittest.TestCase):
    def test_update_instructions_keep_nonroot_and_files_overrides(self):
        for language, heading in (('en', '## Update an installation'), ('ru', '## Обновление установки')):
            with self.subTest(language=language):
                text = (ROOT / 'docs' / language / 'maintenance.md').read_text(encoding='utf-8')
                section = text.split(heading, 1)[1].split('\n## ', 1)[0]
                for value in ('compose/nonroot.yml', 'compose/files.yml', 'BOTAPI_STATE_SOURCE'):
                    self.assertIn(value, section)

    def test_private_storage_stays_excluded_from_git_and_pages(self):
        self.assertIn('/logs', (ROOT / '.gitignore').read_text(encoding='utf-8').splitlines())
        config = (ROOT / '_config.yml').read_text(encoding='utf-8')
        self.assertIn('  - logs', config.split('exclude:', 1)[1].split('navigation:', 1)[0])

    def test_locales_describe_the_same_helper_contract(self):
        for language in ('en', 'ru'):
            with self.subTest(language=language):
                migration = (ROOT / 'docs' / language / 'migration.md').read_text(encoding='utf-8')
                configuration = (ROOT / 'docs' / language / 'configuration.md').read_text(encoding='utf-8')
                maintenance = (ROOT / 'docs' / language / 'maintenance.md').read_text(encoding='utf-8')
                reference = (ROOT / 'docs' / language / 'reference.md').read_text(encoding='utf-8')
                for setting in ('MIGRATION_CONNECT_TIMEOUT', 'MIGRATION_REQUEST_DEADLINE', '1..60', '1..300'):
                    self.assertIn(setting, reference)
                    self.assertNotIn(setting, configuration)
                    self.assertNotIn(setting, migration)
                for field in ('CONFIRMED_REJECTION', 'NOT_SENT', 'logs/migration', 'intent.json',
                              'receipt.json', 'summary.json', 'transport-error.txt', 'raw-curl'):
                    self.assertIn(field, maintenance)
                for field in ('getWebhookInfo', 'exit 3'):
                    self.assertIn(field, reference)
                for field in ('UNKNOWN', '0700', '0600', 'binding.key', 'deployment.json', 'trust_file',
                              'chmod 600 helper.json', 'python3 botapi-migrator.pyz --config helper.json',
                              'ssh -N -L 8765:127.0.0.1:8765'):
                    self.assertIn(field, migration)
                for name in ('botapi-migrator.pyz', 'helper.example.json'):
                    url_path = 'assets/downloads/' + name
                    self.assertIn('https://ichinya.github.io/tg-selfhost-botapi/' + url_path, migration)
                    self.assertTrue((ROOT / url_path).is_file())

    def test_docs_workflow_checks_fresh_build_with_synthetic_sentinel(self):
        workflow = (ROOT / '.github/workflows/docs.yml').read_text(encoding='utf-8')
        self.assertLess(workflow.index('mkdir -p logs/migration'), workflow.index('actions/jekyll-build-pages'))
        self.assertIn('test ! -e .site-check/logs/migration/issue11-sentinel.txt', workflow)
        self.assertIn('tools/check_docs.py .site-check', workflow)

    def test_logs_are_rejected_from_complete_site(self):
        with tempfile.TemporaryDirectory() as directory:
            site = Path(directory)
            pages = ["index.html", "docs/index.html", "contributing.html"]
            for language in ("en", "ru"):
                pages.extend(f"docs/{language}/{name}.html" for name in
                             ("index", "getting-started", "configuration", "migration", "maintenance"))
            for name in pages:
                path = site / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("<!doctype html><html></html>", encoding="utf-8")
            (site / "tg_selfhost_botapi_migrator.html").write_bytes(
                (ROOT / "tg_selfhost_botapi_migrator.html").read_bytes())
            shutil.copytree(ROOT / 'assets', site / 'assets', dirs_exist_ok=True)
            command = [sys.executable, str(ROOT / "tools/check_docs.py"), str(site)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            sentinel = site / "logs/migration/issue11-sentinel.txt"
            sentinel.parent.mkdir(parents=True)
            sentinel.write_text("synthetic", encoding="utf-8")
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Non-documentation content published: logs", result.stderr)
            sentinel.unlink()
            sentinel.parent.rmdir()
            sentinel.parent.parent.rmdir()
            (site / 'tg_selfhost_botapi_migrator.html').write_bytes(b'changed copy')
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('The original migrator must be copied without changes', result.stderr)


if __name__ == "__main__":
    unittest.main()
