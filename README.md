# Company Agent

Company Agent is a project to build an open-source AI agent that businesses can run on their own systems to answer questions and handle requests from other agents.

A customer can ask their assistant when you open, whether you have an item or how to request a visit. You decide what to share and which requests go to your team. Customers can use a private receipt to read your reply.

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

Your assistant shows the change, waits for approval and verifies the result. No second installation or manual MCP configuration is required.

## What runs today

- Approved answers, public lookups, time-limited data exports and requests for staff.
- Website discovery, A2A over HTTPS, WebMCP in compatible browsers, optional signed Poppy sessions and local MCP.
- Direct tools without a model, local inference or paid DeepSeek with a shared service allowance.

An appointment request waits for staff. Calendar transactions, payments and access to private customer records require a specific integration. Discovery depends on the customer's assistant.

## For operators and contributors

[Setup](SETUP.md) · [Everyday changes and updates](docs/maintenance.md) · [Technical reference](docs/README.md)

The project license is still undecided. See [third-party notices](docs/README.md#notices).
