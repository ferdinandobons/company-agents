"""Offline configuration planner for a company agent. No network or database access."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import sys
import unicodedata

MAX_BYTES = 2_000_000
DRAFT = "company.json"
PREVIEW = "poppy.preview.json"
HTTP_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
SENSITIVE = re.compile(
    r"(?i)(?:\bsk-[a-z0-9_.-]{12,}|\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|-----BEGIN [\w ]*PRIVATE KEY|"
    r"\bbearer +[a-z0-9._~-]{12,}|[a-z][a-z0-9+.-]*://[^\s/]+@|\b(?:password|api[_-]?key)\s*[=:]\s*\S+)"
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def hostname(value):
    """Keep the exact DNS host, including www. Never infer the registrable domain."""
    require(isinstance(value, str), "A DNS hostname is required.")
    value = value.strip()
    if value.lower().startswith("https://"):
        value = value[8:]
    value = value.removesuffix("/").removesuffix(".").lower()
    require(value and len(value) <= 253 and "." in value,
            "Use a DNS hostname such as business.example.")
    parts = value.split(".")
    for label in parts:
        require(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label),
                "Use a DNS name only, without credentials, port or path. Use ASCII or Punycode.")
        if label.startswith("xn--"):
            decoded = label.encode("ascii").decode("idna")
            require(decoded.encode("idna").decode("ascii") == label, "Check the Punycode label.")
    require(re.fullmatch(r"[a-z]{2,63}|xn--[a-z0-9-]+", parts[-1])
            and parts[-1] not in {"local", "localhost", "internal", "onion"},
            "Use a company hostname. IP addresses and local names are unsupported.")
    return value


def public_name(name):
    require(isinstance(name, str) and name.strip() and len(name) <= 120 and not SENSITIVE.search(name)
            and not any(unicodedata.category(c).startswith("C") for c in name),
            "Use a public company name of 1–120 characters.")
    return name.strip()


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "The JSON document contains a duplicate key.")
        result[key] = value
    return result


def canonical(data):
    """Keep source comparison independent of whitespace, with no indentation amplification."""
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True,
                      allow_nan=False).encode("utf-8")


def read_object(path):
    require(path.is_file() and not path.is_symlink(),
            "Provide a regular, non-symlink JSON file.")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    require(len(raw) <= MAX_BYTES, "Provide a smaller JSON export (2 MB maximum).")
    result = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    require(isinstance(result, dict), "Expected a JSON object.")
    try:
        canonical(result)
    except (ValueError, UnicodeError):
        raise ValueError("Use finite numbers and valid UTF-8 characters.") from None
    return result


def label(value):
    require(isinstance(value, str) and not SENSITIVE.search(value) and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._:-]{0,127}", value),
            "Provide simple, unique operation or view names in the metadata export.")
    return value


def inspect_source(path):
    """Only keep bounded identifiers from an explicitly provided metadata snapshot."""
    return inventory(read_object(path))


def inventory(data):
    mcp = data.get("result", data)
    is_mcp = isinstance(mcp, dict) and "tools" in mcp
    require(sum(("openapi" in data, is_mcp, "views" in data)) == 1,
            "Provide one OpenAPI 3 JSON document, MCP tools/list result or view inventory per file.")
    items = []
    if "openapi" in data:
        kind = "openapi"
        require(isinstance(data["openapi"], str) and re.fullmatch(r"3\.\d+\.\d+", data["openapi"])
                and isinstance(data.get("paths"), dict), "Expected OpenAPI 3 with a paths object.")
        for route, operations in data["paths"].items():
            require(route.startswith("/") and isinstance(operations, dict)
                    and "$ref" not in operations,
                    "Use local, expanded OpenAPI path items. References are never followed.")
            for method, operation in operations.items():
                if method in HTTP_METHODS:
                    require(isinstance(operation, dict) and "operationId" in operation,
                            "Give each OpenAPI operation a unique operationId.")
                    items.append({"id": label(operation["operationId"]), "method": method.upper()})
    elif is_mcp:
        kind = "mcp"
        require(isinstance(mcp["tools"], list) and not mcp.get("nextCursor"),
                "Provide the complete exported MCP tool list, with all pages combined.")
        for tool in mcp["tools"]:
            require(isinstance(tool, dict) and isinstance(tool.get("inputSchema"), dict),
                    "Expected an MCP tool name and inputSchema.")
            items.append({"id": label(tool.get("name"))})
    else:
        kind = "views"
        require(isinstance(data["views"], list) and set(data) == {"views"},
                "A view inventory should contain only the views array.")
        for view in data["views"]:
            require(isinstance(view, dict) and set(view) == {"name", "columns"}
                    and isinstance(view["columns"], list) and view["columns"],
                    "Use views with names and column names only. Omit rows, queries and credentials.")
            columns = sorted(label(c) for c in view["columns"])
            require(len(columns) == len(set(columns)), "Duplicate columns in a view.")
            items.append({"id": label(view["name"]), "columns": columns})
    require(len(items) == len({item["id"] for item in items}), "Repeated source operation name.")
    return {"kind": kind, "items": sorted(items, key=lambda x: x["id"])}


def build(domain, name, runtime, model, sources):
    host = hostname(domain)
    runtime = host if runtime is None else hostname(runtime)
    require(runtime == host or runtime.endswith("." + host),
            "For this preview, the runtime host must equal the discovery host or be its subdomain.")
    require(runtime != "admin."+host, "Reserve the admin host for the dashboard.")
    if model is not None:
        require(isinstance(model, str) and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._:/-]{0,126}", model)
                and "://" not in model and not SENSITIVE.search(model), "Supply a local model name, never a URL or access key.")
    org = {"domain": host, "name": public_name(host if name is None else name)}
    operations, fingerprints = [], []
    for number, path in enumerate(sources, start=1):
        try:
            data = read_object(path)
            operations.append(inventory(data))
            fingerprints.append(hashlib.sha256(canonical(data)).hexdigest())
        except (OSError, UnicodeError, RecursionError):
            raise ValueError(f"Check source {number}. Use a readable local UTF-8 JSON file.") from None
        except ValueError as exc:
            raise ValueError(f"Check source {number}. {exc}") from None
    draft = {
        "format": 1,
        "business": org,
        "runtime_host": runtime,
        "inference": {"mode": "local", "model": model, "remote_fallback": False},
        "inventory": operations,
        "source_fingerprints": fingerprints,
        "enabled_operations": [],
        "published": False,
    }
    preview = {
        "protocol_version": "1.0",
        "organization": org,
        "agent": {"protocols": [{
            "type": "a2a",
            "endpoint": f"https://{runtime}/agent",
            "description": f"Read the Agent Card at https://{host}/.well-known/agent-card.json for available services.",
        }]},
    }
    return draft, preview


def address_preview(host, runtime):
    """Setup cannot infer a department route or whether the site is live."""
    return {
        "address_note": (
            "Examples for the main agent. Check the hosting plan before publishing. "
            "A department needs its own --agent-path."
        ),
        "discovery_url": f"https://{host}/.well-known/ard.json",
        "poppy_manifest_url": f"https://{host}/.well-known/poppy.json",
        "assistant_guide_url": f"https://{runtime}/agent",
        "agent_card_url": f"https://{host}/.well-known/agent-card.json",
        "conversation_url": f"https://{runtime}/agent/message:send",
    }


def report(draft, preview):
    host = draft["business"]["domain"]
    count = sum(len(source["items"]) for source in draft["inventory"])
    steps = []
    if not draft["inference"]["model"]:
        steps.append("Direct tools need no model. Choose a model only for free-form questions.")
    if not count:
        steps.append("Choose a staff owner for inquiries or provide service metadata.")
    else:
        steps.append("Select a business outcome and review data ownership, permissions and verification.")
    steps += [
        "Confirm the business domain, runtime host and public name with the operator.",
        "Test locally before choosing how to host the customer endpoint.",
    ]
    return {
        "status": "offline_draft", "published": False, "ready_for_traffic": False,
        **address_preview(host, draft["runtime_host"]),
        "inference": draft["inference"], "candidate_count": count,
        "enabled_operations": [], "next_steps": steps,
    }


def encode(data):
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False, sort_keys=True) + "\n"


def install(folder, draft, preview):
    # The folder must be new. A previous plan, even if edited, must survive a retry.
    files = [(DRAFT, encode(draft)), (PREVIEW, encode(preview))]
    require(all(len(s.encode("utf-8")) <= MAX_BYTES for _, s in files), "Use a smaller inventory.")
    folder.mkdir(mode=0o700, exist_ok=False)
    for name, body in files:
        with (folder / name).open("x", encoding="utf-8") as stream:
            stream.write(body)


def setup_guidance():
    """Guidance for a coding agent working with an existing checkout."""
    data = read_object(Path(__file__).resolve().parent / "company_runtime" / "prompts.json")
    return {key: data[key] for key in ("understand", "finish", "extend")}


def setup_prompt():
    return Path(__file__).with_name("PROMPT.txt").read_text(encoding="utf-8").strip()


def run(args):
    folder = args.directory
    if args.command == "doctor":
        saved = read_object(folder / DRAFT)
        org = saved.get("business")
        inference = saved.get("inference")
        require(isinstance(org, dict) and isinstance(inference, dict), "Invalid draft structure.")
        draft, preview = build(org.get("domain"), org.get("name"), saved.get("runtime_host"),
                               inference.get("model"), args.source)
        legacy = "source_fingerprints" not in saved
        if legacy:
            draft.pop("source_fingerprints")
            # Previous offline drafts described signed sessions only.
            preview["agent"]["protocols"] = [{
                "type": "poppy", "access": "session",
                "endpoint": f"https://{draft['runtime_host']}/poppy/conversations",
                "description": "Ask the business about its available services.",
            }]
        else:
            originals = saved["source_fingerprints"]
            require(isinstance(originals, list), "Invalid draft source list.")
            require(len(originals) == len(args.source),
                    f"Source count differs. Repeat --source for the {len(originals)} original exports in order.")
            for index, (old, new) in enumerate(zip(originals, draft["source_fingerprints"]), start=1):
                require(old == new, f"Source {index} differs. Check the original file and order or prepare a fresh plan.")
        require(canonical(saved) == canonical(draft),
                "Draft or source inventory differs. Supply the original exports in order or review a fresh plan.")
        require(read_object(folder / PREVIEW) == preview,
                "Discovery preview differs from the draft. Review both before proceeding.")
        checked = {
            **report(draft, preview), "action": "checked", "directory": str(folder),
            "verification": "inventory_only" if legacy else "draft_preview_and_exports",
        }
        if legacy and args.source:
            checked["next_steps"].insert(
                0, "This older plan checks operation names only. Use ./companyagents init in a new "
                   "directory with the same domain, settings and exports before running setup."
            )
        else:
            checked["next_command"] = shlex.join([
                "./companyagents", "setup", "--draft", str(folder),
                *[x for p in args.source for x in ("--source", str(p))],
            ])
        return checked

    draft, preview = build(args.domain, args.name, args.runtime_host, args.model, args.source)
    result = report(draft, preview)
    if args.command == "init":
        install(folder, draft, preview)
        result.update(
            action="saved", directory=str(folder),
            next_command=shlex.join(["./companyagents", "doctor", "--directory", str(folder),
                                     *[x for p in args.source for x in ("--source", str(p))]]),
        )
    else:
        result.update(action="planned", draft=draft, preview=preview)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prompt", help="Print the setup request to paste into a coding agent")
    for action, purpose in (("plan", "Preview in memory"), ("init", "Write a new private draft"),
                            ("doctor", "Check existing draft against the same source snapshots")):
        command = commands.add_parser(action, help=purpose)
        command.add_argument("--summary", action="store_true", help="Show a short human-readable result")
        command.add_argument("--source", type=Path, action="append", default=[],
                             help="Local JSON metadata export. Repeat for multiple sources.")
        command.add_argument("--directory", type=Path, default=Path(".company-agent"),
                             help="New or existing private draft directory")
        if action != "doctor":
            command.add_argument("domain", help="Exact company discovery hostname")
            command.add_argument("--name", help="Public display name")
            command.add_argument("--runtime-host", help="Same host or a subdomain")
            command.add_argument("--model", help="Name of an already installed local model")
    args = parser.parse_args()
    try:
        if args.command == "prompt":
            print(setup_prompt())
            return 0
        result = run(args)
    except FileExistsError:
        result = {"error": "A draft already exists. Use doctor, plan or a different --directory."}
    except (OSError, UnicodeError, RecursionError):
        result = {"error": "Check the local path, access permissions, hostname and UTF-8 input."}
    except ValueError as exc:
        result = {"error": str(exc)}
    if args.summary and "error" not in result:
        print(f"Draft {result['action']}. Local only. No operations enabled.")
        if "directory" in result:
            print("Folder", result["directory"])
        print(result["address_note"])
        print("Website catalog", result["discovery_url"])
        print("Agent Card", result["agent_card_url"])
        print("Conversations", result["conversation_url"])
        print("Possible operations", result["candidate_count"])
        if result.get("verification") == "inventory_only" and "next_command" not in result:
            print(result["next_steps"][0])
        if "next_command" in result:
            print("Next", result["next_command"])
    else:
        print(encode(result), end="")
    return 2 if "error" in result else 0


if __name__ == "__main__":
    sys.exit(main())
