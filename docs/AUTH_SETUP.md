# Google OAuth setup

Workspace Operator uses Google's **installed application** flow: you click
**Allow** in a browser once, the token is saved locally, and the server refreshes
it automatically afterwards. No service account and no shared server is needed.

Budget about 10–15 minutes. This consent belongs to **one Google account**: for
several accounts, run one instance per account (see
[SECURITY.md](SECURITY.md#deployment-models-and-isolation)). Repeat the flow when
you change the OAuth client, add scopes, or move to a new machine.

## What you need

- A Google account.
- A Google Cloud project (the free tier is enough).
- Python 3.10+ with the package installed, or the Docker image.
- A browser for the first authorization.

## Two secrets, do not mix them up

| Secret | What it is | Where it comes from |
|---|---|---|
| `oauth.keys.json` | OAuth **client** credentials (client id + secret) | Google Cloud Console, downloaded once |
| `token.json` | OAuth **token** with the granted scopes | Created by the browser consent flow |
| `mcp_auth_token` | Local MCP bearer string, not a Google credential | You generate any long random string |

`token.json` is the file that gives the server access to your Google account.
`mcp_auth_token` only gates the MCP server itself and is used as the HTTP
`Authorization: Bearer` value. Rotating `mcp_auth_token` does not require Google
re-authorization, and deleting `token.json` does not change `mcp_auth_token`.

## Step 1 — Create or select a project

1. Open [Google Cloud Console](https://console.cloud.google.com/).
2. Pick a project from the top bar, or click **New Project**.
3. Give it a name such as `workspace-operator-1` and create it.

## Step 2 — Enable APIs

Enabling an API and granting an OAuth scope are **two different actions**. The
API is enabled in the project; the scope is approved by the user on the consent
screen. You need both.

### For MCP mode (primary path)

**APIs & Services → Library**, enable:

| API | Needed for |
|---|---|
| Gmail MCP API (`gmailmcp.googleapis.com`) | Gmail through MCP |
| Drive MCP API (`drivemcp.googleapis.com`) | Drive through MCP |
| Docs MCP API (`docsmcp.googleapis.com`) | Docs through MCP |
| Sheets MCP API (`sheetsmcp.googleapis.com`) | Sheets through MCP |
| Slides MCP API (`slidesmcp.googleapis.com`) | no Slides tools in 2.x; the `presentations` scope is still in the 14-scope list |
| Calendar MCP API (`calendarmcp.googleapis.com`) | Calendar through MCP |
| Tasks MCP API (`tasksmcp.googleapis.com`) | Tasks through MCP |

For Google Tasks, enable **Tasks MCP API**, not the regular Google Tasks API. Slides tools were removed in 2.0, but the `presentations` scope is still part of the 14-scope list in Step 5, so the Slides MCP API stays enabled if you follow that list.

### For REST legacy mode (Forms, Apps Script, Postmaster, older operations)

If you keep the internal REST mode, also enable:

| API | Needed for |
|---|---|
| Google Drive API | files, folders, permissions |
| Google Docs API | documents |
| Google Sheets API | spreadsheets |
| Gmail API | mail, labels, filters |
| Google Calendar API | events |
| Google Apps Script API | script projects, deployments |
| Google Tasks API | Tasks through REST |
| Google Forms API | forms and responses |
| Gmail Postmaster Tools API | domain deliverability (optional) |

Postmaster is optional and only returns data for domains you have verified in
Search Console and registered in Postmaster Tools.

## Step 3 — Configure Google Auth Platform

Open **Google Auth Platform**. In the older console this may be
**APIs & Services → OAuth consent screen**.

Fill in **Project configuration / Branding**:

| Field | Value |
|---|---|
| App name | `Workspace Operator` |
| User support email | your Google address |
| Audience / User type | see step 4 |
| Contact information / Developer contact email | your Google address |
| App logo | leave empty |
| Authorized domains | not needed for a Desktop app |
| Application type | `Desktop app` |

## Step 4 — Audience and test users

| Mode | When it fits | Test user required? |
|---|---|---|
| **Internal** | Google Workspace organization, only its users | **No** |
| **External + Testing** | consumer Gmail or external users; app not published yet | **Yes**, for every account that will sign in |
| **External + Production** | app published | **No**, but restricted scopes may require Google verification |

### Internal

Available only for a Google Workspace organization. Users in the organization
can sign in without a test-user list. App publishing and verification are
normally not required. The organization administrator can still restrict access.

### External + Testing

Use this for consumer Gmail and for the first local checks.

1. In **Audience**, choose **External**.
2. In **Test users**, add **the same Google account** that Workspace Operator
   will use. If there are several accounts, add each one.
3. While the app is in Testing, the refresh token lives for about **7 days**.
   After it expires, authorize again.
4. If the account is not in Test users, Google returns `Access blocked`.

### External + Production

1. In **Audience**, click **Publish app**.
2. Test users are no longer needed.
3. Restricted scopes may require Google verification/security assessment. For
   personal use you can stay in Testing and re-authorize weekly.

### When exactly is a test user needed?

- **Needed:** External, Testing, sign-in with your account.
- **Not needed:** Internal.
- **Not needed:** External, Production.
- A test user is not a separate server user. It is permission for a specific
  Google account to pass the consent screen while the app is unpublished.

## Step 5 — Data access: add scopes

Open **Google Auth Platform → Data access → Add or remove scopes**. Add manually:

```text
https://www.googleapis.com/auth/spreadsheets
https://www.googleapis.com/auth/drive
https://www.googleapis.com/auth/documents
https://www.googleapis.com/auth/presentations
https://www.googleapis.com/auth/tasks
https://www.googleapis.com/auth/forms.body
https://www.googleapis.com/auth/forms.responses.readonly
https://www.googleapis.com/auth/postmaster.domain
https://www.googleapis.com/auth/postmaster.traffic.readonly
https://www.googleapis.com/auth/gmail.modify
https://www.googleapis.com/auth/gmail.settings.basic
https://www.googleapis.com/auth/calendar
https://www.googleapis.com/auth/script.projects
https://www.googleapis.com/auth/script.deployments
```

These are 14 scopes: Drive, Docs, Sheets, Slides, Tasks, Forms, Postmaster,
Gmail, Calendar and Apps Script.

Notes:

- `gmail.modify`, `gmail.settings.basic` and `drive` are restricted scopes;
- the other scopes above are sensitive;
- Google may show an "app is not verified" warning;
- do not add scopes for services you do not use.

The server requests the scopes listed in `config.yaml`. A scope that is not in
the config will not be requested, even if it is enabled in Cloud Console.

## Step 6 — Create the OAuth client

1. **Google Auth Platform → Clients → Create client**.
2. **Application type:** `Desktop app`.
3. **Name:** for example `Workspace Operator Local`.
4. Check **Use this client for an AI-powered agent**.
5. Click **Create**, then **Download JSON**.

The agentic checkbox is required for Google Workspace MCP. If the client already
exists without it, edit it; if it cannot be changed, create a new client. Do not
reuse the same client for an AI agent and for regular non-agent features.

## Step 7 — Put the files in place

Create a private folder and save the downloaded JSON as `oauth.keys.json`:

- Linux/macOS: `~/.google/oauth.keys.json`
- Windows: `C:\Users\<you>\.google\oauth.keys.json`

You may rename the old file to `oauth.keys.old.json` while testing.
`token.json` appears after the first authorization. Do not commit either file;
both are in `.gitignore`.

Configure the paths in `config.yaml`:

```yaml
client_secrets_file: "/home/you/.google/oauth.keys.json"
token_file: "/home/you/.google/token.json"
backup_dir: "/home/you/.google/backups"
```

Windows:

```yaml
client_secrets_file: "C:/Users/you/.google/oauth.keys.json"
token_file: "C:/Users/you/.google/token.json"
```

Environment overrides also work: `GOOGLE_CLIENT_SECRETS_FILE`,
`GOOGLE_TOKEN_FILE`, `GOOGLE_BACKUP_DIR`, and `MCP_CONFIG_FILE` to point at
the YAML file.

## Step 8 — Authorize once

### stdio or a local server

```bash
workspace-operator doctor
```

The first run opens a browser. Sign in, review the scopes, click **Allow**. The
token is written to `token_file`. `doctor` then checks the token, granted scopes
and a few live APIs.

You can also simply start the server — the same flow runs on the first tool call
that needs Google:

```bash
workspace-operator serve
```

### Docker or a headless machine

A container cannot open a browser. Authorize on a machine that has one:

1. Run `workspace-operator doctor` on the desktop machine, complete the consent.
2. Copy `token.json` into the same folder as `oauth.keys.json` on the server.
3. Mount that folder **read-write** into the container, for example
   `-v "$HOME/.google:/home/app/.google"`.

The read-write mount matters: the server refreshes the token in place. A
read-only mount will fail as soon as the access token expires.

### The "app isn't verified" screen

Expected for a personal app in Testing mode. Click
**Advanced → Go to Workspace Operator (unsafe)** only if you created this OAuth
client yourself.

## Step 9 — Verify and re-authorize

```bash
workspace-operator version
workspace-operator doctor
```

A healthy setup shows the token, a matching scope list and reachable APIs. If an
API probe fails with `403 insufficientPermissions`, the token lacks a scope.

Re-authorize whenever you:

- change the OAuth client or project;
- add or remove scopes;
- move to another machine or Google account;
- receive `invalid_grant`.

Procedure:

1. Save the old `token.json` as `token.old.json` if you want a rollback.
2. Delete or rename `token.json`.
3. Run `workspace-operator doctor`.
4. Complete the consent screen.
5. After the successful check, delete `token.old.json`.

### Rotating or revoking access

1. Revoke the app at <https://myaccount.google.com/permissions>.
2. Delete `token.json`, its backups and any unused `credentials.json` /
   `service-account.json`.
3. Generate a new `MCP_AUTH_TOKEN`:
   `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
4. Run `workspace-operator doctor` and approve the browser prompt again.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `FileNotFoundError: Client secrets file not found` | Check `client_secrets_file`; use an absolute path and forward slashes on Windows |
| Browser never opens, URL printed instead | Open the URL manually; on SSH use the desktop-machine flow above |
| `Access blocked: This app's request is invalid` | Consent screen is not configured, the client type is wrong, or the account is not in Test users |
| `403 insufficientPermissions` | Token lacks a scope; delete `token.json` and re-authorize |
| `invalid_grant` / token expired | Delete `token.json` and authorize again |
| Docker works, then fails after an hour | The Google folder is mounted read-only; remount read-write |
| Tasks MCP returns 403 | The wrong API is enabled: use **Tasks MCP API**, not Google Tasks API |
| Asks for sign-in after a week | External/Testing app; expected. Publish the app or re-authorize |
| Postmaster returns an empty list | No verified domain yet; add it in Search Console and Postmaster Tools |

More failure modes: [TROUBLESHOOTING.md](TROUBLESHOOTING.md).

## Security notes

- Never commit `oauth.keys.json` or `token.json`.
- The token can do everything the granted scopes allow. Prefer the `read-only`
  profile and read-only scopes when you do not need writes.
- Keep `mcp_auth_token` random and out of git and `config.yaml`.
- Do not keep copies of `token.json` (`*.bak`, `*.old`): a backup is a working
  credential until it is revoked.
- Do not reuse one OAuth client for an AI agent and for regular non-agent
  features.
- The audit log records tool names and argument names, never values.
