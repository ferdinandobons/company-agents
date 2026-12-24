import type { Starter } from "./starters";
export type Workspace = {
  workspace: string;
  name: string;
  domain: string;
  runtime_host: string;
};
export type Business = Omit<Workspace, "workspace">;
export type Directory = {
  workspaces: Workspace[];
  selected: string;
  modelWorkspaces?: string[];
  admin: boolean;
  launcher?: { command: string; env?: { COMPANY_AGENT_HOME: string } };
};
export type Source = {
  name: string;
  kind: "mcp" | "views" | "openapi";
  items: { id: string; method?: string; columns?: string[] }[];
};
type Common = {
  id: string;
  name: string;
  description: string;
  enabled: boolean;
};
export type Pair = { key: string; value: string };
export type Question = { key: string; label: string; example: string };
type CustomerAccess = "guest" | "verified_contact" | "signed_in";
type MemoryPolicy = {
  carry_from: Record<string, Record<string, string>>;
  request_fields: string[];
  request_hours: number;
  preferences: string[];
};
export type Capability = Common &
  (
    | { kind: "answer"; answer: string }
    | { kind: "lookup"; label: string; records: Pair[] }
    | { kind: "intake"; fields: Question[]; paused?: boolean }
    | {
        kind: "connected";
        connector: string;
        mode: "read" | "action";
        access?: CustomerAccess;
        memory: MemoryPolicy;
        build: string;
        fields: (Question & { format: string; choices: string[]; aliases?: Record<string, string> })[];
        outputs: string[];
      }
    | { kind: "feed"; feed: string; label: string; example_key: string }
  );
export type Config = {
  format: 1;
  business: Business;
  local_model: string | null;
  capabilities: Capability[];
  sources: Source[];
};
export type Version = {
  id: number;
  created: string;
  summary: string;
  channel: string;
};
export type Snapshot = { workspace: string; revision: number; config: Config };
export type Tool = {
  name: string;
  title: string;
  description: string;
  readOnly: boolean;
  connected?: "read" | "action";
  access?: CustomerAccess;
  inputSchema: object;
};
export type Updates = {
  installed: string;
  offline: boolean;
  enabled: boolean;
  due: boolean;
  status: "unchecked" | "checking" | "current" | "available" | "ahead" | "unavailable";
  latest: string | null;
  checked_at: number | null;
  available: boolean;
  releases: string;
};
export type ServiceEffect = "private" | "live" | "restart";
export type Details = Snapshot & {
  updates: Updates;
  service_revision: number;
  unresolved_actions: number;
  source_version: number;
  history: Version[];
  pending: number;
  review: number;
  feeds: {
    id: string;
    name: string;
    size: number;
    example_key: string;
    version: number;
    updated: string;
    valid_until: string | null;
    expired: boolean;
  }[];
  tested: string[];
  tools: Tool[];
  domain_lock: "admin" | "exports" | null;
  website_example: {
    guide: string;
    agent_card: string;
    manifest: string;
    ard: string;
    ai_catalog: string;
    customer_messages: string;
    json_rpc: string;
    html_head: string;
    website_link: string;
  };
};
export type Inputs = Record<string, string | number>;
export type Result = {
  text: string;
  as_of?: string;
  status: string;
  passed?: boolean;
  reference?: string;
};
export type Ticket = {
  channel: string;
  reference: string;
  name: string;
  tool: string;
  created: string;
  status: "pending" | "answered" | "declined";
  inputs: Record<string, string>;
  labels: Record<string, string>;
  reply: string | null;
  answered: string | null;
};
export type View = "Company agent setup" | "Capabilities" | "Inbox" | "Connections" | "History" | "Settings";
export type Actions = {
  details: Details;
  directory: Directory;
  reload: (message?: string) => Promise<void>;
  showUpdates: (updates: Updates) => void;
  save: (config: Config, message: string) => Promise<void>;
  navigate: (view: View, reference?: string) => void;
  createWorkspace: () => void;
  addCapability: (item?: Starter) => void;
  notify: (message: string) => void;
  pending: number;
  review: number;
  tick: number;
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
let requestedReview: string | null = null;
export function firstReview() {
  const key = requestedReview;
  requestedReview = null;
  return key;
}
// A setup link is valid only on the local operator listener. Admin sessions live in HttpOnly cookies.
export const adminOrigin = location.protocol === "https:" || location.hostname === "localhost";
// Keep a first-time setup in this tab across a reload. Only the server decides validity.
const inviteKey = "company-local-enrollment";
function enrollment(): string | null {
  if (location.protocol !== "http:" || location.hostname !== "localhost") return null;
  const supplied = new URLSearchParams(location.hash.slice(1)).get("enroll");
  const valid = supplied && /^[A-Za-z0-9_-]{43}$/.test(supplied) ? supplied : null;
  try {
    if (valid)
      sessionStorage.setItem(inviteKey, JSON.stringify({ token: valid, until: Date.now() + 600000 }));
    const saved = JSON.parse(sessionStorage.getItem(inviteKey) ?? "null");
    if (
      saved?.until > Date.now() &&
      typeof saved.token === "string" &&
      /^[A-Za-z0-9_-]{43}$/.test(saved.token)
    )
      return saved.token;
    sessionStorage.removeItem(inviteKey);
  } catch {
    /* Enrollment still works until the user reloads the tab. */
  }
  return valid;
}
export let invite = enrollment();
export function clearInvite() {
  invite = null;
  try {
    sessionStorage.removeItem(inviteKey);
  } catch {
    /* Session storage may be disabled. */
  }
}
function initialize() {
  const fragment = new URLSearchParams(location.hash.slice(1));
  if (fragment.has("session") || fragment.has("review") || fragment.has("enroll"))
    history.replaceState(null, "", location.pathname);
  if (adminOrigin) return null;
  const supplied = fragment.get("session");
  const task = fragment.get("review");
  if (supplied && task && /^task_[0-9a-f]{16}$/.test(task)) requestedReview = task;
  if (supplied) {
    sessionStorage.setItem("operator-session", supplied);
    sessionStorage.removeItem("operator-workspace");
  }
  return sessionStorage.getItem("operator-session");
}
const initialSession = initialize();
export const launchHasReview = requestedReview !== null;
export async function api<T>(url: string, body?: unknown, method?: string): Promise<T> {
  if (!initialSession && !adminOrigin)
    throw new ApiError(401, "Open a fresh setup link from the host computer.");
  return send<T>("/api/" + url, body, method);
}
export function auth<T>(operation: string, body?: unknown): Promise<T> {
  return send<T>("/auth/" + operation, body);
}
async function send<T>(path: string, body?: unknown, method?: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method: method ?? (body === undefined ? "GET" : "POST"),
      credentials: adminOrigin ? "same-origin" : "omit",
      redirect: "error",
      cache: "no-store",
      headers: {
        ...(adminOrigin ? {} : { Authorization: "Bearer " + initialSession }),
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "The dashboard is unavailable. Check the connection and try again.");
  }
  const data = await response.json().catch(() => ({}));
  if (response.status === 401 && adminOrigin && path.startsWith("/api/"))
    window.dispatchEvent(new Event("admin-signed-out"));
  if (!response.ok)
    throw new ApiError(
      response.status,
      data.error ?? "The action could not be completed. Reload the workspace.",
    );
  return data as T;
}

export const snapshot = (d: Details): Snapshot => ({
  workspace: d.workspace,
  revision: d.revision,
  config: d.config,
});
export const samples = (cap: Capability): Inputs => {
  switch (cap.kind) {
    case "answer":
      return {};
    case "lookup":
      return { key: cap.records[0]?.key ?? "" };
    case "feed":
      return { key: cap.example_key };
    case "connected":
    case "intake":
      return Object.fromEntries(cap.fields.map((f) => [f.key, f.example]));
  }
};
export const initial = (kind: Capability["kind"]): Capability => {
  const base = { name: "", id: "", enabled: false, description: "" };
  switch (kind) {
    case "connected":
      throw new Error("Ask your coding agent to prepare the connection.");
    case "answer":
      return { ...base, kind, answer: "" };
    case "feed":
      return { ...base, kind, feed: "", label: "", example_key: "" };
    case "lookup":
      return { ...base, kind, label: "", records: [{ key: "", value: "" }] };
    case "intake":
      return { ...base, kind, fields: [{ key: "", label: "", example: "" }] };
  }
};
export const humanError = (error: unknown) =>
  error instanceof Error ? error.message : "Something went wrong. Check the settings.";
export const slug = (s: string) =>
  s
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^[^a-z]+/, "")
    .slice(0, 40)
    .replace(/_+$/, "");
export const when = (date: string) =>
  new Intl.DateTimeFormat("en-GB", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(date));
export function download(data: object, file: string) {
  const href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2) + "\n"], {
      type: "application/json",
    }),
  );
  const link = document.createElement("a");
  link.href = href;
  link.download = file;
  link.click();
  setTimeout(() => URL.revokeObjectURL(href), 3000);
}
