---
title: Technical reference
translation: /docs/ru/reference.html
---

# Technical reference

Use this reference for custom deployments and release verification. For routine updates see [maintenance](maintenance.md). Run commands that use `tools/` from the repository root.

[Container settings](#container-environment) · [Upload limits](#current-limitations) · [Monitoring](#uptime-kuma) · [Diagnostics](#doctor-operator-reference) · [Migration from the terminal](#migration-from-the-terminal) · [Image builds](#image-pipeline)

## Container environment

These variables configure the image's entrypoint. Compose currently maps
`API_ID/API_HASH` into `TELEGRAM_API_ID/TELEGRAM_API_HASH`.

| Variable | Purpose / default |
| --- | --- |
| `TELEGRAM_API_ID`, `TELEGRAM_API_HASH` | Required credentials |
| `TELEGRAM_API_ID_FILE`, `TELEGRAM_API_HASH_FILE` | Read the corresponding credential from a mounted file |
| `TELEGRAM_WORK_DIR` | State directory; set by the image |
| `TELEGRAM_TEMP_DIR` | Temporary directory; set by the image |
| `TELEGRAM_HTTP_PORT` | Bot API port; `8081` |
| `TELEGRAM_LOCAL` | Local mode; Compose sets `true` |
| `TELEGRAM_STAT` | Statistics endpoint on port `8082`; disabled by default |
| `TELEGRAM_LOG_FILE`, `TELEGRAM_VERBOSITY` | Log destination and verbosity |
| `TELEGRAM_FILTER` | Bot user-ID filter |
| `TELEGRAM_MAX_CONNECTIONS`, `TELEGRAM_MAX_WEBHOOK_CONNECTIONS` | Connection limits |
| `TELEGRAM_PROXY` | Outgoing webhook HTTP proxy |
| `TELEGRAM_HTTP_IP_ADDRESS` | Bot API listen address |

Boolean flags accept `true/false` or `1/0`. Do not set both a credential and its
`_FILE` variant. File-based credentials require mounting the files and changing
the service's environment mapping; simply adding `_FILE` to `.env` is insufficient.

Keep the statistics endpoint internal: upstream output may contain bot tokens.
The gateway currently forwards to port `8081`; changing the container's port also
requires updating nginx.

## Webhook User-Agent

The build applies `patches/webhook-user-agent.patch` to the official server.
Outgoing updates include `User-Agent: WebhookDelivery/1.0`. The neutral name avoids
recipient-side crawler filters that reject User-Agents containing `bot`. Incoming nginx
headers or a header on `setWebhook` do not configure this outgoing header.

## Switching to split storage

1. Stop clients, downloads, Bot API writers and any supervisors that restart them.
   Make a consistent backup of the private state, image identity, Compose/env,
   secret files and, for an existing split installation, media separately.
2. In a maintenance window enable the non-root and `compose/files.yml` overlays, retaining the exact
   qualified image/config. Never copy state/binlogs into media or edit TDLib DB
   paths by hand. The default transition starts a new media cache.
   Prepare the new media source for the configured UID/GID as described in [Split storage](maintenance.md#split-storage);
   Compose refuses a missing root.
3. Re-run getFile for saved file IDs. Verify that each returned path lies in the
   new media bot subtree, verify bytes/digest, ownership and mount mapping before
   enabling consumers. If upstream returns an old private path, fail closed and
   investigate; do not grant access to private state. Old cache/path continuity is
   not guaranteed. A cold cache move preserving paths needs separate validation
   for the selected upstream version.
4. Rollback requires stopping new writers and restoring a mutually compatible
   image, configuration, private state and old layout from the consistent backup.
   Restoring an image alone is insufficient. Keep any split media snapshots in
   sync with state when moving between servers.

Do not recursively chmod/chown the cache or grant world access. Check actual
TDLib modes and the configured writer UID/GID; give the reader that identity or a specifically
validated read/traverse ACL. Each handler/reader gets one RO subtree, no parent,
sibling, private temp/log/secret mounts or nested mounts. The local API and writer
are trusted; mutually untrusted operators need separate instances/storage.

Rotation replaces the protected Bearer file and restarts downloads. Confirm the
old credential gets 401 and the new one retrieves synthetic bytes. Cache eviction,
30s I/O timeout and the total deadline can interrupt transfers; no Range/resume
or retention SLA is promised. Never paste token-bearing paths into reports.

## Gateway upload storage and changes

The project-scoped `gateway_client_temp` volume stores buffered request bodies;
it is separate from Bot API state and may contain sensitive uploads. Check free
space and inodes on each backing filesystem, including the Docker Desktop disk
image, and verify that the nginx worker can write there. Size for concurrent
requests as described under [upload limits](#current-limitations); the volume does
not reserve capacity. Back up Bot API state independently of this spool.

Validate both the Compose model and nginx configuration before applying a change.
Adding the mount requires recreating the gateway and interrupts active uploads:

```sh
docker compose config --quiet
docker compose run --rm --no-deps gateway nginx -t
docker compose up -d --no-deps --force-recreate gateway
docker compose exec gateway nginx -T
```

Inspect the loaded settings privately and check health with synthetic requests.
For rollback, restore the matching previous nginx and Compose files, validate
them and recreate the gateway again; preserve Bot API data. Never use `down -v`
on the working stack. Clean only the precisely identified spool volume when no
requests are active; do not delete live body files manually.

HTTP 411 means the public listener rejected transfer encoding; 429 means upload
rate or concurrency admission was exceeded. Verify the actual source addresses
seen by nginx, the dedicated spool budget and ingress deadlines before raising
limits. Slot limits do not guarantee fairness or a total upload deadline.
HTTP 413 can indicate a body or ingress limit; 408 indicates client body timeout;
504 can indicate upstream timeout. Also check client and external proxy limits,
disk space and inodes. The default gateway config sends the Nginx error log to `/dev/null`. Use the HTTP status and the sanitized access log for diagnosis.

## Current limitations

Doctor observes `--files-dir` from the running argv (fallback: work directory),
compares media/private backings and checks scoped read-only consumer mounts.
Shared filesystems contribute capacity once. It does not certify download auth
or application mapping: those remain UNKNOWN until independently checked with
`tools/check_file_contract.py`. A supplied JSON receipt cannot grant READY.

- nginx returns 404 for `/file` and `/file/` requests; it does not serve the state directory.
- File-capable Bot API methods have a `2048m` (2,147,483,648 bytes) body limit, including
  multipart fields and all attachments; larger requests receive HTTP 413. Request
  buffering is on and uses the separate disk-backed spool before forwarding.
  Upload body and upstream send idle timeouts are 300 seconds, upstream read is
  600 seconds, and upstream connect is 5 seconds. These are not total deadlines.
  Upstream describes local-mode uploads up to 2000 MB per file; the gateway limit
  applies to the entire body, so several attachments share it. The 2048 MiB body
  budget leaves 48 MiB beyond 2000 MiB for multipart overhead. Method, image,
  client and external ingress limits still apply; this does not guarantee a
  successful Telegram upload. The pinned upstream has its own approximately
  500-second idle limit; nginx cannot extend it.

  Buffering adds disk I/O and delays forwarding until the body is received. For
  N concurrent uploads budget up to N × 2 GiB plus reserve for nginx alone: N=2
  means approximately 4 GiB plus reserve. Add Bot API temp/work/cache needs on
  the same filesystem. The volume reserves no space or quota, and Doctor's 1 GiB
  default reserve does not qualify a large upload. Check free bytes and inodes,
  including the Docker Desktop disk image. Spool may contain sensitive uploads;
  restrict access. The gateway admits at most two uploads per source address and
  four in total: reserve at least 8 GiB plus operational headroom. Upload starts
  are limited to 2/s per address (burst 4) and 10/s overall (burst 20); excess
  requests receive 429. Source addresses must be preserved by the ingress; nginx
  does not trust forwarded addresses. GET, HEAD and POST are allowed, but GET/HEAD
  bodies are rejected. Other methods receive 403.

  Ordinary RPC bodies are limited to 1 MiB, with 15-second body/send and 30-second
  read idle timeouts. `getUpdates` has a separate 600-second read timeout. Public
  port 80 rejects transfer-encoded requests with 411 before reading the body;
  send uploads with Content-Length. Internal port 82 accepts chunked uploads and
  is not published by Compose: expose it only to trusted clients. These idle
  timeouts are not absolute deadlines: a slow Content-Length upload can still
  hold a slot indefinitely. For untrusted access use an ingress that enforces an
  absolute request deadline or minimum rate, and admission before reading bodies.
- The gateway binds to localhost by default. Set `GATEWAY_BIND=0.0.0.0` in `.env`
  only if remote clients must reach the API; protect external
  access with HTTPS and appropriate network controls.
- Access logs contain fixed method/route labels and numeric status/bytes/timing.
  Request-bearing error logs are discarded through `/dev/null`; detailed nginx
  request errors are unavailable. External proxy logs need a separate policy.

### Gateway logs

In a checkout the gateway mounts `nginx/nginx-main.conf` read-only. The standalone YAML embeds the same configuration. Access logs
contain only fixed method/route labels, numeric status/bytes and timing. Unknown
methods use OTHER and unknown paths use other. Request errors are discarded via
`error_log /dev/null`, including inherited contexts. Diagnose status and timing
counters; detailed nginx request errors are unavailable. External proxy logs need
an independent policy. Doctor accepts only the exact fixed-label maps and treats
custom logging as UNKNOWN.

### Native Bot API diagnostics

Our own build includes privacy policy `issue17-v1`: Query logs use counts, webhook
log messages omit private state, and the log sink projects every native/TDLib event
to a fixed severity label before file and memory storage. Detailed native log
messages are unavailable. Supported file/memory verbosity is 0..3; higher startup
values are rejected and runtime verbosity escalation is clamped. Crash diagnostics
omit actor tags and debugger locals; core dumps are disabled by the entrypoint.
This guarantee requires the qualified own image/digest, not an arbitrary upstream
image selected by BOTAPI_IMAGE. Private webhook persistence and outgoing secret
headers keep their original bytes. Version output remains available.

## Safe statistics

`TELEGRAM_STAT` defaults to false. When enabled, raw statistics bind only to
127.0.0.1:8082 in the Bot API namespace. Never publish or proxy this port.
The observer accepts the reviewed tab-separated manager format and returns only
numeric observations. Queue coverage is always sampled: omitted pending fields
mean unknown, and the observed sum is a lower bound, never a global total.
Malformed, duplicate, oversized, Closing or incompatible responses are unavailable.

## Operational status schema v1

The observer exposes independent `process`, `migration`, `webhook`, `queue`,
`storage` and `image` observations. Each has a fixed source, state, reason,
UTC `observed_at` and age in seconds. Unknown counts are null, never implied zero.
Process readiness does not establish migration completion or webhook delivery.
The public JSON schema is `tools/observability/status.schema.json`; unknown fields,
invalid integers, future timestamps and oversized documents are rejected.

## Host runtime producer

Storage and image identity come from a trusted Python 3 host CLI, not the HTTP
observer. With the same project name/files as deployment, run:

```sh
python3 tools/observe_runtime.py --project-directory "$PWD" --file docker-compose.yml --file compose/build.yml --watch
```

Prepare `.observability/runtime` as an owned 0755 directory. Atomic 0644 status.json
is mounted read-only; output contains no paths, environment or raw inspect fields.
The producer selects exactly one Bot API, reads PID 1 flags and effective UID/GID,
gets filesystem metadata for actual work/temp, binary version and actual image
metadata, then rechecks container identity. Custom unsupported images fail closed.
Filesystem IDs let you recognize work/temp on the same filesystem: do not sum them.
Available inodes can be null; capacity is not a quota or write-readiness check.
Local builds may have no registry digest. Binary version, source revision, build
key, image ID and digest are distinct. Without a successful producer they are
unknown; after 90 seconds the snapshot is stale. Health remains independent.

For supervision, install an operator-owned systemd service with `Type=simple`,
`WorkingDirectory=/opt/tg-selfhost-botapi`, `ExecStart=/usr/bin/python3 /opt/tg-selfhost-botapi/tools/observe_runtime.py --project-directory /opt/tg-selfhost-botapi --file docker-compose.yml --file compose/build.yml --watch`,
`Restart=on-failure`, `RestartSec=5`, `UMask=0077`; run as the trusted Docker-capable
host account and enable with `systemctl enable --now botapi-observation.service`.
Alternatively use a oneshot service with the same command without --watch and a
timer `OnBootSec=30`, `OnUnitActiveSec=30`. Docker access grants host privileges;
never mount its socket in observer. A manual oneshot needs regular renewal.

## Opt-in webhook diagnostics

Polling is disabled with an empty OBSERVER_REGISTRY. To enable it, first run the
host runtime producer and copy its current `.image.instance` into a private
`registry.json` under `.observability/registry` (file mode 0600, owner 101:101):

```json
{"schema_version":1,"enabled":true,"instance":"<64 hex characters from the fresh runtime snapshot>","allow_unobserved_migration":false,"bots":[{"alias":"public_label","credential_file":"bot.json"}]}
```

Store `{"token":"<BOT_TOKEN>"}` in `.observability/credentials/bot.json`, mode 0600,
owner 101:101, then set `OBSERVER_REGISTRY=/inputs/registry/registry.json`.
Aliases are public `[A-Za-z0-9][A-Za-z0-9_-]{0,31}` labels; never use a secret as a
label. The target is fixed to the local Bot API bind/port. No cloud fallback or
autodiscovery exists. Stats never provide credentials. With a migration producer,
set `OBSERVER_MIGRATION_DIR=/inputs/migration`: only fresh, confirmed finished
operations allow polling. Without a producer, `allow_unobserved_migration=true`
is a separate explicit ownership opt-in and requires pausing before every move.
Disable `enabled`, wait at least 60 seconds for in-flight bounded requests to
finish, and pause before migration. It is not a cross-host lock. Recreate changes
the instance; old confirmation stops working. Refresh host metadata, reconcile
migration, then explicitly update instance and enable. Replace private files
atomically for rotation; mount directories so rename is visible.
After observer restart, the worker stays closed until the first later runtime snapshot.

The worker polls only getWebhookInfo, every 60 seconds, at most four concurrently,
with a 2-second request deadline and no immediate retries (including 429). Public
results contain mode, registered pending count, historical error time/category
and synchronization error time; no URL/IP/header/raw error text. Delivery remains
not_observed. Run the synthetic actual-image logging privacy gate before enabling.

## Uptime Kuma

Create two HTTP(s) GET monitors against your private management ingress:

- `Bot API liveness`: `http://127.0.0.1:18081/health/live`.
- `Bot API infrastructure readiness (HTTP handler / manager if enabled)`:
  `http://127.0.0.1:18081/health/ready`.

For both: accepted status **200 only**, timeout **5 seconds**, heartbeat interval
**60 seconds**, retries **2**, redirects **off**. No bot token or webhook secret.
A remote Kuma must use a protected HTTPS ingress, VPN or tunnel with its own access
control. In a Kuma container, 127.0.0.1 means Kuma itself: configure and verify its
reachable private management ingress hostname/port. Never use raw 8082 or publish
8090. HTTP 200 `/status` does not mean every component is UP; optional JSON checks
must inspect the relevant section and freshness under schema_version 1.

Expected interpretations: process ready + migration unknown is valid; historical
webhook error is not current DOWN; growing sampled backlog is a lower-bound trend;
stats disabled yields unknown queue, not zero; stale runtime means disk/image
unknown for current decisions. Polling mode does not establish a live consumer.
No URL, zero pending count, absent error or migration completion confirms delivery.
Only an independently authorized update and recipient evidence can do that.

Acceptance on an isolated deployment: record the Kuma version and configured
private endpoints/settings; observe UP, stop Bot API and observe DOWN, recreate
the complete pair and gateway and observe UP. Separately stop observer to
distinguish its failure. This manual Kuma acceptance is NOTRUN in this pass.

## Updating and rollback of the pair

Set BOTAPI_IMAGE and OBSERVER_IMAGE to the matched index digests from the same release. Keep the same project and Compose overrides throughout:

```sh
docker compose -f docker-compose.yml -f compose/observability.yml pull botapi observer gateway
docker compose -f docker-compose.yml -f compose/observability.yml up -d --force-recreate botapi observer gateway
```

For local builds include `docker-compose.yml`, `compose/build.yml`, `compose/observability.yml` and `compose/observability.build.yml` on
build/up. Recreate observer whenever its namespace owner changes; recreate gateway
to refresh routing. Rollback selects the previous compatible pair and follows the
same procedure, with a compatible state backup when needed. A botapi-only
--no-deps update is incomplete. Docker unhealthy is a signal, not automatic restart
or recovery. Recheck health, source freshness and ownership after every replacement.

## Doctor configuration checks

Doctor delegates interpolation and merging to `docker compose config --format json`.
Repeat `-f`, `--env-file` and `--profile` in the intended order; `-p` and
`--project-directory` select the project. Environment, implicit `.env` and Docker
context retain Docker's semantics. Containers are selected by Compose labels.
Missing/stopped services and proven drift block readiness; ambiguous replicas,
custom entrypoints and unavailable evidence remain UNKNOWN. Credentials are
checked for presence, conflicts and readable mounted files, without printing them.

Doctor checks work/temp filesystems inside the server namespace under its observed
UID/GID and supplementary groups. Work requires persistence; temp may use the
container layer. It creates and removes one exclusive small probe per existing
directory, with a container-side timeout. `--no-write-probe` suppresses all doctor
writes and leaves write readiness UNKNOWN. Cleanup failure blocks readiness.
The default reserve is 1 GiB and 1024 inodes per filesystem, configurable with
`--min-free-bytes` and `--min-free-inodes`. Shared work/temp filesystems are counted
once. This policy does not guarantee capacity for future Telegram traffic.
Thresholds must be positive integers. Mount metadata is checked for enabled
quotas; without per-identity quota accounting that evidence remains UNKNOWN.
The exclusive write uses an open descriptor in the verified directory, and
cleanup removes only that probe after checking its identity.
Probe UID, GID and supplementary groups must match the observed server identity;
a successful root write cannot satisfy this check. Existing canonical directories
are required; doctor does not create roots, change ownership or change modes.

Doctor blocks any override which aliases the private state root or mounts its
backing into an HTTP component, including read-only mounts. The shipped nginx
configuration proxies requests and its fixed logging maps are supported.
Doctor does not repair nginx or Compose.
Isolation checks parse supported nginx blocks/includes and compare mount backings.
Dynamic handlers, unresolved includes and unverified media symlinks remain UNKNOWN.
No binlog, real bot directory, statistics endpoint or state file is fetched.
Read-only mounts, disabled directory listings and loopback publication do not
prevent known-file HTTP reads. Unsupported remote file workflows use the boundary
in issue #5; doctor does not certify or execute neighboring migration helpers.

### Doctor operator reference

Select the same ordered Compose inputs used for deployment:

```sh
python3 tools/doctor.py -f docker-compose.yml -f compose/build.yml \
  --env-file /private/installation.env --project-directory /private/stack \
  -p installation --scenario official-to-self \
  --migration-input /private/decisions.json --format json
```

Profiles use repeatable `--profile`. For self-to-self add a separate ordered
`--source-file` list and the corresponding `--source-env-file`, `--source-profile`,
`--source-project-directory`, `--source-project-name`; use
`--source-gateway-url` only for a mapped source binding. The main context is the
target, except in self-to-official where it is the local source.

| Option / result | Meaning |
| --- | --- |
| `--gateway-url` | Optional selected published endpoint; no credentials, query, fragment or bot path |
| `--timeout`, `--deadline` | Positive seconds; defaults 5 and 60 |
| `--no-write-probe` | No doctor writes; write evidence UNKNOWN |
| `--min-free-bytes`, `--min-free-inodes` | Positive integer reserve thresholds; defaults 1073741824 and 1024 |
| `--format text` / `json` | Same decision and exit; JSON is one stdout document |
| 0 / READY | All required preflight evidence passes |
| 1 / BLOCKED | At least one required condition fails |
| 3 / UNKNOWN | Required evidence is incomplete and no required condition fails |
| 2 / UNKNOWN | Invalid invocation or private input |

Report schema: `tools/doctor.schema.json`. Input schema:
`tools/doctor-input.schema.json`. Keep real inputs and reports private, outside
VCS, docs and the webroot. Do not paste tokens or API hashes into CLI arguments.
Wildcard published addresses become loopback; multiple bindings require an exact
explicit selection. Opaque reverse proxies and deployment prefixes currently
remain `endpoint_mapping_unverified`; they are not probed. No cloud HTTP request,
getMe, logOut, close, webhook change or migration is performed. Re-run diagnosis
when containers, mounts or configuration change; READY does not certify future
state, Telegram sessions or the Bash/browser executor.

JSON v1 uses `infrastructure`, `migration.executor_support`, and checks with `check_id` and `PASS|FAIL|UNKNOWN|SKIP`. Internal errors retain earlier findings; required FAIL takes precedence over UNKNOWN. Empty or skipped required evidence cannot establish readiness.

Exit 2 also covers an invalid Compose configuration or missing Compose JSON
capability. Missing Docker/daemon access yields UNKNOWN/3. Version, process,
configuration and storage execs have a container-side deadline as well as the
shared host budget. Unsupported timeout utilities leave evidence UNKNOWN.

Empty registry metadata uses `local_build` only for a selected Compose build;
otherwise it uses `registry_digest_unavailable`. No registry request is made.
`runtime_changed` invalidates dependent evidence when container identity, restart
count, effective Compose model or the on-disk nginx snapshot changes.
For `quota_accounting_unverified`, verify the service identity's actual quota
headroom separately. `unsafe_input_permissions` is BLOCKED/1; unreadable or
malformed private input is exit 2, and unverified platform privacy is UNKNOWN/3.

Postflight performs two target reads separated by two seconds within a ten-second observation deadline. It compares exact URL, update sets, connections, certificate presence and fixed IP. DNS IP is observational. Pending trend and historical/new delivery/synchronization errors are reported separately using counters only. An empty queue does not prove delivery. Secret and certificate bytes cannot be verified by WebhookInfo. New errors, missing counters or mismatched readable settings stop acceptance; mutations are never retried.

## Helper access

The operator startup file allowlists full API endpoints. The loopback helper
serves fixed routes/assets and accepts no arbitrary Docker command/container.
One-time bootstrap creates an HttpOnly SameSite=Strict cookie and CSRF token.
Exact Host/Origin checks reject external/null/file origins. Limits: 256 KiB body,
ten-second HTTP lifetime, sixteen connections and one background migration.
Access/body logs are disabled. The helper is never exposed through nginx.

## Private migration authority

Use one `MIGRATION_STATE_DIR` per operator/host on a private Linux filesystem
outside the checkout, Bot API mounts and webroots (directory 0700, files 0600).
All interfaces share its per-bot lock and unfinished-operation reservation.
Windows and Windows-mounted WSL state are unsupported. Nested private artifacts
are rejected by the documentation checker.

Readiness is a fresh token-free protocol probe plus private deployment evidence
with a five-minute TTL. Bind the image ID, runtime UID/GID, credentials readiness,
persistent work mount and writable separate temp path. A local-build image need
not have a RepoDigest; temp storage need not be persistent. `_FILE` credentials
are supported. Managed Docker diagnostics perform explicit tiny write probes as
the runtime user; they are not read-only. The HTTP helper cannot select containers.
Managed readiness observes the server at PID 1 and verifies the probe's UID,
GID and normalized supplementary groups before reading secret files or writing.
Identity mismatch or process drift blocks evidence. The external v1 evidence
retains UID/GID and does not separately attest the group set.
Local webhook mode must match deployment evidence: HTTP/private IP/any port is
allowed in local mode; cloud requires HTTPS, a supported port and public IPv4.
Unsupported profiles fail before source mutations. Transport has bounded DNS,
connect/read/total time and body size, no redirects, inherited proxy or retries.

## Migration from the terminal

The [form](https://ichinya.github.io/tg-selfhost-botapi/tg_selfhost_botapi_migrator.html) generates a command for your direction. This example moves a cloud bot to polling on a local server. Run it from the directory with the package and a fresh `deployment.json`. The CLI prompts for the token with echo disabled. To use a private file, set `BOT_TOKEN_FILE` to its path.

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

Before applying the plan, set `MIGRATION_TRUST_FILE` to the path of your trust file and `REVIEWED_DIGEST` to the digest you reviewed. Provide a signed receipt after each checkpoint is reached. The application must still be stopped when you change its endpoint.

```sh
python3 botapi-migrator.pyz cli apply --operation bot-move --confirm-digest "$REVIEWED_DIGEST" --quiescence-file quiescence.json
```

```sh
python3 botapi-migrator.pyz cli resume --operation bot-move --endpoint-change-file endpoint.json
```

```sh
python3 botapi-migrator.pyz cli resume --operation bot-move --application-start-file start.json
```

In your private `trust.json`, specify the provider name, its independent key and the receipt types it may sign. The example below is for a Compose collector. Replace the placeholder with the provider’s private 64-hex-digit key.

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

The `python3 botapi-migrator.pyz provider` collector inspects the containers listed in a separate `provider.json`. Include all application instances that manage this bot. Verifying the original webhook secret, transferred state, delivery or the outcome of a lost request requires an independent source for that observation.

The Python HTTP client allows 5 seconds to connect, 10 to read and 20 for the whole request. A confirmed 429 gives `WAITING` (exit 3). `getWebhookInfo` returns observable settings including the URL. Telegram omits `secret_token`. The legacy settings `MIGRATION_CONNECT_TIMEOUT` (1..60) and `MIGRATION_REQUEST_DEADLINE` (1..300) applied to raw-curl.

## Verify a backup

If you maintain a backup manifest, use the following command from the checkout to check it against the archives. Restore to empty directories and verify hashes, ownership and permissions. Start the saved images on an isolated host and run the [server check](getting-started.md#verify).

```sh
python3 tools/check_issue12_restore.py --manifest /private/backup.json --archive-directory /private/archives
```

## Image pipeline

The image workflow checks official tdlib source and the Alpine 3.22 digest every
night around **04:37 Asia/Yekaterinburg** (23:37 UTC), on default-branch changes,
and on manual runs. GitHub may delay scheduled runs.
The image workflow also runs the required migrator security tests; see
[Contributing](../../CONTRIBUTING.md) for their dependencies.

The build key covers the resolved revisions/digests and the recipe, entrypoint,
patch and image tests. If the corresponding published build exists, compilation
is skipped; the candidate is pulled by digest and qualified again. If registry
inspection cannot confirm it, the pipeline rebuilds. Acceptance scripts, fixtures,
both storage overlays and their tests are part of the build key.
The Bot API build key covers the resolved revisions/digests and file-contract
recipe/tests/configs. Downloads has its own key including the immutable Python
base. If a Bot API build exists, compilation may be skipped, but the exact reused
image and the downloads candidate must pass the current file gate again.
Unconfirmed registry inspection rebuilds; it never establishes a passing gate.

For a new build it:

1. Checks that the User-Agent patch applies to the selected official revision.
2. Compiles the entire server.
3. Runs `--version`, checks the header string in the binary and validates entrypoint syntax.
4. Checks the selected source revision and TDLib submodule for download modes
   `0640/0750`, internal media temp paths and rename semantics.
5. Qualifies the exact image ID with the non-root storage matrix and the existing
   migration volume gate.
6. Builds the downloads image, runs synthetic local/TLS/negative checks and
   network-none actual Bot API startup for the exact image pair, recording IDs and
   source hashes. It also checks rendered Pages/private exclusions.
7. Publishes an architecture-specific image after native qualification. The promotion job combines both architectures into one index per component and records the companion digests on the Bot API index.

The standalone `files.yml` workflow runs full unit discovery on a clean checkout,
Compose combinations, state isolation, exact-pair integration and docs checks.
Unavailable local runtime checks are `verification deferred to CI/gates`; CI must
pass them before image publication. This does not deploy or verify a VPS.

A failed candidate or anonymous pull check leaves the previous `latest` in place. Pull requests do
not publish. A binary string check is not a live webhook-delivery test.

The workflow needs to be on the default branch before the schedule/publication
can work. GHCR writes use `GITHUB_TOKEN` with `packages: write`. The canonical `tg-selfhost-botapi` package must allow anonymous pulls before promotion.

### Native qualification candidate
PR #37 production sender harness is adopted. Both native amd64 and arm64 jobs build the same reviewed source/patches and run existing exact-image privacy/storage/file/observer gates plus actual production sender/ACK. Promotion consumes only the two successful receipts of the same workflow run, source, base and APK window. No QEMU runtime acceptance is claimed. The file access checks ran on both architectures for the [selected release](https://github.com/ichinya/tg-selfhost-botapi/blob/main/image-release.lock.json). Actual full-image Telegram update delivery remains NOTRUN separately from synthetic sender delivery.

To inspect a published release, resolve the Bot API index digest first, then read the companion digests from that exact index. CI anonymously downloads both platforms of all three components from the public `tg-selfhost-botapi` package before updating `observer-latest`, `downloads-latest` and finally Bot API `latest`. After promotion a separate job mirrors the downloads index to `tg-selfhost-botapi-downloads:latest` for existing configurations. That package has its own GHCR access settings. Use the pinned values below for deployments that include either companion.

```sh
repo=ghcr.io/ichinya/tg-selfhost-botapi
digest=$(docker buildx imagetools inspect "$repo:latest" | awk '$1 == "Digest:" {print $2; exit}') &&
  index=$(docker buildx imagetools inspect --raw "$repo@$digest") &&
  observer_ref=$(printf '%s' "$index" | jq -er '.annotations["io.tg-selfhost.release.observer"]') &&
  downloads_ref=$(printf '%s' "$index" | jq -er '.annotations["io.tg-selfhost.release.downloads"]') &&
  export BOTAPI_IMAGE="$repo@$digest" OBSERVER_IMAGE="$observer_ref" DOWNLOADS_IMAGE="$downloads_ref"
```

## Synthetic gateway upload acceptance

Run from the repository root with Python 3.11+, Docker Compose, Linux containers,
registry access and writable temporary storage. No Telegram credentials are used.

```sh
python3 tools/check_gateway_uploads.py --profile quick --revision candidate --report /tmp/issue4-quick.json
python3 tools/check_gateway_uploads.py --profile full --revision candidate --report /tmp/issue4-full.json
python3 tools/check_gateway_uploads.py --profile slow --revision candidate --report /tmp/issue4-slow.json
python3 tools/check_gateway_uploads.py --profile storage --revision candidate --report /tmp/issue4-storage.json
timeout 2700 python3 tools/check_gateway_uploads.py --profile all --revision candidate --report /tmp/issue4-all.json
```

Replace `candidate` with the tested commit SHA. `quick` (`fast` alias) covers
2/4 MiB uploads and scaled 8 MiB boundaries; it does not prove the real 2048 MiB
limit. `full` transfers real 2048 MiB ±1-byte bodies in both framings and a
2000 MiB file. Reserve at least 10 GiB free on input and Docker filesystems;
sequential scenarios may write much more in total. Both framings in these
transport profiles use the isolated trusted port 82;
public port 80 rejects chunked requests. WSL gateway unit tests also exercise
public admission against a local nginx when installed. `slow` tests actual pauses
over 60 seconds and separate 2-second timeout controls. `storage` checks worker
access, linked/open spool files, block reclamation, disconnect/crash recovery
and ENOSPC on a tiny disposable filesystem. `all` requires every profile.

Use WSL/Linux or CI for complete POSIX regression discovery. Keep the unit and
45-minute integration budgets separate. Reports are synthetic and apply to the
recorded revision, image IDs/digests and config hashes; keep them outside webroot.
NOTRUN, failed scenarios and cleanup failure leave acceptance open. For missing
local prerequisites record `verification deferred to CI/gates`. The mock verifies
gateway transport; real Bot API, Telegram and VPS acceptance remain separate.
See [contributor instructions](../../CONTRIBUTING.md) for clean candidate export,
scoped unit tests, image overrides and emergency cleanup ownership.

## Non-root candidate qualification

On a local rootful Linux Docker Engine with a POSIX filesystem, Python 3.11+
and current Compose v2, run against an explicitly built candidate:

```sh
python3 tools/check_nonroot_compose.py --deadline 120
python3 tools/check_nonroot.py --image <candidate> --deadline 1200
python3 tools/check_migration_volumes.py --require-docker --image <candidate> --receipt /tmp/migration-volume-gate.json
```

The explicit runner uses random labelled resources, network isolation, synthetic
credentials, bounded calls and ownership-checked cleanup. It covers root bootstrap
to `101:101`, explicit `101:101`, `1000:1000` and `1000:2000` (without a passwd
entry), supplementary groups, PID 1 and token-free HTTP, migration evidence,
fresh/prepared bind and named volumes, restart/recreate, preserved canaries,
denied/read-only state and temp, foreign ownership, group access and an unreadable
binlog actually opened by the server. Compose checks use production files and
reject missing inputs, backing aliases and `base+files` without the non-root layer.

The media fixture checks inode/GID/modes across an internal temp-to-final rename,
scoped read-only access by another UID, POSIX write denial independently of the
read-only mount, and stranger denial. It rejects a download temp on another mount.
This synthetic fixture demonstrates the permission recipe; source assertions are
checked against the selected revision in CI. Neither proves a Telegram download.
Unit tests run without Docker; real-image acceptance, CI and production are separate
observations. Unavailable checks are NOTRUN: verification deferred to CI/gates.
Docker Desktop, rootless/user namespaces and network filesystems require separate
qualification. Never run this harness against production mounts.

## Candidate-pair acceptance

The build key covers every observer Python module, JSON schema, health helper and
Docker/Compose/nginx recipe. CI resolves a digest-pinned Python observer base,
loads both exact candidates and checks their shared build-key labels. Reuse still
requires a fresh pair qualification; a missing image is built and the complete
pair is tested before publication. Use the qualified Bot API index digest and the companion references from its annotations. Each compatibility alias can move independently.

Run the isolated gate explicitly with `python3 tools/check_observability.py
--botapi-image botapi-candidate:check --observer-image observer-candidate:check`.
It creates a random internal Docker network, uses synthetic inputs, tests mock
privacy and actual root/manager/helper behavior, and removes its own containers.
`python3 tools/check_stats_source.py <upstream-checkout>` checks the reviewed source
fragments of the exact candidate revision. A changed format requires review.
Actual image build/smoke, POSIX producer/file gates, CI/Jekyll/Kuma and production
have not been executed in this Windows implementation pass: verification deferred
to CI/gates. Mock tests do not establish privacy of an actual Bot API logging
configuration. Keep authenticated polling disabled until that deployment's
synthetic token privacy gate has passed at its supported verbosity.

### Issue #17 exact-candidate gates

Run `python3 tools/issue17_security_gate.py --unit` in a clean committed checkout.
Use `--runtime` for disposable Compose/entrypoint/gateway tests and `--image
botapi-candidate:check --expected-build-key BUILD_KEY` for the exact native image.
The image workflow requalifies reused immutable tags before promotion. A missing
policy label, driver, positive HTTP/log control or required runner blocks success.
Only sanitized manifests are uploaded. Linux permissions, full clean discovery,
Docker/native image and Pages builds are separate checks. If unavailable locally,
record NOTRUN: verification deferred to CI/gates; synthetic tests never deploy or
contact a real Telegram bot. An external deployment needs separate authorization.
