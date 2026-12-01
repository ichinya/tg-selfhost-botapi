from pathlib import Path
import unittest
from image_inputs import recipe_files
class ProfilesTests(unittest.TestCase):
    def test_all_published_profile_clients_belong_to_recipe(self):
        files=recipe_files()
        for path in ('examples/files/local_reader.py','examples/files/remote_client.py','examples/files/compose.local.yml','examples/files/nginx.downloads.conf',
                     'examples/files/compose.remote.yml','examples/files/nginx.remote.conf'):
            self.assertIn(path,files)
    def test_remote_client_uses_file_id_and_verified_transport(self):
        text=(Path(__file__).resolve().parents[1]/'examples/files/remote_client.py').read_text()
        self.assertIn('file_id',text)
        self.assertNotIn('_create_unverified_context',text)

    def test_host_reader_requires_the_same_bot_suffix_before_opening_files(self):
        from unittest.mock import patch
        import file_contract
        binding = file_contract.Binding('12345:SYNTHETIC_A', 'http://127.0.0.1:18080',
                                        '/media', '/media/12345:SYNTHETIC_A')
        with patch.object(file_contract, 'get_file') as lookup:
            for mapping in ['/srv/media', '/srv/media/12345:SYNTHETIC_B', '/tmp/12345:SYNTHETIC_A']:
                with self.subTest(mapping=mapping), self.assertRaises(file_contract.ContractError):
                    file_contract.local_copy(binding, 'small', None, host_root=mapping)
            lookup.assert_not_called()
