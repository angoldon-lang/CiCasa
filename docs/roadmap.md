# Stato e roadmap

Confronto puntuale con i requisiti del PRD.

---

## MVP — completato

| Requisito | Stato | Dove |
| --- | --- | --- |
| Login | ✅ | Password Argon2id, PIN rapido, TOTP, passkey |
| Gestione profili familiari | ✅ | Con codice fiscale cifrato |
| Gestione case | ✅ | Multi-abitazione con permessi per casa |
| Upload PDF e foto | ✅ | Da desktop e fotocamera iPhone |
| DMS categorie e sottocategorie | ✅ | Albero fino a 6 livelli, 43 categorie di serie |
| Utenze con importi manuali | ✅ | Con consumi, fornitore e stato pagamento |
| Condominio con rate e verbali | ✅ | Più assemblee e comunicazioni |
| Inventario con garanzie | ✅ | Con manutenzioni ricorrenti e allegati |
| Scadenziario centralizzato | ✅ | Alimentato automaticamente da 8 origini |
| Modulo fiscale | ✅ | Per familiare e anno, 14 categorie standard |
| Export ZIP commercialista | ✅ | Wizard in 3 passi, manifest con SHA-256 |
| Dashboard costi | ✅ | Più documenti, fiscale e scadenze |
| Docker Compose Mac/NAS-ready | ✅ | Nessun percorso assoluto |

### Oltre l'MVP, già presenti

Elementi che il PRD collocava in Fase 2 e che erano già necessari per un uso
quotidiano sereno:

- **cifratura applicativa dei documenti** (AES-256-GCM, envelope encryption);
- **audit completo** con protezione dei dati sensibili;
- **versioning dei documenti** con conservazione delle versioni precedenti;
- **anteprime** di PDF e immagini;
- **backup automatico** con verifica di integrità;
- **rilevamento duplicati** tramite hash del contenuto;
- **anomalie sui consumi** rispetto alla media storica;
- **Home Assistant in sola lettura**;
- **notifiche email e Telegram** (in-app sempre attive);
- **permessi granulari** per casa, familiare, categoria e modulo fiscale.

---

## Fase 2 — da completare

| Requisito | Stato | Nota |
| --- | --- | --- |
| OCR e ricerca full-text | ⚠️ Predisposto | Campo `ocr_text` e ricerca già attivi; manca il collegamento al container OCR |
| Dashboard consumi | ⚠️ Parziale | I consumi sono registrati e mostrati; manca il grafico dedicato per unità di misura |
| Backup con verifica | ✅ | Completo |
| Versioning | ✅ | Completo |
| Audit avanzato | ✅ | Completo |
| Home Assistant read-only | ✅ | Completo |

### Come completare l'OCR

1. `ENABLE_OCR=true` in `.env`;
2. `docker compose --profile ocr up -d`;
3. implementare `app/workers/jobs.py::run_ocr` invocando `ocrmypdf` sul
   contenuto **decifrato** dentro il worker, e scrivere il risultato in
   `Document.ocr_text`.

La ricerca globale interroga già `ocr_text`: appena il campo viene popolato,
la ricerca full-text funziona senza altre modifiche.

---

## Fase 3 — non implementata

| Requisito | Nota |
| --- | --- |
| Controllo dispositivi smart | Oggi l'integrazione è in sola lettura |
| Automazioni familiari | Richiede il controllo dispositivi |
| WebAuthn completo | Registrazione e accesso funzionano; manca la gestione multi-dispositivo assistita |
| Offline mode con scrittura | La shell è offline; le modifiche richiedono la risoluzione dei conflitti |
| Import da email o cartelle monitorate | Non iniziato |
| Web Push | Richiede chiavi VAPID e PWA installata |

---

## Criteri di accettazione del PRD

| Criterio | Esito | Verifica |
| --- | --- | --- |
| Parte con `docker compose up -d` | ✅ | Compose completo con healthcheck |
| I dati sopravvivono alla ricreazione dei container | ✅ | Bind mount fuori dai container |
| Nessun percorso Mac hardcoded | ✅ | Tutto da `DATA_ROOT` |
| Installabile sulla Home dell'iPhone | ✅ | Manifest, icone, `display: standalone` |
| Foto da iPhone salvata come documento | ✅ | `capture="environment"`; verificato end-to-end |
| Ogni documento filtrabile per abitazione | ✅ | `test_multi_property_isolation` |
| Categorie su almeno 3 livelli | ✅ | `test_default_tree_has_at_least_three_levels` |
| Garanzia o rata genera una scadenza | ✅ | `test_warranty_creates_deadline` |
| Documenti fiscali separati per familiare e anno | ✅ | `test_isolation_by_member_and_year` |
| Il pulsante produce uno ZIP con cartelle e manifest | ✅ | `test_zip_structure_and_manifest` |
| I documenti sensibili rispettano i permessi | ✅ | `test_reader_cannot_see_financial_documents` |
| Esiste una procedura di backup e restore | ✅ | `scripts/backup.sh`, `scripts/restore.sh` |

---

## Requisiti non funzionali

| Requisito | Target | Esito |
| --- | --- | --- |
| Home entro 2 secondi in LAN | ✅ | Una sola chiamata; bundle iniziale ~85 kB gzip |
| Upload fino a 50 MB | ✅ | `MAX_UPLOAD_MB`, applicato anche da Caddy |
| Compatibilità browser | ✅ | Safari iOS e macOS, Chrome, Edge |
| Accessibilità WCAG AA | ✅ | Contrasto, focus visibile, label, bersagli da 44 px |
| Backup giornaliero | ✅ | Job schedulato con rotazione |
| Restore documentato e testabile | ✅ | `scripts/restore.sh` con verifica degli hash |
| Nessuna telemetria esterna | ✅ | Nessuna chiamata verso l'esterno |
| Migrazione Mac → NAS senza modifiche al codice | ✅ | Solo `.env` e copia dei dati |
