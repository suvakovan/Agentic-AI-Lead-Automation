FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp \
    DATABASE_PATH=/data/relay.db APP_ENV=demo LLM_MODE=offline \
    DELIVERY_MODE=simulation CALENDAR_MODE=simulation ALLOW_EXTERNAL_SENDS=false
WORKDIR /relay
COPY requirements.txt .
RUN sed '/^# Offline tests/,$d' requirements.txt > /tmp/runtime.txt && \
    pip install --no-cache-dir -r /tmp/runtime.txt tzdata
COPY app/ app/
COPY config/ config/
COPY templates/ templates/
COPY prompts/ prompts/
COPY evaluation/ evaluation/
COPY scripts/ scripts/
COPY samples/ samples/
COPY --from=ui /ui/dist/ frontend/dist/
EXPOSE 8080
CMD ["python", "-m", "app.hosted"]
