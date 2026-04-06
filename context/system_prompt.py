from __future__ import annotations

from ..config import AgentConfig
from ..memory.bootstrap import resolve_auto_memory_dir
from ..memory.templates import MEMORY_GUIDANCE


def build_system_prompt(config: AgentConfig) -> str:
    auto_mem_dir = resolve_auto_memory_dir(config)
    return "\n".join(
        [
            config.system_prompt_preamble.strip(),
            "",
            MEMORY_GUIDANCE,
            "",
            f"Reference: Auto memory is stored at {auto_mem_dir}",
            "Prefer operating on files mounted under /workspace/.",
            "Keep edits scoped to the task and explain assumptions when they matter.",
        ]
    )
