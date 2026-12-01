---
title: Установка
translation: /docs/en/getting-started.html
---

# Установка

Понадобятся Docker с плагином Compose и параметры приложения Telegram `api_id` и `api_hash`. Их можно получить в разделе **API development tools** на [my.telegram.org](https://my.telegram.org).

## Запуск

Скачайте проект и создайте файл настроек.

```sh
git clone https://github.com/ichinya/tg-selfhost-botapi.git
cd tg-selfhost-botapi
cp .env.example .env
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

- [Свой UID и GID](configuration.md#свой-uid-и-gid) — для установки, в которой владельца каталогов задаёт администратор. По умолчанию сервер работает под `101:101`.
- [Приложение в Docker, удалённый доступ по HTTPS и скачивание файлов](https://github.com/ichinya/tg-selfhost-botapi/blob/main/examples/files/README.md#deployment-profiles).
- [Сборка из исходников](maintenance.md#сборка-из-исходников) и [проверка установки на VPS](maintenance.md#проверка-установки-на-vps).
- [Перенос существующего бота](migration.md) и [резервное копирование](maintenance.md#холодный-backup-обновление-и-rollback).
- [Диагностика с помощью doctor](maintenance.md#предварительная-диагностика-doctor) и [подключение мониторинга](configuration.md#подключение-observability).
