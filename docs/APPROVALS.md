# Human approval for destructive actions

Workspace Operator keeps destructive tools available to the agent, but the
server does not execute them until a human approves the exact call.

This is a server-side gate, not a request in the prompt. The agent can still ask
to delete something; it cannot approve its own request.

## Flow

1. The agent calls a destructive tool, for example:

   ```json
   {"name": "calendar_delete", "arguments": {"event_id": "..."}}
   ```

   Files and messages are different: they are deleted through a bulk plan, so
   the review can list everything at once.

   ```json
   {"name": "bulk_run", "arguments": {"plan_id": "bp_…", "confirm": true}}
   ```

2. If the client supports MCP elicitation, the server asks the human in the
client UI: **Approve this action?** Accepting runs it once; declining cancels it.

   If the client does not support elicitation, the server does **not** touch
   Drive and returns a normal tool result with an `approval_id`:

   ```text
   ⚠️ APPROVAL REQUIRED — the action has NOT run.
   {"status": "approval_required", "approval_id": "apr_…", ...}
   ```

3. The operator decides outside the chat, in the CLI or on the browser page (see
   below). The tool result that reaches the agent carries no commands and no
   link, so the agent cannot release the call by itself.

   ```bash
   workspace-operator approvals list
   workspace-operator approvals show apr_…
   workspace-operator approvals approve apr_…
   # or deny
   workspace-operator approvals deny apr_…
   ```

4. The agent retries the **same** call with the id:

   ```json
   {"name": "bulk_run", "arguments": {
     "plan_id": "bp_…",
     "confirm": true,
     "approval_id": "apr_…"
   }}
   ```

5. The server verifies and consumes the approval, then executes the action once.

A successful result is returned as a normal tool result. Pending, denied,
expired, reused or mismatched approval is also returned as a normal result with
instructions — the MCP session does not crash. The decision link is written to the
server log (the operator's console), never into a tool result.

## Binding and expiry

An approval is bound to:

- the tool name;
- the `action` (for consolidated tools);
- a SHA-256 hash of all arguments except `approval_id` and `confirm`;
- an expiry time (default 15 minutes, `approval_ttl`).

Changing the file id, plan id, range or any other argument invalidates the
approval. Approvals are one-time: after execution the id cannot be reused.
`confirm=true` is still accepted as an intent flag, but it is not sufficient by
itself; the human approval is what releases the action.

## CLI

```bash
workspace-operator approvals list          # pending requests
workspace-operator approvals show apr_…    # details for one request
workspace-operator approvals link apr_…    # browser link (contains a secret)
workspace-operator approvals open apr_…    # open that page in the default browser
workspace-operator approvals approve apr_… # allow exactly this call
workspace-operator approvals deny apr_…    # block it
```

The approval store is `~/.google/approvals` by default: the same folder as the
token. The CLI finds it from any working directory, and the container gets the
same folder through the credentials mount, so the host CLI and the container
see the same requests:

```bash
workspace-operator approvals list
```

Or run it inside the container:

```bash
docker compose exec workspace-operator workspace-operator approvals list
```

## Configuration

```yaml
# approval_dir: "~/.google/approvals"  # optional; this is the default
approval_ttl: 900               # seconds a request stays decidable
approval_url: "http://127.0.0.1:8765"  # browser page base; the published port in Docker
approval_helper_heartbeat: false  # true in the Docker config: trust `approvals watch`
```

Environment: `MCP_APPROVAL_DIR`, `MCP_APPROVAL_TTL`, `MCP_APPROVAL_URL`,
`MCP_APPROVAL_HELPER_HEARTBEAT`. Set `approval_dir` only to move the queue, and use
an absolute path: a relative one is resolved from the current folder.

The reviewed plan outlives the approval on purpose: `bulk.plan_ttl` is 1800 seconds
while `approval_ttl` is 900. A click that arrives at minute fourteen still has a
live plan, so the approved call does not fail with `plan expired` and burn the
one-time approval.

## Open new requests automatically

For HTTP, set `MCP_APPROVAL_BROWSER_WAIT=45` on the server (in `.env` for Docker
Compose) and leave `approval_helper_heartbeat` on — the Docker config already does.
On the operator's desktop, **outside the container**, run
`workspace-operator approvals watch` and leave it running:

- it opens **every pending request it has not shown yet**, including requests that
  appeared while it was down or while the operator was away; the queue TTL bounds
  how far back that goes. `--no-catch-up` restores the old "only new" behaviour;
- it refreshes a heartbeat file every couple of seconds. While the heartbeat is
  fresh the server waits up to `MCP_APPROVAL_BROWSER_WAIT` seconds for a click.
  Without a fresh heartbeat the call returns at once with the `approval_id` and
  the link goes to the server log, so a missing or crashed helper never blocks an
  agent for the whole wait;
- it probes `{approval_url}/healthz` before watching and refuses to start with an
  actionable message when the page is not there. A Docker port that moved away
  from 8765 is the usual cause: pass `--url http://127.0.0.1:<published port>` or
  set `MCP_APPROVAL_URL`. `--no-check` skips the probe;
- it fingerprints its own Python sources and replaces itself with a fresh process
  when the code is updated. A long-running helper therefore does not keep old
  approval logic after a pull or rebuild; the opened-request state is preserved;
- `--print` prints the links instead of opening a browser (headless hosts) and
  `--once` processes the queue once, for a cron job.

It must have access to the same queue as the server. Approve resumes a waiting call
and Deny stops it. If the wait has elapsed, tell the agent your decision after
clicking. The automatic browser link is not sent to the MCP client and not written
to the server log while a helper heartbeat is fresh.

## Reviewing Drive moves and uploads

- **Move**: call `bulk_plan` with `domain=drive`, `action=move`, `selector.ids`
  (one or more file IDs), and `options.target_folder_id`. Review the plan and call
  `bulk_run` with its ID. The browser shows the destination and **every file**
  with its original folder(s). There is no direct single-file move action.
- **Upload**: use `drive_write` with `action=upload` and `local_path`. The review
  shows the local source, upload name, output type, size and destination (My Drive
  root unless a parent is specified). The server checks the approved bytes again
  before sending them. The limit is 100 MiB per file.
- Use the browser page or `workspace-operator approvals show <id>` to see the
  full review: the agent sees only a compact summary. Review these operations
  outside the MCP elicitation dialog. If the server stopped waiting, retry only
  after the operator decides. Changed data may require a fresh approval.
- The page is a compact terminal-style card: a summary line, then one collapsible
  group per source folder with a count and total size. Each group previews ten
  names; **show all N files** opens the paginated full list (100 per page). File
  IDs are not shown on the page — **download CSV** writes the complete manifest
  (name, id, source folders, destination, size, type). The short fingerprint on
  the page and in the CSV identify the exact review that will run.
- Shared drive access is opt-in with `MCP_BULK_ALLOW_SHARED_DRIVES=1`. Moves stay
  within My Drive or within a single shared drive and require the applicable
  permissions. Cross-drive and folder-tree moves are not supported. To reverse a
  move, use `previous_parents` from `bulk_result` to create fresh reviewed plans.

## Browser page

The browser page is optional and requires the HTTP transport. Each approval has
a random **secret** stored only in the approval record, and only its hash is kept
on disk. The agent never sees the secret: the tool result carries the
`approval_id` and no link. The human obtains the link locally:

```bash
workspace-operator approvals link apr_…
# http://127.0.0.1:8765/approvals/apr_…?k=<secret>
workspace-operator approvals open apr_…    # same link, opened in the default browser
```

The page and the Approve/Deny POST both require the secret (constant-time
comparison). POSTs are additionally rejected when the `Origin` header does not
match the `Host` (CSRF), and pages are served with `no-store`,
`Referrer-Policy: no-referrer`, a restrictive CSP and `X-Frame-Options: DENY`.
Unknown ids and wrong secrets get the same 404 answer. After approving, return
to the chat and tell the agent to retry with the `approval_id`.

Without the secret, an agent that knows the `approval_id` and the server URL
cannot approve its own request over HTTP. Do not expose the HTTP server to an
untrusted network without a TLS proxy: the secret travels in the URL.

## Reviewing deletions

Deleting a Drive item or an email now shows what is about to go to Trash:

- **Drive**: the item name, its type and size, and the folder it sits in. For a
  folder it also lists how many items are inside and previews a few names, so
  trashing a folder is not a blind action: everything inside goes with it.
- **Gmail**: the subject, sender and opening words of the message for the first
  five matches (raise `sample` in `bulk_plan` for up to 20). **show all N
  messages** lists every message in the plan — beyond the preview, by message
  id — and **download CSV** exports every id, so a 28-message deletion accounts
  for all 28.
- A file that is already in Trash, or cannot be read, is refused before an
  approval is created — the request fails closed instead of asking you to approve
  something it cannot describe.

## What is gated

`confirm=true` + human approval applies to:

`drive_permissions`, `docs_edit`, `sheets_delete`, `gmail_delete` (draft),
`calendar_delete`, `script_run`, `bulk_run`, `bulk_undo`.
`drive_write` → `upload` also requires human approval; `confirm=true` is not necessary.

Reads, ordinary writes, drafts and `dry_run` previews do not require approval.
`bulk_plan` is always a dry run; the approval is requested when `bulk_run`
executes the reviewed plan.

## Threat model

Approval protects against an agent acting alone through MCP. It does not protect
against an agent that can run arbitrary local commands or read the approval
directory (`~/.google/approvals/*.json` holds the secrets) outside MCP, nor against
a human who approves a call without reading its summary. Keep the approval
directory local, run the CLI as the same user as the server, and do not expose
the MCP endpoint to untrusted users.
