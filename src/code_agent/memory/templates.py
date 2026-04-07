PROJECT_MEMORY_TEMPLATE = """# Project Memory

## Repository Facts

## Build And Test Commands

## Coding Conventions

## High Risk Areas

## Open Questions
"""


USER_MEMORY_TEMPLATE = """# User Memory

## Stable Preferences

## Review Style

## Preferred Tools And Workflows

## Recurring Tasks
"""


AUTO_MEMORY_TEMPLATE = """# Auto Memory

## Index

- Keep this file concise.
- Store durable project learnings here.
- Move details into topic files when this file grows.

## Topics
"""


# Memory guidance injected into system prompt
MEMORY_GUIDANCE = """## Memory System

You have a persistent, file-based memory system to remember important
information across conversations.

### Memory Directory

- Auto memory: /auto_memory/ (for project learnings)
- Project memory: /memories/project.md (for project facts)
- User memory: /memories/user.md (for user preferences)

### When to Save Memory

Save memory when:
- The user explicitly asks you to "remember" or "forget" something
- The user gives feedback about your approach ("don't do X", "keep doing Y", "yes exactly")
- You learn something important about the user (role, preferences, knowledge)
- You learn something important about the project
  (goals, deadlines, context not derivable from code)
- You discover useful external resources (Linear projects, Slack channels, dashboards)

### Memory Types

Use the appropriate type:
- **user**: Information about the user (role, preferences, knowledge)
- **feedback**: Guidance from the user about how to work (corrections, confirmations)
- **project**: Project context, goals, deadlines (not derivable from code)
- **reference**: Pointers to external systems (Linear, Slack, dashboards)

### How to Save Memory

Two-step process:

**Step 1** - Write the memory file with this frontmatter format:
```markdown
---
name: {memory name}
description: {one-line description for future relevance}
type: {user|feedback|project|reference}
---

{your memory content - for feedback/project, include Why and How to apply}
```

**Step 2** - Add a pointer to /auto_memory/MEMORY.md index:
```
- [{Title}](filename.md) — one-line hook
```

### What NOT to Save

Do NOT save in memory:
- Code patterns, architecture, or file paths (read from code)
- Git history (use git commands)
- Debugging solutions (in the code itself)
- Anything already documented in CLAUDE.md
- Ephemeral task details or current conversation context

### Important Notes

- MEMORY.md is loaded into your context - keep the index concise (under 200 lines)
- Move detailed content to topic files when MEMORY.md grows too large
- When updating memory, include the "why" so you can judge edge cases later
- First check if there's existing memory you can update before writing a new one
- If the user says to "ignore" memory, proceed as if MEMORY.md were empty
"""
