---
title: Getting started
translation: /docs/ru/getting-started.html
---

# Getting started

You need Docker with Compose 2.23.1 or later and your Telegram application's `api_id` and `api_hash`. Get them under **API development tools** at [my.telegram.org](https://my.telegram.org).

## Start

In a new, private, empty directory, save the [standalone Compose file](https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/install/docker-compose.yml) as `docker-compose.yml` and the [settings template](https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/.env.example) as `.env`. You can download both files from a terminal with the following commands.

```sh
curl -fL -o docker-compose.yml https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/install/docker-compose.yml
curl -fL -o .env https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/.env.example
```

Open `.env` in an editor and replace the example values for `API_ID` and `API_HASH`. Save the file and start the server.

```sh
docker compose up -d
```

Compose pulls the published images, starts Bot API and waits for it to be ready before starting the gateway. After the first start, your directory contains these three entries.

```text
docker-compose.yml   # services and embedded Nginx configuration
.env                 # private Telegram application settings
data/                # Bot API state, created on first start
```

## Verify

```sh
docker compose ps
curl -i http://127.0.0.1:18080/
```

Look for `healthy` next to `botapi` and `Up` next to `gateway`. The Bot API root returns **HTTP 404** with the JSON field `"error_code":404`. This is the expected response and lets you check the server without a bot token. For a different result, inspect the logs with `docker compose logs --tail=50 botapi gateway`.

An application on the same host can reach the API at `http://127.0.0.1:18080`. To stop both services and keep their data, run `docker compose stop`.

For an existing server, follow the [two-file update procedure](maintenance.md#two-file-installation).

## Optional setups

For a custom gateway, extra Compose files or tools such as doctor and the migrator, use a [Git checkout](https://github.com/ichinya/tg-selfhost-botapi). Run the examples below from its root. If you have an older checkout, see the [new file paths](maintenance.md#git-checkout).

- [Custom UID and GID](configuration.md#custom-uid-and-gid) for installations where the administrator manages directory ownership. The default server identity is `101:101`.
- [Docker applications, remote HTTPS access and file downloads](https://github.com/ichinya/tg-selfhost-botapi/blob/main/examples/files/README.md#deployment-profiles).
- [Building from source](maintenance.md#building-from-source) and [verifying an installation on a VPS](maintenance.md#verify-an-installation-on-a-vps).
- [Migrating an existing bot](migration.md) and [backing up its data](maintenance.md#cold-backup-update-and-rollback).
- [Troubleshooting with doctor](maintenance.md#doctor-preflight) and [monitoring with the optional observer](configuration.md#opt-in-observability).
