"""Validate documented Compose combinations without building or starting containers."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from doctor_checks import settings_checks

ROOT = Path(__file__).resolve().parents[1]
BASE = 'docker-compose.yml'
COMBINATIONS = [
    (), ('docker-compose.build.yml',),
    ('docker-compose.files.yml','docker-compose.downloads.yml','docker-compose.downloads.build.yml'),
    ('docker-compose.observability.yml',),
    ('docker-compose.build.yml', 'docker-compose.observability.yml', 'docker-compose.observability.build.yml'),
    ('docker-compose.secrets.yml',),
    ('docker-compose.secrets.yml', 'docker-compose.observability.yml'),
    ('docker-compose.nonroot.yml',), ('docker-compose.files.yml',),
    ('docker-compose.nonroot.yml', 'docker-compose.files.yml'),
    ('docker-compose.files.yml', 'docker-compose.downloads.yml'),
    ('docker-compose.files.yml', 'examples/files/compose.local.yml'),
]

def check_credentials(model):
    """Check selected sources without displaying a rendered model or opening secrets."""
    service = model['services']['botapi']
    env = service['environment']
    declarations = model.get('secrets', {})
    targets = set()
    for mount in service.get('secrets', []):
        name = mount if isinstance(mount, str) else mount['source']
        target = name if isinstance(mount, str) else mount.get('target', name)
        if name in declarations:
            targets.add(target if target.startswith('/') else '/run/secrets/' + target)
    checks = {c['id']: c for c in settings_checks(env)}
    for name in ('TELEGRAM_API_ID', 'TELEGRAM_API_HASH'):
        finding = checks['target.' + name.lower()]
        if finding['status'] == 'fail':
            raise ValueError(f"{name}: {finding['reason_code']}")
        if env.get(name + '_FILE') and env[name + '_FILE'] not in targets:
            raise ValueError(f"{name}: missing Compose secret mount")
        if env.get(name) == 'replace-api-hash':
            raise ValueError(f"{name}: replace the .env.example placeholder")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-credentials', action='store_true',
                        help='read docker compose config --format json from standard input')
    if parser.parse_args().check_credentials:
        try:
            model = json.load(sys.stdin)
        except (ValueError, UnicodeError):
            raise SystemExit('Cannot read effective Compose JSON') from None
        try:
            check_credentials(model)
        except (KeyError, TypeError, AttributeError):
            raise SystemExit('Expected a rendered Compose model with a botapi service') from None
        except ValueError as exc:
            raise SystemExit(str(exc)) from None
        return
    env = os.environ.copy()
    env.update(APK_REFRESH_ID='v1-2000-01-01-g0', DOWNLOADS_IMAGE='downloads-candidate:check', BOTAPI_UID='101', BOTAPI_GID='101', BOTAPI_STATE_SOURCE='/tmp/state', BOTAPI_TEMP_SOURCE='/tmp/temp', BOTAPI_MEDIA_SOURCE='/tmp/media', API_ID='12345', API_HASH='test-placeholder',
               TELEGRAM_API_ID_SECRET_PATH='/tmp/example-id', TELEGRAM_API_HASH_SECRET_PATH='/tmp/example-hash',
               BOT_A_ROOT='/var/lib/telegram-bot-api-files/12345:SYNTHETIC_A',
               BOT_A_HOST_ROOT='/tmp/isolated-media/bot-a', BOT_TOKEN_FILE='/tmp/example-token',
               DOWNLOAD_BOT_TOKEN_FILE='/tmp/example-token', DOWNLOAD_AUTH_TOKEN_FILE='/tmp/example-auth')
    for overlays in COMBINATIONS:
        cmd = ['docker', 'compose', '--env-file', str(ROOT / '.env.example')]
        for name in (BASE, *overlays):
            cmd.extend(('-f', str(ROOT / name)))
        subprocess.run([*cmd, 'config', '--quiet'], cwd=ROOT, env=env, check=True)
        print('PASS:', ' + '.join((BASE, *overlays)))

if __name__ == '__main__':
    main()
