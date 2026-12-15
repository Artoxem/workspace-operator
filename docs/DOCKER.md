# Docker

The container speaks **HTTP** and cannot open a browser, so Google authorization
happens **on the host** and only the credentials folder is mounted into the
container. Clients connect to `http://127.0.0.1:8765/mcp` with a bearer token.

## Authorize on the host first

On a machine with a browser:

```bash
pip install workspace-operator-mcp   # or use a source checkout
workspace-operator doctor           # browser -> ~/.google/token.json
```

The first run opens a browser; after you allow the scopes the token is saved to
`~/.google/token.json` next to `oauth.keys.json`. The server refreshes `token.json`
in place when it expires, so the mount must be read-write — a `:ro` mount breaks
the refresh.

No browser on the Docker host (server, SSH)? Authorize on a machine with one,
copy `token.json` next to `oauth.keys.json`, and mount that directory read-write.

## Compose (recommended)

```bash
cp .env.example .env                # set MCP_AUTH_TOKEN and GOOGLE_DIR
docker compose up -d
curl http://127.0.0.1:8765/healthz
```

`MCP_AUTH_TOKEN` is required — Compose refuses to start without it — and is not a
Google credential: generate a local bearer token with
`python -c "import secrets; print(secrets.token_urlsafe(32))"`. The server rejects
a placeholder or a token shorter than 24 characters. `GOOGLE_DIR` is the host
folder with `oauth.keys.json` and `token.json` (`C:/Users/you/.google` on
Windows). The shipped `config.docker.yaml` defaults to `external` +
`google_backend: mcp`; set `MCP_TOOL_PROFILE=internal` in `.env` only for a legacy
deployment.

Compose mounts `config.docker.yaml`, the Google folder read-write and `./data`,
adds `--allow-network --insecure`, and publishes the port on the host loopback only
(`127.0.0.1:8765`).

Expected output:

```text
$ curl http://127.0.0.1:8765/healthz
{"status":"ok","server":"Workspace Operator","version":"2.11.0","transport":"streamable-http","stateless":true}
```

`docker compose ps` reports `Up (healthy)` — the image has a built-in healthcheck
against `/healthz`. Point the client at `http://127.0.0.1:8765/mcp` with
`Authorization: Bearer <token>`.

## docker run — Linux/macOS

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

The trailing flags are mandatory: without them the image keeps listening on
`127.0.0.1` inside the container and the published port answers nothing. Keep the
`127.0.0.1:` prefix in `-p` — the endpoint has no TLS.

## docker run — Windows PowerShell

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

## Mounts and secrets

| Mount | Contents | Access and why |
|---|---|---|
| `$GOOGLE_DIR` → `/home/app/.google` (`~/.google` by default) | `oauth.keys.json`, `token.json`, the `approvals/` queue | read-write: the server refreshes the OAuth token and writes it back; `approvals watch` on the host reads the same queue |
| `config.docker.yaml` → `/app/config.yaml` | container config with `/home/app/...` paths | read-only: it replaces the config baked into the image; restart the container after editing |
| `./data` → `/home/app/data` | audit log, server log, backups, staged operations, bulk jobs, uploads | read-write: persistent state survives container re-creation |

Keep `MCP_AUTH_TOKEN` in `.env` or `-e`, never in a mounted config file: the bearer
token is yours, `token.json` is Google's.

## stdio clients inside Docker

Clients that only speak stdio can still use the image — the entrypoint takes the
same arguments as the CLI:

```bash
docker run -i --rm \
  -v "$HOME/.google:/home/app/.google" \
  -e MCP_AUTH_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')" \
  --entrypoint python \
  ghcr.io/artoxem/workspace-operator:latest -m workspace_operator serve
```

No port mapping is involved, but `MCP_AUTH_TOKEN` is still required before any
tool call is served (it is the local activation key for stdio too).

## Ports and the approval helper

- The container serves HTTP on `8765`; the host mapping publishes it on
  `127.0.0.1:8765` only. `/mcp` is the MCP endpoint, `/healthz` reports the version.
- `MCP_APPROVAL_URL` is the approval page base URL **as the host browser sees it**,
  so it must equal the published host port: `http://127.0.0.1:8765` by default.
- If Windows reserves 8765 (winnat/Hyper-V range), copy
  `docker-compose.override.example.yml` to `docker-compose.override.yml` (ignored
  by git). Compose picks it up automatically: it publishes `127.0.0.1:18765:8765`,
  sets `MCP_APPROVAL_URL: http://127.0.0.1:18765`, and pins `workspace-operator:local`.
  With a plain `docker run`, use
  `-p 127.0.0.1:18765:8765 -e MCP_APPROVAL_URL=http://127.0.0.1:18765`.
- The approval helper runs **on the host, outside the container**:
  `workspace-operator approvals install-autostart` (Windows) or
  `workspace-operator approvals watch --wait-for-server 300 --log-file ...`.
  The queue lives in the mounted Google
  folder (`~/.google/approvals`), so the helper reads the same one. Set
  `MCP_APPROVAL_BROWSER_WAIT=45` in `.env`; the Docker config keeps the helper
  heartbeat on, so without a fresh heartbeat a call returns `approval_id` at once.
  If the page moved, pass `--url http://127.0.0.1:<published port>`. Note that
  `.env` is read by Docker Compose, not by the host CLI: pass `--url` (and
  `--config` if needed) when launching the helper by hand.

See [APPROVALS.md](APPROVALS.md).

## Uploads

`drive_write(action="upload")` may read only from `upload_roots`
(`MCP_UPLOAD_ROOTS`); in the container that is `/home/app/data/upload`, per
`config.docker.yaml`. Put a host file under `./data/upload` — that folder is mounted
at `/home/app/data`, so it appears at the allowed path. Secrets (`token.json`,
`.env`, keys, `~/.google`, `~/.ssh`) are always refused.

Per-file limit: 100 MiB on the legacy REST path; the `mcp` backend (the shipped
default) sends uploads as base64 and caps them at 20 MiB per file. Every upload
passes human review — see
[APPROVALS.md](APPROVALS.md).

## Troubleshooting

Start with `docker compose ps` and `docker logs workspace-operator`. The Docker
table in [TROUBLESHOOTING.md](TROUBLESHOOTING.md) covers the usual causes:
`Permission denied` for `~/.google` (uid 10001), a read-only credentials mount, an
`(unhealthy)` container, and a published port with no answer.
