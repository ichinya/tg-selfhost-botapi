# TG Selfhost Bot API

Self-hosted Telegram Bot API in Docker, built directly from the official
[tdlib server](https://github.com/tdlib/telegram-bot-api).
Includes a webhook User-Agent patch and migration tools.

[English docs](docs/en/README.md) · [Документация на русском](docs/ru/README.md) ·
[Documentation website](https://ichinya.github.io/tg-selfhost-botapi/) ·
[Migration tool](https://ichinya.github.io/tg-selfhost-botapi/tg_selfhost_botapi_migrator.html)

## Quick start

With Docker Compose 2.23.1 or later, start in an empty directory and download two files.

- Save the [standalone Compose file](https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/install/docker-compose.yml) as `docker-compose.yml`. It includes the Nginx configuration.
- Save the [settings template](https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/.env.example) as `.env`.

Open `.env` and enter your Telegram application's `API_ID` and `API_HASH` from [my.telegram.org](https://my.telegram.org). Save the file, then start the published image.

```sh
docker compose up -d
docker compose ps
```

When `botapi` is healthy and `gateway` is up, the API is ready at `http://127.0.0.1:18080`. [Full installation guide](docs/en/getting-started.md) · [Инструкция на русском](docs/ru/getting-started.md).

- Official server source; independent Docker entrypoint.
- `User-Agent: WebhookDelivery/1.0` on outgoing webhooks.
- Checked image builds and nightly upstream checks.
- One Python migration executor with a Bash adapter and local helper UI.

The API gateway binds to localhost and rejects the old `/file` interface with 404.
For downloads use explicit split storage with a scoped reader or the per-bot
authenticated handler: [English](docs/en/configuration.md#files-in-local-mode) ·
[Русский](docs/ru/configuration.md#файлы-в-local-mode).

[Contributing](CONTRIBUTING.md) · [Issues](https://github.com/ichinya/tg-selfhost-botapi/issues)

See the [runtime identity contract](docs/en/configuration.md#addresses-and-storage) for non-root deployments.
File secrets: [EN](docs/en/configuration.md#docker-compose-file-secrets) · [RU](docs/ru/configuration.md#файловые-секреты-docker-compose).

## Repository layout

| Path | Used for |
| --- | --- |
| `install/docker-compose.yml` | Standalone server installation. Compose reads `.env` alongside it and creates `./data/` on first start. |
| Root `docker-compose.yml` | Running from a Git checkout with the configuration in `nginx/`. |
| `compose/` | Optional Compose files for local builds, storage, secrets, downloads and monitoring. |
| `tools/` | Migration, diagnostics and maintenance commands run from the checkout. |

To update an existing server, follow the instructions for its installation method. [English](docs/en/maintenance.md#update-an-installation) · [Русский](docs/ru/maintenance.md#обновление-установки)
