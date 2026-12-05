---
title: Getting started
translation: /docs/ru/getting-started.html
---

# Getting started

You need Docker with Compose 2.23.1 or later and the two application credentials under **API development tools** at [my.telegram.org](https://my.telegram.org). You can start the server without a bot token.

## Start

Run these commands in a new, empty directory. This is where your settings and server data will live.

```sh
umask 077
curl -fL -o docker-compose.yml https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/install/docker-compose.yml
curl -fL -o .env https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/.env.example
```

Edit `.env` and enter your `API_ID` and `API_HASH`. Then start the server and its Nginx gateway together.

```sh
docker compose up -d
```

## Verify

```sh
docker compose ps
curl -i http://127.0.0.1:18080/
```

Look for `healthy` next to `botapi` and `Up` next to `gateway`. The API root returns **HTTP 404** with the JSON field `"error_code":404`. This response confirms the local gateway reached the server. For any other result, run `docker compose logs --tail=50 botapi gateway`.

Use `http://127.0.0.1:18080` as the Bot API address for an application on this host. If your bot already uses Telegram's cloud API, follow the [migration guide](migration.md) first.

To stop the stack, run `docker compose stop`. Keep `.env` and the `./data/` directory created on first start. For a running installation, see the [update guide](maintenance.md#update-an-installation). For clients in another container or on a different host, see the [connection examples](https://github.com/ichinya/tg-selfhost-botapi/blob/main/examples/files/README.md#deployment-profiles).
