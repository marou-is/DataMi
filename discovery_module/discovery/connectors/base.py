"""
Common interface every source connector implements.

A connector's only job is to yield {table_name: DataFrame} (and, optionally,
real foreign key metadata when the source has a schema). Everything
downstream — profiler.py, report.py — works purely off that shape, so
adding a new source system means writing one connector, not touching
profiling logic. This is the "Connector SDK" the pipeline design calls for.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd


class Connector(ABC):
    """Base class for every source system connector (files, SQL, APIs, ...)."""

    @abstractmethod
    def get_tables(self) -> dict[str, pd.DataFrame]:
        """Return {table_name: DataFrame} for every table/sheet/object visible to this connector."""
        raise NotImplementedError

    def get_declared_foreign_keys(self) -> list[tuple[str, str, str, str]]:
        """Return real FK constraints as (child_table, child_col, parent_table, parent_col).

        Schema-less sources (flat files, most CRM/ERP REST APIs) have nothing
        to declare here, so the default is empty — profiler.py falls back to
        name-matching heuristics in that case. Schema-aware sources (SQL
        databases) should override this with the real constraints.
        """
        return []
