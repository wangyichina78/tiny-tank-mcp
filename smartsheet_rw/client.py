"""Read and write Smartsheet sheets through the Smartsheet REST API 2.0, standard library only.

Facts this module relies on (developers.smartsheet.com, read 2026-12-21):
- Base URL per region: api.smartsheet.com (US), api.smartsheet.eu, api.smartsheet.au, api.smartsheetgov.com; path /2.0.
- Auth: "Authorization: Bearer <token>". Gov and EU/AU regions use separate tokens.
- Rate limit: 300 requests per minute per token; 429 with errorCode 4003. Docs advise waiting 60 s or exponential backoff.
- Retryable server errors: 4001 (maintenance, 503), 4002 (server timeout), 4004 (retry; sheet busy with another request).
- Add/update rows: at most 500 rows per call. Cell text over 4,000 characters is truncated.
- GET /sheets/{id}/columns only works on sheets within legacy limits (20k rows), so columns are read from GET /sheets/{id}.
- GET /workspaces uses token pagination (maxItems/lastKey); GET /sheets uses page/pageSize.

The token is read from the environment and is never logged, printed or put in an exception message.
"""

from __future__ import annotations

import json
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Iterator

REGIONS = {
    "us": "https://api.smartsheet.com/2.0",
    "eu": "https://api.smartsheet.eu/2.0",
    "au": "https://api.smartsheet.au/2.0",
    "gov": "https://api.smartsheetgov.com/2.0",
}

# SMARTSHEET_ACCESS_TOKEN is the name the official SDKs read; SMARTSHEET_API_TOKEN is the one the MCP docs use.
TOKEN_ENV_VARS = ("SMARTSHEET_ACCESS_TOKEN", "SMARTSHEET_API_TOKEN")

MAX_ROWS_PER_CALL = 500
MAX_DELETE_IDS_PER_CALL = 400  # keeps the ids= query string well under URL length limits
MAX_CELL_CHARS = 4000
RETRYABLE_ERROR_CODES = {4001, 4002, 4003, 4004}
RETRYABLE_HTTP = {429, 502, 503, 504}

# (method, url, headers, body, timeout) -> (status, headers, body bytes)
Transport = Callable[[str, str, dict, bytes | None, float], tuple[int, dict, bytes]]


class SmartsheetError(Exception):
    """An API error. Carries the HTTP status and Smartsheet errorCode, never the token."""

    def __init__(self, status: int, error_code: int | None, message: str, ref_id: str | None = None):
        self.status = status
        self.error_code = error_code
        self.ref_id = ref_id
        super().__init__(f"HTTP {status}, errorCode {error_code}: {message}" + (f" (refId {ref_id})" if ref_id else ""))


class ConfigError(Exception):
    pass


@dataclass
class WriteResult:
    rows: list = field(default_factory=list)    # rows Smartsheet saved, as returned by the API
    failed: list = field(default_factory=list)  # failedItems, only with partial success enabled


class PartialWriteError(Exception):
    """A batch failed after earlier batches were saved. .written holds what was saved."""

    def __init__(self, cause: "SmartsheetError", written: "WriteResult"):
        self.cause = cause
        self.written = written
        super().__init__(f"{cause}. {len(written.rows)} row(s) from earlier batches were already saved.")


def urllib_transport(method: str, url: str, headers: dict, body: bytes | None, timeout: float) -> tuple[int, dict, bytes]:
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read() or b""


@dataclass
class Column:
    id: int
    title: str
    type: str
    index: int
    primary: bool = False


class Sheet:
    """A sheet as returned by GET /sheets/{id}, with column lookup by title."""

    def __init__(self, raw: dict):
        self.raw = raw
        self.id: int = raw["id"]
        self.name: str = raw.get("name", "")
        self.version: int | None = raw.get("version")
        self.total_row_count: int | None = raw.get("totalRowCount")
        self.columns = [
            Column(c["id"], c.get("title", ""), c.get("type", ""), c.get("index", i), bool(c.get("primary")))
            for i, c in enumerate(raw.get("columns", []))
        ]
        self._by_title = {c.title: c for c in self.columns}
        self._by_id = {c.id: c for c in self.columns}
        self.rows: list[dict] = raw.get("rows", [])

    def column_id(self, title: str) -> int:
        try:
            return self._by_title[title].id
        except KeyError:
            raise KeyError(f"Sheet '{self.name}' has no column titled '{title}'. Columns: {[c.title for c in self.columns]}") from None

    def records(self) -> list[dict]:
        """Rows as {"_row_id", "_row_number", <column title>: value}. Uses the cell's value, not its display text."""
        out = []
        for row in self.rows:
            rec: dict[str, Any] = {"_row_id": row["id"], "_row_number": row.get("rowNumber")}
            for cell in row.get("cells", []):
                col = self._by_id.get(cell.get("columnId"))
                if col is not None:
                    rec[col.title] = cell.get("value")
            out.append(rec)
        return out


def _chunks(items: list, size: int) -> Iterator[list]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


class SmartsheetClient:
    def __init__(
        self,
        token: str | None = None,
        region: str = "us",
        base_url: str | None = None,
        timeout: float = 120.0,
        max_retries: int = 5,
        transport: Transport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        token = token or next((os.environ[v] for v in TOKEN_ENV_VARS if os.environ.get(v)), None)
        if not token:
            raise ConfigError(f"No Smartsheet token. Set {TOKEN_ENV_VARS[0]} in the environment.")
        if base_url is None:
            if region not in REGIONS:
                raise ConfigError(f"Unknown region '{region}'. Use one of {sorted(REGIONS)}.")
            base_url = REGIONS[region]
        self._token = token
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self._transport = transport or urllib_transport
        self._sleep = sleep
        self.request_count = 0

    def __repr__(self) -> str:  # never show the token
        return f"SmartsheetClient(base_url={self.base_url!r})"

    # ---- transport -------------------------------------------------------------------------

    def request(self, method: str, path: str, params: dict | None = None, body: Any = None) -> Any:
        url = self.base_url + path
        if params:
            clean = {k: v for k, v in params.items() if v is not None}
            if clean:
                url += "?" + urllib.parse.urlencode(clean)
        headers = {"Authorization": f"Bearer {self._token}", "Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"

        attempt = 0
        while True:
            self.request_count += 1
            status, resp_headers, raw = self._transport(method, url, headers, data, self.timeout)
            payload: Any = None
            if raw:
                try:
                    payload = json.loads(raw)
                except ValueError:
                    payload = None
            if 200 <= status < 300:
                return payload
            code = payload.get("errorCode") if isinstance(payload, dict) else None
            msg = payload.get("message", "") if isinstance(payload, dict) else raw[:200].decode("utf-8", "replace")
            ref = payload.get("refId") if isinstance(payload, dict) else None
            retryable = status in RETRYABLE_HTTP or code in RETRYABLE_ERROR_CODES
            if not retryable or attempt >= self.max_retries:
                raise SmartsheetError(status, code, msg, ref)
            self._sleep(self._backoff(attempt, status, resp_headers))
            attempt += 1

    @staticmethod
    def _backoff(attempt: int, status: int, headers: dict) -> float:
        retry_after = {k.lower(): v for k, v in headers.items()}.get("retry-after")
        if retry_after:
            try:
                return min(float(retry_after), 120.0)
            except ValueError:
                pass
        base = 2.0 ** (attempt + 1)  # 2, 4, 8, 16, 32
        if status == 429:
            base = max(base, 15.0)
        return min(base, 60.0) + random.uniform(0, 1)

    # ---- discovery ---------------------------------------------------------------------------

    def list_sheets(self, page_size: int = 100) -> list[dict]:
        """All sheets the token can see (id, name, permalink, modifiedAt...). Pages with page/pageSize."""
        out, page = [], 1
        while True:
            resp = self.request("GET", "/sheets", {"page": page, "pageSize": page_size})
            out.extend(resp.get("data", []))
            if page >= resp.get("totalPages", 1):
                return out
            page += 1

    def list_workspaces(self, max_items: int = 100) -> list[dict]:
        """All workspaces. Uses token pagination (maxItems/lastKey)."""
        out, last_key = [], None
        while True:
            resp = self.request("GET", "/workspaces", {"maxItems": max_items, "lastKey": last_key})
            out.extend(resp.get("data", []))
            last_key = resp.get("lastKey")
            if not last_key:
                return out

    def find_sheet(self, name: str) -> dict:
        """The one sheet with this exact name. Raises if there are none or several."""
        hits = [s for s in self.list_sheets() if s.get("name") == name]
        if len(hits) != 1:
            raise LookupError(f"Expected 1 sheet named '{name}', found {len(hits)}. Use the sheet ID instead.")
        return hits[0]

    # ---- read --------------------------------------------------------------------------------

    def get_sheet(
        self,
        sheet_id: int,
        column_ids: Iterable[int] | None = None,
        row_ids: Iterable[int] | None = None,
        rows_modified_since: str | None = None,
        include: str | None = None,
    ) -> Sheet:
        params = {
            "columnIds": ",".join(map(str, column_ids)) if column_ids else None,
            "rowIds": ",".join(map(str, row_ids)) if row_ids else None,
            "rowsModifiedSince": rows_modified_since,
            "include": include,
        }
        return Sheet(self.request("GET", f"/sheets/{int(sheet_id)}", params))

    def get_columns(self, sheet_id: int) -> list[Column]:
        """Columns read from GET /sheets/{id} (one row page), so it also works on large-scale sheets."""
        return self._meta(sheet_id).columns

    def read_records(self, sheet_id: int, columns: list[str] | None = None) -> list[dict]:
        """Every row as a dict keyed by column title. Optionally only the named columns."""
        col_ids = None
        if columns:
            meta = self._meta(sheet_id)
            col_ids = [meta.column_id(t) for t in columns]
        return self.get_sheet(sheet_id, column_ids=col_ids).records()

    def search_sheet(self, sheet_id: int, query: str) -> list[dict]:
        return self.request("GET", f"/search/sheets/{int(sheet_id)}", {"query": query}).get("results", [])

    # ---- write -------------------------------------------------------------------------------

    @staticmethod
    def _cells(sheet: Sheet, values: dict[str, Any], strict: bool) -> list[dict]:
        cells = []
        for title, value in values.items():
            if title.startswith("_"):
                continue  # _row_id, _row_number from read_records
            if isinstance(value, str) and len(value) > MAX_CELL_CHARS:
                raise ValueError(f"Column '{title}': value is {len(value)} characters; Smartsheet truncates past {MAX_CELL_CHARS}.")
            cell: dict[str, Any] = {"columnId": sheet.column_id(title), "value": value}
            if not strict:
                cell["strict"] = False
            cells.append(cell)
        return cells

    def build_add_rows(self, sheet: Sheet, records: list[dict], to_top: bool = False, strict: bool = True) -> list[dict]:
        return [{("toTop" if to_top else "toBottom"): True, "cells": self._cells(sheet, r, strict)} for r in records]

    def build_update_rows(self, sheet: Sheet, records: list[dict], strict: bool = True) -> list[dict]:
        rows = []
        for r in records:
            if "_row_id" not in r:
                raise ValueError("Each update record needs '_row_id' (the row ID from read_records).")
            rows.append({"id": int(r["_row_id"]), "cells": self._cells(sheet, r, strict)})
        return rows

    def add_rows(self, sheet_id: int, records: list[dict], to_top: bool = False, strict: bool = True,
                 partial_success: bool = False) -> WriteResult:
        """Add records ({column title: value}) as new rows, 500 per call. Returns the saved rows."""
        sheet = self._meta(sheet_id)
        return self._send_rows("POST", sheet_id, self.build_add_rows(sheet, records, to_top, strict), partial_success)

    def update_rows(self, sheet_id: int, records: list[dict], strict: bool = True, partial_success: bool = False) -> WriteResult:
        """Update rows. Each record has '_row_id' plus the columns to change; other cells are left alone."""
        sheet = self._meta(sheet_id)
        return self._send_rows("PUT", sheet_id, self.build_update_rows(sheet, records, strict), partial_success)

    def delete_rows(self, sheet_id: int, row_ids: list[int], ignore_not_found: bool = False) -> list[int]:
        deleted: list[int] = []
        for chunk in _chunks([int(i) for i in row_ids], MAX_DELETE_IDS_PER_CALL):
            resp = self.request("DELETE", f"/sheets/{int(sheet_id)}/rows",
                                {"ids": ",".join(map(str, chunk)), "ignoreRowsNotFound": str(ignore_not_found).lower()})
            deleted.extend(resp.get("result", []))
        return deleted

    def add_columns(self, sheet_id: int, columns: list[dict]) -> list[dict]:
        """columns: [{"title": ..., "type": "TEXT_NUMBER", "index": n}, ...]. Needs sheet admin rights."""
        resp = self.request("POST", f"/sheets/{int(sheet_id)}/columns", body=columns)
        return resp.get("result", [])

    def _meta(self, sheet_id: int) -> Sheet:
        return Sheet(self.request("GET", f"/sheets/{int(sheet_id)}", {"pageSize": 1, "page": 1}))

    def _send_rows(self, method: str, sheet_id: int, rows: list[dict], partial_success: bool) -> WriteResult:
        result = WriteResult()
        params = {"allowPartialSuccess": "true"} if partial_success else None
        for chunk in _chunks(rows, MAX_ROWS_PER_CALL):
            try:
                resp = self.request(method, f"/sheets/{int(sheet_id)}/rows", params, body=chunk)
            except SmartsheetError as e:
                # Earlier chunks are already saved in Smartsheet; say so instead of hiding it.
                raise PartialWriteError(e, result) from e
            got = resp.get("result", [])
            result.rows.extend(got if isinstance(got, list) else [got])
            result.failed.extend(resp.get("failedItems") or [])
        return result
