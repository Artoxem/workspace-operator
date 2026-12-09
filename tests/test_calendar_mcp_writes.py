"""Calendar write routing through Google's managed MCP endpoint."""

import logging
from unittest import mock

from workspace_operator.config import Config
from workspace_operator.handlers.calendar import (
    calendar_create_meeting_handler,
    move_event_handler,
    set_event_color_handler,
)
from workspace_operator.handlers.calendar_writes import (
    calendar_delete_event_handler,
    calendar_respond_to_invite_handler,
    calendar_update_event_handler,
)

LOGGER = logging.getLogger("test.calendar-mcp-writes")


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


def test_create_meeting_uses_mcp_and_preserves_naive_local_time():
    created = {"id": "e1", "summary": "Planning", "htmlLink": "https://calendar/e1"}
    with mock.patch("workspace_operator.handlers.calendar.mcp_call", return_value=created) as call, no_rest("calendar"):
        result = calendar_create_meeting_handler(
            mcp_config(),
            LOGGER,
            summary="Planning",
            start_time="2027-01-10T10:00:00",
            end_time="2027-01-10T11:00:00",
            attendees=["person@example.com"],
            description="Agenda",
            location="Room 1",
            confirm=True,
        )

    assert "Meeting created: Planning" in result
    call.assert_called_once_with(
        mcp_config(),
        "calendar",
        "create_event",
        {
            "calendarId": "primary",
            "summary": "Planning",
            "description": "Agenda",
            "location": "Room 1",
            "startTime": "2027-01-10T10:00:00",
            "endTime": "2027-01-10T11:00:00",
            "notificationLevel": "ALL",
            "attendees": [{"email": "person@example.com"}],
        },
        logger=LOGGER,
    )


def test_create_all_day_meeting_uses_dates_and_all_day_flag():
    with (
        mock.patch(
            "workspace_operator.handlers.calendar.mcp_call",
            return_value={"id": "e1", "summary": "Day off"},
        ) as call,
        no_rest("calendar"),
    ):
        calendar_create_meeting_handler(
            mcp_config(),
            LOGGER,
            summary="Day off",
            start_time="2027-01-10",
            end_time="2027-01-11",
            confirm=True,
        )

    arguments = call.call_args.args[3]
    assert arguments["startTime"] == "2027-01-10"
    assert arguments["endTime"] == "2027-01-11"
    assert arguments["allDay"] is True


def test_update_description_needs_no_rest_or_prefetch():
    with (
        mock.patch(
            "workspace_operator.handlers.calendar_writes.mcp_call",
            return_value={"id": "e1", "summary": "Planning"},
        ) as call,
        no_rest("calendar_writes"),
    ):
        result = calendar_update_event_handler(mcp_config(), LOGGER, "e1", description="New agenda")

    assert "Event updated: Planning" in result
    assert "fields: description" in result
    call.assert_called_once_with(
        mcp_config(),
        "calendar",
        "update_event",
        {
            "calendarId": "primary",
            "eventId": "e1",
            "notificationLevel": "NONE",
            "description": "New agenda",
        },
        logger=LOGGER,
    )


def test_update_attendees_diffs_current_guests_without_removing_self():
    current = {
        "id": "e1",
        "summary": "Planning",
        "attendees": [
            {"email": "me@example.com", "self": True, "organizer": True},
            {"email": "old@example.com"},
            {"email": "stay@example.com"},
        ],
    }
    updated = {"id": "e1", "summary": "Planning"}
    with (
        mock.patch(
            "workspace_operator.handlers.calendar_writes.mcp_call",
            side_effect=[current, updated],
        ) as call,
        no_rest("calendar_writes"),
    ):
        calendar_update_event_handler(
            mcp_config(),
            LOGGER,
            "e1",
            attendees=["stay@example.com", "new@example.com"],
            send_updates="externalOnly",
        )

    assert call.call_args_list[0].args[:3] == (mcp_config(), "calendar", "get_event")
    arguments = call.call_args_list[1].args[3]
    assert arguments["addedAttendees"] == [{"email": "new@example.com"}]
    assert arguments["removedAttendeeEmails"] == ["old@example.com"]
    assert arguments["notificationLevel"] == "EXTERNAL_ONLY"


def test_update_all_day_event_does_not_force_utc_zone():
    current = {
        "id": "e1",
        "summary": "Day off",
        "start": {"date": "2027-01-10"},
        "end": {"date": "2027-01-11"},
    }
    with (
        mock.patch(
            "workspace_operator.handlers.calendar_writes.mcp_call",
            side_effect=[current, {"id": "e1", "summary": "Day off"}],
        ) as call,
        no_rest("calendar_writes"),
    ):
        calendar_update_event_handler(mcp_config(), LOGGER, "e1", start_time="2027-01-12", end_time="2027-01-13")

    arguments = call.call_args_list[1].args[3]
    assert arguments["startTime"] == "2027-01-12"
    assert arguments["endTime"] == "2027-01-13"
    assert "timeZone" not in arguments
    assert arguments["allDay"] is True


def test_delete_event_uses_mcp_after_confirmation():
    with (
        mock.patch("workspace_operator.handlers.calendar_writes.mcp_call", return_value={}) as call,
        no_rest("calendar_writes"),
    ):
        result = calendar_delete_event_handler(mcp_config(), LOGGER, "e1", confirm=True, send_updates="none")

    assert "Event e1 deleted" in result
    call.assert_called_once_with(
        mcp_config(),
        "calendar",
        "delete_event",
        {"calendarId": "primary", "eventId": "e1", "notificationLevel": "NONE"},
        logger=LOGGER,
    )


def test_respond_to_invite_uses_dedicated_mcp_tool():
    with (
        mock.patch(
            "workspace_operator.handlers.calendar_writes.mcp_call",
            return_value={"id": "e1", "summary": "Planning"},
        ) as call,
        no_rest("calendar_writes"),
    ):
        result = calendar_respond_to_invite_handler(mcp_config(), LOGGER, "e1", "accepted", confirm=True)

    assert "Answered 'accepted' to 'Planning'" in result
    call.assert_called_once_with(
        mcp_config(),
        "calendar",
        "respond_to_event",
        {
            "calendarId": "primary",
            "eventId": "e1",
            "responseStatus": "accepted",
            "notificationLevel": "ALL",
        },
        logger=LOGGER,
    )


def test_event_color_uses_mcp_update_without_notifications():
    with (
        mock.patch(
            "workspace_operator.handlers.calendar.mcp_call",
            return_value={"id": "e1", "summary": "Planning"},
        ) as call,
        no_rest("calendar"),
    ):
        result = set_event_color_handler(mcp_config(), LOGGER, "e1", "9")

    assert "Event colour set to 9: Planning" in result
    call.assert_called_once_with(
        mcp_config(),
        "calendar",
        "update_event",
        {
            "calendarId": "primary",
            "eventId": "e1",
            "colorId": "9",
            "notificationLevel": "NONE",
        },
        logger=LOGGER,
    )


def test_move_event_is_explicitly_unsupported_without_rest_fallback():
    with mock.patch("workspace_operator.handlers.calendar.mcp_call") as call, no_rest("calendar"):
        result = move_event_handler(mcp_config(), LOGGER, "e1", "other@example.com")

    assert "does not provide move_event" in result
    assert "internal legacy" in result
    call.assert_not_called()


def test_mcp_write_error_does_not_fall_back_to_rest():
    with (
        mock.patch(
            "workspace_operator.handlers.calendar_writes.mcp_call",
            side_effect=RuntimeError("MCP unavailable"),
        ),
        no_rest("calendar_writes"),
    ):
        result = calendar_delete_event_handler(mcp_config(), LOGGER, "e1", confirm=True)

    assert result == "Error deleting event: MCP unavailable"
