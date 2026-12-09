# Stage 1: Build React frontend
FROM node:22-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: FastAPI + uv runtime
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim
WORKDIR /app/backend

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    STATIC_DIR=/app/static

COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --frozen --no-dev

COPY backend/cocrew ./cocrew
COPY --from=frontend-builder /app/frontend/dist /app/static

EXPOSE 8000

CMD ["uv", "run", "--no-sync", "uvicorn", "cocrew.main:app", "--host", "0.0.0.0", "--port", "8000"]
