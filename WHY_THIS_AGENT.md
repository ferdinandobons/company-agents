# Why use Company Agent?

Use Company Agent when you want customers to reach your team through their own AI assistants and you want to run the service on your own domain. You decide what the agent can answer, which details it should collect and when staff need to step in.

## What happens on a first visit?

> Ask the pizzeria at `pizza.example` for a table for four at 8:30. We'll have a stroller. Can we sit on the ground floor?

Keep your booking system for routine reservations. If it cannot answer the seating question, you can publish a service for special requests. Staff could reply that the ground floor is available only after 9. The customer's assistant can check back for that answer and ask whether the later time works.

**The customer can skip setting up a connection to this pizzeria.** A compatible assistant can find the [A2A Agent Card](https://a2a-protocol.org/latest/topics/agent-discovery/) on the restaurant's website and send a message directly over HTTPS. It needs permission to do both. A browser that only reads pages may get stuck.

Finding *a* pizzeria in Milan still depends on search or a directory. Other ways to contact a known business include [WebMCP](https://developer.chrome.com/docs/ai/webmcp) in a compatible browser and [Poppy](https://personalagentprotocol.org/docs/1.0/spec) for assistants that can sign requests.

## Who decides what?

**The personal AI agent works for the customer.** It can use private preferences to evaluate an offer and share only the details the customer authorizes.

**The business AI agent works for you.** It answers from approved information and checks incoming requests. An optional model can interpret questions and extract details. Structured requests work without a model.

Your **coding assistant** helps you [install and update the service](SETUP.md). It plays no part in the customer's visit.

## What if I already have an MCP server?

The Model Context Protocol (MCP) lets an assistant [list and call tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) on a server it can reach. A single tool can handle a whole booking.

In [Claude Code](https://code.claude.com/docs/en/mcp), someone may need to add the server first. Other apps can handle that step. [ChatGPT's restaurant beta](https://developers.openai.com/plugins/guides/restaurant-reservation-conversion-spec) uses approved partners' listings and MCP servers. [Shopify](https://shopify.dev/docs/agents/get-started/build-a-cart) shows how a client can find a merchant's MCP server from its domain.

Keep your current setup if customers can already get the right outcome. If you're starting from a protocol alone, someone still has to build the service behind each tool. Company Agent includes field checks, request previews, a staff inbox and a way to retrieve replies. You choose which services to publish across [supported channels](docs/protocols.md).

Company Agent's own MCP server runs locally for trusted clients. Remote assistants that speak only MCP cannot use it directly.

## What happens after a customer sends a request?

Consider a rental shop. The customer needs two projectors for January 12–14 and wants to keep a $300 budget private.

1. The personal agent sends only the item, quantity and dates. Keeping the budget private depends on that assistant.
2. Company Agent returns a preview. The assistant should show it to the customer before sending a separate confirmation.
3. Company Agent saves the request in the team inbox. The assistant gets a private receipt and must check back for the reply. Anyone with the receipt can read it.
4. Staff offer January 13–15 for $280. The price fits, but the dates changed. The customer still has a decision to make.

**The receipt proves only that the request was saved.** Reserving equipment requires a separate staff decision or a [connection to the inventory system](docs/connections.md).

## Is it worth running?

A form may already collect everything staff need. A help desk like [Fin](https://fin.ai/integrations/connectors/personal-agents) may already let personal agents reach your team. Another inbox could add work.

Try one frequent request. Check whether customers get an accurate reply with less effort, including the time your team spends maintaining the server and answering requests.

[Set up your business](README.md#set-up-your-business)
