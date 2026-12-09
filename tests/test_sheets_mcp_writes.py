"""Core Google Sheets writes through Google MCP."""

import logging
from unittest import mock

from workspace_operator.config import Config
from workspace_operator.handlers.sheets import (
    add_sheet_handler,
    append_row_handler,
    clear_range_handler,
    create_spreadsheet_handler,
    sheet_create_named_range_handler,
    update_sheet_handler,
)

LOGGER = logging.getLogger("test.sheets-mcp-writes")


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


def no_rest(module: str = "sheets"):
    return mock.patch(
        f"workspace_operator.handlers.{module}.api_client",
        side_effect=AssertionError("REST must not be called"),
    )


def test_create_spreadsheet_uses_drive_create_file():
    created = {"id": "sheet1", "title": "Budget"}
    with (
        mock.patch("workspace_operator.handlers.sheets.mcp_call", return_value=created) as call,
        no_rest(),
    ):
        result = create_spreadsheet_handler(mcp_config(), LOGGER, "Budget")

    assert result == "Created spreadsheet with ID: sheet1"
    call.assert_called_once_with(
        mcp_config(),
        "drive",
        "create_file",
        {"title": "Budget", "mimeType": "application/vnd.google-apps.spreadsheet"},
        logger=LOGGER,
    )


def test_update_values_uses_mcp_and_unwraps_content():
    with (
        mock.patch(
            "workspace_operator.handlers.sheets.mcp_call",
            return_value={"content": {"updatedCells": 2}},
        ) as call,
        no_rest(),
    ):
        result = update_sheet_handler(mcp_config(), LOGGER, "sheet1", "Sheet1!A1:B1", [["a", "b"]])

    assert result == "Successfully updated 2 cells."
    call.assert_called_once_with(
        mcp_config(),
        "sheets",
        "update_values",
        {"spreadsheetId": "sheet1", "range": "Sheet1!A1:B1", "values": [["a", "b"]]},
        logger=LOGGER,
    )


def test_append_values_uses_mcp():
    with (
        mock.patch(
            "workspace_operator.handlers.sheets.mcp_call",
            return_value={"content": {"updates": {"updatedCells": 3}}},
        ) as call,
        no_rest(),
    ):
        result = append_row_handler(mcp_config(), LOGGER, "sheet1", "Sheet1!A1", ["a", "b", "c"])

    assert result == "Successfully appended 3 cells."
    call.assert_called_once_with(
        mcp_config(),
        "sheets",
        "append_values",
        {
            "spreadsheetId": "sheet1",
            "range": "Sheet1!A1",
            "values": [["a", "b", "c"]],
        },
        logger=LOGGER,
    )


def test_add_sheet_uses_batch_update():
    with (
        mock.patch(
            "workspace_operator.handlers.sheets.mcp_call",
            return_value={"content": {"replies": [{"addSheet": {}}]}},
        ) as call,
        no_rest(),
    ):
        result = add_sheet_handler(mcp_config(), LOGGER, "sheet1", "New tab")

    assert "Added sheet 'New tab'" in result
    call.assert_called_once_with(
        mcp_config(),
        "sheets",
        "update_spreadsheet",
        {
            "spreadsheetId": "sheet1",
            "requests": [{"addSheet": {"properties": {"title": "New tab"}}}],
        },
        logger=LOGGER,
    )


def test_clear_range_uses_get_values_and_batch_clear():
    calls = []

    def fake_mcp(config, service, tool, arguments=None, logger=None):
        calls.append((tool, arguments))
        if tool == "get_values":
            return {"values": [["a", "b"]]}
        if tool == "batch_clear_values":
            return {"content": {}}
        raise AssertionError(tool)

    with (
        mock.patch("workspace_operator.handlers.sheets.mcp_call", side_effect=fake_mcp),
        no_rest(),
    ):
        result = clear_range_handler(mcp_config(), LOGGER, "sheet1", "Sheet1!A1:B1", confirm=True)

    assert "Cleared range" in result
    assert [name for name, _ in calls] == ["get_values", "batch_clear_values"]
    assert calls[1][1] == {"spreadsheetId": "sheet1", "ranges": ["Sheet1!A1:B1"]}


def test_named_range_uses_batch_update():
    with (
        mock.patch(
            "workspace_operator.handlers.sheets.mcp_call",
            return_value={"content": {"replies": [{"addNamedRange": {}}]}},
        ) as call,
        no_rest(),
    ):
        result = sheet_create_named_range_handler(mcp_config(), LOGGER, "sheet1", "Data", 42, 0, 10, 0, 2)

    assert "Named range created: Data" in result
    call.assert_called_once_with(
        mcp_config(),
        "sheets",
        "update_spreadsheet",
        {
            "spreadsheetId": "sheet1",
            "requests": [
                {
                    "addNamedRange": {
                        "namedRange": {
                            "name": "Data",
                            "range": {
                                "sheetId": 42,
                                "startRowIndex": 0,
                                "endRowIndex": 10,
                                "startColumnIndex": 0,
                                "endColumnIndex": 2,
                            },
                        }
                    }
                }
            ],
        },
        logger=LOGGER,
    )
