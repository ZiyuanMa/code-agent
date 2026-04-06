from __future__ import annotations

import platform
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..config import AgentConfig
from ..memory.bootstrap import build_memory_paths


def _get_platform_info() -> str:
    system = platform.system()
    machine = platform.machine()
    return f"{system} {machine}"


def _check_git_repo(repo_root: Path) -> str:
    try:
        subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "--git-dir"],
            capture_output=True,
            check=True,
        )
        return "Yes"
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "No"


@dataclass(slots=True)
class ContextSnapshot:
    agent_role: str
    agents_md_exists: bool
    memory_paths: list[str]
    dynamic_prompt: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "agent_role": self.agent_role,
            "agents_md_exists": self.agents_md_exists,
            "memory_paths": self.memory_paths,
            "dynamic_prompt": self.dynamic_prompt,
        }


def _guess_agent_role(runtime: Any) -> str:
    context = getattr(runtime, "context", None)
    if isinstance(context, dict):
        for key in ("subagent_name", "agent_role", "agent_name"):
            value = context.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return "main"


def build_dynamic_prompt(config: AgentConfig, agent_role: str = "main") -> str:
    lines = [
        f"Repository root: {config.repo_root}",
        f"Is a git repository: {_check_git_repo(config.repo_root)}",
        f"Platform: {_get_platform_info()}",
        f"Primary workspace mount: {config.workspace_mount}",
        (
            f"Treat {config.memories_mount}project.md and "
            f"{config.memories_mount}user.md as durable memory files."
        ),
    ]
    if config.auto_memory_enabled:
        lines.append(f"Auto memory is mounted under {config.auto_memory_mount}.")
    if agent_role != "main":
        lines.append(f"You are acting as subagent: {agent_role}. Keep scope narrow.")
    return "\n".join(lines)


def build_context_snapshot(
    config: AgentConfig,
    runtime: Any | None = None,
) -> ContextSnapshot:
    agent_role = _guess_agent_role(runtime)
    return ContextSnapshot(
        agent_role=agent_role,
        agents_md_exists=(config.repo_root / "AGENTS.md").exists(),
        memory_paths=build_memory_paths(config),
        dynamic_prompt=build_dynamic_prompt(config, agent_role=agent_role),
    )
