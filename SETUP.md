# Prepare a local configuration

The setup tool creates a draft for one business. It can read a list of existing operations and prepare a preview of the public address. You can try it without servers, accounts, API keys, DNS changes, or a running model.

**The tool stops after checking the draft.** It cannot install a public service, grant access, or make changes to your business systems. The last section describes what a working installation would need.

## Ask a coding assistant

Open this project in your coding assistant and give it the following instructions. Replace the company name and domain if you want to use your own details.

> Read SETUP.md. Prepare a local plan for Example Supply at company.example. Use the three files in examples as sample inputs. Tell me where other agents would find the business, what information would be public, what needs my decision, and what is missing. Save a draft and check it. Keep all operations disabled.

With these files, the assistant should find five possible operations and leave all five disabled. It should tell you where it saved the draft and whether the check passed. You can ask for that explanation in your language. The same steps work from a terminal. You can close the coding assistant when setup is done.

[Codex](https://learn.chatgpt.com/docs/agent-configuration/agents-md) and [Grok Build](https://docs.grok.com/build/features/project-rules) support project instructions in [AGENTS.md](AGENTS.md). [Claude Code](https://code.claude.com/docs/en/memory) can also use this file in supported versions and configurations. Asking the assistant to read this guide directly avoids relying on automatic file discovery.

## 1. Start with the domain

Run the following command from the project directory with Python 3.10 or later. Each command below also works on one line.

```sh
python3 -m company_agent plan company.example
```

Look for three fields.

| Output | Meaning |
| --- | --- |
| `discovery_url` | The proposed address where an assistant would look up this business. |
| `conversation_url` | Where the company agent would receive a request. |
| `ready_for_traffic` | Always false in this prototype. A valid plan does not mean a live service exists. |

The tool keeps the hostname you enter, including any `www` prefix. It accepts a DNS name or an HTTPS origin without a path. Use the ASCII form of an international domain. The `.example` names here are reserved examples. You do not need to own one to try the planner.

### If the website already exists

Keep the site where it is. If you can serve one file on the existing domain, the service itself could run on a subdomain. Here is the draft for that case.

```sh
python3 -m company_agent plan company.example --runtime-host agent.company.example
```

The proposed discovery address is `https://company.example/.well-known/poppy.json`. Its organization domain is `company.example`. The proposed conversation address is `https://agent.company.example/poppy/conversations`.

If the website provider cannot serve that file, try `python3 -m company_agent plan agent.company.example` instead. Agents must then know that exact hostname. A DNS record alone does not publish the file or tell a client on the main website where to look. The [Poppy discovery rules](https://personalagentprotocol.org/docs/1.0/spec) tie the identity to the host that actually serves the document after redirects.

The planner accepts the same host or a child host for the proposed service. This is a limit of the preview. Running behind another host or provider requires separate review.

## 2. Describe the systems you want to use

Start without a source if you do not have one yet. You can add one or more local JSON files to the command. Use descriptions that the operator is willing to share with the coding assistant. Keep real records, secret keys, and database connection strings out of the conversation and the files.

| Available system | What to provide for the preview | What still needs work |
| --- | --- | --- |
| A business application with an API | An [OpenAPI 3](https://spec.openapis.org/oas/latest.html) JSON export with local path entries and unique operation IDs. See [catalog example](examples/catalog.openapi.json). | Connect the API, verify who can act on which record, and test its responses. |
| An MCP server | A complete saved [tools/list](https://modelcontextprotocol.io/specification/latest/server/tools) result, combining pages if needed. See [logistics example](examples/logistics.mcp.json). | Check the account, permissions, tool behavior, and error handling. |
| A custom database | An inventory of approved views and their column names. See [billing example](examples/billing.views.json). This small JSON format is local to the planner. | A developer confirms what the fields mean, how to restrict access, and which business service can make changes. |
| A product without an API | Leave out the source. Describe how a staff member handles the task. | Plan a handoff and a way to confirm completion. No automatic action is available yet. |

A table called `orders` might hold drafts, confirmed orders, or both. A coding assistant can suggest a mapping from a schema. Only the business can confirm what counts as an order, who can see it, and which operation is allowed to change it.

The tool reads names, method types, and column names. It skips descriptions and never follows a remote reference. It accepts up to 2 MB per file and expects distinct names within each source. It checks a small subset of the input format. It cannot certify a complete API specification or infer permissions from an operation name.

## 3. Save and check the draft

```sh
python3 -m company_agent init company.example --name "Example Supply" \
  --runtime-host agent.company.example \
  --source examples/catalog.openapi.json \
  --source examples/logistics.mcp.json \
  --source examples/billing.views.json

python3 -m company_agent doctor \
  --source examples/catalog.openapi.json \
  --source examples/logistics.mcp.json \
  --source examples/billing.views.json
```

Both commands should report `"candidate_count": 5`, `"enabled_operations": []`, and `"ready_for_traffic": false`. These values mean the planner found five possible operations and left all of them disabled. The business still needs to decide who can look up an invoice or change a delivery.

- `plan` prints a preview and writes no configuration files.
- `init` creates a new `.company-agent/` folder. It refuses to overwrite an existing folder.
- `doctor` reads the draft, rebuilds the limited inventory from the same exports in the same order, and checks that the preview matches. It cannot detect every change to an API or verify any live service.

The private file `company.json` contains the proposed settings and inventory. The file `poppy.preview.json` shows the company name, discovery host, and a single conversation endpoint. Keep both local. The preview points to a service that is still to be built. Never publish the private file.

For another draft, pass the same `--directory` argument to `init` and `doctor`. Store custom directories outside your repository. Add `--model` to `plan` or `init` to record a local model name. The tool does not look for the model or download it. Remote fallback is off.

### When a check fails

| Message or symptom | What to do |
| --- | --- |
| A draft already exists | Run `doctor` on it. Use a new directory for a different draft. |
| The inventory differs | Check that the files and their order match. Review changes in a new plan before replacing a draft. |
| An operation ID is missing | Ask the system owner for an export with stable operation names. |
| No operations appear | Check which system actually holds the records and whether you supplied a supported export. |
| Exit code 2 | Read the error, correct the inputs, and run the same command again. |

## How a live installation would work

These are design choices to test. No public deployment command is included.

1. **Run one application on a machine the business controls.** For a small installation, package the application and its private case storage together. It should work before connecting an existing database. [Docker Compose](https://docs.docker.com/compose/intro/compose-application-model/) is an option for a repeatable installation. A larger business can use its existing infrastructure.
2. **Expose only the public agent.** Reuse the current HTTPS proxy if one exists. On a new server, [Caddy](https://caddyserver.com/docs/automatic-https) can handle certificates when DNS and connectivity requirements are met. An office behind a router could use an [outbound tunnel](https://developers.cloudflare.com/tunnel/) if the business accepts the provider and data route. If that machine goes offline, the tunnel cannot answer for it.
3. **Keep the model and records private.** Local inference should be supported from the first working release. A runtime such as [Ollama](https://docs.ollama.com/faq) can run on the same machine or on another private host. In a container, the loopback address belongs to the container. Use a private service address the application can reach. Test the connection and the selected model. Keep credentials in the business’s secret store or [mounted secrets](https://docs.docker.com/compose/how-tos/use-secrets/).
4. **Approve one useful task at a time.** Define who can ask, which data the tool may read, what needs approval, and how the company verifies the result. Prefer existing business operations. A raw database update can bypass inventory checks, notifications, or billing rules.
5. **Test before publishing.** Check company identity, authorization, a denied request, duplicate submissions, a failed connection, and recovery. Confirm private data stays private. Publish the discovery file on the company domain only after the actual service works. Keep a way to disable writes and restore the previous configuration.

A coding assistant can prepare files and run repeatable checks. Someone at the company still has to control the domain and decide which commitments the agent can make.
