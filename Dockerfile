FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/src \
    MIRAGE_DATABASE_PATH=/var/lib/mirage/mirage.sqlite3

WORKDIR /app
COPY requirements.txt ./requirements.txt
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 appuser \
    && mkdir -p /var/lib/mirage \
    && chown -R appuser:appuser /var/lib/mirage

COPY pyproject.toml README.md ./
COPY src ./src
COPY main.py ./main.py
COPY scripts ./scripts
RUN chown -R appuser:appuser /app

USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/readyz', timeout=3)"

CMD ["uvicorn", "mirage.api:app", "--host", "0.0.0.0", "--port", "8000"]
