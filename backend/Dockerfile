# ============================================================================
#  CiCasa API — immagine multi-arch (linux/amd64, linux/arm64)
# ============================================================================
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# `libpq5` per psycopg, `postgresql-client` per i dump di backup,
# `curl` per gli healthcheck manuali.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libpq5 postgresql-client curl tini \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY entrypoint.sh ./
RUN chmod +x entrypoint.sh

# Utente non-root; gli UID/GID sono sovrascrivibili su NAS tramite `user:`
# nel Compose se i bind mount hanno permessi diversi.
RUN useradd --create-home --uid 1000 --shell /usr/sbin/nologin cicasa \
 && mkdir -p /data/documents /data/previews /data/exports /data/backups /data/logs \
 && chown -R cicasa:cicasa /app /data
USER cicasa

EXPOSE 8000

ENTRYPOINT ["/usr/bin/tini", "--", "/app/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
