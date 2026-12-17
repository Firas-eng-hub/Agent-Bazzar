# Build from the agentbazaar/ root: docker build -f services/negotiation-service/Dockerfile -t agentbazaar/negotiation-service .
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /src
COPY . .
RUN uv sync --frozen --no-dev --no-editable --package negotiation-service

FROM python:3.12-slim
RUN useradd --uid 10001 --no-create-home app
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY services/negotiation-service/app ./app
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
USER 10001
EXPOSE 8000
# exits 0 after a graceful SIGTERM shutdown (see libs/common/.../serve.py)
CMD ["python", "-m", "agentbazaar_common.serve", "app.main:create_app", "--port", "8000"]
