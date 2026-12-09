"""External MCP profile: visible tools and REST-only action removal."""

import logging

import pytest

from workspace_operator.config import Config
from workspace_operator.profiles import resolve_profile
from workspace_operator.server import _tools, create_server
from workspace_operator.toolset import build_catalog, build_surface
from workspace_operator.toolset.catalog import EXTERNAL_TOOL_NAMES


def external_surface():
    return build_surface(build_catalog(_tools()), "external")


def test_external_profile_hides_rest_only_tools():
    surface = external_surface()
    names = {tool.name for tool in surface}
    assert names == EXTERNAL_TOOL_NAMES
    for hidden in (
        "forms_read",
        "forms_write",
        "postmaster_read",
        "script_read",
        "script_write",
        "script_run",
        "bulk_plan",
        "bulk_run",
        "workspace_search",
        "digest",
        "drive_permissions",
        "gmail_delete",
    ):
        assert hidden not in names


def test_external_profile_removes_rest_only_actions():
    surface = external_surface()
    gmail = surface.get("gmail_read")
    drive = surface.get("drive_write")
    calendar = surface.get("calendar_write")
    assert gmail is not None and drive is not None and calendar is not None
    assert gmail.action_names == (
        "profile",
        "list",
        "read",
        "thread",
        "search",
        "labels",
        "filters",
    )
    assert "restore" not in drive.action_names
    assert "move" not in calendar.action_names
    assert gmail.input_schema["properties"]["action"]["enum"] == list(gmail.action_names)


def test_external_profile_keeps_mcp_write_tools():
    surface = external_surface()
    for name in (
        "drive_write",
        "read_doc",
        "docs_write",
        "docs_edit",
        "sheets_write",
        "sheets_format",
        "gmail_write",
        "calendar_write",
        "tasks_write",
        "compare_tables",
    ):
        assert surface.get(name) is not None


def test_external_profile_requires_mcp_backend():
    config = Config(
        client_secrets_file="x",
        token_file="x",
        backup_dir="x",
        log_file=None,
        mcp_auth_token=None,
        scopes=[],
        google_backend="rest",
        tool_profile="external",
    )
    with pytest.raises(SystemExit, match="requires google_backend=mcp"):
        create_server(config, logging.getLogger("test.external-profile"))


def test_external_profile_resolver_only_exposes_external_names():
    profile = resolve_profile("external")
    names = profile.allowed or frozenset()
    assert "drive_write" in names
    assert "gmail_read" in names
    assert "forms_read" not in names
