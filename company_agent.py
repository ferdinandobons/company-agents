"""Offline configuration planner for a company agent. No network or database access."""
import argparse
import json
from pathlib import Path
import re
import sys
import unicodedata

MAX_BYTES = 2_000_000
DRAFT = "company.json"
PREVIEW = "poppy.preview.json"
HTTP_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}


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
    require(isinstance(name, str) and name.strip() and len(name) <= 120
            and not any(unicodedata.category(c).startswith("C") for c in name),
            "Use a public company name of 1–120 characters.")
    return name.strip()


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "The JSON document contains a duplicate key.")
        result[key] = value
    return result


def read_object(path):
    require(path.is_file() and not path.is_symlink(),
            "Provide a regular, non-symlink JSON file.")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    require(len(raw) <= MAX_BYTES, "Provide a smaller JSON export (2 MB maximum).")
    result = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    require(isinstance(result, dict), "Expected a JSON object.")
    return result


def label(value):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._:-]{0,127}", value),
            "Provide simple, unique operation or view names in the metadata export.")
    return value


def inspect_source(path):
    """Only keep bounded identifiers from an explicitly provided metadata snapshot."""
    data = read_object(path)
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
    if model is not None:
        require(isinstance(model, str) and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._:/-]{0,126}", model)
                and "://" not in model, "Supply a local model name, never a URL or access key.")
    org = {"domain": host, "name": public_name(host if name is None else name)}
    draft = {
        "format": 1,
        "business": org,
        "runtime_host": runtime,
        "inference": {"mode": "local", "model": model, "remote_fallback": False},
        "inventory": [inspect_source(p) for p in sources],
        "enabled_operations": [],
        "published": False,
    }
    preview = {
        "protocol_version": "1.0",
        "organization": org,
        "agent": {"protocols": [{
            "type": "poppy",
            "endpoint": f"https://{runtime}/poppy/conversations",
            "description": "Ask the business about its available services.",
            "access": "session",
        }]},
    }
    return draft, preview


def report(draft, preview):
    host = draft["business"]["domain"]
    count = sum(len(source["items"]) for source in draft["inventory"])
    steps = []
    if not draft["inference"]["model"]:
        steps.append("Choose a local model for open-ended requests.")
    if not count:
        steps.append("Choose a staff owner for inquiries or provide service metadata.")
    else:
        steps.append("Select a business outcome and review data ownership, permissions and verification.")
    steps += [
        "Confirm the business domain, runtime host and public name with the operator.",
        "A running service, authentication, and live end-to-end checks are required before publication.",
    ]
    return {
        "status": "offline_draft", "published": False, "ready_for_traffic": False,
        "discovery_url": f"https://{host}/.well-known/poppy.json",
        "conversation_url": preview["agent"]["protocols"][0]["endpoint"],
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


def run(args):
    folder = args.directory
    if args.command == "doctor":
        saved = read_object(folder / DRAFT)
        org = saved.get("business")
        inference = saved.get("inference")
        require(isinstance(org, dict) and isinstance(inference, dict), "Invalid draft structure.")
        draft, preview = build(org.get("domain"), org.get("name"), saved.get("runtime_host"),
                               inference.get("model"), args.source)
        require(encode(saved) == encode(draft),
                "Draft or source inventory differs. Supply the original exports in order or review a fresh plan.")
        require(read_object(folder / PREVIEW) == preview,
                "Discovery preview differs from the draft. Review both before proceeding.")
        return report(draft, preview)

    draft, preview = build(args.domain, args.name, args.runtime_host, args.model, args.source)
    result = report(draft, preview)
    if args.command == "init":
        install(folder, draft, preview)
    else:
        result.update(draft=draft, preview=preview)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for action, purpose in (("plan", "Preview in memory"), ("init", "Write a new private draft"),
                            ("doctor", "Check existing draft against the same source snapshots")):
        command = commands.add_parser(action, help=purpose)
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
        result = run(args)
    except FileExistsError:
        result = {"error": "A draft already exists. Use doctor, plan or a different --directory."}
    except (OSError, UnicodeError, RecursionError):
        result = {"error": "Check the local path, access permissions, hostname and UTF-8 input."}
    except ValueError as exc:
        result = {"error": str(exc)}
    print(encode(result), end="")
    return 2 if "error" in result else 0


if __name__ == "__main__":
    sys.exit(main())
