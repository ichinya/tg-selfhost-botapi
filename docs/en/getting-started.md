---
title: Getting started
translation: /docs/ru/getting-started.html
---

# Getting started

You need Docker with Compose 2.23.1 or later and your Telegram application's `api_id` and `api_hash`. Get them under **API development tools** at [my.telegram.org](https://my.telegram.org).

## Start

In a new, empty directory, save the [standalone Compose file](https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/install/docker-compose.yml) as `docker-compose.yml` and the [settings template](https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/.env.example) as `.env`. You can download both files from a terminal with the following commands.

```sh
curl -fL -o docker-compose.yml https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/install/docker-compose.yml
curl -fL -o .env https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/.env.example
```

Open `.env` in an editor and replace the example values for `API_ID` and `API_HASH`. Save the file and start the server.

```sh
docker compose up -d
```

Compose pulls the published images, starts Bot API and waits for it to be ready before starting the gateway. Bot API stores its state in `./data`. Keep your `.env` private.

## Verify

```sh
docker compose ps
curl -i http://127.0.0.1:18080/
```

Look for `healthy` next to `botapi` and `Up` next to `gateway`. The Bot API root returns **HTTP 404** with the JSON field `"error_code":404`. This is the expected response and lets you check the server without a bot token. For a different result, inspect the logs with `docker compose logs --tail=50 botapi gateway`.

An application on the same host can reach the API at `http://127.0.0.1:18080`. To stop both services and keep their data, run `docker compose stop`.

## Optional setups

For the tools and optional Compose files below, use a checkout of the [repository](https://github.com/ichinya/tg-selfhost-botapi). Run the documented commands from its root. If you already use custom options, update paths such as `-f docker-compose.nonroot.yml` to `-f compose/nonroot.yml`. Use `nginx/` for any custom references to the gateway files. The base file and `./data` keep their existing paths.

- [Custom UID and GID](configuration.md#custom-uid-and-gid) for installations where the administrator manages directory ownership. The default server identity is `101:101`.
- [Docker applications, remote HTTPS access and file downloads](https://github.com/ichinya/tg-selfhost-botapi/blob/main/examples/files/README.md#deployment-profiles).
- [Building from source](maintenance.md#building-from-source) and [verifying an installation on a VPS](maintenance.md#verify-an-installation-on-a-vps).
- [Migrating an existing bot](migration.md) and [backing up its data](maintenance.md#cold-backup-update-and-rollback).
- [Troubleshooting with doctor](maintenance.md#doctor-preflight) and [monitoring with the optional observer](configuration.md#opt-in-observability).
