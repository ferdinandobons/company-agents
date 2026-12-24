# Website and admin access

Use [the server guide](server.md) to prepare persistent services and optional model credentials. Your company agent runs on the computer where you start it. Installation creates no DNS records or public listeners. Your existing site can keep its pages and forms.

## Find the dashboard

> Open admin access for studio-example. Tell me the sign-in address. Let me enter my password directly in the browser.

```sh
./companyagents -w studio-example admin plan
./companyagents -w studio-example admin open
```

`admin plan` returns `local_url` for a running local sign-in page with an owner. `origin` is the proposed public URL. For a single workspace, `./companyagents admin open` is enough. Keep the process running while using the page.

If you already host the dashboard, ask “Check the public sign-in page and give me its address.” Run `./companyagents -w ID admin check` for that business. It reads the public page and signed-out status over HTTPS. A matching installation returns `sign_in_url`. It never tries a password. If this fails, check the domain, HTTPS and proxy settings before entering credentials.

For enrollment only, `./companyagents -w studio-example admin setup` returns control to your coding agent once the owner finishes. If an account already exists, it leaves it unchanged. On the first visit a one-use link opens on this computer and expires after ten minutes. Enter your email, then save a unique password of 15 to 128 characters with your password manager. Company Agents uses this email as your local login ID. It sends no verification or recovery mail. A password works without a passkey.

Use **Admin access → Add passkey** while signed in. Your device will ask you to confirm. Register a passkey again at the actual HTTPS address if you used localhost first. Accounts and sessions belong to one business. Each workspace currently supports one admin and up to eight passkeys per site.

| Problem | Recovery |
| --- | --- |
| The link expired | Stop the local process and run `admin open` again. |
| No browser on the server | In your own private terminal run `./companyagents -w studio-example admin create`. Enter the email and password at its prompts. Use HTTPS for mobile access. |
| Password lost | On the host use `./companyagents -w studio-example admin reset`. Confirm the workspace ID. This replaces the account, signs out sessions and removes its passkeys. |
| Several businesses | Run `./companyagents list` and use the exact `-w ID`. |

**Local operator access.** `./companyagents serve` is a separate, optional setup console. Its private link gives the holder local operator access across workspaces. Keep it on this machine. Never proxy it, forward its port or share a link containing `#session` or `#enroll`. A person with shell access to this installation already has operator rights.

## Use the dashboard

The dashboard is optional. Your coding agent can complete [all eight setup phases](../SETUP.md) with you. If you use the dashboard, check the business name and domain first. If you cannot find an existing business, ask your coding agent to locate its workspace on the server before creating another one.

The first visit opens **Getting started**. Choose a chapter or use **Next** and **Back** at your own pace. Try both answers in each practice example. The examples use fictional data and never change your settings, contact a model or submit a request. **Skip** or close the guide to return to work.

On any page, open **?** and choose **Explain this page** or **Replay tutorial**. On a phone the bottom bar shows **Setup**, **Capabilities** and **Inbox**. Use **Menu** for the other pages.

| Page | What to do here |
| --- | --- |
| **Company agent setup** | Check the suggested next step. Describe a service, choose **Create request** and give the copied instructions to your coding agent. Return to the same request to answer questions and review the proposal. Approval enables the service on this server. |
| **Capabilities** | Open a service to check its access and test it with fictional values. **Check fields** validates inputs for a connected service. Ask your coding agent to [test the business connection](adapter.md) separately. **Send to inbox** saves a real staff request after confirmation. |
| **Inbox** | Review confirmed [staff requests](operations.md#handle-staff-requests). The receipt holder can read your final reply. Check automated orders in the business system that stores them. |
| **Connections** | Review enabled tools, connected systems and imported lists. An inventory of names and fields grants no live access. Use **Copy request for coding agent** to prepare a [website plan](#prepare-a-website-change) after enabling a service. Check the actual deployment separately. |
| **History** | Inspect previous configuration versions. Restoring one creates a new version. It leaves orders, staff replies and imported business records in place. |
| **Settings** | Check the domain and agent host, manage admin access and review model use. **Try a question** can make a paid call if DeepSeek is active. Read the [sharing details](protocols.md#optional-model-sessions) first. |

**Before changing a live agent**, review [what can change while it runs](maintenance.md#everyday-requests). Private drafts and approved answer edits can keep conversations open. Changes to active tools, permissions, connections or business details require a restart. Saving settings leaves your website and DNS alone.

**Connections** flags actions awaiting a result. Use [the original status check](maintenance.md#check-an-uncertain-action) before switching connectors. **Settings → Software updates** shows the installed version and lets you check GitHub. Release notices never install software.

## Try customer access on this computer

```sh
./companyagents -w studio-example verify
./companyagents -w studio-example gateway --port 0 --expose opening_hours
```

Open the `guide` address printed by the server. It lists only the selected tools and includes an A2A example. Port 0 chooses a free local port. Stop with Ctrl+C. To use the staff inbox, explicitly select a request tool and include `--accept-requests`. Confirmed messages to this listener reach that workspace. Use `verify` for a disposable check. A [connected action](adapter.md) needs both `--allow-actions` and `--expose OPERATION`. Choose [guest, verified contact or account access](adapter.md#customer-access). Protected tools require the HTTPS proxy. `--accept-requests` alone only permits staff intake.

## Prepare a website change

> For studio-example, prepare a hosting plan for opening hours and messages. Keep the existing website. Show me the public fields, exact URLs, HTTPS routes and startup commands. Keep AI off. Wait for approval before you publish.

```sh
./companyagents -w studio-example hosting --expose opening_hours --expose leave_message --accept-requests
```

The plan shows the settings revision, services, access rules, public addresses and commands under `after_approval`. It makes no network or website changes. Use your workspace ID and the addresses the plan returns.

### Choose the website address

**Start with your existing domain.** For `https://studio.example`, keep `/` and every other page in place. The customer service runs privately on your server. Your existing HTTPS proxy forwards only the paths in `https_routes`. The server may be on your premises or in the cloud.

| Website access | What to do |
| --- | --- |
| You control the routes | Keep the default `runtime_host`. Use the same host for the website, the public documents and `/agent`. No new customer subdomain is needed. |
| You can upload files but cannot route requests | Use a separate HTTPS host for `runtime_host`. Publish the contents of `discovery.primary_files` at their exact paths on the main website. Keep the agent host's routes in place. |
| You can only edit a page | Link to the authorized agent host's guide. Explain that clients which only check the main domain's known paths may miss it. Report the missing checks. |
| You cannot change the site | Test locally. Ask the site owner for the exact route or file permissions needed. Never report the main domain as connected. |

Choose the address **before the first setup**. Use the exact hostname visitors reach, including `www`. For a separate agent, `runtime_host` must be a subdomain of that exact name. For example, `www.studio.example` accepts `agent.www.studio.example`. Reserve `admin.<domain>` for optional sign-in. A DNS entry maps a hostname to a destination. It cannot route a path such as `/agent`. Check for an existing Agent Card, catalog, manifest, app route or OAuth service first. Keep unrelated entries and resolve ownership conflicts before publishing. Do not send the whole website to the gateway.

### Publish the public documents

| Address | What a compatible assistant finds |
| --- | --- |
| `/.well-known/agent-card.json` | One [A2A Agent Card](https://a2a-protocol.org/latest/topics/agent-discovery/) with services, access rules and connection URLs |
| `/.well-known/ai-catalog.json` and `/.well-known/ard.json` | The same [discovery catalog](https://agenticresourcediscovery.org/spec/) with links to the main card and any public departments |
| `/.well-known/poppy.json` | Contact methods for this host. A signed conversation requires an explicit Poppy entry |
| `/agent` and `/agent/tools` | An accessible guide and the exact fields for each selected tool |

The main website serves the four well-known files. With a separate agent host, that host also serves its card, its own Poppy manifest, the guide and the messaging routes. When both hosts are the same, the proxy serves these documents and `discovery.primary_files` is empty. The two catalog paths must return identical bytes. Serve them as `application/ai-catalog+json`. Use `application/json` for the Agent Card and Poppy manifest. A site-wide fallback that returns the homepage for missing files breaks discovery.

**For a static main site**, the [Linux bundle](server.md) prepares four files under `website/.well-known/`. Review the paths in `static_files`. Without a bundle, serialize each value of `discovery.primary_files` as JSON at the matching path relative to the public website root. A leading slash describes a URL path. Never write to the root of the server. Keep service files, private settings and `selection.json` out of the website. Merge existing resources before replacing any document. Check that the host serves dot directories and repeat the review on every update.

In `plan`, `init`, `doctor` and `setup`, `discovery_url` points to the main website’s `ard.json` catalog. Use `poppy_manifest_url` for its Poppy manifest. Older offline plans used `discovery_url` for Poppy. If the agent runs on a separate host, that host also serves its own manifest. Check the addresses in the reviewed hosting plan before sharing them.

Inspect `discovery.catalog`. Prefer two to five questions a real customer might ask per agent. Use fictional examples with no private details. Replace the suggested examples by repeating `--example-query` in the plan, for example `--example-query 'Are you open on Saturday?' --example-query 'What time do you open on Monday?'`. Add department examples to the **main** plan with `--list-agent sales`, `--example-query 'sales=Can I get a quote?'` and a second example with the same prefix. Leave these flags off the department’s own `--agent-path sales` command. The catalog describes public services. It does not publish availability or private records.

### Add a small link on the website

With approval, put `discovery.html_head` in the shared HTML `<head>` and `website_link` in the footer. Copy the generated values, especially when using a separate host. The first is invisible. The second looks like this on the example website.

```html
<a href="https://studio.example/agent">For AI assistants</a>
```

Where possible, append `discovery.http_link` to the HTTP `Link` header on relevant pages. Preserve other link values. The `ai-catalog` and `ard` relations point to the catalog. [`service-desc`](https://www.rfc-editor.org/rfc/rfc8631) is a general hint for a machine-readable description. Some assistants only see visible links. Include the anchor in the initial HTML so they can reach the same guide without running JavaScript. No form, chat widget or tracking script is needed.

An assistant may already know the address, read the Agent Card first or follow the page link. It can reuse a previously discovered card. These steps improve access for compatible clients. They cannot guarantee that a search engine will find the business or that any particular assistant will send a message.

### Activate only what the owner approved

1. Choose a server with persistent storage, the same private `COMPANY_AGENT_HOME` for its processes and an unprivileged service account. Verify the workspace on that host. Keep code, exports, data and local sockets outside the public web root.
2. Review public fields, the agent guide, the four documents and the exact routes from the plan. Confirm the price and data policy for any model. Keep a backup of the current website and proxy configuration.
3. For mobile administration, create the owner on the host. Point the separate admin hostname to that server and provide its own HTTPS site. The proposed admin host is `admin.` plus the exact business domain. If the business domain includes `www`, the resulting name includes it too.
4. Only after approval run the proposed service commands. The customer listener defaults to `127.0.0.1:8124`. The optional account-protected admin service uses `admin serve --proxy` on `127.0.0.1:8123`. Keep them running under your host's process supervisor. Use a single instance of each per workspace. For another business choose distinct `--port` and `--admin-port` values in its plan.
5. Your reverse proxy must terminate HTTPS on the same host, preserve the expected Host header and set `X-Forwarded-Proto` to `https`. Replace incoming forwarding headers at the proxy. Enable rate limiting and avoid logging request bodies, authorization headers and receipt references. Keep the loopback ports private. Apply normal site protections before accepting untrusted traffic.

For repeatable Linux deployments use `--bundle NEW_DIRECTORY --service-user ACCOUNT` on the target host with the explicit public tools. The output contains systemd units and one Nginx snippet per selected hostname. Add `--include-admin` only for an enrolled owner. See [the server guide](server.md#prepare-the-services) before installing anything.

### Optional Nginx locations

Run the same hosting command with `--nginx HOST` for each hostname in `https_routes`. For example, append `--nginx studio.example` to the command above. It prints only the [location blocks](https://nginx.org/en/docs/http/ngx_http_core_module.html#location) to review inside that host's existing HTTPS server block. The admin block uses the entire dedicated hostname. Keep it separate from the website. Review [proxy header handling](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_set_header), limits and route conflicts, then run `nginx -t` before an approved reload. The snippets do not issue certificates or enable rate limiting.

Alternatively, direct admin TLS supports `admin serve --cert CERTIFICATE --key PRIVATE_KEY --bind IPV4 --port PORT`. The key must be owner-only. Use an actual business name and a valid certificate for the exact admin host. The customer service expects a reverse proxy for public HTTPS.

## Several agents on one domain

Start with one workspace and several tools. Give a team its own agent when it needs separate permissions, customer data or an independent deployment. Set up each workspace with a unique ID, the same domain and the same customer host. Use a different service port and bundle directory per workspace. For example, keep the `studio-example` workspace from the [manual setup](../README.md#set-up-your-business). To add a separate team on the same host, name a **new** workspace explicitly. Omitting `-w sales` could select the existing business.

```sh
printf '%s\n' '{"domain":"studio.example","name":"Sales","tasks":[{"template":"leave_message"}]}' |
  ./companyagents -w sales setup -
```

Review with `./companyagents -w sales review REQUEST`. With approval use `./companyagents -w sales decide REQUEST approve --version N` for the returned request and version. Check `./companyagents -w sales readiness`. Use the workspace ID on every later command. If the main agent uses a separate host, supply the same `runtime_host` at department creation.

Preview these two plans.

```sh
./companyagents -w studio-example hosting --expose opening_hours --list-agent sales
./companyagents -w sales hosting --expose leave_message --accept-requests --agent-path sales --port 8125
```

Publish and test the department first. Its guide is `/agent/sales` and its card is `/agent/sales/agent-card.json`. The main `/agent` guide links to the approved departments and their cards. The domain still has one primary card. Listing a name never starts an agent, enumerates private workspaces or forwards conversation data. A customer starts a new conversation with the chosen department.

Keep each bundle separate. On the same host, install Nginx snippets under distinct filenames and merge only their reviewed locations. Include the main host's discovery routes once. Keep the public admin host and signed Poppy sessions on the main agent. Test each bundle independently, then check the main guide and catalog. Remove directory links before retiring a department.

## Verify and roll back

After deployment, run the exact same `hosting` command with `--check` instead of `--nginx HOST`. It compares the discovery files, guide, browser assets and customer tools with the selected local settings. Expect `discovery_matches`. If they differ, check the running version, selected tools and proxy routes. This check and `admin check` send only HTTPS GET requests to the configured public hosts. They require reachable public IPv4 addresses and refuse redirects. Example workspaces use `verify` instead.

Run `./companyagents -w ID readiness --check-site DIR` for the saved deployment bundle. Review `https.homepage_markup` for the guide, card and both catalog links. A missing link is a suggestion, not a failed service. The check looks at static HTML. It does not evaluate external CSS, client-side rendering or whether another app used the links. It checks the managed catalog entries and skips unrelated resources. It sends no booking or model request.

From another network, fetch the four public documents and the guide on the approved hosts. Compare their hostnames and listed tools to the plan. Test a read-only request using [the protocol guide](protocols.md). Check that the admin site requires sign-in. Test writes only with permission and disposable records. Neither a DNS record nor a browser rendering the site proves an agent used a protocol.

For changes marked `restart`, the old customer interface stops serving as soon as the change is saved. Recheck `status`, `verify` and `hosting`, review the new selection and restart the customer process. Restore earlier settings with `history` and `restore` if needed. To take access offline, withdraw the proxy routes and stop the corresponding processes. The private workspace stays on disk.
