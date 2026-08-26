#!/usr/bin/env sh
# ============================================================================
#  CiCasa — backup completo (dump PostgreSQL + archivio documenti + manifest)
#  Uso:  ./scripts/backup.sh [directory_destinazione]
#  Da eseguire sull'host che ospita lo stack Docker Compose.
# ============================================================================
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PROJECT_DIR=$(dirname "$SCRIPT_DIR")
cd "$PROJECT_DIR"

if [ -f .env ]; then
	# shellcheck disable=SC1091
	set -a; . ./.env; set +a
fi

DATA_ROOT=${DATA_ROOT:-./data}
DEST=${1:-$DATA_ROOT/backups}
STAMP=$(date +%Y%m%d-%H%M%S)
OUT="$DEST/$STAMP"
COMPOSE=${COMPOSE:-docker compose}

mkdir -p "$OUT"
echo "==> Backup CiCasa in $OUT"

# --- 1. Dump logico PostgreSQL ---------------------------------------------
echo "--> dump PostgreSQL"
$COMPOSE exec -T db pg_dump \
	-U "${POSTGRES_USER:?POSTGRES_USER non impostato}" \
	-d "${POSTGRES_DB:?POSTGRES_DB non impostato}" \
	--format=custom --no-owner --no-privileges \
	> "$OUT/postgres.dump"

# --- 2. Documenti -----------------------------------------------------------
echo "--> archivio documenti"
tar -czf "$OUT/documents.tar.gz" -C "$DATA_ROOT" documents

# --- 3. Configurazione ------------------------------------------------------
echo "--> configurazione"
if [ -f .env ]; then
	cp .env "$OUT/env.backup"
	chmod 600 "$OUT/env.backup"
	echo "    ATTENZIONE: env.backup contiene segreti in chiaro."
	echo "    Cifrarlo prima di copiarlo fuori dal NAS, ad esempio:"
	echo "      openssl enc -aes-256-cbc -pbkdf2 -in $OUT/env.backup -out $OUT/env.backup.enc"
fi

# --- 4. Manifest di integrita' ---------------------------------------------
echo "--> manifest SHA-256"
( cd "$OUT" && find . -type f ! -name manifest.sha256 -exec sha256sum {} \; \
	| sort -k2 > manifest.sha256 )

# --- 5. Rotazione -----------------------------------------------------------
RETENTION=${BACKUP_RETENTION_DAYS:-30}
echo "--> rotazione backup piu' vecchi di $RETENTION giorni"
find "$DEST" -mindepth 1 -maxdepth 1 -type d -mtime "+$RETENTION" -exec rm -rf {} + 2>/dev/null || true

echo "==> Backup completato: $OUT"
echo "    Ricordarsi di copiare l'archivio fuori dal NAS (USB o cloud cifrato)."
