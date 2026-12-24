# From CodeCrew AI to RepoMind

CodeCrew AI wrote code: Planner, Coder, Tester and Reviewer agents changed a copy of a project, ran its tests in Docker, and asked for approval. RepoMind only reads and explains.

## Kept

| Part | Now | Change |
|---|---|---|
| Safe ZIP extraction | `services/extraction_service.py` | Skips links, secrets and large files; two bugs fixed |
| Path safety, file reading | `utils/security.py`, `utils/file_utils.py` | Write functions removed; secret redaction added |
| Project indexer | `services/scanner_service.py` | Largely rewritten: evidence, routes, imports, databases, ranking |
| Ollama client | `agents/llm.py` | Schema-checked replies instead of tool calls |
| LangGraph, prompt safety rules | `workflow/graph.py`, `agents/common.py` | New, linear workflow |
| Request size limit, logging, settings | `core/` | Adapted |
| Design, file tree, buttons, panels, error boundary | `frontend/src/components/` | Adapted |

## Removed

| Part | Why |
|---|---|
| Coder, Tester and Reviewer agents, write tools, diffs, approvals, rollback, export | RepoMind never changes code |
| Sandbox runner and its Docker images | RepoMind never runs code |
| Login, users, tokens, rate limits | One local user |
| MongoDB | SQLite needs no installation |
| WebSocket stream | Polling is enough |
| Production compose file, nginx, backup and deployment scripts | Runs locally |

Existing CodeCrew AI data is not imported.

## Bugs fixed in the parts that were kept

1. A ZIP with links inside `node_modules` was refused, although that folder is skipped.
2. Files inside skipped folders counted towards the entry limit, so ordinary projects could be refused.
3. Secrets were recognised by file name only, so a password inside a source file would have reached the model.

## Choices that differ from the brief

- **LangChain is not used directly.** The existing Ollama client is small and works; LangGraph still brings in LangChain's core package.
- **The diagram is drawn from the code, not by the model,** so it cannot show modules that do not exist.
- **`tree-sitter` was added** to read JavaScript and TypeScript reliably.
