[![Company Agents — Run an AI agent for your business. It answers questions and takes requests from your customers’ AI agents.](docs/brand/banner.png)](https://companyagents.org/)

[Website](https://companyagents.org/) · [Setup prompt](#set-up-your-business) · [Watch the demo](https://companyagents.org/#examples) · [Guides](docs/README.md)

Company Agents is free and open source under the [Apache License 2.0](LICENSE). You can run it on your own server. Hosting and AI services may cost extra.

A customer might ask for your shop by name or simply ask, “Where can I rent two projectors this weekend?”

The customer’s AI agent looks for local shops. If it can reach yours, your company agent checks the rental details. Once the customer approves, your team gets the item, dates and quantity in one request. The customer’s AI agent can bring your reply back to the same conversation.

[Why use Company Agents?](WHY_THIS_AGENT.md) See how it works, when it helps and when your current setup is enough.

## Set up your business

Your coding agent installs Company Agents for you. Copy this message into Codex, Claude Code or another coding agent. It needs permission to download files and run commands. You can start with an empty folder.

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

Your coding agent explains [each step](SETUP.md) in your language. It suggests what to offer, tests it and shows you the result. You decide what goes online. The dashboard is optional.

**Enter passwords and keys privately. Never paste them into chat.**

## What do I need?

- **For a test**, your coding agent can download the [public repository](https://github.com/ferdinandobons/company-agents) without a GitHub account. You can use macOS, Linux or Windows with the Windows Subsystem for Linux (WSL).
- **For customers to reach you**, your company agent needs a server that stays online and a connection to your website. Your coding agent can help you choose a server and explain the cost.
- **For questions in everyday language**, you can run an AI model on your server or pay to use DeepSeek. Requests that already include the right fields can work without a model.

## What can my company agent do?

- Answer questions using details you approve, like opening hours and locations.
- Check a stock list you choose to share. You decide how long the information stays valid.
- Collect requests for quotes, rentals or appointments. Your team decides whether to accept.

**A request does not reserve anything.** Booking a slot, taking a payment or reading private customer records requires a [connection to the right business system](docs/connections.md).

## Change something later

Ask your coding agent in your usual business project.

- “We close at 7 pm on weekdays now. Keep Saturday as it is.”
- “Let customers ask for a quote. Show me what my team will receive.”
- “Where can I sign in to the dashboard?”

Your coding agent shows you the change, waits for approval and checks that it works. With your permission, it can leave a short note in the project for next time.

## Technical guides

[Setup](SETUP.md) · [Changes and updates](docs/maintenance.md) · [How agents connect](docs/protocols.md) · [All guides](docs/README.md)

See the [license and third-party notices](docs/README.md#notices).
