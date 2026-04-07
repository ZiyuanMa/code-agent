from __future__ import annotations

import re
from pathlib import Path

from code_agent.memory import bootstrap as bootstrap_module
from code_agent.memory.bootstrap import (
    _project_slug,
    bootstrap_local_memory_files,
    build_memory_paths,
    build_memory_seed_contents,
    resolve_auto_memory_dir,
)
from code_agent.memory.templates import (
    AUTO_MEMORY_TEMPLATE,
    PROJECT_MEMORY_TEMPLATE,
    USER_MEMORY_TEMPLATE,
)


def test_project_slug_is_sanitized_and_stable(tmp_path: Path) -> None:
    repo_root = tmp_path / "My Cool.Repo!"
    repo_root.mkdir()

    slug = _project_slug(repo_root)

    assert re.fullmatch(r"my-cool-repo-[0-9a-f]{8}", slug)
    assert slug == _project_slug(repo_root)


def test_resolve_auto_memory_dir_uses_home_when_not_configured(
    make_config,
    monkeypatch,
    tmp_path: Path,
) -> None:
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(bootstrap_module.Path, "home", lambda: fake_home)

    config = make_config()

    expected = fake_home / ".claude" / "projects" / _project_slug(config.repo_root) / "memory"
    assert resolve_auto_memory_dir(config) == expected


def test_build_memory_paths_include_agents_and_optional_auto_memory(
    make_config,
    repo_root: Path,
) -> None:
    (repo_root / "AGENTS.md").write_text("guidance", encoding="utf-8")
    config = make_config(auto_memory_enabled=False)

    assert build_memory_paths(config) == [
        "/workspace/AGENTS.md",
        "/memories/project.md",
        "/memories/user.md",
    ]


def test_build_memory_seed_contents_match_templates(make_config) -> None:
    config = make_config()

    assert build_memory_seed_contents(config) == {
        "/memories/project.md": PROJECT_MEMORY_TEMPLATE,
        "/memories/user.md": USER_MEMORY_TEMPLATE,
        "/auto_memory/MEMORY.md": AUTO_MEMORY_TEMPLATE,
    }


def test_bootstrap_local_memory_files_creates_memory_index(
    make_config,
    monkeypatch,
    tmp_path: Path,
) -> None:
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(bootstrap_module.Path, "home", lambda: fake_home)
    config = make_config()

    created = bootstrap_local_memory_files(config)

    memory_index = resolve_auto_memory_dir(config) / "MEMORY.md"
    assert created == {"/auto_memory/MEMORY.md": memory_index}
    assert memory_index.read_text(encoding="utf-8") == AUTO_MEMORY_TEMPLATE


def test_bootstrap_local_memory_files_preserves_existing_memory_index(
    make_config,
    monkeypatch,
    tmp_path: Path,
) -> None:
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(bootstrap_module.Path, "home", lambda: fake_home)
    config = make_config()

    memory_dir = resolve_auto_memory_dir(config)
    memory_dir.mkdir(parents=True, exist_ok=True)
    memory_index = memory_dir / "MEMORY.md"
    memory_index.write_text("custom-memory", encoding="utf-8")

    bootstrap_local_memory_files(config)

    assert memory_index.read_text(encoding="utf-8") == "custom-memory"
