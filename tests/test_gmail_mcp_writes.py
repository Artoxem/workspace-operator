"""Gmail draft/send/reply routing through Google's managed MCP endpoint."""

import base64
import logging
import tempfile
from pathlib import Path
from unittest import mock

from workspace_operator.config import Config
from workspace_operator.handlers.gmail import (
    create_draft_handler,
    get_gmail_profile_handler,
    gmail_search_and_summarize_handler,
    list_emails_handler,
    send_draft_handler,
    send_email_handler,
    send_with_attachments_handler,
)
from workspace_operator.handlers.gmail_drafts import (
    delete_draft_handler,
    list_drafts_handler,
    update_draft_handler,
)
from workspace_operator.handlers.gmail_threads import (
    gmail_get_attachment_handler,
    gmail_reply_handler,
)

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


def test_attachment_download_is_explicitly_unsupported_in_mcp_mode():
    with (
        mock.patch("workspace_operator.handlers.gmail_threads.api_client") as rest,
        no_rest("gmail_threads"),
    ):
        result = gmail_get_attachment_handler(mcp_config(), LOGGER, "m1")

    assert "no download-attachment tool" in result
    assert "internal legacy" in result
    rest.assert_not_called()


def test_gmail_profile_uses_a_sent_message_sender():
    sample = {"threads": [{"messages": [{"sender": "me@example.com"}]}]}
    with (
        mock.patch("workspace_operator.handlers.gmail.mcp_call", return_value=sample) as call,
        no_rest("gmail"),
    ):
        result = get_gmail_profile_handler(mcp_config(), LOGGER)

    assert result == "✅ Authenticated Gmail address: me@example.com"
    call.assert_called_once_with(
        mcp_config(),
        "gmail",
        "search_threads",
        {"query": "in:sent", "pageSize": 1},
        logger=LOGGER,
    )


def test_list_emails_uses_thread_search_without_rest():
    sample = {
        "threads": [
            {
                "id": "t1",
                "messages": [
                    {
                        "id": "m1",
                        "sender": "sender@example.com",
                        "subject": "Subject",
                        "date": "2026-12-09T10:00:00Z",
                        "snippet": "Preview",
                    }
                ],
            }
        ]
    }
    with (
        mock.patch("workspace_operator.handlers.gmail.mcp_call", return_value=sample) as call,
        no_rest("gmail"),
    ):
        result = list_emails_handler(mcp_config(), LOGGER, max_results=5, query="is:unread")

    assert "Messages (1)" in result
    assert "sender@example.com" in result
    assert "m1" in result
    call.assert_called_once_with(
        mcp_config(),
        "gmail",
        "search_threads",
        {"query": "is:unread", "pageSize": 5},
        logger=LOGGER,
    )


def test_gmail_search_summarizes_thread_matches_without_rest():
    sample = {
        "threads": [
            {
                "id": "t1",
                "messages": [
                    {
                        "id": "m1",
                        "sender": "sender@example.com",
                        "subject": "Subject",
                        "date": "2026-12-09T10:00:00Z",
                    }
                ],
            }
        ]
    }
    with (
        mock.patch("workspace_operator.handlers.gmail.mcp_call", return_value=sample) as call,
        no_rest("gmail"),
    ):
        result = gmail_search_and_summarize_handler(mcp_config(), LOGGER, "from:me", max_results=5)

    assert "Found 1 message(s)" in result
    assert "sender@example.com" in result
    call.assert_called_once_with(
        mcp_config(),
        "gmail",
        "search_threads",
        {"query": "from:me", "pageSize": 5},
        logger=LOGGER,
    )


def test_gmail_profile_without_sent_mail_is_explicit():
    with (
        mock.patch("workspace_operator.handlers.gmail.mcp_call", return_value={"threads": []}),
        no_rest("gmail"),
    ):
        result = get_gmail_profile_handler(mcp_config(), LOGGER)

    assert "no sent messages" in result


def test_create_and_update_draft_split_multiple_addresses_for_mcp():
    with (
        mock.patch("workspace_operator.handlers.gmail.mcp_call", return_value={"id": "d1"}) as create_call,
        mock.patch(
            "workspace_operator.handlers.gmail_drafts.mcp_call",
            return_value={"id": "d1"},
        ) as update_call,
        no_rest("gmail"),
        no_rest("gmail_drafts"),
    ):
        create_draft_handler(
            mcp_config(),
            LOGGER,
            "Alice <alice@example.com>, bob@example.com",
            "Subject",
            "Body",
        )
        update_draft_handler(
            mcp_config(),
            LOGGER,
            "d1",
            "Alice <alice@example.com>, bob@example.com",
            "Subject",
            "Body",
        )

    expected = ["alice@example.com", "bob@example.com"]
    assert create_call.call_args.args[3]["to"] == expected
    assert update_call.call_args.args[3]["to"] == expected


def test_list_drafts_follows_next_page_when_google_returns_an_empty_page():
    pages = [
        {"drafts": [], "nextPageToken": "p2"},
        {
            "drafts": [
                {
                    "id": "d1",
                    "toRecipients": ["me@example.com"],
                    "subject": "Found later",
                }
            ]
        },
    ]
    with (
        mock.patch(
            "workspace_operator.handlers.gmail_drafts.mcp_call",
            side_effect=pages,
        ) as call,
        no_rest("gmail_drafts"),
    ):
        result = list_drafts_handler(mcp_config(), LOGGER, limit=10)

    assert "d1 · to: me@example.com · subject: Found later" in result
    assert call.call_count == 2
    assert call.call_args_list[1].args[3] == {
        "pageSize": 10,
        "view": "DRAFT_VIEW_FULL",
        "pageToken": "p2",
    }


def test_delete_draft_is_explicitly_unsupported_without_rest():
    with (
        mock.patch("workspace_operator.handlers.gmail_drafts.mcp_call") as call,
        no_rest("gmail_drafts"),
    ):
        result = delete_draft_handler(mcp_config(), LOGGER, "d1", confirm=True)

    assert "cannot trash a draft" in result
    assert "internal legacy" in result
    call.assert_not_called()


def test_reply_all_draft_resolves_self_and_builds_to_cc():
    original = {
        "sender": "sender@example.com",
        "toRecipients": ["me@example.com"],
        "ccRecipients": ["other@example.com"],
        "subject": "Subject",
    }
    sent_index = {"threads": [{"messages": [{"sender": "me@example.com"}]}]}
    draft = {
        "id": "d1",
        "threadId": "t1",
        "toRecipients": ["sender@example.com"],
        "ccRecipients": ["other@example.com"],
    }
    with (
        mock.patch(
            "workspace_operator.handlers.gmail_threads.mcp_call",
            side_effect=[original, sent_index, draft],
        ) as call,
        no_rest("gmail_threads"),
    ):
        result = gmail_reply_handler(mcp_config(), LOGGER, "m1", "Reply", reply_all=True, draft_mode=True)

    assert "Cc: other@example.com" in result
    create = call.call_args_list[2].args[3]
    assert create["to"] == ["sender@example.com"]
    assert create["cc"] == ["other@example.com"]


def test_reply_all_draft_without_self_address_creates_nothing():
    original = {"sender": "sender@example.com", "toRecipients": ["me@example.com"]}
    with (
        mock.patch(
            "workspace_operator.handlers.gmail_threads.mcp_call",
            side_effect=[original, {"threads": []}],
        ) as call,
        no_rest("gmail_threads"),
    ):
        result = gmail_reply_handler(mcp_config(), LOGGER, "m1", "Reply", reply_all=True, draft_mode=True)

    assert "could not determine safe reply recipients" in result
    assert call.call_count == 2


def test_reply_draft_resolves_original_sender_before_creation():
    original = {"sender": "Sender Name <sender@example.com>", "subject": "Subject"}
    draft = {"id": "d1", "threadId": "t1"}
    with (
        mock.patch(
            "workspace_operator.handlers.gmail_threads.mcp_call",
            side_effect=[original, draft],
        ) as call,
        no_rest("gmail_threads"),
    ):
        result = gmail_reply_handler(mcp_config(), LOGGER, "m1", "Reply", draft_mode=True)

    assert "Draft reply created (Draft ID: d1, thread: t1)" in result
    assert "To: sender@example.com" in result
    assert "Subject: Re: Subject" in result
    assert call.call_count == 2
    call.assert_any_call(
        mcp_config(),
        "gmail",
        "get_message",
        {"messageId": "m1", "messageFormat": "PLAIN_TEXT"},
        logger=LOGGER,
    )
    call.assert_any_call(
        mcp_config(),
        "gmail",
        "create_draft",
        {
            "replyToMessageId": "m1",
            "to": ["sender@example.com"],
            "body": "Reply",
        },
        logger=LOGGER,
    )


def test_reply_draft_without_original_sender_is_not_created():
    with (
        mock.patch(
            "workspace_operator.handlers.gmail_threads.mcp_call",
            side_effect=[{"id": "m1"}],
        ) as call,
        no_rest("gmail_threads"),
    ):
        result = gmail_reply_handler(mcp_config(), LOGGER, "m1", "Reply", draft_mode=True)

    assert "no reply draft was created" in result
    assert call.call_count == 1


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


def test_send_email_and_create_draft_do_not_fall_back_after_mcp_error():
    with (
        mock.patch(
            "workspace_operator.handlers.gmail.mcp_call",
            side_effect=RuntimeError("MCP unavailable"),
        ),
        no_rest("gmail"),
    ):
        sent = send_email_handler(mcp_config(), LOGGER, "me@example.com", "Subject", "Body", draft_mode=False)
        drafted = create_draft_handler(mcp_config(), LOGGER, "me@example.com", "Subject", "Body")

    assert sent == "Error sending email: MCP unavailable"
    assert drafted == "Error creating draft: MCP unavailable"


def test_reply_draft_does_not_fall_back_after_read_error():
    with (
        mock.patch(
            "workspace_operator.handlers.gmail_threads.mcp_call",
            side_effect=RuntimeError("MCP unavailable"),
        ),
        no_rest("gmail_threads"),
    ):
        result = gmail_reply_handler(mcp_config(), LOGGER, "m1", "Reply", draft_mode=True)

    assert result == "Error replying to message: MCP unavailable"


def test_send_with_attachments_uses_base64_mcp_payload_in_draft_mode():
    with tempfile.TemporaryDirectory() as directory:
        attachment = Path(directory) / "note.txt"
        attachment.write_bytes(b"hello mcp")
        with (
            mock.patch(
                "workspace_operator.handlers.gmail.mcp_call",
                return_value={"id": "d1"},
            ) as call,
            no_rest("gmail"),
        ):
            result = send_with_attachments_handler(
                mcp_config(),
                LOGGER,
                "me@example.com",
                "Subject",
                "Body",
                [str(attachment)],
                draft_mode=True,
            )

    assert "EMAIL DRAFT CREATED (ID: d1)" in result
    arguments = call.call_args.args[3]
    assert arguments["to"] == ["me@example.com"]
    assert arguments["attachments"] == [
        {
            "filename": "note.txt",
            "mimeType": "text/plain",
            "content": base64.b64encode(b"hello mcp").decode("ascii"),
        }
    ]


def test_send_with_attachments_uses_mcp_send_message_without_rest():
    with tempfile.TemporaryDirectory() as directory:
        attachment = Path(directory) / "note.txt"
        attachment.write_bytes(b"hello mcp")
        with (
            mock.patch(
                "workspace_operator.handlers.gmail.mcp_call",
                return_value={"id": "m1"},
            ) as call,
            no_rest("gmail"),
        ):
            result = send_with_attachments_handler(
                mcp_config(),
                LOGGER,
                "me@example.com",
                "Subject",
                "Body",
                [str(attachment)],
                draft_mode=False,
            )

    assert result == "Email sent with 1 attachment(s). Message Id: m1"
    assert call.call_args.args[2] == "send_message"
    assert call.call_args.args[3]["attachments"][0]["filename"] == "note.txt"


def test_send_with_attachments_validates_files_before_google_call():
    with (
        mock.patch("workspace_operator.handlers.gmail.mcp_call") as call,
        no_rest("gmail"),
    ):
        result = send_with_attachments_handler(
            mcp_config(),
            LOGGER,
            "me@example.com",
            "Subject",
            "Body",
            ["/definitely/missing.txt"],
            draft_mode=True,
        )

    assert "attachment not found" in result
    call.assert_not_called()


def test_send_with_attachments_refuses_secret_files():
    with tempfile.TemporaryDirectory() as directory:
        secret = Path(directory) / ".env"
        secret.write_text("MCP_AUTH_TOKEN=super-secret")
        with (
            mock.patch("workspace_operator.handlers.gmail.mcp_call") as call,
            no_rest("gmail"),
        ):
            result = send_with_attachments_handler(
                mcp_config(),
                LOGGER,
                "me@example.com",
                "Subject",
                "Body",
                [str(secret)],
                draft_mode=True,
            )
        assert "secrets file" in result
        assert "cannot be attached" in result
        call.assert_not_called()
