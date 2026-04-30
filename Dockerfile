FROM ghcr.io/astral-sh/uv:python3.12-alpine AS builder

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev

FROM python:3.12-alpine

WORKDIR /app

COPY --from=builder /app/.venv /app/.venv

COPY . .

ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 4321

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "4321"]
