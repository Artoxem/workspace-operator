"""compare_tables reads both sides through Sheets MCP."""

import logging
from unittest import mock

from workspace_operator.config import Config
from workspace_operator.handlers.compare import compare_tables_handler

LOGGER = logging.getLogger("test.compare-mcp")


def test_compare_tables_uses_mcp_values():
    config = Config(
        client_secrets_file="x",
        token_file="x",
        backup_dir="x",
        log_file=None,
        mcp_auth_token=None,
        scopes=[],
        google_backend="mcp",
    )
    with mock.patch(
        "workspace_operator.handlers.compare.get_values",
        side_effect=[
            {"values": [["id", "price"], ["1", "10"]]},
            {"values": [["id", "price"], ["1", "12"]]},
        ],
    ) as values:
        result = compare_tables_handler(
            config,
            LOGGER,
            "sheet1",
            "A1:B2",
            "A1:B2",
            key_column="id",
        )

    assert "changed: 1" in result
    assert values.call_count == 2
