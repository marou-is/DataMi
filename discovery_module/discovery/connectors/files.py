"""CSV/Excel connector — the original Stage-1 source system."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .base import Connector


class FileConnector(Connector):
    """Loads one or more local CSV/Excel files.

    A CSV yields one table (the file stem). An Excel workbook yields one
    table per sheet, since multi-sheet workbooks are common in SME exports
    and each sheet is effectively its own "table" for migration purposes.
    """

    def __init__(self, paths: list[str | Path]):
        self.paths = [Path(p) for p in paths]

    def get_tables(self) -> dict[str, pd.DataFrame]:
        tables: dict[str, pd.DataFrame] = {}
        for path in self.paths:
            tables.update(self._load_one(path))
        return tables

    @staticmethod
    def _load_one(path: Path) -> dict[str, pd.DataFrame]:
        if path.suffix.lower() == ".csv":
            df = pd.read_csv(path, dtype=str, keep_default_na=True)
            return {path.stem: df}

        if path.suffix.lower() in (".xlsx", ".xls"):
            sheets = pd.read_excel(path, sheet_name=None, dtype=str)
            return {f"{path.stem}::{name}": df for name, df in sheets.items()}

        raise ValueError(f"Unsupported file type: {path.suffix}. Expected .csv, .xlsx, or .xls")

    # get_declared_foreign_keys() intentionally not overridden — flat files
    # carry no schema metadata, so profiler.py falls back to its name-matching
    # heuristic for these, same as before.
