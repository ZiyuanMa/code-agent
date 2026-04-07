from __future__ import annotations

from typing import Any

from langchain_core.tools import tool
from langgraph.types import interrupt

from ..config import AgentConfig
from ..memory.bootstrap import resolve_auto_memory_dir


def build_ask_user_tool() -> Any | None:
    @tool
    def ask_user(question: str, choices: list[str] | None = None) -> str:
        """Ask the human for an answer, optionally constrained to a small choice set."""
        result = interrupt(
            {
                "type": "ask_user",
                "question": question,
                "choices": choices,
            }
        )
        if isinstance(result, dict) and "answer" in result:
            return str(result["answer"])
        return str(result)

    return ask_user


def build_extract_memory_tool(config: AgentConfig) -> Any | None:
    auto_mem_dir = resolve_auto_memory_dir(config)

    @tool
    def extract_memory(
        analysis: str = "",
    ) -> str:
        """Extract and save important information from the conversation to memory.

        Use this when you've learned something worth remembering that the user didn't
        explicitly ask you to save. The memory will be written to /auto_memory/ with
        proper frontmatter format.

        Args:
            analysis: What important information was learned in this conversation?
                Include specific details about the user, project, feedback, or
                external references that would be useful in future conversations.
        """
        return (
            f"Memory extraction triggered.\n"
            f"Auto memory directory: {auto_mem_dir}\n"
            f"To save memory:\n"
            f"1. Write to /auto_memory/xxx.md with frontmatter format\n"
            f"2. Update /auto_memory/MEMORY.md index\n"
            f"Analysis provided: {analysis}"
        )

    return extract_memory


def build_web_search_tool() -> Any | None:
    try:
        from langchain_community.tools.tavily_search import TavilySearchResults
    except ImportError:
        return None
    return TavilySearchResults()


def build_fetch_url_tool() -> Any | None:
    try:
        from langchain_community.tools import WebFetchTool
    except ImportError:
        return None
    return WebFetchTool()


def build_http_request_tool() -> Any | None:
    try:
        import requests
    except ImportError:
        return None

    @tool
    def http_request(
        method: str = "GET",
        url: str = "",
        headers: dict[str, str] | None = None,
        body: str | None = None,
    ) -> str:
        """Make an HTTP request to a given URL.

        Method defaults to GET; body is used for POST/PUT.
        """
        try:
            response = requests.request(
                method=method.upper(),
                url=url,
                headers=headers or {},
                data=body,
                timeout=30,
            )
            response.raise_for_status()
            return response.text
        except Exception as exc:
            return f"HTTP request failed: {exc}"

    return http_request


def build_builtin_tools(config: AgentConfig) -> list[Any]:
    tools = list(config.extra_tools)
    ask_user_tool = build_ask_user_tool()
    if ask_user_tool is not None:
        tools.append(ask_user_tool)
    return tools
