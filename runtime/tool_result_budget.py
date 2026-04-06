"""Transcript-aware tool result budget with replacement state tracking.

Mirrors Claude Code's stable main-path behavior:
- Per-message aggregate budget enforcement
- ContentReplacementState for prompt cache stability
- Disk persistence for large tool results
- Resume reconstruction from checkpoint state
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from deepagents.middleware._utils import append_to_system_message
from langchain_core.messages import AIMessage, ToolMessage

try:
    from langchain.agents.middleware import AgentMiddleware
except ImportError:

    class AgentMiddleware:  # type: ignore[no-redef]
        pass


from ..config import AgentConfig

logger = logging.getLogger(__name__)

# XML tags matching Claude Code's convention
PERSISTED_OUTPUT_TAG = "<persisted-output>"
PERSISTED_OUTPUT_CLOSING_TAG = "</persisted-output>"

# Tools whose output should never be persisted (e.g. file readers that the
# model can re-read on demand).
BUILTIN_FILESYSTEM_TOOLS = frozenset(
    {
        "ls",
        "read_file",
        "write_file",
        "edit_file",
        "glob",
        "grep",
    }
)


# ---------------------------------------------------------------------------
# Replacement state
# ---------------------------------------------------------------------------


@dataclass
class ContentReplacementState:
    """Tracks replacement decisions across turns for prompt cache stability.

    Attributes:
        seen_ids: Every tool_call_id that has passed through the budget check.
            Once seen, a result's fate is frozen — replacing it later would
            change the wire-format prefix and break prompt cache.
        replacements: Subset of seen_ids that were persisted to disk, mapped
            to the exact preview string shown to the model. Re-application is
            a dict lookup — zero I/O, byte-identical, cannot fail.
    """

    seen_ids: set[str] = field(default_factory=set)
    replacements: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize for checkpoint persistence."""
        return {
            "seen_ids": list(self.seen_ids),
            "replacements": dict(self.replacements),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ContentReplacementState:
        """Reconstruct from checkpoint data."""
        return cls(
            seen_ids=set(data.get("seen_ids", [])),
            replacements=dict(data.get("replacements", {})),
        )


# ---------------------------------------------------------------------------
# Persistence helpers
# ---------------------------------------------------------------------------


def _tool_results_dir(config: AgentConfig) -> Path:
    directory = config.scratch_dir / "tool-results"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _persist_tool_result(
    tool_call_id: str,
    content: str,
    config: AgentConfig,
) -> Path:
    """Write full tool result to disk. Skip if file already exists."""
    filepath = _tool_results_dir(config) / f"{tool_call_id}.txt"
    if not filepath.exists():
        filepath.write_text(content, encoding="utf-8")
    return filepath


def _generate_preview(content: str, max_bytes: int) -> tuple[str, bool]:
    """Generate a preview, truncating at a newline boundary when possible."""
    if len(content) <= max_bytes:
        return content, False
    truncated = content[:max_bytes]
    last_newline = truncated.rfind("\n")
    cut_point = last_newline if last_newline > max_bytes * 0.5 else max_bytes
    return content[:cut_point], True


def _build_replacement_message(
    filepath: Path,
    original_size: int,
    preview: str,
    has_more: bool,
) -> str:
    """Build the <persisted-output> replacement block."""
    lines = [
        f"{PERSISTED_OUTPUT_TAG}",
        f"Output too large ({original_size} chars). Full output saved to: {filepath}",
        "",
        f"Preview (first {len(preview)} chars):",
        preview,
        "..." if has_more else "",
        PERSISTED_OUTPUT_CLOSING_TAG,
    ]
    return "\n".join(lines).strip()


# ---------------------------------------------------------------------------
# Budget enforcement
# ---------------------------------------------------------------------------


def _content_size(content: Any) -> int:
    """Estimate the character size of a tool result."""
    if isinstance(content, str):
        return len(content)
    if isinstance(content, list):
        total = 0
        for block in content:
            if isinstance(block, str):
                total += len(block)
            elif isinstance(block, dict):
                text = block.get("text", "")
                if isinstance(text, str):
                    total += len(text)
        return total
    return 0


def _extract_tool_result_id(message: Any) -> str | None:
    """Extract tool_call_id from a ToolMessage."""
    if isinstance(message, ToolMessage):
        return getattr(message, "tool_call_id", None) or getattr(message, "id", None)
    if isinstance(message, dict):
        return message.get("tool_call_id") or message.get("tool_use_id") or message.get("id")
    return getattr(message, "tool_call_id", None) or getattr(message, "id", None)


def _extract_tool_result_content(message: Any) -> Any:
    """Extract the content from a tool result message."""
    if isinstance(message, ToolMessage):
        return message.content
    if isinstance(message, dict):
        return message.get("content")
    return getattr(message, "content", None)


def _is_already_compacted(content: Any) -> bool:
    """Check if content was already replaced by a prior budget pass."""
    if isinstance(content, str):
        return content.startswith(PERSISTED_OUTPUT_TAG)
    return False


def _has_image_block(content: Any) -> bool:
    """Check if content contains image blocks (should not be persisted)."""
    if isinstance(content, list):
        return any(isinstance(b, dict) and b.get("type") == "image" for b in content)
    return False


def _replace_tool_message_content(message: ToolMessage, new_content: str) -> ToolMessage:
    """Create a new ToolMessage with replaced content."""
    return ToolMessage(
        content=new_content,
        tool_call_id=message.tool_call_id,
        name=message.name,
        id=message.id,
        artifact=message.artifact,
        status=message.status,
        additional_kwargs=dict(message.additional_kwargs),
        response_metadata=dict(message.response_metadata),
    )


def enforce_tool_result_budget(
    messages: list,
    state: ContentReplacementState,
    config: AgentConfig,
    skip_tool_names: set[str] | None = None,
) -> tuple[list, list[dict]]:
    """Enforce per-message tool result budget with replacement state tracking.

    For each contiguous group of tool results, if the aggregate size exceeds
    the per-message limit, the largest FRESH (never-before-seen) results are
    persisted to disk and replaced with previews.

    Args:
        messages: List of LangChain messages (may include ToolMessage, AIMessage, etc.)
        state: ContentReplacementState — MUTATED in place
        config: AgentConfig for paths and limits
        skip_tool_names: Tool names to never persist (e.g. file readers)

    Returns:
        Tuple of (modified messages list, newly replaced records).
        If no replacement occurred, returns the original messages list.
    """
    limit = config.tool_result_budget_limit
    preview_size = config.tool_result_preview_size

    # Collect tool result groups: contiguous runs of ToolMessages between
    # AIMessages form a single budget group (matching API-level grouping).
    groups: list[list[tuple[int, Any]]] = []
    current_group: list[tuple[int, Any]] = []

    for idx, msg in enumerate(messages):
        if isinstance(msg, ToolMessage):
            current_group.append((idx, msg))
        elif isinstance(msg, AIMessage):
            if current_group:
                groups.append(current_group)
                current_group = []
        else:
            # Non-tool, non-AI messages break the group
            if current_group:
                groups.append(current_group)
                current_group = []

    if current_group:
        groups.append(current_group)

    replacement_map: dict[str, str] = {}
    newly_replaced: list[dict] = []
    any_changed = False

    for group in groups:
        # Partition into mustReapply / frozen / fresh
        must_reapply: list[tuple[int, Any, str]] = []
        frozen: list[tuple[int, Any, int]] = []
        fresh: list[tuple[int, Any, int]] = []

        for idx, msg in group:
            tool_id = _extract_tool_result_id(msg)
            content = _extract_tool_result_content(msg)
            if tool_id is None or content is None:
                continue

            size = _content_size(content)

            # Already compacted by a prior pass — skip
            if _is_already_compacted(content):
                continue

            # Image blocks — skip
            if _has_image_block(content):
                continue

            # Check prior decision state
            cached_replacement = state.replacements.get(tool_id)
            if cached_replacement is not None:
                must_reapply.append((idx, msg, cached_replacement))
            elif tool_id in state.seen_ids:
                frozen.append((idx, msg, size))
            else:
                fresh.append((idx, msg, size))

        # Re-apply cached replacements (zero I/O, byte-identical)
        for idx, msg, cached in must_reapply:
            replacement_map[idx] = cached
            any_changed = True

        # Mark frozen/fresh as seen (frozen ones stay frozen forever)
        for idx, msg, size in frozen:
            tool_id = _extract_tool_result_id(msg)
            if tool_id:
                state.seen_ids.add(tool_id)

        # Skip tools that should never be persisted
        if skip_tool_names:
            eligible_fresh = []
            for idx, msg, size in fresh:
                tool_name = getattr(msg, "name", "") or ""
                if tool_name in skip_tool_names:
                    tool_id = _extract_tool_result_id(msg)
                    if tool_id:
                        state.seen_ids.add(tool_id)
                else:
                    eligible_fresh.append((idx, msg, size))
        else:
            eligible_fresh = fresh

        # Check if group exceeds budget
        frozen_size = sum(s for _, _, s in frozen)
        fresh_size = sum(s for _, _, s in eligible_fresh)

        if frozen_size + fresh_size <= limit:
            # Under budget — mark all fresh as seen (frozen, never replace)
            for idx, msg, size in eligible_fresh:
                tool_id = _extract_tool_result_id(msg)
                if tool_id:
                    state.seen_ids.add(tool_id)
            continue

        # Over budget — greedily replace largest fresh results
        eligible_fresh.sort(key=lambda x: x[2], reverse=True)
        remaining = frozen_size + fresh_size
        selected: list[tuple[int, Any, int]] = []

        for item in eligible_fresh:
            if remaining <= limit:
                break
            selected.append(item)
            remaining -= item[2]  # Approximate: full size → ~2K preview

        # Mark non-selected fresh as seen (frozen)
        selected_ids = {item[0] for item in selected}
        for idx, msg, size in eligible_fresh:
            tool_id = _extract_tool_result_id(msg)
            if tool_id:
                if idx not in selected_ids:
                    state.seen_ids.add(tool_id)

        if not selected:
            continue

        # Persist selected and build replacements
        for idx, msg, size in selected:
            tool_id = _extract_tool_result_id(msg)
            content = _extract_tool_result_content(msg)
            if tool_id is None:
                continue

            content_str = content if isinstance(content, str) else str(content)
            filepath = _persist_tool_result(tool_id, content_str, config)
            preview, has_more = _generate_preview(content_str, preview_size)
            replacement = _build_replacement_message(filepath, len(content_str), preview, has_more)

            replacement_map[idx] = replacement
            state.replacements[tool_id] = replacement
            state.seen_ids.add(tool_id)
            any_changed = True

            newly_replaced.append(
                {
                    "tool_call_id": tool_id,
                    "original_size": len(content_str),
                    "replacement_size": len(replacement),
                }
            )

    if not any_changed:
        return messages, newly_replaced

    # Apply replacements to messages
    new_messages = list(messages)
    for idx, replacement in replacement_map.items():
        original = new_messages[idx]
        if isinstance(original, ToolMessage):
            new_messages[idx] = _replace_tool_message_content(original, replacement)
        else:
            # Fallback: try to set content attribute
            if hasattr(original, "content"):
                original.content = replacement

    return new_messages, newly_replaced


# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------


class ToolResultBudgetMiddleware(AgentMiddleware):
    """Per-message tool result budget with replacement state tracking.

    Replaces the old AuditMiddleware with a transcript-aware protocol that:
    - Tracks replacement decisions across turns (prompt cache stability)
    - Persists large tool results to disk with preview references
    - Re-applies cached replacements with zero I/O
    - Freezes unreplaced results to prevent cache-breaking changes
    """

    def __init__(self, config: AgentConfig) -> None:
        self.config = config
        self.state = ContentReplacementState()

    def _process_messages(self, messages: list) -> list:
        """Apply budget enforcement to a message list."""
        skip_names = set(BUILTIN_FILESYSTEM_TOOLS)
        result, _ = enforce_tool_result_budget(
            messages, self.state, self.config, skip_tool_names=skip_names
        )
        return result

    def wrap_model_call(self, request: Any, handler: Any) -> Any:
        augmented_messages = self._process_messages(request.messages)
        new_request = request.override(messages=augmented_messages)
        return handler(new_request)

    async def awrap_model_call(self, request: Any, handler: Any) -> Any:
        augmented_messages = self._process_messages(request.messages)
        new_request = request.override(messages=augmented_messages)
        return await handler(new_request)

    def get_state(self) -> ContentReplacementState:
        """Return current replacement state for checkpoint serialization."""
        return self.state

    def restore_state(self, data: dict[str, Any]) -> None:
        """Restore replacement state from checkpoint data."""
        self.state = ContentReplacementState.from_dict(data)
