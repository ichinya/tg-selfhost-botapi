"""Exercise the actual candidate, a cold backup and rollback in an isolated Compose project."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from image_inputs import ROOT
from migration_http import Client
from migration_probe import protocol_ok
from state_lifecycle import archive_manifest, validate_shutdown


def run(*args, timeout=180):
    return subprocess.check_output(args, text=True, timeout=timeout).strip()


def rehearsal_config(root, image, gateway, layout):
    # Render the user's installation path with synthetic inputs before isolating its storage.
    cmd = ['docker', 'compose', '--env-file', os.devnull, '-f', str(ROOT / 'docker-compose.yml')]
    if layout == 'nonroot-split':
        cmd += ['-f', str(ROOT / 'docker-compose.nonroot.yml'), '-f', str(ROOT / 'docker-compose.files.yml')]
    env = {k: v for k, v in os.environ.items() if k in ('PATH', 'HOME', 'DOCKER_CONFIG', 'DOCKER_CONTEXT', 'DOCKER_HOST')}
    env.update(API_ID='12345', API_HASH='0123456789abcdef0123456789abcdef', BOTAPI_IMAGE=image,
               BOTAPI_UID='101', BOTAPI_GID='101', BOTAPI_STATE_SOURCE=str(root / 'state'),
               BOTAPI_TEMP_SOURCE=str(root / 'temp'), BOTAPI_MEDIA_SOURCE=str(root / 'media'))
    model = json.loads(subprocess.check_output([*cmd, 'config', '--format', 'json'], env=env, timeout=30))
    services = model['services']
    if set(services) != {'botapi', 'gateway'} or services['gateway']['image'] != gateway:
        raise ValueError('Unexpected base services or gateway image')
    for service in services.values():
        service.pop('container_name', None)
        service.update(restart='no', cpus=1, mem_limit='512m')
    bot = services['botapi']
    for mount in bot['volumes']:
        path = {'/var/lib/telegram-bot-api': 'state', '/tmp/telegram-bot-api': 'temp',
                '/var/lib/telegram-bot-api-files': 'media'}[mount['target']]
        mount['source'] = str(root / path)
    frontend = services['gateway']
    for mount in frontend['volumes']:
        if mount['type'] == 'volume' and mount['source'] == 'gateway_client_temp':
            continue
        if not (mount['type'] == 'bind' and mount.get('read_only')
                and Path(mount['source']) in (ROOT / 'nginx.conf', ROOT / 'nginx-main.conf')):
            raise ValueError('Unexpected gateway mount')
    ports = frontend['ports']
    if len(ports) != 1 or ports[0]['host_ip'] != '127.0.0.1' or ports[0]['target'] != 80:
        raise ValueError('Unexpected gateway listener')
    ports[0]['published'] = '0'
    frontend['networks'] = ['default', 'client']
    return {'services': services, 'volumes': {'gateway_client_temp': {}},
            'networks': {'default': {'internal': True}, 'client': {}}}


def runtime(image, gateway, layout='base'):
    if not re.fullmatch(r'[^@\s]+@sha256:[0-9a-f]{64}', gateway):
        raise ValueError('Gateway requires an immutable candidate')
    if layout not in ('base', 'nonroot-split'):
        raise ValueError('Unknown rehearsal layout')
    with tempfile.TemporaryDirectory(prefix='botapi-rehearsal-') as tmp:
        root = Path(tmp)
        state, restored = root / 'state', root / 'restored'
        state.mkdir()
        restored.mkdir()
        durable = {'state': (state, restored, '/var/lib/telegram-bot-api')}
        scratch = []
        config = rehearsal_config(root, image, gateway, layout)
        if layout == 'nonroot-split':
            media, restored_media = root / 'media', root / 'restored-media'
            media.mkdir()
            restored_media.mkdir()
            durable['media'] = (media, restored_media, '/var/lib/telegram-bot-api-files')
            temp, restored_temp = root / 'temp', root / 'restored-temp'
            temp.mkdir()
            restored_temp.mkdir()
            scratch = [temp, restored_temp]
            for directory in (state, restored, media, restored_media, *scratch):
                run('docker', 'run', '--rm', '--network', 'none', '--cpus', '0.5', '--memory', '128m',
                    '-v', f'{directory}:/prepared', '--entrypoint', 'sh', image,
                    '-ec', 'chown 101:101 /prepared; chmod 770 /prepared')
        path = root / 'compose.json'
        compose = ('docker', 'compose', '-p', 'smoke' + root.name.replace('_', '').replace('-', ''), '-f', str(path))
        def save():
            path.write_text(json.dumps(config), encoding='utf8')
        def gateway_check():
            port = run(*compose, 'port', 'gateway', '80').rsplit(':', 1)[1]
            client = Client(fixture=True, connect_timeout=1, read_timeout=2, total_timeout=3)
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if protocol_ok(client.request(f'http://127.0.0.1:{port}')):
                    return
                time.sleep(0.5)
            raise ValueError('Gateway did not serve the Bot API readiness response')
        def stop_clean():
            container = run(*compose, 'ps', '-q', 'botapi')
            run(*compose, 'stop', 'gateway')
            since = datetime.now(timezone.utc).isoformat()
            start = time.monotonic()
            run(*compose, 'stop', 'botapi', timeout=130)
            actual = json.loads(run('docker', 'inspect', container))[0]['State']
            until = datetime.now(timezone.utc).isoformat()
            raw = run('docker', 'events', '--since', since, '--until', until,
                      '--filter', 'container=' + container, '--format', '{{json .}}')
            validate_shutdown([json.loads(line) for line in raw.splitlines()], actual)
            return round(time.monotonic() - start, 3)
        save()
        saved_config = path.read_bytes()
        config_sha256 = hashlib.sha256(saved_config).hexdigest()
        candidate_id = run('docker', 'image', 'inspect', '--format', '{{.Id}}', image)
        try:
            run(*compose, 'up', '-d', '--wait', '--wait-timeout', '180')
            gateway_check()
            run(*compose, 'exec', '-T', '--user', '101:101', 'botapi', 'sh', '-ec', 'printf release-fixture > /var/lib/telegram-bot-api/release-rehearsal')
            if layout == 'nonroot-split':
                run(*compose, 'exec', '-T', '--user', '101:101', 'botapi', 'sh', '-ec',
                    'printf media-fixture > /var/lib/telegram-bot-api-files/release-rehearsal')
            run(*compose, 'restart', 'botapi')
            run(*compose, 'up', '-d', '--wait', '--wait-timeout', '180', 'botapi')
            run(*compose, 'up', '-d', '--force-recreate', '--no-deps', 'gateway')
            gateway_check()
            elapsed = stop_clean()
            archives, trees, checksums = {}, {}, {}
            for name, (source, destination, target) in durable.items():
                archive = subprocess.check_output(['docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '128m', '-v', f'{source}:/state:ro', '--entrypoint', 'tar', image, '-cpf', '-', '-C', '/state', '.'], timeout=60)
                archive_path = root / ('stopped-' + name + '.tar')
                archive_path.write_bytes(archive)
                checksums[name] = hashlib.sha256(archive).hexdigest()
                trees[name] = archive_manifest(archive)
                marker = next((meta for path, meta in trees[name].items() if Path(path) == Path('release-rehearsal')), None)
                if marker is None or marker[1:3] != (101, 101):
                    raise ValueError('Backup did not preserve the synthetic marker and owner')
                if hashlib.sha256(archive_path.read_bytes()).hexdigest() != checksums[name]:
                    raise ValueError('Archive checksum mismatch')
                archives[name] = archive
            config['services']['botapi']['healthcheck'] = {'test': ['CMD', '/bin/false'], 'interval': '1s', 'timeout': '1s', 'retries': 1, 'start_period': '0s'}
            run(*compose, 'down')
            save()
            failure = subprocess.run([*compose, 'up', '-d', '--force-recreate', '--wait', '--wait-timeout', '15'], capture_output=True, timeout=30)
            if failure.returncode == 0:
                raise ValueError('Readiness failure was accepted')
            if run(*compose, 'ps', '--status', 'running', '-q', 'gateway'):
                raise ValueError('Gateway started before backend readiness')
            run(*compose, 'stop', 'botapi', timeout=130)
            run(*compose, 'down')
            for name, (source, destination, target) in durable.items():
                subprocess.run(['docker', 'run', '-i', '--rm', '--network', 'none', '--cpus', '1', '--memory', '128m', '-v', f'{destination}:/state', '--entrypoint', 'tar', image, '-xpf', '-', '-C', '/state'], input=archives[name], check=True, timeout=60)
                restored_archive = subprocess.check_output(['docker', 'run', '--rm', '--network', 'none', '-v', f'{destination}:/state:ro', '--entrypoint', 'tar', image, '-cpf', '-', '-C', '/state', '.'], timeout=60)
                if archive_manifest(restored_archive) != trees[name]:
                    raise ValueError('Full restored tree/content/ownership differs from snapshot')
            config = json.loads(saved_config)
            config['services']['botapi']['volumes'] = [f'{destination}:{target}' for source, destination, target in durable.values()]
            if scratch:
                config['services']['botapi']['volumes'].append(f'{scratch[1]}:/tmp/telegram-bot-api')
            save()
            run(*compose, 'up', '-d', '--wait', '--wait-timeout', '180')
            gateway_check()
            if run(*compose, 'exec', '-T', '--user', '101:101', 'botapi', 'cat', '/var/lib/telegram-bot-api/release-rehearsal') != 'release-fixture':
                raise ValueError('Restored fixture differs')
            if layout == 'nonroot-split' and run(*compose, 'exec', '-T', '--user', '101:101', 'botapi', 'cat',
                    '/var/lib/telegram-bot-api-files/release-rehearsal') != 'media-fixture':
                raise ValueError('Restored media differs')
            container_id = run(*compose, 'ps', '-q', 'botapi')
            if run('docker', 'inspect', '--format', '{{.Image}}', container_id) != candidate_id:
                raise ValueError('Restored container image differs from the original candidate')
            stop_clean()
            return {'layout': layout, 'image_id': candidate_id, 'config_sha256': config_sha256, 'runtime_smoke': 'PASS', 'restore_rehearsal': 'PASS', 'readiness_abort': 'PASS',
                    'archives_sha256': checksums,
                    'full_tree_sha256': hashlib.sha256(json.dumps(trees, sort_keys=True).encode()).hexdigest(),
                    'shutdown_seconds': elapsed, 'live_delivery': 'NOTRUN', 'production_state': 'UNKNOWN'}
        finally:
            run(*compose, 'down', '--volumes', '--remove-orphans')
            # Only this freshly created rehearsal root is mounted; release ownership
            # back to the runner so its private TemporaryDirectory can be removed.
            for directory in ([p for source, destination, target in durable.values() for p in (source, destination)] + scratch):
                if directory.resolve().parent != root.resolve():
                    raise ValueError('Unexpected rehearsal cleanup target')
                run('docker', 'run', '--rm', '--network', 'none', '--cpus', '0.5', '--memory', '128m',
                    '-v', f'{directory}:/state', '--entrypoint', 'chown', image,
                    '-R', f'{os.getuid()}:{os.getgid()}', '/state')


def rehearse_layouts(image, gateway):
    layouts = {layout: runtime(image, gateway, layout) for layout in ('base', 'nonroot-split')}
    for evidence in layouts.values():
        if any(evidence.get(gate) != 'PASS' for gate in ('runtime_smoke', 'restore_rehearsal', 'readiness_abort')):
            raise ValueError('Incomplete storage-layout rehearsal')
    return {'runtime_smoke': 'PASS', 'restore_rehearsal': 'PASS', 'readiness_abort': 'PASS',
            'layouts': layouts, 'live_delivery': 'NOTRUN', 'production_state': 'UNKNOWN'}


def validate_restore_evidence(record):
    layouts = record.get('layouts', {})
    if set(layouts) != {'base', 'nonroot-split'}:
        raise ValueError('Both storage layouts must be rehearsed')
    for name, evidence in layouts.items():
        if (evidence.get('layout') != name
                or any(evidence.get(gate) != 'PASS' for gate in ('runtime_smoke', 'restore_rehearsal', 'readiness_abort'))
                or set(evidence.get('archives_sha256', {})) != ({'state', 'media'} if name == 'nonroot-split' else {'state'})):
            raise ValueError('Incomplete storage-layout evidence')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True)
    parser.add_argument('--gateway-image', required=True)
    args = parser.parse_args()
    evidence = rehearse_layouts(args.image, args.gateway_image)
    validate_restore_evidence(evidence)
    print(json.dumps(evidence, sort_keys=True))
