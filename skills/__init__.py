from __future__ import annotations

from pathlib import Path

from ..config import AgentConfig


def _has_skill_entries(root: Path) -> bool:
    if not root.is_dir():
        return False
    return any(
        entry.is_dir() and (entry / 'SKILL.md').is_file()
        for entry in root.iterdir()
    )


def resolve_skill_sources(config: AgentConfig) -> list[tuple[str, Path]]:
    candidates = [
        (
            config.project_skills_mount,
            (config.repo_root / '.deepagents' / 'skills').resolve(),
        ),
        (
            config.user_skills_mount,
            (
                Path.home()
                / '.deepagents'
                / (config.agent_name or 'default')
                / 'skills'
            ).resolve(),
        ),
    ]
    return [
        (mount, root)
        for mount, root in candidates
        if _has_skill_entries(root)
    ]


def load_skills(config: AgentConfig) -> list[str]:
    return [mount for mount, _root in resolve_skill_sources(config)]
