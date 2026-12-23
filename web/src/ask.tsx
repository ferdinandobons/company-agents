import { useEffect, useRef, useState } from "react";
import { ArrowRight, Check, ChevronDown, MessageSquareText } from "lucide-react";
import { api, type Actions, type Details, type Result } from "./api";
import { Alert, Modal, Snippet } from "./ui";

type Session =
  { active: false } | { active: true; model: string; remote: boolean; remaining: number; limit: number };
type Answer = Result & {
  remote: boolean;
  model: string;
  remaining: number;
  limit: number;
  title?: string;
  tool?: string;
  fields?: Record<string, string>;
  inputs?: Record<string, string>;
  usage: { input: number; output: number };
};
function examples(d: Details) {
  const ideas = [
    ["request_rental", "Rent equipment", "Can I rent 2 projectors from 2027-01-12 to 2027-01-14?"],
    ["opening_hours", "Opening hours", "When are you open on weekdays?"],
    ["contact_details", "Contact details", "How can I reach your team?"],
    ["locations", "Locations", "Where are you located?"],
    ["business_info", "About us", "What does your business do?"],
    ["products_services", "Services", "Which services do you offer?"],
    ["request_quote", "Get a quote", "Could I get a quote for 6 lamps by 2027-01-12?"],
  ];
  return ideas.filter(([id]) => d.tools.some((t) => t.name === id)).slice(0, 2);
}
export function AgentButton({ actions: a, section = false }: { actions: Actions; section?: boolean }) {
  const [show, setShow] = useState(false);
  const key = a.details.workspace;
  const active = !!a.directory.modelWorkspaces?.includes(key);
  const ready = a.details.config.capabilities.some((c) => c.enabled);
  const trigger = active && ready && (
    <button type="button" className="primary" onClick={() => setShow(true)}>
      <MessageSquareText size={16} />
      Try a question
    </button>
  );
  return (
    <>
      {section ? (
        <section className="panel pad stack">
          <h2>Customer questions</h2>
          <div className="row spread">
            <strong>Optional model</strong>
            <span className="state">{active ? "Connected" : "Off"}</span>
          </div>
          {active ? (
            <p>
              {ready
                ? "Try a customer question. Direct tools stay free of model calls."
                : "Enable a capability to try a question."}
            </p>
          ) : (
            <p>Start a private session on the host to try customer questions. Direct tools work offline.</p>
          )}
          {trigger}
          <details className="json">
            <summary>
              {active ? "End session" : "Connect a model"}
              <ChevronDown size={16} />
            </summary>
            <p>
              {active
                ? "This stops the current model process. Temporary sessions expire after 12 hours. A managed service can start again."
                : "Use a model already running on this computer. Replace NAME with its model ID."}
            </p>
            <Snippet
              code={
                "./companyagents -w " +
                key +
                (active ? " model-stop" : " model-session --provider local --model NAME")
              }
            />
            {!active && (
              <>
                <p>
                  For DeepSeek Flash, enter your API key at the hidden terminal prompt. The default limit is
                  six paid calls.
                </p>
                <Snippet code={"./companyagents -w " + key + " model-session --provider deepseek"} />
              </>
            )}
          </details>
        </section>
      ) : (
        trigger
      )}
      {show && <Ask key={key} actions={a} close={() => setShow(false)} />}
    </>
  );
}
function Ask({ actions: a, close }: { actions: Actions; close: () => void }) {
  const d = a.details;
  const [status, setStatus] = useState<Session>();
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<Answer>();
  const [error, setError] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  const answer = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const pending = useRef(false);
  const reading = useRef(0);
  const sync = async () => {
    const current = ++reading.current;
    try {
      const state = await api<Session>(d.workspace + "/model");
      if (reading.current === current) setStatus(state);
    } catch (e) {
      if (reading.current !== current) return;
      setStatus(undefined);
      setError(e);
    }
  };
  useEffect(() => {
    if (!pending.current) void sync();
    return () => {
      ++reading.current;
    };
  }, [d.workspace, a.tick]);
  useEffect(() => {
    if (result || error) answer.current?.scrollIntoView({ block: "nearest" });
  }, [result, error]);
  const ask = async () => {
    if (pending.current || !question.trim() || !status?.active || !status.remaining) return;
    ++reading.current;
    pending.current = true;
    setBusy(true);
    setError(undefined);
    setResult(undefined);
    try {
      const reply = await api<Answer>(d.workspace + "/query", {
        question: question.trim(),
        revision: d.revision,
        confirm_paid: status.remote,
        expected_provider: status.remote ? "deepseek" : "local",
      });
      setStatus({
        active: true,
        remote: reply.remote,
        model: reply.model,
        remaining: reply.remaining,
        limit: reply.limit,
      });
      setResult(reply);
    } catch (e) {
      setError(e);
      await sync();
    } finally {
      pending.current = false;
      setBusy(false);
    }
  };
  const again = () => {
    setResult(undefined);
    setError(undefined);
    input.current?.focus();
    input.current?.select();
  };
  const ideas = examples(d);
  const blocked = !status?.active || !status.remaining;
  return (
    <Modal
      title="Try your company agent"
      subtitle={d.config.business.name}
      close={() => {
        if (!busy) close();
      }}
    >
      <div className="modal-body stack">
        <div className="row spread ask-status">
          <strong>{status?.active ? status.model : "Model session"}</strong>
          <small role="status">
            {status?.active
              ? status.remaining + " of " + status.limit + " calls left"
              : status === undefined
                ? error
                  ? "Unavailable"
                  : "Checking…"
                : "Session ended"}
          </small>
        </div>
        {status?.active === false && <p>Start a new session in Settings.</p>}
        {status?.active && !status.remaining && <p>Model limit reached. You can still use direct tools.</p>}
        <label className="stack ask-field">
          <span className="row">
            <img src="/assets/customer.svg" alt="" width="20" height="20" />
            Customer question
          </span>
          <textarea
            autoComplete="off"
            spellCheck={false}
            ref={input}
            rows={3}
            maxLength={240}
            placeholder="What would a customer ask?"
            value={question}
            disabled={busy}
            onChange={(e) => {
              setQuestion(e.target.value.replace(/[\n\r]+/g, " "));
              setResult(undefined);
              setError(undefined);
            }}
          />
        </label>
        {!result && !blocked && (
          <>
            {!!ideas.length && (
              <div className="row ask-ideas">
                {ideas.map(([id, label, value]) => (
                  <button
                    className="compact"
                    key={id}
                    disabled={busy}
                    onClick={() => {
                      setQuestion(value);
                      setError(undefined);
                    }}
                  >
                    {label}
                  </button>
                ))}
              </div>
            )}
            <p className="hint">
              {status?.active && status.remote
                ? "One paid call shares this question, public tool names and field labels with DeepSeek."
                : "This question goes to your local model."}{" "}
              Use fictional data.
            </p>
          </>
        )}
        <div ref={answer} aria-live="polite">
          <Alert error={error} />
          {result && (
            <section className="agent-reply stack">
              <div className="row spread">
                <h3 className="row">
                  <img src="/assets/mark.svg?v=10" alt="" width="20" height="20" />
                  {result.title ?? "More details needed"}
                </h3>
                {result.status === "preview" && <span className="state">Preview</span>}
              </div>
              {!!result.fields && !!Object.keys(result.fields).length && (
                <dl className="answer-values">
                  {Object.entries(result.fields).map(([id, label]) => (
                    <div key={id}>
                      <dt>{label}</dt>
                      <dd>{result.inputs?.[id] ?? "Missing"}</dd>
                    </div>
                  ))}
                </dl>
              )}
              <p>{result.text}</p>
              <small>
                {result.usage.input} input tokens · {result.usage.output} output tokens
              </small>
            </section>
          )}
        </div>
      </div>
      <div className="modal-foot">
        {result ? (
          <>
            {!blocked && <button onClick={again}>Ask another</button>}
            <button className="primary" onClick={close}>
              <Check size={16} />
              Done
            </button>
          </>
        ) : (
          <>
            <button onClick={close} disabled={busy}>
              Close
            </button>
            {(!blocked || !status) && (
              <button className="primary" disabled={busy || blocked || !question.trim()} onClick={ask}>
                {busy ? "Asking…" : status?.active && status.remote ? "Ask DeepSeek" : "Ask local model"}
                <ArrowRight size={16} />
              </button>
            )}
          </>
        )}
      </div>
    </Modal>
  );
}
