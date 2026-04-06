from __future__ import annotations

from typing import Any

from ..config import AgentConfig
from ..tools.builtin import (
    build_fetch_url_tool,
    build_http_request_tool,
    build_web_search_tool,
)
from .editor import build_editor_spec
from .researcher import build_researcher_spec
from .verifier import build_verifier_spec


def _build_researcher_tools() -> list[Any]:
    tools: list[Any] = []
    ws = build_web_search_tool()
    if ws is not None:
        tools.append(ws)
    fu = build_fetch_url_tool()
    if fu is not None:
        tools.append(fu)
    hr = build_http_request_tool()
    if hr is not None:
        tools.append(hr)
    return tools


def build_default_subagents(
    config: AgentConfig,
    tools: list[Any] | None = None,
) -> list[dict[str, Any]]:
    if not config.enable_default_subagents:
        return []

    if tools is not None:
        return [
            build_researcher_spec(tools),
            build_editor_spec(tools),
            build_verifier_spec(tools),
        ]

    return [
        build_researcher_spec(_build_researcher_tools()),
        build_editor_spec([]),
        build_verifier_spec([]),
    ]
