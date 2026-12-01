---
title: Documentation
permalink: /docs/en/
translation: /docs/ru/
---

# TG Selfhost Bot API

Run the official Telegram Bot API server in Docker with an independent entrypoint,
a webhook User-Agent patch, and migration helpers.

## Guides

- [Getting started](getting-started.md) — install with `docker-compose.yml` and `.env` and check the API on localhost.
- [Update a two-file installation](maintenance.md#two-file-installation) — keep settings and data in their original directory.
- [Configuration](configuration.md) — ports, environment variables, files and access.
- File access: split media + scoped RO volume, or the opt-in per-bot Bearer handler;
  [setup and trust boundary](configuration.md#files-in-local-mode).
- [Migration](migration.md) — cloud/local transitions and the current helper limitations.
- [Maintenance](maintenance.md) — image updates, backups, diagnostics and documentation.

[Русская версия](../ru/README.md) · [Browser migration tool](../../tg_selfhost_botapi_migrator.html)

## Components

| Component | Role |
| --- | --- |
| Official tdlib server | Bot API implementation |
| This project's image | Builds the server, applies the webhook patch and starts it from environment variables |
| nginx gateway | Forwards HTTP requests to the server |
| Observer | Token-free health and filtered operational snapshots on a private management listener |
| Runtime host CLI | Writes sanitized disk and actual image metadata without granting observer Docker access |
| Doctor host CLI | Checks installation and migration prerequisites with safe text/JSON reports |
| Python executor | Sealed plan/apply/status/resume for all four migration directions |
| Bash helper | Compatibility adapter to the same executor |
| Browser tool | Same-origin loopback helper UI; Pages remains the entry screen |

The build does not depend on aiogram. Their project packages the same official
server; this repository maintains its own Docker packaging.

The public GHCR image runs on `linux/amd64` and `linux/arm64`. See the [verified image digests](https://github.com/ichinya/tg-selfhost-botapi/blob/main/image-release.lock.json).

Implementation work is tracked in [issues](https://github.com/ichinya/tg-selfhost-botapi/issues).
For protected credentials and diagnostics, see [configuration](configuration.md#docker-compose-file-secrets) and [migration](migration.md#private-inputs-and-authority).

- [Audit / Аудит](audit-status.md)
