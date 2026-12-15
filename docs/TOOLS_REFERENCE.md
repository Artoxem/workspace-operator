# Tool reference

Workspace Operator 2.11 exposes 38 consolidated tools. Call a tool with an `action`; actions are validated before dispatch.

## Profiles

| Profile | Tools | Use it for |
|---|---:|---|
| `read-only` | 8 | MCP-safe reads only |
| `external` | 21 | default public MCP surface |
| `internal` | 38 | everything, including internal legacy |

## Tools

| Tool | Safety | Actions | What it does |
|---|---|---|---|
| `workspace_search` | read | — | Search Drive, Gmail and Calendar in one call (REST-only; `internal`). |
| `drive_search` | read | — | Search Drive with full query syntax (replaces find_files and drive_search_advanced). |
| `digest` | read | — | Summarise Gmail, Calendar and Drive for the last N hours (REST-only; `internal`). |
| `compare_tables` | read | — | Diff two sheet ranges by a key column. |
| `drive_read` | read | `metadata`, `export`, `list_permissions` | Read Drive metadata, permissions and exported files. |
| `drive_write` | write | `create_folder`, `copy`, `rename`, `upload`, `share`, `restore` | Create, copy, rename, upload, share and restore Drive files. Upload needs human approval. Move with `bulk_plan` and `bulk_run`. |
| `drive_permissions` | destructive | `remove`, `revoke_public` | Remove access from a Drive file. |
| `read_doc` | read | — | Read the contents of a Google Doc. |
| `docs_write` | write | `create`, `append`, `insert_image` | Create and extend Google Docs. |
| `docs_edit` | write | `replace`, `format` | Replace or format text in a Google Doc, with a preview. |
| `sheets_read` | read | `meta`, `read`, `export_csv` | Read sheet metadata, values and CSV exports. |
| `sheets_write` | write | `create_spreadsheet`, `add_sheet`, `update`, `append`, `clear`, `find_replace` | Create spreadsheets and write values. `clear` requires human approval. |
| `sheets_format` | write | `format`, `borders`, `conditional`, `validation`, `protect` | Format ranges, borders, conditional rules, validation and protection. |
| `sheets_structure` | write | `insert_rows`, `insert_columns`, `merge`, `sort`, `named_range`, `filter_view` | Insert, merge, sort and organise sheet ranges. |
| `sheets_delete` | destructive | `delete_rows`, `delete_columns`, `delete_sheet` | Delete rows, columns or a sheet (requires human approval). |
| `sheets_data` | write | `chart`, `pivot` | Charts and pivot tables. |
| `gmail_read` | read | `profile`, `list`, `read`, `thread`, `attachment`, `search`, `labels`, `filters` | Read Gmail messages, threads, attachments, labels and filters. |
| `gmail_write` | write | `send`, `reply`, `send_with_attachments`, `draft_create`, `draft_update`, `draft_send`, `draft_list` | Send, reply and draft Gmail messages. `send_with_attachments` requires human approval. Archive through `bulk_plan`. |
| `gmail_settings` | write | `label_create`, `label_apply`, `filter_create` | Manage Gmail labels and filters. |
| `gmail_delete` | write | `draft` | Delete a draft (confirm first). Messages go through `bulk_plan` → `bulk_run`. |
| `calendar_read` | read | `events`, `calendars` | Read events and calendars. |
| `calendar_write` | write | `meeting`, `update`, `move`, `respond`, `color` | Create, update, move, answer and colour events. |
| `calendar_delete` | destructive | — | Delete an event (requires human approval). |
| `tasks_read` | read | `lists`, `list` | Read task lists and tasks. |
| `tasks_write` | write | `create`, `complete` | Create and complete tasks. |
| `forms_read` | read | `get`, `responses` | Read forms and responses. |
| `forms_write` | write | `create`, `add_questions` | Create forms and add questions. |
| `postmaster_read` | read | `domains`, `traffic` | Read Postmaster domains and traffic statistics. |
| `script_read` | read | `content`, `deployments` | Read Apps Script content and deployments. |
| `script_write` | write | `create_project`, `prepare`, `execute`, `cancel`, `restore`, `create_deployment`, `update_deployment` | Prepare, execute, restore and deploy Apps Script changes. Execute/restore/deploy actions require human approval. |
| `script_run` | destructive | — | Run an Apps Script API function (arbitrary code; requires human approval). |
| `bulk_plan` | read | — | Resolve a selector into a dry-run bulk plan. |
| `bulk_run` | destructive | — | Execute a reviewed bulk plan as a background job. |
| `bulk_status` | read | — | Read progress for a bulk job. |
| `bulk_result` | read | — | Read one page of bulk job results. |
| `bulk_list` | read | — | List recent bulk jobs. |
| `bulk_cancel` | write | — | Request cancellation of a running bulk job. |
| `bulk_undo` | write | — | Undo a completed bulk rename or trash job (confirm=true, no human approval). |

## Resources and templates

| URI | Attaches |
|---|---|
| `gdrive://recent` | 20 most recently modified Drive files |
| `gmail://inbox` | Recent unread inbox messages |
| `gcalendar://upcoming` | Events for the next 7 days |
| `gdrive://file/{file_id}` | Metadata for one file |
| `gsheets://{spreadsheet_id}/{range}` | A sheet range as a table |
| `gdocs://{document_id}` | Full document text, tables included |

## Google MCP backend gaps

With `google_backend: mcp`, Drive create/copy/rename/share/trash/upload/export use Google Workspace MCP. A few operations have no matching Google MCP tool and are intentionally unavailable in this backend: restoring a file from Trash, deleting or revoking a Drive permission, and converting an upload to Google Docs/Sheets. The tool returns an explicit error; use the Drive UI or an eligible internal REST deployment instead. MCP uploads are sent as base64 and capped at 20 MiB per file.

Docs creation/append/replace/format/image/table writes and Tasks create/complete also use Google MCP in this backend. Sheets write operations and Gmail profile/list/search, reply-all drafts and drafts/send/reply/labels/filters use Google MCP too. Still unsupported in the public MCP surface: Calendar event moves, Gmail draft deletion, Gmail attachment download, Forms, Apps Script, Postmaster and bulk operations. They are available only in the explicit `internal` deployment.

## Prompts

| Prompt | What it does |
|---|---|
| `summarize_inbox` | Fetch recent Gmail messages and prepare them for AI summarization. Optionally filter by a Gmail search query. |
| `analyze_spreadsheet` | Read a Google Sheet range and prepare the data for AI analysis or visualization. |
| `plan_week` | Fetch upcoming calendar events and prepare a weekly planning summary for AI-assisted scheduling. |
| `search_drive` | Search Google Drive for files and prepare a structured list for AI review or organisation suggestions. |
| `weekly_review` | Cross-source review of the last N days: mail, changed files and the coming agenda, prepared for a weekly summary. |
| `inbox_triage` | Fetch a Gmail slice and prepare it for triage: urgent, waiting, informational, archive candidates. |
| `compare_brief` | Diff two ranges by a key column and prepare a reconciliation report. |
