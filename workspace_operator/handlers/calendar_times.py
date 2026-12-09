"""Translate ISO input into Google Calendar start/end objects.

Google Calendar keeps two kinds of events apart:

* all-day events carry "date" (YYYY-MM-DD) and an *exclusive* end date;
* timed events carry "dateTime" (RFC 3339) and, when the stamp has no offset,
  a "timeZone".

The write handlers used to hard-code {"dateTime": value, "timeZone": "UTC"}
for every call. A bare date then reached Google as an invalid dateTime
(400 Bad Request), and a stamp that already carried an offset was sent
together with a conflicting UTC zone (400 Invalid start time). The result was
that all-day events could not be created or edited, so every approved
calendar change ended in a failed call. The helpers below pick the right
shape instead of forcing one.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class EventTimeError(ValueError):
    """The value cannot be sent to the Calendar API as a start/end."""


def is_date_only(value: Optional[str]) -> bool:
    """True for YYYY-MM-DD, i.e. an all-day start/end."""
    return bool(DATE_ONLY.match(str(value or "").strip()))


def _parse(text: str) -> datetime:
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise EventTimeError(
            f"'{text}' is neither an ISO date (YYYY-MM-DD) nor an ISO "
            "date-time (YYYY-MM-DDTHH:MM:SS, optionally with Z or +HH:MM)."
        ) from exc


def needs_time_zone(*values: Optional[str]) -> bool:
    """True when a value is a date-time without an offset."""
    for value in values:
        text = str(value or "").strip()
        if not text or is_date_only(text):
            continue
        if _parse(text).tzinfo is None:
            return True
    return False


def calendar_time_zone(service: object, calendar_id: str) -> Optional[str]:
    """The calendar's own time zone, used only for offset-less date-times."""
    try:
        entry = service.calendarList().get(calendarId=calendar_id).execute()  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - a missing zone only matters for naive stamps
        return None
    if not isinstance(entry, dict):
        return None
    zone = entry.get("timeZone")
    return str(zone) if zone else None


def build_event_time(value: str, time_zone: Optional[str] = None) -> dict:
    """Return the Calendar API start/end object for one user value.

    build_event_time("2026-12-22") -> {"date": "2026-12-22"}
    build_event_time("2026-12-22T15:00:00+03:00") -> {"dateTime": "..."}
    build_event_time("2026-12-22T15:00:00", "Europe/Minsk")
        -> {"dateTime": "...", "timeZone": "Europe/Minsk"}
    """
    text = str(value or "").strip()
    if not text:
        raise EventTimeError("start_time/end_time must not be empty.")

    if DATE_ONLY.match(text):
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError as exc:
            raise EventTimeError(f"'{text}' is not a real calendar date.") from exc
        return {"date": text}

    parsed = _parse(text)
    if parsed.tzinfo is None:
        if not time_zone:
            raise EventTimeError(
                f"'{text}' has no UTC offset, so the calendar time zone is "
                "needed to place it. Pass an offset (e.g. +03:00) or use a "
                "calendar whose time zone is known."
            )
        return {"dateTime": text, "timeZone": time_zone}
    # An explicit offset is authoritative; Google rejects a conflicting timeZone.
    return {"dateTime": text}
