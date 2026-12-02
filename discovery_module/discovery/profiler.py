"""
Discovery & Assessment — Stage 1 of the data migration pipeline.

Profiles one or more Excel/CSV source files: inventories columns and types,
flags data quality issues (duplicates, inconsistent formats, likely orphaned
foreign keys across files), and produces the inputs for a scope document +
risk report.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

DATE_HINT_RE = re.compile(r"(date|_at$|_on$|time)", re.IGNORECASE)
ID_HINT_RE = re.compile(r"(^id$|_id$|^id_|code$|number$|no$)", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Column-level profiling
# ---------------------------------------------------------------------------

@dataclass
class ColumnProfile:
    name: str
    inferred_type: str
    null_count: int
    null_pct: float
    unique_count: int
    unique_pct: float
    sample_values: list[str]
    looks_like_id: bool
    format_issues: list[str] = field(default_factory=list)


def _infer_type(series: pd.Series) -> str:
    non_null = series.dropna()
    if non_null.empty:
        return "empty"
    if DATE_HINT_RE.search(series.name or ""):
        parsed = pd.to_datetime(non_null, errors="coerce", format="mixed")
        if parsed.notna().mean() > 0.7:
            return "date"
    numeric = pd.to_numeric(non_null.str.replace(",", "", regex=False), errors="coerce")
    if numeric.notna().mean() > 0.9:
        return "numeric"
    if non_null.nunique() / max(len(non_null), 1) < 0.05 and non_null.nunique() < 50:
        return "categorical"
    return "text"


def _detect_format_issues(series: pd.Series, inferred_type: str) -> list[str]:
    issues = []
    non_null = series.dropna().astype(str)
    if non_null.empty:
        return issues

    # Leading/trailing whitespace
    if (non_null != non_null.str.strip()).any():
        issues.append("contains leading/trailing whitespace")

    # Mixed case on otherwise-categorical text (e.g. "Active" vs "active" vs "ACTIVE")
    if inferred_type == "categorical":
        collapsed = non_null.str.strip().str.lower().nunique()
        raw = non_null.str.strip().nunique()
        if raw > collapsed:
            issues.append(f"inconsistent casing collapses {raw} values into {collapsed}")

    # Mixed date formats
    if inferred_type == "date":
        formats_seen = set()
        for v in non_null.head(200):
            if re.match(r"^\d{4}-\d{2}-\d{2}", v):
                formats_seen.add("YYYY-MM-DD")
            elif re.match(r"^\d{1,2}/\d{1,2}/\d{2,4}", v):
                formats_seen.add("MM/DD/YYYY or DD/MM/YYYY")
            elif re.match(r"^\d{1,2}-\d{1,2}-\d{2,4}", v):
                formats_seen.add("DD-MM-YYYY")
        if len(formats_seen) > 1:
            issues.append(f"mixed date formats detected: {', '.join(sorted(formats_seen))}")

    # Numeric stored with inconsistent separators
    if inferred_type == "numeric":
        has_comma = non_null.str.contains(",").any()
        has_plain = (~non_null.str.contains(",")).any()
        if has_comma and has_plain:
            issues.append("numeric values mix comma-separated and plain formats")

    return issues


def profile_table(df: pd.DataFrame) -> list[ColumnProfile]:
    profiles = []
    n = len(df)
    for col in df.columns:
        series = df[col]
        inferred = _infer_type(series)
        null_count = int(series.isna().sum())
        unique_count = int(series.nunique(dropna=True))
        profiles.append(
            ColumnProfile(
                name=col,
                inferred_type=inferred,
                null_count=null_count,
                null_pct=round(100 * null_count / n, 1) if n else 0.0,
                unique_count=unique_count,
                unique_pct=round(100 * unique_count / n, 1) if n else 0.0,
                sample_values=series.dropna().astype(str).unique()[:5].tolist(),
                looks_like_id=bool(ID_HINT_RE.search(col)),
                format_issues=_detect_format_issues(series, inferred),
            )
        )
    return profiles


# ---------------------------------------------------------------------------
# Table-level and cross-table checks
# ---------------------------------------------------------------------------

@dataclass
class TableReport:
    name: str
    row_count: int
    column_count: int
    duplicate_row_count: int
    columns: list[ColumnProfile]
    duplicate_key_columns: list[tuple[str, int]]  # (column, number of duplicate values)


def assess_table(name: str, df: pd.DataFrame) -> TableReport:
    columns = profile_table(df)
    dup_rows = int(df.duplicated().sum())

    dup_keys = []
    for col_profile in columns:
        if col_profile.looks_like_id:
            dup_count = int(df[col_profile.name].dropna().duplicated().sum())
            if dup_count > 0:
                dup_keys.append((col_profile.name, dup_count))

    return TableReport(
        name=name,
        row_count=len(df),
        column_count=len(df.columns),
        duplicate_row_count=dup_rows,
        columns=columns,
        duplicate_key_columns=dup_keys,
    )


@dataclass
class OrphanedKeyFinding:
    child_table: str
    child_column: str
    parent_table: str
    parent_column: str
    orphaned_count: int
    orphaned_pct: float
    source: str = "heuristic"  # "declared" = real DB constraint, "heuristic" = name-matching guess


# A declared foreign key, as reported by a schema-aware connector (e.g. SQL):
# (child_table, child_column, parent_table, parent_column)
DeclaredFK = tuple[str, str, str, str]


def _check_fk(
    child_name: str, child_col: str, parent_name: str, parent_col: str,
    tables: dict[str, pd.DataFrame], source: str,
) -> OrphanedKeyFinding | None:
    parent_values = set(tables[parent_name][parent_col].dropna())
    child_values = tables[child_name][child_col].dropna()
    if child_values.empty:
        return None
    orphaned = child_values[~child_values.isin(parent_values)]
    if len(orphaned) == 0:
        return None
    return OrphanedKeyFinding(
        child_table=child_name,
        child_column=child_col,
        parent_table=parent_name,
        parent_column=parent_col,
        orphaned_count=len(orphaned),
        orphaned_pct=round(100 * len(orphaned) / len(child_values), 1),
        source=source,
    )


def _detect_orphaned_keys_heuristic(tables: dict[str, pd.DataFrame]) -> list[OrphanedKeyFinding]:
    """Name-matching fallback for schema-less sources (flat files): for every
    *_id-style column, look for a table whose likely primary key (an 'id'
    column, or a column with the same name) contains all referenced values.
    """
    findings: list[OrphanedKeyFinding] = []

    # Candidate primary keys: a column literally named "id" or "<table>_id"
    # with (near-)unique values.
    primary_keys: dict[str, str] = {}
    for tname, df in tables.items():
        for col in df.columns:
            if col.lower() == "id" or ID_HINT_RE.search(col):
                non_null = df[col].dropna()
                if non_null.empty:
                    continue
                # Near-unique is enough to treat as a primary key candidate;
                # exact duplicates are already caught separately as their own risk.
                uniqueness = non_null.nunique() / len(non_null)
                if uniqueness >= 0.8:
                    primary_keys[tname] = col
                    break

    for child_name, child_df in tables.items():
        for col in child_df.columns:
            if not ID_HINT_RE.search(col) or col.lower() == "id":
                continue
            for parent_name, parent_key in primary_keys.items():
                if parent_name == child_name:
                    continue
                # Loose match: does the FK column name relate to the parent table?
                base = parent_name.split("::")[-1].rstrip("s").lower()
                if base not in col.lower():
                    continue
                finding = _check_fk(child_name, col, parent_name, parent_key, tables, source="heuristic")
                if finding:
                    findings.append(finding)
    return findings


def detect_orphaned_keys(
    tables: dict[str, pd.DataFrame], declared_fks: list[DeclaredFK] | None = None,
) -> list[OrphanedKeyFinding]:
    """Find foreign key references that don't resolve to an existing row.

    When `declared_fks` is provided (real constraints reflected from a
    schema-aware source like a SQL database), those are checked exactly —
    no guessing needed. Otherwise falls back to name-matching heuristics,
    which is what flat files (CSV/Excel) require since they carry no
    schema metadata.
    """
    if declared_fks:
        findings = []
        for child_table, child_col, parent_table, parent_col in declared_fks:
            if child_table not in tables or parent_table not in tables:
                continue
            finding = _check_fk(child_table, child_col, parent_table, parent_col, tables, source="declared")
            if finding:
                findings.append(finding)
        return findings

    return _detect_orphaned_keys_heuristic(tables)


def assess_all(
    tables: dict[str, pd.DataFrame], declared_fks: list[DeclaredFK] | None = None,
) -> tuple[list[TableReport], list[OrphanedKeyFinding]]:
    table_reports = [assess_table(name, df) for name, df in tables.items()]
    orphaned = detect_orphaned_keys(tables, declared_fks)
    return table_reports, orphaned
