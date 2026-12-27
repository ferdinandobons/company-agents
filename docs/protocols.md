# How the customer’s AI agent contacts your company agent

A customer’s AI agent first needs to identify the right business. It can [find the Agent Card](https://a2a-protocol.org/latest/topics/agent-discovery/) directly, through a catalog, from a link to `/agent` or from an address it already knows. It can keep a local copy. You cannot assume that it downloaded a card for every request.

The [website guide](hosting.md#prepare-a-website-change) explains the business domain, optional subdomain, site links, public files and department cards. Check that the selected tool exists, read its fields and confirm its access rules. The customer needs a compatible client that can send a message or invoke a browser tool.

The gateway returns an `ETag` for each Agent Card. A client can send it back in `If-None-Match`. An unchanged card returns `304` without a body. This lets the client recheck the card before reuse. Static copies follow the website’s cache policy. Check [A2A section 8.6](https://a2a-protocol.org/latest/specification/) when configuring a proxy or CDN.

## Test A2A over HTTP

This service uses [A2A 1.0](https://a2a-protocol.org/latest/specification/) with HTTP+JSON and JSON-RPC 2.0. It returns a direct message. It accepts one text or structured data part, up to 16 KiB per POST, and a fresh UUID message ID. It does not create A2A tasks, stream events, transfer files or send push notifications. `ListTasks` returns an empty list. Business receipts are separate.

Run this after enabling opening hours in the example workspace.

```sh
./companyagents -w studio-example gateway --port 8124 --expose opening_hours
```

In a second terminal in the project, read the card and the tool definitions. Check `supportedInterfaces` for the binding and protocol version. For HTTP+JSON append `/message:send` to that interface's base URL. Use the actual URLs returned by a live business.

```sh
curl -fsS http://127.0.0.1:8124/.well-known/agent-card.json
curl -fsS http://127.0.0.1:8124/agent/tools
message_id="$(.venv/bin/python -c 'import uuid; print(uuid.uuid4())')"
curl -fsS http://127.0.0.1:8124/agent/message:send \
  -H 'Content-Type: application/json' -H 'A2A-Version: 1.0' \
  -d '{"message":{"messageId":"'"$message_id"'","role":"ROLE_USER","parts":[{"data":{"tool":"opening_hours","inputs":{}}}]}}'
```

Expect the approved hours in `message.parts[0].text` and `answered` in `message.metadata.status`. A text part such as `{"text":"Opening hours?"}` also works. To request a structured reply, add `"configuration":{"acceptedOutputModes":["application/json"]}` next to `message`. Use the returned `message.contextId` inside the next message.

### Use JSON-RPC

POST to the full JSONRPC interface URL, normally `/agent/rpc`, with the same headers. Set `jsonrpc` to `"2.0"`, supply an `id`, use method `SendMessage` and place the same request object under `params`. Read `result.message`. Check for `error` even on HTTP 200.

Both transports share the conversation and retry record. For a retry, keep the same customer, tool, message ID, context and message parameters. Only the RPC envelope ID may differ. Never reuse a message ID for changed content. The business tool names, inputs and confirmation codes below are conventions of this service. A2A itself defines the envelope.

### Access and limits

- Guest requests need no login. For protected services, use [the business's verification flow](adapter.md#customer-access) and its short-lived credentials over HTTPS. Keep the tool ID consistent when you confirm or ask for status.
- Send `A2A-Version: 1.0`. This gateway does not support earlier protocols. It accepts the version in the header or once in the query. A missing version fails. Use valid JSON with a content length.
- HTTP errors include `error.details[].reason`. Missing credentials can return 401. Wrong permissions return 403. A changed retry can return 409. Respect `Retry-After` on 429. Review [the A2A error mappings](https://a2a-protocol.org/latest/specification/#54-error-mapping-reference) when writing a client.
- Use [the SDK check](development.md#check-a2a-with-the-upstream-client) for a reproducible test on a local example.

### Send a request to staff

Restart with `--expose leave_message --accept-requests` for an approved message tool. Read the Agent Card’s `documentationUrl` and append `/tools` for the required fields. This gives `/agent/tools` for the main agent or `/agent/sales/tools` for sales. Only use fictional examples in a test workspace.

1. Send `{"data":{"tool":"leave_message","inputs":{"message":"Do you offer delivery?"}}}` as the single part. The reply returns `awaiting_confirmation`, the exact fields, a confirmation code and `message.contextId`. Nothing has reached staff.
2. Show those fields to the customer. If they agree, send a new UUID, the same `contextId` and one `{"text":"Confirm OK-REPLACE_WITH_THE_RETURNED_CODE"}` part. Confirm only the latest offer within 15 minutes. A different request in that conversation supersedes the preview.
3. `pending` plus a private `reference` means the message reached the staff inbox. A lookup using `{"data":{"tool":"request_status","inputs":{"reference":"REPLACE_WITH_THE_PRIVATE_REFERENCE"}}}` returns the current status and any final reply. Use a new message ID for a fresh lookup. Anyone with this reference can read the reply through an authorized tool. Keep it private.
4. If the connection drops, retry the same confirmation in the same context. Starting a new conversation and submitting a new offer may create another request. A paid model call interrupted before saving its result can consume another attempt.

The gateway checks the approved service revision and selected tools. Compatible edits keep conversations open. A change to permissions, connections or enabled tools requires a new service revision and ends access to the previous conversations. A conversation lasts up to one hour and 24 messages, with up to 512 unexpired conversations per business. Expired records are removed on later activity. The process limits incoming message or signed requests to 120 per minute. Configure additional traffic controls at your proxy. Anonymous A2A can serve public answers, staff requests and explicitly allowed low-risk actions. It cannot verify a customer's identity.

### Confirm an action in a business system

An operation marked `connected: action` needs a separately supervised [adapter](adapter.md). The business must explicitly publish the operation and opt in with `--allow-actions`. Read the fields and choices from the selected agent’s `<documentationUrl>/tools`. Send strings, including for positive whole quantities. To correct an offer, send the same tool and the changed fields in the same context. Show all returned fields and terms again. An edit cancels the previous approval, even when the changed request needs more information.

Only a reply with `awaiting_confirmation` contains an offer. Check the returned terms and expiry. Send the exact second turn described above with the customer's approval. A `confirmed` reply includes the business record ID. A `declined` reply is a definitive refusal. With `verifying`, keep the private reference and use `operation_status` with that reference and a fresh message ID. Never submit a second action to check the first. Guest receipts are private links to an outcome. A protected status check also requires the same customer account or verified contact and permission for the original action. Keep references out of logs and public messages.

For both staff requests and connected actions, show the customer `message.metadata.customer_summary`. This plain-text summary uses the business’s field labels and lists the terms to review. Keep `confirmation` with the customer’s AI agent. The full reply still includes instructions for text clients. Use the original `inputs` and `values` for exact field and term comparisons.

After a definitive refusal, request a new offer with the same tool and inputs in the next message in that conversation. The summary shows changes to the previous terms, including any term no longer listed. Ask the customer to approve the new offer. A change of service or inputs starts a separate comparison.

Both staff previews and connected offers include `expires_at` in Unix seconds and a UTC deadline in the reply. `expires_in_seconds` is the lifetime **at issue**. Retrying the same message returns the original reply and never extends its deadline.

If the service explicitly says the adapter failed before submission, retry the same confirmation with the same message ID before the deadline. After an interrupted response, keep the same message ID and body. If you have a receipt, check its status. Ask the business to [check the original action](maintenance.md#check-an-uncertain-action) before trying a new one. New status lookups are available for seven days after a confirmed or declined result. Replaying a previous message can still return its original reply until the conversation expires.

## Other channels

### WebMCP

Open the Agent Card’s `documentationUrl` (usually `/agent`) in a [compatible browser](https://developer.chrome.com/docs/ai/webmcp/imperative-api). It registers guest tools where available. The integration checks the browser's registration API and supports the [evolving ToolManager interface](https://webmachinelearning.github.io/webmcp/#toolmanager-interface). HTML or a script tag alone cannot prove that the browser registered a tool.

Use `confirm_staff_request` for staff requests or `confirm_operation` for connected actions. Both require explicit approval of the preview in the same page. The dialog shows the saved customer summary. The calling agent supplies only the code. If the browser blocks the dialog, the site sends no confirmation. After an interrupted reply keep that page open and retry with the same confirmation. If the page was closed, check the business outcome before starting another request.

The browser sends the tool call through the HTTP+JSON service. The WebMCP label comes from an HTTP header. It suggests which route was used. To establish a browser invocation, also check the client's own tool history.

### Signed Poppy sessions

[Personal Agent Protocol 1.0](https://personalagentprotocol.org/docs/1.0/spec) is optional. Only enable `--poppy` on the main agent with at least one guest service. Restrict trusted clients by repeating `--poppy-client https://assistant.example/client.json` with approved issuer URLs. The service retrieves identity and key documents over public HTTPS on the same host, using IPv4. Review the outbound access first.

Read `addresses.signed_poppy_manifest` on the runtime host. A manifest that only points to A2A is a discovery hint. Look for an entry with `type: poppy`. This profile needs a signed session even without a customer account. The runtime host must return a real 404 for `/.well-known/oauth-protected-resource` or valid metadata with `resource` equal to the exact HTTPS origin and no authorization servers. Preserve any existing OAuth configuration. If it conflicts, leave Poppy off or use an appropriate separate host.

Send `Poppy-Version: 1.0` and a fresh signed `Poppy-Session` on every attempt. The service verifies the delegation, session signature, destination and request binding. Repeat a request using its original body and ID with a fresh session proof. A signed client does not establish a customer's business account.

Start a conversation, send messages with `author.type`, poll events by cursor and close it. Use `?wait=1` on a POST to receive available events. Polling can return immediately. Process events in their returned order and use the latest opaque cursor. Read the next page if `has_more` is true. Check `working` and the actual business status. Closing a conversation does not cancel an order.

Context updates can include `locale`, `time_zone` or `user_available`. Use `null` to clear a hint. These hints stay in the conversation. A request for a human receives a message about staff unavailability. This subset does not implement a live transfer, account OAuth, linked direct conversations, session cookies or event streaming.

### Local MCP clients

- Use `./companyagents -w studio-example client` to print the configuration for a trusted [MCP client](https://modelcontextprotocol.io/specification/latest/basic/transports). Run `mcp` through that client over stdio. This local connection can use enabled guest tools independently of the website's public selection. Connected business actions and protected services require a customer conversation.
- A local staff intake can write to the inbox immediately. Obtain approval first and supply a unique `request_id`. Reuse it only for identical retries. Never give the local process to an untrusted visitor.
- With `client --with-model` and an active model session, `ask_business` can preview enabled guest services available to that local client. This excludes connected actions and services requiring a verified contact or sign-in. A preview never submits a request.
- `./companyagents -w studio-example setup-mcp` provides a separate tool list for the operator's coding agent. It can inspect connections, test examples and prepare proposals. A probe may contact a real system to read or quote. Ask first. The tool list cannot activate services or access the customer inbox. A coding agent with shell access has the privileges of the account running it.

## Optional model sessions

The instructions below start a temporary session. For an always-on server use [supervised services and credentials](server.md). The business pays its own model provider. Your coding agent subscription is separate from the cost of running your company agent.

A model can select a tool and extract fields that appear in a short question. The business returns the approved answer or creates a preview. The model cannot change settings, make a final staff decision or submit a preview. Use structured data for exact tool selection. Simple matching can answer familiar questions without a model.

Use the listed names and dates such as `2027-05-09` for structured requests. Free text can also use [approved names](adapter.md#names-customers-use), small numbers in words and dates such as “May 9 to 11, 2027” or “dal 9 all’11 maggio 2027”. Include the year. Use explicit dates for relative terms like “tomorrow”.

For a [follow-up](conversations.md), send the same context ID. Short replies such as “just one” can fill a single quantity. An unclear interpretation can require details again. To change precise fields, send them as structured data for the same tool. Review the new summary. Send `Discard draft` to start over without cancelling any submitted request.

For an installed local model, use a server on `127.0.0.1` with `GET /v1/models` and `POST /v1/chat/completions`. It must accept JSON object output and return the selected model ID, token counts and a completed response. Replace `NAME` with its installed model ID.

```sh
./companyagents -w studio-example model-session --provider local --model NAME --port 11434
```

For the optional hosted provider, run this privately on the host. Enter the key at the hidden prompt or supply `DEEPSEEK_API_KEY` through the service environment. The configured model is [DeepSeek Flash](https://api-docs.deepseek.com/quick_start/pricing/) using `deepseek-flash`. The provider account pays for calls. The provider can update the model behind that alias.

```sh
./companyagents -w studio-example model-session --provider deepseek --limit 6
```

Keep the session running. In another terminal, `model-status` shows the selected model and remaining attempts. Sessions expire after 12 hours. The defaults are 1,000 local attempts or six paid attempts. Use `--limit N` to change this. This counter measures attempts. Check actual spending at the provider. `model-stop` ends the session. Failure never switches providers.

```sh
printf '%s\n' '{"question":"When do you open?","expected_provider":"local"}' |
  ./companyagents -w studio-example query -
```

For a paid CLI call, set `expected_provider` to `deepseek` and `confirm_paid` to `true` after consent. Set `expected_model` to the name from `model-status` to stop if the session switches models. This checks the name, so it cannot detect provider updates behind the same alias. The provider receives the question, tool names, purposes and field labels. A follow-up can include the active tool name and missing field names. Previous messages and saved draft values stay out of the model prompt. Keep contact details, private references and credentials out of questions. Local filters cannot recognize every kind of personal data.

In **Settings → Try a question**, the dashboard previews enabled guest services in this workspace. The model sees service IDs, names, purposes and field labels even if those services are absent from the website. For connected services, this preview checks fields without contacting the business system. This preview cannot place orders or send a request to staff. DeepSeek tests use the shared paid allowance. Review the displayed model and services before submitting fictional data.

Website questions are off by default. To expose model routing, start the gateway with `--questions local` or `--questions deepseek` after reviewing the data and budget. A public paid endpoint lets visitors spend the shared session allowance. Direct structured tools and outstanding confirmations continue to work after the model session ends.

### Keep a model running on the server

The [hosting plan](server.md#prepare-the-services) passes the approved service settings to the gateway. A model check with both `--check-site BUNDLE` and `--check-model` requires the matching managed model and cumulative limit. For a temporary session check only the model, separately from the website.

Use `model-session --service --provider local --model NAME --limit 1000` for a supervised local adapter. For a paid service select `--provider deepseek`, a cumulative `--limit` and an explicit `--key-source credential`, `--key-source environment` or `--key-source saved`. Service mode never prompts for keys and does not expire after 12 hours. The service allowance is stored separately per workspace and provider. It counts attempts before sending, including failures. Raising it requires an approved change to the total. Do not rely on this counter as a monetary cap.

A supervised customer process can answer direct reads before the model is ready. Test `model-status` and an approved model query separately. The public endpoint verifies the expected provider before forwarding free text. For storage choices and rotation see [server credentials](server.md#choose-private-credential-storage).
