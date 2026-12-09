"""Transient-data retention and the operator-facing purge routine.

Only disposable local artifacts are removed: expired approvals and staged
operations, expired bulk plans, old bulk jobs/results, and old backup files.
Google data is never touched by this module.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from .approvals import approval_root
from .bulk.store import bulk_root, cleanup_plans
from .config import Config
from .operations import operation_root


@dataclass
class PurgeReport:
    dry_run: bool = True
    counts: Dict[str, int] = field(default_factory=dict)
    bytes: Dict[str, int] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)

    def note(self, category: str, path: Path, removed: bool) -> None:
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        if removed:
            self.counts[category] = self.counts.get(category, 0) + 1
            self.bytes[category] = self.bytes.get(category, 0) + size

    def render(self) -> str:
        total = sum(self.counts.values())
        size = sum(self.bytes.values())
        lines = [
            "DATA PURGE" + (" (dry run)" if self.dry_run else ""),
            f"files: {total} | bytes: {size:,}",
        ]
        for category in sorted(self.counts):
            lines.append(f"- {category}: {self.counts[category]} file(s), {self.bytes.get(category, 0):,} bytes")
        if self.errors:
            lines.append("errors:")
            lines.extend(f"- {item}" for item in self.errors)
        if self.dry_run and total:
            lines.append("Run again with --apply to remove these files.")
        return "\n".join(lines)


def _parse_time(value: object) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _apply(path: Path, report: PurgeReport, category: str) -> None:
    try:
        if not report.dry_run:
            path.unlink(missing_ok=True)
        report.note(category, path, True)
    except OSError as exc:
        report.errors.append(f"{category}: {path.name}: {exc}")


def _purge_json_by_expiry(root: Path, pattern: str, category: str, report: PurgeReport) -> int:
    if not root.exists():
        return 0
    removed = 0
    now = datetime.now(timezone.utc)
    for path in root.glob(pattern):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        expires = _parse_time(data.get("expires_at")) if isinstance(data, dict) else None
        if expires is not None and expires <= now:
            _apply(path, report, category)
            removed += 1
    return removed


def _purge_old_files(
    root: Path,
    pattern: str,
    category: str,
    report: PurgeReport,
    *,
    days: int,
    names: Optional[set[str]] = None,
) -> int:
    if not root.exists():
        return 0
    cutoff = time.time() - max(0, days) * 86400
    removed = 0
    for path in root.glob(pattern):
        if names is not None and path.name not in names:
            continue
        try:
            old = path.stat().st_mtime < cutoff
        except OSError:
            continue
        if old:
            _apply(path, report, category)
            removed += 1
    return removed


def purge_transient(config: Config, *, dry_run: bool = True) -> PurgeReport:
    """Remove disposable local state.

    Active approvals, unexpired operations and unexpired bulk plans are always
    kept. Jobs/results and backups use their configured retention windows.
    """
    report = PurgeReport(dry_run=bool(dry_run))

    _purge_json_by_expiry(approval_root(config), "apr_*.json", "expired approvals", report)
    _purge_json_by_expiry(operation_root(config), "op_*.json", "expired operations", report)

    plans = bulk_root(config) / "plans"
    if dry_run:
        _purge_json_by_expiry(plans, "*.json", "expired bulk plans", report)
    else:
        removed = cleanup_plans(config)
        if removed:
            report.counts["expired bulk plans"] = removed
    jobs = bulk_root(config) / "jobs"
    results = bulk_root(config) / "results"
    _purge_old_files(
        jobs,
        "*.json",
        "old bulk jobs",
        report,
        days=int(getattr(config, "bulk_retention_days", 7) or 0),
    )
    _purge_old_files(
        results,
        "*.jsonl",
        "old bulk results",
        report,
        days=int(getattr(config, "bulk_retention_days", 7) or 0),
    )

    backup_setting = str(getattr(config, "backup_dir", "") or "").strip()
    if backup_setting:
        backup_dir = Path(backup_setting).expanduser()
        _purge_old_files(
            backup_dir,
            "backup_*",
            "old backups",
            report,
            days=int(getattr(config, "backup_retention_days", 7) or 0),
        )
    return report
