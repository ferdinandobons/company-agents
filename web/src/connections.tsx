import { useEffect, useRef, useState } from "react";
import { Box, Cable, ChevronDown, CircleCheck, FileJson, Fingerprint, Plus, Trash2 } from "lucide-react";
import { api, when, type Actions, type Source, type Tool } from "./api";
import { Alert, Confirm, Field, Header, JsonView, Modal, Snippet, type Confirmation } from "./ui";

import { safeForPrompt, WebsiteAccess } from "./website";

const kinds = { mcp: "MCP tools", openapi: "OpenAPI 3", views: "Database views" };

function toolLabel(tool: Tool) {
  if (tool.name === "request_status") return "Private receipt";
  if (tool.name === "operation_status") return "Same access as the original action";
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
        <div key={preview ? "review" : "file"} className="modal-body stack">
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

export function Connections({ actions: a, showLists }: { actions: Actions; showLists: boolean }) {
  const lists = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (showLists) {
      lists.current?.focus({ preventScroll: true });
      lists.current?.scrollIntoView({ block: "center" });
    }
  }, [showLists]);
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
      <Header title="Connections" subtitle="Website access, enabled tools and business data" />
      <div className="page-grid connections">
        <div className="stack">
          {d.unresolved_actions > 0 && (
            <section className="panel pad stack">
              <h2 id="actions-heading" tabIndex={-1}>
                Actions awaiting a result <span className="count">{d.unresolved_actions}</span>
              </h2>
              <p>
                Your business system has not confirmed the outcome yet. Check before repeating a request or
                replacing a connection.
              </p>
              <p>
                Guest actions can be checked with your approval. Private actions require the customer to
                verify their identity again. If the connection changed, check the original system with your
                team.
              </p>
              <Snippet
                primary
                label="Copy instructions for your coding agent"
                code={
                  "Run ./companyagents -w " +
                  d.workspace +
                  " operations. Explain the counts without showing customer data. Ask before contacting the original business system. Use --reconcile only for approved guest checks. If the connection changed, help my team check the original system. Never repeat an action or ask for a customer's credentials."
                }
              />
            </section>
          )}
          <WebsiteAccess actions={a} />
          <section className="panel pad stack">
            <h2 tabIndex={-1} ref={lists}>
              Synced lists
            </h2>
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
                Import metadata
              </button>
            </div>
          </section>
        </div>
        <div className="stack">
          <section className="panel pad stack">
            <div className="row spread">
              <h2>Tools on this server</h2>
              <span className="count">{d.tools.length}</span>
            </div>
            {!d.tools.length ? (
              <p>No tools are available. Test a capability and enable it first.</p>
            ) : (
              <p>The website uses only the tools you approve for customers.</p>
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
                <p>{t.description}</p>
                <code>{t.name}</code>
                {config.capabilities.some((c) => c.id === t.name) && (
                  <button className="link" onClick={() => a.navigate("Capabilities", t.name)}>
                    Open test panel
                  </button>
                )}
                <JsonView title="Input schema" value={t.inputSchema} />
              </details>
            ))}
            <button className="full" onClick={() => a.navigate("Capabilities")}>
              Manage capabilities
            </button>
          </section>
          <BusinessSystems actions={a} />
          {a.directory.launcher && (
            <section className="panel pad stack">
              <div className="row">
                <span className="glyph">
                  <Cable size={19} />
                </span>
                <div>
                  <h2>Local MCP client</h2>
                  <small>Optional for a trusted app on the server.</small>
                </div>
              </div>
              <details className="json">
                <summary>
                  Show connection settings <ChevronDown size={15} />
                </summary>
                <p>
                  Paste this private configuration into a trusted local app. Reconnect after changing tools.
                </p>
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
          )}
        </div>
      </div>
      {adding && <Import actions={a} close={() => setAdding(false)} />}
      {action && <Confirm action={action} changes={d} close={() => setAction(undefined)} />}
    </>
  );
}
function BusinessSystems({ actions: a }: { actions: Actions }) {
  const d = a.details;
  const connected = d.config.capabilities.filter((c) => c.kind === "connected");
  const names = [...new Set(connected.map((c) => c.connector))];
  const command = `./companyagents -w ${d.workspace}`;
  return (
    <section className="panel pad stack">
      <div className="row spread">
        <h2>Business systems</h2>
        <span className="count">{names.length}</span>
      </div>
      <p>
        {names.length
          ? "These connections are configured here. A field test alone cannot verify the business system."
          : "Connect an existing business system to read live data or carry out an approved action."}
      </p>
      {names.map((name) => (
        <details className="json" key={name}>
          <summary>
            {name} <ChevronDown size={15} />
          </summary>
          {connected
            .filter((c) => c.connector === name)
            .map((c) => (
              <button key={c.id} className="link" onClick={() => a.navigate("Capabilities", c.id)}>
                {c.name} · {c.enabled ? "Enabled" : "Draft"}
              </button>
            ))}
        </details>
      ))}
      {safeForPrompt(d.workspace) && (
        <details className="json">
          <summary>
            How to connect a system <ChevronDown size={15} />
          </summary>
          <p>Copy this request into the coding agent that manages your server.</p>
          <Snippet
            label="Copy request"
            code={`Follow AGENTS.md and docs/adapter.md. Run ${command} context and review existing connections. Ask what customers may read or do.
Propose the smallest adapter outside the core. Show allowed fields, customer access, memory and confirmation rules. Use fictional data.
Wait for approval before contacting a system, spending money, enabling a service or publishing. Test the connection separately from local field checks and report what you verified.`}
          />
        </details>
      )}
    </section>
  );
}
