"""
Human review layer for AI-proposed mappings.

A person approves, corrects, or rejects each proposal. Every correction
(where the human's answer differs from what the LLM proposed) is logged —
this is the trail that lets mapping accuracy compound across projects
instead of resetting with every new client, per the pipeline design.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .llm_mapper import MappingProposal


def apply_review(
    proposals: list[MappingProposal],
    decisions: dict[tuple[str, str], dict],
) -> list[MappingProposal]:
    """Applies human decisions to proposals.

    `decisions` keys are (source_table, source_column). Each value is a dict
    that may contain "status" ("approved"|"corrected"|"rejected") and, for
    corrections, the replacement "target_table"/"target_column"/"transformation".
    Proposals with no matching decision are left as "proposed" — still awaiting review.
    """
    reviewed = []
    for p in proposals:
        decision = decisions.get((p.source_table, p.source_column))
        if not decision:
            reviewed.append(p)
            continue

        status = decision.get("status", "approved")
        if status == "corrected":
            reviewed.append(
                MappingProposal(
                    source_table=p.source_table,
                    source_column=p.source_column,
                    target_table=decision.get("target_table", p.target_table),
                    target_column=decision.get("target_column", p.target_column),
                    transformation=decision.get("transformation", p.transformation),
                    confidence=p.confidence,
                    reasoning=p.reasoning,
                    status="corrected",
                )
            )
        elif status == "rejected":
            reviewed.append(
                MappingProposal(**{**asdict(p), "status": "rejected", "target_table": None, "target_column": None})
            )
        else:
            reviewed.append(MappingProposal(**{**asdict(p), "status": "approved"}))
    return reviewed


def log_corrections(
    original: list[MappingProposal],
    reviewed: list[MappingProposal],
    log_path: str | Path,
) -> int:
    """Appends every human correction to a JSONL log for future reuse.

    Only genuine corrections are logged (where the human's target differs
    from the LLM's proposal) — approvals aren't logged, since they don't
    teach the mapper anything new. Returns the number of corrections logged.
    """
    by_key = {(p.source_table, p.source_column): p for p in original}
    log_path = Path(log_path)
    entries = []

    for r in reviewed:
        if r.status != "corrected":
            continue
        orig = by_key.get((r.source_table, r.source_column))
        if orig is None:
            continue
        entries.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "source_column": r.source_column,
            "source_table": r.source_table,
            "llm_proposed_target": f"{orig.target_table}.{orig.target_column}" if orig.target_table else None,
            "human_corrected_target": f"{r.target_table}.{r.target_column}" if r.target_table else None,
            "transformation": r.transformation,
        })

    if entries:
        with open(log_path, "a", encoding="utf-8") as f:
            for entry in entries:
                f.write(json.dumps(entry) + "\n")

    return len(entries)
