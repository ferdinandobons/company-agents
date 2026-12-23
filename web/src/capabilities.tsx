import { useEffect, useState } from "react";
import {
  ArrowLeft,
  ChevronRight,
  CircleCheck,
  Ellipsis,
  Pause,
  Pencil,
  Play,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { type Actions, type Capability } from "./api";
import { Badge, Confirm, Empty, Glyph, Header, types, useDetailPane, type Confirmation } from "./ui";
import { Editor } from "./editor";
import { TestPanel } from "./test-panel";

type Filter = "All" | "Enabled" | "Drafts";

function enableNotice(cap: Capability) {
  if (cap.kind === "connected") {
    const identity =
      cap.access === "verified_contact"
        ? "Your business must verify the customer’s contact details through A2A."
        : cap.access === "signed_in"
          ? "Customers must sign in with your business and use A2A."
          : "";
    if (cap.mode === "action") {
      return [
        identity,
        "Customers must confirm before this tool changes records. Website access requires separate approval.",
      ]
        .filter(Boolean)
        .join(" ");
    }
    if (identity) return identity;
  }
  return "Connected apps on this computer can use this tool.";
}

type Props = {
  actions: Actions;
  selection: string;
  initialDetail: boolean;
  select: (id: string) => void;
  add: boolean;
  setAdd: (value: boolean) => void;
};
export function Capabilities({ actions, selection, select, add, setAdd, initialDetail }: Props) {
  const [filter, setFilter] = useState<Filter>("All");
  const [query, setQuery] = useState("");
  const [edit, setEdit] = useState<Capability>();
  const [action, setAction] = useState<Confirmation>();
  const [open, setOpen] = useState<string>();
  const config = actions.details.config;
  const items = config.capabilities;
  const counts = {
    All: items.length,
    Enabled: items.filter((c) => c.enabled).length,
    Drafts: items.filter((c) => !c.enabled).length,
  };
  const match = items.filter(
    (c) =>
      (filter === "All" || c.enabled === (filter === "Enabled")) &&
      [c.name, c.id, c.description, types[c.kind].label]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  const selected = match.find((c) => c.id === selection) ?? match[0];
  const pane = useDetailPane(initialDetail);
  const close = () => {
    setEdit(undefined);
    setAdd(false);
  };
  const reset = () => {
    setFilter("All");
    setQuery("");
  };
  const done = (id: string) => {
    reset();
    select(id);
    close();
    pane.open();
  };
  useEffect(() => {
    if (!open) return;
    const dismiss = (e: PointerEvent) => {
      if (!(e.target as Element).closest(".item-menu")) setOpen(undefined);
    };
    const escape = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(undefined);
    };
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);
  function toggle(cap: Capability) {
    setOpen(undefined);
    const enabled = !cap.enabled;
    setAction({
      title: (enabled ? "Enable " : "Disable ") + cap.name + "?",
      message: enabled
        ? enableNotice(cap)
        : cap.kind === "intake"
          ? "New requests stop. Staff keep the history, but customers cannot read replies until you enable this capability again."
          : "Stops new calls.",
      button: enabled ? "Enable locally" : "Disable",
      act: async () => {
        await actions.save(
          {
            ...config,
            capabilities: items.map((c) => (c.id === cap.id ? { ...c, enabled } : c)),
          },
          cap.name + (enabled ? " enabled" : " disabled"),
        );
        reset();
        select(cap.id);
      },
    });
  }
  function remove(cap: Capability) {
    setOpen(undefined);
    setAction({
      title: "Remove " + cap.name + "?",
      message:
        cap.kind === "intake"
          ? "Customers will lose access to their receipts. Staff keep the history. You can restore the tool in History."
          : "Removes this tool. Undo in History.",
      button: "Remove",
      danger: true,
      act: () =>
        actions.save({ ...config, capabilities: items.filter((c) => c.id !== cap.id) }, "Capability removed"),
    });
  }
  return (
    <>
      <Header title="Capabilities" subtitle="What your company agent can do">
        <button className="primary" onClick={() => actions.addCapability()}>
          <Plus size={17} />
          Add capability
        </button>
      </Header>
      {!items.length ? (
        <div className="panel">
          <Empty title="Start with one useful answer" hint="Try opening hours, stock or a quote request.">
            <button className="primary" onClick={() => actions.addCapability()}>
              <Plus size={16} />
              Add your first capability
            </button>
            <button className="link" onClick={() => actions.navigate("Company agent setup")}>
              Ask your coding agent <ChevronRight size={14} />
            </button>
          </Empty>
        </div>
      ) : (
        <div className={"cap-layout split" + (selected && pane.detail ? " detail-open" : "")}>
          <div>
            <div className="filters">
              <div className="tabs" role="group" aria-label="Filter by status">
                {(["All", "Enabled", "Drafts"] as const).map((f) => (
                  <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>
                    {f}
                    <span>{counts[f]}</span>
                  </button>
                ))}
              </div>
              <label className="search">
                <Search size={16} />
                <input
                  aria-label="Search capabilities"
                  placeholder="Search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
                {query && (
                  <button aria-label="Clear search" onClick={() => setQuery("")}>
                    <X size={14} />
                  </button>
                )}
              </label>
            </div>
            <section className="panel cap-list" aria-label="Configured capabilities">
              {match.map((item, index) => (
                <div className={"item" + (selected?.id === item.id ? " chosen" : "")} key={item.id}>
                  <button
                    className="item-core"
                    aria-pressed={selected?.id === item.id}
                    onClick={(event) => {
                      select(item.id);
                      pane.open(event.currentTarget);
                    }}
                  >
                    <Glyph cap={item} />
                    <span className="item-copy">
                      <strong>{item.name}</strong>
                      <small>{item.description}</small>
                    </span>
                    {item.kind === "intake" && item.enabled && item.paused ? (
                      <small>Paused</small>
                    ) : (
                      <Badge enabled={item.enabled} />
                    )}
                  </button>
                  <div className="item-menu">
                    <button
                      className="icon"
                      aria-label={"Actions for " + item.name}
                      aria-expanded={open === item.id}
                      onClick={() => setOpen(open === item.id ? undefined : item.id)}
                    >
                      <Ellipsis size={18} />
                    </button>
                    {open === item.id && (
                      <div className={"popup " + (index > 3 ? "up" : "")}>
                        {item.kind !== "connected" && (
                          <button
                            onClick={() => {
                              setOpen(undefined);
                              setEdit(item);
                            }}
                          >
                            <Pencil size={15} />
                            Edit capability
                          </button>
                        )}
                        {item.kind === "intake" && item.enabled && (
                          <button
                            onClick={() => {
                              setOpen(undefined);
                              const paused = !item.paused;
                              setAction({
                                title: paused ? "Pause new requests?" : "Resume new requests?",
                                message:
                                  "Existing receipts stay on file. Online checks resume when the updated service is running.",
                                button: paused ? "Pause" : "Resume",
                                act: () =>
                                  actions.save(
                                    {
                                      ...config,
                                      capabilities: items.map((c) =>
                                        c.id === item.id ? { ...item, paused } : c,
                                      ),
                                    },
                                    paused ? "New requests paused" : "New requests resumed",
                                  ),
                              });
                            }}
                          >
                            {item.paused ? <Play size={15} /> : <Pause size={15} />}{" "}
                            {item.paused ? "Resume requests" : "Pause requests"}
                          </button>
                        )}
                        <button
                          onClick={() => {
                            if (!item.enabled && !actions.details.tested.includes(item.id)) {
                              setOpen(undefined);
                              if (item.kind === "connected") done(item.id);
                              else setEdit(item);
                              return;
                            }
                            toggle(item);
                          }}
                        >
                          {item.enabled ? <Pause size={15} /> : <Play size={15} />}
                          {item.enabled
                            ? "Disable"
                            : actions.details.tested.includes(item.id)
                              ? "Enable locally"
                              : "Test and enable"}
                        </button>
                        <button className="danger-link" onClick={() => remove(item)}>
                          <Trash2 size={15} />
                          Remove
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              ))}
              {!match.length && (
                <Empty title="No matching capabilities" hint="Try another search or view the full list.">
                  <button onClick={reset}>Clear filters</button>
                </Empty>
              )}
            </section>
            <div className="quiet-note">
              <CircleCheck size={14} />
              <span>Connected apps can use only the capabilities you enable.</span>
            </div>
          </div>
          <div className="test-slot">
            <button ref={pane.backRef} className="link list-back" onClick={pane.back}>
              <ArrowLeft size={17} />
              All capabilities
            </button>
            {selected && (
              <TestPanel
                cap={selected}
                key={selected.id + ":" + actions.details.revision}
                actions={actions}
                edit={() => setEdit(selected)}
                enable={() => toggle(selected)}
              />
            )}
          </div>
        </div>
      )}
      {(add || edit) && <Editor actions={actions} original={edit} close={close} done={done} />}
      {action && <Confirm action={action} changes={actions.details} close={() => setAction(undefined)} />}
    </>
  );
}
