# Human approval for risky actions

Workspace Operator uses risk-based approvals: destructive tools and a small
set of flagged high-impact actions wait for a human, while ordinary reversible
writes, drafts, previews and undo runs do not nag the operator.

This is a server-side gate, not a request in the prompt. The agent can still ask
to delete something; it cannot approve its own request.

## Flow

1. The agent calls a gated tool, for example:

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
   link, so the agent cannot release the call by itself. The server log now
   names the request and tells the operator to use `approvals open <id>`;
   secrets are not written to logs.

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
instructions — the MCP session does not crash. The decision link is never written
to a tool result or to the server log; the operator creates it locally with
`workspace-operator approvals open <id>` or `approvals link <id>`.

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
approval_helper_heartbeat: false  # true in the Docker config: trust the signed `approvals watch` heartbeat
# approval_browser_wait: 45       # seconds a gated call waits for a click (Docker sets 45)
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
On the operator's desktop, **outside the container**, install or run the helper:

```bash
workspace-operator approvals install-autostart   # Windows: per-user logon task + retries + log
workspace-operator approvals watch --wait-for-server 300 --log-file ~/.google/approvals/watch.log
```

`install-autostart` reads the approved URL from config; pass `--url` when the
published port differs. The helper:

- it opens **every pending request it has not shown yet**, including requests that
  appeared while it was down or while the operator was away; the queue TTL bounds
  how far back that goes. `--no-catch-up` restores the old "only new" behaviour;
- it refreshes a signed heartbeat file every couple of seconds. While the heartbeat is
  fresh the server waits up to `MCP_APPROVAL_BROWSER_WAIT` seconds for a click.
  Without a fresh heartbeat the call returns at once with the `approval_id` and
  the log tells the operator to run `approvals open <id>`, so a missing or
  crashed helper never blocks an agent for the whole wait;
- it probes `{approval_url}/healthz` before watching and refuses to start with an
  actionable message when the page is not there. A Docker port that moved away
  from 8765 is the usual cause: pass `--url http://127.0.0.1:<published port>` or
  set `MCP_APPROVAL_URL`. `--no-check` skips the probe; `--wait-for-server SECONDS`
  retries the probe while Docker or the server is still starting;
- it fingerprints its own Python sources and replaces itself with a fresh process
  when the code is updated. A long-running helper therefore does not keep old
  approval logic after a pull or rebuild; the opened-request state is preserved;
- `--print` prints the links instead of opening a browser (headless hosts) and
  `--once` processes the queue once; `--log-file PATH` keeps a status/error log
  without ever writing approval secrets. With `--once` the helper only refreshes
  the heartbeat during the run, so a cron interval above 10 seconds falls back to
  the `approval_id` path between runs.

It must have access to the same queue as the server. Approve resumes a waiting call
and Deny stops it. If the wait has elapsed, tell the agent your decision after
clicking. The automatic browser link is not sent to the MCP client and never
written to the server log.

## Reviewing Drive moves and uploads

- **Move**: call `bulk_plan` with `domain=drive`, `action=move`, `selector.ids`
  (one or more file IDs), and `options.target_folder_id`. Review the plan and call
  `bulk_run` with its ID. The browser shows the destination and **every file**
  with its original folder(s). There is no direct single-file move action.
- **Upload**: use `drive_write` with `action=upload` and `local_path`. The review
  shows the local source, upload name, output type, size and destination (My Drive
  root unless a parent is specified). The server checks the approved bytes again
  before sending them. The Google MCP backend (the default) caps uploads at
  20 MiB per file; the legacy REST backend allows 100 MiB.
- Use the browser page or `workspace-operator approvals show <id>` to see the
  full review: the agent sees only a compact summary. Review these operations
  outside the MCP elicitation dialog. If the server stopped waiting, retry only
  after the operator decides. Changed data may require a fresh approval.
- The page is a compact terminal-style card: a summary line, then one collapsible
  group per source folder with a count and total size. Every file is listed in
  its group (large groups start collapsed); **show all N files** opens the
  paginated card view (100 per page). File IDs are not shown on the page —
  **download CSV** writes the complete manifest (name, id, source folders,
  destination, size, type, date). The short fingerprint on the page and in the
  CSV identify the exact review that will run.
- Shared drive access is opt-in with `MCP_BULK_ALLOW_SHARED_DRIVES=1`. Moves stay
  within My Drive or within a single shared drive and require the applicable
  permissions. Cross-drive and folder-tree moves are not supported. To reverse a
  move, use `previous_parents` from `bulk_result` to create fresh reviewed plans.

## Browser page

The browser page is optional and requires the HTTP transport. A human link uses
a random secret (only its hash is stored); the browser helper uses a stable
HMAC-derived link so an open approval tab survives helper restarts. The helper
link stays valid until the record expires or is consumed; issuing `approvals link`
rotates the human secret. The agent never sees either secret: the tool result
carries the `approval_id` and no link. The human obtains the link locally:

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
  folder it also lists every item inside (all pages of the folder listing), so
  trashing a folder is not a blind action: everything inside goes with it.
- **Gmail**: the subject, sender and opening words of **every** message in the
  plan — metadata is fetched for the whole batch in bulk, not just a preview.
  **show all N messages** stays paginated for large batches and **download CSV**
  exports every row, so a 62-message deletion accounts for all 62. The `sample`
  option in `bulk_plan` only limits how many preview entries the agent-facing
  response carries (default 5, up to 20); it does not shorten the review. Plans
  saved by older versions had metadata only for the first sample, so those
  pages still list the rest by message id until a fresh plan is built.
- A file that is already in Trash, or cannot be read, is refused before an
  approval is created — the request fails closed instead of asking you to approve
  something it cannot describe.

## Google confirmations

Google Workspace MCP confirmation requests are shown on a separate browser page.
The complete title and message Google returned are displayed verbatim (wrapped
in a scrollable block) together with every supplied choice, so long details are
never cut off before the decision.

## What is gated

Human approval applies to destructive tools:

`drive_permissions`, `sheets_delete`, `calendar_delete`, `script_run`, `bulk_run`.

It also applies to flagged high-impact actions:

`drive_write` → `upload`; `gmail_write` → `send_with_attachments`;
`sheets_write` → `clear`; `script_write` → `execute`, `restore`,
`create_deployment`, `update_deployment`.

Ordinary writes do not need human approval: `docs_edit` (preview then confirm),
`gmail_delete` (draft), `gmail_write` normal sends/drafts, `sheets_write`
create/update/append, formatting, calendar/task/form edits and `bulk_undo`
(`confirm=true` is still required where documented and the agent may supply it).
`bulk_plan` is always a dry run; approval is requested when `bulk_run` executes
the reviewed plan. Public sharing is additionally blocked by
`allow_public_sharing=false` in configuration.

## Threat model

Approval protects against an agent acting alone through MCP. It does not protect
against an agent that can run arbitrary local commands or read the approval
directory (`~/.google/approvals/*.json` holds the secrets) outside MCP, nor against
a human who approves a call without reading its summary. Keep the approval
directory local, run the CLI as the same user as the server, and do not expose
the MCP endpoint to untrusted users.
