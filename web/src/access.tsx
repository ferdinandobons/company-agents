import { ThemeButton } from "./appearance";
import { useEffect, useState, type ReactNode } from "react";
import {
  ArrowRight,
  Check,
  ChevronDown,
  ExternalLink,
  Fingerprint,
  KeyRound,
  LockKeyhole,
  LogOut,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { adminOrigin, api, auth, clearInvite, invite, type Actions } from "./api";
import { Alert, Modal, Snippet } from "./ui";

type Key = { id: string; name: string };
type Account =
  | { signedIn: false; setupOnly?: boolean; business?: string }
  | { signedIn: true; email: string; passkeys: Key[] };
type Plan = { origin: string; owner_set: boolean; preview: string | null; next: string };
const passkeys =
  window.isSecureContext &&
  typeof PublicKeyCredential !== "undefined" &&
  typeof PublicKeyCredential.parseCreationOptionsFromJSON === "function" &&
  typeof PublicKeyCredential.parseRequestOptionsFromJSON === "function" &&
  typeof PublicKeyCredential.prototype.toJSON === "function";

function signedOut() {
  window.dispatchEvent(new Event("admin-signed-out"));
}
function readable(error: unknown) {
  if (error instanceof DOMException)
    return new Error("Passkey verification was cancelled or unavailable. Try again or use your password.");
  return error;
}

async function signWithKey() {
  const data = await auth<PublicKeyCredentialRequestOptionsJSON>("authenticate", {});
  const credential = await navigator.credentials.get({
    publicKey: PublicKeyCredential.parseRequestOptionsFromJSON(data),
  });
  if (!(credential instanceof PublicKeyCredential)) throw new Error("Choose a passkey for this business.");
  await auth("authenticate-finish", { credential: credential.toJSON() });
}

function Email() {
  return (
    <label className="access-field">
      <span>Email</span>
      <input
        type="email"
        name="email"
        autoComplete="username"
        required
        maxLength={254}
        spellCheck={false}
        autoCapitalize="off"
        placeholder="you@company.example"
      />
    </label>
  );
}
function Password({
  create = false,
  repeat = false,
  label,
}: {
  create?: boolean;
  repeat?: boolean;
  label?: string;
}) {
  return (
    <label className="access-field">
      <span>{label ?? (repeat ? "Confirm password" : "Password")}</span>
      <input
        type="password"
        name={repeat ? "confirmation" : "password"}
        autoComplete={create ? "new-password" : "current-password"}
        required
        minLength={create ? 15 : undefined}
        maxLength={256}
      />
      {create && !repeat && <small>Use 15 to 128 characters.</small>}
    </label>
  );
}

function SignIn({
  ready,
  initialError,
  setupBusiness,
}: {
  ready: () => void;
  initialError?: unknown;
  setupBusiness?: string;
}) {
  const [busy, setBusy] = useState<"password" | "key">();
  const [created, setCreated] = useState(false);
  const [error, setError] = useState<unknown>(initialError);
  const local = location.hostname === "localhost";
  const enroll = local && Boolean(invite);
  async function login(form?: HTMLFormElement) {
    if (busy) return;
    setBusy(form ? "password" : "key");
    setError(undefined);
    try {
      if (form) {
        const fields = new FormData(form);
        if (enroll && fields.get("password") !== fields.get("confirmation"))
          throw new Error("The passwords don’t match.");
        const response = await auth<{ created?: boolean }>(enroll ? "enroll" : "login", {
          email: fields.get("email"),
          password: fields.get("password"),
          ...(enroll ? { invite } : {}),
        });
        clearInvite();
        form.reset();
        if (response.created) {
          setCreated(true);
          return;
        }
      } else await signWithKey();
      ready();
    } catch (e) {
      setError(readable(e));
      setBusy(undefined);
    }
  }
  if (setupBusiness && (created || !enroll))
    return (
      <div className="login-page">
        <div className="login-card">
          <h1>{created ? "Admin account ready" : "Use the private link"}</h1>
          <p>{setupBusiness}</p>
          <p>
            {created
              ? "Save the password in your password manager. Close this tab and return to your coding agent. Ask it to open the dashboard whenever you need it."
              : "Open the one-time link on this computer. Never share the link, password or passkey in chat."}
          </p>
        </div>
      </div>
    );
  return (
    <div className="login-page">
      <div className="login-wrap">
        <ThemeButton />
        <div className="login-brand">
          <img src="/assets/mark.svg?v=10" alt="" width="34" height="34" />
          Company Agents
        </div>
        <div className="login-card">
          <h1>{enroll ? "Create your admin account" : "Sign in"}</h1>
          {setupBusiness && <p>{setupBusiness}</p>}
          <p>
            {enroll
              ? "Use your password manager. Never share the password or this 10-minute link in chat."
              : local
                ? "Local admin access"
                : location.hostname}
          </p>
          <div className="stack">
            {passkeys && !enroll && (
              <>
                <button type="button" className="full" onClick={() => login()} disabled={!!busy}>
                  <Fingerprint size={19} />
                  {busy === "key" ? "Waiting for passkey…" : "Sign in with a passkey"}
                </button>
                <div className="login-divider">
                  <span>or</span>
                </div>
              </>
            )}
            <form
              className="stack"
              onSubmit={(event) => {
                event.preventDefault();
                void login(event.currentTarget);
              }}
            >
              <Email />
              <Password create={enroll} />
              {enroll && <Password create repeat />}
              <Alert error={error} />
              <button type="submit" className="primary full" disabled={!!busy}>
                {busy === "password"
                  ? "Please wait…"
                  : setupBusiness
                    ? "Create admin account"
                    : enroll
                      ? "Create account and sign in"
                      : "Sign in"}
                <ArrowRight size={16} />
              </button>
            </form>
          </div>
        </div>
        <small className="login-note">
          <LockKeyhole size={14} />
          Admin access only
        </small>
      </div>
    </div>
  );
}

export function AdminGate({ children }: { children: ReactNode }) {
  const [allowed, setAllowed] = useState<boolean | undefined>(adminOrigin ? undefined : true);
  const [setupBusiness, setSetupBusiness] = useState<string>();
  const [error, setError] = useState<unknown>();
  useEffect(() => {
    if (!adminOrigin) return;
    let active = true;
    const reset = () => {
      setAllowed(false);
      setError(undefined);
    };
    const load = () => {
      auth<Account>("status")
        .then((data) => {
          if (active) {
            setSetupBusiness(!data.signedIn && data.setupOnly ? data.business : undefined);
            setAllowed(data.signedIn);
          }
        })
        .catch((e) => {
          if (active) {
            setAllowed(false);
            setError(e);
          }
        });
    };
    const restored = (event: PageTransitionEvent) => {
      if (event.persisted) {
        setAllowed(undefined);
        load();
      }
    };
    load();
    window.addEventListener("admin-signed-out", reset);
    window.addEventListener("pageshow", restored);
    return () => {
      active = false;
      window.removeEventListener("admin-signed-out", reset);
      window.removeEventListener("pageshow", restored);
    };
  }, []);
  if (allowed === undefined)
    return (
      <div className="loading" role="status">
        Checking access…
      </div>
    );
  if (!allowed)
    return <SignIn initialError={error} setupBusiness={setupBusiness} ready={() => setAllowed(true)} />;
  return children;
}

export function SignOut() {
  const [busy, setBusy] = useState(false);
  const [attempted, setAttempted] = useState(false);
  return (
    <button
      aria-label="Sign out"
      className="icon"
      title="Sign out"
      disabled={busy}
      onClick={async () => {
        setBusy(true);
        try {
          await auth("logout", {});
          signedOut();
        } catch {
          setAttempted(true);
          setBusy(false);
        }
      }}
    >
      <LogOut size={18} />
      {attempted && (
        <span className="logout-warning" role="alert">
          Could not sign out. Retry.
        </span>
      )}
    </button>
  );
}

function CreateAdmin({ a, close }: { a: Actions; close: () => void }) {
  const key = a.details.workspace;
  const [data, setData] = useState<Plan>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const route = key + "/admin";
  useEffect(() => {
    void api<Plan>(route).then(setData).catch(setError);
  }, [route]);
  const command = "./companyagents -w " + key + " admin ";
  async function create(form: HTMLFormElement) {
    if (busy) return;
    setError(undefined);
    const fields = new FormData(form);
    if (fields.get("password") !== fields.get("confirmation")) {
      setError(new Error("The passwords don’t match."));
      return;
    }
    setBusy(true);
    try {
      const result = await api<Plan>(route, { email: fields.get("email"), password: fields.get("password") });
      form.reset();
      setData(result);
      await a.reload();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title="Admin access"
      subtitle={a.details.config.business.name}
      close={() => {
        if (!busy) close();
      }}
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void create(event.currentTarget);
        }}
      >
        <div className="modal-body stack">
          {data ? (
            <>
              <div className="admin-address">
                <small>Proposed address</small>
                <strong>{data.origin}</strong>
                <small>This setup leaves your DNS unchanged.</small>
              </div>
              {!data.owner_set ? (
                <>
                  <div>
                    <h3>Create the first admin</h3>
                    <p>Sign in with email and password. Add a passkey after signing in.</p>
                  </div>
                  <Email />
                  <Password create />
                  <Password create repeat />
                </>
              ) : (
                <>
                  <div className="row">
                    <Check size={18} />
                    <strong>Admin account ready</strong>
                  </div>
                  {data.preview ? (
                    <button
                      type="button"
                      onClick={() => window.open(data.preview! + "/", "_blank", "noopener,noreferrer")}
                    >
                      Preview sign-in <ExternalLink size={16} />
                    </button>
                  ) : (
                    <>
                      <p>Open the sign-in preview from the project folder.</p>
                      <Snippet code={command + "open"} />
                    </>
                  )}
                  <p>
                    Register your passkey at the address where you will use it. A localhost passkey only works
                    on localhost.
                  </p>
                </>
              )}
              <details className="json">
                <summary>
                  Set up HTTPS with a coding agent <ChevronDown size={16} />
                </summary>
                <p>Paste into your coding agent with this project open.</p>
                <Snippet
                  label="Copy instructions"
                  code={
                    "Read AGENTS.md. Run " +
                    command +
                    "plan. Prepare HTTPS for " +
                    data.origin +
                    " with the existing server or a valid HTTPS certificate on the host. Keep all other routes unchanged. Show me the DNS and hosting changes before publishing. Never request my password or a private key in chat."
                  }
                />
              </details>
            </>
          ) : (
            !error && <p role="status">Checking settings…</p>
          )}
          <Alert error={error} />
        </div>
        <div className="modal-foot">
          <button type="button" disabled={busy} onClick={close}>
            {data?.owner_set ? "Done" : "Cancel"}
          </button>
          {data && !data.owner_set && (
            <button type="submit" className="primary" disabled={busy}>
              {busy ? "Creating…" : "Create admin"}
            </button>
          )}
        </div>
      </form>
    </Modal>
  );
}

function ManageKeys({ close }: { close: () => void }) {
  const [account, setAccount] = useState<Account>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [change, setChange] = useState<Key | "add">();
  const refresh = async () => {
    const result = await auth<Account>("status");
    if (!result.signedIn) signedOut();
    else setAccount(result);
  };
  useEffect(() => {
    void refresh().catch(setError);
  }, []);
  async function submit(form: HTMLFormElement) {
    if (busy || !change) return;
    setBusy(true);
    setError(undefined);
    const values = new FormData(form);
    const password = values.get("password");
    try {
      if (change === "add") {
        const data = await auth<PublicKeyCredentialCreationOptionsJSON>("register", {
          password,
          name: values.get("label"),
        });
        const credential = await navigator.credentials.create({
          publicKey: PublicKeyCredential.parseCreationOptionsFromJSON(data),
        });
        if (!(credential instanceof PublicKeyCredential)) throw new Error("Passkey creation was cancelled.");
        await auth("register-finish", { credential: credential.toJSON() });
        form.reset();
        setChange(undefined);
        await refresh();
      } else {
        await auth("revoke", { id: change.id, password });
        signedOut();
      }
    } catch (e) {
      setError(readable(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title="Admin access"
      subtitle={account?.signedIn ? account.email : location.hostname}
      close={() => {
        if (!busy) close();
      }}
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void submit(event.currentTarget);
        }}
      >
        <div className="modal-body stack">
          {change ? (
            <>
              {change === "add" ? (
                <>
                  <h3>Add a passkey</h3>
                  <label className="access-field">
                    <span>Passkey name</span>
                    <input
                      type="text"
                      name="label"
                      placeholder="My phone"
                      autoComplete="off"
                      required
                      maxLength={80}
                    />
                  </label>
                </>
              ) : (
                <>
                  <h3>Remove {change.name}?</h3>
                  <p>This signs you out on all devices.</p>
                </>
              )}
              <Password label="Current password" />
            </>
          ) : (
            <>
              <div>
                <h3>Passkeys</h3>
                <p>Use your device’s screen lock to sign in at {location.hostname}.</p>
              </div>
              {account?.signedIn &&
                account.passkeys.map((entry) => (
                  <div className="row spread key-entry" key={entry.id}>
                    <span className="row">
                      <KeyRound size={16} />
                      {entry.name}
                    </span>
                    <button
                      type="button"
                      className="icon"
                      aria-label={"Remove " + entry.name}
                      onClick={() => {
                        setChange(entry);
                        setError(undefined);
                      }}
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                ))}
              {passkeys ? (
                <button
                  type="button"
                  disabled={!account?.signedIn || account.passkeys.length >= 8}
                  onClick={() => {
                    setChange("add");
                    setError(undefined);
                  }}
                >
                  <Fingerprint size={18} />
                  Add passkey
                </button>
              ) : (
                <p>Use a browser with passkey support over HTTPS.</p>
              )}
              {location.hostname === "localhost" && (
                <small>
                  This preview uses localhost. Register a separate passkey for your business domain.
                </small>
              )}
            </>
          )}
          <Alert error={error} />
        </div>
        <div className="modal-foot">
          {change ? (
            <>
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  setChange(undefined);
                  setError(undefined);
                }}
              >
                Cancel
              </button>
              <button type="submit" className="primary" disabled={busy}>
                {busy ? "Checking…" : change === "add" ? "Create passkey" : "Remove passkey"}
              </button>
            </>
          ) : (
            <button type="button" onClick={close}>
              Done
            </button>
          )}
        </div>
      </form>
    </Modal>
  );
}

export function AccessButton({ actions: a, settings = false }: { actions: Actions; settings?: boolean }) {
  const [show, setShow] = useState(false);
  const close = () => setShow(false);
  const button = (
    <button type="button" onClick={() => setShow(true)}>
      <ShieldCheck size={16} />
      Admin access
    </button>
  );
  return (
    <>
      {settings ? (
        <section className="panel pad stack">
          <h2>Sign-in and security</h2>
          {button}
        </section>
      ) : (
        button
      )}
      {show && (a.directory.admin ? <ManageKeys close={close} /> : <CreateAdmin a={a} close={close} />)}
    </>
  );
}
