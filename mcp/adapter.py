from __future__ import annotations

import asyncio
import importlib
import inspect
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class MCPToolInfo:
    tool: Any
    is_read_only: bool
    has_side_effect: bool
    needs_approval: bool


_WRITE_VERBS = {
    "create",
    "write",
    "update",
    "delete",
    "remove",
    "set",
    "add",
    "insert",
    "replace",
    "modify",
    "send",
    "post",
    "put",
    "patch",
}
_READ_VERBS = {
    "get",
    "read",
    "fetch",
    "list",
    "search",
    "find",
    "query",
    "retrieve",
    "describe",
    "show",
    "view",
    "inspect",
}


def _classify_tool_name(name: str) -> tuple[bool, bool]:
    lower = name.lower()
    for verb in _WRITE_VERBS:
        if verb in lower:
            return False, True
    for verb in _READ_VERBS:
        if verb in lower:
            return True, False
    return False, True


from ..config import AgentConfig


def _normalize_connection(connection: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(connection)
    transport = normalized.get("transport")
    if transport is None:
        connection_type = normalized.get("type")
        if connection_type == "http":
            normalized["transport"] = "streamable_http"
        elif isinstance(connection_type, str):
            normalized["transport"] = connection_type
        elif "command" in normalized:
            normalized["transport"] = "stdio"
    normalized.pop("type", None)
    return normalized


def load_mcp_config(config: AgentConfig) -> dict[str, Any]:
    config_path = config.mcp_config_path or (config.repo_root / ".mcp.json")
    if not Path(config_path).exists():
        return {}
    payload = json.loads(Path(config_path).read_text(encoding="utf-8"))
    if "mcpServers" in payload and isinstance(payload["mcpServers"], dict):
        return {
            name: _normalize_connection(server_config)
            for name, server_config in payload["mcpServers"].items()
            if isinstance(server_config, dict)
        }
    return {
        name: _normalize_connection(server_config)
        for name, server_config in payload.items()
        if isinstance(server_config, dict)
    }


def _import_multi_server_client() -> type[Any] | None:
    candidates = (
        ("langchain_mcp_adapters.client", "MultiServerMCPClient"),
        ("langchain_mcp_adapters", "MultiServerMCPClient"),
    )
    for module_name, attribute_name in candidates:
        try:
            module = importlib.import_module(module_name)
        except ImportError:
            continue
        value = getattr(module, attribute_name, None)
        if value is not None:
            return value
    return None


def load_mcp_tools(config: AgentConfig, strict: bool = False) -> list[Any]:
    mcp_config = load_mcp_config(config)
    if not mcp_config:
        return []

    client_cls = _import_multi_server_client()
    if client_cls is None:
        if strict:
            raise RuntimeError("langchain-mcp-adapters is not installed")
        return []

    client = client_cls(mcp_config)
    tools = client.get_tools()
    if inspect.isawaitable(tools):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            # No running loop — safe to use asyncio.run directly
            return asyncio.run(tools)
        else:
            # Already inside an event loop — run in a worker thread
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(asyncio.run, tools).result()
    return list(tools)


def classify_mcp_tools(tools: list[Any]) -> list[MCPToolInfo]:
    results: list[MCPToolInfo] = []
    for tool in tools:
        name = getattr(tool, "name", "") or getattr(tool, "__name__", "")
        is_read_only, has_side_effect = _classify_tool_name(name)
        results.append(
            MCPToolInfo(
                tool=tool,
                is_read_only=is_read_only,
                has_side_effect=has_side_effect,
                needs_approval=has_side_effect,
            )
        )
    return results
