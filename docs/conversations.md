# Help customers continue a conversation

A customer asks if two projectors are available. Then they ask “How much for those?” Your company agent can carry the quantity into a quote, ask which branch they want and then check the price. A later “Just one” needs a fresh quote and approval.

## Choose what to remember

| Feature | What it keeps | When it stops working |
| --- | --- | --- |
| **Conversation Memory** | One current draft for a connected tool or staff request. | Up to one hour from the first turn or 24 messages. An edit does not extend the hour. |
| **Request Memory** | Selected inputs when the customer asks to save a connected request. Off by default. | Once resumed, forgotten or expired. Choose 1–720 hours per tool. |
| **Customer Preferences** | Fixed choices a signed-in customer explicitly saves for one connected tool. Off by default. | When cleared or 90 days after the last save. Saving replaces the whole set for that tool. |

Resume through the same business, channel, tools and permissions. Protected requests also need the same customer and permission version. Private drafts and edits to existing answer values keep this context. A change marked `restart` ends access to earlier conversations, saved requests and preferences. Restoring the previous settings does not reopen them.

## Configure the business adapter

In the business project, your coding agent declares the operations in the [adapter](adapter.md). This example assumes the adapter already implements stock checks, quotes and [customer access](adapter.md#customer-access).

```python
branch = {"key": "branch", "label": "Branch", "example": "East", "choices": ["East", "West"]}
quantity = {"key": "quantity", "label": "Quantity", "format": "quantity", "example": "2"}
stock = {
    "id": "stock", "name": "Check stock", "description": "Check available units.",
    "mode": "read", "fields": [{**quantity, "key": "units"}, branch], "outputs": [],
}
reserve = {
    "id": "reserve", "name": "Get a quote", "description": "Quote and reserve equipment.",
    "mode": "action", "fields": [quantity, branch], "outputs": ["total"], "access": "guest",
    "memory": {
        "carry_from": {"stock": {"quantity": "units"}},
        "request_hours": 2, "request_fields": ["quantity", "branch"],
    },
}
member = {
    **reserve, "id": "member", "name": "Get a member quote", "access": "signed_in",
    "memory": {"preferences": ["branch"]},
}
operations = [stock, reserve, member]
```

Here `reserve.quantity` takes its value from `stock.units`. The branch stays blank. Both tools must be available to this customer, use the same adapter build and access level, and have compatible fields. Explicit values win. Prices, approvals and receipts never transfer.

The mapping applies when the customer’s AI agent selects a tool by its exact name or sends structured data. For a natural follow-up such as “How much for those?”, both the model and the local checks must recognize the reference. If a change is unclear, the customer may need to repeat it. Send the exact changed fields for reliable edits. Start a new conversation for an unrelated request.

An explicit reply such as `Location: West` fills the matching field on the current request. A question such as “Where are your locations?” can still switch to a public answer. Give services distinct titles. If two visible services share a title, the agent asks which one the customer means. Use the service ID from `tools` to select one.

If a date could mean pickup or return, answer with the field name and date, such as `end_date: 2027-01-05`. The agent keeps the other date when the two are compatible. If you change something else first, it asks for both dates again. A new quote always needs its own confirmation.

For example, move a rental from February 1–3 to February 8–10. Change the start to February 8 first. The agent keeps that date and asks for a new end date. You can also send both dates together.

If a customer edits a quantity to zero, the agent asks for a positive whole number. It keeps the other details and leaves the quantity open until the customer corrects it. Check `missing` in the reply before asking the customer to approve anything.

If the business system cannot return a new quote after a valid correction, the corrected fields can stay in the current draft. Check the latest details and get a new offer before confirming. The previous approval no longer works.

Run the adapter in a test environment. Replace `ID` with the workspace, `desk` with the adapter name and `N` and `SHA` with the revision and build from inspection.

```sh
./companyagents -w ID guide --phase 3
./companyagents -w ID connector inspect desk
./companyagents -w ID connector propose desk stock reserve member --revision N --build SHA --preview
```

The preview saves nothing. Repeat the last command without `--preview` to create the proposal. Follow the [review and approval steps](adapter.md#one-definition-one-review). Publishing an action also needs `--allow-actions` and explicit tool names.

## Send a customer message

Follow the [A2A example](protocols.md#test-a2a-over-http). Check `/agent/tools` for the main agent or `/agent/NAME/tools` for a department. Read `access`, `requestMemory` and `customerPreferences` there. Send the `A2A-Version: 1.0` header and a new UUID for each message. For an identical retry reuse the original ID and body.

Use a binding listed on the Agent Card. Read `message.metadata` for HTTP+JSON or `result.message.metadata` for JSON-RPC. Both use the same commands and status values.

- **Guest** needs no login. Use `guest` for approved low-risk operations, such as reservations paid at pickup. Anyone holding a guest reference may be able to use it. Keep references and conversation IDs private.
- **Verified Contact** (`verified_contact`) and **Signed-in Customer** (`signed_in`) rely on the business for verification. Use [both protected A2A headers](adapter.md#customer-access) on every message through the HTTPS proxy. Keep credentials out of the message body. A confirmation code or Poppy signature cannot prove customer identity.

Each row below gives the **only** part in `message.parts`. A follow-up includes the returned `message.contextId`. A new conversation omits it. Replace placeholders with the actual private values.

| Intent | Conversation | Part |
| --- | --- | --- |
| Check stock | New | `{"data":{"tool":"stock","inputs":{"units":"2","branch":"East"}}}` |
| Start the quote | Follow-up | `{"data":{"tool":"reserve","inputs":{}}}` |
| Choose a branch | Follow-up | `{"data":{"tool":"reserve","inputs":{"branch":"West"}}}` |
| Change quantity | Follow-up | `{"text":"Just one"}` |
| Clear the draft | Follow-up | `{"text":"Discard draft"}` |
| Or save it for later | Follow-up | `{"data":{"memory":"save_request"}}` |
| Resume the saved draft once | New | `{"data":{"memory":"resume_request","reference":"draft_…"}}` |
| Or forget it without resuming | New | `{"data":{"memory":"forget_request","reference":"draft_…"}}` |
| Save a member preference | New | `{"data":{"memory":"set_preferences","tool":"member","inputs":{"branch":"West"}}}` |
| Inspect preferences | New | `{"data":{"memory":"show_preferences","tool":"member"}}` |
| Remove preferences | New | `{"data":{"memory":"forget_preferences","tool":"member"}}` |

Ask permission before saving. Saving a request clears the active draft and approval. The reply returns a private `reference`, `saved_fields` and `expires_in_seconds`. Exact text commands `Save draft`, `Resume draft_…` and `Forget draft_…` also work. Resuming asks for missing fields or checks current terms again.

Preferences fill missing fields only when a new conversation starts with a structured tool request. Look for `applied_preferences`. They leave existing drafts and resumed requests unchanged.

**Confirm only the latest offer** with the customer's approval. Send `{"text":"Confirm OK-…"}` in the same conversation within the returned time, at most 15 minutes. A correction invalidates the old offer. Only `confirmed` proves a connected action succeeded. For `verifying`, use `operation_status` with the private receipt. Never submit the order again to find its status. A staff request marked `pending` still needs a decision.

## Test two customers before launch

1. Run `./companyagents -w ID context` and check `conversation_plan.test_separately` for similar tools. Run `./companyagents -w ID verify`. It checks separate incomplete drafts on a disposable copy. Tools under `connected_schema_only` still need a business test. [Evaluate routing](evaluation.md) separately.
2. With permission, use two parallel test clients against a fictional backend. Send only quantity from one and only branch from the other. Expect different context IDs and separate missing fields. Complete each request in its own context.
3. Edit one quote. Check that the old approval and the other customer's approval both fail. Test saving, resuming after restart and forgetting. Verify that a different signed-in customer cannot resume the saved request or read those preferences.
4. Only with approval, confirm one test offer. Retry the identical message. Verify one order in the backend. Report the outcome without customer messages, credentials or private references.

## Check retention

`./companyagents -w ID memory` shows counts only. Expiry blocks reuse immediately. Later conversation activity removes expired rows. Run `./companyagents -w ID memory --purge-expired` to remove expired conversation records, replay data, sessions, saved requests and preferences without waiting for traffic.

Clearing a draft or preference leaves previous replies available for retries until the conversation expires. Poppy also keeps conversation events during this period. Memory cleanup leaves backups, inbox submissions and business records alone.

New status lookups work for seven days after the first confirmed or declined result, provided the same action, adapter build and customer access remain available. Older receipts with no recorded resolution time use the original submission time. Unresolved actions stay available for investigation. Before changing a connection, [check outstanding actions](maintenance.md#check-an-uncertain-action) with the business system.
