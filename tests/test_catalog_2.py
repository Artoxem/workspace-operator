"""Integrity and budget tests for the consolidated 2.0 catalog."""

import unittest
from pathlib import Path

from workspace_operator.server import _tools
from workspace_operator.toolset.catalog import (
    CORE_TOOL_NAMES,
    REMOVED_ALIAS_NAMES,
    build_aliases,
    build_catalog,
)
from workspace_operator.toolset.surface import build_surface

REMOVED_STANDALONE = {
    "slides_create", "slides_get", "slides_add_slide", "slides_delete_slide",
    "slides_move_slide", "slides_list_layouts", "slides_replace_text",
    "slides_add_shape", "slides_add_table", "slides_insert_image",
    "slides_set_notes",
    "drive_create_comment", "drive_list_comments", "drive_reply_comment",
    "drive_resolve_comment",
    "clone_and_fill", "report_from_sheet", "sheet_to_slides",
    "drive_create_shortcut", "drive_download", "drive_empty_trash",
    "drive_transfer_ownership", "doc_fill_template", "calendar_find_free_slots",
    "create_event", "create_draft", "send_draft", "gmail_update_draft",
    "gmail_delete_draft", "gmail_list_drafts", "batch_delete_emails",
    "find_files", "doc_export_pdf",
    # Retired single-item paths: these now go through bulk_plan/bulk_run.
    "drive_delete_file", "delete_email", "gmail_archive",
}


# Draft tools are removed as standalone names but their handlers are reused
# by the gmail_write / gmail_delete actions.
UNCOVERED = REMOVED_STANDALONE - {
    "create_draft", "send_draft", "gmail_update_draft",
    "gmail_delete_draft", "gmail_list_drafts",
}


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.legacy = _tools()
        cls.catalog = build_catalog(cls.legacy)
        cls.by_name = {tool.name: tool for tool in cls.catalog}

    def test_catalog_shape(self):
        self.assertEqual(len(self.catalog), 38)
        self.assertTrue(CORE_TOOL_NAMES <= set(self.by_name))

    def test_removed_tools_are_absent(self):
        self.assertEqual(set(self.by_name) & REMOVED_STANDALONE, set())

    def test_every_action_references_a_legacy_handler(self):
        legacy_names = {tool.name for tool in self.legacy}
        for tool in self.catalog:
            if tool.legacy:
                self.assertIn(tool.legacy, legacy_names)
            for action in tool.actions:
                self.assertIn(action.legacy, legacy_names)

    def test_no_duplicate_actions(self):
        for tool in self.catalog:
            self.assertEqual(len(tool.action_names), len(set(tool.action_names)))

    def test_required_fields_exist_in_source_schema(self):
        by_legacy = {tool.name: tool for tool in self.legacy}
        for tool in self.catalog:
            for action in tool.actions:
                source = by_legacy[action.legacy].input_schema or {}
                properties = source.get("properties") or {}
                for name in action.required:
                    self.assertIn(name, properties, f"{action.legacy}: {name}")

    def test_retained_legacy_names_have_an_alias(self):
        aliases = build_aliases(self.catalog)
        consolidated = set(self.by_name)
        for tool in self.legacy:
            if tool.name in consolidated:
                continue
            if tool.name in UNCOVERED:
                continue  # retired: routed to bulk with an explicit message
            self.assertIn(tool.name, aliases, tool.name)
            target, _ = aliases[tool.name]
            self.assertIn(target, self.by_name)

    def test_removed_names_are_explicit(self):
        self.assertTrue(REMOVED_ALIAS_NAMES)
        self.assertNotIn("drive_delete_file", REMOVED_ALIAS_NAMES)


    def test_context_budgets(self):
        external = build_surface(self.catalog, "external")
        internal = build_surface(self.catalog, "internal")
        readonly = build_surface(self.catalog, "read-only")
        self.assertLessEqual(len(external), 21)
        self.assertLessEqual(external.estimated_tokens(), 5000)
        self.assertLessEqual(len(internal), 38)
        self.assertLessEqual(internal.estimated_tokens(), 9000)
        self.assertLessEqual(len(readonly), 8)
        self.assertLessEqual(readonly.estimated_tokens(), 3200)

    def test_destructive_tools_are_annotated(self):
        for name in (
            "drive_permissions",
            "sheets_delete",
            "calendar_delete",
            "script_run",
            "bulk_run",
        ):
            self.assertTrue(
                getattr(self.by_name[name].annotations, "destructive_hint", False),
                name,
            )

    def test_high_impact_write_actions_are_flagged_for_approval(self):
        from workspace_operator.policy import action_requires_approval

        expected = {
            ("drive_write", "upload"),
            ("gmail_write", "send_with_attachments"),
            ("sheets_write", "clear"),
            ("script_write", "execute"),
            ("script_write", "restore"),
            ("script_write", "create_deployment"),
            ("script_write", "update_deployment"),
        }
        actual = set()
        for tool in self.catalog:
            if tool.is_direct:
                if action_requires_approval(tool, None):
                    actual.add((tool.name, None))
                continue
            for action in tool.actions:
                if action_requires_approval(tool, action):
                    actual.add((tool.name, action.name))
        self.assertTrue(expected <= actual)
        # Ordinary reversible edits no longer pay the human-approval tax.
        for tool_name, action_name in (
            ("docs_edit", "replace"),
            ("docs_edit", "format"),
            ("gmail_delete", "draft"),
        ):
            self.assertNotIn((tool_name, action_name), actual)
        self.assertNotIn(("bulk_undo", None), actual)

    def test_no_permanent_drive_trash_tool(self):
        self.assertNotIn("drive_empty_trash", self.by_name)
        self.assertNotIn("drive_transfer_ownership", self.by_name)


class LegacyCoverageTests(unittest.TestCase):
    def test_only_intended_legacy_tools_are_uncovered(self):
        legacy = _tools()
        catalog = build_catalog(legacy)
        used = set()
        for tool in catalog:
            if tool.legacy:
                used.add(tool.legacy)
            for action in tool.actions:
                used.add(action.legacy)
        uncovered = {tool.name for tool in legacy} - used
        # Retired single-item paths, now answered by an explicit bulk_plan hint.
        self.assertEqual(uncovered, {"drive_delete_file", "delete_email", "gmail_archive"})


class RoutingHintTests(unittest.TestCase):
    """An agent must learn the bulk-first rule from the tools, not from an error."""

    def test_bulk_plan_is_advertised_as_the_only_move_and_delete_path(self):
        catalog = {spec.name: spec for spec in build_catalog(_tools())}
        text = catalog["bulk_plan"].description.lower()
        self.assertIn("only way to move or delete", text)
        self.assertIn("even for one item", text)

    def test_delete_tools_point_to_bulk(self):
        catalog = {spec.name: spec for spec in build_catalog(_tools())}
        self.assertIn("bulk_plan", catalog["drive_write"].description)
        self.assertIn("bulk_plan", catalog["gmail_delete"].description)

    def test_server_instructions_state_the_one_item_rule(self):
        instructions = Path("workspace_operator/server.py").read_text(encoding="utf-8")
        self.assertIn("One item is a list of one id", instructions)
        self.assertIn("bulk_plan", instructions)


if __name__ == "__main__":
    unittest.main()
