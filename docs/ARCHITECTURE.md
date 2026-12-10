# Architecture

Workspace Operator is one MCP server that exposes Google Workspace through a compact,
action-based tool surface. `server.py` builds the MCP `Server`, registers the
`tools/list`, `tools/call`, resources and prompts handlers, and every Google API call is
a plain function in `workspace_operator/handlers/`. The server itself knows nothing about
a particular account, spreadsheet or document: tools take identifiers and arguments.

## The `tools/call` path

Every call goes through one object, `ToolRouter` in `workspace_operator/tool_router.py`.
Each step either returns a finished result (an early exit) or hands the call on:

1. **Resolve the name** — `ToolRouter._find_spec` maps the requested name to a `ToolSpec`
   of the active profile surface, follows legacy aliases, and rejects removed names with a
   pointer to their replacement.
2. **Validate against the catalog** — `toolset/routing.py::resolve_call` requires an
   existing `action` with its required arguments, keeps direct tools on their own schema,
   and applies the `confirm` gate. A rejected call never reaches a handler.
3. **Dry run** — with `dry_run: true` / `MCP_DRY_RUN=1`, every non-read tool returns
   `DRY RUN: '<name>' was not executed` and the call stops there.
4. **Preview** — `review.prepare_review` reads the metadata of the target before any
   approval (a bulk plan is loaded and hashed, an upload is prepared) so the human sees
   what will change.
5. **Human approval** — `approvals.py` asks for approval in the client's elicitation
   dialog when the client supports it; otherwise it issues an `approval_id` bound to the
   exact tool, action and arguments. The id is one-time and is consumed before execution.
6. **Dispatch and execute** — `dispatch.build_handlers` looks the handler function up by
   name in `server.py`, calls it in a worker thread with the configured retries, converts
   the result to MCP content (binary results become embedded resources), and writes the
   audit record.

`tests/test_call_tool_branches.py` pins every branch of this path, including the order of
the checks and of the audit records.

## Where things live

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

The package holds 38 tools (24 consolidated, 14 direct) from 103 legacy definitions
(11 domain files + `order.json`); `dispatch.py` has 101 routes and `handlers/` 32 modules.

## Design rules

* the catalog (`toolset/catalog.py`) is the single source of truth for names, actions,
  scopes and documentation; `tools/list` is generated from it, never hand-written;
* every action maps to exactly one handler and is validated before dispatch;
* tool schemas (`definitions/*.json`) and the handler table (`dispatch.py`) are data:
  `tests/test_definitions.py` and `tests/test_handler_dispatch.py` pin what clients see and
  what each of the 101 handlers receives, including defaults and `or {}` fallbacks;
* the call path, prompts and resources are pinned branch by branch
  (`tests/test_call_tool_branches.py`, `tests/test_resources_prompts.py`) against snapshots
  taken before they were split out of `server.py`;
* destructive actions require a human `approval_id` and are still confirm-gated; the
  agent's result never carries a link or a command that would release its own call;
* no tool permanently deletes a Drive file: Trash is the boundary, and Drive moves and
  deletions go through the reviewed `bulk_plan` → `bulk_run` → `bulk_undo` path; uploads
  get the same prepared review before they run;
* server-side profiles and scope routing keep the exposed surface small: `read-only`
  exposes 8 tools, `external` 21, `internal` all 38.

## Adding a tool or action

A handler is reachable through four places that must agree; the tests tell you which one
you forgot:

1. the handler function in `workspace_operator/handlers/`, re-exported by
   `handlers/__init__.py`;
2. its schema in `workspace_operator/definitions/<domain>.json` (`name`, `description`,
   `input_schema`, `safety`: `read` / `write` / `destructive`) and its name in
   `order.json`;
3. its route in `workspace_operator/dispatch.py` (`P("key", default=...)` per argument);
4. its action in `workspace_operator/toolset/catalog.py` (scopes, `confirm`, `approval`).

Then update the surface documentation: [docs/TOOLS_REFERENCE.md](TOOLS_REFERENCE.md) and
`docs/ru/TOOLS_REFERENCE.md`, plus the tool tables in [README.md](../README.md) and
`README.ru.md`. Regenerate the golden snapshots only for an intentional change:
`UPDATE_GOLDEN=1 python -m pytest tests/test_handler_dispatch.py` (and
`tests/test_definitions.py` when a definition changed). JSON files ship only when they are
listed in `[tool.setuptools.package-data]`; `definitions/*.json` is already covered, and
`tests/test_definitions.py` fails if that entry disappears.

## Tests that pin the architecture

| Test | Pins |
|---|---|
| [test_call_tool_branches.py](../tests/test_call_tool_branches.py) | every branch of the `tools/call` path |
| [test_resources_prompts.py](../tests/test_resources_prompts.py) | resource and prompt payloads |
| [test_definitions.py](../tests/test_definitions.py) | definitions JSON, `order.json`, packaging |
| [test_handler_dispatch.py](../tests/test_handler_dispatch.py) | handler reachability and the exact arguments each handler receives |
| [test_docs.py](../tests/test_docs.py) | counts, tool/prompt tables and relative links in the docs |

## Further reading

- [docs/TOOLS_REFERENCE.md](TOOLS_REFERENCE.md) — every tool, action, resource and prompt
- [docs/SECURITY.md](SECURITY.md) — scopes, profiles and the HTTP transport
- [docs/APPROVALS.md](APPROVALS.md) — the human approval flow
- [LEARN.md](../LEARN.md) — a narrative tour of how the server was built
- [CONTRIBUTING.md](../CONTRIBUTING.md) — development setup, tests and pull requests
