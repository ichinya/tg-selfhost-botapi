---
title: TG Selfhost Bot API
description: Run the official Telegram Bot API server in your own Docker environment.
translation: /docs/ru/
---

# Telegram Bot API on your own server

Docker packaging for the official Telegram Bot API, a webhook User-Agent fix,
and tools for planning a move between Bot API servers.

## Install with Docker Compose

Download the standalone Compose file and save the settings template as `.env`. The Compose file includes the Nginx configuration.

- [Install in English](docs/en/getting-started.md) · [Установка на русском](docs/ru/getting-started.md)
- [Update an existing installation](docs/en/maintenance.md#two-file-installation) · [Обновление существующей установки](docs/ru/maintenance.md#установка-из-двух-файлов)
- [English documentation](docs/en/README.md) · [Документация на русском](docs/ru/README.md)

## Migration tool

[Open the browser migration tool](tg_selfhost_botapi_migrator.html).
Its existing URL is unchanged. Review the [migration guide](docs/en/migration.md)
before using it with a real bot. Pages provides the entry screen; execution
uses the same-origin loopback helper. Сама Pages-страница миграцию не выполняет:
запустите локальный helper по инструкции EN/RU.

## Project

[Source code](https://github.com/ichinya/tg-selfhost-botapi) ·
[Issues](https://github.com/ichinya/tg-selfhost-botapi/issues) ·
[Contributing](CONTRIBUTING.md)
