# Smartsheet developer documentation: what's there

A map of [developers.smartsheet.com](https://developers.smartsheet.com/), read on 2026-12-21. It covers 108 guide pages listed in the site's `llms.txt` and the three OpenAPI specs. It records what matters for reading and writing Smartsheet data. The site changes often (the MCP tool list changed three times in Q4 2026), so check the source before relying on a detail.

## 1. Site layout

| Section | Start page | Contents |
|---|---|---|
| AI & MCP | `/ai-mcp/smartsheet/mcp-server` | Smartsheet MCP server: intro, quickstart, install per AI client, toolsets, 91 tools, server-side skills, CLI Agent Power Tools, changelog |
| Smartsheet API | `/api/smartsheet/introduction` | REST API 2.0: 52 guide pages, error codes, event and webhook types, changelog, OpenAPI reference (189 operations) |
| Brandfolder API | `/api/brandfolder/introduction` | Digital asset management API v4: 12 guide pages, OpenAPI reference (73 operations) |
| Resource Management API | `/api/resource_management/introduction` | Resource Management (formerly 10,000ft) API v1: 9 getting-started pages, webhooks, Zapier, OpenAPI reference (137 operations) |
| SDKs and samples | `/api/smartsheet/guides/additional-resources` | SDKs: C# `smartsheet-csharp-sdk`, Java `smartsheet-java-sdk`, Node.js `smartsheet-javascript-sdk`, Python `smartsheet-python-sdk`. Samples: `*-read-write-sheet` for each language |

The OpenAPI specs download from `https://developers.smartsheet.com/_bundle/api/{smartsheet|brandfolder|resource_management}/openapi.yaml`.

## 2. Smartsheet MCP server

- **Plan:** Business, Enterprise or Advanced Work Management.
- **Endpoints:** `https://mcp.smartsheet.com` (US), `https://mcp.smartsheet.eu` (EU), `https://mcp.smartsheet.au` (AU). No Gov endpoint is listed.
- **Auth:** an API token as `Authorization: Bearer ...`, or Smartsheet OAuth for clients that support it (Claude, Claude Desktop, ChatGPT, Microsoft 365 Copilot, Gemini Enterprise Plus).
- **Connect Claude Code** (from the docs):
  ```bash
  export SMARTSHEET_API_TOKEN="..."
  claude mcp add --transport http smartsheet-mcp https://mcp.smartsheet.com \
      -H "Authorization:Bearer ${SMARTSHEET_API_TOKEN}"
  ```
- **Toolsets:** tools are grouped. The client calls `search_tools` with a toolset name and an optional `read` or `write` filter. It then runs a tool through the toolset's `execute_{toolset}_read` or `execute_{toolset}_write` executor. This keeps tool definitions out of the context window until they are needed.
- **Server-side skills:** `data-quality-audit`, `project-risk-assessment`, `stakeholder-reporting`, `blueprint-publish-workflow`, `linked-summary-fields`, `project-archive`.
- **CLI Agent Power Tools:** open-source (MIT, not officially supported) local sub-agents for Claude Code and Gemini CLI: `bottleneck-scanner`, `reassignment-helper`, `engagement-cloner`, `risk-scanner`, `standup-prep`, `status-comms-writer`.
- **Recent changes:** `get_help` added (Dec 16, 2026); portfolio blueprint, linked-summary and archive tools and skills (Dec 2, 2026); `create_dashboard` renamed `create_dashboard_with_ai` (Oct 26, 2026); `add_chart_to_dashboard` replaced by `add_charts_to_dashboard` (Oct 12, 2026). Integrations that call tools by name break on these renames.

### MCP tools (91)

| Group | Tool | Access scopes | What it does |
|---|---|---|---|
| Discovery and navigation | `search` | READ_SHEETS | The **search** tool is a discovery tool that lets you search across all accessible Smartsheet assets to find resources by name or content. |
| Help and learning | `get_help` | — | The **get_help** tool answers how-to questions about using Smartsheet, including features, settings, sharing, automations, plans, and permissions. |
| Workspaces and folders | `browse_workspace` | READ_SHEETS | The **browse_workspace** tool lets you explore all the contents of a workspace, discovering the top-level sheets, reports, dashboards, and folders it contains. |
| Workspaces and folders | `browse_folder` | READ_SHEETS | The `browse_folder` tool navigates and explores the contents of a specific folder within Smartsheet. |
| Workspaces and folders | `list_workspaces` | READ_SHEETS | Retrieves a list of workspaces from Smartsheet with pagination support. |
| Workspaces and folders | `create_workspace` | ADMIN_WORKSPACES | `create_workspace` creates a new workspace with a name. |
| Workspaces and folders | `create_folder` | ADMIN_WORKSPACES | `create_folder` creates a new folder within a specified workspace or parent folder, enabling hierarchical folder organization within Smartsheet. |
| Solutions | `create_workspace_assets` | ADMIN_WORKSPACES, ADMIN_SHEETS, CREATE_SHEETS, WRITE_SHEETS, CREATE_SIGHTS | The `create_workspace_assets` tool is an AI agent that builds comprehensive, end-to-end Smartsheet solutions from natural language descriptions. |
| Sheets | `get_sheet_path` | READ_SHEETS | `get_sheet_path` gets the full hierarchical path of a sheet within the Smartsheet workspace, including a UNIX-style path and a direct permalink, without loading |
| Sheets | `get_sheet_summary` | READ_SHEETS | Retrieves sheet data with optional multi-column filtering, sorting, and column selection. |
| Sheets | `get_sheet_version` | READ_SHEETS | The `get_sheet_version` tool retrieves the current version number of a Smartsheet without loading the entire sheet. |
| Sheets | `find_in_sheet` | READ_SHEETS | The `find_in_sheet` tool searches for text within a specific Smartsheet sheet. |
| Sheets | `create_sheet` | CREATE_SHEETS | The `create_sheet` tool creates a new sheet within a specified Smartsheet folder or workspace. |
| Columns | `get_columns` | READ_SHEETS | The `get_columns` tool retrieves detailed column metadata from a Smartsheet, allowing you to discover all available columns in a sheet along with their properti |
| Columns | `add_columns` | ADMIN_SHEETS | The `add_columns` tool adds one or more new columns to a specified Smartsheet with customizable properties such as type, position, formula, and validation rules |
| Columns | `update_column` | ADMIN_SHEETS | `update_column` modifies the properties of an existing column in a Smartsheet. |
| Columns | `delete_column` | ADMIN_SHEETS | Permanently removes a column from a Smartsheet and all associated data within that column. |
| Rows | `add_rows` | WRITE_SHEETS | The `add_rows` tool adds one or more new rows to the specified sheet with optional positioning control for each row. |
| Rows | `update_rows` | WRITE_SHEETS | The `update_rows` tool modifies existing row data in Smartsheet. |
| Rows | `delete_rows` | WRITE_SHEETS | `delete_rows` permanently removes one or more rows from a Smartsheet. |
| Rows | `get_cell_history` | READ_SHEETS | `get_cell_history` retrieves the complete modification history for a specific cell in a Smartsheet. |
| Attachments | `list_attachments` | READ_SHEETS | `list_attachments` retrieves a paginated list of attachments associated with a sheet, a specific row, or a specific discussion. |
| Attachments | `get_attachment` | READ_SHEETS | `get_attachment` retrieves attachment metadata by ID including name, type, URL, size, and timestamps. |
| Attachments | `attach_url` | WRITE_SHEETS | The `attach_url` tool attaches a URL to a Smartsheet sheet, row, or comment, linking to external resources such as Google Drive files, Box documents, Dropbox li |
| Attachments | `delete_attachment` | WRITE_SHEETS | `delete_attachment` removes an attachment from a Smartsheet sheet. |
| Discussions and comments | `list_discussions` | READ_SHEETS | `list_discussions` retrieves discussions associated with a Smartsheet sheet, returning either all discussions across the entire sheet or only those attached to  |
| Discussions and comments | `get_discussion` | READ_SHEETS | `get_discussion` retrieves a single discussion by ID with full details including comments and attachments. |
| Discussions and comments | `create_discussion` | WRITE_SHEETS | `create_discussion` starts a new discussion thread on a Smartsheet sheet or on a specific row within a sheet. |
| Discussions and comments | `delete_discussion` | WRITE_SHEETS | The `delete_discussion` tool permanently removes an entire discussion thread and all of its comments from a Smartsheet. |
| Discussions and comments | `add_comment` | WRITE_SHEETS | `add_comment` enables you to add a new reply or additional message to an existing discussion thread within a Smartsheet. |
| Discussions and comments | `update_comment` | WRITE_SHEETS | `update_comment` modifies the text content of an existing comment on a sheet. |
| Discussions and comments | `delete_comment` | WRITE_SHEETS | `delete_comment` removes a single comment from a sheet permanently. |
| Reports | `list_reports` | READ_SHEETS | `list_reports` retrieves a list of all reports that the user has access to. |
| Reports | `get_report` | READ_SHEETS | The `get_report` tool retrieves detailed report data by report ID, including columns, rows, and cell values. |
| Reports | `create_report` | READ_SHEETS | The `create_report` tool creates a new Smartsheet report that aggregates data from one or more source sheets or from all of the sheets in one or more workspaces |
| Automated workflows | `get_workflows` | READ_SHEETS | `get_workflows` lists all workflows attached to a sheet, returning each workflow's full trigger and action tree with pagination support. |
| Automated workflows | `create_workflow` | WRITE_SHEETS | `create_workflow` creates a new workflow on a sheet using human-readable names for columns, recipients, and other references. |
| Automated workflows | `update_workflow` | WRITE_SHEETS | The `update_workflow` tool updates a Smartsheet workflow by ID, fully replacing its definition using human-readable names. |
| Automated workflows | `enable_workflow` | WRITE_SHEETS | `enable_workflow` re-activates a disabled Smartsheet workflow by its ID. |
| Automated workflows | `disable_workflow` | WRITE_SHEETS | `disable_workflow` turns off a Smartsheet workflow without deleting it. |
| Automated workflows | `delete_workflow` | WRITE_SHEETS | The `delete_workflow` tool permanently deletes a Smartsheet workflow by its ID. |
| Dashboards | `list_dashboards` | READ_SIGHTS | `list_dashboards` retrieves a list of all dashboards (also called Sights) that the user has access to with pagination support. |
| Dashboards | `get_dashboard` | READ_SIGHTS | `get_dashboard` retrieves detailed information about a specific dashboard by ID. |
| Dashboards | `create_dashboard_with_ai` | CREATE_SIGHTS | `create_dashboard_with_ai` creates a new Smartsheet dashboard whose widgets are generated by AI from one or more source sheets. |
| Charts | `get_chart_suggestions` | READ_SHEETS | The `get_chart_suggestions` tool retrieves AI-powered chart suggestions for a given Smartsheet sheet, returning categorized suggestions with chart type options  |
| Charts | `create_chart_from_prompt` | READ_SHEETS | `create_chart_from_prompt` generates charts and metrics from a natural language description by starting or continuing a conversation against a sheet's data. |
| Charts | `create_chart_from_data` | — | Builds a chart structure from pre-computed data values — supporting bar, line, pie, and stacked bar chart types. |
| Charts | `refine_chart` | READ_SHEETS | The `refine_chart` tool retrieves suggested follow-up refinements for an existing chart within an active conversation. |
| Charts | `explain_chart` | READ_SHEETS | The `explain_chart` tool provides a plain-language explanation of how a chart or metric answer was produced within a charting conversation. |
| Charts | `query_chart` | READ_SHEETS | The `query_chart` tool queries a saved chart definition's data for visualization, returning the chart definition, data points, and styling needed for rendering. |
| Charts | `get_chart_definition` | READ_SHEETS | Retrieves a saved chart definition — including its type, axes, styling, and configuration — for a chart that has already been saved to a dashboard via the `add_ |
| Charts | `add_charts_to_dashboard` | CREATE_SIGHTS | The `add_charts_to_dashboard` tool adds one or more previously created charts to a Smartsheet dashboard as new widgets in a single request. |
| Sharing | `list_shares` | ADMIN_WORKSPACES, SHARE_SHEETS, SHARE_SIGHTS | The `list_shares` tool retrieves a list of all users and groups with whom a Smartsheet asset has been shared. |
| Favorites | `list_favorites` | READ_SHEETS | The `list_favorites` tool retrieves a list of all items marked as favorites by the current user. |
| Favorites | `is_favorite` | READ_SHEETS | The `is_favorite` tool checks if a specific asset is marked as a favorite by the current user. |
| Favorites | `add_favorites` | ADMIN_WORKSPACES | The `add_favorites` tool marks one or more Smartsheet assets as favorites for the current user, enabling quick access to frequently used resources. |
| Favorites | `delete_favorites` | ADMIN_WORKSPACES | The `delete_favorites` tool removes one or more items from the current user's list of favorites in Smartsheet. |
| Portfolios | `list_portfolios` | READ_SHEETS | The `list_portfolios` tool retrieves a paginated list of portfolios accessible to the current user, including name, workspace ID, and permalink. |
| Portfolios | `create_portfolio` | ADMIN_WORKSPACES | `create_portfolio` creates a new portfolio. |
| Portfolios | `get_portfolio` | READ_SHEETS | `get_portfolio` retrieves a specific portfolio by its ID, returning the portfolio's name, workspace ID, and permalink. |
| Portfolios | `delete_portfolio` | ADMIN_WORKSPACES | The `delete_portfolio` tool permanently deletes a portfolio by its ID, including all project template workspaces, project workspaces, and all assets within thos |
| Portfolios | `list_project_templates` | READ_SHEETS | `list_project_templates` retrieves a list of project templates associated with a portfolio, including each template's name, workspace ID, and permalink. |
| Portfolios | `create_project_template` | ADMIN_WORKSPACES | `create_project_template` creates a new project template within a portfolio. |
| Portfolios | `get_project_template` | READ_SHEETS | `get_project_template` retrieves a specific project template by its ID, including name, workspace ID, permalink, and a summary of the parent portfolio. |
| Portfolios | `list_linkable_intake_columns` | READ_SHEETS | The `list_linkable_intake_columns` tool lists the intake sheet columns that can be linked to a new Summary field on a project template sheet. |
| Portfolios | `list_linked_summary_fields` | READ_SHEETS | The `list_linked_summary_fields` tool lists the Summary fields on a project template sheet that are linked to intake sheet columns, and the column each one draw |
| Portfolios | `create_linked_summary_fields` | ADMIN_WORKSPACES | The `create_linked_summary_fields` tool links one or more intake sheet columns as Summary fields on a project template sheet. |
| Portfolios | `delete_linked_summary_field` | ADMIN_WORKSPACES | The `delete_linked_summary_field` tool permanently deletes one linked Summary field from a project template sheet by its Summary field ID. |
| Portfolios | `publish_blueprint` | ADMIN_WORKSPACES | The `publish_blueprint` tool publishes a project template's pending changes out to all of its active projects. |
| Portfolios | `get_publish_status` | READ_SHEETS | The `get_publish_status` tool retrieves the status of a project template's most recent publish job, including how many projects the job covers and how many it h |
| Portfolios | `get_publish_details` | READ_SHEETS | The `get_publish_details` tool retrieves the outcome of one publish, including which projects failed and which specific assets within them failed. |
| Portfolios | `delete_project_template` | ADMIN_WORKSPACES | The `delete_project_template` tool permanently deletes a project template by its ID, including all assets within the project template workspace. |
| Portfolios | `list_projects` | READ_SHEETS | `list_projects` retrieves a paginated list of projects associated with a specific project template, including each project's name, workspace ID, lifecycle statu |
| Portfolios | `get_project` | READ_SHEETS | `get_project` retrieves a specific project by its ID, returning the project's name, workspace ID, lifecycle status, and permalink. |
| Portfolios | `get_portfolio_project_list_sheet` | READ_SHEETS | `get_portfolio_project_list_sheet` retrieves the project list sheet associated with a portfolio. |
| Scenario planning | `get_scenario_groups` | — | `get_scenario_groups` returns a paginated list of scenario plans from the Resource Management (RM) service. |
| Scenario planning | `get_scenario_group` | — | `get_scenario_group` returns a single scenario plan by ID from the Resource Management (RM) service. |
| Scenario planning | `create_scenario_group` | — | `create_scenario_group` creates a new scenario plan in a Smartsheet workspace. |
| Scenario planning | `delete_scenario_group` | — | `delete_scenario_group` permanently deletes a scenario plan and all of its scenarios from a Smartsheet workspace. |
| Scenario planning | `create_scenario` | — | `create_scenario` adds a new scenario to an existing scenario plan (also called a scenario plan). |
| Scenario planning | `get_scenario_diffs` | — | `get_scenario_diffs` computes and returns all cell, row, and column differences between a scenario and its source sheets, including blocking and non-blocking co |
| Scenario planning | `get_scenario_capacity_workload` | — | `get_scenario_capacity_workload` returns capacity (available hours) and workload (assigned hours) for a scenario over a specified date range, broken down by tim |
| Scenario planning | `apply_scenario` | — | `apply_scenario` applies a scenario's diffs to its source sheets. |
| Scenario planning | `get_shadow_sheet` | — | `get_shadow_sheet` retrieves a scenario sheet — a scenario-specific copy of a source sheet used by Scenario Planning. |
| Scenario planning | `get_shadow_sheet_row` | — | `get_shadow_sheet_row` retrieves a single row from a scenario sheet by its row ID in a Scenario Planning scenario. |
| Scenario planning | `add_shadow_sheet_rows` | — | `add_shadow_sheet_rows` adds one or more rows to a scenario sheet in a Scenario Planning scenario. |
| Scenario planning | `update_shadow_sheet_rows` | — | The `update_shadow_sheet_rows` tool modifies one or more existing rows in a scenario sheet in a Scenario Planning scenario. |
| Scenario planning | `delete_shadow_sheet_rows` | — | The `delete_shadow_sheet_rows` tool permanently removes one or more rows from a scenario sheet in a Scenario Planning scenario by row ID. |
| User plans | `get_plan_id` | — | The `get_plan_id` tool retrieves the list of plans that the authenticated user is a member of. |
| User plans | `get_seat_usage` | ADMIN_USERS | The `get_seat_usage` tool retrieves per-user seat usage detail and activity scores for a plan as a flat, paginated list. |
| User plans | `get_license_inventory` | ADMIN_USERS | `get_license_inventory` retrieves a point-in-time license usage snapshot for a Smartsheet plan. |

## 3. Smartsheet REST API 2.0

- **Plan:** Business or Enterprise. The Developer Agreement governs use.
- **Base URLs:** `https://api.smartsheet.com/2.0` (US), `https://api.smartsheet.eu/2.0` (EU), `https://api.smartsheet.au/2.0` (AU), `https://api.smartsheetgov.com/2.0` (Gov). Gov and EU/AU need their own tokens.
- **Auth:** `Authorization: Bearer <token>`. Generate a token in the Smartsheet UI. Use OAuth 2.0 (3-legged) when users must consent. The SDKs read `SMARTSHEET_ACCESS_TOKEN`. Never commit a token; if one leaks, revoke it (`DELETE /token`) and make a new one.
- **Rate limit:** 300 requests per minute per token. File attachments and cell history count 10x (30 per minute). Over the limit you get HTTP 429 with `errorCode 4003`. The docs advise sleeping at least 60 seconds or exponential backoff, and not sending rapid-fire updates to the same sheet.
- **Retryable errors:** 4001 (503 maintenance), 4002 (server timeout), 4004 (retry; the sheet is being updated by another request on the same token).
- **Pagination:** two kinds. Token-based (`maxItems`, `lastKey`) on `GET /workspaces` and the children endpoints. Offset-based (`page`, `pageSize`, default 100) on `GET /sheets`, columns and others.
- **Bulk writes:** add and update rows take up to 500 rows per call. All-or-nothing by default; `allowPartialSuccess=true` returns `failedItems` with `resultCode 3`. Location specifiers: `toTop`, `toBottom`, `parentId`, `siblingId`, `above`, `indent`, `outdent`. To leave a cell empty, omit it; for object cells, set `objectValue` to null.
- **Limits:** a cell holds 4,000 characters. A sheet holds 20k rows / 500k cells (Business) or 100k rows / 1M cells (Enterprise, AWM). `GET /sheets/{id}/columns`, get-row, copy and move-rows only work on sheets within the legacy limits. Filters can't be created through the API.
- **Deprecations:** the "Sheets" folder and `GET /home` (since 2025-03-25; use workspaces), the `home` destinationType for copy/move (removed 2026-12-16), and the `VIEWER` seat type (replaced by `CONTRIBUTOR`).
- **TLS:** from 2026-12-14 `api.smartsheet.com` needs TLS 1.3, or TLS 1.2 with ECDHE and AES-GCM. Current Python, browsers and the SDKs are fine.
- **Core operations used by `smartsheet_rw`:**

| Operation | Call | Scope (OAuth) |
|---|---|---|
| List sheets | `GET /sheets?page=&pageSize=` | READ_SHEETS |
| List workspaces | `GET /workspaces?maxItems=&lastKey=` | READ_SHEETS |
| Get sheet | `GET /sheets/{id}?columnIds=&rowIds=&rowsModifiedSince=&include=` | READ_SHEETS |
| Search sheet | `GET /search/sheets/{id}?query=` | READ_SHEETS |
| Add rows | `POST /sheets/{id}/rows` (body: array of rows) | WRITE_SHEETS |
| Update rows | `PUT /sheets/{id}/rows` (each row has `id`) | WRITE_SHEETS |
| Delete rows | `DELETE /sheets/{id}/rows?ids=&ignoreRowsNotFound=` | WRITE_SHEETS |
| Add columns | `POST /sheets/{id}/columns` | ADMIN_SHEETS |

The API also covers attachments, automation rules, cell images, comments and discussions, cross-sheet references, dashboards, favorites, folders, groups, proofs, reports (now with full create/update/delete), sharing, sheet summary, update requests, users, webhooks and workspaces.

## 4. Brandfolder API v4

- **Base URL:** `https://brandfolder.com/api/v4`
- **Auth:** `Authorization: Bearer <BF_API_KEY>`. The key is at brandfolder.com/profile#integrations. Results are limited to what that user can see.
- **Model:** organizations hold Brandfolders, which hold sections of assets. Assets also belong to collections and carry attachments, tags, labels and custom fields. Invitations grant access.
- **Resources:** brandfolders, collections, sections, assets, attachments, tags, labels, custom fields, organizations, invitations, user permissions, webhooks, binary upload. Guides cover search, sync and upload recipes and an Insights Data Connector.

## 5. Resource Management API v1

- **Plan:** Pro, Enterprise or Business Resource Management.
- **Base URLs:** `https://api.rm.smartsheet.com/api/v1/` (US), `https://api.rm.smartsheet.eu/api/v1/` (EU), `https://api.rm.smartsheet.au/api/v1/` (AU), `https://app.smartsheetgov.com/2.0/rm/api/v1` (Gov).
- **Auth:** an organization token (Resourcing Administrator: Settings, Developer API), sent as header `auth: <token>` or query `?auth=`.
- **Paging:** `page` and `per_page` (at most 1000), plus `next` and `previous` links.
- **Rate limit:** HTTP 429. Read `X-RateLimit-Limit`, `X-RateLimit-Remaining` and `X-RateLimit-Reset` (epoch seconds) and wait until the reset.
- **Resources:** projects, phases, assignments, time entries, users, availabilities, placeholder resources, budget items, expense items, bill rates, custom fields, tags, approvals, holidays, leave types, roles, disciplines, reports, webhooks, API tokens.

## 6. Which to use

| Need | Use |
|---|---|
| Ask questions of your data, ad hoc, in Claude or another AI client | The MCP server (section 2). No code. |
| A repeatable job: export a sheet, load rows from a file, sync from another system | The REST API (section 3). `smartsheet_rw` in this folder, or the Python SDK. |
| Brand assets, or resource scheduling | The Brandfolder or Resource Management API. Each has its own token and base URL. |
