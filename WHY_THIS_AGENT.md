# Why use Company Agents?

A bike shop can take rental requests. An electrician can collect details for a quote. A restaurant can answer questions about seating.

In each case, **the customer’s AI agent** contacts your business. **Your company agent** answers using information you approve or passes the request to your team. **Your coding agent** helps you set this up.

You can [try Company Agents on your computer](README.md#set-up-your-business) without a paid AI account. The software is free and open source under the [Apache License 2.0](LICENSE). You choose where to host it and which services to pay for.

## A restaurant example

Imagine you run a pizzeria in Milan called Example Pizza.

**A customer who knows your name** might ask about your restaurant.

> Can you check if Example Pizza in Milan has a table for four this Saturday at 8:30 pm? We'll have a stroller, so we need to sit on the ground floor. Don't book anything yet.

**A customer who is still choosing** might start with a different question.

> Find me a pizzeria near Porta Romana in Milan with a ground-floor table for four this Saturday at 8:30 pm.

### How does the customer’s AI agent find you?

The customer’s AI agent looks up Example Pizza or searches for places nearby. Your website tells it how to reach your company agent.

If the two agents can exchange messages, **the customer can start with just a name or a request**. The customer doesn't need to install anything for your restaurant.

If the customer’s AI agent can't find your website, the customer can share a link. An AI agent that can only read pages still can't send a request.

### What happens next?

Your booking page shows available times. Only your team knows which tables are on the ground floor.

1. **The customer’s AI agent** asks about a ground-floor table.
2. **Your company agent** sends back the exact question for the customer to approve. When it gets confirmation, it saves the question in your team's inbox and returns a private receipt.
3. **Your team** checks the seating plan and replies, “We have a table upstairs at 8:30 or one on the ground floor at 9.”
4. **The customer’s AI agent** uses the receipt to check for a reply. It asks the customer, “They can seat you on the ground floor at 9. Would that work for you?”

The customer gets an answer in the same conversation. You keep your booking system. **No table has been reserved.**

Keep the receipt private. Anyone who has it can read the reply.

### Can it confirm a booking automatically?

That takes a [connection to your booking system](docs/connections.md). The [rental demo](https://companyagents.org/#examples) shows a simulated example. After the customer says yes, the rental system creates an order and sends back the order number. Your team can start by answering requests and add this step later.

## Do I need this if I already have a form or a chat service?

If your form collects the right details and customers get an answer easily, you may have everything you need. Services like [Fin](https://fin.ai/integrations/connectors/personal-agents) already let a customer’s AI agent reach your team.

With Company Agents, you run the service on your own server. You decide what to ask for. If you run a bike shop, you could tell your coding agent, “Ask customers where they want to pick up the bike.”

## What if I already use MCP?

MCP stands for Model Context Protocol. It lets an AI agent use a tool, such as a booking system. If your customers can already get what they need through that tool, keep it.

Company Agents checks for missing details and lets customers change a request before they approve it. A customer’s AI agent can send it to staff or complete an approved action in your existing system. It can then check the result.

<details>
<summary>How agents connect and when setup is needed</summary>

Some apps, like [Claude Code](https://code.claude.com/docs/en/mcp), let you add an MCP server in advance. Other apps can handle the connection. [ChatGPT's restaurant beta](https://developers.openai.com/plugins/guides/restaurant-reservation-conversion-spec) uses partner listings and MCP servers. [Shopify](https://shopify.dev/docs/agents/get-started/build-a-cart) shows how to find a store's MCP server through its website.

A compatible customer’s AI agent can follow a small link on your website, look up your Agent Card or find your services in a [public catalog](docs/hosting.md#publish-the-public-documents). It can contact your company agent in three ways.

- [A2A](https://a2a-protocol.org/latest/topics/agent-discovery/) sends a message directly.
- [WebMCP](https://developer.chrome.com/docs/ai/webmcp) uses a compatible browser.
- [Poppy](https://personalagentprotocol.org/docs/1.0/spec) requires the customer’s AI agent to sign requests.

The [MCP server](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) included with Company Agents works with trusted apps on the same machine.

See [how agents connect](docs/protocols.md) for examples and limits.

</details>

## Where should I start?

Pick one question your team gets often. Try it with an AI agent your customers use. Can it find your business, ask the question and bring back the right answer? Did it save time for the customer and your team?

[Set up your business](README.md#set-up-your-business)
