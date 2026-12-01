import unittest

from check_compose_models import check_credentials


def model(env, *, mounts=()):
    return {
        'services': {'botapi': {'environment': env, 'secrets': mounts}},
        'secrets': {'api_id': {}, 'api_hash': {}},
    }


class ComposeCredentialTests(unittest.TestCase):
    def test_inline_and_file_credentials(self):
        check_credentials(model({'TELEGRAM_API_ID': '12345', 'TELEGRAM_API_HASH': 'synthetic'}))
        check_credentials(model({
            'TELEGRAM_API_ID_FILE': '/run/secrets/api_id',
            'TELEGRAM_API_HASH_FILE': '/run/secrets/hash',
        }, mounts=['api_id', {'source': 'api_hash', 'target': 'hash'}]))

    def test_empty_conflicting_and_unmounted_sources(self):
        for env, reason in [
            ({}, 'missing_setting'),
            ({'TELEGRAM_API_ID': '12345', 'TELEGRAM_API_HASH': 'replace-api-hash'}, 'placeholder'),
            ({'TELEGRAM_API_ID': '12345', 'TELEGRAM_API_ID_FILE': '/private/example'}, 'conflicting'),
            ({'TELEGRAM_API_ID_FILE': '/private/example'}, 'missing Compose secret'),
        ]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason) as error:
                check_credentials(model(env))
            self.assertNotIn('/private/example', str(error.exception))
