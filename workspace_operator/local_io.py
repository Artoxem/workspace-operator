"""One policy for agent-driven local file reads and writes.

Handlers must not invent their own path rules.  Uploads, Gmail attachments,
Drive exports, attachment downloads and Apps Script restores all go through
these helpers so secrets stay unreadable and agent-chosen writes stay inside
the configured download roots.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from .secure_files import is_protected


def default_download_dir() -> Path:
    return Path.home() / "Downloads"


def _resolve_roots(values) -> Optional[List[Path]]:
    roots: List[Path] = []
    for value in values or []:
        text = str(value).strip()
        if not text:
            continue
        try:
            roots.append(Path(text).expanduser().resolve())
        except OSError:
            continue
    return roots or None


def check_local_read(
    source: Path,
    config: object = None,
    *,
    roots_attr: str = "upload_roots",
    verb: str = "uploaded",
) -> Optional[str]:
    """Return an error when ``source`` must not be read, else ``None``."""
    path = Path(source).expanduser()
    try:
        resolved = path.resolve()
    except OSError as exc:
        return f"Error: cannot resolve {path}: {exc}"

    if is_protected(resolved, config):
        return (
            f"Error: {path.name} is a secrets file or inside a protected "
            f"location (OAuth tokens, keys, approvals, logs, config) and cannot be {verb}."
        )

    try:
        if not resolved.is_file():
            return f"Error: {path} is not a regular file."
    except OSError as exc:
        return f"Error: cannot inspect {path}: {exc}"

    roots = _resolve_roots(getattr(config, roots_attr, None) if config is not None else None)
    if roots and not any(resolved.is_relative_to(root) for root in roots):
        return (
            f"Error: {path.name} is outside the allowed {roots_attr} "
            f"({', '.join(str(root) for root in roots)})."
        )
    return None


def check_local_write(target: Path, config: object = None) -> Optional[str]:
    """Return an error when ``target`` must not be written, else ``None``.

    The default write root is the user's Downloads folder.  Configure
    ``download_roots`` / ``MCP_DOWNLOAD_ROOTS`` to allow additional folders.
    """
    path = Path(target).expanduser()
    try:
        resolved = path.resolve()
    except OSError as exc:
        return f"Error: cannot resolve {path}: {exc}"

    if is_protected(resolved, config):
        return (
            f"Error: refusing to write to protected path {resolved} "
            "(secrets, config, logs or approval data)."
        )

    roots = _resolve_roots(getattr(config, "download_roots", None) if config is not None else None)
    if not roots:
        roots = [default_download_dir().resolve()]
    if not any(resolved.is_relative_to(root) for root in roots):
        return (
            f"Error: refusing to write outside the allowed download_roots "
            f"({', '.join(str(root) for root in roots)}). "
            "Set download_roots / MCP_DOWNLOAD_ROOTS to allow another folder."
        )
    try:
        if resolved.exists() and resolved.is_dir():
            return f"Error: {resolved} is a directory."
    except OSError as exc:
        return f"Error: cannot inspect {resolved}: {exc}"
    return None


__all__ = [
    "check_local_read",
    "check_local_write",
    "default_download_dir",
]
