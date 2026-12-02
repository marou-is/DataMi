"""
AI-assisted schema mapping — Stage 2 of the data migration pipeline.

Feeds the source column profile (from Stage 1's source_profile.json) and the
target schema to an LLM, which proposes field mappings and transformation
rules. A human reviews and corrects these in reviewer.py — this module only
produces the first-pass proposal, never applies anything automatically.

The LLM call itself is dependency-injected (`call_llm`) so the mapping logic
is testable without hitting a real API — see the default `call_anthropic`
for the production implementation.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Callable

import requests

from .schema import TargetField, schema_to_prompt_lines

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-4-6"

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"


@dataclass
class MappingProposal:
    source_table: str
    source_column: str
    target_table: str | None       # None = "no confident match found"
    target_column: str | None
    transformation: str            # e.g. "parse DD-MM-YYYY -> ISO date", "none"
    confidence: str                # "high" | "medium" | "low"
    reasoning: str
    status: str = "proposed"       # "proposed" | "approved" | "corrected" | "rejected"


class MappingResponseError(ValueError):
    """Raised when the LLM's response can't be parsed as a valid mapping proposal."""


def build_prompt(source_profile: dict, target_schema: list[TargetField]) -> str:
    source_lines = []
    for table in source_profile["tables"]:
        source_lines.append(f"Table: {table['name']} ({table['row_count']} rows)")
        for col in table["columns"]:
            # 5 samples instead of 3 — the whole point of the tightened prompt
            # below is to make the model reference actual observed values
            # (e.g. all three date formats, all casing variants), and it can't
            # cite variety it was never shown.
            samples = ", ".join(col["sample_values"][:5])
            source_lines.append(
                f"  - {col['name']}: inferred type={col['inferred_type']}, "
                f"null%={col['null_pct']}, samples=[{samples}]"
            )
    source_block = "\n".join(source_lines)
    target_block = schema_to_prompt_lines(target_schema)

    return f"""You are assisting a data migration. Propose field mappings from the
source columns below to the target schema fields below.

SOURCE COLUMNS:
{source_block}

TARGET SCHEMA:
{target_block}

For every source column, propose the single best-matching target field, or
null if nothing matches confidently.

For the "transformation" field, be SPECIFIC, not a category label. Look at
the actual sample values shown above and write the concrete rule, quoting
the literal values you're reasoning from. A person writing the transformation
code later should not have to go back and re-inspect the data — your
description should be enough on its own.

BAD (a category, not a rule): "enum normalization to boolean"
GOOD (cites the literal values seen): "map \"Active\"/\"active\"/\"ACTIVE\" -> true, \"Inactive\" -> false"

BAD: "currency parsing to decimal"
GOOD: "strip comma thousands separators (e.g. \"1,250.00\" -> 1250.00), then parse as decimal"

BAD: "date reformatting to ISO 8601"
GOOD: "samples show 3 formats — \"2023-01-15\" (already ISO), \"15/02/2023\" (DD/MM/YYYY),
\"03-15-2023\" (MM-DD-YYYY) — detect which pattern each value matches and convert to ISO 8601"

If a column's samples don't show any messiness worth calling out, "none" is a
fine transformation — don't invent detail that isn't there.

Respond with ONLY a JSON array, no other text, no markdown fences. Each
element:
{{"source_table": str, "source_column": str, "target_table": str|null,
  "target_column": str|null, "transformation": str, "confidence": "high"|"medium"|"low",
  "reasoning": str (one short sentence)}}
"""


def call_anthropic(prompt: str, api_key: str | None = None, model: str = DEFAULT_MODEL) -> str:
    """Default LLM call: a direct REST request to the Anthropic Messages API.

    Requires an API key, either passed explicitly or read from the
    ANTHROPIC_API_KEY environment variable (preferred — avoids the key
    ending up in shell history).
    """
    key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError(
            "No Anthropic API key found. Set the ANTHROPIC_API_KEY environment variable, "
            "or pass --api-key (not recommended — ends up in shell history)."
        )

    resp = requests.post(
        ANTHROPIC_API_URL,
        headers={
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": model,
            "max_tokens": 4000,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=60,
    )
    resp.raise_for_status()
    body = resp.json()
    return "".join(block["text"] for block in body["content"] if block.get("type") == "text")


def call_groq(prompt: str, api_key: str | None = None, model: str = DEFAULT_GROQ_MODEL) -> str:
    """Alternative LLM call: Groq's free-tier, OpenAI-compatible chat completions API.

    Different auth header and response shape than Anthropic's — Bearer token
    instead of x-api-key, and the text sits at
    choices[0].message.content instead of content[*].text.

    Requires an API key, either passed explicitly or read from the
    GROQ_API_KEY environment variable (preferred — avoids the key ending up
    in shell history).
    """
    key = api_key or os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError(
            "No Groq API key found. Set the GROQ_API_KEY environment variable, "
            "or pass --api-key (not recommended — ends up in shell history)."
        )

    resp = requests.post(
        GROQ_API_URL,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=60,
    )
    resp.raise_for_status()
    body = resp.json()
    return body["choices"][0]["message"]["content"]


def _parse_response(text: str) -> list[dict]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("```")[1]
        cleaned = cleaned.removeprefix("json").strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise MappingResponseError(f"LLM response was not valid JSON: {exc}\nRaw response:\n{text[:500]}") from exc
    if not isinstance(parsed, list):
        raise MappingResponseError(f"Expected a JSON array of mapping proposals, got {type(parsed).__name__}")
    return parsed


def propose_mappings(
    source_profile: dict,
    target_schema: list[TargetField],
    call_llm: Callable[[str], str] | None = None,
) -> list[MappingProposal]:
    """Runs the AI-assisted mapping step and returns validated proposals.

    `call_llm` defaults to `call_anthropic` (needs ANTHROPIC_API_KEY set).
    Pass a different callable for testing, or to swap in another model/provider.
    """
    call_llm = call_llm or call_anthropic
    prompt = build_prompt(source_profile, target_schema)
    raw = call_llm(prompt)
    parsed = _parse_response(raw)

    valid_targets = {(f.table, f.column) for f in target_schema}
    proposals = []
    for item in parsed:
        try:
            source_table = item["source_table"]
            source_column = item["source_column"]
            target_table = item.get("target_table")
            target_column = item.get("target_column")
        except KeyError as exc:
            raise MappingResponseError(f"Mapping proposal missing required field: {exc}. Item: {item}") from exc

        # Guard against the LLM hallucinating a target field that doesn't
        # exist in the schema we gave it — downgrade to "no match" rather
        # than silently proposing a mapping to a field that isn't real.
        if target_table and (target_table, target_column) not in valid_targets:
            target_table, target_column = None, None
            item["confidence"] = "low"
            item["reasoning"] = (item.get("reasoning", "") + " [target field not in schema — discarded]").strip()

        proposals.append(
            MappingProposal(
                source_table=source_table,
                source_column=source_column,
                target_table=target_table,
                target_column=target_column,
                transformation=item.get("transformation", "none"),
                confidence=item.get("confidence", "low"),
                reasoning=item.get("reasoning", ""),
            )
        )
    return proposals
