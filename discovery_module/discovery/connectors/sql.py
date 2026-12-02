"""
Generic SQL connector, built on SQLAlchemy so the same code works against
MySQL, Postgres, SQLite, and anything else SQLAlchemy has a dialect for —
only the connection URL changes:

    mysql+pymysql://user:password@host:3306/dbname
    postgresql+psycopg2://user:password@host:5432/dbname
    sqlite:///local/path/to.db

Requires: `pip install sqlalchemy` plus the driver for your database
(e.g. `pip install pymysql` for MySQL, `pip install psycopg2-binary` for
Postgres — SQLite needs nothing extra, it's in the Python standard library).

Unlike flat files, a real database can declare its own foreign keys, so this
connector reflects them directly instead of leaving profiler.py to guess
from column names — a strictly more reliable signal for orphaned-key checks.
"""

from __future__ import annotations

import pandas as pd

from .base import Connector

try:
    from sqlalchemy import create_engine, inspect, text
except ImportError as exc:  # pragma: no cover - surfaced to the user, not swallowed
    raise ImportError(
        "SQLConnector needs SQLAlchemy and a DB driver. Install with, e.g.:\n"
        "  pip install sqlalchemy pymysql      # for MySQL\n"
        "  pip install sqlalchemy psycopg2-binary   # for Postgres"
    ) from exc


class SQLConnector(Connector):
    """Reflects and profiles tables from any SQLAlchemy-supported database.

    Args:
        connection_url: SQLAlchemy connection string, e.g.
            "mysql+pymysql://user:pass@host:3306/dbname"
        tables: specific table names to profile. If None, every table the
            connected user can see is reflected and profiled.
        sample_rows: if set, only pull this many rows per table (recommended
            for large production tables — full-table profiling on a
            multi-million-row table is slow and memory-heavy). If None,
            pulls full tables.
    """

    def __init__(
        self,
        connection_url: str,
        tables: list[str] | None = None,
        sample_rows: int | None = None,
    ):
        self.engine = create_engine(connection_url)
        self.requested_tables = tables
        self.sample_rows = sample_rows
        self._inspector = inspect(self.engine)

    def _table_names(self) -> list[str]:
        return self.requested_tables or self._inspector.get_table_names()

    def get_tables(self) -> dict[str, pd.DataFrame]:
        tables: dict[str, pd.DataFrame] = {}
        with self.engine.connect() as conn:
            for name in self._table_names():
                if self.sample_rows:
                    query = text(f"SELECT * FROM {name} LIMIT :n")
                    df = pd.read_sql_query(query, conn, params={"n": self.sample_rows})
                else:
                    df = pd.read_sql_table(name, conn)
                # Profiler expects string-typed columns (matches the file
                # connector's dtype=str) so null/format detection behaves
                # consistently regardless of source.
                tables[name] = df.astype(str).where(df.notna(), None)
        return tables

    def get_declared_foreign_keys(self) -> list[tuple[str, str, str, str]]:
        declared = []
        for table_name in self._table_names():
            for fk in self._inspector.get_foreign_keys(table_name):
                parent_table = fk.get("referred_table")
                parent_cols = fk.get("referred_columns") or []
                child_cols = fk.get("constrained_columns") or []
                for child_col, parent_col in zip(child_cols, parent_cols):
                    declared.append((table_name, child_col, parent_table, parent_col))
        return declared
