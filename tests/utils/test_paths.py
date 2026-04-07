from __future__ import annotations

import pytest

from code_agent.utils.paths import normalize_virtual_root


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("workspace", "/workspace/"),
        ("/workspace", "/workspace/"),
        ("workspace/", "/workspace/"),
        ("/workspace/", "/workspace/"),
        ("  /nested/path  ", "/nested/path/"),
    ],
)
def test_normalize_virtual_root(value: str, expected: str) -> None:
    assert normalize_virtual_root(value) == expected


def test_normalize_virtual_root_rejects_empty_value() -> None:
    with pytest.raises(ValueError, match="virtual root path cannot be empty"):
        normalize_virtual_root("   ")
