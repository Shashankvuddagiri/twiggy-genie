FROM node:22-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.ts ./
COPY frontend/src src/
COPY frontend/public public/
RUN npm run build

FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PORT=10000
COPY backend/requirements.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt && useradd --create-home genie
COPY backend/ backend/
COPY alembic.ini ./
COPY data/*.json data/
COPY --from=ui /ui/dist frontend/dist
USER genie
EXPOSE 10000
CMD ["sh", "-ec", "python -m alembic upgrade head && python -m backend.seed && exec python -m uvicorn backend.main:app --host 0.0.0.0 --port $PORT --workers 1 --no-access-log"]
