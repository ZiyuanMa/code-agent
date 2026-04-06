# code_agent

A Python agent runtime built on [Deep Agents](https://github.com/langchain-ai/langgraph) + LangChain/LangGraph, extending Claude Code's core features.

## Extensions from Claude Code

| Feature | Source | Description |
|---|---|---|
| **Memory System** | Claude Code memdir | Four-layer memory (project/user/feedback/reference), frontmatter format, index + topic file separation, manual extraction tool |
| **Context Management** | Claude Code tool result budget | Per-message aggregate budget, `ContentReplacementState` tracks replacement decisions for prompt cache stability |
| **Dynamic Prompt** | Claude Code context injection | Each turn assembles context snapshot (agent role, memory paths, repo state), injects into system prompt |
| **Sub-Agent Orchestration** | Claude Code AgentTool | Built-in researcher/editor/verifier, specialized tool sets, MCP routing |
| **Skill System** | Claude Code skills | Project-level + user-level skill loading |
| **MCP Integration** | Claude Code MCP | MCP server → LangChain tool adapter |
| **Checkpoint Persistence** | Claude Code session resume | Memory/Postgres backend, budget state sidecar save |

## Quick Start

```python
from code_agent import AgentConfig, build_agent

config = AgentConfig(
    repo_root="/path/to/your/repo",
    model="claude-sonnet-4-20250514",
)

agent = build_agent(config)
result = agent.invoke({"messages": [{"role": "user", "content": "Explain the codebase"}]})
```

## Configuration

| Parameter | Type | Default | Description |
|---|---|---|---|
| `repo_root` | `Path \| str` | *(required)* | Working repository root path |
| `model` | `str` | *(required)* | Model identifier |
| `checkpoint_backend` | `str` | `"memory"` | `"memory"` or `"postgres"` |
| `store_backend` | `str` | `"memory"` | Memory store backend |
| `postgres_dsn` | `str \| None` | `None` | Postgres connection string |
| `mcp_config_path` | `Path \| str \| None` | `None` | MCP config file path |
| `auto_memory_enabled` | `bool` | `True` | Enable auto memory extraction |
| `tool_result_budget_limit` | `int` | `50_000` | Per-message tool result budget (chars) |
| `tool_result_preview_size` | `int` | `2_000` | Preview size for persisted results |
| `enable_default_subagents` | `bool` | `True` | Enable built-in sub-agents |
| `interrupt_on` | `dict[str, bool]` | *(see below)* | Human approval gates |

### Default Interrupt Gates

```python
{
    "write_file": True,
    "edit_file": True,
    "execute": True,
    "task": True,
    "compact_conversation": True,
}
```

## Architecture

```
code_agent/
├── app.py                  # Agent factory (build_agent)
├── config.py               # AgentConfig dataclass
├── backends/
│   ├── policy.py           # Backend routing policy
│   └── workspace.py        # CompositeBackend: workspace + memory + auto_memory
├── context/
│   ├── assembler.py        # ContextSnapshot: agent_role, memory_paths, dynamic_prompt
│   └── system_prompt.py    # System prompt builder + MEMORY_GUIDANCE injection
├── memory/
│   ├── bootstrap.py        # Memory file initialization + path resolution
│   └── templates.py        # Memory templates + MEMORY_GUIDANCE
├── runtime/
│   ├── middleware.py       # DynamicPromptMiddleware, ToolResultBudgetMiddleware
│   ├── tool_result_budget.py  # ContentReplacementState, per-message budget enforcement
│   ├── persistence.py      # Checkpointer factory + budget state sidecar
│   └── store.py            # Store backend factory (InMemory / Postgres)
├── tools/
│   └── builtin.py          # ask_user, extract_memory, web_search, fetch_url, http_request
├── mcp/
│   └── adapter.py          # MCP server → LangChain tool adapter
├── skills/
│   └── __init__.py         # Project/user skill loading
├── subagents/
│   ├── defaults.py         # Researcher, editor, verifier specs
│   ├── editor.py           # Code editing sub-agent
│   ├── researcher.py       # Research sub-agent (web search, fetch, HTTP)
│   └── verifier.py         # Verification sub-agent
└── utils/
    └── paths.py            # Virtual path normalization
```

### Memory System

```
/memories/project.md    → LangGraph Store (InMemory or Postgres)
/memories/user.md       → LangGraph Store
/auto_memory/MEMORY.md  → Filesystem (~/.claude/projects/<slug>/memory/)
/auto_memory/*.md       → Topic files (detailed content, linked from index)
```

Four memory types with frontmatter format:

```markdown
---
name: "Use pytest for tests"
description: User prefers pytest over unittest
type: feedback
---

The user prefers pytest for running tests. Always use `pytest` command.
```

### Context Management

**Tool Result Budget** — When tool outputs exceed the per-message budget (default 50K chars), large results are persisted to disk and replaced with a preview in context. Replacement decisions are tracked via `ContentReplacementState` to ensure prompt cache stability across turns:

- **seen_ids** — Every processed tool_call_id; once seen, fate is frozen
- **replacements** — Cached preview strings for replaced results (zero I/O re-application)

This prevents the wire-format from changing between turns, which would break prompt cache.

### Middleware Pipeline

```
DynamicPromptMiddleware      → Injects runtime context each turn
ToolResultBudgetMiddleware   → Enforces per-message tool output budget
SummarizationMiddleware      → Deep Agents conversation summarization
```

## License

Educational and research use. The original Claude Code source remains the property of Anthropic. This runtime is an independent implementation inspired by observed architecture patterns.
