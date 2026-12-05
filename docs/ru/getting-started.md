---
title: Установка
translation: /docs/en/getting-started.html
---

# Установка

Понадобятся Docker с Compose 2.23.1 или новее и два значения из раздела **API development tools** на [my.telegram.org](https://my.telegram.org). Токен бота для запуска сервера не нужен.

## Запуск

Выполните команды в новой пустой папке. В ней будут настройки и данные сервера.

```sh
umask 077
curl -fL -o docker-compose.yml https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/install/docker-compose.yml
curl -fL -o .env https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/.env.example
```

Откройте `.env` в редакторе и подставьте свои `API_ID` и `API_HASH`. Затем запустите сервер и шлюз Nginx одной командой.

```sh
docker compose up -d
```

## Проверка

```sh
docker compose ps
curl -i http://127.0.0.1:18080/
```

У `botapi` должен появиться статус `healthy`, у `gateway` — `Up`. Корень API возвращает **HTTP 404** с JSON-полем `"error_code":404`. Такой ответ подтверждает, что шлюз на этом хосте передаёт запрос серверу. Если результат другой, выполните `docker compose logs --tail=50 botapi gateway`.

Приложению на этом же хосте укажите адрес Bot API `http://127.0.0.1:18080`. Если бот уже работает через облако Telegram, сначала пройдите [миграцию](migration.md).

Для остановки используйте `docker compose stop`. Сохраните `.env` и созданный при первом запуске каталог `./data/`. Для действующей установки есть [инструкция по обновлению](maintenance.md#установка-из-двух-файлов), а для приложений в другом контейнере или на другом хосте — [примеры подключения](https://github.com/ichinya/tg-selfhost-botapi/blob/main/examples/files/README.md#deployment-profiles).
