"""Tests for the three tool profiles (no network, no credentials)."""

import unittest
from types import SimpleNamespace

from workspace_operator.profiles import (
    PROFILE_EXTERNAL,
    PROFILE_INTERNAL,
    PROFILE_READ_ONLY,
    ProfileError,
    resolve_profile,
)


def tool(name, read_only=False, destructive=False):
    return SimpleNamespace(
        name=name,
        annotations=SimpleNamespace(
            readOnlyHint=read_only, destructiveHint=destructive
        ),
    )


TOOLS = [
    tool("compare_tables", read_only=True),
    tool("drive_read", read_only=True),
    tool("gmail_write"),
    tool("send_email"),
]


class ProfileTests(unittest.TestCase):
    def test_internal_keeps_every_tool(self):
        profile = resolve_profile(PROFILE_INTERNAL)
        self.assertEqual(len(profile.filter(TOOLS)), 4)

    def test_default_profile_is_external(self):
        self.assertEqual(resolve_profile(None).name, PROFILE_EXTERNAL)
        self.assertEqual(resolve_profile("").name, PROFILE_EXTERNAL)

    def test_external_keeps_only_external_tools(self):
        profile = resolve_profile(PROFILE_EXTERNAL)
        names = [item.name for item in profile.filter(TOOLS)]
        self.assertEqual(names, ["compare_tables", "drive_read", "gmail_write"])

    def test_read_only_keeps_external_read_tools(self):
        profile = resolve_profile(PROFILE_READ_ONLY)
        names = [item.name for item in profile.filter(TOOLS)]
        self.assertEqual(names, ["compare_tables", "drive_read"])

    def test_full_is_a_temporary_alias_for_internal(self):
        profile = resolve_profile("full")
        self.assertEqual(profile.name, PROFILE_INTERNAL)
        self.assertEqual(len(profile.filter(TOOLS)), 4)

    def test_removed_profiles_raise_migration_error(self):
        for name in ("core", "read-write"):
            with self.assertRaises(ProfileError):
                resolve_profile(name)

    def test_allow_list_intersects_profile(self):
        profile = resolve_profile(
            PROFILE_INTERNAL, allowed_tools=["drive_read", "gmail_write"]
        )
        names = [item.name for item in profile.filter(TOOLS)]
        self.assertEqual(names, ["drive_read", "gmail_write"])

    def test_deny_list_wins_over_allow_list(self):
        profile = resolve_profile(
            PROFILE_INTERNAL,
            allowed_tools=["drive_read", "gmail_write"],
            denied_tools=["gmail_write"],
        )
        names = [item.name for item in profile.filter(TOOLS)]
        self.assertEqual(names, ["drive_read"])

    def test_allowed_names_uses_tool_annotations(self):
        profile = resolve_profile(PROFILE_READ_ONLY)
        self.assertEqual(
            profile.allowed_names(TOOLS), frozenset({"compare_tables", "drive_read"})
        )

    def test_plain_name_is_rejected_when_annotations_are_required(self):
        profile = resolve_profile(PROFILE_READ_ONLY)
        self.assertFalse(profile.allows("drive_read"))
        self.assertFalse(profile.allows("gmail_write"))

    def test_unknown_profile_raises(self):
        with self.assertRaises(ProfileError):
            resolve_profile("read-sometimes")

    def test_describe_mentions_profile_and_lists(self):
        profile = resolve_profile(
            PROFILE_INTERNAL, allowed_tools=["a"], denied_tools=["b"]
        )
        described = profile.describe()
        self.assertIn("profile=internal", described)
        self.assertIn("allowed=1", described)
        self.assertIn("denied=1", described)


if __name__ == "__main__":
    unittest.main()
