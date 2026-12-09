"""Tests for calendar update/delete/invite helpers (no network)."""

import unittest

from workspace_operator.handlers.calendar_writes import (
    build_event_patch,
    build_full_event_body,
    gmail_event_error,
    is_gmail_event,
    is_shape_change,
    set_attendee_response,
)

EVENT = {
    "summary": "Planning",
    "attendees": [
        {"email": "me@example.com", "responseStatus": "needsAction"},
        {"email": "bob@example.com", "responseStatus": "accepted"},
    ],
}


class PatchTests(unittest.TestCase):
    def test_only_provided_fields(self):
        body = build_event_patch(summary="New title")
        self.assertEqual(body, {"summary": "New title"})

    def test_times_are_wrapped(self):
        body = build_event_patch(
            start_time="2026-11-07T10:00:00+03:00",
            end_time="2026-11-07T10:30:00+03:00",
        )
        self.assertEqual(body["start"], {"dateTime": "2026-11-07T10:00:00+03:00"})
        self.assertEqual(body["end"], {"dateTime": "2026-11-07T10:30:00+03:00"})

    def test_dates_become_all_day_events(self):
        body = build_event_patch(start_time="2026-12-22", end_time="2026-12-26")
        self.assertEqual(body["start"], {"date": "2026-12-22"})
        self.assertEqual(body["end"], {"date": "2026-12-26"})

    def test_naive_times_use_the_calendar_zone(self):
        body = build_event_patch(
            start_time="2026-12-22T15:00:00",
            end_time="2026-12-22T16:00:00",
            time_zone="Europe/Minsk",
        )
        self.assertEqual(
            body["start"],
            {"dateTime": "2026-12-22T15:00:00", "timeZone": "Europe/Minsk"},
        )

    def test_attendees_are_mapped(self):
        body = build_event_patch(attendees=["a@x.io", "b@x.io"])
        self.assertEqual(body["attendees"], [{"email": "a@x.io"}, {"email": "b@x.io"}])

    def test_empty_patch(self):
        self.assertEqual(build_event_patch(), {})

    def test_empty_attendees_list_clears_guests(self):
        self.assertEqual(build_event_patch(attendees=[]), {"attendees": []})


TIMED = {"start": {"dateTime": "2026-12-22T15:00:00"}, "end": {"dateTime": "2026-12-26T12:00:00"}}
ALL_DAY = {"start": {"date": "2026-12-22"}, "end": {"date": "2026-12-27"}}


class ShapeChangeTests(unittest.TestCase):
    def test_timed_event_becomes_all_day(self):
        self.assertTrue(is_shape_change(TIMED, "2026-12-22", "2026-12-26"))

    def test_all_day_event_becomes_timed(self):
        self.assertTrue(is_shape_change(ALL_DAY, "2026-12-22T15:00:00+03:00", None))

    def test_same_shape_needs_no_full_update(self):
        self.assertFalse(is_shape_change(ALL_DAY, "2026-12-22", "2026-12-26"))
        self.assertFalse(is_shape_change(TIMED, None, None))

    def test_summary_only_patch_is_not_a_shape_change(self):
        self.assertFalse(is_shape_change(ALL_DAY))

    def test_full_body_drops_read_only_fields(self):
        event = {
            "id": "x",
            "etag": "e",
            "status": "confirmed",
            "summary": "Stay",
            "colorId": "9",
            "start": {"date": "2026-12-22"},
            "end": {"date": "2026-12-27"},
        }
        body = build_full_event_body(event, {"end": {"date": "2026-12-26"}})
        for field in ("id", "etag", "status"):
            self.assertNotIn(field, body)
        self.assertEqual(body["summary"], "Stay")
        self.assertEqual(body["colorId"], "9")
        self.assertEqual(body["end"], {"date": "2026-12-26"})
        self.assertEqual(body["start"], {"date": "2026-12-22"})


class GmailEventTests(unittest.TestCase):
    def test_detects_gmail_events(self):
        self.assertTrue(is_gmail_event({"eventType": "fromGmail"}))
        self.assertTrue(is_gmail_event({"eventType": "FROM_GMAIL"}))

    def test_regular_events_are_not_gmail(self):
        self.assertFalse(is_gmail_event({}))
        self.assertFalse(is_gmail_event({"eventType": "default"}))

    def test_message_explains_the_workaround(self):
        text = gmail_event_error()
        self.assertIn("fromGmail", text)
        self.assertIn("Delete it and create", text)


class ResponseTests(unittest.TestCase):
    def test_sets_self_response(self):
        attendees, found = set_attendee_response(EVENT, "ME@example.com", "declined")
        self.assertTrue(found)
        self.assertEqual(attendees[0]["responseStatus"], "declined")

    def test_leaves_other_attendees(self):
        attendees, _ = set_attendee_response(EVENT, "me@example.com", "accepted")
        self.assertEqual(attendees[1]["responseStatus"], "accepted")

    def test_not_on_guest_list(self):
        attendees, found = set_attendee_response(EVENT, "stranger@example.com", "accepted")
        self.assertFalse(found)
        self.assertEqual(len(attendees), 2)

    def test_does_not_mutate_input(self):
        set_attendee_response(EVENT, "me@example.com", "declined")
        self.assertEqual(EVENT["attendees"][0]["responseStatus"], "needsAction")

    def test_event_without_attendees(self):
        attendees, found = set_attendee_response({}, "me@example.com", "accepted")
        self.assertEqual(attendees, [])
        self.assertFalse(found)


if __name__ == "__main__":
    unittest.main()
