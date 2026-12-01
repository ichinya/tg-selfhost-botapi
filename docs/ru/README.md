---
title: Документация
permalink: /docs/ru/
translation: /docs/en/
---

# TG Selfhost Bot API

Официальный Telegram Bot API сервер в Docker: собственный entrypoint, патч
User-Agent для webhook и инструменты миграции.

## Инструкции

- [Установка](getting-started.md) — запустить сервер с помощью `docker-compose.yml` и `.env` и проверить его на своём хосте.
- [Обновление установки из двух файлов](maintenance.md#установка-из-двух-файлов) — сохранить настройки и данные в прежней папке.
- [Настройки](configuration.md) — порты, переменные, файлы и доступ.
- Доступ к файлам: split media + scoped RO volume либо opt-in per-bot Bearer handler;
  [подготовка и граница доверия](configuration.md#файлы-в-local-mode).
- [Миграция](migration.md) — переходы между облаком и локальными серверами, ограничения утилит.
- [Обслуживание](maintenance.md) — обновления, резервные копии, диагностика и документация.

[English version](../en/README.md) · [Мигратор в браузере](../../tg_selfhost_botapi_migrator.html)

## Компоненты

| Компонент | Назначение |
| --- | --- |
| Официальный сервер tdlib | Реализует Bot API |
| Образ этого проекта | Собирает сервер, применяет патч webhook и запускает его с настройками из окружения |
| nginx | Проксирует HTTP-запросы к серверу |
| Observer | Health без входа ботом и безопасные operational snapshots через private management listener |
| Runtime host CLI | Пишет безопасные metadata диска и фактического образа без Docker-доступа у observer |
| Host CLI doctor | Проверяет установку и предпосылки миграции, выводит безопасный text/JSON отчёт |
| Python-исполнитель | Неизменяемый plan/apply/status/resume для четырёх направлений |
| Bash-утилита | Совместимый адаптер к общему исполнителю |
| Браузерный инструмент | UI loopback helper на одном origin; Pages остаётся входной страницей |

Сборка не зависит от aiogram. Их проект упаковывает тот же официальный сервер;
здесь используется собственная Docker-упаковка.

Публичный образ из GHCR поддерживает `linux/amd64` и `linux/arm64`. Точные образы перечислены в [списке проверенных digest](https://github.com/ichinya/tg-selfhost-botapi/blob/main/image-release.lock.json).

Дальнейшая работа собрана в [issues](https://github.com/ichinya/tg-selfhost-botapi/issues).
Защищённые credentials и диагностика описаны в [настройках](configuration.md#файловые-секреты-docker-compose) и [миграции](migration.md#приватные-входы-и-authority).

- [Audit / Аудит](audit-status.md)
