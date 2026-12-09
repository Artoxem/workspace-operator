"""Google Tasks create/complete routed through Google MCP."""

import logging
from unittest import mock

from workspace_operator.config import Config
from workspace_operator.handlers.tasks import tasks_complete_handler, tasks_create_handler

LOGGER = logging.getLogger("test.tasks-mcp-writes")


def mcp_config() -> Config:
    return Config(
        client_secrets_file="x",
        token_file="x",
        backup_dir="x",
        log_file=None,
        mcp_auth_token=None,
        scopes=[],
        google_backend="mcp",
    )


def no_rest(module: str):
    return mock.patch(
        f"workspace_operator.handlers.{module}.api_client",
        side_effect=AssertionError("REST must not be called"),
    )


def test_create_task_maps_notes_due_and_default_list():
    task = {"id": "t1", "title": "Prepare report"}
    with (
        mock.patch("workspace_operator.handlers.tasks.mcp_call", return_value=task) as call,
        no_rest("tasks"),
    ):
        result = tasks_create_handler(
            mcp_config(),
            LOGGER,
            "Prepare report",
            notes="Draft first",
            due="2026-12-15T10:00:00+03:00",
        )

    assert result == "Task created: Prepare report (ID: t1) in @default"
    call.assert_called_once_with(
        mcp_config(),
        "tasks",
        "create_task",
        {
            "title": "Prepare report",
            "taskListId": "~default",
            "description": "Draft first",
            "deadlineDate": "2026-12-15",
        },
        logger=LOGGER,
    )


def test_create_task_rejects_non_date_due_in_mcp_mode():
    with (
        mock.patch("workspace_operator.handlers.tasks.mcp_call") as call,
        no_rest("tasks"),
    ):
        result = tasks_create_handler(mcp_config(), LOGGER, "Prepare report", due="tomorrow")

    assert "YYYY-MM-DD" in result
    call.assert_not_called()


def test_complete_task_uses_native_tool_without_tasklist():
    task = {"id": "t1", "title": "Prepare report", "completed": "2026-12-09"}
    with (
        mock.patch("workspace_operator.handlers.tasks.mcp_call", return_value=task) as call,
        no_rest("tasks"),
    ):
        result = tasks_complete_handler(mcp_config(), LOGGER, "t1", tasklist_id="list-1")

    assert result == "Task completed: Prepare report (ID: t1)"
    call.assert_called_once_with(
        mcp_config(),
        "tasks",
        "complete_task",
        {"taskId": "t1"},
        logger=LOGGER,
    )


def test_task_mcp_error_does_not_fall_back_to_rest():
    with (
        mock.patch(
            "workspace_operator.handlers.tasks.mcp_call",
            side_effect=RuntimeError("MCP unavailable"),
        ),
        no_rest("tasks"),
    ):
        result = tasks_create_handler(mcp_config(), LOGGER, "Prepare report")

    assert result == "Error: cannot create task: MCP unavailable"
