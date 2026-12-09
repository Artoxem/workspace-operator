"""Gmail draft/send/reply routing through Google's managed MCP endpoint."""

import logging
from unittest import mock

from workspace_operator.config import Config
from workspace_operator.handlers.gmail import (
    create_draft_handler,
    send_draft_handler,
    send_email_handler,
)
from workspace_operator.handlers.gmail_drafts import (
    delete_draft_handler,
    list_drafts_handler,
    update_draft_handler,
)
from workspace_operator.handlers.gmail_threads import gmail_reply_handler

LOGGER = logging.getLogger("test.gmail-mcp-writes")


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


def test_send_email_draft_uses_mcp_create_draft():
    with (
        mock.patch("workspace_operator.handlers.gmail.mcp_call", return_value={"id": "d1"}) as call,
        no_rest("gmail"),
    ):
        result = send_email_handler(mcp_config(), LOGGER, "me@example.com", "Subject", "Body", draft_mode=True)

    assert "EMAIL DRAFT CREATED (ID: d1)" in result
    assert "not sent yet" in result
    call.assert_called_once_with(
        mcp_config(),
        "gmail",
        "create_draft",
        {"to": ["me@example.com"], "subject": "Subject", "body": "Body"},
        logger=LOGGER,
    )


def test_send_email_immediate_uses_mcp_send_message():
    with (
        mock.patch("workspace_operator.handlers.gmail.mcp_call", return_value={"id": "m1"}) as call,
        no_rest("gmail"),
    ):
        result = send_email_handler(mcp_config(), LOGGER, "me@example.com", "Subject", "Body", draft_mode=False)

    assert result == "✅ Email sent. Message Id: m1"
    call.assert_called_once_with(
        mcp_config(),
        "gmail",
        "send_message",
        {"to": ["me@example.com"], "subject": "Subject", "body": "Body"},
        logger=LOGGER,
    )


def test_send_existing_draft_uses_send_message_with_draft_id():
    with (
        mock.patch("workspace_operator.handlers.gmail.mcp_call", return_value={"id": "m1"}) as call,
        no_rest("gmail"),
    ):
        result = send_draft_handler(mcp_config(), LOGGER, "d1")

    assert result == "✅ Draft sent successfully. Message Id: m1"
    call.assert_called_once_with(mcp_config(), "gmail", "send_message", {"draftId": "d1"}, logger=LOGGER)


def test_create_draft_uses_mcp_without_rest():
    with (
        mock.patch("workspace_operator.handlers.gmail.mcp_call", return_value={"id": "d1"}) as call,
        no_rest("gmail"),
    ):
        result = create_draft_handler(mcp_config(), LOGGER, "me@example.com", "Subject", "Body")

    assert result == "Draft created. Draft Id: d1"
    call.assert_called_once_with(
        mcp_config(),
        "gmail",
        "create_draft",
        {"to": ["me@example.com"], "subject": "Subject", "body": "Body"},
        logger=LOGGER,
    )


def test_update_draft_uses_mcp_merge_fields():
    with (
        mock.patch("workspace_operator.handlers.gmail_drafts.mcp_call", return_value={"id": "d1"}) as call,
        no_rest("gmail_drafts"),
    ):
        result = update_draft_handler(mcp_config(), LOGGER, "d1", "me@example.com", "New", "Updated")

    assert "Draft d1 updated" in result
    call.assert_called_once_with(
        mcp_config(),
        "gmail",
        "update_draft",
        {"draftId": "d1", "to": ["me@example.com"], "subject": "New", "body": "Updated"},
        logger=LOGGER,
    )


def test_update_draft_empty_body_is_not_silently_ignored():
    with (
        mock.patch("workspace_operator.handlers.gmail_drafts.mcp_call") as call,
        no_rest("gmail_drafts"),
    ):
        result = update_draft_handler(mcp_config(), LOGGER, "d1", "me@example.com", "Subject", "")

    assert "preserves the existing body" in result
    call.assert_not_called()


def test_list_drafts_uses_full_mcp_view():
    sample = {
        "drafts": [
            {
                "id": "d1",
                "toRecipients": [{"email": "me@example.com"}],
                "subject": "Draft subject",
            }
        ]
    }
    with (
        mock.patch("workspace_operator.handlers.gmail_drafts.mcp_call", return_value=sample) as call,
        no_rest("gmail_drafts"),
    ):
        result = list_drafts_handler(mcp_config(), LOGGER, limit=75)

    assert "Drafts (1):" in result
    assert "d1 · to: me@example.com · subject: Draft subject" in result
    call.assert_called_once_with(
        mcp_config(),
        "gmail",
        "list_drafts",
        {"pageSize": 50, "view": "DRAFT_VIEW_FULL"},
        logger=LOGGER,
    )


def test_delete_draft_is_explicitly_unsupported_without_rest():
    with (
        mock.patch("workspace_operator.handlers.gmail_drafts.mcp_call") as call,
        no_rest("gmail_drafts"),
    ):
        result = delete_draft_handler(mcp_config(), LOGGER, "d1", confirm=True)

    assert "does not provide delete_draft" in result
    assert "internal legacy" in result
    call.assert_not_called()


def test_reply_all_draft_is_rejected_instead_of_losing_recipients():
    with (
        mock.patch("workspace_operator.handlers.gmail_threads.mcp_call") as call,
        no_rest("gmail_threads"),
    ):
        result = gmail_reply_handler(mcp_config(), LOGGER, "m1", "Reply", reply_all=True, draft_mode=True)

    assert "cannot expand reply-all recipients" in result
    call.assert_not_called()


def test_reply_draft_uses_reply_to_message_id():
    draft = {
        "id": "d1",
        "threadId": "t1",
        "subject": "Re: Subject",
        "toRecipients": [{"email": "sender@example.com"}],
    }
    with (
        mock.patch("workspace_operator.handlers.gmail_threads.mcp_call", return_value=draft) as call,
        no_rest("gmail_threads"),
    ):
        result = gmail_reply_handler(mcp_config(), LOGGER, "m1", "Reply", draft_mode=True)

    assert "Draft reply created (Draft ID: d1, thread: t1)" in result
    assert "To: sender@example.com" in result
    call.assert_called_once_with(
        mcp_config(),
        "gmail",
        "create_draft",
        {"replyToMessageId": "m1", "body": "Reply"},
        logger=LOGGER,
    )


def test_immediate_reply_uses_native_reply_tool():
    sent = {
        "id": "m2",
        "threadId": "t1",
        "subject": "Re: Subject",
        "toRecipients": [{"email": "sender@example.com"}],
    }
    with (
        mock.patch("workspace_operator.handlers.gmail_threads.mcp_call", return_value=sent) as call,
        no_rest("gmail_threads"),
    ):
        result = gmail_reply_handler(mcp_config(), LOGGER, "m1", "Reply", reply_all=True, draft_mode=False)

    assert "Reply sent (Message ID: m2, thread: t1)" in result
    assert "To: sender@example.com" in result
    call.assert_called_once_with(
        mcp_config(),
        "gmail",
        "reply",
        {"messageId": "m1", "body": "Reply", "replyAll": True},
        logger=LOGGER,
    )


def test_reply_omits_unreturned_metadata_instead_of_faking_it():
    sent = {"id": "m2", "threadId": "t1"}
    with (
        mock.patch("workspace_operator.handlers.gmail_threads.mcp_call", return_value=sent),
        no_rest("gmail_threads"),
    ):
        result = gmail_reply_handler(mcp_config(), LOGGER, "m1", "Reply", draft_mode=False)

    assert "Reply sent (Message ID: m2, thread: t1)." in result
    assert "To:" not in result
    assert "Subject:" not in result


def test_gmail_mcp_write_error_does_not_fall_back_to_rest():
    with (
        mock.patch("workspace_operator.handlers.gmail.mcp_call", side_effect=RuntimeError("MCP unavailable")),
        no_rest("gmail"),
    ):
        result = send_draft_handler(mcp_config(), LOGGER, "d1")

    assert result == "Error sending draft: MCP unavailable"
