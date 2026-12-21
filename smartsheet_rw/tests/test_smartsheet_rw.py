"""Offline tests for smartsheet_rw. A fake transport stands in for api.smartsheet.com; nothing goes over the network."""

import json
import urllib.parse

import pytest

from smartsheet_rw import PartialWriteError, SmartsheetClient, SmartsheetError
from smartsheet_rw.cli import _coerce, _load_records, main

FAKE_TOKEN = "fake-test-value"  # pragma: allowlist secret

SHEET = {
    "id": 111,
    "name": "Tracker",
    "version": 7,
    "totalRowCount": 2,
    "columns": [
        {"id": 1, "title": "Task", "type": "TEXT_NUMBER", "index": 0, "primary": True},
        {"id": 2, "title": "Status", "type": "PICKLIST", "index": 1},
        {"id": 3, "title": "Hours", "type": "TEXT_NUMBER", "index": 2},
    ],
    "rows": [
        {"id": 501, "rowNumber": 1, "cells": [{"columnId": 1, "value": "Design"}, {"columnId": 2, "value": "Done"}, {"columnId": 3, "value": 4}]},
        {"id": 502, "rowNumber": 2, "cells": [{"columnId": 1, "value": "Build"}, {"columnId": 2, "value": "Open"}]},
    ],
}


class FakeAPI:
    """Records each call. `script` maps (method, path) to a list of (status, body, headers) replies, used in order."""

    def __init__(self, script=None):
        self.calls = []
        self.script = script or {}

    def __call__(self, method, url, headers, body, timeout):
        parsed = urllib.parse.urlsplit(url)
        path = parsed.path.removeprefix("/2.0")
        query = dict(urllib.parse.parse_qsl(parsed.query))
        sent = json.loads(body) if body else None
        self.calls.append({"method": method, "path": path, "query": query, "headers": headers, "body": sent})
        replies = self.script.get((method, path))
        if replies:
            status, payload, hdrs = replies.pop(0) if len(replies) > 1 else replies[0]
            return status, hdrs, json.dumps(payload).encode()
        return self.default(method, path, query, sent)

    def default(self, method, path, query, sent):
        if method == "GET" and path == "/sheets/111":
            return 200, {}, json.dumps(SHEET).encode()
        if method in ("POST", "PUT") and path == "/sheets/111/rows":
            rows = [{"id": 900 + i, **r} for i, r in enumerate(sent)]
            return 200, {}, json.dumps({"message": "SUCCESS", "resultCode": 0, "result": rows}).encode()
        if method == "DELETE" and path == "/sheets/111/rows":
            return 200, {}, json.dumps({"result": [int(i) for i in query["ids"].split(",")]}).encode()
        return 404, {}, json.dumps({"errorCode": 1006, "message": "Not Found"}).encode()


def make_client(api, **kw):
    return SmartsheetClient(token=FAKE_TOKEN, transport=api, sleep=lambda s: None, **kw)


# ---- configuration --------------------------------------------------------------------------

def test_no_token_is_a_config_error(monkeypatch):
    monkeypatch.delenv("SMARTSHEET_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("SMARTSHEET_API_TOKEN", raising=False)
    assert main(["sheets"]) == 2


def test_token_from_either_env_var(monkeypatch):
    monkeypatch.delenv("SMARTSHEET_ACCESS_TOKEN", raising=False)
    monkeypatch.setenv("SMARTSHEET_API_TOKEN", FAKE_TOKEN)
    assert SmartsheetClient(transport=FakeAPI()).base_url == "https://api.smartsheet.com/2.0"


@pytest.mark.parametrize("region,host", [("eu", "api.smartsheet.eu"), ("au", "api.smartsheet.au"), ("gov", "api.smartsheetgov.com")])
def test_regions(region, host):
    assert make_client(FakeAPI(), region=region).base_url == f"https://{host}/2.0"


def test_token_never_in_repr_or_errors():
    api = FakeAPI()
    c = make_client(api)
    assert FAKE_TOKEN not in repr(c)
    with pytest.raises(SmartsheetError) as e:
        c.request("GET", "/sheets/999")
    assert FAKE_TOKEN not in str(e.value)
    assert api.calls[0]["headers"]["Authorization"] == f"Bearer {FAKE_TOKEN}"


# ---- read -----------------------------------------------------------------------------------

def test_records_keyed_by_title():
    recs = make_client(FakeAPI()).read_records(111)
    assert recs[0] == {"_row_id": 501, "_row_number": 1, "Task": "Design", "Status": "Done", "Hours": 4}
    assert recs[1]["Status"] == "Open" and "Hours" not in recs[1]


def test_read_selected_columns_sends_column_ids():
    api = FakeAPI()
    make_client(api).read_records(111, ["Status", "Task"])
    assert api.calls[-1]["query"]["columnIds"] == "2,1"


def test_unknown_column_title_lists_real_ones():
    with pytest.raises(KeyError, match="Task"):
        make_client(FakeAPI()).read_records(111, ["Nope"])


def test_list_sheets_follows_pages():
    api = FakeAPI({("GET", "/sheets"): [
        (200, {"totalPages": 2, "data": [{"id": 1, "name": "A"}]}, {}),
        (200, {"totalPages": 2, "data": [{"id": 2, "name": "B"}]}, {}),
    ]})
    assert [s["id"] for s in make_client(api).list_sheets()] == [1, 2]
    assert [c["query"]["page"] for c in api.calls] == ["1", "2"]


def test_list_workspaces_follows_last_key():
    api = FakeAPI({("GET", "/workspaces"): [
        (200, {"data": [{"id": 1}], "lastKey": "K1"}, {}),
        (200, {"data": [{"id": 2}]}, {}),
    ]})
    assert [w["id"] for w in make_client(api).list_workspaces()] == [1, 2]
    assert "lastKey" not in api.calls[0]["query"] and api.calls[1]["query"]["lastKey"] == "K1"


def test_find_sheet_by_name_must_be_unique():
    api = FakeAPI({("GET", "/sheets"): [(200, {"totalPages": 1, "data": [{"id": 1, "name": "X"}, {"id": 2, "name": "X"}]}, {})]})
    with pytest.raises(LookupError, match="found 2"):
        make_client(api).find_sheet("X")


# ---- write ----------------------------------------------------------------------------------

def test_add_rows_maps_titles_to_column_ids():
    api = FakeAPI()
    res = make_client(api).add_rows(111, [{"Task": "Test", "Hours": 2}])
    body = api.calls[-1]["body"]
    assert body == [{"toBottom": True, "cells": [{"columnId": 1, "value": "Test"}, {"columnId": 3, "value": 2}]}]
    assert [r["id"] for r in res.rows] == [900]


def test_add_rows_batches_of_500():
    api = FakeAPI()
    res = make_client(api).add_rows(111, [{"Task": f"t{i}"} for i in range(1201)])
    posts = [c for c in api.calls if c["method"] == "POST"]
    assert [len(c["body"]) for c in posts] == [500, 500, 201]
    assert len(res.rows) == 1201


def test_lenient_and_top_and_partial():
    api = FakeAPI()
    make_client(api).add_rows(111, [{"Hours": "3"}], to_top=True, strict=False, partial_success=True)
    call = api.calls[-1]
    assert call["body"] == [{"toTop": True, "cells": [{"columnId": 3, "value": "3", "strict": False}]}]
    assert call["query"] == {"allowPartialSuccess": "true"}


def test_update_needs_row_id_and_skips_meta_fields():
    c = make_client(FakeAPI())
    with pytest.raises(ValueError, match="_row_id"):
        c.update_rows(111, [{"Status": "Done"}])
    api = FakeAPI()
    make_client(api).update_rows(111, [{"_row_id": 502, "_row_number": 2, "Status": "Done"}])
    assert api.calls[-1]["body"] == [{"id": 502, "cells": [{"columnId": 2, "value": "Done"}]}]


def test_overlong_cell_rejected_before_sending():
    api = FakeAPI()
    with pytest.raises(ValueError, match="4000"):
        make_client(api).add_rows(111, [{"Task": "x" * 4001}])
    assert not [c for c in api.calls if c["method"] == "POST"]


def test_partial_success_failed_items_reported():
    api = FakeAPI({("POST", "/sheets/111/rows"): [(200, {"message": "PARTIAL_SUCCESS", "resultCode": 3,
        "result": [{"id": 1}], "failedItems": [{"index": 1, "error": {"errorCode": 1012}}]}, {})]})
    res = make_client(api).add_rows(111, [{"Task": "a"}, {"Task": "b"}], partial_success=True)
    assert len(res.rows) == 1 and res.failed[0]["index"] == 1


def test_failure_in_later_batch_reports_saved_rows():
    ok = (200, {"result": [{"id": i} for i in range(500)]}, {})
    bad = (400, {"errorCode": 1012, "message": "Required object attribute(s) are missing"}, {})
    api = FakeAPI({("POST", "/sheets/111/rows"): [ok, bad]})
    with pytest.raises(PartialWriteError) as e:
        make_client(api).add_rows(111, [{"Task": "t"}] * 600)
    assert len(e.value.written.rows) == 500 and e.value.cause.error_code == 1012


def test_delete_rows_in_chunks():
    api = FakeAPI()
    deleted = make_client(api).delete_rows(111, list(range(1, 801)))
    dels = [c for c in api.calls if c["method"] == "DELETE"]
    assert len(dels) == 2 and len(deleted) == 800
    assert dels[0]["query"]["ignoreRowsNotFound"] == "false"


# ---- retries --------------------------------------------------------------------------------

def test_retries_rate_limit_then_succeeds():
    waits = []
    api = FakeAPI({("GET", "/sheets/222"): [
        (429, {"errorCode": 4003, "message": "Rate limit exceeded."}, {"Retry-After": "7"}),
        (200, {**SHEET, "id": 222}, {}),
    ]})
    c = SmartsheetClient(token=FAKE_TOKEN, transport=api, sleep=waits.append)
    assert c.get_sheet(222).id == 222
    assert waits == [7.0]


def test_retries_server_busy_4004_with_backoff():
    waits = []
    api = FakeAPI({("GET", "/sheets/222"): [(500, {"errorCode": 4004, "message": "retry"}, {}), (200, {**SHEET, "id": 222}, {})]})
    SmartsheetClient(token=FAKE_TOKEN, transport=api, sleep=waits.append).get_sheet(222)
    assert len(waits) == 1 and 2 <= waits[0] <= 3


def test_gives_up_after_max_retries():
    api = FakeAPI({("GET", "/sheets/222"): [(503, {"errorCode": 4001, "message": "maintenance"}, {})]})
    with pytest.raises(SmartsheetError) as e:
        make_client(api, max_retries=2).get_sheet(222)
    assert e.value.error_code == 4001 and len(api.calls) == 3


def test_does_not_retry_auth_errors():
    api = FakeAPI({("GET", "/sheets/222"): [(401, {"errorCode": 1002, "message": "Your Access Token is invalid."}, {})]})
    with pytest.raises(SmartsheetError):
        make_client(api).get_sheet(222)
    assert len(api.calls) == 1


# ---- CLI ------------------------------------------------------------------------------------

def test_coerce_keeps_ids_with_leading_zeros():
    assert _coerce("12") == 12 and _coerce("1.5") == 1.5 and _coerce("TRUE") is True
    assert _coerce("007") == "007" and _coerce("1e3") == "1e3" and _coerce("abc") == "abc"


def test_load_csv_and_json(tmp_path):
    f = tmp_path / "r.csv"
    f.write_text("Task,Hours\nA,3\nB,\n", encoding="utf-8")
    assert _load_records(str(f)) == [{"Task": "A", "Hours": 3}, {"Task": "B"}]
    j = tmp_path / "r.json"
    j.write_text('{"Task": "C"}', encoding="utf-8")
    assert _load_records(str(j)) == [{"Task": "C"}]


def _cli(monkeypatch, api, argv):
    monkeypatch.setenv("SMARTSHEET_ACCESS_TOKEN", FAKE_TOKEN)
    import smartsheet_rw.cli as cli
    monkeypatch.setattr(cli, "SmartsheetClient", lambda region: make_client(api, region=region))
    return main(argv)


def test_cli_write_is_dry_run_by_default(monkeypatch, tmp_path, capsys):
    f = tmp_path / "r.csv"
    f.write_text("Task\nNew\n", encoding="utf-8")
    api = FakeAPI()
    assert _cli(monkeypatch, api, ["add", "111", "--file", str(f)]) == 0
    assert not [c for c in api.calls if c["method"] != "GET"]
    assert "DRY RUN" in capsys.readouterr().err
    assert _cli(monkeypatch, api, ["delete", "111", "--rows", "501"]) == 0
    assert not [c for c in api.calls if c["method"] == "DELETE"]


def test_cli_apply_sends(monkeypatch, tmp_path, capsys):
    f = tmp_path / "r.csv"
    f.write_text("Task\nNew\n", encoding="utf-8")
    api = FakeAPI()
    assert _cli(monkeypatch, api, ["add", "111", "--file", str(f), "--apply"]) == 0
    assert json.loads(capsys.readouterr().out)["saved_row_ids"] == [900]


def test_cli_read_csv(monkeypatch, capsys):
    assert _cli(monkeypatch, FakeAPI(), ["read", "111", "--format", "csv"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "_row_id,_row_number,Task,Status,Hours" and out[1] == "501,1,Design,Done,4"


def test_cli_api_error_exit_1(monkeypatch, capsys):
    assert _cli(monkeypatch, FakeAPI(), ["read", "999"]) == 1
    assert "errorCode 1006" in capsys.readouterr().err
