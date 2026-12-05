"""Exercise the browser setup page and the portable migration helper."""
import http.client
import json
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import urlsplit

from migration_bundle import OUTPUT, build
from migration_mock import Bot, TOKEN, deployment


class HtmlMigratorTests(unittest.TestCase):
    def test_node_contract(self):
        root = Path(__file__).resolve().parent.parent
        node = shutil.which('node')
        self.assertIsNotNone(node, 'Node.js 24 is required to run the HTML migrator suite')
        result = subprocess.run([node, 'tools/test_html_migrator.cjs'], cwd=root,
                                capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class PortableHelper(unittest.TestCase):
    def test_published_bundle_matches_runtime(self):
        self.assertEqual(OUTPUT.read_bytes(), build())

    @unittest.skipUnless(sys.platform.startswith('linux'), 'local migration state requires Linux')
    def test_pair_plan_and_export_in_clean_directory(self):
        source, target = Bot('source'), Bot('target')
        self.addCleanup(source.close)
        self.addCleanup(target.close)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = shutil.copy(OUTPUT, root)
            cfg = json.loads(OUTPUT.with_name('helper.example.json').read_text())
            defaults = dict(direction='local_to_local', action='polling', source=source.endpoint, target=target.endpoint)
            cfg.update(form_defaults=defaults, allowed_endpoints=[source.endpoint, target.endpoint])
            for name, value in [('helper.json', cfg), ('deployment.json', deployment(target.endpoint))]:
                path = root / name
                path.write_text(json.dumps(value))
                path.chmod(0o600)
            proc = subprocess.Popen([sys.executable, '-I', package, '--config', 'helper.json', '--port', '0'],
                                    cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)
            try:
                self.assertTrue(proc.stdout.readline().startswith('Config: '))
                url = proc.stdout.readline().strip().removeprefix('Open ')
                self.assertEqual(urlsplit(url).hostname, '127.0.0.1')
                code_file = Path(shlex.split(proc.stdout.readline())[-1])
                client = http.client.HTTPConnection('127.0.0.1', urlsplit(url).port, timeout=5)
                self.addCleanup(client.close)
                headers = {'Origin': url, 'Content-Type': 'application/json'}
                def request(method, path, body=None):
                    client.request(method, path, None if body is None else json.dumps(body), headers)
                    response = client.getresponse()
                    data = response.read()
                    self.assertEqual(response.status, 200, data)
                    return response, data
                for path, marker in [('/', b'runtime-form'), ('/assets/js/migration-client.mjs', b'createClient')]:
                    self.assertIn(marker, request('GET', path)[1])
                response, body = request('POST', '/api/session', {'code': code_file.read_text().strip()})
                self.assertEqual(json.loads(body)['defaults'], defaults)
                headers.update({'Cookie': response.getheader('Set-Cookie').split(';')[0],
                                'X-CSRF-Token': json.loads(body)['csrf']})
                runtime = dict(defaults, token=TOKEN, profile={'mode': 'polling'})
                _, body = request('POST', '/api/plan', {'operation_id':'portable', 'runtime':runtime})
                self.assertEqual(json.loads(body)['operation_id'], 'portable')
                self.assertTrue((root / 'state/portable.json').is_file())
                _, body = request('GET', '/api/export?operation=portable')
                self.assertIn('python3 botapi-migrator.pyz cli status', json.loads(body)['commands'][0])
                status = subprocess.check_output([sys.executable,'-I',package,'cli','status','--operation','portable',
                                                  '--state-dir', str(root/'state')], cwd=root, timeout=10)
                self.assertEqual(json.loads(status)['operation_id'], 'portable')
                self.assertFalse(any(source.effects.values()) or any(target.effects.values()))
            finally:
                proc.send_signal(signal.SIGINT)
                proc.wait(timeout=10)
                proc.stdout.close()


if __name__ == '__main__':
    unittest.main()
