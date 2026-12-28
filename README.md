[![Company Agents. Websites are dead. Your customer’s AI can ask. Your company agent can get it done. You choose which services it offers. Free and open source · Self-hosted.](docs/brand/banner.png)](https://companyagents.org/)

Company Agents connects your business to the AI agents your customers use. You choose which services to offer and when your agent needs approval.

For example, your agent can give directions from a list of entrances you provide. With a custom connection to your delivery system, it can reschedule a delivery once the customer confirms.

It’s free, open-source software you run on your own server. No Company Agents account or subscription is required. The [Apache License 2.0](LICENSE) lets you use, change and share it. Hosting, AI services and custom connections may cost money.

[Set up your agent](#set-up-your-business) · [Explore service examples](https://companyagents.org/#services) · [Why use Company Agents?](WHY_THIS_AGENT.md) · [FAQ](https://companyagents.org/#faq) · [Dashboard](#use-the-optional-dashboard) · [Technical guides](docs/README.md)

Latest release [v0.1.0](https://github.com/ferdinandobons/company-agents/releases/tag/v0.1.0) · [Changelog](CHANGELOG.md)

## Why we’re building Company Agents

Your customer already told their AI what they need. Why make them start over on your website?

As more people rely on personal AI agents, we believe they’ll stop visiting websites for everyday tasks. That’s why we put [Agent2Agent (A2A)](docs/protocols.md) first. Your customer’s AI can skip the forms and talk directly to yours. Your agent follows your rules and sends the result back to the same chat.

## How it works

> “Move my delivery to Friday afternoon.”

1. **The request.** The customer’s AI agent asks your company agent for a new time. Your company agent contacts your delivery system through a custom connection.
2. **The offer.** Your system checks the customer’s login and permission to change delivery #218. It offers Friday from 2 to 4 pm. Both agents pass the offer to the customer and bring back their “yes.”
3. **The receipt.** Your system rechecks availability and saves the change automatically. The receipt returns through both agents to the original chat.

> Delivery #218 moved to Friday, 2–4 pm.

Watch the [50-second simulation with captions](https://companyagents.org/#watch).

https://github.com/user-attachments/assets/5d7fc88a-7cf5-469d-9e67-1cf25f15a758

**How do the agents meet?** Your website tells [compatible AI agents](https://companyagents.org/#compatibility) where to find yours. Customers may need to share a link or sign in. You can keep your pages and forms for visitors.

### Take an action in your software

Live checks and actions need a [custom connection](docs/connections.md). You choose [what your company agent can do](docs/adapter.md) and who can approve each action. Your software still sets prices, handles payments and applies your return policies.

Your coding agent builds the connection in your business project and can reuse it for several services without changing Company Agents. Different compatible AI agents can use the same service.

## What can my company agent do?

Start with a question you hear every day. You can use approved answers, lists and the team inbox without a custom connection. You can also [define your own service](docs/operations.md#a-custom-request) if there’s no matching template.

### Service examples

- **“Where can we unload for Hall B?”** Your company agent checks the list of entrances you approved and replies, “Use the east entrance.”
- **“Do you have any blue labels left?”** Share a stock list and set how long each update stays valid. A live count requires a custom connection.
- **“Can I get a quote for three acoustic panels?”** You choose which details to collect. Your team replies, “€120 for all three.” No order is placed.
- **“Is my invoice paid?”** Connect your billing system. It [verifies the customer](docs/adapter.md#customer-access) and checks access to that invoice before sharing its status.

**“I need two projectors for May 9–11.”** You choose what happens next.

- **Ask your team.** With the customer’s permission, your company agent sends the request to your inbox. Nothing is booked.
- **Book after confirmation.** With a custom connection, your rental system quotes €90 for both projectors. If the customer says “Yes, book them,” your system rechecks stock and price. Once it saves the booking, the customer gets the order number in chat.

Your company agent keeps a separate draft for each [conversation](docs/conversations.md). When a customer changes a detail, it keeps the answers that still fit and asks for anything missing. The customer reviews the updated [summary and terms](docs/protocols.md#confirm-an-action-in-a-business-system) before approving. You decide when a login is required and whether customers can save a request or a preference for next time.

### Collect a request in your inbox

Use the optional [team inbox](https://companyagents.org/#team-inbox) when a request needs a person. A print shop might ask a staff member to price a custom shape. Your team can also review requests for rentals or appointments.

The customer approves the question before your company agent sends it to your team. Your team replies in the inbox. The customer’s AI agent can use a private receipt to bring the answer back to the same chat. A message in the inbox does not place or change an order.

## Set up your business

You can test Company Agents on your computer without a paid AI model. For public access you need an always-on server and HTTPS on your domain.

1. **Copy the prompt below** into Codex, Claude Code or another coding agent that can download files and run commands. You can start in an empty folder.
2. **Describe one service.** Show your coding agent your website or business project. Tell it what customers ask for and what result they should get. Review the proposed answers, permissions and connections.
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
<summary>Install manually and check your setup</summary>

Use a terminal on macOS, Linux or WSL. Start in an empty folder. If you already have this project, open it and run `./companyagents` to resume.

```sh
git clone --branch v0.1.0 --depth 1 https://github.com/ferdinandobons/company-agents.git
cd company-agents
./companyagents --version
./companyagents
```

Check that the version is `0.1.0`. The launcher sets up Python and the required packages. If you do not have Git, follow the [ZIP instructions](SETUP.md#start-with-an-empty-computer). On a clean installation, look for `first_setup` and a passing example.

**Check the installation with fictional data.** This local check needs no AI key, dashboard, DNS change or external service.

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
- **For customers’ AI agents to find you**, use your existing domain. If your website can forward requests, keep the agent at `/agent`. If you can only upload files, agree on a separate agent host before setup. Your coding agent prepares [four public files and an optional website link](docs/hosting.md#publish-the-public-documents).
- **For questions in everyday language**, you can run an AI model on your server or pay to use DeepSeek. Requests that already include the right fields can work without a model.

<details>
<summary>Technical requirements and checks before going live</summary>

- The launcher sets up Python 3.13 and the locked dependencies. The dashboard comes built. See the [installation requirements](SETUP.md#2-server-and-installation) for a minimal server.
- Keep the same service account and private `COMPANY_AGENT_HOME` across updates. Use the existing installation to run `./companyagents list`. [Back up and test your data](docs/maintenance.md#update-the-software) before opening it with a new version, even to list workspaces.
- [A2A 1.0](docs/protocols.md#test-a2a-over-http) supports both guests and verified customers. [WebMCP](docs/protocols.md#webmcp) and [signed Poppy sessions](docs/protocols.md#signed-poppy-sessions) support guest services only. [Local MCP clients](docs/protocols.md#local-mcp-clients) can use selected guest tools or help you configure your agent.
- For live reads or actions, connect a [business adapter](docs/adapter.md) to a limited API. Choose which fields can be shared or saved, who can use each service and which requests need staff review. Customers confirm each business action.
- Run `./companyagents -w ID readiness` for local checks. Review any [unresolved actions](docs/maintenance.md#check-an-uncertain-action) even if the checks pass. With permission, use `--probe TOOL` for a guest lookup or quote. Test sign-in and protected actions separately with test accounts.
- Review the [hosting plan](docs/server.md#prepare-the-services) before publishing. After approval and deployment, run `./companyagents -w ID readiness --check-site BUNDLE` with the approved private bundle directory. This checks public documents and routes. Verify a sample transaction separately in a test environment.

</details>

## Use the optional dashboard

Ask your coding agent **“Open my Company Agents dashboard and tell me where to sign in.”** Keep the password private. You can add a passkey after signing in.

- **On this computer**, run `./companyagents -w ID admin open` in the installed project. Keep the command running while you use the dashboard.
- **On a phone or another computer**, set up [private admin access](SETUP.md#6-private-admin-access) on its own HTTPS host, for example `admin.studio.example`. After deployment, `./companyagents -w ID admin check` checks the sign-in page and returns its address.

The first visit includes a [guided tour of every page](docs/hosting.md#use-the-dashboard). Try both outcomes of a sample request without changing your business. Open **? → Explain this page** for the current page or **Replay tutorial** to start again.

## Change something later

Ask your coding agent in your usual business project.

- “We close at 7 pm on weekdays now. Keep Saturday as it is.”
- “Let customers ask for a quote. Show me what my team will receive.”

Your coding agent shows you the change, waits for approval and checks that it works. With your permission, it can leave a short note in the project for next time.

## Keep your agent running

**When changing your setup**, check the impact before approval. Drafts and edits to existing answer text or lookup values keep conversations open. Changes to active services, permissions or connections need a [planned restart](docs/server.md#reuse-the-public-settings). [See which changes take effect immediately](docs/maintenance.md).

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
