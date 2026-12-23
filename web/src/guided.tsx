import { useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CircleCheck,
  ChevronDown,
  ChevronRight,
  Play,
  Settings2,
  Terminal,
} from "lucide-react";
import { api, samples, type Actions, type Capability, type Result } from "./api";
import { existingTool, newTool, common, specialized, type Starter } from "./starters";
import { Alert, Field, Modal } from "./ui";

export function Steps({ step, labels }: { step: number; labels: string[] }) {
  return (
    <ol className="steps-bar" aria-label="Setup progress">
      {labels.map((label, i) => (
        <li key={label} aria-current={i === step ? "step" : undefined} className={i <= step ? "active" : ""}>
          <span>{i < step ? <Check size={14} /> : i + 1}</span>
          {label}
        </li>
      ))}
    </ol>
  );
}

export function StarterOptions({ actions }: { actions: Actions }) {
  const option = (item: Starter) => {
    const existing = existingTool(item, actions.details);
    return (
      <button key={item.id} type="button" onClick={() => actions.addCapability(item)}>
        <item.icon size={18} />
        <span>{item.label}</span>
        {existing && <span className="sr">{existing.enabled ? "Already enabled" : "Draft available"}</span>}
      </button>
    );
  };
  return (
    <div>
      <div className="starter-options" role="group" aria-label="Common tasks">
        {common.map(option)}
      </div>
      <details className="more-templates">
        <summary>
          More templates
          <ChevronDown size={16} />
        </summary>
        <div className="starter-options extra">{specialized.map(option)}</div>
      </details>
    </div>
  );
}

function Details({
  item,
  cap,
  change,
  actions,
}: {
  item: Starter;
  cap: Capability;
  change: (value: Capability) => void;
  actions: Actions;
}) {
  const feeds = actions.details.feeds;
  if (cap.kind === "intake" && item.kind === "intake")
    return (
      <>
        <div>
          <h3>What should customers provide?</h3>
          <p>Every selected field is required. Your team reviews requests in Inbox.</p>
        </div>
        <div className="guided-fields">
          {item.fields.map((field) => {
            const selected = cap.fields.some((f) => f.key === field.key);
            return (
              <label key={field.key}>
                <input
                  type="checkbox"
                  checked={selected}
                  onChange={(e) => {
                    const keep = new Set(cap.fields.map((f) => f.key));
                    if (e.target.checked) keep.add(field.key);
                    else keep.delete(field.key);
                    change({
                      ...cap,
                      fields: item.fields
                        .filter((f) => keep.has(f.key))
                        .map(({ key, label, example }) => ({ key, label, example })),
                    });
                  }}
                />
                <strong>{field.label}</strong>
                <small>{field.example}</small>
              </label>
            );
          })}
        </div>
        <small>
          {cap.fields.length
            ? "The test uses the examples on the right. It won’t send a request."
            : "Choose at least one field."}
        </small>
      </>
    );
  if (cap.kind === "answer" && item.kind === "answer")
    return (
      <>
        <Field
          label={item.question}
          hint={item.hint}
          placeholder={item.example}
          area
          max={1600}
          value={cap.answer}
          set={(answer) => change({ ...cap, answer })}
        />
      </>
    );
  if (cap.kind === "lookup" || cap.kind === "feed") {
    const base = {
      name: cap.name,
      id: cap.id,
      enabled: false,
      description: cap.description,
      label: cap.label,
    };
    return (
      <>
        {feeds.length > 0 && (
          <label className="field">
            <span>Where should the agent look?</span>
            <select
              value={cap.kind === "feed" ? cap.feed : ""}
              onChange={(event) => {
                const feed = feeds.find((f) => f.id === event.target.value);
                change(
                  feed
                    ? { ...base, kind: "feed", feed: feed.id, example_key: feed.example_key }
                    : { ...base, kind: "lookup", records: [{ key: "", value: "" }] },
                );
              }}
            >
              <option value="">Enter one product</option>
              {feeds.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name} · {f.size} items
                </option>
              ))}
            </select>
          </label>
        )}
        {cap.kind === "feed" ? (
          <>
            <Field
              label="Test product code"
              value={cap.example_key}
              set={(example_key) => change({ ...cap, example_key })}
            />
            <small>Reads the last synced list. Check the reply before enabling.</small>
          </>
        ) : (
          <>
            <p>
              Start with one product. You can add more in Capabilities or ask an assistant to connect a
              catalog.
            </p>
            <Field
              label="Product code"
              value={cap.records[0].key}
              placeholder="LMP-04"
              set={(key) => change({ ...cap, records: [{ ...cap.records[0], key }] })}
            />
            <Field
              label="Public reply"
              value={cap.records[0].value}
              placeholder="Available for pickup."
              max={1600}
              set={(value) => change({ ...cap, records: [{ ...cap.records[0], value }] })}
            />
          </>
        )}
      </>
    );
  }
  return null;
}

function Review({ cap, result }: { cap: Capability; result: Result }) {
  const entries =
    cap.kind === "intake"
      ? cap.fields.map((f) => [f.label, f.example])
      : cap.kind === "answer"
        ? []
        : [["Product code", String(samples(cap).key)]];
  return (
    <>
      <div className="row spread">
        <h3>{cap.name}</h3>
        <span className="status-text">
          <CircleCheck size={16} />
          Test passed
        </span>
      </div>
      {entries.length > 0 && (
        <dl className="ticket-fields">
          {entries.map(([key, value]) => (
            <div key={key}>
              <dt>{key}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      )}
      <div className="answer-text">
        <h3>Agent response</h3>
        <p>{result.text}</p>
        {result.as_of && <small>Last synced {new Date(result.as_of).toLocaleString("en-GB")}</small>}
      </div>
      <div className="notice">
        {cap.kind === "intake"
          ? "Once enabled, local agents can send requests to Inbox. Your team decides what to confirm."
          : "Once enabled, connected local agents can read this information."}
      </div>
    </>
  );
}

type BuilderProps = {
  actions: Actions;
  start: Starter | "choose";
  close: () => void;
  manual: () => void;
  assistant: (goal: string) => void;
};
export function Guided({ actions: a, start, close, manual, assistant }: BuilderProps) {
  const [item, setItem] = useState<Starter | undefined>(start === "choose" ? undefined : start);
  const [cap, setCap] = useState<Capability | undefined>(() =>
    start === "choose" ? undefined : newTool(start),
  );
  const [result, setResult] = useState<Result>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const existing = item && existingTool(item, a.details);
  const first = a.details.config.capabilities.length === 0;
  const labels = ["Choose", "Details", "Review"];
  const select = (value: Starter) => {
    setItem(value);
    setCap(newTool(value));
    setError(undefined);
  };
  const option = (s: Starter) => {
    const tool = existingTool(s, a.details);
    return (
      <button key={s.id} onClick={() => select(s)}>
        <s.icon size={19} />
        <span>{s.name}</span>
        {tool && <small>{tool.enabled ? "Enabled" : "Draft"}</small>}
        <ChevronRight size={16} />
      </button>
    );
  };
  if (!cap || !item)
    return (
      <Modal title="Add a capability" close={close}>
        <div className="modal-body stack">
          <Steps labels={labels} step={0} />
          <div>
            <h3>{first ? "What should your agent do first?" : "Choose a starting point"}</h3>
            <p>{a.details.config.business.name} · Local workspace</p>
          </div>
          <div>
            <div className="starter-list">{common.map(option)}</div>
            <details className="more-templates">
              <summary>
                More templates
                <ChevronDown size={16} />
              </summary>
              <div className="starter-list">{specialized.map(option)}</div>
            </details>
          </div>
          <button className="primary full" onClick={() => assistant("")}>
            <Terminal size={17} />
            Describe a custom task
          </button>
        </div>
        <div className="modal-foot">
          <button className="ghost push" onClick={close}>
            Later
          </button>
          <button onClick={manual}>
            <Settings2 size={16} />
            Add manually
          </button>
        </div>
      </Modal>
    );
  const navigate = (id: string) => {
    close();
    a.navigate("Capabilities", id);
  };
  if (existing)
    return (
      <Modal title={existing.name} close={close}>
        <div className="modal-body stack">
          <h3>
            {existing.enabled ? "This capability is already enabled" : "You have a draft for this task"}
          </h3>
          <p>{existing.description}</p>
          <p>Open it to test the reply or change the details.</p>
          <button onClick={() => assistant(item.prompt)}>
            <Terminal size={16} />
            Ask an assistant for changes
          </button>
        </div>
        <div className="modal-foot">
          <button className="ghost push" onClick={() => setItem(undefined)}>
            Back
          </button>
          <button className="primary" onClick={() => navigate(existing.id)}>
            {existing.enabled ? "Open capability" : "Continue draft"}
            <ArrowRight size={16} />
          </button>
        </div>
      </Modal>
    );
  const test = async (tool: Capability) => {
    if (busy) return;
    setError(undefined);
    setBusy(true);
    try {
      const reply = await api<Result>(a.details.workspace + "/test", {
        revision: a.details.revision,
        capability: tool,
        inputs: samples(tool),
      });
      if (reply.passed) setResult(reply);
      else setError(new Error(reply.text));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  const save = async (tool: Capability, enabled: boolean) => {
    if (busy || !result?.passed) return;
    setBusy(true);
    setError(undefined);
    try {
      const config = a.details.config;
      await a.save(
        { ...config, capabilities: [...config.capabilities, { ...tool, enabled }] },
        enabled ? tool.name + " enabled locally" : "Draft saved",
      );
      navigate(tool.id);
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  };
  return (
    <Modal
      title={result ? "Review and enable" : item.name}
      close={() => {
        if (!busy) close();
      }}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!result) void test(cap);
        }}
      >
        <div className="modal-body stack" key={result ? "review" : "details"}>
          <Steps step={result ? 2 : 1} labels={labels} />
          {result ? (
            <Review cap={cap} result={result} />
          ) : (
            <>
              <fieldset disabled={busy}>
                <Details
                  cap={cap}
                  item={item}
                  change={(value) => {
                    setCap(value);
                    setError(undefined);
                  }}
                  actions={a}
                />
              </fieldset>
              <button
                type="button"
                disabled={busy}
                className="guided-assistant"
                onClick={() => assistant(item.prompt)}
              >
                <Terminal size={16} />
                Customize with an assistant
                <ChevronRight size={15} />
              </button>
            </>
          )}
          <Alert error={error} />
        </div>
        <div className="modal-foot">
          <button
            type="button"
            className="ghost push"
            disabled={busy}
            onClick={() => {
              setError(undefined);
              if (result) setResult(undefined);
              else setItem(undefined);
            }}
          >
            <ArrowLeft size={15} />
            Back
          </button>
          {result ? (
            <>
              <button type="button" disabled={busy} onClick={() => save(cap, false)}>
                Save draft
              </button>
              <button type="button" className="primary" disabled={busy} onClick={() => save(cap, true)}>
                Enable locally
              </button>
            </>
          ) : (
            <button
              className="primary"
              type="submit"
              disabled={busy || (cap.kind === "intake" && !cap.fields.length)}
            >
              <Play size={15} />
              {busy ? "Testing…" : "Test and review"}
            </button>
          )}
        </div>
      </form>
    </Modal>
  );
}
