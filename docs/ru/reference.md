---
title: Технический справочник
translation: /docs/en/reference.html
---

# Технический справочник

Этот справочник пригодится при настройке нестандартного сервера и проверке образа перед выпуском. Для обычного обновления используйте [обслуживание](maintenance.md). Команды с путями `tools/` выполняйте из корня репозитория.

[Переменные контейнера](#переменные-контейнера) · [Лимиты загрузок](#текущие-ограничения) · [Мониторинг](#uptime-kuma) · [Диагностика](#справочник-оператора-doctor) · [Миграция из терминала](#миграция-из-терминала) · [Сборка образа](#сборка-образа)

## Переменные контейнера

Они настраивают entrypoint образа. В текущем Compose переменные
`API_ID/API_HASH` передаются как `TELEGRAM_API_ID/TELEGRAM_API_HASH`.

| Переменная | Назначение / значение по умолчанию |
| --- | --- |
| `TELEGRAM_API_ID`, `TELEGRAM_API_HASH` | Обязательные учётные данные |
| `TELEGRAM_API_ID_FILE`, `TELEGRAM_API_HASH_FILE` | Чтение соответствующих данных из смонтированного файла |
| `TELEGRAM_WORK_DIR` | Каталог состояния; задаётся образом |
| `TELEGRAM_TEMP_DIR` | Временный каталог; задаётся образом |
| `TELEGRAM_HTTP_PORT` | Порт Bot API; `8081` |
| `TELEGRAM_LOCAL` | Local mode; Compose задаёт `true` |
| `TELEGRAM_STAT` | Статистика на порту `8082`; по умолчанию выключена |
| `TELEGRAM_LOG_FILE`, `TELEGRAM_VERBOSITY` | Путь журнала и уровень логирования |
| `TELEGRAM_FILTER` | Фильтр по user ID бота |
| `TELEGRAM_MAX_CONNECTIONS`, `TELEGRAM_MAX_WEBHOOK_CONNECTIONS` | Лимиты соединений |
| `TELEGRAM_PROXY` | HTTP proxy для исходящих webhook |
| `TELEGRAM_HTTP_IP_ADDRESS` | Адрес прослушивания Bot API |

Булевы флаги принимают `true/false` и `1/0`. Не задавайте одновременно значение
учётных данных и его вариант `_FILE`. Для файловых секретов нужны монтирование и
изменение environment сервиса: одной записи `_FILE` в `.env` недостаточно.

Endpoint статистики оставляйте внутренним: upstream может выводить токены ботов.
nginx сейчас обращается к порту `8081`; изменение порта контейнера требует
соответствующей правки nginx.

## User-Agent webhook

При сборке к официальному серверу применяется `patches/webhook-user-agent.patch`.
Обновления отправляются с `User-Agent: WebhookDelivery/1.0`. Нейтральное имя не
содержит `bot`, по которому получатели могут блокировать роботов. Входящие заголовки
nginx или запрос `setWebhook` этот исходящий заголовок не настраивают.

## Перенос в отдельное хранилище

1. Остановите клиентов, downloads, writers Bot API и supervisors, которые их
   перезапускают. Согласованно сохраните private state, identity образа, Compose/env,
   secret files и отдельно media для уже разделённой установки.
2. В окно обслуживания включите non-root и `compose/files.yml` с проверенным образом
   и конфигурацией. Не копируйте state/binlogs в media и не исправляйте пути TDLib
   DB вручную. По умолчанию переход создаёт новый media cache. Подготовьте media source
   для настроенных UID/GID по [инструкции о раздельном хранилище](maintenance.md#раздельное-хранилище); Compose требует существующий каталог.
3. Повторите getFile по сохранённым file_id. Перед доступом consumers проверьте
   новую media subtree, bytes/digest, ownership и mapping. Если upstream вернул
   старый private path, оставьте отказ и разберитесь в причине; доступ к state
   расширять нельзя. Сохранность старого cache/path не обещается. Холодный перенос
   с сохранением путей требует отдельной проверки выбранной upstream-версии.
4. Для rollback остановите новых writers и восстановите совместимые image,
   конфигурацию, private state и прежний layout из согласованного backup. Одного
   отката образа недостаточно. При self-to-self снимки media и state согласуются.

Не меняйте права cache рекурсивно и не открывайте его всем. Проверьте реальные
TDLib modes и настроенные UID/GID writer; reader использует ту же identity либо отдельно
проверенную read/traverse ACL. Каждому reader/handler — одна RO subtree, без parent,
соседних ботов, private temp/log/secrets и nested mounts. Local API и writer
доверенные; взаимно недоверенным операторам нужны отдельные instances/storage.

Для ротации замените защищённый Bearer-файл и перезапустите downloads. Проверьте
401 со старым credential и synthetic bytes с новым. Cache eviction, I/O timeout
30 секунд и общий deadline могут прервать передачу; Range/resume и retention SLA
не обещаются. Не вставляйте token-bearing paths в отчёты.

## Хранение загрузок gateway и применение изменений

Project-scoped volume `gateway_client_temp` содержит буферизованные тела запросов,
отделён от состояния Bot API и может содержать конфиденциальные загрузки. Проверяйте
место и inode на каждой файловой системе, включая диск Docker Desktop, и право
записи worker nginx. Расчёт параллельных запросов приведён в
[настройках](configuration.md); volume не резервирует ёмкость. Резервную копию
состояния Bot API ведите отдельно от spool.

До применения проверьте модель Compose и конфигурацию nginx. Для нового mount
нужно пересоздать gateway; активные загрузки прервутся:

```sh
docker compose config --quiet
docker compose run --rm --no-deps gateway nginx -t
docker compose up -d --no-deps --force-recreate gateway
docker compose exec gateway nginx -T
```

Проверьте загруженные настройки приватно и работоспособность синтетическим запросом.
Для отката восстановите согласованную предыдущую пару файлов nginx и Compose,
проверьте и снова пересоздайте gateway; сохраните данные Bot API. Не используйте
`down -v` на рабочем стеке. Очищайте только точно выбранный spool volume при
отсутствии запросов; не удаляйте вручную файлы активных тел.

HTTP 411 означает отказ публичного listener для transfer encoding; 429 — превышение
частоты или числа одновременных загрузок. Перед изменением лимитов проверьте
адреса клиентов, видимые nginx, бюджет spool и deadlines ingress. Лимит слотов
сам по себе не гарантирует справедливость или полное время загрузки.
HTTP 413 может указывать на лимит тела или ingress, 408 — на таймаут тела клиента,
504 — на таймаут upstream. Проверяйте также ограничения клиента и внешнего proxy,
свободное место и inode. По умолчанию шлюз направляет журнал ошибок Nginx в `/dev/null`. Для диагностики используйте HTTP-статус и журнал доступа, из которого исключены токены.

## Текущие ограничения

Короткий флаг каталога файлов `-f` отклоняется: используйте проверяемые длинные
флаги. Значения `file_id`, похожие на путь или URL, отклоняются до запроса upstream.
Поставляемый remote client требует один Content-Length и завершается с ошибкой
при усечённом ответе; после ненулевого exit удалите частично сохранённый файл.

Doctor берёт `--files-dir` из фактического argv (fallback — work), сопоставляет
media/private backings и проверяет scoped RO mounts consumers. Свободная ёмкость
одной FS учитывается один раз. Auth handler и mapping приложения остаются UNKNOWN
до независимой проверки `tools/check_file_contract.py`. Переданный JSON receipt
не даёт READY.

- nginx возвращает 404 для запросов `/file` и `/file/` и не раздаёт каталог состояния.
- Для методов Bot API, принимающих файлы, лимит тела — `2048m` (2 147 483 648 байт),
  включая multipart-поля и все вложения; превышение даёт HTTP 413. Буферизация
  запроса включена: до передачи upstream тело сохраняется на отдельном дисковом
  volume. Для загрузок таймауты простоя чтения от клиента и отправки upstream — 300 секунд,
  чтения ответа — 600 секунд, соединения — 5 секунд. Это не общие deadlines.
  Upstream указывает до 2000 MB на файл в local mode; лимит gateway относится ко
  всему телу, поэтому вложения делят общий бюджет. Из 2048 MiB остаётся 48 MiB
  сверх 2000 MiB для multipart. Ограничения метода, образа, клиента и внешнего
  ingress сохраняются; успешная загрузка в Telegram не гарантирована. У pinned
  upstream есть собственный предел простоя около 500 секунд, nginx его не продлевает.

  Буферизация добавляет дисковый I/O и задерживает передачу до полного приёма.
  Для N параллельных загрузок рассчитывайте до N × 2 GiB плюс резерв только для
  nginx: при N=2 это около 4 GiB плюс резерв. Добавьте потребности Bot API в
  temp/work/cache на той же файловой системе. Volume не резервирует место или
  квоту, а стандартный резерв Doctor 1 GiB не подтверждает готовность к большим
  загрузкам. Проверяйте байты и inode, включая диск Docker Desktop. Spool может
  содержать конфиденциальные данные; ограничьте доступ. Допускаются две загрузки
  на адрес и четыре всего: зарезервируйте минимум 8 GiB плюс рабочий запас. Частота
  начала загрузок — 2/с на адрес (burst 4) и 10/с общая (burst 20); превышение
  возвращает 429. Ingress должен сохранять адрес клиента: nginx не доверяет
  forwarded-заголовкам. Разрешены GET, HEAD и POST; тела GET/HEAD отклоняются,
  остальные методы получают 403.

  Обычные RPC ограничены 1 MiB; таймаут простоя тела/отправки — 15 секунд,
  чтения ответа — 30 секунд. Для `getUpdates` чтение — 600 секунд. Публичный
  порт 80 до чтения тела отклоняет Transfer-Encoding с 411: передавайте загрузки
  с Content-Length. Внутренний порт 82 принимает chunked и не опубликован в
  Compose; открывайте его только доверенным клиентам. Idle-таймаут не ограничивает
  полное время: медленный Content-Length может удерживать слот неограниченно.
  Для недоверенного доступа используйте ingress с абсолютным deadline или
  минимальной скоростью и проверкой допуска до чтения тела.
- По умолчанию gateway доступен только на localhost. Установите в `.env`
  `GATEWAY_BIND=0.0.0.0`, только если удалённым клиентам нужен доступ к API. Защитите внешний доступ с помощью HTTPS и сетевых ограничений.
- Access log содержит фиксированные метки метода/маршрута и числовые
  status/bytes/timing. Ошибки запросов отбрасываются через `/dev/null`;
  подробные ошибки nginx недоступны. Внешнему proxy нужна отдельная политика.

### Журналы gateway

При запуске из репозитория шлюз монтирует `nginx/nginx-main.conf` только для чтения. В автономном YAML встроена та же конфигурация. Access log
содержит только фиксированные метки метода/маршрута, числовые статус/байты и время.
Неизвестный метод получает OTHER, неизвестный путь — other. Ошибки запросов
отбрасываются через `error_log /dev/null`, включая наследуемые контексты.
Для диагностики используйте статусы и время; подробные ошибки nginx недоступны.
Внешнему proxy нужна отдельная политика. Doctor распознаёт только точные maps
с фиксированными метками, другая logging policy остаётся UNKNOWN.

### Диагностика нативного Bot API

Собственная сборка включает policy `issue17-v1`: Query log содержит счётчики,
webhook log исключает private state, а log sink преобразует каждое событие
native/TDLib в фиксированную метку severity до записи в файл и memory log.
Подробные нативные сообщения недоступны. Поддерживаются file/memory verbosity
0..3; большие значения при старте отклоняются, повышение во время работы ограничено.
Crash diagnostics исключает actor tags и debugger locals; entrypoint отключает
core dumps. Гарантия требует проверенного собственного image/digest, а не любого
upstream образа через BOTAPI_IMAGE. Private webhook state и исходящие secret
headers сохраняют исходные байты. Вывод версии остаётся доступен.

## Безопасная статистика

`TELEGRAM_STAT` по умолчанию false. При включении raw stats слушает только
127.0.0.1:8082 внутри namespace Bot API. Публиковать или проксировать этот порт нельзя.
Observer принимает проверенный tab-separated формат manager и выдаёт только
числовые наблюдения. Coverage очереди всегда sampled: пропущенный pending означает
unknown, сумма выборки — нижняя граница, а не глобальный итог.
Неверные, повторные, слишком большие, Closing и несовместимые ответы дают unavailable.

## Схема операционного статуса v1

Observer выдаёт независимые наблюдения `process`, `migration`, `webhook`, `queue`,
`storage` и `image`. У каждого фиксированные source, state, reason,
UTC `observed_at` и возраст в секундах. Неизвестные числа равны null, а не нулю.
Готовность процесса не подтверждает завершение миграции или доставку webhook.
Публичная JSON schema: `tools/observability/status.schema.json`; неизвестные поля,
неверные целые, будущее время и слишком большой документ отклоняются.

## Host producer runtime

Диск и identity образа собирает доверенный host CLI на Python 3 вне HTTP observer.
Используйте те же project name/files, что при deployment:

```sh
python3 tools/observe_runtime.py --project-directory "$PWD" --file docker-compose.yml --file compose/build.yml --watch
```

Подготовьте принадлежащий оператору `.observability/runtime` с правами 0755.
Атомарный status.json 0644 монтируется read-only; в нём нет путей, environment и
raw inspect. Producer выбирает ровно один Bot API, читает flags PID 1 и effective
UID/GID, metadata реальных work/temp, версию бинарника и actual image metadata,
после чего повторно проверяет identity контейнера. Неподдерживаемый custom image
даёт отказ. Одинаковые filesystem IDs work/temp нельзя суммировать.
Available inodes может быть null; capacity не проверяет quota или возможность записи.
У local build может не быть registry digest. Binary version, source revision,
build key, image ID и digest — разные поля. Без успешного producer они unknown,
через 90 секунд snapshot stale. Health от них не зависит.

Для supervision установите operator-owned systemd service с `Type=simple`,
`WorkingDirectory=/opt/tg-selfhost-botapi`, `ExecStart=/usr/bin/python3 /opt/tg-selfhost-botapi/tools/observe_runtime.py --project-directory /opt/tg-selfhost-botapi --file docker-compose.yml --file compose/build.yml --watch`,
`Restart=on-failure`, `RestartSec=5`, `UMask=0077`; запускайте под доверенным
host account с Docker и включите `systemctl enable --now botapi-observation.service`.
Альтернатива — oneshot service с той же командой без --watch и timer с
`OnBootSec=30`, `OnUnitActiveSec=30`. Доступ к Docker даёт права на хост;
socket нельзя монтировать в observer. Ручной oneshot требует регулярного обновления.

## Opt-in диагностика webhook

При пустом OBSERVER_REGISTRY опрос отключён. Для включения запустите host producer
и перенесите текущую `.image.instance` в приватный `registry.json` каталога
`.observability/registry` (0600, owner 101:101):

```json
{"schema_version":1,"enabled":true,"instance":"<64 hex characters from the fresh runtime snapshot>","allow_unobserved_migration":false,"bots":[{"alias":"public_label","credential_file":"bot.json"}]}
```

Сохраните `{"token":"<BOT_TOKEN>"}` в `.observability/credentials/bot.json`, 0600,
owner 101:101, задайте `OBSERVER_REGISTRY=/inputs/registry/registry.json`.
Aliases — публичные метки `[A-Za-z0-9][A-Za-z0-9_-]{0,31}`, без секретов.
Target фиксирован локальными bind/port Bot API. Cloud fallback и autodiscovery нет;
stats не служит источником credentials. При наличии migration producer задайте
`OBSERVER_MIGRATION_DIR=/inputs/migration`: опрос разрешают только свежие confirmed
finished операции. Без producer `allow_unobserved_migration=true` — отдельный явный
ownership opt-in; перед каждым переносом нужна пауза. Отключите `enabled`, подождите
минимум 60 секунд завершения текущих bounded requests и сделайте паузу до миграции.
Это не cross-host lock. Recreate меняет instance и отменяет прежнее подтверждение.
После перезапуска observer worker закрыт до первого более позднего runtime snapshot.
Обновите host metadata, сопоставьте миграцию, затем явно обновите instance и enabled.
Для rotation заменяйте приватные файлы атомарно; directory mounts видят rename.

Worker вызывает только getWebhookInfo каждые 60 секунд, до четырёх параллельно,
с deadline 2 секунды и без немедленного retry, включая 429. Публичны mode,
registered pending count, время/category исторической ошибки и synchronization
error time. URL/IP/headers/raw text не выдаются. Delivery остаётся not_observed.
Перед включением обязателен synthetic logging privacy gate actual image.

## Uptime Kuma

Создайте два HTTP(s) GET monitors на private management ingress:

- `Bot API liveness`: `http://127.0.0.1:18081/health/live`.
- `Bot API infrastructure readiness (HTTP handler / manager if enabled)`:
  `http://127.0.0.1:18081/health/ready`.

Для обоих: accepted status **только 200**, timeout **5 секунд**, heartbeat interval
**60 секунд**, retries **2**, redirects **off**. Без bot token и webhook secret.
Удалённая Kuma использует защищённый HTTPS ingress, VPN или tunnel со своим access
control. В контейнере Kuma 127.0.0.1 означает саму Kuma: укажите и проверьте доступный
ей private management hostname/port. Нельзя использовать raw 8082 и публиковать
8090. HTTP 200 `/status` не означает общий UP. Опциональные JSON checks должны
проверять нужную секцию и freshness схемы schema_version 1.

Интерпретация: process ready + migration unknown допустимы; историческая webhook
ошибка не означает текущий DOWN; рост sampled backlog — тренд нижней границы;
stats disabled означает неизвестную очередь, а не ноль; stale runtime означает
неизвестные диск/image для текущих решений. Polling mode не доказывает живой consumer.
URL, нулевая очередь, отсутствие ошибки и завершение миграции не подтверждают
доставку. Для этого нужны отдельно разрешённый update и evidence получателя.

Приёмка на изолированном deployment: запишите Kuma version, private endpoints и
settings; наблюдайте UP, остановите Bot API и получите DOWN, пересоздайте полную
пару и gateway и получите UP. Отдельно остановите observer, чтобы отличить его
отказ. Ручная приёмка настоящей Kuma в этом проходе NOTRUN.

## Обновление и rollback пары

Задайте в BOTAPI_IMAGE и OBSERVER_IMAGE согласованные digest одного выпуска. Сохраните тот же проект и набор файлов Compose:

```sh
docker compose -f docker-compose.yml -f compose/observability.yml pull botapi observer gateway
docker compose -f docker-compose.yml -f compose/observability.yml up -d --force-recreate botapi observer gateway
```

Для local builds используйте `docker-compose.yml`, `compose/build.yml`, `compose/observability.yml` и `compose/observability.build.yml`
при build/up. Пересоздавайте observer при смене владельца namespace и gateway для
обновления routing. Rollback выбирает прежнюю совместимую пару и ту же процедуру;
при необходимости нужна совместимая backup состояния. Обновление только botapi
с --no-deps неполно. Docker unhealthy — сигнал, а не автоматический restart или
recovery. После замены проверьте health, freshness источников и ownership.

## Проверка конфигурации doctor

Doctor передаёт подстановку переменных и объединение файлов команде
`docker compose config --format json`. Повторяйте `-f`, `--env-file`, `--profile`
в нужном порядке; `-p` и `--project-directory` выбирают проект. Сохраняются
семантика окружения, неявного `.env` и Docker context. Контейнеры выбираются
по меткам Compose. Отсутствующий/остановленный сервис и доказанное расхождение
блокируют готовность; неоднозначные replicas, нестандартный entrypoint и
недоступные доказательства дают UNKNOWN. Проверяются наличие credentials,
конфликт источников и читаемость mounted secret без вывода значений.

Doctor проверяет work/temp внутри namespace сервера под наблюдаемыми UID/GID
и supplementary groups. Work требует persistent mount; temp может находиться
в слое контейнера. В каждом существующем каталоге создаётся и удаляется один
exclusive probe с таймаутом внутри контейнера. `--no-write-probe` исключает
запись doctor и оставляет проверку записи UNKNOWN. Ошибка удаления блокирует
готовность. Резерв по умолчанию — 1 GiB и 1024 inode на filesystem; флаги
`--min-free-bytes` и `--min-free-inodes` меняют пороги. Общая filesystem work/temp
учитывается один раз. Политика не гарантирует место для будущей нагрузки Telegram.
Пороги должны быть положительными целыми числами. Метаданные mounts проверяются
на включённые квоты; без учёта quota headroom для нужной identity проверка остаётся
UNKNOWN. Exclusive write использует открытый дескриптор в проверенном каталоге;
cleanup удаляет только свой probe после сравнения identity.
Пользователь, группа и дополнительные группы probe должны совпадать с наблюдаемым
процессом сервера; успешная запись от root не заменяет эту проверку. Нужны
существующие канонические каталоги: doctor не создаёт корни, не меняет владельца
или права доступа.

Doctor блокирует override с alias на служебный state root и доступ HTTP-компонента
к backing состояния, в том числе через read-only mount. Штатный nginx проксирует
запросы; его logging map для маскирования поддерживается. Doctor не исправляет
nginx или Compose. Проверка разбирает
поддерживаемые блоки/includes nginx и сопоставляет backing mounts. Динамические
handlers, неразрешённые includes и непроверенные symlinks media дают UNKNOWN.
Binlog, реальные каталоги ботов, statistics и state files не запрашиваются.
Read-only mounts, запрет листинга и публикация на loopback не предотвращают
HTTP-чтение известного файла. Для неподдерживаемого remote file workflow используется
граница #5; doctor не сертифицирует и не запускает соседние helpers.

### Справочник оператора doctor

Выбирайте тот же упорядоченный набор Compose inputs, что использован при запуске:

```sh
python3 tools/doctor.py -f docker-compose.yml -f compose/build.yml \
  --env-file /private/installation.env --project-directory /private/stack \
  -p installation --scenario official-to-self \
  --migration-input /private/decisions.json --format json
```

Profiles задаются повторяемым `--profile`. Для self-to-self добавьте отдельный
список `--source-file` и соответствующие `--source-env-file`, `--source-profile`,
`--source-project-directory`, `--source-project-name`. `--source-gateway-url`
относится только к сопоставленному source binding. Основной context — target;
для self-to-official это локальный source.

| Флаг / результат | Значение |
| --- | --- |
| `--gateway-url` | Выбранный published endpoint без credentials, query, fragment и bot path |
| `--timeout`, `--deadline` | Положительные секунды; по умолчанию 5 и 60 |
| `--no-write-probe` | Записи doctor отключены; write evidence UNKNOWN |
| `--min-free-bytes`, `--min-free-inodes` | Положительные пороги резерва; 1073741824 и 1024 |
| `--format text` / `json` | Одинаковое решение и exit; JSON — один документ в stdout |
| 0 / READY | Все обязательные предпосылки подтверждены |
| 1 / BLOCKED | Есть обязательное условие со статусом fail |
| 3 / UNKNOWN | Обязательные доказательства неполны, обязательных fail нет |
| 2 / UNKNOWN | Некорректный вызов или приватный вход |

Схема отчёта: `tools/doctor.schema.json`; входа: `tools/doctor-input.schema.json`.
Реальные входы и отчёты храните приватно вне VCS, docs и webroot. Токены и API hash
нельзя передавать аргументами CLI. Wildcard binding заменяется loopback;
несколько bindings требуют точного явного выбора. Непрозрачный reverse proxy
и deployment prefix пока дают `endpoint_mapping_unverified` и не запрашиваются.
Cloud HTTP, getMe, logOut, close, изменение webhook и миграция не выполняются.
После изменения контейнеров, mounts или config диагностику нужно повторить:
READY не подтверждает будущее состояние, Telegram session или Bash/browser executor.

JSON v1 использует `infrastructure`, `migration.executor_support` и проверки с `check_id` и `PASS|FAIL|UNKNOWN|SKIP`. Внутренние ошибки сохраняют прежние результаты; обязательный FAIL приоритетнее UNKNOWN. Пустые или пропущенные обязательные доказательства не подтверждают готовность.

Exit 2 также означает неверную конфигурацию Compose или отсутствие поддержки
Compose JSON. Недоступные Docker/daemon дают UNKNOWN/3. Exec для версии, процесса,
конфигурации и storage ограничены таймаутом внутри контейнера и общим бюджетом
хоста. Неподдерживаемая утилита timeout оставляет доказательства UNKNOWN.

При пустых registry metadata причина `local_build` используется только для
выбранного Compose build, иначе — `registry_digest_unavailable`. Запросов в registry нет.
`runtime_changed` инвалидирует зависимые доказательства при изменении container
identity, restart count, effective Compose или on-disk snapshot nginx.
При `quota_accounting_unverified` отдельно проверьте фактический quota headroom
для identity сервера. `unsafe_input_permissions` даёт BLOCKED/1; нечитаемый или
неверный private input — exit 2, непроверенная приватность платформы — UNKNOWN/3.

Postflight делает два чтения target через две секунды с общим deadline десять секунд. Сверяются точный URL, множество updates, connections, наличие сертификата и fixed IP. DNS IP — наблюдение. Тренд очереди и исторические/новые delivery/synchronization errors выводятся отдельно, только безопасными счётчиками. Пустая очередь не доказывает доставку. WebhookInfo не проверяет байты секрета и сертификата. Новые ошибки, отсутствующие счётчики или несовпадения останавливают приёмку; мутации не повторяются.

## Доступ к helper

Оператор задаёт allowlist полных API endpoints в startup-файле. Loopback helper
отдаёт фиксированные routes/assets, не принимает Docker command/container.
Одноразовый bootstrap создаёт HttpOnly SameSite=Strict cookie и CSRF token.
Точные Host/Origin проверки отвергают external/null/file origins. Лимиты:
body 256 KiB, HTTP lifetime десять секунд, шестнадцать соединений и одна фоновая
миграция. Access/body logs отключены. Helper не публикуется через nginx.

## Приватное состояние миграции

Используйте один `MIGRATION_STATE_DIR` на оператора/хост в приватной Linux ФС
вне репозитория, mounts Bot API и webroot (каталог 0700, файлы 0600).
Все интерфейсы используют общую блокировку бота и резерв незавершённой операции.
Windows и state на Windows-диске в WSL не поддерживаются. Проверка документации
отвергает вложенные приватные файлы.

Readiness — свежая проверка протокола без токена и приватное свидетельство
deployment с TTL пять минут: image ID, UID/GID, готовность credentials,
persistent work mount и отдельный доступный temp. Для local-build RepoDigest
не обязателен; temp не обязан быть persistent. Credentials через `_FILE`
поддерживаются. Явная Docker-диагностика создаёт маленькие write probes от
runtime user и не является read-only; HTTP-helper не выбирает контейнеры.
Managed readiness наблюдает сервер с PID 1 и сверяет UID, GID и нормализованный
набор дополнительных групп probe до чтения секретов и записи. Несовпадение или
смена процесса блокирует evidence. Внешний формат v1 сохраняет UID/GID и не
удостоверяет набор групп отдельным полем.
Local mode подтверждается deployment: HTTP/private IP/любой порт разрешены
в local; cloud требует HTTPS, допустимый порт и публичный IPv4.
Несовместимый профиль блокируется до мутаций source. Транспорт ограничивает
DNS/connect/read/total time и body, не наследует proxy, не делает redirects/retry.

## Миграция из терминала

[Форма](https://ichinya.github.io/tg-selfhost-botapi/tg_selfhost_botapi_migrator.html) генерирует команду для выбранного направления. Ниже пример для перехода из облака в polling на локальном сервере. Выполняйте команды из папки с пакетом и свежим `deployment.json`. CLI запросит токен со скрытым вводом. Если используете файл, укажите путь в `BOT_TOKEN_FILE`.

```sh
export MIGRATION_STATE_DIR="$PWD/state"
export OLD_BOT_URL=https://api.telegram.org
export SELF_BOT_URL=http://127.0.0.1:18080
export MIGRATION_ACTION=polling
export MIGRATION_EVIDENCE_FILE="$PWD/deployment.json"
python3 botapi-migrator.pyz cli plan --direction cloud_to_local --operation bot-move
python3 botapi-migrator.pyz cli status --operation bot-move
python3 botapi-migrator.pyz cli export --operation bot-move
```

Перед применением задайте `MIGRATION_TRUST_FILE` равным пути к файлу доверия. В `REVIEWED_DIGEST` укажите проверенную контрольную сумму из плана. Используйте подписанное подтверждение для каждого этапа после того, как действие выполнено. При смене адреса приложение ещё должно быть остановлено.

```sh
python3 botapi-migrator.pyz cli apply --operation bot-move --confirm-digest "$REVIEWED_DIGEST" --quiescence-file quiescence.json
```

```sh
python3 botapi-migrator.pyz cli resume --operation bot-move --endpoint-change-file endpoint.json
```

```sh
python3 botapi-migrator.pyz cli resume --operation bot-move --application-start-file start.json
```

В приватном `trust.json` укажите имя поставщика, его независимый ключ и типы подтверждений, которые ему разрешено подписывать. Пример структуры для Compose приведён ниже. Вместо заполнителя впишите приватный ключ поставщика из 64 шестнадцатеричных цифр.

```json
{
  "providers": {
    "compose": {
      "key_hex": "<provider-key>",
      "kinds": ["quiescence", "endpoint_change", "application_start"],
      "fixture": false
    }
  }
}
```

Сборщик `python3 botapi-migrator.pyz provider` проверяет контейнеры, перечисленные в отдельном `provider.json`. Включите все экземпляры приложения, работающие с этим ботом. Для подтверждения прежнего секрета webhook, переноса файлов, доставки или результата потерянного запроса нужен независимый источник соответствующих сведений.

HTTP-клиент Python ждёт 5 секунд на соединение, 10 на чтение и 20 на запрос целиком. Подтверждённый ответ 429 даёт `WAITING` (exit 3). `getWebhookInfo` показывает доступные настройки, включая URL, но Telegram не возвращает `secret_token`. Старые параметры `MIGRATION_CONNECT_TIMEOUT` (1..60) и `MIGRATION_REQUEST_DEADLINE` (1..300) относились к raw-curl.

## Проверка резервной копии

Если вы ведёте манифест резервной копии, проверьте его и архивы командой ниже из корня репозитория. При восстановлении проверьте хеши, владельцев и права в пустых каталогах. На изолированном хосте запустите сохранённые образы и выполните [проверку сервера](getting-started.md#проверка).

```sh
python3 tools/check_issue12_restore.py --manifest /private/backup.json --archive-directory /private/archives
```

## Сборка образа

Build key Bot API включает resolved revisions/digests и file-contract recipe,
tests/configs. У downloads отдельный key с immutable Python base. Даже если Bot API
переиспользуется из registry, текущий file gate проверяет точную пару образов снова.
После проверки обеих архитектур CI публикует отдельный индекс для каждого компонента. Индекс Bot API содержит digest совместимых observer и downloads.

Отдельный `files.yml` выполняет полный unit discovery на чистом checkout, Compose
combinations, state isolation, local/TLS/security integration и docs checks.
Недоступные локальные runtime-проверки — `verification deferred to CI/gates`;
для публикации CI обязан их пройти. Публикация не развёртывает и не проверяет VPS.

Workflow проверяет официальный исходник tdlib и digest Alpine 3.22 каждую ночь
около **04:37 Asia/Yekaterinburg** (23:37 UTC), при изменении основной ветки и
вручную. GitHub может задерживать запуск по расписанию.
Этот workflow также выполняет обязательные проверки безопасности мигратора;
зависимости описаны в [Contributing](../../CONTRIBUTING.md).

Ключ сборки учитывает ревизии/digest, рецепт, entrypoint, патч и проверки образа.
Если соответствующий образ уже опубликован, компиляция пропускается; candidate
скачивается по digest и проходит проверку заново. Acceptance scripts, fixtures,
оба storage override и их тесты включены в ключ сборки.
Если проверка registry не подтвердила наличие образа, выполняется новая сборка.

Для нового образа workflow:

1. Проверяет применимость патча User-Agent к выбранной официальной ревизии.
2. Компилирует весь сервер.
3. Выполняет `--version`, проверяет строку заголовка в бинарнике и синтаксис entrypoint.
4. Проверяет выбранную ревизию исходников и TDLib submodule: download modes
   `0640/0750`, внутренний media temp и rename.
5. Проверяет точный image ID матрицей non-root storage и существующим migration
   volume gate.
6. Собирает downloads, проверяет точную пару через synthetic local/TLS/security
   matrix и actual startup без сети, сохраняет IDs/source hashes и проверяет Pages.
7. Публикует образы прошедшей проверку архитектуры. После двух успешных проверок формирует индексы Bot API, observer и downloads и обновляет теги выпуска.

При ошибке проверки кандидата или анонимной загрузки сохраняется прежний `latest`. Из PR публикации нет.
Наличие строки в бинарнике не заменяет проверку доставки реального webhook.

Для расписания и публикации workflow должен быть в основной ветке. Запись в GHCR
использует `GITHUB_TOKEN` с `packages: write`. Перед переключением тегов основной пакет `tg-selfhost-botapi` должен разрешать анонимную загрузку.

### Candidate native qualification
Production sender harness PR #37 принят. Native jobs amd64 и arm64 собирают одинаковые reviewed source/patches и выполняют существующие exact-image privacy/storage/file/observer gates и настоящий production sender/ACK. Promotion использует только два успешных receipts одного workflow run с одинаковыми source, base и APK window. QEMU runtime acceptance не заявляется. Для [выбранного выпуска](https://github.com/ichinya/tg-selfhost-botapi/blob/main/image-release.lock.json) доступ к файлам проверен на обеих архитектурах. Реальная доставка Telegram update полным image учитывается отдельно от synthetic sender и остаётся NOTRUN.

Для проверки опубликованного выпуска определите digest индекса Bot API, затем прочитайте ссылки на companion-образы из этого же индекса. Перед обновлением тегов `observer-latest`, `downloads-latest` и затем Bot API `latest` CI анонимно скачивает оба варианта каждого из трёх компонентов из публичного пакета `tg-selfhost-botapi`. После выпуска отдельная задача копирует индекс downloads в `tg-selfhost-botapi-downloads:latest` для существующих конфигураций. Доступ к этому пакету регулируют его собственные настройки GHCR. Для развёртывания с observer или downloads используйте закреплённые ссылки ниже.

```sh
repo=ghcr.io/ichinya/tg-selfhost-botapi
digest=$(docker buildx imagetools inspect "$repo:latest" | awk '$1 == "Digest:" {print $2; exit}') &&
  index=$(docker buildx imagetools inspect --raw "$repo@$digest") &&
  observer_ref=$(printf '%s' "$index" | jq -er '.annotations["io.tg-selfhost.release.observer"]') &&
  downloads_ref=$(printf '%s' "$index" | jq -er '.annotations["io.tg-selfhost.release.downloads"]') &&
  export BOTAPI_IMAGE="$repo@$digest" OBSERVER_IMAGE="$observer_ref" DOWNLOADS_IMAGE="$downloads_ref"
```

## Синтетическая приёмка загрузок gateway

Запускайте из корня репозитория с Python 3.11+, Docker Compose, Linux containers,
доступом к registry и writable temp. Credentials Telegram не используются.

```sh
python3 tools/check_gateway_uploads.py --profile quick --revision candidate --report /tmp/issue4-quick.json
python3 tools/check_gateway_uploads.py --profile full --revision candidate --report /tmp/issue4-full.json
python3 tools/check_gateway_uploads.py --profile slow --revision candidate --report /tmp/issue4-slow.json
python3 tools/check_gateway_uploads.py --profile storage --revision candidate --report /tmp/issue4-storage.json
timeout 2700 python3 tools/check_gateway_uploads.py --profile all --revision candidate --report /tmp/issue4-all.json
```

Замените `candidate` на SHA проверяемого коммита. `quick` (alias `fast`) проверяет
файлы 2/4 MiB и малые границы 8 MiB; реальный предел 2048 MiB этим не доказан.
`full` передаёт настоящие тела 2048 MiB ±1 байт обоими способами framing и файл
2000 MiB. Резервируйте минимум 10 GiB на файловых системах входов и Docker;
суммарная запись последовательных сценариев может быть намного больше. Оба
framing в этих transport-профилях используют изолированный доверенный порт 82;
публичный порт 80 отклоняет chunked. WSL gateway unit tests также проверяют
публичный admission на локальном nginx, если он установлен. `slow`
проверяет реальные паузы больше 60 секунд и отдельные controls 2 секунды.
`storage` — права worker, linked/open spool, возврат блоков, disconnect/crash
recovery и ENOSPC на маленькой одноразовой файловой системе. `all` требует все профили.

Для полного POSIX discovery используйте WSL/Linux или CI. Бюджеты unit и integration
45 минут независимы. Синтетические отчёты относятся только к записанным revision,
image IDs/digests и hashes конфигурации; храните их вне webroot. NOTRUN, отказ
сценария или очистки оставляют приёмку открытой. При отсутствии локальных условий
отмечайте `verification deferred to CI/gates`. Mock проверяет transport gateway;
приёмка реальных Bot API, Telegram и VPS остаётся отдельной.
Экспорт чистого candidate, scoped unit tests, image overrides и границы аварийной
очистки описаны в [инструкции участника](../../CONTRIBUTING.md).

## Квалификация non-root candidate

Для локального rootful Linux Docker Engine с POSIX filesystem, Python 3.11+
и актуальным Compose v2 запустите проверки явно собранного candidate:

```sh
python3 tools/check_nonroot_compose.py --deadline 120
python3 tools/check_nonroot.py --image <candidate> --deadline 1200
python3 tools/check_migration_volumes.py --require-docker --image <candidate> --receipt /tmp/migration-volume-gate.json
```

Runner использует случайные ресурсы с labels, изоляцию сети, synthetic credentials,
ограниченные сроки вызовов и проверку владельца перед очисткой. Матрица проверяет
root bootstrap в `101:101`, явные `101:101`, `1000:1000`, `1000:2000` без passwd
entry, дополнительные группы, PID 1 и token-free HTTP, migration evidence, новые
и подготовленные bind/named volumes, restart/recreate, сохранность canary, denied
и read-only state/temp, чужого владельца, групповой доступ и недоступный binlog,
который сервер действительно открывает. Compose проверяется по production files:
отсутствующие inputs, aliases backing и `base+files` без non-root слоя отклоняются.

Media fixture проверяет inode/GID/modes при внутреннем temp-to-final rename,
ограниченный RO-доступ другого UID, запрет POSIX-записи отдельно от RO mount и
отказ чужой группе. Download temp на другом mount отклоняется. Synthetic fixture
подтверждает рецепт прав; source assertions сверяются с выбранной ревизией в CI.
Эти проверки не подтверждают реальную загрузку Telegram. Unit-тесты не запускают
Docker; real-image acceptance, CI и production — отдельные наблюдения. Недоступные
проверки — NOTRUN: verification deferred to CI/gates. Для Docker Desktop,
rootless/user namespaces и сетевых filesystem нужна отдельная квалификация.
Не запускайте harness с production mounts.

## Приёмка пары кандидатов

Build key охватывает все Python modules observer, JSON schema, health helper и
Docker/Compose/nginx recipe. CI разрешает digest-pinned Python base observer,
загружает оба точных кандидата и проверяет общий build-key label. Reuse требует
повторной qualification; отсутствующий образ собирается, затем полная пара
проверяется до публикации. Закрепите digest индекса Bot API и ссылки на сопутствующие образы из его аннотаций. Теги компонентов обновляются по отдельности.

Изолированный gate запускается явно: `python3 tools/check_observability.py
--botapi-image botapi-candidate:check --observer-image observer-candidate:check`.
Он создаёт случайную internal Docker network, использует synthetic inputs,
проверяет mock privacy и реальные root/manager/helper, удаляет свои контейнеры.
`python3 tools/check_stats_source.py <upstream-checkout>` проверяет reviewed
фрагменты source точной revision кандидата; смена формата требует review.
Actual image build/smoke, POSIX producer/file gates, CI/Jekyll/Kuma и production
в этом Windows проходе не выполнялись: verification deferred to CI/gates.
Mock tests не доказывают privacy реального Bot API logging. Оставьте запросы
с токеном отключёнными до synthetic token privacy gate данного deployment
на поддерживаемом verbosity.

### Гейты точного кандидата #17

Запускайте `python3 tools/issue17_security_gate.py --unit` в чистом checkout
закоммиченного кандидата. `--runtime` проверяет disposable Compose/entrypoint/
gateway, а `--image botapi-candidate:check --expected-build-key BUILD_KEY` — точный
native image. Image workflow повторно квалифицирует существующие immutable tags
перед promotion. Отсутствие policy label, driver, положительного HTTP/log control
или обязательного runner блокирует успех. Публикуются только sanitized manifests.
Права Linux, полный discovery чистого кандидата, Docker/native image и Pages —
отдельные проверки. Недоступный локальный запуск: NOTRUN, verification deferred
to CI/gates. Synthetic tests не развёртывают сервис и не используют реального
Telegram-бота. Внешнее развёртывание требует отдельного разрешения.
