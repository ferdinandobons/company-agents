import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import {
  ArrowRight,
  CalendarDays,
  Check,
  ChevronDown,
  CircleAlert,
  ClipboardList,
  Clock3,
  Copy,
  Database,
  FileText,
  MessageCircle,
  Package,
  RotateCcw,
  X,
} from "lucide-react";
import { ApiError, humanError, type Capability, type Details } from "./api";

export const types = {
  answer: {
    icon: MessageCircle,
    title: "Answer a question",
    label: "Direct answer",
    help: "Give the same approved reply every time.",
    example: "Opening hours or returns",
  },
  lookup: {
    icon: Database,
    title: "Look up a value",
    label: "Local lookup",
    help: "Find one exact match in a list you provide.",
    example: "Products or service areas",
  },
  intake: {
    icon: ClipboardList,
    title: "Collect a request",
    label: "Staff review",
    help: "Ask for the details your team needs and save them in the inbox.",
    example: "Quotes or appointment requests",
  },
  connected: {
    icon: Database,
    title: "Use a business system",
    label: "Business connection",
    help: "Ask your coding agent to prepare a live connection for review.",
    example: "Current availability or an approved action",
  },
  feed: {
    icon: Database,
    title: "Connect a synced list",
    label: "Synced lookup",
    help: "Look up approved entries from a business system.",
    example: "Published catalog data",
  },
} as const;

export function Badge({ enabled }: { enabled: boolean }) {
  return (
    <span className={"pill " + (enabled ? "enabled" : "muted")}>
      <i />
      {enabled ? "Enabled" : "Draft"}
    </span>
  );
}
export function Glyph({ cap }: { cap: Capability }) {
  const special = {
    opening_hours: Clock3,
    product_availability: Package,
    request_quote: ClipboardList,
    return_policy: RotateCcw,
    book_a_visit: CalendarDays,
  } as const;
  const Icon = Object.hasOwn(special, cap.id)
    ? special[cap.id as keyof typeof special]
    : types[cap.kind].icon;
  return (
    <span className="glyph">
      <Icon size={20} strokeWidth={1.85} />
    </span>
  );
}

export function Header({
  title,
  children,
  subtitle,
}: {
  title: string;
  subtitle: string;
  children?: ReactNode;
}) {
  return (
    <div className="page-head">
      <div>
        <h1>{title}</h1>
        <p>{subtitle}</p>
      </div>
      <div className="actions">{children}</div>
    </div>
  );
}
export function Alert({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <div role="alert" className="alert">
      <CircleAlert size={16} />
      <div>
        {humanError(error)}
        {error instanceof ApiError && error.status === 409 && (
          <button className="link" onClick={() => location.reload()} type="button">
            Reload
          </button>
        )}
      </div>
    </div>
  );
}
export function Empty({ title, hint, children }: { title: string; hint: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <FileText size={23} />
      <h3>{title}</h3>
      <p>{hint}</p>
      {children}
    </div>
  );
}

export function Modal({
  title,
  subtitle,
  children,
  close,
  wide = false,
  small = false,
}: {
  title: string;
  subtitle?: string;
  children: ReactNode;
  close: () => void;
  wide?: boolean;
  small?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current!;
    const node = document.activeElement as HTMLElement | null;
    dialog.showModal();
    const focusable = dialog.querySelector<HTMLElement>("[data-focus]");
    if (focusable) focusable.focus({ preventScroll: true });
    return () => {
      dialog.close();
      node?.focus({ preventScroll: true });
    };
  }, []);
  return (
    <dialog
      aria-labelledby={titleId}
      className={wide ? "wide" : small ? "small" : ""}
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        const box = e.currentTarget.getBoundingClientRect();
        if (
          e.target === e.currentTarget &&
          (e.clientX < box.left || e.clientX > box.right || e.clientY < box.top || e.clientY > box.bottom)
        )
          close();
      }}
    >
      <div className="modal-head">
        <div>
          <h2 id={titleId}>{title}</h2>
          {subtitle && <p>{subtitle}</p>}
        </div>
        <button className="icon" aria-label="Close dialog" type="button" onClick={close}>
          <X size={18} />
        </button>
      </div>
      {children}
    </dialog>
  );
}

export function VersionNotice({
  details,
  effect,
}: {
  details: Details;
  effect?: import("./api").ServiceEffect;
}) {
  if (!details.config.capabilities.some((cap) => cap.enabled)) return null;
  if (effect === "private") return null;
  if (effect === "live")
    return (
      <p className="notice version-notice">
        <strong>Published answers change immediately.</strong> Existing conversations continue.
      </p>
    );
  return (
    <p className="notice version-notice">
      <strong>Is this agent live?</strong>{" "}
      {effect === "restart"
        ? "Plan a restart before approval. This change ends existing conversations and resets saved requests and preferences."
        : "Private drafts stay offline. Published answer values change immediately. Changes to active tools, permissions or business details require a restart and end existing conversations and saved preferences."}
      {details.unresolved_actions > 0 && " Check unresolved actions in Connections first."}
    </p>
  );
}

export type Confirmation = {
  title: string;
  message: string;
  button: string;
  effect?: import("./api").ServiceEffect;
  danger?: boolean;
  act: () => Promise<void>;
};
export function Confirm({
  action,
  close,
  changes,
}: {
  action: Confirmation;
  close: () => void;
  changes?: Details;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  return (
    <Modal
      small
      title={action.title}
      close={() => {
        if (!busy) close();
      }}
    >
      <div className="modal-body stack">
        <p>{action.message}</p>
        <Alert error={error} />
      </div>
      {changes && <VersionNotice details={changes} effect={action.effect} />}
      <div className="modal-foot">
        <button autoFocus disabled={busy} onClick={close}>
          Cancel
        </button>
        <button
          disabled={busy}
          className={action.danger ? "danger" : "primary"}
          onClick={async () => {
            setBusy(true);
            try {
              await action.act();
              close();
            } catch (e) {
              setError(e);
              setBusy(false);
            }
          }}
        >
          {busy ? "Working…" : action.button}
        </button>
      </div>
    </Modal>
  );
}
export function Field({
  label,
  value,
  set,
  placeholder,
  hint,
  area = false,
  max = 80,
  disabled = false,
  required = true,
  focus = false,
  pattern,
  mono = false,
}: {
  label: string;
  value: string;
  set: (v: string) => void;
  placeholder?: string;
  hint?: string;
  area?: boolean;
  max?: number;
  disabled?: boolean;
  required?: boolean;
  focus?: boolean;
  pattern?: string;
  mono?: boolean;
}) {
  const props = {
    value,
    required,
    disabled,
    placeholder,
    maxLength: max,
    "data-focus": focus ? "true" : undefined,
    onInvalid: (event: React.InvalidEvent<HTMLInputElement | HTMLTextAreaElement>) => {
      const details = event.currentTarget.closest("details");
      if (details) details.open = true;
    },
    className: mono ? "mono" : "",
  };
  return (
    <label className="field">
      <span>{label}</span>
      {area ? (
        <textarea rows={4} {...props} onChange={(e) => set(e.target.value)} />
      ) : (
        <input
          {...props}
          autoComplete="off"
          spellCheck={mono ? false : undefined}
          pattern={pattern}
          onChange={(e) => set(e.target.value)}
        />
      )}
      {hint && <small>{hint}</small>}
    </label>
  );
}

export function Snippet({
  code,
  label = "Copy",
  primary = false,
}: {
  code: string;
  label?: string;
  primary?: boolean;
}) {
  const [done, setDone] = useState(false);
  const [err, setErr] = useState(false);
  return (
    <div className={primary ? "stack" : "snippet"}>
      <button
        type="button"
        className={primary ? "primary full" : "compact"}
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(code);
            setDone(true);
            setTimeout(() => setDone(false), 1800);
          } catch {
            setErr(true);
          }
        }}
      >
        {done ? <Check size={14} /> : <Copy size={14} />}
        {done ? "Copied" : label}
      </button>
      {primary && !err ? (
        <details className="json">
          <summary>
            Read instructions <ChevronDown size={14} />
          </summary>
          <pre>{code}</pre>
        </details>
      ) : (
        <pre>{code}</pre>
      )}
      {err && <small>Select the text to copy it manually.</small>}
    </div>
  );
}

export function JsonView({ value, title = "View JSON" }: { value: object; title?: string }) {
  return (
    <details className="json">
      <summary>
        {title}
        <ChevronDown size={14} />
      </summary>
      <Snippet code={JSON.stringify(value, null, 2)} />
    </details>
  );
}

export function CardLink({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action: () => void;
}) {
  return (
    <button className="card-link" onClick={action}>
      <span>
        <strong>{title}</strong>
        <small>{description}</small>
      </span>
      <ArrowRight size={16} />
    </button>
  );
}

// Two columns on wide screens. On a phone, keep the list mounted so Back
// restores the same filters, scroll position and keyboard focus.
export function useDetailPane(initial = false) {
  const [detail, setDetail] = useState(initial);
  const previous = useRef<{ y: number; button?: HTMLElement }>({ y: 0 });
  const backRef = useRef<HTMLButtonElement>(null);
  function open(button?: HTMLElement) {
    previous.current = { y: window.scrollY, button };
    setDetail(true);
    if (window.matchMedia("(max-width: 930px)").matches) {
      requestAnimationFrame(() => {
        window.scrollTo({ top: 0 });
        backRef.current?.focus({ preventScroll: true });
      });
    }
  }
  function back() {
    setDetail(false);
    requestAnimationFrame(() => {
      window.scrollTo({ top: previous.current.y });
      previous.current.button?.focus({ preventScroll: true });
    });
  }
  return { detail, open, back, backRef };
}
