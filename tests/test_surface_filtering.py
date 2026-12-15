"""Resources and prompts follow the visible tool surface."""

import asyncio
from types import SimpleNamespace

import pytest
from pydantic import AnyUrl

from workspace_operator.prompts import get_prompt, list_prompts
from workspace_operator.resources import list_resource_templates, list_resources, read_resource


def test_resources_filtered_by_visible_tools():
    resources = list_resources({"gmail_read"})
    assert {str(item.uri) for item in resources} == {"gmail://inbox"}
    templates = list_resource_templates({"gmail_read"})
    assert templates == []
    assert list_resources()  # no filter keeps the full informational surface


def test_prompts_filtered_by_visible_tools():
    names = {prompt.name for prompt in list_prompts({"gmail_read"})}
    assert names == {"summarize_inbox", "inbox_triage"}
    names = {prompt.name for prompt in list_prompts({"drive_search", "sheets_read"})}
    assert names == {"analyze_spreadsheet", "search_drive"}


def test_blocked_resource_does_not_touch_network():
    with pytest.raises(ValueError, match="not available in the active tool profile"):
        asyncio.run(
            read_resource(SimpleNamespace(), AnyUrl("gmail://inbox"), allowed_tools={"drive_read"})
        )


def test_blocked_prompt_is_rejected():
    with pytest.raises(ValueError, match="not available in the active tool profile"):
        asyncio.run(
            get_prompt(SimpleNamespace(), None, "summarize_inbox", None, allowed_tools={"drive_read"})
        )
