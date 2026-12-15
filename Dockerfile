# syntax=docker/dockerfile:1
FROM python:3.12-slim

# uv from the official image; no pip resolution and no curl needed here.
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

WORKDIR /app

# Dependencies first so this layer is cached independently of the code.
#   --frozen            install exactly what uv.lock pins (hash-checked wheels),
#                       the same versions as the local `uv sync`
#   --no-dev            pytest/ruff/mypy are not needed at runtime
#   --no-install-project the app runs from /app/src, no wheel install required
#   --no-managed-python use the Python of the base image, do not download another
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --no-managed-python

# Application code; uvicorn puts "." on sys.path, so `src.*` imports work as is.
COPY src ./src

# Run as an unprivileged user.
RUN useradd --system --uid 10001 --no-create-home appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# No curl in the image: the healthcheck uses the stdlib.
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"]

# Exec form: uvicorn is PID 1 and receives SIGTERM directly (graceful shutdown).
# One worker per container; scale by running more containers.
CMD ["/app/.venv/bin/uvicorn", "src.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "10"]
