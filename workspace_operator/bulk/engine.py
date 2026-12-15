"""Execute a bulk plan as a background job.

One process-wide registry tracks cancellation events. Job state and per-item
results are written to disk as the run progresses, so ``bulk_status`` works
from a fresh process and an interrupted job can be resumed.
"""

from __future__ import annotations

import logging
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional
from uuid import uuid4

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from ..auth import get_creds
from ..config import Config
from . import move, store
from .models import BulkError, Job, Plan

CONTROLS: Dict[str, threading.Event] = {}
THREADS: Dict[str, threading.Thread] = {}
_LOCK = threading.Lock()
_THREAD_LOCAL = threading.local()
RETRYABLE_STATUS = {403, 429, 500, 502, 503, 504}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _api(config: Config, name: str, version: str):
    service = getattr(_THREAD_LOCAL, f"api_{name}_{version}", None)
    if service is None:
        service = build(name, version, credentials=get_creds(config), cache_discovery=False)
        setattr(_THREAD_LOCAL, f"api_{name}_{version}", service)
    return service


def _service(config: Config, allow_shared: bool):
    return _api(config, "drive", "v3")


def _with_retry(operation: Callable[[], Any], logger: logging.Logger, attempts: int = 3):
    for attempt in range(attempts):
        try:
            return operation()
        except HttpError as exc:
            status = getattr(getattr(exc, "resp", None), "status", 0)
            if status in RETRYABLE_STATUS and attempt < attempts - 1:
                delay = (2 ** attempt) + random.uniform(0, 0.5)
                logger.warning("bulk: retry after HTTP %s in %.1fs", status, delay)
                time.sleep(delay)
                continue
            raise
        except (TimeoutError, ConnectionError) as exc:
            if attempt < attempts - 1:
                time.sleep((2 ** attempt) + random.uniform(0, 0.5))
                continue
            raise exc
    raise BulkError("retry loop exhausted")


def _rename(item: Dict[str, Any], options: Dict[str, Any], index: int) -> str:
    name = item.get("name", "")
    stem, dot, extension = name.rpartition(".")
    if not dot:
        stem, extension = name, ""
    suffix = f".{extension}" if extension else ""
    pattern = options.get("pattern")
    if isinstance(pattern, str) and pattern.strip():
        candidate = pattern.strip()
        candidate = candidate.replace("{name}", stem)
        candidate = candidate.replace("{ext}", suffix)
        candidate = candidate.replace("{index}", str(index))
        candidate = candidate.replace("{date}", datetime.now().strftime("%Y-%m-%d"))
    else:
        find = options.get("find")
        replace = options.get("replace")
        if not isinstance(find, str) or find == "":
            raise BulkError("rename needs either options.pattern or options.find")
        candidate = name.replace(find, str(replace or ""), 1)
    if "/" in candidate or "\\" in candidate:
        raise BulkError("new name cannot contain path separators")
    if not candidate.strip():
        raise BulkError("new name cannot be empty")
    return candidate


def _apply_item(
    config: Config,
    item: Dict[str, Any],
    action: str,
    options: Dict[str, Any],
    index: int,
    logger: logging.Logger,
    domain: str = "drive",
) -> Dict[str, Any]:
    allow_shared = bool(getattr(config, "bulk_allow_shared_drives", False))
    service = _service(config, allow_shared=allow_shared)
    file_id = item["id"]

    if action == "move":
        return _with_retry(lambda: move.apply(service.files(), item, options, allow_shared), logger)

    if action == "trash":
        if item.get("trashed"):
            return {"id": file_id, "name": item.get("name", ""), "status": "skipped"}
        _with_retry(
            lambda: service.files()
            .update(fileId=file_id, body={"trashed": True}, fields="id", supportsAllDrives=allow_shared)
            .execute(),
            logger,
        )
        return {"id": file_id, "name": item.get("name", ""), "status": "ok"}

    if action == "restore":
        if not item.get("trashed"):
            return {"id": file_id, "name": item.get("name", ""), "status": "skipped"}
        _with_retry(
            lambda: service.files()
            .update(fileId=file_id, body={"trashed": False}, fields="id", supportsAllDrives=allow_shared)
            .execute(),
            logger,
        )
        return {"id": file_id, "name": item.get("name", ""), "status": "ok"}

    if action == "rename":
        new_name = _rename(item, options, index)
        if new_name == item.get("name"):
            return {"id": file_id, "name": item.get("name", ""), "status": "skipped"}
        _with_retry(
            lambda: service.files()
            .update(fileId=file_id, body={"name": new_name}, fields="id,name", supportsAllDrives=allow_shared)
            .execute(),
            logger,
        )
        return {
            "id": file_id,
            "name": item.get("name", ""),
            "new_name": new_name,
            "previous_name": item.get("name", ""),
            "status": "ok",
        }

    if action == "rename_back":
        previous_name = item.get("previous_name")
        if not previous_name:
            raise BulkError("rename_back needs previous_name")
        current = (
            service.files()
            .get(fileId=file_id, fields="name")
            .execute()
            .get("name", "")
        )
        if current == previous_name:
            return {"id": file_id, "name": current, "status": "skipped"}
        _with_retry(
            lambda name=previous_name: service.files()  # type: ignore[misc]
            .update(fileId=file_id, body={"name": name}, fields="id,name")
            .execute(),
            logger,
        )
        return {
            "id": file_id,
            "name": current,
            "new_name": previous_name,
            "previous_name": current,
            "status": "ok",
        }

    if action == "share":
        role = str(options.get("role") or "reader")
        permission_type = str(options.get("type") or "user")
        body: Dict[str, Any] = {"role": role, "type": permission_type}
        if permission_type in ("user", "group"):
            body["emailAddress"] = options.get("email_address")
        elif permission_type == "domain":
            body["domain"] = options.get("domain")
        _with_retry(
            lambda: service.permissions()
            .create(
                fileId=file_id,
                body=body,
                sendNotificationEmail=bool(options.get("send_notification")),
                fields="id",
                supportsAllDrives=allow_shared,
            )
            .execute(),
            logger,
        )
        return {"id": file_id, "name": item.get("name", ""), "status": "ok"}

    if action == "revoke_public":
        permissions = (
            service.permissions()
            .list(fileId=file_id, fields="permissions(id,type)", supportsAllDrives=allow_shared)
            .execute()
            .get("permissions", [])
        )
        public = [entry for entry in permissions if entry.get("type") == "anyone"]
        if not public:
            return {"id": file_id, "name": item.get("name", ""), "status": "skipped"}
        for entry in public:
            _with_retry(
                lambda permission_id=entry["id"]: service.permissions()  # type: ignore[misc]
                .delete(fileId=file_id, permissionId=permission_id, supportsAllDrives=allow_shared)
                .execute(),
                logger,
            )
        return {"id": file_id, "name": item.get("name", ""), "status": "ok"}

    if domain == "docs" and action == "replace_text":
        find = str(options.get("find") or "")
        replace = str(options.get("replace") or "")
        docs_request: Dict[str, Any] = {
            "replaceAllText": {
                "containsText": {
                    "text": find,
                    "matchCase": bool(options.get("match_case")),
                },
                "replaceText": replace,
            }
        }
        response = _with_retry(
            lambda: _api(config, "docs", "v1")
            .documents()
            .batchUpdate(documentId=file_id, body={"requests": [docs_request]})
            .execute(),
            logger,
        )
        occurrences = sum(
            int(reply.get("replaceAllText", {}).get("occurrencesChanged", 0))
            for reply in response.get("replies", [])
        )
        return {
            "id": file_id,
            "name": item.get("name", ""),
            "occurrences": occurrences,
            "status": "ok",
        }

    if domain == "sheets" and action == "find_replace":
        find = str(options.get("find") or "")
        replace = str(options.get("replace") or "")
        sheet_id = options.get("sheet_id")
        request: Dict[str, Any] = {
            "findReplace": {
                "find": find,
                "replacement": replace,
                "matchCase": bool(options.get("match_case")),
                "allSheets": sheet_id is None,
            }
        }
        if sheet_id is not None:
            request["findReplace"]["sheetId"] = int(sheet_id)
        response = _with_retry(
            lambda: _api(config, "sheets", "v4")
            .spreadsheets()
            .batchUpdate(spreadsheetId=file_id, body={"requests": [request]})
            .execute(),
            logger,
        )
        replies = response.get("replies", [])
        occurrences = int(
            replies[0].get("findReplace", {}).get("occurrencesChanged", 0)
            if replies
            else 0
        )
        return {
            "id": file_id,
            "name": item.get("name", ""),
            "occurrences": occurrences,
            "status": "ok",
        }

    raise BulkError(f"unsupported action '{action}'")


def _gmail_label_changes(action: str, options: Dict[str, Any]):
    if action == "archive":
        return [], ["INBOX"]
    if action == "trash":
        return ["TRASH"], []
    if action == "restore":
        return [], ["TRASH"]
    if action == "mark_read":
        return [], ["UNREAD"]
    if action == "mark_unread":
        return ["UNREAD"], []
    if action == "label":
        return (
            list(options.get("add_label_ids") or []),
            list(options.get("remove_label_ids") or []),
        )
    raise BulkError(f"unsupported Gmail action '{action}'")


def _run_gmail(
    config: Config,
    job: Job,
    plan: Plan,
    logger: logging.Logger,
    on_finish: Optional[Callable[[Job], None]],
) -> None:
    event = CONTROLS.get(job.id)
    skip = store.completed_ids(config, job.id)
    items = [item for item in plan.items if item["id"] not in skip]
    counters = _initial_counts(config, job.id, skip)
    job.total = len(plan.items)
    job.done = counters["done"]
    job.ok = counters["ok"]
    job.skipped = counters["skipped"]
    job.failed = counters["failed"]
    store.save_job(config, job)
    add_ids, remove_ids = _gmail_label_changes(plan.action, plan.options)
    cancelled = False
    try:
        service = build("gmail", "v1", credentials=get_creds(config))
        for start in range(0, len(items), 1000):
            if event is not None and event.is_set():
                cancelled = True
                break
            chunk = items[start : start + 1000]
            message_ids = [item["id"] for item in chunk]
            try:
                _with_retry(
                    lambda ids=message_ids: service.users()  # type: ignore[misc]
                    .messages()
                    .batchModify(
                        userId="me",
                        body={
                            "ids": ids,
                            "addLabelIds": add_ids,
                            "removeLabelIds": remove_ids,
                        },
                    )
                    .execute(),
                    logger,
                )
                records = [
                    {"id": message_id, "name": "", "status": "ok"}
                    for message_id in message_ids
                ]
            except Exception as exc:  # noqa: BLE001 - chunk-level isolation
                logger.warning("bulk Gmail chunk failed: %s", exc)
                records = [
                    {
                        "id": message_id,
                        "name": "",
                        "status": "failed",
                        "error": str(exc),
                    }
                    for message_id in message_ids
                ]
            for record in records:
                store.append_result(config, job.id, record)
                job.done += 1
                if record["status"] == "ok":
                    job.ok += 1
                elif record["status"] == "skipped":
                    job.skipped += 1
                else:
                    job.failed += 1
            store.save_job(config, job)
        job.state = "cancelled" if cancelled else "completed"
        job.finished_at = now_iso()
        store.save_job(config, job)
    except Exception as exc:  # noqa: BLE001 - job-level failure
        logger.exception("bulk Gmail job %s failed: %s", job.id, exc)
        job.state = "failed"
        job.error = str(exc)
        job.finished_at = now_iso()
        store.save_job(config, job)
    finally:
        with _LOCK:
            CONTROLS.pop(job.id, None)
            THREADS.pop(job.id, None)
        if on_finish is not None:
            try:
                on_finish(job)
            except Exception:  # noqa: BLE001
                logger.exception("bulk: finish callback failed")


def _count_existing(config: Config, job_id: str) -> Dict[str, int]:
    counts = {"done": 0, "ok": 0, "skipped": 0, "failed": 0}
    for record in store.read_results(config, job_id):
        counts["done"] += 1
        status = record.get("status")
        if status == "ok":
            counts["ok"] += 1
        elif status == "skipped":
            counts["skipped"] += 1
        elif status == "failed":
            counts["failed"] += 1
    return counts


def _initial_counts(config: Config, job_id: str, completed: set) -> Dict[str, int]:
    """Counters for a fresh or resumed run, ignoring retried failed items."""
    latest: Dict[str, str] = {}
    for record in store.read_results(config, job_id):
        item_id = record.get("id")
        status = record.get("status")
        if isinstance(item_id, str) and item_id in completed and status in ("ok", "skipped"):
            latest[item_id] = status
    ok = sum(1 for status in latest.values() if status == "ok")
    skipped = sum(1 for status in latest.values() if status == "skipped")
    return {"done": ok + skipped, "ok": ok, "skipped": skipped, "failed": 0}


def _run(
    config: Config,
    job: Job,
    plan: Plan,
    logger: logging.Logger,
    on_finish: Optional[Callable[[Job], None]],
) -> None:
    if plan.domain == "gmail":
        return _run_gmail(config, job, plan, logger, on_finish)
    concurrency = max(1, min(int(getattr(config, "bulk_concurrency", 8) or 8), 16))
    event = CONTROLS.get(job.id)
    skip = store.completed_ids(config, job.id)
    items = [item for item in plan.items if item["id"] not in skip]
    counters = _initial_counts(config, job.id, skip)
    job.done = counters["done"]
    job.ok = counters["ok"]
    job.skipped = counters["skipped"]
    job.failed = counters["failed"]
    job.total = len(plan.items)
    store.save_job(config, job)

    cancelled = False
    processed = 0

    def record_outcome(item: Dict[str, Any], future) -> None:
        """Persist the outcome of one finished future and update the counters."""
        nonlocal processed
        try:
            record = future.result()
        except BulkError as exc:
            record = {
                "id": item["id"],
                "name": item.get("name", ""),
                "status": "failed",
                "error": str(exc),
            }
        except HttpError as exc:
            record = {
                "id": item["id"],
                "name": item.get("name", ""),
                "status": "failed",
                "error": f"HTTP {getattr(getattr(exc, 'resp', None), 'status', '?')}: {exc}",
            }
        except Exception as exc:  # noqa: BLE001 - isolate one bad item
            record = {
                "id": item["id"],
                "name": item.get("name", ""),
                "status": "failed",
                "error": str(exc),
            }

        store.append_result(config, job.id, record)
        processed += 1
        job.done += 1
        if record["status"] == "ok":
            job.ok += 1
        elif record["status"] == "skipped":
            job.skipped += 1
        else:
            job.failed += 1
        if processed % 25 == 0:
            store.save_job(config, job)

    try:
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = {
                pool.submit(
                    _apply_item,
                    config,
                    item,
                    plan.action,
                    plan.options,
                    index,
                    logger,
                    plan.domain,
                ): item
                for index, item in enumerate(items, start=1)
            }
            recorded = set()
            for future in as_completed(futures):
                if event is not None and event.is_set():
                    cancelled = True
                    break
                record_outcome(futures[future], future)
                recorded.add(future)

            if cancelled:
                # Drop what has not started. Whatever is already running will still
                # change Google data, so its outcome must be recorded too: resume
                # would otherwise repeat it and undo would not know about it.
                for pending in futures:
                    pending.cancel()
                for future, item in futures.items():
                    if future in recorded or future.cancelled():
                        continue
                    future.exception()  # wait for the in-flight call to finish
                    record_outcome(item, future)

        job.state = "cancelled" if cancelled else "completed"
        job.finished_at = now_iso()
        store.save_job(config, job)
    except Exception as exc:  # noqa: BLE001 - job-level failure
        logger.exception("bulk job %s failed: %s", job.id, exc)
        job.state = "failed"
        job.error = str(exc)
        job.finished_at = now_iso()
        store.save_job(config, job)
    finally:
        with _LOCK:
            CONTROLS.pop(job.id, None)
            THREADS.pop(job.id, None)
        if on_finish is not None:
            try:
                on_finish(job)
            except Exception:  # noqa: BLE001 - audit must not break the job
                logger.exception("bulk: finish callback failed")


def start_job(
    config: Config,
    plan: Plan,
    logger: logging.Logger,
    on_finish: Optional[Callable[[Job], None]] = None,
    resume_job_id: Optional[str] = None,
) -> Job:
    move_digest = store.plan_digest(plan) if (plan.domain, plan.action) == ("drive", "move") else None
    if resume_job_id:
        job = store.load_job(config, resume_job_id)
        if job.state not in ("interrupted", "failed", "cancelled"):
            raise BulkError(f"Job '{job.id}' is '{job.state}', nothing to resume.")
        if (job.plan_id, job.domain, job.action) != (plan.id, plan.domain, plan.action):
            raise BulkError("The resume job does not belong to this plan.")
        if move_digest is not None and job.plan_digest != move_digest:
            raise BulkError("The resume job does not belong to this exact move snapshot.")
        job.state = "running"
        job.finished_at = None
        job.error = None
        store.save_job(config, job)
    else:
        job = Job(
            id=f"bj_{uuid4().hex[:10]}",
            plan_id=plan.id,
            domain=plan.domain,
            action=plan.action,
            total=len(plan.items),
            started_at=now_iso(),
            plan_digest=move_digest,
        )
        job.result_file = str(store.result_path(config, job.id))
        store.save_job(config, job)

    if not job.result_file:
        job.result_file = str(store.result_path(config, job.id))

    event = threading.Event()
    with _LOCK:
        CONTROLS[job.id] = event
        thread = threading.Thread(
            target=_run,
            args=(config, job, plan, logger, on_finish),
            name=f"bulk-{job.id}",
            daemon=True,
        )
        THREADS[job.id] = thread
    thread.start()
    return job


def cancel_job(config: Config, job_id: str) -> Job:
    job = store.load_job(config, job_id)
    if job.state not in ("running", "cancelling"):
        raise BulkError(f"Job '{job.id}' is '{job.state}' and cannot be cancelled.")
    with _LOCK:
        event = CONTROLS.get(job.id)
    if event is None:
        # The thread is gone (server restarted): mark it interrupted.
        job.state = "interrupted"
        store.save_job(config, job)
        raise BulkError(
            f"Job '{job.id}' is no longer running (interrupted); resume it instead."
        )
    event.set()
    job.state = "cancelling"
    store.save_job(config, job)
    return job


def is_live(job_id: str) -> bool:
    with _LOCK:
        return job_id in CONTROLS
