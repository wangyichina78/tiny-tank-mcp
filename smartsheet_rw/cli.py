"""Command line for reading and writing Smartsheet sheets.

    export SMARTSHEET_ACCESS_TOKEN=...            # never put the token on the command line
    python -m smartsheet_rw sheets
    python -m smartsheet_rw columns "Project Tracker"
    python -m smartsheet_rw read "Project Tracker" --format csv --out tracker.csv
    python -m smartsheet_rw add 1234567890 --file new_rows.csv            # preview only
    python -m smartsheet_rw add 1234567890 --file new_rows.csv --apply    # send it
    python -m smartsheet_rw update 1234567890 --file changes.json --apply # records need _row_id
    python -m smartsheet_rw delete 1234567890 --rows 111,222 --apply

A sheet can be given by ID or by exact name. Write commands (add, update, delete, add-columns) print
what they would send and change nothing unless --apply is given.

Exit codes: 0 success, 1 API or input error, 2 configuration error (no token, bad region).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from typing import Any

from .client import REGIONS, ConfigError, PartialWriteError, SmartsheetClient, SmartsheetError


def _resolve_sheet(client: SmartsheetClient, ref: str) -> int:
    return int(ref) if ref.isdigit() else int(client.find_sheet(ref)["id"])


def _load_records(path: str) -> list[dict]:
    text = sys.stdin.read() if path == "-" else open(path, encoding="utf-8-sig").read()
    if path.lower().endswith(".csv") or (path == "-" and not text.lstrip().startswith(("[", "{"))):
        return [{k: _coerce(v) for k, v in row.items() if v != ""} for row in csv.DictReader(io.StringIO(text))]
    data = json.loads(text)
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
        raise ValueError("JSON input must be an object or a list of objects keyed by column title.")
    return data


def _coerce(v: str) -> Any:
    """CSV gives strings. Turn true/false and numbers that round-trip exactly ("12", "1.5", not "007") into values."""
    s = v.strip()
    if s.lower() in ("true", "false"):
        return s.lower() == "true"
    for kind in (int, float):
        try:
            n = kind(s)
        except ValueError:
            continue
        if str(n) == s:
            return n
    return v


def _write_out(records: list[dict], fmt: str, out: str | None) -> None:
    if fmt == "csv":
        cols: list[str] = []
        for r in records:
            cols += [k for k in r if k not in cols]
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=cols)
        w.writeheader()
        w.writerows(records)
        text = buf.getvalue()
    else:
        text = json.dumps(records, indent=2, default=str) + "\n"
    if out:
        with open(out, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        print(f"Wrote {len(records)} row(s) to {out}", file=sys.stderr)
    else:
        sys.stdout.write(text)


def _preview(action: str, sheet_id: int, payload: Any) -> None:
    print(f"DRY RUN: would {action} on sheet {sheet_id}. Nothing was sent. Add --apply to send it.", file=sys.stderr)
    print(json.dumps(payload, indent=2, default=str))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="smartsheet_rw", description="Read and write Smartsheet sheets.")
    p.add_argument("--region", choices=sorted(REGIONS), default="us", help="Smartsheet region (default us)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("sheets", help="list sheets you can access")
    sub.add_parser("workspaces", help="list workspaces")

    s = sub.add_parser("columns", help="list a sheet's columns")
    s.add_argument("sheet")

    s = sub.add_parser("read", help="read rows as JSON or CSV")
    s.add_argument("sheet")
    s.add_argument("--columns", help="comma-separated column titles to include")
    s.add_argument("--format", choices=["json", "csv"], default="json")
    s.add_argument("--out", help="file to write (default stdout)")

    s = sub.add_parser("search", help="search a sheet for text")
    s.add_argument("sheet")
    s.add_argument("query")

    for name, helptext in (("add", "add rows from CSV or JSON"), ("update", "update rows from CSV or JSON (needs _row_id)")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("sheet")
        s.add_argument("--file", required=True, help="CSV or JSON keyed by column title; - for stdin")
        s.add_argument("--lenient", action="store_true", help="strict=false: let Smartsheet coerce values")
        s.add_argument("--partial", action="store_true", help="allowPartialSuccess: save valid rows, report failed ones")
        s.add_argument("--apply", action="store_true", help="send the change (default: preview only)")
        if name == "add":
            s.add_argument("--top", action="store_true", help="add at the top instead of the bottom")

    s = sub.add_parser("delete", help="delete rows by row ID")
    s.add_argument("sheet")
    s.add_argument("--rows", required=True, help="comma-separated row IDs")
    s.add_argument("--apply", action="store_true", help="send the change (default: preview only)")

    s = sub.add_parser("add-columns", help="add columns (needs sheet admin)")
    s.add_argument("sheet")
    s.add_argument("--title", action="append", required=True, help="column title; repeat for several")
    s.add_argument("--type", default="TEXT_NUMBER", help="column type for all new columns (default TEXT_NUMBER)")
    s.add_argument("--index", type=int, help="position of the first new column (default: after the last)")
    s.add_argument("--apply", action="store_true", help="send the change (default: preview only)")
    return p


def run(args: argparse.Namespace, client: SmartsheetClient) -> int:
    if args.cmd == "sheets":
        for sh in client.list_sheets():
            print(f"{sh['id']}\t{sh.get('name', '')}")
        return 0
    if args.cmd == "workspaces":
        for ws in client.list_workspaces():
            print(f"{ws['id']}\t{ws.get('name', '')}")
        return 0

    sheet_id = _resolve_sheet(client, args.sheet)

    if args.cmd == "columns":
        for c in client.get_columns(sheet_id):
            print(f"{c.id}\t{c.index}\t{c.type}\t{c.title}{'  (primary)' if c.primary else ''}")
        return 0
    if args.cmd == "read":
        cols = [c.strip() for c in args.columns.split(",")] if args.columns else None
        _write_out(client.read_records(sheet_id, cols), args.format, args.out)
        return 0
    if args.cmd == "search":
        print(json.dumps(client.search_sheet(sheet_id, args.query), indent=2))
        return 0

    if args.cmd in ("add", "update"):
        records = _load_records(args.file)
        if not records:
            print("No records in input; nothing to do.", file=sys.stderr)
            return 0
        strict = not args.lenient
        if not args.apply:
            meta = client._meta(sheet_id)
            body = (client.build_add_rows(meta, records, args.top, strict) if args.cmd == "add"
                    else client.build_update_rows(meta, records, strict))
            _preview(f"{args.cmd} {len(body)} row(s)", sheet_id, body)
            return 0
        if args.cmd == "add":
            res = client.add_rows(sheet_id, records, to_top=args.top, strict=strict, partial_success=args.partial)
        else:
            res = client.update_rows(sheet_id, records, strict=strict, partial_success=args.partial)
        print(f"{args.cmd}: saved {len(res.rows)} row(s), {len(res.failed)} failed.", file=sys.stderr)
        print(json.dumps({"saved_row_ids": [r.get("id") for r in res.rows], "failed": res.failed}, indent=2))
        return 1 if res.failed else 0

    if args.cmd == "delete":
        ids = [int(x) for x in args.rows.split(",") if x.strip()]
        if not args.apply:
            _preview(f"delete {len(ids)} row(s)", sheet_id, {"ids": ids})
            return 0
        deleted = client.delete_rows(sheet_id, ids)
        print(f"Deleted {len(deleted)} row(s).", file=sys.stderr)
        print(json.dumps(deleted))
        return 0

    if args.cmd == "add-columns":
        cols = [{"title": t, "type": args.type} for t in args.title]
        start = args.index if args.index is not None else len(client.get_columns(sheet_id))
        for i, c in enumerate(cols):
            c["index"] = start + i
        if not args.apply:
            _preview(f"add {len(cols)} column(s)", sheet_id, cols)
            return 0
        print(json.dumps(client.add_columns(sheet_id, cols), indent=2))
        return 0
    return 1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        client = SmartsheetClient(region=args.region)
    except ConfigError as e:
        print(f"Config error: {e}", file=sys.stderr)
        return 2
    try:
        return run(args, client)
    except PartialWriteError as e:
        print(f"Error: {e}", file=sys.stderr)
        print(json.dumps({"saved_row_ids": [r.get("id") for r in e.written.rows]}, indent=2))
        return 1
    except (SmartsheetError, LookupError, KeyError, ValueError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
