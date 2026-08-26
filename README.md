# CiCasa

**Gestione integrata di casa, famiglia, documenti, scadenze e dichiarazione dei redditi.**
Applicazione web self-hosted, mobile-first, installabile su iPhone come PWA.

Nessuna dipendenza da servizi cloud: i documenti restano sul server di casa,
cifrati a riposo, e nessun dato viene inviato all'esterno.

---

## Indice

- [Cosa fa](#cosa-fa)
- [Architettura](#architettura)
- [Avvio rapido su macOS](#avvio-rapido-su-macos)
- [Installazione sull'iPhone](#installazione-sulliphone)
- [Migrazione su NAS](#migrazione-su-nas)
- [Backup e restore](#backup-e-restore)
- [Sviluppo](#sviluppo)
- [Documentazione](#documentazione)

---

## Cosa fa

| Modulo | Funzione |
| --- | --- |
| **Home** | Cruscotto con scadenze a 30/60/90 giorni, costi del mese, ultimi documenti, azioni rapide. |
| **Case** | N abitazioni, ognuna con utenze, condominio, inventario e documenti separati. |
| **Utenze** | Bollette con importo, periodo, consumo e stato di pagamento; storico e trend. |
| **Condominio** | Rate, verbali di assemblea, convocazioni e comunicazioni. |
| **Inventario** | Elettrodomestici e impianti con garanzie, manutenzioni ricorrenti e allegati. |
| **Famiglia** | Profili familiari; il codice fiscale è cifrato e la sua consultazione è tracciata. |
| **Documenti** | Archivio con categorie multilivello, tag, ricerca globale, anteprime e versioni. |
| **Scadenze** | Calendario unico alimentato **automaticamente** da tutti i moduli. |
| **Fiscale** | Raccolta annuale per familiare ed export ZIP ordinato per il commercialista. |
| **Dashboard** | Costi, consumi, anomalie, stato dell'archivio e della raccolta fiscale. |
| **Impostazioni** | Utenti, permessi granulari, notifiche, backup, integrità, audit. |

### Le due cose che fa meglio

**Le scadenze si creano da sole.** Registri una bolletta con la data di
scadenza e la voce compare nel calendario; la segni pagata e sparisce.
Lo stesso vale per rate condominiali, assemblee, garanzie, manutenzioni
periodiche, documenti in scadenza e consegna al commercialista.

**Il pacchetto per il commercialista si prepara da solo.** Durante l'anno
aggiungi le spese alla raccolta fiscale; a fine anno un wizard in tre passi
produce uno ZIP con una cartella per categoria, un riepilogo leggibile e un
`manifest_documenti.csv` con l'hash SHA-256 di ogni documento. Gli originali
in archivio non vengono mai toccati.

---

## Architettura

```
                       ┌──────────── Caddy ────────────┐
   iPhone / Mac  ──────┤  HTTPS, reverse proxy, LAN    ├──────┐
                       └───────────────┬───────────────┘      │
                                       │                      │
                          /api/*  ─────┤              /  ─────┤
                                       │                      │
                            ┌──────────▼─────────┐   ┌────────▼────────┐
                            │  api (FastAPI)     │   │  web (nginx)    │
                            │  Python 3.12       │   │  PWA React/TS   │
                            └──────────┬─────────┘   └─────────────────┘
                                       │
                     ┌─────────────────┼─────────────────┐
                     │                 │                 │
              ┌──────▼──────┐  ┌───────▼───────┐  ┌──────▼──────┐
              │ PostgreSQL  │  │  worker       │  │ file system │
              │ (metadati)  │  │  (scheduler)  │  │ (documenti) │
              └─────────────┘  └───────────────┘  └─────────────┘
```

| Livello | Tecnologia |
| --- | --- |
| Frontend | React 18 + TypeScript + Vite + Tailwind CSS |
| Backend | Python 3.12 + FastAPI + SQLAlchemy 2 + Alembic |
| Database | PostgreSQL 16 |
| Documenti | File system con astrazione e cifratura applicativa |
| Job | APScheduler nel servizio `worker` |
| Proxy | Caddy (HTTPS automatico anche in LAN) |
| Opzionali | OCRmyPDF, Mosquitto MQTT, Home Assistant |

I dati **non stanno mai dentro i container**: tutto vive sotto `${DATA_ROOT}`
tramite bind mount, ed è questo che rende la migrazione da Mac a NAS una
semplice copia di cartelle.

---

## Avvio rapido su macOS

Servono [Docker Desktop](https://www.docker.com/products/docker-desktop/) o
[Colima](https://github.com/abiosoft/colima).

```bash
git clone <url-del-repository> cicasa
cd cicasa

# 1. Prepara .env con segreti casuali e le cartelle dati con i permessi giusti
./scripts/setup.sh

# 2. Personalizza le credenziali del primo accesso
#    .env → FIRST_ADMIN_EMAIL, FIRST_ADMIN_PASSWORD

# 3. Avvia
docker compose up -d

# 4. Verifica
docker compose ps          # tutti i servizi "healthy"
open https://localhost:8443
```

> **Prima di caricare qualsiasi documento**, copia il valore di
> `MASTER_ENCRYPTION_KEY` da `.env` e conservalo offline. Senza quella chiave
> i documenti cifrati non sono recuperabili in alcun modo.

Al primo avvio Safari o Chrome segnaleranno il certificato come non
attendibile: è il certificato interno generato da Caddy. Per eliminare
l'avviso si può installare la CA di Caddy nel portachiavi:

```bash
docker compose cp proxy:/data/caddy/pki/authorities/local/root.crt /tmp/cicasa-ca.crt
sudo security add-trusted-cert -d -r trustRoot \
  -k /Library/Keychains/System.keychain /tmp/cicasa-ca.crt
```

L'accesso iniziale usa le credenziali di `FIRST_ADMIN_EMAIL` e
`FIRST_ADMIN_PASSWORD`. **Cambiare subito la password** da
*Impostazioni → Sicurezza*.

Per vedere l'app con dati di esempio, impostare `SEED_DEMO_DATA=true`
prima del primo avvio (mai in produzione).

---

## Installazione sull'iPhone

L'app è una Progressive Web App: si installa dal browser, senza App Store.

1. servire l'app in **HTTPS** (obbligatorio: senza contesto sicuro non
   funzionano né il service worker né la fotocamera via `getUserMedia`);
2. aprire l'indirizzo con **Safari** (non Chrome: su iOS solo Safari
   installa le PWA);
3. toccare **Condividi → Aggiungi alla schermata Home**;
4. aprire CiCasa dall'icona: parte a schermo intero, senza barra del browser.

Una volta installata:

- **scatto diretto**: «Scatta ricevuta» apre la fotocamera posteriore;
- **safe area**: interfaccia adattata a notch e Dynamic Island;
- **tema**: chiaro/scuro automatico dalle preferenze di iOS;
- **offline**: la shell si apre anche senza rete (i dati richiedono il server).

### Face ID e Touch ID

**Non esiste un'API che permetta a una web app di invocare Face ID
direttamente.** La strada corretta sono le **passkey (WebAuthn)**: iOS
soddisfa la verifica utente proprio con Face ID o Touch ID. Le passkey si
gestiscono da *Impostazioni → Sicurezza* e richiedono HTTPS con un nome host
stabile (il `Relying Party ID` deriva da `APP_BASE_URL`).

Per l'uso quotidiano è disponibile anche un **PIN rapido**, che riapre la
sessione su un dispositivo già riconosciuto.

---

## Migrazione su NAS

Il Compose non contiene alcun percorso del Mac: tutto deriva da `DATA_ROOT`.

### Synology DSM (Container Manager)

```bash
# 1. Sul Mac: fermare lo stack e fare un backup completo
docker compose down
./scripts/backup.sh

# 2. Copiare progetto e dati nella Shared Folder
rsync -av --exclude node_modules --exclude .git \
  ./ admin@nas.local:/volume1/docker/cicasa/

# 3. Sul NAS: adattare il percorso dei dati
#    .env →  DATA_ROOT=/volume1/docker/cicasa/data
#            APP_HOSTNAME=cicasa.home.arpa
#            APP_BASE_URL=https://cicasa.home.arpa:8443
```

Poi in DSM: **Container Manager → Progetto → Crea**, indicare la cartella e
il file `docker-compose.yml`, avviare.

Requisiti: modello con Container Manager, minimo 4 GB di RAM (8 GB se si
attivano OCR e Home Assistant), immagini multi-arch (x86_64 o ARM64).

### QNAP QTS (Container Station 3)

**Container Station → Applicazioni → Crea**, incollare il contenuto di
`docker-compose.yml`, usare la validazione YAML integrata, quindi impostare
`DATA_ROOT` su un percorso dello storage pool (es. `/share/Container/cicasa/data`)
e definire eventuali limiti di CPU e RAM se il NAS ospita altri servizi.

> Se il NAS applica UID/GID diversi ai bind mount, aggiungere
> `user: "1000:1000"` (o l'UID corretto) ai servizi `api` e `worker`.

---

## Backup e restore

```bash
./scripts/backup.sh                      # dump DB + documenti + manifest SHA-256
./scripts/restore.sh data/backups/2026…  # verifica gli hash, poi ripristina
```

Lo scheduler esegue ogni notte un dump del database, la verifica di integrità
dei documenti e la pulizia degli export scaduti; gli esiti sono consultabili
da *Impostazioni → Sistema e backup*.

> **La chiave master va conservata offline.** Perdere
> `MASTER_ENCRYPTION_KEY` rende i documenti cifrati irrecuperabili: nessuna
> procedura può ripristinarli. L'impronta della chiave in uso è mostrata
> nelle impostazioni e serve a verificare, dopo un restore, che sia quella
> giusta. Vedi [`docs/sicurezza.md`](docs/sicurezza.md).

---

## Sviluppo

```bash
# --- Backend ---
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

export DATABASE_URL="sqlite+pysqlite:///./dev.db"   # oppure PostgreSQL
alembic upgrade head
python -m app.db.bootstrap
uvicorn app.main:app --reload            # http://localhost:8000/docs

pytest                                   # 100 test
ruff check .

# --- Frontend ---
cd frontend
npm install
npm run dev                              # http://localhost:5173, /api → :8000
npm run typecheck && npm run lint && npm run build
```

La documentazione interattiva dell'API (OpenAPI/Swagger) è su `/docs`.

---

## Documentazione

| Documento | Contenuto |
| --- | --- |
| [`docs/architettura.md`](docs/architettura.md) | Modello dati, moduli, scelte tecniche |
| [`docs/sicurezza.md`](docs/sicurezza.md) | Cifratura, ruoli, audit, recovery della chiave |
| [`docs/deployment.md`](docs/deployment.md) | Installazione dettagliata su Mac, Synology, QNAP |
| [`docs/api.md`](docs/api.md) | Riferimento degli endpoint REST |
| [`docs/roadmap.md`](docs/roadmap.md) | Stato dell'MVP e fasi successive |

---

## Licenza

Uso domestico personale.
