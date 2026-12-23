import { useEffect, useRef, useState } from "react";
import { ArrowRight, Check, CircleCheck, CircleHelp, FlaskConical, Inbox, Play } from "lucide-react";
import { api, when, samples, type Actions, type Capability, type Result, type Inputs } from "./api";
import { Alert, Field, JsonView, types } from "./ui";
import { ServicePolicy } from "./service-policy";

function Reply({ result, fieldsOnly }: { result: Result; fieldsOnly: boolean }) {
  const success = result.passed ?? true;
  return (
    <div className={"reply " + (!success ? "warning" : "")} role="status">
      <div className="row spread">
        <strong>
          <img alt="" width="17" height="17" src="/assets/mark.svg?v=10" />
          {fieldsOnly ? "Local check" : "Agent response"}
        </strong>
        <span className="status-text">
          {success ? <Check size={14} /> : <CircleHelp size={14} />}
          {!success
            ? "Check input"
            : result.status === "pending"
              ? "Sent"
              : fieldsOnly
                ? "Fields checked"
                : "Passed"}
        </span>
      </div>
      <p>{result.text}</p>
      {result.as_of && <small>Source last updated {when(result.as_of)}</small>}
      {result.status === "pending" && <small>Saved in the local inbox.</small>}
      <JsonView title="Response data" value={result} />
    </div>
  );
}

type FormProps = {
  cap: Capability;
  actions: Actions;
  editor?: boolean;
  onPass?: () => void;
  onStart?: () => void;
};
export function TestForm({ cap, actions, editor = false, onPass, onStart }: FormProps) {
  const { details: d } = actions;
  const [values, setValues] = useState<Inputs>(() => samples(cap));
  const [result, setResult] = useState<Result>();
  const [busy, setBusy] = useState("");
  const [error, setError] = useState<unknown>();
  const [ack, setAck] = useState(false);
  const receiptId = useRef(crypto.randomUUID());
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  const update = (key: string, value: string | number) => {
    setValues((v) => ({ ...v, [key]: value }));
    setResult(undefined);
    setError(undefined);
    setAck(false);
    receiptId.current = crypto.randomUUID();
    onStart?.();
  };
  const perform = async (kind: "test" | "send") => {
    if (busy) return;
    setError(undefined);
    setBusy(kind);
    const base = d.workspace + "/";
    try {
      let reply: Result;
      if (kind === "send") {
        reply = await api<Result>(base + "invoke", {
          capability_id: cap.id,
          revision: d.revision,
          inputs: { ...values, request_id: receiptId.current },
        });
        await actions.reload("Request saved to the local inbox");
      } else {
        onStart?.();
        setResult(undefined);
        setAck(false);
        reply = await api<Result>(base + "test", {
          revision: d.revision,
          capability: cap,
          inputs: values,
        });
      }
      if (!alive.current) return;
      setResult(reply);
      if (reply.passed) onPass?.();
    } catch (e) {
      setError(e);
    } finally {
      setBusy("");
    }
  };
  return (
    <div className="test-form">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void perform("test");
        }}
      >
        <fieldset disabled={!!busy}>
          {cap.kind === "answer" && (
            <div className="answer-text">
              <span className="mini-label">Configured answer</span>
              <p>{cap.answer}</p>
            </div>
          )}
          {cap.kind === "feed" && (
            <>
              <Field label={cap.label} value={String(values.key ?? "")} set={(v) => update("key", v)} />
              <small>Reads one record from {cap.feed}.</small>
            </>
          )}
          {cap.kind === "lookup" && (
            <>
              <Field
                label={cap.label}
                value={String(values.key ?? "")}
                set={(v) => update("key", v)}
                placeholder="Enter a lookup key"
              />
              <div className="quick-values">
                <span>Try</span>
                {cap.records.slice(0, 3).map((record) => (
                  <button
                    type="button"
                    className={record.key === values.key ? "sample selected" : "sample"}
                    key={record.key}
                    onClick={() => update("key", record.key)}
                  >
                    {record.key}
                  </button>
                ))}
              </div>
            </>
          )}
          {cap.kind === "connected" &&
            cap.fields.map((field) => (
              <label key={field.key} className="field">
                <span>{field.label}</span>
                {field.choices.length ? (
                  <select
                    required
                    value={String(values[field.key] ?? "")}
                    onChange={(e) => update(field.key, e.currentTarget.value)}
                  >
                    {field.choices.map((value) => (
                      <option key={value} value={value}>
                        {value}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    required
                    type={field.format === "quantity" ? "text" : field.format}
                    inputMode={field.format === "quantity" ? "numeric" : undefined}
                    pattern={field.format === "quantity" ? "[1-9][0-9]{0,8}" : undefined}
                    maxLength={field.format === "quantity" ? 9 : 240}
                    autoComplete="off"
                    value={String(values[field.key] ?? "")}
                    onChange={(e) => update(field.key, e.currentTarget.value)}
                  />
                )}
              </label>
            ))}
          {cap.kind === "intake" &&
            cap.fields.map((field) => (
              <Field
                key={field.key}
                label={field.label}
                max={240}
                value={String(values[field.key] ?? "")}
                set={(v) => update(field.key, v)}
              />
            ))}
          <button type="submit" className="primary full">
            <Play size={15} strokeWidth={2.2} />
            {busy === "test" ? "Testing…" : cap.kind === "connected" ? "Check fields" : "Run test"}
          </button>
        </fieldset>
      </form>
      <Alert error={error} />
      {!result && !error && (
        <p className="test-hint">
          {cap.kind === "connected"
            ? "This checks the fields only. Ask your coding agent to test the connection."
            : cap.kind === "intake"
              ? "Testing does not send a request."
              : "This test uses local data."}
        </p>
      )}
      {result && <Reply result={result} fieldsOnly={cap.kind === "connected"} />}
      {!editor && result?.passed && cap.enabled && cap.kind === "intake" && !cap.paused && (
        <>
          {!ack ? (
            <button className="full" onClick={() => setAck(true)}>
              <Inbox size={16} /> Send to inbox
            </button>
          ) : (
            <div className="notice stack">
              <strong>Save this local request?</strong>
              <small>The inputs will be saved for staff review until removed.</small>
              <div className="row">
                <button disabled={!!busy} onClick={() => setAck(false)}>
                  Cancel
                </button>
                <button disabled={!!busy} className="primary" onClick={() => perform("send")}>
                  Confirm
                </button>
              </div>
            </div>
          )}
        </>
      )}
      {result?.status === "pending" && (
        <button className="link" onClick={() => actions.navigate("Inbox", result.reference)}>
          Open inbox <ArrowRight size={14} />
        </button>
      )}
    </div>
  );
}

export function TestPanel({
  cap,
  actions,
  edit,
  enable,
}: {
  cap: Capability;
  actions: Actions;
  edit: () => void;
  enable: () => void;
}) {
  const [ready, setReady] = useState(false);
  return (
    <section className="panel test-panel" aria-label="Test capability">
      <header className="test-head">
        <div className="row">
          <FlaskConical size={17} strokeWidth={1.9} />
          Test panel
        </div>
      </header>
      <div className="test-body">
        <div className="row spread aligned">
          <h2>{cap.name}</h2>
          {cap.kind !== "connected" && (
            <button className="link" onClick={edit}>
              Edit
            </button>
          )}
        </div>
        <p className="subtle">
          {types[cap.kind].label} <span>·</span> {cap.enabled ? "Enabled" : "Draft preview"}
        </p>
        {cap.kind === "connected" && <ServicePolicy cap={cap} />}
        <TestForm
          cap={cap}
          actions={actions}
          onPass={() => {
            setReady(true);
            if (!actions.details.tested.includes(cap.id)) void actions.reload().catch(() => {});
          }}
          onStart={() => setReady(false)}
        />
        {!cap.enabled && ready && (
          <button className="full" onClick={enable}>
            <CircleCheck size={15} />
            Enable locally
          </button>
        )}
      </div>
    </section>
  );
}
