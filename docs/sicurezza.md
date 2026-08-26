# Sicurezza e privacy

Come CiCasa protegge documenti familiari, dati fiscali e sanitari, e cosa
occorre fare per non perderli.

---

## 1. Classificazione dei dati

Ogni documento porta una **classe di dato** che ne determina cifratura e
visibilità.

| Classe | Esempi | Cifrato su disco | Chi vi accede |
| --- | --- | --- | --- |
| `public_home` | Manuali, schede tecniche | No | Tutti, ospite tecnico incluso |
| `personal` | Identità, assicurazioni, scuola | Sì | Amministratore, adulti, lettori |
| `financial` | Banche, mutui, dichiarazioni | Sì | Amministratore, adulti |
| `health` | Spese mediche, referti | Sì | Amministratore, adulti |

I manuali non vengono cifrati di proposito: non contengono dati personali e
la cifratura costerebbe CPU sul NAS senza alcun beneficio.

---

## 2. Cifratura a riposo

### Envelope encryption

```
  MASTER_ENCRYPTION_KEY  (file .env, mai nel repository)
            │
            │  HKDF-SHA256, info = "cicasa/document-encryption/v1"
            ▼
          KEK  (32 byte)
            │
            │  AES-256-GCM  ──────────────►  DEK cifrata  ──► colonna DB
            ▼
          DEK  (32 byte casuali, una per documento)
            │
            │  AES-256-GCM + nonce da 12 byte
            ▼
     contenuto cifrato  ──────────────────────────────────►  file su disco
```

Proprietà che ne derivano:

- ogni documento ha una chiave propria: compromettere un file non espone gli altri;
- due file identici producono cifrati diversi (nonce e DEK casuali);
- GCM è autenticato: un file alterato non si decifra, non restituisce spazzatura;
- nel database non finisce mai la chiave in chiaro, solo la DEK cifrata.

L'hash SHA-256 salvato si riferisce **sempre al contenuto in chiaro**: serve
alla verifica di integrità, al manifest degli export e al rilevamento dei
duplicati, e resta valido anche se il file cifrato viene riscritto.

### Campi del database

Il codice fiscale usa una chiave derivata separata
(`info = "cicasa/field-encryption/v1"`): in chiaro restano solo le ultime
quattro cifre, sufficienti a riconoscere il record senza decifrare. Ogni
consultazione del codice completo passa da un endpoint dedicato e viene
registrata nell'audit.

### Cosa la cifratura applicativa aggiunge alla cifratura del volume

La cifratura del volume NAS protegge il disco **a NAS spento**. Con il NAS
acceso il volume è montato in chiaro: chiunque acceda al file system —
un'app di terze parti, un backup mal configurato, un export automatico —
vedrebbe i documenti. La cifratura applicativa li protegge anche in quello
scenario, e li mantiene protetti dentro i backup.

Contropartite, dichiarate apertamente:

- i documenti cifrati **non sono indicizzabili** dal motore di ricerca del NAS;
- OCR e anteprime devono avvenire nel worker autorizzato, non dall'esterno;
- **perdere la chiave master significa perdere i documenti**.

---

## 3. Recovery della chiave master

> Da fare **prima** di caricare il primo documento.

1. generare la chiave: `openssl rand -hex 32`;
2. scriverla in `.env` alla voce `MASTER_ENCRYPTION_KEY`;
3. conservarne **almeno due copie offline**: un gestore di password e un
   supporto fisico (foglio in cassaforte, chiavetta cifrata);
4. annotare l'impronta mostrata in *Impostazioni → Sistema* (i primi 16
   caratteri dell'hash della chiave derivata): è pubblica e serve a
   riconoscere la chiave giusta.

### Se dopo un restore i documenti non si aprono

1. confrontare l'impronta in *Impostazioni → Sistema* con quella annotata;
2. se differisce, la chiave in `.env` **non** è quella con cui i documenti
   erano stati cifrati: ripristinare la chiave corretta e riavviare;
3. se coincide ma i file restano illeggibili, eseguire *Verifica
   approfondita*: il problema è nei file, non nella chiave;
4. se la chiave è persa: i documenti cifrati sono irrecuperabili. Restano
   leggibili i metadati (titoli, importi, date, categorie) e i documenti di
   classe `public_home`.

Non esiste una backdoor. È una proprietà voluta della cifratura, non un limite
dell'implementazione.

---

## 4. Autenticazione

| Metodo | Note |
| --- | --- |
| Email e password | Argon2id (64 MiB, 3 passate, parallelismo 2) |
| PIN rapido | Secondo fattore locale; da solo non autentica |
| Passkey (WebAuthn) | Face ID / Touch ID su Safari; richiede HTTPS |
| TOTP | Opzionale, consigliato per gli amministratori |
| Sessioni | Cookie `HttpOnly`, `Secure`, `SameSite=Lax` |

Difese implementate:

- **messaggio unico** su credenziali errate, indipendentemente dal fatto che
  l'indirizzo esista: non si può enumerare chi ha un account;
- **verifica fittizia** su email inesistente, così il tempo di risposta non
  rivela l'esistenza dell'utente;
- **blocco progressivo**: dopo `MAX_FAILED_LOGINS` tentativi l'account è
  bloccato per `LOCKOUT_MINUTES`;
- **revoca globale**: il cambio password invalida tutte le altre sessioni
  (la sessione corrente viene riemessa, così chi cambia la password non si
  disconnette da solo);
- **re-hash trasparente**: se i parametri di Argon2 cambiano, l'hash viene
  aggiornato al primo accesso riuscito.

> Il PIN non è un metodo di accesso autonomo: richiede un token di rinnovo
> già presente sul dispositivo, cioè un accesso completo effettuato prima.
> Serve a riaprire l'app velocemente, non a sostituire la password.

---

## 5. Autorizzazioni

### Ruoli

| Ruolo | Permessi | Classi di dato visibili |
| --- | --- | --- |
| Amministratore | tutti | tutte |
| Adulto | lettura, upload, modifica, export | tutte |
| Lettore | lettura | pubblico domestico, personale |
| Minore | lettura | solo pubblico domestico |
| Ospite tecnico | lettura | solo pubblico domestico |

### Permessi granulari

Oltre al ruolo si possono concedere permessi per **ambito**: casa, familiare,
categoria documentale, modulo fiscale.

La regola: *nessun grant su un tipo di ambito = nessuna restrizione
aggiuntiva*. Appena si crea il primo grant su, ad esempio, le case, l'utente
vede **solo** le case per cui ha un grant esplicito — e con esse solo le
relative bollette, scadenze e documenti.

Esempio: un familiare che deve gestire soltanto la casa al mare riceve un
grant `property / Casa Mare / [read, upload, edit]`. Da quel momento
`/properties` gli restituisce solo quella casa, e l'accesso diretto all'altra
risponde `403`.

L'area fiscale è isolata due volte: richiede accesso sia all'ambito `member`
sia all'ambito `tax` dello stesso familiare.

---

## 6. Audit

Vengono registrati: accessi riusciti e falliti, disconnessioni, caricamenti,
download, anteprime, export ZIP, modifiche e cancellazioni, cambi di permessi,
backup, verifiche di integrità, invii di notifica e consultazioni del codice
fiscale.

**Il registro non contiene mai** il contenuto dei documenti, password, PIN,
token, chiavi o testo OCR: le chiavi sensibili vengono sostituite con
`[omesso]` prima della scrittura, e i valori lunghi troncati a 200 caratteri.

La scrittura dell'audit non può mai far fallire l'operazione che la genera:
in caso di errore viene registrato nei log e l'operazione prosegue.

Retention configurabile con `LOG_RETENTION_DAYS`; la pulizia è automatica.

---

## 7. Trasporto

Caddy termina il TLS e imposta:

```
Strict-Transport-Security: max-age=31536000; includeSubDomains
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: same-origin
Permissions-Policy: camera=(self), microphone=(), geolocation=()
```

I download dei documenti viaggiano con `Cache-Control: private, no-store`:
non finiscono in cache condivise né su disco del browser.

HTTPS non è un vezzo: senza contesto sicuro iOS disattiva service worker,
`getUserMedia` e WebAuthn. Anche in LAN va usato.

---

## 8. Verifica dell'installazione

```bash
# Avvisi di configurazione (segreti non personalizzati, cookie non sicuri…)
curl -s https://localhost:8443/api/system/info | jq '.security.warnings'

# Integrità dei documenti: presenza dei file
curl -s -X POST https://localhost:8443/api/backups/verify | jq '.healthy'

# Verifica approfondita: ricalcolo dell'hash di ogni file in chiaro
curl -s -X POST 'https://localhost:8443/api/backups/verify?deep=true' | jq
```

Gli stessi controlli sono disponibili da *Impostazioni → Sistema e backup*.

---

## 9. Limiti noti

- **Le Web Push non sono implementate.** Richiedono chiavi VAPID e, su iOS,
  la PWA installata con permesso concesso. In-app, email e Telegram coprono
  il caso d'uso; il canale è dichiarato non disponibile invece di fallire in
  silenzio.
- **L'OCR è opzionale e disattivo per impostazione predefinita.** Su NAS
  entry-level appesantirebbe l'uso quotidiano.
- **Le sfide WebAuthn stanno in memoria del processo API.** Con più repliche
  dell'API servirebbe uno store condiviso; per un'installazione domestica a
  processo singolo è corretto e non lascia residui crittografici nel database.
- **Non c'è protezione CSRF basata su token.** I cookie sono `SameSite=Lax` e
  l'API non accetta form cross-origin; per un'app in LAN è adeguato, ma se
  l'app venisse esposta su Internet andrebbe aggiunta.
