# Technical reference

Start with the [setup prompt](../README.md#set-up-your-business). Tell your coding agent which service to offer and who should handle the result. See how to [automate an action in your software](../README.md#take-an-action-in-your-software) and [let staff answer a separate question](../README.md#collect-a-request-in-your-inbox). Use the guides below for individual decisions and troubleshooting.

| Task | Guide |
| --- | --- |
| Install or resume setup | [Eight phases](../SETUP.md) |
| Find your way around the dashboard | [Page guide and practice examples](hosting.md#use-the-dashboard) |
| Change a service, recover or upgrade | [Maintenance](maintenance.md) |
| Choose how to use existing systems | [Connections](connections.md) |
| Build and test a private adapter for live operations | [Adapter guide](adapter.md) |
| Test follow-up questions, corrections and separate customers | [Conversations](conversations.md) |
| Check whether the agent chooses the right service | [Evaluation](evaluation.md) |
| Define custom tools, import exports or manage the inbox | [Operations](operations.md) |
| Prepare persistent services and credentials | [Server](server.md) |
| Connect a website or set up admin sign-in | [Hosting](hosting.md) |
| Publish several agents on one domain | [Departments](hosting.md#several-agents-on-one-domain) |
| Check customer protocols and model behavior | [Protocols](protocols.md) |
| Build, test or uninstall | [Development](development.md) |

Use `./companyagents` to see the next step for this installation. `./companyagents --help-all` lists technical commands. For one command use `./companyagents COMMAND --help`. See the [product review](review.md) for limitations and pilot checks.

## Background

[Why use Company Agents?](../WHY_THIS_AGENT.md) explains when an existing system is enough.

The [research](research/Research.md), [trade-offs](research/Challenges.md), [pilot plan](research/Pilot.md), [offline experiments](../checks/README.md), [sources](research/Sources.csv) and [interactive dossier](research/Dossier.html) record earlier work. Use the guides above for current behavior.

## Notices

Company Agents is licensed under the [Apache License, Version 2.0](../LICENSE).

The protocol schemas and bundled assets retain their [upstream](../checks/schemas/LICENSE), [font](../company_runtime/static/inter-license.txt), [bundle](../company_runtime/static/app.js.LEGAL.txt) and [dependency](THIRD_PARTY_NOTICES.txt) notices.
