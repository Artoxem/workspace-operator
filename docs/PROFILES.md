# Choosing a profile

Workspace Operator exposes 38 consolidated tools. A profile is the server-side
allow-list: tools outside it are not listed and cannot be called. It is applied
before OAuth-scope routing and before client-side permissions.

There are exactly three profiles.

| Profile | Tools | Backend | Use it for |
|---|---:|---|---|
| `read-only` | 8 | `mcp` only | exploration, demos, shared machines, untrusted agents |
| `external` | 21 | `mcp` only | the public MCP surface; **default for new installations** |
| `internal` | 38 | `mcp` or `rest` | your own organisation, legacy REST actions, Forms, Postmaster, Script, bulk |

## Backend is a separate setting

`google_backend` decides how the server reaches Google:

| Backend | What it means |
|---|---|
| `mcp` | every migrated operation uses Google Workspace MCP; no silent REST fallback |
| `rest` | internal legacy Google API calls |

The default for a new installation is `tool_profile: external` plus
`google_backend: mcp`. `external` and `read-only` refuse to start on
`google_backend: rest`. Only `internal` may use `rest` (or `mcp` where a
tool is migrated, with its remaining legacy actions on REST).

## What the profiles include

`read-only` is a subset of the external surface and contains only reads:
`drive_search`, `drive_read`, `compare_tables`, `read_doc`, `sheets_read`,
`gmail_read`, `calendar_read` and `tasks_read`. Gmail attachment download is
hidden because Google MCP exposes metadata only.

`external` is the public MCP surface. It hides Forms, Apps Script, Postmaster,
bulk, `drive_permissions`, `gmail_delete`, the REST-only discovery tools
`workspace_search`/`digest`, and REST-only actions from
`gmail_read`, `drive_write` and `calendar_write`. It uses Google MCP only and
is available at `/mcp/external` over HTTP.

`internal` is the full 38-tool surface: bulk operations, Forms, Apps Script,
Postmaster, permission changes and every legacy REST action. It is intended only
for your own deployment and is not exposed as a profile endpoint.

## Configure

```yaml
# Public / external use
tool_profile: "external"
google_backend: "mcp"
```

```yaml
# Read-only client
tool_profile: "read-only"
google_backend: "mcp"
```

```yaml
# Own organisation / legacy features
tool_profile: "internal"
google_backend: "rest"
```

The profile can also be selected per run with
`workspace-operator serve --profile external` or through
`MCP_TOOL_PROFILE`. A per-run profile wins over the file and the environment.

Optional allow/deny lists apply on top of the profile; deny wins:

```yaml
tool_profile: "external"
allowed_tools: ["drive_read", "drive_search", "gmail_read", "calendar_read"]
denied_tools: ["gmail_write", "drive_write"]
```

## HTTP endpoints

| URL | Profile |
|---|---|
| `/mcp` | the configured profile (default `external`) |
| `/mcp/read` | `read-only` |
| `/mcp/external` | `external`, only when `google_backend: mcp` |

All endpoints share the same bearer token and audit log.

## Scopes and tools

After the profile filter, scope routing hides tools whose Google OAuth scope is
missing. Set `MCP_SCOPE_ROUTING=0` only for debugging. A missing scope is not a
permission bypass: Google still rejects the call.

## Migration from 2.10 and older

`core`, `read-write` and `full` no longer describe the product:

- `full` is accepted as a temporary alias for `internal`;
- `core` and `read-write` raise a configuration error;

choose `external` for the public surface, `read-only` for reads, or
`internal` for legacy work.
