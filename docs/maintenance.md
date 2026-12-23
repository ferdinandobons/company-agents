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
| “Stop accepting messages” | Check pending count in `status` and agree on receipt access | `pause leave_message` stops new requests and keeps existing receipts readable. `resume leave_message` reopens intake |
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
3. For an online business, agree on the new revision, unchanged or revised public selection, restart and rollback **before** approval. The previous gateway stops serving when settings advance. Compare `hosting --reuse DIR` with the installed services. Keep the approved public tools, model choice, attempt allowance, ports and hostnames. A local change can affect a live server using the same data.
4. After the owner approves the exact version, run `decide REQUEST approve --version N`, `test opening_hours`, `verify` and `status`. If the review is outdated use `retest REQUEST --version N`, review again and ask about the new version. To request a revision pipe a JSON object with `text` to `decide REQUEST revise --version N`. To reject it use `decide REQUEST dismiss --version N`.
5. For the agreed live change, [reuse the approved settings](server.md#reuse-the-public-settings) with `hosting --reuse DIR --bundle NEW_DIR`. Review the differences, install the new revision, reload the supervisor and restart just the affected services. Run `hosting --reuse NEW_DIR --check` and try a real read from outside. Verify the changed answer. Only report an online update after that check. If blocked, give the local and public states separately.

To undo a settings change, inspect `history`. After approval, `restore TARGET --revision CURRENT` creates a new revision. Repeat verification and rollout. This leaves requests, credentials and current exports in place. Restore a previous export through a separate reviewed sync.

## Update the software

> Check for Company Agents updates. Explain what changes for us. Test a private copy and show me the restart and recovery plan before applying anything.

Your coding agent can do this on the existing server, in the cloud or on site. For a change to hours or services, use [everyday requests](#everyday-requests).

### 1. Prepare a separate installation

Record the current software and settings revisions, service account, data location, active services and remaining model allowance. Keep the current checkout and business adapters intact. Review the [repository](https://github.com/ferdinandobons/company-agents) changes, especially database migrations. Get the chosen revision in a new directory. Use a separate, empty, private `COMPANY_AGENT_HOME` to run `./companyagents` there. Expect `first_setup` and a passing example. Keep the new installation offline from customers.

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

Confirm the final backup and the recovery plan with the owner. Point the reviewed services at the new code and the **original** data location. Start just one installation. Follow the [server guide](server.md#reuse-the-public-settings), test sign-in and verify discovery and a customer read from outside. Recheck approved adapter and model behavior. Review pending proposals. If `review REQUEST` reports `outdated`, run `retest REQUEST --version N` and ask the owner to approve the new review. Keep the backup under the owner's retention policy.

When upgrading from an earlier launcher, regenerate services, client commands and scripts to use `./companyagents`. Rerun `handoff` with the original project and location to review a `refresh_launcher` change. If someone edited the project note, review it with them.

### Recover if needed

Stop all writers again. Preserve any data recorded after the backup. With approval, recover into a **new** private location using the same backup path and a fresh destination.

```sh
./companyagents maintenance recover "$copy" /srv/private-backups/recovered --stopped
```

`recovered` means a separate copy passed checksum and database integrity checks. This command leaves the live installation untouched and keeps the original database version. Use matching code and set `COMPANY_AGENT_HOME` to the recovered location for isolated tests. Review any later orders, unresolved actions, messages, customer deletions, credentials and model usage before reopening. Ask the business system for the outcome of an uncertain order instead of submitting it again. Rebuild service and adapter paths as needed. Never run two live copies.

See [development and removal](development.md) for additional tests and files.
