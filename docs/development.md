# Develop and verify Company Agents

The owner starts and resumes with `./companyagents`. The dashboard assets ship in the project. Node and the development environment below are only needed when changing the product.

## Diagnostic commands

`./companyagents` uses the same installation, sample and workspace checks as the test suite. For debugging, `install` checks packaged assets, `try` runs only the disposable example, and `guide --phase N` shows a specific phase. `setup - --preview` is available for tests that must not save a proposal.

All coding agents use `setup -`. Use `./companyagents` in place of `./companyagents start`. Earlier development commands `assist codex`, `assist claude`, `propose` and `proposal-schema` are retired. For clients using setup MCP, `prepare_workspace` accepts the same payload, including `request`, `request_version` and `revision` for an existing request. It replaces `submit_proposal`.

Existing guest operations still work without a customer account. Review each new operation's access and memory settings in the [adapter guide](adapter.md). Check [customer protocols](protocols.md) before advertising a protected operation.

## Run tests

```sh
./companyagents install
./scripts/check
```

The check uses a temporary data directory. It runs the planner and runtime suites, MCP processes, local model and HTTP test doubles, a disposable end-to-end example and the offline Python experiments. It needs permission to open local sockets. No cloud account, credential or hosted inference is required. The planner also runs separately with `python3 -m unittest discover -s tests -v`. If `python3` is missing from your PATH, use `.venv/bin/python -B scripts/check` with the same options after installation.

For the other checks use uv, Node.js 22, npm and an installed Chrome or Chromium browser.

```sh
uv --no-config venv --no-project --python .venv/bin/python .dev-tools
uv --no-config pip install --python .dev-tools/bin/python --only-binary=:all: --require-hashes -r requirements-dev.lock
npm --prefix web ci --ignore-scripts --no-audit --no-fund
./scripts/check --full
```

| Option | Extra coverage |
| --- | --- |
| `--clean` | Install in an empty directory, check local readiness, import stock, verify a second business and configure an external test adapter with read-only product files. A dependency cache or network access is needed. |
| `--quality` | Ruff, mypy, protocol schemas, TypeScript and a reproducible frontend build. |
| `--browser` | Build and test the dashboard, tutorial, accessibility, mobile layouts, a virtual passkey, staff replies, connected field checks, model prompts with a simulated provider and WebMCP over local HTTP. |
| `--full` | Run all the checks above. |

The [Product checks workflow](../.github/workflows/check.yml) runs `./scripts/check --full` on pull requests and pushes to `main`. It uses a fresh Ubuntu 24.04 runner, the project's pinned uv installer, Python 3.13, Node.js 22 and the runner's Chrome. Dependency downloads need internet access. Tests use fictional data and local services. This checks the Linux build and installation. Test live models, real business connections and public HTTPS separately with the owner's approval.

Keep the workflow on `pull_request` with read-only repository access. Do not pass credentials or use a business server as a runner. When updating an action, check the release in its upstream repository and [pin its full commit hash](https://docs.github.com/en/actions/reference/security/secure-use#using-third-party-actions).

Set `CHROME_PATH` to the browser executable if needed. The browser test tries native WebMCP if available. To require the experimental feature in a temporary browser process, run `REQUIRE_WEBMCP=1 node web/check.mjs --tools-only`. This exercises registration, preview, confirmation and status through Chrome's [WebMCP developer protocol](https://chromedevtools.github.io/devtools-protocol/tot/WebMCP/). It leaves your normal browser profile alone.

After editing `PROMPT.txt`, the shared task catalog or the TypeScript source run `npm --prefix web run build`. Include the updated `company_runtime/static/app.js` and its notice with the source change. A check that finds a stale bundle rebuilds it and fails so you can review it. To format Python use `.dev-tools/bin/ruff format company_runtime runtime_tests scripts/check scripts/check_a2a.py scripts/clean_install.py examples/staff_queue.py`.

## Check A2A with the upstream client

The optional [interoperability check](../scripts/check_a2a.py) uses the [A2A Python SDK](https://github.com/a2aproject/a2a-python/releases/tag/v1.4.1) in a separate environment. It starts temporary loopback gateways for the main business and a department. It reads each Agent Card, asks for the approved hours, prepares a fictional message, confirms it and retries on a different transport. It checks that each inbox contains only one request. This is a guest test. The [access tests](../runtime_tests/test_customer_access.py) exercise protected services locally with fictional credentials.

```sh
./companyagents install
uv run --python 3.13 --no-project --with 'a2a-sdk==1.4.1' --with httpx python scripts/check_a2a.py
```

The package download needs network access. The check itself uses local addresses only. The SDK is a development check, independent of the runtime lock file. For catalog discovery, use the [Lighthouse ARD audit](https://github.com/GoogleChrome/lighthouse/blob/main/core/audits/agentic/ard-schema.js) on a test site. Check that the audit actually ran and the expected catalog was returned. A valid document alone cannot tell you if a particular assistant used it.

## Project map

| Location | Responsibility |
| --- | --- |
| `companyagents`, `scripts/bootstrap-uv`, `company_agent.py`, `PROMPT.txt` | Launcher and standard-library planner |
| `company_runtime/cli.py`, `cli_*.py`, `onboarding.py`, `preparation.py`, `assistant.py` | Commands, setup, proposals, versioned decisions and optional setup MCP |
| `connectors.py`, `connector_sdk.py`, `adapter_starter.py` | Adapter setup and private transport |
| `actions.py`, `operations.py` | Confirmation, durable receipts and read-only recovery of uncertain outcomes |
| `models.py`, `templates.json`, `prompts.json`, `catalog.py`, `stages.json`, `guidance.py`, `handoff.py` | Shared task and configuration contracts and coding agent guidance |
| `store.py`, `storage.py`, `migrations.py`, `maintenance.py` | Private workspaces, database upgrades, backups and recovery |
| `company_runtime/version.txt`, `updates.py` | Installed version, workspace preferences and opt-in release checks |
| `runtime.py`, `sources.py` | Tool execution and public list imports |
| `discovery.py`, `public_guide.py`, `hosting.py`, `services.py`, `website.py` | Public paths, catalogs, department cards, hosting plans and external checks |
| `bridge.py`, `gateway.py`, `protocols.py`, `a2a_binding.py`, `identity.py` | Local MCP, customer gateway, both A2A transports and signed Poppy sessions |
| `exchange.py`, `dialogue.py`, `customer_access.py`, `customer_memory.py` | Conversation, access rules, saved requests and preferences |
| `language.py`, `providers.py`, `model_access.py` | Optional model routing and session budgets |
| `api.py`, `owner.py`, `admin_auth.py`, `web/src`, `company_runtime/static` | Operator dashboard, local enrollment, sign-in and customer guide assets |
| `verification.py`, `readiness.py`, `evaluation.py`, `website.py` | Local checks, conversation tests and optional model, adapter and site checks |
| `runtime_tests`, `tests`, `scripts`, `web/check.mjs` | Regression tests, browser checks and clean installation |
| `docs/research`, `checks` | Earlier product studies and independent experiments |

Python module names after the launcher refer to `company_runtime/`. The source tree has no dependency on private test deployments. Keep production exports, secrets and database files out of the checkout or under a private, ignored data directory.

## Storage, updates and removal

Each business uses a SQLite file under `$COMPANY_AGENT_HOME/workspaces/ID/`. The default root is `.company-data`. The server account needs exclusive access. The database can contain configuration, proposals, admin password hashes, passkey public credentials, customer messages, replies and temporary conversation data.

This release uses database version 8. Opening an older workspace with the new code runs its migrations in a transaction. Even `list` opens the databases. Make and test a backup first. The version 7 to 8 migration preserves conversation bindings, adds receipt tracking and starts with release checks off. Older software cannot open version 8. To roll back, restore matching software and data together and reconcile any intervening changes.

Resolved receipts expire seven days after the first definitive outcome and are pruned on later traffic. Pre-upgrade records without a resolution time use the submission time. Checking a receipt still requires access to the original action and adapter build. [Check pending operations](maintenance.md#check-an-uncertain-action) before changing either. Restoring settings cannot undo a business action.

Use a service secret manager for model keys. If the owner selects file storage, an unencrypted `deepseek.key` is present in that workspace and can also appear in backups. Protect the host volume and backups.

Stop all writers before copying an entire private data directory or restoring a backup. Keep private permissions when moving it. Verify the copy on an isolated host, check the selected business and test sign-in before switching traffic. A configuration export alone cannot recover the inbox, feeds or admin account. Never run two writers against independently restored copies of the same workspace.

Follow the [software update procedure](maintenance.md#update-the-software). Test `./companyagents` and `./companyagents -w ID verify` on a private copy before opening live data. Recheck the hosting plan before restarting services. The launcher checks the pinned lock on startup. A program that reports a newer database format must be upgraded before opening those workspaces.

### Uninstall

1. Agree on the shutdown. Check unresolved actions and preserve access to the original business records. Remove only the dedicated public routes, discovery entries, copies on static sites and optional links.
2. Stop scheduled imports, dedicated socket units and other writers. Stop customer, admin, model and adapter processes. Remove their dedicated supervisor entries. Keep unrelated business services running.
3. [Back up the data](maintenance.md#update-the-software) before removing the checkout, virtual environments and optional Node dependencies. Preserve private data outside the checkout, including any previous `.company-data` folder. Keep the business project and its adapters.
4. Remove dedicated client settings and only the marked handoff text with the owner's approval. Retire dedicated credentials at their source. Keep or erase business records and backups according to the owner's retention policy.
