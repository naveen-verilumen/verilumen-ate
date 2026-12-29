# Verilumen ATE Intelligence — Docker Multi-Client Deployment Guide

This setup packages the **entire 12-service Verilumen ATE Suite** using the **Option B (4-container)** Compose stack for Docker Hub repository **`verilumenlabs`**:

1. **`proxy`** (`verilumenlabs/verilumen-ate-proxy`) — Nginx reverse proxy exposing **one single port** (`:8088` by default) for the UI, `/api/*`, WebSocket `/ws/test-floor`, and all 10 embedded agents under `/agents/<name>/`.
2. **`frontend`** (`verilumenlabs/verilumen-ate-frontend`) — Next.js 15 standalone server attaching `X-Verilumen-Auth` server-side.
3. **`backend`** (`verilumenlabs/verilumen-ate-backend`) — Unified Python 3.11 ML image hosting `unified_backend.py` (`:8000`) + all 10 supervised FastAPI agents (`:8001`–`:8010`) + pre-built Vite SPAs.
4. **`postgres`** (`postgres:16-alpine`) — Persistent multi-client database replacing local single-writer SQLite.
5. **`ollama`** *(optional `--profile ai`)* — Local LLM inference container.

---

## 1. Quick Start (Build & Run)

```powershell
# 1. Create Docker env file from template and set strong tokens/passwords
Copy-Item .env.docker.example .env.docker

# 2. Build all images and start the 4-container stack
docker compose --env-file .env.docker up -d --build

# 3. Check container health
docker compose --env-file .env.docker ps
```

Open **`http://localhost:8088`** (or **`http://<server-ip>:8088`** from any client browser on your network).

---

## 2. Optional Local LLM (`ollama` Profile)

To start Ollama alongside the suite and pull the default model:

```powershell
docker compose --env-file .env.docker --profile ai up -d
docker compose --env-file .env.docker exec ollama ollama pull qwen2.5:1.5b
```

If Ollama already runs directly on the host machine instead of a container, leave `--profile ai` off and set `OLLAMA_URL=http://host.docker.internal:11434` in `.env.docker`.

---

## 3. Enabling Multi-Client Access Gate

Set `VERILUMEN_BASIC_AUTH_USER` and `VERILUMEN_BASIC_AUTH_PASS` in `.env.docker`, then recreate the `proxy` container:

```powershell
docker compose --env-file .env.docker up -d proxy
```

For HTTPS in production, terminate TLS in front of `proxy` (e.g., corporate load balancer, Cloudflare Tunnel, or Caddy) and add your domain to `VERILUMEN_ALLOWED_HOSTS` and `VERILUMEN_CORS_ORIGINS`.

---

## 4. Push Pre-Built Images to Docker Hub (`verilumenlabs`)

```powershell
docker login -u verilumenlabs
docker compose --env-file .env.docker build
docker compose --env-file .env.docker push
```

On any target server without source code, copy `docker-compose.yml` + `.env.docker` and run:

```bash
docker compose --env-file .env.docker pull
docker compose --env-file .env.docker up -d
```
