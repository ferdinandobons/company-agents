# Company Agent

**One business, one agent.** Give other agents one place to ask your business for information, request a change, and follow it through.

The project is an open-source, self-hosted application that a business can run on its own domain. The business chooses which services its agent can offer, which systems it can use, and which decisions stay with people.

**Project status** — Product design and local experiments. This repository contains example messages and reproducible checks. The production server is still to be built. The project license is undecided. The bundled protocol schemas retain their [upstream license](checks/schemas/LICENSE).

## What a customer can ask

> “I need six of the twelve kits for Thursday. Could I pick those up on Wednesday, have the rest delivered as planned, and keep a single invoice? Check with me before changing anything.”

The customer’s agent sends one request to the supplier. It can keep the customer’s private calendar and spending limit to itself. The supplier’s agent checks the order, available stock, collection hours, delivery terms, and billing rules. It returns one proposal with a price and expiry time. The original order stands while the customer decides.

If billing needs a staff decision, the supplier’s agent keeps the case open. The customer can ask the same agent for progress without knowing which team is handling it. Once the customer approves, the supplier verifies what actually changed and returns a receipt. A different authorized assistant can retrieve the outcome later.

## How it works

| The request | The business agent’s job |
| --- | --- |
| “When can I collect?” | Read approved hours through a tool. A structured call can skip model inference. |
| “Can we split the order and keep one invoice?” | Interpret the constraints, check the relevant systems, and propose a feasible plan. |
| “Go ahead.” | Verify identity, authority, and the exact terms approved. Apply the change once and check the result. |
| “I have a problem you haven’t listed.” | Ask what is missing, find an authorized owner, and report what can be done. |

The same agent can cover sales, operations, service, scheduling, billing, and other functions the business enables. It can use existing departmental agents privately. Callers never need to choose a department.

## Product decisions

- **One public identity.** Support existing protocols through a common set of permissions, operations, and case records.
- **Text and structured data.** People can speak to their own assistants. The business receives the request without audio.
- **Local inference from the first release.** The business can run its own model. Remote model use is an explicit choice.
- **Self-service by default.** Businesses install, configure, and operate the software themselves. Professional assistance is a separate paid service. A hosted edition is a future decision.
- **International scope.** English is the working language for the project, documentation, examples, and default interface. Customer languages, currencies, time zones, and local rules belong in configuration. No industry or launch country has been selected.

## Try the offline checks

The [local experiments](checks/README.md) test message formats, duplicate changes after a failure, and how far a fixed list of offers can go. The inputs are synthetic. No external accounts or model credentials are required.
