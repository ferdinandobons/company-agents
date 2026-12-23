https://github.com/user-attachments/assets/db4f1f9c-a87c-45c0-8837-1fb9bd99fba7

[Watch with captions](https://companyagents.org/#how-it-works) · [Read the example](#how-it-works) · [Setup prompt](#set-up-your-business) · [Technical guides](docs/README.md)

**Company Agents** gives your business an AI agent that talks to your customers’ AI agents. Customers can ask questions, change a request and get a reply in the same chat. You choose what your company agent can share and do.

**Company Agents is free and open source** under the [Apache License 2.0](LICENSE). You run it on your own server. Hosting, AI services and custom connections may cost extra.

## How it works

The customer names your business or asks for one nearby. Their [compatible AI agent](https://companyagents.org/#compatibility) can find your company agent on your website and contact it directly. The customer can share a link if needed. [Compare this with forms, chatbots and MCP](WHY_THIS_AGENT.md).

Here’s a [simulated example](https://companyagents.org/#examples) for a business that rents equipment.

1. **The customer asks** their AI agent for two projectors for May 8–10. Your company agent checks stock and replies that only one is available on May 8.
2. **The customer changes the dates** to May 9–11. Your company agent checks again. Both projectors are available for €90 in total.
3. **The customer says yes.** In this example, a [custom connection](docs/connections.md) lets your rental system reserve both projectors. The customer gets order #1042 and a noon pickup time in the same chat.

By default, confirmed requests go to your team for review. Automatic orders require a connection to your own system.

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
- Use a [custom connection](docs/connections.md) to carry out actions you approve in your existing systems.

## Change something later

Ask your coding agent in your usual business project.

- “We close at 7 pm on weekdays now. Keep Saturday as it is.”
- “Let customers ask for a quote. Show me what my team will receive.”
- “Where can I sign in to the dashboard?”

Your coding agent shows you the change, waits for approval and checks that it works. With your permission, it can leave a short note in the project for next time.

## Technical guides

[Setup](SETUP.md) · [Changes and updates](docs/maintenance.md) · [How agents connect](docs/protocols.md) · [All guides](docs/README.md)

See the [license and third-party notices](docs/README.md#notices).
