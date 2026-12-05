# TG Selfhost Bot API

Run the [official Telegram Bot API server](https://github.com/tdlib/telegram-bot-api) in Docker. The published image supports AMD64 and ARM64 and sends outgoing webhooks with `User-Agent: WebhookDelivery/1.0`.

[Русская документация](docs/ru/README.md) · [English documentation](docs/en/README.md)

## Start a server

You need Docker Compose 2.23.1 or later and two files in a new private directory.

| Save as | Download |
| --- | --- |
| `docker-compose.yml` | [Standalone Compose file with Nginx](https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/install/docker-compose.yml) |
| `.env` | [Settings template](https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/.env.example) |

Set `API_ID` and `API_HASH` in `.env` using your application credentials from [my.telegram.org](https://my.telegram.org). In the same directory run

```sh
docker compose up -d
docker compose ps
```

When `botapi` is healthy and `gateway` is up, the API is available at `http://127.0.0.1:18080` on this host. Compose keeps bot state in `./data/`. [Installation guide](docs/en/getting-started.md) · [Установка](docs/ru/getting-started.md)

## Update a running server

The default installation follows the Bot API image tag `latest`. To apply an update, run this in the existing installation directory with the same Compose files.

```sh
docker compose pull && docker compose up -d
```

Compose reuses your `.env` and `./data/`. For a Bot API-only update or a deployment pinned to a digest, see the [update guide](docs/en/maintenance.md#update-an-installation) · [Обновление на русском](docs/ru/maintenance.md#обновление-установки).

## Move an existing bot

Choose the source, destination and update method in the form. It generates `helper.json` and a command to download and start the standalone migrator. Enter the bot token in the local interface. [Open the migration form](https://ichinya.github.io/tg-selfhost-botapi/tg_selfhost_botapi_migrator.html) · [Migration guide](docs/en/migration.md) · [Инструкция по переносу](docs/ru/migration.md)
