"""Translate Workspace Operator calendar writes to Google MCP arguments.

Google Calendar MCP uses flat ISO startTime/endTime fields instead of REST's
start/end objects. It also adds and removes attendees incrementally, while the
public Workspace Operator operation replaces the supplied guest list. These
pure helpers keep those differences out of the handlers and never fall back
to Calendar REST in MCP mode.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .calendar_times import build_event_time

NOTIFICATION_LEVELS = {
    "all": "ALL",
    "externalOnly": "EXTERNAL_ONLY",
    "none": "NONE",
}


def notification_level(send_updates: str) -> str:
    """Map the public REST-style notification option to the MCP enum."""
    return NOTIFICATION_LEVELS[send_updates]


def _validated_time(value: str) -> tuple[Dict[str, Any], bool]:
    """Validate one public time value without forcing a time zone on MCP.

    build_event_time requires a zone for an offset-less date-time. Google MCP
    resolves that zone from the user's calendar when timeZone is omitted, so
    the placeholder is only local validation and is not sent.
    """
    parsed = build_event_time(value, "UTC")
    all_day = "date" in parsed
    return parsed, all_day


def _flat_time(value: Dict[str, Any]) -> str:
    return str(value.get("date") or value.get("dateTime") or "")


def create_event_arguments(
    summary: str,
    start_time: str,
    end_time: str,
    attendees: Optional[List[str]],
    description: str,
    location: str,
) -> Dict[str, Any]:
    """Build create_event arguments, including all-day event semantics."""
    start, start_all_day = _validated_time(start_time)
    end, end_all_day = _validated_time(end_time)
    if start_all_day != end_all_day:
        raise ValueError("start_time and end_time must both be dates or both be date-times.")

    arguments: Dict[str, Any] = {
        "calendarId": "primary",
        "summary": summary,
        "description": description,
        "location": location,
        "startTime": _flat_time(start),
        "endTime": _flat_time(end),
        "notificationLevel": "ALL",
    }
    if start_all_day:
        arguments["allDay"] = True
    if attendees:
        arguments["attendees"] = [{"email": email} for email in attendees]
    return arguments


def _stored_all_day(event: Dict[str, Any], field: str) -> bool:
    value = event.get(field) or {}
    return bool(str(value.get("date") or "").strip())


def _add_attendee_changes(arguments: Dict[str, Any], event: Dict[str, Any], attendees: List[Dict[str, Any]]) -> None:
    """Preserve replace-list semantics using MCP's incremental attendee fields."""
    current = event.get("attendees") or []
    current_emails = {str(item.get("email") or "").strip().lower() for item in current if item.get("email")}
    requested = [str(item.get("email") or "") for item in attendees]
    wanted = {email.strip().lower() for email in requested}

    added = []
    seen = set()
    for email in requested:
        key = email.strip().lower()
        if key and key not in current_emails and key not in seen:
            added.append({"email": email})
            seen.add(key)
    # Google keeps the organizer/self attendee even when a REST patch omits it.
    # Do not turn that implicit behaviour into an explicit invalid removal.
    removed = [
        str(item["email"])
        for item in current
        if item.get("email")
        and not item.get("organizer")
        and not item.get("self")
        and str(item["email"]).strip().lower() not in wanted
    ]
    if added:
        arguments["addedAttendees"] = added
    if removed:
        arguments["removedAttendeeEmails"] = removed


def update_event_arguments(
    event: Dict[str, Any],
    body: Dict[str, Any],
    calendar_id: str,
    event_id: str,
    send_updates: str,
) -> Dict[str, Any]:
    """Build update_event arguments from the public partial-update body."""
    arguments: Dict[str, Any] = {
        "calendarId": calendar_id,
        "eventId": event_id,
        "notificationLevel": notification_level(send_updates),
    }
    for field in ("summary", "description", "location"):
        if field in body:
            arguments[field] = body[field]

    time_fields = [field for field in ("start", "end") if field in body]
    if time_fields:
        incoming_shapes = {}
        for field in time_fields:
            value = body[field]
            arguments["startTime" if field == "start" else "endTime"] = _flat_time(value)
            incoming_shapes[field] = "date" in value

        if len(set(incoming_shapes.values())) > 1:
            raise ValueError("start_time and end_time must both be dates or both be date-times.")

        current_shapes = {
            "start": _stored_all_day(event, "start"),
            "end": _stored_all_day(event, "end"),
        }
        target_shapes = {field: incoming_shapes.get(field, current_shapes[field]) for field in ("start", "end")}
        if target_shapes["start"] != target_shapes["end"]:
            raise ValueError(
                "Changing between all-day and timed events requires matching start_time and end_time values."
            )
        if target_shapes["start"]:
            # MCP requires both times whenever allDay is present. Reuse the
            # stored boundary when the caller changes only one side.
            arguments["allDay"] = True
            if "start" not in body:
                arguments["startTime"] = str((event.get("start") or {}).get("date") or "")
            if "end" not in body:
                arguments["endTime"] = str((event.get("end") or {}).get("date") or "")
        elif target_shapes != current_shapes:
            if len(time_fields) != 2:
                raise ValueError("Changing between all-day and timed events requires both start_time and end_time.")
            arguments["allDay"] = False

    if "attendees" in body:
        _add_attendee_changes(arguments, event, body["attendees"])
    return arguments
