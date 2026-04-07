# code_agent

A coding agent built on Deep Agents + Langchain/LangGraph, extending Claude Code's core features.

## Development

This project uses a standard `src` layout.

```text
.
├── pyproject.toml
├── README.md
├── src/
│   └── code_agent/
└── tests/
```

Set up a local virtual environment and install the package in editable mode:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Run the test suite with:

```bash
pytest -q
```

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
    model="claude-3-7-sonnet-20250219",
)

agent = build_agent(config)
result = agent.invoke({"messages": [{"role": "user", "content": "Explain the codebase"}]})
```

## Configuration

All configuration is managed by instantiating the `AgentConfig` dataclass and passing it to `build_agent()`. 

### Core Parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `repo_root` | `Path \| str` | *(required)* | Path to the target repository workspace where the agent operates. |
| `model` | `str` | *(required)* | LLM identifier (e.g., `"claude-3-7-sonnet-20250219"`). |
| `agent_name` | `str` | `"langgraph-agent"` | Identifier for the agent instance. |
| `user_id` | `str` | `"default-user"` | Identifier for the user, utilized for isolating user-specific memory. |

### Memory & Persistence

| Parameter | Type | Default | Description |
|---|---|---|---|
| `checkpoint_backend` | `str` | `"memory"` | Backend for session checkpointing (`"memory"` or `"postgres"`). Used for session resume. |
| `store_backend` | `str` | `"memory"` | Backend for LangGraph store-based memory (`"memory"` or `"postgres"`). |
| `postgres_dsn` | `str \| None` | `None` | Postgres connection string (required if backend is "postgres"). |
| `auto_memory_enabled` | `bool` | `True` | Toggles automatic memory extraction to the `.claude/projects/` directory. |

### Limits & Context Protection

| Parameter | Type | Default | Description |
|---|---|---|---|
| `tool_output_max_chars` | `int` | `12_000` | Maximum character limit for a single tool output. |
| `tool_result_budget_limit` | `int` | `50_000` | Global per-turn character limit for all tools combined. Oversized outputs are persisted to disk to protect prompt cache. |
| `tool_result_preview_size` | `int` | `2_000` | Character count for the truncated preview left in context when a tool output is persisted to disk. |

### Integrations & Execution

| Parameter | Type | Default | Description |
|---|---|---|---|
| `enable_default_subagents` | `bool` | `True` | Toggles built-in orchestrator sub-agents (`researcher`, `editor`, `verifier`). |
| `mcp_config_path` | `Path \| str \| None` | `None` | Path to your MCP server configuration file to load external tool servers. |
| `scratch_dir` | `Path \| str \| None` | `None` | Custom path for scratch files (defaults to `.code_agent/scratch` within `repo_root`). |
| `interrupt_on` | `dict[str, bool]` | *(see below)* | Map of tool names to boolean flags indicating which tools require human approval. |

### Default Interrupt Gates

When the agent attempts to use the following tools, execution will pause and request human approval:

```python
{
    "write_file": True,
    "edit_file": True,
    "execute": True,
    "task": True,
    "compact_conversation": True,
    "web_search": False,
    "fetch_url": False,
    "http_request": False,
}
```

## Operational Mechanisms

The `code_agent` runtime coordinates multiple subsystems to emulate Claude Code's capabilities. Rather than a simple LLM loop, it relies on a layered pipeline to handle context, state, and tools.

### 1. Dynamic Context Management
Before every LLM generation step, the **DynamicPromptMiddleware** intercepts the request to assemble a real-time "Context Snapshot". 
It gathers:
- The current repository state and active workspace constraints.
- Any loaded developer Skills (from local `.claude/skills` or global configs).
- Active project and user memories retrieved from the `Store` backends.

This assembled context is dynamically injected into the system prompt. This ensures the LLM is always aware of the latest environmental changes without permanently polluting the rolling message history.

### 2. Hierarchical Memory System
The memory subsystem operates on overlapping layers to separate concerns:
- **Project & User Memory**: Handled by LangGraph's persistent Store (Memory or Postgres). These act as high-level directives with frontmatter (e.g., `type: feedback`, "Always use pytest").
- **Auto-memory (Topic Files)**: Managed via filesystem markdown files under the `auto_memory_mount`. During conversations, the agent can use the `extract_memory` tool to generate isolated topic files containing facts learned about the codebase architecture.
- **Mechanism**: At boot time, these layers are resolved into a unified, readable format. When the LLM decides to fetch or search memory, it queries these unified local documents rather than doing expensive RAG operations.

### 3. Prompt Cache Protection (Tool Budgeting)
To maintain optimal API Prompt Cache hit rates, the agent heavily restricts the volatility of the message lifecycle using a **Tool Result Budget**.
- If a tool returns a massive string (e.g., reading a massive file or generating a huge log) that exceeds the `tool_result_budget_limit`, the **ToolResultBudgetMiddleware** intercepts it.
- **Mechanism**: The oversized content is offloaded to a persistent disk location. In the actual conversation history payload sent to the LLM, the content is swapped out with a small, truncated preview.
- To prevent prompt cache invalidation on subsequent turns, a `ContentReplacementState` records these replacements. Once an ID is flagged and replaced, its state is frozen. It will strictly inject the exact same replacement string in all future API calls, ensuring the early token sequence never shifts.

### 4. Middleware Execution Lifecycle
Every multi-turn loop passes through a precise sequence of runtime gates:
1. **Context Initialization**: The prompt is hydrated with filesystem and memory states.
2. **Execution & Routing**: The LLM outputs tool calls. These calls are routed to the workspace backend, MCP adapters (for external servers), or deeply-nested Sub-agents (like the builtin `researcher` or `editor`).
3. **Interruption Policy**: If a tool is listed in the `interrupt_on` config and explicitly marked as `True`, graph execution halts, emitting a signal to wait for human approval before proceeding.
4. **Budgeting & Payload Assembly**: Tool results are captured, truncated if necessary, and folded back into the `deepagents` runtime memory graph, preparing the prompt for the next cycle.

## License

Educational and research use. The original Claude Code source remains the property of Anthropic. This runtime is an independent implementation inspired by observed architecture patterns.
