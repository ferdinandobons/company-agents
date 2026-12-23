# How the customer’s AI agent contacts your company agent

Start the [customer service](hosting.md) for a workspace first. The customer’s AI agent must find the business, then look for your company agent on the business website. It can use the website guide, `/.well-known/agent-card.json` or `/.well-known/poppy.json`. To send a request, it needs an HTTP client or a compatible browser. Reading the website alone is not enough.

## Test A2A over HTTP

Use [A2A 1.0](https://a2a-protocol.org/latest/specification/) with the HTTP+JSON binding. This service implements synchronous messages with a single text or data part. It returns an agent message immediately. It has no task polling, file handling, streaming or push notifications.

Run this after enabling opening hours in the example workspace.

```sh
./companyagents -w studio-example gateway --port 8124 --expose opening_hours
```

In a second terminal, read the card and send a question. The URL in `supportedInterfaces` is the base URL. Append `/message:send` for a message.

```sh
curl -fsS http://127.0.0.1:8124/.well-known/agent-card.json
curl -fsS http://127.0.0.1:8124/agent/message:send \
  -H 'Content-Type: application/json' -H 'A2A-Version: 1.0' \
  -d '{"message":{"messageId":"fc376811-3e82-48d0-bfe1-349bd97ea23a","role":"ROLE_USER","parts":[{"data":{"tool":"opening_hours","inputs":{}}}]}}'
```

Expect the exact approved hours in `message.parts[0].text` and `answered` in `message.metadata.status`. Use a fresh UUID for each new message. For an identical retry reuse the original message ID. A changed body with the same ID conflicts.

### Send a request to staff

Restart with `--expose leave_message --accept-requests` for an approved message tool. Read `/agent/tools` for required fields. Only use fictional examples in a test workspace.

1. Send `{"data":{"tool":"leave_message","inputs":{"message":"Do you offer delivery?"}}}` as the single part. The reply returns `awaiting_confirmation`, the exact fields, a confirmation code and `message.contextId`. Nothing has reached staff.
2. Show those fields to the customer. If they agree, send a new UUID, the same `contextId` and one `{"text":"Confirm OK-REPLACE_WITH_THE_RETURNED_CODE"}` part. Confirm only the latest offer within 15 minutes. A different request in that conversation supersedes the preview.
3. `pending` plus a private `reference` means the message reached the staff inbox. A lookup using `{"data":{"tool":"request_status","inputs":{"reference":"REPLACE_WITH_THE_PRIVATE_REFERENCE"}}}` returns the current status and any final reply. Use a new message ID for a fresh lookup. Anyone with this reference can read the reply through an authorized tool. Keep it private.
4. If the connection drops, retry the same confirmation in the same context. Starting a new conversation and submitting a new offer may create another request. A paid model call interrupted before saving its result can consume another attempt.

The gateway pins the workspace revision and selected tools. A conversation lasts up to one hour and 24 messages, with up to 512 unexpired conversations per business. Expired records are removed on later activity. The process limits incoming message or signed requests to 120 per minute. Configure additional traffic controls at your proxy. Anonymous A2A can serve public answers, staff requests and explicitly allowed low-risk actions. It cannot verify a customer's identity.

### Confirm an action in a business system

An operation marked `connected: action` needs a separately supervised [adapter](adapter.md). The business must explicitly publish the operation and opt in with `--allow-actions`. Read the fields and choices from `/agent/tools`. Send strings, including for positive whole quantities. To correct an offer, send the same tool and the changed fields in the same context. Show all returned fields and terms again. The old confirmation code becomes invalid once the new preview is accepted.

Only a reply with `awaiting_confirmation` contains an offer. Check the returned terms and expiry. Send the exact second turn described above with the customer's approval. A `confirmed` reply includes the business record ID. A `declined` reply is a definitive refusal. With `verifying`, keep the private reference and use `operation_status` with that reference and a fresh message ID. Never submit a second action to check the first. Anyone with the reference and access to the published operation can look up the outcome. Keep references out of logs and public messages.

## Other channels

- [WebMCP](https://developer.chrome.com/docs/ai/webmcp) — `/agent` registers tools from the customer catalog on supported browsers. Use `confirm_staff_request` for staff requests. Connected actions use `confirm_operation` and require interactive approval on the same page. This route uses the browser. The WebMCP channel label comes from an HTTP header. It is an attribution hint, never a proof of client identity.
- [Poppy 1.0](https://personalagentprotocol.org/docs/1.0/spec) — add `--poppy` to serve signed sessions. Optionally repeat `--poppy-client https://assistant.example/client.json` to restrict issuers. Use the actual registered issuer URLs. The service verifies the delegation, session signature, destination and request binding. Each HTTP attempt needs a fresh proof. A request retry keeps the original body and ID. This is a signed client session with no customer account login.
- Poppy supports starting a conversation, sending messages, reading events by cursor and closing a conversation. Use `?wait=1` on a POST to receive events in the response. The message's `author.type` must identify the writer. Use the same structured `data` or text as above. This subset has no account OAuth, human handoff, direct conversations or event stream. Client identity and key documents must be on the same public HTTPS host, reachable over IPv4. Enabling this feature allows those outbound requests.
- **Local customer MCP** — `./companyagents -w studio-example client` prints configuration for a trusted local app. `mcp` serves enabled reads and staff requests over standard input and output. Use a customer conversation for connected actions. A write tool accepts a fresh random `request_id` of 16 to 96 letters, digits, underscores or dashes. A trusted MCP client can submit directly. It must obtain approval before calling a write tool and reuse that ID only for the same request.
- **Setup MCP** — `./companyagents -w studio-example setup-mcp` provides a separate tool list for the operator's coding agent. It can prepare proposals and run examples. `inspect_connector`, `probe_connector` and `prepare_connector` use a local adapter. A probe sends fields to the system and can only read or quote. It has no customer inbox or activation command. A coding agent with shell access has the privileges of the operating system account running it.

## Optional model sessions

The instructions below start a temporary session. For an always-on server use [supervised services and credentials](server.md). The business pays its own model provider. Your coding agent subscription is separate from the cost of running your company agent.

A model can select a tool and extract fields that appear in a short question. The business returns the approved answer or creates a preview. The model cannot change settings, make a final staff decision or submit a preview. Use structured data for exact tool selection. Simple matching can answer familiar questions without a model.

Use the listed names and dates such as `2027-05-09`. For a [follow-up](conversations.md), send the same context ID. Short replies such as “just one” can fill a single quantity. An incomplete or ambiguous interpretation can require details again. To change precise fields, send them as structured data for the same tool. Review the new summary. Send `Discard draft` to start over without cancelling any submitted request.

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

For a paid CLI call, set `expected_provider` to `deepseek` and `confirm_paid` to `true` after consent. The provider receives the question, tool names, purposes and field labels. A follow-up can include the active tool name and missing field names. Previous messages and saved draft values stay out of the model prompt. Keep contact details, private references and credentials out of questions. Local filters cannot recognize every kind of personal data.

Website questions are off by default. To expose model routing, start the gateway with `--questions local` or `--questions deepseek` after reviewing the data and budget. A public paid endpoint lets visitors spend the shared session allowance. A trusted MCP client can request model access with `client --with-model`. Direct structured tools and outstanding confirmations continue to work after the model session ends.

### Keep a model running on the server

Use `model-session --service --provider local --model NAME --limit 1000` for a supervised local adapter. For a paid service select `--provider deepseek`, a cumulative `--limit` and an explicit `--key-source credential`, `--key-source environment` or `--key-source saved`. Service mode never prompts for keys and does not expire after 12 hours. The service allowance is stored separately per workspace and provider. It counts attempts before sending, including failures. Raising it requires an approved change to the total. Do not rely on this counter as a monetary cap.

A supervised customer process can answer direct reads before the model is ready. Test `model-status` and an approved model query separately. The public endpoint verifies the expected provider before forwarding free text. For storage choices and rotation see [server credentials](server.md#choose-private-credential-storage).
