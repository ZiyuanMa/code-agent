from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import AgentConfig
from ..utils.imports import build_postgres_instance, import_attr


def build_checkpointer(config: AgentConfig, strict: bool = False) -> Any | None:
    if config.checkpoint_backend == "memory":
        cls = import_attr(
            ("langgraph.checkpoint.memory",),
            ("MemorySaver", "InMemorySaver"),
        )
        if cls is None:
            if strict:
                raise RuntimeError("langgraph memory checkpointer is not installed")
            return None
        return cls()

    if config.checkpoint_backend == "postgres":
        if not config.postgres_dsn:
            raise ValueError("postgres_dsn is required when checkpoint_backend=postgres")
        cls = import_attr(
            ("langgraph.checkpoint.postgres",),
            ("PostgresSaver",),
        )
        if cls is None:
            if strict:
                raise RuntimeError("langgraph PostgresSaver is not installed")
            return None
        return build_postgres_instance(cls, config.postgres_dsn)

    raise ValueError(f"Unsupported checkpoint_backend: {config.checkpoint_backend}")


# ---------------------------------------------------------------------------
# Tool Result Budget State Persistence
#
# ContentReplacementState lives in the middleware instance, not in LangGraph's
# graph state, so the checkpointer won't automatically save it. We persist it
# as a JSON file alongside the checkpoint directory.
# ---------------------------------------------------------------------------

_BUDGET_STATE_FILE = "budget_state.json"


def _budget_state_path(config: AgentConfig, thread_id: str) -> Path:
    state_dir = config.scratch_dir / "checkpoints" / thread_id
    state_dir.mkdir(parents=True, exist_ok=True)
    return state_dir / _BUDGET_STATE_FILE


def save_budget_state(middleware: Any, thread_id: str) -> None:
    """Serialize ContentReplacementState to disk.

    Args:
        middleware: ToolResultBudgetMiddleware instance with get_state() method.
        thread_id: LangGraph thread identifier.
    """
    state = getattr(middleware, "get_state", None)
    if state is None:
        return
    state_obj = state().to_dict()
    path = _budget_state_path(config=middleware.config, thread_id=thread_id)
    path.write_text(json.dumps(state_obj, indent=2), encoding="utf-8")


def load_budget_state(middleware: Any, thread_id: str) -> bool:
    """Restore ContentReplacementState from disk.

    Args:
        middleware: ToolResultBudgetMiddleware instance with restore_state() method.
        thread_id: LangGraph thread identifier.

    Returns:
        True if state was loaded, False if no saved state exists.
    """
    restore = getattr(middleware, "restore_state", None)
    if restore is None:
        return False
    path = _budget_state_path(config=middleware.config, thread_id=thread_id)
    if not path.exists():
        return False
    data = json.loads(path.read_text(encoding="utf-8"))
    restore(data)
    return True
