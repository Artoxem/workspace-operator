"""Pilot routing through Google's managed Workspace MCP endpoints."""

import json
import logging
import os
from unittest import mock

import pytest
from mcp import types

import workspace_operator.google_clients as google_clients
from workspace_operator.config import Config, load_config
from workspace_operator.handlers.calendar import (
    list_calendars_handler,
    list_events_handler,
)
from workspace_operator.handlers.docs import read_doc_handler
from workspace_operator.handlers.drive import (
    drive_list_permissions_handler,
    drive_search_advanced_handler,
)
from workspace_operator.handlers.drive_extra import get_metadata_handler
from workspace_operator.handlers.gmail import read_email_handler
from workspace_operator.handlers.gmail_filters import list_filters_handler
from workspace_operator.handlers.gmail_labels import list_labels_handler
from workspace_operator.handlers.gmail_threads import (
    _format_mcp_thread,
    gmail_get_thread_handler,
)
from workspace_operator.handlers.sheets import (
    get_spreadsheet_meta_handler,
    read_sheet_handler,
)
from workspace_operator.handlers.tasks import (
    tasks_list_handler,
    tasks_list_lists_handler,
)

LOGGER = logging.getLogger("test.google-mcp-pilot")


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


def test_mcp_result_returns_structured_content():
    result = types.CallToolResult.model_validate(
        {"content": [], "structuredContent": {"calendars": []}}
    )

    assert google_clients._mcp_result_payload(
        result, "calendar", "list_calendars"
    ) == {"calendars": []}


def test_mcp_result_surfaces_tool_errors():
    result = types.CallToolResult.model_validate(
        {
            "content": [{"type": "text", "text": "Calendar MCP API is disabled"}],
            "isError": True,
        }
    )

    with pytest.raises(RuntimeError, match="Calendar MCP API is disabled"):
        google_clients._mcp_result_payload(result, "calendar", "list_calendars")


def test_mcp_result_surfaces_confirmation_instead_of_falling_back():
    result = types.InputRequiredResult.model_validate(
        {
            "resultType": "input_required",
            "inputRequests": {
                "approval": {
                    "method": "elicitation/create",
                    "params": {
                        "mode": "form",
                        "message": "Approve this read?",
                        "requestedSchema": {"type": "object", "properties": {}},
                    },
                }
            },
            "requestState": "opaque-state",
        }
    )

    with pytest.raises(google_clients.GoogleMcpConfirmationRequired) as exc:
        google_clients._mcp_result_payload(result, "gmail", "get_thread")

    assert exc.value.request_state == "opaque-state"
    assert "approval" in exc.value.input_requests


def test_mcp_call_delegates_to_the_async_runner():
    config = mcp_config()
    def fake_run(coro, timeout=None):
        coro.close()
        return {"calendars": []}

    with mock.patch.object(google_clients._RUNNER, "run", side_effect=fake_run) as run:
        result = google_clients.mcp_call(config, "calendar", "list_calendars")

    assert result == {"calendars": []}
    run.assert_called_once()


def test_calendar_list_uses_mcp_without_calling_rest():
    config = mcp_config()
    with mock.patch(
        "workspace_operator.handlers.calendar.mcp_call",
        create=True,
        return_value={"calendars": [{"id": "primary", "summary": "Work"}]},
    ) as call, mock.patch(
        "workspace_operator.handlers.calendar.api_client",
        side_effect=AssertionError("REST must not be called"),
    ):
        result = list_calendars_handler(config, LOGGER)

    assert "Calendars (1):" in result
    assert "Work" in result
    assert "ID: primary" in result
    call.assert_called_once_with(config, "calendar", "list_calendars")


def test_calendar_mcp_error_does_not_fall_back_to_rest():
    config = mcp_config()
    with mock.patch(
        "workspace_operator.handlers.calendar.mcp_call",
        create=True,
        side_effect=RuntimeError("MCP unavailable"),
    ), mock.patch("workspace_operator.handlers.calendar.api_client") as rest:
        result = list_calendars_handler(config, LOGGER)

    assert result == "Error listing calendars: MCP unavailable"
    rest.assert_not_called()


def test_gmail_labels_uses_mcp_field_names_without_calling_rest():
    config = mcp_config()
    with mock.patch(
        "workspace_operator.handlers.gmail_labels.mcp_call",
        create=True,
        return_value={
            "labels": [
                {"labelId": "INBOX", "name": "INBOX", "labelType": "SYSTEM"},
                {"labelId": "Label_7", "name": "Projects", "labelType": "USER"},
            ]
        },
    ) as call, mock.patch(
        "workspace_operator.handlers.gmail_labels.api_client",
        side_effect=AssertionError("REST must not be called"),
    ):
        result = list_labels_handler(config, LOGGER)

    assert "Labels (2):" in result
    assert "Projects (ID: Label_7)" in result
    assert "INBOX (ID: INBOX)" in result
    call.assert_called_once_with(config, "gmail", "list_labels")


def test_drive_search_preserves_query_and_limit_on_mcp():
    config = mcp_config()
    with mock.patch(
        "workspace_operator.handlers.drive.mcp_call",
        create=True,
        return_value={
            "files": [
                {
                    "id": "f1",
                    "title": "Roadmap",
                    "mimeType": "application/vnd.google-apps.document",
                    "owner": "owner@example.com",
                    "modifiedTime": "2026-12-08T10:00:00Z",
                }
            ]
        },
    ) as call, mock.patch(
        "workspace_operator.handlers.drive.api_client",
        side_effect=AssertionError("REST must not be called"),
    ):
        result = drive_search_advanced_handler(config, LOGGER, "trashed = false", 500)

    assert "Roadmap" in result
    assert "ID: f1" in result
    assert "owner=owner@example.com" in result
    call.assert_called_once_with(
        config,
        "drive",
        "search_files",
        {
            "query": "trashed = false",
            "pageSize": 100,
            "excludeContentSnippets": True,
        },
    )


def test_mcp_urls_cover_supported_services_and_self_endpoint():
    assert (
        google_clients._mcp_url("gmail")
        == "https://gmailmcp.googleapis.com/mcp/v1"
    )
    assert (
        google_clients._mcp_url("gmail", "v1self")
        == "https://gmailmcp.googleapis.com/mcp/v1self"
    )
    with pytest.raises(google_clients.GoogleMcpError, match="Unknown Google MCP service"):
        google_clients._mcp_url("unknown")


def test_google_backend_loads_from_config_file(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"google_backend": "mcp"}), encoding="utf-8")
    with mock.patch.dict(os.environ, {}, clear=True):
        config = load_config(str(path))
    assert config.google_backend == "mcp"


def test_google_approval_wait_loads_from_config_file(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"google_approval_wait": 7}), encoding="utf-8")
    with mock.patch.dict(os.environ, {}, clear=True):
        config = load_config(str(path))
    assert config.google_approval_wait == 7


def test_google_backend_rejects_unknown_values(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"google_backend": "auto"}), encoding="utf-8")
    with mock.patch.dict(os.environ, {}, clear=True), pytest.raises(
        ValueError, match="google_backend"
    ):
        load_config(str(path))

def test_mcp_thread_format_includes_body_and_labels():
    thread = {
        "id": "t1",
        "messages": [
            {
                "id": "m1",
                "date": "Mon, 1 Dec 2025 10:00:00 +0000",
                "sender": "sender@example.com",
                "subject": "Hello",
                "labelIds": ["INBOX", "UNREAD"],
                "attachments": [{"filename": "report.pdf"}],
                "plaintextBody": "Body text",
            }
        ],
    }

    result = _format_mcp_thread(thread, "t1", include_body=True)

    assert "Thread: Hello" in result
    assert "ID: t1 | messages: 1" in result
    assert "labels: INBOX" in result
    assert "attachments: report.pdf" in result
    assert "Body text" in result


def test_gmail_thread_uses_mcp_without_rest():
    thread = {
        "id": "t1",
        "messages": [
            {
                "id": "m1",
                "date": "Mon, 1 Dec 2025 10:00:00 +0000",
                "sender": "sender@example.com",
                "subject": "Hello",
                "labelIds": [],
            }
        ],
    }
    with mock.patch(
        "workspace_operator.handlers.gmail_threads.mcp_call", return_value=thread
    ) as call, mock.patch(
        "workspace_operator.handlers.gmail_threads.api_client",
        side_effect=AssertionError("REST must not be called"),
    ):
        result = gmail_get_thread_handler(
            mcp_config(), LOGGER, thread_id="t1", include_body=False
        )

    assert "Thread: Hello" in result
    call.assert_called_once_with(
        mcp_config(),
        "gmail",
        "get_thread",
        {"threadId": "t1", "messageFormat": "PLAIN_TEXT"},
        logger=LOGGER,
    )

def test_calendar_events_use_mcp_without_rest():
    sample = {
        "events": [
            {
                "id": "e1",
                "summary": "Planning",
                "start": {"dateTime": "2026-12-10T09:00:00+00:00"},
                "end": {"dateTime": "2026-12-10T10:00:00+00:00"},
            }
        ]
    }
    with mock.patch(
        "workspace_operator.handlers.calendar.mcp_call", return_value=sample
    ) as call, mock.patch(
        "workspace_operator.handlers.calendar.api_client",
        side_effect=AssertionError("REST must not be called"),
    ):
        result = list_events_handler(mcp_config(), LOGGER, max_results=5)

    assert "Upcoming events:" in result
    assert "Planning" in result
    assert "ID: e1" in result
    args = call.call_args.args
    kwargs = call.call_args.kwargs
    assert args[:3] == (mcp_config(), "calendar", "list_events")
    assert args[3]["calendarId"] == "primary"
    assert args[3]["pageSize"] == 5
    assert args[3]["orderBy"] == "startTime"
    assert "startTime" in args[3] and "endTime" in args[3]
    assert kwargs["logger"] is LOGGER


def test_gmail_read_message_uses_mcp_without_rest():
    sample = {
        "id": "m1",
        "sender": "sender@example.com",
        "toRecipients": ["recipient@example.com"],
        "date": "Mon, 1 Dec 2025 10:00:00 +0000",
        "subject": "Hello",
        "labelIds": ["INBOX", "UNREAD"],
        "attachments": [{"filename": "report.pdf"}],
        "plaintextBody": "Body text",
    }
    with mock.patch(
        "workspace_operator.handlers.gmail.mcp_call", return_value=sample
    ) as call, mock.patch(
        "workspace_operator.handlers.gmail.api_client",
        side_effect=AssertionError("REST must not be called"),
    ):
        result = read_email_handler(mcp_config(), LOGGER, "m1")

    assert "From: sender@example.com" in result
    assert "To: recipient@example.com" in result
    assert "Status: unread" in result
    assert "Attachments: report.pdf" in result
    assert "Body text" in result
    call.assert_called_once_with(
        mcp_config(),
        "gmail",
        "get_message",
        {"messageId": "m1", "messageFormat": "PLAIN_TEXT"},
        logger=LOGGER,
    )


def test_drive_metadata_uses_mcp_without_rest():
    sample = {
        "id": "f1",
        "title": "Plan",
        "mimeType": "application/vnd.google-apps.document",
        "fileSize": "123",
        "createdTime": "2026-12-01T10:00:00Z",
        "modifiedTime": "2026-12-02T10:00:00Z",
        "owner": "owner@example.com",
        "parentId": "root",
        "trashed": False,
        "viewUrl": "https://drive.example/f1",
    }
    with mock.patch(
        "workspace_operator.handlers.drive_extra.mcp_call", return_value=sample
    ) as call, mock.patch(
        "workspace_operator.handlers.drive_extra.api_client",
        side_effect=AssertionError("REST must not be called"),
    ):
        result = get_metadata_handler(mcp_config(), LOGGER, "f1")

    assert "Name: Plan" in result
    assert "Size: 123 bytes" in result
    assert "Owner: owner@example.com" in result
    assert "Parents: root" in result
    assert "not returned by Google MCP" in result
    assert "Link: https://drive.example/f1" in result
    call.assert_called_once_with(
        mcp_config(),
        "drive",
        "get_file_metadata",
        {"fileId": "f1", "excludeContentSnippets": True},
        logger=LOGGER,
    )


def test_drive_permissions_use_mcp_without_rest():
    sample = {
        "permissions": [
            {
                "id": "p1",
                "type": "user",
                "role": "writer",
                "emailAddress": "user@example.com",
            }
        ]
    }
    with mock.patch(
        "workspace_operator.handlers.drive.mcp_call", return_value=sample
    ) as call, mock.patch(
        "workspace_operator.handlers.drive.api_client",
        side_effect=AssertionError("REST must not be called"),
    ):
        result = drive_list_permissions_handler(mcp_config(), LOGGER, "f1")

    assert "Permissions for file f1:" in result
    assert "id=p1 type=user role=writer target=user@example.com" in result
    call.assert_called_once_with(
        mcp_config(),
        "drive",
        "get_file_permissions",
        {"fileId": "f1"},
        logger=LOGGER,
    )

def test_gmail_filters_use_mcp_without_rest():
    sample = {
        "filters": [
            {
                "id": "f1",
                "criteria": {"from": "boss@example.com"},
                "action": {"addLabelIds": ["Label_1"]},
            }
        ]
    }
    with mock.patch(
        "workspace_operator.handlers.gmail_filters.mcp_call", return_value=sample
    ) as call, mock.patch(
        "workspace_operator.handlers.gmail_filters.api_client",
        side_effect=AssertionError("REST must not be called"),
    ):
        result = list_filters_handler(mcp_config(), LOGGER)

    assert "Filters (1):" in result
    assert "from=boss@example.com" in result
    assert "addLabelIds=['Label_1']" in result
    call.assert_called_once_with(mcp_config(), "gmail", "list_filters", {}, logger=LOGGER)

def test_tasks_task_lists_use_mcp_without_rest():
    sample = {
        "taskLists": [
            {"id": "~default", "title": "My Tasks", "lastModified": "2026-12-09T10:00:00Z"}
        ],
        "hasMoreItems": False,
    }
    with mock.patch(
        "workspace_operator.handlers.tasks.mcp_call", return_value=sample
    ) as call, mock.patch(
        "workspace_operator.handlers.tasks.api_client",
        side_effect=AssertionError("REST must not be called"),
    ):
        result = tasks_list_lists_handler(mcp_config(), LOGGER)

    assert "Task lists:" in result
    assert "My Tasks (ID: ~default)" in result
    call.assert_called_once_with(mcp_config(), "tasks", "list_task_lists", {}, logger=LOGGER)


def test_tasks_list_uses_mcp_filters_and_default_id():
    sample = {
        "tasks": [
            {
                "id": "t1",
                "title": "Send report",
                "completed": False,
                "deadlineDate": "2026-12-10",
                "taskListId": "~default",
            }
        ]
    }
    with mock.patch(
        "workspace_operator.handlers.tasks.mcp_call", return_value=sample
    ) as call, mock.patch(
        "workspace_operator.handlers.tasks.api_client",
        side_effect=AssertionError("REST must not be called"),
    ):
        result = tasks_list_handler(
            mcp_config(), LOGGER, tasklist_id="@default", show_completed=True, max_results=10
        )

    assert "Tasks in @default:" in result
    assert "[ ] Send report — due 2026-12-10 (ID: t1)" in result
    call.assert_called_once_with(
        mcp_config(),
        "tasks",
        "list_tasks",
        {
            "filter": {"taskListId": "~default", "state": "ALL"},
            "pageSize": 10,
        },
        logger=LOGGER,
    )

def test_docs_read_uses_mcp_tabs_without_rest():
    sample = {
        "content": {
            "title": "Plan",
            "tabs": [
                {
                    "documentTab": {
                        "body": {
                            "content": [
                                {
                                    "paragraph": {
                                        "elements": [{"textRun": {"content": "Hello docs"}}]
                                    }
                                }
                            ]
                        }
                    }
                }
            ],
        }
    }
    with mock.patch(
        "workspace_operator.handlers.docs.mcp_call", return_value=sample
    ) as call, mock.patch(
        "workspace_operator.handlers.docs.api_client",
        side_effect=AssertionError("REST must not be called"),
    ):
        result = read_doc_handler(mcp_config(), LOGGER, "doc1")

    assert "Document Content (Plan):" in result
    assert "Hello docs" in result
    call.assert_called_once_with(
        mcp_config(), "docs", "read_doc", {"documentId": "doc1"}, logger=LOGGER
    )


def test_sheets_read_values_use_mcp_without_rest():
    sample = {"range": "Sheet1!A1:B2", "values": [["a", "b"], ["c", "d"]]}
    with mock.patch(
        "workspace_operator.handlers.sheets.mcp_call", return_value=sample
    ) as call, mock.patch(
        "workspace_operator.handlers.sheets.api_client",
        side_effect=AssertionError("REST must not be called"),
    ):
        result = read_sheet_handler(mcp_config(), LOGGER, "sheet1", "Sheet1!A1:B2")

    assert "Data from sheet (range Sheet1!A1:B2):" in result
    assert "| a | b |" in result
    call.assert_called_once_with(
        mcp_config(),
        "sheets",
        "get_values",
        {"spreadsheetId": "sheet1", "range": "Sheet1!A1:B2"},
        logger=LOGGER,
    )


def test_sheets_meta_uses_mcp_without_rest():
    sample = {
        "content": {
            "properties": {"title": "Budget"},
            "sheets": [
                {"properties": {"title": "2026", "sheetId": 42}},
            ],
        }
    }
    with mock.patch(
        "workspace_operator.handlers.sheets.mcp_call", return_value=sample
    ) as call, mock.patch(
        "workspace_operator.handlers.sheets.api_client",
        side_effect=AssertionError("REST must not be called"),
    ):
        result = get_spreadsheet_meta_handler(mcp_config(), LOGGER, "sheet1")

    assert "Spreadsheet: Budget (ID: sheet1)" in result
    assert "- 2026 (ID: 42)" in result
    call.assert_called_once_with(
        mcp_config(),
        "sheets",
        "get_spreadsheet",
        {
            "spreadsheetId": "sheet1",
            "fields": ["properties.title", "sheets.properties"],
        },
        logger=LOGGER,
    )
