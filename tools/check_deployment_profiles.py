"""Exercise the published profiles in a disposable Linux Docker project with a loopback Bot API fixture."""
import argparse
import http.client
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples/files'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/fixtures/files'))
from runtime import BASE, EXACT, TOKEN


def command(*args, env=None, timeout=120):
    result = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, timeout=timeout)
    if result.returncode:
        # Even a failed command may include private paths. This test needs only the operation name.
        raise RuntimeError(f'{Path(args[0]).name} {args[1]} exited {result.returncode}')
    return result.stdout


def certificates(root):
    tls = root / 'tls'
    tls.mkdir()
    command('openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
            '-subj', '/CN=profiles-fixture-CA', '-addext', 'basicConstraints=critical,CA:TRUE',
            '-addext', 'keyUsage=critical,keyCertSign,cRLSign', '-keyout', str(root/'ca.key'), '-out', str(tls/'client-ca.crt'))
    for role, name in [('server', 'localhost'), ('client', 'client')]:
        dest = tls if role == 'server' else root
        command('openssl', 'req', '-newkey', 'rsa:2048', '-nodes', '-subj', '/CN='+name,
                '-keyout', str(dest/(role+'.key')), '-out', str(root/(role+'.csr')))
        ext = root / 'extension'
        ext.write_text('extendedKeyUsage='+role+'Auth\n' + ('subjectAltName=DNS:localhost,DNS:remote\n' if role == 'server' else ''))
        command('openssl', 'x509', '-req', '-in', str(root/(role+'.csr')), '-CA', str(tls/'client-ca.crt'),
                '-CAkey', str(root/'ca.key'), '-CAcreateserial', '-days', '1', '-extfile', str(ext),
                '-out', str(dest/(role+'.crt')))


def check(root, image, project):
    media = root / 'media'
    bot_dir = media / TOKEN
    bot_dir.mkdir(parents=True)
    (bot_dir/'small').write_bytes(EXACT)
    for name in ['state', 'temp', 'secrets']:
        (root/name).mkdir()
    token = root/'secrets'/'token'
    auth = root/'secrets'/'auth'
    for path, data in [(token, TOKEN), (auth, 'x'*40), (root/'host-token', TOKEN)]:
        path.write_text(data)
        path.chmod(0o600)
    certificates(root)
    command('docker', 'run', '--rm', '--network', 'none', '--user', '0', '--entrypoint', 'sh',
            '-v', str(root/'secrets')+':/fixture', image, '-ec',
            'chown 101:101 /fixture/token /fixture/auth; chmod 400 /fixture/token /fixture/auth')
    env = dict(PATH=os.environ['PATH'], HOME=str(Path.home()), COMPOSE_DISABLE_ENV_FILE='1',
               API_ID='12345', API_HASH='0'*32, BOTAPI_IMAGE=image, DOWNLOADS_IMAGE=image,
               BOTAPI_UID=str(os.geteuid()), BOTAPI_GID=str(os.getegid()),
               BOTAPI_STATE_SOURCE=str(root/'state'), BOTAPI_TEMP_SOURCE=str(root/'temp'), BOTAPI_MEDIA_SOURCE=str(media),
               BOT_A_ROOT=BASE+'/'+TOKEN, BOT_A_HOST_ROOT=str(bot_dir), BOT_TOKEN_FILE=str(token),
               DOWNLOAD_BOT_TOKEN_FILE=str(token), DOWNLOAD_AUTH_TOKEN_FILE=str(auth),
               REMOTE_TLS_BIND='127.0.0.1', REMOTE_TLS_DIR=str(root/'tls'))
    base = ['docker', 'compose', '--env-file', '/dev/null', '-p', project]
    for name in ['docker-compose.yml', 'docker-compose.nonroot.yml', 'docker-compose.files.yml',
                 'examples/files/compose.local.yml', 'docker-compose.downloads.yml', 'examples/files/compose.remote.yml']:
        base += ['-f', str(ROOT/name)]
    model = json.loads(command(*base, 'config', '--format', 'json', env=env))['services']
    if (model['gateway'].get('ports') or model['downloads'].get('ports')
            or any(p['host_ip'] != '127.0.0.1' for p in model['remote']['ports'])):
        raise ValueError('unexpected remote port')
    if set(m['target'] for m in model['remote']['volumes']) != {'/etc/nginx/conf.d/default.conf','/etc/nginx/tls'}:
        raise ValueError('unexpected ingress mount')
    # Only the disposable project changes names and allocates dynamic loopback host ports.
    override = root / 'fixture.yml'
    override.write_text(f'''services:
  botapi:
    container_name: {project}-botapi
    stop_grace_period: 2s
    entrypoint: [python, /fixture.py, upstream]
    environment:
      PYTHONPATH: /app
    volumes:
      - {ROOT}/tools/fixtures/files/runtime.py:/fixture.py:ro
    healthcheck:
      test: ["CMD", "python", "-c", "import socket; socket.create_connection(('127.0.0.1', 8081), 2).close()"]
      interval: 1s
  gateway:
    container_name: {project}-gateway
    ports: !override ["127.0.0.1::80"]
  downloads:
    ports: !override []
  remote:
    ports: !override ["127.0.0.1::8443"]
''')
    stack = base + ['-f', str(override)]
    try:
        command(*stack, 'up', '--wait', '--wait-timeout', '45', '--no-build', 'botapi', 'gateway', 'downloads', 'remote', env=env)
        host = command(*stack, 'port', 'gateway', '80', env=env).decode().strip()
        tls_port = int(command(*stack, 'port', 'remote', '8443', env=env).decode().split(':')[-1])
        host_env = {**env, 'BOTAPI_ENDPOINT':'http://'+host, 'BOT_MEDIA_ROOT':BASE,
                    'BOT_ROOT':BASE+'/'+TOKEN, 'BOT_TOKEN_FILE':str(root/'host-token')}
        if command(sys.executable, str(EXAMPLES/'local_reader.py'), 'small', env=host_env) != EXACT:
            raise ValueError('host reader mismatch')
        if command(*stack, 'run', '--rm', '-T', '--no-deps', 'reader', 'small', env=env) != EXACT:
            raise ValueError('Docker reader mismatch')

        ctx = ssl.create_default_context(cafile=str(root/'tls/client-ca.crt'))
        def request(path, body=None, headers=None):
            client = http.client.HTTPSConnection('localhost', tls_port, timeout=5, context=ctx)
            try:
                client.request('GET' if body is None else 'POST', path, body=body, headers=headers or {})
                response = client.getresponse()
                return response.status, response.read()
            finally:
                client.close()
        if request('/')[0] not in (400, 403):
            raise ValueError('client certificate is required')
        ctx.load_cert_chain(root/'client.crt', root/'client.key')
        file_request = json.dumps({'file_id':'small'})
        headers = {'Content-Type':'application/json'}
        status, data = request('/bot'+TOKEN+'/getFile', file_request, headers)
        if status != 200 or json.loads(data)['result']['file_path'] != BASE+'/'+TOKEN+'/small':
            raise ValueError('remote Bot API unavailable')
        if request('/file')[0] != 404 or request('/v1/files/download', file_request, headers)[0] != 401:
            raise ValueError('remote route or file credential mismatch')
        remote_env = dict(PATH=env['PATH'], DOWNLOAD_URL=f'https://localhost:{tls_port}/v1/files/download',
                          DOWNLOAD_AUTH_TOKEN='x'*40, SSL_CERT_FILE=str(root/'tls/client-ca.crt'),
                          DOWNLOAD_CLIENT_CERT_FILE=str(root/'client.crt'), DOWNLOAD_CLIENT_KEY_FILE=str(root/'client.key'))
        if command(sys.executable, str(EXAMPLES/'remote_client.py'), 'small', env=remote_env) != EXACT:
            raise ValueError('remote reader mismatch')
    finally:
        command(*stack, 'down', '--volumes', '--remove-orphans', env=env)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--downloads-image', help='locally available downloads candidate for this revision')
    args = parser.parse_args()
    project = 'profiles'+uuid.uuid4().hex[:12]
    image = args.downloads_image or project+':check'
    if not args.downloads_image:
        command('docker', 'build', '-q', '-f', 'Dockerfile.downloads', '-t', image, '.', timeout=300)
    try:
        # Host file bindings exclude /tmp. All fixture data stays in this owned private directory.
        with tempfile.TemporaryDirectory(prefix='.tg-profile-', dir=Path.home()) as directory:
            check(Path(directory), image, project)
    finally:
        if not args.downloads_image:
            command('docker', 'image', 'rm', image)
    print('PASS host, Docker, remote mTLS API and authenticated download')


if __name__ == '__main__':
    main()
