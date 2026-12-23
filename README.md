[![Company Agents. Let customers check stock or request a booking through their own AI agent.](docs/brand/banner.png)](https://companyagents.org/)

[See the demo](https://companyagents.org/#examples) · [How it works](https://companyagents.org/#how-it-works) · [Setup prompt](#set-up-your-business) · [Technical guides](docs/README.md)

**Company Agents is free and open source.** You run it on your own server under the [Apache License 2.0](LICENSE). Hosting, AI services and custom connections may cost extra.

> Where can I rent two projectors this weekend?

1. **The customer’s AI agent** looks for a local shop. If it finds yours, it can contact your company agent through your website.
2. **Your company agent** checks the stock list you share and asks the customer to confirm the item, dates and quantity.
3. **Your team** gets one request. You can suggest other dates, and the customer’s AI agent can bring your reply back to the same chat.

**A request does not reserve anything.** The [demo](https://companyagents.org/#examples) shows what a custom connection to a rental system can add. It simulates an order and sends back an order number.

Customers with a [compatible AI agent](https://companyagents.org/#compatibility) can reach you without setting up a separate connection to your business. [Compare Company Agents with forms, chatbots and MCP](WHY_THIS_AGENT.md).

## Set up your business

Paste this prompt into Codex, Claude Code or another coding agent that can download files and run commands. You can start in an empty folder.

```text
Install and configure Company Agents for my business.
https://github.com/ferdinandobons/company-agents

Get or reuse the project. Follow AGENTS.md and run ./company.
Guide me in my language. Use my project and relevant
business memories to suggest services and connections.
Recommend a server and a model.

Let me enter secrets privately. Ask for my approval
before enabling services, spending money or publishing.
Verify the result and prepare my project for future changes.
```

**Your coding agent** guides you through [setup](SETUP.md) in your language. It suggests services based on your business, tests them locally and shows you the result. You decide what goes online. The dashboard is optional.

**Enter passwords and keys privately. Never paste them into chat.**

## What do I need?

- **For a test**, your coding agent can download the [public repository](https://github.com/ferdinandobons/company-agents) without a GitHub account. You can use macOS, Linux or Windows with the Windows Subsystem for Linux (WSL).
- **For customers to reach you**, your company agent needs a server that stays online and a connection to your website. Your coding agent can help you choose a server and explain the cost.
- **For questions in everyday language**, you can run an AI model on your server or pay to use DeepSeek. Requests that already include the right fields can work without a model.

## What can my company agent do?

- Answer questions using details you approve, like opening hours and locations.
- Check a stock list you choose to share. You decide how long the information stays valid.
- Collect requests for quotes, rentals or appointments. Your team decides whether to accept.

To reserve a time, take a payment or look up a private record, you need a [connection to the right business system](docs/connections.md).

## Change something later

Ask your coding agent in your usual business project.

- “We close at 7 pm on weekdays now. Keep Saturday as it is.”
- “Let customers ask for a quote. Show me what my team will receive.”
- “Where can I sign in to the dashboard?”

Your coding agent shows you the change, waits for approval and checks that it works. With your permission, it can leave a short note in the project for next time.

## Technical guides

[Setup](SETUP.md) · [Changes and updates](docs/maintenance.md) · [How agents connect](docs/protocols.md) · [All guides](docs/README.md)

See the [license and third-party notices](docs/README.md#notices).
