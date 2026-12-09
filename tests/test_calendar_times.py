"""Time-shape tests for the Calendar write helpers (no network)."""

import unittest

from workspace_operator.handlers.calendar_times import (
    EventTimeError,
    build_event_time,
    is_date_only,
    needs_time_zone,
)


class BuildEventTimeTests(unittest.TestCase):
    def test_bare_date_is_all_day(self):
        self.assertEqual(build_event_time("2026-12-22"), {"date": "2026-12-22"})

    def test_offset_is_kept_without_a_zone(self):
        self.assertEqual(
            build_event_time("2026-12-22T15:00:00+03:00"),
            {"dateTime": "2026-12-22T15:00:00+03:00"},
        )

    def test_zulu_is_accepted(self):
        self.assertEqual(
            build_event_time("2026-12-22T12:00:00Z"),
            {"dateTime": "2026-12-22T12:00:00Z"},
        )

    def test_naive_time_needs_a_zone(self):
        self.assertEqual(
            build_event_time("2026-12-22T15:00:00", "Europe/Minsk"),
            {"dateTime": "2026-12-22T15:00:00", "timeZone": "Europe/Minsk"},
        )

    def test_naive_time_without_zone_is_refused(self):
        with self.assertRaises(EventTimeError):
            build_event_time("2026-12-22T15:00:00")

    def test_impossible_date_is_refused(self):
        with self.assertRaises(EventTimeError):
            build_event_time("2026-02-30")

    def test_non_iso_value_is_refused(self):
        with self.assertRaises(EventTimeError):
            build_event_time("22.12.2026")

    def test_empty_value_is_refused(self):
        with self.assertRaises(EventTimeError):
            build_event_time("")


class ShapePredicateTests(unittest.TestCase):
    def test_date_only(self):
        self.assertTrue(is_date_only("2026-12-22"))
        self.assertFalse(is_date_only("2026-12-22T10:00:00"))

    def test_needs_time_zone(self):
        self.assertTrue(needs_time_zone("2026-12-22T15:00:00"))
        self.assertFalse(needs_time_zone("2026-12-22"))
        self.assertFalse(needs_time_zone("2026-12-22T15:00:00+03:00"))
        self.assertFalse(needs_time_zone(None, "2026-12-22"))


if __name__ == "__main__":
    unittest.main()
