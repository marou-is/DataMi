"""Turns profiler.py output into the Stage-1 deliverables:
a scope document (what's there), a risk report (what's wrong with it), and a
machine-readable JSON profile that downstream stages (starting with Stage 2's
schema mapping) can consume directly instead of re-parsing markdown.
"""

from __future__ import annotations

import json

from .profiler import OrphanedKeyFinding, TableReport

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def _severity_for_null_pct(pct: float) -> str | None:
    if pct >= 50:
        return "high"
    if pct >= 15:
        return "medium"
    return None


def build_scope_document(table_reports: list[TableReport]) -> str:
    lines = ["# Discovery scope document", ""]
    lines.append(f"**Tables/sheets found:** {len(table_reports)}")
    lines.append(f"**Total rows across all tables:** {sum(t.row_count for t in table_reports):,}")
    lines.append("")

    for t in table_reports:
        lines.append(f"## {t.name}")
        lines.append(f"- Rows: {t.row_count:,} · Columns: {t.column_count} · Duplicate rows: {t.duplicate_row_count}")
        lines.append("")
        lines.append("| Column | Inferred type | Nulls | Unique | Sample values |")
        lines.append("|---|---|---|---|---|")
        for c in t.columns:
            samples = ", ".join(c.sample_values[:3])
            lines.append(
                f"| {c.name} | {c.inferred_type}{' (id-like)' if c.looks_like_id else ''} "
                f"| {c.null_pct}% | {c.unique_count} ({c.unique_pct}%) | {samples} |"
            )
        lines.append("")

    return "\n".join(lines)


def build_risk_report(table_reports: list[TableReport], orphaned: list[OrphanedKeyFinding]) -> str:
    risks: list[dict] = []

    for t in table_reports:
        if t.duplicate_row_count > 0:
            risks.append({
                "severity": "medium" if t.duplicate_row_count / max(t.row_count, 1) < 0.05 else "high",
                "table": t.name,
                "issue": f"{t.duplicate_row_count} fully duplicate rows",
                "recommendation": "Deduplicate before extraction, or confirm duplicates are intentional.",
            })

        for col, dup_count in t.duplicate_key_columns:
            risks.append({
                "severity": "high",
                "table": t.name,
                "issue": f"'{col}' looks like an identifier but has {dup_count} duplicate values",
                "recommendation": "Confirm the intended primary key before mapping; target systems will likely reject duplicate keys.",
            })

        for c in t.columns:
            sev = _severity_for_null_pct(c.null_pct)
            if sev:
                risks.append({
                    "severity": sev,
                    "table": t.name,
                    "issue": f"'{c.name}' is {c.null_pct}% empty",
                    "recommendation": "Confirm whether this field is required downstream; plan a default or exclusion rule.",
                })
            for issue in c.format_issues:
                risks.append({
                    "severity": "medium",
                    "table": t.name,
                    "issue": f"'{c.name}': {issue}",
                    "recommendation": "Normalize during the transformation stage before loading.",
                })

    for f in orphaned:
        risks.append({
            "severity": "high" if f.orphaned_pct >= 5 else "medium",
            "table": f.child_table,
            "issue": (
                f"'{f.child_column}' references {f.orphaned_count} values "
                f"({f.orphaned_pct}%) not found in {f.parent_table}.{f.parent_column}"
            ),
            "recommendation": "Likely orphaned foreign keys — resolve or flag for exclusion before load to protect referential integrity.",
        })

    risks.sort(key=lambda r: SEVERITY_ORDER[r["severity"]])

    lines = ["# Risk report", ""]
    counts = {"high": 0, "medium": 0, "low": 0}
    for r in risks:
        counts[r["severity"]] += 1
    lines.append(f"**{counts['high']} high · {counts['medium']} medium · {counts['low']} low** severity findings")
    lines.append("")

    if not risks:
        lines.append("No data quality issues detected.")
        return "\n".join(lines)

    lines.append("| Severity | Table | Issue | Recommendation |")
    lines.append("|---|---|---|---|")
    for r in risks:
        lines.append(f"| {r['severity']} | {r['table']} | {r['issue']} | {r['recommendation']} |")

    return "\n".join(lines)


def build_source_profile_json(table_reports: list[TableReport]) -> str:
    """Structured export of the source schema — the Stage 1 -> Stage 2 handoff.

    Deliberately narrow: just table/column names, inferred types, and sample
    values. That's exactly what an LLM-assisted mapping step needs to propose
    source -> target field mappings; the full risk analysis stays in
    risk_report.md rather than bloating this file.
    """
    payload = {
        "tables": [
            {
                "name": t.name,
                "row_count": t.row_count,
                "columns": [
                    {
                        "name": c.name,
                        "inferred_type": c.inferred_type,
                        "looks_like_id": c.looks_like_id,
                        "null_pct": c.null_pct,
                        "sample_values": c.sample_values,
                    }
                    for c in t.columns
                ],
            }
            for t in table_reports
        ]
    }
    return json.dumps(payload, indent=2)
