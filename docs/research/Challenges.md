# Risks and alternatives for Company Agents

A critical companion to the [research](Research.md) · 22 December 2026

Even if personal assistants become common, businesses may prefer the tools they already use. We need to find out what they would gain by running an agent on their own systems.

The proposed agent would handle text and structured requests across departments. The business would choose what each caller can do and which decisions require a member of staff. Companies would run the software and a local model themselves. Support would cost extra. A hosted edition is still under consideration.

What would make that arrangement worth maintaining? The choice of market and geography remains open.

## A · Five assumptions to test

| Assumption | What could go right | Where the next step could fail |
| --- | --- | --- |
| Delegation | People use a personal assistant daily. | They delegate research and comparison, then confirm in the app that already holds their payment details. |
| Contact | The assistant completes the task. | It uses a browser or an intermediary’s API. The business never sees a request for its agent. |
| Representation | The assistant reaches the right domain. | A list of well-described functions gives it everything it needs. The business has little reason to run a model. |
| Independent software | The business needs decisions across departments. | Its existing software vendor includes that capability in an upgrade. |
| Sustainability | Thousands of businesses install the project. | Most run it independently. The few that buy support need more help than their fees cover. |

Each assumption needs its own evidence. Extending a rental through Muse would establish one working route. Two independent installations would test setup. A customer renewing support after seeing the full cost would give us evidence about revenue.

### Four competitors for a single booking

1. **The assistant provider.** On [Meta’s earnings call, page 11](https://s21.q4cdn.com/399680738/files/content_files/META-Q3-2026-Earnings-Call-Transcript.pdf#page=11), Zuckerberg described a network of business agents and a purchase through a business’s agent. Treat that as a stated ambition. The [December account of Muse Network](https://muse.ai/blog/how-we-built-muse-network) describes connections between trusted people with rules for each relationship.
2. **The booking engine.** [Mirai](https://www.mirai.com/blog/mirai-connects-hotels-direct-channel-to-chatgpt/) describes direct bookings through ChatGPT for early customers in Spain, plus changes and cancellations. It cautions that rollout is limited and expects little immediate volume. A hotel can pursue direct sales through the vendor that already knows its inventory.
3. **The distributor.** [Blastness](https://www.blastness.com/it/news/direct-booker) offers hotels a route through DirectBooker with no setup or fixed fee. It earns commission on bookings completed on the hotel’s site. Even free software has to compete on setup time.
4. **The intermediary.** [Booking.com and Instinct](https://news.booking.com/bookingcom-and-instinct-partner-to-offer-bookings-by-text/) announced hotel bookings in December, initially by invitation in the US. For prepaid rates, Booking.com retains the transaction and subsequent service. A personal assistant can make an existing intermediary easier to use.

Both direct sales and intermediated sales can leave us out. Our strongest opening may be the cost of keeping a promise across several systems when each supplier controls only part of the outcome.

### What an installation count can hide

On 21 December, [ARC](https://www.arcreport.ai/protocols/pap) reported 6,363 discovery documents for Poppy, the Personal Agent Protocol, across 9,183 measurable stores. Stores classified as Shopify accounted for 6,148 documents, about 96.6% of the total. The split was 6,148 of 6,190 Shopify stores and 215 of 2,993 others. Another 6,299 stores lacked a valid reading. The live sample includes selected stores and user-requested checks. ARC checks for a document and a declared version. Sign-in, actual use and completion remain unmeasured. One platform decision can dominate this sample.

In October 2024, [Web Data Commons](https://webdatacommons.org/structureddata/2024-12/stats/schema_org_subsets.html) found `SearchAction` on roughly 6.76 million hosts. In November, [Google removed the sitelinks search box](https://developers.google.com/search/blog/2024/10/sitelinks-search-box), citing declining use and simpler results. The markup could serve other purposes. Millions of publishers still had little control over whether a major client kept using it.

## B · Why a business might keep its current process

The customer sees the cost of filling in a form. Someone else may depend on the decisions it captures. Ask who can change each step and who bears the cost of an error.

| Stakeholder | What they stand to gain | What could make them walk away | What to measure |
| --- | --- | --- | --- |
| Customer | Reuse details and enforce preferences | Connector setup, repeated sign-ins, revealing a budget | Total active minutes, including authorization |
| Owner | Recover a sale or use spare capacity | Unproductive quotes, cancellations, lost extras | Incremental margin against the best existing route |
| Staff | Receive exceptions with the facts attached | Only the hardest cases remain in the queue | Backlog, urgency, corrections and time on difficult cases |
| Systems lead | Limit and revoke access centrally | A second record contradicts the original | Conflicting states and recovery after updates |
| Integrator | Reuse a maintained connector | Losing billable custom work or the client relationship | Hours saved on the next installation and willingness to pay for maintenance |
| Assistant provider | Get reliable results with fewer attempts | Lower coverage or completion than its existing route | Discovery by domain and explicit setup, measured separately |

**A hypothetical loss on 100 successful bookings.** Suppose 95 would have come through the website anyway. The other five move away from an intermediary, saving €30 each. Losing €2 of margin on extras across all 100 costs €200. The business ends up **€50 worse off** before operating costs. Compare equivalent requests with and without the new route to estimate the difference.

Cheap delegation can also make expensive requests routine. One customer asks 50 suppliers for quotes. All 50 spend time or computing resources. Only one can win. Publish basic requirements, check eligibility cheaply and ask for evidence of intent before holding stock. Give holds short lifetimes. A request for information grants no permission to market to the customer. Even [WhatsApp](https://about.fb.com/news/2025/04/ways-to-manage-your-businesses-chats-on-whatsapp/) limits incoming promotional messages.

Retyping an order number is avoidable duplication. Approving the total price is a decision worth preserving. Inspecting a returned item may require physical access. Those three delays call for different remedies.

## C · How far can the business get with the model switched off?

“I need four stage lights for Saturday.” Suppose the supplier can make exactly four offers. Prices are fictional and include all charges in the example. The customer accounts for travel when deciding whether pickup works. All times are **local to the supplier on Saturday**. The test measures feasibility alone.

| Offer | Total | All four ready by, local time | Terms |
| --- | --- | --- | --- |
| A | €180 | 18:00 | Requested model, one delivery |
| B | €125 | 14:00 | Requested model, customer pickup |
| C | €155 | 14:00 | Equivalent model, one delivery |
| D | €135 | 16:00 | Requested model, two deliveries |

The customer has five private constraints. The budget ceiling is €125, €135, €155 or €180. The deadline is 14:00, 16:00 or 18:00 local time. Pickup, an equivalent model and two deliveries are each acceptable or unacceptable. That gives 4 × 3 × 2 × 2 × 2 = 96 equally weighted profiles.

<!-- offer-model -->

The [reproducible calculation](../../checks/README.md) examines every nonempty subset. It gives the supplier an advantage by choosing the best fixed menu of each size with knowledge of the entire grid.

| What the business returns | Profiles with at least one feasible offer out of 96 |
| --- | --- |
| Best single offer, B | 48 |
| Best pair, B and C or B and D | 60 |
| Best three, B, C and D | 68 |
| All four, filtered privately by the customer | 69 |
| First feasible offer after the customer discloses all constraints | 69 |

The last two results coincide by construction. Both sides apply identical rules to the full set. The revealing result is that adding A to the best three helps just one profile. That profile might be a valuable customer. Real frequencies, margins and the cost of publishing each offer could change the decision.

The exercise uses no model or market data. Purchase probability and the value of privacy remain unknown. Suppliers might withhold options. Even private filtering can reveal preferences through the final choice.

### What could change for the 27 profiles with no solution?

Take a separate example outside the grid. A customer has €140, needs the exact model by 14:00 local time and cannot collect it. The business agent could check a van’s return route, ask another branch about stock or ask whether two lights at 14:00 and two by 16:00 would work. The customer decides which constraint can move. The supplier checks availability and margin before issuing a revised offer with an expiry time. Both can keep their full schedules and financial limits private.

**How many initially impossible requests become worthwhile agreements?** Separate genuine new options from choices the interface had hidden. Add a row if that solves the problem. Use a route optimizer where it works. The local model earns its place when it can interpret partial evidence, identify whom to ask and revise a plan after circumstances change.

Start with 20 recent anonymized refusals. Have staff reconstruct what was possible at the time. Compare rules, assistance on request and limited initiative with identical access. Historical recoveries are hypotheses. Test fresh offers prospectively and check completed orders.

## D · What happens when a conversation ends?

Suppose the reason for yesterday’s refusal disappears today. Who remembers the customer’s request? Who still has permission to act? The useful idea in Muse Network is that permission can depend on the relationship. Its duration matters just as much.

- **A printer can check a job before accepting it.** [IPP §4.2.3](https://www.rfc-editor.org/rfc/rfc8011.html#section-4.2.3) supports validation without the document or a resource allocation. A business could explain eligibility before collecting every detail.
- **A calendar can make a counterproposal.** [iTIP §3.4.7](https://www.rfc-editor.org/rfc/rfc5546.html#section-3.4.7) allows a complete alternative description of a task. The recipient can evaluate all the revised terms together. Someone still has to find a workable alternative.
- **A product can carry a durable reference.** [GS1 Digital Link](https://ref.gs1.org/standards/resolver/) connects one identifier to multiple resources. A receipt, contract or physical item could lead back to the right business. Private records still require authorization.

### One representative, separate permissions

The company publishes its capabilities. Each customer relationship stays private and revocable. A customer might write, “If a replacement part arrives by Friday, send me one offer. Ask before placing the order.”

| Permission | Who may use it | When it ends |
| --- | --- | --- |
| Read a case | An assistant authorized for that case | Expiry, revocation or loss of entitlement |
| Look for alternatives | The business, using approved internal sources | Match, deadline, closure or revocation |
| Send an update | The selected channel for the specified event | Message allowance exhausted, expiry or revocation |
| Commit a resource | The internal service that checks the exact proposal | Use, changed terms, expiry or effective revocation before commitment |

Revoking future access leaves earlier agreements in force. A replacement assistant needs its own authorization. The business can retain the request locally and provide authenticated status checks. The [Poppy roadmap](https://personalagentprotocol.org/docs/introduction) leaves out-of-session notifications open. A customer could opt into an existing written channel. This design needs no central directory of commercial relationships.

### A demonstration a household could judge

A family needs a make-up swimming lesson. The pool knows the credit balance and available sessions. Two adults share only the times they can help. One assistant gets booking authority. If the chosen time disappears, the pool’s agent can propose another or offer a single alert before the credit expires. The adults’ calendars stay private.

An [Italian pool’s instructions, page 7](https://www.bimbipiuacquatici.it/wp-content/uploads/2025/03/TUTORIAL-E-COMMERCE-SPORTRICK.pdf#page=7) tie make-up lessons to paid lessons and expiry. Separately, [TO.M.M.YS.](https://www.tommysgest.com/software-gestionale-per-palestre-piscine-centri-fitness/) already offers automated make-ups and waiting lists. Scheduling is one possible function. The extra benefit here is coordination across people. The family might capture almost all of it while the pool absorbs the costs.

A person might want enduring relationships with 100 businesses and messages from none. Measure voluntary return when a fresh need arises, repeated requests avoided and commitments kept. A notification target would reward interruption.

## E · Twelve ways the idea could develop

These are competing hypotheses. Some would change the buyer or even the identity of the business represented. Compare who controls distribution, who gains and what carries over to the next installation.

| Possibility | First benefit | What would weaken the case |
| --- | --- | --- |
| 1 · A business address for assistants | A site owner publishes supported actions. | The website platform already provides it and few assistants visit. |
| 2 · Reusable integrations | An installer connects one operation across companies with different policies. | The second installation takes just as long. |
| 3 · Service through a receipt | A buyer returns to order a part or correct delivery details. | An authenticated order link already suffices. |
| 4 · Recover lost opportunities | A supplier revisits refusals when capacity changes. | A waiting list works or a cheaper offer displaces a full-price sale. |
| 5 · Follow a commitment | The agent tracks a critical delivery and arranges an authorized remedy. | The carrier handles exceptions or the company lacks power to intervene. |
| 6 · Reciprocal trading | A supplier short of equipment asks a familiar peer for stock. | Sharing availability with a competitor costs too much. |
| 7 · Reconcile records | The agent finds who can attest to a missing shipment item. | Evidence is inaccessible or a simple rule resolves the mismatch. |
| 8 · Professional purchasing | A restaurant applies its terms across regular suppliers. | This requires a separate buyer-side product with different incentives. |
| 9 · Private eligibility checks | Customers filter published requirements locally. | Keeping rules current costs more than the checks save. |
| 10 · Independent compatibility tests | Vendors detect broken authorizations or actions after upgrades. | Existing tests cover the same failures and partners decline paid help. |
| 11 · Continue a staff decision | A customer reviews and approves written terms through a company link. | Staff duplicate data entry or structured email works equally well. |
| 12 · Coordinate independent firms | A mover requests transport, storage and assembly on separate terms. | Two commitments become binding while the third falls through. |

I would test reuse, a durable reference and compatibility checks together. They support one business identity across several functions. Recovering lost opportunities deserves a separate test if exceptions prove costly. Each firm in a joint transaction retains control of its own commitments.

### Three ideas with serious competition

- **Restaurant purchasing.** [Choco](https://choco.com/us/faq) describes free restaurant access and paid supplier plans. Its [supplier ordering system](https://choco.com/us/stories/suppliers/introducing-the-choco-voice-agent-built-by-choco-in-collaboration-with-openai) already suggests substitutes for unavailable goods. Would a buyer gain enough from splitting an order among independent suppliers?
- **Rental property repairs.** A resident grants access, an owner approves spending and a contractor quotes. [Property Meld](https://help.propertymeld.com/hc/en-us/articles/45585920412563-Estimates-Overview-Resident) already distinguishes a completed estimate from completed work. What improves when a contractor works outside the portal?
- **Equipment sharing.** [Rentman](https://support.rentman.io/hc/it/articles/360013845340-Subnoleggia-da-altri-utenti-Rentman) describes digital requests between users and manual contact outside its network. [GearShare](https://gearsource.com/blog/gearshare-syncd-rentman-api-launch) offers inventory synchronization with Rentman. Could two existing partners using different systems share just one private offer?

## F · What can go wrong in a field test?

Consider a return for repair. It offers a clean interoperability test. Much of the work is predictable enough for a direct ticket integration. The [pilot plan](Pilot.md) sets out the comparison.

| Existing alternative | What it already does | Fair test |
| --- | --- | --- |
| [PluriShop guide, page 2](https://pluriservice.it/wp-content/uploads/2022/09/Istruzioni-RMA-09-2022.pdf#page=2) | Groups returns in a shipment and tracks serial numbers and estimates. | Count shared work once per shipment. |
| [UN/EDIFACT RETINS](https://service.unece.org/trade/untdid/d17a/trmd/retins_c.htm) | Describes return instructions linked to a return announcement. | Reuse existing messages where available. |
| [Zendesk](https://developer.zendesk.com/api-reference/ticketing/tickets/sharing_agreements/) | Supports ticket-sharing agreements between accounts. | Enable sharing when both firms use it. |
| [Ingram Micro](https://developer.ingrammicro.com/reseller/mcp-server/tool-kbas) | Documents return authorization lookup and details through MCP. | Check creation and regional availability separately. |
| [Revers.io](https://www.revers.io/journeys/supplier-returns) | Supports supplier workflows, credit notes and [portal automation](https://www.revers.io/feature/after-sales-ecosystem). | Price the addition of an outside supplier. |
| [SAP Agent Gateway](https://architecture.learning.sap.com/news/2026/10/27/a2a-agent-gateway-interoperability) | Lets authorized external agents invoke supported SAP agents through A2A. | Test what an occasional customer can access under the company’s rules. |

### When records disagree

Shipment X contains serial numbers A, B and C. The carrier records delivery. The workshop confirms A and B. An employee writes that C may have been renumbered. Can the reseller promise a replacement?

Keep four facts separate. The carrier attests to delivery of the parcel. The workshop attests to receipt of two items. The third item’s identity remains uncertain. Replacement requires its own decision. A single green check on the shipment could mislead the reseller.

The public agent should report verified steps, request evidence and leave the replacement decision open. Now add “Send me the invoice too.” Can the agent continue the repair case when billing denies access, keeping invoice data out of the workshop queue? Compare a rule, a staff member and a local model given the same records. This is a fictional incident.

### Five ways to find out what we can remove

1. **Switch off inference.** Keep the same tools, permissions and prefilled fields. Identify exactly which outcomes deteriorate.
2. **Remove the parallel case database.** Retain the original ticket reference and only the events missing from the source system.
3. **Remove our software.** Give the installer the same operation through a direct API and an MCP client. Compare repeat setup, the first upgrade and recovery after interruption.
4. **Withdraw hands-on help.** Have a fresh operator configure the open-source edition, run local inference and restore a backup from the documentation. Record each intervention. Offer paid support separately.
5. **Remove invited traffic.** Measure spontaneous requests to the domain. If usage disappears, evidence may still support a connection between known partners. Consumer discovery remains unproven.

## G · How would another business hear about it?

A successful installation may disappear from the customer’s view. [Tally](https://blog.tally.so/how-our-users-help-tally-grow/) attributed 10% of new users in 2021 to branding on free forms. Assistants exchanging structured messages might never display a supplier’s brand. Open distribution still needs a route to the person who chooses the software.

| Route | Early benefit | Evidence worth pursuing |
| --- | --- | --- |
| Installer to businesses using the same system | Reusable configuration | An independent second installation and an upgrade to both without custom code |
| Business A to customer B to customer C | B learns how to offer a service it received | Two independent chains where B and C each handle at least two real requests, one from a new party, without our sales help |
| Customer to an unconnected supplier | A complete request delivered in a familiar format | The supplier voluntarily accepts future structured requests because the first ones saved work |

The customer chooses what to share. A document or link should work without signup. Avoid automatic enrollment, unsolicited pitches inside customer requests and publishing another company’s identity without consent.

### What could be hard to copy?

The code and connectors are deliberately reusable. Lasting value might come from relationships with maintainers, reproducible regression cases built with synthetic data, measured recovery times and verified compatibility across clients and versions. Publish exactly what passed, when and under which conditions. If upkeep is easy, customers may have little reason to pay for it.

### Who would pay?

An agency could operate 80 installations and owe us nothing. It might buy escalation support or compatibility testing across all 80. Quote that service separately and record the time spent delivering it. An agency already doing first-line support has a different reason to buy from a business running one installation.

Suppose a reseller saves four minutes per case and the distributor saves zero. The distributor bears setup costs. Measure each party’s follow-ups, retained margin and staff time before naming a buyer. Selling to the purchaser would change the product and its permissions.

## H · Suggested tests for the first month

Can a business configure one representative, give it limited powers across internal services and verify the outcome after the customer changes assistants?

**Before writing a connector**, ask operators for recent examples of duplicated work and three cases where circumstances changed halfway through. Seek a test environment, an accountable operator and a plausible second installation. Choose a process on the strength of the evidence.

**Demonstrate continuity.** A business installs the software using its own hardware and documentation. One assistant starts a request in writing. Staff respond through an existing queue. A second, independently authorized assistant retrieves the result. An unrelated account sees nothing. Repeat with structured input and check that permissions match. Measure local model latency, memory use and staff corrections on the actual machine.

**Demonstrate judgment.** Give the same business an initially impossible request. Let its agent consult approved sources and propose a feasible alternative while the customer keeps a private constraint. Verify the decision in the underlying system. Compare with rules alone.

| Observation | Decision |
| --- | --- |
| Private filtering covers nearly every case | Publish the function and its tests. Reserve inference for work that benefits from it. |
| Each setup needs continuing custom work | Treat it as integration work and reassess repeatability. |
| Two firms configure the software independently | Test upgrades, recovery and a separately priced support offer. |
| Support renews at a positive margin | Invest in the recurring problems customers pay to resolve. |
| Operators repeatedly ask someone else to run it | Price a hosted trial and compare it with supported self-hosting before deciding. |
| Recovered exceptions cover the extra cost | Expand initiative only for actions that passed the comparison. |
| Independent assistants find and reuse the domain | Check whether demand survives a change of client or version. |

If vendors include an agent with every business application, a separate product would need to solve a problem that spans those applications. One example is verifying an order change when sales, stock and billing records disagree. We still need to learn whether businesses would pay for help with that work.
