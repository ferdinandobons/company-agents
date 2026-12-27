[![Company Agents. Websites are dead. Your customers have AI agents. Give your business one they can talk to. You choose which services it offers. Free and open source · Self-hosted.](docs/brand/banner.png)](https://companyagents.org/)

Your customer has already told their AI agent what they need. Why send them to your website to fill out a form?

Company Agents gives your business an AI agent that talks directly to theirs. You choose which services to offer in the same chat. A list of entrances is enough to give directions. Changing a delivery takes a custom connection to your system.

It’s free, open-source software you run on your own server. No Company Agents account or subscription is required. The [Apache License 2.0](LICENSE) lets you use, change and share it. Hosting, AI services and custom connections may cost money.

[Set up your agent](#set-up-your-business) · [Explore service examples](https://companyagents.org/#services) · [Why use Company Agents?](WHY_THIS_AGENT.md) · [FAQ](https://companyagents.org/#faq) · [Dashboard](#use-the-optional-dashboard) · [Technical guides](docs/README.md)

Latest release [v0.1.0](https://github.com/ferdinandobons/company-agents/releases/tag/v0.1.0) · [Changelog](CHANGELOG.md)

## How it works

> “Move my delivery to Friday afternoon.”

In this [36-second simulation with captions](https://companyagents.org/#watch), the customer’s AI agent contacts the delivery company’s agent. The business verifies the customer and offers Friday from 2 to 4 pm. After the customer confirms, a custom connection lets the delivery system recheck the slot and save the change. The reply comes back in the original chat.

> Delivery #218 moved to Friday, 2–4 pm.

https://github.com/user-attachments/assets/b34fdcb6-3f4a-4053-b2d9-edb7321ff0fe

**How do the agents meet?** Your website tells [compatible AI agents](https://companyagents.org/#compatibility) how to contact your company agent directly. Customers may need to share a link or sign in. You can keep your pages and forms for visitors.

**What can your agent do?** Start with a request you hear every day. Your coding agent helps you define and test the service. You decide what information to use, what to ask for and who can approve an action. Different customers’ AI agents can use the same service.

### Service examples

| What a customer might ask | What you decide |
| --- | --- |
| “Can I move my delivery to Friday?” | Connect your schedule. After the customer confirms, your system checks the time again and saves the change if the slot is still available. |
| “Which entrance should the crew use for Hall B?” | Supply a list of entrances. Your agent looks up Hall B and replies “Use the east entrance.” |
| “Can I get a quote?” | Collect the details in the built-in inbox for your team to price. |
| “Any news on my ticket?” | Connect your help desk to share the latest customer update. |
| “Is my invoice paid?” | Ask your billing system for the payment status. |
| “Can I rent two projectors?” | Send the request to your team for review, or connect your booking system to reserve equipment after confirmation. |

You can [define your own service](docs/operations.md#a-custom-request) even if there’s no matching template. Approved answers, lists and the team inbox work without a custom connection. Live checks and actions need a [custom connection](docs/connections.md). For private data, [verify the customer](docs/adapter.md#customer-access) and check access to the specific record.

### Take an action in your software

What if the first answer is “no”? In this [40-second rental simulation with captions](https://companyagents.org/#examples), the two agents find dates that work. A custom connection lets the shop book equipment automatically after confirmation. The built-in rental request alone goes to the team for review and leaves the equipment unbooked.

https://github.com/user-attachments/assets/0adb55f2-a342-456b-a074-bfad6744508a

1. **The customer asks** their AI agent for two projectors for May 8–10. Your company agent checks stock. Only one is available on May 8.
2. **The customer changes the dates** to May 9–11. Your company agent checks again. Both projectors are available for €90 in total.
3. **The customer confirms.** Your company agent places the order without waiting for staff. Your system saves **#1042**. The customer sees the same number, dates, total and noon pickup time in the original chat.

You choose which [operations your coding agent connects](docs/adapter.md). Your business keeps its own pricing, payment provider and return policies. If a confirmation times out, [check the original operation](docs/maintenance.md#check-an-uncertain-action) before trying again.

**Try a connected action locally.** The [sample print shop](docs/connections.md#try-a-connection-before-touching-the-backend) uses fictional data to check stock, quote a price and verify that replaying the same order creates a single record.

### Collect a request in your inbox

The [team inbox](https://companyagents.org/#team-inbox) is optional. You choose which exceptions need a person. For example, a print shop can accept standard orders automatically but ask a person to price a custom shape.

The customer approves the question before your company agent sends it to your team. Your team replies in the inbox. The customer’s AI agent can use a private receipt to bring the answer back to the same chat. A message in the inbox does not place or change an order.

**[Try an inbox request](SETUP.md#3-business-connections)** without connecting your software. Ask for a quote for two acoustic panels, change the quantity to three and confirm. Check that your team receives one request for three panels and can reply with the price.

## Set up your business

You can try the local example without a paid AI model. For public access you need an always-on server and HTTPS on your domain.

1. **Copy the prompt below** into Codex, Claude Code or another coding agent that can download files and run commands. You can start in an empty folder.
2. **Describe one service.** Show your coding agent your website or business project. Tell it what customers ask for and what result they should get. For example, “When a crew asks where to unload, look up the hall in our list of entrances.” Review the proposed answers, permissions and connections.
3. **Test and approve.** Change a detail in a sample request. Check the result in your test system or inbox and in the customer’s chat. To go live, approve the services, costs and website changes. Your coding agent helps you set up the server and verify access.

```text
Install and configure Company Agents for my business.
https://github.com/ferdinandobons/company-agents

Reuse my installation. For a new one, get the latest
stable release from GitHub. Read AGENTS.md.
Guide me in my language, one step at a time.
Use my project and relevant business memories
to suggest useful services and connections.
Recommend a server and a model if needed.
On the chosen server, run ./companyagents.

Let me enter secrets privately. Ask for my approval
before enabling services, spending money or publishing.
Verify the result and prepare my project for future changes.
```

**Your coding agent** guides you through [all eight setup steps](SETUP.md) in your language. The dashboard is optional. [See the requirements for testing and going live](#what-do-i-need).

**Enter passwords and keys privately. Never paste them into chat.**

<details>
<summary>Install manually and try a local example</summary>

Use a terminal on macOS, Linux or WSL. Start in an empty folder. If you already have this project, open it and run `./companyagents` to resume.

```sh
git clone --branch v0.1.0 --depth 1 https://github.com/ferdinandobons/company-agents.git
cd company-agents
./companyagents --version
./companyagents
```

Check that the version is `0.1.0`. The launcher sets up Python and the required packages. If you do not have Git, follow the [ZIP instructions](SETUP.md#start-with-an-empty-computer). On a clean installation, look for `first_setup` and a passing example.

**Try a fictional business.** This example needs no AI key, dashboard, DNS change or external service.

```sh
./companyagents setup examples/company.json
```

Use the `request` and `version` printed by setup in place of `REQUEST` and `N`. Review the proposed answers and inputs. Only approve the version you reviewed. If setup says `unchanged`, skip the review and approval commands.

```sh
./companyagents -w studio-example review REQUEST
./companyagents -w studio-example decide REQUEST approve --version N
./companyagents -w studio-example readiness
./companyagents -w studio-example gateway --port 0 --expose opening_hours
```

Open the printed `guide` address on that computer. It shows the website instructions, the Agent Card and the fields for this service. Press Ctrl+C to stop the local server. The example stays in its own workspace.

**Set up your business.** On the intended server, make a private copy of [the setup file](examples/company.json) outside this folder. Change the name, exact website domain and services. Before saving, [check how the website is hosted](docs/hosting.md#choose-the-website-address). Keep the same domain if you can route requests. If the site only serves files, include the approved subdomain in `runtime_host` now. Use `./companyagents templates` for options. For a new business run `./companyagents setup PATH` with the path to your copy. Repeat the review with the returned workspace, request and version. For an existing business, follow [the change guide](docs/maintenance.md) instead. Keep keys out of this file.

Follow [business connections](SETUP.md#3-business-connections), [model choices](SETUP.md#4-model-and-cost) and [optional sign-in](SETUP.md#6-private-admin-access). Run `./companyagents -w ID hosting --expose TOOL` for a plan. The [website guide](docs/hosting.md#prepare-a-website-change) explains HTTPS, discovery and the checks to run after publishing. A local test leaves your public site unchanged.

</details>

## What do I need?

- **For a test**, your coding agent can download the [public repository](https://github.com/ferdinandobons/company-agents) without a GitHub account. You can use macOS, Linux or Windows with the Windows Subsystem for Linux (WSL).
- **For customers to reach you**, use an always-on server with private, persistent storage and HTTPS. Your coding agent needs [access to that server](docs/server.md#what-runs-where). Your business software can stay where it runs.
- **For customers’ AI agents to find you**, use your existing domain. If your website can forward requests, keep the agent at `/agent`. If you can only upload files, agree on a separate agent host before setup. Your coding agent prepares [four public files and an optional website link](docs/hosting.md#publish-the-public-documents). A [compatible AI agent](https://companyagents.org/#compatibility) can contact yours directly. The customer may need to share your website link.
- **For questions in everyday language**, you can run an AI model on your server or pay to use DeepSeek. Requests that already include the right fields can work without a model.

<details>
<summary>Technical requirements and checks before going live</summary>

- The launcher sets up Python 3.13 and the locked dependencies. The dashboard comes built. See the [installation requirements](SETUP.md#2-server-and-installation) for a minimal server.
- Keep the same service account and private `COMPANY_AGENT_HOME` across updates. Use the existing installation to run `./companyagents list`. [Back up and test your data](docs/maintenance.md#update-the-software) before opening it with a new version, even to list workspaces.
- [A2A 1.0](docs/protocols.md) supports guest services and services that require a verified customer. WebMCP and signed Poppy sessions support guest services only.
- For live reads or actions, connect a [business adapter](docs/adapter.md) to a limited API. Choose which fields can be shared or saved, who can use each service and which requests need staff review. Customers confirm each business action.
- Run `./companyagents -w ID readiness` for local checks. With permission, use `--probe TOOL` for a guest lookup or quote. Test sign-in and protected actions separately with test accounts.
- Review the [hosting plan](docs/server.md#prepare-the-services) before publishing. After approval and deployment, run `./companyagents -w ID readiness --check-site BUNDLE` with the approved private bundle directory. This checks public documents and routes. Verify a sample transaction separately in a test environment.

</details>

## Use the optional dashboard

Ask your coding agent **“Open my Company Agents dashboard and tell me where to sign in.”** Keep the password private. You can add a passkey after signing in.

- **On this computer**, run `./companyagents -w ID admin open` in the installed project. Keep the command running while you use the dashboard.
- **On a phone or another computer**, set up [private admin access](SETUP.md#6-private-admin-access) on its own HTTPS host, for example `admin.studio.example`. After deployment, `./companyagents -w ID admin check` checks the sign-in page and returns its address.

The first visit includes a [guided tour of every page](docs/hosting.md#use-the-dashboard). Try both outcomes of a sample request without changing your business. Open **? → Explain this page** for the current page or **Replay tutorial** to start again.

**If your agent is online**, private drafts leave customer conversations open. An approved edit to the text of an existing answer can take effect immediately. Changes to live tools, permissions or connections need a [planned restart](docs/server.md#reuse-the-public-settings).

## What can my company agent do?

- Answer questions using details you approve, like opening hours and locations.
- Check a stock list you choose to share. You decide how long the information stays valid.
- Ask for missing details and update a request when a customer changes their mind. Each [conversation](docs/conversations.md) keeps its own draft.
- Let a customer save a request or remember a choice for next time. You decide [which services need a login](docs/adapter.md#customer-access) and what can be saved.
- Collect requests for quotes, rentals or appointments. Your team decides whether to accept.
- [Connect your existing systems](docs/connections.md) for live answers or actions. Your coding agent builds the connection in your business project. It can reuse the same connection for several services without changing Company Agents.

## Change something later

Ask your coding agent in your usual business project.

- “We close at 7 pm on weekdays now. Keep Saturday as it is.”
- “Let customers ask for a quote. Show me what my team will receive.”
- “Where can I sign in to the dashboard?”

Your coding agent shows you the change, waits for approval and checks that it works. With your permission, it can leave a short note in the project for next time.

## Keep your agent running

**When changing your setup**, check the impact before approval. Drafts and edits to existing answer text or lookup values keep conversations open. Changes to active services, permissions or connections need a planned restart. [See which changes take effect immediately](docs/maintenance.md).

**If a reply goes missing**, ask “Did the action go through?” Your coding agent can [check the original result](docs/maintenance.md#check-an-uncertain-action) without repeating the action. The dashboard flags pending results in **Connections**. Your business system must be able to look up each action by its original ID.

**For a software update**, ask “Check for a new release, explain what changes for us and test a backup before we switch.” Optional daily checks in **Settings** notify you about new releases. You decide when to install them.

<details>
<summary>Maintenance commands</summary>

Replace `ID` with the workspace from `./companyagents list`. Run commands as the service account on the installed server.

| What you need | Command |
| --- | --- |
| Installed version | `./companyagents --version` |
| Read the last check offline | `./companyagents -w ID updates` |
| Check GitHub once | `./companyagents -w ID updates --check` |
| Turn on daily checks or turn them off | `./companyagents -w ID updates --enable` or `--disable` |
| Review pending actions locally | `./companyagents -w ID operations` |
| With permission, check up to five guest results in the connected system | `./companyagents -w ID operations --reconcile` |
| Preview a settings restore | `./companyagents -w ID restore TARGET --revision CURRENT --preview` |

Add `--tool TOOL` to either `operations` command to check one service. With `--reconcile`, set `--limit N` to check between 1 and 25 results. For a restore, get the target and current revisions from `./companyagents -w ID history`.

Use the [backup and recovery steps](docs/maintenance.md#update-the-software) before switching releases. To uninstall, [stop the services and preserve your business data](docs/development.md#uninstall).

</details>

## Technical guides

[Setup](SETUP.md) · [Changes and updates](docs/maintenance.md) · [How agents connect](docs/protocols.md) · [All guides](docs/README.md)

See the [license and third-party notices](docs/README.md#notices).

## One business, one agent.

In [our first README](https://github.com/ferdinandobons/company-agents/blob/e41e086343022500c6c0131709b5e23af0dd8fe2/README.md#L1-L15), published on [December 22, 2026](https://github.com/ferdinandobons/company-agents/commit/e41e086343022500c6c0131709b5e23af0dd8fe2), we argued that every business should have an AI agent that talks directly to its customers’ personal agents.
