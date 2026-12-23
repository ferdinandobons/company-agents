# Company Agent

Company Agent is a project to build an open-source AI agent that businesses can run on their own systems to answer questions and handle requests from other agents.

A customer can ask their assistant when you open, whether you have an item or how to request a visit. You decide what the agent shares and what goes to your team. The customer can use a private receipt to read your reply.

## Start with a coding assistant

Paste this request into a coding assistant that can download files and run commands on the intended computer. You can start with an empty folder. Add your business name, website or project location if available.

> Install and configure Company Agent for my business from https://github.com/ferdinandobons/company-agent. Get the project or safely reuse my copy. Follow its AGENTS.md, run ./company install and ./company guide, and walk me through all eight phases in my language. Use my project and relevant business memories to suggest services and connections. Recommend a server and model. Explain costs and risks. Connect approved systems, test and show me what changes. Help me save admin credentials and keys privately, never in chat. Get my approval before activation, spending or publishing. Verify the public service. Offer to add instructions to my project for future changes. Tell me what still needs work.

[Copy the prompt](PROMPT.txt) · [See the eight phases](SETUP.md) · [See example suggestions](SETUP.md#what-your-assistant-should-suggest)

Your assistant explains each decision and does the technical work in the same conversation. It uses only context it can access. You choose services and approve changes. Enter credentials privately on the host. You can run the business without using the dashboard.

**Access.** While this repository is private, use a GitHub account with read access or provide the project ZIP from the owner. Never paste an access token in chat. An always-on server and control of the website's HTTPS routes are needed for a public installation. You can test locally before choosing a host.

**Try it locally.** On macOS, Linux or WSL, run these in the project folder. On supported machines the first installation prepares missing tools and Python 3.13. The dashboard is already built. No Node installation, AI key or hosting account is needed for the example.

```sh
./company install
./company guide
./company try
```

Look for `"status": "passed"`. The example verifies opening hours, a staff request and its reply, then removes the temporary business. Use `./company prompt` to print the same setup request at any time.

## What you can do

| Your goal | What to ask your coding assistant |
| --- | --- |
| Check progress | “Which services are enabled here? Test them without sending real requests.” |
| Add a service | “Let customers request equipment by item, dates and quantity. Staff must confirm. Show me a test first.” |
| Connect a list | “Preview this public stock export. Tell me which answers would change.” |
| Open the dashboard | “Open admin access for my business. Leave password entry to me.” |
| Connect your website | “Show me the HTTPS routes and the exact customer tools for this domain. Wait before changing anything.” |

**Next time, ask for the change directly.** Your assistant can [save a short note](docs/maintenance.md#keep-the-instructions-with-the-business) in the business project's `AGENTS.md` or `CLAUDE.md` with your approval. Then ask “Change our weekday closing time to 7 pm.” It checks the existing installation, shows what will change and verifies the result.

For one business, `./company` shows the next step. `./company admin open` opens an optional sign-in page. The first time, choose your email and password in the browser. You can then add a passkey. For several businesses, use `./company list` and select one with `./company -w ID` before the command.

## What runs today

- **Customer tools** serve approved answers, look up public records from JSON, CSV or a SQLite export, and collect requests for staff. Approved repeat updates can have a freshness limit. Ten templates and custom fields cover common tasks.
- **Website access** includes an Agent Card, a human-readable guide, A2A messages, WebMCP for compatible browsers and optional signed Poppy conversations. A compatible assistant can contact your website directly. Local MCP is available separately.
- **Optional AI** routes short questions to enabled tools using a local model or paid DeepSeek. A server can keep a shared attempt limit across restarts. Structured requests work without AI.
- **Operator tools** support tested proposals, approval, a private inbox, replies, pause and restore. The CLI and the optional dashboard use the same local data.

**Before going online** choose the public tools and configure HTTPS on your server. Local verification cannot establish that an outside assistant will discover your site. An appointment request waits for staff. Live calendar changes, payments, customer accounts and access to private business records need specific integrations.

## Guides

- [Set up a business and add a service](SETUP.md)
- [Make everyday changes or update the software](docs/maintenance.md)
- [Choose connections for your existing systems](docs/connections.md) and [handle requests](docs/operations.md)
- [Run the services on a server](docs/server.md)
- [Publish on your own domain and set up admin access](docs/hosting.md)
- [Test the protocols and choose a model](docs/protocols.md)
- [Run quality checks](docs/development.md) and [read the product review](REVIEW.md)

The [research](Research.md), [trade-offs](Challenges.md), [pilot plan](Pilot.md), [offline experiments](checks/README.md), [sources](Sources.csv) and [interactive dossier](Dossier.html) record earlier work. Use the guides above for current behavior.

The project license is still undecided. The protocol schemas and bundled assets retain their [upstream](checks/schemas/LICENSE), [font](company_runtime/static/inter-license.txt), [bundle](company_runtime/static/app.js.LEGAL.txt) and [dependency](web/THIRD_PARTY_NOTICES.txt) notices.
