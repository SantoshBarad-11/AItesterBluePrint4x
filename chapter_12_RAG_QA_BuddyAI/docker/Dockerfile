# Two stages, because the UI must be built with a modern Node: Debian slim ships a
# Node that is too old for Vite 7, so a single-stage build fails here.
#
#   docker build -f docker/Dockerfile -t qabuddy .

# ---------------------------------------------------------------- stage 1: UI
FROM node:22-alpine AS ui

WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ----------------------------------------------------------- stage 2: runtime
FROM python:3.11-slim

# torch ships its own BLAS; the CPU wheel keeps the image ~1 GB smaller than CUDA.
ENV PIP_NO_CACHE_DIR=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/models

WORKDIR /app

RUN apt-get update \
 && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --upgrade pip \
 && pip install torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install -r /app/backend/requirements.txt

COPY backend /app/backend
# The API serves frontend/dist when it exists, so Caddy only proxies one port.
COPY --from=ui /ui/dist /app/frontend/dist

WORKDIR /app/backend

# Shell form so the token expands; an empty token means the API is open, so this
# probe works whether or not authentication is configured.
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
  CMD curl -fsS -H "Authorization: Bearer ${QABUDDY_API_TOKEN}" \
      http://127.0.0.1:8012/api/health || exit 1

EXPOSE 8012

# One worker on purpose: the hourly scheduler lives inside the process, so a second
# worker would run a second scheduler. To scale out, set SCHEDULER_ENABLED=false and
# drive POST /api/ingest from cron instead.
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8012"]
