# Help customers continue a conversation

Your coding agent sets up the tools. Your company agent uses the tools you publish. Keep setup commands private.

## Start with the customer's words

Ask the owner for a typical request and one thing a customer might change. Use fictional examples. For each request, name the tool, the source of the answer and the point where approval is needed.

| A customer might say | What the company agent should do |
| --- | --- |
| “Do you have two?” | Check availability. Ask for missing dates or a location. |
| “How much to rent them?” | Get a quote. Ask for any details the new tool needs. |
| “Actually, just one.” | Revise the current quote and show all terms again. |
| “Ask someone about delivery.” | Show a draft for staff if that service is enabled. |

Give each tool a distinct name. “Check availability” and “Get a rental quote” can take the same fields and do different things. Label dates clearly, list allowed choices and validate them in the business system. Use a read for information, a staff request for human review and a connected action for a change the business system can confirm.

## Read the local plan

In the existing installation, replace `ID` with the selected workspace. Use the same service account and data directory on the server.

```sh
./companyagents -w ID context
./companyagents -w ID guide --phase 3
./companyagents -w ID verify
```

`context` and the optional setup MCP tool `workspace_context` return a `conversation_plan` for the current revision. It lists enabled tools, effects and field names. Ask a different question for each tool in `test_separately`. These groups share input names. Also check tools that sound similar. Compare the plan with the smaller selection you intend to publish.

`verify` works on a disposable copy. `isolated_drafts` lists services where it started two separate requests with partial details. It keeps connected inputs incomplete to avoid calling a business system. `connected_schema_only` still needs an authorized [adapter test](adapter.md). Local checks cannot prove model selection, live availability or delivery.

## Test two customers before launch

Use a test workspace and a test backend. Ask before spending money, sending data or changing records. Follow [the A2A example](protocols.md#test-a2a-over-http). Read the allowed tools and field names from `/agent/tools`. Keep each conversation ID private.

1. Start two requests without a context ID. Give one customer a quantity and the other a location. Expect two different `message.contextId` values and `needs_details` for incomplete requests.
2. Alternate their replies. Send each new message with its own UUID and the right context ID. Check that the summary contains only that customer's details. Retry the same message with the same UUID and body to check for duplicates.
3. Change one detail. Expect a fresh summary. The earlier confirmation and the other customer's confirmation must both fail in this conversation. Check the backend for unintended writes.
4. Only with approval in the test system, send `Confirm` followed by the latest code in the same conversation. Check the receipt in the system that owns the order. A staff request marked `pending` still needs a decision. If the result is uncertain, check its status before trying again.
5. Repeat with natural questions if the owner enabled a model. Test an unavailable item and an ambiguous edit. Record the selected tool and expected outcome. Keep private references and raw customer messages out of reports.

Show the owner one working example, any confusing questions and what still needs testing. Narrow the published tools or improve their names if a question goes to the wrong service. Review changes with the owner before activation.

## What carries over

A conversation keeps one short-lived draft for the current tool. A clear reply such as “just one” can change a quantity. If two dates could fit, send the field name and value, such as `start_date: 2027-05-09`, using the actual tool's field name. For precise changes, send structured fields for the same tool. An unclear correction can require details again. Switching tools starts a separate draft. “Discard draft” clears the current draft. It cannot cancel an existing order.

A2A and signed Poppy sessions use their own conversation identifiers. Keep customers and channels separate. A conversation lasts at most one hour or 24 messages. After a settings revision, start a new conversation and review the terms again. An anonymous context is a private reference. For account data or sensitive actions the business must verify identity and permission separately.

An optional model receives the current short question, public tool names, purposes and field labels. For a follow-up it can also receive the active tool name and missing field names. Saved draft values and earlier messages stay out of that prompt. A supervised model service handles up to four calls at once under one attempt limit. On a busy response, wait and retry the same message. Direct tools and exact confirmations work without a model.
