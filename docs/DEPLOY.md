# Deploying RepoMind

This runs RepoMind on one Linux server with Docker: Caddy (HTTPS and the interface), the backend, and Ollama. Only Caddy can be reached from outside.

## Before you start

- **A server you control.** The model runs on it. As a starting point for `qwen2.5-coder:3b`: 4 CPU cores, 8 GB of memory and 30 GB of disk. Without a graphics card, answers can take minutes. Static or serverless hosting such as Vercel or Netlify cannot run this.
- **A domain name** whose DNS A record points to the server.
- **Ports 80 and 443** open in the firewall. Close everything else except SSH.
- [Docker with Compose](https://docs.docker.com/engine/install/).

**Who can see what:** there is one shared password. Everyone who has it can see, question and delete every project. Share it only with people you trust with all uploaded code.

## Start

Copy the project to the server, then in its main folder:

```bash
cp .env.example .env
openssl rand -base64 24        # prints a password you can use
nano .env                      # set DOMAIN and APP_PASSWORD
docker compose up -d --build
docker compose logs -f model   # wait until the model is downloaded, then press Ctrl+C
```

Open `https://your-domain`. The certificate can take a minute the first time.

## Check it

```bash
docker compose ps                          # web, backend and ollama are running
curl https://your-domain/api/live          # {"status":"ok"}
curl https://your-domain/api/projects      # {"detail":"Sign in first"}
```

## Look after it

| Task | Command |
|---|---|
| Logs | `docker compose logs -f backend` |
| Update | Replace the code but keep `.env`, then `docker compose up -d --build` |
| Change the password | Edit `.env`, then `docker compose up -d`. Everyone is signed out |
| Change the model | Edit `LLM_MODEL` in `.env`, then `docker compose up -d` |
| Stop | `docker compose down`. **Adding `-v` deletes all projects** |

**Back up** the data (projects, results and chats):

```bash
docker compose stop backend
docker compose cp backend:/data ./backup-$(date +%F)
docker compose start backend
```

Each upload uses up to `MAX_EXTRACTED_SIZE_MB` (500 MB) of disk until its project is deleted. Watch the free space with `df -h`.

## Graphics card

With an NVIDIA card and the [NVIDIA Container Toolkit](https://docs.ollama.com/docker), create `docker-compose.override.yml`:

```yaml
services:
  ollama:
    deploy:
      resources:
        reservations:
          devices: [{ driver: nvidia, count: all, capabilities: [gpu] }]
```

## If it does not work

| Problem | Likely cause |
|---|---|
| No certificate, or the page does not open | DNS does not point to the server yet, or ports 80 and 443 are closed. See `docker compose logs web` |
| `backend` keeps restarting | `APP_PASSWORD` is shorter than 12 characters. See `docker compose logs backend` |
| "The language model is not available" | The download has not finished, or there is too little memory. See `docker compose logs model ollama` |

## Limits

- One backend process and one analysis at a time. Others wait in a queue.
- At most two AI chat answers are written at the same time.
- There are no separate user accounts.
