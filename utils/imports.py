from __future__ import annotations

import importlib
from typing import Any


def lazy_import(
    candidates: tuple[tuple[str, str], ...],
    *,
    required: bool = False,
    package_hint: str = '',
) -> Any | None:
    """Try importing an attribute from a sequence of (module, attribute) candidates.

    Returns the first successfully resolved attribute, or None if all fail
    (unless *required* is True, in which case RuntimeError is raised).
    """
    errors: list[str] = []
    for module_name, attribute_name in candidates:
        try:
            module = importlib.import_module(module_name)
        except ImportError as exc:
            errors.append(f'{module_name}: {exc}')
            continue
        value = getattr(module, attribute_name, None)
        if value is not None:
            return value
        errors.append(f'{module_name}: missing {attribute_name}')
    if required:
        joined = '; '.join(errors)
        hint = f' ({package_hint})' if package_hint else ''
        raise RuntimeError(f'Required import not found{hint}. Tried: {joined}')
    return None


def import_attr(
    module_names: tuple[str, ...],
    attribute_names: tuple[str, ...],
) -> type[Any] | None:
    """Try importing an attribute from candidate modules/names."""
    for module_name in module_names:
        try:
            module = importlib.import_module(module_name)
        except ImportError:
            continue
        for attribute_name in attribute_names:
            value = getattr(module, attribute_name, None)
            if value is not None:
                return value
    return None


def build_postgres_instance(cls: type[Any], dsn: str) -> Any:
    """Try multiple constructor signatures to build a postgres-backed instance.

    Collects all errors and reports them if every attempt fails.
    """
    builders = (
        lambda: cls.from_conn_string(dsn),  # type: ignore[attr-defined]
        lambda: cls(conn_string=dsn),
        lambda: cls(dsn=dsn),
        lambda: cls(dsn),
    )
    errors: list[str] = []
    for builder in builders:
        try:
            return builder()
        except Exception as exc:
            errors.append(str(exc))
    raise RuntimeError(
        f'Unable to construct {cls.__name__} from postgres DSN. '
        f'Errors: {"; ".join(errors)}'
    )


def load_interrupt() -> Any | None:
    """Load langgraph's interrupt function, or None if unavailable."""
    try:
        from langgraph.types import interrupt
        return interrupt
    except ImportError:
        return None
