"""Sheets formatting, structure and pivot through Google MCP."""

import logging
from unittest import mock

from workspace_operator.config import Config
from workspace_operator.handlers.formatting import format_sheet_handler
from workspace_operator.handlers.sheets_pivot import add_pivot_table_handler
from workspace_operator.handlers.sheets_structure import insert_rows_handler

LOGGER = logging.getLogger("test.sheets-mcp-formatting")
META = {
    "content": {
        "properties": {"title": "Budget"},
        "sheets": [
            {
                "properties": {
                    "sheetId": 42,
                    "title": "Data",
                    "gridProperties": {"rowCount": 100, "columnCount": 10},
                }
            }
        ],
    }
}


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


def test_format_sheet_uses_batch_update():
    with (
        mock.patch(
            "workspace_operator.handlers.sheets.mcp_call",
            side_effect=[META, {"content": {"replies": []}}],
        ) as call,
        no_rest("sheets"),
    ):
        result = format_sheet_handler(
            mcp_config(),
            LOGGER,
            "sheet1",
            sheet_name="Data",
            range_name="A1:B1",
            bold=True,
            background_color="#FFF2CC",
        )

    assert "Formatted 'Data' A1:B1" in result
    update_args = call.call_args_list[1].args[3]
    assert update_args["spreadsheetId"] == "sheet1"
    assert update_args["requests"]
    cell = update_args["requests"][0]["repeatCell"]["cell"]
    assert cell["userEnteredFormat"]["textFormat"]["bold"] is True


def test_insert_rows_uses_batch_update():
    with (
        mock.patch(
            "workspace_operator.handlers.sheets.mcp_call",
            side_effect=[META, {"content": {"replies": []}}],
        ) as call,
        no_rest("sheets"),
    ):
        result = insert_rows_handler(mcp_config(), LOGGER, "sheet1", sheet_name="Data", start_row=2, count=1)

    assert "Inserted 1 row(s)" in result
    args = call.call_args_list[1].args[3]
    assert args["requests"] == [
        {
            "insertDimension": {
                "range": {
                    "sheetId": 42,
                    "dimension": "ROWS",
                    "startIndex": 1,
                    "endIndex": 2,
                },
                "inheritFromBefore": False,
            }
        }
    ]


def test_pivot_creates_sheet_and_writes_pivot_table():
    add_sheet = {"content": {"replies": [{"addSheet": {"properties": {"sheetId": 99, "title": "Pivot"}}}]}}
    with (
        mock.patch(
            "workspace_operator.handlers.sheets.mcp_call",
            side_effect=[META, add_sheet, {"content": {"replies": []}}],
        ) as call,
        no_rest("sheets"),
    ):
        result = add_pivot_table_handler(
            mcp_config(),
            LOGGER,
            "sheet1",
            "Data!A1:B3",
            rows=[1],
            values=[2],
            target_sheet_name="Pivot",
            sheet_name="Data",
        )

    assert "Pivot table created on sheet 'Pivot'" in result
    assert call.call_args_list[1].args[3]["requests"][0]["addSheet"] == {"properties": {"title": "Pivot"}}
    update = call.call_args_list[2].args[3]["requests"][0]
    assert update["updateCells"]["range"]["sheetId"] == 99
