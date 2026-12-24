"""Render single-host deployment files. Generating them never installs or starts services."""

from __future__ import annotations

import json
import re
import shlex
from argparse import Namespace
from pathlib import Path

from . import hosting, language, model_access
from .discovery import INDEX
from .models import Json, Problem
from .protocols import CARD, MANIFEST
from .providers import Local, Unavailable
from .storage import HOME, STATE, inside
from .store import Store


def server_path(path: Path) -> str:
    location = str(path)
    if not path.is_absolute() or path == Path("/") or not re.fullmatch(r"/[A-Za-z0-9._+ /-]+", location):
        raise Problem("Use an absolute, simple installation and data path on the server.")
    return location


def quoted(word: str) -> str:
    if not word.isprintable():
        raise Problem("Remove control characters from the service settings.")
    return (
        '"' + word.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$") + '"'
    )


def unit(
    user: str, label: str, command: list[str], *, model: str | None = None, credential: str | None = None
) -> str:
    project, state = server_path(HOME), server_path(STATE)
    lines = [
        "[Unit]",
        f"Description=Company Agents {label}",
        "After=network-online.target",
        "Wants=network-online.target",
    ]
    if model:
        lines.extend([f"Wants={model}", f"After={model}"])
    lines += [
        "",
        "[Service]",
        "Type=exec",
        "User=" + user,
        "UMask=0077",
        "WorkingDirectory=" + project,
        'Environment="COMPANY_AGENT_HOME=' + state + '"',
        'Environment="COMPANY_AGENT_SERVICE_MODE=1"',
    ]
    if credential:
        lines.append("LoadCredentialEncrypted=deepseek:" + credential)
    lines += [
        "ExecStart=" + " ".join(quoted(word) for word in [str(HOME / "companyagents"), *command]),
        "Restart=on-failure",
        "RestartSec=10s",
        "TimeoutStopSec=45s",
        "NoNewPrivileges=yes",
        "ProtectSystem=strict",
        "PrivateTmp=yes",
        "ProtectKernelModules=yes",
        "ProtectKernelTunables=yes",
        "ProtectControlGroups=yes",
        "RestrictSUIDSGID=yes",
        "LimitCORE=0",
        'ReadWritePaths="' + state + '"',
        "",
        "[Install]",
        "WantedBy=multi-user.target",
        "",
    ]
    return "\n".join(lines)


def _website_files(plan: Json) -> dict[str, str]:
    """Keep publishable discovery documents separate from private service files."""
    public = plan["discovery"]["primary_files"]
    if not public:
        return {}
    paths = (CARD, MANIFEST, *INDEX)
    if set(public) != set(paths):
        raise Problem("Review the four website discovery files before generating a bundle.")
    return {
        "website" + path: json.dumps(public[path], ensure_ascii=False, allow_nan=False, indent=2) + "\n"
        for path in paths
    }


def generate(store: Store, plan: Json, flags: Namespace) -> Json:
    record = hosting.SavedSelection.model_validate(plan["selection_record"])
    args = record.selection
    user = args.service_user or ""
    if not re.fullmatch("[a-z_][a-z0-9_-]{0,30}", user) or user in {"root", "nobody"}:
        raise Problem("Choose the dedicated Linux service account with --service-user.")
    if not args.expose:
        raise Problem("List each approved public tool with --expose before creating a service.")
    if args.include_admin and not plan["admin_owner_set"]:
        raise Problem("Set up the admin privately on the host first, or omit --include-admin.")
    from . import connectors
    from .models import Connected

    snapshot = store.read()
    for cap in snapshot.config.capabilities:
        if (
            isinstance(cap, Connected)
            and cap.id in args.expose
            and connectors.endpoint(store, cap.connector).parent != store.folder
        ):
            raise Problem(
                "Use a shorter private COMPANY_AGENT_HOME on the server so the adapter socket fits inside it."
            )
    if snapshot.revision != plan["revision"]:
        raise Problem("Review the current revision first.")
    title = "company-" + store.key
    files: dict[str, str] = {}
    customer = shlex.split(plan["after_approval"]["customer"])[1:]
    provider = plan["questions"]
    model_file, credential = None, None
    if provider != "off":
        if language.endpoint(store).parent != store.folder:
            raise Problem(
                "Use a shorter private COMPANY_AGENT_HOME on the server so the model socket fits inside it."
            )
        if not args.limit or not 1 <= args.limit <= model_access.SERVICE_MAX:
            raise Problem("Choose the approved cumulative attempt allowance with --limit.")
        if model_access.used(store, remote=provider == "deepseek") >= args.limit:
            raise Problem(
                "The service has already reached this allowance. Review usage and get approval first."
            )
        model = [
            "-w",
            store.key,
            "model-session",
            "--service",
            "--provider",
            provider,
            "--limit",
            str(args.limit),
        ]
        if provider == "local":
            if not args.model or args.key_source or args.model_port in (args.port, args.admin_port):
                raise Problem(
                    "Choose the installed model with --model and a separate local inference port."
                )
            try:
                Local(args.model, args.model_port)
            except Unavailable as issue:
                raise Problem(str(issue)) from None
            model.extend(["--model", args.model, "--port", str(args.model_port)])
        else:
            if args.model or not args.key_source:
                raise Problem(
                    "Choose --key-source credential or saved for the paid model. Never enter a key here."
                )
            if args.key_source == "credential":
                credential = "/etc/credstore.encrypted/" + title + "-deepseek"
            elif not model_access.stored(store):
                raise Problem(
                    "Use the service credential manager or set model-key privately on this host first."
                )
            model.extend(["--key-source", args.key_source])
        model_file = title + "-model.service"
        files[model_file] = unit(user, store.key + " model", model, credential=credential)
    elif args.key_source or args.model or args.limit is not None:
        raise Problem("Select --questions local or deepseek before adding a model service.")
    selection = record.model_dump_json(indent=2) + "\n"
    files[title + "-customer.service"] = hosting.selection_marker(selection.encode()) + unit(
        user, store.key + " customer", customer, model=model_file
    )
    if args.include_admin:
        admin = shlex.split(plan["after_approval"]["optional_admin"])[1:]
        files[title + "-admin.service"] = unit(user, store.key + " admin", admin)
    for host, settings in plan["https_routes"].items():
        if not settings["optional"] or args.include_admin:
            files[host + ".nginx"] = hosting.nginx(plan, host) + "\n"
    directory: Path = flags.bundle
    if directory.exists() or directory.is_symlink():
        raise Problem("Choose a new directory for the hosting review. Existing files are unchanged.")
    if not directory.parent.is_dir():
        raise Problem("Choose a directory under an existing private parent.")
    changed = None
    if flags.reuse is not None:
        if inside(directory.resolve(), flags.reuse):
            raise Problem("Choose a directory outside the previous hosting bundle.")
        changed = [
            name
            for name, body in files.items()
            if hosting.bundle_file(flags.reuse, name) != body.encode()
        ]
    files["selection.json"] = selection
    website = _website_files(plan)
    directory.mkdir(mode=0o700)
    if website:
        (directory / "website").mkdir(mode=0o700)
        (directory / "website" / ".well-known").mkdir(mode=0o700)
    for name, body in (files | website).items():
        with (directory / name).open("x", encoding="utf-8") as output:
            output.write(body)
    return {
        "status": "prepared",
        "published": False,
        "workspace": store.key,
        "revision": plan["revision"],
        "service_revision": plan["service_revision"],
        "directory": str(directory),
        "files": list(files),
        "static_files": list(website),
        "reused_revision": plan["reused_revision"],
        "changed_service_files": changed,
        "user": user,
        "public_tools": plan["customer_tools"],
        "provider": provider,
        "cumulative_limit": args.limit,
        "encrypted_credential": credential,
        "admin_included": args.include_admin,
        "website_link": plan["website_link"],
        "discovery": plan["discovery"],
        "next": (
            "Compare the files with the running services. "
            + ("Review static_files for the main website. Keep the rest private. " if website else "")
            + "Review access, costs and changes with the owner before installation. Keep the approved bundle for hosting --reuse. Follow docs/server.md."
        ),
    }
