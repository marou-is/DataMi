# Discovery & Assessment module (Stage 1)

Profiles source systems and produces the two Stage-1 deliverables from the pipeline:
a **scope document** (what's there) and a **risk report** (what's wrong with it).

Now supports three source types through a shared `Connector` interface:
- **files** — CSV/Excel (the original source)
- **sql** — MySQL, Postgres, or anything else SQLAlchemy has a dialect for
- **api** — generic paginated REST APIs, for CRM/ERP systems (Salesforce, HubSpot, Odoo, ...)

## What it checks
- Column inventory: inferred type, null %, uniqueness, sample values
- Fully duplicate rows
- Duplicate values in ID-like columns
- Inconsistent casing in categorical fields
- Mixed date formats within a column
- Mixed numeric formats (comma vs plain) within a column
- **Orphaned foreign keys** — for SQL sources, checked against the database's *real*
  declared FK constraints; for schema-less sources (files, most REST APIs), falls
  back to a name-matching heuristic (e.g. `orders.customer_id` vs `customers.id`)

## Folder structure
```
discovery_module/
├── discovery/                  <- the Python package (must stay named "discovery")
│   ├── __init__.py
│   ├── profiler.py             <- profiling + risk logic (source-agnostic)
│   ├── report.py                <- markdown report generation
│   ├── cli.py                   <- command-line entry point
│   └── connectors/
│       ├── base.py              <- Connector interface every source implements
│       ├── files.py             <- CSV/Excel
│       ├── sql.py               <- MySQL/Postgres/etc. via SQLAlchemy
│       └── api.py               <- generic paginated REST (CRM/ERP)
├── requirements.txt
├── sample_data/
└── sample_output/
```
Run all commands from inside `discovery_module/` (the parent of the `discovery` folder).

## Install
```
pip install -r requirements.txt
```
`sqlalchemy`/`pymysql` are only needed for the `sql` source, `requests` only for `api` —
if you're only ever profiling files, you can skip those.

## Run

**CSV/Excel:**
```
python -m discovery.cli files path/to/file1.csv path/to/file2.xlsx --out ./discovery_output
```

**MySQL / Postgres / any SQLAlchemy-supported DB:**
```
python -m discovery.cli sql "mysql+pymysql://user:pass@host:3306/dbname" --out ./discovery_output
python -m discovery.cli sql "mysql+pymysql://user:pass@host:3306/dbname" --tables customers orders --sample-rows 5000
```
`--sample-rows` is recommended for large production tables — full-table profiling on a
multi-million-row table is slow and memory-heavy.

**CRM/ERP REST API** (generic — configure per system):
```
python -m discovery.cli api https://api.example-crm.com/v3 \
    --object "contacts:/contacts:results:offset" \
    --object "deals:/deals:results:offset" \
    --token YOUR_API_TOKEN \
    --out ./discovery_output
```
Each `--object` is `name:path:data_field:pagination`. `pagination` is one of
`none|offset|page|cursor`. Real CRM/ERP APIs vary a lot in auth and pagination —
this connector is deliberately generic; a production Connector SDK would wrap
`APIConnector` with one concrete, tested configuration per vendor (Salesforce,
HubSpot, Odoo, ...) rather than making every user hand-configure it.

All three write `scope_document.md` and `risk_report.md` to the output directory.

## Files
- `discovery/profiler.py` — column profiling, duplicate/format detection, orphaned-key logic (declared + heuristic)
- `discovery/report.py` — turns profiler output into the two markdown deliverables
- `discovery/cli.py` — command-line entry point, routes to the right connector
- `discovery/connectors/` — one file per source system, all implementing the same `get_tables()` / `get_declared_foreign_keys()` interface
- `sample_data/` — a deliberately messy CSV example (duplicate row, duplicate id, orphaned FK, mixed date/number formats, whitespace, inconsistent casing)
- `sample_output/` — the reports generated from `sample_data/`, for reference

## Known limitations
- Categorical-casing detection (e.g. "Active" vs "active" vs "ACTIVE") is gated on a
  low uniqueness ratio, which works well on real-size tables but can under-fire on
  very small sample files — not tuned for tiny test data on purpose.
- `APIConnector` covers the common REST pagination styles (offset, page, cursor) but
  isn't a substitute for a real vendor SDK — OAuth flows, rate-limit backoff, and
  vendor-specific quirks (e.g. Salesforce's SOQL, Odoo's XML-RPC) aren't handled here.
- `SQLConnector`'s `LIMIT`-based sampling works on MySQL/Postgres/SQLite; other
  dialects (e.g. SQL Server's `TOP`) would need a small tweak to that query.

## Next steps to extend
- Add a target-schema input so Stage 1 output can seed Stage 2 (AI-assisted schema mapping)
- Swap the CLI for a FastAPI endpoint so results feed the React dashboard
- Add concrete per-vendor connectors (Salesforce, HubSpot, Odoo) as thin subclasses/configs of `APIConnector`
