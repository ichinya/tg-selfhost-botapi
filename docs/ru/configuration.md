---
title: Настройки
translation: /docs/en/configuration.html
---

# Настройки

Для обычной установки заполните `API_ID` и `API_HASH` в файле `.env` рядом с `docker-compose.yml`. После изменения настроек выполните `docker compose up -d` в этой папке. Дополнительные файлы из `compose/` используются при [установке из репозитория](maintenance.md#установка-из-репозитория).

## Переменные Compose

| Переменная в `.env` | Назначение |
| --- | --- |
| `API_ID` | Обязательный API ID приложения |
| `API_HASH` | Обязательный API hash приложения |
| `GATEWAY_BIND` | Адрес шлюза на хосте, по умолчанию `127.0.0.1` |
| `BOTAPI_IMAGE` | Тег или digest образа, по умолчанию `ghcr.io/ichinya/tg-selfhost-botapi:latest` |

Для закрепления версии скопируйте значение `selected_release.botapi` в `BOTAPI_IMAGE` из [списка проверенных образов](https://github.com/ichinya/tg-selfhost-botapi/blob/main/image-release.lock.json).

## Адреса и хранение

| Настройка | Значение |
| --- | --- |
| Порт шлюза на хосте | `18080` |
| Внутренний адрес Bot API | `http://botapi:8081` |
| Постоянные данные на хосте | `./data` |
| Временные загрузки шлюза | Том Compose `gateway_client_temp` в `/var/cache/nginx/client_temp` |
| Каталог данных в контейнере | `/var/lib/telegram-bot-api` |
| UID/GID сервера по умолчанию | `101:101` |
| Локальный режим | Включён в Compose |

Адрес для приложения на хосте по умолчанию — `http://127.0.0.1:18080`. В сети Compose используйте `http://botapi:8081`. Webhook URL указывает на обработчик в вашем приложении. Если клиент находится на другом хосте, ограничьте доступ к шлюзу и настройте HTTPS.

<a id="файлы-в-local-mode"></a>

## Скачивание файлов бота

В локальном режиме `getFile` может вернуть путь внутри контейнера. Выбор способа скачивания зависит от того, где работает приложение.

| Где работает клиент | Как получить файл |
| --- | --- |
| На том же Docker-хосте | Подключите каталог медиа одного бота только для чтения с тем же абсолютным путём. |
| На другом хосте | Подключите сервис downloads за HTTPS и отправьте `file_id` в `POST /v1/files/download` с отдельным Bearer-токеном. |

Для обоих вариантов подготовьте раздельное хранение состояния, временных файлов и медиа. Подключите к базовому YAML сначала `compose/nonroot.yml`, затем `compose/files.yml`. Для удалённого клиента добавьте `compose/downloads.yml`. Шлюз возвращает 404 для `/file/`. Каталог `./data/` должен оставаться доступен только серверу Bot API. [Примеры с настройками и правами доступа](https://github.com/ichinya/tg-selfhost-botapi/blob/main/examples/files/README.md)

## Файловые секреты Docker Compose

Для дополнительного secrets overlay нужен Compose версии 2.24.4 или новее.
Храните API ID и hash в отдельных файлах вне репозитория, доступных entrypoint
контейнера, с правами только владельца (0400 или 0600). Локальные файловые
secrets Compose являются bind mount и сохраняют права файлов хоста; это не
зашифрованное хранилище. Укажите пути в `TELEGRAM_API_ID_SECRET_PATH` и
`TELEGRAM_API_HASH_SECRET_PATH`, затем выполните:

```sh
docker compose -f docker-compose.yml -f compose/secrets.yml up -d
```

Для локальной сборки добавьте `-f compose/build.yml` перед secrets-файлом. Оба файла параметров указаны в [инструкции по сборке](maintenance.md#сборка-из-исходников).
Overlay удаляет значения credentials из итогового окружения контейнера.
Прежняя конфигурация через переменные окружения сохраняется.

## Свой UID и GID

Для новой установки можно выбрать пользователя и группу, от которых будет работать сервер. В примере оба идентификатора равны 1000. Выберите два новых каталога вне корня веб-сервера и назначьте им владельца.

```sh
sudo install -d -m 0700 -o 1000 -g 1000 /srv/botapi/data /srv/botapi/scratch
```

Добавьте эти строки в тот же файл `.env`, где указаны параметры приложения Telegram.

```dotenv
BOTAPI_UID=1000
BOTAPI_GID=1000
BOTAPI_STATE_SOURCE=/srv/botapi/data
BOTAPI_TEMP_SOURCE=/srv/botapi/scratch
```

Первый `-f` выбирает базовый файл Compose, второй применяет настройки пользователя и каталогов. Используйте оба файла и в последующих командах для этой установки.

```sh
docker compose -f docker-compose.yml -f compose/nonroot.yml up -d
```

Для действующей установки сначала выполните [процедуру смены владельца](maintenance.md#смена-identity-сервера), чтобы сохранить состояние при смене путей или прав.

Этот дополнительный файл использует каталоги хоста. Если вы пишете собственную конфигурацию Compose с именованными томами, подготовьте **каждый новый пустой том** заранее с выбранными UID/GID и правами `0700`. Для уже заполненного тома сначала сделайте резервную копию и запланируйте смену владельца.

<a id="подключение-observability"></a>

## Мониторинг

Для приватных проверок доступности и мониторинга подготовьте каталоги на Docker-хосте и запустите профиль из корня репозитория.

```sh
install -d -m 0700 .observability
install -d -m 0755 .observability/runtime .observability/migration
sudo install -d -o 101 -g 101 -m 0700 .observability/registry .observability/credentials
docker compose -f docker-compose.yml -f compose/observability.yml up -d
```

Проверяйте `/health/live` и `/health/ready` по адресу `http://127.0.0.1:18081`. Порт статистики `8082` храните внутри контейнера. Если используете файловые секреты, укажите `compose/secrets.yml` перед `compose/observability.yml`. [Настройки мониторинга и Uptime Kuma](reference.md#uptime-kuma)

[Переменные контейнера, лимиты загрузки и журналы](reference.md) · [Миграция и настройка webhook](migration.md)
