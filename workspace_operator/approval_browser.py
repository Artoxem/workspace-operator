"""Operator-side browser helper. Run in the operator's desktop session.

The helper only *shows* requests: it never approves or denies one. It exists
because the MCP server may run in a container or a service session where no
browser can be opened, while the human sits at a desktop.

Two behaviours matter in practice:

* **catch-up** — a request that appeared while the helper was down is still
  opened when the helper starts. The queue TTL bounds how far back that goes.
* **heartbeat** — every loop the helper refreshes a marker file, so the server
  knows a browser is actually waiting. Without it the server falls back to the
  plain ``approval_id`` answer and logs the link instead of blocking the call.

The helper opens a link derived from the queue key, so restarts do not
invalidate a tab that is already open.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Mapping, Optional
from urllib.parse import urlsplit

from .approvals import ApprovalError, ApprovalStore

STATE_FILE_NAME = "watch-state.json"
INSTANCE_MAX_AGE = 5.0
PROBE_TIMEOUT = 2.0
CODE_CHECK_INTERVAL = 15.0
REEXEC_ENV = "WORKSPACE_OPERATOR_WATCH_REEXEC"


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def validate_url(url: str) -> str:
    """Reject anything that is not a loopback HTTP or an HTTPS page."""
    try:
        parts = urlsplit(url)
        _ = parts.port  # Reject malformed or out-of-range ports.
    except ValueError:
        raise ApprovalError("Invalid approval browser URL.") from None
    if (
        not parts.hostname
        or parts.username is not None
        or parts.query
        or parts.fragment
        or (
            parts.scheme != "https"
            and not (parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1", "::1"})
        )
    ):
        raise ApprovalError("Use a loopback HTTP or an HTTPS approval browser URL without credentials.")
    return url.rstrip("/")


def probe(base_url: str, *, timeout: float = PROBE_TIMEOUT) -> None:
    """Fail early with an actionable message when the page is not served there."""
    url = base_url.rstrip("/") + "/healthz"
    try:
        with urllib.request.urlopen(  # noqa: S310 - scheme validated above
            url, timeout=timeout
        ) as response:
            body = response.read(512).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raise ApprovalError(
            f"The approval page at {base_url} answered HTTP {exc.code}. "
            "Check that approval_url / MCP_APPROVAL_URL points at the running server."
        ) from None
    except Exception as exc:  # noqa: BLE001 - the reason is reported below
        raise ApprovalError(
            f"Cannot reach the approval page at {base_url} ({exc.__class__.__name__}). "
            "In Docker the published port is not 8765: pass "
            "--url http://127.0.0.1:<published port>, or fix approval_url / "
            "MCP_APPROVAL_URL. Run 'workspace-operator doctor' to check."
        ) from None
    if "Workspace Operator" not in body:
        raise ApprovalError(f"{base_url} answers, but {url} does not look like Workspace Operator.")


def _write_log(log_file: Optional[str], message: str) -> None:
    if not log_file:
        return
    try:
        path = Path(log_file).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"{_stamp()} {message}\n")
    except OSError:
        pass


def source_signature(root: Optional[Path] = None) -> tuple[int, int]:
    """Fingerprint the installed Python sources so a stale helper can reload."""
    package = root or Path(__file__).resolve().parent
    latest = 0
    total = 0
    for path in package.rglob("*.py"):
        try:
            stat = path.stat()
        except OSError:
            continue
        latest = max(latest, stat.st_mtime_ns)
        total += stat.st_size
    return latest, total


def _reexec_with_current_code() -> None:
    """Replace this process with a fresh import of the current package."""
    print("Approval watcher code changed; restarting with the new version.", flush=True)
    os.environ[REEXEC_ENV] = "1"
    os.execv(  # noqa: S606  # nosec B606
        sys.executable,
        [sys.executable, "-m", "workspace_operator", *sys.argv[1:]],
    )


def _state_path(store: ApprovalStore) -> Optional[Path]:
    root = getattr(store, "root", None)
    return Path(root) / STATE_FILE_NAME if isinstance(root, Path) else None


def _load_state(path: Optional[Path]) -> Dict[str, str]:
    if path is None:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(key): str(value) for key, value in data.items()}


def _save_state(path: Optional[Path], opened: Mapping[str, str]) -> None:
    if path is None:
        return
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(dict(opened), indent=2, sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(path)
    except OSError:
        # The state file is an optimisation; losing it must never stop a tab.
        try:
            tmp.unlink()
        except OSError:
            pass


def _claim_instance(store: ApprovalStore) -> None:
    """Refuse to run twice: a second helper would open every tab twice."""
    try:
        if store.heartbeat_fresh(INSTANCE_MAX_AGE):
            raise ApprovalError(
                "Another 'workspace-operator approvals watch' is already running "
                "(its heartbeat is fresh). Stop it before starting a new one."
            )
    except ApprovalError:
        raise
    except Exception:  # noqa: BLE001 - a store without the marker cannot be checked
        return


def _touch(store: ApprovalStore) -> None:
    touch = getattr(store, "touch_heartbeat", None)
    if callable(touch):
        try:
            touch()
        except Exception:  # noqa: BLE001 - advisory marker
            pass


def watch(
    store: ApprovalStore,
    url: str,
    *,
    interval: float = 0.5,
    catch_up: bool = True,
    check: bool = True,
    print_only: bool = False,
    once: bool = False,
    reload_on_change: bool = True,
    opener: Optional[Callable[[str], bool]] = None,
    wait_for_server: float = 0.0,
    log_file: Optional[str] = None,
) -> None:
    """Open each pending request once; never approve or deny a request.

    Args:
        store: the approval queue shared with the server.
        url: base URL of the approval page (``approval_url``).
        interval: seconds between queue polls.
        catch_up: also open requests that were already pending at startup.
        check: probe ``/healthz`` before watching, so a wrong port fails loudly.
        print_only: print links instead of opening a browser (headless hosts).
        once: process the queue once and return (cron, tests).
        reload_on_change: restart this process when the package sources change,
            so a long-running helper never keeps stale approval logic.
        opener: browser launcher; defaults to :func:`webbrowser.open`.
    """
    base = validate_url(url)
    if check:
        if wait_for_server and wait_for_server > 0:
            deadline = time.monotonic() + wait_for_server
            while True:
                try:
                    probe(base)
                    break
                except ApprovalError as exc:
                    if time.monotonic() >= deadline:
                        _write_log(log_file, f"approval page probe failed: {exc}")
                        raise
                    _write_log(log_file, f"approval page not ready ({exc}); retrying")
                    time.sleep(min(2.0, max(0.1, deadline - time.monotonic())))
        else:
            probe(base)
    if os.environ.pop(REEXEC_ENV, None) != "1":
        _claim_instance(store)

    signature = source_signature() if reload_on_change and not once else None
    next_code_check = time.monotonic() + CODE_CHECK_INTERVAL
    path = _state_path(store)
    opened: Dict[str, str] = _load_state(path)
    if not catch_up:
        for record in store.list_pending():
            opened.setdefault(str(record.get("id")), _stamp())
        # Persist the decision, otherwise the next start opens them all.
        _save_state(path, opened)

    open_link = opener or (lambda link: webbrowser.open(link, new=2))
    if not once:
        print("Watching for browser approvals. Press Ctrl+C to stop.", flush=True)
        _write_log(log_file, f"watching {base}")
    try:
        while True:
            pending = store.list_pending()
            alive = {str(record.get("id")) for record in pending}
            if opened:
                pruned = {key: value for key, value in opened.items() if key in alive}
                if len(pruned) != len(opened):
                    opened = pruned
                    _save_state(path, opened)
            for record in pending:
                rid = str(record.get("id"))
                if rid in opened:
                    continue
                link = store.browser_link(record, base)
                if print_only:
                    print(link, flush=True)
                    _write_log(log_file, f"pending approval {rid} (print-only)")
                else:
                    try:
                        shown = open_link(link)
                    except (OSError, webbrowser.Error):
                        shown = False
                    if not shown:
                        print(
                            f"Could not open the browser for {rid}. Open this link:",
                            flush=True,
                        )
                        print(link, flush=True)
                        _write_log(log_file, f"could not open a browser for {rid}")
                    else:
                        _write_log(log_file, f"opened approval {rid}")
                opened[rid] = _stamp()
                _save_state(path, opened)
            _touch(store)
            if once:
                return
            now = time.monotonic()
            if signature is not None and now >= next_code_check:
                if source_signature() != signature:
                    _reexec_with_current_code()
                next_code_check = now + CODE_CHECK_INTERVAL
            time.sleep(interval)
    except KeyboardInterrupt:
        _write_log(log_file, "watcher stopped")
        return
