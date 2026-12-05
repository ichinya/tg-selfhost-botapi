import http.client
import json
import threading
import unittest
import time
from unittest.mock import patch
import contextlib
import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from migration_helper import Server


class StubApplication:
    form_defaults = {}
    def __init__(self):
        self.effects=0
    def status(self, operation, export=False):
        return {'operation_id':operation,'steps':{},'effects':self.effects}
    def submit(self, action, body):
        self.effects+=1
        return {'operation_id':body['operation_id'],'running':True}


class HelperTests(unittest.TestCase):
    def setUp(self):
        self.app=StubApplication()
        self.server=Server(self.app,0)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.cookie=''
        self.csrf=''

    def call(self,method,path,body=None,**extra):
        connection=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=3)
        headers={'Origin':self.server.origin,'Content-Type':'application/json'}
        if self.cookie:
            headers.update(Cookie=self.cookie,**{'X-CSRF-Token':self.csrf})
        headers.update(extra)
        connection.request(method,path,json.dumps(body) if body is not None else None,headers)
        response=connection.getresponse()
        status,cookie=response.status,response.getheader('Set-Cookie')
        result=response.read()
        connection.close()
        return status,cookie,result

    def login(self):
        code=self.server.bootstrap
        status,cookie,body=self.call('POST','/api/session',{'code':code})
        self.assertEqual(status,200)
        self.assertIn('HttpOnly',cookie)
        self.assertIn('SameSite=Strict',cookie)
        self.cookie=cookie.split(';')[0]
        self.csrf=json.loads(body)['csrf']
        self.assertIsNone(self.server.bootstrap)
        self.assertEqual(self.call('POST','/api/session',{'code':code})[0],400)

    def test_session_host_origin_csrf_and_closed_routes(self):
        self.assertEqual(self.call('GET','/api/status?operation=op')[0],401)
        self.login()
        self.assertEqual(self.call('GET','/api/status?operation=op')[0],200)
        body={'operation_id':'op','digest':'a'*64}
        self.assertEqual(self.call('POST','/api/apply',body,Origin='null')[0],403)
        self.assertEqual(self.call('POST','/api/apply',body,Host='evil.example')[0],403)
        self.assertEqual(self.call('POST','/api/apply',body,**{'X-CSRF-Token':'wrong'})[0],403)
        self.assertEqual(self.call('POST','/api/apply',{**body,'command':'docker exec anything'})[0],400)
        self.assertEqual(self.app.effects,0)
        self.assertEqual(self.call('POST','/api/apply',body)[0],202)
        self.assertEqual(self.app.effects,1)

    def test_paths_and_private_outputs_are_not_served(self):
        self.login()
        for path in ('/.env','/binding.key','/../tools/migration_cli.py','/api/status?operation=../secret','/api/status?operation=op&url=secret'):
            self.assertEqual(self.call('GET',path)[0],400)
        status,_,body=self.call('GET','/api/hello')
        self.assertEqual(status,200)
        self.assertNotIn(b'csrf',body)

    def test_expired_bootstrap_and_session_do_not_reach_application(self):
        self.server.bootstrap_expires = time.monotonic() - 1
        self.assertEqual(self.call('POST', '/api/session', {'code': self.server.bootstrap})[0], 400)
        self.server.bootstrap_expires = time.monotonic() + 300
        self.login()
        token = self.cookie.split('=', 1)[1]
        self.server.sessions[token] = (self.csrf, time.monotonic() - 1)
        self.assertEqual(self.call('GET', '/api/status?operation=op')[0], 401)
        self.assertEqual(self.call('POST', '/api/apply', {'operation_id': 'op'})[0], 403)
        self.assertEqual(self.app.effects, 0)


class ApplicationRegressionTests(unittest.TestCase):
    def config(self, evidence='evidence.json'):
        return {'state_dir': 'state', 'allowed_endpoints': [], 'evidence_file': evidence,
                'trust_file': None, 'fixture': False}

    def test_invalid_evidence_path_fails_at_startup(self):
        from migration_helper import Application
        for value in (None, '', 42):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'evidence_file'):
                Application(self.config(value))

    def test_submit_failure_releases_slot_and_job(self):
        from migration_helper import Application
        app = Application(self.config())
        self.addCleanup(app.pool.shutdown)
        journal = unittest.mock.MagicMock()
        journal.load.return_value = {'digest': 'digest'}
        runtime = unittest.mock.Mock()
        with patch.object(app, 'runtime', return_value=runtime), \
             patch.object(app, 'context', return_value=contextlib.nullcontext((journal, None))), \
             patch.object(app.pool, 'submit', side_effect=RuntimeError('executor stopped')):
            with self.assertRaises(RuntimeError):
                app.submit('apply', {'operation_id': 'op', 'digest': 'digest'})
        self.assertNotIn('op', app.jobs)
        self.assertTrue(app.slot.acquire(blocking=False))
        app.slot.release()


class BootstrapOutputTests(unittest.TestCase):
    @unittest.skipUnless(os.name == 'posix', 'private bootstrap file acceptance requires Linux/WSL')
    def test_private_bootstrap_file_rejects_reuse_state_and_unsafe_parent(self):
        from migration_helper import write_bootstrap
        with TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / 'state'
            state.mkdir(mode=0o700)
            path = root / 'pairing-code'
            write_bootstrap(path, 'fixture-pairing', [state])
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.read_text(), 'fixture-pairing\n')
            with self.assertRaises(FileExistsError):
                write_bootstrap(path, 'replacement', [state])
            with self.assertRaises(ValueError):
                write_bootstrap(state / 'pairing-code', 'fixture-pairing', [state])
            alias = root / 'alias'
            alias.symlink_to(state, target_is_directory=True)
            with self.assertRaises(ValueError):
                write_bootstrap(alias / 'pairing-code', 'fixture-pairing', [])
            root.chmod(0o755)
            try:
                with self.assertRaises(ValueError):
                    write_bootstrap(root / 'unsafe', 'fixture-pairing', [])
            finally:
                root.chmod(0o700)

    def test_startup_does_not_print_pairing_credentials(self):
        from migration_helper import main
        output = io.StringIO()
        with patch('sys.argv', ['helper', '--config', 'private-config', '--bootstrap-file', 'private-code']), \
             patch('migration_helper.private_json', return_value={}), \
             patch('migration_helper.Application') as app, \
             patch('migration_helper.Server') as server, \
             patch('migration_helper.write_bootstrap') as save, contextlib.redirect_stdout(output):
            app.return_value.config = {'state_dir': 'state'}
            server.return_value.origin = 'http://127.0.0.1:8765'
            server.return_value.bootstrap = 'canary-bootstrap-private'
            self.assertEqual(main(), 0)
            save.assert_called_once_with('private-code', 'canary-bootstrap-private', ['state'])
        self.assertNotIn('canary-bootstrap-private', output.getvalue())
