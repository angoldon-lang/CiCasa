# API REST

Riferimento degli endpoint. La documentazione interattiva completa, sempre
allineata al codice, è su **`/docs`** (OpenAPI/Swagger).

Prefisso comune: `/api`.

---

## Autenticazione

La sessione viaggia in un cookie `HttpOnly` impostato dal login. Per script e
integrazioni locali è accettato anche `Authorization: Bearer <token>`.

```bash
curl -c cookies.txt -X POST https://cicasa.home.arpa/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@casa.lan","password":"…","remember_me":true}'

curl -b cookies.txt https://cicasa.home.arpa/api/analytics/overview
```

| Metodo | Endpoint | Descrizione |
| --- | --- | --- |
| POST | `/auth/login` | Accesso con email e password (più TOTP se attivo) |
| POST | `/auth/pin-login` | Riapertura sessione con PIN su dispositivo noto |
| POST | `/auth/refresh` | Rinnovo della sessione |
| POST | `/auth/logout` | Chiusura sessione |
| GET | `/auth/me` | Profilo, permessi e classi di dato visibili |
| POST | `/auth/change-password` | Cambio password (revoca le altre sessioni) |
| POST · DELETE | `/auth/pin` | Imposta o rimuove il PIN rapido |
| POST | `/auth/recovery-code` | Genera un codice di recupero monouso |
| POST | `/auth/totp/setup` · `/auth/totp/confirm` | Attivazione 2FA |
| POST | `/auth/webauthn/register/start` · `/finish` | Registrazione passkey |
| POST | `/auth/webauthn/login/start` · `/finish` | Accesso con passkey |
| GET · DELETE | `/auth/webauthn/credentials` | Passkey registrate |
| GET · POST · PATCH · DELETE | `/auth/users` | Gestione utenti (amministratore) |
| GET · POST · DELETE | `/auth/grants` | Permessi granulari (amministratore) |

---

## Famiglia

| Metodo | Endpoint | Descrizione |
| --- | --- | --- |
| GET · POST | `/family-members` | Elenco e creazione |
| GET · PATCH · DELETE | `/family-members/{id}` | Dettaglio, modifica, disattivazione |
| GET | `/family-members/{id}/tax-code` | Codice fiscale in chiaro (tracciato nell'audit) |

---

## Case, utenze, condominio

| Metodo | Endpoint | Descrizione |
| --- | --- | --- |
| GET · POST | `/properties` | Elenco e creazione abitazioni |
| GET · PATCH · DELETE | `/properties/{id}` | Dettaglio, modifica, archiviazione |
| GET · POST | `/properties/{id}/utility-contracts` | Contratti di fornitura |
| PATCH · DELETE | `/utility-contracts/{id}` | Modifica ed eliminazione |
| GET · POST | `/utility-bills` | Archivio bollette (filtri e paginazione) |
| GET · PATCH · DELETE | `/utility-bills/{id}` | Dettaglio, modifica, eliminazione |
| GET | `/properties/{id}/condo` | Voci condominiali |
| POST · PATCH · DELETE | `/condo-items` · `/condo-items/{id}` | Rate, verbali, assemblee |

Filtri su `/utility-bills`: `property_id`, `utility_type`, `supplier`,
`payment_status`, `year`, `page`, `page_size`.

---

## Inventario

| Metodo | Endpoint | Descrizione |
| --- | --- | --- |
| GET · POST | `/devices` | Elenco e creazione dispositivi |
| GET · PATCH · DELETE | `/devices/{id}` | Dettaglio, modifica, dismissione |
| POST · DELETE | `/devices/{id}/documents` | Collega o scollega un documento |
| GET · POST | `/devices/{id}/maintenances` | Manutenzioni |
| PATCH · DELETE | `/maintenances/{id}` | Modifica ed eliminazione |
| PUT · DELETE | `/devices/{id}/integration` | Aggancio a Home Assistant o MQTT |

Filtri su `/devices`: `property_id`, `room`, `category`, `q`,
`warranty_expiring_days`, `include_disposed`.

---

## Documenti

| Metodo | Endpoint | Descrizione |
| --- | --- | --- |
| POST | `/documents/upload` | Caricamento (multipart: `file` + `metadata` JSON) |
| GET | `/documents` | Ricerca globale |
| GET · PATCH · DELETE | `/documents/{id}` | Dettaglio, metadati, archiviazione |
| GET | `/documents/{id}/download` | Download dell'originale |
| GET | `/documents/{id}/preview` | Anteprima WebP |
| POST | `/documents/{id}/replace` | Sostituisce il file conservando la versione |
| GET | `/documents/{id}/versions` | Versioni precedenti |
| GET · POST · DELETE | `/tags` | Tag trasversali |
| GET | `/categories` · `/categories/tree` | Albero delle categorie |
| POST · PATCH · DELETE | `/categories/{id}` | Gestione (amministratore) |

### Esempio di caricamento

```bash
curl -b cookies.txt -X POST https://cicasa.home.arpa/api/documents/upload \
  -F "file=@bolletta.pdf;type=application/pdf" \
  -F 'metadata={
        "title": "Bolletta luce marzo",
        "category_id": 12,
        "property_id": 1,
        "document_date": "2026-03-15",
        "amount": "128.40",
        "issuer": "Enel Energia",
        "data_class": "personal",
        "tags": ["Da pagare"],
        "expires_at": null
      }'
```

Metadati e file viaggiano nello stesso multipart: da mobile l'upload resta
una sola richiesta. Se `expires_at` è valorizzato, viene creata anche una
scadenza automatica.

Parametri di ricerca: `q`, `category_id`, `include_subcategories`,
`property_id`, `owner_member_id`, `fiscal_year`, `date_from`, `date_to`,
`tags` (ripetibile), `data_class`, `is_archived`, `sort`, `page`, `page_size`.

---

## Scadenze

| Metodo | Endpoint | Descrizione |
| --- | --- | --- |
| GET · POST | `/deadlines` | Elenco filtrabile e creazione manuale |
| GET | `/deadlines/calendar` | Timeline con fasce 30/60/90 giorni |
| GET · PATCH · DELETE | `/deadlines/{id}` | Dettaglio, modifica, annullamento |
| POST | `/deadlines/{id}/complete` | Completa (e rigenera se ricorrente) |
| POST | `/deadlines/{id}/postpone` | Rinvia a una data successiva |

> La data di una scadenza **automatica** non è modificabile da qui: va
> cambiata sull'elemento di origine, altrimenti verrebbe riscritta alla
> sincronizzazione successiva. L'API risponde `400` con la spiegazione.

Anticipi ammessi per i promemoria: 90, 60, 30, 15, 7, 1, 0 giorni.

---

## Fiscale

| Metodo | Endpoint | Descrizione |
| --- | --- | --- |
| GET · POST · PATCH · DELETE | `/tax-categories` | Categorie fiscali |
| GET · POST | `/tax-years` | Raccolte annuali |
| GET | `/tax/{memberId}/{year}` | Raccolta completa con totali per categoria |
| PATCH · DELETE | `/tax-years/{id}` | Stato e note della raccolta |
| POST | `/tax-years/{id}/documents` | Aggiunge un documento alla raccolta |
| PATCH · DELETE | `/tax-documents/{id}` | Verifica, importo, note |
| GET | `/tax-export/preview/{taxYearId}` | Anteprima: inclusi, esclusi, totali |
| POST | `/tax-export` | Genera lo ZIP |
| GET | `/tax-export` | Storico degli export |
| GET · DELETE | `/tax-export/{uid}/download` | Scarica o elimina |

Il download restituisce l'header `X-Content-SHA256` con l'hash dell'archivio,
verificabile lato client.

---

## Dashboard

| Metodo | Endpoint | Descrizione |
| --- | --- | --- |
| GET | `/analytics/overview` | Tutti i dati della Home in una chiamata |
| GET | `/analytics/utilities` | Costi, consumi, anomalie, periodi mancanti |
| GET | `/analytics/documents` | Archivio: volumi, categorie, spazio occupato |
| GET | `/analytics/tax` | Stato della raccolta fiscale per anno |
| GET | `/analytics/deadlines` | Scadenze per priorità, origine e mese |

---

## Notifiche, smart home, sistema

| Metodo | Endpoint | Descrizione |
| --- | --- | --- |
| GET | `/notifications` · `/notifications/unread-count` | Centro notifiche |
| POST | `/notifications/{id}/read` · `/notifications/read-all` | Segna come lette |
| GET · PATCH | `/notifications/preferences` | Canali e anticipi predefiniti |
| POST | `/notifications/test` | Invio di prova su un canale |
| GET | `/integrations/home-assistant/status` | Diagnostica del gateway |
| GET | `/integrations/home-assistant/entities` | Entità disponibili |
| POST | `/integrations/home-assistant/refresh` | Aggiorna gli stati |
| GET | `/smart/devices` | Vista semplificata dei dispositivi smart |
| GET | `/health` | Healthcheck (pubblico) |
| GET | `/system/info` | Stato, funzioni attive, avvisi di configurazione |
| GET · POST | `/backups` | Elenco ed esecuzione dei dump |
| POST | `/backups/verify` | Verifica integrità (`?deep=true` ricalcola gli hash) |
| GET · DELETE | `/audit` | Registro di audit |
| GET · POST | `/system/jobs` · `/system/jobs/{name}/run` | Job schedulati |

---

## Errori

| Codice | Significato |
| --- | --- |
| `400` | Richiesta non valida (con spiegazione in italiano nel campo `detail`) |
| `401` | Sessione assente, scaduta o revocata |
| `403` | Permessi insufficienti per il ruolo o l'ambito |
| `404` | Risorsa inesistente o non visibile all'utente |
| `409` | Conflitto: valore duplicato o riferimento mancante |
| `422` | Validazione fallita (campo `errors` con l'elenco dei problemi) |
| `429` | Troppi tentativi di accesso: account temporaneamente bloccato |

Tutte le risposte di errore hanno la forma `{"detail": "…"}`; il `422`
aggiunge `errors` con l'elenco dei singoli problemi, già in italiano e
pronto da mostrare nella UI.
