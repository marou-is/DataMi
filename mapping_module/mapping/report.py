"""Turns mapping proposals into the Stage-2 deliverables: a human-readable
review report and a machine-readable export for Stage 3 (extraction/transformation).
"""

from __future__ import annotations

import json
from dataclasses import asdict

from .llm_mapper import MappingProposal

CONFIDENCE_ORDER = {"low": 0, "medium": 1, "high": 2}
STATUS_ORDER = {"proposed": 0, "corrected": 1, "approved": 2, "rejected": 3}


def build_mapping_report(proposals: list[MappingProposal]) -> str:
    lines = ["# Schema mapping report", ""]
    counts: dict[str, int] = {}
    for p in proposals:
        counts[p.status] = counts.get(p.status, 0) + 1
    summary = " · ".join(f"{n} {status}" for status, n in sorted(counts.items(), key=lambda kv: STATUS_ORDER[kv[0]]))
    lines.append(f"**{len(proposals)} fields profiled** — {summary}")
    lines.append("")

    unmatched = [p for p in proposals if p.status != "rejected" and not p.target_table]
    if unmatched:
        lines.append(f"**{len(unmatched)} column(s) with no confident target match** — needs manual review, listed first.")
        lines.append("")

    ordering = sorted(
        proposals,
        key=lambda p: (
            p.target_table is not None,       # unmatched first
            STATUS_ORDER.get(p.status, 9),    # then unreviewed, so nothing gets missed
            -CONFIDENCE_ORDER.get(p.confidence, 0),
        ),
    )

    lines.append("| Source | → Target | Transformation | Confidence | Status | Reasoning |")
    lines.append("|---|---|---|---|---|---|")
    for p in ordering:
        target = f"{p.target_table}.{p.target_column}" if p.target_table else "*(no match)*"
        lines.append(
            f"| {p.source_table}.{p.source_column} | {target} | {p.transformation} "
            f"| {p.confidence} | {p.status} | {p.reasoning} |"
        )

    return "\n".join(lines)


def build_mapping_json(proposals: list[MappingProposal]) -> str:
    """Machine-readable export — the Stage 2 -> Stage 3 handoff."""
    return json.dumps([asdict(p) for p in proposals], indent=2)
