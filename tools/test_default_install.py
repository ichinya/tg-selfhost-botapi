"""Contracts for the minimal installation and optional observability."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]

class DefaultInstallTests(unittest.TestCase):
    def test_minimal_env_and_services(self):
        env = (ROOT / '.env.example').read_text()
        self.assertEqual(['API_ID', 'API_HASH'], re.findall(r'(?m)^([A-Z][A-Z0-9_]*)=', env))
        base = (ROOT / 'docker-compose.yml').read_text()
        self.assertEqual(['botapi', 'gateway'], re.findall(r'(?m)^  ([a-z][a-z0-9_]*):$', base.split('\nvolumes:')[0]))
        self.assertNotIn('18081', base)
        self.assertNotIn('build:', base)
        self.assertIn('TELEGRAM_STAT: "false"', base)
        self.assertNotIn('observer:', (ROOT / 'compose/build.yml').read_text())

    def test_quick_start_uses_only_the_default_compose_command(self):
        for language, heading, verify in [('en', 'Start', 'Verify'), ('ru', 'Запуск', 'Проверка')]:
            with self.subTest(language=language):
                guide = (ROOT / 'docs' / language / 'getting-started.md').read_text(encoding='utf-8')
                self.assertEqual(guide.count(f'\n## {heading}\n'), 1)
                start = guide.split(f'\n## {heading}\n')[1].split(f'\n## {verify}\n')[0]
                commands = re.findall(r'^(?:sudo |docker ).*$', start, re.MULTILINE)
                self.assertEqual(commands, ['docker compose up -d'])
                self.assertNotIn('git clone', start)
                raw = 'https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main'
                for source, target in [('install/docker-compose.yml', 'docker-compose.yml'), ('.env.example', '.env')]:
                    self.assertIn(f'curl -fL -o {target} {raw}/{source}', start)

    def test_overlay_is_private(self):
        overlay = (ROOT / 'compose/observability.yml').read_text()
        self.assertIn('${MGMT_BIND:-127.0.0.1}:18081:81', overlay)
        self.assertEqual(2, overlay.count('${TELEGRAM_STAT:-false}'))
