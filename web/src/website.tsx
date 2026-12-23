import { ChevronDown, Globe2 } from "lucide-react";
import type { Actions, Business, Details } from "./api";
import { Snippet } from "./ui";

export function safeForPrompt(...fields: string[]) {
  const privateValue =
    /https?:\/\/|\b(?:sk-[\w.-]{12,}|(?:akia|asia)[a-z0-9]{16}|bearer\s+|password\s*[:=]|api[_-]?key\s*[:=])|-----BEGIN [\w ]*PRIVATE KEY/i;
  return fields.every((field) => !privateValue.test(field));
}

// Drafts are local previews. The server validates both hosts again when saved.
export function websiteAddresses({ domain, runtime_host }: Business) {
  const host = /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]+)$/;
  if (
    !safeForPrompt(domain, runtime_host) ||
    domain.length > 253 ||
    runtime_host.length > 253 ||
    /\.(local|localhost|internal|onion)$/.test(domain) ||
    !host.test(domain) ||
    !host.test(runtime_host) ||
    (runtime_host !== domain && !runtime_host.endsWith("." + domain)) ||
    runtime_host === "admin." + domain
  )
    return null;
  return {
    guide: `https://${runtime_host}/agent`,
    card: `https://${domain}/.well-known/agent-card.json`,
  };
}

export function WebsiteAddresses({
  business,
  example,
}: {
  business: Business;
  example?: Details["website_example"];
}) {
  const routes = example ? { guide: example.guide, card: example.agent_card } : websiteAddresses(business);
  if (!routes) return <small>Enter your public website and agent host to preview the addresses.</small>;
  return (
    <div className="routes">
      <strong>
        <Globe2 size={15} />
        Main agent example
      </strong>
      <small>Customer guide</small>
      <code>{routes.guide}</code>
      <small>Agent Card (A2A)</small>
      <code>{routes.card}</code>
    </div>
  );
}

function websiteRequest(d: Details) {
  const { workspace, config, website_example: example } = d;
  if (!websiteAddresses(config.business) || !safeForPrompt(workspace)) return null;
  const command = `./companyagents -w ${workspace}`;
  return `Follow AGENTS.md in my installed Company Agents project.
Run ${command} status and ${command} readiness locally. Check the current version and ask which services I want customers to use.

For an existing deployment, locate the approved private bundle. Preview ${command} hosting --reuse DIR using that directory. Preserve the approved tools, addresses, access rules, departments, model and limits. If the selection is stale or missing, stop and review the differences with me.
For a new deployment, ask if this is the main agent or a department. Run ${command} hosting with --expose once per selected tool. Use capability IDs from context, never request_status or operation_status. Use --accept-requests or --allow-actions only with permission. Keep signed Poppy and paid questions off unless approved.

Show the exact HTTPS routes and data shared. For a main agent, review the four discovery files, optional head links and footer link from the plan. Expected main card and footer for the current domain
${example.agent_card}
${example.website_link}
For a department, use its own --agent-path and card. Ask before adding --list-agent to the main agent. Preserve existing pages and links.

Explain costs, restart and rollback. Wait for my approval before making changes, contacting external services, spending money or publishing.
Prepare a fresh private bundle for an approved update. Restart the affected services and verify the site with ${command} readiness --check-site BUNDLE using the reviewed directory. Report what passed and what was not tested. Never send a real order.`;
}

function WebsiteDetails({ details: d }: { details: Details }) {
  const { website_example: s } = d;
  const { domain, runtime_host } = d.config.business;
  const documents = [
    ["A2A Agent Card", s.agent_card],
    ["AI catalog", s.ai_catalog],
    ["Agent discovery catalog (ARD)", s.ard],
    ["Poppy manifest", s.manifest],
  ];
  const endpoints = [
    ["Tool inputs", s.guide + "/tools"],
    ["A2A messages", s.customer_messages],
    ["A2A JSON-RPC", s.json_rpc],
  ];
  return (
    <details className="json">
      <summary>
        Website files and A2A <ChevronDown size={15} />
      </summary>
      <div className="stack site-files">
        <p>
          {domain === runtime_host
            ? "Keep your website. Forward only the HTTPS routes in the hosting plan to the agent on your server."
            : "Serve the four public files on your website. Route the agent host to your server. Keep the rest of the hosting bundle private."}
        </p>
        <dl>
          {documents.map(([label, url]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>
                <code>{url}</code>
              </dd>
            </div>
          ))}
        </dl>
        <p>The Poppy manifest can point to A2A. Signed Poppy sessions require separate setup.</p>
        <dl>
          {endpoints.map(([label, url]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>
                <code>{url}</code>
              </dd>
            </div>
          ))}
        </dl>
        <p>
          The guide also offers WebMCP in compatible browsers. Discovery depends on the customer’s AI agent.
        </p>
        <strong>Optional website links</strong>
        <p>Review the main agent’s hosting plan before adding these links.</p>
        <Snippet code={s.html_head} label="Copy head links" />
        <Snippet code={s.website_link} label="Copy footer link" />
        <strong>Several agents on one site</strong>
        <p>
          Keep a single main card. For example, a sales workspace can use <code>/agent/sales</code> and{" "}
          <code>/agent/sales/agent-card.json</code>. List each department on the main agent only with
          approval.
        </p>
      </div>
    </details>
  );
}

export function WebsiteAccess({ actions: a }: { actions: Actions }) {
  const d = a.details;
  const request = websiteRequest(d);
  const receiptsOnly = d.tools.length === 1 && d.tools[0].name === "request_status";
  return (
    <section className="panel pad stack">
      <div className="row spread">
        <h2>Website access</h2>
        <span className="state">Preview</span>
      </div>
      <p>
        Choose which services customers can use. This dashboard does not publish changes or check the live
        site.
      </p>
      <WebsiteAddresses business={d.config.business} example={d.website_example} />
      {request && d.tools.length > 0 ? (
        <>
          {receiptsOnly ? (
            <p>
              New requests are paused. Update the website service so customers can still check their receipts.
            </p>
          ) : (
            <p>
              Ask your coding agent to check version {d.revision}, prepare the website links and show you the
              plan. A <strong>For AI assistants</strong> link helps visitors find the guide.
            </p>
          )}
          <Snippet primary label="Copy request for coding agent" code={request} />
        </>
      ) : (
        <>
          {request && (
            <p>
              No services are enabled. If this agent was live, ask your coding agent to retire its routes and
              discovery files with your approval.
            </p>
          )}
          <button onClick={() => a.navigate(request ? "Capabilities" : "Settings")}>
            {request ? "Review capabilities" : "Check domain settings"}
          </button>
        </>
      )}
      <WebsiteDetails details={d} />
    </section>
  );
}
