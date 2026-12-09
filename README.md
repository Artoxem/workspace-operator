<div align="center">

# Workspace Operator

**Deep automation for Google Workspace through the Model Context Protocol**

Drive · Docs · Sheets · Gmail · Calendar · Tasks · Forms · Apps Script — one local
MCP server with **38 consolidated tools** (21 in the default `external` MCP profile),
staged writes and server-side tool profiles.

[![Python](https://img.shields.io/badge/python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-2026--07--28-blueviolet?logo=anthropic&logoColor=white)](https://modelcontextprotocol.io)
[![Tools](https://img.shields.io/badge/tools-38-informational)](#tool-catalog)
[![PyPI](https://img.shields.io/badge/PyPI-workspace--operator--mcp-3775A9?logo=pypi&logoColor=white)](https://pypi.org/project/workspace-operator-mcp/)
[![Antigravity](https://img.shields.io/badge/Antigravity-ready-4285F4?logo=google&logoColor=white)](antigravity/README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/Artoxem/workspace-operator?style=social)](https://github.com/Artoxem/workspace-operator/stargazers)
[![Downloads](https://static.pepy.tech/badge/workspace-operator-mcp)](https://pepy.tech/projects/workspace-operator-mcp)

[English](README.md) · [Русский](README.ru.md)

<!-- mcp-name: io.github.Artoxem/workspace-operator -->

</div>

---

![Workspace Operator — MCP server for Google Workspace](https://raw.githubusercontent.com/Artoxem/workspace-operator/master/docs/images/workspace-operator-banner.jpg)

Workspace Operator runs on your machine, talks to
Google over your own OAuth client, and gives an AI agent the operations that turn
"read my inbox" into "do the work and let me undo it": staged Apps Script updates, file transfer,
sheet formatting, threaded replies and attachments.

**38 tools · 3 resources · 3 resource templates · 7 prompts**, every tool annotated
with `readOnlyHint` / `destructiveHint`.

Nothing here is tied to a specific account, spreadsheet or document: every tool
takes identifiers and ranges, and all examples use synthetic data.

![Bulk email deletion: the plan lists the three messages and the operator presses Deny](https://raw.githubusercontent.com/Artoxem/workspace-operator/master/docs/images/flow.gif)

*Deleting email: the agent plans one bulk request for the three messages, the operator denies it, and nothing changes — the messages stay in the inbox.*

![Bulk file move: the review lists every file and the destination, the operator approves](https://raw.githubusercontent.com/Artoxem/workspace-operator/master/docs/images/flow2.gif)

*Moving files: the review shows what goes where, the operator approves, and the job runs in the background.*

**Jump to:** [Quick start](#quick-start) · [Tool profiles](#tool-profiles) · [Operations](#operations) · [Approval in the browser](#approval-in-the-browser) · [Tool catalog](#tool-catalog) · [Safety](#safety-by-default) · [Limitations](#limitations)

## How it compares

| | Google Workspace MCP (remote) | **Workspace Operator** |
|---|---|---|
| Transport | Streamable HTTP, Google-hosted | **stdio + Streamable HTTP, local or Docker** |
| Availability | Developer Preview | **public, MIT** |
| Data path | Google MCP endpoint | **your machine, your OAuth client** |
| Apps Script | — | **create · read · stage · execute · cancel · restore · run function** |
| Local files | — | **upload, export to pdf/docx/xlsx/csv** |
| Sheets formatting | — | **bold, colours, number formats, widths, freeze** |
| Gmail threads | single messages | **threads, attachments, in-thread replies** |
| Server-side tool profiles | IAM / admin allow-list | **read-only / external / internal + allow-deny** |

Official servers are the right default for "ask my mail a question". Workspace
Operator is for "change the workspace and be able to roll it back".

## What you get

| Group | Tools | Highlights |
|---|---:|---|
| 🔎 Discovery | 4 | Cross-search, Drive search, digest, table diff |
| 📦 Bulk operations | 7 | plan → confirm → run → undo for Drive, Gmail, Docs and Sheets |
| 📁 Drive | 4 | search, read, write, recoverable trash, permissions |
| 📊 Sheets | 6 | values, format, structure, data, delete (confirm) |
| 📄 Docs | 3 | read, write, replace/format (confirm) |
| 📧 Gmail | 4 | read, write, settings, recoverable trash |
| 📅 Calendar | 3 | read, write, delete |
| ✅ Tasks | 2 | read, write |
| 📝 Forms | 2 | read, write |
| 📮 Postmaster | 1 | domains and deliverability stats |
| ⚙️ Apps Script | 3 | read, staged writes, run (admin) |

Plus 3 resources, 3 resource templates and 7 prompts — see the
[tool catalog](#tool-catalog).

## Who it is for

Workspace Operator is a **single-user server**: one process, one Google account,
one tool profile. "Several clients" does not mean "several users".

| You have | Does it fit? | What happens |
|---|---|---|
| One person with several MCP clients | **Yes** | Each client can use its own bearer token (`http_tokens`); they share the account, profile and data |
| A small team on one Google account | **Works, without isolation** | Everyone sees the same Drive/Gmail; bulk jobs and the audit log are shared; use the `read-only` profile for people you do not fully trust |
| Several Google accounts | **One instance per account** | Separate config, OAuth token, data directory and port or container per person |
| Public service or multi-tenant SaaS | **No** | No per-user authentication, quotas, job ownership or data separation |

A bearer token only identifies a client in the audit log; it does not create a
separate user. Anyone holding a valid token can call every exposed tool and
cancel any bulk job in that instance. Read
[SECURITY.md](docs/SECURITY.md#deployment-models-and-isolation) before sharing an
instance with other people.

## Quick start

### 0 — Choose how to run it

| You want | Use | What it means |
|---|---|---|
| One desktop client (Claude Desktop, Cursor, DSH, Windsurf, Cline) | **stdio** | The client starts the server as a child process. No port, no bearer header, no background service; the server stops when the client stops. |
| One server shared by several clients or agents | **Docker / HTTP** | A long-running container on `127.0.0.1:8765`. Every client connects by URL with a bearer token. |
| Change the code | **source checkout** | Same as stdio, installed from `requirements.txt`. |

Both paths need **Google OAuth once**. The HTTP path additionally needs a local
`MCP_AUTH_TOKEN` string; it is not a Google credential and has nothing to do with
your Google account.

### 1 — Install

**stdio (recommended for a single desktop client)**

```bash
pip install workspace-operator-mcp
workspace-operator version
```

**Docker / HTTP (recommended for several clients)**

```bash
docker pull ghcr.io/artoxem/workspace-operator:latest
```

**From source (development)**

```bash
git clone https://github.com/Artoxem/workspace-operator.git
cd workspace-operator
python -m venv .venv && .venv\Scripts\activate    # Windows
pip install -r requirements.txt
```

Python 3.10 or newer. The package installs the `workspace-operator` command;
`python -m workspace_operator` works from a source checkout too.

### 2 — Google OAuth (once)

1. Create or pick a project in [Google Cloud Console](https://console.cloud.google.com/).
2. Enable the **MCP APIs**: Gmail, Drive, Docs, Sheets, Slides, Calendar and
   Tasks (the `*mcp.googleapis.com` services; Tasks needs **Tasks MCP API**).
   For Forms, Apps Script, Postmaster and the old REST mode, enable the matching
   regular APIs too.
3. Open **Google Auth Platform**:
   - **Internal** — a Google Workspace organization, its users only; no test
     user is needed;
   - **External** — consumer Gmail. While the app is in **Testing**, add your
     account under **Test users**; the Testing refresh token lasts about 7 days.
4. In **Data access**, add the scopes from `config.yaml` manually. The full
   14-scope list is in [AUTH_SETUP](docs/AUTH_SETUP.md#step-5--data-access-add-scopes).
5. Create an **OAuth client ID** of type **Desktop app** and check
   **Use this client for an AI-powered agent**. Download the JSON and save it as
   `oauth.keys.json` in `~/.google/`.
6. Authorize once:

```bash
workspace-operator doctor
```

The first run opens a browser. Sign in, allow the scopes, and the token is saved
to `~/.google/token.json`.

**No browser (server, SSH, Docker host)?** Authorize on a machine with a
browser, then copy `token.json` next to `oauth.keys.json` on the target and
mount that directory read-write into the container. The server refreshes the
token in place, so a read-only mount breaks it.

**Changed the OAuth client, scopes, or upgraded a major version?** Save the old
`token.json` as `token.old.json`, delete/rename `token.json`, and run
`workspace-operator doctor` again.

> Step by step, with Google Cloud screens, test-user rules and troubleshooting:
> [docs/AUTH_SETUP.md](docs/AUTH_SETUP.md) · [docs/ru/AUTH_SETUP.md](docs/ru/AUTH_SETUP.md)

### 3 — Configure

```bash
cp config.example.yaml config.yaml
```

```yaml
client_secrets_file: "/home/you/.google/oauth.keys.json"
token_file: "/home/you/.google/token.json"
backup_dir: "/home/you/.google/backups"
# mcp_auth_token: prefer the MCP_AUTH_TOKEN environment variable (see below)
tool_profile: "external"        # read-only | external | internal
google_backend: "mcp"           # mcp for external/read-only; rest only for internal
```

The server looks for a config file itself: `./config.yaml` (or `.yml` / `.json`),
then `workspace-operator/config.yaml` in your OS config directory
(`%APPDATA%\workspace-operator\config.yaml` on Windows,
`~/.config/workspace-operator/config.yaml` on Linux, `Application Support` on
macOS). `MCP_CONFIG_FILE` or `--config PATH` overrides the lookup, and a file
named there must exist — the server exits with a clear error instead of falling
back to defaults. `workspace-operator doctor` prints which file was used.

On Windows use forward slashes (`C:/Users/you/.google/oauth.keys.json`) or double
backslashes in YAML. Every key can be overridden by an environment variable; see
[docs/SECURITY.md](docs/SECURITY.md).

Two different secrets, do not mix them up:

| Secret | What it is | Who creates it |
|---|---|---|
| `token.json` | Google OAuth token — proof that Google granted the scopes | Google, after you click **Allow** in the browser |
| `mcp_auth_token` | Local bearer string — a gate for the MCP server (and the HTTP `Authorization` header) | You, any random string |

Over stdio `mcp_auth_token` is only an activation key. Over HTTP it is the real
per-request bearer, so it must be random: the server refuses to start with a
placeholder such as `change_me` or a token shorter than 24 characters.

**Keep secrets out of `config.yaml`.** Set `MCP_AUTH_TOKEN` as an environment
variable (generate one with `python -c "import secrets; print(secrets.token_urlsafe(32))"`);
`workspace-operator doctor` warns when the token sits in the config file, when
secret files are readable by other users and when stale credentials
(`token.json.bak-*`, `service-account.json`) are left next to the token.
`token.json` is written atomically with owner-only permissions. If a secret may
have leaked, follow [docs/SECURITY.md](docs/SECURITY.md#secrets-on-disk).

### 4 — Connect a client

**stdio client** — the client launches the installed command:

```json
{
  "mcpServers": {
    "workspace-operator": {
      "command": "workspace-operator",
      "args": ["serve"],
      "env": {
        "MCP_CONFIG_FILE": "C:/Users/you/.google/config.yaml",
        "MCP_AUTH_TOKEN": "<paste a long random string>"
      }
    }
  }
}
```

**HTTP client** — the container or `workspace-operator serve --http` is already
running:

```json
{
  "mcpServers": {
    "workspace-operator": {
      "url": "http://127.0.0.1:8765/mcp",
      "headers": { "Authorization": "Bearer put-a-long-random-string-here" }
    }
  }
}
```

Per-client file locations: [docs/IDE_SETUP.md](docs/IDE_SETUP.md) ·
[docs/ru/IDE_SETUP.md](docs/ru/IDE_SETUP.md). Antigravity has its own walkthrough:
[antigravity/README.md](antigravity/README.md).

If the client cannot start the command, check `workspace-operator version` in
the same shell the client uses — IDEs often have a different `PATH`.

## Tool profiles

A profile is a server-side allow-list: tools outside it are neither listed nor
callable. It complements OAuth scopes (what Google allows) and client permissions
(what the agent may do without asking).

| Profile | Tools | Use it for |
|---|---:|---|
| `read-only` | 8 | MCP-safe reads only: exploration, demos, untrusted agents |
| `external` | 21 | default public MCP surface; REST-only tools/actions hidden; requires `google_backend: mcp` |
| `internal` | 38 | full legacy surface: Forms, Postmaster, Script, bulk, REST actions |

`external` is the default for a new installation with `google_backend: mcp`.
`read-only` and `external` refuse to start on `rest`. `internal` is the only
profile that may use `rest`; `full` is accepted as a temporary alias for it.

```yaml
tool_profile: "external"
# Optional, applied on top. Deny wins over allow.
allowed_tools: ["workspace_search", "sheets_read", "read_doc", "gmail_read"]
denied_tools: ["gmail_write", "drive_write"]
```

Environment overrides: `MCP_TOOL_PROFILE`, `MCP_ALLOWED_TOOLS`, `MCP_DENIED_TOOLS`.
`workspace-operator serve --profile internal` picks a profile for one run and wins over
both the config file and `MCP_TOOL_PROFILE`. A blocked call returns a clear
explanation instead of failing silently.

Profiles are the second filter. At startup the server also hides tools whose
Google OAuth scope is missing; see [Scopes and tools](docs/PROFILES.md#scopes-and-tools).

See [choosing a profile](docs/PROFILES.md) and the [2.0 migration guide](docs/MIGRATION_2.0.md).

## Operations

```bash
python -m workspace_operator doctor     # config, token, scopes, API reachability
python -m workspace_operator doctor --offline   # same, without network probes
python -m workspace_operator tools      # catalog (--profile read-only, --json)
python -m workspace_operator serve      # stdio server
```

| Feature | How to use it | What it does |
|---|---|---|
| **Dry run** | `MCP_DRY_RUN=1` or `dry_run: true` | Every non-read-only tool returns a preview instead of executing — safe demos, safe exploration |
| **Audit log** | `MCP_AUDIT_LOG=~/.google/audit.jsonl` | One JSON line per call: tool, profile, status, duration, argument **names** (never values) |
| **Retries** | `MCP_RETRY_ATTEMPTS=3` | Transient Google API errors (429/5xx) are retried with exponential backoff |
| **Doctor** | `python -m workspace_operator doctor` | Checks secrets, token, granted vs configured scopes and API reachability; exits 1 when a critical check fails |
| **Scope routing** | `MCP_SCOPE_ROUTING=1` (default) | Hides tools whose Google scope is missing; `0` disables hiding for debugging |
| **Public sharing** | `MCP_ALLOW_PUBLIC_SHARING=0` (default) | Public links stay blocked unless explicitly enabled |
| **Approval queue** | `workspace-operator approvals list` | Shows pending destructive calls; `approve <id>` / `deny <id>` releases or blocks the exact hashed call; `link <id>` prints the browser page link (it carries a secret the agent never sees); `open <id>` opens that page; `watch` opens pending and new requests in your browser (see below) |
| **Upload guard** | `MCP_UPLOAD_ROOTS=/a,/b` | `drive_write(action="upload")` always refuses OAuth secrets, `.env*`, keys and `~/.google`/`~/.ssh`; the optional allow-list restricts it to chosen folders |

In dry-run the read-only tools still work, so an agent can explore data while every
write is turned into an explicit preview.

### Data lifecycle

```bash
workspace-operator data purge          # dry run: list disposable files
workspace-operator data purge --apply  # remove them
```

It removes expired approvals and staged operations, expired bulk plans, bulk
jobs/results older than `bulk_retention_days` (default 7), and backups older
than `backup_retention_days` (default 7). It never touches Google data. The audit
log stores argument names and metadata, never values.

### Approval in the browser

Set `MCP_APPROVAL_BROWSER_WAIT=45` on the server and run
`workspace-operator approvals watch` on the machine where the page should open — outside
the container, with access to the same approval queue. It also opens requests that were
already pending when it started, so a helper started (or restarted) after the call still
puts the page on screen. A destructive call waits for your decision only while the
helper's heartbeat is fresh; if the helper is missing, the call returns `approval_id` at
once and the link goes to the server log. **Approve** lets the call continue, **Deny**
stops it, and merely opening the page is not consent. The agent never receives the link
or its secret. When Docker published another port, point the helper at it
(`--url http://127.0.0.1:18765`); `workspace-operator doctor` shows both the page and the
helper heartbeat. With `MCP_APPROVAL_BROWSER_WAIT=0` (the default) the call returns
`approval_id` immediately and you decide with `approvals approve` or the page from
`approvals link` / `approvals open`.

Drive moves, uploads, file and message deletions all use `bulk_plan` → `bulk_run`,
so one approval covers the whole list — a single file is just a list of one. The
review page groups items by source folder, offers **show all** and a **CSV**
manifest, and prints a short fingerprint of the plan, so the list you checked is
the one that runs. Deleting a folder shows how many items go to Trash with it.
Shared drives are opt-in with `MCP_BULK_ALLOW_SHARED_DRIVES=1`.
See [Reviewing Drive moves, uploads and deletions](docs/APPROVALS.md#reviewing-drive-moves-and-uploads).

### HTTP transport (localhost first)

```bash
python -m workspace_operator serve --http --port 8765
```

Profiles are exposed as stable paths: `/mcp` (config profile, default `external`),
`/mcp/read` and `/mcp/external` when `google_backend: mcp`. Connect each client to the
surface it needs; the list stays stable for that connection.

* binds `127.0.0.1` by default — not reachable from the network;
* every request needs `Authorization: Bearer <mcp_auth_token>`; extra per-client
  tokens can be listed under `http_tokens` in `config.yaml`, and the audit log
  records the token name as `client`;
* DNS-rebinding protection is on: only expected `Host` headers pass, browser
  origins are denied unless explicitly allowed;
* `GET /healthz` is unauthenticated and returns only version and transport info;
* binding a non-loopback address requires **both** `--allow-network` and
  `--insecure`; loopback names accept any host port (containers, proxies),
  anything else needs an explicit `--allow-host`, so network exposure is always
  deliberate;
* refuses to start over HTTP with a placeholder or short (<24 chars) token;
* the browser approval page needs a per-approval secret and rejects cross-origin
  POSTs (see [docs/APPROVALS.md](docs/APPROVALS.md)).

### Docker

The container speaks **HTTP**. It cannot open a browser, so authorize Google
**on the host first**:

```bash
pip install workspace-operator-mcp   # or use a source checkout
workspace-operator doctor           # browser -> ~/.google/token.json
```

Then use Compose (recommended) or a single `docker run`.

**Compose**

```bash
cp .env.example .env                # set MCP_AUTH_TOKEN and GOOGLE_DIR
docker compose up -d
curl http://127.0.0.1:8765/healthz
```

`docker-compose.yml` mounts `config.docker.yaml`, the Google folder read-write,
and `./data` for the audit log and bulk jobs. The image itself binds `127.0.0.1`;
Compose adds `--allow-network --insecure` and publishes the port on the host
loopback only. With a plain `docker run`, append
`--http --host 0.0.0.0 --allow-network --insecure` to the command **and** keep the
`-p 127.0.0.1:8765:8765` mapping (otherwise the container is exposed without TLS).
Uploads inside the container are limited to `/home/app/data/upload`. The shipped
`config.docker.yaml` defaults to `external` + `google_backend: mcp`; put
`MCP_TOOL_PROFILE=internal` in `.env` only for your own legacy deployment.
surface without editing the tracked config — Compose passes the variable through.

**docker run — Linux/macOS**

```bash
docker run -d --name workspace-operator --restart unless-stopped \
  -p 127.0.0.1:8765:8765 \
  -v "$HOME/.google:/home/app/.google" \
  -v "$PWD/config.docker.yaml:/app/config.yaml:ro" \
  -v "$PWD/data:/home/app/data" \
  -e MCP_AUTH_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')" \
  ghcr.io/artoxem/workspace-operator:latest \
  --http --host 0.0.0.0 --port 8765 --allow-network --insecure
```

**docker run — Windows PowerShell**

```powershell
$token = python -c "import secrets; print(secrets.token_urlsafe(32))"
docker run -d --name workspace-operator --restart unless-stopped `
  -p 127.0.0.1:8765:8765 `
  -v "${env:USERPROFILE}\.google:/home/app/.google" `
  -v "${PWD}\config.docker.yaml:/app/config.yaml:ro" `
  -v "${PWD}\data:/home/app/data" `
  -e MCP_AUTH_TOKEN=$token `
  ghcr.io/artoxem/workspace-operator:latest `
  --http --host 0.0.0.0 --port 8765 --allow-network --insecure
```

Point the HTTP client at `http://127.0.0.1:8765/mcp` with
`Authorization: Bearer <token>`. The Google folder is mounted read-write on
purpose: the server refreshes `token.json` in place.

![Healthy container and the public health endpoint](docs/images/docker-health.png)

*`docker compose ps` reports healthy and `/healthz` returns the running version.*

**stdio clients that only speak stdio** can still use the image — the entrypoint
takes the same arguments as the CLI:

```bash
docker run -i --rm \
  -v "$HOME/.google:/home/app/.google" \
  --entrypoint python \
  ghcr.io/artoxem/workspace-operator:latest -m workspace_operator serve
```

Something not working? See [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Tool catalog

38 consolidated tools. The default `external` profile exposes 21 MCP-compatible tools; `internal` adds Forms, Postmaster, Script, bulk and REST-only actions.

Call a consolidated tool with an `action`, for example `drive_read(action="metadata", file_id=...)` or `sheets_write(action="append", spreadsheet_id=..., range=..., values=...)`.

| Tool | Safety | Actions | What it does |
|---|---|---|---|
| `workspace_search` | read | - | Search Drive, Gmail and Calendar in one call. |
| `drive_search` | read | - | Search Drive with full query syntax (replaces find_files and drive_search_advanced). |
| `digest` | read | - | Summarise Gmail, Calendar and Drive for the last N hours. |
| `compare_tables` | read | - | Diff two sheet ranges by a key column. |
| `drive_read` | read | metadata, export, list_permissions | Read Drive metadata, permissions and exported files. |
| `drive_write` | write | create_folder, copy, rename, upload, share, restore | Create, copy, rename, upload and share Drive files; upload needs approval. `restore` is internal REST only. Use `bulk_plan` and `bulk_run` for moves. |
| `drive_permissions` | destructive | remove, revoke_public | Remove access from a Drive file. Permission removal is internal REST only; use the Drive UI in MCP mode. |
| `read_doc` | read | - | Read the contents of a Google Doc. |
| `docs_write` | write | create, append, insert_image | Create and extend Google Docs. |
| `docs_edit` | destructive | replace, format | Replace or format text in a Google Doc, with a preview. |
| `sheets_read` | read | meta, read, export_csv | Read sheet metadata, values and CSV exports. |
| `sheets_write` | write | create_spreadsheet, add_sheet, update, append, clear, find_replace | Create spreadsheets and write values. |
| `sheets_format` | write | format, borders, conditional, validation, protect | Format ranges, borders, conditional rules, validation and protection. |
| `sheets_structure` | write | insert_rows, insert_columns, merge, sort, named_range, filter_view | Insert, merge, sort and organise sheet ranges. |
| `sheets_delete` | destructive | delete_rows, delete_columns, delete_sheet | Delete rows, columns or a sheet (requires confirm). |
| `sheets_data` | write | chart, pivot | Charts and pivot tables. |
| `gmail_read` | read | profile, list, read, thread, attachment, search, labels, filters | Read Gmail messages, threads, attachments, labels and filters. |
| `gmail_write` | write | send, reply, send_with_attachments, draft_create, draft_update, draft_send, draft_list | Send, reply and draft Gmail messages. Archive through `bulk_plan`. |
| `gmail_settings` | write | label_create, label_apply, filter_create | Manage Gmail labels and filters. |
| `gmail_delete` | destructive | draft | Delete a draft. Messages go through `bulk_plan` → `bulk_run`. |
| `calendar_read` | read | events, calendars | Read events and calendars. |
| `calendar_write` | write | meeting, update, move, respond, color | Create, update, move, answer and colour events. |
| `calendar_delete` | destructive | - | Delete an event (requires confirm). |
| `tasks_read` | read | lists, list | Read task lists and tasks. |
| `tasks_write` | write | create, complete | Create and complete tasks. |
| `forms_read` | read | get, responses | Read forms and responses. |
| `forms_write` | write | create, add_questions | Create forms and add questions. |
| `postmaster_read` | read | domains, traffic | Read Postmaster domains and traffic statistics. |
| `script_read` | read | content, deployments | Read Apps Script content and deployments. |
| `script_write` | write | create_project, prepare, execute, cancel, restore, create_deployment, update_deployment | Prepare, execute, restore and deploy Apps Script changes. |
| `script_run` | destructive | - | Run an Apps Script API function (arbitrary code; confirm required). |
| `bulk_plan` | read | - | Resolve a selector into a dry-run bulk plan. |
| `bulk_run` | destructive | - | Execute a reviewed bulk plan as a background job. |
| `bulk_status` | read | - | Read progress for a bulk job. |
| `bulk_result` | read | - | Read one page of bulk job results. |
| `bulk_list` | read | - | List recent bulk jobs. |
| `bulk_cancel` | write | - | Request cancellation of a running bulk job. |
| `bulk_undo` | destructive | - | Undo a completed bulk rename or trash job. |

### Google MCP backend: current gaps

With `google_backend: mcp`, Drive create/copy/rename/share/trash/upload/export use Google Workspace MCP. A few operations have no matching Google MCP tool and are intentionally unavailable in this backend: restoring a file from Trash, deleting or revoking a Drive permission, and converting an upload to Google Docs/Sheets. The tool returns an explicit error; use the Drive UI or an eligible internal REST deployment instead. MCP uploads are sent as base64 and capped at 20 MiB per file.

Docs creation/append/replace/format/image/table writes and Tasks create/complete also use Google MCP in this backend. Sheets write operations and Gmail profile/list/search, reply-all drafts and drafts/send/reply/labels/filters use Google MCP too. Still unsupported in the public MCP surface: Calendar event moves, Gmail draft deletion, Gmail attachment download, Forms, Apps Script, Postmaster and bulk operations. They are available only in the explicit `internal` deployment.

### Resources

| URI | Attaches |
|---|---|
| `gdrive://recent` | 20 most recently modified Drive files |
| `gmail://inbox` | Recent unread inbox messages |
| `gcalendar://upcoming` | Events for the next 7 days |
| `gdrive://file/{file_id}` | Metadata for one file |
| `gsheets://{spreadsheet_id}/{range}` | A sheet range as a table |
| `gdocs://{document_id}` | Full document text, tables included |

### Prompts

| Prompt | What it does |
|---|---|
| `summarize_inbox` | Fetch recent mail → ready for a summary |
| `analyze_spreadsheet` | Read a range → ready for analysis |
| `plan_week` | Load calendar events → ready for planning |
| `search_drive` | Search files → ready for organisation advice |
| `weekly_review` | Last N days of mail, files and agenda → weekly summary |
| `inbox_triage` | Gmail slice → urgent / waiting / informational / archive |
| `compare_brief` | Two ranges → reconciliation report |


## Safety by default

| Guard | Applies to |
|---|---|
| `confirm=true` + human approval | `drive_permissions`, `docs_edit`, `sheets_delete`, `gmail_delete`, `calendar_delete`, `calendar_delete`, `script_run`, `bulk_run`, `bulk_undo` — a human approves the exact call: in the client's elicitation dialog when it supports one, otherwise in the CLI or on the browser page. The agent's result carries no commands and no link; it retries with the one-time `approval_id`. With `MCP_APPROVAL_BROWSER_WAIT` the call waits for the browser click instead of returning immediately |
| `dry_run` / preview | `bulk_plan`, `sheets_write.find_replace`, `gmail_settings.label_apply` |
| Draft mode by default | `gmail_write.send`, `gmail_write.reply`, `gmail_write.send_with_attachments` |
| Public sharing | disabled unless `allow_public_sharing=true` **and** `allow_public=true` |
| No permanent file delete | Drive tools only move to Trash; `drive_empty_trash` and `drive_transfer_ownership` are not exposed |
| Staged Apps Script | `script_write.prepare` → `script_write.execute` (backup first) |
| Scope routing | tools whose Google scope is missing are hidden at startup |
| Tool annotations | every tool carries `readOnlyHint` / `destructiveHint` |
| Profiles | `external` (default), `read-only`, `internal` + allow/deny lists |

> ⚠️ An agent can reach everything your OAuth token can. Use read-only scopes and the
> `read-only` profile for sensitive accounts — [docs/SECURITY.md](docs/SECURITY.md).

## How it works

```
server.py                    builds the MCP server and registers the request handlers
workspace_operator/
├─ toolset/                  typed catalog, action router, scope/profile surface
│  ├─ models.py              ToolSpec / ActionSpec / Safety / Surface
│  ├─ catalog.py             38 consolidated tools and action → handler map
│  ├─ surface.py             profile + scope filtering
│  ├─ routing.py             action validation and confirm gate
│  └─ scopes.py              granted Google scopes from the token file
├─ definitions/              tool and prompt definitions as data: one JSON per domain,
│                            order.json (the order of tools/list), prompts.json
├─ tool_router.py            tools/call pipeline: resolve → validate → dry-run → approve → run
├─ prompts.py                prompt messages built from live Gmail/Calendar/Drive/Sheets data
├─ resources.py              read-only resources (Drive, Gmail, Calendar, Sheets, Docs)
├─ dispatch.py               routing table: handler name → function + argument mapping
├─ profiles.py               read-only / external / internal
├─ config.py                 config file + environment overrides
├─ auth.py                   OAuth 2.0 credentials; token refresh under a file lock
├─ secure_files.py           owner-only atomic writes, file lock, protected paths
├─ approvals.py              human approval queue (per-approval secret, one-time ids)
├─ http_transport.py         Streamable HTTP: bearer auth, DNS-rebinding guard, approval pages
├─ bulk/                     plan → job engine: selector, store, run/cancel/undo
├─ text.py                   entity/whitespace normalisation, timestamps, error hints
├─ operations.py             staged-operation store for Apps Script
├─ security.py               token and email checks
├─ runtime.py                retries, audit log, dry-run helpers
├─ cli.py                    doctor / tools / approvals / serve
└─ handlers/                 Google API implementations used by the catalog
tests/                       unit, surface and in-memory MCP checks
antigravity/                 ready-to-paste mcp_config.json
skills/google-workspace/     Agent Skill: when to use which tool
```

Design rules:

* the catalog is the single source of truth for names, actions, scopes and docs;
* every action maps to exactly one handler and is validated before dispatch;
* tool schemas (`definitions/*.json`) and the handler table (`dispatch.py`) are data;
  `tests/test_definitions.py` and `tests/test_handler_dispatch.py` pin what clients see
  and what each of the 104 handlers receives, including defaults;
* the call path, prompts and resources are pinned branch by branch
  (`tests/test_call_tool_branches.py`, `tests/test_resources_prompts.py`) against snapshots
  taken before they were split out of `server.py`;
* destructive actions require a human `approval_id` (and are still confirm-gated);
* no tool permanently deletes a Drive file; Trash is the boundary;
* server-side profiles and scope routing keep the exposed surface small.

## Adding a tool or action

A handler is reachable through four places that must agree; the tests tell you which
one you forgot:

1. the handler function in `workspace_operator/handlers/` (add it to `handlers/__init__.py`);
2. its schema in `workspace_operator/definitions/<domain>.json` (`name`, `description`,
   `input_schema`, `safety`: `read` / `write` / `destructive`) and its name in `order.json`;
3. its route in `workspace_operator/dispatch.py` (`P("key", default=...)` per argument) and
   the import in `server.py`;
4. its action in `workspace_operator/toolset/catalog.py` (scopes, confirm), then the tool
   tables in `README.md`, `README.ru.md` and `docs/TOOLS_REFERENCE.md` (en/ru).

Regenerate the golden snapshots only for an intentional change:
`UPDATE_GOLDEN=1 python -m pytest tests/test_handler_dispatch.py`. JSON files must be listed
in `[tool.setuptools.package-data]` (already covered for `definitions/`), or the wheel
ships without them.

## Testing

```bash
pip install -e ".[dev]"
python -m pytest                       # 556 unit and in-memory MCP tests (coverage via --cov)
python -m ruff check workspace_operator tests
python -m mypy
```

The suite covers the catalog, action router, profiles, scope filtering, HTTP
security decisions, approvals, file/secret safety, handlers and documentation sync.
GitHub Actions (`.github/workflows/ci.yml`) runs pytest on Linux and Windows
(Python 3.10, 3.12, 3.13), ruff, mypy, bandit and a dependency audit; the PyPI and
Docker publish workflows depend on it. Live Google calls are not part of CI; use
`/mcp/full` with a test document when you want a manual smoke.

## Documentation

### 🇬🇧 English
| Document | Description |
|---|---|
| [AUTH_SETUP.md](docs/AUTH_SETUP.md) | Google OAuth setup, step by step |
| [TOOLS_REFERENCE.md](docs/TOOLS_REFERENCE.md) | Every tool, resource and prompt |
| [SECURITY.md](docs/SECURITY.md) | Scopes, profiles, safety model |
| [IDE_SETUP.md](docs/IDE_SETUP.md) | Antigravity, Cursor, Windsurf, VS Code |
| [TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Symptom → cause → fix, including Docker |
| [PROFILES.md](docs/PROFILES.md) | Choosing read-only/external/internal |
| [MIGRATION_2.0.md](docs/MIGRATION_2.0.md) | 1.x → 2.0 mapping |
| [APPROVALS.md](docs/APPROVALS.md) | Human approval flow for destructive calls |
| [LEARN.md](LEARN.md) | How this server was built |
| [VERSIONS.md](docs/VERSIONS.md) | Version history and release summary |

### 🇷🇺 На русском
| Документ | Описание |
|---|---|
| [AUTH_SETUP.md](docs/ru/AUTH_SETUP.md) | Пошаговая настройка OAuth |
| [TOOLS_REFERENCE.md](docs/ru/TOOLS_REFERENCE.md) | Справочник инструментов |
| [SECURITY.md](docs/ru/SECURITY.md) | Скоупы, профили, модель безопасности |
| [IDE_SETUP.md](docs/ru/IDE_SETUP.md) | Antigravity, Cursor, Windsurf, VS Code |
| [TROUBLESHOOTING.md](docs/ru/TROUBLESHOOTING.md) | Симптом → причина → решение |
| [PROFILES.md](docs/ru/PROFILES.md) | Выбор read-only/external/internal |
| [MIGRATION_2.0.md](docs/ru/MIGRATION_2.0.md) | Переход с 1.x на 2.0 |
| [VERSIONS.md](docs/VERSIONS.md) | История версий и сводка релизов |

## Limitations

Knowing the edges is part of the contract:

- **Drive**: deleting means "move to Trash"; there is no permanent-delete or
  ownership-transfer tool.
- **Sheets**: tabs, rows, columns, merges, sorting, pivot tables, validation,
  protection and borders are handled; charts cover the basic types.
- **Docs**: text styling works on matched text; no template-fill tool is exposed.
- **Slides and Drive comments** were removed in 2.0; see the migration guide.
- **One account per server**: a single OAuth token, no multi-tenant mode.

## Roadmap

- [x] Cross-product search, tool profiles
- [x] Files, Apps Script execution
- [x] Sheet formatting
- [x] Gmail threads, attachments, replies
- [x] Calendar update/delete/respond
- [x] `digest` and `compare_tables`
- [x] Optional HTTP transport (Streamable HTTP, stateless, localhost-first)
- [x] 2.0 consolidated surface, scope routing; 2.11 three-profile model

## Responsibility

You are responsible for what the agent does with your account. Read
[docs/SECURITY.md](docs/SECURITY.md), start with `read-only`, keep backups on.

---

<div align="center">

MIT licensed · built on the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)

</div>
