# Architettura

Scelte tecniche, modello dati e funzionamento interno dei moduli.

---

## 1. Principi

| Principio | Come è stato applicato |
| --- | --- |
| Self-hosted | Nessuna chiamata verso l'esterno obbligatoria; nessuna telemetria. |
| Container-first | Tutto in Docker Compose, configurazione dichiarativa. |
| NAS-ready | Dati fuori dai container, percorsi da `.env`, immagini multi-arch. |
| Mobile-first | Tab bar, bersagli tattili da 44 px, safe area, scatto da fotocamera. |
| Privacy-first | Cifratura applicativa, permessi granulari, audit senza dati sensibili. |
| Modularità | Moduli indipendenti, integrati da un unico scadenziario. |

---

## 2. Struttura del repository

```
cicasa/
├── docker-compose.yml        # stack completo, nessun percorso assoluto
├── .env.example              # ogni parametro configurabile
├── caddy/Caddyfile           # HTTPS e reverse proxy
├── scripts/                  # backup.sh, restore.sh
├── backend/
│   ├── app/
│   │   ├── core/             # config, sicurezza, crypto, logging
│   │   ├── db/               # sessione, bootstrap, attesa del database
│   │   ├── models/           # 28 tabelle SQLAlchemy
│   │   ├── schemas/          # validazione Pydantic
│   │   ├── services/         # logica applicativa
│   │   ├── api/routers/      # 131 endpoint REST
│   │   └── workers/          # job schedulati
│   ├── alembic/versions/     # migrazioni
│   └── tests/                # 100 test
└── frontend/
    ├── public/               # manifest PWA, service worker, icone
    └── src/
        ├── components/       # shell, primitive UI, modali
        ├── pages/            # una per sezione
        ├── hooks/            # autenticazione, notifiche, tema grafici
        └── lib/              # client API, formattazione, tema
```

---

## 3. Modello dati

```
User ──┬── FamilyMember ──┬── Document ──┬── FileBlob
       │                  │              ├── DocumentCategory (albero)
       │                  │              ├── Tag (molti-a-molti)
       │                  │              └── DocumentVersion
       │                  ├── TaxYear ───┬── TaxDocument ── TaxCategory
       │                  │              └── ExportJob
       │                  └── Deadline
       ├── AccessGrant           (permessi per ambito)
       ├── WebAuthnCredential    (passkey)
       └── NotificationPreference ── Notification ── Deadline

Property ──┬── UtilityContract ── UtilityBill
           ├── CondoItem
           ├── DeviceAsset ──┬── DeviceDocument
           │                 ├── MaintenanceRecord
           │                 └── SmartIntegration
           ├── PropertyOccupant ── FamilyMember
           └── Document

AuditLog        (traccia delle azioni)
SystemJobRun    (esito dei job schedulati)
```

### Scelte da segnalare

**`FileBlob` separato da `Document`.** Un blob è il contenuto binario, un
documento sono i metadati. La separazione permette il versioning (un
documento, più blob nel tempo) e la cancellazione sicura: il file sparisce
dal disco solo quando nessun documento e nessuna versione lo referenzia più.

**Percorsi sempre relativi.** Nel database non c'è mai un percorso assoluto:
solo `2026/03/<uid>_bolletta.pdf`, risolto rispetto a `DOCUMENTS_DIR`.
È questo che rende la migrazione Mac → NAS una copia di cartelle senza
alcuna migrazione del database.

**Percorso materializzato nelle categorie.** `DocumentCategory.path`
(`famiglia/identità/andrea`) rende il filtro ricorsivo una `LIKE` invece di
una query ricorsiva, e dà il breadcrumb gratis. Il costo è ricalcolare il
sottoalbero su rinomina o spostamento, operazioni rare.

**Nessun tipo specifico di PostgreSQL.** Solo tipi portabili (`JSON` invece
di `JSONB`, niente `ARRAY`): la suite di test gira su SQLite in memoria,
veloce e senza servizi esterni, e le stesse migrazioni valgono per entrambi.

---

## 4. Lo scadenziario

È il pezzo che tiene insieme l'applicazione. Ogni modulo dichiara le proprie
scadenze e il motore le crea, aggiorna o rimuove in modo **idempotente**.

```python
upsert_auto_deadline(
    db,
    source_type=DeadlineSource.UTILITY,   # da quale modulo
    source_id=bill.id,                    # quale record
    source_key="main",                    # quale scadenza di quel record
    title=f"Pagamento bolletta {label}",
    due_date=bill.due_date,
    obsolete=bill.payment_status == PaymentStatus.PAID,  # pagata → sparisce
)
```

Il vincolo di unicità su `(source_type, source_id, source_key)` garantisce
che risincronizzare non generi duplicati. `source_key` distingue più scadenze
generate dallo stesso record: un dispositivo produce `warranty` e
`warranty_extended`, una voce condominiale produce `payment` e `assembly`.

| Origine | Scadenza generata | Sparisce quando |
| --- | --- | --- |
| Bolletta | Pagamento | risulta pagata |
| Contratto utenza | Rinnovo | contratto chiuso |
| Rata condominiale | Pagamento | risulta pagata |
| Assemblea | Evento in calendario | data rimossa |
| Dispositivo | Garanzia ed estensione | dismesso o data rimossa |
| Manutenzione | Intervento programmato | eseguito |
| Documento | Scadenza (identità, polizza…) | data rimossa |
| Raccolta fiscale | Consegna al commercialista | inviata o archiviata |

Due regole di rispetto per l'utente:

- **la decisione dell'utente prevale**: se una scadenza automatica è stata
  completata o annullata a mano, una nuova sincronizzazione non ne riapre la
  data;
- **le automatiche non si cancellano, si annullano**: cancellarle le farebbe
  tornare alla sincronizzazione successiva. Priorità, assegnatario e
  promemoria restano modificabili; la data si cambia dall'elemento di origine.

### Severità calcolata

La priorità memorizzata è un valore di partenza; quella mostrata si alza da
sola: `urgent` entro 7 giorni o se superata, `warning` entro 30, altrimenti
resta quella impostata. Una scadenza non passa inosservata solo perché era
stata creata come «informativa» sei mesi prima.

### Ricorrenze

Completare una scadenza ricorrente genera l'occorrenza successiva. La nuova
occorrenza è **manuale**, non automatica: eredita i dati ma non l'origine,
che altrimenti violerebbe il vincolo di unicità.

---

## 5. Export per il commercialista

```
Dichiarazione_2026_Andrea_Goldoni_a1b2c3d4.zip
├── 00_README_Riepilogo.txt          totali per categoria, in italiano
├── 01_CU_Redditi_Lavoro/
│   └── 2026-03-01_CU_2026.pdf       prefisso data = ordine naturale
├── 02_Spese_Mediche/
│   └── 2026-04-10_fattura.pdf
├── 04_Mutuo_Interessi/
└── manifest_documenti.csv           nome, categoria, data, importo, SHA-256
```

Garanzie:

- **gli originali non vengono toccati**: si legge e si copia, mai si sposta;
- **scrittura atomica**: lo ZIP nasce come `.part` e viene rinominato solo a
  generazione completata — un export interrotto non è mai scaricabile;
- **hash verificabili**: il manifest riporta l'hash del contenuto in chiaro
  di ogni documento, e l'header `X-Content-SHA256` quello dell'intero ZIP;
- **nomi disambiguati**: due file omonimi nella stessa cartella diventano
  `nome.pdf` e `nome_2.pdf`;
- **CSV con BOM UTF-8**: Excel in italiano apre il file con gli accenti
  corretti, senza passare dalla procedura di importazione;
- **tracciabilità**: ogni export è un record con hash, dimensione, conteggi e
  data di scadenza; gli export scaduti vengono ripuliti dallo scheduler.

I documenti marcati `escluso` o `duplicato` restano fuori. Se una categoria
era presente ma tutti i suoi documenti sono stati esclusi, la cartella resta
con un segnaposto: il commercialista vede che la voce è stata considerata e
volutamente svuotata, non dimenticata.

---

## 6. Job asincroni

Girano nel servizio `worker` con APScheduler.

| Job | Quando | Cosa fa |
| --- | --- | --- |
| `reminders` | `REMINDER_JOB_TIME` | Genera e recapita i promemoria dovuti |
| `backup` | `BACKUP_JOB_TIME` | Dump PostgreSQL e rotazione |
| `integrity` | 04:30 | Verifica la presenza dei file |
| `cleanup` | 05:00 | Export scaduti, audit oltre retention, anteprime orfane |
| `previews` | ogni ora | Genera le anteprime mancanti, a lotti |
| `smart_refresh` | ogni 10 min | Aggiorna gli stati da Home Assistant |

Tutti sono eseguibili anche a mano da *Impostazioni → Sistema*, e ogni
esecuzione lascia un record in `SystemJobRun` con esito e messaggio.

**Perché APScheduler e non Celery.** Celery richiederebbe Redis più almeno un
processo worker: due servizi in più da mantenere su un NAS domestico, per un
carico che consiste in una manciata di job giornalieri. APScheduler in un
processo dedicato ottiene lo stesso risultato con una dipendenza. Redis resta
agganciabile se il carico dovesse crescere.

---

## 7. Frontend

**Perché React Query.** Le pagine sono quasi tutte «leggi dal server e
mostra». React Query dà cache, deduplica e invalidazione senza scrivere uno
store globale a mano; le mutazioni invalidano le chiavi coinvolte e la UI si
riallinea da sola (segnare pagata una bolletta aggiorna insieme elenco,
scadenze e cruscotto).

**Perché una sola chiamata per la Home.** L'obiettivo del PRD è caricare il
cruscotto in meno di due secondi in LAN. `/analytics/overview` restituisce
scadenze, costi, documenti recenti e stato fiscale in un unico round-trip,
evitando la cascata di richieste che su Wi-Fi domestico costerebbe secondi.

**Perché il caricamento differito.** Solo la Home è nel bundle iniziale
(~85 kB gzip con React e React Query). Le altre pagine arrivano su richiesta,
e i grafici (108 kB gzip) solo aprendo la Dashboard.

**Sessione in cookie `HttpOnly`.** Nessun token in `localStorage`, dove
sarebbe leggibile da qualunque script.

### Grafici

La palette categoriale è stata validata su banda di luminosità, soglia di
croma, separazione per daltonismo (ΔE ≥ 8 fra coppie adiacenti) e contrasto,
in tema chiaro e scuro. Regole applicate: colori assegnati in ordine fisso
e mai riciclati (oltre l'ottava serie si raggruppa in «Altro»); mai due assi
verticali; legenda sempre presente con due o più serie; vista tabellare
disponibile accanto a ogni grafico, che è anche il «rilievo» richiesto dai
tre slot che in tema chiaro restano sotto il rapporto 3:1.

---

## 8. Cosa è stato lasciato fuori, e perché

| Non implementato | Motivo |
| --- | --- |
| Web Push | Richiede chiavi VAPID e PWA installata; in-app, email e Telegram coprono il caso d'uso |
| OCR attivo di serie | Appesantisce i NAS entry-level; il gancio c'è, va abilitato |
| Controllo dispositivi smart | Fase 3 del PRD; l'integrazione è oggi in sola lettura |
| Import da email o cartelle monitorate | Fase 3 |
| Modalità offline con scrittura | Richiede risoluzione dei conflitti; la shell è già offline |
