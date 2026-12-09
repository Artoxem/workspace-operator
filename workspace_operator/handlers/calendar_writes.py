"""Calendar writes: update, delete and answer invitations.

`create_event` and `calendar_create_meeting` already exist; these handlers cover
the rest of the lifecycle. Request bodies are built by pure helpers so the
"only change what was passed" behaviour is unit-testable.
"""

import logging
from typing import Any, Dict, List, Optional

from ..config import Config
from ..google_clients import api_client, mcp_call
from ..text import clean_text
from .calendar_mcp import notification_level, update_event_arguments
from .calendar_times import (
    build_event_time,
    calendar_time_zone,
    is_date_only,
    needs_time_zone,
)

RESPONSES = {"accepted", "declined", "tentative"}
SEND_UPDATES = {"all", "externalOnly", "none"}

#: Fields Google owns; sending them back in a full update is rejected.
READ_ONLY_EVENT_FIELDS = frozenset(
    {
        "kind",
        "etag",
        "id",
        "status",
        "htmlLink",
        "created",
        "updated",
        "creator",
        "organizer",
        "iCalUID",
        "sequence",
        "eventType",
        "recurringEventId",
        "originalStartTime",
        "conferenceData",
        "hangoutLink",
        "attachments",
        "guestsCanModify",
        "guestsCanSeeOtherGuests",
        "guestsCanInviteOthers",
    }
)


def build_event_patch(
    summary: Optional[str] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    description: Optional[str] = None,
    location: Optional[str] = None,
    attendees: Optional[List[str]] = None,
    *,
    time_zone: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a patch body containing only the fields the caller provided.

    A date without a time (YYYY-MM-DD) becomes an all-day `date`; a date-time
    keeps its offset and only falls back to `time_zone` when it has none.
    """
    body: Dict[str, Any] = {}
    if summary is not None:
        body["summary"] = summary
    if start_time is not None:
        body["start"] = build_event_time(start_time, time_zone)
    if end_time is not None:
        body["end"] = build_event_time(end_time, time_zone)
    if description is not None:
        body["description"] = description
    if location is not None:
        body["location"] = location
    if attendees is not None:
        body["attendees"] = [{"email": email} for email in attendees]
    return body


def _stored_all_day(value: Dict[str, Any]) -> bool:
    return bool(str((value or {}).get("date") or "").strip())


def is_shape_change(
    event: Dict[str, Any],
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
) -> bool:
    """True when the patch switches the event between all-day and timed.

    Google answers `400 Invalid start time` when `events.patch` changes the
    shape, even though the value itself is valid; the conversion has to go
    through a full `events.update` instead.
    """
    if start_time is not None and is_date_only(start_time) != _stored_all_day(event.get("start", {})):
        return True
    if end_time is not None and is_date_only(end_time) != _stored_all_day(event.get("end", {})):
        return True
    return False


def build_full_event_body(event: Dict[str, Any], patch: Dict[str, Any]) -> Dict[str, Any]:
    """Merge a patch into the stored event for `events.update`.

    The read-only fields Google owns are dropped so the body can be sent back
    unchanged; every other property (colour, reminders, guests, ...) survives
    the round trip.
    """
    body = {key: value for key, value in event.items() if key not in READ_ONLY_EVENT_FIELDS}
    body.update(patch)
    return body


def is_gmail_event(event: Dict[str, Any]) -> bool:
    """True for events Google derived from a Gmail message.

    Such events keep their dates and summary tied to the message: the Calendar
    API answers `400 Bad Request` when a patch tries to move them. Only a
    delete plus a fresh event can change them, so callers get that advice
    instead of a bare HTTP error.
    """
    event_type = str(event.get("eventType") or "").strip().lower()
    return event_type.replace("_", "").replace("-", "") == "fromgmail"


def gmail_event_error() -> str:
    return (
        "Error: this event was created by Google from a Gmail message "
        "(eventType 'fromGmail'). Google keeps its dates and title tied to that "
        "message, so start/end/summary cannot be changed here (only the "
        "description can). Delete it and create a normal event instead."
    )


def set_attendee_response(event: Dict[str, Any], self_email: str, response: str) -> tuple[List[Dict[str, Any]], bool]:
    """Return an attendee list with self's responseStatus set.

    The second value reports whether the calendar owner is on the guest list.
    """
    wanted = (self_email or "").strip().lower()
    attendees = [dict(attendee) for attendee in event.get("attendees", [])]
    found = False
    for attendee in attendees:
        if str(attendee.get("email", "")).lower() == wanted:
            attendee["responseStatus"] = response
            found = True
    return attendees, found


def _service(config: Config):
    return api_client(config, "calendar", "v3")


def calendar_update_event_handler(
    config: Config,
    logger: logging.Logger,
    event_id: str,
    calendar_id: str = "primary",
    summary: Optional[str] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    description: Optional[str] = None,
    location: Optional[str] = None,
    attendees: Optional[List[str]] = None,
    send_updates: str = "none",
) -> str:
    try:
        if config.google_backend == "mcp":
            notify = str(send_updates or "none")
            if notify not in SEND_UPDATES:
                return f"Error: send_updates must be one of {', '.join(sorted(SEND_UPDATES))}."
            # UTC is only a validation placeholder; the MCP adapter omits it so
            # Google resolves offset-less values in the user's calendar zone.
            body = build_event_patch(
                summary,
                start_time,
                end_time,
                description,
                location,
                attendees,
                time_zone="UTC",
            )
            if not body:
                return (
                    "Error: nothing to update — pass at least one of summary, "
                    "start_time, end_time, description, location, attendees."
                )
            current_mcp: Dict[str, Any] = {}
            if any(field in body for field in ("summary", "start", "end", "attendees")):
                current_mcp = mcp_call(
                    config,
                    "calendar",
                    "get_event",
                    {"calendarId": calendar_id, "eventId": event_id},
                    logger=logger,
                )
                if is_gmail_event(current_mcp):
                    return gmail_event_error()
            updated = mcp_call(
                config,
                "calendar",
                "update_event",
                update_event_arguments(current_mcp, body, calendar_id, event_id, notify),
                logger=logger,
            )
            logger.info("Event updated: %s fields=%s", event_id, ",".join(sorted(body)))
            return (
                f"Event updated: {clean_text(updated.get('summary')) or event_id}\n"
                f"ID: {updated.get('id')} | fields: {', '.join(sorted(body))}\n"
                f"{updated.get('htmlLink', '')}"
            )

        service = _service(config)
        time_zone = calendar_time_zone(service, calendar_id) if needs_time_zone(start_time, end_time) else None
        current: Optional[Dict[str, Any]] = None
        if start_time is not None or end_time is not None or summary is not None:
            current = service.events().get(calendarId=calendar_id, eventId=event_id).execute()
            if is_gmail_event(current):
                return gmail_event_error()
        body = build_event_patch(
            summary,
            start_time,
            end_time,
            description,
            location,
            attendees,
            time_zone=time_zone,
        )
        if not body:
            return (
                "Error: nothing to update — pass at least one of summary, "
                "start_time, end_time, description, location, attendees."
            )

        notify = str(send_updates or "none")
        if notify not in SEND_UPDATES:
            return f"Error: send_updates must be one of {', '.join(sorted(SEND_UPDATES))}."

        if current is not None and is_shape_change(current, start_time, end_time):
            # All-day <-> timed needs a full update; patch answers 400.
            updated = (
                service.events()
                .update(
                    calendarId=calendar_id,
                    eventId=event_id,
                    body=build_full_event_body(current, body),
                    sendUpdates=notify,
                )
                .execute()
            )
        else:
            updated = (
                service.events()
                .patch(calendarId=calendar_id, eventId=event_id, body=body, sendUpdates=notify)
                .execute()
            )

        logger.info("Event updated: %s fields=%s", event_id, ",".join(sorted(body)))
        return (
            f"Event updated: {clean_text(updated.get('summary')) or event_id}\n"
            f"ID: {updated.get('id')} | fields: {', '.join(sorted(body))}\n"
            f"{updated.get('htmlLink', '')}"
        )
    except Exception as e:
        return f"Error updating event: {str(e)}"


def calendar_delete_event_handler(
    config: Config,
    logger: logging.Logger,
    event_id: str,
    calendar_id: str = "primary",
    confirm: bool = False,
    send_updates: str = "none",
) -> str:
    try:
        if not confirm:
            return (
                "⚠️ CONFIRMATION REQUIRED\n\n"
                f"This will delete event {event_id} from calendar '{calendar_id}'.\n"
                "To proceed, call again with confirm=true."
            )

        notify = str(send_updates or "none")
        if notify not in SEND_UPDATES:
            return f"Error: send_updates must be one of {', '.join(sorted(SEND_UPDATES))}."

        if config.google_backend == "mcp":
            mcp_call(
                config,
                "calendar",
                "delete_event",
                {
                    "calendarId": calendar_id,
                    "eventId": event_id,
                    "notificationLevel": notification_level(notify),
                },
                logger=logger,
            )
        else:
            service = _service(config)
            service.events().delete(calendarId=calendar_id, eventId=event_id, sendUpdates=notify).execute()

        logger.info("Event deleted: %s", event_id)
        return f"Event {event_id} deleted from calendar '{calendar_id}'."
    except Exception as e:
        return f"Error deleting event: {str(e)}"


def calendar_respond_to_invite_handler(
    config: Config,
    logger: logging.Logger,
    event_id: str,
    response: str,
    calendar_id: str = "primary",
    confirm: bool = False,
    send_updates: str = "all",
) -> str:
    try:
        answer = str(response or "").strip().lower()
        if answer not in RESPONSES:
            return f"Error: response must be one of {', '.join(sorted(RESPONSES))}."

        if not confirm:
            return (
                "⚠️ CONFIRMATION REQUIRED\n\n"
                f"This will answer '{answer}' to event {event_id}.\n"
                "To proceed, call again with confirm=True."
            )

        notify = str(send_updates or "all")
        if notify not in SEND_UPDATES:
            return f"Error: send_updates must be one of {', '.join(sorted(SEND_UPDATES))}."

        if config.google_backend == "mcp":
            event = mcp_call(
                config,
                "calendar",
                "respond_to_event",
                {
                    "calendarId": calendar_id,
                    "eventId": event_id,
                    "responseStatus": answer,
                    "notificationLevel": notification_level(notify),
                },
                logger=logger,
            )
        else:
            service = _service(config)
            entry = service.calendarList().get(calendarId=calendar_id).execute()
            self_email = entry.get("id") or ""

            event = service.events().get(calendarId=calendar_id, eventId=event_id).execute()
            attendees, found = set_attendee_response(event, self_email, answer)
            if not found:
                return f"Error: {self_email or 'your account'} is not on the guest list of event {event_id}."

            service.events().patch(
                calendarId=calendar_id,
                eventId=event_id,
                body={"attendees": attendees},
                sendUpdates=notify,
            ).execute()

        logger.info("Invite %s: %s", event_id, answer)
        return (
            f"Answered '{answer}' to '{clean_text(event.get('summary')) or event_id}'.\n"
            f"ID: {event_id} | send_updates: {notify}"
        )
    except Exception as e:
        return f"Error responding to invite: {str(e)}"
