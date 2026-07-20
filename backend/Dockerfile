FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Non-root user, created here so a future production stage can use it
# directly (04-docker.md SS13, SS30).
RUN addgroup --system appgroup \
    && adduser --system --ingroup appgroup appuser \
    && mkdir -p /data /var/app/temp /var/app/exports /var/app/logs app \
    && touch app/__init__.py \
    && chown -R appuser:appgroup /app /data /var/app

# Installed from a placeholder app/__init__.py so the dependency layer stays
# cached independently of application source (hatchling needs the `app`
# package to exist to build, even for a dependency-only install).
COPY pyproject.toml ./
RUN pip install --no-cache-dir .

FROM base AS development

RUN pip install --no-cache-dir .[dev]

# Real source arrives at runtime via the bind mount in compose.yaml
# (./backend:/app); this image only needs to provide the Python runtime and
# dependencies. Runs as root in development because the bind-mounted source
# is host-owned; USER appuser is reserved for a future production stage that
# copies its own source instead of mounting it (04-docker.md SS29).

# Apply migrations before serving, so a fresh `docker compose up --build`
# reaches readiness without a separate manual step (04-docker.md SS2, SS5.4).
# The worker overrides this CMD via compose.yaml and never runs migrations
# itself, avoiding two processes racing to migrate at once.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"]
