"""
Generic REST API connector for CRM/ERP systems.

Real CRM/ERP APIs (Salesforce, HubSpot, Odoo, ...) each have their own auth
scheme and pagination style, so a single hardcoded client can't cover all of
them. This connector is deliberately configurable instead: point it at an
object's endpoint, tell it which pagination style the API uses, and it
yields the same {table_name: DataFrame} shape as every other connector.

This is the shape the pipeline's future per-system connectors (one
FastAPI microservice per system-family) will wrap: same interface, one
concrete configuration per vendor.
"""

from __future__ import annotations

from typing import Any, Literal

import pandas as pd
import requests

from .base import Connector

PaginationStyle = Literal["none", "offset", "page", "cursor"]


class APIObject:
    """Config for a single CRM/ERP object (e.g. "contacts", "deals", "invoices")."""

    def __init__(
        self,
        name: str,
        path: str,
        data_field: str | None = None,
        pagination: PaginationStyle = "offset",
        page_size: int = 100,
        # offset-style params
        limit_param: str = "limit",
        offset_param: str = "offset",
        # page-style params
        page_param: str = "page",
        # cursor-style params
        cursor_param: str = "cursor",
        next_cursor_field: str = "next_cursor",
        max_pages: int | None = 500,  # safety cap against a misbehaving API looping forever
    ):
        self.name = name
        self.path = path
        self.data_field = data_field
        self.pagination = pagination
        self.page_size = page_size
        self.limit_param = limit_param
        self.offset_param = offset_param
        self.page_param = page_param
        self.cursor_param = cursor_param
        self.next_cursor_field = next_cursor_field
        self.max_pages = max_pages


class APIConnector(Connector):
    """Pulls one or more CRM/ERP objects over a paginated REST API.

    Args:
        base_url: e.g. "https://api.example-crm.com/v3"
        objects: the objects to pull, e.g.
            [APIObject("contacts", "/contacts", data_field="results", pagination="offset")]
        headers: sent with every request — put your auth header here,
            e.g. {"Authorization": "Bearer <token>"}
    """

    def __init__(self, base_url: str, objects: list[APIObject], headers: dict[str, str] | None = None):
        self.base_url = base_url.rstrip("/")
        self.objects = objects
        self.headers = headers or {}

    def get_tables(self) -> dict[str, pd.DataFrame]:
        tables: dict[str, pd.DataFrame] = {}
        for obj in self.objects:
            records = self._fetch_all(obj)
            tables[obj.name] = pd.json_normalize(records).astype(str) if records else pd.DataFrame()
        return tables

    def _fetch_all(self, obj: APIObject) -> list[dict[str, Any]]:
        if obj.pagination == "none":
            return self._extract_records(self._get(obj.path), obj)

        if obj.pagination == "offset":
            return self._paginate_offset(obj)

        if obj.pagination == "page":
            return self._paginate_page(obj)

        if obj.pagination == "cursor":
            return self._paginate_cursor(obj)

        raise ValueError(f"Unknown pagination style: {obj.pagination}")

    def _paginate_offset(self, obj: APIObject) -> list[dict[str, Any]]:
        records, offset, page_count = [], 0, 0
        while True:
            page_count += 1
            body = self._get(obj.path, params={obj.limit_param: obj.page_size, obj.offset_param: offset})
            batch = self._extract_records(body, obj)
            records.extend(batch)
            if len(batch) < obj.page_size or (obj.max_pages and page_count >= obj.max_pages):
                break
            offset += obj.page_size
        return records

    def _paginate_page(self, obj: APIObject) -> list[dict[str, Any]]:
        records, page, page_count = [], 1, 0
        while True:
            page_count += 1
            body = self._get(obj.path, params={obj.limit_param: obj.page_size, obj.page_param: page})
            batch = self._extract_records(body, obj)
            records.extend(batch)
            if len(batch) < obj.page_size or (obj.max_pages and page_count >= obj.max_pages):
                break
            page += 1
        return records

    def _paginate_cursor(self, obj: APIObject) -> list[dict[str, Any]]:
        records, cursor, page_count = [], None, 0
        while True:
            page_count += 1
            params = {obj.limit_param: obj.page_size}
            if cursor:
                params[obj.cursor_param] = cursor
            body = self._get(obj.path, params=params)
            records.extend(self._extract_records(body, obj))
            cursor = body.get(obj.next_cursor_field) if isinstance(body, dict) else None
            if not cursor or (obj.max_pages and page_count >= obj.max_pages):
                break
        return records

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        resp = requests.get(f"{self.base_url}{path}", headers=self.headers, params=params, timeout=30)
        resp.raise_for_status()
        return resp.json()

    @staticmethod
    def _extract_records(body: Any, obj: APIObject) -> list[dict[str, Any]]:
        if obj.data_field:
            return body.get(obj.data_field, [])
        return body if isinstance(body, list) else [body]

    # get_declared_foreign_keys() intentionally not overridden — most
    # CRM/ERP REST APIs don't expose relational schema metadata, so
    # profiler.py falls back to its name-matching heuristic for these.
