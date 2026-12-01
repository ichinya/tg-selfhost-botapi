import contextlib
import io
import json
import unittest
from unittest import mock
from issue17_security_gate import main, GateFailure, require_clean_candidate, image_gate, native_token_rejected


class SecurityGate(unittest.TestCase):
    def test_missing_required_gate_blocks_and_redacts_failure(self):
        captured=io.StringIO()
        with mock.patch('issue17_security_gate.output',return_value='a'*40),mock.patch('issue17_security_gate.unit_gate',side_effect=GateFailure('private_error_canary')),contextlib.redirect_stdout(captured):
            self.assertEqual(main(['--unit']),1)
        manifest=json.loads(captured.getvalue())
        self.assertEqual(manifest['gates']['unit']['status'],'FAIL')
        self.assertNotIn('private_error_canary',captured.getvalue())

    def test_unit_failure_identifies_only_fixed_stage(self):
        captured=io.StringIO()
        with mock.patch('issue17_security_gate.require_clean_candidate'), mock.patch('issue17_security_gate.command',side_effect=GateFailure('private_error_canary')), mock.patch('issue17_security_gate.output',return_value='a'*40), contextlib.redirect_stdout(captured):
            self.assertEqual(main(['--unit']),1)
        gate=json.loads(captured.getvalue())['gates']['unit']
        self.assertEqual(gate['stage'],'discovery')
        self.assertNotIn('private_error_canary',captured.getvalue())

    def test_dirty_checkout_refuses_full_discovery(self):
        with mock.patch('issue17_security_gate.output',return_value='?? foreign-test.py'):
            with self.assertRaisesRegex(GateFailure,'clean_candidate_required'):require_clean_candidate()

    def test_private_token_probe_requires_bot_api_rejection(self):
        self.assertTrue(native_token_rejected(b'{"ok":false,"error_code":421}\n421'))
        for response in (b'', b'Bad gateway\n421', b'[]\n421',
                         b'{"ok":true,"error_code":421}\n421',
                         b'{"ok":false,"error_code":421}\n404',
                         b'{"ok":false,"error_code":401}\n421'):
            with self.subTest(response=response):
                self.assertFalse(native_token_rejected(response))

    def test_image_failure_reports_only_fixed_stages(self):
        for reason, stage in [('candidate_http_control_missing', 'private_token_request'),
                              ('private-error-canary', None)]:
            captured = io.StringIO()
            with mock.patch('issue17_security_gate.output', return_value='a' * 40), \
                    mock.patch('issue17_security_gate.image_gate', side_effect=GateFailure(reason)), \
                    contextlib.redirect_stdout(captured):
                self.assertEqual(main(['--image', 'fixture']), 1)
            self.assertEqual(json.loads(captured.getvalue())['gates']['candidate_image'].get('stage'), stage)
            self.assertNotIn(reason, captured.getvalue())

    def test_existing_image_without_policy_is_rejected(self):
        with mock.patch('issue17_security_gate.output',return_value='[{"Config":{"Labels":{}}}]'):
            with self.assertRaisesRegex(GateFailure,'candidate_policy_missing'):image_gate('fixture')
