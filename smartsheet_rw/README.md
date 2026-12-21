# smartsheet_rw: read and write Smartsheet

A small Python program that reads Smartsheet sheets and writes to them through the Smartsheet REST API 2.0. It uses only the standard library, and it runs as a command line or as a library.

> **Separate from Tiny Tank MCP.** The tank server in `src/` stays read-only, with no connections and no secrets. This folder is a separate tool. It connects to Smartsheet, can change data, and needs a token. The container image copies only `src/`, so this folder is not deployed. See [DISCLAIMER.md](../DISCLAIMER.md).

What the Smartsheet docs say, and the source for each design choice: [SMARTSHEET_DOCS.md](SMARTSHEET_DOCS.md).

## Set up

1. You need a Smartsheet Business, Enterprise or Advanced Work Management plan.
2. In Smartsheet, select the Account icon (lower left), then Personal Settings, the API Access tab, and Generate new access token. Treat it like a password: anyone who has it can read and change everything you can.
3. Put the token in the environment. Never put it in a file in this repository or on the command line:
   ```bash
   export SMARTSHEET_ACCESS_TOKEN="..."   # SMARTSHEET_API_TOKEN also works
   ```
4. Python 3.12 or later. Nothing to install.

## Command line

Run from the repository root. A sheet can be given by its ID or its exact name.

```bash
python -m smartsheet_rw sheets                                  # list sheets: ID and name
python -m smartsheet_rw workspaces
python -m smartsheet_rw columns "Project Tracker"               # column ID, index, type, title
python -m smartsheet_rw read "Project Tracker"                  # all rows as JSON
python -m smartsheet_rw read 1234567890 --columns "Task,Status" --format csv --out tracker.csv
python -m smartsheet_rw search 1234567890 "overdue"
```

Writing. **Every write command only shows what it would send unless you add `--apply`.**

```bash
python -m smartsheet_rw add 1234567890 --file new_rows.csv            # preview
python -m smartsheet_rw add 1234567890 --file new_rows.csv --apply    # send
python -m smartsheet_rw update 1234567890 --file changes.json --apply
python -m smartsheet_rw delete 1234567890 --rows 5550001,5550002 --apply
python -m smartsheet_rw add-columns 1234567890 --title "Owner" --title "Due" --apply
```

- **Input files** are CSV or JSON, keyed by column title. In CSV, `12` and `1.5` become numbers and `true` and `false` become booleans. Values like `007` stay text, and empty cells are left out.
- **Update** records need `_row_id`. The simplest way: `read` to JSON, edit the values, and pass the file back to `update`. Only the columns in the file change. `_row_number` is ignored.
- `--top` adds rows at the top instead of the bottom.
- `--lenient` sends `strict: false`, so Smartsheet converts values to the column type (for example, text to a date).
- `--partial` turns on partial success. Valid rows are saved, and the failed ones are listed with exit code 1.
- `--region eu|au|gov` uses that region's API. Each region needs its own token.

Exit codes: 0 success, 1 API or input error, 2 no token or bad region.

## Library

```python
from smartsheet_rw import SmartsheetClient

ss = SmartsheetClient()                                   # token from SMARTSHEET_ACCESS_TOKEN
sheet_id = ss.find_sheet("Project Tracker")["id"]

rows = ss.read_records(sheet_id)                          # [{"_row_id": ..., "Task": ..., "Status": ...}, ...]
open_rows = [r for r in rows if r.get("Status") == "Open"]

ss.add_rows(sheet_id, [{"Task": "Write tests", "Status": "Open"}])
ss.update_rows(sheet_id, [{"_row_id": r["_row_id"], "Status": "In Progress"} for r in open_rows])
ss.delete_rows(sheet_id, [r["_row_id"] for r in rows if r.get("Status") == "Cancelled"])
```

## How it behaves

| Rule from the Smartsheet docs | What the program does |
|---|---|
| 500 rows at most per add or update | Splits into batches of 500. If a later batch fails, it raises `PartialWriteError`, which lists the rows already saved |
| 300 requests per minute; 429 / `errorCode 4003` | Retries with backoff (honors `Retry-After`, at least 15 s for 429, up to 60 s). Five retries, then it raises |
| 4001, 4002, 4004 are transient | Retried the same way. Auth and validation errors are not retried |
| A cell holds 4,000 characters; longer text is silently cut | Refuses the write before sending anything |
| `GET /sheets/{id}/columns` fails on large-scale sheets | Reads columns from `GET /sheets/{id}` instead |
| Writes take column IDs, not titles | Maps titles to IDs. An unknown title is an error that lists the real ones |
| `GET /workspaces` uses token paging; `GET /sheets` uses page numbers | Follows both until the last page |
| Keep tokens out of code and logs | Reads the token from the environment only. It is not in `repr()`, error messages or output |

Not covered: attachments, comments, formulas in new columns, reports, dashboards, webhooks, OAuth. For those, call `client.request(method, path, params, body)` directly, or use the official `smartsheet-python-sdk`.

## Microsoft Fabric notebooks

### Connection test (no Key Vault)

[`fabric/smartsheet_connection_test.ipynb`](fabric/smartsheet_connection_test.ipynb) is a proof of concept in two parts. Paste a token into the settings cell, then Run all.
- **Part 1, read:** shows who you're connected as, lists your sheets with their IDs, and shows up to 100 rows of one sheet.
- **Part 2, scenarios:** a list in the settings cell, each one finding a row by its name in a key column (`API Token`) and working on a value column (`Token Value`). `read` shows a value. `update` changes it. `fill_empty` sets it only if it's empty. `add` adds a row below the last named row unless that name exists. Writes run only with `WRITE_ENABLED = True`; each is read back to confirm it saved, and a rerun skips finished writes. The default list reads Power BI Token and Fabric Token, changes Fabric Token to "Fabric Token - DEF", fills SAP Token with "SAP Token - ABC", and adds Computer Token.

- **Part 3, lookup** (only writes with `FILL_ENABLED = True`): fills sheet columns such as Buyer Name from a Lakehouse table, such as the *GEN02 User Management* dataflow's table. It matches on a shared code column (Buyer Code), with `300`, `300.0` and `0300` treated as equal. Codes missing from the table, or with conflicting values, are reported and left alone. `ONLY_FILL_EMPTY` protects existing values. Each written cell is read back. Part 3 needs the Lakehouse attached.

Parts 1 and 2 need no Lakehouse. The notebook saves nothing in Fabric. Fabric keeps notebook history and cell outputs, so use a throwaway token, revoke it after testing, and don't keep tokens in a sheet.

### Connection query: buyer details from DATA PROCUREMENT TEAM

[`fabric/smartsheet_connection_query.ipynb`](fabric/smartsheet_connection_query.ipynb) is the next version of the connection test, kept as its own notebook so the test stays unchanged. It keeps Part 1 (read) and replaces the token scenarios with one query: for each sheet row with a Buyer Code, it finds the *DATA PROCUREMENT TEAM* row (from the *GEN02 User Management* dataflow, loaded to the Lakehouse table `data_procurement_team`) whose `T024 Purchasing Group` has the same code, and fills **Buyer Name** (from `USER_NAME`) and **Supervisor Name** (from `SUPERVISOR_NAME`), plus **Buyer Other Codes**: the other purchasing groups the same buyer (`USER_ID`) holds, since one buyer can cover several codes. Missing sheet columns are added on the first real run. A code whose table row has no name is reported as NO BUYER. Part 2 is split in two: **11A** connects to the Lakehouse table and shows everything Spark sees (last write time, size, buyers with several codes, every row), with no filters; **11B** searches by purchasing group, then matches and fills the sheet. It uses the same lookup code as the test's Part 3: preview by default, writes only with `FILL_ENABLED = True`, only changed cells are sent, and each is read back.

### Connection T024: buyer name from LOADER WS T024_USER

[`fabric/smartsheet_connection_t024.ipynb`](fabric/smartsheet_connection_t024.ipynb) does the same job from the SAP T024 table instead (the *LOADER WS T024_USER* query in *GEN02 User Management*, loaded to the Lakehouse table `loader_ws_t024_user`), which has one row per purchasing group. It matches only on `T024 Purchasing Group` and fills only **Buyer Name**, from `T024 Description of purchasing group`. There is no supervisor. A buyer who holds several purchasing groups is found under each code; the preview also shows their user ID (`T024 User Name in User Master Record`), their other codes and whether they're inactive (`INACTIVE` in `T024 NHC Group`), but writes nothing else. 11A shows the whole table with no filters; 11B searches, matches and fills. Preview by default, writes only with `FILL_ENABLED = True`, only changed cells are sent, and each is read back.

### Reading into Fabric

[`fabric/read_smartsheet.ipynb`](fabric/read_smartsheet.ipynb) reads one sheet into a Lakehouse Delta table. It is read-only and doesn't use the code above, so it runs in Fabric with nothing to install.

1. Store your Smartsheet token as a secret in Azure Key Vault. Your Fabric identity needs to read secrets there (for example, the Key Vault Secrets User role).
2. In your Fabric workspace, choose Import, then Notebook, then From this computer, and pick the file. Attach a Lakehouse.
3. Fill in the settings cell (vault URL, secret name, sheet ID, table name) and run all cells.

What it does: it reads the token with `notebookutils.credentials.getSecret` and drops it after use. It reads rows in pages of 5,000 and retries on rate limits. Every sheet column is loaded as text, so a column that mixes text, numbers and dates doesn't fail the load; cast the columns you need. Column titles become Delta-safe names (`Hours (est.)` becomes `hours_est`, duplicates get `_2`). Smartsheet's row ID, row number and modified time become `ss_row_id`, `ss_row_number` and `ss_modified_at`, and the load time becomes `_loaded_at`. The settings cell is tagged `parameters`, so a pipeline can run it for several sheets.

Tested locally with Spark 3.5: a fake API served a 12,001-row sheet over 3 pages, with awkward titles, empty cells and a 429. The local run saved Parquet instead of Delta. It has not been run in Fabric or against a real sheet.

### Writing from Fabric

[`fabric/write_smartsheet.ipynb`](fabric/write_smartsheet.ipynb) writes a Lakehouse table (or a Spark SQL query) to an existing sheet. Set it up the same way as the read notebook; the token's user needs Editor access or higher on the sheet.

- **Modes:** `upsert` (default) matches rows on a key column (`KEY_COLUMN`, a sheet column title). It updates only the cells that changed and adds rows with new keys. `append` adds every row.
- **Preview first:** `DRY_RUN = True` is the default. It prints the plan (rows to add, rows and cells to update, rows unchanged, rows rejected, with examples) and sends nothing.
- **Never** deletes rows, creates columns, clears a cell because a source value is empty, or writes to system (auto-number, created/modified) or formula columns.
- **Column matching:** automatic, by exact title or by the read notebook's safe names (`task_name` matches *Task Name*), so the two notebooks round-trip. Set `COLUMN_MAP` to choose exactly.
- **Checks before any write:** duplicate keys in the sheet or the source, empty keys, unknown columns, text over 4,000 characters, and more source rows than `MAX_ROWS`.
- **Writing:** batches of 500 with partial success on. Rows Smartsheet refuses are listed by source row with the error. It retries only when Smartsheet says the request wasn't processed, so a retry can't add rows twice. Rerunning an upsert skips rows that are already up to date.

Tested locally with Spark 3.5 against a fake API that holds state: 1,903 source rows, 600 updates, 702 adds, a 429, a refused row, a rerun, append mode and the guard rails. It has not been run in Fabric or against a real sheet.

### From a dataflow to Smartsheet

[`fabric/dataflow_to_smartsheet.ipynb`](fabric/dataflow_to_smartsheet.ipynb) takes dataflow data (for example SAP work orders), selects rows and columns with a SQL query you write, and upserts them into a sheet keyed on a column such as `Order`.
- **Source:** a notebook can't read a Dataflow Gen1 directly. Either save it as Dataflow Gen2 with a Lakehouse destination (recommended), or read a semantic model built on it through Semantic Link (`sempy`).
- **Target:** an existing sheet (`SHEET_ID`), or a new sheet it creates in a Smartsheet workspace (`CREATE_IN_WORKSPACE_ID`). A new sheet gets one column per query column, with the key first as the primary column and date columns typed as Date.
- It uses the same plan and write steps as `write_smartsheet.ipynb`: preview by default, only changed cells sent, no deletes, safe to rerun.
- **Token:** pasted for a proof of concept, or from Key Vault (`KEY_VAULT_URL`).
- **Schedule:** a Data pipeline that refreshes the dataflow, then runs the notebook.

Tested locally with Spark 3.5 against a fake API. The test covered:
- an SAP-like table with spaces in column names and an `Order` column;
- creating the sheet in a dry run and for real;
- a rerun with nothing to change;
- one changed row and one new row;
- a semantic-model source with NaN and numpy values.

It has not been run in Fabric or against a real sheet.

## Tests

```bash
python -m pytest smartsheet_rw -v
```

30 offline tests run against a fake API: paging, batching, retries, title-to-ID mapping, the dry-run default, and keeping the token out of output. They never contact Smartsheet.

## Or skip the code: the Smartsheet MCP server

To work with Smartsheet in Claude Code by asking questions instead of running scripts:

```bash
claude mcp add --transport http smartsheet-mcp https://mcp.smartsheet.com \
    -H "Authorization:Bearer ${SMARTSHEET_ACCESS_TOKEN}"
```

That gives Claude 91 tools: `get_sheet_summary`, `add_rows`, `update_rows` and more (see [SMARTSHEET_DOCS.md](SMARTSHEET_DOCS.md)). Use the MCP server for one-off questions and edits. Use this program for repeatable jobs, such as loading a file every week.
