# Why use Company Agents?

## Websites are dead.

Your customer’s AI can ask. Your company agent can get it done.

“Move my delivery to Friday afternoon. If it costs extra, ask me first.”

Your customer has already told their AI agent what they need. Why send them to a tracking page to say it again? Even a chatbot on that page needs the customer to visit first.

In this example, your company agent checks times and fees through a custom connection to your delivery system. Once your business verifies the customer and the customer confirms the new time, your system saves the change. The confirmation comes back in the same chat.

Our bet is that people will skip more of the forms and menus on the web as their AI agents take on everyday tasks. Your website still serves visitors. It also tells compatible agents how to reach your business directly.

What would your customers ask for? With Company Agents you can define a service around that request, decide who approves it and make it available to different compatible AI agents. You run the free, open-source software on your own server. You don’t need a Company Agents account or subscription.

## Our mission and vision

We want it to be as natural for a business to have a company AI agent as it is to have a website. People choose their own AI agent. Businesses choose how to serve them.

Our goal is to make it easy to offer the services you already provide, one at a time. You can keep your website, your team and the software you use today.

## Who decides?

**Your coding agent** helps you connect and test one service. You approve what goes live. **Your company agent** then talks to **the customer’s AI agent**. A customer can change a detail before confirming.

Imagine you run a print shop. A customer wants two blue labels, then changes the quantity to three. Your company agent checks stock and gets the €3 total from [your connected software](docs/connections.md). Once the customer confirms, it places the order automatically. Your system applies your rules and returns an order number. The customer sees it in the same chat.

Live orders take a custom connection. You can also start with information you approve or a request for staff.

### What stays in my software?

Your systems still decide who can see an invoice, what an item costs and whether it can be returned. For example, your checkout could flag a sale item as nonreturnable when it sends a price. The customer’s AI agent could then ask, “These are €20 cheaper, but you can’t return them. Still want them?” You choose which details to share and which actions to allow.

### When does my team step in?

You might want a person to price a custom shape. If you enable the [built-in inbox](README.md#collect-a-request-in-your-inbox), the customer can approve a question for your team. Their AI agent uses a private receipt to get the reply. Asking for a quote does not place an order.

You can [try Company Agents on your computer](README.md#set-up-your-business) without a paid AI model. The [Apache License 2.0](LICENSE) lets you use, change and share the software. Hosting, AI services and custom connections may cost money.

## A restaurant example

Imagine you run a pizzeria in Milan called Example Pizza. You want staff to check unusual seating requests.

**A customer who knows your name** might ask about your restaurant.

> Can you check if Example Pizza in Milan has a table for four this Saturday at 8:30 pm? We'll have a stroller, so we need to sit on the ground floor. Don't book anything yet.

**A customer who is still choosing** might start with a different question.

> Find me a pizzeria near Porta Romana in Milan with a ground-floor table for four this Saturday at 8:30 pm.

### How does the customer’s AI agent find you?

The customer’s AI agent looks up Example Pizza or searches for places nearby. Your website tells it how to reach your company agent.

If the customer’s AI agent can find your site and contact your company agent, **the customer can start with just a name or a request**. The customer doesn't need a separate plugin for your restaurant.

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

Yes, with a [custom connection to your booking system](docs/connections.md). If the customer confirms the ground-floor table for four at 9 pm, your system checks availability again. If the table is still free, it saves the booking and returns a confirmation number. The customer sees the same number in the original chat.

## Do I need this if I already have a form or a chat service?

If your form collects the right details and customers get an answer easily, you may have everything you need. Services like [Fin](https://fin.ai/integrations/connectors/personal-agents) already let a customer’s AI agent reach your team.

With Company Agents, you run the service on your own server. You decide what to ask for. If you run a bike shop, you could tell your coding agent, “Ask customers where they want to pick up the bike.”

## What if I already use MCP?

MCP stands for Model Context Protocol. It lets an AI agent use a tool, such as a booking system. If your customers can already get what they need through that tool, keep it.

Company Agents brings the steps around the tool together. Your company agent asks for missing details, handles corrections and waits for confirmation. It then sends the request to your team or calls an operation you connected. The customer’s AI agent can check the result later.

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
