# Develop and verify Company Agents

The owner starts and resumes with `./companyagents`. The dashboard assets ship in the project. Node and the development environment below are only needed when changing the product.

## Diagnostic commands

`./companyagents` uses the same installation, sample and workspace checks as the test suite. For debugging, `install` checks packaged assets, `try` runs only the disposable example, and `guide --phase N` shows a specific phase. `setup - --preview` is available for tests that must not save a proposal.

All coding agents use `setup -`. Use `./companyagents` in place of `./companyagents start`. Earlier development commands `assist codex`, `assist claude`, `propose` and `proposal-schema` are retired. For clients using setup MCP, `prepare_workspace` accepts the same payload, including `request`, `request_version` and `revision` for an existing request. It replaces `submit_proposal`. Customer protocols are unchanged.

## Run tests

```sh
./companyagents install
./scripts/check
```

The check uses a temporary data directory. It runs the planner and runtime suites, MCP processes, local model and HTTP test doubles, a disposable end-to-end example and the offline Python experiments. It needs permission to open local sockets. No cloud account, credential or hosted inference is required. The planner also runs separately with `python3 -m unittest discover -s tests -v`.

For the other checks use uv, Node.js 22, npm and an installed Chrome or Chromium browser.

```sh
uv --no-config venv --no-project --python .venv/bin/python .dev-tools
uv --no-config pip install --python .dev-tools/bin/python --only-binary=:all: --require-hashes -r requirements-dev.lock
npm --prefix web ci --ignore-scripts --no-audit --no-fund
./scripts/check --full
```

| Option | Extra coverage |
| --- | --- |
| `--clean` | Install in an empty directory, follow the example, import stock, verify a second business and configure an external test adapter with read-only product files. A dependency cache or network access is needed. |
| `--quality` | Ruff, mypy, protocol schemas, TypeScript and a reproducible frontend build. |
| `--browser` | Build and test the dashboard, accessibility, mobile layouts, a virtual passkey, real HTTP requests and a browser adapter for WebMCP. |
| `--full` | Run all the checks above. |

Set `CHROME_PATH` to the browser executable if needed. The browser test tries native WebMCP if available. To require the experimental feature in a temporary browser process, run `REQUIRE_WEBMCP=1 node web/check.mjs --tools-only`. This exercises registration, preview, confirmation and status through Chrome's [WebMCP developer protocol](https://chromedevtools.github.io/devtools-protocol/tot/WebMCP/). It leaves your normal browser profile alone.

After editing `PROMPT.txt`, the shared task catalog or the TypeScript source run `npm --prefix web run build`. Include the updated `company_runtime/static/app.js` and its notice with the source change. A check that finds a stale bundle rebuilds it and fails so you can review it. To format Python use `.dev-tools/bin/ruff format company_runtime runtime_tests scripts/check scripts/clean_install.py examples/staff_queue.py`.

## Project map

| Location | Responsibility |
| --- | --- |
| `companyagents`, `scripts/bootstrap-uv`, `company_agent.py`, `PROMPT.txt` | Launcher and standard-library planner |
| `company_runtime/cli.py`, `onboarding.py`, `preparation.py`, `assistant.py` | Setup, tests, proposals, versioned decisions and optional setup MCP |
| `connectors.py`, `connector_sdk.py`, `actions.py` | Adapter setup, private transport, customer approval and saved outcomes |
| `models.py`, `templates.json`, `prompts.json`, `catalog.py`, `stages.json`, `guidance.py`, `handoff.py` | Shared task and configuration contracts and coding agent guidance |
| `store.py`, `storage.py`, `runtime.py`, `sources.py` | Private workspaces, capabilities, inbox, public list imports |
| `bridge.py`, `gateway.py`, `hosting.py`, `services.py`, `protocols.py`, `exchange.py`, `dialogue.py`, `identity.py` | Customer MCP, website, conversation drafts, A2A and signed Poppy sessions |
| `language.py`, `providers.py`, `model_access.py` | Optional model routing and session budgets |
| `api.py`, `owner.py`, `admin_auth.py`, `web/src`, `company_runtime/static` | Operator dashboard, local enrollment, sign-in and customer guide assets |
| `verification.py`, `website.py`, `runtime_tests`, `tests`, `scripts`, `web/check.mjs` | Local verification, opt-in HTTPS comparisons and regression tests |
| `docs/research`, `checks` | Earlier product studies and independent experiments |

Python module names after the launcher refer to `company_runtime/`. The source tree has no dependency on private test deployments. Keep production exports, secrets and database files out of the checkout or under a private, ignored data directory.

## Storage, updates and removal

Each business uses a SQLite file under `$COMPANY_AGENT_HOME/workspaces/ID/`. The default root is `.company-data`. The server account needs exclusive access. Configuration, saved proposals, admin password hashes, passkey public credentials, customer messages, replies and temporary conversation data can all be present. Database version 6 adds a ledger of confirmed action attempts, terms, private references and outcomes. Resolved receipts expire after seven days from submission and are pruned on later traffic. Pending receipts require reconciliation. Restoring settings cannot undo a business action. Use a service secret manager for model keys. If the owner selects file storage, an unencrypted `deepseek.key` is present in that workspace and can also appear in backups. Keep the host volume and backups protected.

Stop all writers before copying an entire private data directory or restoring a backup. Keep private permissions when moving it. Verify the copy on an isolated host, check the selected business and test sign-in before switching traffic. A configuration export alone cannot recover the inbox, feeds or admin account. Never run two writers against independently restored copies of the same workspace.

Follow the [software update procedure](maintenance.md#update-the-software). Test `./companyagents` and `./companyagents -w ID verify` on a private copy before opening live data. Recheck the hosting plan before restarting services. The launcher checks the pinned lock on startup. A program that reports a newer database format must be upgraded before opening those workspaces.

To uninstall, remove any dedicated site routes, stop the customer and admin processes, stop model sessions and remove the installation's process supervisor entries. Preserve the private data directory before removing the checkout, its virtual environments or optional Node dependencies. Only erase business records and backups under the owner's retention policy.
