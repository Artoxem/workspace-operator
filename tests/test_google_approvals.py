"""Google MCP confirmation records and browser page."""

import logging
from dataclasses import replace

import pytest
from mcp import types
from mcp.server import Server
from starlette.testclient import TestClient

from workspace_operator.approvals import ApprovalError, ApprovalStore
from workspace_operator.config import Config
from workspace_operator.google_approvals import (
    _wait_seconds,
    display_from_challenge,
    resolve_google_confirmation,
)
from workspace_operator.google_clients import (
    GoogleMcpApprovalPending,
    GoogleMcpError,
)
from workspace_operator.http_transport import HttpOptions, _review_page, build_asgi_app

LOGGER = logging.getLogger("test.google-approvals")
LOGGER.addHandler(logging.NullHandler())


def config(tmp_path) -> Config:
    return Config(
        client_secrets_file="x",
        token_file="x",
        backup_dir="x",
        log_file=None,
        mcp_auth_token=None,
        scopes=[],
        approval_dir=str(tmp_path / "approvals"),
        approval_url="http://127.0.0.1:8765",
        approval_browser_wait=0,
        approval_helper_heartbeat=False,
    )


def challenge(message: str = "Approve this read?") -> types.InputRequiredResult:
    return types.InputRequiredResult.model_validate(
        {
            "resultType": "input_required",
            "inputRequests": {
                "approval_choice": {
                    "method": "elicitation/create",
                    "params": {
                        "mode": "form",
                        "message": message,
                        "requestedSchema": {
                            "type": "object",
                            "properties": {
                                "approval_choice": {
                                    "type": "string",
                                    "title": "Allow workspace-operator to read this email?",
                                    "enum": [
                                        "ALLOW_ONCE",
                                        "ALLOW_TOOL_ALWAYS",
                                        "DENY_ONCE",
                                    ],
                                    "enumNames": [
                                        "Allow once",
                                        "Always allow this tool",
                                        "Don't allow",
                                    ],
                                }
                            },
                            "required": ["approval_choice"],
                        },
                    },
                }
            },
            "requestState": "opaque-state",
        }
    )


def test_display_uses_google_labels_and_rejects_tampering():
    display = display_from_challenge(challenge("<b>note</b>"))
    assert [option["value"] for option in display["options"]] == [
        "ALLOW_ONCE",
        "ALLOW_TOOL_ALWAYS",
        "DENY_ONCE",
    ]
    assert display["options"][0]["label"] == "Allow once"
    assert display["title"].startswith("Allow workspace-operator")
    assert display["message"] == "<b>note</b>"


def test_display_keeps_the_complete_google_message_and_title():
    long_message = "x" * 9000
    long_title = "t" * 600
    result = types.InputRequiredResult.model_validate(
        {
            "resultType": "input_required",
            "inputRequests": {
                "approval_choice": {
                    "method": "elicitation/create",
                    "params": {
                        "mode": "form",
                        "message": long_message,
                        "requestedSchema": {
                            "type": "object",
                            "properties": {
                                "approval_choice": {
                                    "type": "string",
                                    "title": long_title,
                                    "enum": ["ALLOW_ONCE"],
                                }
                            },
                        },
                    },
                }
            },
            "requestState": "s",
        }
    )
    display = display_from_challenge(result)
    assert display["message"] == long_message
    assert display["title"] == long_title


def test_google_choice_is_one_time_and_bound_to_arguments(tmp_path):
    cfg = config(tmp_path)
    store = ApprovalStore(cfg)
    display = display_from_challenge(challenge())
    record = store.request_google(
        "gmail",
        "get_thread",
        {"threadId": "t1"},
        request_state="opaque-state",
        display=display,
    )
    store.choose_google(record["id"], "ALLOW_ONCE")

    ok, choice = store.consume_google(
        record["id"], "gmail", "get_thread", {"threadId": "t1"}
    )
    assert ok is True
    assert choice == "ALLOW_ONCE"
    assert store.get(record["id"])["status"] == "used"

    ok, reason = store.consume_google(
        record["id"], "gmail", "get_thread", {"threadId": "t1"}
    )
    assert ok is False
    assert "already used" in reason

    ok, reason = store.consume_google(
        record["id"], "gmail", "get_thread", {"threadId": "other"}
    )
    assert ok is False


def test_google_denial_is_not_converted_to_approval(tmp_path):
    cfg = config(tmp_path)
    store = ApprovalStore(cfg)
    display = display_from_challenge(challenge())
    record = store.request_google(
        "gmail",
        "get_thread",
        {"threadId": "t1"},
        request_state="opaque-state",
        display=display,
    )
    store.choose_google(record["id"], "DENY_ONCE")

    with pytest.raises(GoogleMcpError, match="denied"):
        resolve_google_confirmation(
            cfg,
            "gmail",
            "get_thread",
            {"threadId": "t1"},
            challenge(),
            logger=LOGGER,
        )


def test_pending_google_request_returns_a_pending_error(tmp_path):
    cfg = config(tmp_path)
    store = ApprovalStore(cfg)
    display = display_from_challenge(challenge())
    record = store.request_google(
        "gmail",
        "get_thread",
        {"threadId": "t1"},
        request_state="opaque-state",
        display=display,
    )

    with pytest.raises(GoogleMcpApprovalPending) as exc:
        resolve_google_confirmation(
            cfg,
            "gmail",
            "get_thread",
            {"threadId": "t1"},
            challenge(),
            logger=LOGGER,
        )

    assert exc.value.approval_id == record["id"]
    assert store.get(record["id"])["status"] == "pending"


def test_approved_google_request_is_consumed_on_retry(tmp_path):
    cfg = config(tmp_path)
    store = ApprovalStore(cfg)
    display = display_from_challenge(challenge())
    record = store.request_google(
        "gmail",
        "get_thread",
        {"threadId": "t1"},
        request_state="opaque-state",
        display=display,
    )
    store.choose_google(record["id"], "ALLOW_ONCE")

    assert resolve_google_confirmation(
        cfg,
        "gmail",
        "get_thread",
        {"threadId": "t1"},
        challenge(),
        logger=LOGGER,
    ) == "ALLOW_ONCE"
    assert store.get(record["id"])["status"] == "used"


def test_google_page_escapes_message_and_offers_exact_choices(tmp_path):
    cfg = config(tmp_path)
    store = ApprovalStore(cfg)
    display = display_from_challenge(challenge("<script>alert(1)</script>"))
    record = store.request_google(
        "gmail",
        "get_thread",
        {"threadId": "t1"},
        request_state="opaque-state",
        display=display,
    )

    page = _review_page(record, record["id"], "secret", False, 1)

    assert "Google confirmation" in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert 'name="choice" value="ALLOW_ONCE"' in page
    assert "Always allow this tool" in page
    assert 'name="choice" value="DENY_ONCE"' in page
    assert "local approval" in page


def test_invalid_google_choice_is_rejected(tmp_path):
    cfg = config(tmp_path)
    store = ApprovalStore(cfg)
    display = display_from_challenge(challenge())
    record = store.request_google(
        "gmail",
        "get_thread",
        {"threadId": "t1"},
        request_state="opaque-state",
        display=display,
    )

    with pytest.raises(ApprovalError, match="Unknown Google confirmation choice"):
        store.choose_google(record["id"], "ALLOW_EVERYTHING")

def test_google_page_post_records_the_exact_choice(tmp_path):
    cfg = config(tmp_path)
    store = ApprovalStore(cfg)
    record = store.request_google(
        "gmail",
        "get_thread",
        {"threadId": "t1"},
        request_state="opaque-state",
        display=display_from_challenge(challenge()),
    )
    app = build_asgi_app(
        Server("test"),
        HttpOptions(tokens={"default": "t"}),
        "test",
        approval_store=store,
        approval_url="http://127.0.0.1:8765",
    )
    link = store.human_link(record["id"], "http://127.0.0.1:8765")
    secret = link.split("?k=", 1)[1]
    with TestClient(app) as client:
        page = client.get(f"/approvals/{record['id']}?k={secret}")
        assert page.status_code == 200
        assert "Always allow this tool" in page.text
        response = client.post(
            f"/approvals/{record['id']}/google",
            data={"k": secret, "choice": "ALLOW_ONCE"},
            follow_redirects=False,
        )
    assert response.status_code == 303
    chosen = store.get(record["id"])
    assert chosen["status"] == "approved"
    assert chosen["google_choice"] == "ALLOW_ONCE"

def test_google_wait_requires_a_fresh_browser_helper(tmp_path):
    cfg = replace(config(tmp_path), google_approval_wait=5)
    store = ApprovalStore(cfg)

    assert _wait_seconds(cfg, store) == 0
    assert store.touch_heartbeat() is True
    assert _wait_seconds(cfg, store) == 5
