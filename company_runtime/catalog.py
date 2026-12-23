"""The CLI, model, customer schema and browser use the same public task catalogue."""

from pathlib import Path

from company_agent import setup_guidance

from .models import Json, parse

GUIDANCE: dict[str, str] = setup_guidance()
CATALOG = parse(Path(__file__).with_name("templates.json").read_bytes())
TEMPLATES: dict[str, Json] = {t["id"]: t for group in CATALOG.values() for t in group}


def field_format(tool: str, name: str) -> str:
    for field in TEMPLATES.get(tool, {}).get("fields", []):
        if field["key"] == name:
            return str(field.get("format", "text"))
    return "text"
