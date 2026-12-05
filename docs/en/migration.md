---
title: Migration
translation: /docs/ru/migration.html
---

# Move a bot

You need Python 3.11+ on Linux or WSL, the migrator and a `helper.json` file. Choose a machine that can reach both Bot API servers. For the default installation, use the Docker host.

<a id="helper"></a>
<a id="published-migrator-url"></a>

## Start with the form

1. Open the [migration form](https://ichinya.github.io/tg-selfhost-botapi/tg_selfhost_botapi_migrator.html). Choose the direction, the two API addresses and the update method. The defaults move a bot from `https://api.telegram.org` to `http://127.0.0.1:18080`.
2. Click **Скопировать команды** (copy commands) and run them on the chosen machine. They download the migrator, create a private config in `~/botapi-migration/` and start the interface.
3. Leave the migrator running. In a second terminal on the same machine, run the printed `cat` command. Open `http://127.0.0.1:8765`, enter the one-time code within five minutes and click **Sign in**. Enter the bot token in this local interface.

**If the migrator runs on a VPS**, run the command below on your computer before opening the page. Substitute your SSH username and server address. Keep the connection open while you use the browser.

```sh
ssh -N -L 8765:127.0.0.1:8765 user@your-server
```

**Manual start.** Save the [migrator](https://ichinya.github.io/tg-selfhost-botapi/assets/downloads/botapi-migrator.pyz) and the form's `helper.json` in a private directory. For the default endpoint you can also use the [example config](https://ichinya.github.io/tg-selfhost-botapi/assets/downloads/helper.example.json), saved as `helper.json`. From that directory run

```sh
chmod 600 helper.json
python3 botapi-migrator.pyz --config helper.json
```

Reuse the same config and `state/` directory on the next start. If the form created a differently named config, the terminal shows its path on the `Config` line.

## Prepare a plan

If you run the target Bot API yourself, open another terminal on the Docker host in the config directory. Run `docker image ls --no-trunc` to list full local image IDs. Replace `sha256:…` below with the ID of the approved Bot API image for your platform. This command checks the running container and writes `deployment.json`. The result is valid for five minutes.

```sh
python3 botapi-migrator.pyz evidence --config helper.json --container tg_botapi --image-id 'sha256:…'
```

Choose the update method in the local interface and click **Plan**. The plan checks the target server’s readiness and shows the proposed settings. Your bot continues using its current endpoint.

| How the application receives updates | Selection |
| --- | --- |
| The application calls `getUpdates` | **Polling** |
| Keep the current delivery method | **Preserve** and the current profile. For a polling bot select **Current delivery is polling** |
| Telegram should send updates to the application | **Set webhook** and a profile with the receiver URL |

For a full webhook profile, supply `mode` (`full`), `url`, `secret_token`, `certificate_pem`, `ip_address`, `allowed_updates` and `max_connections` in JSON. Use `null` for an absent secret, certificate or pinned IP. Preserving the full profile requires independent confirmation of the original settings with `original_config_verified=true` and the plan's `profile_fingerprint`. **URL only** preserves just the address and requires explicit acknowledgement. Detaching the source webhook preserves pending updates by default.

<a id="private-inputs-and-authority"></a>

## Apply the migration

The example `helper.json` sets `trust_file` to `null`, which is sufficient for planning. Before **Apply**, set `trust_file` to the path of a private JSON file defining your trusted receipt providers and restart the migrator. A receipt is a signed record of an observed action. For the Compose collector options run `python3 botapi-migrator.pyz provider --help`.

1. Review the direction, profile and plan digest. Stop all application instances that consume or change updates for this bot and collect a quiescence receipt. Supply the receipt and reviewed digest, then click **Apply**.
2. Follow the operation status. When moving between self-hosted servers, wait for a confirmed `close`, transfer this bot's state while the processes are stopped and supply a state-transfer receipt. When returning to the cloud, acknowledge the queue limitation and wait until sign-in is allowed.
3. When prompted, point the stopped application at the new Bot API. Supply the endpoint-change receipt and click **Resume**. Start the application, collect its start receipt and click **Resume** again. Verify delivery by observing a test update at the application.

For **webhook only**, select the same server at both ends. This operation changes how that server delivers updates.

<a id="failures-and-bounded-transport"></a>

## If the migration stops

Open **Status** for the same operation. For `WAITING`, wait until the indicated time. For `UNKNOWN`, independently verify the last action and submit the receipt for reconciliation. Repeating `logOut`, `close` or a queue drop can change the bot's state. Keep `state/` with its `binding.key` outside the checkout, Bot API storage and webroot. Use mode `0700` for the private directory and `0600` for private files.

For terminal use, expand **Получить команды миграции для терминала** (get terminal commands) in the public form. After planning, **Export** in the local interface gives you `status`, `apply` and `resume` commands for the same operation. Reuse its `MIGRATION_STATE_DIR` and runtime inputs. Run `python3 botapi-migrator.pyz cli --help` for the CLI reference.

[Commands for each checkpoint and the trust file format](reference.md#migration-from-the-terminal).
