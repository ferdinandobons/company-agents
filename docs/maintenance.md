# Change an existing business

Ask your usual coding agent in the business project. You can say “We now close at 7 pm on weekdays. Keep Saturday as it is.” You do not need to paste the original setup prompt again.

For service changes, read the current `conversation_plan` in `context` and follow the [conversation checks](conversations.md). Test tools with similar names or fields separately.

## Keep the instructions with the business

At handover, offer one short note in the file the owner already uses. It identifies the workspace and links here. Put it in the **business project**, separate from the Company Agents checkout. If the software and website live on different machines, the coding agent can generate the note on the server and apply only the approved text in the business project. No server credentials belong in the note.

```sh
./companyagents -w studio-example handoff --client codex --location production --project ../studio
```

Use `--client claude` for `CLAUDE.md` or `--client codex` for `AGENTS.md`. `--location` is an optional non-secret label that the owner recognizes. Leave out `--project` to get just a suggestion, including for other coding agents. If no business project exists, keep the note in a private location the owner chooses or use the instructions in the installed checkout.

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

The launcher is now `./companyagents`. When upgrading an earlier installation, regenerate service files, client launch commands and any scripts that used the old name. Keep the existing data directory. Rerun `handoff` with the original project and location to review a `refresh_launcher` change. It updates only a matching generated note after approval. If someone edited the note, review it with them.

> Check for Company Agents updates. Explain changes that affect our installation, test on a private copy and show me the restart and recovery plan before applying anything.

1. Record the current code revision, paths, active services and configuration revision. Check the trusted [repository](https://github.com/ferdinandobons/company-agents), installed documentation and any local changes. Preserve local adapters. Get the update from the public repository or a verified source archive. No GitHub login is needed to download it. Do not overwrite a modified checkout.
2. Review the change and any database migration. Prepare the selected revision in a new directory. Run `./companyagents` with a separate empty test data directory. Expect `first_setup` and a passing example before pointing the new code at business data. Keep test secrets and public traffic disconnected.
3. With authorization, stop writers, back up the complete private data directory, record the remaining model allowance and verify a restore on a separate private copy. Allow only the new code to open that copy. Check `status`, `verify`, connection behavior and admin access. A configuration export omits the inbox and admin account.
4. Agree on downtime. Back up the final state before switching. Update the reviewed units and paths, start services, check sign-in and public behavior and confirm no new data is stranded. If migration prevents a downgrade, restore the matching code and database together and reconcile any intervening requests and model usage before reopening. Never run two live copies.

See [development and removal](development.md) for tests and files. Upgrading the software is separate from changing business hours or enabling a service.
