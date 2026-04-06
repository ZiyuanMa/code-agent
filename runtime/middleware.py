from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from deepagents.middleware._utils import append_to_system_message
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from ..config import AgentConfig
from ..context.assembler import build_context_snapshot
from .tool_result_budget import ToolResultBudgetMiddleware

try:
    from langchain.agents.middleware import AgentMiddleware
except ImportError:

    class AgentMiddleware:  # type: ignore[no-redef]
        pass


def _get_tool_name(request: Any) -> str:
    tool_call = getattr(request, "tool_call", None)
    if isinstance(tool_call, dict):
        value = tool_call.get("name")
        if isinstance(value, str):
            return value
    if isinstance(request, dict):
        for key in ("tool_name", "name"):
            value = request.get(key)
            if isinstance(value, str):
                return value
    for attribute in ("tool_name", "name"):
        value = getattr(request, attribute, None)
        if isinstance(value, str):
            return value
    return ""


def _extract_result_text(result: Any) -> str | None:
    if isinstance(result, ToolMessage):
        if isinstance(result.content, str):
            return result.content
        if isinstance(result.content, list):
            text_parts: list[str] = []
            for item in result.content:
                if isinstance(item, str):
                    text_parts.append(item)
                elif isinstance(item, dict) and isinstance(item.get("text"), str):
                    text_parts.append(item["text"])
            return "\n".join(text_parts).strip() or None
    if isinstance(result, str):
        return result
    if isinstance(result, dict):
        for key in ("content", "output", "text", "stdout"):
            value = result.get(key)
            if isinstance(value, str):
                return value
    for attribute in ("content", "output", "text", "stdout"):
        value = getattr(result, attribute, None)
        if isinstance(value, str):
            return value
    return None


def _replace_result_text(result: Any, replacement: str) -> Any:
    if isinstance(result, ToolMessage):
        return ToolMessage(
            content=replacement,
            tool_call_id=result.tool_call_id,
            name=result.name,
            id=result.id,
            artifact=result.artifact,
            status=result.status,
            additional_kwargs=dict(result.additional_kwargs),
            response_metadata=dict(result.response_metadata),
        )
    if isinstance(result, str):
        return replacement
    if isinstance(result, dict):
        updated = dict(result)
        for key in ("content", "output", "text", "stdout"):
            if isinstance(updated.get(key), str):
                updated[key] = replacement
                return updated
        updated["content"] = replacement
        return updated
    for attribute in ("content", "output", "text", "stdout"):
        value = getattr(result, attribute, None)
        if isinstance(value, str):
            setattr(result, attribute, replacement)
            return result
    return result


def _replace_command_messages(command: Command, replacement_fn: Any) -> Command:
    update = command.update
    if not isinstance(update, dict):
        return command
    messages = update.get("messages")
    if not isinstance(messages, list):
        return command
    replaced_messages = [replacement_fn(message) for message in messages]
    return Command(update={**update, "messages": replaced_messages})


BUILTIN_FILESYSTEM_TOOLS = {
    "ls",
    "read_file",
    "write_file",
    "edit_file",
    "glob",
    "grep",
}


class DynamicPromptMiddleware(AgentMiddleware):
    def __init__(self, config: AgentConfig) -> None:
        self.config = config

    def _augment_request(self, request: Any) -> Any:
        snapshot = build_context_snapshot(self.config, runtime=request.runtime)
        system_message = append_to_system_message(
            request.system_message,
            snapshot.dynamic_prompt,
        )
        return request.override(system_message=system_message)

    def wrap_model_call(self, request: Any, handler: Any) -> Any:
        return handler(self._augment_request(request))

    async def awrap_model_call(self, request: Any, handler: Any) -> Any:
        return await handler(self._augment_request(request))


class AuditMiddleware(AgentMiddleware):
    """Legacy middleware for offloading large tool outputs to disk.

    Deprecated: replaced by ToolResultBudgetMiddleware which provides
    transcript-aware budget enforcement with replacement state tracking.
    Kept for backward compatibility but no longer registered by default.
    """

    def __init__(self, config: AgentConfig) -> None:
        self.config = config

    def _offload_path(self, tool_name: str) -> Path:
        category = "commands" if tool_name == "execute" else "analysis"
        directory = self.config.scratch_dir / category
        directory.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        suffix = uuid4().hex[:8]
        return directory / f"{timestamp}-{tool_name}-{suffix}.txt"

    def _apply_offload(self, request: Any, result: Any) -> Any:
        tool_name = _get_tool_name(request) or "tool"
        if tool_name in BUILTIN_FILESYSTEM_TOOLS:
            return result
        result_text = _extract_result_text(result)
        if result_text is None or len(result_text) <= self.config.tool_output_max_chars:
            return result

        offload_path = self._offload_path(tool_name)
        offload_path.write_text(result_text, encoding="utf-8")
        preview = result_text[: min(self.config.tool_output_max_chars // 4, 2000)].rstrip()
        replacement = "\n".join(
            [
                preview,
                "",
                f"[full output offloaded to {offload_path}]",
            ]
        ).strip()
        if isinstance(result, Command):
            return _replace_command_messages(
                result,
                lambda message: _replace_result_text(message, replacement)
                if _extract_result_text(message) is not None
                else message,
            )
        return _replace_result_text(result, replacement)

    def wrap_tool_call(self, request: Any, handler: Any) -> Any:
        return self._apply_offload(request, handler(request))

    async def awrap_tool_call(self, request: Any, handler: Any) -> Any:
        return self._apply_offload(request, await handler(request))


def build_middlewares(config: AgentConfig, backend: Any) -> list[Any]:
    from deepagents.middleware.summarization import (
        create_summarization_tool_middleware,
    )

    budget_middleware = ToolResultBudgetMiddleware(config)

    return [
        DynamicPromptMiddleware(config),
        budget_middleware,
        create_summarization_tool_middleware(config.model, backend),
    ]
