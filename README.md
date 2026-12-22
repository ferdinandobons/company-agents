# Company Agent

Company Agent is a project to build an open-source AI agent that businesses can run on their own systems to answer questions and handle requests from other agents.

For example, a customer could ask their assistant to change a delivery. The assistant would contact the supplier’s agent at an address on the supplier’s domain. The supplier decides which records its agent can read, what it can change, and when it needs approval. Customers, suppliers, and partners could all use the same address.

**What works today** — You can prepare a local configuration, review a list of possible integrations, and run offline tests with sample data. The software does not yet serve requests, run a model, or change business records.

## Try the setup tool

Download the project and open its folder. If you use a coding assistant, you can start with the [request in the setup guide](SETUP.md). To try it yourself, run this command in a terminal with Python 3.10 or later. It needs no API key, server, or extra Python packages.

```sh
python3 -m company_agent plan company.example
```

The command shows a draft in JSON. It does not save the draft or contact the website. Look for `discovery_url` to see where assistants would find the business. You can try the example before you have a domain.

To try a business with several systems, run the following command.

```sh
python3 -m company_agent plan company.example --runtime-host agent.company.example \
  --source examples/catalog.openapi.json \
  --source examples/logistics.mcp.json \
  --source examples/billing.views.json
```

You should see `"candidate_count": 5` and `"enabled_operations": []`. The examples describe two catalog operations, two delivery tools, and one way to look up an invoice. All five stay disabled. The program reads only the example files.

The [setup guide](SETUP.md) explains how to save and check a draft, use your own domain, and describe the systems your business already uses.

## What the agent is designed to do

A buyer asks their assistant to send this request to a supplier.

> I ordered twelve kits. Can I pick up six on Wednesday, have the other six delivered as planned, and keep a single invoice? Please check with me before changing the order.

The supplier’s agent would check stock, delivery terms, and billing rules. It would return one proposal with the date, location, price, and expiry time. If a member of staff needs to approve the invoice arrangement, the agent would keep track of the request and let the buyer check its status.

The original order stays in place while the buyer decides. After approval, the agent checks the supplier’s records before confirming a change.

## How a business would run it

- **Communication.** Agents exchange text and structured data. People can speak to their own assistants. The business needs no phone system for this exchange.
- **Business tools.** A direct lookup can answer a question about opening hours. A model can interpret an unusual request and work out which tools to use. The business sets the rules for each action.
- **Local AI.** The first working version is intended to run with a local model. Sending data to an external model would require an explicit choice.
- **Installation and support.** Businesses would install and maintain the software themselves. Professional help would be a separate paid service. A hosted edition is still under consideration.
- **Language and location.** The project uses English for documentation, examples, and the default interface. Customer languages, currencies, time zones, and regional rules will be configurable.

## Tests and licensing

The [offline checks](checks/README.md) cover message formats, repeated requests after a failure, and how much a customer can do with a fixed set of offers. All results use synthetic data.

The project license is still undecided. The protocol schemas have their own [upstream license](checks/schemas/LICENSE).

## Project documents

| If you want to understand | Read |
| --- | --- |
| How to prepare a draft or ask a coding assistant to do it | [Setup guide](SETUP.md) |
| How the proposed agent would work and what it could cost | [Product research](Research.md) |
| When an existing business tool might be enough | [Risks and alternatives](Challenges.md) |
| How to test the idea with a business | [Field test plan](Pilot.md) |

For an offline copy with interactive cost examples, open [Dossier.html](Dossier.html) in a browser from your local checkout. The [source list](Sources.csv) records the references used in the documents.
