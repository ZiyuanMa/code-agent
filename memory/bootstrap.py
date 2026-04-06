from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from ..config import AgentConfig
from .templates import (
    AUTO_MEMORY_TEMPLATE,
    PROJECT_MEMORY_TEMPLATE,
    USER_MEMORY_TEMPLATE,
)

try:
    from deepagents.backends.utils import create_file_data
except ImportError:
    create_file_data = None


def _project_slug(repo_root: Path) -> str:
    base = re.sub(r'[^a-zA-Z0-9]+', '-', repo_root.name.lower()).strip('-')
    if not base:
        base = 'project'
    digest = hashlib.sha1(str(repo_root).encode('utf-8')).hexdigest()[:8]
    return f'{base}-{digest}'


def resolve_auto_memory_dir(config: AgentConfig) -> Path:
    if config.auto_memory_dir is not None:
        return Path(config.auto_memory_dir)
    return (
        Path.home()
        / '.claude'
        / 'projects'
        / _project_slug(config.repo_root)
        / 'memory'
    )


def build_memory_paths(config: AgentConfig) -> list[str]:
    memory_paths: list[str] = []
    if (config.repo_root / 'AGENTS.md').exists():
        memory_paths.append(f'{config.workspace_mount}AGENTS.md')
    memory_paths.extend(
        [
            f'{config.memories_mount}project.md',
            f'{config.memories_mount}user.md',
        ]
    )
    if config.auto_memory_enabled:
        memory_paths.append(f'{config.auto_memory_mount}MEMORY.md')
    return memory_paths


def build_memory_seed_contents(config: AgentConfig) -> dict[str, str]:
    seed_contents = {
        f'{config.memories_mount}project.md': PROJECT_MEMORY_TEMPLATE,
        f'{config.memories_mount}user.md': USER_MEMORY_TEMPLATE,
    }
    if config.auto_memory_enabled:
        seed_contents[f'{config.auto_memory_mount}MEMORY.md'] = AUTO_MEMORY_TEMPLATE
    return seed_contents


def bootstrap_local_memory_files(config: AgentConfig) -> dict[str, Path]:
    created_paths: dict[str, Path] = {}
    config.scratch_dir.mkdir(parents=True, exist_ok=True)

    if not config.auto_memory_enabled:
        return created_paths

    auto_memory_dir = resolve_auto_memory_dir(config)
    auto_memory_dir.mkdir(parents=True, exist_ok=True)
    memory_index = auto_memory_dir / 'MEMORY.md'
    if not memory_index.exists():
        memory_index.write_text(AUTO_MEMORY_TEMPLATE, encoding='utf-8')
    created_paths[f'{config.auto_memory_mount}MEMORY.md'] = memory_index
    return created_paths


def seed_store_memory(store: Any | None, config: AgentConfig) -> None:
    if store is None or create_file_data is None:
        return

    project_namespace = (config.assistant_id, 'project')
    user_namespace = (config.assistant_id, 'user', config.user_id)
    seeds = (
        (project_namespace, '/project.md', PROJECT_MEMORY_TEMPLATE),
        (user_namespace, '/user.md', USER_MEMORY_TEMPLATE),
    )
    for namespace, key, content in seeds:
        if store.get(namespace, key) is None:
            store.put(namespace, key, create_file_data(content))
