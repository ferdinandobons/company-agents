# Build a business adapter

A coding agent writes the adapter in the business project. It translates a few public operations into calls to that business's existing software. Keep the adapter, its tests and its credentials outside Company Agents. Leave the core unchanged.

Start with a single read. For a change to an external system, use a test account or a fictional backend until the owner has reviewed the exact operation, permissions, limits, failure cases and recovery. Public actions are for low-risk tasks that the business explicitly allows anonymous visitors to perform. A confirmation code does not authenticate a customer. Keep payments, private account data and actions requiring verified identity off this channel.

## One definition, one review

Your coding agent runs these commands on the host. A business owner can stay in the same conversation. Start in an existing workspace. The example uses an imaginary label printer.

1. Run `./companyagents -w ID connector init press /srv/business/press`. Choose a new directory in a private business project outside the product. The command creates the SDK and this guide. It also returns the private socket path. Use `connector address press` to retrieve it later.
2. Write the adapter in that directory following the contract below. Define each operation once. Review the code, permissions, dependencies and error cases. Use fictional data and a restricted test service. Start it with `python3 adapter.py --socket PATH` under supervision. Keep credentials in the business environment.
3. Run `./companyagents -w ID connector inspect press`. Record the build and workspace revision. Review the full list and choose the operations the owner wants. Changes to the adapter can invalidate existing bindings listed in `needs_review`.
4. Run `./companyagents -w ID connector probe press label_colors` and probe each proposed operation. Supply fictional JSON through `--inputs -` to override the example. This contacts the adapter. A probe asks only for a read or a quote. Check the adapter code and backend permissions before running it.
5. Run `./companyagents -w ID connector propose press label_colors --revision N --build SHA`. Add other approved names after the first. The command imports their definitions and creates the usual versioned proposal. No second list of fields or edits to the product are needed. Add `--preview` for a dry run.
6. Run `./companyagents -w ID review REQUEST`. Explain what can change and whose authority is used. Only with the owner's explicit approval of that version, run `./companyagents -w ID decide REQUEST approve --version N` followed by `./companyagents -w ID verify`. The review version is separate from the workspace revision.

Verification checks the schema in isolation. It lists these services under `connected_schema_only`. Before going live, use a test account to verify an actual action, refusal, lost reply and retry. Check the saved record independently. Public access is a separate choice. Name each service with `--expose` and include `--allow-actions` only for approved business actions. A staff inbox uses `--accept-requests`.

## The adapter project

Use the generated `company_adapter.py` unchanged. The installed Python interpreter and standard library are enough. Put the business code in `adapter.py`. Import `serve` from `company_adapter` and call `serve(operations, handle)` when run as a script. The SDK handles the private socket. For other modules or mapping files, pass a stable `revision` string that changes when those dependencies change. Keep keys out of the revision.

List the operations as Python dictionaries. Only declare operations the owner wants to make available. Each has the following fields.

| Field | What to provide |
|---|---|
| `id` | Unique tool name, starting with a lowercase letter, then lowercase letters, digits or underscores. Maximum 40 characters |
| `name`, `description` | Plain public names and explanations, up to 80 and 240 characters respectively |
| `mode` | `read` for current information or `action` for a proposal that needs explicit confirmation |
| `fields` | Up to 16 required inputs. Each has `key`, `label`, `example` as strings. Optional `format` is text, date (YYYY-MM-DD), time (HH:MM) or quantity (positive integer string). Optional `choices` lists permitted strings. Use fictional examples that can run against the test business |
| `outputs` | List the only public field names allowed in `values`. Use the same naming rules as for tool IDs. An action needs at least one input and one output |

Implement `handle(request)` returning a dictionary. The SDK supplies `operation` (the id), `phase` and protocol metadata. All inputs are strings. Parse and validate them again where business rules apply. Never evaluate text as code or use an address supplied by a customer. Credentials stay in the adapter process. Use a fixed private destination, strict timeouts and bounded replies. Keep each call under three seconds.

## Operation phases

1. **read** receives `inputs`. Return `{"status":"answered","text":"Public answer","values":{}}`. The caller gets the answer immediately.
2. **prepare** receives `inputs`. This is a read-only quote. Return `{"status":"offered","text":"Exact public terms","values":{"total":"30 EUR"},"offer_id":"private-quote-id","expires_at":1800000000}`. Replace the example timestamp with an integer Unix time in the future. Company Agents limits approval to 15 minutes. Put every material term in the public values. Show the terms in the text too. Do not book, hold, send or charge anything here.
3. **commit** receives the exact approved `inputs`, original `offer_id` and a stable `operation_id`. Apply once, forwarding the operation ID as the backend's idempotency key and the offer ID as its precondition. The backend must recheck the terms and availability atomically. Return `{"status":"submitted"}`. The core checks the outcome separately, including when the submit response is lost. Never create a new command on a timeout.
4. **status** receives `operation_id` and `offer_id`, without the original input. Read the authoritative command by ID. Return `{"status":"confirmed","operation_id":"...","offer_id":"...","external_id":"123","text":"Order 123 confirmed.","values":{"total":"30 EUR"}}`. Take the IDs and terms from the stored result. Values must match the complete approved values, including types. For a definitive rejection return `{"status":"declined","operation_id":"...","offer_id":"...","text":"Terms changed. Request a new quote."}`. If unknown, unavailable or inconsistent, return `{"status":"verifying"}`. Never infer success from an HTTP status.

For either read or prepare, a business refusal can return `{"status":"unavailable","text":"No matching items.","values":{}}`. Suggest alternatives only when supported by the source. A transport outage is different. Raise an exception or return `{"status":"verifying"}` during reconciliation.

Keep `text` public and under 1,600 characters. Every key in `values` must be declared in `outputs`. Use short strings (up to 240 characters), booleans or integers, with money expressed in minor units. No nested data, floats, credentials, raw backend responses or customer records. Use opaque IDs up to 160 letters, digits, periods, underscores, colons or hyphens. The private offer and operation IDs stay between the core and the adapter. Never copy them into public text or values.

## Run the adapter safely

For a private local test, use the same dedicated account for the adapter and the agent. Code running as that account has its permissions. A separate process alone does not isolate business records.

On a supervised Linux host, the SDK also accepts a single listening Unix stream socket from systemd. The socket unit should listen at the exact address returned by the command, with `SocketUser` set to the agent account, `SocketMode=0600` and `Accept=no`. Use a separate unprivileged user for the adapter service and pass the same `--socket PATH`. The manager owns the listener. The adapter does not need the agent's data directory. Keep code read-only and restrict outbound access. Check effective permissions for both processes, including any shared machine identity.

Give the adapter access only to the approved business operations. An allowlist in Company Agents limits customer calls. It cannot stop code with broad backend credentials from using them independently. A build digest detects changes to the reviewed inputs. It cannot establish trust in a program or its dependencies.

Before enabling an action, run several harmless reads from the actual service account. Permission changes can take time to reach the running service. Check the real replies as well as the policy. Never test readiness by resending an order.

To disconnect immediately, stop the adapter and disable its listener so the next request cannot start it again. Revoke its business permissions and verify both layers separately. A fresh request should report that the service is unavailable. Test the revoked account directly with a harmless read. Check outstanding operations with the business before attempting recovery. Stopping the adapter cannot cancel an order already sent.

## Handover

Deliver the adapter, a list of external permissions, the service startup procedure, tests using fictional data and instructions to withdraw access. Keep the private service under the operator's control. The setup assistant can inspect named operations, try reads and prepare proposals. It cannot run your code or commit an action through the setup tools. A change to the main adapter file, SDK, declared revision or operation list requires a fresh review of its bindings.
