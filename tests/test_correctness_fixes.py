"""Regression tests for correctness fixes from the audit."""

import logging
from datetime import timezone
from types import SimpleNamespace
from unittest import mock

from workspace_operator.config import Config
from workspace_operator.handlers import compare, search, sheets, sheets_more
from workspace_operator.handlers.gmail import gmail_label_apply_handler
from workspace_operator.handlers.gmail_labels import modify_messages_handler

LOGGER = logging.getLogger("test.correctness")


def test_sort_range_uses_relative_dimension_index():
    with (
        mock.patch.object(sheets_more, "_properties", return_value=[{"sheetId": 7, "title": "S"}]),
        mock.patch.object(sheets_more, "batch_update_spreadsheet") as batch,
    ):
        result = sheets_more.sort_range_handler(
            None, LOGGER, "sid", "S!B2:D10", column=1, ascending=True
        )
    assert result.startswith("Sorted")
    request = batch.call_args.args[3][0]["sortRange"]
    assert request["range"]["startColumnIndex"] == 1
    assert request["sortSpecs"][0]["dimensionIndex"] == 0


def test_compare_tables_matches_reordered_headers_by_name():
    diff = compare.diff_tables(
        [["ID", "Price"], ["1", "10"]],
        [["Price", "ID"], ["10", "1"]],
        key_column="ID",
    )
    assert diff["added"] == []
    assert diff["removed"] == []
    assert diff["changed"] == []
    assert diff["unchanged"] == 1


def test_parse_iso_makes_date_only_values_utc_aware():
    parsed = search._parse_iso("2026-03-02")
    assert parsed is not None
    assert parsed.tzinfo == timezone.utc


def test_find_replace_uses_native_request_for_formula_safety():
    config = SimpleNamespace(google_backend="mcp")
    meta = {"sheets": [{"properties": {"sheetId": 5, "title": "Sheet1"}}]}
    with (
        mock.patch.object(sheets, "get_spreadsheet_content", return_value=meta),
        mock.patch.object(
            sheets,
            "batch_update_spreadsheet",
            return_value={"replies": [{"findReplace": {"occurrencesChanged": 2}}]},
        ) as batch,
        mock.patch.object(sheets, "get_values") as get_values,
    ):
        result = sheets.sheet_find_replace_handler(
            config, LOGGER, "sid", "Sheet1!A1:B2", "old", "new",
            dry_run=False, match_case=True,
        )
    get_values.assert_not_called()
    request = batch.call_args.args[3][0]["findReplace"]
    assert request["find"] == "old"
    assert request["replacement"] == "new"
    assert request["matchCase"] is True
    assert request["range"]["sheetId"] == 5
    assert "2" in result


def test_find_replace_dry_run_does_not_write_and_backslash_is_literal():
    config = SimpleNamespace(google_backend="mcp")
    with (
        mock.patch.object(sheets, "get_values", return_value={"values": [["old"]]}),
        mock.patch.object(sheets, "batch_update_spreadsheet") as batch,
    ):
        result = sheets.sheet_find_replace_handler(
            config, LOGGER, "sid", "A1:A1", "old", r"\1", dry_run=True
        )
    assert "DRY RUN" in result
    batch.assert_not_called()
    assert sheets._replace_ci("a", "a", r"\1") == r"\1"


def _mcp_config():
    return Config(
        client_secrets_file="x", token_file="x", backup_dir="x", log_file=None,
        mcp_auth_token=None, scopes=[], google_backend="mcp",
    )


def test_label_apply_dry_run_does_not_create_a_missing_label():
    with mock.patch(
        "workspace_operator.handlers.gmail.mcp_call", return_value={"labels": []}
    ) as call:
        result = gmail_label_apply_handler(
            _mcp_config(), LOGGER, ["m1"], "New label", dry_run=True
        )
    assert "Error" in result
    tools = [entry.args[2] for entry in call.call_args_list]
    assert tools == ["list_labels"]


def test_partial_label_failure_is_reported_as_an_error():
    with mock.patch(
        "workspace_operator.handlers.gmail_labels.mcp_call",
        side_effect=[{"messageId": "m1"}, RuntimeError("quota")],
    ):
        result = modify_messages_handler(
            _mcp_config(), LOGGER, ["m1", "m2"], add_labels=["STARRED"], dry_run=False
        )
    assert result.startswith("Error:")
