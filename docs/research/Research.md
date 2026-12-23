# How businesses could work with other AI agents

Product research · 22 December 2026 · International scope

**A customer should be able to ask a business for an outcome without knowing how it organizes its work.** For the business, that means having one agent on its own domain that can represent every service it chooses to offer.

A person can speak to their own assistant in any language it understands. The two agents exchange text and structured data. The company controls its tools, policies, and records. It can replace the model or move the installation without abandoning open cases.

## 01 · The product in one request

> “I need six of the twelve kits for Thursday. Could I pick those up on Wednesday, have the rest delivered as planned, and keep a single invoice? Check with me before changing anything.”

The customer has a single problem. The supplier has at least four questions to answer.

| Who knows | What must be established |
| --- | --- |
| Sales | Does this customer have authority to change this particular order? What do the original terms allow? |
| Warehouse | Can six kits be made available at a named collection point by the requested date? |
| Logistics | Can the other six keep the agreed delivery date, and what would the change cost? |
| Billing | Is a single invoice possible under these terms? Who can approve an exception? |

The supplier’s agent can ask for one missing detail, check all four answers, and offer a plan. The customer should see the exact dates, location, total cost, expiry time, and whether the stock is held. The original delivery remains in place until the customer approves.

If no safe way to change the order exists, the agent can ask a staff member for a decision. The business keeps one case open. An accepted request, an approved proposal, and a verified change are three different events.

### What the business installs

A self-hosted application that can run with a local model from the first release. The company configures its own domain, tools, authorizations, and exceptions. Specialist agents are optional internal resources. Outside agents always deal with the same business representative.

A single identity can serve many groups. A visitor might read collection hours. An authorized buyer can propose a change to an order. A supplier might request a delivery window. Each sees only the services and records they have permission to use.

### What would make this valuable

[The Muse Network announcement](https://about.fb.com/news/2026/12/muse-network-connect-your-muses-and-get-more-done-together/) illustrates coordination between personal assistants. The extra challenge for a business is taking responsibility for an operational result. Existing products already cover important parts of this. Meta reported more than one million businesses using a [Business Agent on WhatsApp and Messenger](https://about.fb.com/news/2026/06/meta-business-agent/) in June. [Fin](https://fin.ai/integrations/connectors/personal-agents) connects personal agents to a support inbox. [Datalayer](https://github.com/datalayer/agent-runtimes/blob/main/agent_runtimes/poppy/company.py#L5-L28) publishes code for a company endpoint. [Poppy](https://muse.ai/blog/poppy-personal-agent-protocol) already defines a way for a personal agent to reach a business.

The test is whether a company can make a second service available under the same identity, retain control of its records, and resolve exceptions with less work. The [critical review](Challenges.md) considers how that proposition could fail. The [field plan](Pilot.md) separates technical success from actual demand.

### Decisions and open questions

The project uses English and serves businesses in any country. Businesses would install and configure the open-source software without an account with us. Any installation or support we provide is paid separately. A hosted service remains an option to evaluate later.

The first market, particular connector, service pricing and deployment package were open questions at the time of this study. The following chapters present evidence and proposals. No production service has been released.

## 02 · How much demand is there?

As of 22 December 2026, some customers already send personal agents to businesses. How often can an organization complete a request this way? The studies measure different stages, from interest to contact to completion. Their estimates cannot be pooled.

| Source | Finding | Limits |
| --- | --- | --- |
| [Lorikeet, 30 September–8 October](https://www.lorikeetcx.ai/content/the-agent-economy/read) | Of 1,966 US consumers, 66.4% expressed interest and 13.9% reported delegating a task in the past year. When asked what the AI actually did, 6.3% of all respondents reported direct contact with a business. | Self-reported experience. Some 97% had already used AI. Lorikeet treats the result as an upper bound. |
| [Fin, November](https://fin.ai/blog/personal-agents-are-here) | Fin attributed roughly 0.05% of observed support conversations on US websites to personal agents. | A vendor estimate across support channels on websites. The share using Poppy is unknown. |
| [Cresta, 4 December](https://cresta.com/blog/the-customer-is-always-right-the-customer-is-also-increasingly-ai) | Across about 5.7 million chats and calls over four weeks, Cresta estimated that personal assistants initiated at least 0.80% of chats and 0.08% of calls. | Proprietary classification and automated sample review. The apparent 49–52% completion rate came from observable conversations. Researchers lacked confirmation from business systems. |
| [Invoca, 1 September–1 December](https://www.invoca.com/reports/the-rise-of-personal-ai-agent-calls) | About 3,800 suspected agent calls among 29 million inbound calls, or 1.3 per 10,000. | Invoca customers only. A call can occur without any digital exchange between agents. |
| [Microsoft Clarity, 18–30 November](https://clarity.microsoft.com/blog/ai-agents-black-friday-cyber-monday/) | Summing five published rows across 979 e-commerce projects gives 10,251 sessions with a detected purchase out of 5,124,831 sessions attributed to agents, about 0.20%. | Includes browsing, possible human intervention, Black Friday and a Muse promotion. Purchase intent per session is unknown. |
| [Alibaba, Lunar New Year 2026](https://www.alibabagroup.com/en-US/document-1971445322303406080) | Alibaba reports that Qwen helped place nearly 200 million orders with Taobao integrated. | This shows the reach of built-in distribution. How much work the agent did and whether other clients could do it remain unclear. |

**Existing relationships are worth testing first.** Among travel and hospitality companies in Cresta’s sample, changes to existing reservations averaged 60% of agent chats and 52% of agent calls. The customer already knew whom to contact. That pattern is worth testing across industries. Phone data provide context only. Customers speak to their personal assistant, which exchanges text and structured data with the business agent.

### What a country sample can tell us

Italy illustrates the difference between a company using AI, having usable data and receiving delegated requests.

- [Istat, 15 December](https://www.istat.it/comunicato-stampa/imprese-e-ict-anno-2026/) found that 29.5% of businesses with at least ten workers used AI and 59.8% used digital process management tools. The survey excludes smaller businesses and leaves API availability and customer delegation unmeasured.
- [Politecnico di Milano’s OCX Observatory](https://www.osservatori.net/comunicato/omnichannel-customer-experience/customer-experience-intelligenza-artificiale/) reported that only 13% of large companies had customer data ready for analytics and AI. Small businesses may face different constraints.
- In the [Travel Innovation survey](https://www.osservatori.net/comunicato/travel-innovation/turismo-mercato-comportamenti-viaggiatori/), covering 7,590 travelers in 15 countries, 44% of Italian respondents reported using AI for travel. The survey ran in August. [Meta announced Muse for adults in the EU on 7 December](https://about.fb.com/news/2026/12/meet-muse-your-personal-ai-agent-now-in-the-eu/), fifteen days before this review.

Monthly demand for completed tasks through Poppy remains unknown. To size the paid support market, count organizations reachable through integrators, measure how many can connect a repeatable procedure, then track self-hosted deployments, support purchases and revenue per paying organization.

### What to count on a company domain

[Wix Engineering](https://www.wix.engineering/post/how-we-made-millions-of-wix-businesses-discoverable-by-ai-agents-in-a-single-day) enabled Poppy by default on custom domains. Among agents reading the file, the share calling the site’s MCP server within an hour rose from roughly 12% to over 80%. Even [Cloudflare diagnostics](https://developers.cloudflare.com/agent-readiness/features/diagnostics/) can initialize a connection and list tools without undertaking customer work. The share of diagnostics in Wix’s figures is unknown.

Measure each step separately, from domain visits and verified agents to distinct requests, customer authorization where required, confirmed outcomes and repeat use. Record the denominator at each step. Separate automated tests, invited participants and unsolicited traffic.

## 03 · How customers reach the business agent

A personal assistant can recognize a domain the customer supplies, use a service they explicitly connect, or recommend a new provider. Domain recognition comes closest to the intended experience. Explicit connections make controlled trials possible today. Recommendations often depend on platform decisions.

| Customer’s assistant | Documented access | What to test |
| --- | --- | --- |
| [Muse](https://muse.ai/blog/poppy-personal-agent-protocol) | [Sierra](https://sierra.ai/blog/releasing-poppy) says Muse looks for Poppy on sites it visits. Meta reviews verified connectors separately. | Give Muse only the domain. Test each action and approval with real accounts. [Connector rules](https://platform.muse.ai/docs) can require additional confirmation. |
| [Claude](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) | Users can add a remote MCP connector subject to account settings. [Claude Duet](https://support.claude.com/en/articles/17631495-get-started-with-claude-duet) still lists restrictions for plans billed in the EEA. | Use Claude for an explicit connection. Test automatic discovery independently. |
| [ChatGPT and dots](https://help.openai.com/it-it/articles/20001530-getting-started-with-your-dot) | They share plugins and apps. Eligible adults on Plus and Pro in the EEA can use dots. [MCP testing](https://developers.openai.com/plugins/deploy/connect-chatgpt) and [public review](https://developers.openai.com/plugins/deploy/app-review) follow separate paths. | Use an eligible account. [Directory rules](https://developers.openai.com/plugins/plugin-guidelines) exclude unofficial pass-through connectors and restrict commerce to physical goods. |
| [Gemini Apps](https://support.google.com/gemini/answer/17209137?hl=en) | Custom MCP apps currently require an adult in the US using a personal account in English. [Connected Apps](https://developers.google.com/connected-apps/) has a separate publication process. | Check eligibility before recruiting testers. |
| [OpenClaw](https://docs.openclaw.ai/tools/mcp) | Users explicitly configure MCP servers. | Run repeatable tests with a partner-controlled client. Count these as invited use. |
| [Grok Bot](https://docs.grok.com/grok-bot/computer-and-apps) and [Perplexity Computer](https://www.perplexity.ai/changelog/what-we-shipped---march-13-2026) | Both support explicit remote MCP connections subject to plan and administrative settings. | Test an authorized tool. Automatic Poppy discovery remains unverified. |
| [Pickle](https://sierra.ai/blog/pickle-joins-poppy) | Sierra announced adoption in Korea, initially covering request identification. | Verify support for each extension before relying on it. |

On 21 November, [Himalayas tested Muse](https://himalayas.app/docs/muse) by supplying its domain and authorizing an account. Muse saved a job listing. The same provider’s [ChatGPT instructions](https://himalayas.app/docs/chatgpt) start by adding a plugin. A new domain needs its own test.

[Wayza](https://wayza.com/notes/poppy-muse-sign-in/) passed automated checks before it got sign-in and an MCP call working with Muse. In its test, Muse missed a reply that arrived after the waiting period. Acknowledge receipt immediately and make the outcome retrievable later.

## 04 · Which protocols do we need?

The proposed agent would represent all the services a business chooses to offer on its domain. It would run locally and could delegate work to private tools and specialists. Every interface should enforce the same rules and verify changes in the company’s systems.

| Component | Purpose | Implementation decision |
| --- | --- | --- |
| [Personal Agent Protocol, or Poppy](https://personalagentprotocol.org/docs/1.0/spec) | `/.well-known/poppy.json` declares the organization, access and channels, including a company agent, website, MCP and OpenAPI. The [changelog](https://personalagentprotocol.org/docs/changelog) lists 1.0 as published and 1.1 as a draft. | Start with discovery, verified sessions, conversations and tools. Limit anonymous access to public information. |
| [OAuth and the Poppy profile](https://personalagentprotocol.org/docs/1.0/guides) | A signed agent session identifies the caller. Customer authorization grants access to account data. | Use company sign-in for private data. Check whether the existing identity provider meets the profile or needs federation. Use maintained components. |
| [Operations v3](https://personalagentprotocol.org/docs/1.0/extensions/operations) | Approval covers one revision of specific terms with an ID and expiry. The company must prevent duplicate execution. | Use it when both sides support the version. Otherwise require authenticated confirmation with the company or stop. Do the same when direct proof of approval is required. |
| [MCP](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) and HTTP APIs | Tools define inputs and outputs. The [July release](https://blog.modelcontextprotocol.io/posts/2026-07-28/) treats long-running tasks as an extension. | Expose the same functions through remote MCP and existing software. Negotiate versions. Ordinary MCP clients need separate handling for Poppy sessions. |
| [A2A 1.x](https://a2a-protocol.org/v1.0.0/specification/) | Agent Cards describe agents that can exchange tasks, updates and results. | Add it when delegating to an independent service. Local roles can use functions and permissions. |
| [UCP](https://ucp.dev/documentation/announcements/), [ACP](https://github.com/agentic-commerce-protocol/agentic-commerce-protocol) and [AP2](https://ap2-protocol.org/ap2/specification/) | Commerce capabilities, purchase flows and payment mandates respectively. UCP work includes local services and B2B procurement. | Defer payments. If needed, use one approval path per purchase. The [Poppy UCP extension](https://personalagentprotocol.org/docs/1.0/extensions/ucp) leaves checkout to UCP. |
| [WebMCP](https://developer.chrome.com/docs/modern-web-guidance/guides/webmcp/webmcp) and [NLWeb](https://github.com/nlweb-ai/NLWeb) | Browser tools and web content queries. Chrome describes WebMCP as experimental. | Optional website access. The business agent should also work with the browser closed. |
| [RFC 9727](https://www.rfc-editor.org/rfc/rfc9727.html) and [IETF DAWN](https://datatracker.ietf.org/wg/dawn/about/) | API catalogs and work on finding named resources. DAWN excludes open-ended search and ranking. | Leave provider selection to customers and their assistants. |

### Learn from requests that could not be completed

[Poppy section 9](https://personalagentprotocol.org/docs/1.0/spec) lets companies publish instructions, exclusions and alternatives, and collect optional feedback on unsupported tasks. An assistant might report that a customer could change a date but could find no way to change the location. Omit personal details and identifiers. Compare reports with repeat support contacts. Ask the process owner to distinguish missing permission, unclear instructions and an unavailable service. Excluded tasks should stay out of feedback. Silence is inconclusive, and feedback grants no authority to act.

### What the business still owns

- **Meaning.** A requested change could require notice, a revised agreement or an in-person visit. The process owner defines the rules.
- **Continuity.** [Poppy section 8.2](https://personalagentprotocol.org/docs/1.0/spec) binds a conversation to a client, user ID and any linked account. Another assistant needs fresh authorization to retrieve the case. Its number alone grants no access.
- **Delayed results.** The [Poppy roadmap](https://personalagentprotocol.org/docs/introduction) lists out-of-session notifications, attachments and directly verifiable approvals as open work. [ChatGPT MCP Events](https://developers.openai.com/plugins/build/mcp-events) supports subscriptions in eligible contexts. Always offer status lookup. Send email or messages only with permission.
- **Execution.** [Google Actions Center](https://developers.google.com/actions-center/verticals/local-services/e2e/integration-steps/implement-booking-server) can return HTTP 200 for a business error. Read the response and verify the resulting record. [Stripe](https://docs.stripe.com/agentic-commerce/sellers/use-cases/booking) leaves bookings, changes, cancellations and reconciliation to the business.

### When to propose an extension

Publish examples of case status, evidence of completion and reasons for refusal. Propose an extension through an existing standards body once two independent implementations encounter the same unresolved gap. Other vendors should be able to run the test cases independently.

Distribution has separate requirements. [Google](https://developers.google.com/merchant/ucp/guides/overview) requires approval and supports a subset of UCP. [ChatGPT Get Quote](https://developers.openai.com/plugins/guides/local-services-request-quote-conversion-spec) requires approved partners and a quote interface. [Restaurant reservations](https://developers.openai.com/plugins/guides/restaurant-reservation-conversion-spec) follow another contract. Record client, region, operation, version, access method and last test date for every compatibility claim.

## 05 · What could a company use instead?

The strongest competitor may already hold the company’s data. A software provider can add a way for personal assistants to reach its customers without asking anyone to install another application. The comparison below draws on published code, documentation and vendor claims as of 22 December 2026. We did not test commercial deployments.

Our proposal gives a business **one agent on its own domain**, covering every function it chooses to enable. Customers can ask about an order, change a booking or follow up on a repair through the same contact. The agent exchanges text and structured data over existing protocols. The case for installing it depends on what happens when a request crosses systems or needs a decision from staff.

### Software we could build on

| Project | What it already does | Implication for the project |
| --- | --- | --- |
| [Datalayer Agent Runtimes](https://github.com/datalayer/agent-runtimes/blob/main/agent_runtimes/poppy/company.py#L5-L28) | Its [BSD 3-Clause code](https://github.com/datalayer/agent-runtimes/blob/main/LICENSE) implements the company side of Poppy locally and as a hosted service, connects an agent over A2A and handles operations. The [local code path reviewed](https://github.com/datalayer/agent-runtimes/blob/main/agent_runtimes/poppy/company.py#L704-L730) accepts only the `agent` interface for this feature. | Test its [SDK](https://github.com/datalayer/personal-agent-protocol), [sample company](https://personal-agent-protocol.datalayer.tech/guides/company/) and [runtime examples](https://github.com/datalayer/agent-runtimes/tree/main/examples/personal-agent-protocol) first. Measure installation effort, recovery after interruption and the work of connecting a business system. |
| [Omnia](https://omnia.altairalabs.ai/how-to/agents/publish-poppy-discovery/) | Manages agents on Kubernetes and publishes company agents under one domain. Its [licensing guide](https://omnia.altairalabs.ai/explanation/platform/licensing/) distinguishes Core and commercial terms. | Compare the effort required for a small team to run a deployment without Kubernetes. |
| [Agno AgentOS](https://docs.agno.com/agent-os/introduction), [Langflow](https://docs.langflow.org/a2a-server) and [ContextForge](https://ibm.github.io/mcp-context-forge/latest/) | They provide multi-agent execution, publishing workflows over A2A and aggregation of tools and services, respectively. | A company could reuse these capabilities behind its agent. Another agent editor would duplicate work. |
| [NAVISTRI](https://wordpress.org/plugins/navistri-pap/) and [Allowfy](https://wordpress.org/plugins/allowfy-for-woocommerce/) | NAVISTRI supports read-only Poppy access for WooCommerce. Allowfy also accepts cancellation and return requests through a remote service, with a fee for live use. | Store plugins already cover basic access. We should test whether companies value running authorized changes on their own systems too. |
| [Chatwoot](https://www.chatwoot.com/features/chatbots) | Connects external bots and staff to a shared inbox across channels through APIs and notifications. | Send exceptions to the inbox staff already monitor. |

### Commercial products and built-in features

| Alternative | What the evidence supports |
| --- | --- |
| [Fin](https://fin.ai/integrations/connectors/personal-agents) and [Intercom](https://www.intercom.com/help/en/articles/14077835-procedures-vs-tasks-vs-workflows) | Fin offers a discovery file on the company domain, a dedicated channel and handoff to staff. Intercom supports procedures, conditions and integrations. For existing customers, benchmark against that setup with the features enabled. |
| [Sierra](https://sierra.ai/product/personal-agents) and [Decagon](https://decagon.ai/blog/hertz-opens-a-direct-line-to-muse-with-decagons-personal-agent-gateway) | Sierra sells company agents that deal with customers and their assistants. Hertz and Decagon announced a **pilot** for changing and extending rentals through Muse. We could not verify how many changes customers completed. |
| [Switchy](https://switchy.build/) | The business supplies facts and decides what its agent may do over Poppy and MCP. The [US dollar price list](https://switchy.build/pricing) includes 25 resolved conversations a month free, then $0.50 each on the usage plan. Silence for 24 hours after a reply can count as resolution if staff never joined. Integrations with operational systems are on the roadmap. |
| [Wayza](https://wayza.com/for/business/), [ServiceFront](https://servicefront.ai/) and [Salespeak](https://salespeak.ai/agent-interaction-platform/) | These products cover a shared address for people and assistants, service requests and business-to-business inquiries. Salespeak lists the ability to take action as future work. |
| [Lorikeet](https://www.lorikeetcx.ai/blog/personal-agent-protocol) and [Cognigy](https://docs.cognigy.com/ai/agents/deploy/endpoint-reference/personal-agent-protocol) | Lorikeet announced support while Poppy was a draft. Its [Start plan](https://www.lorikeetcx.ai/pricing) for the full platform costs $2,100 a month billed annually, plus a fee per resolved ticket. Cognigy labels its Poppy channel experimental and excludes extensions, tasks and live handoff. |
| [Wix](https://www.wix.engineering/post/how-we-made-millions-of-wix-businesses-discoverable-by-ai-agents-in-a-single-day), [Shopify](https://community.shopify.dev/t/how-will-personal-agent-protocol-sessions-surface-to-apps/38467/3) and [WooCommerce](https://developer.woocommerce.com/2026/12/17/woocommerce-11-4-release-notes/) | Wix exposes public data through Poppy and MCP. Its [booking flow](https://support.wix.com/en/article/wix-bookings-booking-through-ai-agents) for eligible services is separate. Shopify’s discovery file points to UCP. WooCommerce 11.4 supports UCP catalog access, cart management and checkout initiation. Customers confirm and pay at the store. |
| [Meta](https://about.fb.com/news/2026/06/meta-business-agent/) and [OpenAI](https://openai.com/index/introducing-businesses-chatgpt/) | Both reach customers in their own apps. The ChatGPT beta lets eligible businesses manage their presence and answer questions in a dedicated conversation. Connections to individual business systems still need verification. |
| [Google Business Agent](https://support.google.com/merchants/answer/16410382?hl=en) | Represents a brand on Google Search and answers product questions using merchant information. Check separately which operations an external assistant can perform. |
| [Microsoft Copilot Studio](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agents-experience/publication-channels-mcp-agent-to-agent) and [Salesforce Agentforce](https://developer.salesforce.com/docs/platform/hosted-mcp-servers/guide/agentforce.html) | Microsoft documents preview MCP and A2A channels with Microsoft Entra identity and user controls. Salesforce can expose eligible agents built with its new editor as MCP tools. Its [Poppy gateway](https://www.salesforce.com/blog/personal-agent-protocol-gateway/) is a custom prototype. |
| [Prismatic](https://prismatic.io/platform/mcp-for-ai-agents/), [Descope](https://docs.descope.com/agentic-identity-hub/agent-login/personal-agent-protocol) and [Clerk](https://clerk.com/docs/guides/ai/personal-agent-protocol) | Software vendors can already buy MCP integrations, identity services and access controls. Evaluate these components individually. |
| [BPilot](https://www.bpilot.it/) and [DNAFactory](https://www.dnafactory.it/intelligenza-artificiale/sviluppo-agenti-ai) | In Italy, BPilot connects business software to ChatGPT and Claude. DNAFactory builds agents and MCP servers for business systems. Poppy access for end customers and interest in distributing this project remain unverified. |

**The question that could end the project** is what the company saves when its current software already handles delegation, exceptions and continuity across tools. If local model choice is the only gain and the business places little value on it, contributing to an existing project may make more sense.

## 06 · How one agent can work across departments

### What the business controls

An individual professional might set up all the rules. A larger business might let each department maintain its own operations. Both can publish a single identity on a domain they control. A customer never has to guess which team owns the next step.

| The business decides | The software should show |
| --- | --- |
| Which capabilities to offer | What a visitor, a customer, a supplier, or another authorized party can discover and request. |
| Where the facts live | The source, age, and scope of each answer. A brochure can explain pricing. An approved pricing system quotes a specific order. |
| What each capability can do | Read, prepare a proposal, request a staff decision, or perform a change after approval. |
| How to handle exceptions | An accountable owner, a deadline, and the next step if the usual route fails. |
| Which model to use | Local model settings, any allowed remote providers, data boundaries, budgets, and test results. |
| What can be switched off | Individual tools and writes can be stopped while existing cases remain available to authorized users. |

### <span id="capabilities">An ordinary question and an unusual request</span>

For a structured request such as “When does the warehouse close?”, the agent can return approved hours through an existing tool. MCP can describe and expose that tool. Its implementation and the company’s rules determine what it returns.

For “I need these kits in time for a trade show, but I can collect some myself,” the business model can identify the constraints, clarify which items matter, and try a different combination of tools. If a carrier cannot split a shipment, collecting six kits from another branch may still work. The company decides whether to offer that option. The model cannot create availability, waive a fee, or approve its own proposal.

An unlisted request is a useful test. The agent can find the nearest supported operation, ask about a material ambiguity, or open a case for staff if authorized. It must distinguish an unsupported action from one awaiting a decision. A customer can still get a useful answer even when no automatic action fits.

### A small test of the general design

Consider a bike supplier adding repairs to its existing sales operation. Both areas can share the company identity, authorization checks, case history, and receipts. Repairs need new details such as serial numbers, warranty rules, workshop capacity, and a technician’s decision. Those belong in the new capability. If adding repairs forces existing customers to find another agent, create a second account, or learn a new case system, the design has failed its first test.

**One agent does not require one model call for everything.** Inside the company, a warehouse tool can check quantities, a pricing service can calculate charges, an existing departmental agent can answer specialist questions, and a person can make an exception. [Sierra’s account of departmental handoffs](https://sierra.ai/blog/ship-the-experience-not-the-org-chart) illustrates the risk of splitting responsibility for the whole request.

### <span id="scheduling">Scheduling as one capability</span>

“Offer me an earlier appointment, but keep Saturday until I agree.” The business has to distinguish a free time from a reservation. [Google Calendar FreeBusy](https://developers.google.com/workspace/calendar/api/v3/reference/freebusy/query) reports busy intervals. A hold needs a separate guarantee, such as a [Cal.com slot reservation](https://cal.com/docs/api-reference/v2/slots/reserve-a-slot). If the only available operations are cancellation followed by a separate creation, preserve the original booking and seek a safe path with staff.

[Cal.com](https://cal.com/mcp) already advertises scheduling through agents. In one regional market, [Cutapp](https://www.cutapp.it/servizi/xcutai/) offers automated bookings and [Calendix](https://calendix.it/lista-d-attesa) offers waitlist recovery. These vendor descriptions illustrate why a calendar feature alone would be a weak reason to install the whole product. A customer moving from Saturday to Friday may value the service even if the business leaves Saturday empty. Measure net completed work before counting added revenue.

### A self-service first run

1. **Try the local example.** Start with fictitious records and a local model. Preview the capabilities of a visitor, an authorized buyer, and a staff member.
2. **Connect one source.** Show which records can be read, which changes are safe, and what the software cannot verify. Keep the existing system authoritative. A standalone module can own a record only if the business chooses it as the single source for that record.
3. **Test a change.** Compare a proposed action with the source record. Try stale terms, two concurrent requests, and a revoked permission. Check that the original record survives a failed change.
4. **Publish deliberately.** Connect the company domain and enable only the capabilities the owner has reviewed. Require an authenticated path for private records. Keep an export and test recovery.

In daily use staff should see which cases need attention, why they stopped, and what a person can do next. If the company already has a queue for that work, send the case there. The owner needs a way to see unresolved changes, cost, failures, and the last successful verification.

## 07 · From request to verified result

### One identity across interfaces

The simplest proposed deployment is a single application with an HTTPS entry point, a durable database, a worker for delayed tasks, and an administrative view. A business can use multiple protocol routes on its domain. They all represent the same business, use the same permission checks, and read the same case records.

1. **Receive the request.** Text goes to the business agent. Structured calls can reach the same operation through MCP or a supported API. An outside assistant needs no knowledge of the company’s internal tools.
2. **Establish authority.** Identify the calling program, the party it represents, the particular record, and the requested action. Recheck access after any pause. Preserve private preferences on the customer’s side when they need not be shared.
3. **Interpret and plan.** For open requests, the model can ask for missing details and compare feasible plans. For structured requests, a direct tool may suffice. A policy check applies to each action even when the model is bypassed.
4. **Keep a case.** Save the relevant facts, source references, current plan, revision, owner, deadlines, and decisions. Keep private conversation content separate from the record that a newly authorized assistant could retrieve.
5. **Execute through the system of record.** Check versions, approval, and availability again. Use a downstream request identifier where supported. Read back the business result. If several systems are involved, record what succeeded and stop on an unresolved discrepancy.
6. **Return a result.** Say what changed, what remains open, any cost, and who needs to act next. Staff should receive the same case reference and the facts they need to decide.

### What the other agent should hear

| Situation | Example reply | Business rule |
| --- | --- | --- |
| A detail is missing | “Which pickup location works for you?” | Ask only for information that matters to the next decision. |
| A proposal is ready | “We can hold six kits until 16:00 local time. No additional charge.” | Include the date, time zone, currency, expiry, and whether the hold is real. |
| Terms changed | “The fee has changed. Please review the updated offer.” | Invalidate the previous approval. |
| A person must decide | “Billing is reviewing the invoice request. The order is unchanged.” | Track a responsible person and a review deadline. |
| The connection was lost after a write | “We’re checking whether the change went through.” | Query the source before retrying. Prevent duplicates after restart. |
| Only part of the change succeeded | “Pickup is recorded. Delivery needs review.” | Stop further writes and resolve the discrepancy with an authorized operator. |
| The source confirms the result | “Six kits are ready for pickup. The other six will ship on the original date. One invoice will cover both.” | Give a reference and the exact verified terms. |

### A conversation, a case, and an action have different lifetimes

Closing a conversation leaves the business’s commitments in place. A case may span several conversations, tools, and staff decisions. A new assistant with fresh read permission may retrieve its status. It cannot inherit permission to approve a different change.

A duplicate delivery of the same command can reuse its recorded result. Two similar sentences from different sessions may express different intentions. When an authorized party has another open request on the same record, ask whether to continue it or start a separate one.

### International by design

Use English for project documentation, default interface text, examples, and stable field names. Keep natural-language labels separate from action identifiers. Let each business configure the languages it can serve. A personal assistant can render a reply in its user’s language without changing quantities, conditions, or consent.

A buyer in Toronto might request pickup “Wednesday afternoon” in Tokyo. Resolve the location and date, state the pickup site's time zone, quote a currency explicitly, and show the actual deadline before approval. A translated explanation must leave the approved terms intact. Which local rule applies is a business configuration decision, independent of the language in which the request arrived.

### Reuse existing work

Compare the [Datalayer SDK](https://github.com/datalayer/personal-agent-protocol) with the [official Poppy company kit](https://personalagentprotocol.org/kit/company) before building a protocol implementation. Use a maintained authorization service. Each business connector needs a reviewable description of what it can read, what it can preview without side effects, how to apply the change, how to correlate retries, and how to verify the result after an interruption.

## 08 · Control, trust, and portability

### What belongs in the self-hosted application

- **Company identity.** The [Poppy specification](https://personalagentprotocol.org/docs/1.0/spec) explains why a document on a domain cannot by itself prove a brand’s identity. Start from a verified business relationship when one exists. Show the domain during account linking. Stop if the intended counterparty is unclear.
- **Domain ownership.** The [Poppy platform guide](https://personalagentprotocol.org/docs/1.0/guides) allows services to run elsewhere. Serve the discovery document on the company’s domain. Preserve a distinct authorization issuer for each independent organization using login. A change of operator should leave the business in control of its address and its records.
- **Limited delegation.** Follow the [protocol](https://personalagentprotocol.org/docs/1.0/spec) and [OAuth security guidance](https://www.rfc-editor.org/rfc/rfc9700.html). Check the calling application, the permission granted by the account holder, access to the specific record, and the particular action. Give internal tools only the authority they need. Check access again after an interruption.
- **Approval.** [Operations §8.1](https://personalagentprotocol.org/docs/1.0/extensions/operations) relies on the personal agent’s account of the approval. If the company requires independent evidence from the person, use its own authenticated confirmation step. A proposed change must identify exactly which terms will apply.
- **Resource limits.** Limit requests, model steps, and costs by company, caller, account, and case. Cap exchanges between agents. Preserve the case when costly processing stops. See OWASP guidance on [agent security](https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html) and [tenant isolation](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html).
- **Useful records.** Retain enough information to verify decisions and outcomes. Keep credentials, access tokens, and unnecessary transcripts out of technical logs. Set permissions, deletion, retention, and backup rules. See [OWASP logging guidance](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html) and the [Italian data protection authority’s summary](https://www.garanteprivacy.it/home/principi-fondamentali-del-trattamento).
- **Exit.** Export configuration, capabilities, rules, open cases, references, and connector versions. Transfer or reissue secrets separately. Pause writes, reconcile pending actions, test the restore, and reactivate one writer. Plan for renewed authorization if the issuer changes.

### Example of a regional review

Each deployment needs a review for its own location, data flows, and type of work. For a European pilot, identify who decides how information is processed, its purpose and legal basis, what can leave the company, retention periods, and applicable agreements. The [European Data Protection Board](https://www.edpb.europa.eu/sme/learn-the-basics/data-controller-or-data-processor_en) distinguishes responsibilities by the actual decisions made. Even a self-hosted application can send data outside the organization when a remote model is enabled.

The [European Commission](https://digital-strategy.ec.europa.eu/en/faqs/transparency-obligations-under-article-50-ai-act) distinguishes system-to-system exchanges from direct interaction with people for the specific notice in Article 50(1). Check other transparency and marking provisions, scope, and exceptions in [Article 50](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-50) and [Article 2](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-2) separately. Review the project’s actual role under the [Cyber Resilience Act](https://digital-strategy.ec.europa.eu/en/policies/cra-open-source) before commercialization. For sensitive or regulated decisions, seek qualified local advice and keep authority with an appropriate person. The free software distribution alone cannot settle those questions.

## 09 · Testing the idea across industries

**The launch market remains open.** Each case tests a different reason to delegate work to the same company agent. Start each experiment with one procedure, then check whether the company can enable a second function under the same identity without changing how customers reach it.

Once a working version is available, test it on the business’s own hardware with a local model. Track installation time and staff effort separately from any paid support. A decision about offering a managed cloud service can wait for evidence of demand.

| Case | Why delegation might help | What could outweigh the benefit |
| --- | --- | --- |
| Appointment scheduling | A calendar provides a clear way to verify the result. A customer may want an earlier slot while keeping the original appointment until the new one is secure. | [Wix Bookings](https://support.wix.com/en/article/wix-bookings-booking-through-ai-agents) already supports compatible assistants. [Wix’s Universal Scheduling Protocol](https://github.com/wix/universal-scheduling-protocol) proposes a scheduling extension. Travel providers already have industry specifications such as [OCTO](https://docs.octo.travel/getting-started/endpoints-and-capabilities). |
| Rental changes | The customer knows the supplier. A change involves availability, current rates, a spending limit and possible exceptions. | Frequency is unknown. Some contracts require an in-person visit. One incorrect charge could erase the savings on many requests. |
| Returns for repair | A reseller already has the serial number and fault details. The distributor reviews the case and supplies instructions later. Both parties can repeat the process. | A portal or an existing API could be quicker. Saving work for one party could add work for the other. |
| Service estimates | An assistant can gather the information a provider needs to price a job. | A good page or calculator may answer the initial question. The test is whether the agent improves follow-through, handles exceptions and delivers a result. |

### Rental changes and the limits of automation

Italian providers illustrate the range of rules a company might set. [Alayan](https://alayanrentals.com/it/faq/) checks availability and current rates for an extension. [Bike & Hike](https://www.bikeandhike.it/it/faq/) asks for advance notice and checks availability. [Bici & Baci](https://bicibaci.com/faq/) asks customers to contact the shop that supplied the bike. [CFadda](https://www.cfadda.com/faq-noleggio-attrezzi) and [Leroy Merlin](https://www.leroymerlin.it/servizi/noleggio/noleggio-attrezzature.html) require a store visit. We selected these examples for the differences in their procedures. They reveal little about how common any rule is.

The [Booqable v4 API documentation on order price recalculations](https://developers.booqable.com/) explains why changing rental dates leaves the total unchanged. The system preserves manual price adjustments. It also flags shortages. A connector needs a reliable way to quote the new price before changing the dates. Otherwise the agent should prepare the request for staff review. We have no evidence that the companies above use Booqable.

### A return that spans two businesses

Consider a distributor, three regular resellers and an integrator. Only the distributor installs the company software. Its agent accepts requests on its domain, and each reseller uses an existing assistant or ticket queue. The parties need no account with a central service run by us.

1. A reseller starts from a support ticket. Its assistant identifies the order and serial number, shows what it plans to share and asks for missing details.
2. The distributor’s agent assigns a stable reference. The case remains “Received, awaiting instructions” until staff verify the procedure and record a shipping decision in the business system.
3. The original ticket receives the reference, instructions and any deadline. A different assistant must obtain access through the reseller’s account. Permission to ship leaves warranty coverage undecided.
4. Repeat with a second distributor whose rules differ. Record which parts transfer through configuration and which require new code.

[Tokama](https://www.tokama.it/it/rma) collects product details, serial number and fault information before assessing a return. [Mach Power](https://www.machpower.it/it/rmadoa) separates return authorization from warranty coverage. These examples establish the procedures. The providers’ software choices and commercial interest remain unknown.

There are strong alternatives. [SiComputer](https://sicomputer.freshdesk.com/support/solutions/articles/5000359592-come-faccio-a-richiedere-un-rma-) describes a portal that immediately issues a reference. [Claimlane](https://support.claimlane.com/en/articles/11137150-how-does-claimlane-work-for-b2b-businesses) connects resellers and distributors. In a [vendor-published case study](https://www.claimlane.com/resources/case-studies/konges-slojd), one customer reports cutting handling time from 15 to 5 minutes per claim with a portal and business software. [Emissar](https://emissar.ai/use-cases/it-vendor-support) presents ticket creation between two organizations’ agents as a partner use case. Where an existing system already works well, measure any additional benefit against it.

### What the underlying software actually records

In the [OCA returns module for Odoo 19](https://github.com/OCA/rma/blob/19.0/rma/__manifest__.py), reviewed at version 19.0.1.2.2, [creation](https://github.com/OCA/rma/blob/19.0/rma/models/rma.py#L707-L725) assigns a reference and the [initial state](https://github.com/OCA/rma/blob/19.0/rma/models/rma.py#L167-L183) is a draft. Depending on configuration, [confirmation](https://github.com/OCA/rma/blob/19.0/rma/models/rma.py#L936-L968) can initiate a stock receipt or replacement. The [module](https://github.com/OCA/rma/blob/19.0/rma/README.rst) already supports a portal and email intake. A trial could let the company agent prepare and retrieve cases while staff retain authority to confirm, refund or replace.

The [Odoo 19 JSON-2 API](https://www.odoo.com/documentation/19.0/developer/reference/external_api.html) runs each call in a separate transaction. Combining a check and a change safely would require a single tested application method or staff intervention. Check API availability on commercial plans and review distribution terms for the AGPL-licensed OCA module. [Odoo 20’s native MCP server](https://www.odoo.com/documentation/20.0/applications/productivity/ai/mcp_server.html) already permits configured reads and writes by external clients. The version 19 module’s availability and behavior on version 20 require separate verification.

The [Italian Odoo directory](https://www.odoo.com/it_IT/partners/country/italia-106) and [Odoo Italia association](https://www.odoo-italia.org/partners?country_all=True) illustrate how to find relevant expertise. [STeSI Consulting](https://www.odoo.com/partners/stesi-consulting-2649749) describes linking support tickets and returns. Its availability and interest are unknown. The same selection criterion applies anywhere. Look for teams that can compare the agent’s result with the actual record and measure the work on both sides.

## 10 · What the business runs and pays for

The business should be able to install, configure, update, and back up the software without an account with us. It can ask us or a local provider for paid help. Deciding whether to offer a hosted service is a separate step.

| The self-hosted application should include | Services a business might pay for |
| --- | --- |
| Company identity, a local model connection, permissions, and a way to involve staff | Installation, help connecting a domain, and staff training |
| Tools for connecting business systems, approved actions, and a record of what changed | Building a specific connector, testing updates, and troubleshooting |
| Example configurations, field tests, export, and recovery | Assisted migration or recovery and support with agreed response times |

### <span id="costs">Who pays for the AI?</span>

The customer pays for their own assistant under their chosen plan. The business runs the company agent. A direct tool can return an approved fact without a second model call. An unusual request may require the company’s model to interpret a constraint or find another solution. Only text and structured data pass between the agents.

- **Local inference.** The business supplies the machine, power, and maintenance. Local inference is part of the planned first release. It must work without sending a request to an external provider.
- **Optional remote inference.** If the business chooses a model API, it pays through its own account. Set spending limits and define what happens when the budget runs out.
- **Private staff use.** A staff member might use a personal plan for their own tasks where the provider allows it. Requests from customers require an appropriate business setup.
- **Possible future hosting.** A paid operator could include an agreed quota or use a provider’s supported billing arrangement. The self-hosted application must remain usable independently.

### What an existing subscription may cover

These terms and prices were checked on 22 December 2026. Signing into an app, allowing it to use a personal plan, and claiming API credits are different steps. Check the actual balance and eligibility before budgeting.

**OpenAI.** [Sign in with ChatGPT](https://developers.openai.com/siwc/token-sharing-open-source) supports eligible apps using a person’s plan with permission. The [terms in sections 1 and 3.1](https://openai.com/policies/sign-in-with-chatgpt-terms/) require a user-controlled environment and local storage of persistent credentials. Another person’s activity cannot trigger use of the subscriber’s plan. Authorized background tasks need explicit consent. Access to this plan feature must be available without a mandatory fee to the developer.

Separately, [eligible Pro and Business subscribers](https://developers.openai.com/api/docs/guides/chatgpt-api-credits) can claim credits for a linked API organization. Pro benefits range from USD 100 to 500 monthly by tier. Business provides USD 20 or 100 per paid Standard or Premium seat respectively, subject to the workspace cap of USD 500 per month. Annual prepaid Business grants follow the annual cycle. [Plus is excluded from this offer](https://help.openai.com/en/articles/20001626-api-credits-benefit-for-eligible-chatgpt-subscriptions). Keep the organization’s API keys in its installation and review the [OpenAI Services Agreement](https://openai.com/policies/services-agreement/) before designing third-party billing.

**Anthropic.** [Sign in with Claude](https://platform.claude.com/docs/en/manage-claude/oauth-apps/sign-in-with-claude) identifies a user. It does not by itself authorize inference or billing. The [Claude Agent SDK billing guide](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan) distinguishes signed-in use from calls billed to the API. Review the [SDK terms](https://code.claude.com/docs/en/agent-sdk/overview) and, when applicable, [Claude Code conditions](https://code.claude.com/docs/en/legal-and-compliance).

[Max, Ultra, and Team credits](https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-ultra-and-team-plans) can cover eligible requests from a linked Claude Console organization. Max provides USD 100, Ultra USD 200, and Team USD 20 or 100 per Standard or Premium seat per month, with a Team cap of USD 500. Pro is excluded. [Linked billing](https://platform.claude.com/docs/en/manage-claude/oauth-apps/linked-billing) is a separate beta feature for third-party applications. Those promotional credits do not apply to that route.

Both providers describe a seven-day eligibility period for these benefits. Using credits that would otherwise expire can reduce additional spending. Buying a new subscription for a small workload may cost more than paying for the API directly.

### Estimate the cost of text requests

Suppose each case that needs AI uses 4,000 input tokens and 500 billed output tokens across all calls and retries. The published short-context standard rates for [GPT-6 Luna](https://developers.openai.com/api/docs/pricing) and [Claude Haiku 5.5](https://platform.claude.com/docs/en/about-claude/pricing) are both USD 0.10 per million input tokens and USD 0.50 per million output tokens. These example rates say nothing about whether either model handles the task well.

| Out of 1,000 cases in a month | Token charges before credits |
| --- | --- |
| Every request uses a direct tool | USD 0 |
| 200 need a model | USD 0.13 |
| All 1,000 need a model | USD 0.65 |
| All 1,000 need ten times as many tokens | USD 6.50 |

These estimates exclude tools, cache writes, hardware, taxes, support, subscriptions, and minimum purchases. Track the full cost per correct outcome. At an illustrative labor cost of EUR 24 per hour, ten minutes of staff time cost EUR 4.

<!-- inference-model -->

### How to keep the installation reachable

Make the company’s HTTPS service reachable from the internet. Keep the model and business systems on a private network. [Ollama](https://docs.ollama.com/faq), for example, listens locally by default. An [outbound tunnel](https://developers.cloudflare.com/tunnel/) can connect a private host to a public service if the company accepts the chosen provider and traffic path.

If only the model is unavailable, direct tools may still work. If the business system is offline, a separate queue may acknowledge receipt. It cannot confirm that a change succeeded. If the entire installation is on one offline machine, the public service cannot answer. Avoid silently sending data to an external model.

For an existing machine, measure the extra power used. At 40 additional watts for 720 hours at EUR 0.25 per kWh, electricity costs EUR 7.20 per month. Include any dedicated hardware and maintenance. Test startup, peak load, waiting time, failures, and recovery before promising a response time.

### Choosing a license

The license was undecided at the time of this study. Company Agents has since adopted [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0). Vendors can build on the software, offer competing services and keep their changes private. [AGPL 3.0, section 13](https://opensource.org/license/agpl-3.0) would require an operator who modifies the program to offer corresponding source to users interacting with that version over a network. It also permits paid hosting. A general ban on competing commercial use would conflict with [the Open Source Definition](https://opensource.org/osd).

Review dependency and model licenses separately. An installer can share which product they connected, how long setup took, and which actions were missing. Any such feedback should be voluntary and reviewable. Leave out credentials, customer names, and case content.

[Coolify](https://coolify.io/docs/core/selfhosted-cloud-comparison), [Chatwoot](https://www.chatwoot.com/open-source), [Langfuse](https://langfuse.com/resources/engineering/self-hosted-vs-cloud), and [Cal.com](https://cal.com/blog/cal-diy-open-source-to-closed-source) illustrate different ways of dividing software and commercial services. None establishes that businesses will pay us for hosting. Measure demand for installation and support independently.

### What paid work might be worth

These are hypothetical examples in euros, excluding taxes. They are not a price list. The self-service option has no support fee. A business still pays its own staff and infrastructure costs.

At EUR 24 per hour, four useful minutes saved per case are worth EUR 1.60. A voluntary EUR 49 monthly service needs 31 correct cases to cover the fee. Adding EUR 240 of setup work spread over a year raises the threshold to 44. If a business handles 1,000 contacts, 0.8% arrive from agents, and a quarter of those are eligible, only two cases qualify. The assumptions would imply 15,500 contacts for 31 eligible cases.

A company might already have 40 eligible cases through its staff. At the same saving, those are worth EUR 64 per month. The monthly fee leaves EUR 15, which falls to a EUR 5 loss after the setup cost. Count the time saved only if the business can use it.

<!-- economic-model -->

For a possible managed service, 100 installations at EUR 49 would generate EUR 4,900 in monthly revenue before costs. A provider with EUR 9 in monthly costs per installation, EUR 30 hourly support costs, and a 60% target contribution margin would have about 21 minutes of support available per customer. This scenario applies only to a paid service. It does not assume free help for businesses running the software themselves.

## 11 · What we tested locally

The [test files and instructions](../../checks/README.md) use synthetic data. They do not measure performance on a real model or service.

### Preparing a configuration

The [setup planner](../operations.md#inventory-an-existing-system) takes a domain and optional descriptions of business systems. With a catalog API, a list of logistics tools, and a billing view, it found five possible operations and enabled none. We checked four discovery previews against the bundled schema, including an installation where the service runs on a subdomain. The checks cover the proposed addresses and document format only. They leave DNS, authentication, deployment, model inference, and live integrations untested.

### Checking the message format

We checked the identity of twelve [upstream JSON schemas](https://github.com/personal-agent-protocol/personal-agent-protocol/tree/main/skills/implement-personal-agent-protocol/schemas) and used Ajv to validate sample messages. The [single-agent file](../../checks/poppy.json), a [two-entry control](../../checks/two-entries.json), [six messages](../../checks/messages.json), a [task response](../../checks/tasks.json), and [feedback](../../checks/feedback.json) passed. The two-entry example tests a protocol option outside our product design.

Nine malformed examples failed as expected. Three important counterexamples passed the schema even though they referred to the wrong revision, supplied empty business terms, or included a private reference in a report. Application logic has to handle those cases. All [22 outcomes](../../checks/schema-results.json) matched expectations. We did not run the [live service validator](https://github.com/personal-agent-protocol/personal-agent-protocol/blob/main/skills/implement-personal-agent-protocol/validate/README.md).

### Checking what happened after a change

[The local simulation](../../checks/case.py) uses two SQLite databases to represent a case record and a business system. Here are selected results from [21 observations](../../checks/case-results.json).

| Condition | Observed outcome | What an installation needs |
| --- | --- | --- |
| 32 attempts from eight threads | One change while the local record remained intact | Retest with real systems and multiple workers. |
| A revoked permission or changed price | No write | Check the terms again immediately before the action. |
| The reply was lost after a write | Reading back the result avoided a second change | Save a request reference first. |
| The process stopped before a write | No change occurred, but the application could not safely assume that | Assign an owner to resolve uncertainty. |
| The wrong price was recorded | A later check detected the error | Enforce the agreed price at the time of the change. |
| A stale backup erased the local record | A retry produced two changes | Keep writes paused after a restore until the records agree. |

These failures were deliberately simulated. A correct local log cannot guarantee a single effect after it has been lost, particularly when the business software cannot recognize a repeated request.

### Comparing a fixed list with an agent

[A small filter](../../checks/offers.py) evaluated four rental offers against 96 synthetic customer profiles. Full access to the constraints and a private filter over the same list both found an option for 69 profiles. The best fixed set of three offers covered 68. The [critical review](Challenges.md) explains why this result follows from the design. Improving the other 27 cases would require a new feasible option or a change the customer accepts.

## 12 · How to test the product

The first test should be small enough to explain. The next one must check whether the same company agent can take on a second role without changing how customers reach it.

| Question | Test | What would change the decision |
| --- | --- | --- |
| Do other agents reach the company? | Separate invited trials from spontaneous arrivals and ordinary staff activity. | If only staff use it, there is evidence of internal automation. Demand from outside agents remains unknown. |
| Does the business already have a better option? | Compare against the best existing form, portal, or native tool with the same permissions. | Stop pursuing that use case if time, correctness, and follow-up work do not improve. |
| Is the software easier to maintain than a direct API connection? | Have someone else repeat the installation and a software update. | If cost is similar, identify what the product adds before building more. |
| Can it handle an unusual request? | Compare a direct tool, an agent that answers when asked, and an agent allowed to follow up. | Keep only the autonomy that improves verified outcomes. |
| Can it serve more than one department? | Add a second capability that requires different access and a different source. | Rework the design if customers must create another relationship or if either department gains unnecessary access. |
| Who wants paid help? | Let a business run the full application itself, then quote installation and support separately. | Payment for setup establishes demand for that job. Recurring service needs separate evidence. |

### Suggested sequence

1. Ask operators and integrators to reconstruct recent cases without sharing identifying data. Record steps, time, failures, tools, and what they would have used instead.
2. Start with one connector and synthetic records. Test a read, a proposed change, an exception, and a verified outcome. Repeat with a local model. Record where a direct tool works without a model.
3. Try two independent personal assistants in fresh sessions. Test a brand name, an exact domain, and an explicitly configured connection separately. Include stale approvals, a wrong account, delayed replies, and a second assistant with new permission.
4. With a willing partner, compare similar cases on the current and proposed paths. Count time on both sides, failures, and repeat contacts. Never open the same real case twice for comparison.
5. Repeat the setup at a second business. Record what the coding assistant could prepare, what staff had to decide, and what required a developer.

### What would count as progress

A first descriptive comparison might use 30 eligible cases per path and look for 30% less combined active work, with no observed loss of correctness or increase in repeat contacts. These are suggested thresholds. More data may be needed. Pause affected writes after any unauthorized action, duplicate change, false confirmation, or disclosure across accounts.

The [empty pilot log](Pilot-log.csv) and [field plan](Pilot.md) keep invited use, independent adoption, and paid support separate. No company has participated yet.

## 13 · What could change the plan

| What happens | What to watch | Response |
| --- | --- | --- |
| Open protocols become common | Independent clients complete work from a known domain. | Invest in tested connectors and publish compatibility results for each operation. |
| A few platforms control access | Distribution depends on their reviews and directories. | Keep identity and records with the business. Add adapters only where a client can use them. |
| Customers keep using existing channels | Few requests arrive directly from agents. | Measure any value from reusing business operations internally. Avoid projecting traffic from unproven channels. |
| Business software adds the same features | An existing vendor offers the same result with less setup. | Check whether cross-system requests still need an independent agent. Drop redundant work. |
| Early adopters prefer to maintain their own installations | Usage grows without demand for hosting. | Evaluate paid setup, compatibility testing, and support independently. |

### Scope and limits

The research combines public specifications, software documentation, vendor reports, original code inspection, and local checks as of 22 December 2026. Fifteen research and critical review assignments informed the earlier work. They do not represent customer interviews or independent market observations. The [source index](Sources.csv) records the references. The date describes this research snapshot. Service availability, plans, and pricing can change.

No business has been contacted. No live integration, local model, commercial client, hosting service, or customer data has been used in the experiments. Product design, supported markets, deployment choices, and willingness to pay still need field evidence.
