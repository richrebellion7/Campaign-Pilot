FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    UV_LINK_MODE=copy \
    HF_HOME=/app/.hf_cache \
    DATABASE_URL=sqlite:///./data/campaignpilot.db \
    READONLY_DATABASE_URL=sqlite:///./data/campaignpilot.db \
    FAISS_INDEX_DIR=/app/data/faiss \
    OUTBOX_DIR=/app/outbox \
    PORT=7860

RUN pip install --no-cache-dir uv

COPY pyproject.toml ./
RUN uv sync --no-dev

COPY . .

RUN mkdir -p /app/data/faiss /app/outbox /app/.hf_cache && \
    python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')" && \
    chmod -R a+rX /app && \
    chmod -R 777 /app/data /app/outbox

EXPOSE 7860

CMD ["sh", "-c", "python scripts/bootstrap_demo.py && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
