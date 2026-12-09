"""Tool profiles — decide which MCP tools this server exposes.

A profile is a local, server-side guardrail. It complements, but never
replaces, OAuth scopes and client-side permissions.

Three profiles are available:

read-only
    Eight MCP-safe read tools. No Google data can be changed.

external
    The public MCP surface: Google MCP-compatible tools and actions only,
    with REST-only tools and actions removed from both the visible schema and
    routing. Requires google_backend: mcp. This is the default.

internal
    Every tool, including Forms, Apps Script, Postmaster, bulk and REST-only
    actions. Only for an organisation's own deployment.

full is accepted as a temporary alias for internal. core and read-write were
removed; a deployment must choose external or internal.

Explicit allowed_tools / denied_tools lists are applied on top of the profile.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, TypeVar

PROFILE_READ_ONLY = "read-only"
PROFILE_EXTERNAL = "external"
PROFILE_INTERNAL = "internal"

VALID_PROFILES = (PROFILE_READ_ONLY, PROFILE_EXTERNAL, PROFILE_INTERNAL)
PROFILE_ALIASES = {"full": PROFILE_INTERNAL}
REMOVED_PROFILES = ("core", "read-write")

T = TypeVar("T")


class ProfileError(ValueError):
    """Raised when a profile name or a tool list is invalid."""


def _annotations(tool: object) -> object:
    return getattr(tool, "annotations", None)


def _hint(annotations: object, snake: str, camel: str) -> bool:
    """Read an annotation across MCP SDK 1.x (camelCase) and 2.x (snake_case)."""
    value = getattr(annotations, snake, None)
    if value is None:
        value = getattr(annotations, camel, None)
    return bool(value)


def is_read_only(tool: object) -> bool:
    return _hint(_annotations(tool), "read_only_hint", "readOnlyHint")


def is_destructive(tool: object) -> bool:
    return _hint(_annotations(tool), "destructive_hint", "destructiveHint")


def _normalize(names: Optional[Sequence[str]]) -> Optional[frozenset]:
    if names is None:
        return None
    cleaned = {str(name).strip() for name in names if str(name).strip()}
    return frozenset(cleaned)


@dataclass(frozen=True)
class ToolProfile:
    """An immutable filter over MCP tools."""

    name: str
    allowed: Optional[frozenset] = None
    denied: frozenset = frozenset()

    def allows(self, tool: object) -> bool:
        """Return True when the tool passes the profile."""
        tool_name = getattr(tool, "name", tool)
        if not isinstance(tool_name, str):  # pragma: no cover - defensive
            return False

        if self.allowed is not None and tool_name not in self.allowed:
            return False
        if tool_name in self.denied:
            return False

        if self.name == PROFILE_READ_ONLY:
            return is_read_only(tool)
        return True

    def filter(self, tools: Iterable[T]) -> List[T]:
        """Return the tools this profile exposes, preserving order."""
        return [tool for tool in tools if self.allows(tool)]

    def allowed_names(self, tools: Iterable[T]) -> frozenset:
        """Return the names of the tools this profile exposes."""
        return frozenset(getattr(tool, "name", tool) for tool in self.filter(tools))

    def describe(self) -> str:
        parts = [f"profile={self.name}"]
        if self.allowed is not None:
            parts.append(f"allowed={len(self.allowed)}")
        if self.denied:
            parts.append(f"denied={len(self.denied)}")
        return " ".join(parts)


def resolve_profile(
    name: Optional[str] = None,
    allowed_tools: Optional[Sequence[str]] = None,
    denied_tools: Optional[Sequence[str]] = None,
) -> ToolProfile:
    """Build a ToolProfile from configuration values.

    full is a temporary alias for internal. The old core and read-write names
    raise ProfileError with migration guidance.
    """
    raw_name = (name or PROFILE_EXTERNAL).strip().lower()
    if raw_name in REMOVED_PROFILES:
        raise ProfileError(
            f"Tool profile {raw_name!r} was removed. Use 'external' for the "
            "public MCP surface or 'internal' for the full legacy surface."
        )
    profile_name = PROFILE_ALIASES.get(raw_name, raw_name)
    if profile_name not in VALID_PROFILES:
        raise ProfileError(f"Unknown tool profile {raw_name!r}. Valid values: {', '.join(VALID_PROFILES)}.")

    allowed = _normalize(allowed_tools)
    if profile_name == PROFILE_READ_ONLY:
        from .toolset.catalog import READ_ONLY_TOOL_NAMES

        allowed = READ_ONLY_TOOL_NAMES if allowed is None else allowed & READ_ONLY_TOOL_NAMES
    elif profile_name == PROFILE_EXTERNAL:
        from .toolset.catalog import EXTERNAL_TOOL_NAMES

        allowed = EXTERNAL_TOOL_NAMES if allowed is None else allowed & EXTERNAL_TOOL_NAMES
    denied = _normalize(denied_tools) or frozenset()

    if allowed is not None and denied:
        both = allowed & denied
        if both:
            allowed = frozenset(allowed - both)

    return ToolProfile(name=profile_name, allowed=allowed, denied=denied)
