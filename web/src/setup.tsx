import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  Check,
  ChevronDown,
  CircleCheck,
  Copy,
  FileCheck2,
  MessageSquarePlus,
  Plus,
  RefreshCw,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import { api, firstReview, when, type Actions, type Capability, type Inputs, type Result } from "./api";
import { Alert, Field, Glyph, JsonView, Modal, Snippet, types } from "./ui";
import { AccessButton } from "./access";
import { AgentButton } from "./ask";
import { StarterOptions } from "./guided";
import { existingTool, extendPrompt, matchingStarters } from "./starters";

type Brief = {
  tools?: string[];
  tests?: number;
  question?: string;
  id: string;
  text: string;
  origin: "assistant" | "operator";
  status: "waiting" | "question" | "review" | "approved" | "dismissed";
  updated: string;
  feedback: string | null;
  version: number;
  applied_revision: number | null;
};
type Report = {
  id: string;
  name: string;
  effect: string;
  before: Capability | null;
  feed_version: number | null;
  tests: { inputs: Inputs; output: Result }[];
};
type Job = Brief & {
  outdated: boolean;
  dialogue: { role: "operator" | "assistant"; text: string; choices: string[] }[];
  prompt: string;
  assistant: object;
  proposal: null | {
    plan: { summary: string; revision: number; changes: { capability: Capability }[] };
    reports: Report[];
  };
};
const labels = {
  question: "Needs your input",
  waiting: "Waiting for assistant",
  review: "Ready for review",
  approved: "Approved",
  dismissed: "Dismissed",
};
function Handoff({ job, actions: a }: { job: Job; actions: Actions }) {
  const [client, setClient] = useState<"Codex" | "Claude Code" | "Other">("Codex");
  const [copied, setCopied] = useState(false);
  const [manual, setManual] = useState(false);
  const command =
    "./company -w " +
    a.details.workspace +
    " assist " +
    (client === "Codex" ? "codex" : "claude") +
    " " +
    job.id;
  return (
    <div className="stack handoff">
      <h3>Choose an assistant</h3>
      <div className="tabs" role="group" aria-label="Coding assistant">
        {(["Codex", "Claude Code", "Other"] as const).map((item) => (
          <button key={item} aria-pressed={client === item} onClick={() => setClient(item)}>
            {item}
          </button>
        ))}
      </div>
      <div className="stack">
        <p>
          Paste into {client === "Other" ? "your assistant" : client} with this project open. Nothing is sent
          automatically.
        </p>
        <button
          className="primary full"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(job.prompt);
              setCopied(true);
            } catch {
              setManual(true);
            }
          }}
        >
          {copied ? <Check size={16} /> : <Copy size={16} />}
          {copied ? "Instructions copied" : "Copy instructions"}
        </button>
        {manual && <Snippet code={job.prompt} />}
      </div>
      <details className="json">
        <summary>
          Read instructions
          <ChevronDown size={15} />
        </summary>
        <p>{job.prompt}</p>
      </details>
      {client !== "Other" && (
        <details className="json">
          <summary>
            <Terminal size={15} />
            Open a terminal session
            <ChevronDown size={15} />
          </summary>
          <p>Run from the project folder. {client} usage charges may apply.</p>
          <Snippet code={command} />
        </details>
      )}
      <JsonView
        title="Setup server for MCP clients"
        value={{ mcpServers: { company_setup: job.assistant } }}
      />
    </div>
  );
}

function Conversation({ actions: a, close }: { actions: Actions; close: () => void }) {
  const [client, setClient] = useState<"codex" | "claude">("codex");
  const key = a.details.workspace;
  const instructions =
    "Follow AGENTS.md for workspace " +
    key +
    ". " +
    extendPrompt +
    " Show the tests here. Wait for my approval of that exact version, then apply it locally and verify the customer tools.";
  return (
    <Modal
      title="Use a coding assistant"
      subtitle={"Workspace · " + a.details.config.business.name}
      close={close}
    >
      <div className="modal-body stack">
        <h3>Existing conversation</h3>
        <p>Paste this with the project open. Add your goal.</p>
        <Snippet code={instructions} label="Copy instructions" />
        <h3>New session</h3>
        <p>Run from the project folder to connect the setup tools.</p>
        <div className="tabs" role="group" aria-label="Coding assistant">
          <button aria-pressed={client === "codex"} onClick={() => setClient("codex")}>
            Codex
          </button>
          <button aria-pressed={client === "claude"} onClick={() => setClient("claude")}>
            Claude Code
          </button>
        </div>
        <Snippet code={"./company -w " + key + " assist " + client} />
        <small>Your assistant’s permissions and usage charges apply.</small>
      </div>
      <div className="modal-foot">
        <button onClick={close}>Done</button>
      </div>
    </Modal>
  );
}
function Evidence({ job }: { job: Job }) {
  const pack = job.proposal!;
  return (
    <div className="stack">
      <div className="approval-summary">
        <div className="row">
          <ShieldCheck size={17} />
          Proposed changes
        </div>
        <p>{pack.plan.summary}</p>
      </div>
      {pack.reports.map((report, i) => {
        const cap = pack.plan.changes[i].capability;
        return (
          <section className="evidence" key={report.id}>
            <div className="row">
              <Glyph cap={cap} />
              <div>
                <h3>{report.name}</h3>
                <small>
                  {report.before ? "Update" : "Add"} · {types[cap.kind].label}
                </small>
              </div>
            </div>
            <p>{report.effect}</p>
            {report.feed_version !== null && <small>Snapshot v{report.feed_version}</small>}
            {cap.kind === "intake" && (
              <div className="quick-values">
                {cap.fields.map((field) => (
                  <span className="sample" key={field.key}>
                    {field.label}
                  </span>
                ))}
              </div>
            )}
            {report.tests.map((t, j) => (
              <div className="test-evidence" key={j}>
                <div className="row">
                  <CircleCheck size={15} />
                  <strong>Passed</strong>
                  <span>{Object.values(t.inputs).join(" · ") || "No inputs"}</span>
                </div>
                <p>{t.output.text}</p>
              </div>
            ))}
            <JsonView
              title="Inspect exact changes"
              value={{ previous: report.before, after: { ...cap, enabled: true } }}
            />
          </section>
        );
      })}
    </div>
  );
}

function RequestModal({
  job,
  actions: a,
  close,
  update,
  approved,
}: {
  approved: (items: Capability[]) => void;
  job: Job;
  actions: Actions;
  close: () => void;
  update: () => Promise<void>;
}) {
  const [decision, setDecision] = useState<"approve" | "revise" | "dismiss" | null>(null);
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  const waiting = job.status === "waiting",
    reviewing = job.status === "review",
    asking = job.status === "question";
  const choices = job.dialogue.at(-1)?.choices ?? [];
  const stale =
    job.outdated || (!!job.proposal && reviewing && job.proposal.plan.revision !== a.details.revision);
  const go = async () => {
    setBusy(true);
    setError(undefined);
    try {
      const action = decision ?? (asking ? "answer" : reviewing && stale ? "retest" : null);
      const changed = await api<Brief>(a.details.workspace + "/briefs/" + job.id, {
        action,
        version: job.version,
        feedback: action === "revise" || action === "answer" ? feedback : null,
      });
      await update();
      await a.reload(
        changed.status === "approved"
          ? "Approved and enabled locally"
          : changed.status === "review"
            ? "Tests passed. Review the updated proposal."
            : changed.status === "waiting"
              ? "Saved. Resume your assistant to continue."
              : "Request dismissed",
      );
      if (changed.status === "approved" && job.proposal)
        approved(job.proposal.plan.changes.map((c) => c.capability));
      close();
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  };
  return (
    <Modal
      title={
        decision === "approve"
          ? "Enable these tools?"
          : decision === "dismiss"
            ? "Dismiss this request?"
            : decision === "revise"
              ? "Request changes"
              : reviewing
                ? "Review proposal"
                : asking
                  ? "Answer a question"
                  : waiting
                    ? "Request saved"
                    : "Setup request"
      }
      subtitle={
        decision ? undefined : (stale ? "New tests needed" : labels[job.status]) + " · " + when(job.updated)
      }
      close={() => {
        if (!busy) close();
      }}
    >
      {decision ? (
        <div className="modal-body stack">
          {decision === "approve" && (
            <>
              <p>
                For local MCP clients in <b>{a.details.config.business.name}</b>.
              </p>
              {job.proposal?.reports.map((r) => (
                <div key={r.id}>
                  <strong>{r.name}</strong>
                  <p>{r.effect}</p>
                </div>
              ))}
              <small>Tests run again before activation. Undo in History.</small>
            </>
          )}
          {decision === "revise" && (
            <Field
              area
              focus
              max={1500}
              label="What should change?"
              value={feedback}
              set={setFeedback}
              placeholder="Show availability only."
            />
          )}
          {decision === "dismiss" && <p>Moves to Completed. Tools stay unchanged.</p>}
          <Alert error={error} />
        </div>
      ) : (
        <div className="modal-body stack">
          <details className="json request-text" open={waiting}>
            <summary>
              {job.origin === "assistant" ? "Assistant draft" : "Original request"}
              <ChevronDown size={15} />
            </summary>
            <p>{job.text}</p>
            {job.feedback && (
              <p>
                <b>Requested changes</b> {job.feedback}
              </p>
            )}
          </details>
          {job.dialogue.map((line, i) => (
            <div className={"decision-line " + line.role} key={i}>
              <strong>{line.role === "assistant" ? "Your assistant" : "Your answer"}</strong>
              <p>{line.text}</p>
            </div>
          ))}
          {asking && (
            <>
              {choices.length > 0 && (
                <div className="quick-values choices-row" role="group" aria-label="Suggested answers">
                  {choices.map((choice) => (
                    <button
                      type="button"
                      className="compact"
                      key={choice}
                      aria-pressed={feedback === choice}
                      onClick={() => setFeedback(choice)}
                    >
                      {choice}
                    </button>
                  ))}
                </div>
              )}
              <Field
                area
                max={1500}
                label="Your answer"
                value={feedback}
                set={setFeedback}
                placeholder="Describe the decision for your assistant."
                hint="Your assistant can read this. Omit secrets and customer data."
              />
              <Alert error={error} />
            </>
          )}
          {stale && (
            <div className="notice">
              The settings or data changed. Run the tests again and review the new results.
              <Alert error={error} />
            </div>
          )}
          {job.proposal && <Evidence job={job} />}
          {waiting &&
            (job.origin === "assistant" || job.feedback || job.dialogue.length > 0 ? (
              <>
                <p>Resume your assistant to continue this request.</p>
                <details className="json">
                  <summary>
                    Continue in another session <ChevronDown size={16} />
                  </summary>
                  <Handoff job={job} actions={a} />
                </details>
              </>
            ) : (
              <Handoff job={job} actions={a} />
            ))}
          {job.applied_revision && <p>Saved in version {job.applied_revision}.</p>}
        </div>
      )}
      <div className="modal-foot">
        {decision ? (
          <>
            <button
              disabled={busy}
              onClick={() => {
                setDecision(null);
                setError(undefined);
              }}
            >
              Back
            </button>
            <button
              className={decision === "dismiss" ? "danger" : "primary"}
              disabled={busy || (decision === "revise" && !feedback.trim())}
              onClick={go}
            >
              {decision === "approve"
                ? "Confirm and enable"
                : decision === "dismiss"
                  ? "Dismiss"
                  : "Send back"}
            </button>
          </>
        ) : (
          <>
            {(reviewing || waiting || asking) && (
              <button className="ghost push" onClick={() => setDecision("dismiss")}>
                Dismiss
              </button>
            )}
            {asking ? (
              <button className="primary" disabled={busy || !feedback.trim()} onClick={go}>
                Save answer
              </button>
            ) : reviewing ? (
              <>
                <button disabled={busy} onClick={() => setDecision("revise")}>
                  Request changes
                </button>
                {stale && (
                  <button className="primary" disabled={busy} onClick={go}>
                    {busy ? "Testing…" : "Run tests again"}
                  </button>
                )}
                {!stale && (
                  <button className="primary" onClick={() => setDecision("approve")}>
                    Approve and enable
                  </button>
                )}
              </>
            ) : (
              <button onClick={close}>Done</button>
            )}
          </>
        )}
      </div>
    </Modal>
  );
}

type SetupProps = { actions: Actions; manual: () => void; text: string; setText: (value: string) => void };
export function Setup({ actions: a, manual, text, setText }: SetupProps) {
  const [ready, setReady] = useState<Capability[]>([]);
  const [items, setItems] = useState<Brief[]>([]);
  const [job, setJob] = useState<Job>();
  const [busy, setBusy] = useState(false);
  const [showAssistant, setShowAssistant] = useState(false);
  const lastRead = useRef(0);
  const promptBox = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<unknown>();
  const base = a.details.workspace + "/briefs";
  const list = async () => {
    const version = ++lastRead.current;
    try {
      const latest = await api<Brief[]>(base);
      if (version === lastRead.current) {
        setItems(latest);
        setError(undefined);
      }
    } catch (e) {
      if (version === lastRead.current) setError(e);
    }
  };
  useEffect(() => {
    void list();
  }, [base, a.review, a.tick]);
  useEffect(() => {
    if (job?.status === "waiting" && items.some((v) => v.id === job.id && v.version > job.version))
      void open(job.id);
  }, [items]);
  const open = async (key: string) => {
    setError(undefined);
    try {
      setJob(await api<Job>(base + "/" + key));
    } catch (e) {
      setError(e);
    }
  };
  useEffect(() => {
    const first = firstReview();
    if (first) void open(first);
  }, []);
  async function submit() {
    if (busy) return;
    if (duplicate) {
      await open(duplicate.id);
      return;
    }
    setBusy(true);
    setError(undefined);
    try {
      const brief = await api<Brief>(base, { text });
      setText("");
      await list();
      await open(brief.id);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }
  const pending = items.filter(
    (i) => i.status === "review" || i.status === "waiting" || i.status === "question",
  );
  const decide = pending.filter((i) => i.status !== "waiting");
  const waiting = pending.filter((i) => i.status === "waiting");
  const done = items.filter((i) => !pending.includes(i));
  const sameText = (value: string) => value.toLowerCase().trim().replace(/\s+/g, " ");
  const duplicate = pending.find((item) => sameText(item.text) === sameText(text));
  const suggestions = matchingStarters(text);
  const suggestionCount = duplicate ? 0 : suggestions.length;
  function revealPrompt() {
    const box = promptBox.current;
    if (box && box.offsetHeight < (window.visualViewport?.height ?? innerHeight) - 96) {
      box.scrollIntoView({ block: "nearest" });
    }
  }
  useEffect(() => {
    if (suggestionCount && promptBox.current?.contains(document.activeElement)) revealPrompt();
  }, [suggestionCount]);
  const first = !a.details.config.capabilities.length;
  const refresh = (
    <button
      className="ghost compact"
      onClick={() => {
        void list();
        void a.reload().catch(() => {});
      }}
    >
      <RefreshCw size={14} />
      Refresh
    </button>
  );
  function card(row: Brief) {
    return (
      <button className="brief-card" key={row.id} onClick={() => open(row.id)}>
        <span className="glyph">
          {row.status === "review" ? (
            <FileCheck2 size={20} />
          ) : row.status === "question" ? (
            <MessageSquarePlus size={20} />
          ) : row.status === "waiting" ? (
            <Terminal size={19} />
          ) : (
            <CircleCheck size={19} />
          )}
        </span>
        <span className="brief-body">
          <span className="row">
            <span className={"state " + row.status}>{labels[row.status]}</span>
            <small>
              {row.tests ? row.tests + (row.tests === 1 ? " test" : " tests") + " passed" : when(row.updated)}
            </small>
          </span>
          <strong>{row.tools?.join(" · ") ?? row.question ?? row.text}</strong>
        </span>
        <span className="brief-go">
          {row.status === "review"
            ? "Review"
            : row.status === "question"
              ? "Answer"
              : row.status === "waiting"
                ? "Continue"
                : "View"}{" "}
          <ArrowRight size={15} />
        </span>
      </button>
    );
  }
  return (
    <div className="setup">
      <div className="page-head">
        <div>
          <h1>Agent setup</h1>
          <small>
            {a.details.config.capabilities.filter((c) => c.enabled).length} enabled locally · External access
            unverified
          </small>
        </div>
        <div className="row agent-actions">
          <AgentButton actions={a} />
        </div>
      </div>
      {ready.length > 0 && (
        <div className="next-action panel">
          <div>
            <h2>Ready to try</h2>
            <p>Open a capability to see the customer’s reply.</p>
          </div>
          <div className="row">
            {ready.map((tool) => (
              <button key={tool.id} onClick={() => a.navigate("Capabilities", tool.id)}>
                {tool.name}
                <ArrowRight size={15} />
              </button>
            ))}
          </div>
        </div>
      )}
      {decide.length > 0 && (
        <section className="decisions">
          <div className="row spread tasks-title">
            <h2>Needs your attention</h2>
            {refresh}
          </div>
          <div className="panel briefs">{decide.map(card)}</div>
        </section>
      )}
      <form
        className="composer panel"
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <div>
          <h2>{first ? "Add your first capability" : "What should your agent do?"}</h2>
          <p>Choose a template to set up and test a task here.</p>
        </div>
        <StarterOptions actions={a} />
        <div className="custom-task">
          <label htmlFor="brief">Or describe a task for your assistant</label>
          <div className="prompt-box" ref={promptBox}>
            <textarea
              maxLength={1600}
              id="brief"
              required
              rows={2}
              value={text}
              onFocus={revealPrompt}
              readOnly={busy}
              onChange={(event) => setText(event.target.value)}
              placeholder="Let customers check stock and request a quote."
            />
            <div className="suggestions" aria-live="polite">
              {!duplicate &&
                suggestions.map((suggested) => {
                  const existing = existingTool(suggested, a.details);
                  return (
                    <button
                      key={suggested.id}
                      type="button"
                      className="compact"
                      aria-label={existing ? "Open " + existing.name : suggested.label + " template"}
                      onClick={() =>
                        existing ? a.navigate("Capabilities", existing.id) : a.addCapability(suggested)
                      }
                    >
                      <suggested.icon size={15} />
                      {existing ? "Open " + existing.name : suggested.label}
                      <ArrowRight size={14} />
                    </button>
                  );
                })}
            </div>
            <div className="row spread">
              <small>Leave out secrets and customer details.</small>
              <button className="primary" type="submit" disabled={!text.trim() || busy}>
                {duplicate ? "Continue request" : busy ? "Saving…" : "Create request"}{" "}
                <ArrowRight size={15} />
              </button>
            </div>
          </div>
        </div>
      </form>
      <Alert error={error} />
      <div className="setup-links">
        <button onClick={() => setShowAssistant(true)}>
          <Terminal size={16} />
          Use an assistant
        </button>
        <button onClick={manual}>
          <Plus size={16} />
          Add manually
        </button>
        <AccessButton actions={a} />
      </div>
      {waiting.length > 0 && (
        <section>
          <div className="row spread tasks-title">
            <h2>Setup requests</h2>
            {decide.length === 0 && refresh}
          </div>
          <div className="panel briefs">{waiting.map(card)}</div>
        </section>
      )}
      {done.length > 0 && (
        <details className="completed">
          <summary>
            Completed requests ({done.length})<ChevronDown size={16} />
          </summary>
          <div className="panel briefs">{done.map(card)}</div>
        </details>
      )}
      {job && (
        <RequestModal
          key={job.id + job.version}
          job={job}
          actions={a}
          close={() => setJob(undefined)}
          update={list}
          approved={setReady}
        />
      )}
      {showAssistant && <Conversation actions={a} close={() => setShowAssistant(false)} />}
    </div>
  );
}
