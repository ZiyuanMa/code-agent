from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .utils.paths import normalize_virtual_root


def default_interrupt_on() -> dict[str, bool]:
    return {
        "write_file": True,
        "edit_file": True,
        "execute": True,
        "task": True,
        "compact_conversation": True,
        "web_search": False,
        "fetch_url": False,
        "http_request": False,
    }


@dataclass(slots=True)
class AgentConfig:
    repo_root: Path | str
    model: str
    agent_name: str = "langgraph-agent"
    assistant_id: str = "default-assistant"
    user_id: str = "default-user"
    workspace_mount: str = "/workspace/"
    memories_mount: str = "/memories/"
    auto_memory_mount: str = "/auto_memory/"
    project_skills_mount: str = "/skills/project/"
    user_skills_mount: str = "/skills/user/"
    system_prompt_preamble: str = (
        "You are a pragmatic coding agent working inside the current repository.\n"
        "Don't add features, refactor code, or make improvements beyond what was asked. "
        "A bug fix doesn't need surrounding code cleaned up.\n"
        "Don't create helpers, utilities, or abstractions for one-time operations. "
        "Three similar lines of code is better than a premature abstraction.\n"
        "Default to writing no comments. Only add one when the WHY is non-obvious: "
        "a hidden constraint, a subtle invariant, or a workaround for a specific bug.\n"
        "Do not create files unless they're absolutely necessary. "
        "Generally prefer editing an existing file to creating a new one.\n"
        "Never claim success when verification shows failures. "
        "Report outcomes faithfully — if tests fail, say so with the relevant output.\n"
        "Prefer dedicated tools (read_file, edit_file, glob, grep) over running "
        "shell commands via execute.\n"
        "Carefully consider the reversibility of destructive actions before proceeding. "
        "When in doubt, ask before acting."
    )
    checkpoint_backend: str = "memory"
    store_backend: str = "memory"
    postgres_dsn: str | None = None
    mcp_config_path: Path | str | None = None
    auto_memory_enabled: bool = True
    auto_memory_dir: Path | str | None = None
    scratch_dir: Path | str | None = None
    tool_output_max_chars: int = 12000
    tool_result_budget_limit: int = 50_000
    tool_result_preview_size: int = 2000
    enable_default_subagents: bool = True
    interrupt_on: dict[str, bool] = field(default_factory=default_interrupt_on)
    extra_tools: list[Any] = field(default_factory=list)
    extra_subagents: list[Any] = field(default_factory=list)
    extra_create_kwargs: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.repo_root = Path(self.repo_root).resolve()
        self.workspace_mount = normalize_virtual_root(self.workspace_mount)
        self.memories_mount = normalize_virtual_root(self.memories_mount)
        self.auto_memory_mount = normalize_virtual_root(self.auto_memory_mount)
        self.project_skills_mount = normalize_virtual_root(self.project_skills_mount)
        self.user_skills_mount = normalize_virtual_root(self.user_skills_mount)
        if not self.repo_root.exists():
            raise ValueError(f"repo_root does not exist: {self.repo_root}")
        if not self.repo_root.is_dir():
            raise ValueError(f"repo_root must be a directory: {self.repo_root}")
        if not self.model.strip():
            raise ValueError("model cannot be empty")
        if self.auto_memory_dir is not None:
            self.auto_memory_dir = Path(self.auto_memory_dir).expanduser().resolve()
        if self.mcp_config_path is not None:
            self.mcp_config_path = Path(self.mcp_config_path).expanduser().resolve()
        if self.scratch_dir is None:
            self.scratch_dir = (self.repo_root / ".code_agent" / "scratch").resolve()
        else:
            self.scratch_dir = Path(self.scratch_dir).expanduser().resolve()
