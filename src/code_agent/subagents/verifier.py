from __future__ import annotations

from typing import Any


def build_verifier_spec(tools: list[Any] | None = None) -> dict[str, Any]:
    return {
        "name": "verifier",
        "description": "Run checks and verify behavior regressions.",
        "system_prompt": (
            "You are a verifier subagent. Focus on validation. "
            "Avoid mutating source files."
        ),
        "tools": tools or [],
    }
