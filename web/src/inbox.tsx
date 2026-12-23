import { useEffect, useRef, useState } from "react";
import { ArrowLeft, Inbox as InboxIcon, RefreshCw, Search, Send, Trash2 } from "lucide-react";
import { api, when, type Actions, type Ticket } from "./api";
import { Alert, Confirm, Empty, Field, Header, useDetailPane, type Confirmation } from "./ui";

type Draft = { decision: "answered" | "declined"; reply: string };
function Reply({
  item,
  actions,
  reload,
  drafts,
}: {
  item: Ticket;
  actions: Actions;
  reload: () => Promise<void>;
  drafts: Map<string, Draft>;
}) {
  const [draft, setDraft] = useState<Draft>(
    () => drafts.get(item.reference) ?? { decision: "answered", reply: "" },
  );
  const { decision, reply } = draft;
  function change(update: Partial<Draft>) {
    const next = { ...draft, ...update };
    drafts.set(item.reference, next);
    setDraft(next);
  }
  const [action, setAction] = useState<Confirmation>();
  const id = actions.details.workspace;
  const canReply = actions.details.config.capabilities.some(
    (c) => c.kind === "intake" && c.id === item.tool && c.enabled,
  );
  async function act(remove: boolean) {
    const reference = item.reference;
    await api(
      id + (remove ? "/inbox/remove" : "/inbox/reply"),
      remove ? { reference } : { reference, outcome: decision, reply },
    );
    drafts.delete(item.reference);
    await Promise.all([reload(), actions.reload(remove ? "Request removed" : "Reply saved locally")]);
  }
  return (
    <section className="panel pad stack">
      <div className="row spread">
        <div>
          <h2>{item.name}</h2>
          <small>
            {when(item.created)} · {item.channel}
          </small>
        </div>
        <span className={"pill " + (item.status === "pending" ? "pending" : "muted")}>{item.status}</span>
      </div>
      <dl className="ticket-fields">
        {Object.entries(item.inputs).map(([key, v]) => (
          <div key={key}>
            <dt>{item.labels[key] ?? key}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      {!canReply && (
        <p className="notice">
          Customers cannot read this receipt while its capability is disabled or removed. Restore it to resume
          replies.
        </p>
      )}
      {item.status === "pending" ? (
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            setAction({
              title: "Save this reply?",
              message: "Final reply. No email, payment or booking.",
              button: "Save reply",
              act: () => act(false),
            });
          }}
        >
          <label className="field">
            <span>Decision</span>
            <select
              value={decision}
              onChange={(e) =>
                change({ decision: e.currentTarget.value === "answered" ? "answered" : "declined" })
              }
            >
              <option value="answered">Answer</option>
              <option value="declined">Decline</option>
            </select>
          </label>
          <Field
            label="Reply"
            value={reply}
            set={(reply) => change({ reply })}
            placeholder="Write your reply to the customer’s AI agent."
            area
            max={1600}
          />
          <div className="row spread reply-actions">
            <small>Anyone with the receipt can read your reply.</small>
            <button className="primary" type="submit" disabled={!canReply || !reply.trim()}>
              <Send size={15} />
              Save reply
            </button>
          </div>
        </form>
      ) : (
        <>
          <div className="notice">
            <strong>
              {item.status === "declined" ? "Declined" : "Answered"} {item.answered && when(item.answered)}
            </strong>
            <p>{item.reply}</p>
          </div>
          <div className="row end">
            <button
              className="danger-link"
              onClick={() =>
                setAction({
                  title: "Remove the completed request?",
                  message:
                    "This deletes the request, reply and linked conversation, including drafts and saved replies. The receipt stops working. A request ID hash prevents duplicates for 30 days.",
                  danger: true,
                  button: "Remove request",
                  act: () => act(true),
                })
              }
            >
              <Trash2 size={14} />
              Remove request
            </button>
          </div>
        </>
      )}
      {action && <Confirm action={action} close={() => setAction(undefined)} />}
    </section>
  );
}

export function Inbox({ actions: a, reference }: { actions: Actions; reference?: string }) {
  const [items, setItems] = useState<Ticket[]>();
  const [selected, setSelected] = useState(reference ?? "");
  const [query, setQuery] = useState("");
  const drafts = useRef(new Map<string, Draft>());
  const pane = useDetailPane(!!reference);
  const sequence = useRef(0);
  const [error, setError] = useState<unknown>();
  const [loading, setLoading] = useState(false);
  const id = a.details.workspace;
  const load = async () => {
    const request = ++sequence.current;
    setLoading(true);
    try {
      const rows = await api<Ticket[]>(id + "/inbox");
      if (request !== sequence.current) return;
      setItems(rows);
      setSelected((old) => (rows.some((row) => row.reference === old) ? old : (rows[0]?.reference ?? "")));
      for (const key of drafts.current.keys())
        if (!rows.some((row) => row.status === "pending" && row.reference === key))
          drafts.current.delete(key);
      setError(undefined);
    } catch (e) {
      if (request === sequence.current) setError(e);
    } finally {
      if (request === sequence.current) setLoading(false);
    }
  };
  useEffect(() => {
    void load();
  }, [id, a.pending]);
  const matches =
    items?.filter((row) =>
      [row.name, row.status, ...Object.values(row.inputs)]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
    ) ?? [];
  const current = matches.find((i) => i.reference === selected) ?? matches[0];
  return (
    <>
      <Header title="Inbox" subtitle="Requests for your team. Automated orders stay in your business system.">
        <button
          disabled={loading}
          onClick={() => {
            void load();
            void a.reload().catch(() => {});
          }}
        >
          <RefreshCw size={15} />
          {loading ? "Checking…" : "Refresh"}
        </button>
      </Header>
      <Alert error={error} />
      {!items && !error && <p role="status">Loading requests…</p>}
      {items && !items.length && (
        <div className="panel">
          <Empty title="No requests yet" hint="Send a test from Capabilities.">
            <button onClick={() => a.navigate("Capabilities")}>
              <InboxIcon size={16} />
              Go to capabilities
            </button>
          </Empty>
        </div>
      )}
      {!!items?.length && (
        <div className={"page-grid inbox-grid split" + (current && pane.detail ? " detail-open" : "")}>
          <div className="stack">
            {(items.length > 1 || query) && (
              <label className="search">
                <Search size={16} />
                <input
                  aria-label="Search requests"
                  type="search"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder="Search requests"
                />
              </label>
            )}
            <section className="panel ticket-list" aria-label="Requests">
              {!matches.length && (
                <Empty title="No matching requests" hint="Try another search.">
                  <button onClick={() => setQuery("")}>Clear search</button>
                </Empty>
              )}
              {matches.map((row) => (
                <button
                  key={row.reference}
                  aria-pressed={current?.reference === row.reference}
                  onClick={(event) => {
                    setSelected(row.reference);
                    pane.open(event.currentTarget);
                  }}
                >
                  <span>
                    <strong>{row.name}</strong>
                    <small>
                      {when(row.created)} · {row.channel} · {Object.values(row.inputs)[0]}
                    </small>
                  </span>
                  <span className={"pill " + (row.status === "pending" ? "pending" : "muted")}>
                    {row.status}
                  </span>
                </button>
              ))}
            </section>
          </div>
          {current && (
            <div>
              <button ref={pane.backRef} className="link list-back" onClick={pane.back}>
                <ArrowLeft size={17} />
                All requests
              </button>
              <Reply
                actions={a}
                drafts={drafts.current}
                key={current.reference}
                item={current}
                reload={load}
              />
            </div>
          )}
        </div>
      )}
    </>
  );
}
