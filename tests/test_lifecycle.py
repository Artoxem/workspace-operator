"""Lifecycle purge: only disposable, expired or old local artifacts."""

import json
import os
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from workspace_operator.config import Config
from workspace_operator.lifecycle import purge_transient

OLD = time.time() - 10 * 86400


def make_config(root: Path) -> Config:
    return Config(
        client_secrets_file="x",
        token_file="x",
        backup_dir=str(root / "backups"),
        log_file=None,
        mcp_auth_token=None,
        scopes=[],
        approval_dir=str(root / "approvals"),
        bulk_dir=str(root / "bulk"),
        operation_dir=str(root / "operations"),
        backup_retention_days=7,
        bulk_retention_days=7,
    )


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def old_file(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("old", encoding="utf-8")
    os.utime(path, (OLD, OLD))


def test_purge_dry_run_reports_but_keeps_files():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        config = make_config(root)
        now = datetime.now(timezone.utc)
        expired = (now - timedelta(days=1)).isoformat()
        future = (now + timedelta(days=1)).isoformat()

        old_approval = root / "approvals" / "apr_old.json"
        active_approval = root / "approvals" / "apr_active.json"
        write_json(old_approval, {"expires_at": expired})
        write_json(active_approval, {"expires_at": future})
        old_operation = root / "operations" / "op_old.json"
        active_operation = root / "operations" / "op_active.json"
        write_json(old_operation, {"expires_at": expired})
        write_json(active_operation, {"expires_at": future})
        old_plan = root / "bulk" / "plans" / "bp_old.json"
        write_json(old_plan, {"expires_at": expired})
        old_job = root / "bulk" / "jobs" / "job_old.json"
        write_json(old_job, {"id": "job_old"})
        os.utime(old_job, (OLD, OLD))
        old_backup = root / "backups" / "backup_old.json"
        old_file(old_backup)
        recent_backup = root / "backups" / "backup_recent.json"
        recent_backup.write_text("recent", encoding="utf-8")

        report = purge_transient(config, dry_run=True)

        assert report.dry_run is True
        assert report.counts["expired approvals"] == 1
        assert report.counts["expired operations"] == 1
        assert report.counts["expired bulk plans"] == 1
        assert report.counts["old bulk jobs"] == 1
        assert report.counts["old backups"] == 1
        for path in (
            old_approval,
            active_approval,
            old_operation,
            active_operation,
            old_plan,
            old_job,
            old_backup,
            recent_backup,
        ):
            assert path.exists()
        assert active_approval.exists()
        assert recent_backup.exists()
        assert "DATA PURGE (dry run)" in report.render()


def test_purge_apply_removes_only_expired_or_old_files():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        config = make_config(root)
        now = datetime.now(timezone.utc)
        expired = (now - timedelta(days=1)).isoformat()
        future = (now + timedelta(days=1)).isoformat()

        old_approval = root / "approvals" / "apr_old.json"
        active_approval = root / "approvals" / "apr_active.json"
        write_json(old_approval, {"expires_at": expired})
        write_json(active_approval, {"expires_at": future})
        old_operation = root / "operations" / "op_old.json"
        active_operation = root / "operations" / "op_active.json"
        write_json(old_operation, {"expires_at": expired})
        write_json(active_operation, {"expires_at": future})
        old_plan = root / "bulk" / "plans" / "bp_old.json"
        write_json(old_plan, {"expires_at": expired})
        old_job = root / "bulk" / "jobs" / "job_old.json"
        write_json(old_job, {"id": "job_old"})
        os.utime(old_job, (OLD, OLD))
        old_backup = root / "backups" / "backup_old.json"
        old_file(old_backup)
        recent_backup = root / "backups" / "backup_recent.json"
        recent_backup.write_text("recent", encoding="utf-8")

        report = purge_transient(config, dry_run=False)

        assert report.dry_run is False
        assert not old_approval.exists()
        assert not old_operation.exists()
        assert not old_plan.exists()
        assert not old_job.exists()
        assert not old_backup.exists()
        assert active_approval.exists()
        assert active_operation.exists()
        assert recent_backup.exists()
