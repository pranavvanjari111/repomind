# RepoMind

**Understand your code. Improve your software.**

Upload a project as a ZIP. RepoMind explains its architecture, finds likely problems, recommends improvements, drafts example fixes and answers questions about the code, using a language model that you run yourself. It is read-only: your code is never run or changed.

## Start it

You need Python 3.12+, Node 22+ and [Ollama](https://ollama.com).

**1. Model**

```bash
ollama pull qwen2.5-coder:3b
```

**2. Backend** (first terminal)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --port 8000
```

**3. Frontend** (second terminal)

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173.

Without Ollama, RepoMind still shows the structure, technologies, diagram and rule-based findings. It marks the rest as missing.

## Ask questions about a project

Open a project and choose **Ask questions**.

- **Answered from the files, at once and exactly:** `where is server.js`, `what is inside the routes folder`, `show the code of the login function`, `show lines 10 to 50 of app.py`, `show the folder structure`. These work without Ollama.
- **Answered by the model:** everything else, such as `how does the login work` or `write a test for deleteTask`. The files it was shown are listed below the answer.

## Put it online

- **[Render](docs/RENDER.md):** one web service, without Docker.
- **[Your own server](docs/DEPLOY.md):** Docker, HTTPS and Ollama together.

Both need a password.

## Settings

All optional. Copy `backend/.env.example` to `backend/.env` and restart the backend.

| Setting | Default | Meaning |
|---|---|---|
| `LLM_MODEL` | `qwen2.5-coder:3b` | Any chat model installed in Ollama. Larger models usually give better explanations and fixes |
| `OLLAMA_NUM_CTX` | 8192 | Context window in tokens. Needs more memory when raised |
| `LLM_TIMEOUT_SECONDS` | 300 | Longest wait for one reply |
| `MAX_REVIEW_CHUNKS` | 24 | File parts the model reviews, one request each. Lower it for a faster analysis |
| `AUTO_SUGGESTIONS` | 3 | Example fixes drafted during the analysis. Others are made on request |
| `MAX_UPLOAD_SIZE_MB`, `MAX_EXTRACTED_SIZE_MB`, `MAX_FILE_SIZE_MB`, `MAX_ARCHIVE_FILES` | 100, 500, 20, 10000 | Upload limits |
| `DATA_DIR` | `./data` | SQLite database and extracted projects |

## What to trust

- **Read from the files by code:** technologies, routes, imports, the diagram, and findings marked *Rule*.
- **Written by the model:** anything marked *AI*. It can be wrong. An AI finding is only shown if the code it quotes is really in the file.
- **Full analysis:** Python, JavaScript and TypeScript. Other languages get structure only.
- **Secrets:** files such as `.env` are never stored. Likely passwords and keys in other files are hidden from the model and the report. Detection uses patterns, so it can miss some.

On your own computer RepoMind has no login and only answers requests from that computer. Never open it to a network that way; use the deployment setup instead.

## Tests

```bash
cd backend && pip install -r requirements-dev.txt && pytest -q
cd frontend && npm test && npm run build
```

The tests use a stand-in for Ollama that returns canned text. To try the interface without a model, stop Ollama and run `python -m tests.fake_ollama` in `backend/`.

More: [how it works](docs/ARCHITECTURE.md) · [deployment](docs/DEPLOY.md) · [migration from CodeCrew AI](docs/MIGRATION.md)
