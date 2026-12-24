# How RepoMind works

```
Browser (React) -> FastAPI -> background worker -> LangGraph workflow -> Ollama
                      |
                      +-> SQLite and extracted projects (DATA_DIR)
```

## The workflow (`backend/app/workflow/graph.py`)

| Step | Code | Uses the model for |
|---|---|---|
| Scan | `services/scanner_service.py`, `code_parser.py` | Nothing |
| Architecture Analyst | `agents/architecture_agent.py`, `services/architecture_map.py` | Overview, components, execution flow |
| Code Analyst | `agents/code_analyst.py`, `services/static_checks.py` | Reviewing the most important files, one part at a time |
| Improvement Advisor | `agents/improvement_advisor.py` | Recommendations and example fixes |
| Report | `services/report_service.py` | Nothing |

The steps share one state (`workflow/state.py`) and run one after another. All three agents use the same model with different instructions.

## Chat

`services/file_answers.py` first works out which files, folders and functions a question names. If it understands every word, it answers from the files itself and copies code exactly. Otherwise `agents/chat_agent.py` gives the model the named files, the best search matches and the last few messages, within the context limit. The answer is streamed as one JSON object per line. `core/streaming.py` makes sure that work stops when the reader leaves. Files that the answer mentions but the project does not have are pointed out.

## Interface and API on one address

If `frontend/dist` exists, `core/frontend.py` serves it. Its last route answers every path that no API route claimed, except `/api/...`, which gives a 404. During development the folder is usually missing and Vite serves the interface.

## Access

`core/access.py` checks every request: it refuses other websites and, if `APP_PASSWORD` is set, requires a signed cookie (`core/auth.py`).

## Keeping the model honest

- Replies must match a schema. An unusable reply is requested once more, then the step is marked as partly done.
- File paths that do not exist are removed. Components without a real file are dropped.
- A finding must quote code that exists in the reviewed part. Its line number comes from where the quote was found, not from the model.
- Model findings are never labelled "confirmed" or "high confidence".
- Generated Python and JavaScript is parsed, not run, and a warning is shown if it looks broken.

## Large projects

Files are ranked by entry points, folder role, how often they are imported, and size. The model reads them in that order until `MAX_REVIEW_CHUNKS` is reached. Everything it did not read is listed in the results. Rules check every supported file.

## Uploads are untrusted

`services/extraction_service.py` checks every entry before writing: path traversal, absolute paths, duplicates, file count, sizes and compression ratio. Links, secret files and dependency folders are not extracted. After an analysis, a hash of the stored files is compared with the hash taken at upload.

## API

Interactive documentation: http://localhost:8000/docs. Errors always have the form `{"detail": "message"}`.

| Request | Purpose |
|---|---|
| `POST /api/projects` | Upload a ZIP |
| `GET /api/projects`, `GET` or `DELETE /api/projects/{id}` | List, read, delete |
| `GET /api/projects/{id}/tree`, `/file?path=` | Browse files |
| `POST /api/projects/{id}/analysis`, `GET` the same, `POST .../cancel` | Start, follow, stop |
| `GET /api/projects/{id}/result` | Scan, architecture, coverage, limitations |
| `GET /api/projects/{id}/findings?severity=&category=` | Findings |
| `GET /api/projects/{id}/recommendations`, `/suggestions` | Advice and example fixes |
| `POST /api/findings/{id}/suggestion?regenerate=` | Draft an example fix |
| `GET`, `POST` or `DELETE /api/projects/{id}/chat` | Read, ask, clear |
| `GET`, `POST` or `DELETE /api/session` | Sign-in state, sign in, sign out |
| `GET /api/health`, `/api/live` | Model state and limits; container health |
| `GET /api/projects/{id}/report.md` | Download the report |

## Adding a rule

Add a condition to `_python_call`, `_python` or `_javascript` in `services/static_checks.py`, call `check.add(...)`, and plant an example in `backend/tests/samples/`.
