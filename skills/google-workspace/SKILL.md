---
name: google-workspace-automation
description: Use the Workspace Operator MCP server for Drive, Docs, Sheets, Gmail, Calendar, Tasks, Forms and Apps Script work. Search before reading, read before writing, and use action-based tools and the complete human approval flow for risky changes.
license: MIT
metadata:
  server: workspace-operator
  version: "2.11.0"
---

# Google Workspace automation

Workspace Operator 2.11 exposes **38 consolidated tools**. Most tools take an
`action`; call the action that matches the task and pass only its parameters.

```json
{"name": "drive_read", "arguments": {"action": "metadata", "file_id": "..."}}
```

## 1. Search before you dig

Start with `drive_search` for Drive and `gmail_read` with `action="search"` for
Gmail. The cross-service `workspace_search` and `digest` tools are available only
in the `internal` profile (they are REST-only); in the default `external` profile
use `drive_search`, `gmail_read`, `sheets_read` and `calendar_read` instead.

| Need | Tool / action |
|---|---|
| Drive query syntax | `drive_search` |
| Whole Gmail conversation | `gmail_read` → `thread` |
| Calendar free time | not exposed; use `calendar_read` → `events` |
| Cross-service search (internal only) | `workspace_search` |
| Inbox digest (internal only) | `digest` |

## 2. Read before you write

Never guess an ID, sheet name or range.

| Task | Read first |
|---|---|
| Edit a spreadsheet | `sheets_read` → `meta`, then `read` |
| Format a spreadsheet | `sheets_read` → `meta` |
| Read a document | `read_doc` |
| Reply to mail | `gmail_read` → `read` or `thread` |
| Change a calendar | `calendar_read` → `events` |

## 3. Writes are staged, confirmed or drafted

- `gmail_write` → `send`, `reply`, `send_with_attachments` default to
  `draft_mode=true`. Set `draft_mode=false` only when the user explicitly asks.
- `sheets_write` → `find_replace` returns a preview without `confirm=true`;
  `gmail_settings` → `label_apply` defaults to `dry_run=true`.
- Human approval is required for destructive tools: `drive_permissions`,
  `sheets_delete`, `calendar_delete`, `script_run`, `bulk_run`. It is also
  required for flagged high-impact actions: `drive_write` → `upload`,
  `gmail_write` → `send_with_attachments`, `sheets_write` → `clear`,
  `script_write` → `execute`, `restore`, `create_deployment`,
  `update_deployment`.
  Deleting files or messages is **not** a direct tool: plan it with `bulk_plan`
  (`domain='drive', action='trash'` or `domain='gmail', action='trash'`) and run
  `bulk_run`; one review covers the whole list. This applies to **one item too** —
  pass `selector={'ids': ['<the id>']}` and treat it as a list of one. Moving files
  follows the same rule.
  A human decides every gated call. You must not release your own request: never
  run the approval CLI and do not try to open the approval page yourself.
  When the client supports MCP elicitation the human gets an approve dialog in
  the client UI. Otherwise tell the user that an approval is pending and what it
  is for, wait until they confirm it was approved, then retry the exact call with
  that `approval_id`. Do not fabricate an id; `confirm=true` alone is not enough
  for gated calls.
- Ordinary reversible writes do not need human approval: `docs_edit`
  (`replace`/`format` show a preview and apply with `confirm=true`),
  `gmail_delete` (draft), normal `gmail_write` sends/drafts, `sheets_write`
  create/update/append, formatting, calendar/task/form edits, and `bulk_undo`
  (pass `confirm=true`).
- Public sharing is disabled by default; `drive_write` → `share` needs both
  `allow_public_sharing=true` in config and `allow_public=true`. Bulk share
  enforces the same policy and shows a public warning in the review.
- There is no permanent Drive deletion; bulk trash only moves to Trash.
- Local file paths are restricted: uploads and Gmail attachments may read only
  from `upload_roots` when configured; exports and attachment saves write inside
  `download_roots` (default `~/Downloads`). Secrets and config paths are always
  refused.

## 4. Drive

| Task | Tool / action |
|---|---|
| Search | `drive_search` |
| Metadata / export / permissions | `drive_read` → `metadata`, `export`, `list_permissions` |
| Create folder, copy, rename, share, restore | `drive_write` → matching action |
| Upload a local file | `drive_write` → `upload`; wait for human review |
| Move files, including a single file | `bulk_plan` → `bulk_run`; provide explicit file IDs when known |
| Move files to Trash | `bulk_plan` (drive, trash) → `bulk_run` |
| Remove or revoke access | `drive_permissions` → `remove`, `revoke_public` |

`drive_download` and permanent deletion are not exposed. With
`google_backend: mcp`, restoring from Trash and deleting/revoking permissions
are unavailable (internal legacy REST only).

## 5. Docs, Sheets, Gmail, Calendar

- Docs: `read_doc`; `docs_write` → `create`, `append`, `insert_image`;
  `docs_edit` → `replace`, `format` (preview, then `confirm=true`; no human approval).
- Sheets: `sheets_read` → `meta`, `read`, `export_csv`; `sheets_write` → write
  values (`clear` requires human approval); `sheets_format`,
  `sheets_structure`, `sheets_data` for layout; `sheets_delete` for destructive
  row/column/sheet deletion.
- Gmail: `gmail_read` for profile/list/read/thread/attachment/search/labels;
  `gmail_write` for send/reply/drafts (`send_with_attachments` needs human
  approval); archive and trash go through `bulk_plan`; `gmail_settings` for
  labels and filters; `gmail_delete` deletes a draft (not messages).
- Calendar: `calendar_read`, `calendar_write` (meeting/update/move/respond/color),
  `calendar_delete`.

## 6. Bulk operations

For more than a handful of items, never loop single-item tools:

1. `bulk_plan` — resolve a selector, show the count and sample.
2. `bulk_run` — first returns `APPROVAL_REQUIRED`; the user approves locally,
   then retry with `approval_id`; runs in the background.
3. `bulk_status`, `bulk_result` — follow progress and per-item results.
4. `bulk_undo` — reverses rename and trash where possible (pass `confirm=true`);
   no human approval is needed for undo. For a move, use `previous_parents` from
   `bulk_result` to build new reviewed move plans.

`bulk_plan` and `bulk_run` are the preferred path for Drive and Gmail batches.

## 7. Apps Script

1. `script_read` → `content`.
2. `script_write` → `prepare` (returns `operation_id`).
3. Show the staged change to the user.
4. `script_write` → `execute` (backup first; human approval required).
5. On failure: `script_write` → `restore`, or `cancel` before execution; restore
   and deployment actions also require human approval.

`script_run` executes arbitrary Apps Script code; use it only on explicit request
and expect human approval.

## 8. Respect the profile and scope routing

The default profile is `external` (21 tools): Drive, Docs, Sheets, Gmail,
Calendar, Tasks and `compare_tables`, with REST-only actions hidden and
`google_backend: mcp` required. `read-only` (8 tools) is for exploration and
untrusted agents. `internal` (38 tools) adds Forms, Postmaster, Apps Script,
bulk, `drive_permissions`, `gmail_delete`, and the REST-only `workspace_search`,
`digest` and legacy actions. There are no `core`, `read-write` or `full`
profiles. If a tool returns "disabled by the active tool profile" or is absent
because a Google scope is missing, report that instead of trying to work around it.

## 9. Answer shape

Lead with the answer, then the evidence: title, ID, timestamp, link. For batches,
give counts and the one or two items that matter.
