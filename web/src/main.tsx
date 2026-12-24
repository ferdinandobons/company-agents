import { setupPrompt } from "./starters";
import { ThemeButton } from "./appearance";
import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowRight,
  BookOpen,
  Boxes,
  Cable,
  Check,
  ChevronRight,
  ChevronsUpDown,
  CircleHelp,
  Command,
  Folder,
  History as HistoryIcon,
  Inbox as InboxIcon,
  Layers,
  LockKeyhole,
  Menu,
  PanelLeft,
  Plus,
  Search,
  Settings2,
  Sparkles,
  X,
} from "lucide-react";
import {
  api,
  humanError,
  launchHasReview,
  snapshot,
  type Actions,
  type Directory,
  type Details,
  type View,
} from "./api";
import { Capabilities } from "./capabilities";
import { Connections } from "./connections";
import { AdminGate, SignOut } from "./access";
import { Setup } from "./setup";
import { Guided } from "./guided";
import type { Starter } from "./starters";
import { needsTutorial, Tutorial } from "./tutorial";
import type { Chapter } from "./lessons";
import { Inbox } from "./inbox";
import { History, NewBusiness, Settings } from "./settings";
import { Alert, CardLink, Modal, Snippet } from "./ui";

const routes = {
  "Company agent setup": Sparkles,
  Capabilities: Layers,
  Inbox: InboxIcon,
  Connections: Cable,
  History: HistoryIcon,
  Settings: Settings2,
};
const pages = Object.keys(routes) as View[];

function Guide({
  close,
  navigate,
  replay,
  page,
  explain,
  add,
}: {
  close: () => void;
  page: View;
  explain: () => void;
  navigate: (v: View) => void;
  add: () => void;
  replay: () => void;
}) {
  return (
    <Modal title="Quick guide" close={close}>
      <div className="modal-body stack">
        <CardLink
          title="Explain this page"
          description={"Walk through " + page + " and try an example."}
          action={explain}
        />
        <CardLink
          title="Replay tutorial"
          description="Explore every page, from the first request to going live."
          action={replay}
        />
        <CardLink
          title="Use your coding agent"
          description="Describe a task and review the tested proposal."
          action={() => {
            close();
            navigate("Company agent setup");
          }}
        />
        <CardLink
          title="Add manually"
          description="Add an answer, lookup or request."
          action={() => {
            close();
            add();
          }}
        />
        <CardLink
          title="Test and enable"
          description="Check the reply before enabling a tool."
          action={() => {
            close();
            navigate("Capabilities");
          }}
        />
        <CardLink
          title="Set up customer access"
          description="Choose how the customer’s AI agent can reach your company agent."
          action={() => {
            close();
            navigate("Connections");
          }}
        />
        <CardLink
          title="Review requests"
          description="Reply through a private receipt."
          action={() => {
            close();
            navigate("Inbox");
          }}
        />
      </div>
    </Modal>
  );
}

type Book = { directory: Directory; details: Details };
function App() {
  const [book, setBook] = useState<Book>();
  const [start, setStart] = useState<Directory>();
  const [view, setView] = useState<View>("Company agent setup");
  const [collapsed, setCollapsed] = useState(false);
  const [mobile, setMobile] = useState(false);
  const [chooser, setChooser] = useState(false);
  const [create, setCreate] = useState(false);
  const [guide, setGuide] = useState(false);
  const [tutorial, setTutorial] = useState<Chapter | null>(() =>
    !launchHasReview && needsTutorial() ? "Overview" : null,
  );
  const openTour = (page: Chapter) => {
    setGuide(false);
    setMobile(false);
    setCommand(false);
    setTutorial(page);
  };
  const replay = () => openTour("Overview");
  const [add, setAdd] = useState(false);
  const [guided, setGuided] = useState<Starter | "choose">();
  const [brief, setBrief] = useState("");
  const [target, setTarget] = useState<string>();
  const [selection, setSelection] = useState("product_availability");
  const [tabKey, setTabKey] = useState(0);
  const [command, setCommand] = useState(false);
  const [query, setQuery] = useState("");
  const [review, setReview] = useState(0);
  const [tick, setTick] = useState(0);
  const [pending, setPending] = useState(0);
  const [newer, setNewer] = useState(false);
  const [updated, setUpdated] = useState(false);
  const [error, setError] = useState<unknown>();
  const [toast, setToast] = useState("");
  const serial = useRef(0);
  const selectedWorkspace = useRef<string | undefined>(undefined);
  const timer = useRef(0);
  const notice = (message: string) => {
    setToast(message);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setToast(""), 3500);
  };
  const id = book?.details.workspace;
  async function load(key?: string, message?: string, selecting = false) {
    // A delayed save or reload from another business must not change the selection.
    if (selecting) selectedWorkspace.current = key;
    else if (key && selectedWorkspace.current !== key) return;
    const sequence = ++serial.current;
    try {
      const directory = await api<Directory>("workspaces");
      const last = directory.admin || launchHasReview ? null : sessionStorage.getItem("operator-workspace");
      const previous = directory.workspaces.find((w) => w.workspace === last);
      const workspace = key ?? previous?.workspace ?? directory.selected;
      if (!workspace && !directory.admin) {
        if (sequence === serial.current) setStart(directory);
        return;
      }
      const details = await api<Details>(workspace + "/details");
      if (sequence !== serial.current) return;
      selectedWorkspace.current = workspace;
      if (!directory.admin) sessionStorage.setItem("operator-workspace", workspace);
      setStart(undefined);
      if (workspace !== id) setUpdated(false);
      else if (
        book &&
        details.service_revision !== book.details.service_revision &&
        book.details.config.capabilities.some((c) => c.enabled)
      ) {
        setUpdated(true);
      }
      setBook({ directory, details });
      setPending(details.pending);
      setReview(details.review);
      setNewer(false);
      setError(undefined);
      if (message) notice(message);
    } catch (e) {
      if (sequence === serial.current) {
        selectedWorkspace.current = id;
        setError(e);
      }
      throw e;
    }
  }
  useEffect(() => {
    void load().catch(() => {});
    return () => window.clearTimeout(timer.current);
  }, []);
  useEffect(() => {
    document.title =
      view + " · " + (book?.details.config.business.name ?? "Company Agents") + " · Company Agents";
  }, [view, book]);
  // Only an owner who enabled checks can trigger a request. The server checks
  // the preference and deadline again, including when several tabs open together.
  useEffect(() => {
    if (!id || !book?.details.updates.due) return;
    let active = true;
    api<Details["updates"]>(id + "/updates", { action: "due" })
      .then((updates) => {
        if (active)
          setBook((old) =>
            old?.details.workspace === id && old.details.updates.due
              ? { ...old, details: { ...old.details, updates } }
              : old,
          );
      })
      .catch(() => {
        // An unavailable check must never block the dashboard. The next local poll refreshes its status.
      });
    return () => {
      active = false;
    };
  }, [id, book?.details.updates.due]);
  useEffect(() => {
    if (!id) return;
    let active = true;
    async function check() {
      if (document.hidden) return;
      try {
        const data = await api<{
          pending: number;
          unresolved_actions: number;
          updates: Details["updates"];
          review: number;
          revision: number;
          domain_lock: Details["domain_lock"];
          modelActive: boolean;
          expired_feeds: string[];
          source_version: number;
        }>(id + "/status");
        if (active) {
          setTick((v) => v + 1);
          setBook((old) => {
            if (!old || old.details.workspace !== id) return old;
            const sessions = old.directory.modelWorkspaces ?? [];
            const modelChanged = sessions.includes(old.details.workspace) !== data.modelActive;
            const changedFeeds =
              old.details.source_version === data.source_version &&
              old.details.feeds.some((f) => f.expired !== data.expired_feeds.includes(f.id));
            const maintenanceChanged =
              old.details.unresolved_actions !== data.unresolved_actions ||
              JSON.stringify(data.updates) !== JSON.stringify(old.details.updates);
            if (!modelChanged && !changedFeeds && !maintenanceChanged) return old;
            const directory = modelChanged
              ? {
                  ...old.directory,
                  modelWorkspaces: data.modelActive
                    ? [...sessions, old.details.workspace]
                    : sessions.filter((key) => key !== id),
                }
              : old.directory;
            const details = changedFeeds
              ? {
                  ...old.details,
                  feeds: old.details.feeds.map((f) => ({ ...f, expired: data.expired_feeds.includes(f.id) })),
                }
              : old.details;
            return {
              directory,
              details: { ...details, updates: data.updates, unresolved_actions: data.unresolved_actions },
            };
          });
          setPending(data.pending);
          setReview(data.review);
          if (
            data.revision !== book?.details.revision ||
            data.domain_lock !== book?.details.domain_lock ||
            data.source_version !== book?.details.source_version
          )
            setNewer(true);
        }
      } catch (e) {
        if (active) setError(e);
      }
    }
    const timerId = window.setInterval(check, 12000);
    window.addEventListener("focus", check);
    return () => {
      active = false;
      window.clearInterval(timerId);
      window.removeEventListener("focus", check);
    };
  }, [id, book?.details.revision, book?.details.domain_lock, book?.details.source_version]);
  useEffect(() => {
    const keyboard = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setMobile(false);
        setChooser(false);
      }
      if (
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === "k" &&
        !document.querySelector("dialog[open]")
      ) {
        e.preventDefault();
        setMobile(false);
        setCommand(true);
        setQuery("");
      }
    };
    const away = (e: PointerEvent) => {
      if (!(e.target as Element).closest(".workspace-picker")) setChooser(false);
    };
    document.addEventListener("keydown", keyboard);
    document.addEventListener("pointerdown", away);
    return () => {
      document.removeEventListener("keydown", keyboard);
      document.removeEventListener("pointerdown", away);
    };
  }, []);
  useEffect(() => {
    if (!mobile) return;
    const screen = window.matchMedia("(max-width: 1050px)");
    const wide = () => {
      if (!screen.matches) setMobile(false);
    };
    const anchor = document.activeElement as HTMLElement | null;
    document.querySelector<HTMLButtonElement>(".sidebar .mobile-button")?.focus({ preventScroll: true });
    screen.addEventListener("change", wide);
    return () => {
      screen.removeEventListener("change", wide);
      if (!document.querySelector("dialog[open]")) anchor?.focus({ preventScroll: true });
    };
  }, [mobile]);
  const go = (v: View, reference?: string) => {
    if (v !== view) setToast("");
    setTarget(reference);
    if (v === "Capabilities" && reference) {
      setSelection(reference);
      setTabKey((k) => k + 1);
    }
    if (v === view && !reference && window.matchMedia("(max-width: 930px)").matches)
      document.querySelector<HTMLButtonElement>(".detail-open .list-back")?.click();
    setMobile(false);
    setChooser(false);
    setCommand(false);
    if (v === "Connections") setUpdated(false);
    setView(v);
    setAdd(false);
    window.scrollTo({ top: 0 });
  };
  useEffect(() => {
    if (target !== "software-heading" && target !== "actions-heading") return;
    const heading = document.getElementById(target);
    heading?.focus({ preventScroll: true });
    heading?.scrollIntoView({ block: "center" });
  }, [target, view]);
  const choose = async (key: string) => {
    setChooser(false);
    await load(key, undefined, true);
    if (selectedWorkspace.current !== key) return;
    setCreate(false);
    setBrief("");
    setGuided(undefined);
    setSelection("product_availability");
    go("Company agent setup");
    setTabKey((k) => k + 1);
  };
  const addOne = () => {
    go("Capabilities");
    setAdd(true);
  };
  if (!book && start)
    return (
      <main className="login-page">
        <div className="login-wrap">
          <ThemeButton />
          <div className="login-brand">
            <img src="/assets/mark.svg?v=10" width="32" height="32" alt="" />
            Company Agents
          </div>
          <section className="login-card">
            <h1>{start.workspaces.length ? "Choose a business" : "Set up your business"}</h1>
            <p>
              {start.workspaces.length
                ? "Open a local workspace to continue."
                : "Paste the setup request into your coding agent. It will guide you from here."}
            </p>
            <div className="stack">
              {start.workspaces.map((w) => (
                <button key={w.workspace} onClick={() => choose(w.workspace).catch(() => {})}>
                  {w.name} · {w.domain}
                </button>
              ))}
              {!start.workspaces.length && <Snippet primary code={setupPrompt} label="Copy instructions" />}
              <button
                className={start.workspaces.length ? "primary full" : "full"}
                onClick={() => setCreate(true)}
              >
                {start.workspaces.length ? "New workspace" : "Set up here"}
                <ArrowRight size={16} />
              </button>
              <button className="ghost full" onClick={replay}>
                <BookOpen size={16} />
                Replay tutorial
              </button>
              <Alert error={error} />
            </div>
          </section>
        </div>
        {create && (
          <NewBusiness
            directory={start}
            close={() => setCreate(false)}
            done={async (key, created) => {
              await choose(key);
              if (created) setGuided("choose");
            }}
          />
        )}
        {tutorial && <Tutorial start={tutorial} close={() => setTutorial(null)} />}
      </main>
    );
  if (!book)
    return (
      <div className="loading">
        <img alt="" width="42" src="/assets/mark.svg?v=10" />
        <h1>Company Agents</h1>
        {error ? (
          <>
            <p>{humanError(error)}</p>
            {location.protocol === "https:" || location.hostname === "localhost" ? (
              <p>Sign in again or contact the person who runs this dashboard.</p>
            ) : (
              <p>
                Run <code>./companyagents serve</code> from the project folder.
              </p>
            )}
          </>
        ) : (
          <p role="status">Opening workspace…</p>
        )}
      </div>
    );
  const { details: d, directory: dir } = book;
  const name = d.config.business.name;
  const actions: Actions = {
    details: d,
    directory: dir,
    pending,
    review,
    tick,
    reload: (message) => load(id, message),
    showUpdates: (updates) => {
      setBook((old) =>
        old && old.details.workspace === id ? { ...old, details: { ...old.details, updates } } : old,
      );
    },
    navigate: go,
    createWorkspace: () => setCreate(true),
    addCapability: (item) => setGuided(item ?? "choose"),
    notify: notice,
    save: async (config, message) => {
      const saved = await api<{ service_effect?: string }>(id + "/config", { ...snapshot(d), config }, "PUT");
      await load(
        id,
        saved.service_effect === "live" ? "Saved. Published answers now use the new values." : message,
      );
    },
  };
  const link = (v: View, quick = false) => {
    const Icon = routes[v];
    return (
      <button key={v} title={v} aria-current={v === view ? "page" : undefined} onClick={() => go(v)}>
        <Icon size={quick ? 20 : 18} />
        <span>{quick && v === "Company agent setup" ? "Setup" : v}</span>
        {v === "Company agent setup" && review > 0 && <b className="count">{review}</b>}
        {v === "Inbox" && pending > 0 && <b className="count">{pending}</b>}
      </button>
    );
  };
  const commands = [
    {
      name: "Add capability",
      icon: Plus,
      run: () => {
        setCommand(false);
        setGuided("choose");
      },
    },
    { name: "Replay tutorial", icon: BookOpen, run: replay },
    ...pages.map((v) => ({ name: v, icon: routes[v], run: () => go(v) })),
    ...d.config.capabilities.map((c) => ({
      name: c.name,
      icon: Boxes,
      run: () => {
        go("Capabilities", c.id);
      },
    })),
    {
      name: "Create workspace",
      icon: Plus,
      run: () => {
        setCommand(false);
        setCreate(true);
      },
    },
  ].filter(
    (x) =>
      (!dir.admin || x.name !== "Create workspace") &&
      x.name.toLowerCase().includes(query.trim().toLowerCase()),
  );
  const content = {
    "Company agent setup": <Setup actions={actions} text={brief} setText={setBrief} />,
    Capabilities: (
      <Capabilities
        initialDetail={!!target}
        actions={actions}
        select={setSelection}
        selection={selection}
        add={add}
        setAdd={setAdd}
      />
    ),
    Inbox: <Inbox actions={actions} reference={target} />,
    Connections: <Connections actions={actions} showLists={target === "lists"} />,
    History: <History actions={actions} />,
    Settings: <Settings key={d.revision} actions={actions} />,
  };
  return (
    <div className={"shell" + (collapsed ? " collapsed" : "") + (mobile ? " mobile-open" : "")}>
      <a inert={mobile} className="skip" href="#content">
        Skip to content
      </a>
      {mobile && (
        <button
          tabIndex={-1}
          className="scrim"
          onClick={() => setMobile(false)}
          aria-label="Close navigation"
        />
      )}
      <aside className="sidebar">
        <div className="brand">
          <img width="30" height="30" alt="" src="/assets/mark.svg?v=10" />
          <span>Company Agents</span>
          <button aria-label="Close menu" onClick={() => setMobile(false)} className="icon mobile-button">
            <X size={18} />
          </button>
        </div>
        <div className="workspace-picker">
          <button className="workspace" aria-expanded={chooser} onClick={() => setChooser((v) => !v)}>
            <span className="sr">Switch workspace </span>
            <span className="business-icon">
              <Folder size={17} />
            </span>
            <span className="workspace-name">
              <strong>{name}</strong> <small>{d.config.business.domain}</small>
            </span>
            <ChevronsUpDown size={15} />
          </button>
          {chooser && (
            <div className="popup workspaces" aria-label="Workspaces">
              {dir.workspaces.map((w) => (
                <button key={w.workspace} onClick={() => choose(w.workspace).catch(() => {})}>
                  <span>
                    <strong>{w.name}</strong>
                    <small>{w.workspace}</small>
                  </span>
                  {w.workspace === id && <Check size={16} />}
                </button>
              ))}
              {!dir.admin && (
                <button
                  onClick={() => {
                    setCreate(true);
                    setChooser(false);
                    setMobile(false);
                  }}
                >
                  <Plus size={15} />
                  New workspace
                </button>
              )}
            </div>
          )}
        </div>
        <nav className="nav" aria-label="Workspace">
          <small>Workspace</small>
          {pages.slice(0, 4).map((v) => link(v))}
          <small>Manage</small>
          {pages.slice(4).map((v) => link(v))}
        </nav>
        <div className="side-bottom">
          <button className="guide-button" onClick={replay} title="Replay tutorial">
            <BookOpen size={17} />
            <span>Replay tutorial</span>
            <ArrowRight size={14} />
          </button>
          <div className="local">
            <span className="dot" />
            <div>
              <strong>{dir.admin ? "Signed in" : "Local session"}</strong>
              <small>{dir.admin ? "Business admin" : "Only on this computer"}</small>
            </div>
          </div>
        </div>
      </aside>
      <div className="main-area" inert={mobile}>
        <header className="top">
          <div className="crumbs">
            <button
              className="icon desktop-button"
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              onClick={() => setCollapsed((v) => !v)}
            >
              <PanelLeft size={17} />
            </button>
            <button
              className="icon mobile-button"
              aria-label="Open navigation"
              onClick={() => setMobile(true)}
            >
              <Menu size={19} />
            </button>
            <span className="divider" />
            <img className="phone-brand" src="/assets/mark.svg?v=10" alt="" width="22" height="22" />
            <span className="crumb-name">{name}</span>
            <ChevronRight size={13} />
            <strong>{view}</strong>
          </div>
          <div className="top-right">
            <button
              className="find"
              aria-label="Quick find"
              aria-keyshortcuts="Meta+k Control+k"
              onClick={() => {
                setQuery("");
                setCommand(true);
              }}
            >
              <Search size={15} />
              <span>Quick find</span>
              <kbd aria-hidden="true">
                <Command size={11} />
              </kbd>
            </button>
            <span className="divider" />
            <ThemeButton />
            <button className="icon" aria-label="Open quick guide" onClick={() => setGuide(true)}>
              <CircleHelp size={18} />
            </button>
            {dir.admin && <SignOut />}
          </div>
        </header>
        <div className="content" id="content" tabIndex={-1} key={id + "-" + tabKey}>
          {newer && (
            <div className="notice row spread">
              The workspace changed. Reload to review it.
              <button onClick={() => load(id).catch(() => {})}>Reload</button>
            </div>
          )}
          {!newer && updated && view !== "Connections" && (
            <div className="notice row update-notice" role="status">
              <span>
                Settings version {d.revision} saved. Restart any live agent with the reviewed settings and
                check the site.
              </span>
              <button onClick={() => go("Connections")}>Review website</button>
              <button className="icon" aria-label="Dismiss update reminder" onClick={() => setUpdated(false)}>
                <X size={15} />
              </button>
            </div>
          )}
          {d.unresolved_actions > 0 && view !== "Connections" && (
            <div className="notice row update-notice" role="status">
              <span>
                {d.unresolved_actions === 1
                  ? "One action needs a status check."
                  : d.unresolved_actions + " actions need a status check."}{" "}
                Avoid sending anything twice.
              </span>
              <button onClick={() => go("Connections", "actions-heading")}>Review actions</button>
            </div>
          )}
          {d.updates.available && view !== "Settings" && (
            <div className="notice row update-notice" role="status">
              <span>
                Company Agents {d.updates.latest}{" "}
                {d.updates.status === "unavailable"
                  ? "was available at the last successful check."
                  : "is available."}
              </span>
              <button onClick={() => go("Settings", "software-heading")}>Review update</button>
            </div>
          )}
          <Alert error={error} />
          {content[view]}
        </div>
      </div>
      <div role="navigation" aria-label="Quick access" inert={mobile} className="quick-nav">
        {pages.slice(0, 3).map((v) => link(v, true))}
        <button
          aria-label="Open navigation menu"
          aria-expanded={mobile}
          aria-current={pages.indexOf(view) > 2 ? "page" : undefined}
          onClick={() => setMobile(true)}
        >
          <Menu size={20} />
          <span>Menu</span>
        </button>
      </div>
      {create && !dir.admin && (
        <NewBusiness
          directory={dir}
          close={() => setCreate(false)}
          done={async (key, created) => {
            await choose(key);
            if (created) setGuided("choose");
          }}
        />
      )}
      {guided && (
        <Guided
          start={guided}
          actions={actions}
          close={() => setGuided(undefined)}
          assistant={(goal) => {
            setGuided(undefined);
            if (goal && !brief.trim()) setBrief(goal);
            go("Company agent setup");
            requestAnimationFrame(() => document.querySelector<HTMLTextAreaElement>("#brief")?.focus());
          }}
          manual={() => {
            setGuided(undefined);
            addOne();
          }}
        />
      )}
      {guide && (
        <Guide
          close={() => setGuide(false)}
          navigate={go}
          replay={replay}
          page={view}
          explain={() => openTour(view)}
          add={addOne}
        />
      )}
      {tutorial && <Tutorial start={tutorial} close={() => setTutorial(null)} />}
      {command && (
        <Modal title="Quick find" close={() => setCommand(false)}>
          <div className="modal-body stack">
            <label className="search">
              <Search size={17} />
              <input
                data-focus
                aria-label="Find a page or capability"
                value={query}
                placeholder="Find a page or capability"
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && commands[0]) commands[0].run();
                }}
              />
            </label>
            <div className="command-list">
              {commands.map((c, i) => (
                <button onClick={c.run} key={i}>
                  <c.icon size={16} />
                  {c.name}
                </button>
              ))}
              {!commands.length && <p>No results. Try a shorter search.</p>}
            </div>
          </div>
        </Modal>
      )}
      {toast && (
        <div role="status" className="toast">
          <Check size={15} />
          {toast}
        </div>
      )}
      <span className="sr">
        <LockKeyhole size={12} />
        Private local workspace
      </span>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <AdminGate>
    <App />
  </AdminGate>,
);
