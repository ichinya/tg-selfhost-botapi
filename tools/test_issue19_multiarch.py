import copy
import hashlib
import io
import json
import struct
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from multiarch_publish import ANNOTATION_PREFIX, archive_images, promote, validate_pair
from multiarch_verify import verify_elf
class PairTests(unittest.TestCase):
    def test_exact_pair_and_rejections(self):
        pair=[dict(architecture=arch,sha='a'*40,run_id='1',inputs={'source':'s','build_key':arch,'platform':'linux/'+arch},components={role:'ghcr.io/example/api@sha256:'+'a'*64 for role in ('botapi','observer','downloads')},native=True,qualified=True) for arch in ('amd64','arm64')]
        validate_pair(pair,'a'*40,'1')
        for change in ('sha','native','inputs','components'):
            bad=copy.deepcopy(pair)
            bad[1][change]={'sha':'b'*40,'native':False,'inputs':{'source':'other'},'components':{}}[change]
            with self.subTest(change=change),self.assertRaises(ValueError): validate_pair(bad,'a'*40,'1')

    def test_archived_images_bind_exact_config_role_and_platform(self):
        inputs = dict(wrapper_revision='a' * 40, build_key='b' * 32, downloads_key='c' * 32,
                      bot_api_revision='e' * 40, bot_api_version='10.3')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'images.tar'
            expected = {}
            with tarfile.open(path, 'w') as archive:
                def add(name, raw):
                    info = tarfile.TarInfo(name)
                    info.size = len(raw)
                    archive.addfile(info, io.BytesIO(raw))
                entries = []
                for role in ('botapi', 'observer', 'downloads'):
                    labels = {'org.opencontainers.image.revision': inputs['wrapper_revision'],
                              'io.tg-selfhost.build-key': inputs['downloads_key' if role == 'downloads' else 'build_key']}
                    if role == 'botapi':
                        labels.update({'org.opencontainers.image.revision': inputs['bot_api_revision'],
                                       'org.opencontainers.image.version': inputs['bot_api_version'],
                                       'io.tg-selfhost.wrapper-revision': inputs['wrapper_revision']})
                    raw = json.dumps(dict(os='linux', architecture='arm64', config={'Labels': labels})).encode()
                    add(role + '.json', raw)
                    entries.append(dict(Config=role + '.json', RepoTags=[role + '-candidate:arm64']))
                    expected[role] = 'sha256:' + hashlib.sha256(raw).hexdigest()
                add('manifest.json', json.dumps(entries).encode())
            self.assertEqual(archive_images(path, 'arm64', inputs), expected)
            with self.assertRaisesRegex(ValueError, 'platform mismatch'):
                archive_images(path, 'amd64', inputs)
            with self.assertRaisesRegex(ValueError, 'build identity mismatch'):
                archive_images(path, 'arm64', dict(inputs, downloads_key='wrong'))

    def test_native_elf_rejects_wrong_architecture(self):
        header = bytearray(64)
        header[:7] = b'\x7fELF\x02\x01\x01'
        struct.pack_into('<H', header, 18, 183)
        struct.pack_into('<I', header, 20, 1)
        struct.pack_into('<H', header, 52, 64)
        binary = header + b'WebhookDelivery/1.0\0'
        verify_elf(binary, 'arm64')
        with self.assertRaisesRegex(ValueError, 'architecture mismatch'):
            verify_elf(binary, 'amd64')

    def release_fixture(self):
        image = 'ghcr.io/example/api'
        manifests = []
        receipts = []
        for architecture, value in (('amd64', 'a'), ('arm64', 'b')):
            digest = 'sha256:' + value * 64
            manifests.append({'digest': digest, 'platform': {'os': 'linux', 'architecture': architecture},
                              'mediaType': 'application/vnd.oci.image.manifest.v1+json'})
            receipts.append({'architecture': architecture, 'components': {
                role: image + '@' + digest for role in ('botapi', 'observer', 'downloads')}})
        index = {'schemaVersion': 2, 'mediaType': 'application/vnd.oci.image.index.v1+json',
                 'manifests': manifests}
        return image, receipts, index

    def test_invalid_later_index_leaves_all_release_tags_untouched(self):
        image, receipts, index = self.release_fixture()

        def buildx(command, **kwargs):
            value = {**index, 'manifests': index['manifests'][:1]} if ':release-botapi-' in command[5] else index
            return subprocess.CompletedProcess(command, 0, stdout=json.dumps(value))

        with patch('multiarch_publish.subprocess.run', side_effect=buildx) as run:
            with self.assertRaisesRegex(ValueError, 'two runnable manifests'):
                promote(receipts, image)
            self.assertEqual(run.call_count, 3)
            self.assertTrue(all('--dry-run' in call.args[0] for call in run.call_args_list))

    def test_latest_switch_requires_verified_companions(self):
        image, receipts, index = self.release_fixture()
        index['mediaType'] = 'application/vnd.docker.distribution.manifest.list.v2+json'
        for child in index['manifests']:
            child['mediaType'] = 'application/vnd.docker.distribution.manifest.v2+json'
        observer_alias = image + ':observer-latest'
        downloads_alias = image + ':downloads-latest'
        latest = image + ':latest'
        observer_ref = image + '@sha256:' + '1' * 64
        downloads_ref = image + '@sha256:' + '2' * 64
        botapi_ref = image + '@sha256:' + '3' * 64
        expected_annotations = {ANNOTATION_PREFIX + 'observer': observer_ref,
                                ANNOTATION_PREFIX + 'downloads': downloads_ref}

        for fail_alias in ('denied-public-downloads', downloads_alias, None):
            previous_ref = image + '@sha256:' + '0' * 64
            tags = {latest: previous_ref}
            indexes = {}
            alias_updates = []

            def buildx(command, **kwargs):
                if command[:2] == ['oras', 'cp']:
                    self.assertEqual(Path(kwargs['env']['DOCKER_CONFIG']) / 'config.json', Path(command[3]))
                    self.assertEqual(json.loads(Path(command[3]).read_text()), {})
                    self.assertEqual(command[-2].split('@')[0], image)
                    self.assertFalse(alias_updates)
                    if fail_alias == 'denied-public-downloads' and command[-2] == downloads_ref:
                        raise subprocess.CalledProcessError(1, command)
                    stdout = ''
                elif command[0] == 'oras':
                    published = json.loads(kwargs['input'])
                    self.assertEqual(published['mediaType'], 'application/vnd.oci.image.index.v1+json')
                    self.assertEqual(published['manifests'], index['manifests'])
                    indexes[botapi_ref] = published
                    tags[command[-2]] = botapi_ref
                    stdout = ''
                elif command[3] == 'inspect':
                    if command[4] == '--raw':
                        stdout = json.dumps(indexes[command[-1]])
                    else:
                        stdout = tags[command[-1]].split('@')[1]
                elif '--dry-run' in command:
                    stdout = json.dumps(index)
                else:
                    tag = command[5]
                    if ':release-' in tag:
                        if ':release-observer-' in tag:
                            ref = observer_ref
                        elif ':release-downloads-' in tag:
                            ref = downloads_ref
                        else:
                            ref = botapi_ref
                        annotations = dict(arg.removeprefix('index:').split('=', 1)
                                           for arg in command if arg.startswith('index:'))
                        indexes[ref] = {**index, 'annotations': annotations}
                        tags[tag] = ref
                    else:
                        if tag == fail_alias:
                            raise subprocess.CalledProcessError(1, command)
                        self.assertIn(command[6], indexes)
                        tags[tag] = command[6]
                        alias_updates.append(tag)
                    stdout = ''
                return subprocess.CompletedProcess(command, 0, stdout=stdout)

            with self.subTest(fail_alias=fail_alias), patch('multiarch_publish.subprocess.run', side_effect=buildx):
                if fail_alias:
                    with self.assertRaises(subprocess.CalledProcessError):
                        promote(receipts, image)
                    self.assertEqual(tags[latest], previous_ref)
                    if fail_alias == 'denied-public-downloads':
                        self.assertEqual(alias_updates, [])
                else:
                    promote(receipts, image)
                    self.assertEqual(alias_updates, [observer_alias, downloads_alias, latest])
                    self.assertEqual(tags[latest], botapi_ref)
                self.assertEqual(indexes[botapi_ref]['annotations'], expected_annotations)
