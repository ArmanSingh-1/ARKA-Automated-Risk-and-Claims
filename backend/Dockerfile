# syntax=docker/dockerfile:1
# ARKA backend image. Build context: ./backend
#   docker build -t arka-backend ./backend
#   docker run --env-file backend/.env -p 8000:8000 arka-backend

# ─── Stage 1: install locked dependencies and train the ML model ─────────────
FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Dependencies first, so this layer is cached until pyproject.toml / uv.lock change.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Application code, then train the model at BUILD time so the container starts
# instantly (and never trains on a cold start).
COPY main.py ./
COPY app ./app
COPY scripts ./scripts
COPY data ./data
RUN rm -rf app/ml_artifacts \
 && .venv/bin/python scripts/train_global_model.py \
 && test -f app/ml_artifacts/arka_global_sgd.joblib

# ─── Stage 2: slim runtime image, non-root ───────────────────────────────────
FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH" \
    ARKA_AUTO_TRAIN=false

RUN useradd --create-home --uid 10001 arka
WORKDIR /app
COPY --from=builder --chown=arka:arka /app /app
USER arka

# Hosts such as Render/Railway/Fly inject PORT; default to 8000 locally.
EXPOSE 8000

# Liveness only ("/"), not "/health": a Supabase blip must not make the host
# restart a perfectly healthy container.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/' % os.getenv('PORT','8000'), timeout=4)" || exit 1

# ONE worker on purpose: the 10-minute scheduler, the manual-run cooldown and the
# response cache live in process memory. More workers = duplicate cycles.
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
