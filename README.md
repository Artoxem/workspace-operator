<div align="center">

# Workspace Operator

**Local MCP server for Google Workspace — with approvals, previews and undo**

Drive · Docs · Sheets · Gmail · Calendar · Tasks · Forms · Apps Script · Postmaster — **38 tools**
(21 in the default `external` MCP profile) with staged writes and server-side tool profiles.

[![Python](https://img.shields.io/badge/python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![PyPI](https://img.shields.io/pypi/v/workspace-operator-mcp?logo=pypi&logoColor=white)](https://pypi.org/project/workspace-operator-mcp/)
[![CI](https://github.com/Artoxem/workspace-operator/actions/workflows/ci.yml/badge.svg)](https://github.com/Artoxem/workspace-operator/actions/workflows/ci.yml)
[![MCP](https://img.shields.io/badge/MCP-2026--07--28-blueviolet?logo=anthropic&logoColor=white)](https://modelcontextprotocol.io)
[![Tools](https://img.shields.io/badge/tools-38-informational)](#tool-catalog)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Downloads](https://static.pepy.tech/badge/workspace-operator-mcp)](https://pepy.tech/projects/workspace-operator-mcp)
[![GitHub stars](https://img.shields.io/github/stars/Artoxem/workspace-operator?style=social)](https://github.com/Artoxem/workspace-operator/stargazers)

<!-- mcp-name: io.github.Artoxem/workspace-operator -->

</div>

**Install:** `pip install workspace-operator-mcp` · **Current version:** 2.12.0 · **First call in ~20 minutes** → [Quick start](#quick-start)

Workspace Operator runs on your machine, talks to Google over your own OAuth client, and gives an AI agent the operations that turn "read my inbox" into "do the work and let me undo it": staged Apps Script updates, file transfer, sheet formatting, threaded replies and attachments. Nothing here is tied to a specific account, spreadsheet or document: every tool takes identifiers and ranges, and all examples use synthetic data.

![Bulk email deletion: the plan lists the three messages and the operator presses Deny](https://raw.githubusercontent.com/Artoxem/workspace-operator/master/docs/images/flow.gif)

*Deleting email: the agent plans one bulk request for the three messages, the operator denies it, and nothing changes — the messages stay in the inbox.*

![Bulk file move: the review lists every file and the destination, the operator approves](https://raw.githubusercontent.com/Artoxem/workspace-operator/master/docs/images/flow2.gif)

*Moving files: the review shows what goes where, the operator approves, and the job runs in the background.*

**Jump to:** [Why](#why-workspace-operator) · [What you get](#what-you-get) · [Quick start](#quick-start) · [Safety](#safety-and-approvals) · [Tool catalog](#tool-catalog) · [Documentation](#documentation) · [Limitations](#limitations)

## Why Workspace Operator

Official Google Workspace MCP servers are the right default for "ask my mail a question". Workspace Operator is for **changing the workspace and being able to roll it back**:

- **Local by design** — the server and the OAuth token stay on your machine; nothing is proxied through a third-party endpoint.
- **Risk-based human approval** — a one-time `approval_id` bound to the exact arguments: destructive or high-impact calls ask in the client's elicitation dialog when it supports one, otherwise in the CLI or on the browser page. Ordinary edits, drafts and undo runs do not nag you.
- **Bulk work is reviewed first** — `bulk_plan` → `bulk_run` → `bulk_undo` covers Drive moves, uploads, Drive deletions and Gmail trash; one approval covers the whole list.
- **Server-side profiles** — `read-only` (8 tools), `external` (21, default) and `internal` (38), plus allow/deny lists, so an agent cannot even see what it may not call.
- **The rest of Workspace** — Apps Script staging, sheet formatting, threaded Gmail replies, Docs tables, Calendar events, Tasks and Forms.

A dated comparison with Google's remote MCP server is in [docs/COMPARISON.md](docs/COMPARISON.md).

## What you get

| Group | Tools | Highlights |
|---|---:|---|
| 🔎 Discovery | 4 | Cross-search, Drive search, digest, table diff |
| 📦 Bulk operations | 7 | plan → confirm → run → undo for Drive and Gmail |
| 📁 Drive | 3 | read, write, permissions (moves and deletes go through bulk) |
| 📊 Sheets | 6 | values, format, structure, charts, delete (confirm) |
| 📄 Docs | 3 | read, write, replace/format (preview) |
| 📧 Gmail | 4 | read, write, settings, recoverable trash through bulk |
| 📅 Calendar | 3 | read, write, delete |
| ✅ Tasks | 2 | read, write |
| 📝 Forms | 2 | read, write |
| 📮 Postmaster | 1 | domains and deliverability stats |
| ⚙️ Apps Script | 3 | read, staged writes, run (admin) |

`drive_search` is counted once, under Discovery: the rows add up to **38 tools**. Each tool takes an `action`; the full action list is in [docs/TOOLS_REFERENCE.md](docs/TOOLS_REFERENCE.md).

## Requirements

- **Python 3.10+**, or Docker — the container needs no Python on the host.
- **One Google account per server instance**: one OAuth token, no multi-tenant mode. See [docs/SECURITY.md](docs/SECURITY.md#deployment-models-and-isolation).
- **A Google Cloud project with an OAuth client of type Desktop app.** A personal Gmail account is enough; Workspace admin rights are not required for personal use.
- While the OAuth app is in **Testing**, your account must be listed under **Test users**; the refresh token then lives about 7 days. [docs/AUTH_SETUP.md](docs/AUTH_SETUP.md) walks through every screen.

## Quick start

### 1 — Install

```bash
pip install workspace-operator-mcp
workspace-operator version
```

With [uv](https://docs.astral.sh/uv/): `uvx --from workspace-operator-mcp workspace-operator serve`.
From a source checkout the same commands work as `python -m workspace_operator doctor` after `pip install -e .`.
Docker: `docker pull ghcr.io/artoxem/workspace-operator:latest` → [docs/DOCKER.md](docs/DOCKER.md).

### 2 — Authorize Google once

1. Create or pick a project in [Google Cloud Console](https://console.cloud.google.com/), enable the APIs and add the scopes exactly as listed in [docs/AUTH_SETUP.md](docs/AUTH_SETUP.md).
2. Create an **OAuth client ID** of type **Desktop app**, download the JSON and save it as `~/.google/oauth.keys.json`.
3. Authorize:

```bash
workspace-operator doctor
```

The first run opens a browser. Sign in, allow the scopes, and the token is saved to `~/.google/token.json`.

- **No browser** (server, SSH, Docker host)? Authorize on a machine with a browser, copy `token.json` next to `oauth.keys.json` on the target, and mount that folder read-write: the server refreshes the token in place.
- **Changed the OAuth client, scopes, or upgraded a major version?** Keep the old file as `token.old.json`, remove `token.json`, and run `doctor` again.

### 3 — Connect a client

**stdio** — the client starts the server as a child process (Claude Desktop, Cursor, Windsurf, VS Code, Cline, …):

```json
{
  "mcpServers": {
    "workspace-operator": {
      "command": "workspace-operator",
      "args": ["serve"],
      "env": { "MCP_AUTH_TOKEN": "<long random string>" }
    }
  }
}
```

**HTTP** — the server or container is already running:

```json
{
  "mcpServers": {
    "workspace-operator": {
      "url": "http://127.0.0.1:8765/mcp",
      "headers": { "Authorization": "Bearer <long random string>" }
    }
  }
}
```

Per-client file locations: [docs/IDE_SETUP.md](docs/IDE_SETUP.md). Antigravity has its own walkthrough: [antigravity/README.md](antigravity/README.md). If the client cannot start the command, check `workspace-operator version` in the same shell the client uses — IDEs often see a different `PATH`.

### 4 — Verify

```bash
workspace-operator doctor --offline   # config, token and scopes, no network probes
workspace-operator tools              # tools exposed by the current profile
```

`doctor` prints which config file was used and exits 1 when a critical check fails. **No config file is required**: paths default to `~/.google`, and the server also looks for `./config.yaml` (`.yml`/`.json`) or `workspace-operator/config.yaml` in your OS config directory. To override a setting, copy `config.example.yaml` from a source checkout or point `MCP_CONFIG_FILE`/`--config` at your own file. Keep secrets out of the file and in environment variables: see "Keep secrets out of `config.yaml`" in [docs/SECURITY.md](docs/SECURITY.md#secrets-on-disk).

## Running over HTTP or Docker

```bash
export MCP_AUTH_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
workspace-operator serve --http --port 8765     # binds 127.0.0.1 only
```

Over HTTP every request needs `Authorization: Bearer <mcp_auth_token>`; the server refuses placeholder tokens and anything shorter than 24 characters. Binding a non-loopback address requires **both** `--allow-network` and `--insecure` because the server speaks no TLS, so expose it only behind a TLS proxy. Docker Compose, `docker run` for Linux/macOS and PowerShell, mounts and the approval-helper port are in [docs/DOCKER.md](docs/DOCKER.md); the transport's security model is in [docs/SECURITY.md](docs/SECURITY.md#http-transport-v19).

## Tool profiles

A profile is a server-side allow-list: tools outside it are neither listed nor callable. It complements OAuth scopes (what Google allows) and client permissions (what the agent may do without asking).

| Profile | Tools | Use it for |
|---|---:|---|
| `read-only` | 8 | MCP-safe reads only: exploration, demos, untrusted agents |
| `external` | 21 | default public MCP surface; REST-only tools/actions hidden; requires `google_backend: mcp` |
| `internal` | 38 | full legacy surface: Forms, Postmaster, Script, bulk, REST actions |

`external` is the default for a new installation with `google_backend: mcp`; `read-only` and `external` refuse to start on `rest`. `full` is accepted as a temporary alias for `internal` in config/env; the CLI uses `--profile internal`.

```yaml
tool_profile: "external"
# Optional, applied on top. Deny wins over allow.
allowed_tools: ["drive_search", "sheets_read", "read_doc", "gmail_read"]
denied_tools: ["gmail_write", "drive_write"]
```

Environment overrides: `MCP_TOOL_PROFILE`, `MCP_ALLOWED_TOOLS`, `MCP_DENIED_TOOLS`; `workspace-operator serve --profile internal` wins over both the file and the environment. Choosing a profile and the 2.10 → 2.11 change are described in [docs/PROFILES.md](docs/PROFILES.md).

## Safety and approvals

| Guard | What it does |
|---|---|
| Human approval | Destructive tools (`drive_permissions`, `sheets_delete`, `calendar_delete`, `script_run`, `bulk_run`) and flagged high-impact actions (`drive_write.upload`, `gmail_write.send_with_attachments`, `sheets_write.clear`, `script_write.execute/restore/create_deployment/update_deployment`) need a human approval bound to the exact call. Ordinary writes (`docs_edit`, draft deletion, `bulk_undo`) run directly; preview actions still honour `confirm=true` where documented. The agent result carries no secret, only a one-time `approval_id`. |
| Reviewed bulk work | Every Drive move, Drive deletion and Gmail trash is a `bulk_plan` list; `bulk_run` executes it as a background job and `bulk_undo` reverses what completed. Public sharing stays blocked unless both `allow_public_sharing` and `allow_public` are set; bulk reviews show the share options and a public warning. |
| No permanent delete | Drive tools only move files to Trash; `drive_empty_trash` and ownership transfer are not exposed. |
| Staged Apps Script | `script_write.prepare` → `script_write.execute`, with a backup written before execution. |
| Public sharing off | Public links stay blocked unless `allow_public_sharing` and `allow_public` are both set; bulk sharing enforces the same policy. |
| Local file guard | All local reads/writes (upload, Gmail attachments, Drive export, attachment save, script restore) share one policy: secret/config/approval/log paths are always refused, reads may be limited by `upload_roots`, and writes stay inside `download_roots` (default `~/Downloads`). |

Approval flow, the browser helper and the review page: [docs/APPROVALS.md](docs/APPROVALS.md). The queue is local — `workspace-operator approvals list`, `approve <id>`, `deny <id>`, `link <id>`, `open <id>` and `watch`. With `MCP_APPROVAL_BROWSER_WAIT=45` on the server and `approvals watch` outside the container, a gated call waits for the browser click instead of returning an `approval_id` immediately. `workspace-operator approvals install-autostart` installs the watcher at Windows logon with retries and a log file; `--wait-for-server` and `--log-file` make a manual launch reliable too.

Operational switches:

| Feature | How to use it |
|---|---|
| Dry run | `MCP_DRY_RUN=1` or `dry_run: true` — every non-read-only tool returns a preview instead of executing |
| Audit log | `MCP_AUDIT_LOG=~/.google/audit.jsonl` — one JSON line per call with the argument **names**, never values |
| Retries | `MCP_RETRY_ATTEMPTS=3` for transient Google API errors (429/5xx), exponential backoff |
| Scope routing | `MCP_SCOPE_ROUTING=1` (default) hides tools whose Google OAuth scope is missing |
| Local file guard | `MCP_UPLOAD_ROOTS=/a,/b` restricts local reads (upload and Gmail attachments); `MCP_DOWNLOAD_ROOTS=/a,/b` widens the local write roots from the default `~/Downloads`. OAuth secrets, `.env*`, keys, config and `~/.google`/`~/.ssh` are always refused |
| Data lifecycle | `workspace-operator data purge [--apply]` removes expired approvals, staged operations, bulk jobs and backups; it never touches Google data |

> ⚠️ An agent can reach everything your OAuth token can. Use read-only scopes and the `read-only` profile for sensitive accounts — [docs/SECURITY.md](docs/SECURITY.md).

## Tool catalog

38 consolidated tools. Every tool carries `readOnlyHint`/`destructiveHint`; call one with an `action`, for example `sheets_write(action="append", ...)`. The complete action lists, resources and prompts are in [docs/TOOLS_REFERENCE.md](docs/TOOLS_REFERENCE.md). Also exposed: 3 resources, 3 resource templates and 7 prompts (`summarize_inbox`, `analyze_spreadsheet`, `plan_week`, `search_drive`, `weekly_review`, `inbox_triage`, `compare_brief`).

| Tool | Safety | What it does |
|---|---|---|
| `workspace_search` | read | Search Drive, Gmail and Calendar in one call. |
| `drive_search` | read | Search Drive with full query syntax. |
| `digest` | read | Summarise Gmail, Calendar and Drive for the last N hours. |
| `compare_tables` | read | Diff two sheet ranges by a key column. |
| `drive_read` | read | Read Drive metadata, permissions and exported files. |
| `drive_write` | write | Create, copy, rename, upload, share and restore Drive files. |
| `drive_permissions` | destructive | Remove access from a Drive file. |
| `read_doc` | read | Read the contents of a Google Doc. |
| `docs_write` | write | Create and extend Google Docs. |
| `docs_edit` | write | Replace or format text in a Google Doc, with a preview. |
| `sheets_read` | read | Read sheet metadata, values and CSV exports. |
| `sheets_write` | write | Create spreadsheets and write values. |
| `sheets_format` | write | Format ranges, borders, conditional rules, validation and protection. |
| `sheets_structure` | write | Insert, merge, sort and organise sheet ranges. |
| `sheets_delete` | destructive | Delete rows, columns or a sheet. |
| `sheets_data` | write | Charts and pivot tables. |
| `gmail_read` | read | Read messages, threads, attachments, labels and filters. |
| `gmail_write` | write | Send, reply and draft Gmail messages. |
| `gmail_settings` | write | Manage Gmail labels and filters. |
| `gmail_delete` | write | Delete a draft. Messages go through bulk. |
| `calendar_read` | read | Read events and calendars. |
| `calendar_write` | write | Create, update, move, answer and colour events. |
| `calendar_delete` | destructive | Delete an event. |
| `tasks_read` | read | Read task lists and tasks. |
| `tasks_write` | write | Create and complete tasks. |
| `forms_read` | read | Read forms and responses. |
| `forms_write` | write | Create forms and add questions. |
| `postmaster_read` | read | Read Postmaster domains and traffic statistics. |
| `script_read` | read | Read Apps Script content and deployments. |
| `script_write` | write | Prepare, execute, restore and deploy Apps Script changes. |
| `script_run` | destructive | Run an Apps Script API function (arbitrary code). |
| `bulk_plan` | read | Resolve a selector into a dry-run bulk plan. |
| `bulk_run` | destructive | Execute a reviewed bulk plan as a background job. |
| `bulk_status` | read | Read progress for a bulk job. |
| `bulk_result` | read | Read one page of bulk job results. |
| `bulk_list` | read | List recent bulk jobs. |
| `bulk_cancel` | write | Request cancellation of a running bulk job. |
| `bulk_undo` | write | Undo a completed bulk rename or trash job (no approval; requires confirm=true). |

With `google_backend: mcp` a few operations have no matching Google MCP tool and are intentionally unavailable in the public surface: restoring a file from Trash, deleting or revoking a Drive permission, and converting an upload to Google Docs/Sheets. Calendar event moves, Gmail draft deletion, Gmail attachment download, Forms, Apps Script, Postmaster, bulk and the REST-only `workspace_search`/`digest` discovery tools are only in the explicit `internal` deployment. MCP uploads are base64 and capped at 20 MiB per file (100 MiB on the legacy REST path). Details: [docs/TOOLS_REFERENCE.md](docs/TOOLS_REFERENCE.md#google-mcp-backend-gaps).

## Limitations

- **Drive**: deleting means "move to Trash"; there is no permanent-delete or ownership-transfer tool.
- **One account per server**: a single OAuth token, no multi-user isolation or quotas.
- **Slides and Drive comments** were removed in 2.0; see [docs/MIGRATION_2.0.md](docs/MIGRATION_2.0.md).
- **Docs**: text styling works on matched text; no template-fill tool is exposed.
- **Sheets**: charts cover the basic types; formatting, structure, validation and protection are covered.
- **MCP backend**: a handful of Drive/Gmail/Calendar operations remain REST-only (see the tool catalog note above).
- **Live Google calls are not part of CI**: the test suite runs against in-memory and mocked clients.

## Project status

Current release: **2.12.0** (December 2026) — complete metadata and lists in every approval window, plus the 2.11.x reliability and safety fixes. Release notes: [GitHub Releases](https://github.com/Artoxem/workspace-operator/releases); the compact history is in [docs/VERSIONS.md](docs/VERSIONS.md). Planned work is tracked in the [issue tracker](https://github.com/Artoxem/workspace-operator/issues); breaking changes go through a migration note.

## Contributing and testing

Bug reports and pull requests are welcome: open an [issue](https://github.com/Artoxem/workspace-operator/issues), and [CONTRIBUTING.md](CONTRIBUTING.md) covers the development setup, the test suite and the "four places that must agree" when you add a tool. The architecture and the `tools/call` pipeline are described in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md); [LEARN.md](LEARN.md) is a narrative tour of how the server was built.

```bash
pip install -e ".[dev]"
python -m pytest                       # the full unit and in-memory MCP suite
python -m ruff check workspace_operator tests
python -m mypy
```

CI runs pytest on Linux and Windows (Python 3.10, 3.12, 3.13), ruff, mypy, bandit and a `pip-audit` dependency audit; the PyPI and Docker publish workflows depend on it. The documentation tables and relative links are pinned by tests, so a new tool must be added to [docs/TOOLS_REFERENCE.md](docs/TOOLS_REFERENCE.md) and to the tool catalog table in [README.md](README.md#tool-catalog).

## Documentation

| Document | Covers |
|---|---|
| [AUTH_SETUP.md](docs/AUTH_SETUP.md) | Google OAuth setup, step by step |
| [DOCKER.md](docs/DOCKER.md) | Compose, `docker run`, mounts, ports |
| [TOOLS_REFERENCE.md](docs/TOOLS_REFERENCE.md) | Every tool, action, resource and prompt |
| [SECURITY.md](docs/SECURITY.md) | Scopes, profiles, HTTP hardening, secrets |
| [APPROVALS.md](docs/APPROVALS.md) | Human approval flow and the browser page |
| [TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Symptom → cause → fix, including Docker |
| [IDE_SETUP.md](docs/IDE_SETUP.md) | Claude Desktop, Cursor, Windsurf, VS Code, Antigravity |
| [PROFILES.md](docs/PROFILES.md) | Choosing read-only/external/internal |
| [COMPARISON.md](docs/COMPARISON.md) | Workspace Operator vs Google's remote MCP server |
| [MIGRATION_2.0.md](docs/MIGRATION_2.0.md) | 1.x → 2.x mapping |
| [VERSIONS.md](docs/VERSIONS.md) | Version history |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Module map, call path, design rules |
| [LEARN.md](LEARN.md) | How this server was built |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Development setup and tests |

The documentation is written in English. Translations are not maintained as separate copies: an MCP client can translate any page on request, and a second copy would only drift.

## License and responsibility

MIT — see [LICENSE](LICENSE). Workspace Operator is an independent project, not affiliated with or endorsed by Google; Google Workspace is a trademark of Google LLC.

You are responsible for what the agent does with your account. Read [docs/SECURITY.md](docs/SECURITY.md), start with the `read-only` profile and keep backups on.

---

<div align="center">

MIT licensed · built on the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)

</div>
