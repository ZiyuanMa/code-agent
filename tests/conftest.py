from __future__ import annotations

from pathlib import Path

import pytest

from code_agent.config import AgentConfig


@pytest.fixture
def repo_root(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    return repo


@pytest.fixture
def make_config(repo_root: Path):
    def _make_config(**overrides: object) -> AgentConfig:
        params: dict[str, object] = {
            "repo_root": repo_root,
            "model": "test-model",
        }
        params.update(overrides)
        return AgentConfig(**params)

    return _make_config
