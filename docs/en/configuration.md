---
title: Configuration
translation: /docs/ru/configuration.html
---

# Configuration

For a standard installation, set `API_ID` and `API_HASH` in the `.env` beside `docker-compose.yml`. After changing settings, run `docker compose up -d` in that directory. The optional files under `compose/` are for a [Git checkout](maintenance.md#git-checkout).

## Compose environment

| Variable in `.env` | Purpose |
| --- | --- |
| `API_ID` | Required application API ID |
| `API_HASH` | Required application API hash |
| `GATEWAY_BIND` | Gateway host address; defaults to `127.0.0.1` |
| `BOTAPI_IMAGE` | Optional image tag or digest; defaults to `ghcr.io/ichinya/tg-selfhost-botapi:latest` |

To pin a release, set `BOTAPI_IMAGE` to the `selected_release.botapi` value in the [verified image list](https://github.com/ichinya/tg-selfhost-botapi/blob/main/image-release.lock.json).

## Addresses and storage

| Setting | Value |
| --- | --- |
| Gateway port on the host | `18080` |
| Internal Bot API endpoint | `http://botapi:8081` |
| Persistent state on the host | `./data` |
| Gateway upload spool | Project-scoped `gateway_client_temp` volume at `/var/cache/nginx/client_temp` |
| State directory inside the container | `/var/lib/telegram-bot-api` |
| Default server user/group IDs | `101:101` |
| Local mode | Enabled by Compose |

Applications on the host use `http://127.0.0.1:18080` by default. Inside the Compose network, use `http://botapi:8081`. The webhook URL points to the receiver in your application. For remote clients, restrict access to the gateway and configure HTTPS.

## Files in local mode

In local mode, `getFile` can return a path inside the container. Choose the download method based on where the application runs.

| Client location | How to retrieve a file |
| --- | --- |
| On the same Docker host | Mount one bot’s media subtree read-only at the same absolute path. |
| On a remote host | Put the downloads service behind HTTPS and send `file_id` to `POST /v1/files/download` with a separate Bearer token. |

For both setups, separate state, temporary files and media. Add `compose/nonroot.yml` and then `compose/files.yml` to the base YAML. For remote downloads also add `compose/downloads.yml`. The gateway returns 404 for `/file/`. Keep `./data/` private to the Bot API server. [Setup and permission examples](https://github.com/ichinya/tg-selfhost-botapi/blob/main/examples/files/README.md)

## Docker Compose file secrets

Compose 2.24.4 or newer supports the optional secrets overlay. Store API ID and
hash in separate host files outside the checkout, readable by the container
entrypoint and restricted to their owner (0400 or 0600). Local Compose file
secrets are bind mounts and retain host filesystem permissions; they are not an
encrypted secret store. Set `TELEGRAM_API_ID_SECRET_PATH` and
`TELEGRAM_API_HASH_SECRET_PATH` to those paths, then run:

```sh
docker compose -f docker-compose.yml -f compose/secrets.yml up -d
```

For a local build insert `-f compose/build.yml` before the secrets file. Pass both env files from the [local build instructions](maintenance.md#building-from-source).
The overlay removes inline credentials from the effective container environment.
The existing environment-only configuration remains available.

## Custom UID and GID

Use this option on a new installation when the server must run as a specific numeric user and group. The example uses UID 1000 and GID 1000. Choose two new directories outside the web root and give that user access.

```sh
sudo install -d -m 0700 -o 1000 -g 1000 /srv/botapi/data /srv/botapi/scratch
```

Add these lines to the same `.env` that contains your API credentials.

```dotenv
BOTAPI_UID=1000
BOTAPI_GID=1000
BOTAPI_STATE_SOURCE=/srv/botapi/data
BOTAPI_TEMP_SOURCE=/srv/botapi/scratch
```

The first `-f` selects the base Compose file. The second applies the user, group and host directories. Use both files when managing this installation.

```sh
docker compose -f docker-compose.yml -f compose/nonroot.yml up -d
```

For an existing installation, follow [Changing the server identity](maintenance.md#changing-the-server-identity) before switching storage paths or owners.

The supplied overlay uses bind mounts. If you write a separate Compose file with named volumes, initialize **each new empty volume** with the chosen UID/GID and mode `0700` before starting the service. Existing data needs a backup and a planned ownership change.

## Opt-in observability

For private health checks and monitoring, prepare the directories on the Docker host and start the optional services from the checkout.

```sh
install -d -m 0700 .observability
install -d -m 0755 .observability/runtime .observability/migration
sudo install -d -o 101 -g 101 -m 0700 .observability/registry .observability/credentials
docker compose -f docker-compose.yml -f compose/observability.yml up -d
```

Check `/health/live` and `/health/ready` at `http://127.0.0.1:18081`. Keep the raw statistics port `8082` internal. When using file secrets, list `compose/secrets.yml` before `compose/observability.yml`. [Monitoring and Uptime Kuma](reference.md#uptime-kuma)

[Container variables, upload limits and logs](reference.md) · [Migration and webhook configuration](migration.md)
