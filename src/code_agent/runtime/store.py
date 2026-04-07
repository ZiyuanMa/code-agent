from __future__ import annotations

from typing import Any

from ..config import AgentConfig
from ..utils.imports import build_postgres_instance, import_attr


def build_store(config: AgentConfig, strict: bool = False) -> Any | None:
    if config.store_backend == 'memory':
        cls = import_attr(
            ('langgraph.store.memory', 'langgraph.store'),
            ('InMemoryStore',),
        )
        if cls is None:
            if strict:
                raise RuntimeError('langgraph InMemoryStore is not installed')
            return None
        return cls()

    if config.store_backend == 'postgres':
        if not config.postgres_dsn:
            raise ValueError('postgres_dsn is required when store_backend=postgres')
        cls = import_attr(
            ('langgraph.store.postgres',),
            ('PostgresStore',),
        )
        if cls is None:
            if strict:
                raise RuntimeError('langgraph PostgresStore is not installed')
            return None
        return build_postgres_instance(cls, config.postgres_dsn)

    raise ValueError(f'Unsupported store_backend: {config.store_backend}')
