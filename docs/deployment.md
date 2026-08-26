# Installazione e gestione

Guida operativa per macOS, Synology e QNAP.

---

## 1. Prima dell'installazione

### Preparazione automatica

```bash
./scripts/setup.sh
```

Lo script crea `.env` con `SECRET_KEY`, `MASTER_ENCRYPTION_KEY` e
`POSTGRES_PASSWORD` generati a caso, e prepara le cartelle dati con i
permessi dell'utente che gira dentro i container (`APP_UID`, predefinito
1000). È idempotente: rieseguirlo non sovrascrive un `.env` esistente.

Restano da personalizzare a mano `FIRST_ADMIN_EMAIL`, `FIRST_ADMIN_PASSWORD`
e, per l'uso in LAN, `APP_HOSTNAME` e `APP_BASE_URL`.

### Preparazione manuale, se si preferisce

```bash
cp .env.example .env
openssl rand -hex 32   # → SECRET_KEY
openssl rand -hex 32   # → MASTER_ENCRYPTION_KEY
openssl rand -hex 12   # → POSTGRES_PASSWORD
mkdir -p data/{postgres,documents,previews,exports,backups,logs}
sudo chown -R 1000:1000 data/{documents,previews,exports,backups,logs}
```

> **Conservare `MASTER_ENCRYPTION_KEY` offline prima di caricare qualsiasi
> documento.** Senza quella chiave i documenti cifrati non sono recuperabili
> in alcun modo. Vedi [`sicurezza.md`](sicurezza.md).

L'applicazione segnala da sé i segreti non personalizzati: li si trova nei
log all'avvio e in *Impostazioni → Sistema*.

### Scegliere il percorso dei dati

| Ambiente | `DATA_ROOT` |
| --- | --- |
| macOS (sviluppo) | `./data` |
| Synology DSM | `/volume1/docker/cicasa/data` |
| QNAP QTS | `/share/Container/cicasa/data` |

Struttura creata automaticamente:

```
data/
├── postgres/     dati PostgreSQL
├── documents/    documenti (cifrati)     ← backup prioritario
├── previews/     anteprime               ← rigenerabili
├── exports/      ZIP per il commercialista  ← temporanei
├── backups/      dump del database       ← backup
├── logs/         log applicativi
└── caddy/        certificati TLS
```

---

## 2. macOS

```bash
docker compose up -d
docker compose ps                  # tutti i servizi "healthy"
docker compose logs -f api
open https://localhost:8443
```

### Certificato locale

Caddy genera un certificato interno. Per togliere l'avviso del browser:

```bash
docker compose cp proxy:/data/caddy/pki/authorities/local/root.crt /tmp/cicasa-ca.crt
sudo security add-trusted-cert -d -r trustRoot \
  -k /Library/Keychains/System.keychain /tmp/cicasa-ca.crt
```

Per usare la stessa CA su iPhone: inviare `cicasa-ca.crt` via AirDrop,
installarlo (Impostazioni → Profilo scaricato) e attivarlo in
*Generali → Info → Impostazioni certificati*.

### Nome host in LAN

Per raggiungere l'app da altri dispositivi di casa, usare un nome stabile:

```bash
# .env
APP_HOSTNAME=cicasa.home.arpa
APP_BASE_URL=https://cicasa.home.arpa:8443
```

e aggiungere il nome al DNS del router (o a `/etc/hosts` dei dispositivi).
Un nome stabile è **necessario per le passkey**: il Relying Party ID di
WebAuthn deriva dall'hostname, e cambiarlo invalida le passkey registrate.

---

## 3. Synology DSM

**Requisiti:** modello con Container Manager, 4 GB di RAM (8 GB con OCR e
Home Assistant), architettura x86_64 o ARM64.

### Installazione

1. creare la Shared Folder `docker/cicasa`;
2. copiare il progetto:
   ```bash
   rsync -av --exclude node_modules --exclude .git --exclude data \
     ./ admin@nas.local:/volume1/docker/cicasa/
   ```
3. adattare `.env`:
   ```bash
   DATA_ROOT=/volume1/docker/cicasa/data
   APP_HOSTNAME=cicasa.home.arpa
   APP_BASE_URL=https://cicasa.home.arpa:8443
   ```
4. **Container Manager → Progetto → Crea**, percorso
   `/volume1/docker/cicasa`, sorgente `docker-compose.yml`, avviare.

### Permessi dei bind mount

Se i log mostrano errori di scrittura, il NAS sta usando UID diversi da 1000.
Non serve toccare il Compose: basta indicare l'utente corretto in `.env` e
rieseguire la preparazione.

```bash
id -u nome-utente        # → es. 1026
id -g nome-utente        # → es. 100

# .env
APP_UID=1026
APP_GID=100

./scripts/setup.sh       # riassegna i permessi delle cartelle dati
docker compose up -d
```

### Aggiornamenti

```bash
cd /volume1/docker/cicasa
./scripts/backup.sh              # sempre prima
docker compose pull
docker compose up -d --build
```

Le migrazioni del database vengono applicate automaticamente all'avvio del
servizio `api`.

---

## 4. QNAP QTS

**Container Station 3 → Applicazioni → Crea**:

1. incollare il contenuto di `docker-compose.yml`;
2. usare la validazione YAML integrata prima del deploy;
3. impostare `DATA_ROOT` su un percorso dello storage pool
   (es. `/share/Container/cicasa/data`);
4. definire limiti di CPU e RAM se il NAS ospita altri servizi.

Le variabili d'ambiente si inseriscono nella scheda dedicata
dell'applicazione oppure caricando il file `.env`.

---

## 5. Servizi opzionali

```bash
docker compose --profile ocr up -d         # OCRmyPDF
docker compose --profile smarthome up -d   # Mosquitto MQTT
docker compose --profile dbadmin up -d     # Adminer su :8081
```

### Home Assistant

```bash
HOME_ASSISTANT_ENABLED=true
HOME_ASSISTANT_BASE_URL=http://homeassistant.local:8123
HOME_ASSISTANT_TOKEN=<token di accesso a lunga durata>
```

Il token si crea dal profilo utente di Home Assistant. L'integrazione è in
**sola lettura**: legge gli stati delle entità agganciate ai dispositivi
dell'inventario. Se il gateway non è raggiungibile, l'inventario continua a
funzionare senza errori.

### Notifiche

```bash
SMTP_ENABLED=true
SMTP_HOST=smtp.esempio.it
SMTP_PORT=587
SMTP_USERNAME=…
SMTP_PASSWORD=…
SMTP_FROM=cicasa@esempio.it

TELEGRAM_ENABLED=true
TELEGRAM_BOT_TOKEN=…       # da @BotFather
TELEGRAM_DEFAULT_CHAT_ID=… # da https://api.telegram.org/bot<token>/getUpdates
```

Un canale non configurato lato server non può essere attivato dall'interfaccia:
l'utente riceve un errore esplicito invece di credere di essere avvisato.
Il pulsante *Prova* in *Impostazioni → Notifiche* verifica il canale
end-to-end.

---

## 6. Manutenzione

### Backup

```bash
./scripts/backup.sh                    # in data/backups/<timestamp>/
./scripts/backup.sh /Volumes/USB/cicasa   # su disco esterno
```

Produce: dump PostgreSQL in formato custom, archivio dei documenti, copia
della configurazione e `manifest.sha256` per la verifica.

Automazione (cron sull'host o Utilità di pianificazione su DSM):

```cron
0 3 * * * cd /volume1/docker/cicasa && ./scripts/backup.sh >> data/logs/backup.log 2>&1
```

### Restore

```bash
./scripts/restore.sh data/backups/20260826-031500
```

Lo script verifica gli hash del manifest **prima** di toccare qualsiasi dato,
chiede conferma esplicita, quindi ripristina database e documenti.

Dopo il restore, verificare da *Impostazioni → Sistema* che l'impronta della
chiave master coincida con quella annotata.

### Verifica periodica

```bash
curl -s -b cookies.txt -X POST https://…/api/backups/verify | jq '.healthy'
```

Lo scheduler la esegue ogni notte alle 04:30 e notifica gli amministratori in
caso di anomalie. La verifica approfondita (`?deep=true`) ricalcola l'hash di
ogni file: più affidabile, ma pesante su hardware modesto.

---

## 7. Diagnostica

| Sintomo | Causa probabile | Rimedio |
| --- | --- | --- |
| `api` in restart loop | Database non pronto o segreti mancanti | `docker compose logs api` |
| «Sessione non valida» subito dopo il login | `COOKIE_SECURE=true` su HTTP puro | Usare HTTPS o `COOKIE_SECURE=false` in test |
| Le passkey non si registrano | Contesto non sicuro o hostname cambiato | HTTPS e `APP_BASE_URL` stabile |
| La fotocamera non si apre | HTTP puro | HTTPS obbligatorio per `getUserMedia` |
| «Documento non decifrabile» | `MASTER_ENCRYPTION_KEY` diversa | Confrontare l'impronta in *Sistema* |
| Anteprime assenti | `ENABLE_PREVIEWS=false` o formato non supportato | Job `previews` da *Impostazioni* |
| Upload rifiutato | Oltre `MAX_UPLOAD_MB` | Alzare il limite (vale anche per Caddy) |
| «Permission denied» sui documenti | UID dei bind mount diverso da `APP_UID` | Impostare `APP_UID`/`APP_GID` in `.env` e rieseguire `./scripts/setup.sh` |
| Nessun promemoria | Scheduler fermo | `docker compose logs worker` |

### Comandi utili

```bash
docker compose ps
docker compose logs -f api worker
docker compose exec db psql -U cicasa -d cicasa
docker compose exec api alembic current
docker compose exec api python -m app.db.bootstrap   # idempotente
curl -sk https://localhost:8443/api/health
```
