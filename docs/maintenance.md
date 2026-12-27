# Change an existing business

Ask your usual coding agent in the business project. You can say “We now close at 7 pm on weekdays. Keep Saturday as it is.” You do not need to paste the original setup prompt again.

For service changes, read the current `conversation_plan` in `context` and follow the [conversation checks](conversations.md). Test tools with similar names or fields separately.

## Keep the instructions with the business

At handover, offer one short note in the file the owner already uses. It identifies the workspace and links here. Put it in the **business project**, outside the Company Agents checkout and data directory. If the software and website live on different machines, the coding agent can generate the note on the server and apply only the approved text in the business project. No server credentials belong in the note.

```sh
./companyagents -w studio-example handoff --client codex --location production --project ../studio
```

Use `--client claude` for `CLAUDE.md`, `--client codex` for `AGENTS.md` or `--client gemini` for `GEMINI.md`. `--location` is an optional non-secret label that the owner recognizes. Leave out `--project` to get just a suggestion, including for other coding agents. If no business project exists, keep the note in a private location the owner chooses or use the instructions in the installed checkout.

Review the selected file, domain, workspace and proposed text. Explain that others may see these details in a shared project. With permission, repeat the same command with `--approve REVIEW_ID`. Check for `saved`. The command creates the file or appends the note, preserves existing text and does not commit anything. A second run returns `already_present`. If the file changed or is linked, review the actual file with the owner. Never replace their rules. Remove only the marked Company Agents section if they no longer want it.

## Everyday requests

| What the owner says | What to check first | Expected result |
| --- | --- | --- |
| “Change our hours” | `inspect opening_hours`. Confirm location, time zone and days | Show the previous and proposed text. Test the approved answer |
| “We moved” | `inspect locations` and `inspect contact_details` if present | Update only affected public facts. Ask about conflicting addresses |
| “Let people rent equipment” | Check `templates` and `briefs` for `request_rental` | Test item, dates and quantity. Staff review requests |
| “Update stock” | Check `context` for the feed, its age and source of truth | Follow [the approved update policy](connections.md). Report whether the public answer changed |
| “Stop accepting messages” | Check pending count in `status` and agree on receipt access | Plan a restart for each change. After restart, `pause leave_message` keeps receipts readable and `resume leave_message` reopens intake |
| “Where can I sign in?” | `admin plan` then `admin check` for hosted access | Give the verified sign-in page or open `admin open` locally. See [recovery](hosting.md#find-the-dashboard) |
| “Why is it offline?” | Check the service account, data location, revision, processes, logs without bodies, DNS and HTTPS | Restore the reviewed services, then check discovery and a read. Never create an empty replacement workspace |

Run workspace commands from the correct checkout with `./companyagents -w ID`. Start with `./companyagents`. Follow its next step and check the matching business. Confirm the exact domain and use the same service account and `COMPANY_AGENT_HOME` as the running installation. If the wrong business appears, stop and locate the correct host. Avoid opening the inbox for setup work.

## Example change

Here the fictional studio has one location and a standard opening hours answer. Read its current details. Use the actual revision instead of `2`.

```sh
./companyagents -w studio-example inspect opening_hours
printf '%s\n' '{"domain":"studio.example","revision":2,"tasks":[{"template":"opening_hours","answer":"Monday to Friday, 9 am to 7 pm London time. Closed on weekends."}]}' |
  ./companyagents -w studio-example setup -
```

1. Show what changes and what stays the same. If an existing tool has custom fields or instructions, preserve them through a [custom task](operations.md). A temporary closure needs explicit dates in the answer and a plan to remove it. The software does not schedule future changes.
2. The result includes a saved, tested proposal. To continue a request from the dashboard, first run `brief REQUEST`. Include that `request` ID, its `request_version` and the current workspace `revision` in the same `setup -` input. For an existing proposal, resume with `review REQUEST`. If a detail is missing, ask the owner in the conversation.
3. Read `service_effect` in `review REQUEST`. Agree on the live effect and recovery plan **before approval**. For a connection change, [check unresolved actions](#check-an-uncertain-action) while the original adapter is available.

4. After the owner approves the exact version, run `decide REQUEST approve --version N`, `test opening_hours`, `verify` and `status`. If the review is outdated use `retest REQUEST --version N`, review again and ask about the new version. To request a revision pipe a JSON object with `text` to `decide REQUEST revise --version N`. To reject it use `decide REQUEST dismiss --version N`.
5. Check what the owner and customers can actually use. For `restart`, [reuse the approved settings](server.md#reuse-the-public-settings) and replace only the affected services. For `live`, test the changed answer on the running service. Check the public result with permission. Report any gaps.

| Effect | What happens when you save |
| --- | --- |
| `private` | A disabled draft or an internal edit leaves the published services and conversations alone. |
| `live` | Only the text of an active answer or values in an existing lookup change. The same keys, fields, access and instructions stay in place. New questions see the change immediately. Existing conversations and permissions continue. Repeated message IDs still return their original replies. |
| `restart` | Business details, enabled tools, their order, keys, fields, permissions or connections changed. The previous customer service stops accepting requests. Start the reviewed replacement. Earlier conversations, saved requests and preferences cannot be reused, even if you restore older settings. |

Every edit has a `revision` to prevent accidental overwrites. `service_revision` changes only when the live contract changes. A compatible edit works with the existing launch command, including after a process restart. A running service can only use the tools it was authorized to expose.

To undo a settings change, inspect `history`. Run `restore TARGET --revision CURRENT --preview` to see the effect without applying it. Check the original connection and unresolved actions first. After approval, repeat without `--preview` to create a new revision. Repeat verification and any required rollout. A restore that would cut off a pending status check stops before saving. Check the original system first. If access must be revoked immediately, disable that service directly and keep its receipt for investigation. Restoring settings leaves requests, credentials and current exports in place. Restore a previous export through a separate reviewed sync.

## Check an uncertain action

A missing reply tells you nothing about what the business system saved. Keep the receipt private. For a connected action, the customer’s AI agent can ask `operation_status` with the same receipt and a fresh message ID. Never submit the action again to find out.

The `readiness` report lists `unresolved_actions` separately from the technical checks. A successful price preview can return `checks_passed` while a previous order still needs attention. When the count is positive, `action_review` includes the age of the oldest open action in seconds, counts by recovery method and the next steps. Reading this summary never retries an action or checks a customer’s receipt with the adapter.

Start with a local report. Replace `studio-example` with the workspace ID. Add `--tool TOOL` to either command to focus on one action.

```sh
./companyagents -w studio-example operations
```

| Report | What to do |
| --- | --- |
| `guest` | With the owner's permission, check the original system through the approved adapter. |
| `customer_required` | The same customer must verify their identity again and use their receipt. Never ask them to share their credentials with staff. |
| `configuration_changed` | The approved action, build or access changed. Have the team check the original system before switching connections. Keep revoked access disabled. |

The report groups counts by service, connector and build. It omits personal details and private references. The dashboard shows the count under **Connections**. If the owner approves, check up to five eligible guest results.

```sh
./companyagents -w studio-example operations --reconcile --limit 5
```

Use a limit from 1 to 25. This checks the adapter build and asks for status only. It never submits the action. Read `batch` and the remaining `unresolved` counts. Only matching confirmed or declined records resolve a receipt. A connection failure, a different build or an unknown outcome needs investigation. If the adapter cannot find the first request, ask the team to check the original system. Do not mark the action as failed or send it again.

Run this check **before** replacing a business connection or changing software. If the pending results on a connection under review change, its replacement proposal can become stale, even if the count stays the same. Retest and review it again. New receipt lookups work for seven days after resolution. See [retention and retries](conversations.md).

## Update the software

> Check for Company Agents updates. Explain what changes for us. Test a private copy and show me the restart and recovery plan before applying anything.

Your coding agent can do this on the existing server, in the cloud or on site. For a change to hours or services, use [everyday requests](#everyday-requests).

**Use the running installation for the initial review.** Opening data with a newer version can upgrade it immediately. Even `list` opens each workspace. Keep new code away from live data until the backup has passed its checks and the owner approves the switch. With an older installation that lacks the commands below, record its Git commit and use its own status reports and the original business system.

### Check for a release

`./companyagents --version` prints the installed version. `./companyagents -w ID updates` reads the last saved check without using the network. Replace `ID` with a workspace from `./companyagents list`. The dashboard offers the same choices under **Settings → Software updates**.

- With approval, add `--check` for one request to the [public GitHub release API](https://docs.github.com/en/rest/releases/releases#get-the-latest-release). A repeat within one minute reuses the result.
- Add `--enable` to check when due, at most once a day while someone opens or uses the dashboard or starts `./companyagents` for that workspace. This is optional and off by default. Customers cannot trigger release checks.
- Add `--disable` to stop daily checks and clear the saved result. To block release checks for a process, set `COMPANY_AGENT_OFFLINE=1` in its environment. Set it in the admin service as well, for example in a systemd drop-in, and restart that service. A shell setting only affects commands launched there. Configure other network services separately.

GitHub sees the server’s network address and a generic client name. No workspace name, installed version, credentials or customer data are sent. A failed check keeps the previous successful result and its date. If a newer stable release is available, review its notes. Checks never download or install application code.

Tell the owner which version is running, what will change, how long the switch may take and how you would recover. Check unresolved actions in **every** workspace. Keep a working business system and its original adapters available for status checks. Software upgrades require a planned service restart.

### 1. Prepare a separate installation

Record the current software and settings revisions, service account, data location, active services and remaining model allowance. Keep the current checkout and business adapters intact. Review the [release notes](https://github.com/ferdinandobons/company-agents/releases) and any database migrations. Check out the exact approved tag in a new directory. Confirm its version with `./companyagents --version`. Use a separate, empty, private `COMPANY_AGENT_HOME` to run `./companyagents` there. Expect `first_setup` and a passing example. Keep the new installation offline from customers.

### 2. Make a backup and test the update

Agree on downtime with the owner. Stop customer and admin services, model and adapter processes, scheduled imports and all other writers. Check the supervisor. The `--stopped` flag confirms you did this. It cannot stop services itself.

If a service uses socket activation, stop its socket unit before the service. A stopped service may leave a Unix socket behind. The backup tool refuses to copy or connect to sockets. Have the host operator confirm the exact socket has no listener and no service can restart. Then have the operator move only that stale socket out of the data directory. Leave an unknown or active socket in place and investigate.

**Protect the backup like live data.** It contains the private databases of **all workspaces**, including requests, admin credentials and any saved customer details. An optional `deepseek.key` is copied in plain text. Use an encrypted volume and a trusted parent directory owned by the service account with mode `0700`, outside Git, the web root and live data. Back up the application code, service configuration, adapters, external credentials and business systems separately.

Run these commands from the reviewed new installation. Replace both example paths. Use the actual live data location for the backup, even if the old launcher did not support maintenance. Use a fresh backup name each time. Omit `-w`.

```sh
export COMPANY_AGENT_HOME=/var/lib/company-agents
copy=/srv/private-backups/before-update
./companyagents maintenance backup "$copy" --stopped
./companyagents maintenance check "$copy"
```

- `backed_up` means the tool copied the workspace databases and optional key files, checked SQLite integrity and saved a checksum manifest. It leaves out the temporary dashboard port. It stops on database locks, unexpected files, journals, links or unsafe permissions. Inspect any failure with the operator. Never discard a journal to make a backup pass.
- `checked` means the reviewed software opened a disposable copy, applied database migrations there, checked the required tables and columns, and ran local `verify` for businesses with enabled tools. The backup and live databases keep their original versions. Compare the workspace IDs and revisions. Check the reported database versions. For a disabled business expect `none_enabled`. Checksums detect changed contents. Only use trusted backups.
- Neither step tests live APIs, model answers, owner sign-in or public access. If either step fails, keep the old installation and investigate. If writers resume, repeat both steps with a fresh backup before switching.

### 3. Switch with approval

Confirm the final backup and the recovery plan with the owner. The first regular command on the original data, including `hosting --reuse`, can migrate it. Plan this step while all writers are stopped. Point the reviewed services at the new code and the **original** data location. Keep an absolute `COMPANY_AGENT_HOME` even if the old data lives inside the previous checkout. Regenerate and compare the service paths for each workspace with `hosting --reuse DIR --bundle NEW_DIR`. Update absolute paths in each configured client, including MCP and setup MCP, and any scheduled imports or scripts. Keep the approved options and data location. Restore the approved adapter listeners, model sessions, services and scheduled jobs. Start only one installation. Follow the [server guide](server.md#reuse-the-public-settings), test sign-in and verify discovery and a customer read from outside. Recheck approved adapter and model behavior. Review pending proposals. If `review REQUEST` reports `outdated`, run `retest REQUEST --version N` and ask the owner to approve the new review. Keep the backup under the owner's retention policy.

When upgrading from an earlier launcher, regenerate services, client commands and scripts to use `./companyagents`. Rerun `handoff` with the original project and location to review a `refresh_launcher` change. If someone edited the project note, review it with them.

### Recover if needed

Stop all writers again. Preserve any data recorded after the backup. With approval, recover into a **new** private location using the same backup path and a fresh destination.

```sh
./companyagents maintenance recover "$copy" /srv/private-backups/recovered --stopped
```

`recovered` means a separate copy passed checksum and database integrity checks. This command leaves the live installation untouched and keeps the original database version. Use matching code and set `COMPANY_AGENT_HOME` to the recovered location for isolated tests. Review any later business records, unresolved actions, messages, customer deletions, credentials and model usage before reopening. Check uncertain outcomes in the original system. Never resubmit them during recovery. Rebuild service and adapter paths as needed. Never run two live copies.

See [development and removal](development.md) for additional tests and files.
