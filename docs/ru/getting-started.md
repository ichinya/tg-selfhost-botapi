---
title: Установка
translation: /docs/en/getting-started.html
---

# Установка

Понадобятся Docker с Compose версии 2.23.1 или новее и параметры приложения Telegram `api_id` и `api_hash`. Их можно получить в разделе **API development tools** на [my.telegram.org](https://my.telegram.org).

## Запуск

В новой пустой папке сохраните [файл Compose](https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/install/docker-compose.yml) под именем `docker-compose.yml`, а [шаблон настроек](https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/.env.example) под именем `.env`. Можно скачать оба файла командами ниже.

```sh
curl -fL -o docker-compose.yml https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/install/docker-compose.yml
curl -fL -o .env https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/.env.example
```

Откройте `.env` в редакторе и замените значения `API_ID` и `API_HASH` на свои. Сохраните файл и запустите сервер.

```sh
docker compose up -d
```

Compose скачает готовые образы, запустит Bot API и, когда тот будет готов, запустит gateway. Состояние Bot API хранится в `./data`. Храните `.env` в приватном каталоге.

## Проверка

```sh
docker compose ps
curl -i http://127.0.0.1:18080/
```

У `botapi` должен появиться статус `healthy`, у `gateway` — `Up`. На запрос к корню Bot API отвечает **HTTP 404** с JSON-полем `"error_code":404`. Это ожидаемый ответ, по которому можно проверить сервер без токена бота. Если ответ другой, посмотрите журналы командой `docker compose logs --tail=50 botapi gateway`.

Приложение на этом же хосте может обращаться к API по адресу `http://127.0.0.1:18080`. Чтобы остановить оба сервиса и сохранить данные, выполните `docker compose stop`.

## Дополнительные варианты

Для дополнительных файлов Compose и утилит ниже скачайте [репозиторий](https://github.com/ichinya/tg-selfhost-botapi) и выполняйте команды из его корня. Если вы уже используете дополнительные настройки, обновите пути в своих командах, например `-f docker-compose.nonroot.yml` на `-f compose/nonroot.yml`. Если в ваших скриптах указаны конфиги Nginx, добавьте к их путям `nginx/`. Пути к базовому файлу и каталогу `./data` сохранились.

- [Свой UID и GID](configuration.md#свой-uid-и-gid) — для установки, в которой владельца каталогов задаёт администратор. По умолчанию сервер работает под `101:101`.
- [Приложение в Docker, удалённый доступ по HTTPS и скачивание файлов](https://github.com/ichinya/tg-selfhost-botapi/blob/main/examples/files/README.md#deployment-profiles).
- [Сборка из исходников](maintenance.md#сборка-из-исходников) и [проверка установки на VPS](maintenance.md#проверка-установки-на-vps).
- [Перенос существующего бота](migration.md) и [резервное копирование](maintenance.md#холодный-backup-обновление-и-rollback).
- [Диагностика с помощью doctor](maintenance.md#предварительная-диагностика-doctor) и [подключение мониторинга](configuration.md#подключение-observability).
