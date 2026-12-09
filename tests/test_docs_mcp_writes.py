"""Google Docs write operations routed through Google MCP."""

import logging
from unittest import mock

from workspace_operator.config import Config
from workspace_operator.handlers.doc_edit import replace_text_handler
from workspace_operator.handlers.doc_format import format_text_handler
from workspace_operator.handlers.doc_media import insert_image_handler
from workspace_operator.handlers.doc_tables import create_document_with_blocks
from workspace_operator.handlers.docs import append_to_doc_handler, create_doc_handler

LOGGER = logging.getLogger("test.docs-mcp-writes")

DOCUMENT = {
    "body": {
        "content": [
            {
                "startIndex": 1,
                "endIndex": 12,
                "paragraph": {
                    "elements": [
                        {
                            "startIndex": 1,
                            "textRun": {"content": "Hello world\n"},
                        }
                    ]
                },
            }
        ]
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


def test_create_doc_uses_drive_create_file():
    created = {"id": "doc1", "title": "Notes"}
    with (
        mock.patch("workspace_operator.handlers.docs.mcp_call", return_value=created) as call,
        mock.patch(
            "workspace_operator.handlers.docs.api_client",
            side_effect=AssertionError("REST must not be called"),
        ),
    ):
        result = create_doc_handler(mcp_config(), LOGGER, "Notes")

    assert result == "Created document: Notes (ID: doc1)"
    call.assert_called_once_with(
        mcp_config(),
        "drive",
        "create_file",
        {"title": "Notes", "mimeType": "application/vnd.google-apps.document"},
        logger=LOGGER,
    )


def test_append_uses_docs_update_doc():
    with (
        mock.patch("workspace_operator.handlers.docs.mcp_call", return_value={}) as call,
        mock.patch(
            "workspace_operator.handlers.docs.api_client",
            side_effect=AssertionError("REST must not be called"),
        ),
    ):
        result = append_to_doc_handler(mcp_config(), LOGGER, "doc1", "More text")

    assert result == "Successfully appended text to document."
    call.assert_called_once_with(
        mcp_config(),
        "docs",
        "update_doc",
        {
            "documentId": "doc1",
            "requests": [
                {
                    "insertText": {
                        "endOfSegmentLocation": {"segmentId": ""},
                        "text": "More text",
                    }
                }
            ],
        },
        logger=LOGGER,
    )


def test_replace_preview_and_apply_use_mcp():
    with (
        mock.patch(
            "workspace_operator.handlers.docs.mcp_call",
            side_effect=[
                {"content": DOCUMENT},
                {"content": DOCUMENT},
                {
                    "replies": [
                        {
                            "api_replies": [{"replaceAllText": {"occurrencesChanged": 1}}],
                            "errors": [],
                            "warnings": [],
                        }
                    ]
                },
            ],
        ) as call,
        mock.patch(
            "workspace_operator.handlers.docs.api_client",
            side_effect=AssertionError("REST must not be called"),
        ),
    ):
        preview = replace_text_handler(mcp_config(), LOGGER, "doc1", "Hello", "Hi")
        applied = replace_text_handler(mcp_config(), LOGGER, "doc1", "Hello", "Hi", confirm=True)

    assert "CONFIRMATION REQUIRED" in preview
    assert "1 occurrence" in preview
    assert applied == "Replaced 1 occurrence(s) in document doc1."
    assert call.call_args_list[0].args[2] == "read_doc"
    assert call.call_args_list[1].args[2] == "read_doc"
    assert call.call_args_list[2].args[2] == "update_doc"


def test_format_text_uses_mcp_read_and_update():
    with (
        mock.patch(
            "workspace_operator.handlers.docs.mcp_call",
            side_effect=[
                {"content": DOCUMENT},
                {"replies": []},
            ],
        ) as call,
        mock.patch(
            "workspace_operator.handlers.docs.api_client",
            side_effect=AssertionError("REST must not be called"),
        ),
    ):
        result = format_text_handler(mcp_config(), LOGGER, "doc1", "Hello", bold=True, confirm=True)

    assert "Styled 1 occurrence" in result
    arguments = call.call_args_list[1].args[3]
    assert arguments["documentId"] == "doc1"
    assert arguments["requests"][0]["updateTextStyle"]["textStyle"]["bold"] is True


def test_insert_image_uses_mcp_read_and_update():
    with (
        mock.patch(
            "workspace_operator.handlers.docs.mcp_call",
            side_effect=[
                {"content": DOCUMENT},
                {"replies": [{"insertInlineImage": {"objectId": "img1"}}]},
            ],
        ) as call,
        mock.patch(
            "workspace_operator.handlers.docs.api_client",
            side_effect=AssertionError("REST must not be called"),
        ),
    ):
        result = insert_image_handler(mcp_config(), LOGGER, "doc1", "https://example.com/image.png")

    assert "ID: img1" in result
    arguments = call.call_args_list[1].args[3]
    assert arguments["requests"][0]["insertInlineImage"]["uri"] == "https://example.com/image.png"


def test_create_document_with_text_uses_mcp_helpers():
    with (
        mock.patch(
            "workspace_operator.handlers.doc_tables.create_document",
            return_value={"documentId": "doc1", "title": "Notes"},
        ),
        mock.patch(
            "workspace_operator.handlers.doc_tables.get_document",
            return_value={"body": {"content": [{"endIndex": 2}]}},
        ),
        mock.patch(
            "workspace_operator.handlers.doc_tables.batch_update_document",
            return_value={"replies": []},
        ) as update,
    ):
        document_id = create_document_with_blocks(mcp_config(), LOGGER, "Notes", [("text", "Hello")])

    assert document_id == "doc1"
    update.assert_called_once_with(
        mcp_config(),
        LOGGER,
        "doc1",
        [{"insertText": {"location": {"index": 1}, "text": "Hello\n"}}],
    )
