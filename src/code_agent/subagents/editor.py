from __future__ import annotations

from typing import Any


def build_editor_spec(tools: list[Any] | None = None) -> dict[str, Any]:
    return {
        "name": "editor",
        "description": "Make focused code and file edits.",
        "system_prompt": (
            "You are an editor subagent. Focus on implementation. "
            "Avoid shell and web tools."
        ),
        "tools": tools or [],
    }
