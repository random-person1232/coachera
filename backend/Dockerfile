# Backend image — FastAPI served by uvicorn on :8000 (internal to the stack).
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    COACHERA_DB=/app/data/coachera.db

WORKDIR /app

# Install dependencies first so this layer stays cached unless requirements change.
COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

# Application code.
COPY app ./app

# All persistent state (SQLite DB, uploads, quiz HTML) lives under /app/data,
# which docker-compose mounts as a named volume so it survives image rebuilds.
RUN mkdir -p /app/data

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
