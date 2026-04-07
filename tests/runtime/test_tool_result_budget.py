from __future__ import annotations

from pathlib import Path

from langchain_core.messages import ToolMessage

from code_agent.runtime.tool_result_budget import (
    PERSISTED_OUTPUT_CLOSING_TAG,
    PERSISTED_OUTPUT_TAG,
    _build_replacement_message,
    _content_size,
    _extract_tool_result_id,
    _generate_preview,
    _has_image_block,
    _is_already_compacted,
)


def test_generate_preview_prefers_nearby_newline_boundary() -> None:
    preview, has_more = _generate_preview("1234567\n8901234567890", 12)

    assert preview == "1234567"
    assert has_more is True


def test_build_replacement_message_includes_expected_metadata() -> None:
    message = _build_replacement_message(
        Path("/tmp/tool-results/result.txt"),
        original_size=42,
        preview="hello world",
        has_more=True,
    )

    assert message.startswith(PERSISTED_OUTPUT_TAG)
    assert "Output too large (42 chars)." in message
    assert "Preview (first 11 chars):" in message
    assert "hello world" in message
    assert message.endswith(PERSISTED_OUTPUT_CLOSING_TAG)


def test_content_size_handles_strings_and_structured_text_blocks() -> None:
    content = [
        "alpha",
        {"type": "text", "text": "beta"},
        {"type": "text", "text": 123},
        {"type": "image", "text": "ignored-for-type-but-still-text"},
    ]

    assert _content_size("plain-text") == 10
    expected = len("alpha") + len("beta") + len("ignored-for-type-but-still-text")
    assert _content_size(content) == expected


def test_extract_tool_result_id_prefers_known_message_keys() -> None:
    tool_message = ToolMessage(content="ok", tool_call_id="tool-123", name="demo")

    assert _extract_tool_result_id(tool_message) == "tool-123"
    assert _extract_tool_result_id({"tool_use_id": "dict-456"}) == "dict-456"


def test_compaction_and_image_block_detection() -> None:
    assert _is_already_compacted(f"{PERSISTED_OUTPUT_TAG}\npreview\n{PERSISTED_OUTPUT_CLOSING_TAG}")
    assert not _is_already_compacted("plain text")
    assert _has_image_block([{"type": "image", "source": "x"}])
    assert not _has_image_block([{"type": "text", "text": "hello"}])
