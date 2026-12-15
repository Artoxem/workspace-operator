"""Risk-based approval policy for tool calls.

The catalog describes what a tool is; this module decides whether a call needs a
human.  Read-only and ordinary reversible writes run directly.  A human gate
stays for destructive tools, flagged high-impact actions (public sharing,
batch runs, script deployments, local-file egress) and reviewed uploads.
"""

from __future__ import annotations

from typing import Optional

from .toolset.models import ActionSpec, Safety, ToolSpec


def action_requires_approval(spec: ToolSpec, action: Optional[ActionSpec]) -> bool:
    """True when the call must be confirmed by a human before execution."""
    if spec.safety is Safety.DESTRUCTIVE:
        return True
    return bool(action is not None and action.approval)


__all__ = ["action_requires_approval"]
