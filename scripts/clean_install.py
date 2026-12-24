"""Reproduce the documented operator journey from a minimal source distribution."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check_external_project(root: Path, env: dict[str, str], sources: list[Path]) -> None:
    """An installed product can remain read-only while a coding agent configures a business."""
    # The test owns a new data folder and adapter project, both outside this installation.
    sample = root / "test_adapters.py"
    shutil.copy2(ROOT / "runtime_tests" / sample.name, sample)
    modes = {path: path.stat().st_mode & 0o777 for path in [*sources, sample]}

    def fingerprint():
        return {
            p.relative_to(root): hashlib.sha256(p.read_bytes()).digest() for p in modes if p.is_file()
        }

    before = fingerprint()
    with tempfile.TemporaryDirectory(prefix="Business data ") as data:
        try:
            for path, mode in modes.items():
                path.chmod(mode & ~0o222)
            subprocess.run(
                [
                    str(root / ".venv/bin/python"),
                    "-B",
                    "-m",
                    "unittest",
                    "test_adapters.Adapters.test_business_project_and_real_setup_client",
                ],
                env={
                    **env,
                    "COMPANY_AGENT_HOME": str(Path(data).resolve() / "state"),
                    "COMPANY_AGENT_SERVICE_MODE": "1",
                    "UV_OFFLINE": "1",
                },
                cwd=root,
                check=True,
                timeout=120,
            )
            assert before == fingerprint()
        finally:
            for path, mode in modes.items():
                path.chmod(mode)
    print("Configured an external business adapter with the installed product sources read-only.")


def main():
    with (
        tempfile.TemporaryDirectory(prefix="Company Agents ") as folder,
        tempfile.TemporaryDirectory(prefix="Existing business ") as client,
    ):
        root = Path(folder).resolve()
        for name in (
            "companyagents",
            "company_agent.py",
            "PROMPT.txt",
            "scripts/bootstrap-uv",
            "requirements.lock",
            "requirements.in",
            "AGENTS.md",
            "CLAUDE.md",
            "GEMINI.md",
            "SECURITY.md",
            "SETUP.md",
            "README.md",
            "CHANGELOG.md",
            "LICENSE",
            "WHY_THIS_AGENT.md",
        ):
            (root / name).parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(ROOT / name, root / name)
        for directory in ("examples", "company_runtime", "docs"):
            for path in (ROOT / directory).rglob("*"):
                if path.is_relative_to(ROOT / "docs" / "research"):
                    continue
                if not path.is_file() or path.suffix not in {
                    ".json",
                    ".csv",
                    ".py",
                    ".js",
                    ".txt",
                    ".css",
                    ".woff2",
                    ".svg",
                    ".html",
                    ".md",
                }:
                    continue
                if path.is_symlink():
                    raise RuntimeError("Build from regular files only.")
                output = root / path.relative_to(ROOT)
                output.parent.mkdir(exist_ok=True, parents=True)
                shutil.copy2(path, output)
        # Record the entire source distribution before installation adds environments and private data.
        sources = [root, *root.rglob("*")]
        env = {
            k: v
            for k, v in os.environ.items()
            if k
            in {
                "HOME",
                "PATH",
                "TMPDIR",
                "LANG",
                "UV_CACHE_DIR",
                "UV_OFFLINE",
                "UV_PYTHON_INSTALL_DIR",
                "PIP_CACHE_DIR",
            }
        }

        def run(*args, body=None):
            p = subprocess.run(
                [str(root / "companyagents"), *args],
                cwd=root,
                text=True,
                capture_output=True,
                env=env,
                input=json.dumps(body) if body else "",
                timeout=180,
            )
            if p.returncode:
                raise RuntimeError(f"Failed ./companyagents {' '.join(args)}: {p.stderr[-450:]}")
            return json.loads(p.stdout)

        prompt = subprocess.check_output(
            [str(root / "companyagents"), "prompt"], cwd=root, env=env, text=True, timeout=30
        ).strip()
        assert "business memories" in prompt and not (root / ".venv").exists()
        version = (root / "company_runtime/version.txt").read_text().strip()
        assert (
            subprocess.check_output(
                [str(root / "companyagents"), "--version"], cwd=root, env=env, text=True, timeout=10
            ).strip()
            == "Company Agents " + version
        )
        short_help = subprocess.check_output(
            [str(root / "companyagents"), "--help"], cwd=root, env=env, text=True, timeout=10
        )
        assert "Install if needed" in short_help and "setup-mcp" not in short_help
        assert not (root / ".venv").exists()
        first = run()
        assert first["installation"]["software_version"] == version
        assert (
            first["mode"] == "first_setup"
            and first["example"] == "passed"
            and not first["business_created"]
        )
        assert first["phases"] == [s["name"] for s in run("guide")["stages"]]
        assert not (root / "web").exists()
        assert (root / "docs/THIRD_PARTY_NOTICES.txt").is_file()
        assert run("list") == []
        print("Installed in an empty checkout. Temporary example removed.", flush=True)
        assert run("setup", "examples/company.json", "--preview")["status"] == "preview"
        assert not run("list")
        proposal = run("setup", "examples/company.json")
        key = proposal["workspace"]

        def w(*args, body=None):
            return run("-w", key, *args, body=body)

        def approve(item):
            review = w("review", item["request"])
            assert review["proposal"]["reports"] == item["reports"] and not review["outdated"]
            assert (
                w("decide", item["request"], "approve", "--version", str(review["version"]))["status"]
                == "approved"
            )

        pending = run()
        assert key == "studio-example" and pending["status"] == "awaiting_review"
        assert w("updates") == pending["updates"]
        assert not pending["updates"]["enabled"] and pending["updates"]["installed"] == version
        assert w("operations")["unresolved"]["total"] == 0
        assert pending["mode"] == "resume" and proposal["request"] in pending["next"]
        approve(proposal)
        ready = w("readiness")
        assert ready["status"] == "local_only" and ready["services"]["local_check"] == "passed"
        assert ready["https"]["status"] == ready["model"]["status"] == "not_requested"
        assert not ready["backend"] and not ready["model"]["session_available"]
        plan = w("context")["conversation_plan"]
        assert plan == w("guide", "--phase", "3")["observed"]["conversation_plan"]
        assert plan["guide"] == "docs/conversations.md" and (root / plan["guide"]).is_file()
        result = run("verify")
        assert result["isolated_drafts"] == ["request_appointment"]
        assert result["inbox_tests"] == 2 and result["temporary_receipts"] == 4
        assert result["next"] is None and not result["business_inbox_changed"]
        assert run("admin")["owner_set"] is False
        assert w("inbox") == []
        project = Path(client).resolve()
        instructions = project / "AGENTS.md"
        instructions.write_text("# Existing business\n")
        handoff = ("handoff", "--project", str(project), "--client", "codex")
        note = w(*handoff)
        assert note["status"] == "preview"
        assert instructions.read_text() == "# Existing business\n"
        assert w(*handoff, "--approve", note["review_id"])["status"] == "saved"
        assert w(*handoff)["status"] == "already_present"
        assert instructions.read_text().startswith("# Existing business\n")
        assert f"./companyagents -w {key}`" in instructions.read_text()
        assert w()["mode"] == "manage" and w()["next"] == f"./companyagents -w {key} context"
        context = w("context")
        previous = w("inspect", "opening_hours")
        assert previous["domain"] == "studio.example" and previous["revision"] == context["revision"]
        assert previous["capability"]["id"] == "opening_hours"
        edit = {
            "domain": "studio.example",
            "revision": context["revision"],
            "tasks": [{"template": "opening_hours", "answer": "Weekdays, 9 am to 7 pm London time."}],
        }
        before = w("test", "opening_hours")
        changed_hours = w("setup", "-", body=edit)
        assert changed_hours["reports"][0]["before"]["answer"] == before["text"]
        assert "7 pm" in changed_hours["proposed"][0]["answer"]
        assert w("test", "opening_hours") == before
        approve(changed_hours)
        assert "7 pm" in w("test", "opening_hours")["text"]
        assert "7 pm" in w("inspect", "opening_hours")["capability"]["answer"]
        assert len(run("list")) == 1
        print(
            "Found the same business from its project note and updated only its approved hours.",
            flush=True,
        )
        rental = {"domain": "studio.example", "tasks": [{"template": "request_rental"}]}
        approve(w("setup", "-", body=rental))
        assert w("setup", "-", body=rental)["status"] == "unchanged"
        report = w("sync", "stock", "examples/stock.csv")
        assert w("sync", "stock", "examples/stock.csv", "--approve", report["review_id"])["saved"]
        stock = {
            "domain": "studio.example",
            "tasks": [{"template": "product_availability", "feed": "stock", "example_key": "PROJECTOR"}],
        }
        approve(w("setup", "-", body=stock))
        assert "projectors" in w("test", "product_availability")["text"]
        current = root / "current stock.csv"
        current.write_bytes((root / "examples/stock.csv").read_bytes())
        last_export = time.time() - 15
        os.utime(current, (last_export, last_export))
        job = ("sync", "stock", current.name, "--max-age", "60")
        policy = w(*job)
        assert policy["policy_changed"] and not policy["saved"]
        assert w(*job, "--approve", policy["review_id"])["saved"]
        current.write_text(current.read_text().replace("Two projectors", "Three projectors"))
        assert w("refresh", "stock", current.name)["saved"]
        assert "Three projectors" in w("test", "product_availability")["text"]
        assert w("inbox", "--tool", "leave_message", "--pending") == []
        result = run("verify")
        assert result["inbox_tests"] == 3 and result["temporary_receipts"] == 6 and w("inbox") == []
        assert "request_rental" in result["a2a_confirmations_and_replies"]
        host = w("hosting", "--accept-requests")
        assert host["external_access"] == "unverified" and len(host["customer_tools"]) == 6
        assert not host["paid_questions"] and not host["signed_poppy"]
        assert w("model-status") == {"active": False}
        assert run("status")["status"] == "enabled_locally"
        print(
            "Approved sample, added rentals and stock, verified MCP and A2A, kept customer inbox empty.",
            flush=True,
        )
        source = ["--source", "examples/catalog.openapi.json"]
        assert run("init", "supplier.example", *source)["action"] == "saved"
        assert run("doctor", *source)["verification"] == "draft_preview_and_exports"
        imported = run("setup", "--draft", ".company-agent", *source)
        assert imported["status"] == "empty" and len(run("list")) == 2
        choice = run()
        assert (
            choice["mode"] == "choose_business"
            and len(choice["workspaces"]) == 2
            and "workspace" not in choice
        )
        assert w()["mode"] == "manage"
        print("Imported a second business from an offline plan with no active tools.")
        check_external_project(root, env, sources)


if __name__ == "__main__":
    main()
