FROM python:3.13-slim
WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:0.10.0 /uv /uvx /bin/
ENV UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH"
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY alembic.ini ./
COPY alembic ./alembic
COPY src ./src
RUN groupadd --system app && useradd --system --gid app --home-dir /app app
USER app
EXPOSE 8000
CMD ["uvicorn", "src.presentation.http.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
