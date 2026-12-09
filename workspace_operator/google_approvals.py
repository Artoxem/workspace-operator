"""Resolve Google Workspace MCP confirmation challenges through the approval queue.

The browser page is the same one used for local destructive approvals. A Google
challenge is a separate record kind: it stores the exact choices Google sent,
binds them to the service/tool/arguments, and is consumed once before the call
is retried with inputResponses.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, Optional

from .approvals import ApprovalError, ApprovalStore
from .google_clients import GoogleMcpApprovalPending, GoogleMcpError

LOGGER = logging.getLogger("workspace_operator.google_mcp")


def _field(value: Any, name: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


def display_from_challenge(challenge: Any) -> Dict[str, Any]:
    """Turn Google's approval_choice elicitation into safe display data."""
    input_requests = getattr(challenge, "input_requests", None) or {}
    request = (
        input_requests.get("approval_choice")
        if isinstance(input_requests, dict)
        else None
    )
    if request is None and isinstance(input_requests, dict) and input_requests:
        request = next(iter(input_requests.values()))
    params = _field(request, "params", request)
    schema = _field(params, "requested_schema", {}) or {}
    properties = schema.get("properties") if isinstance(schema, dict) else {}
    prop = (properties or {}).get("approval_choice") or {}
    raw_values = prop.get("enum") if isinstance(prop, dict) else None
    raw_names = prop.get("enumNames") if isinstance(prop, dict) else None
    if not raw_values and isinstance(prop, dict):
        pairs = [
            (item.get("const"), item.get("title"))
            for item in prop.get("oneOf") or []
            if isinstance(item, dict)
        ]
        raw_values = [pair[0] for pair in pairs]
        raw_names = [pair[1] for pair in pairs]
    values = [str(value) for value in raw_values or [] if str(value)]
    names = [str(name) for name in raw_names or []]
    options = []
    for index, value in enumerate(values):
        label = names[index] if index < len(names) and names[index] else value
        options.append({"value": value, "label": label})
    if not options:
        raise GoogleMcpError(
            "Google returned a confirmation without available choices."
        )
    message = str(_field(params, "message", "") or "")
    title = str(prop.get("title") or "Google Workspace confirmation")
    return {
        "title": title[:500],
        "message": message[:8000],
        "options": options,
    }


def _wait_seconds(config: Any, store: ApprovalStore) -> int:
    try:
        wait = max(0, int(getattr(config, "google_approval_wait", 45) or 0))
    except (TypeError, ValueError):
        wait = 0
    if wait <= 0:
        return 0
    # A Google challenge needs a human surface. Without a fresh helper marker
    # return the pending approval id instead of blocking a headless call.
    try:
        if not store.heartbeat_fresh():
            return 0
    except Exception:  # noqa: BLE001 - a broken marker must not approve anything
        return 0
    return wait


def _announce(
    record: Dict[str, Any], config: Any, store: ApprovalStore, logger: logging.Logger
) -> None:
    """Put the human link in the server log, never in the agent-visible error."""
    base = getattr(config, "approval_url", None)
    link = None
    if base:
        try:
            link = store.human_link(record["id"], base)
        except Exception:  # noqa: BLE001 - announcing must never approve anything
            link = None
    logger.warning(
        "GOOGLE APPROVAL PENDING %s: %s — decide in the approval window%s",
        record["id"],
        record.get("summary", ""),
        f": {link}" if link else "",
    )


def resolve_google_confirmation(
    config: Any,
    service: str,
    tool: str,
    arguments: Dict[str, Any],
    challenge: Any,
    *,
    logger: Optional[logging.Logger] = None,
) -> str:
    """Return the selected Google choice, waiting for the browser when configured."""
    log = logger or LOGGER
    display = display_from_challenge(challenge)
    store = ApprovalStore(config)
    try:
        record = store.request_google(
            service,
            tool,
            arguments,
            request_state=getattr(challenge, "request_state", None),
            display=display,
        )
    except ApprovalError as exc:
        raise GoogleMcpError(
            f"Google confirmation could not be queued: {exc}",
            service=service,
            tool=tool,
        ) from exc

    if record.get("status") == "approved":
        ok, choice = store.consume_google(record["id"], service, tool, arguments)
        if not ok:
            raise GoogleMcpError(choice, service=service, tool=tool)
        return choice
    if record.get("status") == "denied":
        raise GoogleMcpError(
            "The user denied this Google confirmation; nothing was changed.",
            service=service,
            tool=tool,
        )
    if record.get("status") == "used":
        raise GoogleMcpError(
            "This Google confirmation was already used; request a new one.",
            service=service,
            tool=tool,
        )

    wait = _wait_seconds(config, store)
    _announce(record, config, store, log)
    if not wait:
        raise GoogleMcpApprovalPending(
            service=service,
            tool=tool,
            approval_id=record["id"],
            expires_at=record.get("expires_at"),
        )

    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        current = store.get(record["id"])
        status = current.get("status")
        if status == "approved":
            ok, choice = store.consume_google(record["id"], service, tool, arguments)
            if not ok:
                raise GoogleMcpError(choice, service=service, tool=tool)
            return choice
        if status == "denied":
            raise GoogleMcpError(
                "The user denied this Google confirmation; nothing was changed.",
                service=service,
                tool=tool,
            )
        if status == "used":
            raise GoogleMcpError(
                "This Google confirmation was already used; request a new one.",
                service=service,
                tool=tool,
            )
        time.sleep(0.5)
    raise GoogleMcpApprovalPending(
        service=service,
        tool=tool,
        approval_id=record["id"],
        expires_at=record.get("expires_at"),
    )
