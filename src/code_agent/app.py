from __future__ import annotations

from typing import Any

from deepagents import create_deep_agent

from .backends.policy import build_policy_backend
from .config import AgentConfig
from .context.system_prompt import build_system_prompt
from .mcp.adapter import load_mcp_tools
from .memory.bootstrap import (
    bootstrap_local_memory_files,
    build_memory_paths,
    seed_store_memory,
)
from .runtime.middleware import build_middlewares
from .runtime.persistence import build_checkpointer
from .runtime.store import build_store
from .skills import load_skills
from .subagents.defaults import build_default_subagents
from .tools.builtin import (
    build_builtin_tools,
    build_extract_memory_tool,
    build_fetch_url_tool,
    build_http_request_tool,
    build_web_search_tool,
)


def build_agent_kwargs(
    config: AgentConfig,
    *,
    strict_runtime_imports: bool = False,
) -> dict[str, Any]:
    backend = build_policy_backend(config)
    agent_kwargs = {
        "model": config.model,
        "system_prompt": build_system_prompt(config),
        "backend": backend,
        "memory": build_memory_paths(config),
        "interrupt_on": config.interrupt_on,
        "middleware": build_middlewares(config, backend),
        **config.extra_create_kwargs,
    }
    store = build_store(config, strict=strict_runtime_imports)
    if store is not None:
        seed_store_memory(store, config)
        agent_kwargs["store"] = store
    checkpointer = build_checkpointer(config, strict=strict_runtime_imports)
    if checkpointer is not None:
        agent_kwargs["checkpointer"] = checkpointer
    tools = [
        *build_builtin_tools(config),
        *load_mcp_tools(config, strict=strict_runtime_imports),
    ]
    extract_tool = build_extract_memory_tool(config)
    if extract_tool is not None:
        tools.append(extract_tool)
    web_search = build_web_search_tool()
    if web_search is not None:
        tools.append(web_search)
    fetch_url = build_fetch_url_tool()
    if fetch_url is not None:
        tools.append(fetch_url)
    http_request = build_http_request_tool()
    if http_request is not None:
        tools.append(http_request)
    if tools:
        agent_kwargs["tools"] = tools
    skills = load_skills(config)
    if skills:
        agent_kwargs["skills"] = skills
    subagents = [
        *build_default_subagents(config),
        *config.extra_subagents,
    ]
    if subagents:
        agent_kwargs["subagents"] = subagents
    return agent_kwargs


def build_agent(config: AgentConfig) -> Any:
    bootstrap_local_memory_files(config)
    return create_deep_agent(**build_agent_kwargs(config, strict_runtime_imports=True))
