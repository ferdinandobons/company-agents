# Company Agent

Company Agent is an AI agent your business runs on its own server. It answers questions from customers’ personal AI agents and collects requests for your team to review.

A customer asks their assistant to rent two projectors. If the assistant can find and use the service on your website, it can send the item, dates and quantity without the customer setting up a connection to your shop. The assistant can then check your team's reply using a private receipt.

[Why use Company Agent?](WHY_THIS_AGENT.md) Compare it with a form, a booking platform, a support agent or an MCP server.

## Set up your business

Copy this request into a coding assistant that can download files and run commands. You can start with an empty folder.

```text
Install and configure Company Agent for my business.
https://github.com/ferdinandobons/company-agent

Get or reuse the project. Follow AGENTS.md and run ./company.
Guide me in my language. Use my project and relevant
business memories to suggest services and connections.
Recommend a server and a model.

Let me enter secrets privately. Ask for my approval
before enabling services, spending money or publishing.
Verify the result and prepare my project for future changes.
```

Your assistant guides you through the [eight setup phases](SETUP.md). It suggests useful services, prepares the connections and tests each change. You confirm business facts and approve what goes live. **Enter passwords and keys privately. Never paste them into chat.** The dashboard is optional.

While the project is private, your assistant needs GitHub read access or the project ZIP from the owner. It can test locally on macOS, Linux or WSL. Public access needs an always-on server and permission to configure your website's HTTPS routes.

## Change something later

Ask in your usual business project. With your approval, the assistant can leave a short note there so a new conversation finds the same agent.

- “We close at 7 pm on weekdays now. Keep Saturday as it is.”
- “Let customers request equipment by item, dates and quantity. Staff will confirm.”
- “Show me where I can sign in to the dashboard.”

Your coding assistant uses the existing installation. It shows the change, waits for approval and verifies the result.

## What runs today

- Approved answers, public lookups, time-limited data exports and requests for staff.
- Website discovery, A2A over HTTPS, WebMCP in compatible browsers, optional signed Poppy sessions and local MCP.
- An optional local model or paid DeepSeek to understand a question and extract details. Direct tool calls work without a model.

An appointment request waits for staff. Calendar transactions, payments and access to private customer records require a specific integration. Discovery depends on the customer's assistant.

## For operators and contributors

[Setup](SETUP.md) · [Everyday changes and updates](docs/maintenance.md) · [Technical reference](docs/README.md)

The project license is still undecided. See [third-party notices](docs/README.md#notices).
