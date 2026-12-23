# Set up your business in one conversation

Copy the [setup request](PROMPT.txt) into a coding agent with terminal access. Add your business website or project location if you have it. Your coding agent does the technical work. It explains each of the eight steps in your language and asks you to make the decisions. You can leave the dashboard closed.

**Keep passwords and keys out of chat.** Enter them yourself in your password manager, the private setup page or the server's own terminal. Your coding agent only needs to know whether setup worked. If a secret has appeared in chat or logs, replace it at the provider before using the installation.

| Phase | What you decide | What you should see |
| --- | --- | --- |
| 1. Business and goals | Which customer questions matter | A short, relevant list with sources |
| 2. Server and installation | Where your company agent should run | A passing example on the intended host |
| 3. Business connections | Which data and actions are allowed | Tested examples and limits for each connection |
| 4. Model and cost | Direct tools, local AI or paid AI | A data and cost summary |
| 5. Review and activation | The exact services to enable | A versioned proposal and local test results |
| 6. Private admin access | Set up sign-in or skip it | Account status and recovery instructions |
| 7. Publish on the internet | Which tools, domains and costs to authorize | A running service on the chosen host |
| 8. Verify and hand over | Where to keep instructions for changes | Verified addresses, test results and any gaps |

The steps below are for your coding agent. It should announce each phase, explain its recommendation in plain language and work through the commands itself. For later requests, go straight to [everyday changes](docs/maintenance.md).

## 1. Business and goals

### Start with an empty computer

1. Reuse an existing verified checkout. Otherwise run `git clone https://github.com/ferdinandobons/company-agents.git` in a folder that has no `company-agents` directory. The [repository](https://github.com/ferdinandobons/company-agents) is public. No GitHub login or token is needed.
2. If Git is unavailable, [download the ZIP](https://github.com/ferdinandobons/company-agents/archive/refs/heads/main.zip) and extract it into a new folder. Enter the project folder and check for `companyagents`, `AGENTS.md` and `requirements.lock`. If needed, run `chmod u+x companyagents` on the verified launcher. If the download fails, check the project URL and network access. Never ask for a password or token in chat.
3. Read [AGENTS.md](AGENTS.md). Use only relevant business memories, the approved project and available company context. Identify who the business serves and its most frequent requests. Confirm the exact domain including `www`. For missing context ask one short question covering the business, website and main customer requests. Let the owner confirm what may be shared.

### What your coding agent should suggest

> Phase 1/8 — Business and goals. Your project describes an equipment rental studio. I found a public stock export and a pickup address. I suggest starting with pickup hours and availability. Your team can also review rental requests. Are the hours current, and should requests go to staff?

| Customer question | Suggested service | Source and decision |
| --- | --- | --- |
| Where can I collect my order? | Locations and hours | Confirm the public address, days and time zone |
| Do you have a projector? | Product availability | Use approved stock counts. Decide how old an answer can be |
| Can I rent two for next week? | Rental request | Ask for item, dates and quantity. Staff confirm separately |

For a different business choose different questions. Separate confirmed facts from assumptions. Never publish an inference. A service business may prefer a coverage area, quote or appointment request. An online shop may have no pickup location.

## 2. Server and installation

Find the existing host, region, website and business systems. Recommend an always-on server with durable local storage and an unprivileged account. Reuse an existing one when suitable. For a static website or an ephemeral host, propose a small persistent Linux server and a route from the website. Explain the cost, maintenance, access and data location before creating anything. A test on a laptop stays local. A public installation needs HTTPS and permission to change the website's routes.

From the project directory on that host run one command. On a server set the [private data location](docs/server.md) first. Use the same user and data location in later sessions.

```sh
./companyagents
```

Missing dependencies are installed automatically. On a new installation expect `first_setup` with `example` set to `passed`. The built-in example runs in temporary storage without any AI or customer data. Follow `next`. If a business exists, the same command returns `resume` for unfinished work or `manage` for active services. With several businesses it returns `choose_business`. Match the exact domain and run `./companyagents -w ID`. If an expected business is missing, check the host, service account and private data directory before proceeding.

The launcher works on macOS, Linux and Linux inside WSL. It uses [uv](https://docs.astral.sh/uv/getting-started/installation/) or Python 3.13 when available. On supported x86-64 and ARM64 systems it can download a pinned, checksum-verified uv into `.company-tools` and prepare Python and locked packages. A minimal system needs a shell, standard system tools, HTTPS certificates, curl, tar and sha256sum or shasum. Use the host's approved package manager for missing prerequisites. Node is unnecessary for setup. If a download fails, check access to the release and package hosts and retry `./companyagents`. If another project owns `.venv`, use a separate checkout.

## 3. Business connections

Run `./companyagents templates` and `./companyagents setup-schema`. For an existing business, also run `./companyagents -w ID context`. Make a short connection plan for each selected service. Name the source, fields, allowed action, owner, update frequency, failure behavior and test. Ask only for the choices that affect the business.

- Use a fixed answer for stable facts and a small lookup for a list.
- For changing data, follow [the connection guide](docs/connections.md) to create a narrow public export or an adapter to the approved API or database view. Show one successful example, one missing record and one failure.
- For a live result, [build a private adapter](docs/adapter.md) in the business project. Start with only the approved operations. Use a separate test identity with limited access. Obtain permission before probing the business system. Test failures and retries against a disposable environment. Keep real customer records out of the test.
- For a staff decision, use an inbox request. Identify who will answer. Call a booking confirmed only after the actual calendar or authorized staff has confirmed it.

Use the [conversation guide](docs/conversations.md) to name tools by what they do. Ask how a customer might change a request. In an existing workspace, check `conversation_plan` in `context` for tools that take the same fields.

Prepare a single proposal as described in phase 5. A feed or a private adapter needs an existing workspace. Save just the confirmed name, domain and optional `runtime_host` first, then review the export and add the tool. A missing connector stays explicitly marked as pending.

## 4. Model and cost

| Choice | When it fits | What the owner should know |
| --- | --- | --- |
| Direct tools | Straightforward lookups and structured requests | No model account or model calls. Free-form understanding is limited |
| Local model | A compatible inference server is available on this host | Verify installed model, capacity and response time. The owner operates the hardware |
| DeepSeek | The owner wants hosted language processing | The provider receives questions and tool descriptions. Calls can cost money. Set a limit and a provider budget |

Select the least complex option that serves the business. Your coding agent helps with setup. Your company agent can use a separate AI model to understand customer questions. `./companyagents -w ID model-status` reports the running process. Use [model setup](docs/protocols.md#optional-model-sessions) for an approved test once a tool is enabled. A long-running service uses [a separate cumulative allowance](docs/server.md).

**Before key entry** explain storage, access and removal. Prefer the server's secret manager. The optional `model-key save` stores an unencrypted, owner-only file and warns before writing. Never type a key as an argument or in configuration JSON. If the owner defers model access, keep direct tools available.

## 5. Review and activation

The same command prepares new services, edits and requests the owner has already saved. It runs tests, stores a proposal and leaves active services unchanged. Supply the owner's approved facts as JSON on standard input. For example, a fictional studio might use the following.

```sh
printf '%s\n' '{"domain":"studio.example","name":"Example Studio","tasks":[{"template":"opening_hours","answer":"Weekdays, 9 am to 5 pm London time."},{"template":"leave_message"}]}' |
  ./companyagents setup -
```

For an existing business use `./companyagents -w ID setup -` with the current `revision`. For a dashboard request include its `request` and `request_version`. Use `runtime_host` at creation if your company agent runs on a separate approved subdomain.

`needs_input` lists missing facts without saving. `review` includes the exact proposed services, previous settings and test results. `unchanged` means the tools already match. `empty` means the workspace has no proposed tasks. Use the actual workspace, `REQUEST` and version `N` returned. To resume, run `./companyagents -w ID review REQUEST`.

Show answers, changed fields, data destination and test results. Confirm the proposed version. For an existing deployed service, plan the restart **before** activation. Only after approval run the returned `after_approval` command and verify. For this example the commands are below.

```sh
./companyagents -w studio-example decide REQUEST approve --version N
./companyagents -w studio-example verify
./companyagents -w studio-example status
```

Expect `approved`, `passed` and `enabled_locally`. Verification runs an MCP client and A2A requests against a disposable copy. It checks staff confirmation, retries and replies without sending a real request. Check `isolated_drafts` for services tested with two partial requests. Live connections appear under `connected_schema_only`. Run `connector probe` separately for authorized sample reads or quotes. Test natural questions and corrections in a test workspace if a model is enabled. If settings changed, use `retest REQUEST --version N` and review that new version. If a source expired, get a fresh approved export. A successful local test does not establish internet access.

## 6. Private admin access

Run `./companyagents -w ID admin plan`. If `owner_set` is true, keep the account. Otherwise offer the owner one of these paths.

- On a computer with a browser, `./companyagents -w ID admin setup` opens a one-use private page. The owner sets their email and password. The page closes its listener on completion.
- On a headless server, have the owner run `./companyagents -w ID admin create` in **their own private terminal** on the host. Keep the password out of the conversation with your coding agent.
- If the owner prefers the CLI, defer the dashboard. No account is needed to verify the customer tools locally.

Check only `owner_set`. Explain [sign-in, mobile access, passkeys and recovery](docs/hosting.md). There is no default password or email reset service.

## 7. Publish on the internet

Review the exact tools, staff inbox, model exposure and domain with the owner. For the fictional studio an example is `./companyagents -w studio-example hosting --expose opening_hours --expose leave_message --accept-requests`. This is a plan. Live actions require `--allow-actions` and an explicit `--expose` for each public tool. Never add those permissions by default. With the owner's authorization, follow [server setup](docs/server.md) and [website routing](docs/hosting.md) to install and start the approved processes, configure DNS, HTTPS and traffic limits, and add the discovery link without replacing the website. If access is missing, state which service is still local and what access would unblock it.

## 8. Verify and hand over

Keep the approved service files privately and check them with `hosting --reuse DIR --check`. Check the addresses from another network, make one harmless read, confirm admin sign-in is protected if enabled and verify after restart. Never create a live booking for a test. Give the owner a short report of what works locally, what is connected, what is verified online, what costs money and what is pending. Include the verified addresses, a customer example, the person handling requests and the recovery path. Avoid sharing private links.

Offer a [short project note](docs/maintenance.md#keep-the-instructions-with-the-business) for their coding agent. On a later visit the owner can just say “We now close at 7 on weekdays.” Return to `./companyagents` to resume. A running process or proposed address still needs a fresh external check.
