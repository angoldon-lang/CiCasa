#!/usr/bin/env sh
# ============================================================================
#  CiCasa — preparazione al primo avvio
#
#  Crea il file .env con segreti casuali e la struttura delle cartelle dati
#  con i permessi corretti per l'utente che gira dentro i container.
#
#  Uso:  ./scripts/setup.sh
#  E' idempotente: se .env esiste gia', non viene sovrascritto.
# ============================================================================
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PROJECT_DIR=$(dirname "$SCRIPT_DIR")
cd "$PROJECT_DIR"

# ---------------------------------------------------------------- utilita'
random_hex() {
	if command -v openssl >/dev/null 2>&1; then
		openssl rand -hex 32
	else
		# Ripiego senza openssl: /dev/urandom e' comunque una sorgente adatta.
		od -vN 32 -An -tx1 /dev/urandom | tr -d ' \n'
	fi
}

# ------------------------------------------------------------------- .env
if [ -f .env ]; then
	echo "==> .env gia' presente: lasciato invariato."
else
	echo "==> Creazione di .env con segreti casuali"
	cp .env.example .env

	SECRET=$(random_hex)
	MASTER=$(random_hex)
	DBPASS=$(random_hex | cut -c1-24)

	# `sed -i` ha sintassi diversa su BSD (macOS) e GNU (Linux, NAS):
	# si usa un file temporaneo per restare portabili.
	replace() {
		sed "s|^$1=.*|$1=$2|" .env > .env.tmp && mv .env.tmp .env
	}
	replace SECRET_KEY "$SECRET"
	replace MASTER_ENCRYPTION_KEY "$MASTER"
	replace POSTGRES_PASSWORD "$DBPASS"

	chmod 600 .env
	echo "    Segreti generati. Restano da personalizzare a mano:"
	echo "      FIRST_ADMIN_EMAIL, FIRST_ADMIN_PASSWORD, APP_HOSTNAME"
	echo ""
	echo "    ATTENZIONE: conservare una copia offline di MASTER_ENCRYPTION_KEY"
	echo "    PRIMA di caricare qualsiasi documento. Senza quella chiave i"
	echo "    documenti cifrati non sono recuperabili in alcun modo."
fi

# shellcheck disable=SC1091
set -a; . ./.env; set +a

# ------------------------------------------------------------- cartelle dati
DATA_ROOT=${DATA_ROOT:-./data}
APP_UID=${APP_UID:-1000}
APP_GID=${APP_GID:-1000}

echo "==> Creazione della struttura dati in $DATA_ROOT"
for dir in postgres documents previews exports backups logs caddy/data caddy/config; do
	mkdir -p "$DATA_ROOT/$dir"
done

# Docker creerebbe le cartelle mancanti come root: i processi dell'app girano
# con UID $APP_UID e non potrebbero scrivervi. Si assegna la proprieta' ora,
# finche' siamo fuori dai container.
echo "==> Assegnazione dei permessi (UID $APP_UID, GID $APP_GID)"
if chown -R "$APP_UID:$APP_GID" \
	"$DATA_ROOT/documents" "$DATA_ROOT/previews" "$DATA_ROOT/exports" \
	"$DATA_ROOT/backups" "$DATA_ROOT/logs" 2>/dev/null; then
	echo "    Permessi assegnati."
elif [ "$(id -u)" -ne 0 ]; then
	echo "    Permessi non modificabili senza privilegi. Se l'app segnala"
	echo "    errori di scrittura, eseguire:"
	echo "      sudo chown -R $APP_UID:$APP_GID $DATA_ROOT"
	echo "    (su macOS con Docker Desktop non serve di norma)"
fi

# PostgreSQL gestisce da se' i propri permessi con l'utente dell'immagine.
chmod 700 "$DATA_ROOT/postgres" 2>/dev/null || true

echo ""
echo "==> Preparazione completata."
echo "    1. rivedere .env (almeno FIRST_ADMIN_EMAIL e FIRST_ADMIN_PASSWORD)"
echo "    2. avviare con:  docker compose up -d"
