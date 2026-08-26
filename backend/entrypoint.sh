#!/usr/bin/env sh
# Applica le migrazioni (solo nel ruolo `api`) e avvia il processo richiesto.
set -eu

if [ "${RUN_MIGRATIONS:-true}" = "true" ] && [ "${ROLE:-api}" = "api" ]; then
	echo "[entrypoint] attesa database..."
	python -m app.db.wait_for_db
	echo "[entrypoint] applicazione migrazioni Alembic..."
	alembic upgrade head
	echo "[entrypoint] bootstrap dati iniziali..."
	python -m app.db.bootstrap
else
	python -m app.db.wait_for_db
fi

exec "$@"
