# ALA HSE — Sistema di Gestione HSE
**Ala S.p.A. Fabbrica Arredamenti — San Marino**

## Cosa contiene
- Anagrafica personale dipendenti
- Gestione Formazione con scadenze
- DPI — assegnazioni e scadenze
- Macchinari e Manutenzioni
- Visite Mediche con scadenze
- Segnalazioni / Non Conformità / Audit
- Dashboard con grafici e analisi
- Chat interna con allegati

---

## DEPLOY SU RAILWAY (gratuito, ~5 minuti)

### 1. Crea account Railway
Vai su https://railway.app → Sign up con GitHub

### 2. Carica il progetto
**Opzione A — GitHub (consigliato):**
1. Crea un repository GitHub e carica tutti questi file
2. Su Railway: New Project → Deploy from GitHub repo → seleziona il repo
3. Railway parte automaticamente

**Opzione B — Upload diretto:**
1. Installa Railway CLI: `npm install -g @railway/cli`
2. Nella cartella del progetto: `railway login` poi `railway up`

### 3. Variabili d'ambiente
Su Railway → il tuo progetto → Variables, aggiungi:
```
SECRET_KEY=qualcosa-di-segreto-lungo-e-casuale-2024
```

### 4. Accesso
Dopo il deploy Railway ti dà un URL tipo `ala-hse.up.railway.app`

**Credenziali iniziali:**
- Username: `admin`
- Password: `AlaHSE2024!`

⚠️ **CAMBIA LA PASSWORD SUBITO** dopo il primo accesso!

---

## TEST IN LOCALE (opzionale)

```bash
pip install -r requirements.txt
python app.py
```
Poi apri http://localhost:5000

---

## STRUTTURA PROGETTO
```
ala-hse/
├── app.py              # Backend Flask + API + WebSocket
├── requirements.txt    # Dipendenze Python
├── Procfile           # Comando avvio per Railway
├── railway.toml       # Configurazione Railway
├── templates/
│   ├── login.html     # Pagina di accesso
│   └── index.html     # Applicazione principale
└── static/
    └── uploads/       # File allegati (creata automaticamente)
```

---

## RUOLI UTENTI
- **admin** — accesso completo + gestione utenti
- **rqhse** — accesso completo a tutte le sezioni HSE
- **operatore** — accesso in lettura + inserimento segnalazioni

## NOTE TECNICHE
- Database: SQLite (file locale, persiste tra restart)
- Per dati critici in produzione: aggiungere PostgreSQL da Railway Add-ons
- Backup: scarica periodicamente il file `instance/ala_hse.db`
