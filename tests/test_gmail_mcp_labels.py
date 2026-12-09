"""Gmail labels, filters and Trash through Google's managed MCP tools."""

import logging
from unittest import mock

from workspace_operator.config import Config
from workspace_operator.handlers.gmail import (
    delete_email_handler,
    gmail_archive_handler,
    gmail_label_apply_handler,
)
from workspace_operator.handlers.gmail_filters import create_filter_handler
from workspace_operator.handlers.gmail_labels import (
    create_label_handler,
    modify_messages_handler,
)

LOGGER = logging.getLogger("test.gmail-mcp-labels")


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


def test_create_label_maps_public_spellings_to_mcp_enums():
    created = {"labelId": "Label_1", "name": "Projects/Alpha"}
    with (
        mock.patch("workspace_operator.handlers.gmail_labels.mcp_call", return_value=created) as call,
        no_rest("gmail_labels"),
    ):
        result = create_label_handler(
            mcp_config(),
            LOGGER,
            "Projects/Alpha",
            label_list_visibility="labelHide",
            message_list_visibility="hide",
        )

    assert "ID: Label_1" in result
    call.assert_called_once_with(
        mcp_config(),
        "gmail",
        "create_label",
        {
            "displayName": "Projects/Alpha",
            "labelListVisibility": "LABEL_HIDE",
            "messageListVisibility": "HIDE",
        },
        logger=LOGGER,
    )


def test_modify_messages_updates_each_message_atomically():
    with (
        mock.patch(
            "workspace_operator.handlers.gmail_labels.mcp_call",
            return_value={"messageId": "m1", "labelIds": ["STARRED"]},
        ) as call,
        no_rest("gmail_labels"),
    ):
        result = modify_messages_handler(
            mcp_config(),
            LOGGER,
            ["m1", "m2"],
            add_labels=["STARRED"],
            remove_labels=["UNREAD"],
            dry_run=False,
        )

    assert result == "Updated 2 message(s): added 1 label(s), removed 1."
    assert call.call_count == 2
    call.assert_any_call(
        mcp_config(),
        "gmail",
        "update_message_labels",
        {"messageId": "m1", "addLabelIds": ["STARRED"], "removeLabelIds": ["UNREAD"]},
        logger=LOGGER,
    )


def test_modify_messages_rejects_trash_and_spam_without_native_workaround():
    with (
        mock.patch("workspace_operator.handlers.gmail_labels.mcp_call") as call,
        no_rest("gmail_labels"),
    ):
        result = modify_messages_handler(mcp_config(), LOGGER, ["m1"], add_labels=["TRASH"], dry_run=False)

    assert "cannot add or remove TRASH" in result
    call.assert_not_called()


def test_modify_messages_stops_after_partial_failure():
    with (
        mock.patch(
            "workspace_operator.handlers.gmail_labels.mcp_call",
            side_effect=[{"messageId": "m1"}, RuntimeError("quota")],
        ),
        no_rest("gmail_labels"),
    ):
        result = modify_messages_handler(mcp_config(), LOGGER, ["m1", "m2"], add_labels=["STARRED"], dry_run=False)

    assert "Updated 1 of 2 message(s)" in result
    assert "quota" in result


def test_label_apply_dry_run_resolves_label_but_does_not_modify():
    labels = {"labels": [{"labelId": "Label_1", "name": "Work"}]}
    with (
        mock.patch("workspace_operator.handlers.gmail.mcp_call", return_value=labels) as call,
        no_rest("gmail"),
    ):
        result = gmail_label_apply_handler(mcp_config(), LOGGER, ["m1"], "Work", dry_run=True)

    assert "DRY RUN" in result
    call.assert_called_once_with(mcp_config(), "gmail", "list_labels", {}, logger=LOGGER)


def test_label_apply_creates_missing_label_and_labels_messages():
    def fake(config, service, tool, arguments=None, logger=None):
        if tool == "list_labels":
            return {"labels": []}
        if tool == "create_label":
            assert arguments == {"displayName": "New label"}
            return {"labelId": "Label_9", "name": "New label"}
        assert tool == "label_message"
        return {}

    with (
        mock.patch("workspace_operator.handlers.gmail.mcp_call", side_effect=fake) as call,
        no_rest("gmail"),
    ):
        result = gmail_label_apply_handler(mcp_config(), LOGGER, ["m1"], "New label", dry_run=False)

    assert result == "✅ Label 'New label' applied to 1 message(s)."
    assert call.call_args_list[-1].args == (
        mcp_config(),
        "gmail",
        "label_message",
        {"messageId": "m1", "labelIds": ["Label_9"]},
    )


def test_delete_email_confirmation_does_not_touch_google():
    with (
        mock.patch("workspace_operator.handlers.gmail.mcp_call") as call,
        no_rest("gmail"),
    ):
        result = delete_email_handler(mcp_config(), LOGGER, "m1", confirm=False)

    assert "CONFIRMATION REQUIRED" in result
    call.assert_not_called()


def test_delete_email_uses_native_trash_message():
    with (
        mock.patch("workspace_operator.handlers.gmail.mcp_call", return_value={}) as call,
        no_rest("gmail"),
    ):
        result = delete_email_handler(mcp_config(), LOGGER, "m1", confirm=True)

    assert "moved to Trash" in result
    call.assert_called_once_with(mcp_config(), "gmail", "trash_message", {"messageId": "m1"}, logger=LOGGER)


def test_archive_removes_inbox_label_without_rest():
    with (
        mock.patch(
            "workspace_operator.handlers.gmail.mcp_call",
            return_value={"messageId": "m1", "labelIds": []},
        ) as call,
        no_rest("gmail"),
    ):
        result = gmail_archive_handler(mcp_config(), LOGGER, "m1", confirm=True)

    assert "archived" in result.lower()
    call.assert_called_once_with(
        mcp_config(),
        "gmail",
        "update_message_labels",
        {"messageId": "m1", "removeLabelIds": ["INBOX"]},
        logger=LOGGER,
    )


def test_create_filter_uses_native_mcp_shape():
    created = {"id": "filter_1", "criteria": {"from": "a@example.com"}, "action": {}}
    with (
        mock.patch("workspace_operator.handlers.gmail_filters.mcp_call", return_value=created) as call,
        no_rest("gmail_filters"),
    ):
        result = create_filter_handler(
            mcp_config(),
            LOGGER,
            from_address="a@example.com",
            add_labels=["Label_1"],
        )

    assert "Filter created (ID: filter_1)" in result
    call.assert_called_once_with(
        mcp_config(),
        "gmail",
        "create_filter",
        {
            "criteria": {"from": "a@example.com"},
            "action": {"addLabelIds": ["Label_1"]},
        },
        logger=LOGGER,
    )
