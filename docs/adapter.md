# Connect Company Agents to your business

An adapter translates approved tools into calls to your existing software. Your coding agent builds it **in the business project** without changing Company Agents. The adapter runs beside Company Agents on a private socket. The backend can be elsewhere.

For example, a shop can let a guest reserve two projectors and pay at pickup. The customer approves the terms and the backend saves the order. The shop collects payment later. If staff must still decide, use a staff request and say it is pending.

## One definition, one review

Run `./companyagents` commands from the installed project as the service account. Replace `ID` with the workspace. This guide uses a fictional print shop called `press`.

1. **Create once.** Run `./companyagents -w ID connector init press /srv/business/press`. Use a new folder under an existing private business project outside the installation and its data directory. Skip this step if the folder already exists. Use `./companyagents -w ID connector address press` to retrieve the socket path.
2. **Try the example.** In that folder run `python3 starter.py`. It checks stock, prices a sample order and tests a duplicate delivery in memory. It cannot run as a service. Keep `company_adapter.py` unchanged. Write `adapter.py` for the approved operations using the contract below.
3. **Connect a test backend.** Check permissions and run `python3 adapter.py --socket PATH`. Use the exact private path. Run `./companyagents -w ID connector inspect press`. Record `build`, `revision` and any existing tools marked `needs_review`.
4. **Try each guest operation.** Run `./companyagents -w ID connector probe press label_stock`. Substitute your tool ID. A probe contacts the adapter for a read or a quote using its example. Use `--inputs -` for fictional JSON on standard input. For protected operations use the customer flow below.
5. **Propose.** Run `./companyagents -w ID connector propose press label_stock --revision N --build SHA` with the inspected revision and build. List up to eight tool IDs after `press`. Add `--preview` for a dry run.
6. **Review.** Run `./companyagents -w ID review REQUEST`. Explain what the tools can read, save and change. After the owner approves this exact proposal, run `./companyagents -w ID decide REQUEST approve --version VERSION`. Use the proposal's version here, separate from the workspace revision.
7. **Verify.** Run `./companyagents -w ID verify`. Connected tools in `connected_schema_only` passed local checks only. With permission, run `./companyagents -w ID readiness --probe label_stock` to test an enabled guest operation. Verify protected tools and orders separately before publication.

## The adapter project

Define `operations` as a list of 1–60 Python dictionaries. Keep the whole list and each message under 64 KiB. `handle(message)` receives one request and returns a dictionary. Import `serve` from `company_adapter`. Call `serve(operations, handle)` for guest tools or add the callback below for protected tools. The SDK needs only the Python standard library.

| Field | Contract |
|---|---|
| `id` | Unique tool ID. Start with a lowercase letter, then use lowercase letters, digits or underscores. Maximum 40 characters. |
| `name`, `description` | Public name and purpose, up to 80 and 240 characters respectively. |
| `mode` | `read` for information or `action` for a change that needs a separate customer confirmation. |
| `fields` | Up to 16 required inputs. Each needs a unique `key`, a `label` and a fictional `example`. Optional `format` is `text`, `date` (YYYY-MM-DD), `time` (HH:MM) or `quantity` (1–9 digits, positive, no leading zero). Optional `choices` lists up to 32 distinct strings and must include the example. |
| `outputs` | Up to 24 unique names allowed in `values`. Field keys and outputs use the tool ID format. Actions need at least one input and one output. |
| `access` | Optional. Choose `guest`, `verified_contact` or `signed_in` separately for each operation. |
| `memory` | Optional. Choose individual inputs that may carry over or be saved. |

**Existing adapters** default to guest access and no extra memory. For protected tools obtain the current SDK with `connector init` in a separate folder. Review before replacing it. The build covers the SDK, main file, operations and `revision`. Change this revision string when imported code or mappings change. Keep secrets out of it. Inspect and review every affected tool again.

A connector serves one build at a time. When the build changes, include every active tool on that connector in the same proposal. Check `needs_review` first. Company Agents will name conflicting tools and leave them unchanged. For more than eight tools or a removed operation, check outstanding results and agree on a maintenance window. Disable only the affected tools the owner approves, then review and enable the new build in batches of up to eight. Review public access after the change.

**Before replacing an adapter**, stop taking new orders and check every outstanding action against the business system using the current build. An operation receipt requires the same enabled tool, adapter and build, including for a completed action. Switching builds can make the old receipt unusable immediately. Keep a way for staff to resolve questions using the original business record. Never submit the order again to recover a missing result.

Map reserved names to public names before inspection. For example, rename a backend input called `request_id` to `order_number` if that is what the customer provides. Keep internal output fields such as `reference` and `confirmation` out of `values`.

### Names customers use

For a text field with fixed `choices`, add up to 48 optional `aliases`. Use the names customers actually say. Map each name to one approved value.

```json
{"key":"city","label":"Pickup city","example":"Milan","choices":["Milan","Turin"],"aliases":{"Milano":"Milan","Torino":"Turin"}}
```

An Italian customer can say “Milano”. The business receives `Milan`. A structured request still uses `Milan`. Keep names distinct even when read in lowercase. Use full names for common words that can be mistaken for codes. Changing aliases requires a new review. Try both languages in the [conversation tests](evaluation.md).

## Customer access

| Setting | Who verifies the customer | Example |
|---|---|---|
| `guest` | No customer login. The business must explicitly allow the operation for guests. | Reserve a projector and pay at pickup. |
| `verified_contact` | The business verifies control of an email address or phone number and checks access to the specific record. | Change a pickup time. |
| `signed_in` | The business checks the customer's existing account and its permissions. | Read a customer's own open order. |

A confirmation code approves a particular change. It cannot establish identity. Keep payment details, passwords and verification codes in the business's own flow.

For protected tools, the business issues a short-lived credential after verification. Start the server behind HTTPS using the full `after_approval.customer` command from the approved hosting plan. It pins the service revision, tools and permissions. Private drafts and approved answer value edits keep the same service revision. The customer’s AI agent sends these headers on each A2A POST to the verified business endpoint, such as `/agent/sales/message:send`. Never forward a credential across redirects, to another department or to an unverified host.

```http
Content-Type: application/json
A2A-Version: 1.0
Authorization: Bearer <credential>
X-Company-Tool: <protected tool ID>
```

The credential accepts 16–4,096 ASCII letters, digits or `._~+/-`, followed by up to two optional `=` characters. Use the original tool ID for confirmation and receipt checks. Omit `Authorization` and `X-Company-Tool` for guests. Start a new conversation when switching access. Poppy, WebMCP, local MCP and setup probes cannot carry customer credentials.

For a first structured call the selected protected tool can also be identified by `data.tool`. Always include `X-Company-Tool` for text, confirmation, saved requests and status. JSON-RPC uses the same headers and access checks at the interface URL in the Agent Card. A grant can cover multiple services. Only the tool selected for this message is available to the model.

Use one protected connector per public agent so that only one trusted verifier ever sees a credential. It can expose many operations and call several business systems. You can also use guest connectors. If teams use different sign-ins, use [separate agents](https://github.com/ferdinandobons/company-agents/blob/main/docs/hosting.md#several-agents-on-one-domain). The business provides the login or contact verification flow.

Your adapter must supply `authorize(token)`. The SDK passes the token without the Bearer prefix. Check expiry, intended service, permissions and revocation with the business on every call. Return an empty dictionary for denied access. The following example assumes you supply `business.verify_access`, `operations` and `handle`.

```python
from company_adapter import serve

def authorize(token):
    account = business.verify_access(token)
    if not account:
        return {}
    return {
        "subject": account.opaque_id,
        "permission_version": account.permission_version,
        "access": account.access,
        "operations": account.allowed_tool_ids,
        "expires_at": account.expires_at,
    }

if __name__ == "__main__":
    serve(operations, handle, authorize=authorize, revision="1")
```

The `Grant` contract requires exactly these five fields.

- `subject` is a stable, opaque customer ID unique to the business. `permission_version` changes whenever access changes, including changes to individual records. Use 1–128 ASCII letters, digits, underscores, dots, colons or hyphens for each. Never reuse a subject for another person.
- `access` must match the tool exactly. A signed-in credential does not automatically grant verified-contact access. `operations` is a list of 1–60 authorized tool IDs including the selected tool. Only published tools in the same adapter build with matching access are available.
- `expires_at` is an integer Unix timestamp in the future. Use the actual credential expiry. Keep credentials out of grants, messages, URLs, logs and model prompts.

The SDK rechecks access before each protected phase. It passes `message["customer"]` to `handle` and removes the credential. Guest calls omit this field. Use the verified subject. The backend must check ownership and permission for each record, including at write time.

## Memory settings

**Conversation Memory** keeps one short-lived draft for up to one hour or 24 messages. To reuse fields across tools, declare the mapping on the receiving operation. Here is the `memory` value for `print_labels` in `starter.py`.

```json
{
  "carry_from": {"label_stock": {"color": "color"}},
  "request_hours": 24,
  "request_fields": ["color", "copies"]
}
```

`carry_from` maps each source tool to **destination field → source field**. Choose up to eight source tools. Both tools must be available in the same adapter build with identical access and formats. If the destination lists choices, it must accept every source choice. Explicit inputs win. Only inputs can carry over.

**Request Memory** is off by default. Choose both `request_hours` (1–720) and `request_fields` (up to 16 distinct inputs). With permission, the customer's AI agent sends one command per data part.

| Goal | Command |
|---|---|
| Save the current draft and clear pending approval | `{"memory":"save_request"}` |
| Resume once in a new conversation | `{"memory":"resume_request","reference":"..."}` |
| Discard a saved draft | `{"memory":"forget_request","reference":"..."}` |

Keep the returned reference private. A guest with the reference can retrieve the draft under the same channel and settings. Protected drafts also require the same customer and permission context. Recheck availability and prices. A saved draft never confirms an order.

**Customer Preferences** are off by default. On a `signed_in` tool, list up to eight fixed-choice fields in `preferences`. For example, a tool called `pickup` with `"preferences":["branch"]` can accept `{"memory":"set_preferences","tool":"pickup","inputs":{"branch":"West"}}` with permission. Use a new conversation for each preference command. Use `show_preferences` or `forget_preferences` with just `memory` and `tool`. Saving replaces the previous choices for that tool for 90 days. Preferences fill missing inputs in a new structured request. They never authorize an action.

Use `./companyagents -w ID memory` for counts. Add `--purge-expired` to remove expired entries. Business orders are separate.

## Operation phases

The SDK supplies `operation`, `phase` and protocol metadata. Validate string inputs again. Return only the fields shown for each status.

1. **read** receives `inputs`. Return `{"status":"answered","text":"Three available.","values":{"available":3}}`.
2. **prepare** receives `inputs`. Return a quote such as `{"status":"offered","text":"EUR 30 at pickup.","values":{"total_cents":3000,"currency":"EUR"},"offer_id":"private-quote-id","expires_at":1800000000}`. Replace the timestamp with the actual future expiry. Include all material terms. Give each quote a distinct ID. Approval lasts at most 15 minutes. Do not book, hold, send or charge anything here.
3. **commit** receives the exact approved `inputs`, original `offer_id` and stable `operation_id`. Use the operation ID as the backend's idempotency key. Recheck the quote, price, permission and stock atomically. Save the outcome durably. Return `{"status":"submitted"}`. The core checks the outcome separately, including after a lost reply. Never issue a new command on timeout.
4. **status** receives `operation_id` and `offer_id`. Read the stored decision by ID. Return `{"status":"confirmed","operation_id":"...","offer_id":"...","external_id":"123","text":"Order 123 confirmed.","values":{"total_cents":3000,"currency":"EUR"}}`. Take IDs and terms from that record. Every value and type must match the quote. For a definitive rejection return `{"status":"declined","operation_id":"...","offer_id":"...","text":"Request a new quote."}`. If unknown return `{"status":"verifying"}`. Check the status again later without resubmitting.

**Before switching adapters**, check the `unresolved_actions` count in `connector inspect` and run [`operations`](maintenance.md#check-an-uncertain-action). Check each pending result against the original system while the approved build is available. If pending actions change during a proposal to replace that connection, review the new evidence before approval. Keep the same idempotency records across upgrades. A new installation must be able to check the original result.

A business refusal during a read or quote can return `{"status":"unavailable","text":"No matching items.","values":{}}`. For an outage raise an exception. Only report an alternative supported by the backend.

Keep `text` within 1,600 characters. Use declared output names and short strings (up to 240 characters), booleans or integers in `values`. Use minor units for money. Omit nested data, floats, raw backend responses and private customer details. Use opaque IDs up to 160 letters, digits, dots, underscores, colons or hyphens. Keep private operation and offer IDs out of public fields.

Write `text` for the customer. Include any instructions such as “Pay on arrival.” The [approval summary](protocols.md#confirm-an-action-in-a-business-system) shows this text, the requested fields and the public terms. When you return an integer `total_cents` and a three-letter uppercase `currency` without a separate `total`, the summary displays the amount in hundredths, such as EUR 24.00. Use explicit units in other field names. The original values and types still determine what the customer approves.

## Run the adapter safely

- Give the adapter only the permissions it needs. Keep credentials in the business environment. Use a fixed private destination, strict timeouts and bounded replies. Never execute customer text or use a customer-supplied address. Aim for under three seconds per call.
- For local tests use a dedicated account. On Linux, `connector init` creates a private directory for its current user. Deploy the adapter code to a separate private location readable by its own unprivileged service account. Keep the workspace private to Company Agents. Use a systemd socket at the exact address returned by the command. Set `SocketUser` to the agent account, `SocketMode=0600` and `Accept=no`. Pass the same `--socket PATH`. The adapter needs no workspace access. Keep code read-only and restrict outbound access. Check shared machine permissions too.
- Before publishing, test two customers with fictional records. Try an expired credential, a changed permission, a lost reply and two deliveries of the same confirmation. Check that the backend applied the action once. Keep protected tests on a test backend behind a local HTTPS proxy. Never repeat a live action to test readiness.
- After approval, explicitly select tools with `--expose` and include `--allow-actions` only for approved business actions. A staff inbox uses `--accept-requests`. Keep the adapter service, startup steps, tests and permission list with the business project.

To disconnect, stop the adapter and disable its listener. Revoke its business permissions and verify both layers separately with harmless checks. Reconcile outstanding orders with the business. Stopping an adapter cannot cancel an order already sent.
