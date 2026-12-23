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

## Try customer access on this computer

```sh
./companyagents -w studio-example verify
./companyagents -w studio-example gateway --port 0 --expose opening_hours
```

Open the `guide` address printed by the server. It lists only the selected tools and includes an A2A example. Port 0 chooses a free local port. Stop with Ctrl+C. To use the staff inbox, explicitly select a request tool and include `--accept-requests`. Confirmed messages to this listener reach that workspace. Use `verify` for a disposable check. A [connected action](adapter.md) needs both `--allow-actions` and `--expose OPERATION`. Confirm that anonymous visitors may perform it. `--accept-requests` alone only permits staff intake.

## Prepare a website change

> For studio-example, prepare a hosting plan for opening hours and messages. Keep the existing website. Show me the public fields, exact URLs, HTTPS routes and startup commands. Keep AI off. Wait for approval before you publish.

```sh
./companyagents -w studio-example hosting --expose opening_hours --expose leave_message --accept-requests
```

The result includes the pinned settings revision, customer fields, a link for the website and separate commands under `after_approval`. This command has no network effect. For a different business replace the workspace ID and use the addresses it returns.

1. Choose a server with persistent storage, the same private `COMPANY_AGENT_HOME` for its processes and an unprivileged service account. Install the project there. Verify the workspace on that host. Keep code, exports, data and local sockets outside the public web root.
2. Keep the existing site's main page. Route `/.well-known/agent-card.json` and `/.well-known/poppy.json` from the **exact** business host. Route the listed `/agent` paths on the agent host. If you delegated to a subdomain, both hosts need HTTPS. Add the returned `website_link` to your site so the customer’s AI agent can find the guide.
3. For mobile administration, create the owner on the host. Point the separate admin hostname to that server and provide its own HTTPS site. The proposed admin host is `admin.` plus the exact business domain. If the business domain includes `www`, the resulting name includes it too.
4. Only after approval run the proposed service commands. The customer listener defaults to `127.0.0.1:8124`. The optional account-protected admin service uses `admin serve --proxy` on `127.0.0.1:8123`. Keep them running under your host's process supervisor. Use a single instance of each per workspace. For another business choose distinct `--port` and `--admin-port` values in its plan.
5. Your reverse proxy must terminate HTTPS on the same host, preserve the expected Host header and set `X-Forwarded-Proto` to `https`. Replace incoming forwarding headers at the proxy. Enable rate limiting and avoid logging request bodies, authorization headers and receipt references. Keep the loopback ports private. Apply normal site protections before accepting untrusted traffic.

For repeatable Linux deployments use `--bundle NEW_DIRECTORY --service-user ACCOUNT` on the target host with the explicit public tools. The output contains systemd units and one Nginx snippet per selected hostname. Add `--include-admin` only for an enrolled owner. See [the server guide](server.md#prepare-the-services) before installing anything.

### Optional Nginx locations

Run the same hosting command with `--nginx HOST` for each hostname in `https_routes`. For example, append `--nginx studio.example` to the command above. It prints only the [location blocks](https://nginx.org/en/docs/http/ngx_http_core_module.html#location) to review inside that host's existing HTTPS server block. The admin block uses the entire dedicated hostname. Keep it separate from the website. Review [proxy header handling](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_set_header), limits and route conflicts, then run `nginx -t` before an approved reload. The snippets do not issue certificates or enable rate limiting.

Alternatively, direct admin TLS supports `admin serve --cert CERTIFICATE --key PRIVATE_KEY --bind IPV4 --port PORT`. The key must be owner-only. Use an actual business name and a valid certificate for the exact admin host. The customer service expects a reverse proxy for public HTTPS.

## Verify and roll back

After deployment, run the exact same `hosting` command with `--check` instead of `--nginx HOST`. It compares the discovery files, guide, browser assets and customer tools with the selected local settings. Expect `discovery_matches`. If they differ, check the running version, selected tools and proxy routes. This check and `admin check` send only HTTPS GET requests to the configured public hosts. They require reachable public IPv4 addresses and refuse redirects. Example workspaces use `verify` instead.

From another network, fetch the two discovery URLs and the guide at the approved domain. Compare their hostnames and listed tools to the plan. Test a read-only request using [the protocol guide](protocols.md). Check that the admin site requires sign-in. Test writes only with permission and disposable records. Neither a DNS record nor a browser rendering the site proves an agent used a protocol.

A settings change stops the old customer interface from serving the previous revision. Recheck `status`, `verify` and `hosting`, review the new selection and restart the customer process. Restore earlier settings with `history` and `restore` if needed. To take access offline, withdraw the proxy routes and stop the corresponding processes. The private workspace stays on disk.
