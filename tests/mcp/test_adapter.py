from __future__ import annotations

from types import SimpleNamespace

from code_agent.mcp.adapter import _classify_tool_name, classify_mcp_tools


def test_classify_tool_name_distinguishes_read_and_write_verbs() -> None:
    assert _classify_tool_name("search_documents") == (True, False)
    assert _classify_tool_name("update_document") == (False, True)


def test_classify_mcp_tools_marks_side_effects_as_needing_approval() -> None:
    tools = [
        SimpleNamespace(name="list_files"),
        SimpleNamespace(name="delete_file"),
    ]

    infos = classify_mcp_tools(tools)

    assert infos[0].is_read_only is True
    assert infos[0].has_side_effect is False
    assert infos[0].needs_approval is False
    assert infos[1].is_read_only is False
    assert infos[1].has_side_effect is True
    assert infos[1].needs_approval is True
