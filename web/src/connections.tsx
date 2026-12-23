import { useState } from "react";
import {
  Box,
  Cable,
  ChevronDown,
  CircleCheck,
  FileJson,
  Fingerprint,
  Globe2,
  Plus,
  Trash2,
} from "lucide-react";
import { api, when, type Actions, type Business, type Source, type Tool } from "./api";
import { Alert, Confirm, Field, Header, JsonView, Modal, Snippet, type Confirmation } from "./ui";

const kinds = { mcp: "MCP tools", openapi: "OpenAPI 3", views: "Database views" };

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

export function WebsiteAddresses({ business }: { business: Business }) {
  const routes = websiteAddresses(business);
  if (!routes) return <small>Enter your public website and agent host to preview the addresses.</small>;
  return (
    <div className="routes">
      <strong>
        <Globe2 size={15} />
        Proposed addresses
      </strong>
      <small>Customer guide</small>
      <code>{routes.guide}</code>
      <small>Agent Card (A2A)</small>
      <code>{routes.card}</code>
    </div>
  );
}

function WebsiteAccess({ actions: a }: { actions: Actions }) {
  const { workspace, config, tools } = a.details;
  const routes = websiteAddresses(config.business);
  const command = `./companyagents -w ${workspace}`;
  return (
    <section className="panel pad stack">
      <h2>Website access</h2>
      <p>Help customers’ AI agents find your business. This preview leaves your website unchanged.</p>
      <WebsiteAddresses business={config.business} />
      {routes && safeForPrompt(workspace) && tools.length > 0 ? (
        <>
          <p>
            Ask your coding agent to add a visible <strong>For AI assistants</strong> link to your website
            footer.
          </p>
          <Snippet
            primary
            label="Copy request for coding agent"
            code={`Read AGENTS.md. Run ${command} readiness locally.
Plan HTTPS with ${command} hosting --expose ID. Repeat --expose only for tools I select.
Add --accept-requests only for approved staff requests and --allow-actions only for approved business actions.
Show me the access rules, actions, costs and Agent Card at ${routes.card}.
Propose a visible footer link on ${config.business.domain} using this HTML.
<a href="${routes.guide}">For AI assistants</a>

Wait for my approval before making changes, spending money or publishing.
After deployment, run ${command} readiness --check-site BUNDLE with the reviewed hosting directory. Check the footer link and report any untested steps.`}
          />
        </>
      ) : (
        <p className="hint">Check your settings and enable a capability to plan website access.</p>
      )}
    </section>
  );
}

function toolLabel(tool: Tool) {
  const effect = tool.readOnly
    ? "Read only"
    : tool.connected === "action"
      ? "Action after confirmation"
      : "Staff review";
  if (tool.access === "verified_contact") return effect + " · Verified contact";
  if (tool.access === "signed_in") return effect + " · Signed-in customer";
  return tool.access === "guest" ? effect + " · Guest" : effect;
}

function Inventory({ source }: { source: Source }) {
  return (
    <div className="source-list">
      <div>
        <strong>{source.name}</strong>
        <small>
          {kinds[source.kind]} · {source.items.length} operations · Metadata only
        </small>
      </div>
      {source.items.map((i) => (
        <div key={i.id} className="source-item">
          <code>
            {i.method && <b>{i.method} </b>}
            {i.id}
          </code>
          {i.columns && <small>{i.columns.join(", ")}</small>}
        </div>
      ))}
    </div>
  );
}

function Import({ actions: a, close }: { actions: Actions; close: () => void }) {
  const [name, setName] = useState("");
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState<Source>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const config = a.details.config;
  async function submit() {
    setBusy(true);
    setError(undefined);
    try {
      if (preview) {
        await a.save({ ...config, sources: [...config.sources, preview] }, "Source inventory saved locally");
        close();
        return;
      }
      if (!file || file.size > 2_000_000) throw Error("Choose a JSON file smaller than 2 MB.");
      const text = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
      const data = await api<Source>("inspect", { name, metadata: text });
      setPreview(data);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title={preview ? "Review operation names" : "Import a source"}
      subtitle="Omit credentials and personal data."
      close={() => {
        if (!busy) close();
      }}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <div className="modal-body stack">
          {preview ? (
            <Inventory source={preview} />
          ) : (
            <>
              <Field label="Source name" focus value={name} set={setName} placeholder="Warehouse catalog" />
              <label className="field">
                <span>JSON metadata</span>
                <input
                  type="file"
                  required
                  accept=".json,application/json"
                  onChange={(e) => setFile(e.currentTarget.files?.[0])}
                />
                <small>
                  OpenAPI 3, a complete MCP tools/list result or a list of database views. Limit 2 MB
                  including the request.
                </small>
              </label>
            </>
          )}
          <p className="notice">Only names, methods and columns are saved. No live access.</p>
          <Alert error={error} />
        </div>
        <div className="modal-foot">
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              if (preview) {
                setPreview(undefined);
                setFile(undefined);
                setError(undefined);
              } else close();
            }}
          >
            {preview ? "Back" : "Cancel"}
          </button>
          <button className="primary" type="submit" disabled={busy}>
            {preview ? "Save inventory" : "Review source"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export function Connections({ actions: a }: { actions: Actions }) {
  const [adding, setAdding] = useState(false);
  const [action, setAction] = useState<Confirmation>();
  const d = a.details,
    config = d.config;
  const [includeAI, setIncludeAI] = useState(false);
  const canAsk = !!a.directory.modelWorkspaces?.includes(d.workspace);
  const connection = {
    mcpServers: {
      [d.workspace]: {
        ...a.directory.launcher,
        args: ["-w", d.workspace, "mcp", ...(canAsk && includeAI ? ["--with-model"] : [])],
      },
    },
  };
  return (
    <>
      <Header title="Connections" subtitle="Customer access and business data">
        <button className="primary" onClick={() => setAdding(true)}>
          <Plus size={16} />
          Import source
        </button>
      </Header>
      <div className="page-grid">
        <div className="stack">
          <WebsiteAccess actions={a} />
          <section className="panel pad stack">
            <div className="row">
              <span className="glyph">
                <Cable size={19} />
              </span>
              <div>
                <h2>Local MCP client</h2>
                <small>For a trusted app on this computer.</small>
              </div>
            </div>
            <details className="json">
              <summary>
                Show connection settings <ChevronDown size={15} />
              </summary>
              <p>Paste into your MCP client. Reconnect after changing tools.</p>
              {canAsk && (
                <label className="radio-option">
                  <input
                    type="checkbox"
                    checked={includeAI}
                    onChange={(event) => setIncludeAI(event.target.checked)}
                  />
                  <span>
                    Include model questions
                    <small>This trusted client can spend calls from your session.</small>
                  </span>
                </label>
              )}
              <Snippet code={JSON.stringify(connection, null, 2)} label="Copy JSON" />
            </details>
            <p className="hint">
              <Fingerprint size={16} />
              Local MCP supports guest lookups and staff requests. Use A2A for connected actions or verified
              access.
            </p>
          </section>
          <section className="panel pad stack">
            <h2>Synced lists</h2>
            <p>Lookups use the last approved export.</p>
            {d.feeds.map((feed) => (
              <div key={feed.id} className="tool">
                <strong>{feed.name}</strong>
                <small>
                  {feed.size} entries · Updated {when(feed.updated)} · Version {feed.version}
                </small>
                <small>
                  {feed.expired
                    ? "Out of date. Refresh the export to resume."
                    : feed.valid_until
                      ? "Answers available until " + when(feed.valid_until)
                      : "Manual updates"}
                </small>
                <code>{feed.id}</code>
              </div>
            ))}
            <details className="json">
              <summary>
                How to connect a list <ChevronDown size={14} />
              </summary>
              <p>
                Preview a CSV, JSON or SQLite export. Check the affected tools, then use the approval command
                in the result.
              </p>
              <Snippet code={"./companyagents -w " + d.workspace + " sync catalog approved.json"} />
              <p>
                Ask your coding agent to set a time limit for answers. After each export, update only the keys
                you approved.
              </p>
            </details>
          </section>
          <section className="panel pad stack">
            <div className="row">
              <span className="glyph">
                <Box size={19} />
              </span>
              <div>
                <h2>Business sources</h2>
                <small>Inventory only · No live connection</small>
              </div>
            </div>
            {!config.sources.length && <p>Import metadata to see available operations.</p>}
            {config.sources.map((s, i) => (
              <details className="source" key={s.name}>
                <summary>
                  <FileJson size={16} />
                  {s.name}
                  <ChevronDown size={16} />
                </summary>
                <Inventory source={s} />
                <button
                  className="danger-link"
                  onClick={() =>
                    setAction({
                      title: "Remove this inventory?",
                      message: "The original file and business system will be unchanged.",
                      button: "Remove",
                      danger: true,
                      act: () =>
                        a.save(
                          { ...config, sources: config.sources.filter((_, index) => index !== i) },
                          "Inventory removed",
                        ),
                    })
                  }
                >
                  <Trash2 size={14} />
                  Remove inventory
                </button>
              </details>
            ))}
            <div>
              <button onClick={() => setAdding(true)}>
                <Plus size={15} />
                Review a JSON export
              </button>
            </div>
          </section>
        </div>
        <div className="panel pad stack">
          <div className="row spread">
            <h2>Available tools</h2>
            <span className="count">{d.tools.length}</span>
          </div>
          {!d.tools.length ? (
            <p>No tools are available. Test a capability and enable it first.</p>
          ) : (
            <p>Disabled tools reject calls immediately.</p>
          )}
          {d.tools.map((t) => (
            <details className="tool" key={t.name}>
              <summary>
                <CircleCheck size={16} />
                <span>
                  <strong>{t.title}</strong>
                  <small>{toolLabel(t)}</small>
                </span>
                <ChevronDown size={15} />
              </summary>
              <code>{t.name}</code>
              <JsonView title="Input schema" value={t.inputSchema} />
            </details>
          ))}
          <button className="full" onClick={() => a.navigate("Capabilities")}>
            Manage capabilities
          </button>
        </div>
      </div>
      {adding && <Import actions={a} close={() => setAdding(false)} />}
      {action && <Confirm action={action} close={() => setAction(undefined)} />}
    </>
  );
}
