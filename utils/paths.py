from __future__ import annotations


def normalize_virtual_root(value: str) -> str:
    """Ensure a virtual mount path has a leading and trailing slash."""
    normalized = value.strip()
    if not normalized:
        raise ValueError('virtual root path cannot be empty')
    if not normalized.startswith('/'):
        normalized = f'/{normalized}'
    if not normalized.endswith('/'):
        normalized = f'{normalized}/'
    return normalized
