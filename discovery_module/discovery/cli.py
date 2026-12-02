"""
Usage:
    # CSV/Excel
    python -m discovery.cli files sample_data/customers.csv sample_data/orders.csv --out ./discovery_output

    # MySQL / Postgres / any SQLAlchemy-supported DB
    python -m discovery.cli sql "mysql+pymysql://user:pass@host:3306/dbname" --out ./discovery_output
    python -m discovery.cli sql "mysql+pymysql://user:pass@host:3306/dbname" --tables customers orders --sample-rows 5000

    # Generic CRM/ERP REST API (offset pagination example)
    python -m discovery.cli api https://api.example-crm.com/v3 \\
        --object contacts:/contacts:results:offset \\
        --object deals:/deals:results:offset \\
        --token YOUR_API_TOKEN
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .connectors.api import APIConnector, APIObject
from .connectors.base import Connector
from .connectors.files import FileConnector
from .profiler import assess_all
from .report import build_risk_report, build_scope_document, build_source_profile_json


def _parse_object_spec(spec: str) -> APIObject:
    """Parses --object "name:path:data_field:pagination" into an APIObject."""
    parts = spec.split(":")
    if len(parts) < 2:
        raise ValueError(f"Invalid --object spec '{spec}'. Expected name:path[:data_field[:pagination]]")
    name, path = parts[0], parts[1]
    data_field = parts[2] if len(parts) > 2 and parts[2] else None
    pagination = parts[3] if len(parts) > 3 and parts[3] else "offset"
    return APIObject(name=name, path=path, data_field=data_field, pagination=pagination)


def build_connector(args: argparse.Namespace) -> Connector:
    if args.source == "files":
        return FileConnector(args.files)

    if args.source == "sql":
        # Imported lazily: SQLAlchemy is an optional dependency, only needed
        # for this source type.
        from .connectors.sql import SQLConnector

        return SQLConnector(
            connection_url=args.connection_url,
            tables=args.tables,
            sample_rows=args.sample_rows,
        )

    if args.source == "api":
        headers = {"Authorization": f"Bearer {args.token}"} if args.token else {}
        objects = [_parse_object_spec(spec) for spec in args.object]
        return APIConnector(base_url=args.base_url, objects=objects, headers=headers)

    raise ValueError(f"Unknown source type: {args.source}")


def main() -> None:
    # Shared --out flag: defined on a parent parser and passed to every
    # subparser, so it can be given after the subcommand (e.g. "files a.csv
    # --out ./x"), which is where users naturally type it. A --out on the
    # top-level parser alone would only work *before* the subcommand name —
    # argparse doesn't share top-level flags with subparsers automatically.
    out_parent = argparse.ArgumentParser(add_help=False)
    out_parent.add_argument("--out", default="./discovery_output", help="Output directory for reports")

    parser = argparse.ArgumentParser(description="Stage 1: Discovery & Assessment", parents=[out_parent])
    subparsers = parser.add_subparsers(dest="source", required=True)

    p_files = subparsers.add_parser("files", help="Profile local CSV/Excel files", parents=[out_parent])
    p_files.add_argument("files", nargs="+", help="Paths to CSV or Excel files")

    p_sql = subparsers.add_parser("sql", help="Profile tables in a SQL database (MySQL, Postgres, etc.)", parents=[out_parent])
    p_sql.add_argument("connection_url", help="SQLAlchemy connection URL, e.g. mysql+pymysql://user:pass@host/db")
    p_sql.add_argument("--tables", nargs="*", default=None, help="Specific tables to profile (default: all)")
    p_sql.add_argument("--sample-rows", type=int, default=None, help="Only pull N rows per table (recommended for large tables)")

    p_api = subparsers.add_parser("api", help="Profile objects from a CRM/ERP REST API", parents=[out_parent])
    p_api.add_argument("base_url", help="API base URL, e.g. https://api.example-crm.com/v3")
    p_api.add_argument(
        "--object", action="append", required=True,
        help='Object to pull, as "name:path:data_field:pagination", e.g. "contacts:/contacts:results:offset". '
             "pagination is one of none|offset|page|cursor (default offset). Repeatable.",
    )
    p_api.add_argument("--token", default=None, help="Bearer token for the Authorization header")

    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    connector = build_connector(args)
    tables = connector.get_tables()
    declared_fks = connector.get_declared_foreign_keys()

    table_reports, orphaned = assess_all(tables, declared_fks)

    scope_md = build_scope_document(table_reports)
    risk_md = build_risk_report(table_reports, orphaned)
    profile_json = build_source_profile_json(table_reports)

    (out_dir / "scope_document.md").write_text(scope_md, encoding="utf-8")
    (out_dir / "risk_report.md").write_text(risk_md, encoding="utf-8")
    (out_dir / "source_profile.json").write_text(profile_json, encoding="utf-8")

    print(f"Profiled {len(tables)} table(s), {sum(t.row_count for t in table_reports)} total rows.")
    print(f"Wrote {out_dir / 'scope_document.md'}")
    print(f"Wrote {out_dir / 'risk_report.md'}")
    print(f"Wrote {out_dir / 'source_profile.json'}  (input for Stage 2: schema mapping)")


if __name__ == "__main__":
    main()
