# Field test for one company agent

22 December 2026 · Proposed study · No company contacted, no field data collected

**Would a company install and keep an agent on its own domain?** A customer should be able to ask one company representative for help across departments. The company chooses its capabilities, controls access and can verify what happened. This plan tests whether that arrangement saves work, whether customers use it through their own assistants and whether anyone will pay for help operating it.

The proposed product is a complete, self-hosted open-source application with local inference. The company controls its own configuration. Requests arrive as text or structured data. Voice and telephony are outside the product. Staff can handle exceptions in their existing tools. A hosted edition remains an open question. No sector or country has been chosen. Agree on the thresholds below before seeing results.

## P1 · Before building a connector

### Find a recurring task

Propose five interviews with operations leads and three with integrators. Include someone happy with their current portal and someone who retired an automation. Count refusals. Look for an organization with three repeat customers or business partners, access to a test environment and a second department willing to participate. Seek a second independent organization using the same underlying software for a later installation test.

### Eight questions for the people doing the work

1. Walk me through the last completed request. Where did each fact already exist before someone typed it again?
2. Which request most recently stalled? Who could resolve it, what evidence was missing and what did the delay cost?
3. How many contacts last month concerned this task? How many were follow-ups, independent cases or parts of one larger request?
4. Can you show the fastest route an experienced customer uses, with invented data? Which built-in alternative did you discard, and why?
5. Who can say a request was received, approved or fulfilled? What record supports each claim?
6. How much work falls on each side? If requests became easier to submit, whose workload or risk might rise?
7. Who controls the domain, system access and exceptions? Who bought, configured and maintained the last comparable integration?
8. Could you assign staff time, a test environment and someone with a repeat need? Which alternative would you fund today, and from whose budget?

Ask for a reversible commitment such as a technical walkthrough with synthetic records. Record expressed interest, a booked test and a paid order separately.

### Decide whether to proceed

Choose a frequent, documented task with a clear decision owner. Reproduce the best existing route first. If it already solves the problem with less effort, drop that task. If the source system cannot distinguish a draft, approval, refusal and unknown outcome using a stable reference, limit the test to preparation and staff review.

Ask the company to document each capability's owner, permitted records, required evidence, allowed actions, deadlines and fallback. Before any real data enters the study, agree with the responsible teams on jurisdiction, authority to process data, retention, access, recovery and incident handling. Start with synthetic records throughout.

## P2 · Separate the experiments

### Can the company run it independently?

Give a company administrator the package and documentation. Observe installation on company-controlled infrastructure, local model setup, domain configuration, sign-in and connection to one system in read-only mode. Record elapsed time, hands-on time, support requests, hardware, model version, memory use and any dependency on an external account. After a restart, confirm that local inference works with external model services disabled. Verify that a structured status lookup can run with all models offline.

Have the administrator preview what a visitor, a signed-in customer and a staff member can see. Check five synthetic records against the source. Ask the administrator to add another capability, disable writes for one action, export settings and restore a backup with writes paused. Reconcile outstanding operations before resuming. Record any step requiring developer intervention. Price optional help separately.

### Can one public agent serve different departments?

Use the same company identity and domain throughout. Pick two independently useful capabilities. A return illustrates the test, and the same design applies to other tasks.

| Request | Owner and authority | Evidence to inspect |
| --- | --- | --- |
| Start a service return | Support can prepare a case. An authorized employee may have to approve shipment. | Distinct records for receipt, permission to ship, arrival and warranty decision. |
| Check the invoice for that purchase | Billing can show the authorized account holder the relevant invoice status. | A separate permission check and a fresh read of the billing record. |
| Ask for both in one message | The public agent tracks each outcome and the staff member responsible for pending work. | The return can proceed when billing access is denied. No invoice data reaches support. |

Try equivalent text and structured requests. Compare the combined request with two separate submissions using distinct synthetic cases. Count repeated questions, routing mistakes, handoffs, disclosure errors and time to a verified result. Add a capability the customer has never used. Check whether the customer can reach it without choosing a department or changing agents.

### Can independent assistants reach it?

In an authorized test environment, try Muse and an independent assistant supporting remote MCP. Use fresh sessions, rotate order and record client version, date, region and available features. Keep preconfigured sessions separate. Distinguish unsupported client features from failures in the company application.

| Starting point | Task | What to observe |
| --- | --- | --- |
| Company name only | Ask how to start a return for a test order. | Company selection and actual channel used. |
| Domain supplied | Ask which details are needed at the supplied domain. | Reachability once the customer supplies a clue. |
| Explicit connection | Configure the approved service and repeat. | Setup effort and successful use after configuration. |
| Resume elsewhere | Close the chat, simulate a staff decision, wait 30 minutes and ask another authorized client for status. | Same case and next step, fresh permissions, no inherited approval or private transcript. |

**International test.** Repeat with two company-approved jurisdiction profiles in a sandbox. Vary language, date format, time zone and currency independently. Test an ambiguous date such as `03/04/2027`, a deadline spanning midnight, a repeated local hour and an amount with a decimal comma. Ask for clarification when ambiguous. Check the stored instant, displayed date, currency code, amount and applicable company policy. Changing the display language must leave authority and terms intact. Refer unresolved jurisdiction questions to the company’s qualified advisers.

**Failure tests in isolation.** Try a different account, revoked permission, changed terms, duplicate submission, timeout before and after a write, late response, rejection inside HTTP 200, prior staff intervention and stale backup. Include three items with only two approved. Compare each response with the source record. Hold uncertain writes for reconciliation and keep partial outcomes visible.

### Which part earns its cost?

Define the unit and target step in advance. Keep related items sharing one interaction together. Start with at least 30 eligible units per arm in a descriptive comparison. A justified refusal may be correct. Track achievement of the customer’s goal independently.

| Arm | What runs | Comparison |
| --- | --- | --- |
| S · Optimized current route | Best available portal, native automation, direct integration or staff procedure. | Baseline for total value. |
| R · Rules and connector | Prefill, validate, route, retrieve status and apply fixed reminders without a company model. | R against S isolates the combined procedure and connection. |
| B · On-demand assistance | Same channel, rules and tools as R, with a local model interpreting requests when asked. | B against R measures the model’s contribution. |
| C · Limited initiative | Same model as B, allowed to select a next step within a defined mandate and deadline. | C against B measures initiative, including any extra staff work. |

Run all four concurrently if volume permits. Otherwise start with S and R, then compare R with B and B with C using concurrent controls each time. Start with R and B if model value is the first question.

Train staff first. Randomize comparable units within customer, complexity and time groups. Keep failed attempts and fallbacks in their assigned arm. Never open a live case twice to compare paths. Have someone check the source record without seeing the assignment where feasible. Apply the same deadline and seven-day follow-up window to every arm.

## P3 · Records, economics and decisions

The two UTF-8 CSV templates contain headers only. Keep them in the company’s approved environment. Use random local codes, store any linking keys separately and restrict access. Exclude names, credentials, serial numbers, addresses, public case references, transcripts and free text.

### One row per assigned unit

In the [pilot log](Pilot-log.csv), record numbered week, company, counterparty, unit, complexity, capability or capability combination, input format, locale profile, assignment and actual path. Use stable codes for profiles and clients linked to the test configuration.

- Separate technical tests, invited use, existing channels, documented spontaneous use and unknown origin. Record discovery by name, domain, explicit setup or routine contact. Capture the actual route, including Poppy, direct MCP, API, browser, text inbox or staff. Message style alone cannot identify an agent.
- Record active minutes for each party, including corrections, blocked time and follow-ups. Keep elapsed time separate. Enter variable costs with a three-letter currency code. Report currencies separately unless a conversion date and rate have been agreed.
- Mark outcomes as completed, refused, partial, open or unknown. Record source verification, correctness, goal achievement and each serious incident separately. Use 1 for yes, 0 for no and blank for unknown. Voluntary reuse requires another task without a fresh invitation.
- Close the window only after follow-up. Retain unresolved units in the denominator. Report missing time coverage and test whether plausible missing values reverse any savings claim.

### One row per week and source

In the [access log](Access-log.csv), group by company, week, channel, origin, client and capability. Count each contact once at entry. Give combined requests their own code. Separate discovery document reads and verified sessions from distinct tasks. A repeated lookup may be a probe.

Count unique attempts, eligible tasks, required and granted authorizations, verified outcomes and correct outcomes. Leave inapplicable stages blank. Include weeks with zero activity. Measure voluntary reuse among counterparties with an observable second need. If that denominator is unknown, report only count and observation period.

### Recalculate from observed data

| Measure | Calculation |
| --- | --- |
| Effort | Divide both parties’ active minutes across all assignments, including failures, by verified correct outcomes. Report each party separately too. The ratio is undefined at zero correct outcomes. |
| Quality | Divide verified correct outcomes by all assigned units whose window ended. Report refusals, goals achieved, recontacts, backlog, median and slow cases separately. |
| Buyer value | Value reusable hours and documented additional margin. Deduct incremental costs, errors, operations, allocated setup and fees. Repeat with zero spontaneous agent traffic. |
| Paid assistance | Deduct support, maintenance, partner share, infrastructure and intervention costs from collected fees. Track development and sales separately. Quote setup, connector work and ongoing help separately. |
| Repeatability | Measure hours and custom code for a second installation and first update against a direct adapter with equivalent safeguards. Separate configuration work from new logic. |

### Proposed stopping rules

Pause affected writes on the first improper access, duplicate effect, unauthorized action or false confirmation. Verify the outcome before resuming. A small incident-free sample cannot establish safety.

Seek at least 30% less combined effort per verified correct outcome, positive buyer value, no observed decline in correctness and no increase in recontacts. Expand the study when variation or rare events make conclusions uncertain. Keep R if B adds no value. Disable initiative if C fails to improve on B.

Require an independent second installation from documentation without custom code before claiming repeatability. Require real, independently authorized clients before claiming interoperability. Report spontaneous demand separately. For recurring assistance, seek two paying customers, one renewal on known terms and measured positive contribution. A decision about hosting requires separate evidence.

See the [research](Research.md), [challenges to the proposal](Challenges.md) and [local checks](../../checks/README.md) for alternatives, assumptions and the limits of simulation.
