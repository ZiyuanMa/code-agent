from __future__ import annotations

from pathlib import Path

import pytest

from code_agent.config import AgentConfig


def test_agent_config_normalizes_mounts_and_sets_default_scratch_dir(repo_root: Path) -> None:
    config = AgentConfig(
        repo_root=repo_root,
        model="test-model",
        workspace_mount="workspace",
        memories_mount="memories",
        auto_memory_mount="auto_memory",
        project_skills_mount="skills/project",
        user_skills_mount="skills/user",
    )

    assert config.workspace_mount == "/workspace/"
    assert config.memories_mount == "/memories/"
    assert config.auto_memory_mount == "/auto_memory/"
    assert config.project_skills_mount == "/skills/project/"
    assert config.user_skills_mount == "/skills/user/"
    assert config.scratch_dir == (repo_root / ".code_agent" / "scratch").resolve()


def test_agent_config_rejects_missing_repo_root(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="repo_root does not exist"):
        AgentConfig(repo_root=tmp_path / "missing", model="test-model")


def test_agent_config_rejects_empty_model(repo_root: Path) -> None:
    with pytest.raises(ValueError, match="model cannot be empty"):
        AgentConfig(repo_root=repo_root, model="   ")
