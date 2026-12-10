# How Workspace Operator compares

As of December 2026. Check the vendor documentation before relying on this table.

Workspace Operator is a local MCP server for Google Workspace: 38 consolidated
tools, 21 of them in the default `external` profile, staged writes, and a choice
of stdio or Streamable HTTP transport. The comparison below is against the
official remote Google Workspace MCP server, which Google hosts and which is
currently in Developer Preview.

The table covers eight aspects: transport, availability, data path, Apps Script,
local files, Sheets formatting, Gmail threads and server-side tool profiles. It
is a guide to which server fits which kind of task, not a benchmark. The
Workspace Operator column follows this project's README and docs; the
official-server column follows the README's description of the vendor's preview
and may change.

| Aspect | Google Workspace MCP (remote) | Workspace Operator |
|---|---|---|
| Transport | Streamable HTTP, hosted by Google | stdio + Streamable HTTP, local or in Docker |
| Availability | Developer Preview | public, MIT |
| Data path | Google's MCP endpoint | your machine, your OAuth client |
| Apps Script | — | create, read, stage, execute, cancel, restore, run a function |
| Local files | — | upload, export to pdf/docx/xlsx/csv |
| Sheets formatting | — | bold, colours, number formats, widths, freeze |
| Gmail threads | individual messages | threads, attachments, in-thread replies |
| Server-side tool profiles | IAM / admin allow-list | read-only / external / internal plus allow/deny |

The official remote server is the right default for "ask my mail a question".
When the task is a read — find a message, check a calendar, search Drive — a
Google-hosted endpoint saves you from running and updating anything locally, and
its IAM or administrator allow-list covers who may use it. Reach for it when the
work starts and ends with reading.

Workspace Operator is for "change the workspace and be able to roll it back".
Its writes are reviewed and reversible: bulk Drive and Gmail operations go
through `bulk_plan` → `bulk_run`, `bulk_undo` reverses a completed rename or
trash job, Apps Script edits are staged with a backup before execute, and a
server-side profile can hide every write from an agent that should not have one.
The server runs on your machine and authorizes its Google calls with your own
OAuth client — the data path the table calls "your machine, your OAuth client".

## Notes

- A dash (—) means the README lists no equivalent capability for that server.
- Workspace Operator facts come from this project's `README.md`,
  `docs/PROFILES.md` and `docs/TOOLS_REFERENCE.md`; the official-server column is
  the README's description of the vendor's Developer Preview and is not
  independently verified here.

## Further reading

- [Model Context Protocol](https://modelcontextprotocol.io) — the specification
  both servers implement.
- [Workspace Operator on GitHub](https://github.com/Artoxem/workspace-operator) —
  source code, tool catalog and setup documentation.
