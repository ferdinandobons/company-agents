# Company Agent

Company Agent is a project to build an open-source AI agent that businesses can run on their own systems to answer questions and handle requests from other agents.

A business chooses what its agent can do and which records it can use. Customers, suppliers, and partners contact the same agent on the business’s domain. They can ask for a result without knowing which department handles it.

**What works today** — You can prepare a local configuration, review a list of possible integrations, and run offline tests with sample data. The software does not yet serve requests, run a model, or change business records.

## Try the setup tool

Use Python 3.10 or later. Run this command from the project directory. It needs no API key, server, or extra Python packages.

```sh
python3 -m company_agent plan company.example
```

The command prints a draft in JSON. It creates no files and makes no network requests. Replace `company.example` with the exact host where you plan to identify your business. You can try it before you have a domain.

To try a business with several systems, run the following command.

```sh
python3 -m company_agent plan company.example --runtime-host agent.company.example \
  --source examples/catalog.openapi.json \
  --source examples/logistics.mcp.json \
  --source examples/billing.views.json
```

You should see five possible operations, none enabled. The program reads descriptions of the systems. It does not open a database or call any tools.

To save and check a draft, see [Setup instructions](SETUP.md). You can also ask a coding assistant to read that file and prepare the draft for you.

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
