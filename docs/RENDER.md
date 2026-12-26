# Deploying on Render

One Python web service runs everything: FastAPI answers `/api/...` and serves the built React interface for every other address. Docker and Vercel are not used.

## Service settings

| Setting | Value |
|---|---|
| Runtime | Python 3 |
| Root Directory | empty (the repository root) |
| Build Command | `bash render-build.sh` |
| Start Command | `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health Check Path | `/api/live` |

The Python and Node.js versions come from `.python-version` and `.node-version`. `PYTHON_VERSION` and `NODE_VERSION` variables in the dashboard override them, so remove those if they exist.

## Environment variables

| Name | Value | |
|---|---|---|
| `ENVIRONMENT` | `production` | Required |
| `APP_PASSWORD` | A long random password, at least 12 characters, without the word "change" | Required, keep it secret |
| `MAX_UPLOAD_SIZE_MB` | `25` | Recommended on a small instance |
| `MAX_EXTRACTED_SIZE_MB` | `150` | Recommended on a small instance |
| `OLLAMA_BASE_URL` | Address of the tunnel to your laptop | Only for AI, see below |
| `OLLAMA_API_KEY` | The key the gateway prints | Only for AI, see below |
| `LLM_MODEL` | `qwen2.5-coder:3b` | Optional, this is the default |
| `ALLOWED_HOSTS` | For example `repomind.example.com` | Only for a custom domain |

Render sets `PORT` and `RENDER_EXTERNAL_HOSTNAME`. RepoMind allows the second one automatically.

Not needed here: `DOMAIN`, `OLLAMA_IMAGE`, `DATA_DIR`, `BACKEND`, `WEB_ROOT` and any `VITE_...` variable.

## Health addresses

- `/api/live`: this server works. Use it for monitoring.
- `/api/health`: also says whether the AI model can be reached. `status` stays `ok` without a model. Visitors who are not signed in get no model name or address.

## Connecting the AI on your laptop

`Render -> ngrok tunnel -> gateway on your laptop (checks the key) -> Ollama`

Once: install ngrok (`winget install ngrok -s msstore`), create a free account and run `ngrok config add-authtoken YOUR_TOKEN`. Your fixed address is listed under Domains in the ngrok dashboard.

Each time, with Ollama running:

```powershell
cd backend
.venv\Scripts\python -m tools.ollama_gateway                          # window 1, prints the key
ngrok http http://127.0.0.1:11500 --url https://YOUR-NAME.ngrok-free.app   # window 2
```

Set `OLLAMA_BASE_URL` to the ngrok address and `OLLAMA_API_KEY` to the key. To get a new key, delete `backend/data/gateway.key`, restart the gateway and update Render.

The laptop must stay awake. Keep the progress page open during an analysis: its requests stop the free service from going to sleep.

## Limits of a free instance

- It sleeps after 15 minutes without visitors, and the next visit takes about a minute.
- **Projects, results and chats are lost** whenever it sleeps, restarts or is deployed again. Everyone is signed out too.
- AI answers need Ollama on another computer. Structure, technologies, the diagram, rule-based findings and file questions in the chat work without it.
- Do not open Ollama's port (11434) to the internet: it has no login. Only the gateway's port may be behind the tunnel.
