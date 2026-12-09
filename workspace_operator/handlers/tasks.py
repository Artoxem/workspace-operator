"""Google Tasks handlers."""

import logging
from typing import Optional

from ..config import Config
from ..google_clients import api_client, mcp_call


def _service(config: Config):
    return api_client(config, "tasks", "v1")


def _mcp_tasklist_id(tasklist_id: str) -> str:
    """Google MCP uses '~default'; REST uses '@default'."""
    value = str(tasklist_id or "").strip()
    if value in ("", "@default", "~default"):
        return "~default"
    return value


def tasks_list_lists_handler(config: Config, logger: logging.Logger) -> str:
    try:
        if config.google_backend == "mcp":
            response = mcp_call(config, "tasks", "list_task_lists", {}, logger=logger)
            items = response.get("taskLists", [])
        else:
            service = _service(config)
            response = service.tasklists().list(maxResults=100).execute()
            items = response.get("items", [])
        if not items:
            return "No task lists found."
        lines = ["Task lists:"]
        for item in items:
            lines.append(f"- {item.get('title', '(untitled)')} (ID: {item.get('id')})")
        return "\n".join(lines)
    except Exception as exc:  # noqa: BLE001
        logger.error("tasks_list_lists failed: %s", exc)
        return f"Error: cannot list task lists: {exc}"


def tasks_list_handler(
    config: Config,
    logger: logging.Logger,
    tasklist_id: str = "@default",
    show_completed: bool = False,
    max_results: int = 50,
) -> str:
    try:
        limit = max(1, min(int(max_results or 50), 100))
        if config.google_backend == "mcp":
            response = mcp_call(
                config,
                "tasks",
                "list_tasks",
                {
                    "filter": {
                        "taskListId": _mcp_tasklist_id(tasklist_id),
                        "state": "ALL" if show_completed else "UNCOMPLETED",
                    },
                    "pageSize": limit,
                },
                logger=logger,
            )
            items = response.get("tasks", [])
        else:
            service = _service(config)
            response = (
                service.tasks()
                .list(
                    tasklist=tasklist_id or "@default",
                    showCompleted=bool(show_completed),
                    maxResults=limit,
                )
                .execute()
            )
            items = response.get("items", [])
        if not items:
            return "No tasks found."
        lines = [f"Tasks in {tasklist_id or '@default'}:"]
        for item in items:
            completed = item.get("completed") if config.google_backend == "mcp" else item.get("status") == "completed"
            status = "x" if completed else " "
            due = (
                item.get("deadlineDate") or item.get("scheduledDate")
                if config.google_backend == "mcp"
                else item.get("due")
            )
            due_text = f" — due {due[:10]}" if isinstance(due, str) else ""
            lines.append(f"- [{status}] {item.get('title', '(untitled)')}{due_text} (ID: {item.get('id')})")
        return "\n".join(lines)
    except Exception as exc:  # noqa: BLE001
        logger.error("tasks_list failed: %s", exc)
        return f"Error: cannot list tasks: {exc}"


def tasks_create_handler(
    config: Config,
    logger: logging.Logger,
    title: str,
    notes: Optional[str] = None,
    due: Optional[str] = None,
    tasklist_id: str = "@default",
) -> str:
    try:
        if not title or not str(title).strip():
            return "Error: title is required."
        if config.google_backend == "mcp":
            arguments: dict = {
                "title": str(title).strip(),
                "taskListId": _mcp_tasklist_id(tasklist_id),
            }
            if notes:
                arguments["description"] = str(notes)
            if due:
                raw_due = str(due).strip()
                if len(raw_due) < 10 or raw_due[4:5] != "-" or raw_due[7:8] != "-":
                    return "Error: due must be a date in YYYY-MM-DD format in MCP mode."
                arguments["deadlineDate"] = raw_due[:10]
            task = mcp_call(config, "tasks", "create_task", arguments, logger=logger)
            return f"Task created: {task.get('title')} (ID: {task.get('id')}) in {tasklist_id or '@default'}"

        body = {"title": str(title).strip()}
        if notes:
            body["notes"] = str(notes)
        if due:
            body["due"] = str(due)
        service = _service(config)
        task = service.tasks().insert(tasklist=tasklist_id or "@default", body=body).execute()
        return f"Task created: {task.get('title')} (ID: {task.get('id')}) in {tasklist_id or '@default'}"
    except Exception as exc:  # noqa: BLE001
        logger.error("tasks_create failed: %s", exc)
        return f"Error: cannot create task: {exc}"


def tasks_complete_handler(
    config: Config,
    logger: logging.Logger,
    task_id: str,
    tasklist_id: str = "@default",
) -> str:
    try:
        if not task_id:
            return "Error: task_id is required."
        if config.google_backend == "mcp":
            task = mcp_call(
                config,
                "tasks",
                "complete_task",
                {"taskId": task_id},
                logger=logger,
            )
            return f"Task completed: {task.get('title')} (ID: {task.get('id')})"

        service = _service(config)
        task = (
            service.tasks()
            .patch(
                tasklist=tasklist_id or "@default",
                task=task_id,
                body={"status": "completed"},
            )
            .execute()
        )
        return f"Task completed: {task.get('title')} (ID: {task.get('id')})"
    except Exception as exc:  # noqa: BLE001
        logger.error("tasks_complete failed: %s", exc)
        return f"Error: cannot complete task: {exc}"
