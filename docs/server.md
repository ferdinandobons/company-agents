# Run your company agent on a server

> Find where our website and business services run. Recommend a host, explain the costs and prepare a reviewed plan. After approval, connect only the services we selected, preserve the site and verify from outside.

This guide uses one Linux host with local storage, [systemd services](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html) and an existing HTTPS reverse proxy. The business owner authorizes access, costs and publication. The coding agent can do the technical steps. Creating a bundle only writes files for review. It does not rent a server, change DNS or start services.

## What runs where

Use the same commands on an office server and a cloud VM. Your coding agent can work on your computer. Have it use the existing, authorized deployment channel to run `./companyagents` on the intended server. A local checkout alone cannot change a remote host. For routine changes, prefer a restricted deployment job over unrestricted administrator access.

- The server keeps Company Agents and a private data directory. Start with one host. The owner can close their laptop after setup.
- A business that needs live information can run an [adapter](adapter.md) beside the agent. Define the services there once. Register them from the command line.
- The existing business system can stay wherever it runs. The adapter calls a narrow business API. A new endpoint may be necessary if the system has no safe way to perform the requested action.

Keep the application, business data and adapter in separate locations. Use the same `COMPANY_AGENT_HOME` and account on each visit. An update to Company Agents should leave the business files intact. After a launcher change, regenerate supervisor files and MCP client settings and review existing project notes before restarting.

## Choose a host

| Existing environment | Recommendation |
| --- | --- |
| Persistent Linux server with spare capacity | Use a dedicated account and local disk. Reuse its HTTPS proxy if permitted |
| Static website or short-lived serverless functions | Keep the website. Run your company agent on a separate persistent host. Route discovery from the actual website |
| Only a laptop | Verify locally, then choose an always-on server near the business systems. Check storage, operating cost, backup and maintenance responsibility |
| Managed infrastructure with its own supervisor | Use the commands from `hosting` with equivalent isolation, persistent storage, credentials and restart behavior |

Use a single running instance of each service for a workspace. The current storage and local model socket require a persistent host. Avoid ephemeral disks, shared network databases and independent replicas. Check the cost of the host, storage, backup, traffic and any external model separately. Ask before creating paid resources.

## Prepare the host

1. Confirm access to the intended host, website, DNS and HTTPS configuration. Record the current site behavior and rollback steps. Check that the selected ports are free. Agree on a short maintenance window for changes.
2. With permission, use the host's normal tools to provision a dedicated unprivileged account, for example `company-agents`. Give it a new project checkout such as `/srv/company-agents` and an owner-only data directory such as `/var/lib/company-agents`, mode `0700`. Keep both outside the web root. The owner should retain independent administrative access. Avoid building as root. The public download needs no GitHub credentials. Keep them out of the service settings.
3. As that account, use the same environment for installation, setup and maintenance. The paths in this guide are examples. They must match the server.

```sh
cd /srv/company-agents
export COMPANY_AGENT_HOME=/var/lib/company-agents
./companyagents
```

Finish the [business setup](../SETUP.md) on this host. If moving an existing installation, use a protected, tested [backup](development.md#storage-updates-and-removal) with all writers stopped and preserve the original permissions. Never copy a virtual environment from another machine. Verify the selected business and its approved exports. If the owner wants web admin, enroll them privately on the host first. An existing account should stay in place.

## Prepare the services

For the fictional studio, run the plan on the intended server in a fresh directory. Confirm `studio-example` is the actual workspace. Choose the exact approved tools. Omit `--include-admin` for a customer-only service. For a read-only deployment omit `--accept-requests`, `--allow-actions`, intake tools and connected actions. A private [adapter](adapter.md) runs separately. The service bundle never starts its code or stores its credentials. Keep its socket inside the workspace for a supervised deployment.

```sh
./companyagents -w studio-example verify
./companyagents -w studio-example hosting --expose opening_hours --expose leave_message --accept-requests
./companyagents -w studio-example hosting --expose opening_hours --expose leave_message --accept-requests \
  --bundle .company-hosting --service-user company-agents --include-admin
```

Expect `prepared` and `published: false`. Check the workspace, revision, account, installation path, data path, ports, addresses and allowed fields. Keep the output private. A second review needs a new directory. Inspect **every file** before installing it with elevated privileges. Use a short data path so that the local socket fits in the workspace.

| Optional selection | Add to the bundle command | Before starting |
| --- | --- | --- |
| Business action | `--expose ACTION_ID --allow-actions` | Explicitly name every approved tool. Test the [private adapter](adapter.md) and check what happens if the price changes or the reply is lost. |
| Local questions | `--questions local --model NAME --model-port 11434 --limit 1000` | Test the installed loopback model separately. The service runs the adapter, not the inference engine |
| Paid questions | `--questions deepseek --key-source credential --limit 20` | Agree on provider data, public access and spending. Install the encrypted credential below |
| Signed Poppy sessions | `--poppy` and optionally repeated `--poppy-client URL` | Choose the main agent with at least one guest service. Agree on identity lookups and signed clients. |

For [protected A2A tools](adapter.md#customer-access), use one trusted verifier per agent. It can cover multiple operations.

The numbers are examples. Model limits are totals **per workspace and provider across service restarts**. Failed attempts also consume the allowance. These limits count requests, not money. Temporary sessions have their own counters. Check `model-status` and `guide` before changing a limit. A limit of 30 after 20 used allows ten more attempts. Confirm increases with the owner. Public questions can spend the shared allowance. Direct tools remain available while inference is offline. Verify actual model access separately.

When reviewing a plan with `--limit`, check `service_allowance`. If it is exhausted, keep direct tools available. Agree with the owner on a new plan with model questions off or an explicit increase before making any change. Never use a temporary session to extend a managed allowance.

The generated customer service checks the approved provider, model, local inference port and cumulative limit on every model question. A missing or mismatched service leaves structured tools available. **When upgrading an older service**, check that its customer startup command includes `--limit` for model questions and `--model` with `--model-port` for local inference. If these settings are missing, [regenerate and review the service files](#reuse-the-public-settings) before restarting. A supervised customer process without an approved limit starts with model questions off.

## Choose private credential storage

Direct tools and a local model need no model API key. Business systems can still require credentials. Prefer the host's secret manager. For the generated paid service, the bundle reports the path for [an encrypted systemd credential](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#LoadCredentialEncrypted=). Check host support and back up recovery access before relying on host-bound encryption.

**The owner does this privately on the intended server**, outside the coding agent and any session recording. A system administrator can prepare the protected directory and confirm the exact destination is new. This example uses a private interactive Bash session with permission to write there, tracing disabled and the [systemd credential utility](https://www.freedesktop.org/software/systemd/man/latest/systemd-creds.html).

```sh
set +x
set -o pipefail
systemd-ask-password "Dedicated DeepSeek key" |
  systemd-creds encrypt --name=deepseek - /etc/credstore.encrypted/company-studio-example-deepseek
```

Confirm the credential was created without printing or decrypting it in chat. The model service reads `deepseek` from the service credential directory. For rotation, stage a new credential privately, replace the previous one with approval, restart and verify. Revoke the old key with the provider.

If this is unavailable and the owner accepts the risk, use `./companyagents -w studio-example model-key save` privately as the service account. Confirm the warning and enter the key at the hidden prompt. Choose `--key-source saved` in the bundle. This is a usable **unencrypted file** in the private workspace. Anyone with sufficient host, account or backup access can read it. Stop the model service before changing it. `model-key status` reveals only storage status. `model-key remove` removes the local copy. Revoke or rotate at the provider separately.

## Install after approval

1. Review the unit files, working directory, account, dependencies and absolute paths. For multiple agents, give each workspace a distinct service name, port, private bundle and path. Install the same-host proxy snippets under separate filenames. On the target run `systemd-analyze verify .company-hosting/*.service`. Fix missing executables, account or unsupported directives. Have a privileged operator install only the reviewed files as root-owned, non-writable service definitions. Check for name conflicts and back up existing definitions first.
2. The following example assumes the two named services were approved. Include the model file only when selected. The customer service requests its generated model dependency. Reload the supervisor after replacing a definition. Restart existing processes so changed definitions take effect.

```sh
sudo install -o root -g root -m 0644 .company-hosting/company-studio-example-customer.service /etc/systemd/system/
sudo install -o root -g root -m 0644 .company-hosting/company-studio-example-admin.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now company-studio-example-customer.service company-studio-example-admin.service
systemctl is-active company-studio-example-customer.service company-studio-example-admin.service
```

3. Expect `active` for the chosen services. For a selected model verify its process and an authorized synthetic query. Treat a missing credential or failed model startup as a separate issue even if direct reads work.
4. Configure the [website routes](hosting.md#prepare-a-website-change) in the correct HTTPS server blocks. Merge only the reviewed Nginx locations. For a static main site, separately review the four public files under `website/.well-known/`. Never upload the whole bundle. Preserve existing DNS records, unrelated routes and renewal settings. Issue a valid certificate for each new hostname using the owner's preferred method. Protect requests with rate limits, body limits and appropriate log settings. Keep the upstream ports private. Run `nginx -t` and only reload after a successful check and approval.
5. Verify the existing homepage, `readiness --check-site .company-hosting`, `admin check` if included and an external read. Check the [four public discovery files and site links](hosting.md#publish-the-public-documents). If a static site serves copies, refresh those files after every approved change. Check after a controlled restart. Keep settings, allowlists, service definitions, backup procedures and recovery instructions in the owner's private operations records.

## Reuse the public settings

Keep the private directory that matches the installed services. Its `selection.json` records the exact business, ports, public tools, request permissions, model choices, allowance and admin selection. It contains no credentials or customer records. A check against the customer service file detects accidental edits. Verify the source and compare it with the installed services before trusting it. A saved plan alone cannot tell you what is running.

Read [the effect of the change](maintenance.md#everyday-requests) before activation. A private draft or an approved change to an existing answer value, such as new opening hours, keeps the same `service_revision`. The running process and its launch command stay valid. Verify the published answer with a fresh request. Do not restart just because the settings counter advanced.

For a change marked `restart`, confirm the current selection and [check pending actions](maintenance.md#check-an-uncertain-action). Check access, service limits, available storage and rollback before approval. After approval, generate a fresh directory for the new revision.

```sh
./companyagents -w studio-example hosting --reuse .company-hosting --bundle .company-hosting-next
```

Check `reused_revision`, `revision`, `service_revision` and `changed_service_files`. These differences are relative to the previous bundle. New launch commands pin `--revision` to the last change that required a restart. Moving to a different code directory can also change the service paths. Check the actual installed files as well. After approval install only the changed definitions, reload systemd and restart the affected services. Run `hosting --reuse .company-hosting-next --check` and try the updated answer. Keep the new directory as the reference for the next update.

Reuse never adds a new service to the public list. If the owner wants a different selection, an old bundle lacks a selection record or a selected tool is disabled, review the installed services and give `hosting` the complete approved choices again. Never mix new settings with `--reuse`.

## If something fails

An unexpected domain, occupied port, stale revision, wrong service account or missing data directory must be resolved on the host. Never switch to a new empty workspace to make the check pass. If a changed setting invalidates the pinned revision, follow [the update procedure](maintenance.md#example-change). To withdraw access, restore the previous routes and stop only the affected services, including a dedicated model if enabled. Keep the private data intact. Check the original website and confirm what is still reachable.
