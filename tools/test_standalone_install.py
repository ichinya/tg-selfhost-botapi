"""Resolve the standalone Compose installer from a clean two-file installation."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from generate_install import OUTPUT, ROOT


class StandaloneInstallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('docker') or subprocess.run(
                ['docker', 'compose', 'version'], capture_output=True).returncode:
            raise unittest.SkipTest('Docker Compose CLI unavailable')

    def test_only_host_input_besides_env_is_the_data_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            install = Path(directory)
            shutil.copyfile(OUTPUT, install / 'docker-compose.yml')
            (install / '.env').write_text('API_ID=12345\nAPI_HASH=fixture-only\n', encoding='utf-8')
            # Isolate interpolation from the developer's environment and checkout.
            model = json.loads(subprocess.check_output(
                ['docker', 'compose', '-p', 'install-check', 'config', '--format', 'json'],
                cwd=install, env={k: v for k, v in os.environ.items()
                                  if k in ('PATH', 'HOME', 'USERPROFILE', 'SYSTEMROOT', 'DOCKER_CONFIG')}))
            binds = [(service, mount['source'], mount['target'])
                     for service, config in model['services'].items()
                     for mount in config.get('volumes', []) if mount['type'] == 'bind']
            self.assertEqual([('botapi', str(install / 'data'), '/var/lib/telegram-bot-api')], binds)
            self.assertFalse(model.get('secrets'))
            gateway_configs = {c['target']: c['source'] for c in model['services']['gateway']['configs']}
            expected = {'/etc/nginx/nginx.conf': 'nginx-main.conf',
                        '/etc/nginx/conf.d/default.conf': 'nginx.conf'}
            self.assertEqual(set(expected), set(gateway_configs))
            self.assertEqual(set(gateway_configs.values()), set(model['configs']))
            for target, filename in expected.items():
                config = model['configs'][gateway_configs[target]]
                self.assertFalse(config.get('external'))
                self.assertFalse({'file', 'environment'} & config.keys())
                source = (ROOT / 'nginx' / filename).read_text(encoding='utf-8')
                # Recent Compose versions re-escape dollars when serializing config.
                self.assertIn(config['content'], (source, source.replace('$', '$$')))
