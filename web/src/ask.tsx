import { useEffect, useRef, useState } from "react";
import { ArrowRight, Check, ChevronDown, MessageSquareText } from "lucide-react";
import { api, type Actions, type Details, type Result } from "./api";
import { Alert, Modal, Snippet } from "./ui";

type ModelStatus = {
  remote: boolean;
  model: string;
  model_port?: number;
  remaining: number;
  limit: number;
  service: boolean;
};
type Session = { active: false } | ({ active: true } & ModelStatus);
type Answer = Result &
  ModelStatus & {
    title?: string;
    tool?: string;
    fields?: Record<string, string>;
    inputs?: Record<string, string>;
    usage: { input: number; output: number };
  };
function guestServices(d: Details) {
  return d.config.capabilities.filter(
    (c) =>
      c.enabled && !(c.kind === "intake" && c.paused) && (c.kind !== "connected" || c.access === "guest"),
  );
}
function examples(services: ReturnType<typeof guestServices>) {
  const ideas = [
    ["request_rental", "Rent equipment", "Can I rent 2 projectors from 2027-01-12 to 2027-01-14?"],
    ["opening_hours", "Opening hours", "When are you open on weekdays?"],
    ["contact_details", "Contact details", "How can I reach your team?"],
    ["locations", "Locations", "Where are you located?"],
    ["business_info", "About us", "What does your business do?"],
    ["products_services", "Services", "Which services do you offer?"],
    ["request_quote", "Get a quote", "Could I get a quote for 6 lamps by 2027-01-12?"],
  ];
  return ideas.filter(([id]) => services.some((c) => c.id === id)).slice(0, 2);
}
export function AgentButton({ actions: a, section = false }: { actions: Actions; section?: boolean }) {
  const [show, setShow] = useState(false);
  const key = a.details.workspace;
  const active = !!a.directory.modelWorkspaces?.includes(key);
  const ready = guestServices(a.details).length > 0;
  const [session, setSession] = useState<Session>();
  const [error, setError] = useState<unknown>();
  useEffect(() => {
    if (!active || !section || show) return;
    let current = true;
    void api<Session>(key + "/model")
      .then((info) => {
        if (current) {
          setSession(info);
          setError(undefined);
        }
      })
      .catch((e) => {
        if (current) {
          setSession(undefined);
          setError(e);
        }
      });
    return () => {
      current = false;
    };
  }, [key, active, section, show, a.tick]);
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
          <h2>AI model</h2>
          <div className="row spread">
            <strong>{active && session?.active ? session.model : "Customer questions"}</strong>
            <span className="state">
              {active
                ? session?.active
                  ? session.remote
                    ? "DeepSeek"
                    : "Local model"
                  : error
                    ? "Unavailable"
                    : session
                      ? "Off"
                      : "Checking…"
                : "Off"}
            </span>
          </div>
          {active && <Alert error={error} />}
          {active && session?.active && (
            <small>
              {session.remaining} of {session.limit} calls left.{" "}
              {session.service
                ? "This allowance is shared across service restarts."
                : "This allowance belongs to this temporary session."}
            </small>
          )}
          {active ? (
            <p>
              {ready
                ? "Try a guest question. Direct tool calls skip the model."
                : "Enable a guest service to try a question."}
            </p>
          ) : (
            <p>A model helps with free-text questions. Customers can call tools directly without one.</p>
          )}
          {trigger}
          <details className="json">
            <summary>
              {active ? "Manage the model" : "Connect a model"}
              <ChevronDown size={16} />
            </summary>
            <p>
              {active
                ? session?.active && session.service
                  ? "Ask your coding agent to stop the managed service on the server. Restarting it keeps the same allowance."
                  : "Run this on the server to end a temporary session. This can interrupt customer questions."
                : "Run a temporary session on the server. Replace NAME with the ID of an installed model."}
            </p>
            {(!active || (session?.active && !session.service)) && (
              <Snippet
                code={
                  "./companyagents -w " +
                  key +
                  (active ? " model-stop" : " model-session --provider local --model NAME")
                }
              />
            )}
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
        expected_model: status.model,
        expected_service: status.service
          ? { model: status.model, limit: status.limit, model_port: status.model_port }
          : undefined,
      });
      setStatus({
        active: true,
        remote: reply.remote,
        model: reply.model,
        model_port: reply.model_port,
        remaining: reply.remaining,
        limit: reply.limit,
        service: reply.service,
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
  const services = guestServices(d);
  const ideas = examples(services);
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
        {status?.active === false && <p>See Settings for instructions to start a model on the server.</p>}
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
            <details className="json">
              <summary>
                Guest services in this preview ({services.length}) <ChevronDown size={15} />
              </summary>
              <p>
                Includes enabled guest services even if they are private to this server. Orders and staff
                requests are simulated.
              </p>
              <ul>
                {services.map((c) => (
                  <li key={c.id}>
                    {c.name} <code>{c.id}</code>
                  </li>
                ))}
              </ul>
            </details>
            <p className="hint">
              {status?.active && status.remote
                ? "One paid call sends your question and all enabled guest service IDs, names, purposes and field labels to DeepSeek, including unpublished services."
                : "Your local model receives the question and guest service details."}{" "}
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
