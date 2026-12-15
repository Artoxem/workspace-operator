"""MCP 2026-07-28 multi-round-trip approval behaviour."""

import asyncio
import logging
from contextlib import asynccontextmanager
from dataclasses import replace
from unittest import mock

from mcp import ClientSession, types
from mcp.client.session import ClientRequestContext
from mcp.shared.memory import create_client_server_memory_streams

import workspace_operator.server as server_module
from workspace_operator.approvals import ApprovalStore
from workspace_operator.config import Config

LOGGER = logging.getLogger("test.modern-approvals")


def make_config(tmp_path):
    return Config(
        client_secrets_file="s",
        token_file="t",
        backup_dir=str(tmp_path),
        log_file=None,
        mcp_auth_token="x",
        scopes=[],
        tool_profile="full",
        scope_routing=False,
        approval_dir=str(tmp_path),
        bulk_dir=str(tmp_path),
        retry_attempts=1,
        approval_url="http://127.0.0.1:8765",
    )


async def accept_elicitation(
    _context: ClientRequestContext, _params: types.ElicitRequestParams
) -> types.ElicitResult:
    return types.ElicitResult(action="accept", content={"approve": True})


@asynccontextmanager
async def modern_client(config, elicitation_callback=accept_elicitation):
    server = server_module.create_server(config, LOGGER)
    async with create_client_server_memory_streams() as (client, srv):
        task = asyncio.create_task(
            server.run(
                srv[0],
                srv[1],
                server.create_initialization_options(),
                raise_exceptions=False,
            )
        )
        try:
            async with ClientSession(
                client[0], client[1], elicitation_callback=elicitation_callback
            ) as session:
                await session.discover()
                assert session.protocol_version == "2026-07-28"
                yield session
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


@asynccontextmanager
async def calendar_delete_client(config, elicitation_callback=accept_elicitation):
    calls = []

    def delete_handler(_config, _logger, *args):
        calls.append(list(args))
        return "DELETED"

    with mock.patch.object(
        server_module, "calendar_delete_event_handler", delete_handler
    ), mock.patch(
        "workspace_operator.tool_router.prepare_review", return_value=(None, None)
    ):
        async with modern_client(config, elicitation_callback) as session:
            yield session, calls


def test_modern_accept_executes_once_after_the_original_call_is_retried(tmp_path):
    calls = []

    def delete_handler(_config, _logger, *args):
        calls.append(list(args))
        return "DELETED"

    async def scenario():
        with mock.patch.object(
            server_module, "calendar_delete_event_handler", delete_handler
        ), mock.patch(
            "workspace_operator.tool_router.prepare_review", return_value=(None, None)
        ):
            async with modern_client(make_config(tmp_path)) as session:
                arguments = {"event_id": "e"}
                challenge = await session.call_tool(
                    "calendar_delete", arguments, allow_input_required=True
                )
                assert isinstance(challenge, types.InputRequiredResult)
                assert calls == []
                assert set(challenge.input_requests or {}) == {"approval"}
                assert challenge.request_state

                result = await session.call_tool(
                    "calendar_delete",
                    arguments,
                    input_responses={
                        "approval": types.ElicitResult(
                            action="accept", content={"approve": True}
                        )
                    },
                    request_state=challenge.request_state,
                )
                assert isinstance(result, types.CallToolResult)
                assert not result.is_error
                assert isinstance(result.content[0], types.TextContent)
                assert result.content[0].text == "DELETED"

                replay = await session.call_tool(
                    "calendar_delete",
                    arguments,
                    input_responses={
                        "approval": types.ElicitResult(
                            action="accept", content={"approve": True}
                        )
                    },
                    request_state=challenge.request_state,
                )
                assert isinstance(replay, types.CallToolResult)
                assert replay.is_error
                assert isinstance(replay.content[0], types.TextContent)
                assert "already used" in replay.content[0].text

    asyncio.run(scenario())
    assert calls == [["e", "primary", True, "none"]]


def test_modern_form_is_not_replaced_by_browser_wait(tmp_path):
    calls = []

    def delete_handler(_config, _logger, *args):
        calls.append(list(args))
        return "DELETED"

    async def scenario():
        config = replace(make_config(tmp_path), approval_browser_wait=1)
        with mock.patch.object(
            server_module, "calendar_delete_event_handler", delete_handler
        ), mock.patch(
            "workspace_operator.tool_router.prepare_review", return_value=(None, None)
        ):
            async with modern_client(config) as session:
                challenge = await session.call_tool(
                    "calendar_delete",
                    {"event_id": "e"},
                    allow_input_required=True,
                )
                assert isinstance(challenge, types.InputRequiredResult)
                assert set(challenge.input_requests or {}) == {"approval"}

    asyncio.run(scenario())
    assert calls == []


def test_mrtr_challenges_are_not_reused_by_legacy_or_other_clients(tmp_path):
    store = ApprovalStore(make_config(tmp_path))
    modern = store.request("calendar_delete", None, {"event_id": "e"}, mrtr_client="a")
    repeated = store.request("calendar_delete", None, {"event_id": "e"}, mrtr_client="a")
    other_client = store.request(
        "calendar_delete", None, {"event_id": "e"}, mrtr_client="b"
    )
    legacy = store.request("calendar_delete", None, {"event_id": "e"})

    assert repeated["id"] == modern["id"]
    assert len({modern["id"], other_client["id"], legacy["id"]}) == 3
    assert "mrtr_state" not in legacy


def test_reviewed_operation_rejects_unrelated_modern_response(tmp_path):
    calls = []
    review = {
        "operation": "trash",
        "destination": {"id": "trash", "name": "Trash"},
        "items": [],
    }

    def delete_handler(_config, _logger, *args):
        calls.append(list(args))
        return "DELETED"

    async def scenario():
        with mock.patch.object(
            server_module, "remove_permission_handler", delete_handler
        ), mock.patch(
            "workspace_operator.tool_router.prepare_review", return_value=(review, None)
        ):
            async with modern_client(make_config(tmp_path)) as session:
                result = await session.call_tool(
                    "drive_permissions",
                    {"action": "remove", "file_id": "F1", "permission_id": "P1"},
                    input_responses={
                        "approval": types.ElicitResult(
                            action="accept", content={"approve": True}
                        )
                    },
                    request_state="apr_unrelated.nonce",
                )
                assert isinstance(result, types.CallToolResult)
                assert result.is_error
                assert isinstance(result.content[0], types.TextContent)
                assert "not executed" in result.content[0].text

    asyncio.run(scenario())
    assert calls == []


def test_modern_decline_does_not_execute(tmp_path):
    async def scenario():
        async with calendar_delete_client(make_config(tmp_path)) as (session, calls):
            challenge = await session.call_tool(
                "calendar_delete", {"event_id": "e"}, allow_input_required=True
            )
            assert isinstance(challenge, types.InputRequiredResult)
            result = await session.call_tool(
                "calendar_delete",
                {"event_id": "e"},
                input_responses={"approval": types.ElicitResult(action="decline")},
                request_state=challenge.request_state,
            )
            assert isinstance(result, types.CallToolResult)
            assert not result.is_error
            assert isinstance(result.content[0], types.TextContent)
            assert "did not approve" in result.content[0].text
            assert calls == []

    asyncio.run(scenario())


def test_modern_approval_rejects_changed_arguments(tmp_path):
    async def scenario():
        async with calendar_delete_client(make_config(tmp_path)) as (session, calls):
            challenge = await session.call_tool(
                "calendar_delete", {"event_id": "e"}, allow_input_required=True
            )
            assert isinstance(challenge, types.InputRequiredResult)
            result = await session.call_tool(
                "calendar_delete",
                {"event_id": "another-event"},
                input_responses={
                    "approval": types.ElicitResult(
                        action="accept", content={"approve": True}
                    )
                },
                request_state=challenge.request_state,
            )
            assert isinstance(result, types.CallToolResult)
            assert result.is_error
            assert isinstance(result.content[0], types.TextContent)
            assert "arguments changed" in result.content[0].text
            assert calls == []

    asyncio.run(scenario())


def test_modern_client_without_form_keeps_browser_fallback(tmp_path):
    async def scenario():
        async with calendar_delete_client(make_config(tmp_path), None) as (session, calls):
            result = await session.call_tool(
                "calendar_delete", {"event_id": "e"}, allow_input_required=True
            )
            assert isinstance(result, types.CallToolResult)
            assert not result.is_error
            assert isinstance(result.content[0], types.TextContent)
            assert "APPROVAL REQUIRED" in result.content[0].text
            assert "approval_id" in result.content[0].text
            assert calls == []

    asyncio.run(scenario())
