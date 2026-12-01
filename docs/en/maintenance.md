---
title: Maintenance
translation: /docs/ru/maintenance.html
---

# Maintenance

[Update a two-file installation](#two-file-installation) or [update a Git checkout](#git-checkout). Run examples that use `tools/` from the repository root.

## Gateway upload storage and changes

The project-scoped `gateway_client_temp` volume stores buffered request bodies;
it is separate from Bot API state and may contain sensitive uploads. Check free
space and inodes on each backing filesystem, including the Docker Desktop disk
image, and verify that the nginx worker can write there. Size for concurrent
requests as described in [configuration](configuration.md); the volume does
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

## Changing the server identity

Stop the writer and its restart automation before changing IDs. Make a consistent
backup that preserves numeric ownership and modes. Verify the dedicated absolute
paths, symlinks and other mounts; prepare an offline copy for the new UID/GID and
inspect nested binlog and session files, not just the root. Run a storage smoke
test, then start one writer. Keep the old copy with its original IDs and a
compatible image for rollback. Do not recursively change permissions on a live or
shared database. Existing cached paths are not migrated automatically.

Prepare both state and HTTP temp for the effective server identity. Bind mounts,
named volumes and tmpfs each have their own ownership and permissions; ownership
inside the image does not fix mounted storage. New files use the effective UID;
without filesystem inheritance their GID is the primary GID, while setgid or ACL
rules can alter inheritance. Umask `0027` limits new modes but does not add group
read permissions or change existing files. Keep migration dossiers owner-only.
Docker supplementary groups are retained in direct non-root launches. A different
UID reading media needs the [scoped read-only file mount](configuration.md#files-in-local-mode).

## Split storage

Before first enabling split storage, create a new empty host directory with
`sudo install -d -m 0770 -o 101 -g 101 ./media`: Compose rejects a missing
root directory. Do not apply this command recursively to an existing cache.

Split storage requires a maintenance window: stop clients and writers, back up
private state and configuration consistently, then enable the files override.
It creates a new media cache; it does not move old downloads or rewrite stored
absolute paths. Keep legacy storage private and re-run getFile for saved file IDs.
Runtime identity and real TDLib file modes require qualification of the exact
image; source/unit checks alone do not establish production permissions.


Doctor checks split media persistence and private backing separation without
downloading real files. Optional handlers and consumer mapping remain UNKNOWN;
use the independent synthetic file gate and inspect the deployed mapping.

## Migration acceptance

Use the required Linux/Node 24 mock gate documented in CONTRIBUTING. It covers
response loss before/after effects, per-bot locking, crashes around intent and
receipt, interface plan parity, helper access and UI response loss. The volume
gate operates only on exact fixture IDs/labels and preserves production data.
CI checks that required files are tracked and that no private artifacts enter
the rendered site. Platform skips are not acceptance. The old curl-specific
request assertions are retained as reference; executable adapter tests now
exercise the same loopback protocol/journal as the canonical CLI. Issue #9's
missing delivery-action fixture is a separate declared workspace baseline.

Restarting the helper requires a new session code and private runtime inputs.
Keep the same journal/key. Browser disconnect does not cancel the background
job. Read status and its job result, then resupply credentials before resume.
An operation locator is not authorization.

## Recovering the migration journal

Back up the whole private authority **together with `binding.key`** while idle.
Restore both with their owner and private modes. Missing keys, token rotation,
corrupt or unsupported state block continuation. Interrupted durable intents
become UNKNOWN. Restore the original authority and reconcile the same operation;
starting an empty state root cannot establish whether a remote effect occurred.

After a UI timeout read the same operation's offline status first. If only the
browser lost the response, durable receipts still apply. If the Bot API response
was lost, reconcile UNKNOWN with a trusted provider receipt bound to the exact
operation/digest/attempt/endpoints/token and observation time. Without evidence,
keep it blocked. A changed token/deployment/profile requires investigation and
review, preserving the original journal; never erase confirmed history.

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

## Update an installation

### Two-file installation

Work in the directory containing the running server's `docker-compose.yml`, `.env` and `data/`. Keep the same Compose project name. Save the current YAML, private settings and running image digests for rollback. If you pinned `BOTAPI_IMAGE` in `.env`, select the intended digest for the update.

Download the new standalone YAML alongside the active one.

```sh
curl -fL -o docker-compose.next.yml https://raw.githubusercontent.com/ichinya/tg-selfhost-botapi/main/install/docker-compose.yml
```

Once the download succeeds, apply any local YAML changes to the new copy. Validate it and fetch the images while the current server is still running.

```sh
docker compose -f docker-compose.next.yml config --quiet &&
  docker compose -f docker-compose.next.yml pull
```

After both commands succeed, pause client traffic and run `docker compose stop`. Take a [cold backup](#cold-backup-update-and-rollback) of `./data/` preserving numeric owners and permissions. Once the backup is verified, activate the new file in the same directory.

```sh
mv docker-compose.next.yml docker-compose.yml &&
  docker compose up -d --wait --wait-timeout 180
docker compose ps
curl -i http://127.0.0.1:18080/
```

Expect a healthy `botapi`, a running `gateway` and HTTP 404 with `"error_code":404`. Keep the existing `.env` and `data/` in place. Recovery uses the saved YAML, images and matching state backup.

### Git checkout

Before updating the checkout, save the current Compose and Nginx files, private settings and running image digests. On an unmodified `main` branch run `git pull --ff-only` from the existing repository directory. In custom commands, replace `docker-compose.<name>.yml` with `compose/<name>.yml`, for example `compose/nonroot.yml`. The three Nginx configs moved to `nginx/` with their original filenames. The root Compose file, `.env` and `./data/` keep their paths.

For an update, use the same project, `.env` and ordered Compose files as the running installation. The example uses the base profile. Include any non-root, files, observability or secrets overlays in `COMPOSE_FILE` in their original order. Check that all target images can be pulled before stopping the stack. Quiesce application writers and complete the cold backup described below.

```sh
export COMPOSE_FILE=docker-compose.yml
# For an existing split-storage installation use this setting instead:
# export COMPOSE_FILE=docker-compose.yml:compose/nonroot.yml:compose/files.yml
docker compose config --quiet && docker compose pull && docker compose stop
```

After validating the backup:

```sh
docker compose up -d --force-recreate --wait --wait-timeout 180 && docker compose ps
```

For a local build, apply the env files and build overlays from [Building from source](#building-from-source) when building and starting the services. Preserve the actual state source (`$BOTAPI_STATE_SOURCE` for nonroot, `./data`
for the base model), ownership for the selected server identity (default `101:101`),
the API endpoint and local-mode settings.
Do not run two Bot API processes against one data directory. Restoring an old
image may also require a compatible state backup; image rollback alone is not
a guarantee.

After an update, check service logs and send a test message to a bot already
assigned to the server. Confirm the actual webhook URL, delivery status and
User-Agent in the receiving service's logs.

### Enable split storage / roll back

1. Stop clients, downloads, Bot API writers and any supervisors that restart them.
   Make a consistent backup of the private state, image identity, Compose/env,
   secret files and, for an existing split installation, media separately.
2. In a maintenance window enable the non-root and `compose/files.yml` overlays, retaining the exact
   qualified image/config. Never copy state/binlogs into media or edit TDLib DB
   paths by hand. The default transition starts a new media cache.
   Prepare the new media source for the configured UID/GID as described in [Split storage](#split-storage);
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

## Diagnostics

```sh
docker compose ps
docker compose logs --tail=100 botapi gateway
docker compose exec botapi telegram-bot-api --version
```

Remove tokens, API hashes, webhook secrets and sensitive URLs before sharing
logs. Separate infrastructure reachability from bot authorization and delivery.

## Documentation and contributions

Documentation lives in `docs/en` and `docs/ru`. Update both languages for
behavioral changes. The short root README links to these guides.

The Pages site uses Jekyll from the existing `main /` publishing source.
`_config.yml` supplies the project base path and navigation; `_layouts/default.html`
is the shared layout. Markdown links are rewritten for Pages by
`jekyll-relative-links`, while remaining usable on GitHub.

The original `tg_selfhost_botapi_migrator.html` URL remains available. Docs changes
are built in PRs without deployment; merging to `main` publishes through the
existing Pages integration.

[Contribution guide](../../CONTRIBUTING.md) ·
[Current work](https://github.com/ichinya/tg-selfhost-botapi/issues/19)

### Doctor preflight

`python3 tools/doctor.py --scenario official-to-self --format json` provides a
versioned diagnostic report. Use Python 3.11 or newer. JSON and text share exit
codes: 0 READY, 1 BLOCKED, 2 invalid invocation/input, 3 UNKNOWN (including internal collection errors). READY covers
migration prerequisites, not authorization or delivery. Missing evidence remains
UNKNOWN. Subprocesses and token-free HTTP share a deadline (60 seconds by default,
5 seconds per operation). HTTP has no proxy, redirects or retries, verifies TLS,
and reads at most 16 KiB. Reports omit raw outputs and redact credential patterns.

Process evidence comes from `/proc` in the selected container, including effective
UID/GID/groups. Root probes require a 404 JSON response with `ok:false` and integer
`error_code:404`; a generic 404 is insufficient. Direct bridge probing is supported
on a local Linux engine. Docker Desktop, remote engines, external proxies and
ambiguous bindings leave the affected checks UNKNOWN. No bot or cloud method is
called. Actual image config IDs, registry digests and binary versions are separate
fields; a local image without registry digests is reported honestly without pull.
Stopped, paused, restarting, dead or unhealthy containers block readiness;
pending health remains UNKNOWN. An unavailable endpoint is BLOCKED at a supported
observation point; an unavailable observation point remains UNKNOWN.
Exposure findings use parsed nginx includes plus independent mount isolation.
A random 404 is not evidence of isolation. A state alias or accessible state mount
blocks readiness; the shipped proxy and logging map are supported. Doctor does not reload nginx.

### Doctor regression checks

Run `python3 -m unittest discover -s tools -p 'test_doctor*.py' -v` and
`python3 -m unittest discover -s tools -p 'test_check_doctor.py' -v` for pure tests.
The explicit `python3 tools/check_doctor.py` command creates and removes only its
random synthetic Compose project. It checks real nginx, volumes, runtime UID,
root-only HTTP requests and probe cleanup. The harness may pull/build its test
images; doctor itself only inspects the selected installation. Base version tags
are resolved to immutable registry digests at harness start and recorded in its
result; approved digests can be supplied via `DOCTOR_PYTHON_IMAGE` and
`DOCTOR_NGINX_IMAGE`. Reports distinguish synthetic integration, real-image smoke,
CI and production. A skipped gate is NOTRUN, never PASS.
Pure regressions also cover self-to-self selected-subtree capacity, shared-state
rejection, compatibility uncertainty and credential sentinels in both renderers.
The doctor workflow runs the repository unit suite and fixture shell syntax check
before the separate synthetic Docker gate.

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

## Independent webhook receipt and sender gate

Use a dedicated test bot/application. With the expected secret in protected environment (or WEBHOOK_SECRET_TOKEN_FILE outside checkout/webroot), run:

~~~sh
python3 tools/webhook_profile_receiver.py --expected-update-id 701 --seconds 60
~~~

This receiver listens on loopback only; publish it through your controlled TLS test reverse proxy for a real test-bot delivery. The receiver's loopback_port is chosen at startup. A manual synthetic POST checks only receiver acceptance: missing/wrong/duplicate secret headers return 403, unrelated update_id returns 409. Receipts contain only update_id, time, secret_matched and count. Keep receipts outside webroot and correlate the expected update_id with a new test-bot event; WebhookInfo and an unrelated receipt never confirm delivery. A public certificate may be uploaded; its test private key stays outside exports/repository.

The explicit source gate checks pinned BOT_API_REVISION and the real WebhookActor conditional header code, after applying tracked patches/webhook-user-agent.patch:

~~~sh
python3 tools/check_issue7_sender.py --source /path/to/pinned/telegram-bot-api
~~~

CI fetches that exact revision, never master. Source assertions are not runtime delivery. An isolated C++ sender harness is NOTRUN unless independently built against the same source; a live test-bot update with a correlated receipt is a third, deployment-specific check. No real Telegram credentials are required for receiver unit tests.

## Profile qualification gates

Use `timeout 420 python3 -m unittest tools.test_webhook_profile_contract tools.test_webhook_profile_ui tools.test_webhook_profile_transport tools.test_webhook_profile_receiver -v` with `PYTHONPATH=.:tools`, Node 24+, Bash 4+, curl, jq and openssl, as a non-root POSIX runner. The 22 shared fixtures execute the shipped inline resolver and Bash jq program; actual HTTP tests parse URL-encoded and multipart bodies, run helper/export, reject mismatched readback and exercise receiver receipts. Privacy canaries cover output, clipboard, public state, reflected API errors and curl argv. The scoped workflow runs the same suite and tracked #10 regressions, with a separate pinned-source sender job. Existing untracked issue7 drafts and Node 20 workflows are not dependencies.

Image/default upstream logger qualification, multipart through shipped nginx, a C++ sender harness, Jekyll rendered checks and real Telegram delivery remain explicit external gates. Unavailable execution is NOTRUN: verification deferred to CI/gates. Own builds use issue17-v1 fixed log projection before file/memory storage; qualify the exact image before deployment.

### Private migration evidence

The root helper keeps schema version 1 intent/receipt/summary evidence under
`logs/migration` beside the script, with directories 0700 and files 0600. Keep
this outside public hosting; the publication checker rejects `logs`. Retention
continues until deliberate manual deletion after reconciliation. Never attach
raw capture or the dossier to public issues. A crash can retain private raw;
normal capture removes it only after successful sanitization. The summary marks
possible retention when finalization fails.

An active/stale lock, unfinished intent, UNKNOWN authenticated attempt or partial
migration blocks the next run before HTTP. Stop and inspect independent evidence;
there is no automatic unlock, retry or resume. Schema v1 is an input contract for
an explicit future #2 adapter, not that issue's final durable journal. See
[failures and bounded transport](migration.md#failures-and-bounded-transport).

For manual recovery, stop every helper, reconcile all attempts with independent
evidence, and decide the safe next procedure. Archive the complete dossier in an
owner-only location outside `logs/migration` before removing reconciled run
directories and a stale lock. Keep the archive until resolution. A lock must
never be removed merely to retry an unknown request. An unfinished token-free
probe without a surviving lock does not block; authenticated unfinished attempts do.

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

## Isolated mock walkthrough

Use Linux/WSL and the following loopback-only fixture. It cannot send requests
to Telegram. Each scenario starts fresh fixture servers and private state; this
is not a recovery recipe for a real bot. Set `MIGRATION_FIXTURE_DIRECTION` to
one of the four direction names before starting. Complete within the evidence
TTL (five minutes), otherwise restart the fixture for a new isolated scenario.

```sh
umask 077
PYTHONPATH=tools python3 - <<'PY'
import json, os, tempfile
from pathlib import Path
from migration_mock import Bot, TOKEN, deployment
from migration_helper import Application, Server, write_bootstrap
root = Path(tempfile.mkdtemp(prefix="botapi-fixture-"))
source, target = Bot("source"), Bot("target")
direction = os.environ.get("MIGRATION_FIXTURE_DIRECTION", "cloud_to_local")
endpoint = source.endpoint if direction == "webhook_only" else target.endpoint
evidence = root / "deployment.json"
record = deployment(endpoint)
record["local_mode"] = direction != "local_to_cloud"
evidence.write_text(json.dumps(record))
evidence.chmod(0o600)
app = Application({"state_dir": str(root / "state"), "allowed_endpoints": [source.endpoint, target.endpoint],
                   "evidence_file": str(evidence), "trust_file": None, "fixture": True})
server = Server(app, 8765)
pairing = root / "pairing-code"
write_bootstrap(pairing, server.bootstrap, [root / "state"])
print("Synthetic fixture only:", server.origin, "private pairing file:", pairing, flush=True)
print("Synthetic source/target ready; private inputs withheld", flush=True)
print("Retained fixture authority:", root, flush=True)
try:
    server.serve_forever()
except KeyboardInterrupt:
    pass
finally:
    server.server_close(); app.close(); target.close(); source.close()
PY
```

1. Read the one-time code privately from the pairing file. Enter the printed fixture endpoints/
   synthetic token, matching direction/mode, explicit polling and quiescence JSON
   `"fixture"`. Local → Cloud also selects queue acknowledgement and cooldown 0.
2. Plan, review the digest, then Apply. Confirm source detach precedes target
   authorization. The migration remains partial until endpoint/start checkpoints.
3. Enter `"fixture"` for endpoint-change and application-start receipts, then
   Resume. Keep delivery as NOTRUN until a separate receiver receipt is imported.
4. For Local → Local, execution first blocks after close. A fixture transfer
   receipt needs exact operation_id/digest/close_attempt/source_fingerprint/
   target_fingerprint, target_deployment equal to the plan deployment fingerprint,
   matching 64-hex source_manifest/target_manifest, a 64-hex source_deployment,
   uid/gid 1000, current observed_at and true source_closed/no_writers/layout_valid.
   This tests the attestation boundary, not a real TDLib directory transfer.
5. Reload the browser and read status. Repeated Resume does not increase confirmed
   mutation counters. Automated fault tests separately inject lost responses.

Provision real providers in a private `MIGRATION_TRUST_FILE` with shape
`{"providers":{"audit":{"key_hex":"<private-64-hex-key>","kinds":["quiescence","effect","endpoint_change","application_start","state_transfer","delivery"],"fixture":false}}}`.
A signed envelope has provider/payload/signature. Signature is HMAC-SHA256 of
canonical sorted compact ASCII JSON payload using that independent key. Common
payload fields: version 1, kind, operation_id, digest, source_fingerprint,
target_fingerprint, token_fingerprint and observed_at. Quiescence additionally
requires no_writers=true; endpoint/start require endpoint_fingerprint. Provider
implementations must verify the external facts before signing. No provider is
trusted by default, and fixture providers cannot attest real operations.
`public-manifest.json` is the only shareable helper diagnostics file. Never archive the private dossier recursively; failed cleanup requires private reconciliation.
Gateway diagnostics use fixed access status/timing records. Request-bearing nginx error logs are discarded; external proxies require separate verification.
Native privacy acceptance requires the exact own build/digest, source-linked driver and actual binary checks. Policy issue17-v1 replaces native log text with fixed severity labels before file/memory storage. The source driver is not end-to-end webhook delivery evidence.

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


## Shell export regression gate

Run the issue #8 matrix on Linux/WSL as a non-root user with Bash 4+, Python
3.11+, Node 24+, jq, curl and openssl:

```sh
PYTHONPATH=.:tools python3 -m unittest discover -s tools -p 'test_issue8_shell_safety.py' -v
python3 tools/check_migration_checkout.py
python3 tools/check_migration_safety.py --require-posix
```

The suite uses synthetic `.invalid` inputs, an offline curl executable and a
separate loopback HTTP peer. Captures remain in private temporary directories.
The required gate fails on skips or missing runtimes. Windows skips and local
NOTRUN results mean verification deferred to CI/gates. After merge, check the
published root migrator URL and its byte equality separately; branch tests do
not establish deployment or real-bot delivery.

### Audit: existing gateway installation
Inspect the effective Compose model, container mounts and published listeners before upgrading. Only configuration and dedicated spool storage belong in the gateway; no state, media, secret or Docker socket mount. Use `python3 tools/check_file_contract.py --state-isolation-only` with synthetic data. Check `/file`, encoded/traversal variants and management paths on the API listener; compare responses with sentinel bodies. Default host bindings stay loopback. External access requires TLS and an instance access policy.
If a probe proves disclosure, restrict access first, revoke affected credentials and retain sanitized evidence privately. A historical unsafe configuration alone does not prove a leak.

### New private surfaces
Provider keys, helper bootstrap codes, journal authority and raw receiver evidence stay outside checkout and web roots in operator-owned private files. Provider reports expose fixed reason codes, IDs/hashes and outcomes only. Existing issue17 exact-image gates remain mandatory for nginx/Bot API logs, image layers and rendered site. Added static-entry and full-profile export canaries do not substitute for runtime privacy acceptance.

### Reviewed inputs and APK refresh
Adoption: PR #38 policy/validator is rebased onto the PR #44 recipe; the reviewed source/base values come from PR #42's public candidate lock. Daily UTC window plus policy generation enters the build identity before registry lookup. Raise generation for an emergency refresh. Every APK stage consumes the same APK_REFRESH_ID and upgrades inherited packages; package inventories remain inside the exact image. Downloads uses a Debian base and has a separate identity without the daily APK window.
The `apk-refresh-qualification` Actions artifact records a signed synthetic APK changing from `1-r0` to `2-r0` with the same source, base digest and BuildKit cache. It checks the production build and runtime APK installation instructions, tests unchanged refresh IDs as controls, and checks the fixture library's dynamic and static consumers. Release promotion requires this result as well as native image qualification.
The native release workflow publishes the qualified indexes. The repository records an accepted deployment in [image-release.lock.json](https://github.com/ichinya/tg-selfhost-botapi/blob/main/image-release.lock.json) after anonymous installation succeeds on both architectures. With that file in your checkout, `jq -er '.selected_release.botapi' image-release.lock.json` returns the immutable Bot API reference. The same record contains `gateway`, `observer`, `downloads` and the qualification run URL. A null record means the checkout has no selected release. Updating this record leaves the installed stack under the operator’s control.

On the Bot API image, `org.opencontainers.image.version` is the server version and `org.opencontainers.image.revision` is the commit from tdlib/telegram-bot-api. `io.tg-selfhost.wrapper-revision` identifies this repository’s commit. On the observer and downloads images, the standard revision identifies their sources in this repository.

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

### Cold backup, update and rollback
PR #42 cold-backup validator and shutdown observation primitives are adopted; no second restore system is introduced. Gateway startup waits for botapi service_healthy. Initial shutdown budget is 120s; measure SIGTERM/flush on representative synthetic state before changing it.
1. Quiesce every application writer. Stop the selected Bot API instance with `docker compose stop -t 120 botapi`; retain private Docker events/inspect evidence of SIGTERM, exit 0 and no SIGKILL/OOM.
2. While stopped, archive each dedicated state/media root and private configuration separately using `tar --numeric-owner -cpf`. Record one snapshot ID, image receipt/config hashes, archive SHA256, mapping and ownership. A live copy is not a consistent backup.
3. From a repository checkout, validate the backup with `python3 tools/check_issue12_restore.py --manifest /private/backup.json --archive-directory /private/archives`. Provision empty dedicated restore roots, validate archive member paths/types, then restore numeric owners and permissions. Never unpack an unvalidated archive into production roots.
4. Start the exact saved image/overrides on the isolated restore instance, check token-free readiness, file hashes/ownership and restart. Record a separate runtime receipt.
5. Update only after the rehearsal. Downgrade compatibility is not guaranteed: rollback uses the matching stopped snapshot and private configuration; do not mix newer database files into old state. Observer stays opt-in.

### Doctor scope after adapter migration
Doctor remains token-free and never checks bot authorization or Telegram delivery. Reports now name the canonical Python Bash adapter and same-origin helper. Mount permissions, image identity and actual runtime evidence retain FAILED/UNKNOWN distinctions; missing Docker/kernel/provider evidence cannot produce readiness PASS. Custom binary port checks remain separate from the fixed 8081 Compose bundle. Use a selected-stack synthetic fixture, never a production bot, for runtime diagnostics.

### Kuma acceptance
Enable the existing observability overlay explicitly. Kuma probes the private token-free /health/live and /health/ready endpoints on the permitted management network; failed or stale upstream/observer inputs must remain not ready. Live does not mean ready or Telegram delivery. The API listener must deny management routes. Raw statistics and bot/user/chat identifiers never become public labels or status fields. Repeat check_observability.py against the exact Bot API/observer pair after updates; disabled statistics is a supported state, not missing authorization.

### Authoritative adapter documentation
The migration guide sections titled Explicit full webhook input, Recovery authority, Bash entry and legacy recovery, Published migrator URL and Bounded Compose checkpoints describe the current Python authority. Earlier raw-curl diagnostics are historical tools and cannot resume an engine operation or certify a migration.

## Building from source

Use the build overlay when you need to compile the server locally. From the Git checkout with your configured `.env`, generate a second file containing the pinned source and base image versions.

```sh
build_env=$(mktemp)
python3 tools/image_inputs.py --build-env "$build_env" >/dev/null &&
  docker compose --env-file .env --env-file "$build_env" \
    -f docker-compose.yml -f compose/build.yml up -d --build
```

The compiler uses one job by default. Keep the generated file for subsequent Compose commands on this build. Place optional storage overlays after the build overlay.

Doctor inspects actual image architecture, wrapper revision and APK-generation labels. Missing metadata remains UNKNOWN; labels do not prove native runtime, confinement or package freshness. These additional metadata checks are advisory for existing installations; unsupported observed platforms are blocking.

## Verify an installation on a VPS

To check an already running installation, use `docker compose ps` and `curl -i http://127.0.0.1:18080/` from the installation directory. The steps below cover starting a new installation with a selected release.

Run these commands on the Docker host. To use the accepted release, set `BOTAPI_IMAGE` in `.env` to the full `selected_release.botapi` reference in [image-release.lock.json](https://github.com/ichinya/tg-selfhost-botapi/blob/main/image-release.lock.json). If you use overlays, pass the same Compose files to each command.

```sh
docker compose config --quiet
```

In a checkout you can also validate the credential settings with `docker compose config --format json | python3 tools/check_compose_models.py --check-credentials`. After the configuration check succeeds, fetch and start the chosen images.

```sh
docker compose pull
docker compose up -d --wait --wait-timeout 180
docker compose ps
curl -i http://127.0.0.1:18080/
```

Expect a healthy Bot API, a running gateway and HTTP 404 with `"error_code":404`. For a source build, use the build procedure above and repeat the same readiness checks.

The Bot API image is public on GHCR. An authorization error warrants checking the image name and package access at the named registry. A Docker Hub rate limit (HTTP 429) can affect the nginx pull. For Docker Hub, sign in with a token from a private file. For DNS, TLS or timeout errors, check registry connectivity from the VPS.

```sh
docker login --username "$DOCKERHUB_USER" --password-stdin < "$DOCKERHUB_TOKEN_FILE"
```
