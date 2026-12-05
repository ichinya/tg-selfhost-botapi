---
title: Maintenance
translation: /docs/ru/maintenance.html
---

# Maintenance

Run the commands from the existing installation directory with the same Compose project name and the same files in their original order.

## Update an installation

By default, the Bot API uses the image tag `ghcr.io/ichinya/tg-selfhost-botapi:latest`. To apply a newly published image, run

```sh
docker compose pull && docker compose up -d
```

`pull` downloads the images specified in your Compose file. Then `up -d` recreates containers whose image changed. This uses your existing `docker-compose.yml`, `.env` and `./data/` directory.

To update only the Bot API and keep the Nginx gateway running, use

```sh
docker compose pull botapi && docker compose up -d --no-deps botapi
```

If `BOTAPI_IMAGE` in `.env` includes `@sha256:…`, Compose uses that exact image. To switch releases, set the new digest first, then run the update command. [Verified images](https://github.com/ichinya/tg-selfhost-botapi/blob/main/image-release.lock.json)

After updating, run `docker compose ps` and `curl -i http://127.0.0.1:18080/`. An **HTTP 404** response with the JSON field `"error_code":404` confirms the gateway can reach the Bot API.

If you are also updating the Compose configuration, follow the instructions for your installation below.

### Two-file installation

Before replacing the YAML, save the current file, private settings and running image digests for rollback.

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

Save the current Compose and Nginx files, `.env` and running image digests. In an unmodified checkout of `main`, run `git pull --ff-only`. Older checkouts kept overlays and Nginx files at the root. Their current locations are `compose/` and `nginx/`.

Use the same Compose files in their original order for every command. For example, on Linux a split-storage installation can export `COMPOSE_FILE=docker-compose.yml:compose/nonroot.yml:compose/files.yml`. A base-only installation needs no additional options. Validate the configuration and pull the images.

```sh
docker compose config --quiet && docker compose pull
```

Stop the client application and the stack. Take a [cold backup](#cold-backup-update-and-rollback) of the actual data directory (`BOTAPI_STATE_SOURCE` for custom UID/GID) and any extra volumes. After verifying the backup, start the stack.

```sh
docker compose up -d --wait --wait-timeout 180
docker compose ps
```

Check that your application receives a test update. For a locally built image, follow the [build procedure](#building-from-source).

## Cold backup, update and rollback

For the two-file installation, work in the existing installation directory with an account that can read all of `data/`.

1. Stop applications using the Bot API, then run `docker compose stop`. Check that Bot API exited with code 0. Record the deployed image versions and digests for rollback.
2. Create a backup and check that its archive is readable.

   ```sh
   umask 077
   backup=$(mktemp -d "$HOME/botapi-backup.XXXXXXXX") &&
     tar --numeric-owner -cpf "$backup/stack.tar" docker-compose.yml .env data &&
     tar -tf "$backup/stack.tar" >/dev/null
   ```

3. If you use extra storage roots, secrets or Compose and Nginx files, back them up with the same snapshot. Rehearse restoring into empty directories on an isolated host, preserving numeric owners, groups and permissions.
4. To roll back, stop the new version. Restore the matching state and settings, start the saved images and repeat the [server check](getting-started.md#verify).

## Diagnostics

```sh
docker compose ps
docker compose logs --tail=100 botapi gateway
docker compose exec botapi telegram-bot-api --version
```

Remove tokens, API hashes, webhook secrets and sensitive URLs before sharing
logs. Separate infrastructure reachability from bot authorization and delivery.

## Doctor preflight

From the checkout run `python3 tools/doctor.py --scenario official-to-self --format json`. Doctor checks containers, API reachability and storage. Exit code 0 means the checked components are ready, 1 means a blocking condition, 2 means invalid input and 3 means the evidence is incomplete. [Options and results](reference.md#doctor-operator-reference)

## Changing the server identity

Stop the server and its client application. Make a cold backup with the original numeric owners, groups and permissions. Prepare a separate copy of the data and a temp directory for the new user. Check access to nested files before starting one server instance. Keep the old copy and its compatible image for rollback. [UID and GID setup](configuration.md#custom-uid-and-gid)

## Split storage

Prepare an empty media directory accessible to the selected UID/GID and set `BOTAPI_MEDIA_SOURCE`. Take a [cold backup](#cold-backup-update-and-rollback) before changing an existing installation. Enabling this profile creates a new cache. Check previous file IDs with `getFile` and configure the application using the [file access guide](configuration.md#files-in-local-mode).

[Cutover and rollback for existing data](reference.md#switching-to-split-storage).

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

For the old Bash migrator, the files under `logs/migration` (`intent.json`, `receipt.json`, `summary.json`, `transport-error.txt`) record raw-curl results. `NOT_SENT` and `CONFIRMED_REJECTION` belong to this older format. Keep those logs private. If the result of a request is unknown, verify it on the server before resuming.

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

See the [technical reference](reference.md) for monitoring, upload limits, image builds and release checks.
