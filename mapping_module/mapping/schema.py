"""
Target schema representation.

A target schema is just the field inventory of the destination system
(Odoo, Salesforce, a target Postgres DB, ...) that source data is being
mapped onto. Kept deliberately simple — a flat list of fields — since the
LLM-assisted mapper in llm_mapper.py just needs names, types, and
descriptions to propose sensible mappings.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass
class TargetField:
    table: str
    column: str
    type: str
    required: bool = False
    description: str = ""


def load_target_schema(path: str | Path) -> list[TargetField]:
    """Loads a target schema from a JSON file: a list of
    {"table", "column", "type", "required", "description"} objects.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [
        TargetField(
            table=f["table"],
            column=f["column"],
            type=f.get("type", "text"),
            required=f.get("required", False),
            description=f.get("description", ""),
        )
        for f in data
    ]


def schema_to_prompt_lines(schema: list[TargetField]) -> str:
    """Renders the schema compactly for inclusion in an LLM prompt."""
    lines = []
    for f in schema:
        req = " (required)" if f.required else ""
        desc = f" — {f.description}" if f.description else ""
        lines.append(f"- {f.table}.{f.column}: {f.type}{req}{desc}")
    return "\n".join(lines)
