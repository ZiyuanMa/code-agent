from __future__ import annotations

import pytest

from code_agent.backends import policy as policy_module
from code_agent.backends.policy import CONVERSATION_HISTORY_MOUNT, build_policy_rules


@pytest.fixture
def policy_rules(make_config, monkeypatch, tmp_path):
    auto_memory_root = tmp_path / "auto-memory"
    auto_memory_root.mkdir()
    skill_root = tmp_path / "project-skills"
    skill_root.mkdir()

    monkeypatch.setattr(policy_module, "resolve_auto_memory_dir", lambda _config: auto_memory_root)
    monkeypatch.setattr(
        policy_module,
        "resolve_skill_sources",
        lambda _config: [("/skills/project/", skill_root)],
    )

    return build_policy_rules(make_config())


def test_policy_rules_classify_supported_mounts(policy_rules) -> None:
    assert policy_rules.classify_path("/workspace/file.txt") == "workspace"
    assert policy_rules.classify_path("/memories/project.md") == "memory"
    assert policy_rules.classify_path("/auto_memory/MEMORY.md") == "auto_memory"
    assert policy_rules.classify_path("/skills/project/example/SKILL.md") == "skill"
    assert policy_rules.classify_path(CONVERSATION_HISTORY_MOUNT) == "state"


@pytest.mark.parametrize(
    "path",
    [
        "/workspace/AGENTS.md",
        "/workspace/.git/config",
        "/workspace/.env",
        "/workspace/.env.local",
        "/workspace/secrets.pem",
        "/workspace/private.key",
    ],
)
def test_policy_rules_block_sensitive_workspace_writes(policy_rules, path: str) -> None:
    with pytest.raises(PermissionError):
        policy_rules.assert_write_allowed(path)


def test_policy_rules_allow_regular_workspace_and_auto_memory_writes(policy_rules) -> None:
    policy_rules.assert_write_allowed("/workspace/src/module.py")
    policy_rules.assert_write_allowed("/auto_memory/topic.md")
