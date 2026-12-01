"""Publish a qualified bundle and switch its Bot API release pointer last."""
import argparse, hashlib, json, os, re, subprocess, tarfile, tempfile
from pathlib import Path
from multiarch_verify import verify_index


ANNOTATION_PREFIX = 'io.tg-selfhost.release.'
IMAGETOOLS = ['docker', 'buildx', 'imagetools']

def validate_pair(receipts,sha,run):
    if len(receipts)!=2 or {r.get('architecture') for r in receipts}!={'amd64','arm64'}:
        raise ValueError('two distinct native architectures required')
    shared=None
    for r in receipts:
        if set(r)!={'architecture','sha','run_id','inputs','components','native','qualified'} or r['sha']!=sha or r['run_id']!=run or r['native'] is not True or r['qualified'] is not True:
            raise ValueError('qualification origin mismatch')
        if set(r['components'])!={'botapi','observer','downloads'}: raise ValueError('incomplete bundle')
        for ref in r['components'].values():
            if not re.fullmatch(r'ghcr.io/[a-z0-9_./-]+@sha256:[0-9a-f]{64}',ref): raise ValueError('immutable qualified reference required')
        inputs=dict(r['inputs']); inputs.pop('platform',None); inputs.pop('build_key',None)
        if shared is not None and inputs!=shared: raise ValueError('source/base/window/recipe differ')
        shared=inputs
    return receipts

def archive_images(path, arch, inputs):
    roles = {f'{role}-candidate:{arch}': role for role in ('botapi', 'observer', 'downloads')}
    configs = {}
    with tarfile.open(path) as archive:
        for entry in json.load(archive.extractfile('manifest.json')):
            raw = archive.extractfile(entry['Config']).read()
            config = json.loads(raw)
            if config['os'] != 'linux' or config['architecture'] != arch:
                raise ValueError('archived image platform mismatch')
            for tag in entry['RepoTags']:
                role = roles.get(tag)
                if role is None or role in configs:
                    raise ValueError('unexpected image in native archive')
                labels = config['config']['Labels']
                key = inputs['downloads_key'] if role == 'downloads' else inputs['build_key']
                expected = {'io.tg-selfhost.build-key': key,
                            'org.opencontainers.image.revision': inputs['wrapper_revision']}
                if role == 'botapi':
                    expected.update({'org.opencontainers.image.revision': inputs['bot_api_revision'],
                                     'org.opencontainers.image.version': inputs['bot_api_version'],
                                     'io.tg-selfhost.wrapper-revision': inputs['wrapper_revision']})
                if any(labels.get(k) != v for k, v in expected.items()):
                    raise ValueError('archived image build identity mismatch')
                configs[role] = 'sha256:' + hashlib.sha256(raw).hexdigest()
    if set(configs) != set(roles.values()):
        raise ValueError('incomplete native archive')
    return configs


def publish_native(directory, arch, image, sha, run):
    inputs = json.loads((directory / 'inputs.json').read_text())
    platform = 'linux/' + arch
    key = inputs['build_key']
    if (inputs['wrapper_revision'] != sha or inputs['platform'] != platform
            or not re.fullmatch('[0-9a-f]{32}', key)):
        raise ValueError('archive and release candidate differ')
    archive = directory / 'images.tar'
    configs = archive_images(archive, arch, inputs)
    subprocess.run(['docker', 'load', '--platform', platform, '-i', str(archive)], check=True)
    components = {}
    for role, config_digest in configs.items():
        prefix = '' if role == 'botapi' else role + '-'
        tag = f'{image}:{prefix}build-{key}-{arch}'
        subprocess.run(['docker', 'tag', f'{role}-candidate:{arch}', tag], check=True)
        subprocess.run(['docker', 'push', '--platform', platform, tag], check=True)
        pinned = image + '@' + inspect_digest(tag)
        raw = subprocess.check_output([*IMAGETOOLS, 'inspect', '--raw', pinned], timeout=120)
        if json.loads(raw)['config']['digest'] != config_digest:
            raise ValueError('registry image differs from the native qualified image')
        components[role] = pinned
    return dict(architecture=arch, sha=sha, run_id=run, inputs=inputs, components=components,
                native=True, qualified=True)


def main():
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--receipts', type=Path)
    source.add_argument('--bundles', type=Path)
    parser.add_argument('--image', required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'ghcr\.io/[a-z0-9_./-]+', args.image):
        raise ValueError('invalid repository')
    sha, run = os.environ['GITHUB_SHA'], os.environ['GITHUB_RUN_ID']
    if args.bundles:
        receipts = [publish_native(args.bundles / ('native-qualification-' + arch), arch,
                                   args.image, sha, run) for arch in ('amd64', 'arm64')]
    else:
        receipts = [json.loads(path.read_text()) for path in args.receipts.glob('**/qualification.json')]
    validate_pair(receipts, sha, run)
    release = promote(receipts, args.image)
    if 'GITHUB_OUTPUT' in os.environ:
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
            print('release=' + release, file=output)


def inspect_digest(ref):
    result = subprocess.run([*IMAGETOOLS, 'inspect', '--format', '{{.Manifest.Digest}}', ref],
                            check=True, capture_output=True, text=True, timeout=120)
    digest = result.stdout.strip()
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', digest):
        raise ValueError('registry did not return an index digest')
    return digest


def publish_index(repository, stage, command, expected, preview, annotations):
    if annotations:
        # buildx refuses index annotations when both children use Docker schema 2.
        # The Bot API children are already present in this repository. Preserve
        # their descriptor bytes and add companion references to an OCI index.
        index = {**preview, 'mediaType': 'application/vnd.oci.image.index.v1+json',
                 'annotations': annotations}
        subprocess.run(['oras', 'manifest', 'push', '--media-type', index['mediaType'], stage, '-'],
                       input=json.dumps(index).encode(), check=True, timeout=120)
    else:
        subprocess.run(command, check=True, timeout=120)
    pinned = repository + '@' + inspect_digest(stage)
    result = subprocess.run([*IMAGETOOLS, 'inspect', '--raw', pinned],
                            check=True, capture_output=True, timeout=120)
    index = json.loads(result.stdout)
    verify_index(index, expected)
    if any((index.get('annotations') or {}).get(key) != value for key, value in annotations.items()):
        raise ValueError('published release annotations do not match the qualified bundle')
    return pinned


def verify_public_indexes(components):
    # Copy from each qualified digest into a new OCI layout. This checks every
    # architecture, config and layer against GHCR's anonymous access policy.
    with tempfile.TemporaryDirectory(prefix='botapi-anonymous-release-') as tmp:
        root = Path(tmp)
        credentials = root / 'config.json'
        credentials.write_text('{}', encoding='utf-8')
        env = {**os.environ, 'DOCKER_CONFIG': tmp}
        env.pop('DOCKER_AUTH_CONFIG', None)
        for role, ref in components.items():
            subprocess.run(['oras', 'cp', '--from-registry-config', str(credentials),
                            '--to-oci-layout', ref, f'{root / "images"}:{role}'],
                           check=True, env=env, timeout=600)


def promote(receipts, image):
    components = {role: {receipt['architecture']: receipt['components'][role] for receipt in receipts}
                  for role in ('observer', 'downloads', 'botapi')}
    release = hashlib.sha256(json.dumps(components, sort_keys=True).encode()).hexdigest()[:32]
    plans = {}
    for role, refs in components.items():
        if any(ref.split('@')[0] != image for ref in refs.values()):
            raise ValueError('qualified children must belong to the release repository')
        stage = f'{image}:release-{role}-{release}'
        expected = {arch: ref.rsplit('@', 1)[1] for arch, ref in refs.items()}
        command = [*IMAGETOOLS, 'create', '--tag', stage, *refs.values()]
        preview = subprocess.run([*command, '--dry-run'], check=True, capture_output=True, timeout=120)
        index = json.loads(preview.stdout)
        verify_index(index, expected)
        plans[role] = (image, stage, command, expected, index)

    companions = {role: publish_index(*plans[role], {}) for role in ('observer', 'downloads')}
    annotations = {ANNOTATION_PREFIX + role: ref for role, ref in companions.items()}
    botapi = publish_index(*plans['botapi'], annotations)
    verify_public_indexes({**companions, 'botapi': botapi})

    # Compatibility aliases are conveniences. Consumers of a matched bundle
    # resolve both companion digests through the Bot API index annotations.
    for role, alias in (('observer', image + ':observer-latest'),
                        ('downloads', image + ':downloads-latest'), ('botapi', image + ':latest')):
        pinned = botapi if role == 'botapi' else companions[role]
        subprocess.run([*IMAGETOOLS, 'create', '--tag', alias, pinned], check=True, timeout=120)
        if inspect_digest(alias) != pinned.rsplit('@', 1)[1]:
            raise ValueError('published tag does not match its qualified index digest')
    return botapi

if __name__=='__main__': main()
