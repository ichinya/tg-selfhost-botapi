# File access examples

The file reader requires Linux amd64 or arm64, a kernel supporting openat2 and a qualified image for the selected platform. The Bot API is a trusted
local API, not a tenant sandbox. Each application sees only its own bot subtree.
The host/writer is trusted; no nested mounts are permitted beneath that subtree.

1. Prepare state, temp and media sources for `BOTAPI_UID:BOTAPI_GID` for the [chosen server identity](../../docs/en/configuration.md#custom-uid-and-gid).
   See [split storage](../../docs/en/maintenance.md#split-storage) for media directory permissions. Configure them in `.env`, then enable split storage:
   `docker compose -f docker-compose.yml -f docker-compose.nonroot.yml -f docker-compose.files.yml up -d`.
2. Call getFile on the trusted private API. Set `BOT_A_ROOT` to the exact bot
   directory in its absolute file_path and `BOT_A_HOST_ROOT` to its existing host
   backing. Verify the full suffix, including token, `:` / `~` and test-DC suffix.
   A bot numeric ID alone does not determine this directory. Never mount all data
   or the whole media parent. Do not print token-bearing paths in diagnostics.
3. Set `BOT_TOKEN_FILE` to an absolute protected regular file (owner root or UID
   101, mode 0400/0600 or 0440/0640 with group 101). Use an ACL only after checking
   actual writer modes. Consumers run as 101:101, with one read-only subtree.
4. Set `DOWNLOADS_IMAGE` to the qualified image containing the reader, then run:

```sh
docker compose -f docker-compose.yml -f docker-compose.nonroot.yml -f docker-compose.files.yml \
  -f examples/files/compose.local.yml run --rm reader '<FILE_ID>' > downloaded.bin
```

The reader calls getFile and copies from the validated FD; a missing mount or
unsafe path fails. Percent sequences in filesystem names are literal, never URL
decoded. The opener rejects symlinks, hardlinks, device/mount crossings and special
files. A pinned FD avoids reopening a path after validation. Cache eviction can
still cause a safe failure; there is no retention guarantee.

## Deployment profiles

[Профили развёртывания на русском](#профили-развёртывания)

Run the following Bash commands from the repository root. Prepare the split-storage
mounts and protected files in steps 1–3 above. Set the image and path variables in
the private Compose environment. For host commands also export the variables used
by the host process. Keep the Bot API state and temp roots private. A missing file
or an unknown bot subtree should fail the read.

```bash
stack=(docker compose -f docker-compose.yml -f docker-compose.nonroot.yml -f docker-compose.files.yml)
reader=("${stack[@]}" -f examples/files/compose.local.yml)
remote=("${stack[@]}" -f docker-compose.downloads.yml -f examples/files/compose.remote.yml)
```

| Application location | Bot API base URL | File access |
| --- | --- | --- |
| Linux host | `http://127.0.0.1:18080` | Host reader opens the selected bot's media directory |
| Same Compose project | `http://gateway:80` | Read-only bot-specific bind mount in the reader |
| Remote host | `https://api.example.com:8443` | HTTPS per-bot handler with an independent bearer credential |

### Linux host

Keep `GATEWAY_BIND=127.0.0.1`. Set `BOT_A_HOST_ROOT` to the actual host directory
backing this bot. Its final directory name must match `BOT_A_ROOT` exactly.
Give the host application's dedicated account read/search access to that subtree
and access to its own protected token file. A system service can expose just this
directory read-only in its mount namespace. The reader validates the server's
absolute getFile path against `BOT_ROOT` before opening the relative suffix
under the host mapping.

```bash
"${stack[@]}" up -d --wait
curl -sS --max-time 5 http://127.0.0.1:18080/ | jq -e '.ok == false and .error_code == 404'
export BOTAPI_ENDPOINT=http://127.0.0.1:18080 BOT_MEDIA_ROOT=/var/lib/telegram-bot-api-files
export BOT_ROOT="$BOT_A_ROOT" BOT_A_HOST_ROOT BOT_TOKEN_FILE
python3 examples/files/local_reader.py "$FILE_ID" > downloaded.bin
"${stack[@]}" stop
```

### Same Docker network

Set `DOWNLOADS_IMAGE`, `BOT_TOKEN_FILE`, `BOT_A_ROOT` and `BOT_A_HOST_ROOT` as
in steps 2–4. The example reader runs in the Compose network and uses the
`gateway` service name. Its media mount is read-only and agrees with the path
returned by getFile. Use the same endpoint and scoped mount for your application's
service if it reads files directly.

```bash
"${reader[@]}" up -d --wait botapi gateway
"${reader[@]}" run --rm -T --no-deps reader "$FILE_ID" > downloaded.bin
"${reader[@]}" stop
```

### Remote HTTPS

Use Docker Compose 2.24.4+ for this overlay. It removes the gateway and downloads
HTTP host-port mappings so the selected HTTPS listener is the only published port.
Set `REMOTE_TLS_BIND` to the host interface reachable by approved clients. Provision a private
`REMOTE_TLS_DIR` with `server.crt` (including intermediates), `server.key` and
`client-ca.crt` (the CA certificates trusted for client authentication). Keep CA
signing keys outside this directory. The server certificate must cover the name
used by clients. Set `DOWNLOAD_BOT_TOKEN_FILE` and `DOWNLOAD_AUTH_TOKEN_FILE` as
described below. The TLS frontend authenticates each client certificate before it
proxies the API to `gateway:80` or the exact download route to `downloads:8083`.
It mounts only its configuration and TLS files. Restrict its port to your app's
network in the host firewall.

```bash
"${remote[@]}" up -d --wait botapi gateway downloads remote
```

On the remote application host, configure the Bot API client with its HTTPS
base URL, trusted server CA, client certificate and client private key. Set
`SSL_CERT_FILE`, `DOWNLOAD_CLIENT_CERT_FILE`, `DOWNLOAD_CLIENT_KEY_FILE` and
`DOWNLOAD_AUTH_TOKEN_FILE` to the corresponding files on this host. The remote
file client needs the independent download credential and a file ID.

```bash
export API_BASE=https://api.example.com:8443
export DOWNLOAD_URL="$API_BASE/v1/files/download"
curl -sS --max-time 10 --cacert "$SSL_CERT_FILE" --cert "$DOWNLOAD_CLIENT_CERT_FILE" \
  --key "$DOWNLOAD_CLIENT_KEY_FILE" "$API_BASE/" | jq -e '.ok == false and .error_code == 404'
python3 examples/files/remote_client.py "$FILE_ID" > downloaded.bin
```

On the server, stop the selected stack with `"${remote[@]}" stop`. Each profile's
stop command keeps the Bot API data and downloaded media. Discard partial output
if a reader exits with an error.

### Synthetic verification

On a Linux host with Docker Compose 2.24.4+, OpenSSL and Python 3.11+, run
`python3 tools/check_deployment_profiles.py`. It builds the downloads image,
uses a disposable Compose project and a loopback mock upstream, checks the same
file bytes in all three profiles, then removes its containers and volumes.
Use `--downloads-image IMAGE` to exercise an already-built local candidate.
Public routing, production certificates and Telegram delivery require a separate
check on the target deployment.

## Профили развёртывания

Запускайте команды Bash из корня репозитория. Подготовьте раздельные каталоги
состояния, временных файлов и медиа, задайте владельца writer и закрепите
проверенные образы в приватном окружении Compose. Параметры host-процесса
экспортируйте отдельно. Наборы Compose-файлов для `stack`, `reader` и `remote`
приведены в начале [Deployment profiles](#deployment-profiles).

- **Приложение на хосте.** API доступен на `http://127.0.0.1:18080`.
  `BOT_A_ROOT` задаёт точный путь бота из getFile, а `BOT_A_HOST_ROOT` — его
  каталог на хосте. Последняя часть этих путей должна совпадать. Дайте отдельной
  учётной записи приложения доступ на чтение к этому поддереву и её собственному
  защищённому файлу токена. Запуск, проверка и остановка приведены в
  [командах для хоста](#linux-host).
- **Приложение в Docker.** В сети проекта используйте `http://gateway:80`.
  Reader получает один каталог медиа бота по тому же абсолютному пути и
  монтирует его только для чтения. Проверьте скачивание по известному file ID
  и остановите стек [командами Docker-профиля](#same-docker-network).
- **Удалённое приложение.** Overlay для Docker Compose 2.24.4+ убирает
  публикацию HTTP-портов gateway и downloads. `REMOTE_TLS_BIND` задаёт интерфейс
  публикации HTTPS на порту 8443.
  В `REMOTE_TLS_DIR` положите серверный сертификат, ключ и сертификаты CA,
  которым доверяете аутентификацию клиентов. На клиенте укажите свой сертификат,
  ключ и доверенный CA сервера. Для файлов нужен отдельный bearer credential.
  Клиенту достаточно file ID, доступ к диску сервера ему не требуется.
  [Команды запуска, проверки TLS, скачивания и остановки](#remote-https).

Команда `python3 tools/check_deployment_profiles.py` проверяет три профиля
в одноразовом Docker-проекте, используя синтетический file ID и временные
сертификаты. Для проверки рабочего развёртывания повторите команды выбранного
профиля со своими endpoint и сертификатами.

## Remote reader

Set `DOWNLOAD_BOT_TOKEN_FILE` and `DOWNLOAD_AUTH_TOKEN_FILE` to two protected
absolute files. The latter contains an independent random 32–256 character
credential (letters, digits, `.`, `_`, `~`, `-`), never the Telegram token.
Use the same qualified `DOWNLOADS_IMAGE`, `BOT_A_ROOT`, `BOT_A_HOST_ROOT` as above.

```sh
docker compose -f docker-compose.yml -f docker-compose.nonroot.yml -f docker-compose.files.yml \
  -f docker-compose.downloads.yml up -d
```

HTTP port 18082 binds loopback. Install `nginx.downloads.conf` in the host TLS
frontend and supply its certificate/key, then set `DOWNLOAD_URL` to
`https://downloads.example.com/v1/files/download` and run
`python examples/files/remote_client.py '<FILE_ID>' > downloaded.bin`.
The client reads auth from `DOWNLOAD_AUTH_TOKEN_FILE` or `DOWNLOAD_AUTH_TOKEN`.
The frontend has no media or bot token mounts. Do not publish the HTTP listener.

The only request body is `{"file_id":"<FILE_ID>"}`. Additional keys, query,
duplicate headers, chunked bodies and client paths are rejected. Errors: 401 auth;
400 malformed; 413 body over 4 KiB; 415 content type; 405 methods/HEAD; 416 Range;
404 missing/foreign/unsafe file; 502 upstream; 504 upstream timeout; 503 overload.
Responses are no-store attachments, streamed in blocks of at most 64 KiB, with
four active requests by default (`DOWNLOAD_WORKERS`, 1–32). Client timeout is 30s;
`DOWNLOAD_MAX_DURATION` sets the total deadline (600s default, 1–3600s).
Range, resume and retention SLA are not supported. Rotate auth by replacing the
protected secret file and restarting the handler; the old credential stops working.

The client requires one Content-Length and rejects truncation. Discard partial
stdout/output files whenever it exits nonzero. Path/URL-like file IDs are rejected
before any getFile request. A local image can also be built with the downloads
Compose service's `build:` configuration; qualification is still required.
