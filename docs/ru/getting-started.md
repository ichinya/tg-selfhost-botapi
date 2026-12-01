---
title: Установка
translation: /docs/en/getting-started.html
---

# Установка

Понадобятся Docker с Compose версии 2.23.1 или новее и параметры приложения Telegram `api_id` и `api_hash`. Их можно получить в разделе **API development tools** на [my.telegram.org](https://my.telegram.org).

## Запуск

В новой пустой папке с ограниченным доступом сохраните [файл Compose](https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/install/docker-compose.yml) под именем `docker-compose.yml`, а [шаблон настроек](https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/.env.example) под именем `.env`. Можно скачать оба файла командами ниже.

```sh
curl -fL -o docker-compose.yml https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/install/docker-compose.yml
curl -fL -o .env https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/.env.example
```

Откройте `.env` в редакторе и замените значения `API_ID` и `API_HASH` на свои. Сохраните файл и запустите сервер.

```sh
docker compose up -d
```

Compose скачает готовые образы, запустит Bot API и, когда тот будет готов, запустит gateway. После первого запуска в папке установки будут три элемента.

```text
docker-compose.yml   # сервисы и встроенная конфигурация Nginx
.env                 # приватные настройки приложения Telegram
data/                # состояние Bot API, создаётся при первом запуске
```

## Проверка

```sh
docker compose ps
curl -i http://127.0.0.1:18080/
```

У `botapi` должен появиться статус `healthy`, у `gateway` — `Up`. На запрос к корню Bot API отвечает **HTTP 404** с JSON-полем `"error_code":404`. Это ожидаемый ответ, по которому можно проверить сервер без токена бота. Если ответ другой, посмотрите журналы командой `docker compose logs --tail=50 botapi gateway`.

Приложение на этом же хосте может обращаться к API по адресу `http://127.0.0.1:18080`. Чтобы остановить оба сервиса и сохранить данные, выполните `docker compose stop`.

Для действующего сервера используйте [инструкцию по обновлению установки из двух файлов](maintenance.md#установка-из-двух-файлов).

## Дополнительные варианты

Для своих настроек шлюза, дополнительных файлов Compose, диагностики и миграции понадобится [копия репозитория](https://github.com/ichinya/tg-selfhost-botapi). Выполняйте примеры ниже из её корня. Если копия уже была установлена, сверьтесь с [новыми путями к файлам](maintenance.md#установка-из-репозитория).

- [Свой UID и GID](configuration.md#свой-uid-и-gid) — для установки, в которой владельца каталогов задаёт администратор. По умолчанию сервер работает под `101:101`.
- [Приложение в Docker, удалённый доступ по HTTPS и скачивание файлов](https://github.com/ichinya/tg-selfhost-botapi/blob/main/examples/files/README.md#deployment-profiles).
- [Сборка из исходников](maintenance.md#сборка-из-исходников) и [проверка установки на VPS](maintenance.md#проверка-установки-на-vps).
- [Перенос существующего бота](migration.md) и [резервное копирование](maintenance.md#холодный-backup-обновление-и-rollback).
- [Диагностика с помощью doctor](maintenance.md#предварительная-диагностика-doctor) и [подключение мониторинга](configuration.md#подключение-observability).
