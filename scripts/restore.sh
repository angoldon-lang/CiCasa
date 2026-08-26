#!/usr/bin/env sh
# ============================================================================
#  CiCasa — restore da backup
#  Uso:  ./scripts/restore.sh <directory_backup>
#  ATTENZIONE: sovrascrive database e documenti correnti.
# ============================================================================
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PROJECT_DIR=$(dirname "$SCRIPT_DIR")
cd "$PROJECT_DIR"

SRC=${1:?"Uso: ./scripts/restore.sh <directory_backup>"}
[ -d "$SRC" ] || { echo "Directory backup inesistente: $SRC" >&2; exit 1; }

if [ -f .env ]; then
	# shellcheck disable=SC1091
	set -a; . ./.env; set +a
fi

DATA_ROOT=${DATA_ROOT:-./data}
COMPOSE=${COMPOSE:-docker compose}

# --- Verifica integrita' ----------------------------------------------------
if [ -f "$SRC/manifest.sha256" ]; then
	echo "==> Verifica integrita'"
	( cd "$SRC" && sha256sum -c manifest.sha256 --quiet ) \
		|| { echo "Manifest non valido: restore interrotto." >&2; exit 1; }
	echo "    Integrita' verificata."
fi

printf 'Sovrascrivere database e documenti correnti? [scrivere SI per confermare] '
read -r ANSWER
[ "$ANSWER" = "SI" ] || { echo "Annullato."; exit 1; }

# --- Stop dei servizi applicativi ------------------------------------------
echo "==> Arresto api/worker"
$COMPOSE stop api worker || true

# --- Restore database -------------------------------------------------------
if [ -f "$SRC/postgres.dump" ]; then
	echo "==> Restore PostgreSQL"
	$COMPOSE up -d db
	# Attesa healthcheck del database.
	i=0
	until $COMPOSE exec -T db pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null 2>&1; do
		i=$((i + 1))
		[ "$i" -gt 60 ] && { echo "Database non pronto." >&2; exit 1; }
		sleep 2
	done
	$COMPOSE exec -T db pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
		--clean --if-exists --no-owner --no-privileges < "$SRC/postgres.dump"
fi

# --- Restore documenti ------------------------------------------------------
if [ -f "$SRC/documents.tar.gz" ]; then
	echo "==> Restore documenti"
	mkdir -p "$DATA_ROOT"
	tar -xzf "$SRC/documents.tar.gz" -C "$DATA_ROOT"
fi

echo "==> Riavvio servizi"
$COMPOSE up -d

echo "==> Restore completato."
echo "    Verificare con:  POST /api/backups/verify  (verifica hash documenti)"
echo "    NOTA: i documenti cifrati richiedono la stessa MASTER_ENCRYPTION_KEY"
echo "          presente al momento del backup."
