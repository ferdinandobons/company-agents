import { useState } from "react";
import { ArrowLeft, ArrowRight, ChevronRight, Plus, X } from "lucide-react";
import { initial, slug, type Actions, type Capability, type Pair, type Question } from "./api";
import { Alert, Field, Modal, types, VersionNotice } from "./ui";
import { TestForm } from "./test-panel";

function Rows({ records, onChange }: { records: Pair[]; onChange: (records: Pair[]) => void }) {
  return (
    <section className="editor-group">
      <div>
        <h3>Lookup entries</h3>
        <p>Use public answers. Keys ignore case.</p>
      </div>
      {records.map((item, i) => (
        <div className="pair" key={i}>
          <Field
            label={"Key " + (i + 1)}
            value={item.key}
            placeholder="KIT-12"
            set={(key) => onChange(records.map((row, j) => (i === j ? { ...row, key } : row)))}
          />
          <Field
            label="Reply"
            value={item.value}
            max={1600}
            placeholder="Available for pickup"
            set={(value) => onChange(records.map((row, j) => (i === j ? { ...row, value } : row)))}
          />
          <button
            type="button"
            className="icon"
            aria-label={"Remove entry " + (i + 1)}
            disabled={records.length === 1}
            onClick={() => onChange(records.filter((_, j) => i !== j))}
          >
            <X size={15} />
          </button>
        </div>
      ))}
      <button
        type="button"
        className="compact"
        disabled={records.length >= 150}
        onClick={() => onChange([...records, { key: "", value: "" }])}
      >
        <Plus size={14} />
        Add entry
      </button>
    </section>
  );
}
function Questions({
  questions,
  onChange,
}: {
  questions: Question[];
  onChange: (fields: Question[]) => void;
}) {
  return (
    <section className="editor-group">
      <div>
        <h3>Details to collect</h3>
        <p>All fields required. Use fictional examples.</p>
      </div>
      {questions.map((item, i) => {
        const change = (x: Partial<Question>) =>
          onChange(questions.map((q, j) => (i === j ? { ...q, ...x } : q)));
        return (
          <div key={i} className="question-grid">
            <Field
              label={"Field " + (i + 1)}
              value={item.label}
              placeholder="Preferred date"
              set={(label) =>
                change({
                  label,
                  key: item.key === slug(item.label) ? slug(label) : item.key,
                })
              }
            />
            <Field
              label="Field ID"
              value={item.key}
              mono
              pattern="[a-z][a-z0-9_]{0,39}"
              max={40}
              placeholder="preferred_date"
              set={(key) => change({ key })}
            />
            <Field
              label="Example"
              value={item.example}
              placeholder="Next Friday"
              max={240}
              set={(example) => change({ example })}
            />
            <button
              type="button"
              className="icon"
              aria-label={"Remove field " + (i + 1)}
              disabled={questions.length === 1}
              onClick={() => onChange(questions.filter((_, j) => i !== j))}
            >
              <X size={15} />
            </button>
          </div>
        );
      })}
      <button
        type="button"
        className="compact"
        disabled={questions.length >= 8}
        onClick={() => onChange([...questions, { key: "", label: "", example: "" }])}
      >
        <Plus size={14} />
        Add field
      </button>
    </section>
  );
}

type EditorProps = {
  actions: Actions;
  original?: Capability;
  close: () => void;
  done: (id: string) => void;
};
export function Editor({ actions, original, close, done }: EditorProps) {
  const [cap, setCap] = useState<Capability | undefined>(original);
  const [step, setStep] = useState<"kind" | "config" | "test">(original ? "config" : "kind");
  const [busy, setBusy] = useState(false);
  const [discard, setDiscard] = useState(false);
  const [error, setError] = useState<unknown>();
  const [passed, setPassed] = useState(false);
  const base = actions.details.config;
  const canCancel = () => {
    if (busy) return;
    if (cap && JSON.stringify(cap) !== JSON.stringify(original ?? initial(cap.kind))) setDiscard(true);
    else close();
  };
  const go = (s: typeof step) => {
    setStep(s);
    setError(undefined);
    setPassed(false);
    setDiscard(false);
  };
  const conflict = cap && !original && base.capabilities.some((c) => c.id === cap.id);
  const save = async (enabled: boolean) => {
    if (!cap || busy || conflict) return;
    const updated = { ...cap, enabled };
    const capabilities = original
      ? base.capabilities.map((c) => (c.id === original.id ? updated : c))
      : [...base.capabilities, updated];
    setError(undefined);
    setBusy(true);
    try {
      await actions.save(
        { ...base, capabilities },
        enabled ? cap.name + " is enabled locally" : "Saved as a draft",
      );
      done(cap.id);
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  };
  if (discard)
    return (
      <Modal small title="Discard your changes?" close={() => setDiscard(false)}>
        <div className="modal-body">
          <p>Unsaved edits will be lost.</p>
        </div>
        <div className="modal-foot">
          <button onClick={() => setDiscard(false)}>Keep editing</button>
          <button className="danger" onClick={close}>
            Discard changes
          </button>
        </div>
      </Modal>
    );
  if (step === "kind" || !cap)
    return (
      <Modal title="Add a capability" close={close}>
        <div className="choices">
          {(Object.keys(types) as Capability["kind"][]).map((kind) => {
            if (kind === "connected") return null;
            if (kind === "feed" && !actions.details.feeds.length) return null;
            const item = types[kind];
            return (
              <button
                key={kind}
                onClick={() => {
                  setCap(initial(kind));
                  go("config");
                }}
              >
                <span className="glyph">
                  <item.icon size={21} />
                </span>
                <span>
                  <strong>{item.title}</strong>
                  <small>{item.help}</small>
                  <span className="example">{item.example}</span>
                </span>
                <ChevronRight size={17} />
              </button>
            );
          })}
        </div>
        <div className="choice-note">
          Need a business system?{" "}
          <button
            className="link"
            onClick={() => {
              close();
              actions.navigate("Connections");
            }}
          >
            Review a source <ArrowRight size={13} />
          </button>
        </div>
      </Modal>
    );
  if (step === "test")
    return (
      <Modal title="Test before enabling" subtitle={cap.name} close={canCancel}>
        <div className="modal-body stack">
          <TestForm
            cap={{ ...cap, enabled: false }}
            editor
            actions={actions}
            onPass={() => setPassed(true)}
            onStart={() => setPassed(false)}
          />
          <p className="hint">Local MCP clients can call enabled tools.</p>
          <Alert error={error} />
        </div>
        <VersionNotice details={actions.details} />
        <div className="modal-foot">
          <button disabled={busy} className="ghost push" onClick={() => go("config")}>
            <ArrowLeft size={15} />
            Back
          </button>
          <button disabled={busy} onClick={() => save(false)}>
            {original?.enabled ? "Save and disable" : "Save draft"}
          </button>
          <button className="primary" disabled={!passed || busy} onClick={() => save(true)}>
            {original?.enabled ? "Save changes" : "Enable locally"}
          </button>
        </div>
      </Modal>
    );
  return (
    <Modal
      title={original ? "Edit capability" : types[cap.kind].title}
      subtitle={original ? types[cap.kind].title : undefined}
      close={canCancel}
      wide
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!conflict) go("test");
        }}
      >
        <div className="modal-body stack">
          <div className="fields">
            <Field
              label="Name"
              value={cap.name}
              focus
              placeholder="Delivery area"
              set={(name) =>
                setCap({
                  ...cap,
                  name,
                  id: !original && cap.id === slug(cap.name) ? slug(name) : cap.id,
                })
              }
            />
            <Field
              label="Tool ID"
              hint="Use lowercase letters, numbers and underscores."
              value={cap.id}
              mono
              max={40}
              placeholder="delivery_area"
              pattern="[a-z][a-z0-9_]{0,39}"
              disabled={!!original}
              set={(id) => setCap({ ...cap, id })}
            />
          </div>
          {conflict && (
            <div role="alert" className="alert">
              This tool ID is taken. Choose a different one.
            </div>
          )}
          <Field
            label="Description"
            value={cap.description}
            max={240}
            placeholder="Explain where we deliver and when."
            set={(description) => setCap({ ...cap, description })}
          />
          {cap.kind === "answer" && (
            <Field
              area
              label="Answer"
              hint="Shared verbatim. Omit private details."
              max={1600}
              value={cap.answer}
              placeholder="We deliver within the city on weekdays."
              set={(answer) => setCap({ ...cap, answer })}
            />
          )}
          {cap.kind === "feed" && (
            <>
              <label className="field">
                <span>Approved data source</span>
                <select
                  required
                  value={cap.feed}
                  onChange={(event) => {
                    const feed = actions.details.feeds.find((row) => row.id === event.target.value);
                    setCap({
                      ...cap,
                      feed: feed?.id ?? "",
                      example_key: feed?.example_key ?? "",
                    });
                  }}
                >
                  <option value="">Choose a source</option>
                  {actions.details.feeds.map((feed) => (
                    <option key={feed.id} value={feed.id}>
                      {feed.name} ({feed.size} entries)
                    </option>
                  ))}
                </select>
              </label>
              <Field
                label="Lookup field"
                value={cap.label}
                placeholder="Product code"
                set={(label) => setCap({ ...cap, label })}
              />
              <Field
                label="Example key"
                value={cap.example_key}
                set={(example_key) => setCap({ ...cap, example_key })}
              />
            </>
          )}
          {cap.kind === "lookup" && (
            <>
              <Field
                label="Lookup field"
                value={cap.label}
                placeholder="Product code"
                set={(label) => setCap({ ...cap, label })}
              />
              <Rows records={cap.records} onChange={(records) => setCap({ ...cap, records })} />
            </>
          )}
          {cap.kind === "intake" && (
            <Questions questions={cap.fields} onChange={(fields) => setCap({ ...cap, fields })} />
          )}
          <Alert error={error} />
        </div>
        <VersionNotice details={actions.details} />
        <div className="modal-foot">
          {!original ? (
            <button type="button" className="ghost push" onClick={() => go("kind")}>
              <ArrowLeft size={15} />
              Back
            </button>
          ) : (
            <button type="button" className="ghost push" onClick={canCancel}>
              Cancel
            </button>
          )}
          <button
            type="button"
            disabled={!!conflict || busy}
            onClick={(e) => {
              if (e.currentTarget.form?.reportValidity()) void save(false);
            }}
          >
            {original?.enabled ? "Save and disable" : "Save draft"}
          </button>
          <button className="primary" type="submit" disabled={!!conflict || busy}>
            Test capability <ArrowRight size={15} />
          </button>
        </div>
      </form>
    </Modal>
  );
}
