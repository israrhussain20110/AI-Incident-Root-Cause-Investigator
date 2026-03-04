# ── Stage 1: Builder ─────────────────────────────────────────
FROM python:3.10-slim AS builder

WORKDIR /build

# Install build dependencies
RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc g++ && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt


# ── Stage 2: Runtime ─────────────────────────────────────────
FROM python:3.10-slim AS runtime

# Non-root user for security
RUN groupadd -r appuser && useradd -r -g appuser -d /app appuser

WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /install /usr/local

# Copy application source
COPY . .

# Create data directory (for SQLite + ChromaDB)
RUN mkdir -p /app/data && chown -R appuser:appuser /app

USER appuser

# Environment defaults (override via docker-compose or -e)
ENV DATABASE_URL="sqlite+aiosqlite:///./data/incident_investigator.db" \
    CHROMA_PERSIST_DIR="./data/chroma" \
    EMBEDDING_MODEL="all-MiniLM-L6-v2" \
    LOG_LEVEL="info" \
    HOST="0.0.0.0" \
    PORT="8000"

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
