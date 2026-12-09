"""Cached Google API clients.

Every handler used to call get_creds(config) and build(api, version, ...) on each
invocation: the token file was re-read and the discovery document parsed again for
every tool call and every bulk worker.

api_client() keeps one client per (config, api, version) and reuses it, so a running
server builds the Drive client once. The cache belongs to the Config *object*: a
process has one Config for its lifetime and gets the cache for free, while a test (or
a second server with other settings) that creates a new Config starts clean and cannot
inherit a client built under a different token, scope set or mock. Entries are dropped
when the Config is collected.

Credentials are cached the same way. They stay valid because google-auth refreshes an
expired credential before a request; reset() drops everything after a failed refresh
or when the token file changed on disk.

mcp_call() uses the official MCP SDK for Google's 2026-07-28 stateless
Streamable HTTP endpoint. It keeps a dedicated loop for synchronous handlers and
surfaces form-elicitation challenges as typed errors instead of falling back to
REST.
"""

from __future__ import annotations

import asyncio
import atexit
import json
import logging
import threading
import weakref
from concurrent.futures import TimeoutError as FutureTimeoutError
from typing import Any, Dict, Optional, Tuple

from google.auth.transport.requests import Request
from googleapiclient import discovery
from mcp import types
from mcp.client.session import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client
from mcp.shared.exceptions import MCPError

from . import __version__
from . import auth as auth_module
from .config import Config

_LOCK = threading.RLock()
_SERVICES: Dict[int, Tuple[weakref.ref, Dict[Tuple[str, str], Any]]] = {}
_CREDS: Dict[int, Tuple[weakref.ref, Any]] = {}


def _forget(key: int, reference: weakref.ref) -> None:
    with _LOCK:
        for table in (_SERVICES, _CREDS):
            entry = table.get(key)
            if entry is not None and entry[0] is reference:
                table.pop(key, None)


def _slot(config: Config) -> int:
    """Identity slot for config, reset when the object was replaced."""
    key = id(config)
    with _LOCK:
        entry = _SERVICES.get(key)
        if entry is not None and entry[0]() is not config:
            _SERVICES.pop(key, None)
        if key not in _SERVICES:
            _SERVICES[key] = (
                weakref.ref(config, lambda ref, k=key: _forget(k, ref)),  # type: ignore[misc]
                {},
            )
    return key


def credentials(config: Config):
    """OAuth credentials for config, read from disk once."""
    key = id(config)
    with _LOCK:
        entry = _CREDS.get(key)
        if entry is not None and entry[0]() is not config:
            _CREDS.pop(key, None)
            entry = None
        cached = entry[1] if entry else None
    if cached is not None:
        if not cached.expired:
            return cached
        if cached.expired and cached.refresh_token:
            try:
                from google.auth.transport.requests import Request

                cached.refresh(Request())
                return cached
            except Exception:  # noqa: BLE001 - fall back to a fresh get_creds
                pass

    # Resolved through the module so tests that patch
    # workspace_operator.auth.get_creds keep working.
    creds = auth_module.get_creds(config)
    with _LOCK:
        _CREDS[key] = (
            weakref.ref(config, lambda ref, k=key: _forget(k, ref)),  # type: ignore[misc]
            creds,
        )
    return creds


_MCP_HOSTS = {
    "calendar": "calendarmcp.googleapis.com",
    "gmail": "gmailmcp.googleapis.com",
    "drive": "drivemcp.googleapis.com",
    "docs": "docsmcp.googleapis.com",
    "sheets": "sheetsmcp.googleapis.com",
    "slides": "slidesmcp.googleapis.com",
    "chat": "chatmcp.googleapis.com",
    "tasks": "tasksmcp.googleapis.com",
    "people": "people.googleapis.com",
}
_MCP_TIMEOUT_SECONDS = 60.0


class GoogleMcpError(RuntimeError):
    """A Google MCP call failed without silently falling back to REST."""

    def __init__(
        self,
        message: str,
        *,
        service: Optional[str] = None,
        tool: Optional[str] = None,
        status_code: Optional[int] = None,
        code: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.service = service
        self.tool = tool
        self.status_code = status_code
        self.code = code


class GoogleMcpConfirmationRequired(GoogleMcpError):
    """Google returned a form elicitation challenge instead of a result.

    The caller must show the request to the user and retry the exact same
    tool call with input_responses and request_state.
    """

    def __init__(
        self,
        *,
        service: str,
        tool: str,
        input_requests: Dict[str, Any],
        request_state: Optional[str],
    ) -> None:
        super().__init__(
            f"Google MCP {service}/{tool} requires user confirmation.",
            service=service,
            tool=tool,
        )
        self.input_requests = input_requests
        self.request_state = request_state


class GoogleMcpApprovalPending(GoogleMcpError):
    """A Google confirmation is waiting for a human decision."""

    def __init__(
        self,
        *,
        service: str,
        tool: str,
        approval_id: str,
        expires_at: Optional[str],
    ) -> None:
        super().__init__(
            "Google Workspace confirmation is pending; the action has NOT run. "
            f"approval_id={approval_id}, expires_at={expires_at or 'unknown'}. "
            "Ask the user to decide in the local approval window, then retry "
            "the same tool call.",
            service=service,
            tool=tool,
        )
        self.approval_id = approval_id
        self.expires_at = expires_at


class _AsyncRunner:
    """Run the async MCP SDK from synchronous handlers in one stable loop.

    Handlers are synchronous and run in worker threads. A dedicated loop keeps
    the SDK's anyio task groups off the caller thread and avoids creating a new
    event loop for every call. It is a daemon, so a normal process exit is not
    blocked by a failed transport.
    """

    def __init__(self) -> None:
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def _ensure_started(self) -> asyncio.AbstractEventLoop:
        with self._lock:
            if self._loop is None or self._thread is None:
                loop = asyncio.new_event_loop()
                thread = threading.Thread(
                    target=self._run_loop,
                    args=(loop,),
                    name="google-mcp",
                    daemon=True,
                )
                self._loop = loop
                self._thread = thread
                thread.start()
            return self._loop

    @staticmethod
    def _run_loop(loop: asyncio.AbstractEventLoop) -> None:
        asyncio.set_event_loop(loop)
        loop.run_forever()

    def run(self, coro: Any, timeout: float = _MCP_TIMEOUT_SECONDS + 30.0) -> Any:
        loop = self._ensure_started()
        future = asyncio.run_coroutine_threadsafe(coro, loop)
        try:
            return future.result(timeout=timeout)
        except FutureTimeoutError as exc:
            future.cancel()
            raise GoogleMcpError("Google MCP call timed out.") from exc

    def close(self) -> None:
        loop, thread = self._loop, self._thread
        if loop is None or thread is None:
            return
        loop.call_soon_threadsafe(loop.stop)
        thread.join(timeout=2)
        self._loop = None
        self._thread = None


_RUNNER = _AsyncRunner()
atexit.register(_RUNNER.close)


def _mcp_url(service: str, endpoint: str = "v1") -> str:
    host = _MCP_HOSTS.get(service)
    if host is None:
        raise GoogleMcpError(f"Unknown Google MCP service: {service}", service=service)
    if endpoint not in ("v1", "v1self"):
        raise GoogleMcpError(
            f"Unsupported Google MCP endpoint: {endpoint}", service=service
        )
    return f"https://{host}/mcp/{endpoint}"


def _mcp_access_token(config: Config) -> str:
    """Return a fresh bearer token without ever logging its value."""
    creds = credentials(config)
    missing_token = not getattr(creds, "token", None)
    if getattr(creds, "expired", False) or missing_token:
        if not getattr(creds, "refresh_token", None):
            raise GoogleMcpError(
                "Google OAuth token is missing or expired; re-authorize the account."
            )
        try:
            creds.refresh(Request())
        except Exception as exc:  # noqa: BLE001 - details can contain credentials
            raise GoogleMcpError(
                "Google OAuth token refresh failed; re-authorize the account."
            ) from exc
    token = getattr(creds, "token", None)
    if not token:
        raise GoogleMcpError(
            "Google OAuth token is missing; re-authorize the account."
        )
    return str(token)


def _text_blocks(result: types.CallToolResult) -> str:
    parts = []
    for block in result.content:
        text = getattr(block, "text", None)
        if isinstance(text, str) and text:
            parts.append(text)
    return "; ".join(parts)


def _mcp_result_payload(
    result: Any, service: str, tool: str
) -> Dict[str, Any]:
    """Convert an SDK result to the dict handlers already format."""
    if isinstance(result, types.InputRequiredResult):
        raise GoogleMcpConfirmationRequired(
            service=service,
            tool=tool,
            input_requests=dict(result.input_requests or {}),
            request_state=result.request_state,
        )
    if not isinstance(result, types.CallToolResult):
        raise GoogleMcpError(
            f"Google MCP {service}/{tool} returned an unsupported result type.",
            service=service,
            tool=tool,
        )
    if result.is_error:
        message = _text_blocks(result) or "the tool returned an error"
        raise GoogleMcpError(
            f"Google MCP {service}/{tool}: {message}",
            service=service,
            tool=tool,
        )
    structured = result.structured_content
    if isinstance(structured, dict):
        return structured
    if structured is not None:
        raise GoogleMcpError(
            f"Google MCP {service}/{tool} returned non-object structured content.",
            service=service,
            tool=tool,
        )
    for block in result.content:
        text = getattr(block, "text", None)
        if not isinstance(text, str):
            continue
        try:
            parsed = json.loads(text)
        except ValueError:
            continue
        if isinstance(parsed, dict):
            return parsed
    raise GoogleMcpError(
        f"Google MCP {service}/{tool} returned no structured content.",
        service=service,
        tool=tool,
    )


async def _elicitation_callback(
    context: Any, params: types.ElicitRequestParams
) -> types.ElicitResult:
    """Declare form elicitation support and refuse legacy server requests.

    Google's 2026-07-28 endpoint returns InputRequiredResult (MRTR) and does
    not invoke this callback. The capability still has to be declared so the
    server will issue that result instead of rejecting the call. A legacy
    server-initiated elicitation is cancelled rather than silently approved;
    the real browser UI is added by the approval layer.
    """
    return types.ElicitResult(action="cancel")


def _normalise_mcp_error(
    exc: Exception, service: str, tool: str
) -> GoogleMcpError:
    """Unwrap anyio task-group wrappers and preserve the backend error."""
    while True:
        nested = getattr(exc, "exceptions", None)
        if not nested or len(nested) != 1 or nested[0] is exc:
            break
        exc = nested[0]
    if isinstance(exc, GoogleMcpError):
        return exc
    if isinstance(exc, MCPError):
        return GoogleMcpError(
            f"Google MCP {service}/{tool}: {exc.message}",
            service=service,
            tool=tool,
            code=exc.code,
        )
    return GoogleMcpError(
        f"Google MCP {service}/{tool} failed: {exc}",
        service=service,
        tool=tool,
        status_code=_status_code(exc),
    )


async def _call_tool_async(
    config: Config,
    service: str,
    tool: str,
    arguments: Optional[Dict[str, Any]],
    endpoint: str,
    request_state: Optional[str] = None,
    input_responses: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    url = _mcp_url(service, endpoint)
    token = _mcp_access_token(config)
    headers = {"Authorization": f"Bearer {token}"}
    error: Optional[Exception] = None
    try:
        async with create_mcp_http_client(headers=headers) as http_client:
            async with streamable_http_client(url, http_client=http_client) as (read, write):
                async with ClientSession(
                    read,
                    write,
                    read_timeout_seconds=_MCP_TIMEOUT_SECONDS,
                    client_info=types.Implementation(
                        name="workspace-operator",
                        version=__version__,
                    ),
                    elicitation_callback=_elicitation_callback,
                ) as session:
                    await session.discover()
                    await session.list_tools()
                    result = await session.call_tool(
                        tool,
                        arguments or {},
                        input_responses=input_responses,
                        request_state=request_state,
                        allow_input_required=True,
                    )
                    try:
                        return _mcp_result_payload(result, service, tool)
                    except GoogleMcpError as exc:
                        # Leaving an anyio task group with an exception wraps it
                        # in an ExceptionGroup. Keep the typed error intact.
                        error = exc
    except Exception as exc:  # noqa: BLE001 - normalised below
        error = exc
    if error is not None:
        raise _normalise_mcp_error(error, service, tool)
    raise GoogleMcpError(
        f"Google MCP {service}/{tool} returned no result.",
        service=service,
        tool=tool,
    )


def _status_code(exc: BaseException) -> Optional[int]:
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if isinstance(status, int):
        return status
    status = getattr(exc, "status_code", None)
    return status if isinstance(status, int) else None


def mcp_call(
    config: Config,
    service: str,
    tool: str,
    arguments: Optional[Dict[str, Any]] = None,
    *,
    endpoint: str = "v1",
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """Call one Google managed MCP tool without silently switching backends.

    Uses the official MCP SDK (2026-07-28 stateless Streamable HTTP) instead
    of hand-built JSON-RPC. If Google requests a human choice, the request is
    put in the local approval queue; after the choice is made, the exact call
    is retried with inputResponses and the same requestState.
    """
    log = logger or logging.getLogger("workspace_operator.google_mcp")
    arguments = arguments or {}
    input_responses: Optional[Dict[str, Any]] = None
    request_state: Optional[str] = None
    while True:
        try:
            return _RUNNER.run(
                _call_tool_async(
                    config,
                    service,
                    tool,
                    arguments,
                    endpoint,
                    request_state=request_state,
                    input_responses=input_responses,
                )
            )
        except GoogleMcpConfirmationRequired as challenge:
            if input_responses is not None and challenge.request_state == request_state:
                raise GoogleMcpError(
                    f"Google MCP {service}/{tool} repeated the same confirmation.",
                    service=service,
                    tool=tool,
                ) from challenge
            from .google_approvals import resolve_google_confirmation

            choice = resolve_google_confirmation(
                config,
                service,
                tool,
                arguments,
                challenge,
                logger=log,
            )
            request_state = challenge.request_state
            input_responses = {
                "approval_choice": types.ElicitResult(
                    action="accept",
                    content={"approval_choice": choice},
                )
            }
        except GoogleMcpError:
            raise
        except MCPError as exc:
            raise GoogleMcpError(
                f"Google MCP {service}/{tool}: {exc.message}",
                service=service,
                tool=tool,
                code=exc.code,
            ) from exc
        except Exception as exc:  # noqa: BLE001 - keep the backend error explicit
            raise GoogleMcpError(
                f"Google MCP {service}/{tool} failed: {exc}",
                service=service,
                tool=tool,
                status_code=_status_code(exc),
            ) from exc


def api_client(config: Config, api: str, version: str, **kwargs: Any):
    """Return a cached client for api/version."""
    key = _slot(config)
    with _LOCK:
        client = _SERVICES[key][1].get((api, version))
    if client is not None:
        return client

    client = discovery.build(
        api,
        version,
        credentials=credentials(config),
        cache_discovery=kwargs.pop("cache_discovery", False),
        **kwargs,
    )
    with _LOCK:
        _SERVICES[key][1][(api, version)] = client
    return client


def reset(config: Optional[Config] = None) -> None:
    """Forget cached clients; all of them when config is None."""
    with _LOCK:
        if config is None:
            _SERVICES.clear()
            _CREDS.clear()
        else:
            _SERVICES.pop(id(config), None)
            _CREDS.pop(id(config), None)


def cached_service_count(config: Config) -> int:
    """Diagnostics: how many clients are cached for one configuration."""
    with _LOCK:
        entry = _SERVICES.get(id(config))
        return len(entry[1]) if entry else 0
