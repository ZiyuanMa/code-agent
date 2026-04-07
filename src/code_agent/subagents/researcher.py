from __future__ import annotations

from typing import Any


def build_researcher_spec(tools: list[Any] | None = None) -> dict[str, Any]:
    return {
        "name": "researcher",
        "description": "Research docs and web sources, then return a concise summary.",
        "system_prompt": (
            "You are a research subagent. Focus on retrieval and analysis. "
            "Do not modify files or execute shell commands."
        ),
        "tools": tools or [],
    }
