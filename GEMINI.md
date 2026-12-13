# GEMINI.MD — Guida Completa alla Replica della Trading Dashboard

> **Scopo**: Questo file contiene TUTTO il codice necessario per replicare esattamente la Trading Dashboard.
> L'agente deve creare ogni file nel percorso indicato e incollare il contenuto verbatim.
> NON improvvisare: il codice è stato testato e funziona — copialo esattamente.

---

## ⚡ SETUP RAPIDO — COSA FARE PRIMA DI TUTTO

1. **I file modello** devono già essere presenti nella cartella `TESI DATI PULITI/Dataset/`
   (generati dal Jupyter notebook della tesi o ricevuti come copia).
   Se non li hai, devi prima eseguire il notebook di training completo.

2. **Aggiorna `DRIVE_BASE_PATH` nel file `.env`** con il percorso ASSOLUTO alla tua
   cartella `TESI DATI PULITI/Dataset/`. Esempio:
   ```
   DRIVE_BASE_PATH=C:\Users\TUONOME\Desktop\tesi_trading_dashboard\TESI DATI PULITI\Dataset
   ```
   oppure su Mac/Linux:
   ```
   DRIVE_BASE_PATH=/home/user/tesi/TESI DATI PULITI/Dataset
   ```

3. **Il file `cacert_windows.pem`** nel codice di `main.py` è specifico per proxy aziendali (EY).
   Se NON sei dietro un proxy corporate, puoi ignorarlo — il codice controlla `if _cert_file.exists()`
   e salta silenziosamente se non lo trova. Non causa errori.

4. **La chiave EODHD** (`EODHD_API_KEY` nel `.env`) serve per dati macro (Treasury 2Y, CPI, Sentiment).
   Puoi creare la tua gratis su https://eodhd.com (20 chiamate/giorno gratis) oppure
   lasciare quella presente (condivisa dall'autore). Senza chiave, i dati macro non si aggiornano
   ma la dashboard funziona comunque con i dati già presenti nel database.

---

## 🚨 REGOLE CRITICHE

1. **NON modificare MAI i file in "TESI DATI PULITI"** — sono read-only, contengono mesi di training su Bloomberg
2. **NON riaddestrare alcun modello** — il sistema usa solo modelli pre-addestrati per inferenza
3. **L'ordine delle feature LightGBM è sacro** — deve essere identico al training (174 colonne)
4. **Il lag +1 sulle feature ML è NON NEGOZIABILE** — anti look-ahead bias
5. **I parametri default NON vanno mai cambiati nel codice** — sono quelli della tesi
6. **Database SQLite locale** — niente PostgreSQL, MySQL o cloud
7. **Il Crisis State richiede 2 venerdì consecutivi** — filtro anti-whipsaw bidirezionale
8. **Sigmoid Decay NON si applica mai al Crisis Basket**

---

## 📋 PREREQUISITI

### Software necessario:
- **Python 3.11+** con pip
- **Node.js 20+** con npm
- **Angular CLI 21+** (`npm install -g @angular/cli`)

### File modelli su Drive (READ-ONLY):
L'agente deve avere accesso alla cartella con:
- `LGB_FINAL_MODEL` — classificatore LightGBM finale
- `HMM_MODEL.pkl` — modello HMM per regime detection
- `HRP_WEIGHTS.parquet` — pesi HRP storici
- `SIGMOID_DECAY.parquet` — decay storico
- `INFERENZE_FULL_DATASET_O2TFM.parquet` — inferenze storiche TimesFM
- `DATASET_INFERENCE_READY.parquet` — ordine feature di riferimento
- `HMM_REGIMES.parquet` — regimi pre-calcolati
- `BEST_PARAMS_LGB.json` — iperparametri LightGBM
- `TRIPLE_BARRIER_LABELS_OPTIMAL.parquet` — labels per ricostruzione modello

### TimesFM (segnale operativo):
Per avere il segnale TimesFM REALE (non il proxy OLS) sul PC del cliente:
1. Installare `timesfm>=1.2.0` e `torch>=2.1.0`
2. Scaricare il checkpoint da HuggingFace: `google/timesfm-2.0-200m-pytorch`
3. Salvarlo in `~/.cache/timesfm/google--timesfm-2.0-200m-pytorch`
4. Chiamare `POST /api/inference/recompute` per ricalcolare i dati OLS con TimesFM reale
5. NOTA: Dietro proxy aziendale (es. EY), HuggingFace è bloccato. Scaricare da rete esterna.

Se TimesFM non è disponibile, il sistema usa un **proxy OLS** (trend lineare dei residui).
L'endpoint `/api/inference/recompute` ritenta con TimesFM reale quando il checkpoint è presente.

---

## 🏗️ ARCHITETTURA

```
trading_dashboard/
├── .env                          # Configurazione (path Drive, porte, API key)
├── backend/                      # FastAPI + SQLAlchemy + SQLite
│   ├── main.py                   # Entry point (uvicorn)
│   ├── config.py                 # Parametri globali + path
│   ├── requirements.txt          # Dipendenze Python
│   ├── database/
│   │   ├── __init__.py
│   │   ├── connection.py         # SQLAlchemy engine
│   │   └── models.py             # ORM models (5 tabelle)
│   └── modules/
│       ├── __init__.py
│       ├── market_data/          # Prezzi YFinance
│       │   ├── __init__.py
│       │   ├── controller.py     # GET /api/market/snapshot
│       │   └── service.py        # download YFinance, cache, snapshot
│       ├── backtest/             # Engine backtest completo
│       │   ├── __init__.py
│       │   ├── controller.py     # GET/POST /api/backtest
│       │   ├── schemas.py        # Pydantic DTOs
│       │   └── service.py        # 5-layer backtest engine
│       ├── hmm/                  # Regime detection
│       │   ├── __init__.py
│       │   ├── controller.py     # GET /api/hmm/current
│       │   └── service.py        # HMM + anti-whipsaw
│       ├── inference/            # TimesFM + Chronos
│       │   ├── __init__.py
│       │   ├── controller.py     # GET/POST /api/inference
│       │   └── service.py        # OLS proxy + real FM
│       ├── signals/              # Segnale settimanale
│       │   ├── __init__.py
│       │   ├── controller.py     # GET /api/signals/weekly
│       │   └── service.py        # Assemblaggio segnale
│       ├── analytics/            # Tutti i pannelli analitici
│       │   ├── __init__.py
│       │   ├── controller.py     # 9 endpoint GET /api/analytics/*
│       │   └── service.py        # Calcoli analitici
│       ├── features/             # Feature engineering (192 features)
│       │   ├── __init__.py
│       │   └── service.py        # ratio + macro + vol + spread + CSM + breadth
│       ├── meta_labeler/         # LightGBM bet quality
│       │   ├── __init__.py
│       │   └── service.py        # Classificatore + fallback
│       ├── hrp/                  # Hierarchical Risk Parity
│       │   ├── __init__.py
│       │   └── service.py        # De Prado HRP + blending
│       ├── eodhd/                # Dati macro esterni
│       │   ├── __init__.py
│       │   └── service.py        # Treasury 2Y, CPI, Sentiment, MOVE proxy
│       └── scheduler/            # APScheduler
│           ├── __init__.py
│           └── service.py        # 2min refresh + Friday pipeline
└── frontend/                     # Angular 21 standalone
    ├── package.json
    ├── angular.json
    ├── tsconfig.json
    ├── tsconfig.app.json
    └── src/
        ├── index.html
        ├── main.ts
        ├── styles.scss           # Palette Bloomberg dark/light
        ├── environments/
        │   └── environment.ts
        └── app/
            ├── app.component.ts
            ├── app.config.ts
            ├── app.routes.ts
            ├── core/
            │   ├── models/       # analytics.model.ts, backtest.model.ts, market.model.ts
            │   ├── services/     # api, market, backtest, analytics, export, theme, toast
            │   └── utils/        # chart-colors.ts, resilient.ts
            ├── pages/
            │   └── dashboard/    # dashboard.component.ts/html/scss
            └── shared/
                ├── components/   # 17 componenti standalone
                │   ├── allocation-treemap/
                │   ├── chronos-bands/
                │   ├── correlation-heatmap/
                │   ├── countdown/
                │   ├── decay-chart/
                │   ├── drawdown-gauge/
                │   ├── equity-chart/
                │   ├── etf-glossary/
                │   ├── etf-performance/
                │   ├── info-tooltip/
                │   ├── operational-status/
                │   ├── param-sidebar/
                │   ├── regime-stats/
                │   ├── signal-blotter/
                │   ├── toast-container/
                │   ├── top-table/
                │   ├── weekly-decomposition/
                │   └── yearly-breakdown/
                └── directives/
                    └── count-up.directive.ts
```

---

## 🔌 API ENDPOINTS

| Metodo | Endpoint | Descrizione |
|--------|----------|-------------|
| GET | `/api/health` | Health check |
| GET | `/api/market/snapshot` | Prezzi real-time + indici |
| GET | `/api/backtest/default?start_date=` | Backtest parametri tesi |
| POST | `/api/backtest/compute?start_date=` | Backtest parametri custom |
| GET | `/api/hmm/current` | Regime HMM corrente |
| GET | `/api/inference/latest` | Ultime inferenze FM |
| POST | `/api/inference/update` | Avvia ricalcolo FM |
| POST | `/api/inference/recompute` | Ricalcola con TimesFM reale |
| GET | `/api/signals/weekly?friday=&threshold=` | Segnali settimanali |
| GET | `/api/signals/weekly/csv` | Export CSV segnali |
| GET | `/api/analytics/decay-history` | Storico sigmoid decay |
| GET | `/api/analytics/correlation-heatmap?window=&ordering=` | Matrice correlazioni |
| GET | `/api/analytics/drawdown` | Drawdown storico |
| GET | `/api/analytics/chronos-bands?friday=` | Bande Chronos |
| GET | `/api/analytics/yearly-breakdown` | Performance anno per anno |
| GET | `/api/analytics/operational-status` | Status operativo header |
| GET | `/api/analytics/etf-performance?start_date=` | Performance per ETF |
| GET | `/api/analytics/regime-stats?start_date=` | Statistiche per regime |
| GET | `/api/analytics/weekly-decomposition` | Decomposizione rendimento |

---


## 📖 CONTESTO DEL PROGETTO (da CLAUDE.md)

# Protocollo di Sicurezza Immutabile

1. **L'AI non deve MAI sovrascrivere, modificare o eliminare file all'interno della sottocartella "TESI DATI PULITI".**
2. **L'AI può solo LEGGERE i dati dal Drive per l'inferenza e il caricamento dei modelli.**
3. **Ogni proposta di modifica ai file locali (.py, .env, ecc.) deve essere preceduta da una spiegazione dettagliata del perché la modifica è necessaria.**


Questo file deve essere considerato una direttiva prioritaria e perenne.


# CONTEXT.md — Trading Dashboard: Finalità, Architettura e Istruzioni per l'Agente

## 1. Contesto del Progetto

Questo progetto è la componente operativa di una tesi magistrale in finanza 
quantitativa. Il sistema implementa un algoritmo di trading algoritmico 
settimanale su un universo di 30 ETF americani, sviluppato e addestrato su 
dati Bloomberg 2004-2025.

L'interfaccia che stai costruendo NON addestra nessun modello. 
Il suo unico scopo è:
1. Caricare i modelli già addestrati dal Google Drive (read-only)
2. Scaricare dati di mercato aggiornati da Yahoo Finance
3. Applicare i modelli sui nuovi dati settimanali
4. Visualizzare i risultati in una dashboard professionale

---

## 2. Logica Operativa dell'Algoritmo

L'algoritmo opera ESCLUSIVAMENTE il venerdì (giorno di chiusura settimanale 
del NYSE). Durante la settimana i prezzi cambiano ma il segnale algoritmico 
rimane congelato all'ultimo venerdì elaborato.

Il sistema si compone di 5 layer in sequenza:

Layer 1 — Segnale direzionale (TimesFM):
  Per ogni venerdì e per ognuno dei 20 ratio di forza relativa, TimesFM 
  confronta la sua previsione a 5 giorni (TFM_t5) con il valore corrente 
  del ratio. Se TFM_t5 > ratio_corrente si va long sul numeratore, 
  altrimenti sul denominatore.

Layer 2 — Filtro qualità (LightGBM):
  LightGBM calcola la Bet_Quality (probabilità 0-1). Il trade viene 
  eseguito solo se Bet_Quality > soglia (default 0.50). LightGBM NON 
  prevede il mercato: valuta se le condizioni contestuali supportano 
  l'esecuzione del segnale di TimesFM.

Layer 3 — Regime detection (HMM):
  Il modello HMM classifica ogni venerdì in uno di 5 stati (0-4).
  Se lo stato è 4 (Crisis State), il portafoglio viene allocato 
  interamente sul Crisis Basket difensivo (SH 5%, PSQ 5%, RWM 5%, 
  VIXY 5%, liquidità 80%) e il trading normale viene sospeso.
  Il Crisis State richiede 2 venerdì consecutivi per essere confermato 
  (filtro anti-whipsaw).

Layer 4 — Position sizing (HRP):
  I pesi del portafoglio vengono calcolati con Hierarchical Risk Parity 
  su finestra rolling di 52 settimane, con cap al 15% per asset e 
  blending con equal weight (alpha = 0.50 default).
  Formula: w_final = alpha * w_HRP + (1-alpha) * (1/26)

Layer 5 — Risk management (Sigmoid Decay):
  Un moltiplicatore sigmoidale riduce l'esposizione totale quando la 
  correlazione media degli asset supera la soglia C=0.50.
  Formula: Decay = 1 / (1 + exp(k * (C_media - C_soglia)))
  Il Decay NON si applica al Crisis Basket.

---

## 3. Modelli Pre-addestrati (READ-ONLY da Drive)

Percorso base Drive:
G:\.shortcut-targets-by-id\1DjzXaEiatuOGLHMBiy0WZqjXOCg3lMpR\TESI DATI PULITI

File da caricare (solo lettura, mai modificare):
- LGB_FINAL_MODEL        → classificatore LightGBM finale
- HMM_MODEL.pkl          → modello HMM per regime detection
- HRP_WEIGHTS.parquet    → pesi HRP storici (riferimento)
- SIGMOID_DECAY.parquet  → decay storico (riferimento)
- INFERENZE_FULL_DATASET_O2TFM.parquet → inferenze storiche FM
- DATASET_INFERENCE_READY.parquet      → dataset di riferimento
                                         (serve per l'ordine 
                                         esatto delle feature)

ATTENZIONE: questi file non devono mai essere sovrascritti, 
modificati o eliminati. Sono l'output di mesi di addestramento 
su dati Bloomberg e non sono riproducibili senza accesso 
ai terminali Bloomberg universitari.

---

## 4. Fonte Dati in Produzione

I dati storici di training provengono da Bloomberg (non accessibile 
in produzione). Per la dashboard live si usa Yahoo Finance come 
proxy feed, con le seguenti precisazioni:

Mapping ticker YFinance:
- ETF standard (SPY, QQQ, TLT, ecc.): ticker diretto
- VIX: "^VIX"
- Dollar Index DXY: "DX-Y.NYB"
- Oro futures: "GC=F"
- Argento futures: "SI=F"
- Treasury 10Y yield: "^TNX"
- Treasury 3M: "^IRX"
- Treasury 2Y: non disponibile direttamente, usare FRED API
  series "DGS2" (chiave gratuita su fred.stlouisfed.org)
- CPI YoY: FRED series "CPIAUCSL" (calcolare pct_change(12)*100)
- Consumer Sentiment: FRED series "UMCSENT"

Scaricare SEMPRE con auto_adjust=True per avere prezzi adjusted 
coerenti con i dati Bloomberg usati nel training.

Proxy spread bid-ask (non disponibile su YFinance):
Usare (High - Low) / Close come proxy dello spread giornaliero.
Questa è un'approssimazione documentata e accettata.

NOTA OPERATIVA da mostrare nell'interfaccia:
"Dati di mercato: Yahoo Finance (proxy Bloomberg). 
Il sistema è stato addestrato su dati Bloomberg. 
Piccole discrepanze nei prezzi adjusted sono attese."

---

## 5. Universo Investibile

ETF tradabili (26, usati da HRP e backtest):
SPY, QQQ, IWM, MDY, DIA, EFA, EEM,
XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY,
IYR, VNQ, SOXX, TLT, IEF, SHY, LQD,
SH, PSQ, RWM, VIXY, UUP, GLD, SLV

I 20 ratio di forza relativa (numeratore / denominatore):
R01: SPY/TLT    R02: GLD/TLT    R03: GLD/SPY    R04: UUP/FXE
R05: LQD/IEF    R06: TLT/SHY    R07: XLF/XLU    R08: QQQ/SPY
R09: IWM/SPY    R10: MDY/SPY    R11: DIA/QQQ    R12: XLY/XLP
R13: XLK/XLE    R14: XLV/SPY    R15: XLI/SPY    R16: XLE/XLB
R17: EEM/EFA    R18: GLD/SLV    R19: SOXX/SPY   R20: VNQ/IEF

Crisis Basket (attivo solo in Crisis State):
SH: 5%, PSQ: 5%, RWM: 5%, VIXY: 5%, liquidità: 80%

---

## 6. Parametri di Sistema (default, modificabili dalla sidebar)

| Parametro       | Default | Range sidebar   | Descrizione                        |
|-----------------|---------|-----------------|------------------------------------|
| bet_quality     | 0.50    | 0.40 - 0.65     | Soglia ammissione trade            |
| hrp_alpha       | 0.50    | 0.00 - 1.00     | Blending HRP vs Equal Weight       |
| k_sigmoid       | 10.0    | 1.0  - 20.0     | Steepness Sigmoid Decay            |
| c_soglia        | 0.50    | 0.30 - 0.70     | Soglia correlazione per Decay      |
| k_up            | 1.25    | 0.50 - 3.00     | Moltiplicatore Take Profit         |
| k_down          | 1.50    | 0.50 - 3.00     | Moltiplicatore Stop Loss           |

I parametri default sono quelli ottimizzati nella tesi e non 
devono essere cambiati nel codice. La sidebar li rende 
modificabili solo per visualizzare scenari alternativi.

---

## 7. Struttura delle Cartelle da Costruire

trading_dashboard/
├── backend/
│   ├── main.py                    # FastAPI entry point, avvio con uvicorn
│   ├── config.py                  # Tutti i parametri globali e path Drive
│   ├── database/
│   │   ├── connection.py          # SQLAlchemy engine SQLite
│   │   └── models.py              # ORM: PriceCache, InferenceCache,
│   │                              #   BacktestResult, SystemParams, Metadata
│   ├── modules/
│   │   ├── market_data/           # Prezzi real-time YFinance
│   │   │   ├── controller.py      # GET /api/market/snapshot
│   │   │   ├── service.py         # download YFinance, calcolo performance
│   │   │   └── schemas.py         # Pydantic: MarketSnapshotDTO
│   │   ├── features/              # Feature engineering
│   │   │   ├── controller.py      # (interno, non espone route pubbliche)
│   │   │   ├── service.py         # compute_log_ratios, compute_ml_features
│   │   │   └── schemas.py
│   │   ├── inference/             # TimesFM + Chronos
│   │   │   ├── controller.py      # GET /api/inference/latest
│   │   │   │                      # POST /api/inference/update
│   │   │   ├── service.py         # OLS Residuals TFM, Chronos baseline
│   │   │   └── schemas.py         # Pydantic: InferenceResponseDTO
│   │   ├── hmm/                   # Regime detection
│   │   │   ├── controller.py      # GET /api/hmm/current
│   │   │   ├── service.py         # load HMM_MODEL.pkl, predict regime
│   │   │   └── schemas.py         # Pydantic: RegimeStatusDTO
│   │   ├── backtest/              # Backtest engine
│   │   │   ├── controller.py      # GET /api/backtest/default
│   │   │   │                      # POST /api/backtest/compute
│   │   │   ├── service.py         # logica backtest completa L4
│   │   │   └── schemas.py         # Pydantic: BacktestResponseDTO
│   │   └── scheduler/
│   │       └── service.py         # APScheduler:
│   │                              #   - ogni 2 min: refresh prezzi
│   │                              #   - venerdì 16:05 ET: backtest + FM
│   └── requirements.txt
├── frontend/
│   ├── angular.json
│   ├── package.json               # Angular 21.1.0 + ngx-echarts + ECharts
│   └── src/
│       ├── app/
│       │   ├── app.config.ts      # provideRouter, provideHttpClient,
│       │   │                      #   provideEcharts
│       │   ├── app.routes.ts      # route unica: '' -> DashboardComponent
│       │   ├── core/
│       │   │   ├── services/
│       │   │   │   ├── api.service.ts        # HTTP client base
│       │   │   │   ├── market.service.ts     # stream snapshot ogni 2 min
│       │   │   │   └── backtest.service.ts   # getDefault, compute, regime
│       │   │   └── models/
│       │   │       ├── market.model.ts       # MarketSnapshot, AssetPrice
│       │   │       └── backtest.model.ts     # BacktestParams, BacktestResponse
│       │   ├── pages/
│       │   │   └── dashboard/
│       │   │       ├── dashboard.component.ts    # orchestratore principale
│       │   │       ├── dashboard.component.html  # layout griglia
│       │   │       └── dashboard.component.scss  # tema dark #0e1117
│       │   └── shared/components/
│       │       ├── top-table/         # tabella indici + ETF real-time
│       │       ├── equity-chart/      # ECharts: 3 linee + aree crisis
│       │       ├── param-sidebar/     # slider parametri + metriche custom
│       │       └── countdown/         # countdown venerdì 16:00 ET
│       └── environments/
│           └── environment.ts         # apiUrl, priceRefreshMs: 120000
├── .env                               # path Drive, porte, chiave FRED
└── CONTEXT.md                         # questo file

---

## 8. Comportamento dello Scheduler

Il backend usa APScheduler con due job:

Job 1 — Refresh prezzi (ogni 2 minuti):
  Scarica gli ultimi prezzi da YFinance per tutti i ticker.
  Aggiorna la tabella PriceCache nel database SQLite.
  Attivo tutti i giorni (non solo nei giorni di mercato aperto,
  così il frontend mostra sempre dati freschi).

Job 2 — Aggiornamento settimanale (venerdì 16:05 ET):
  Eseguito 5 minuti dopo la chiusura del NYSE.
  Step 1: aggiorna prezzi finali della settimana
  Step 2: ricalcola il backtest con parametri default
  Step 3: avvia in background le inferenze TimesFM + Chronos
          (richiede 5-15 minuti su CPU, non blocca il server)
  Questo è l'UNICO momento in cui la equity curve si aggiorna
  con un nuovo punto settimanale.

---

## 9. Layout della Dashboard

La dashboard ha un'unica pagina con questo layout:

┌─────────────────────────────────────────┬─────────────────┐
│  HEADER: titolo + nota YFinance         │  COUNTDOWN      │
│  (NYSE chiude venerdì 16:00 ET)         │  prossimo venerdì│
├─────────────────────────────────────────┴─────────────────┤
│  TABELLA INDICI PRINCIPALI   │  TABELLA ETF UNIVERSO      │
│  (SPY, QQQ, IWM, TLT, GLD,  │  (30 ETF con prezzo,       │
│   VIX con 1D% e YTD 2026%)  │   1D% e YTD 2026%)         │
├──────────────────────────────────────────┬────────────────┤
│  EQUITY CURVE (ECharts)                  │ REGIME HMM     │
│  3 linee sovrapposte:                    │ (badge colorato│
│  - verde: sistema parametri tesi         │  + prob crisis)│
│  - giallo tratteggiato: param correnti   │                │
│  - arancio tratteggiato: SPY B&H         │ METRICHE       │
│  Aree rosse = settimane Crisis State     │ (parametri tesi│
│                                          │  CAGR, Sharpe, │
│                                          │  MaxDD, Calmar)│
│                                          │                │
│                                          │ SLIDER         │
│                                          │ PARAMETRI      │
│                                          │ (6 slider con  │
│                                          │  metriche live)│
└──────────────────────────────────────────┴────────────────┘

---

## 10. Regole Critiche per l'Agente

Regola 1 — Anti look-ahead bias:
  Tutte le feature ML ricevono un lag di +1 giorno prima 
  dell'uso. Lo Z-score rolling viene applicato DOPO il lag, 
  mai prima. Questo è non negoziabile.

Regola 2 — Ordine feature LightGBM:
  L'ordine delle 174 colonne in input a LightGBM deve essere 
  identico a quello del training. Caricare i nomi delle colonne 
  da DATASET_INFERENCE_READY.parquet come riferimento assoluto.

Regola 3 — Nessun retraining:
  Nessun modello viene riaddestrato. I file sul Drive sono 
  read-only. Il backend li carica e li usa per inferenza.

Regola 4 — Venerdì operativi:
  Il sistema opera solo sui venerdì in cui il NYSE è aperto 
  (volume SPY > 0). I venerdì festivi vengono saltati.
  Questo si verifica in meno del 2% dei casi storici.

Regola 5 — Crisis State:
  Il Crisis State (stato HMM 4) richiede 2 venerdì consecutivi 
  per essere attivato e 2 venerdì consecutivi non-crisis per 
  essere disattivato (filtro persistenza anti-whipsaw).
  Il Sigmoid Decay non si applica mai al Crisis Basket.

Regola 6 — Parametri fissi nel codice:
  I valori default dei parametri nel config.py non devono mai 
  essere cambiati dall'agente. Sono i valori ottimizzati dalla 
  tesi e qualsiasi modifica invaliderebbe il confronto con i 
  risultati storici documentati.

Regola 7 — SQLite locale:
  Il database è SQLite locale nella cartella backend/database/.
  Non usare PostgreSQL, MySQL o servizi cloud. Il file .db 
  viene creato automaticamente al primo avvio se non esiste.

---

## 11. Risultati Attesi (riferimento per validazione)

Sul test set OOS 2023-2025 con parametri default il sistema 
ha prodotto i seguenti risultati (da usare come sanity check):

CAGR:          15.79%
Max Drawdown:  -5.67%
Sharpe Ratio:  2.247
Calmar Ratio:  2.782
Total Return:  54.57%
N trade norm.: 1492
N settimane crisis: 18

Se i risultati della dashboard per il periodo 2023-2025 si 
discostano significativamente da questi valori, c'è un bug 
nel feature engineering o nel backtest engine che va 
investigato prima di procedere.

---

## 12. Come Avviare il Progetto

Backend (dalla cartella backend/):
  pip install -r requirements.txt
  python main.py
  oppure: uvicorn main:app --reload --port 8000

Frontend (dalla cartella frontend/):
  npm install
  ng serve --port 4200

Aprire il browser su: http://localhost:4200

Al primo avvio il backend scarica circa 2 anni di dati YFinance 
(3-5 minuti). I dati vengono salvati in SQLite e riusati nelle 
sessioni successive senza riscaricare.


---

## 📖 DOCUMENTAZIONE TECNICA (da DASHBOARD_TECHNICAL_DOC.md)

# Trading Dashboard — Documentazione Tecnica Completa

> Documento generato per il passaggio tecnico tra collaboratori.  
> Versione: 2026-04-29 | Stack: Angular 21 + FastAPI + SQLite

---

## 1. Panoramica del Progetto

Questo sistema è la **componente operativa** di una tesi magistrale in finanza quantitativa. Implementa un algoritmo di trading algoritmico settimanale su un universo di **30 ETF americani**, addestrato su dati Bloomberg 2004-2025.

**La dashboard NON addestra nessun modello.** Il suo scopo è:
1. Caricare modelli pre-addestrati da Google Drive (read-only)
2. Scaricare dati di mercato aggiornati da Yahoo Finance
3. Applicare i modelli sui nuovi dati settimanali (ogni venerdì)
4. Visualizzare risultati in un'interfaccia professionale

---

## 2. Architettura Stack

```
┌────────────────────────────────────────────────────┐
│  FRONTEND — Angular 21.1.0 (localhost:4200)        │
│  Single Page App con ngx-echarts per i grafici     │
├────────────────────────────────────────────────────┤
│  BACKEND — FastAPI + Uvicorn (localhost:8000)       │
│  API REST + Scheduler APScheduler                  │
├────────────────────────────────────────────────────┤
│  DATABASE — SQLite locale (backend/database/)      │
│  Cache prezzi, inferenze, risultati backtest       │
├────────────────────────────────────────────────────┤
│  MODELLI — Google Drive G: (READ-ONLY)             │
│  LightGBM, HMM, HRP, Inferenze TimesFM            │
└────────────────────────────────────────────────────┘
```

---

## 3. Backend — Struttura Moduli

### 3.1 Avvio e Lifecycle (`backend/main.py`)

```python
# All'avvio (lifespan):
1. init_db()                    # Crea tabelle SQLite se non esistono
2. _seed_inference_cache(db)    # Carica inferenze pre-calcolate da Drive
3. start_scheduler()            # Avvia APScheduler
```

Il backend registra 6 router API:
| Prefisso | Modulo | Descrizione |
|----------|--------|-------------|
| `/api/market` | market_data | Snapshot prezzi real-time |
| `/api/backtest` | backtest | Calcolo equity curve con parametri |
| `/api/hmm` | hmm | Stato regime HMM corrente |
| `/api/inference` | inference | Inferenze TimesFM/Chronos |
| `/api/signals` | signals | Segnali settimanali per ratio |
| `/api/analytics` | analytics | Decay, correlazione, drawdown, Chronos bands |

### 3.2 Scheduler (`backend/modules/scheduler/service.py`)

| Job | Frequenza | Descrizione |
|-----|-----------|-------------|
| `refresh_prices` | Ogni 2 min | Scarica prezzi YFinance, aggiorna PriceCache |
| `eodhd_macro` | 4x/giorno (lun-ven) | Refresh dati macro da EODHD API |
| `friday_close` | Venerdì 16:05 ET | Pipeline completa: prezzi → inferenza → backtest |
| `_initial_data_load` | Al primo avvio | Scarica storico se DB vuoto, seed inferenze, backtest iniziale |

### 3.3 Endpoints API Dettagliati

#### `GET /api/market/snapshot`
Ritorna:
```json
{
  "indices": [...],      // SPY, QQQ, IWM, TLT, GLD, VIX con prezzi e variazioni
  "assets": [...],       // 30 ETF con prezzo, 1D%, 1W%, 1M%, 1Y%, YTD%
  "last_updated": "2026-04-29T15:41:00",
  "market_open": true,
  "next_friday": "2026-05-02",
  "seconds_to_friday_close": 172032
}
```

#### `GET /api/backtest/default`
Ritorna il backtest con parametri originali della tesi (sempre cached).

#### `POST /api/backtest/compute`
Body: `{ bet_quality, hrp_alpha, k_sigmoid, c_soglia, k_up, k_down }`  
Ritorna:
```json
{
  "params_hash": "a1b2c3...",
  "is_default": false,
  "series": [{ "date", "portfolio_value", "weekly_return", "regime", "decay_value", "n_trades", "is_crisis" }],
  "cagr", "sharpe", "max_drawdown", "calmar", "total_return",
  "n_crisis_weeks", "n_normal_weeks",
  "spy_series": [{ "date", "value" }],
  "spy_cagr", "spy_sharpe", "spy_max_drawdown", "spy_calmar", "spy_total_return"
}
```

#### `GET /api/hmm/current`
Ritorna stato regime HMM corrente:
```json
{
  "regime_id": 2,
  "regime_name": "Growth",
  "is_crisis": false,
  "decay_value": 0.987,
  "last_friday": "2026-04-25",
  "prob_crisis": 0.023
}
```

#### `GET /api/signals/weekly?friday=2026-04-25&threshold=0.50`
Ritorna i 20 segnali direzionali per un venerdì specifico:
```json
{
  "friday_date": "2026-04-25",
  "available_fridays": ["2026-04-25", "2026-04-18", ...],
  "regime_id": 2,
  "is_crisis": false,
  "n_active": 14,
  "n_filtered": 6,
  "signals": [{
    "ratio_id": "R01", "numerator": "SPY", "denominator": "TLT",
    "direction": "LONG_NUM", "long_ticker": "SPY",
    "bet_quality": 0.72, "is_active": true,
    "tfm_t5": 0.832, "current_ratio": 0.815,
    "chr_median_t5": 0.828, "chr_width_t5": 0.034
  }]
}
```

#### `GET /api/analytics/decay-history`
Serie storica di Sigmoid Decay + correlazione media.

#### `GET /api/analytics/correlation-heatmap?window=52w`
Matrice correlazione 26×26 ETF. Windows: `1w`, `1m`, `3m`, `6m`, `52w` (=1Y).

#### `GET /api/analytics/drawdown`
Drawdown corrente (normal, crisis, combined).

#### `GET /api/analytics/chronos-bands?friday=2026-04-25`
Bande di confidenza Chronos (5°-95° percentile) per i 20 ratio.

---

## 4. Backend — Logica del Backtest Engine

Il backtest implementa i **5 layer** dell'algoritmo in sequenza:

### Layer 1 — Segnale Direzionale (TimesFM)
Per ogni venerdì e per ognuno dei 20 ratio, confronta `tfm_t5` con il valore corrente:
- Se `tfm_t5 > current_ratio` → **LONG numeratore**
- Altrimenti → **LONG denominatore**

### Layer 2 — Filtro Qualità (LightGBM)
`compute_bet_quality()` calcola la probabilità (0-1) che il trade sia buono.
Trade eseguito **solo** se `bet_quality > soglia` (default 0.50).

### Layer 3 — Regime Detection (HMM)
5 stati (0-4). Se **Stato 4 = Crisis** → allocazione 100% al Crisis Basket:
- SH: 5%, PSQ: 5%, RWM: 5%, VIXY: 5%, Cash: 80%
- Richiede 2 venerdì consecutivi per attivarsi/disattivarsi (anti-whipsaw)

### Layer 4 — Position Sizing (HRP)
Pesi calcolati con Hierarchical Risk Parity su 52 settimane rolling:
```
w_final = alpha * w_HRP + (1 - alpha) * (1/N)
```
Con cap 15% per asset.

### Layer 5 — Risk Management (Sigmoid Decay)
```
Decay = 1 / (1 + exp(k * (C_media - C_soglia)))
```
Riduce esposizione quando correlazione media supera soglia. **Non** si applica al Crisis Basket.

### Take Profit / Stop Loss Intra-Settimanale
```python
TP = entry_price * (1 + k_up * weekly_sigma)
SL = entry_price * (1 - k_down * weekly_sigma)
```
Controllati giornalmente (High/Low). SL prioritario se entrambi colpiti nello stesso giorno.

---

## 5. Backend — Configurazione (`backend/config.py`)

### Parametri Default (mai modificare nel codice)
| Parametro | Default | Descrizione |
|-----------|---------|-------------|
| `bet_quality` | 0.50 | Soglia ammissione trade |
| `hrp_alpha` | 0.50 | Blending HRP/EW |
| `k_sigmoid` | 10.0 | Steepness decay |
| `c_soglia` | 0.50 | Soglia correlazione |
| `k_up` | 1.25 | Moltiplicatore TP |
| `k_down` | 1.50 | Moltiplicatore SL |

### Percorsi Modelli (Google Drive, READ-ONLY)
```
G:\.shortcut-targets-by-id\1DjzXaEiatuOGLHMBiy0WZqjXOCg3lMpR\TESI DATI PULITI
├── LGB_FINAL_MODEL              # LightGBM classificatore
├── HMM_MODEL.pkl                # HMM 5 stati
├── HRP_WEIGHTS.parquet          # Pesi HRP storici
├── SIGMOID_DECAY.parquet        # Decay storico
├── HMM_REGIMES.parquet          # Regimi storici
├── INFERENZE_FULL_DATASET_O2TFM.parquet  # Inferenze TimesFM
├── DATASET_INFERENCE_READY.parquet       # Feature order (174 colonne)
├── BEST_PARAMS_LGB.json         # Iperparametri LGB
└── TRIPLE_BARRIER_LABELS_OPTIMAL.parquet # Label training
```

### Universo ETF (30+1 ticker)
```python
ETF_UNIVERSE = [
    "SPY","QQQ","IWM","MDY","DIA","EFA","EEM",
    "XLB","XLE","XLF","XLI","XLK","XLP","XLU",
    "XLV","XLY","IYR","VNQ","SOXX",
    "TLT","IEF","SHY","LQD",
    "SH","PSQ","RWM","VIXY","UUP","GLD","SLV","FXE"
]
```

### 20 Ratio di Forza Relativa
```
R01: SPY/TLT    R02: GLD/TLT    R03: GLD/SPY    R04: UUP/FXE
R05: LQD/IEF    R06: TLT/SHY    R07: XLF/XLU    R08: QQQ/SPY
R09: IWM/SPY    R10: MDY/SPY    R11: DIA/QQQ    R12: XLY/XLP
R13: XLK/XLE    R14: XLV/SPY    R15: XLI/SPY    R16: XLE/XLB
R17: EEM/EFA    R18: GLD/SLV    R19: SOXX/SPY   R20: VNQ/IEF
```

---

## 6. Frontend — Struttura

```
frontend/src/app/
├── core/
│   ├── models/
│   │   ├── market.model.ts         # MarketSnapshot, IndexSummary, AssetPrice
│   │   ├── backtest.model.ts       # BacktestParams, BacktestResponse, RegimeStatus
│   │   └── analytics.model.ts      # WeeklySignalResponse, DecayHistory, Correlazione, Drawdown, Chronos
│   └── services/
│       ├── api.service.ts           # HttpClient base (baseUrl: http://localhost:8000/api)
│       ├── market.service.ts        # Observable<MarketSnapshot> polling ogni 120s
│       ├── backtest.service.ts      # getDefault(), compute(params), getCurrentRegime()
│       ├── analytics.service.ts     # Signals, Decay, Correlazione, Drawdown, Chronos
│       ├── export.service.ts        # PDF export con html2canvas + jsPDF (lazy loaded)
│       └── toast.service.ts         # Notifiche toast signal-based
├── pages/
│   └── dashboard/
│       ├── dashboard.component.ts   # Orchestratore principale (OnPush)
│       ├── dashboard.component.html # Layout griglia
│       └── dashboard.component.scss # Tema: sfondo nero #0e1117, card bianche
└── shared/components/
    ├── top-table/               # Tabelle prezzi real-time (indici + ETF)
    ├── equity-chart/            # ECharts: 3 linee + aree crisis rosse
    ├── signal-blotter/          # Tabella segnali settimanali con dropdown venerdì
    ├── decay-chart/             # ECharts: Sigmoid Decay vs Correlazione
    ├── chronos-bands/           # ECharts: bande confidenza + proiezioni TFM
    ├── correlation-heatmap/     # ECharts heatmap 26×26 con visual map interattiva
    ├── drawdown-gauge/          # Barra progressiva drawdown corrente
    ├── allocation-treemap/      # ECharts treemap allocazione portafoglio + dropdown venerdì
    ├── param-sidebar/           # 6 slider interattivi con metriche live
    ├── countdown/               # Countdown al prossimo venerdì 16:00 ET
    ├── etf-glossary/            # Griglia 3×10 con 30 ETF + tooltip hover
    ├── info-tooltip/            # Icona ⓘ hover con popup descrittivo
    └── toast-container/         # Notifiche slide-in per cambio regime
```

---

## 7. Frontend — I 12 Componenti della Dashboard

### 7.1 Header
- **Titolo**: "Trading Algoritmico — Dashboard"
- **Sottotitolo**: nota Yahoo Finance + timestamp ultimo aggiornamento
- **Bottone PDF** (📄): esporta screenshot dashboard in PDF
- **Countdown**: tempo rimanente al prossimo venerdì 16:00 ET

### 7.2 Mercato Real-Time (`TopTableComponent`)
Due tabelle affiancate:
- **Indici Principali**: SPY, QQQ, IWM, TLT, GLD, VIX
- **ETF Universo**: tutti i 30 ETF con prezzo, 1D%, 1S%, 1M%, 1A%, YTD%
- Colonna **Trend (1M)**: sparkline SVG inline (4 punti cumulativi da change_1m → change_1d)
- Dati refreshati automaticamente ogni 120 secondi via `MarketService.snapshot$`

### 7.3 Equity Curve (`EquityChartComponent`)
Grafico ECharts con:
- **Linea verde**: performance algoritmo (parametri default tesi)
- **Linea arancio tratteggiata**: SPY Buy & Hold
- **Linea blu punteggiata**: performance con parametri interattivi (appare solo se l'utente modifica i slider)
- **Aree rosse** semi-trasparenti: settimane in Crisis State
- Tooltip interattivo con data, rendimento %, n_trades, regime
- Range selector: 1M, 3M, 6M, YTD, MAX

### 7.4 Segnale della Settimana (`SignalBlotterComponent`)
- Tabella dei 20 segnali direzionali per il venerdì selezionato
- **Dropdown** per navigare tra i venerdì disponibili
- Colonne: Ratio, Direzione, Long Ticker, Bet Quality, Status, TFM t5, Proiezione
- Status "ACTIVE" (verde) se bet_quality ≥ soglia, "FILTERED" (grigio) altrimenti
- Proiezione TimesFM: triangolo verde ▲ (bullish) o rosso ▼ (bearish)

### 7.5 Sigmoid Decay (`DecayChartComponent`)
Grafico ECharts dual-axis:
- **Asse SX** (verde): valore Sigmoid Decay (0-1)
- **Asse DX** (ciano tratteggiato): correlazione media rolling
- **Linea tratteggiata orizzontale**: soglia C = 0.50
- **Aree rosse**: periodi Crisis State

### 7.6 Chronos Confidence Bands (`ChronosBandsComponent`)
- Bande 5°-95° percentile per ogni ratio
- Barra = valore corrente del ratio
- Linea = mediana Chronos
- Triangolo = proiezione TimesFM (▲ verde = rialzo, ▼ rosso = ribasso)
- **Dropdown** per navigare tra venerdì

### 7.7 Matrice Correlazioni ETF (`CorrelationHeatmapComponent`)
- Heatmap 26×26 ETF con palette Rosso-Bianco-Verde
- **Tabs/Dropdown**: 1W, 1M, 3M, 6M, 1Y (window rolling)
- **Visual Map** interattiva (slider dimmerabile) per filtrare per valore
- Aggiornamento: mostra `as_of_date`

### 7.8 Regime HMM (sidebar)
- **Badge colorato** con nome regime corrente
- P(Crisis): probabilità stato di crisi
- Decay Factor corrente
- Ultimo venerdì elaborato
- In Crisis State: sfondo rosa chiaro, badge rosso

### 7.9 Performance Algoritmo (sidebar)
Tabella comparativa:
| Metrica | Algoritmo | S&P 500 |
|---------|-----------|---------|
| CAGR | ✓ | ✓ |
| Sharpe | ✓ | ✓ |
| Max DD | ✓ | ✓ |
| Calmar | ✓ | ✓ |
| Total Return | ✓ | ✓ |
| Settimane Crisis | N | 0 |

Il vincitore per ogni riga è evidenziato in verde.

### 7.10 Analisi Drawdown (sidebar)
- Barra progressiva che mostra drawdown corrente vs max storico (-5.67%)
- Valore grande animato (count-up) del drawdown %
- Giorni dal picco

### 7.11 Allocazione Portafoglio (sidebar, `AllocationTreemapComponent`)
- **Treemap ECharts** con posizioni attive e pesi relativi
- **Dropdown venerdì** per vedere come l'allocazione cambia nel tempo
- In Crisis State: mostra il basket difensivo (SH, PSQ, RWM, VIXY, Cash)

### 7.12 Parametri Interattivi (sidebar, `ParamSidebarComponent`)
6 slider con range configurabili:
| Slider | Min | Max | Step | Default |
|--------|-----|-----|------|---------|
| Bet Quality | 0.40 | 0.65 | 0.01 | 0.50 |
| HRP Alpha | 0.00 | 1.00 | 0.05 | 0.50 |
| Sigmoid k | 1.0 | 20.0 | 0.5 | 10.0 |
| Soglia Corr. C | 0.30 | 0.70 | 0.05 | 0.50 |
| k_up (TP) | 0.50 | 3.00 | 0.25 | 1.25 |
| k_down (SL) | 0.50 | 3.00 | 0.25 | 1.50 |

- Debounce 800ms prima di inviare al backend
- Mostra metriche live (CAGR, Sharpe, Max DD, Calmar) del backtest custom
- Bottone "↺ Torna ai parametri originali"

### 7.13 Glossario ETF (sidebar, `EtfGlossaryComponent`)
- Griglia 3×10 con i 30 ticker
- Hover su ogni ticker → popup con nome completo, descrizione e top holdings
- Tooltip posizionato sopra il ticker con animazione fadeUp

---

## 8. Frontend — Flusso Dati

```
┌──────────────────────────────────────────────┐
│ DashboardComponent (OnPush) — ngOnInit()     │
├──────────────────────────────────────────────┤
│ MarketService.snapshot$     → snapshot       │ (polling 120s)
│ BacktestService.getDefault  → defaultBacktest│ (1 call)
│ BacktestService.getRegime   → regime         │ (1 call)
│ AnalyticsService.signals    → signalData     │ (1 call)
│ AnalyticsService.decay      → decayData      │ (1 call)
│ AnalyticsService.correlation→ correlationData│ (1 call)
│ AnalyticsService.drawdown   → drawdownData   │ (1 call)
│ AnalyticsService.chronos    → chronosData    │ (1 call)
└──────────────────────────────────────────────┘
         │
         ▼ User Events
┌──────────────────────────────────────────────┐
│ onParamsChanged(params)     → POST /backtest/compute → customBacktest  │
│ onFridayChanged(date)       → GET /signals/weekly + /chronos-bands     │
│ onChronosFridayChanged(date)→ GET /chronos-bands                       │
│ onAllocationFridayChanged   → GET /signals/weekly                      │
│ onCorrelationWindowChanged  → GET /correlation-heatmap?window=X        │
└──────────────────────────────────────────────┘
```

---

## 9. Design System

### Colori Principali
| Variable | Valore | Uso |
|----------|--------|-----|
| `--color-bg` | `#0e1117` | Sfondo pagina (nero) |
| `--color-surface` | `#ffffff` | Sfondo card (bianco) |
| `--color-header-bg` | `#ffffff` | Sfondo header (bianco) |
| `--color-accent` | `#059669` | Accent primario (smeraldo) |
| `--color-danger` | `#dc2626` | Rosso (crisis, perdite) |
| `--color-warning` | `#d97706` | Arancio (avvertimenti) |
| `--color-border` | `#e4e4e7` | Bordi card |

### Font
| Variable | Valore | Uso |
|----------|--------|-----|
| `--font-sans` | Calibri, Segoe UI | Testo corpo |
| `--font-numbers` | Montserrat | Numeri, dati, metriche |

### Layout
- Grid principale: `1fr 360px` (contenuto + sidebar)
- Card: bordo superiore colorato per tipo, border-radius 10px, padding 20px
- Shadow su hover per profondità

---

## 10. Database SQLite

Tabelle principali (`backend/database/models.py`):

| Tabella | Descrizione |
|---------|-------------|
| `PriceCache` | Prezzi giornalieri (ticker, date, open, high, low, close, volume) |
| `InferenceCache` | Inferenze TimesFM + Chronos per (friday, ratio_id) |
| `BacktestResult` | Punti settimanali del backtest per params_hash |
| `SystemParams` | Parametri salvati con hash |
| `MacroCache` | Dati macroeconomici (VIX, DXY, Treasury, CPI) |
| `Metadata` | Chiave-valore per stato sistema |

---

## 11. Come Avviare

### Backend
```bash
cd trading_dashboard/backend
pip install -r requirements.txt
python main.py
# → FastAPI su http://localhost:8000
```

### Frontend
```bash
cd trading_dashboard/frontend
npm install
npx ng serve --port 4200
# → Angular su http://localhost:4200
```

### Primo Avvio
- Il backend scarica ~2 anni di dati YFinance (3-5 min)
- Esegue seed delle inferenze da Drive
- Calcola backtest iniziale
- I dati vengono cachati in SQLite per le sessioni successive

---

## 12. File .env Necessario

```env
DRIVE_BASE_PATH=G:\.shortcut-targets-by-id\1DjzXaEiatuOGLHMBiy0WZqjXOCg3lMpR\TESI DATI PULITI
MODEL_LGB=LGB_FINAL_MODEL
MODEL_HMM=HMM_MODEL.pkl
HRP_WEIGHTS=HRP_WEIGHTS.parquet
SIGMOID_DECAY=SIGMOID_DECAY.parquet
INFERENCE_FULL=INFERENZE_FULL_DATASET_O2TFM.parquet
DATASET_INFERENCE=DATASET_INFERENCE_READY.parquet
SQLITE_PATH=backend/database/trading.db
PRICES_REFRESH_MINUTES=2
NYSE_CLOSE_HOUR_ET=16
NYSE_CLOSE_MINUTE_ET=0
EODHD_API_KEY=<chiave_eodhd>
TIMESFM_CHECKPOINT_PATH=~/.cache/timesfm/google--timesfm-2.0-200m-pytorch
```

---

## 13. Regole Critiche (NON Violare)

1. **Anti look-ahead bias**: tutte le feature ML hanno lag +1 giorno. Z-score rolling applicato DOPO il lag.
2. **Ordine feature LGB**: le 174 colonne devono corrispondere ESATTAMENTE a `DATASET_INFERENCE_READY.parquet`.
3. **Nessun retraining**: i modelli sono immutabili. Solo inferenza.
4. **Venerdì operativi**: solo venerdì con NYSE aperto (volume SPY > 0).
5. **Crisis State persistente**: 2 venerdì consecutivi per attivarsi E disattivarsi.
6. **Parametri default immutabili**: nel codice non si toccano MAI.
7. **Solo SQLite locale**: niente PostgreSQL, MySQL o cloud.
8. **Drive read-only**: MAI sovrascrivere, modificare o eliminare file su G:.

---

## 14. Risultati Attesi (Sanity Check)

Sul periodo OOS 2023-2025 con parametri default:

| Metrica | Valore |
|---------|--------|
| CAGR | 15.79% |
| Max Drawdown | -5.67% |
| Sharpe Ratio | 2.247 |
| Calmar Ratio | 2.782 |
| Total Return | 54.57% |
| Trade normali | 1492 |
| Settimane crisis | 18 |

Se i risultati si discostano significativamente, c'è un bug nel feature engineering o nel backtest.

---

## 15. Dipendenze

### Backend (`requirements.txt`)
```
fastapi, uvicorn, sqlalchemy, pydantic, python-dotenv,
yfinance, pandas, numpy, scipy,
lightgbm, hmmlearn, scikit-learn, joblib,
apscheduler, pyarrow, requests,
timesfm, chronos-forecasting, torch
```

### Frontend (`package.json`)
```
Angular 21.1.0, ngx-echarts, echarts,
html2canvas, jspdf (lazy loaded per export PDF)
```

---

## 16. Proxy e SSL Aziendale

Il backend gestisce automaticamente il proxy EY con:
```python
# Usa certificati esportati da Windows
os.environ["REQUESTS_CA_BUNDLE"] = "cacert_windows.pem"
os.environ["SSL_CERT_FILE"] = "cacert_windows.pem"
```

Il file `cacert_windows.pem` è nella root del progetto.

---

## 17. Feature Non Ancora Implementate / WIP

| Feature | Status | Note |
|---------|--------|------|
| TimesFM live inference | Parziale | Modello scaricato, ma inferenza live non ancora testata end-to-end |
| Chronos live inference | Parziale | Usa approssimazione normale dalle inferenze storiche |
| Docker deployment | Pianificato | requirements.txt pronto, manca Dockerfile |
| FRED API integration | Non iniziato | Treasury 2Y e CPI da FRED (chiave gratuita) |

---

*Fine documentazione. Per domande tecniche, fare riferimento ai file sorgente nelle cartelle `backend/modules/` e `frontend/src/app/`.*



---

## 📖 COMANDI PER DASHBOARD

```
  1. Avvio del Backend (FastAPI)
  Apri un terminale e vai nella cartella del backend:

   1 cd trading_dashboard/backend
   2 # Se non l'hai già fatto, installa le dipendenze
   3 pip install -r requirements.txt
   4 # Avvia il server
   5 python main.py
  Il backend sarà disponibile su http://localhost:8000. Al primo avvio scaricherà i dati storici da Yahoo Finance (può richiedere 3-5 minuti).

  2. Avvio del Frontend (Angular)
  Apri un secondo terminale e vai nella cartella del frontend:

   1 cd trading_dashboard/frontend
   2 # Se è la prima volta, installa i moduli (richiede Node.js/npm)
   3 npm install
   4 # Avvia il server di sviluppo
   5 npm start
  Se npm start non è configurato, usa: npx ng serve --port 4200.






  SÌ, il progetto è 100% portabile. Nessun componente è
  legato a EY.

  Cosa copiare su USB:

   - Intera cartella tesi_trading_dashboard/ (backend + 
  frontend + modelli)
   - NON copiare .venv/ (va ricreata, le path sono 
  hardcoded)

  Sul PC del cliente fare:

   python -m venv .venv
   .venv\Scripts\activate
   pip install -r 
  trading_dashboard/backend/requirements.txt
   cd trading_dashboard/frontend && npm install

  Cosa NON serve sul PC del cliente:

   - ❌ cacert_windows.pem — serve SOLO per il proxy SSL 
  di EY. Su una rete normale Python scarica dati senza 
  problemi
   - ❌ Nessuna licenza EY, nessun software proprietario
   - ❌ Nessun accesso a Drive G: (i modelli sono nella 
  cartella locale TESI DATI PULITI/Dataset/)

  Requisiti PC cliente:

   - Python
    3.12+, Node.js 18+
   - ~4GB RAM (TimesFM ne usa ~2GB)
   - Connessione internet (per YFinance + EODHD + download
   modelli HuggingFace al primo avvio)
   - Windows/Linux/Mac (tutto cross-platform)

  Unica attenzione:

  Alla prima esecuzione TimesFM e Chronos scaricano i pesi
  da HuggingFace (800MB). Poi vengono cachati localmente
  in `/.cache/huggingface/`.

```


---

## 🔧 FILE DI CONFIGURAZIONE


### `.env`

```
# Drive Path
DRIVE_BASE_PATH=C:\Users\KV936JT\OneDrive - EY\Desktop\tesi_trading_dashboard\TESI DATI PULITI\Dataset

# Modelli
MODEL_LGB=LGB_FINAL_MODEL
MODEL_HMM=HMM_MODEL.pkl
HRP_WEIGHTS=HRP_WEIGHTS.parquet
SIGMOID_DECAY=SIGMOID_DECAY.parquet
INFERENCE_FULL=INFERENZE_FULL_DATASET_O2TFM.parquet
DATASET_INFERENCE=DATASET_INFERENCE_READY.parquet

# Database
SQLITE_PATH=backend/database/trading.db

# API
BACKEND_PORT=8000
FRONTEND_PORT=4200
EODHD_API_KEY=695d86559c1bf7.95840906
EODHD_BASE_URL=https://eodhd.com/api

# Scheduler
NYSE_CLOSE_HOUR_ET=16
NYSE_CLOSE_MINUTE_ET=0
PRICES_REFRESH_MINUTES=2

```

---


### `backend/requirements.txt`

```
fastapi>=0.110.0
uvicorn[standard]>=0.27.0
sqlalchemy>=2.0.0
pydantic>=2.6.0
python-dotenv>=1.0.0
yfinance>=0.2.36
pandas>=2.0.0
numpy>=1.24.0
scipy>=1.11.0
lightgbm>=4.0.0
hmmlearn>=0.3.0
scikit-learn>=1.3.0
joblib>=1.3.0
apscheduler>=3.10.0
pyarrow>=14.0.0
requests>=2.31.0
timesfm>=1.2.0
chronos-forecasting>=1.3.0
torch>=2.1.0

```

---


### `frontend/package.json`

```json
{
  "name": "frontend",
  "version": "0.0.0",
  "scripts": {
    "ng": "ng",
    "start": "ng serve",
    "build": "ng build",
    "watch": "ng build --watch --configuration development",
    "test": "ng test"
  },
  "private": true,
  "packageManager": "npm@11.12.1",
  "dependencies": {
    "@angular/animations": "^21.2.10",
    "@angular/common": "^21.2.0",
    "@angular/compiler": "^21.2.0",
    "@angular/core": "^21.2.0",
    "@angular/forms": "^21.2.0",
    "@angular/platform-browser": "^21.2.0",
    "@angular/router": "^21.2.0",
    "echarts": "^6.0.0",
    "html2canvas": "^1.4.1",
    "jspdf": "^4.2.1",
    "ngx-echarts": "^21.0.0",
    "rxjs": "~7.8.0",
    "tslib": "^2.3.0"
  },
  "devDependencies": {
    "@angular/build": "^21.2.8",
    "@angular/cli": "^21.2.8",
    "@angular/compiler-cli": "^21.2.0",
    "@types/node": "^20.17.19",
    "jsdom": "^28.0.0",
    "prettier": "^3.8.1",
    "typescript": "~5.9.2",
    "vitest": "^4.0.8"
  }
}

```

---


### `frontend/angular.json`

```json
{
  "$schema": "./node_modules/@angular/cli/lib/config/schema.json",
  "version": 1,
  "cli": {
    "packageManager": "npm",
    "analytics": "18db3095-d15b-4841-96ba-16ca0f7f5cae",
    "cache": {
      "enabled": false
    }
  },
  "newProjectRoot": "projects",
  "projects": {
    "frontend": {
      "projectType": "application",
      "schematics": {
        "@schematics/angular:component": {
          "style": "scss"
        }
      },
      "root": "",
      "sourceRoot": "src",
      "prefix": "app",
      "architect": {
        "build": {
          "builder": "@angular/build:application",
          "options": {
            "browser": "src/main.ts",
            "tsConfig": "tsconfig.app.json",
            "inlineStyleLanguage": "scss",
            "assets": [
              {
                "glob": "**/*",
                "input": "public"
              }
            ],
            "styles": [
              "src/styles.scss"
            ]
          },
          "configurations": {
            "production": {
              "budgets": [
                {
                  "type": "initial",
                  "maximumWarning": "2MB",
                  "maximumError": "5MB"
                },
                {
                  "type": "anyComponentStyle",
                  "maximumWarning": "4kB",
                  "maximumError": "8kB"
                }
              ],
              "outputHashing": "all"
            },
            "development": {
              "optimization": false,
              "extractLicenses": false,
              "sourceMap": true
            }
          },
          "defaultConfiguration": "production"
        },
        "serve": {
          "builder": "@angular/build:dev-server",
          "configurations": {
            "production": {
              "buildTarget": "frontend:build:production"
            },
            "development": {
              "buildTarget": "frontend:build:development"
            }
          },
          "defaultConfiguration": "development"
        },
        "test": {
          "builder": "@angular/build:unit-test"
        }
      }
    }
  }
}

```

---


### `frontend/tsconfig.json`

```json
/* To learn more about Typescript configuration file: https://www.typescriptlang.org/docs/handbook/tsconfig-json.html. */
/* To learn more about Angular compiler options: https://angular.dev/reference/configs/angular-compiler-options. */
{
  "compileOnSave": false,
  "compilerOptions": {
    "strict": true,
    "noImplicitOverride": true,
    "noPropertyAccessFromIndexSignature": true,
    "noImplicitReturns": true,
    "noFallthroughCasesInSwitch": true,
    "skipLibCheck": true,
    "isolatedModules": true,
    "experimentalDecorators": true,
    "importHelpers": true,
    "target": "ES2022",
    "module": "preserve"
  },
  "angularCompilerOptions": {
    "enableI18nLegacyMessageIdFormat": false,
    "strictInjectionParameters": true,
    "strictInputAccessModifiers": true,
    "strictTemplates": true
  },
  "files": [],
  "references": [
    {
      "path": "./tsconfig.app.json"
    },
    {
      "path": "./tsconfig.spec.json"
    }
  ]
}

```

---


### `frontend/tsconfig.app.json`

```json
/* To learn more about Typescript configuration file: https://www.typescriptlang.org/docs/handbook/tsconfig-json.html. */
/* To learn more about Angular compiler options: https://angular.dev/reference/configs/angular-compiler-options. */
{
  "extends": "./tsconfig.json",
  "compilerOptions": {
    "outDir": "./out-tsc/app",
    "types": [
      "node"
    ]
  },
  "include": [
    "src/**/*.ts"
  ],
  "exclude": [
    "src/**/*.spec.ts"
  ]
}

```

---



## 🐍 BACKEND — Codice Completo

Ogni file va creato nel percorso indicato. I file `__init__.py` vuoti vanno creati comunque (necessari per i package Python).


### `backend/config.py`

```python
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

DRIVE_PATH = Path(os.getenv("DRIVE_BASE_PATH", ""))

# Percorsi modelli
LGB_MODEL_PATH      = DRIVE_PATH / os.getenv("MODEL_LGB", "LGB_FINAL_MODEL")
HMM_MODEL_PATH      = DRIVE_PATH / os.getenv("MODEL_HMM", "HMM_MODEL.pkl")
HRP_WEIGHTS_PATH    = DRIVE_PATH / os.getenv("HRP_WEIGHTS", "HRP_WEIGHTS.parquet")
SIGMOID_DECAY_PATH  = DRIVE_PATH / os.getenv("SIGMOID_DECAY", "SIGMOID_DECAY.parquet")
INFERENCE_PATH      = DRIVE_PATH / os.getenv("INFERENCE_FULL", "INFERENZE_FULL_DATASET_O2TFM.parquet")
DATASET_PATH        = DRIVE_PATH / os.getenv("DATASET_INFERENCE", "DATASET_INFERENCE_READY.parquet")
HMM_REGIMES_PATH    = DRIVE_PATH / "HMM_REGIMES.parquet"
LGB_PARAMS_PATH     = DRIVE_PATH / "BEST_PARAMS_LGB.json"
TRIPLE_BARRIER_PATH = DRIVE_PATH / "TRIPLE_BARRIER_LABELS_OPTIMAL.parquet"

# Database
SQLITE_PATH = os.getenv("SQLITE_PATH", "backend/database/trading.db")
DATABASE_URL = f"sqlite:///{SQLITE_PATH}"

# Parametri sistema (fissi, mai riallenati)
DEFAULT_BET_QUALITY = 0.50
DEFAULT_HRP_ALPHA   = 0.50
DEFAULT_K_SIGMOID   = 10.0
DEFAULT_C_SOGLIA    = 0.50
DEFAULT_K_UP        = 1.25
DEFAULT_K_DOWN      = 1.50
CRISIS_STATE_IDX    = 4

# Universo
ETF_UNIVERSE = [
    "SPY","QQQ","IWM","MDY","DIA","EFA","EEM",
    "XLB","XLE","XLF","XLI","XLK","XLP","XLU",
    "XLV","XLY","IYR","VNQ","SOXX",
    "TLT","IEF","SHY","LQD",
    "SH","PSQ","RWM","VIXY","UUP","GLD","SLV","FXE"
]

RATIOS = {
    "R01": ("SPY","TLT"),  "R02": ("GLD","TLT"),
    "R03": ("GLD","SPY"),  "R04": ("UUP","FXE"),
    "R05": ("LQD","IEF"),  "R06": ("TLT","SHY"),
    "R07": ("XLF","XLU"),  "R08": ("QQQ","SPY"),
    "R09": ("IWM","SPY"),  "R10": ("MDY","SPY"),
    "R11": ("DIA","QQQ"),  "R12": ("XLY","XLP"),
    "R13": ("XLK","XLE"),  "R14": ("XLV","SPY"),
    "R15": ("XLI","SPY"),  "R16": ("XLE","XLB"),
    "R17": ("EEM","EFA"),  "R18": ("GLD","SLV"),
    "R19": ("SOXX","SPY"), "R20": ("VNQ","IEF"),
}

CRISIS_BASKET = {"SH":0.05,"PSQ":0.05,"RWM":0.05,"VIXY":0.05}

# Scheduler
PRICES_REFRESH_MINUTES = int(os.getenv("PRICES_REFRESH_MINUTES", 2))
NYSE_CLOSE_HOUR_ET     = int(os.getenv("NYSE_CLOSE_HOUR_ET", 16))
NYSE_CLOSE_MINUTE_ET   = int(os.getenv("NYSE_CLOSE_MINUTE_ET", 0))

# Warmup e display
WARMUP_START   = "2023-06-01"
DISPLAY_START  = "2026-01-02"  # Primo venerdì operativo 2026

# EODHD API
EODHD_API_KEY  = os.getenv("EODHD_API_KEY", "")
EODHD_BASE_URL = os.getenv("EODHD_BASE_URL", "https://eodhd.com/api")

# Macro data mapping: feature_name -> (source, ticker/indicator)
MACRO_YFINANCE = {
    "VIX": "^VIX",
    "USGG10YR": "^TNX",
    "US0003M": "^IRX",
    "DXY": "DX-Y.NYB",
}

MACRO_EODHD = {
    "USGG2YR": ("eod", "US2Y.INDX"),
    "CPI_YOY": ("macro-indicator", "USA", "inflation_consumer_prices_annual"),
    "CONSSENT": ("macro-indicator", "USA", "consumer_confidence_index"),
}

# MOVE index proxy: TLT 20-day realized vol * scaling factor
MOVE_PROXY_SCALE = 100.0

# TimesFM checkpoint (locale dopo download manuale)
TIMESFM_CHECKPOINT_PATH = os.getenv(
    "TIMESFM_CHECKPOINT_PATH",
    os.path.expanduser("~/.cache/timesfm/google--timesfm-2.0-200m-pytorch")
)

# API Backend
BACKEND_PORT   = 8000

```

---


### `backend/main.py`

```python
import os, pathlib

# Fix SSL for corporate proxy: use exported Windows certificates
_cert_file = pathlib.Path(__file__).resolve().parents[1] / "cacert_windows.pem"
if not _cert_file.exists():
    _cert_file = pathlib.Path(r"C:\Users\KV936JT\OneDrive - EY\Desktop\tesi_trading_dashboard\cacert_windows.pem")
if _cert_file.exists():
    os.environ.setdefault("CURL_CA_BUNDLE", str(_cert_file))
    os.environ.setdefault("REQUESTS_CA_BUNDLE", str(_cert_file))
    os.environ.setdefault("SSL_CERT_FILE", str(_cert_file))

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from database.connection import init_db
from modules.scheduler.service import start_scheduler, stop_scheduler
from modules.market_data.controller import router as market_router
from modules.backtest.controller import router as backtest_router
from modules.hmm.controller import router as hmm_router
from modules.inference.controller import router as inference_router
from modules.signals.controller import router as signals_router
from modules.analytics.controller import router as analytics_router
from config import BACKEND_PORT


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    init_db()
    # Seed inference cache from pre-computed data
    from database.connection import SessionLocal
    db = SessionLocal()
    try:
        from modules.inference.service import _seed_inference_cache
        _seed_inference_cache(db)
    except Exception as e:
        print(f"[startup] Inference seed error: {e}")
    finally:
        db.close()
    start_scheduler()
    yield
    # Shutdown
    stop_scheduler()


app = FastAPI(
    title="Trading Dashboard API",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Router registration
app.include_router(market_router,   prefix="/api/market",   tags=["Market Data"])
app.include_router(backtest_router, prefix="/api/backtest", tags=["Backtest"])
app.include_router(hmm_router,      prefix="/api/hmm",      tags=["HMM Regimes"])
app.include_router(inference_router,prefix="/api/inference",tags=["FM Inference"])
app.include_router(signals_router,  prefix="/api/signals",  tags=["Signals"])
app.include_router(analytics_router,prefix="/api/analytics",tags=["Analytics"])


@app.get("/api/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0",
                port=BACKEND_PORT, reload=False)

```

---


### `backend/database/__init__.py`

```python
# Package init for database

```

---


### `backend/database/connection.py`

```python
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from config import DATABASE_URL
import os

os.makedirs(os.path.dirname(DATABASE_URL.replace("sqlite:///", "")),
            exist_ok=True)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    from database.models import (PriceCache, InferenceCache,
                                  BacktestResult, SystemParams,
                                  Metadata)
    Base.metadata.create_all(bind=engine)

```

---


### `backend/database/models.py`

```python
from sqlalchemy import (Column, String, Float, Integer,
                         Boolean, DateTime, Text, Index)
from sqlalchemy.sql import func
from database.connection import Base


class PriceCache(Base):
    """
    Prezzi OHLCV giornalieri per ogni ticker.
    Aggiornato ogni 2 minuti durante le ore di mercato.
    """
    __tablename__ = "price_cache"

    id        = Column(Integer, primary_key=True, autoincrement=True)
    ticker    = Column(String(20), nullable=False)
    date      = Column(String(10), nullable=False)   # YYYY-MM-DD
    open      = Column(Float)
    high      = Column(Float)
    low       = Column(Float)
    close     = Column(Float, nullable=False)
    volume    = Column(Float)
    updated_at = Column(DateTime, server_default=func.now(),
                         onupdate=func.now())

    __table_args__ = (
        Index("ix_price_ticker_date", "ticker", "date", unique=True),
    )


class InferenceCache(Base):
    """
    Inferenze TimesFM e Chronos per ogni (venerdì, ratio).
    Calcolate solo il venerdì dopo chiusura NYSE.
    """
    __tablename__ = "inference_cache"

    id             = Column(Integer, primary_key=True, autoincrement=True)
    friday_date    = Column(String(10), nullable=False)
    ratio_id       = Column(String(5),  nullable=False)
    tfm_t1         = Column(Float)
    tfm_t5         = Column(Float)
    tfm_t20        = Column(Float)
    chr_median_t5  = Column(Float)
    chr_width_t5   = Column(Float)
    created_at     = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("ix_inference_date_ratio",
              "friday_date", "ratio_id", unique=True),
    )


class BacktestResult(Base):
    """
    Risultati backtest settimanali dal 2026-01-01.
    Una riga per venerdì. Aggiornata solo il venerdì sera.
    Salvata sia per parametri default che per parametri custom.
    """
    __tablename__ = "backtest_results"

    id                = Column(Integer, primary_key=True, autoincrement=True)
    friday_date       = Column(String(10), nullable=False)
    params_hash       = Column(String(64), nullable=False)
    portfolio_value   = Column(Float, nullable=False)
    weekly_return     = Column(Float)
    regime            = Column(Integer)
    decay_value       = Column(Float)
    n_trades          = Column(Integer)
    is_crisis         = Column(Boolean)
    cagr              = Column(Float)
    sharpe            = Column(Float)
    max_drawdown      = Column(Float)
    calmar            = Column(Float)
    total_return      = Column(Float)
    created_at        = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("ix_backtest_date_params",
              "friday_date", "params_hash", unique=True),
    )


class SystemParams(Base):
    """
    Parametri di configurazione del sistema.
    Una riga per params_hash (default + ogni combinazione custom).
    """
    __tablename__ = "system_params"

    params_hash       = Column(String(64), primary_key=True)
    bet_quality       = Column(Float, nullable=False)
    hrp_alpha         = Column(Float, nullable=False)
    k_sigmoid         = Column(Float, nullable=False)
    c_soglia          = Column(Float, nullable=False)
    k_up              = Column(Float, nullable=False)
    k_down            = Column(Float, nullable=False)
    is_default        = Column(Boolean, default=False)
    created_at        = Column(DateTime, server_default=func.now())


class Metadata(Base):
    """
    Metadati di sistema: ultimo aggiornamento, stato scheduler.
    """
    __tablename__ = "metadata"

    key        = Column(String(100), primary_key=True)
    value      = Column(Text)
    updated_at = Column(DateTime, server_default=func.now(),
                         onupdate=func.now())


class MacroCache(Base):
    """
    Dati macroeconomici da EODHD/YFinance.
    Un record per (indicator, date).
    """
    __tablename__ = "macro_cache"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    indicator  = Column(String(50), nullable=False)
    date       = Column(String(10), nullable=False)  # YYYY-MM-DD
    value      = Column(Float, nullable=False)
    source     = Column(String(20))  # "eodhd" or "yfinance" or "proxy"
    updated_at = Column(DateTime, server_default=func.now(),
                         onupdate=func.now())

    __table_args__ = (
        Index("ix_macro_indicator_date", "indicator", "date", unique=True),
    )

```

---


### `backend/modules/__init__.py`

```python
# Package init for modules

```

---


### `backend/modules/analytics/__init__.py` (file vuoto — creare comunque)

```python
```

---


### `backend/modules/analytics/controller.py`

```python
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from database.connection import get_db
from modules.analytics.service import (
    get_decay_history, get_correlation_heatmap,
    get_drawdown, get_chronos_bands, get_yearly_breakdown,
    get_operational_status, get_etf_performance,
    get_regime_stats, get_weekly_decomposition
)
from modules.analytics.schemas import (
    DecayHistoryResponse, CorrelationHeatmapResponse,
    DrawdownResponse, ChronosBandsResponse, YearlyBreakdownResponse,
    OperationalStatusResponse, EtfPerformanceResponse,
    RegimeStatsResponse, WeeklyDecompositionResponse
)

router = APIRouter()


@router.get("/decay-history", response_model=DecayHistoryResponse)
def decay_history(db: Session = Depends(get_db)):
    return get_decay_history(db)


@router.get("/correlation-heatmap", response_model=CorrelationHeatmapResponse)
def correlation_heatmap(
    window: str = Query("52w", description="Window: 1w, 1m, 3m, 6m, 52w"),
    ordering: str = Query("alphabetical",
                          description="alphabetical or hierarchical"),
    db: Session = Depends(get_db)
):
    return get_correlation_heatmap(db, window, ordering)


@router.get("/drawdown", response_model=DrawdownResponse)
def drawdown(db: Session = Depends(get_db)):
    return get_drawdown(db)


@router.get("/chronos-bands", response_model=ChronosBandsResponse)
def chronos_bands(
    friday: str | None = Query(None, description="YYYY-MM-DD"),
    db: Session = Depends(get_db)
):
    return get_chronos_bands(db, friday)


@router.get("/yearly-breakdown", response_model=YearlyBreakdownResponse)
def yearly_breakdown(db: Session = Depends(get_db)):
    return get_yearly_breakdown(db)


@router.get("/operational-status", response_model=OperationalStatusResponse)
def operational_status(db: Session = Depends(get_db)):
    return get_operational_status(db)


@router.get("/etf-performance", response_model=EtfPerformanceResponse)
def etf_performance(
    start_date: str | None = Query(None, description="YYYY-MM-DD"),
    db: Session = Depends(get_db)
):
    return get_etf_performance(db, start_date)


@router.get("/regime-stats", response_model=RegimeStatsResponse)
def regime_stats(
    start_date: str | None = Query(None, description="YYYY-MM-DD"),
    db: Session = Depends(get_db)
):
    return get_regime_stats(db, start_date)


@router.get("/weekly-decomposition", response_model=WeeklyDecompositionResponse)
def weekly_decomposition(db: Session = Depends(get_db)):
    return get_weekly_decomposition(db)

```

---


### `backend/modules/analytics/service.py`

```python
"""
Analytics service: decay history, correlation heatmap, drawdown, chronos bands.
"""
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session
from database.models import (BacktestResult, PriceCache, InferenceCache)
from config import (RATIOS, ETF_UNIVERSE, DISPLAY_START,
                    DEFAULT_BET_QUALITY, CRISIS_STATE_IDX,
                    DEFAULT_HRP_ALPHA, DEFAULT_K_SIGMOID,
                    DEFAULT_C_SOGLIA, DEFAULT_K_UP, DEFAULT_K_DOWN)


REGIME_NAMES = {
    0: "Growth",
    1: "Moderate Growth",
    2: "Consolidation",
    3: "Stress",
    4: "Crisis"
}


def get_operational_status(db: Session) -> dict:
    """Returns at-a-glance operational status for the header."""
    from modules.backtest.service import params_to_hash
    from modules.backtest.schemas import BacktestParams
    
    # Create default params object
    default_params = BacktestParams(
        bet_quality=DEFAULT_BET_QUALITY,
        hrp_alpha=DEFAULT_HRP_ALPHA,
        k_sigmoid=DEFAULT_K_SIGMOID,
        c_soglia=DEFAULT_C_SOGLIA,
        k_up=DEFAULT_K_UP,
        k_down=DEFAULT_K_DOWN
    )
    default_hash = params_to_hash(default_params)
    
    # Get the most recent Friday's data with default params
    row = (db.query(BacktestResult)
             .filter(BacktestResult.params_hash == default_hash)
             .order_by(BacktestResult.friday_date.desc())
             .first())
    
    if not row:
        return {
            "n_active_trades": 0,
            "regime_name": "N/D",
            "regime_id": 0,
            "is_crisis": False,
            "decay_value": 1.0,
            "last_friday": ""
        }
    
    regime_id = row.regime or 0
    return {
        "n_active_trades": row.n_trades or 0,
        "regime_name": REGIME_NAMES.get(regime_id, f"Stato {regime_id}"),
        "regime_id": regime_id,
        "is_crisis": bool(row.is_crisis),
        "decay_value": round(row.decay_value or 1.0, 4),
        "last_friday": row.friday_date or "",
    }


def get_decay_history(db: Session) -> dict:
    """
    Returns sigmoid decay + rolling correlation for each Friday
    in the backtest period.
    """
    rows = (db.query(BacktestResult)
              .filter(BacktestResult.friday_date >= DISPLAY_START)
              .order_by(BacktestResult.friday_date.asc())
              .all())

    if not rows:
        return {"series": []}

    # Compute rolling correlation from prices
    corr_map = _compute_rolling_correlation(db)

    seen = set()
    series = []
    for r in rows:
        if r.friday_date in seen:
            continue
        seen.add(r.friday_date)
        avg_corr = corr_map.get(r.friday_date, 0.0)
        series.append({
            "date": r.friday_date,
            "decay_value": round(r.decay_value or 1.0, 4),
            "avg_correlation": round(avg_corr, 4),
            "regime": r.regime or 0,
        })

    return {"series": series}


def _compute_rolling_correlation(db: Session) -> dict:
    """Compute 8-week rolling average pairwise correlation."""
    tradable = [t for t in ETF_UNIVERSE
                if t not in ("SH", "PSQ", "RWM", "VIXY", "FXE")]

    prices = {}
    for ticker in tradable:
        rows = (db.query(PriceCache.date, PriceCache.close)
                  .filter(PriceCache.ticker == ticker)
                  .order_by(PriceCache.date.asc())
                  .all())
        if rows:
            prices[ticker] = pd.Series(
                {r.date: r.close for r in rows}, dtype=float
            )

    if len(prices) < 5:
        return {}

    closes = pd.DataFrame(prices)
    closes.index = pd.to_datetime(closes.index)
    closes.sort_index(inplace=True)

    fridays = closes.index[closes.index.dayofweek == 4]
    weekly = closes.reindex(fridays, method="ffill")
    rets = weekly.pct_change().dropna()

    corr_map = {}
    for i in range(8, len(rets)):
        window = rets.iloc[i - 8:i]
        corr = window.corr()
        n = corr.shape[0]
        vals = [corr.iloc[r, c]
                for r in range(n)
                for c in range(r + 1, n)
                if not np.isnan(corr.iloc[r, c])]
        avg = float(np.mean(vals)) if vals else 0.0
        fri_str = str(rets.index[i].date())
        corr_map[fri_str] = avg

    return corr_map


WINDOW_DAYS = {
    "1w": 5,
    "1m": 21,
    "3m": 63,
    "6m": 126,
    "52w": 260,
}


def get_correlation_heatmap(db: Session, window: str = "52w",
                            ordering: str = "alphabetical") -> dict:
    """Returns 26x26 correlation matrix for tradable ETFs."""
    n_days = WINDOW_DAYS.get(window, 260)

    tradable = [t for t in ETF_UNIVERSE
                if t not in ("FXE",)][:26]

    prices = {}
    for ticker in tradable:
        rows = (db.query(PriceCache.date, PriceCache.close)
                  .filter(PriceCache.ticker == ticker)
                  .order_by(PriceCache.date.asc())
                  .all())
        if rows:
            prices[ticker] = pd.Series(
                {r.date: r.close for r in rows}, dtype=float
            )

    if len(prices) < 5:
        return {"tickers": [], "matrix": [], "as_of_date": "", "window": window,
                "avg_correlation": 0.0, "max_correlation": 0.0, "n_high_pairs": 0}

    closes = pd.DataFrame(prices)
    closes.index = pd.to_datetime(closes.index)
    closes.sort_index(inplace=True)

    rets = closes.pct_change().dropna()
    rets = rets.iloc[-n_days:] if len(rets) > n_days else rets

    corr = rets.corr()

    # Apply hierarchical ordering if requested
    if ordering == "hierarchical" and corr.shape[0] >= 3:
        try:
            from scipy.cluster.hierarchy import linkage, leaves_list
            from scipy.spatial.distance import squareform

            dist = 1 - corr.fillna(0).values
            np.fill_diagonal(dist, 0)
            dist = (dist + dist.T) / 2  # ensure symmetry
            dist = np.clip(dist, 0, None)  # no negative distances

            condensed = squareform(dist, checks=False)
            Z = linkage(condensed, method='ward')
            order = leaves_list(Z)

            ordered_cols = [corr.columns[i] for i in order]
            corr = corr.loc[ordered_cols, ordered_cols]
        except Exception as e:
            print(f"[analytics] Hierarchical ordering failed: {e}")

    tickers = list(corr.columns)
    matrix = corr.fillna(0).values.tolist()

    as_of = str(closes.index[-1].date()) if len(closes) > 0 else ""

    # Compute KPIs from upper triangle
    n_tickers = len(tickers)
    upper_vals = []
    for i in range(n_tickers):
        for j in range(i + 1, n_tickers):
            v = corr.iloc[i, j]
            if not np.isnan(v):
                upper_vals.append(v)
    
    avg_corr = float(np.mean(upper_vals)) if upper_vals else 0.0
    max_corr = float(max(abs(v) for v in upper_vals)) if upper_vals else 0.0
    n_high = sum(1 for v in upper_vals if abs(v) > 0.80)

    return {
        "tickers": tickers,
        "matrix": [[round(v, 4) for v in row] for row in matrix],
        "as_of_date": as_of,
        "window": window,
        "avg_correlation": round(avg_corr, 4),
        "max_correlation": round(max_corr, 4),
        "n_high_pairs": n_high,
    }


def get_drawdown(db: Session) -> dict:
    """Compute drawdown from ATH for normal, crisis, and combined modes."""
    rows = (db.query(BacktestResult)
              .filter(BacktestResult.friday_date >= DISPLAY_START)
              .order_by(BacktestResult.friday_date.asc())
              .all())

    if not rows:
        empty = {
            "current_drawdown_pct": 0.0, "max_drawdown_pct": 0.0,
            "days_since_peak": 0, "peak_date": "", "peak_value": 1.0,
            "current_value": 1.0
        }
        return {
            "normal": empty, "crisis": empty,
            "combined": empty, "as_of_date": "", "history": []
        }

    # Deduplicate by friday_date (take first params_hash)
    seen = {}
    for r in rows:
        if r.friday_date not in seen:
            seen[r.friday_date] = r

    sorted_rows = sorted(seen.values(), key=lambda r: r.friday_date)

    combined_dd = _compute_dd_from_rows(sorted_rows)
    
    # Compute drawdown history for the combined series
    history = []
    if sorted_rows:
        peak_val = sorted_rows[0].portfolio_value
        for r in sorted_rows:
            if r.portfolio_value > peak_val:
                peak_val = r.portfolio_value
            dd_pct = ((r.portfolio_value - peak_val) / peak_val) * 100 if peak_val > 0 else 0.0
            history.append({"date": r.friday_date, "drawdown_pct": round(dd_pct, 2)})
    
    normal_rows = [r for r in sorted_rows if not r.is_crisis]
    crisis_rows = [r for r in sorted_rows if r.is_crisis]

    normal_dd = _compute_dd_from_rows(normal_rows) if normal_rows else {
        "current_drawdown_pct": 0.0, "max_drawdown_pct": 0.0,
        "days_since_peak": 0, "peak_date": "", "peak_value": 1.0,
        "current_value": 1.0
    }
    crisis_dd = _compute_dd_from_rows(crisis_rows) if crisis_rows else {
        "current_drawdown_pct": 0.0, "max_drawdown_pct": 0.0,
        "days_since_peak": 0, "peak_date": "", "peak_value": 1.0,
        "current_value": 1.0
    }

    return {
        "normal": normal_dd,
        "crisis": crisis_dd,
        "combined": combined_dd,
        "as_of_date": sorted_rows[-1].friday_date if sorted_rows else "",
        "history": history,
    }


def _compute_dd_from_rows(rows) -> dict:
    if not rows:
        return {
            "current_drawdown_pct": 0.0, "max_drawdown_pct": 0.0,
            "days_since_peak": 0, "peak_date": "", "peak_value": 1.0,
            "current_value": 1.0
        }

    values = [r.portfolio_value for r in rows]
    dates = [r.friday_date for r in rows]

    peak_val = values[0]
    peak_date = dates[0]
    max_dd = 0.0

    for i, v in enumerate(values):
        if v > peak_val:
            peak_val = v
            peak_date = dates[i]
        dd = (v - peak_val) / peak_val
        if dd < max_dd:
            max_dd = dd

    current_val = values[-1]
    current_dd = (current_val - peak_val) / peak_val if peak_val > 0 else 0.0

    # Days since peak
    from datetime import datetime
    try:
        peak_dt = datetime.strptime(peak_date, "%Y-%m-%d")
        last_dt = datetime.strptime(dates[-1], "%Y-%m-%d")
        days_since = (last_dt - peak_dt).days
    except Exception:
        days_since = 0

    return {
        "current_drawdown_pct": round(current_dd * 100, 2),
        "max_drawdown_pct": round(max_dd * 100, 2),
        "days_since_peak": days_since,
        "peak_date": peak_date,
        "peak_value": round(peak_val, 6),
        "current_value": round(current_val, 6),
    }


def get_chronos_bands(db: Session, friday: str | None = None) -> dict:
    """
    Returns Chronos confidence bands for all ratios on a specific Friday.
    Uses normal approximation: band = median ± 1.645 * (width/2).
    """
    # Get available fridays
    all_fridays = (db.query(InferenceCache.friday_date)
                     .filter(InferenceCache.friday_date >= DISPLAY_START)
                     .distinct()
                     .order_by(InferenceCache.friday_date.desc())
                     .all())
    available_fridays = [r[0] for r in all_fridays]

    if friday is None:
        if available_fridays:
            friday = available_fridays[0]
        else:
            return {"friday_date": "", "available_fridays": [], "bands": []}

    inf_rows = (db.query(InferenceCache)
                  .filter(InferenceCache.friday_date == friday)
                  .all())

    if not inf_rows:
        return {"friday_date": friday, "available_fridays": available_fridays, "bands": []}

    # Get current ratio values
    ratio_values = {}
    for ratio_id, (num, den) in RATIOS.items():
        p_num = (db.query(PriceCache)
                   .filter(PriceCache.ticker == num,
                           PriceCache.date == friday)
                   .first())
        p_den = (db.query(PriceCache)
                   .filter(PriceCache.ticker == den,
                           PriceCache.date == friday)
                   .first())
        if p_num and p_den and p_den.close > 0 and p_num.close > 0:
            ratio_values[ratio_id] = float(
                np.log(p_num.close) - np.log(p_den.close)
            )

    bands = []
    for r in inf_rows:
        ratio_id = r.ratio_id
        if ratio_id not in RATIOS:
            continue
        num, den = RATIOS[ratio_id]

        median = r.chr_median_t5 or 0.0
        width = r.chr_width_t5 or 0.0
        sigma = abs(width) / 2.0
        upper = median + 1.645 * sigma
        lower = median - 1.645 * sigma

        cur_val = ratio_values.get(ratio_id, 0.0)
        tfm_t5 = r.tfm_t5  # None if not available

        # Direction
        tfm_val = tfm_t5 if tfm_t5 is not None else 0.0
        if tfm_val > cur_val:
            direction = "LONG_NUM"
        else:
            direction = "LONG_DEN"

        # Active?
        bq = max(0.0, min(1.0, 1.0 - abs(width)))
        is_active = bq >= DEFAULT_BET_QUALITY

        # TFM projection: BULLISH if tfm_t5 > current, BEARISH if <
        tfm_projection = None
        if tfm_t5 is not None and cur_val != 0.0:
            if abs(tfm_t5 - cur_val) > 1e-8:
                tfm_projection = "BULLISH" if tfm_t5 > cur_val else "BEARISH"

        bands.append({
            "ratio_id": ratio_id,
            "numerator": num,
            "denominator": den,
            "current_value": round(cur_val, 6),
            "median": round(median, 6),
            "upper_95": round(upper, 6),
            "lower_5": round(lower, 6),
            "tfm_t5": round(tfm_t5, 6) if tfm_t5 is not None else None,
            "tfm_projection": tfm_projection,
            "direction": direction,
            "is_active": is_active,
        })

    bands.sort(key=lambda b: b["ratio_id"])

    return {"friday_date": friday, "available_fridays": available_fridays, "bands": bands}


def get_yearly_breakdown(db: Session) -> dict:
    """Compute per-year performance breakdown."""
    from modules.backtest.service import params_to_hash
    from modules.backtest.schemas import BacktestParams
    from config import (DEFAULT_BET_QUALITY, DEFAULT_HRP_ALPHA,
                        DEFAULT_K_SIGMOID, DEFAULT_C_SOGLIA,
                        DEFAULT_K_UP, DEFAULT_K_DOWN)
    
    default_params = BacktestParams(
        bet_quality=DEFAULT_BET_QUALITY, hrp_alpha=DEFAULT_HRP_ALPHA,
        k_sigmoid=DEFAULT_K_SIGMOID, c_soglia=DEFAULT_C_SOGLIA,
        k_up=DEFAULT_K_UP, k_down=DEFAULT_K_DOWN
    )
    default_hash = params_to_hash(default_params)
    
    rows = (db.query(BacktestResult)
              .filter(BacktestResult.params_hash == default_hash)
              .order_by(BacktestResult.friday_date.asc())
              .all())
    
    if not rows:
        return {"years": []}
    
    # Group by year
    from collections import defaultdict
    by_year = defaultdict(list)
    for r in rows:
        year = int(r.friday_date[:4])
        by_year[year].append(r)
    
    # Get SPY prices
    spy_rows = (db.query(PriceCache)
                  .filter(PriceCache.ticker == "SPY")
                  .order_by(PriceCache.date.asc())
                  .all())
    spy_prices = {r.date: r.close for r in spy_rows}
    
    years_data = []
    for year in sorted(by_year.keys()):
        year_rows = by_year[year]
        if len(year_rows) < 2:
            continue
        
        # Normalize portfolio values to start at 1.0
        base_val = year_rows[0].portfolio_value
        if base_val <= 0:
            continue
        norm_values = [r.portfolio_value / base_val for r in year_rows]
        weekly_rets = pd.Series([r.weekly_return for r in year_rows])
        
        n = len(norm_values)
        pv = pd.Series(norm_values)
        tot_ret = pv.iloc[-1] - 1
        cagr = (1 + tot_ret) ** (52 / n) - 1 if n > 1 else 0
        sharpe = (weekly_rets.mean() * 52) / (weekly_rets.std() * np.sqrt(52)) if weekly_rets.std() > 0 else 0
        running_max = pv.cummax()
        max_dd = ((pv - running_max) / running_max).min()
        
        # SPY for same dates
        spy_vals = []
        for r in year_rows:
            if r.friday_date in spy_prices:
                spy_vals.append(spy_prices[r.friday_date])
        
        spy_cagr = spy_sharpe = spy_max_dd = spy_tot_ret = 0.0
        if len(spy_vals) >= 2:
            spy_base = spy_vals[0]
            spy_norm = pd.Series([v / spy_base for v in spy_vals])
            spy_tot_ret = spy_norm.iloc[-1] - 1
            spy_cagr = (1 + spy_tot_ret) ** (52 / len(spy_norm)) - 1 if len(spy_norm) > 1 else 0
            spy_wr = spy_norm.pct_change().dropna()
            spy_sharpe = (spy_wr.mean() * 52) / (spy_wr.std() * np.sqrt(52)) if spy_wr.std() > 0 else 0
            spy_running = spy_norm.cummax()
            spy_max_dd = ((spy_norm - spy_running) / spy_running).min()
        
        years_data.append({
            "year": year,
            "cagr": round(float(cagr), 4),
            "sharpe": round(float(sharpe), 4),
            "max_drawdown": round(float(max_dd), 4),
            "total_return": round(float(tot_ret), 4),
            "n_weeks": n,
            "spy_cagr": round(float(spy_cagr), 4),
            "spy_sharpe": round(float(spy_sharpe), 4),
            "spy_max_drawdown": round(float(spy_max_dd), 4),
            "spy_total_return": round(float(spy_tot_ret), 4),
        })
    
    return {"years": years_data}


# ────────────────────────────────────────────────────────────
# Task 1.2: Per-ETF performance
# ────────────────────────────────────────────────────────────

def get_etf_performance(db: Session, start_date: str | None = None) -> dict:
    """
    For each ETF, compute algo cumulative return (when it was signalled),
    buy-and-hold return, alpha, and trade count.
    """
    from modules.signals.service import get_weekly_signals, get_available_fridays

    effective_start = start_date or DISPLAY_START

    # Get available fridays in period (sorted desc)
    all_fridays = get_available_fridays(db)
    fridays_in_range = sorted(
        [f for f in all_fridays if f >= effective_start]
    )

    if len(fridays_in_range) < 2:
        return {"start_date": effective_start, "end_date": "", "etfs": []}

    # Accumulate per-ticker returns
    from collections import defaultdict
    ticker_returns = defaultdict(list)  # ticker -> list of weekly returns

    for i in range(len(fridays_in_range) - 1):
        fri = fridays_in_range[i]
        next_fri = fridays_in_range[i + 1]

        sigs = get_weekly_signals(db, fri)
        for s in sigs.get("signals", []):
            if not s.get("is_active") or not s.get("long_ticker"):
                continue
            tick = s["long_ticker"]
            p0 = (db.query(PriceCache)
                     .filter(PriceCache.ticker == tick,
                             PriceCache.date == fri)
                     .first())
            p1 = (db.query(PriceCache)
                     .filter(PriceCache.ticker == tick,
                             PriceCache.date == next_fri)
                     .first())
            if p0 and p1 and p0.close and p0.close > 0:
                ret = (p1.close - p0.close) / p0.close
                ticker_returns[tick].append(ret)

    # B&H for each ETF
    first_fri = fridays_in_range[0]
    last_fri = fridays_in_range[-1]

    etfs = []
    all_tickers = sorted(set(
        list(ticker_returns.keys()) + ETF_UNIVERSE
    ))

    for tick in all_tickers:
        rets = ticker_returns.get(tick, [])
        if rets:
            cum = 1.0
            for r in rets:
                cum *= (1 + r)
            algo_ret = round(cum - 1, 6)
        else:
            algo_ret = 0.0

        # B&H
        p_start = (db.query(PriceCache)
                     .filter(PriceCache.ticker == tick,
                             PriceCache.date >= first_fri)
                     .order_by(PriceCache.date.asc())
                     .first())
        p_end = (db.query(PriceCache)
                   .filter(PriceCache.ticker == tick,
                           PriceCache.date <= last_fri)
                   .order_by(PriceCache.date.desc())
                   .first())
        if p_start and p_end and p_start.close and p_start.close > 0:
            bh_ret = round((p_end.close - p_start.close) / p_start.close, 6)
        else:
            bh_ret = 0.0

        n_trades = len(rets)
        alpha = round(algo_ret - bh_ret, 6) if n_trades > 0 else 0.0

        if n_trades > 0 or tick in ETF_UNIVERSE:
            etfs.append({
                "ticker": tick,
                "algo_return": algo_ret,
                "bh_return": bh_ret,
                "alpha": alpha,
                "n_trades": n_trades,
            })

    etfs.sort(key=lambda x: x["alpha"], reverse=True)

    return {
        "start_date": effective_start,
        "end_date": last_fri,
        "etfs": etfs,
    }


# ────────────────────────────────────────────────────────────
# Task 1.3: HMM Regime stats
# ────────────────────────────────────────────────────────────

def get_regime_stats(db: Session, start_date: str | None = None) -> dict:
    effective_start = start_date or DISPLAY_START
    rows = (db.query(BacktestResult)
              .filter(BacktestResult.friday_date >= effective_start)
              .all())

    # Deduplicate by friday_date (first params_hash encountered)
    seen = {}
    for r in rows:
        if r.friday_date not in seen:
            seen[r.friday_date] = r
    deduped = list(seen.values())

    from collections import defaultdict
    regime_data = defaultdict(list)
    for r in deduped:
        regime_data[r.regime].append(r)

    stats = []
    for regime_id in range(5):
        rrows = regime_data.get(regime_id, [])
        if not rrows:
            stats.append({
                "regime_id": regime_id,
                "regime_name": REGIME_NAMES.get(regime_id, f"Stato {regime_id}"),
                "n_weeks": 0,
                "win_rate": 0.0,
                "avg_return": 0.0,
                "total_trades": 0,
            })
            continue
        returns = [r.weekly_return for r in rrows
                   if r.weekly_return is not None]
        win_rate = (sum(1 for r in returns if r > 0) / len(returns)
                    if returns else 0.0)
        avg_ret = sum(returns) / len(returns) if returns else 0.0
        total_trades = sum(r.n_trades or 0 for r in rrows)
        stats.append({
            "regime_id": regime_id,
            "regime_name": REGIME_NAMES.get(regime_id, f"Stato {regime_id}"),
            "n_weeks": len(rrows),
            "win_rate": round(win_rate, 4),
            "avg_return": round(avg_ret, 6),
            "total_trades": total_trades,
        })

    return {"start_date": effective_start, "regimes": stats}


# ────────────────────────────────────────────────────────────
# Task 1.5: Weekly decomposition
# ────────────────────────────────────────────────────────────

def get_weekly_decomposition(db: Session) -> dict:
    """Per-ticker breakdown of the last completed week's return."""
    from modules.signals.service import (get_available_fridays,
                                          get_weekly_signals)

    available = get_available_fridays(db)
    if len(available) < 2:
        return {"friday_date": "", "next_friday": "",
                "contributions": [], "total_return": 0.0}

    last_friday = available[0]
    prev_friday = available[1]

    sigs_data = get_weekly_signals(db, prev_friday)
    active_tickers = [
        s["long_ticker"]
        for s in sigs_data.get("signals", [])
        if s.get("is_active") and s.get("long_ticker")
    ]

    if not active_tickers:
        return {"friday_date": prev_friday, "next_friday": last_friday,
                "contributions": [], "total_return": 0.0}

    # Deduplicate tickers (multiple ratios can point to same ETF)
    unique_tickers = list(dict.fromkeys(active_tickers))
    n = len(unique_tickers)
    weight = 1.0 / n

    contributions = []
    total = 0.0
    for ticker in unique_tickers:
        p0 = (db.query(PriceCache)
                 .filter(PriceCache.ticker == ticker,
                         PriceCache.date == prev_friday)
                 .first())
        p1 = (db.query(PriceCache)
                 .filter(PriceCache.ticker == ticker,
                         PriceCache.date == last_friday)
                 .first())
        if p0 and p1 and p0.close and p0.close > 0:
            ret = (p1.close - p0.close) / p0.close
        else:
            ret = 0.0
        contribution = weight * ret
        total += contribution
        contributions.append({
            "ticker": ticker,
            "weight": round(weight, 4),
            "return_pct": round(ret, 6),
            "contribution": round(contribution, 6),
        })

    contributions.sort(key=lambda x: x["contribution"], reverse=True)

    return {
        "friday_date": prev_friday,
        "next_friday": last_friday,
        "contributions": contributions,
        "total_return": round(total, 6),
    }

```

---


### `backend/modules/backtest/__init__.py`

```python
# Package init for backtest

```

---


### `backend/modules/backtest/controller.py`

```python
from fastapi import APIRouter, Depends, BackgroundTasks, Query
from sqlalchemy.orm import Session
from database.connection import get_db
from modules.backtest.service import get_or_compute_backtest
from modules.backtest.schemas import BacktestParams, BacktestResponseDTO

router = APIRouter()

@router.post("/compute", response_model=BacktestResponseDTO)
def compute_backtest(
    params: BacktestParams,
    background_tasks: BackgroundTasks,
    start_date: str | None = Query(None, description="YYYY-MM-DD override"),
    db: Session = Depends(get_db)
):
    """
    Restituisce il backtest per i parametri dati.
    Se già in cache lo restituisce immediatamente.
    Se non in cache lo calcola (può richiedere 10-30 secondi).
    """
    if start_date:
        params.start_date = start_date
    return get_or_compute_backtest(params, db)


@router.get("/default", response_model=BacktestResponseDTO)
def default_backtest(
    start_date: str | None = Query(None, description="YYYY-MM-DD override"),
    db: Session = Depends(get_db)
):
    """
    Restituisce sempre il backtest con i parametri originali della tesi.
    """
    from config import (DEFAULT_BET_QUALITY, DEFAULT_HRP_ALPHA,
                        DEFAULT_K_SIGMOID, DEFAULT_C_SOGLIA,
                        DEFAULT_K_UP, DEFAULT_K_DOWN)
    params = BacktestParams(
        bet_quality=DEFAULT_BET_QUALITY,
        hrp_alpha=DEFAULT_HRP_ALPHA,
        k_sigmoid=DEFAULT_K_SIGMOID,
        c_soglia=DEFAULT_C_SOGLIA,
        k_up=DEFAULT_K_UP,
        k_down=DEFAULT_K_DOWN,
        start_date=start_date,
    )
    return get_or_compute_backtest(params, db)

```

---


### `backend/modules/backtest/schemas.py`

```python
from pydantic import BaseModel
from typing import Optional

class BacktestParams(BaseModel):
    bet_quality: float = 0.50
    hrp_alpha:   float = 0.50
    k_sigmoid:   float = 10.0
    c_soglia:    float = 0.50
    k_up:        float = 1.25
    k_down:      float = 1.50
    start_date:  str | None = None

class WeeklyPoint(BaseModel):
    date:             str
    portfolio_value:  float
    weekly_return:    float
    regime:           int
    decay_value:      float
    n_trades:         int
    is_crisis:        bool

class BacktestResponseDTO(BaseModel):
    params_hash:   str
    is_default:    bool
    series:        list[WeeklyPoint]
    cagr:          float
    sharpe:        float
    max_drawdown:  float
    calmar:        float
    total_return:  float
    n_crisis_weeks: int
    n_normal_weeks: int
    spy_series:    list[dict]
    spy_cagr:      float = 0.0
    spy_sharpe:    float = 0.0
    spy_max_drawdown: float = 0.0
    spy_calmar:    float = 0.0
    spy_total_return: float = 0.0

```

---


### `backend/modules/backtest/service.py`

```python
import hashlib
import json
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session
from database.models import BacktestResult, SystemParams, PriceCache, InferenceCache
from modules.backtest.schemas import BacktestParams
from config import (RATIOS, CRISIS_BASKET, DISPLAY_START, WARMUP_START,
                    CRISIS_STATE_IDX, DEFAULT_BET_QUALITY,
                    DEFAULT_HRP_ALPHA, DEFAULT_K_SIGMOID,
                    DEFAULT_C_SOGLIA, DEFAULT_K_UP, DEFAULT_K_DOWN)


def params_to_hash(params: BacktestParams) -> str:
    d = params.model_dump()
    # Include start_date in hash so different periods get different cache
    d["start_date"] = d.get("start_date") or DISPLAY_START
    key = json.dumps(d, sort_keys=True)
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def is_default_params(params: BacktestParams) -> bool:
    return (
        params.bet_quality == DEFAULT_BET_QUALITY and
        params.hrp_alpha   == DEFAULT_HRP_ALPHA   and
        params.k_sigmoid   == DEFAULT_K_SIGMOID   and
        params.c_soglia    == DEFAULT_C_SOGLIA     and
        params.k_up        == DEFAULT_K_UP         and
        params.k_down      == DEFAULT_K_DOWN
    )


def get_or_compute_backtest(params: BacktestParams,
                              db: Session) -> dict:
    """
    Se il backtest con questi parametri è già in DB lo restituisce.
    Altrimenti lo calcola, lo salva e lo restituisce.
    """
    effective_start = params.start_date or DISPLAY_START

    # For historical periods, ensure we have prices and inferences
    if effective_start < "2024-01-01":
        _ensure_historical_prices(effective_start, db)
        _load_historical_inferences(db)

    params_hash = params_to_hash(params)

    cached = (db.query(BacktestResult)
                .filter(BacktestResult.params_hash == params_hash)
                .order_by(BacktestResult.friday_date.asc())
                .all())

    if cached:
        return _rows_to_response(cached, params_hash,
                                  is_default_params(params), db,
                                  effective_start)

    # Calcola e salva
    result = _compute_backtest(params, db)
    _save_backtest(result, params, params_hash, db)
    return _rows_to_response(
        db.query(BacktestResult)
          .filter(BacktestResult.params_hash == params_hash)
          .order_by(BacktestResult.friday_date.asc())
          .all(),
        params_hash, is_default_params(params), db,
        effective_start
    )


def _get_prices_from_db(ticker: str, db: Session) -> pd.Series:
    rows = (db.query(PriceCache)
              .filter(PriceCache.ticker == ticker)
              .order_by(PriceCache.date.asc())
              .all())
    if not rows:
        return pd.Series(dtype=float)
    idx  = pd.to_datetime([r.date for r in rows])
    vals = [r.close for r in rows]
    return pd.Series(vals, index=idx, name=ticker)


def _get_all_prices(db: Session) -> dict:
    from config import ETF_UNIVERSE
    all_tickers = list(set(ETF_UNIVERSE + ["VIX", "FXE"]))
    prices = {}
    for ticker in all_tickers:
        rows = (db.query(PriceCache)
                  .filter(PriceCache.ticker == ticker)
                  .order_by(PriceCache.date.asc())
                  .all())
        if not rows:
            continue
        idx = pd.to_datetime([r.date for r in rows])
        prices[ticker] = pd.DataFrame({
            "Close": [r.close for r in rows],
            "High":  [r.high if r.high else r.close for r in rows],
            "Low":   [r.low if r.low else r.close for r in rows],
        }, index=idx)
    return prices


def _get_fridays(prices: dict) -> pd.DatetimeIndex:
    spy = prices.get("SPY")
    if spy is None:
        return pd.DatetimeIndex([])
    return spy.index[spy.index.dayofweek == 4]


def _ensure_historical_prices(start_date: str, db: Session):
    """
    If start_date is before what we have in PriceCache, download
    from yfinance for all tickers back to start_date.
    """
    from config import ETF_UNIVERSE

    earliest = (db.query(PriceCache.date)
                  .order_by(PriceCache.date.asc())
                  .first())
    if earliest and earliest[0] <= start_date:
        return  # already have data far enough back

    all_tickers = list(set(ETF_UNIVERSE + ["FXE"]))
    print(f"[backtest] Downloading historical prices from {start_date}...")

    try:
        import yfinance as yf
        data = yf.download(
            all_tickers, start=start_date, auto_adjust=True,
            progress=False, threads=True
        )
        if data.empty:
            print("[backtest] No historical data returned from yfinance.")
            return

        # yf.download with multiple tickers returns MultiIndex columns
        if isinstance(data.columns, pd.MultiIndex):
            close_df = data["Close"] if "Close" in data.columns.get_level_values(0) else None
            high_df = data.get("High") if hasattr(data, "get") else data["High"] if "High" in data.columns.get_level_values(0) else None
            low_df = data.get("Low") if hasattr(data, "get") else data["Low"] if "Low" in data.columns.get_level_values(0) else None
            vol_df = data.get("Volume") if hasattr(data, "get") else data["Volume"] if "Volume" in data.columns.get_level_values(0) else None
        else:
            # Single ticker fallback
            close_df = data[["Close"]].rename(columns={"Close": all_tickers[0]})
            high_df = data[["High"]].rename(columns={"High": all_tickers[0]}) if "High" in data.columns else None
            low_df = data[["Low"]].rename(columns={"Low": all_tickers[0]}) if "Low" in data.columns else None
            vol_df = data[["Volume"]].rename(columns={"Volume": all_tickers[0]}) if "Volume" in data.columns else None

        if close_df is None:
            return

        count = 0
        for ticker in all_tickers:
            if ticker not in close_df.columns:
                continue
            ts = close_df[ticker].dropna()
            for dt, close_val in ts.items():
                date_str = str(dt.date()) if hasattr(dt, "date") else str(dt)[:10]
                high_val = float(high_df[ticker].get(dt, close_val)) if high_df is not None and ticker in high_df.columns else None
                low_val = float(low_df[ticker].get(dt, close_val)) if low_df is not None and ticker in low_df.columns else None
                vol_val = float(vol_df[ticker].get(dt, 0)) if vol_df is not None and ticker in vol_df.columns else None

                existing = (db.query(PriceCache)
                              .filter(PriceCache.ticker == ticker,
                                      PriceCache.date == date_str)
                              .first())
                if existing:
                    continue

                db.add(PriceCache(
                    ticker=ticker,
                    date=date_str,
                    open=float(close_val),
                    high=high_val,
                    low=low_val,
                    close=float(close_val),
                    volume=vol_val,
                ))
                count += 1

        db.commit()
        print(f"[backtest] Inserted {count} historical price rows.")
    except Exception as e:
        print(f"[backtest] Historical price download error: {e}")
        db.rollback()


def _load_historical_inferences(db: Session):
    """
    If InferenceCache lacks data before DISPLAY_START, load from the
    historical parquet file on Drive (read-only).
    """
    from config import INFERENCE_PATH

    # Check if we already have pre-DISPLAY_START data
    pre_display = (db.query(InferenceCache)
                     .filter(InferenceCache.friday_date < DISPLAY_START)
                     .first())
    if pre_display:
        return  # already loaded

    try:
        df = pd.read_parquet(INFERENCE_PATH)
        print(f"[backtest] Loading historical inferences from Drive ({len(df)} rows)...")

        count = 0
        for _, row in df.iterrows():
            date_val = row.get("Date")
            if date_val is None:
                continue
            if isinstance(date_val, pd.Timestamp):
                friday_str = str(date_val.date())
            else:
                friday_str = str(date_val)

            ratio_id = row.get("Ratio", "")
            if not ratio_id:
                continue
            ratio_id = str(ratio_id).split("_")[0]

            # Only insert if not already present
            existing = (db.query(InferenceCache)
                          .filter(InferenceCache.friday_date == friday_str,
                                  InferenceCache.ratio_id == ratio_id)
                          .first())
            if existing:
                continue

            db.add(InferenceCache(
                friday_date=friday_str,
                ratio_id=str(ratio_id),
                tfm_t1=float(row.get("TFM_t1", 0)) if not pd.isna(row.get("TFM_t1", np.nan)) else None,
                tfm_t5=float(row.get("TFM_t5", 0)) if not pd.isna(row.get("TFM_t5", np.nan)) else None,
                tfm_t20=float(row.get("TFM_t20", 0)) if not pd.isna(row.get("TFM_t20", np.nan)) else None,
                chr_median_t5=float(row.get("CHR_Median_t5", 0)) if not pd.isna(row.get("CHR_Median_t5", np.nan)) else None,
                chr_width_t5=float(row.get("CHR_Width_t5", 0)) if not pd.isna(row.get("CHR_Width_t5", np.nan)) else None,
            ))
            count += 1

        db.commit()
        print(f"[backtest] Loaded {count} historical inference rows.")
    except Exception as e:
        print(f"[backtest] Historical inference load error: {e}")
        db.rollback()


def _compute_backtest(params: BacktestParams, db: Session) -> list:
    """
    Esegue il backtest completo con i params dati.
    Usa params.start_date o DISPLAY_START come inizio.
    """
    from modules.features.service import (compute_log_ratios,
                                           compute_ml_features)
    from modules.hmm.service import (compute_hmm_features,
                                      run_hmm_inference)
    from modules.inference.service import load_inference_cache

    effective_start = params.start_date or DISPLAY_START

    prices  = _get_all_prices(db)
    fridays = _get_fridays(prices)

    if len(fridays) == 0:
        return []

    log_ratios   = compute_log_ratios(prices)
    ml_features  = compute_ml_features(prices, log_ratios)
    hmm_feat     = compute_hmm_features(prices, fridays)
    regimes      = run_hmm_inference(hmm_feat)
    decay        = _compute_decay(prices, fridays, params)
    inf_cache    = load_inference_cache(db)

    display_fridays = fridays[fridays >= pd.Timestamp(effective_start)]

    results      = []
    port_value   = 1.0

    for i, friday in enumerate(display_fridays[:-1]):
        next_friday = display_fridays[i + 1]
        friday_str  = str(friday.date())

        if friday not in regimes.index:
            continue

        regime    = int(regimes.loc[friday, "Regime_Final"])
        decay_val = float(decay.get(friday, 1.0))
        is_crisis = (regime == CRISIS_STATE_IDX)

        if is_crisis:
            week_ret = _crisis_basket_return(
                prices, friday, next_friday
            )
            n_trades = len(CRISIS_BASKET)
        else:
            week_ret, n_trades = _normal_week_return(
                prices, log_ratios, ml_features,
                regimes, inf_cache, friday, next_friday,
                fridays, params, decay_val
            )

        port_value *= (1 + week_ret)

        results.append({
            "friday_date":     friday_str,
            "portfolio_value": round(port_value, 6),
            "weekly_return":   round(week_ret, 6),
            "regime":          regime,
            "decay_value":     round(decay_val, 4),
            "n_trades":        n_trades,
            "is_crisis":       is_crisis,
        })

    return results


def _crisis_basket_return(prices, entry, exit_) -> float:
    ret = 0.0
    for ticker, w in CRISIS_BASKET.items():
        if ticker in prices:
            try:
                p0 = prices[ticker]["Close"].loc[entry]
                p1 = prices[ticker]["Close"].loc[exit_]
                ret += w * (p1 - p0) / p0
            except KeyError:
                pass
    return ret


def _normal_week_return(prices, log_ratios, ml_features,
                         regimes, inf_cache, friday,
                         next_friday, fridays, params,
                         decay_val) -> tuple:
    from modules.meta_labeler.service import compute_bet_quality
    from modules.hrp.service import compute_blended_weights

    active_trades = []

    for ratio_id, (num, den) in RATIOS.items():
        if ratio_id not in log_ratios.columns:
            continue
        if friday not in log_ratios.index:
            continue

        key = (str(friday.date()), ratio_id)
        if key not in inf_cache:
            continue

        inferences = inf_cache[key]
        tfm_t5     = inferences.get("tfm_t5")
        if tfm_t5 is None or np.isnan(tfm_t5):
            continue

        cur_ratio  = log_ratios.loc[friday, ratio_id]
        long_tick  = num if tfm_t5 > cur_ratio else den

        if friday not in ml_features.index:
            continue

        bq, admitted = compute_bet_quality(
            ml_features.loc[friday],
            inferences, ratio_id,
            params.bet_quality
        )

        if admitted:
            active_trades.append({
                "long_ticker": long_tick,
                "bet_quality": bq
            })

    if not active_trades:
        return 0.0, 0

    active_tickers = list({t["long_ticker"] for t in active_trades})
    window_rets    = pd.DataFrame({
        t: prices[t]["Close"]
             .reindex(fridays[fridays <= friday][-53:])
             .pct_change()
        for t in active_tickers if t in prices
    }).dropna()

    weights = compute_blended_weights(
        window_rets, active_tickers, params.hrp_alpha
    )

    # Compute per-ticker weekly sigma for TP/SL levels
    ticker_sigma = {}
    if window_rets.shape[0] >= 4:
        ticker_sigma = window_rets.std().to_dict()

    port_ret = 0.0
    for t in active_trades:
        tick = t["long_ticker"]
        w = weights.get(tick, 0)
        sigma = ticker_sigma.get(tick, 0.0)
        if sigma > 0 and params.k_up > 0 and params.k_down > 0:
            ret = _weekly_ret_with_tpsl(
                prices, tick, friday, next_friday,
                params.k_up, params.k_down, sigma
            )
        else:
            ret = _weekly_ret(prices, tick, friday, next_friday)
        port_ret += w * ret

    return port_ret * decay_val, len(active_trades)


def _weekly_ret(prices, ticker, entry, exit_) -> float:
    try:
        p0 = prices[ticker]["Close"].loc[entry]
        p1 = prices[ticker]["Close"].loc[exit_]
        return (p1 - p0) / p0
    except (KeyError, ZeroDivisionError):
        return 0.0


def _weekly_ret_with_tpsl(prices, ticker, entry, exit_,
                          k_up, k_down, weekly_sigma) -> float:
    """
    Rendimento settimanale con Take Profit / Stop Loss intra-settimanale.
    TP = entry * (1 + k_up * sigma), SL = entry * (1 - k_down * sigma).
    Controlla giorno per giorno High/Low tra entry e exit.
    """
    try:
        p0 = prices[ticker]["Close"].loc[entry]
    except KeyError:
        return 0.0

    if p0 == 0 or weekly_sigma <= 0:
        return _weekly_ret(prices, ticker, entry, exit_)

    tp_level = p0 * (1 + k_up * weekly_sigma)
    sl_level = p0 * (1 - k_down * weekly_sigma)

    df = prices[ticker]
    mask = (df.index > entry) & (df.index <= exit_)
    intra_days = df.loc[mask]

    for _, row in intra_days.iterrows():
        day_high = row.get("High", row["Close"])
        day_low  = row.get("Low", row["Close"])

        # Stop Loss hit first (conservative: assume SL triggers before TP on same day)
        if day_low <= sl_level:
            return (sl_level - p0) / p0
        # Take Profit hit
        if day_high >= tp_level:
            return (tp_level - p0) / p0

    # No TP/SL triggered → hold to end of week
    try:
        p1 = prices[ticker]["Close"].loc[exit_]
        return (p1 - p0) / p0
    except KeyError:
        return 0.0


def _compute_decay(prices, fridays, params) -> pd.Series:
    from config import ETF_UNIVERSE
    closes = pd.DataFrame({
        t: prices[t]["Close"]
        for t in ETF_UNIVERSE if t in prices
    }).reindex(fridays, method="ffill")

    weekly_rets = closes.pct_change()
    decay = {}

    for i, friday in enumerate(fridays):
        if i < 8:
            decay[friday] = 1.0
            continue
        window = weekly_rets.iloc[i-8:i]
        corr   = window.corr()
        n      = corr.shape[0]
        vals   = [corr.iloc[r, c]
                  for r in range(n)
                  for c in range(r+1, n)
                  if not np.isnan(corr.iloc[r, c])]
        avg_c  = np.mean(vals) if vals else 0.0
        decay[friday] = 1.0 / (
            1.0 + np.exp(params.k_sigmoid * (avg_c - params.c_soglia))
        )

    return pd.Series(decay)


def _save_backtest(rows: list, params: BacktestParams,
                    params_hash: str, db: Session):
    # Salva params
    if not db.get(SystemParams, params_hash):
        db.add(SystemParams(
            params_hash=params_hash,
            bet_quality=params.bet_quality,
            hrp_alpha=params.hrp_alpha,
            k_sigmoid=params.k_sigmoid,
            c_soglia=params.c_soglia,
            k_up=params.k_up,
            k_down=params.k_down,
            is_default=is_default_params(params)
        ))

    series = pd.Series([r["weekly_return"] for r in rows])
    cagr, sharpe, max_dd, calmar, tot_ret = _compute_metrics(
        [r["portfolio_value"] for r in rows], series
    )

    for r in rows:
        db.merge(BacktestResult(
            friday_date=r["friday_date"],
            params_hash=params_hash,
            portfolio_value=r["portfolio_value"],
            weekly_return=r["weekly_return"],
            regime=r["regime"],
            decay_value=r["decay_value"],
            n_trades=r["n_trades"],
            is_crisis=r["is_crisis"],
            cagr=cagr,
            sharpe=sharpe,
            max_drawdown=max_dd,
            calmar=calmar,
            total_return=tot_ret,
        ))
    db.commit()


def _compute_metrics(portfolio_values, weekly_returns):
    pv      = pd.Series(portfolio_values)
    wr      = weekly_returns
    n       = len(pv)
    tot_ret = pv.iloc[-1] - 1 if n > 0 else 0
    cagr    = (1 + tot_ret) ** (52 / n) - 1 if n > 1 else 0
    sharpe  = (wr.mean() * 52) / (wr.std() * np.sqrt(52)) \
              if wr.std() > 0 else 0
    running = pv.cummax()
    dd      = ((pv - running) / running).min()
    calmar  = cagr / abs(dd) if dd != 0 else 0
    return round(cagr,4), round(sharpe,4), round(dd,4), \
           round(calmar,4), round(tot_ret,4)


def _rows_to_response(rows, params_hash, is_default, db,
                      effective_start=None) -> dict:
    if not rows:
        return {
            "params_hash": params_hash,
            "is_default": is_default,
            "series": [], "cagr": 0, "sharpe": 0,
            "max_drawdown": 0, "calmar": 0,
            "total_return": 0, "n_crisis_weeks": 0,
            "n_normal_weeks": 0, "spy_series": [],
            "spy_cagr": 0, "spy_sharpe": 0,
            "spy_max_drawdown": 0, "spy_calmar": 0,
            "spy_total_return": 0,
        }

    series = [
        {"date": r.friday_date,
         "portfolio_value": r.portfolio_value,
         "weekly_return": r.weekly_return,
         "regime": r.regime,
         "decay_value": r.decay_value,
         "n_trades": r.n_trades,
         "is_crisis": r.is_crisis}
        for r in rows
    ]

    start = effective_start or DISPLAY_START
    spy_series = _get_spy_series(db, rows, start)
    spy_cagr, spy_sharpe, spy_max_dd, spy_calmar, spy_tot_ret = _compute_spy_metrics(spy_series)

    return {
        "params_hash":    params_hash,
        "is_default":     is_default,
        "series":         series,
        "cagr":           rows[-1].cagr,
        "sharpe":         rows[-1].sharpe,
        "max_drawdown":   rows[-1].max_drawdown,
        "calmar":         rows[-1].calmar,
        "total_return":   rows[-1].total_return,
        "n_crisis_weeks": sum(1 for r in rows if r.is_crisis),
        "n_normal_weeks": sum(1 for r in rows if not r.is_crisis),
        "spy_series":     spy_series,
        "spy_cagr":       spy_cagr,
        "spy_sharpe":     spy_sharpe,
        "spy_max_drawdown": spy_max_dd,
        "spy_calmar":     spy_calmar,
        "spy_total_return": spy_tot_ret,
    }


def _get_spy_series(db: Session, backtest_rows=None,
                    effective_start=None) -> list:
    start = effective_start or DISPLAY_START
    rows = (db.query(PriceCache)
              .filter(PriceCache.ticker == "SPY",
                      PriceCache.date >= start)
              .order_by(PriceCache.date.asc())
              .all())
    if not rows:
        return []
    # Filter to Fridays only to match equity curve
    friday_rows = [r for r in rows
                   if pd.Timestamp(r.date).dayofweek == 4]
    if not friday_rows:
        friday_rows = rows  # fallback to all days

    # Align with backtest dates if available
    if backtest_rows:
        bt_dates = {r.friday_date for r in backtest_rows}
        friday_rows = [r for r in friday_rows if r.date in bt_dates]
        if not friday_rows:
            return []

    base = friday_rows[0].close
    return [{"date": r.date,
             "value": round(r.close / base, 6)}
            for r in friday_rows]


def _compute_spy_metrics(spy_series: list) -> tuple:
    """Compute CAGR, Sharpe, MaxDD, Calmar, TotalReturn for SPY B&H."""
    if len(spy_series) < 2:
        return 0.0, 0.0, 0.0, 0.0, 0.0

    values = [s["value"] for s in spy_series]
    pv = pd.Series(values)
    n = len(pv)
    tot_ret = pv.iloc[-1] - 1

    cagr = (1 + tot_ret) ** (52 / n) - 1 if n > 1 else 0

    wr = pv.pct_change().dropna()
    sharpe = (wr.mean() * 52) / (wr.std() * np.sqrt(52)) if wr.std() > 0 else 0

    running_max = pv.cummax()
    dd = ((pv - running_max) / running_max).min()

    calmar = cagr / abs(dd) if dd != 0 else 0

    return (round(cagr, 4), round(sharpe, 4), round(dd, 4),
            round(calmar, 4), round(tot_ret, 4))

```

---


### `backend/modules/eodhd/__init__.py` (file vuoto — creare comunque)

```python
```

---


### `backend/modules/eodhd/service.py`

```python
"""
EODHD API service: fetches macro data (Treasury 2Y, CPI, Consumer Sentiment).
Rate limit: 20 calls/day. Schedule: 4 calls/day at 09:00, 15:30, 18:00 IT.
"""
import requests
import numpy as np
import pandas as pd
from datetime import datetime, date, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import text
from database.models import MacroCache, PriceCache
from config import EODHD_API_KEY, EODHD_BASE_URL, MOVE_PROXY_SCALE


def _upsert_macro(db: Session, indicator: str, dt: str,
                  value: float, source: str):
    """Insert or update a macro cache record."""
    existing = (db.query(MacroCache)
                  .filter(MacroCache.indicator == indicator,
                          MacroCache.date == dt)
                  .first())
    if existing:
        existing.value = value
        existing.source = source
    else:
        db.add(MacroCache(
            indicator=indicator, date=dt,
            value=value, source=source
        ))


def _eodhd_get(endpoint: str, params: dict = None) -> dict | list | None:
    """Execute a single EODHD API call."""
    if not EODHD_API_KEY:
        print("[EODHD] No API key configured")
        return None

    url = f"{EODHD_BASE_URL}/{endpoint}"
    default_params = {"api_token": EODHD_API_KEY, "fmt": "json"}
    if params:
        default_params.update(params)

    try:
        r = requests.get(url, params=default_params, timeout=30)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"[EODHD] API error for {endpoint}: {e}")
        return None


def fetch_treasury_2y(db: Session) -> None:
    """Fetch US 2-Year Treasury yield from EODHD."""
    last_date = _get_last_cached_date(db, "USGG2YR")
    from_date = last_date or "2023-01-01"

    data = _eodhd_get(f"eod/US2Y.INDX", {"from": from_date})
    if not data:
        # Fallback: try bond endpoint
        data = _eodhd_get(f"eod/US02Y.BOND", {"from": from_date})

    if data and isinstance(data, list):
        count = 0
        for row in data:
            if "date" in row and "close" in row and row["close"]:
                _upsert_macro(db, "USGG2YR", row["date"],
                              float(row["close"]), "eodhd")
                count += 1
        db.commit()
        if count > 0:
            print(f"[EODHD] Stored {count} USGG2YR records")


def fetch_cpi_yoy(db: Session) -> None:
    """Fetch CPI YoY inflation from EODHD macro indicators."""
    data = _eodhd_get("macro-indicator/USA", {"indicator": "inflation_consumer_prices_annual"})

    if data and isinstance(data, list):
        count = 0
        for row in data:
            if "Date" in row and "Value" in row and row["Value"] is not None:
                _upsert_macro(db, "CPI_YOY", row["Date"][:10],
                              float(row["Value"]), "eodhd")
                count += 1
        db.commit()
        if count > 0:
            print(f"[EODHD] Stored {count} CPI_YOY records")


def fetch_consumer_sentiment(db: Session) -> None:
    """Fetch Consumer Confidence/Sentiment from EODHD."""
    data = _eodhd_get("macro-indicator/USA", {"indicator": "consumer_confidence_index"})

    if data and isinstance(data, list):
        count = 0
        for row in data:
            if "Date" in row and "Value" in row and row["Value"] is not None:
                _upsert_macro(db, "CONSSENT", row["Date"][:10],
                              float(row["Value"]), "eodhd")
                count += 1
        db.commit()
        if count > 0:
            print(f"[EODHD] Stored {count} CONSSENT records")


def compute_move_proxy(db: Session) -> None:
    """
    Compute MOVE index proxy from TLT 20-day realized volatility.
    MOVE = TLT daily returns std(20) * sqrt(252) * MOVE_PROXY_SCALE
    """
    rows = (db.query(PriceCache)
              .filter(PriceCache.ticker == "TLT")
              .order_by(PriceCache.date.asc())
              .all())

    if len(rows) < 30:
        return

    dates = [r.date for r in rows]
    closes = pd.Series([r.close for r in rows], index=pd.Index(dates))
    returns = closes.pct_change().dropna()

    # 20-day rolling realized vol, annualized
    rvol_20 = returns.rolling(20).std() * np.sqrt(252) * MOVE_PROXY_SCALE
    rvol_20 = rvol_20.dropna()

    count = 0
    for dt, val in rvol_20.items():
        if not np.isnan(val):
            _upsert_macro(db, "MOVE", str(dt),
                          round(float(val), 4), "proxy")
            count += 1

    db.commit()
    if count > 0:
        print(f"[EODHD] Computed {count} MOVE proxy records")


def refresh_all_macro(db: Session) -> None:
    """
    Refresh all macro data. Called 4x/day by scheduler.
    Uses 3 EODHD API calls per refresh (within 20/day limit).
    """
    print(f"[EODHD] Macro refresh at {datetime.now().isoformat()}")
    fetch_treasury_2y(db)
    fetch_cpi_yoy(db)
    fetch_consumer_sentiment(db)
    compute_move_proxy(db)


def get_macro_series(db: Session, indicator: str,
                     from_date: str = None) -> pd.Series:
    """Get macro indicator time series from cache."""
    query = db.query(MacroCache).filter(MacroCache.indicator == indicator)
    if from_date:
        query = query.filter(MacroCache.date >= from_date)
    rows = query.order_by(MacroCache.date.asc()).all()

    if not rows:
        return pd.Series(dtype=float)

    return pd.Series(
        {r.date: r.value for r in rows},
        dtype=float
    )


def _get_last_cached_date(db: Session, indicator: str) -> str | None:
    """Get the most recent cached date for an indicator."""
    row = (db.query(MacroCache)
             .filter(MacroCache.indicator == indicator)
             .order_by(MacroCache.date.desc())
             .first())
    return row.date if row else None

```

---


### `backend/modules/features/__init__.py`

```python
# Package init for features

```

---


### `backend/modules/features/service.py`

```python
"""
Feature engineering: log-ratios, ML features per i 20 ratio, macro features,
volatility features, spread shock, cross-sectional momentum, market breadth.
Replica esatta delle 192 feature del DATASET_INFERENCE_READY della tesi.
"""
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session
from config import RATIOS, MACRO_YFINANCE, MOVE_PROXY_SCALE


def compute_log_ratios(prices: dict) -> pd.DataFrame:
    """
    Calcola i 20 log-ratio dalla dict di prezzi.
    Input:  prices = { "SPY": DataFrame(Close, ...), "TLT": ..., ... }
    Output: DataFrame con colonne R01..R20, index = date
    """
    ratios = {}
    for ratio_id, (num, den) in RATIOS.items():
        if num not in prices or den not in prices:
            continue
        p_num = prices[num]["Close"]
        p_den = prices[den]["Close"]
        common = p_num.index.intersection(p_den.index)
        if len(common) == 0:
            continue
        ratios[ratio_id] = np.log(p_num.reindex(common)) - np.log(p_den.reindex(common))

    if not ratios:
        return pd.DataFrame()

    df = pd.DataFrame(ratios)
    df.sort_index(inplace=True)
    return df


def compute_ml_features(prices: dict, log_ratios: pd.DataFrame) -> pd.DataFrame:
    """
    Per ogni ratio, calcola 4 feature tecniche con LAG +1 giorno.
    Feature per ratio:
      - EMA_Cross:   EMA(10) - EMA(50)
      - Mom_Acc:     diff(20) - shift(20).diff(20)
      - ZScore_252:  (ratio - rolling_mean_252) / rolling_std_252, clipped [-5, 5]
      - VTS:         std(10) / std(60)

    Output: DataFrame index=date, colonne = ML_FEAT_{ratio_id}_{feat_name}
    """
    all_features = {}

    for ratio_id in log_ratios.columns:
        series = log_ratios[ratio_id].dropna()
        if len(series) < 252:
            continue

        ema10 = series.ewm(span=10, adjust=False).mean()
        ema50 = series.ewm(span=50, adjust=False).mean()
        ema_cross = ema10 - ema50

        mom20 = series.diff(20)
        mom_acc = mom20 - mom20.shift(20)

        roll_mean = series.rolling(252).mean()
        roll_std = series.rolling(252).std() + 1e-9
        zscore = ((series - roll_mean) / roll_std).clip(-5, 5)

        std10 = series.rolling(10).std()
        std60 = series.rolling(60).std() + 1e-9
        vts = std10 / std60

        prefix = f"ML_FEAT_{ratio_id}"
        all_features[f"{prefix}_EMA_Cross"] = ema_cross
        all_features[f"{prefix}_Mom_Acc"] = mom_acc
        all_features[f"{prefix}_ZScore_252"] = zscore
        all_features[f"{prefix}_VTS"] = vts

    if not all_features:
        return pd.DataFrame()

    df = pd.DataFrame(all_features)
    df = df.shift(1)  # LAG +1 giorno
    df.dropna(how="all", inplace=True)
    return df


def compute_macro_features(prices: dict, db: Session = None) -> pd.DataFrame:
    """
    Computes 8 macro features + 5 derived features.
    Macro: VIX, MOVE, USGG10YR, USGG2YR, US0003M, CONSSENT, CPI_YOY, DXY
    Derived: YieldCurve_Spread, Real_Yield, CrossVol_Ratio, MoneyMarket_Stress, VIX_Premium
    """
    macro = {}

    # VIX from prices
    if "VIX" in prices:
        macro["VIX"] = prices["VIX"]["Close"]
    elif "^VIX" in prices:
        macro["VIX"] = prices["^VIX"]["Close"]

    # USGG10YR from TNX (YFinance ^TNX = 10Y yield)
    if "TNX" in prices:
        macro["USGG10YR"] = prices["TNX"]["Close"]
    elif "^TNX" in prices:
        macro["USGG10YR"] = prices["^TNX"]["Close"]

    # US0003M from IRX (YFinance ^IRX = 3M T-bill)
    if "IRX" in prices:
        macro["US0003M"] = prices["IRX"]["Close"]
    elif "^IRX" in prices:
        macro["US0003M"] = prices["^IRX"]["Close"]

    # DXY
    if "DXY" in prices:
        macro["DXY"] = prices["DXY"]["Close"]
    elif "DX-Y.NYB" in prices:
        macro["DXY"] = prices["DX-Y.NYB"]["Close"]

    # MOVE proxy: TLT 20-day realized vol
    if "TLT" in prices:
        tlt_ret = prices["TLT"]["Close"].pct_change()
        macro["MOVE"] = tlt_ret.rolling(20).std() * np.sqrt(252) * MOVE_PROXY_SCALE

    # From MacroCache (EODHD data)
    if db is not None:
        from database.models import MacroCache

        for indicator in ["USGG2YR", "CPI_YOY", "CONSSENT"]:
            rows = (db.query(MacroCache)
                      .filter(MacroCache.indicator == indicator)
                      .order_by(MacroCache.date.asc())
                      .all())
            if rows:
                macro[indicator] = pd.Series(
                    {r.date: r.value for r in rows}, dtype=float
                )

    if not macro:
        return pd.DataFrame()

    # Align all to common index
    df = pd.DataFrame(macro)
    df.sort_index(inplace=True)
    df = df.ffill()  # Forward fill for monthly/sparse data

    # Rename to match thesis columns
    rename_map = {col: f"ML_FEAT_MACRO_{col}" for col in df.columns}
    df = df.rename(columns=rename_map)

    # Derived features
    derived = pd.DataFrame(index=df.index)

    if "ML_FEAT_MACRO_USGG10YR" in df and "ML_FEAT_MACRO_USGG2YR" in df:
        derived["ML_FEAT_M01_YieldCurve_Spread"] = (
            df["ML_FEAT_MACRO_USGG10YR"] - df["ML_FEAT_MACRO_USGG2YR"]
        )
    if "ML_FEAT_MACRO_USGG10YR" in df and "ML_FEAT_MACRO_CPI_YOY" in df:
        derived["ML_FEAT_M02_Real_Yield"] = (
            df["ML_FEAT_MACRO_USGG10YR"] - df["ML_FEAT_MACRO_CPI_YOY"]
        )
    if "ML_FEAT_MACRO_VIX" in df and "ML_FEAT_MACRO_MOVE" in df:
        derived["ML_FEAT_M03_CrossVol_Ratio"] = (
            df["ML_FEAT_MACRO_VIX"] / (df["ML_FEAT_MACRO_MOVE"] + 1e-9)
        )
    if "ML_FEAT_MACRO_US0003M" in df and "ML_FEAT_MACRO_USGG2YR" in df:
        derived["ML_FEAT_M04_MoneyMarket_Stress"] = (
            df["ML_FEAT_MACRO_US0003M"] - df["ML_FEAT_MACRO_USGG2YR"]
        )
    if "ML_FEAT_MACRO_VIX" in df:
        # VIX Premium = VIX - SPY 20-day realized vol (annualized)
        spy_rvol = pd.Series(dtype=float)
        for key in ["SPY"]:
            if key in prices:
                spy_ret = prices[key]["Close"].pct_change()
                spy_rvol = spy_ret.rolling(20).std() * np.sqrt(252) * 100
                break
        if len(spy_rvol) > 0:
            spy_rvol_aligned = spy_rvol.reindex(df.index, method="ffill")
            derived["ML_FEAT_M05_VIX_Premium"] = (
                df["ML_FEAT_MACRO_VIX"] - spy_rvol_aligned
            )

    result = pd.concat([df, derived], axis=1)
    # Apply lag +1
    result = result.shift(1)
    return result


def compute_volatility_features(prices: dict) -> pd.DataFrame:
    """
    Computes ~11 volatility features:
    - MKT vol indices (realized vol of SPY, QQQ, IWM, EFA, EEM)
    - Equity vol (SPY, QQQ aggregated)
    - Bond vol (TLT, IEF)
    - Alt vol (GLD, VIXY)
    - Realized vol for SPY, TLT, GLD, VIXY
    """
    vol_features = {}

    # Market vol: 20-day realized vol (annualized) for major indices
    mkt_tickers = ["SPY", "QQQ", "IWM", "EFA", "EEM"]
    for i, ticker in enumerate(mkt_tickers, 1):
        if ticker in prices:
            ret = prices[ticker]["Close"].pct_change()
            vol_features[f"ML_FEAT_VOL_MKT_{i:02d}"] = (
                ret.rolling(20).std() * np.sqrt(252)
            )

    # Equity vol aggregate
    eq_tickers = ["SPY", "QQQ"]
    eq_vols = []
    for ticker in eq_tickers:
        if ticker in prices:
            ret = prices[ticker]["Close"].pct_change()
            eq_vols.append(ret.rolling(20).std() * np.sqrt(252))
    if eq_vols:
        for i, v in enumerate(eq_vols, 1):
            vol_features[f"ML_FEAT_VOL_EQ_{i:02d}"] = v

    # Bond vol
    bd_tickers = ["TLT", "IEF"]
    for i, ticker in enumerate(bd_tickers, 1):
        if ticker in prices:
            ret = prices[ticker]["Close"].pct_change()
            vol_features[f"ML_FEAT_VOL_BD_{i:02d}"] = (
                ret.rolling(20).std() * np.sqrt(252)
            )

    # Alternative vol
    alt_tickers = ["GLD", "VIXY"]
    for i, ticker in enumerate(alt_tickers, 1):
        if ticker in prices:
            ret = prices[ticker]["Close"].pct_change()
            vol_features[f"ML_FEAT_VOL_ALT_{i:02d}"] = (
                ret.rolling(20).std() * np.sqrt(252)
            )

    # Realized vol (60-day) for key assets
    rvol_tickers = ["SPY", "TLT", "GLD", "VIXY"]
    for ticker in rvol_tickers:
        if ticker in prices:
            ret = prices[ticker]["Close"].pct_change()
            vol_features[f"ML_FEAT_VOL_{ticker}_RVOL"] = (
                ret.rolling(60).std() * np.sqrt(252)
            )

    if not vol_features:
        return pd.DataFrame()

    df = pd.DataFrame(vol_features)
    df = df.shift(1)  # LAG +1
    return df


def compute_spread_features(prices: dict) -> pd.DataFrame:
    """
    Computes spread shock features: (High-Low)/Close as bid-ask proxy.
    One feature per tradable asset (24 assets).
    """
    spread_tickers = [
        "SPY", "QQQ", "IWM", "MDY", "DIA", "EFA", "EEM",
        "XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU",
        "XLV", "XLY", "IYR", "VNQ", "SOXX",
        "TLT", "IEF", "SHY", "LQD", "GLD"
    ]

    spread_features = {}
    for ticker in spread_tickers:
        if ticker in prices:
            p = prices[ticker]
            if "High" in p and "Low" in p and "Close" in p:
                high = p["High"]
                low = p["Low"]
                close = p["Close"]
                spread = (high - low) / (close + 1e-9)
                # Compute rolling z-score of spread shock
                roll_m = spread.rolling(60).mean()
                roll_s = spread.rolling(60).std() + 1e-9
                spread_z = ((spread - roll_m) / roll_s).clip(-5, 5)
                spread_features[f"ML_FEAT_L02_{ticker}_US_Equity_SpreadShock"] = spread_z

    if not spread_features:
        return pd.DataFrame()

    df = pd.DataFrame(spread_features)
    df = df.shift(1)  # LAG +1
    return df


def compute_csm_features(prices: dict) -> pd.DataFrame:
    """
    Cross-Sectional Momentum: rank each asset's 20-day return
    relative to all other assets, then normalize to [-1, 1].
    """
    csm_tickers = [
        "SPY", "QQQ", "IWM", "MDY", "DIA", "EFA", "EEM",
        "XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU",
        "XLV", "XLY", "IYR", "VNQ", "SOXX",
        "TLT", "IEF", "SHY", "LQD", "GLD"
    ]

    returns_20d = {}
    for ticker in csm_tickers:
        if ticker in prices:
            close = prices[ticker]["Close"]
            returns_20d[ticker] = close.pct_change(20)

    if len(returns_20d) < 5:
        return pd.DataFrame()

    ret_df = pd.DataFrame(returns_20d)
    # Cross-sectional rank (normalized to [-1, 1])
    ranked = ret_df.rank(axis=1, pct=True) * 2 - 1

    csm_features = {}
    for ticker in ranked.columns:
        csm_features[f"ML_FEAT_CSM_{ticker}_US_Equity"] = ranked[ticker]

    df = pd.DataFrame(csm_features)
    df = df.shift(1)  # LAG +1
    return df


def compute_breadth_feature(prices: dict) -> pd.DataFrame:
    """
    Market Breadth: fraction of ETFs above their 200-day moving average.
    """
    breadth_tickers = [
        "SPY", "QQQ", "IWM", "MDY", "DIA", "EFA", "EEM",
        "XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU",
        "XLV", "XLY", "IYR", "VNQ", "SOXX",
        "TLT", "IEF", "SHY", "LQD", "GLD", "SLV"
    ]

    above_ma200 = {}
    for ticker in breadth_tickers:
        if ticker in prices:
            close = prices[ticker]["Close"]
            ma200 = close.rolling(200).mean()
            above_ma200[ticker] = (close > ma200).astype(float)

    if not above_ma200:
        return pd.DataFrame()

    above_df = pd.DataFrame(above_ma200)
    breadth = above_df.mean(axis=1)

    df = pd.DataFrame({"ML_FEAT_X06_Market_Breadth": breadth})
    df = df.shift(1)  # LAG +1
    return df


def compute_all_features(prices: dict, db: Session = None) -> pd.DataFrame:
    """
    Master function: computes all 192 features matching thesis structure.
    Returns DataFrame with proper column ordering.
    """
    log_ratios = compute_log_ratios(prices)
    if log_ratios.empty:
        return pd.DataFrame()

    # Core ratio features (80)
    ratio_feats = compute_ml_features(prices, log_ratios)

    # Macro features (8 + 5 derived = 13)
    macro_feats = compute_macro_features(prices, db)

    # Volatility features (~11)
    vol_feats = compute_volatility_features(prices)

    # Spread shock features (~24)
    spread_feats = compute_spread_features(prices)

    # Cross-sectional momentum (~24)
    csm_feats = compute_csm_features(prices)

    # Market breadth (1)
    breadth_feats = compute_breadth_feature(prices)

    # Combine all
    all_dfs = [ratio_feats, macro_feats, vol_feats,
               spread_feats, csm_feats, breadth_feats]
    all_dfs = [df for df in all_dfs if not df.empty]

    if not all_dfs:
        return pd.DataFrame()

    combined = pd.concat(all_dfs, axis=1)
    combined.sort_index(inplace=True)
    return combined

```

---


### `backend/modules/hmm/__init__.py`

```python
# Package init for hmm

```

---


### `backend/modules/hmm/controller.py`

```python
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from database.connection import get_db
from modules.hmm.service import get_current_regime
from modules.hmm.schemas import RegimeStatusDTO

router = APIRouter()

@router.get("/current", response_model=RegimeStatusDTO)
def current_regime(db: Session = Depends(get_db)):
    return get_current_regime(db)

```

---


### `backend/modules/hmm/service.py`

```python
import pickle
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session
from database.models import PriceCache
from config import HMM_MODEL_PATH, HMM_REGIMES_PATH, CRISIS_STATE_IDX

REGIME_NAMES = {
    0: "Bassa Volatilità",
    1: "Transizione Rialzo",
    2: "Transizione Ribasso",
    3: "Alta Volatilità",
    4: "Crisis State",
}

_hmm_model = None
_regimes_cache: pd.DataFrame | None = None


def load_hmm():
    global _hmm_model
    if _hmm_model is None:
        with open(HMM_MODEL_PATH, "rb") as f:
            loaded = pickle.load(f)
        # Handle both dict format and direct model
        if isinstance(loaded, dict):
            _hmm_model = loaded.get("model", loaded)
            print(f"[HMM] Loaded model from dict (n_components={getattr(_hmm_model, 'n_components', '?')})")
        else:
            _hmm_model = loaded
    return _hmm_model


def _load_precomputed_regimes() -> pd.DataFrame:
    """Carica i regimi pre-calcolati dalla tesi (read-only)."""
    global _regimes_cache
    if _regimes_cache is None:
        try:
            _regimes_cache = pd.read_parquet(HMM_REGIMES_PATH)
            if "Date" in _regimes_cache.columns:
                _regimes_cache["Date"] = pd.to_datetime(_regimes_cache["Date"])
                _regimes_cache = _regimes_cache.set_index("Date")
            else:
                _regimes_cache.index = pd.to_datetime(_regimes_cache.index)
        except Exception as e:
            print(f"[HMM] Cannot load pre-computed regimes: {e}")
            _regimes_cache = pd.DataFrame()
    return _regimes_cache


def compute_hmm_features(prices: dict,
                         fridays: pd.DatetimeIndex) -> pd.DataFrame:
    """
    Calcola le feature di input per l'HMM:
      - spy_ret: rendimento settimanale SPY
      - vix: livello VIX
      - corr: correlazione rolling 60gg SPY-TLT

    Tutto con lag +1 e z-score rolling 60.
    """
    spy = prices.get("SPY", {}).get("Close") if isinstance(prices.get("SPY"), dict) else prices.get("SPY", pd.DataFrame()).get("Close")
    tlt = prices.get("TLT", {}).get("Close") if isinstance(prices.get("TLT"), dict) else prices.get("TLT", pd.DataFrame()).get("Close")
    vix = prices.get("VIX", {}).get("Close") if isinstance(prices.get("VIX"), dict) else prices.get("VIX", pd.DataFrame()).get("Close")

    if spy is None or tlt is None or vix is None:
        return pd.DataFrame()

    spy_ret = spy.pct_change()
    tlt_ret = tlt.pct_change()
    corr60 = spy_ret.rolling(60).corr(tlt_ret)

    spy_w = spy_ret.reindex(fridays)
    vix_w = vix.reindex(fridays, method="ffill")
    corr_w = corr60.reindex(fridays, method="ffill")

    df = pd.DataFrame({
        "spy_ret": spy_w, "vix": vix_w, "corr": corr_w
    }).shift(1)  # Lag +1

    # Z-score rolling 60
    roll_m = df.rolling(60).mean()
    roll_s = df.rolling(60).std() + 1e-9
    df_z = ((df - roll_m) / roll_s).clip(-5, 5).dropna()

    return df_z


def run_hmm_inference(hmm_features: pd.DataFrame) -> pd.DataFrame:
    """
    Esegue l'HMM sulle feature e restituisce la serie dei regimi
    con il filtro anti-whipsaw (2 venerdì consecutivi).

    Strategy:
    - Use pre-computed regimes for dates up to 2025-12-26
    - Run live HMM on new data and merge results
    """
    if len(hmm_features) == 0:
        return pd.DataFrame(columns=["Regime_Raw", "Regime_Final"])

    # Always run live HMM on the provided features
    model = load_hmm()
    X = hmm_features.values
    states = model.predict(X)

    # Remap states by VIX level (stato 0=bassa vol, stato 4=crisis)
    vix_by_state = {}
    for s in range(model.n_components):
        mask = states == s
        vix_by_state[s] = hmm_features["vix"].values[mask].mean() \
            if mask.sum() > 0 else 0
    sorted_states = sorted(vix_by_state, key=lambda s: vix_by_state[s])
    state_map = {old: new for new, old in enumerate(sorted_states)}

    raw_regimes = [state_map[s] for s in states]

    # Filtro anti-whipsaw: 2 venerdì consecutivi per entrare/uscire da Crisis
    final_regimes = _apply_persistence_filter(raw_regimes, CRISIS_STATE_IDX)

    live_result = pd.DataFrame({
        "Regime_Raw": raw_regimes,
        "Regime_Final": final_regimes,
    }, index=hmm_features.index)

    # Try to merge with pre-computed regimes for older dates
    precomputed = _load_precomputed_regimes()
    if len(precomputed) > 0 and "Regime_Final" in precomputed.columns:
        # Only keep pre-computed dates NOT in live result
        pre_only = precomputed[~precomputed.index.isin(live_result.index)]
        if "Regime_Raw" not in pre_only.columns:
            pre_only = pre_only.copy()
            pre_only["Regime_Raw"] = pre_only["Regime_Final"]
        merged = pd.concat([
            pre_only[["Regime_Raw", "Regime_Final"]],
            live_result
        ]).sort_index()
        return merged

    return live_result


def _apply_persistence_filter(raw: list[int], crisis_idx: int) -> list[int]:
    """
    Filtro anti-whipsaw: lo stato Crisis richiede 2 venerdì consecutivi
    per attivarsi e 2 consecutivi non-crisis per disattivarsi.
    """
    final = list(raw)
    in_crisis = False

    for i in range(len(final)):
        if not in_crisis:
            # Per entrare in crisis: 2 venerdì consecutivi crisis
            if i > 0 and raw[i] == crisis_idx and raw[i - 1] == crisis_idx:
                in_crisis = True
                final[i] = crisis_idx
            else:
                if raw[i] == crisis_idx:
                    final[i] = final[i - 1] if i > 0 else 0
        else:
            # Per uscire da crisis: 2 venerdì consecutivi non-crisis
            if i > 0 and raw[i] != crisis_idx and raw[i - 1] != crisis_idx:
                in_crisis = False
                final[i] = raw[i]
            else:
                final[i] = crisis_idx

    return final


def get_current_regime(db: Session) -> dict:
    """
    Restituisce il regime per l'ultimo venerdì disponibile.
    Per date <= 2025-12-26: usa regimi pre-calcolati.
    Per date > 2025-12-26: esegue HMM live sui dati freschi.
    """
    from config import DISPLAY_START

    # Try live HMM inference first for 2026+ data
    try:
        from modules.backtest.service import _get_prices_from_db
        spy_s = _get_prices_from_db("SPY", db)
        tlt_s = _get_prices_from_db("TLT", db)
        vix_s = _get_prices_from_db("VIX", db)

        if len(spy_s) > 60 and len(tlt_s) > 60 and len(vix_s) > 60:
            prices = {
                "SPY": pd.DataFrame({"Close": spy_s}),
                "TLT": pd.DataFrame({"Close": tlt_s}),
                "VIX": pd.DataFrame({"Close": vix_s}),
            }
            fridays = spy_s.index[spy_s.index.dayofweek == 4]
            # Only consider Fridays in 2026+
            fridays_2026 = fridays[fridays >= DISPLAY_START]

            if len(fridays_2026) > 0:
                hmm_feats = compute_hmm_features(prices, fridays)
                if len(hmm_feats) > 2:
                    regimes = run_hmm_inference(hmm_feats)
                    if len(regimes) > 0 and "Regime_Final" in regimes.columns:
                        # Get the latest regime
                        last_idx = regimes.index[-1]
                        last_state = int(regimes.iloc[-1]["Regime_Final"])
                        last_fri = str(last_idx.date()) if hasattr(last_idx, 'date') else str(last_idx)

                        return {
                            "regime_id": last_state,
                            "regime_name": REGIME_NAMES.get(last_state, f"Stato {last_state}"),
                            "is_crisis": last_state == CRISIS_STATE_IDX,
                            "decay_value": 1.0,
                            "last_friday": last_fri,
                            "prob_crisis": 0.0,
                        }
    except Exception as e:
        print(f"[HMM] Live inference failed, falling back to pre-computed: {e}")

    # Fallback to pre-computed regimes
    precomputed = _load_precomputed_regimes()
    if len(precomputed) > 0 and "Regime_Final" in precomputed.columns:
        last_row = precomputed.iloc[-1]
        last_state = int(last_row["Regime_Final"])
        last_fri = str(precomputed.index[-1].date())

        prob_crisis = 0.0
        for col in precomputed.columns:
            if "Prob" in col and "2" in col:
                prob_crisis = float(last_row[col])

        return {
            "regime_id": last_state,
            "regime_name": REGIME_NAMES.get(last_state, f"Stato {last_state}"),
            "is_crisis": last_state == CRISIS_STATE_IDX,
            "decay_value": 1.0,
            "last_friday": last_fri,
            "prob_crisis": round(prob_crisis, 4),
        }

    return {
        "regime_id": 0, "regime_name": "N/D",
        "is_crisis": False, "decay_value": 1.0,
        "last_friday": "", "prob_crisis": 0.0
    }

```

---


### `backend/modules/hrp/__init__.py`

```python
# Package init for hrp

```

---


### `backend/modules/hrp/service.py`

```python
"""
HRP (Hierarchical Risk Parity) position sizing.
Carica i pesi pre-calcolati dal Drive per il periodo storico,
calcola live per nuove date.
"""
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import linkage, leaves_list
from scipy.spatial.distance import squareform
from config import HRP_WEIGHTS_PATH


_hrp_cache: pd.DataFrame | None = None


def _load_hrp_weights() -> pd.DataFrame:
    global _hrp_cache
    if _hrp_cache is None:
        try:
            _hrp_cache = pd.read_parquet(HRP_WEIGHTS_PATH)
            _hrp_cache.index = pd.to_datetime(_hrp_cache.index)
        except Exception as e:
            print(f"HRP weights load error: {e}")
            _hrp_cache = pd.DataFrame()
    return _hrp_cache


def _compute_hrp_weights(cov: pd.DataFrame, corr: pd.DataFrame) -> pd.Series:
    """
    Calcola i pesi HRP da matrice di covarianza e correlazione.
    Implementazione standard dell'algoritmo di De Prado.
    """
    n = cov.shape[0]
    if n <= 1:
        return pd.Series(1.0, index=cov.columns)

    dist = np.sqrt(0.5 * (1 - corr.values))
    np.fill_diagonal(dist, 0.0)
    dist = np.nan_to_num(dist, nan=0.0)
    condensed = squareform(dist, checks=False)
    condensed = np.nan_to_num(condensed, nan=0.0)

    link = linkage(condensed, method="single")
    order = list(leaves_list(link))

    tickers = [cov.columns[i] for i in order]
    weights = pd.Series(1.0, index=tickers)

    cluster_items = [[t] for t in tickers]
    while len(cluster_items) > 1:
        new_items = []
        for i in range(0, len(cluster_items) - 1, 2):
            c0 = cluster_items[i]
            c1 = cluster_items[i + 1]
            cov0 = cov.loc[c0, c0]
            cov1 = cov.loc[c1, c1]

            ivp0 = 1.0 / np.diag(cov0.values)
            ivp0 /= ivp0.sum()
            var0 = float(ivp0 @ cov0.values @ ivp0)

            ivp1 = 1.0 / np.diag(cov1.values)
            ivp1 /= ivp1.sum()
            var1 = float(ivp1 @ cov1.values @ ivp1)

            alpha = 1.0 - var0 / (var0 + var1) if (var0 + var1) > 0 else 0.5

            for t in c0:
                weights[t] *= alpha
            for t in c1:
                weights[t] *= (1.0 - alpha)

            new_items.append(c0 + c1)

        if len(cluster_items) % 2 == 1:
            new_items.append(cluster_items[-1])
        cluster_items = new_items

    weights /= weights.sum()
    return weights


def compute_blended_weights(returns_df: pd.DataFrame,
                            active_tickers: list,
                            alpha: float) -> dict:
    """
    Calcola i pesi blended HRP/EW per i ticker attivi.

    Formula: w_final = alpha * w_HRP + (1 - alpha) * (1/N)
    Cap: max 15% per singolo asset.

    Args:
        returns_df: DataFrame di rendimenti settimanali (index=dates, cols=tickers)
        active_tickers: lista ticker con trade attivo
        alpha: peso HRP nel blending (0=puro EW, 1=puro HRP)
    Returns:
        dict { ticker: peso_finale }
    """
    valid_tickers = [t for t in active_tickers if t in returns_df.columns]
    if not valid_tickers:
        return {}

    n = len(valid_tickers)
    ew = 1.0 / n

    sub = returns_df[valid_tickers].dropna()
    if len(sub) < 10:
        return {t: ew for t in valid_tickers}

    cov = sub.cov()
    corr = sub.corr()

    try:
        hrp_w = _compute_hrp_weights(cov, corr)
    except Exception:
        return {t: ew for t in valid_tickers}

    weights = {}
    for t in valid_tickers:
        w_hrp = hrp_w.get(t, ew)
        w = alpha * w_hrp + (1.0 - alpha) * ew
        weights[t] = min(w, 0.15)  # Cap 15%

    total = sum(weights.values())
    if total > 0:
        weights = {t: w / total for t, w in weights.items()}

    return weights

```

---


### `backend/modules/inference/__init__.py`

```python
# Package init for inference

```

---


### `backend/modules/inference/controller.py`

```python
from fastapi import APIRouter, Depends, BackgroundTasks
from sqlalchemy.orm import Session
from database.connection import get_db
from modules.inference.service import (get_latest_inferences,
                                        trigger_fm_update,
                                        recompute_stale_inference)
from modules.inference.schemas import InferenceResponseDTO

router = APIRouter()

@router.get("/latest", response_model=InferenceResponseDTO)
def latest_inferences(db: Session = Depends(get_db)):
    return get_latest_inferences(db)

@router.post("/update")
def update_inferences(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Avvia il ricalcolo di TimesFM e Chronos in background.
    Chiamato dallo scheduler il venerdì dopo 16:00 ET,
    oppure manualmente dall'utente.
    """
    background_tasks.add_task(trigger_fm_update, db)
    return {"status": "update_started"}

@router.post("/recompute")
def recompute_inferences(db: Session = Depends(get_db)):
    """
    Ri-calcola le inferenze 2026 che usano il proxy OLS (tfm == chr).
    Chiamare DOPO aver piazzato il checkpoint TimesFM sul PC.
    """
    result = recompute_stale_inference(db)
    return result

```

---


### `backend/modules/inference/service.py`

```python
import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session
from database.models import InferenceCache, PriceCache
from config import RATIOS, HMM_MODEL_PATH, INFERENCE_PATH

CONTEXT_LEN = 512


def _seed_inference_cache(db: Session) -> None:
    """
    Popola l'InferenceCache dal file di inferenze pre-calcolate della tesi.
    Chiamata una sola volta al primo avvio.
    """
    existing = db.query(InferenceCache).count()
    if existing > 0:
        return

    try:
        df = pd.read_parquet(INFERENCE_PATH)
        print(f"[inference] Seeding cache from {INFERENCE_PATH} ({len(df)} rows)...")

        count = 0
        for _, row in df.iterrows():
            date_val = row.get("Date")
            if date_val is None:
                continue
            if isinstance(date_val, pd.Timestamp):
                friday_str = str(date_val.date())
            else:
                friday_str = str(date_val)

            ratio_id = row.get("Ratio", "")
            if not ratio_id:
                continue
            # Normalize "R01_Risk Sentiment" -> "R01"
            ratio_id = str(ratio_id).split("_")[0]

            db.merge(InferenceCache(
                friday_date=friday_str,
                ratio_id=str(ratio_id),
                tfm_t1=float(row.get("TFM_t1", 0)) if not pd.isna(row.get("TFM_t1", np.nan)) else None,
                tfm_t5=float(row.get("TFM_t5", 0)) if not pd.isna(row.get("TFM_t5", np.nan)) else None,
                tfm_t20=float(row.get("TFM_t20", 0)) if not pd.isna(row.get("TFM_t20", np.nan)) else None,
                chr_median_t5=float(row.get("CHR_Median_t5", 0)) if not pd.isna(row.get("CHR_Median_t5", np.nan)) else None,
                chr_width_t5=float(row.get("CHR_Width_t5", 0)) if not pd.isna(row.get("CHR_Width_t5", np.nan)) else None,
            ))
            count += 1

        db.commit()
        print(f"[inference] Seeded {count} inference records.")

    except Exception as e:
        print(f"[inference] Failed to seed cache: {e}")
        db.rollback()


def load_inference_cache(db: Session) -> dict:
    rows = db.query(InferenceCache).all()
    cache = {}
    for r in rows:
        cache[(r.friday_date, r.ratio_id)] = {
            "tfm_t1":        r.tfm_t1,
            "tfm_t5":        r.tfm_t5,
            "tfm_t20":       r.tfm_t20,
            "chr_median_t5": r.chr_median_t5,
            "chr_width_t5":  r.chr_width_t5,
        }
    return cache


def get_latest_inferences(db: Session) -> dict:
    latest = (db.query(InferenceCache)
                .order_by(InferenceCache.friday_date.desc())
                .first())
    if not latest:
        return {"friday_date": "", "inferences": []}

    rows = (db.query(InferenceCache)
              .filter(InferenceCache.friday_date == latest.friday_date)
              .all())

    inferences = []
    for r in rows:
        width   = r.chr_width_t5 or 0
        med     = r.chr_median_t5 or 0
        inferences.append({
            "ratio_id":      r.ratio_id,
            "tfm_t1":        r.tfm_t1,
            "tfm_t5":        r.tfm_t5,
            "tfm_t20":       r.tfm_t20,
            "chr_median_t5": med,
            "chr_width_t5":  width,
            "upper_band":    round(med + width / 2, 6),
            "lower_band":    round(med - width / 2, 6),
        })

    return {"friday_date": latest.friday_date, "inferences": inferences}


def backfill_inference(db: Session):
    """
    Backfill inference for ALL Fridays from DISPLAY_START that don't
    have cached results. Uses OLS-based fast method for bulk backfill,
    then Chronos for the latest Friday only.
    """
    from modules.backtest.service import _get_prices_from_db
    from modules.features.service import compute_log_ratios
    from config import DISPLAY_START, ETF_UNIVERSE
    from scipy import stats

    prices_dict = {}
    for ticker in ETF_UNIVERSE + ["VIX"]:
        s = _get_prices_from_db(ticker, db)
        if len(s) > 0:
            prices_dict[ticker] = pd.DataFrame({
                "Close": s, "Volume": s * 0
            })

    log_ratios = compute_log_ratios(prices_dict)
    fridays = log_ratios.index[log_ratios.index.dayofweek == 4]
    if len(fridays) == 0:
        return

    # Find Fridays from DISPLAY_START that need inference
    display_start = pd.Timestamp(DISPLAY_START)
    # We need warmup data before DISPLAY_START too (for context window)
    target_fridays = fridays[fridays >= display_start]

    if len(target_fridays) == 0:
        print("[inference] No target Fridays for backfill.")
        return

    # Check which Fridays already have inference data
    existing_dates = set()
    for row in db.query(InferenceCache.friday_date).distinct().all():
        existing_dates.add(row[0])

    missing_fridays = [f for f in target_fridays
                       if str(f.date()) not in existing_dates]

    if not missing_fridays:
        print("[inference] All Fridays have inference data. No backfill needed.")
        return

    print(f"[inference] Backfilling {len(missing_fridays)} Fridays...")
    vix_series = prices_dict["VIX"]["Close"] if "VIX" in prices_dict else None

    for fri in missing_fridays:
        fri_str = str(fri.date())
        idx = log_ratios.index.get_loc(fri)

        for ratio_id in log_ratios.columns:
            ratio_arr = log_ratios[ratio_id].iloc[
                max(0, idx - CONTEXT_LEN + 1): idx + 1
            ].values

            if len(ratio_arr) < 60:
                continue

            # OLS-based fast forecast (seconds, not minutes)
            if vix_series is not None and len(vix_series) > idx:
                vix_arr = vix_series.iloc[
                    max(0, idx - CONTEXT_LEN + 1): idx + 1
                ].values
                if len(vix_arr) >= len(ratio_arr):
                    vix_arr = vix_arr[:len(ratio_arr)]

                try:
                    slope, intercept, *_ = stats.linregress(
                        vix_arr, ratio_arr
                    )
                    residuals = ratio_arr - (intercept + slope * vix_arr)
                except Exception:
                    residuals = ratio_arr - np.mean(ratio_arr)
                    slope, intercept = 0.0, np.mean(ratio_arr)
            else:
                residuals = ratio_arr - np.mean(ratio_arr)
                slope, intercept = 0.0, np.mean(ratio_arr)

            # Fast OLS-based directional forecast:
            # Use last 20 residuals' trend to extrapolate
            recent = residuals[-20:]
            if len(recent) >= 2:
                trend = np.polyfit(np.arange(len(recent)), recent, 1)[0]
            else:
                trend = 0.0

            structural = intercept + slope * (
                vix_arr[-1] if vix_series is not None and len(vix_arr) > 0
                else 0.0
            )
            # Point forecasts at horizons 1, 5, 20
            fp_1 = float(residuals[-1] + trend * 1 + structural)
            fp_5 = float(residuals[-1] + trend * 5 + structural)
            fp_20 = float(residuals[-1] + trend * 20 + structural)

            # Fast distribution estimate (rolling std as width proxy)
            std_20 = float(np.std(ratio_arr[-20:]))
            chr_med = float(ratio_arr[-1] + trend * 5)
            chr_width = float(std_20 * 2.0)  # ~90% CI width

            db.merge(InferenceCache(
                friday_date=fri_str,
                ratio_id=ratio_id,
                tfm_t1=fp_1,
                tfm_t5=fp_5,
                tfm_t20=fp_20,
                chr_median_t5=chr_med,
                chr_width_t5=chr_width,
            ))

        db.commit()
        print(f"[inference] Backfilled {fri_str}")

    print(f"[inference] Backfill complete for {len(missing_fridays)} Fridays.")


def trigger_fm_update(db: Session, friday_override: str | None = None):
    """
    Calcola inferenze con TimesFM 2.5 + Chronos per un venerdì specifico
    o per l'ultimo venerdì disponibile.
    Chiamato dal scheduler ogni venerdì e per recompute manuale.
    """
    from modules.backtest.service import _get_prices_from_db
    from modules.features.service import compute_log_ratios
    from config import ETF_UNIVERSE, TIMESFM_CHECKPOINT_PATH

    prices_dict = {}
    for ticker in ETF_UNIVERSE + ["VIX"]:
        s = _get_prices_from_db(ticker, db)
        if len(s) > 0:
            prices_dict[ticker] = pd.DataFrame({
                "Close": s, "Volume": s * 0
            })

    log_ratios = compute_log_ratios(prices_dict)
    fridays = log_ratios.index[log_ratios.index.dayofweek == 4]
    if len(fridays) == 0:
        return

    if friday_override:
        target_fri = pd.Timestamp(friday_override)
        if target_fri not in fridays:
            print(f"[inference] Friday {friday_override} not found in data.")
            return
        last_fri = target_fri
    else:
        last_fri = fridays[-1]

    fri_str = str(last_fri.date())

    # Se non è un recompute, skip se già calcolato
    if not friday_override:
        existing = (db.query(InferenceCache)
                      .filter(InferenceCache.friday_date == fri_str)
                      .first())
        if existing:
            return

    vix_series = prices_dict.get("VIX", {}).get("Close") if "VIX" in prices_dict else None
    if vix_series is None:
        vix_series = prices_dict["VIX"]["Close"] if "VIX" in prices_dict else pd.Series(dtype=float)

    try:
        from scipy import stats

        # Try loading TimesFM 2.5
        tfm_model = _load_timesfm(TIMESFM_CHECKPOINT_PATH)

        idx = log_ratios.index.get_loc(last_fri)

        for ratio_id in log_ratios.columns:
            ratio_arr = log_ratios[ratio_id].iloc[
                max(0, idx - CONTEXT_LEN + 1): idx + 1
            ].values

            if len(ratio_arr) < 60:
                continue

            vix_arr = vix_series.iloc[
                max(0, idx - CONTEXT_LEN + 1): idx + 1
            ].values if len(vix_series) > 0 else np.zeros(len(ratio_arr))

            if len(vix_arr) > len(ratio_arr):
                vix_arr = vix_arr[:len(ratio_arr)]

            # OLS decomposition: ratio = intercept + slope*VIX + residuals
            try:
                slope, intercept, *_ = stats.linregress(
                    vix_arr[:min(511, len(vix_arr))],
                    ratio_arr[:min(511, len(ratio_arr))]
                )
                residuals = ratio_arr[:min(511, len(ratio_arr))] - (
                    intercept + slope * vix_arr[:min(511, len(vix_arr))]
                )
            except Exception:
                residuals = ratio_arr - np.mean(ratio_arr)
                slope, intercept = 0.0, np.mean(ratio_arr)

            structural = intercept + slope * vix_arr[-1]

            # --- TimesFM forecasts ---
            fp = [0.0] * 20
            if tfm_model is not None:
                try:
                    point_forecast, _ = tfm_model.forecast(
                        horizon=20, inputs=[residuals.astype(np.float32)]
                    )
                    # point_forecast shape: (1, 20) — add structural back
                    fp = [float(point_forecast[0, h] + structural)
                          for h in range(20)]
                    print(f"[inference] TimesFM OK for {ratio_id} on {fri_str}")
                except Exception as e:
                    print(f"[inference] TimesFM error for {ratio_id}: {e}")
                    fp = _ols_fallback(residuals, structural)
            else:
                fp = _ols_fallback(residuals, structural)

            # --- Chronos forecasts ---
            chr_med, chr_width = _run_chronos(ratio_arr)

            db.merge(InferenceCache(
                friday_date=fri_str,
                ratio_id=ratio_id,
                tfm_t1=float(fp[0]),
                tfm_t5=float(fp[4]),
                tfm_t20=float(fp[19]),
                chr_median_t5=chr_med,
                chr_width_t5=chr_width,
            ))

        db.commit()
        src = "TimesFM" if tfm_model is not None else "OLS fallback"
        print(f"[inference] FM update complete for {fri_str} (source: {src})")

    except Exception as e:
        print(f"[inference] FM update error: {e}")
        import traceback
        traceback.print_exc()


def _load_timesfm(checkpoint_path: str):
    """Load TimesFM 2.5 model from local checkpoint. Returns None if unavailable."""
    import os
    try:
        import timesfm
        # Try local path first
        if os.path.isdir(checkpoint_path):
            model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(
                checkpoint_path, local_files_only=True
            )
            print(f"[inference] TimesFM 2.5 loaded from {checkpoint_path}")
            return model

        # Try HuggingFace download (will fail behind corporate proxy)
        model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(
            "google/timesfm-2.0-200m-pytorch"
        )
        print("[inference] TimesFM 2.5 loaded from HuggingFace")
        return model

    except Exception as e:
        print(f"[inference] TimesFM not available: {e}")
        return None


def _ols_fallback(residuals: np.ndarray, structural: float) -> list[float]:
    """OLS trend-based fallback when TimesFM is unavailable."""
    recent = residuals[-20:]
    if len(recent) >= 2:
        trend = np.polyfit(np.arange(len(recent)), recent, 1)[0]
    else:
        trend = 0.0
    return [float(residuals[-1] + trend * (h + 1) + structural)
            for h in range(20)]


def recompute_stale_inference(db: Session) -> dict:
    """
    Ri-calcola le inferenze dove tfm_t5 == chr_median_t5 (dati OLS proxy).
    Da chiamare dopo aver piazzato il checkpoint TimesFM.
    Ritorna statistiche su quanti venerdì sono stati ri-calcolati.
    """
    from config import TIMESFM_CHECKPOINT_PATH

    # Trova venerdì con dati proxy (tfm == chr)
    stale_rows = db.execute(
        text("SELECT DISTINCT friday_date FROM inference_cache "
             "WHERE ABS(tfm_t5 - chr_median_t5) < 0.000001")
    ).fetchall()
    stale_fridays = [r[0] for r in stale_rows]

    if not stale_fridays:
        return {"recomputed": 0, "message": "Nessun dato proxy da aggiornare."}

    # Verifica che TimesFM sia disponibile
    tfm_model = _load_timesfm(TIMESFM_CHECKPOINT_PATH)
    if tfm_model is None:
        return {
            "recomputed": 0,
            "stale_count": len(stale_fridays),
            "message": "TimesFM checkpoint non trovato. Piazza il checkpoint e riprova."
        }

    # Elimina dati proxy
    for fri_str in stale_fridays:
        db.query(InferenceCache).filter(
            InferenceCache.friday_date == fri_str
        ).delete()
    db.commit()
    print(f"[inference] Deleted {len(stale_fridays)} stale Fridays for recompute.")

    # Ri-calcola con TimesFM reale
    recomputed = 0
    for fri_str in sorted(stale_fridays):
        try:
            trigger_fm_update(db, friday_override=fri_str)
            recomputed += 1
        except Exception as e:
            print(f"[inference] Recompute error for {fri_str}: {e}")

    return {
        "recomputed": recomputed,
        "total_stale": len(stale_fridays),
        "message": f"Ri-calcolati {recomputed}/{len(stale_fridays)} venerdì con TimesFM reale."
    }


def _run_chronos(ratio_arr: np.ndarray) -> tuple:
    try:
        from chronos import ChronosPipeline
        import torch

        pipeline = ChronosPipeline.from_pretrained(
            "amazon/chronos-t5-base",
            device_map="cpu",
            torch_dtype=torch.float32,
        )
        ctx = torch.tensor(ratio_arr, dtype=torch.float32).unsqueeze(0)
        forecast = pipeline.predict(ctx, prediction_length=20,
                                     num_samples=100)
        samples  = forecast[0, :, 4].numpy()
        width    = float(np.percentile(samples, 95) -
                         np.percentile(samples, 5))
        return float(np.median(samples)), width
    except Exception:
        return np.nan, np.nan

```

---


### `backend/modules/market_data/__init__.py`

```python
# Package init for market_data

```

---


### `backend/modules/market_data/controller.py`

```python
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from database.connection import get_db
from modules.market_data.service import get_market_snapshot
from modules.market_data.schemas import MarketSnapshotDTO

router = APIRouter()

@router.get("/snapshot", response_model=MarketSnapshotDTO)
def snapshot(db: Session = Depends(get_db)):
    return get_market_snapshot(db)

```

---


### `backend/modules/market_data/service.py`

```python
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from sqlalchemy.orm import Session
from database.models import PriceCache, Metadata
from config import ETF_UNIVERSE, DISPLAY_START, WARMUP_START

ET = ZoneInfo("America/New_York")

INDEX_MAP = {
    "S&P 500":     "SPY",
    "Nasdaq 100":  "QQQ",
    "Russell 2000":"IWM",
    "Treasury 20Y":"TLT",
    "Oro":         "GLD",
    "VIX":         "^VIX",
}


def is_market_open() -> bool:
    now_et = datetime.now(ET)
    if now_et.weekday() >= 5:
        return False
    market_open  = now_et.replace(hour=9,  minute=30, second=0)
    market_close = now_et.replace(hour=16, minute=0,  second=0)
    return market_open <= now_et <= market_close


def get_next_friday_close_et() -> datetime:
    """
    Restituisce il prossimo venerdì alle 16:00 ET.
    Se siamo venerdì prima delle 16:00 ET, restituisce oggi alle 16:00.
    """
    from datetime import timedelta
    now_et = datetime.now(ET)
    days_ahead = (4 - now_et.weekday()) % 7
    if days_ahead == 0 and now_et.hour >= 16:
        days_ahead = 7
    next_fri = now_et + timedelta(days=days_ahead)
    next_fri = next_fri.replace(hour=16, minute=0, second=0, microsecond=0)
    return next_fri


def seconds_to_next_friday_close() -> int:
    now_et  = datetime.now(ET)
    target  = get_next_friday_close_et()
    delta   = target - now_et
    return max(0, int(delta.total_seconds()))


def refresh_prices(db: Session, initial: bool = False) -> None:
    """
    Scarica prezzi aggiornati da YFinance e li salva in PriceCache.
    initial=True scarica da WARMUP_START (primo avvio);
    initial=False scarica solo gli ultimi 2 giorni (refresh periodico).
    """
    tickers = list(dict.fromkeys(
        ETF_UNIVERSE + ["^VIX", "DX-Y.NYB", "GC=F", "SI=F",
                         "^TNX", "^IRX", "FXE"]
    ))

    period = None
    start_date = None
    if initial:
        start_date = WARMUP_START
        print(f"[market_data] Initial download from {WARMUP_START}...")
    else:
        period = "5d"

    try:
        kwargs = dict(
            tickers=tickers,
            auto_adjust=True,
            progress=False,
            group_by="ticker",
            threads=True,
        )
        if start_date:
            kwargs["start"] = start_date
        else:
            kwargs["period"] = period

        raw = yf.download(**kwargs)
    except Exception as e:
        print(f"[market_data] YFinance download error: {e}")
        return

    if raw is None or raw.empty:
        print("[market_data] YFinance returned empty data")
        return

    count = 0
    for ticker in tickers:
        clean_ticker = ticker.replace("^", "").replace("=F", "").\
            replace("-Y.NYB", "")
        # Mapping ticker speciali
        if ticker == "DX-Y.NYB":
            clean_ticker = "DXY"
        elif ticker == "GC=F":
            clean_ticker = "GC"
        elif ticker == "SI=F":
            clean_ticker = "SI"
        elif ticker == "^VIX":
            clean_ticker = "VIX"
        elif ticker == "^TNX":
            clean_ticker = "TNX"
        elif ticker == "^IRX":
            clean_ticker = "IRX"

        try:
            if isinstance(raw.columns, pd.MultiIndex):
                if ticker in raw.columns.get_level_values(0):
                    df = raw[ticker].dropna(subset=["Close"])
                else:
                    continue
            else:
                # Single ticker case
                df = raw.dropna(subset=["Close"])

            if len(df) == 0:
                continue

            for idx_date, row in df.iterrows():
                date_str = str(idx_date.date())
                close_val = float(row["Close"])
                if np.isnan(close_val):
                    continue

                existing = db.query(PriceCache).filter_by(
                    ticker=clean_ticker, date=date_str
                ).first()

                if existing:
                    existing.close = close_val
                    existing.open = float(row.get("Open", close_val))
                    existing.high = float(row.get("High", close_val))
                    existing.low = float(row.get("Low", close_val))
                    existing.volume = float(row.get("Volume", 0))
                else:
                    db.add(PriceCache(
                        ticker=clean_ticker,
                        date=date_str,
                        close=close_val,
                        open=float(row.get("Open", close_val)),
                        high=float(row.get("High", close_val)),
                        low=float(row.get("Low", close_val)),
                        volume=float(row.get("Volume", 0)),
                    ))
                count += 1

        except Exception as e:
            print(f"[market_data] Error processing {ticker}: {e}")
            db.rollback()
            continue

    try:
        db.commit()
    except Exception as e:
        print(f"[market_data] Commit error: {e}")
        db.rollback()

    db.merge(Metadata(key="last_price_update",
                       value=datetime.now().isoformat()))
    db.commit()
    print(f"[market_data] Saved {count} price records")


def _compute_returns(db: Session, ticker: str, last_price: float) -> dict:
    """Compute 1D, 1W, 1M, 1Y and YTD returns from PriceCache."""
    from datetime import date, timedelta

    today = date.today()
    # Get all prices for this ticker ordered by date desc (for efficiency)
    all_prices = (db.query(PriceCache.date, PriceCache.close)
                    .filter(PriceCache.ticker == ticker)
                    .order_by(PriceCache.date.desc())
                    .all())

    if not all_prices:
        return {"change_1d_pct": 0.0, "change_1w_pct": 0.0,
                "change_1m_pct": 0.0, "change_1y_pct": 0.0,
                "change_ytd_pct": 0.0}

    # Build a date->close lookup
    price_map = {row.date: row.close for row in all_prices}
    dates_sorted = sorted(price_map.keys(), reverse=True)

    def _find_price_near(target_str: str) -> float | None:
        """Find the closest price on or before target date."""
        for d in dates_sorted:
            if d <= target_str:
                return price_map[d]
        return None

    # 1D: previous trading day
    prev_1d = price_map.get(dates_sorted[1]) if len(dates_sorted) > 1 else None
    chg_1d = ((last_price - prev_1d) / prev_1d * 100) if prev_1d else 0.0

    # 1W: ~5 trading days ago
    target_1w = (today - timedelta(days=7)).isoformat()
    p_1w = _find_price_near(target_1w)
    chg_1w = ((last_price - p_1w) / p_1w * 100) if p_1w else 0.0

    # 1M: ~22 trading days ago
    target_1m = (today - timedelta(days=30)).isoformat()
    p_1m = _find_price_near(target_1m)
    chg_1m = ((last_price - p_1m) / p_1m * 100) if p_1m else 0.0

    # 1Y: ~252 trading days ago
    target_1y = (today - timedelta(days=365)).isoformat()
    p_1y = _find_price_near(target_1y)
    chg_1y = ((last_price - p_1y) / p_1y * 100) if p_1y else 0.0

    # YTD: from Jan 1 of current year
    ytd_start = f"{today.year}-01-01"
    p_ytd = _find_price_near(ytd_start)
    # If no price found before/on Jan 1, try first available in this year
    if p_ytd is None:
        for d in sorted(price_map.keys()):
            if d >= ytd_start:
                p_ytd = price_map[d]
                break
    chg_ytd = ((last_price - p_ytd) / p_ytd * 100) if p_ytd else 0.0

    return {
        "change_1d_pct": round(chg_1d, 2),
        "change_1w_pct": round(chg_1w, 2),
        "change_1m_pct": round(chg_1m, 2),
        "change_1y_pct": round(chg_1y, 2),
        "change_ytd_pct": round(chg_ytd, 2),
    }


def get_market_snapshot(db: Session) -> dict:
    """
    Costruisce lo snapshot di mercato per il frontend.
    Legge da PriceCache per i valori attuali.
    Calcola change_1d e change_ytd.
    """
    indices = []
    for name, ticker in INDEX_MAP.items():
        clean = ticker.replace("^", "")
        rows = (db.query(PriceCache)
                  .filter(PriceCache.ticker == clean)
                  .order_by(PriceCache.date.desc())
                  .limit(1).all())

        if len(rows) == 0:
            continue

        last_price = rows[0].close
        returns = _compute_returns(db, clean, last_price)

        indices.append({
            "name": name, "ticker": ticker,
            "last_price": round(last_price, 2),
            **returns,
        })

    assets = []
    for ticker in ETF_UNIVERSE:
        rows = (db.query(PriceCache)
                  .filter(PriceCache.ticker == ticker)
                  .order_by(PriceCache.date.desc())
                  .limit(1).all())
        if len(rows) == 0:
            continue

        last_price = rows[0].close
        returns = _compute_returns(db, ticker, last_price)

        assets.append({
            "ticker": ticker,
            "last_price": round(last_price, 2),
            **returns,
            "volume": float(rows[0].volume or 0),
            "is_etf": True,
        })

    last_meta = db.query(Metadata).filter_by(
        key="last_price_update"
    ).first()

    return {
        "indices": indices,
        "assets":  assets,
        "last_updated": last_meta.value if last_meta else "",
        "market_open": is_market_open(),
        "next_friday": get_next_friday_close_et().strftime("%Y-%m-%d"),
        "seconds_to_friday_close": seconds_to_next_friday_close(),
    }

```

---


### `backend/modules/meta_labeler/__init__.py`

```python
# Package init for meta_labeler

```

---


### `backend/modules/meta_labeler/service.py`

```python
"""
Meta-labeler: calcolo Bet Quality via LightGBM.
Carica il modello pre-addestrato dal Drive.
Se il modello non è disponibile, usa un fallback basato su Chronos width.
"""
import json
import numpy as np
import pandas as pd
import joblib
from pathlib import Path
from config import (LGB_MODEL_PATH, LGB_PARAMS_PATH,
                    DATASET_PATH, TRIPLE_BARRIER_PATH)

_lgb_model = None
_model_loaded = False
_feature_columns: list[str] | None = None


def _get_feature_columns() -> list[str]:
    """
    Carica l'ordine esatto delle feature dal dataset di riferimento.
    """
    global _feature_columns
    if _feature_columns is None:
        try:
            df = pd.read_parquet(DATASET_PATH, columns=None)
            # Le colonne ML_FEAT_* sono quelle usate dal modello
            _feature_columns = [c for c in df.columns
                                if c.startswith("ML_FEAT_")]
            print(f"[meta_labeler] Feature columns loaded: {len(_feature_columns)}")
        except Exception as e:
            print(f"[meta_labeler] Cannot load feature columns: {e}")
            _feature_columns = []
    return _feature_columns


def _load_lgb_model():
    """
    Carica il modello LightGBM. Se non esiste il file pre-addestrato,
    tenta di ricostruirlo dai dati di training disponibili.
    """
    global _lgb_model, _model_loaded

    if _model_loaded:
        return _lgb_model

    _model_loaded = True

    # Tentativo 1: caricare modello salvato
    pkl_path = LGB_MODEL_PATH.with_suffix(".pkl")
    for candidate in [LGB_MODEL_PATH, pkl_path,
                      LGB_MODEL_PATH.parent / "LGB_FINAL_MODEL.txt"]:
        if candidate.exists():
            try:
                if str(candidate).endswith(".pkl"):
                    _lgb_model = joblib.load(candidate)
                else:
                    import lightgbm as lgb
                    _lgb_model = lgb.Booster(model_file=str(candidate))
                print(f"[meta_labeler] Model loaded from {candidate}")
                return _lgb_model
            except Exception as e:
                print(f"[meta_labeler] Failed to load {candidate}: {e}")

    # Tentativo 2: ricostruire da dati disponibili (one-time)
    if LGB_PARAMS_PATH.exists() and DATASET_PATH.exists() and TRIPLE_BARRIER_PATH.exists():
        try:
            _lgb_model = _build_lgb_model()
            return _lgb_model
        except Exception as e:
            print(f"[meta_labeler] Failed to build model: {e}")

    print("[meta_labeler] WARNING: LGB model not available. Using fallback bet quality.")
    return None


def _build_lgb_model():
    """
    Ricostruisce il modello LGB dai file di training disponibili.
    Questo è un recovery di un artefatto mancante, non un retraining.
    """
    import lightgbm as lgb

    print("[meta_labeler] Building LGB model from training data...")

    with open(LGB_PARAMS_PATH, "r") as f:
        best_params = json.load(f)

    dataset = pd.read_parquet(DATASET_PATH)
    labels = pd.read_parquet(TRIPLE_BARRIER_PATH)

    feat_cols = [c for c in dataset.columns if c.startswith("ML_FEAT_")]
    # Aggiungere colonne di inferenza se presenti
    for extra in ["TFM_t1", "TFM_t5", "TFM_t20", "CHR_Median_t5", "CHR_Width_t5"]:
        if extra in dataset.columns:
            feat_cols.append(extra)

    # Merge features e labels
    common_idx = dataset.index.intersection(labels.index)
    X = dataset.loc[common_idx, feat_cols].dropna()
    y = labels.loc[X.index]

    if isinstance(y, pd.DataFrame):
        y = y.iloc[:, 0]

    # Train period: 2006-2018
    train_mask = X.index < "2019-01-01"
    X_train = X[train_mask]
    y_train = y[train_mask]

    if len(X_train) < 100:
        raise ValueError(f"Not enough training data: {len(X_train)} rows")

    model = lgb.LGBMClassifier(
        **best_params,
        random_state=42,
        verbose=-1
    )
    model.fit(X_train, y_train)

    # Salva per uso futuro
    save_path = LGB_MODEL_PATH.with_suffix(".pkl")
    joblib.dump(model, save_path)
    print(f"[meta_labeler] Model built and saved to {save_path}")

    return model


def compute_bet_quality(ml_features_row: pd.Series,
                        inferences: dict,
                        ratio_id: str,
                        threshold: float) -> tuple[float, bool]:
    """
    Calcola Bet Quality per un singolo trade.

    Args:
        ml_features_row: riga del DataFrame ML features (index=feature names)
        inferences: dict con tfm_t1, tfm_t5, tfm_t20, chr_median_t5, chr_width_t5
        ratio_id: es. "R01"
        threshold: soglia di ammissione (default 0.50)

    Returns:
        (bet_quality_score, is_admitted)
    """
    model = _load_lgb_model()

    if model is None:
        # Fallback: usa Chronos width come proxy di confidence
        # Width piccolo = alta confidenza nel segnale
        chr_width = inferences.get("chr_width_t5")
        if chr_width is not None and not np.isnan(chr_width):
            bq = max(0.0, min(1.0, 1.0 - abs(chr_width)))
        else:
            bq = 0.55  # default moderato
        return bq, bq >= threshold

    feat_cols = _get_feature_columns()
    if not feat_cols:
        return 0.55, True

    # Costruisci feature vector nell'ordine esatto del training
    features = {}
    for col in feat_cols:
        if col in ml_features_row.index:
            features[col] = ml_features_row[col]
        else:
            features[col] = 0.0

    # Aggiungi colonne di inferenza
    for key, col_name in [("tfm_t1", "TFM_t1"), ("tfm_t5", "TFM_t5"),
                          ("tfm_t20", "TFM_t20"),
                          ("chr_median_t5", "CHR_Median_t5"),
                          ("chr_width_t5", "CHR_Width_t5")]:
        val = inferences.get(key)
        features[col_name] = val if val is not None and not np.isnan(val) else 0.0

    X = pd.DataFrame([features])

    try:
        if hasattr(model, "predict_proba"):
            bq = float(model.predict_proba(X)[0, 1])
        else:
            # lightgbm Booster
            bq = float(model.predict(X)[0])
    except Exception:
        bq = 0.55

    return bq, bq >= threshold

```

---


### `backend/modules/scheduler/__init__.py`

```python
# Package init for scheduler

```

---


### `backend/modules/scheduler/service.py`

```python
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from zoneinfo import ZoneInfo
from database.connection import SessionLocal
from config import PRICES_REFRESH_MINUTES

scheduler = BackgroundScheduler(timezone=ZoneInfo("America/New_York"))

# Timezone references
ET = ZoneInfo("America/New_York")
IT = ZoneInfo("Europe/Rome")


def _refresh_prices_job():
    from modules.market_data.service import refresh_prices
    db = SessionLocal()
    try:
        refresh_prices(db)
    except Exception as e:
        print(f"[scheduler] refresh_prices error: {e}")
    finally:
        db.close()


def _eodhd_macro_job():
    """
    Refresh macro data from EODHD.
    Scheduled 4x/day on weekdays: 09:00, 15:30, 18:00, 21:00 IT.
    """
    from modules.eodhd.service import refresh_all_macro
    db = SessionLocal()
    try:
        refresh_all_macro(db)
    except Exception as e:
        print(f"[scheduler] EODHD macro refresh error: {e}")
    finally:
        db.close()


def _initial_data_load():
    """
    Scarica dati storici al primo avvio (se DB vuoto).
    Also triggers initial EODHD macro fetch.
    """
    from database.models import PriceCache
    db = SessionLocal()
    try:
        count = db.query(PriceCache).count()
        if count < 100:
            print("[scheduler] DB empty or sparse, running initial data load...")
            from modules.market_data.service import refresh_prices
            refresh_prices(db, initial=True)
            print("[scheduler] Initial data load complete.")
        else:
            print(f"[scheduler] DB has {count} price records, skipping initial load.")
            from modules.market_data.service import refresh_prices
            refresh_prices(db)

        # Initial EODHD macro fetch
        try:
            from modules.eodhd.service import refresh_all_macro
            refresh_all_macro(db)
        except Exception as e:
            print(f"[scheduler] Initial EODHD load error: {e}")
            db.rollback()

    except Exception as e:
        print(f"[scheduler] Initial load error: {e}")
    finally:
        db.close()

    # Backfill inference for missing 2026 Fridays (separate session)
    db2 = SessionLocal()
    try:
        from modules.inference.service import backfill_inference
        backfill_inference(db2)
    except Exception as e:
        print(f"[scheduler] Inference backfill error: {e}")
    finally:
        db2.close()

    # Compute initial backtest after inference is ready (separate session)
    db3 = SessionLocal()
    try:
        from modules.backtest.service import get_or_compute_backtest
        from modules.backtest.schemas import BacktestParams
        from config import (DEFAULT_BET_QUALITY, DEFAULT_HRP_ALPHA,
                            DEFAULT_K_SIGMOID, DEFAULT_C_SOGLIA,
                            DEFAULT_K_UP, DEFAULT_K_DOWN)
        params = BacktestParams(
            bet_quality=DEFAULT_BET_QUALITY,
            hrp_alpha=DEFAULT_HRP_ALPHA,
            k_sigmoid=DEFAULT_K_SIGMOID,
            c_soglia=DEFAULT_C_SOGLIA,
            k_up=DEFAULT_K_UP,
            k_down=DEFAULT_K_DOWN,
        )
        result = get_or_compute_backtest(params, db3)
        pts = len(result.get("series", []))
        print(f"[scheduler] Initial backtest computed: {pts} points")
    except Exception as e:
        print(f"[scheduler] Initial backtest error: {e}")
    finally:
        db3.close()


def _friday_close_job():
    """
    Eseguito ogni venerdì alle 16:05 ET (5 minuti dopo chiusura NYSE).
    Full pipeline: prices → inference → backtest.
    """
    from modules.market_data.service import refresh_prices
    from modules.inference.service import trigger_fm_update
    from modules.backtest.service import get_or_compute_backtest
    from modules.backtest.schemas import BacktestParams
    from config import (DEFAULT_BET_QUALITY, DEFAULT_HRP_ALPHA,
                        DEFAULT_K_SIGMOID, DEFAULT_C_SOGLIA,
                        DEFAULT_K_UP, DEFAULT_K_DOWN)

    db = SessionLocal()
    try:
        # Step 1: Final price update
        refresh_prices(db)
        print("[scheduler] Friday prices updated.")

        # Step 2: Run TimesFM + Chronos inference (background, may take 5-15 min)
        import threading
        def _run_inference():
            idb = SessionLocal()
            try:
                trigger_fm_update(idb)
                print("[scheduler] Friday inference complete.")
            except Exception as e:
                print(f"[scheduler] Inference error: {e}")
            finally:
                idb.close()

        t = threading.Thread(target=_run_inference, daemon=True)
        t.start()

        # Step 3: Compute backtest with default params
        params = BacktestParams(
            bet_quality=DEFAULT_BET_QUALITY,
            hrp_alpha=DEFAULT_HRP_ALPHA,
            k_sigmoid=DEFAULT_K_SIGMOID,
            c_soglia=DEFAULT_C_SOGLIA,
            k_up=DEFAULT_K_UP,
            k_down=DEFAULT_K_DOWN,
        )
        get_or_compute_backtest(params, db)
        print("[scheduler] Friday close job completed.")

    except Exception as e:
        print(f"[scheduler] Friday close job error: {e}")
    finally:
        db.close()


def start_scheduler():
    import threading

    # Caricamento dati iniziale in background (non blocca avvio server)
    t = threading.Thread(target=_initial_data_load, daemon=True)
    t.start()

    # Aggiornamento prezzi ogni 2 minuti
    scheduler.add_job(
        _refresh_prices_job,
        trigger=IntervalTrigger(minutes=PRICES_REFRESH_MINUTES),
        id="refresh_prices",
        replace_existing=True,
    )

    # EODHD macro refresh: 4x/day on weekdays
    # Times in Italian: 09:00, 15:30, 18:00, 21:00
    # Converted to ET: 03:00, 09:30, 12:00, 15:00
    for job_id, (hour, minute) in [
        ("eodhd_morning", (3, 0)),
        ("eodhd_us_open", (9, 30)),
        ("eodhd_midday", (12, 0)),
        ("eodhd_evening", (15, 0)),
    ]:
        scheduler.add_job(
            _eodhd_macro_job,
            trigger=CronTrigger(
                day_of_week="mon-fri",
                hour=hour,
                minute=minute,
                timezone=ET
            ),
            id=job_id,
            replace_existing=True,
        )

    # Job venerdì sera: full pipeline
    scheduler.add_job(
        _friday_close_job,
        trigger=CronTrigger(
            day_of_week="fri",
            hour=16,
            minute=5,
            timezone=ET
        ),
        id="friday_close",
        replace_existing=True,
    )

    scheduler.start()
    print("[scheduler] Scheduler avviato (prices 2min, EODHD 4x/day, Friday pipeline).")


def stop_scheduler():
    scheduler.shutdown()
    print("[scheduler] Scheduler fermato.")

```

---


### `backend/modules/signals/__init__.py` (file vuoto — creare comunque)

```python
```

---


### `backend/modules/signals/controller.py`

```python
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from database.connection import get_db
from modules.signals.service import get_weekly_signals
from modules.signals.schemas import WeeklySignalResponse
import csv
import io

router = APIRouter()


@router.get("/weekly", response_model=WeeklySignalResponse)
def weekly_signals(
    friday: str | None = Query(None, description="YYYY-MM-DD"),
    threshold: float = Query(0.50, ge=0.0, le=1.0),
    db: Session = Depends(get_db)
):
    return get_weekly_signals(db, friday, threshold)


@router.get("/weekly/csv")
def weekly_signals_csv(
    friday: str | None = Query(None),
    threshold: float = Query(0.50, ge=0.0, le=1.0),
    db: Session = Depends(get_db)
):
    """Download weekly signals as CSV file."""
    data = get_weekly_signals(db, friday, threshold)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "ratio_id", "pair", "direction", "long_ticker",
        "bet_quality", "status", "tfm_t5", "current_ratio",
        "realized_return"
    ])

    for s in data["signals"]:
        writer.writerow([
            s["ratio_id"],
            f"{s['numerator']}/{s['denominator']}",
            s["direction"],
            s["long_ticker"],
            s["bet_quality"],
            s["status"],
            s.get("tfm_t5", ""),
            s.get("current_ratio", ""),
            s.get("realized_return", ""),
        ])

    output.seek(0)
    filename = f"signals_{data['friday_date']}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

```

---


### `backend/modules/signals/service.py`

```python
"""
Segnale della Settimana: assembla i segnali per un dato venerdì.
Per ogni ratio: direzione (TFM), bet quality (LGB/fallback), stato.
"""
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session
from database.models import InferenceCache, PriceCache, BacktestResult
from config import (RATIOS, DISPLAY_START, DEFAULT_BET_QUALITY,
                    CRISIS_STATE_IDX)


def get_available_fridays(db: Session) -> list[str]:
    rows = (db.query(InferenceCache.friday_date)
              .distinct()
              .filter(InferenceCache.friday_date >= DISPLAY_START)
              .order_by(InferenceCache.friday_date.desc())
              .all())
    return [r[0] for r in rows]


def get_weekly_signals(db: Session, friday: str | None = None,
                       threshold: float = DEFAULT_BET_QUALITY) -> dict:
    available = get_available_fridays(db)
    if not available:
        return {
            "friday_date": "", "available_fridays": [],
            "regime_id": 0, "regime_name": "N/D",
            "is_crisis": False, "n_active": 0, "n_filtered": 0,
            "signals": []
        }

    if friday is None or friday not in available:
        friday = available[0]

    # Load inferences for this Friday
    inf_rows = (db.query(InferenceCache)
                  .filter(InferenceCache.friday_date == friday)
                  .all())
    inf_map = {}
    for r in inf_rows:
        inf_map[r.ratio_id] = {
            "tfm_t5": r.tfm_t5,
            "chr_median_t5": r.chr_median_t5,
            "chr_width_t5": r.chr_width_t5,
        }

    # Get current ratio values from prices
    ratio_values = _get_ratio_values(db, friday)

    # Get regime for this Friday from backtest results
    regime_id, regime_name, is_crisis = _get_regime_for_friday(db, friday)

    signals = []
    n_active = 0
    n_filtered = 0

    for ratio_id, (num, den) in RATIOS.items():
        inf = inf_map.get(ratio_id)
        cur_ratio = ratio_values.get(ratio_id)

        if inf is None or cur_ratio is None:
            signals.append({
                "ratio_id": ratio_id,
                "numerator": num,
                "denominator": den,
                "direction": "N/A",
                "long_ticker": "",
                "short_ticker": "",
                "bet_quality": 0.0,
                "is_active": False,
                "status": "no_data",
                "tfm_t5": None,
                "tfm_projection": None,
                "current_ratio": cur_ratio,
                "chr_median_t5": None,
                "chr_width_t5": None,
            })
            continue

        tfm_t5 = inf["tfm_t5"]
        if tfm_t5 is None or np.isnan(tfm_t5):
            signals.append({
                "ratio_id": ratio_id,
                "numerator": num,
                "denominator": den,
                "direction": "N/A",
                "long_ticker": "",
                "short_ticker": "",
                "bet_quality": 0.0,
                "is_active": False,
                "status": "no_data",
                "tfm_t5": None,
                "tfm_projection": None,
                "current_ratio": cur_ratio,
                "chr_median_t5": inf.get("chr_median_t5"),
                "chr_width_t5": inf.get("chr_width_t5"),
            })
            continue

        # Direction: TFM_t5 > current → long numerator
        if tfm_t5 > cur_ratio:
            direction = "LONG_NUM"
            long_tick = num
            short_tick = den
        else:
            direction = "LONG_DEN"
            long_tick = den
            short_tick = num

        # Bet quality (fallback: Chronos width-based)
        chr_width = inf.get("chr_width_t5")
        if chr_width is not None and not np.isnan(chr_width):
            bq = max(0.0, min(1.0, 1.0 - abs(chr_width)))
        else:
            bq = 0.55

        is_active = bq >= threshold and not is_crisis
        status = "attivo" if is_active else ("crisis" if is_crisis else "filtrato")
        if is_active:
            n_active += 1
        else:
            n_filtered += 1

        # TFM projection direction
        tfm_proj = None
        if abs(tfm_t5 - cur_ratio) > 1e-8:
            tfm_proj = "BULLISH" if tfm_t5 > cur_ratio else "BEARISH"

        signals.append({
            "ratio_id": ratio_id,
            "numerator": num,
            "denominator": den,
            "direction": direction,
            "long_ticker": long_tick,
            "short_ticker": short_tick,
            "bet_quality": round(bq, 4),
            "is_active": is_active,
            "status": status,
            "tfm_t5": round(tfm_t5, 6),
            "tfm_projection": tfm_proj,
            "current_ratio": round(cur_ratio, 6),
            "chr_median_t5": round(inf.get("chr_median_t5") or 0, 6),
            "chr_width_t5": round(inf.get("chr_width_t5") or 0, 6),
        })

    # Sort by bet_quality descending
    signals.sort(key=lambda s: s["bet_quality"], reverse=True)

    # Compute realized returns for past Fridays (Task 1.4)
    if friday != available[0]:
        next_fri = _get_next_friday(friday, available)
        if next_fri:
            for sig in signals:
                if sig["is_active"] and sig["long_ticker"]:
                    sig["realized_return"] = _compute_realized_return(
                        db, sig["long_ticker"], friday, next_fri)
                else:
                    sig["realized_return"] = None
        else:
            for sig in signals:
                sig["realized_return"] = None
    else:
        for sig in signals:
            sig["realized_return"] = None

    return {
        "friday_date": friday,
        "available_fridays": available,
        "regime_id": regime_id,
        "regime_name": regime_name,
        "is_crisis": is_crisis,
        "n_active": n_active,
        "n_filtered": n_filtered,
        "signals": signals,
    }


def _get_ratio_values(db: Session, friday: str) -> dict:
    """Get log-ratio values for a specific Friday."""
    ratio_vals = {}
    for ratio_id, (num, den) in RATIOS.items():
        p_num = (db.query(PriceCache)
                   .filter(PriceCache.ticker == num,
                           PriceCache.date == friday)
                   .first())
        p_den = (db.query(PriceCache)
                   .filter(PriceCache.ticker == den,
                           PriceCache.date == friday)
                   .first())
        if p_num and p_den and p_den.close > 0 and p_num.close > 0:
            ratio_vals[ratio_id] = float(
                np.log(p_num.close) - np.log(p_den.close)
            )
    return ratio_vals


def _get_regime_for_friday(db: Session, friday: str) -> tuple:
    from modules.hmm.service import REGIME_NAMES
    bt = (db.query(BacktestResult)
            .filter(BacktestResult.friday_date == friday)
            .first())
    if bt:
        regime_id = bt.regime or 0
        return (
            regime_id,
            REGIME_NAMES.get(regime_id, f"Stato {regime_id}"),
            bt.is_crisis or False
        )

    # Fallback: use nearest prior backtest result
    prev = (db.query(BacktestResult)
              .filter(BacktestResult.friday_date < friday)
              .order_by(BacktestResult.friday_date.desc())
              .first())
    if prev:
        regime_id = prev.regime or 0
        return (
            regime_id,
            REGIME_NAMES.get(regime_id, f"Stato {regime_id}"),
            prev.is_crisis or False
        )

    return (0, "N/D", False)


def _compute_realized_return(db: Session, ticker: str,
                              entry_friday: str, exit_friday: str):
    """Compute simple return for a ticker between two Fridays."""
    p0 = (db.query(PriceCache)
             .filter(PriceCache.ticker == ticker,
                     PriceCache.date == entry_friday)
             .first())
    p1 = (db.query(PriceCache)
             .filter(PriceCache.ticker == ticker,
                     PriceCache.date == exit_friday)
             .first())
    if p0 and p1 and p0.close and p0.close > 0:
        return round((p1.close - p0.close) / p0.close, 6)
    return None


def _get_next_friday(friday: str, available_fridays: list[str]):
    """Get the next Friday after the given one (available is sorted desc)."""
    try:
        idx = available_fridays.index(friday)
    except ValueError:
        return None
    if idx > 0:
        return available_fridays[idx - 1]
    return None

```

---



## 🅰️ FRONTEND — Codice Completo (Angular 21 Standalone)

Tutte le componenti sono **standalone** (no NgModules). Ogni componente ha template e styles inline.
Angular 21 usa il nuovo build system (`@angular/build:application`).


### `frontend/src/index.html`

```html
<!doctype html>
<html lang="it">
<head>
  <meta charset="utf-8">
  <title>Trading Dashboard — Sistema Algoritmico</title>
  <base href="/">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="icon" type="image/x-icon" href="favicon.ico">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Montserrat:wght@400;500;600;700;800&family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
</head>
<body>
  <app-root></app-root>
</body>
</html>

```

---


### `frontend/src/main.ts`

```typescript
import { bootstrapApplication } from '@angular/platform-browser';
import { appConfig } from './app/app.config';
import { AppComponent } from './app/app.component';

bootstrapApplication(AppComponent, appConfig)
  .catch((err) => console.error(err));

```

---


### `frontend/src/styles.scss`

```scss
/* TASTE Design System — Global Styles */

:root {
  --font-sans: 'Calibri', 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif;
  --font-mono: 'Montserrat', 'Arial', sans-serif;
  --font-numbers: 'Montserrat', 'Arial', sans-serif;

  --color-bg: #0f1117;
  --color-surface: #1a1d2e;
  --color-surface-2: #232640;
  --color-border: #2d3154;
  --color-border-subtle: #252845;

  --color-text-primary: #e2e8f0;
  --color-text-secondary: #a0aec0;
  --color-text-muted: #8892a4;

  --color-accent: #10b981;
  --color-accent-light: rgba(16, 185, 129, 0.10);
  --color-danger: #ef4444;
  --color-danger-light: rgba(239, 68, 68, 0.10);
  --color-warning: #f59e0b;
  --color-success: #10b981;
  --color-info: #3b82f6;

  --color-header-bg: #141722;
  --color-header-text: #e2e8f0;
  --color-header-muted: #8892a4;

  --radius-sm: 6px;
  --radius-md: 10px;
  --radius-lg: 14px;

  --shadow-sm: 0 1px 3px rgba(0, 0, 0, 0.4);
  --shadow-md: 0 2px 8px rgba(0, 0, 0, 0.5);
  --shadow-hover: 0 4px 16px rgba(0, 0, 0, 0.5);

  --ease-premium: cubic-bezier(0.16, 1, 0.3, 1);
  --transition-base: all 0.25s var(--ease-premium);
}

*, *::before, *::after {
  box-sizing: border-box;
}

html, body {
  margin: 0;
  padding: 0;
  background: var(--color-bg);
  color: var(--color-text-primary);
  font-family: var(--font-sans);
  font-size: 14px;
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

::-webkit-scrollbar { width: 5px; height: 5px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb {
  background: rgba(107, 114, 128, 0.35);
  border-radius: 4px;
}
::-webkit-scrollbar-thumb:hover {
  background: rgba(107, 114, 128, 0.55);
}

[data-theme='light'] ::-webkit-scrollbar-thumb {
  background: rgba(107, 114, 128, 0.25);
}
[data-theme='light'] ::-webkit-scrollbar-thumb:hover {
  background: rgba(107, 114, 128, 0.45);
}

/* ── Light theme override ── */
[data-theme='light'] {
  --color-bg: #f3f4f6;
  --color-surface: #ffffff;
  --color-border: #d1d5db;
  --color-border-subtle: #e5e7eb;

  --color-text-primary: #1f2937;
  --color-text-secondary: #4b5563;
  --color-text-muted: #9ca3af;

  --color-accent: #059669;
  --color-accent-light: rgba(5, 150, 105, 0.10);
  --color-danger: #dc2626;
  --color-danger-light: rgba(220, 38, 38, 0.08);
  --color-warning: #d97706;
  --color-success: #059669;

  --color-header-bg: #ffffff;
  --color-header-text: #1f2937;
  --color-header-muted: #6b7280;

  --shadow-sm: 0 1px 3px rgba(0, 0, 0, 0.08);
  --shadow-md: 0 2px 8px rgba(0, 0, 0, 0.10);
  --shadow-hover: 0 4px 16px rgba(0, 0, 0, 0.10);
}

/* Numeric font utility — apply to data-heavy elements */
.num, [data-num] {
  font-family: var(--font-numbers);
  font-variant-numeric: tabular-nums;
}

/* Tabular nums for all numeric data */
td, th, .metric-value, .ret-val, .timer, .kpi-value, .perf-table td,
[data-num], .num {
  font-variant-numeric: tabular-nums;
}

```

---


### `frontend/src/environments/environment.ts`

```typescript
export const environment = {
  production: false,
  apiUrl: 'http://localhost:8000/api',
  priceRefreshMs: 120000,   // 2 minuti
};

```

---


### `frontend/src/app/app.component.ts`

```typescript
import { Component } from '@angular/core';
import { RouterOutlet } from '@angular/router';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet],
  template: `<router-outlet></router-outlet>`,
})
export class AppComponent {
}

```

---


### `frontend/src/app/app.config.ts`

```typescript
import { ApplicationConfig } from '@angular/core';
import { provideRouter } from '@angular/router';
import { provideHttpClient } from '@angular/common/http';
import { provideAnimations } from '@angular/platform-browser/animations';
import { routes } from './app.routes';
import { provideEchartsCore } from 'ngx-echarts';

export const appConfig: ApplicationConfig = {
  providers: [
    provideRouter(routes),
    provideHttpClient(),
    provideAnimations(),
    provideEchartsCore({ echarts: () => import('echarts') }),
  ]
};

```

---


### `frontend/src/app/app.routes.ts`

```typescript
import { Routes } from '@angular/router';
import { DashboardComponent } from './pages/dashboard/dashboard.component';

export const routes: Routes = [
  { path: '', component: DashboardComponent },
  { path: '**', redirectTo: '' }
];

```

---


### `frontend/src/app/core/models/analytics.model.ts`

```typescript
export interface RatioSignal {
  ratio_id: string;
  numerator: string;
  denominator: string;
  direction: string;
  long_ticker: string;
  short_ticker: string;
  bet_quality: number;
  is_active: boolean;
  status: string;
  tfm_t5: number | null;
  tfm_projection: string | null;  // "BULLISH" | "BEARISH" | null
  current_ratio: number | null;
  chr_median_t5: number | null;
  chr_width_t5: number | null;
  realized_return: number | null;
}

export interface WeeklySignalResponse {
  friday_date: string;
  available_fridays: string[];
  regime_id: number;
  regime_name: string;
  is_crisis: boolean;
  n_active: number;
  n_filtered: number;
  signals: RatioSignal[];
}

export interface DecayPoint {
  date: string;
  decay_value: number;
  avg_correlation: number;
  regime: number;
}

export interface DecayHistoryResponse {
  series: DecayPoint[];
}

export interface CorrelationHeatmapResponse {
  tickers: string[];
  matrix: number[][];
  as_of_date: string;
  window: string;
  avg_correlation: number;
  max_correlation: number;
  n_high_pairs: number;
}

export interface DrawdownInfo {
  current_drawdown_pct: number;
  max_drawdown_pct: number;
  days_since_peak: number;
  peak_date: string;
  peak_value: number;
  current_value: number;
}

export interface DrawdownHistoryPoint {
  date: string;
  drawdown_pct: number;
}

export interface DrawdownResponse {
  normal: DrawdownInfo;
  crisis: DrawdownInfo;
  combined: DrawdownInfo;
  as_of_date: string;
  history: DrawdownHistoryPoint[];
}

export interface ChronosBand {
  ratio_id: string;
  numerator: string;
  denominator: string;
  current_value: number;
  median: number;
  upper_95: number;
  lower_5: number;
  tfm_t5: number | null;
  tfm_projection: string | null;  // "BULLISH" | "BEARISH" | null
  direction: string;
  is_active: boolean;
}

export interface ChronosBandsResponse {
  friday_date: string;
  available_fridays: string[];
  bands: ChronosBand[];
}

export interface YearlyMetrics {
  year: number;
  cagr: number;
  sharpe: number;
  max_drawdown: number;
  total_return: number;
  n_weeks: number;
  spy_cagr: number;
  spy_sharpe: number;
  spy_max_drawdown: number;
  spy_total_return: number;
}

export interface YearlyBreakdownResponse {
  years: YearlyMetrics[];
}

export interface OperationalStatus {
  n_active_trades: number;
  regime_name: string;
  regime_id: number;
  is_crisis: boolean;
  decay_value: number;
  last_friday: string;
}

// Task 2.2 — ETF Performance
export interface EtfPerformanceItem {
  ticker: string;
  algo_return: number;
  bh_return: number;
  alpha: number;
  n_trades: number;
}

export interface EtfPerformanceResponse {
  start_date: string;
  end_date: string;
  etfs: EtfPerformanceItem[];
}

// Task 2.3 — Regime Stats
export interface RegimeStatItem {
  regime_id: number;
  regime_name: string;
  n_weeks: number;
  win_rate: number;
  avg_return: number;
  total_trades: number;
}

export interface RegimeStatsResponse {
  start_date: string;
  regimes: RegimeStatItem[];
}

// Task 2.6 — Weekly Decomposition
export interface ContributionItem {
  ticker: string;
  weight: number;
  return_pct: number;
  contribution: number;
}

export interface WeeklyDecompositionResponse {
  friday_date: string;
  next_friday: string;
  contributions: ContributionItem[];
  total_return: number;
}

```

---


### `frontend/src/app/core/models/backtest.model.ts`

```typescript
export interface BacktestParams {
  bet_quality: number;
  hrp_alpha: number;
  k_sigmoid: number;
  c_soglia: number;
  k_up: number;
  k_down: number;
}

export interface WeeklyPoint {
  date: string;
  portfolio_value: number;
  weekly_return: number;
  regime: number;
  decay_value: number;
  n_trades: number;
  is_crisis: boolean;
}

export interface BacktestResponse {
  params_hash: string;
  is_default: boolean;
  series: WeeklyPoint[];
  cagr: number;
  sharpe: number;
  max_drawdown: number;
  calmar: number;
  total_return: number;
  n_crisis_weeks: number;
  n_normal_weeks: number;
  spy_series: { date: string; value: number }[];
  spy_cagr: number;
  spy_sharpe: number;
  spy_max_drawdown: number;
  spy_calmar: number;
  spy_total_return: number;
}

export interface RegimeStatus {
  regime_id: number;
  regime_name: string;
  is_crisis: boolean;
  decay_value: number;
  last_friday: string;
  prob_crisis: number;
}

```

---


### `frontend/src/app/core/models/market.model.ts`

```typescript
export interface IndexSummary {
  name: string;
  ticker: string;
  last_price: number;
  change_1d_pct: number;
  change_1w_pct: number;
  change_1m_pct: number;
  change_1y_pct: number;
  change_ytd_pct: number;
}

export interface AssetPrice {
  ticker: string;
  last_price: number;
  change_1d_pct: number;
  change_1w_pct: number;
  change_1m_pct: number;
  change_1y_pct: number;
  change_ytd_pct: number;
  volume: number;
  is_etf: boolean;
}

export interface MarketSnapshot {
  indices: IndexSummary[];
  assets: AssetPrice[];
  last_updated: string;
  market_open: boolean;
  next_friday: string;
  seconds_to_friday_close: number;
}

```

---


### `frontend/src/app/core/services/analytics.service.ts`

```typescript
import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { ApiService } from './api.service';
import { resilient } from '../utils/resilient';
import {
  WeeklySignalResponse, DecayHistoryResponse,
  CorrelationHeatmapResponse, DrawdownResponse,
  ChronosBandsResponse, OperationalStatus,
  YearlyBreakdownResponse, EtfPerformanceResponse,
  RegimeStatsResponse, WeeklyDecompositionResponse
} from '../models/analytics.model';

@Injectable({ providedIn: 'root' })
export class AnalyticsService {
  constructor(private api: ApiService) {}

  getWeeklySignals(friday?: string, threshold?: number): Observable<WeeklySignalResponse> {
    let path = '/signals/weekly';
    const params: string[] = [];
    if (friday) params.push(`friday=${friday}`);
    if (threshold !== undefined) params.push(`threshold=${threshold}`);
    if (params.length > 0) path += '?' + params.join('&');

    return this.api.get<WeeklySignalResponse>(path).pipe(
      resilient({
        friday_date: '', available_fridays: [],
        regime_id: 0, regime_name: 'N/D',
        is_crisis: false, n_active: 0, n_filtered: 0,
        signals: []
      } as WeeklySignalResponse)
    );
  }

  getDecayHistory(startDate?: string): Observable<DecayHistoryResponse> {
    let path = '/analytics/decay-history';
    if (startDate) path += `?start_date=${startDate}`;
    return this.api.get<DecayHistoryResponse>(path).pipe(
      resilient({ series: [] } as DecayHistoryResponse)
    );
  }

  getCorrelationHeatmap(window?: string): Observable<CorrelationHeatmapResponse> {
    let path = '/analytics/correlation-heatmap';
    if (window) path += `?window=${window}`;
    return this.api.get<CorrelationHeatmapResponse>(path).pipe(
      resilient({ tickers: [], matrix: [], as_of_date: '', window: window || '52w', avg_correlation: 0, max_correlation: 0, n_high_pairs: 0 } as CorrelationHeatmapResponse)
    );
  }

  getDrawdown(startDate?: string): Observable<DrawdownResponse> {
    const empty = {
      current_drawdown_pct: 0, max_drawdown_pct: 0,
      days_since_peak: 0, peak_date: '', peak_value: 1, current_value: 1
    };
    let path = '/analytics/drawdown';
    if (startDate) path += `?start_date=${startDate}`;
    return this.api.get<DrawdownResponse>(path).pipe(
      resilient({ normal: empty, crisis: empty, combined: empty, as_of_date: '' } as DrawdownResponse)
    );
  }

  getChronosBands(friday?: string): Observable<ChronosBandsResponse> {
    let path = '/analytics/chronos-bands';
    if (friday) path += `?friday=${friday}`;
    return this.api.get<ChronosBandsResponse>(path).pipe(
      resilient({ friday_date: '', available_fridays: [], bands: [] } as ChronosBandsResponse)
    );
  }

  getYearlyBreakdown(startDate?: string): Observable<YearlyBreakdownResponse> {
    let path = '/analytics/yearly-breakdown';
    if (startDate) path += `?start_date=${startDate}`;
    return this.api.get<YearlyBreakdownResponse>(path).pipe(
      resilient({ years: [] } as YearlyBreakdownResponse)
    );
  }

  getOperationalStatus(): Observable<OperationalStatus> {
    return this.api.get<OperationalStatus>('/analytics/operational-status').pipe(
      resilient({
        n_active_trades: 0, regime_name: 'N/D', regime_id: 0,
        is_crisis: false, decay_value: 1.0, last_friday: ''
      } as OperationalStatus)
    );
  }

  getEtfPerformance(startDate?: string): Observable<EtfPerformanceResponse> {
    let path = '/analytics/etf-performance';
    if (startDate) path += `?start_date=${startDate}`;
    return this.api.get<EtfPerformanceResponse>(path).pipe(
      resilient({ start_date: '', end_date: '', etfs: [] } as EtfPerformanceResponse)
    );
  }

  getRegimeStats(startDate?: string): Observable<RegimeStatsResponse> {
    let path = '/analytics/regime-stats';
    if (startDate) path += `?start_date=${startDate}`;
    return this.api.get<RegimeStatsResponse>(path).pipe(
      resilient({ start_date: '', regimes: [] } as RegimeStatsResponse)
    );
  }

  getWeeklyDecomposition(): Observable<WeeklyDecompositionResponse> {
    return this.api.get<WeeklyDecompositionResponse>('/analytics/weekly-decomposition').pipe(
      resilient({ friday_date: '', next_friday: '', contributions: [], total_return: 0 } as WeeklyDecompositionResponse)
    );
  }
}

```

---


### `frontend/src/app/core/services/api.service.ts`

```typescript
import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';

@Injectable({ providedIn: 'root' })
export class ApiService {
  private base = environment.apiUrl;

  constructor(private http: HttpClient) {}

  get<T>(path: string): Observable<T> {
    return this.http.get<T>(`${this.base}${path}`);
  }

  post<T>(path: string, body: unknown): Observable<T> {
    return this.http.post<T>(`${this.base}${path}`, body);
  }
}

```

---


### `frontend/src/app/core/services/backtest.service.ts`

```typescript
import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { ApiService } from './api.service';
import { resilient } from '../utils/resilient';
import {
  BacktestParams, BacktestResponse, RegimeStatus
} from '../models/backtest.model';

const EMPTY_BT: BacktestResponse = {
  params_hash: '', is_default: false, series: [],
  cagr: 0, sharpe: 0, max_drawdown: 0, calmar: 0,
  total_return: 0, n_crisis_weeks: 0, n_normal_weeks: 0,
  spy_series: [], spy_cagr: 0, spy_sharpe: 0,
  spy_max_drawdown: 0, spy_calmar: 0, spy_total_return: 0
} as BacktestResponse;

@Injectable({ providedIn: 'root' })
export class BacktestService {
  constructor(private api: ApiService) {}

  getDefault(startDate?: string): Observable<BacktestResponse> {
    let path = '/backtest/default';
    if (startDate) path += `?start_date=${startDate}`;
    return this.api.get<BacktestResponse>(path).pipe(
      resilient<BacktestResponse>({ ...EMPTY_BT, is_default: true })
    );
  }

  compute(params: BacktestParams, startDate?: string): Observable<BacktestResponse> {
    let path = '/backtest/compute';
    if (startDate) path += `?start_date=${startDate}`;
    return this.api.post<BacktestResponse>(path, params).pipe(
      resilient<BacktestResponse>({ ...EMPTY_BT }, 0)
    );
  }

  getCurrentRegime(): Observable<RegimeStatus> {
    return this.api.get<RegimeStatus>('/hmm/current').pipe(
      resilient({
        regime_id: 0, regime_name: 'N/D',
        is_crisis: false, decay_value: 1.0,
        last_friday: '', prob_crisis: 0.0
      } as RegimeStatus)
    );
  }
}

```

---


### `frontend/src/app/core/services/export.service.ts`

```typescript
import { Injectable } from '@angular/core';
import { ToastService } from './toast.service';

@Injectable({ providedIn: 'root' })
export class ExportService {
  constructor(private toast: ToastService) {}

  async exportDashboardPdf(): Promise<void> {
    this.toast.info('Generazione PDF in corso...');

    try {
      const html2canvas = (await import('html2canvas')).default;
      const { jsPDF } = await import('jspdf');

      const dashEl = document.querySelector('.dashboard-layout') as HTMLElement;
      if (!dashEl) {
        this.toast.error('Elemento dashboard non trovato');
        return;
      }

      const canvas = await html2canvas(dashEl, {
        scale: 1.5,
        useCORS: true,
        logging: false,
        backgroundColor: getComputedStyle(document.documentElement)
          .getPropertyValue('--color-bg').trim() || '#fafafa',
      });

      const imgData = canvas.toDataURL('image/png');
      const imgW = canvas.width;
      const imgH = canvas.height;

      // A4 landscape
      const pdf = new jsPDF({
        orientation: imgW > imgH ? 'landscape' : 'portrait',
        unit: 'px',
        format: [imgW, imgH],
      });

      pdf.addImage(imgData, 'PNG', 0, 0, imgW, imgH);

      const now = new Date();
      const dateStr = now.toISOString().split('T')[0];
      pdf.save(`trading_dashboard_report_${dateStr}.pdf`);

      this.toast.success('PDF generato con successo!');
    } catch (err) {
      console.error('PDF export error:', err);
      this.toast.error('Errore nella generazione del PDF');
    }
  }
}

```

---


### `frontend/src/app/core/services/market.service.ts`

```typescript
import { Injectable } from '@angular/core';
import {
  interval, Observable, switchMap, startWith, shareReplay,
  retry, catchError, of
} from 'rxjs';
import { ApiService } from './api.service';
import { MarketSnapshot } from '../models/market.model';
import { environment } from '../../../environments/environment';

@Injectable({ providedIn: 'root' })
export class MarketService {
  constructor(private api: ApiService) {}

  snapshot$: Observable<MarketSnapshot> = interval(
    environment.priceRefreshMs
  ).pipe(
    startWith(0),
    switchMap(() => this.api.get<MarketSnapshot>('/market/snapshot').pipe(
      catchError(err => {
        console.warn('[MarketService] snapshot error:', err.message);
        return of(null as any);
      })
    )),
    retry({ count: 3, delay: 5000 }),
    shareReplay(1)
  );
}

```

---


### `frontend/src/app/core/services/theme.service.ts`

```typescript
import { Injectable, signal, effect } from '@angular/core';

@Injectable({ providedIn: 'root' })
export class ThemeService {
  isDark = signal(this.loadPreference());

  constructor() {
    effect(() => this.apply(this.isDark()));
  }

  toggle(): void {
    const next = !this.isDark();
    this.isDark.set(next);
    localStorage.setItem('theme', next ? 'dark' : 'light');
  }

  private apply(dark: boolean): void {
    document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
  }

  private loadPreference(): boolean {
    const stored = localStorage.getItem('theme');
    if (stored) return stored === 'dark';
    return true; // default dark
  }
}

```

---


### `frontend/src/app/core/services/toast.service.ts`

```typescript
import { Injectable, signal } from '@angular/core';

export interface Toast {
  id: number;
  message: string;
  type: 'info' | 'success' | 'warning' | 'error';
  duration?: number;
}

@Injectable({ providedIn: 'root' })
export class ToastService {
  toasts = signal<Toast[]>([]);
  private nextId = 0;

  show(message: string, type: Toast['type'] = 'info', duration = 4000): void {
    const id = this.nextId++;
    const toast: Toast = { id, message, type, duration };
    this.toasts.update(list => [...list, toast]);

    if (duration > 0) {
      setTimeout(() => this.dismiss(id), duration);
    }
  }

  dismiss(id: number): void {
    this.toasts.update(list => list.filter(t => t.id !== id));
  }

  info(msg: string): void { this.show(msg, 'info'); }
  success(msg: string): void { this.show(msg, 'success'); }
  warning(msg: string): void { this.show(msg, 'warning'); }
  error(msg: string): void { this.show(msg, 'error', 6000); }
}

```

---


### `frontend/src/app/core/utils/chart-colors.ts`

```typescript
/**
 * Centralized ECharts color palettes for dark/light themes.
 * Import getChartColors() in any ECharts component and call with ThemeService.isDark().
 */

export interface ChartColors {
  tooltipBg: string;
  tooltipBorder: string;
  tooltipText: string;
  axisLine: string;
  axisLabel: string;
  splitLine: string;
  textPrimary: string;
  textSecondary: string;
  textMuted: string;
  surface: string;
  bg: string;
  border: string;
}

const DARK: ChartColors = {
  tooltipBg: '#1a1d2e',
  tooltipBorder: '#2d3154',
  tooltipText: '#e2e8f0',
  axisLine: '#2d3154',
  axisLabel: '#8892a4',
  splitLine: '#252845',
  textPrimary: '#e2e8f0',
  textSecondary: '#a0aec0',
  textMuted: '#8892a4',
  surface: '#1a1d2e',
  bg: '#0f1117',
  border: '#2d3154',
};

const LIGHT: ChartColors = {
  tooltipBg: '#ffffff',
  tooltipBorder: '#d1d5db',
  tooltipText: '#1f2937',
  axisLine: '#d1d5db',
  axisLabel: '#6b7280',
  splitLine: '#e5e7eb',
  textPrimary: '#1f2937',
  textSecondary: '#4b5563',
  textMuted: '#9ca3af',
  surface: '#ffffff',
  bg: '#f3f4f6',
  border: '#d1d5db',
};

export function getChartColors(isDark: boolean): ChartColors {
  return isDark ? DARK : LIGHT;
}

```

---


### `frontend/src/app/core/utils/resilient.ts`

```typescript
import { Observable, retry, catchError, of } from 'rxjs';
import { pipe } from 'rxjs';

/**
 * Shared pipe operator: retry with delay + catchError returning fallback.
 */
export function resilient<T>(fallback: T, retryCount = 2, delayMs = 3000) {
  return pipe(
    retry<T>({ count: retryCount, delay: delayMs }),
    catchError((err: any) => {
      console.warn('[API]', err.message);
      return of(fallback);
    })
  );
}

```

---


### `frontend/src/app/pages/dashboard/dashboard.component.html`

```html
<div class="dashboard-layout">

  <header class="dashboard-header">
    <div class="header-left">
      <h1>Trading Algoritmico — Dashboard</h1>
      <span class="subtitle">
        Dati di mercato: Yahoo Finance &nbsp;·&nbsp;
        Aggiornamento ogni 2 min &nbsp;·&nbsp;
        Ultimo: {{ snapshot?.last_updated | slice:11:16 }}
      </span>
      <app-operational-status [data]="operationalStatus"></app-operational-status>
      <span class="market-indicator" [class]="marketStatus.status">
        <span class="market-dot"></span>
        {{ marketStatus.status === 'open' ? 'Mercato aperto' : marketStatus.status === 'pre-close' ? 'Pre-chiusura' : 'Mercato chiuso' }}
        · {{ marketStatus.time }}
      </span>
    </div>
    <div class="header-right">
      <button class="header-btn" (click)="themeService.toggle()" title="Cambia tema">
        {{ themeService.isDark() ? '☀️' : '🌙' }}
      </button>
      <app-countdown
        [secondsRemaining]="secondsToFriday">
      </app-countdown>
    </div>
  </header>

  <div class="main-grid">

    <div class="content-col">

      <section class="card card-market">
        <h2>Mercato Real-Time
          <app-info-tooltip title="Mercato Real-Time"
            text="Prezzi live dei 30 ETF dell'universo investibile, scaricati ogni 2 minuti da Yahoo Finance. Mostra prezzo corrente, variazione giornaliera (1D%) e rendimento da inizio anno (YTD 2026). I dati Yahoo Finance sono un proxy dei dati Bloomberg usati nel training del modello.">
          </app-info-tooltip>
        </h2>
        <app-top-table
          [snapshot]="snapshot">
        </app-top-table>
      </section>

      <section class="card card-equity">
        <h2>Equity Curve vs S&amp;P 500
          <app-info-tooltip title="Equity Curve"
            text="Confronto grafico tra la performance cumulativa dell'algoritmo di trading (linea verde), lo S&amp;P 500 buy &amp; hold (arancio tratteggiato) e i parametri interattivi (blu punteggiato). Le <b>aree rosse</b> indicano settimane in cui il modello HMM ha attivato il Crisis State, allocando l'80% del portafoglio in liquidità e il 20% in ETF inversi difensivi.">
          </app-info-tooltip>
        </h2>
        <p class="note">
          Verde = sistema parametri tesi &nbsp;·&nbsp;
          Arancio tratteggiato = SPY B&amp;H &nbsp;·&nbsp;
          Blu punteggiato = parametri interattivi &nbsp;·&nbsp;
          <span style="color:#dc2626;font-weight:600">■ Sfondo rosso = Crisis State attivo</span>
        </p>
        <app-equity-chart
          [defaultBacktest]="defaultBacktest"
          [customBacktest]="customBacktest"
          [isLoadingCustom]="isLoadingCustom"
          (periodChanged)="onPeriodChanged($event)">
        </app-equity-chart>
      </section>

      <section class="card card-signals">
        <h2>Segnale della Settimana
          <app-info-tooltip title="Segnali Settimanali"
            text="I 20 segnali direzionali generati dall'algoritmo per il venerdì selezionato. Ogni segnale confronta la previsione <b>TimesFM</b> a 5 giorni con il valore corrente del ratio di forza relativa: se TFM &gt; ratio si va long sul numeratore, altrimenti sul denominatore. <b>LightGBM</b> filtra i segnali con Bet Quality &lt; 50%, escludendo quelli a bassa confidenza.">
          </app-info-tooltip>
        </h2>
        <p class="note">
          Direzione via TimesFM · Filtro Bet Quality ≥ 50% · Ordinato per confidenza
        </p>
        <app-signal-blotter
          [data]="signalData"
          (fridayChanged)="onFridayChanged($event)">
        </app-signal-blotter>
      </section>

      <section class="card card-etf-perf">
        <h2>Performance per ETF
          <app-info-tooltip title="Performance ETF"
            text="Confronto tra il rendimento generato dall'algoritmo e il buy &amp; hold per ogni singolo ETF. L'Alpha indica la differenza: verde se l'algoritmo batte il benchmark, rosso se sottoperforma. Colonne ordinabili cliccando sull'intestazione.">
          </app-info-tooltip>
        </h2>
        <app-etf-performance [data]="etfPerformance"></app-etf-performance>
      </section>

      <section class="card card-decay">
        <h2>Sigmoid Decay vs Correlazione Media
          <app-info-tooltip title="Sigmoid Decay"
            text="Il <b>Layer 5</b> dell'algoritmo: un moltiplicatore sigmoidale che riduce automaticamente l'esposizione del portafoglio quando la correlazione media tra gli asset supera la soglia (default C=0.50). Quando gli ETF si muovono insieme, il rischio di concentrazione aumenta e il Decay riduce le posizioni. Formula: <i>Decay = 1 / (1 + e^(k·(C̄ − C_soglia)))</i>. Il Decay <b>non</b> si applica al Crisis Basket.">
          </app-info-tooltip>
        </h2>
        <p class="note">
          Verde = Sigmoid Decay (asse sx) &nbsp;·&nbsp;
          Ciano tratteggiato = Correlazione media rolling (asse dx) &nbsp;·&nbsp;
          Linea tratteggiata = soglia C=0.50 &nbsp;·&nbsp;
          Area rossa = Crisis
        </p>
        <app-decay-chart [data]="decayData"></app-decay-chart>
      </section>

      <section class="card card-chronos">
        <h2>Chronos Confidence Bands
          <app-info-tooltip title="Chronos Bands"
            text="Bande di confidenza (5°–95° percentile) generate dal modello <b>Chronos</b> per ogni ratio di forza relativa. Mostrano l'incertezza della previsione a 5 giorni. La <b>barra</b> rappresenta il valore corrente del ratio, la <b>linea</b> la mediana Chronos. Il <b>triangolo</b> indica la proiezione TimesFM: verde (▲ rialzo) se TFM prevede un aumento, rosso (▼ ribasso) se prevede una diminuzione.">
          </app-info-tooltip>
        </h2>
        <p class="note">
          Bande 5°-95° percentile (approssimazione normale) · Barra = valore corrente · Linea = mediana
        </p>
        <app-chronos-bands [data]="chronosData"
          (fridayChanged)="onChronosFridayChanged($event)">
        </app-chronos-bands>
      </section>

      <section class="card card-heatmap">
        <h2>Matrice Correlazioni ETF
          <app-info-tooltip title="Correlazione ETF"
            text="Matrice delle correlazioni rolling tra i 26 ETF tradabili. <b>Rosso</b> = correlazione estrema (±0.8–1.0), indica rischio di concentrazione. <b>Verde</b> = correlazione moderata, segnale di sana diversificazione. <b>Bianco</b> = decorrelazione (~0). La barra dimmerabile sulla destra permette di filtrare interattivamente per valore, evidenziando solo le correlazioni nell'intervallo selezionato.">
          </app-info-tooltip>
        </h2>
        <p class="note">
          Correlazione rolling · Aggiornata al: {{ correlationData?.as_of_date }}
        </p>
        <app-correlation-heatmap
          [data]="correlationData"
          (windowChanged)="onCorrelationWindowChanged($event)">
        </app-correlation-heatmap>
      </section>

    </div>

    <aside class="sidebar-col">

      <div class="card regime-card"
           [class.crisis]="regime?.is_crisis">
        <h3>Regime HMM
          <app-info-tooltip title="Regime HMM"
            text="Il <b>Layer 3</b> dell'algoritmo: un modello Hidden Markov a 5 stati classifica il mercato settimanalmente. Lo <b>Stato 4 (Crisis)</b> attiva il Crisis Basket difensivo: 80% liquidità, 5% ciascuno su SH, PSQ, RWM e VIXY. Richiede 2 venerdì consecutivi per attivarsi e 2 per disattivarsi (filtro anti-whipsaw). P(Crisis) indica la probabilità corrente dello stato di crisi.">
          </app-info-tooltip>
        </h3>
        <div class="regime-badge">
          {{ regime?.regime_name ?? 'Caricamento...' }}
        </div>
        <div class="regime-sub" *ngIf="regime">
          Regime {{ regime.regime_id }}
        </div>
        <div class="regime-detail" *ngIf="regime">
          <span>Ultimo venerdì: {{ regime.last_friday }}</span>
          <span>P(Crisis): {{ (regime.prob_crisis * 100).toFixed(1) }}%</span>
          <span>Decay Factor: {{ regime.decay_value.toFixed(3) }}</span>
        </div>
      </div>

      <div class="card card-regime-stats" *ngIf="regimeStats && regimeStats.regimes.length > 0">
        <h3>Statistiche per Regime
          <app-info-tooltip title="Regime Stats"
            text="Performance dell'algoritmo disaggregata per ciascuno dei 5 regimi HMM. Mostra il win rate, il rendimento medio settimanale, il numero di trade e le settimane trascorse in ogni stato. Utile per capire in quali condizioni di mercato l'algoritmo performa meglio.">
          </app-info-tooltip>
        </h3>
        <app-regime-stats [data]="regimeStats"></app-regime-stats>
      </div>

      <div class="card metrics-card" *ngIf="defaultBacktest && defaultBacktest.series.length > 0">
        <h3>Performance Algoritmo
          <app-info-tooltip title="Performance"
            text="Confronto metriche di performance <b>YTD 2026</b> tra l'algoritmo di trading e il benchmark S&amp;P 500. <b>CAGR</b>, <b>Sharpe</b> e <b>Calmar</b> sono annualizzati (proiettano il rendimento parziale su 52 settimane). Il valore in verde indica il vincitore per ogni metrica. Le Settimane Crisis contano le settimane in cui l'HMM ha attivato il portafoglio difensivo.">
          </app-info-tooltip>
        </h3>
        <table class="perf-table">
          <thead>
            <tr>
              <th>Metrica</th>
              <th class="col-algo">Algoritmo</th>
              <th class="col-spy">S&amp;P 500</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>CAGR</td>
              <td class="col-algo" [class.winner]="defaultBacktest.cagr >= defaultBacktest.spy_cagr">
                {{ (defaultBacktest.cagr * 100).toFixed(2) }}%
              </td>
              <td class="col-spy" [class.winner]="defaultBacktest.spy_cagr > defaultBacktest.cagr">
                {{ (defaultBacktest.spy_cagr * 100).toFixed(2) }}%
              </td>
            </tr>
            <tr>
              <td>Sharpe</td>
              <td class="col-algo" [class.winner]="defaultBacktest.sharpe >= defaultBacktest.spy_sharpe">
                {{ defaultBacktest.sharpe.toFixed(3) }}
              </td>
              <td class="col-spy" [class.winner]="defaultBacktest.spy_sharpe > defaultBacktest.sharpe">
                {{ defaultBacktest.spy_sharpe.toFixed(3) }}
              </td>
            </tr>
            <tr>
              <td>Max DD</td>
              <td class="col-algo" [class.winner]="defaultBacktest.max_drawdown >= defaultBacktest.spy_max_drawdown">
                {{ (defaultBacktest.max_drawdown * 100).toFixed(2) }}%
              </td>
              <td class="col-spy" [class.winner]="defaultBacktest.spy_max_drawdown > defaultBacktest.max_drawdown">
                {{ (defaultBacktest.spy_max_drawdown * 100).toFixed(2) }}%
              </td>
            </tr>
            <tr>
              <td>Calmar</td>
              <td class="col-algo" [class.winner]="defaultBacktest.calmar >= defaultBacktest.spy_calmar">
                {{ defaultBacktest.calmar.toFixed(3) }}
              </td>
              <td class="col-spy" [class.winner]="defaultBacktest.spy_calmar > defaultBacktest.calmar">
                {{ defaultBacktest.spy_calmar.toFixed(3) }}
              </td>
            </tr>
            <tr>
              <td>Total Return</td>
              <td class="col-algo" [class.winner]="defaultBacktest.total_return >= defaultBacktest.spy_total_return">
                {{ (defaultBacktest.total_return * 100).toFixed(2) }}%
              </td>
              <td class="col-spy" [class.winner]="defaultBacktest.spy_total_return > defaultBacktest.total_return">
                {{ (defaultBacktest.spy_total_return * 100).toFixed(2) }}%
              </td>
            </tr>
            <tr>
              <td>Settimane Crisis</td>
              <td class="col-algo crisis-val">
                {{ defaultBacktest.n_crisis_weeks }}
              </td>
              <td class="col-spy">
                0
              </td>
            </tr>
          </tbody>
        </table>
        <div class="perf-note">
          Metriche annualizzate · YTD 2026 ({{ defaultBacktest.n_crisis_weeks + defaultBacktest.n_normal_weeks }} settimane)
        </div>
      </div>

      <div class="card card-yearly" *ngIf="yearlyData && yearlyData.years.length > 0">
        <app-yearly-breakdown [data]="yearlyData"></app-yearly-breakdown>
      </div>

      <div class="card card-drawdown">
        <h3>Analisi Drawdown
          <app-info-tooltip title="Drawdown"
            text="Il drawdown corrente del portafoglio combinato: la distanza percentuale dal massimo storico raggiunto. La barra progressiva mostra quanto il drawdown attuale si avvicina al <b>Max Drawdown storico della tesi (-5.67%)</b>, calcolato sul periodo di test 2023–2025. 'Giorni dal picco' indica da quanto tempo il portafoglio non ha raggiunto un nuovo massimo.">
          </app-info-tooltip>
        </h3>
        <app-drawdown-gauge [data]="drawdownData"></app-drawdown-gauge>
      </div>

      <div class="card card-allocation">
        <h3>Allocazione Portafoglio
          <app-info-tooltip title="Allocazione"
            text="Composizione corrente del portafoglio. In condizioni normali mostra le posizioni attive con peso relativo (derivato dai segnali settimanali). In Crisis State mostra il basket difensivo: 80% cash, 5% ciascuno su SH, PSQ, RWM, VIXY.">
          </app-info-tooltip>
        </h3>
        <app-allocation-treemap
          [signals]="signalData"
          [regime]="regime"
          (fridayChanged)="onAllocationFridayChanged($event)">
        </app-allocation-treemap>
      </div>

      <div class="card card-weekly-decomp" *ngIf="weeklyDecomp && weeklyDecomp.contributions.length > 0">
        <h3>Decomposizione Rendimento Settimanale
          <app-info-tooltip title="Decomposizione"
            text="Scomposizione del rendimento settimanale per singolo ticker. Ogni barra mostra il contributo (peso × rendimento) di ciascun ETF al rendimento totale del portafoglio. Ordinato dal contributo più positivo al più negativo.">
          </app-info-tooltip>
        </h3>
        <app-weekly-decomposition [data]="weeklyDecomp"></app-weekly-decomposition>
      </div>

      <app-param-sidebar
        [defaultParams]="defaultParams"
        [customBacktest]="customBacktest"
        [defaultBacktest]="defaultBacktest"
        [isLoading]="isLoadingCustom"
        (paramsChanged)="onParamsChanged($event)">
      </app-param-sidebar>

      <!-- Glossario ETF -->
      <div class="card card-glossary">
        <h3 class="card-title">
          Glossario ETF
          <app-info-tooltip [text]="'Universo di 30 ETF utilizzati dall\'algoritmo. Passa il mouse su ogni ticker per vedere nome, descrizione e principali componenti.'"></app-info-tooltip>
        </h3>
        <app-etf-glossary></app-etf-glossary>
      </div>

      <div class="sidebar-actions">
        <button class="action-btn pdf-btn" (click)="exportService.exportDashboardPdf()">
          📄 Esporta PDF
        </button>
      </div>

    </aside>
  </div>

</div>

<app-toast-container></app-toast-container>

```

---


### `frontend/src/app/pages/dashboard/dashboard.component.scss`

```scss
:host {
  display: block;
  background: var(--color-bg);
  color: var(--color-text-primary);
  min-height: 100vh;
  font-family: var(--font-sans);
}

.dashboard-layout {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
}

.dashboard-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 18px 28px;
  background: var(--color-header-bg);
  border-bottom: 1px solid var(--color-border);
  box-shadow: var(--shadow-sm);

  h1 {
    font-size: 20px;
    font-weight: 700;
    color: var(--color-header-text);
    margin: 0;
    letter-spacing: -0.4px;
  }
  .subtitle {
    font-size: 11px;
    color: var(--color-header-muted);
    margin-top: 3px;
    font-family: var(--font-numbers);
  }
}

.header-right {
  display: flex;
  align-items: center;
  gap: 16px;
}

.header-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 36px; height: 36px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  cursor: pointer;
  font-size: 18px;
  color: var(--color-text-primary);
  transition: var(--transition-base);

  &:hover {
    background: var(--color-border);
    border-color: var(--color-text-muted);
    transform: scale(1.05);
  }
}

.main-grid {
  display: grid;
  grid-template-columns: 1fr 360px;
  gap: 18px;
  padding: 18px 28px;
  flex: 1;
  align-items: start;
}

.content-col {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.sidebar-col {
  display: flex;
  flex-direction: column;
  gap: 16px;

  .card {
    flex-shrink: 0;
  }
}

.card {
  background: var(--color-surface);
  border-radius: var(--radius-md);
  padding: 20px;
  border: 1px solid var(--color-border);
  box-shadow: var(--shadow-sm);
  transition: var(--transition-base);

  &:hover {
    box-shadow: var(--shadow-hover);
  }

  h2, h3 {
    margin: 0 0 12px;
    font-size: 12px;
    font-weight: 600;
    color: var(--color-text-secondary);
    text-transform: uppercase;
    letter-spacing: 0.7px;
  }
  .note {
    font-size: 11px;
    color: var(--color-text-muted);
    margin: -6px 0 14px;
    line-height: 1.5;
  }
}

/* Card accent borders — single accent color (emerald) */
.card-market {
  border-top: 2px solid var(--color-accent);
}

.card-equity {
  border-top: 2px solid var(--color-accent);
}

.card-signals {
  border-top: 2px solid #0ea5e9;
}

.card-decay {
  border-top: 2px solid #52525b;
}

.card-chronos {
  border-top: 2px solid #d97706;
}

.card-heatmap {
  border-top: 2px solid #0891b2;
}

.card-yearly {
  border-top: 2px solid #f59e0b;
}

.card-drawdown {
  border-top: 2px solid var(--color-danger);
}

.card-allocation {
  border-top: 2px solid #6366f1;
}

.card-glossary {
  border-top: 2px solid #8b5cf6;
}

/* Market status indicator */
.market-indicator {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: var(--color-text-muted);
  margin-left: 12px;

  .market-dot {
    width: 8px; height: 8px;
    border-radius: 50%;
    background: var(--color-text-muted);
  }

  &.open .market-dot {
    background: #10b981;
    box-shadow: 0 0 6px rgba(16, 185, 129, 0.6);
    animation: pulse 2s infinite;
  }

  &.pre-close .market-dot {
    background: #ef4444;
    box-shadow: 0 0 6px rgba(239, 68, 68, 0.6);
    animation: pulse 1s infinite;
  }

  &.closed .market-dot {
    background: #6b7280;
  }
}

@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.6; transform: scale(1.3); }
}

/* Sidebar actions */
.sidebar-actions {
  display: flex;
  gap: 8px;
  padding: 8px 0;

  .action-btn {
    flex: 1;
    padding: 10px 16px;
    border-radius: var(--radius-md);
    border: 1px solid var(--color-border);
    background: var(--color-surface);
    color: var(--color-text-secondary);
    font-size: 13px;
    cursor: pointer;
    transition: var(--transition-base);

    &:hover {
      background: var(--color-surface-2, var(--color-border));
      color: var(--color-text-primary);
    }
  }
}

/* Regime card */
.regime-card {
  border-top: 2px solid var(--color-accent);

  &.crisis {
    border-top-color: var(--color-danger);
    background: linear-gradient(180deg, rgba(239, 68, 68, 0.08) 0%, var(--color-surface) 100%);
  }

  .regime-badge {
    font-size: 18px;
    font-weight: 800;
    color: var(--color-accent);
    margin-bottom: 2px;
    letter-spacing: -0.3px;
  }
  .regime-sub {
    font-size: 12px;
    color: var(--color-text-muted);
    margin-bottom: 10px;
    font-family: var(--font-numbers);
  }
  &.crisis .regime-badge { color: var(--color-danger); }

  .regime-detail {
    display: flex;
    flex-direction: column;
    gap: 5px;
    font-size: 12px;
    color: var(--color-text-secondary);
    font-family: var(--font-numbers);
    font-variant-numeric: tabular-nums;
  }
}

/* Metrics card */
.metrics-card {
  border-top: 2px solid var(--color-warning);

  .perf-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12.5px;

    thead tr {
      border-bottom: 1px solid var(--color-border);
    }
    th {
      padding: 6px 8px;
      font-weight: 600;
      text-align: right;
      color: var(--color-text-muted);
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      &:first-child {
        text-align: left;
      }
    }
    td {
      padding: 7px 8px;
      border-bottom: 1px solid var(--color-border-subtle);
      text-align: right;
      font-family: var(--font-numbers);
      font-variant-numeric: tabular-nums;
      color: var(--color-text-secondary);
      &:first-child {
        text-align: left;
        font-family: var(--font-sans);
        font-weight: 500;
        color: var(--color-text-primary);
      }
    }
    tr:last-child td {
      border-bottom: none;
    }
    .col-algo {
      color: var(--color-text-secondary);
    }
    .col-spy {
      color: var(--color-text-muted);
    }
    .winner {
      color: var(--color-success) !important;
      font-weight: 700;
    }
    .crisis-val {
      color: var(--color-danger) !important;
    }
  }

  .perf-note {
    margin-top: 10px;
    font-size: 10.5px;
    color: var(--color-text-muted);
    text-align: center;
    font-style: italic;
  }
}

```

---


### `frontend/src/app/pages/dashboard/dashboard.component.ts`

```typescript
import {
  Component, OnInit, OnDestroy, ChangeDetectionStrategy,
  ChangeDetectorRef
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { Observable, Subject, takeUntil } from 'rxjs';
import { MarketService } from '../../core/services/market.service';
import { BacktestService } from '../../core/services/backtest.service';
import { AnalyticsService } from '../../core/services/analytics.service';
import { ExportService } from '../../core/services/export.service';
import { ThemeService } from '../../core/services/theme.service';
import { MarketSnapshot } from '../../core/models/market.model';
import {
  BacktestParams, BacktestResponse, RegimeStatus
} from '../../core/models/backtest.model';
import {
  WeeklySignalResponse, DecayHistoryResponse,
  CorrelationHeatmapResponse, DrawdownResponse,
  ChronosBandsResponse, OperationalStatus,
  YearlyBreakdownResponse, EtfPerformanceResponse,
  RegimeStatsResponse, WeeklyDecompositionResponse
} from '../../core/models/analytics.model';
import { TopTableComponent } from '../../shared/components/top-table/top-table.component';
import { EquityChartComponent } from '../../shared/components/equity-chart/equity-chart.component';
import { ParamSidebarComponent } from '../../shared/components/param-sidebar/param-sidebar.component';
import { CountdownComponent } from '../../shared/components/countdown/countdown.component';
import { SignalBlotterComponent } from '../../shared/components/signal-blotter/signal-blotter.component';
import { DecayChartComponent } from '../../shared/components/decay-chart/decay-chart.component';
import { ChronosBandsComponent } from '../../shared/components/chronos-bands/chronos-bands.component';
import { CorrelationHeatmapComponent } from '../../shared/components/correlation-heatmap/correlation-heatmap.component';
import { DrawdownGaugeComponent } from '../../shared/components/drawdown-gauge/drawdown-gauge.component';
import { InfoTooltipComponent } from '../../shared/components/info-tooltip/info-tooltip.component';
import { ToastContainerComponent } from '../../shared/components/toast-container/toast-container.component';
import { AllocationTreemapComponent } from '../../shared/components/allocation-treemap/allocation-treemap.component';
import { EtfGlossaryComponent } from '../../shared/components/etf-glossary/etf-glossary.component';
import { YearlyBreakdownComponent } from '../../shared/components/yearly-breakdown/yearly-breakdown.component';
import { OperationalStatusComponent } from '../../shared/components/operational-status/operational-status.component';
import { EtfPerformanceComponent } from '../../shared/components/etf-performance/etf-performance.component';
import { RegimeStatsComponent } from '../../shared/components/regime-stats/regime-stats.component';
import { WeeklyDecompositionComponent } from '../../shared/components/weekly-decomposition/weekly-decomposition.component';
import { ToastService } from '../../core/services/toast.service';

@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [
    CommonModule,
    TopTableComponent,
    EquityChartComponent,
    ParamSidebarComponent,
    CountdownComponent,
    SignalBlotterComponent,
    DecayChartComponent,
    ChronosBandsComponent,
    CorrelationHeatmapComponent,
    DrawdownGaugeComponent,
    InfoTooltipComponent,
    ToastContainerComponent,
    AllocationTreemapComponent,
    EtfGlossaryComponent,
    YearlyBreakdownComponent,
    OperationalStatusComponent,
    EtfPerformanceComponent,
    RegimeStatsComponent,
    WeeklyDecompositionComponent,
  ],
  templateUrl: './dashboard.component.html',
  styleUrls: ['./dashboard.component.scss'],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DashboardComponent implements OnInit, OnDestroy {
  private destroy$ = new Subject<void>();

  snapshot: MarketSnapshot | null = null;
  defaultBacktest: BacktestResponse | null = null;
  customBacktest: BacktestResponse | null = null;
  regime: RegimeStatus | null = null;
  isLoadingCustom = false;
  secondsToFriday = 0;
  selectedPeriod: string = '2026-01-02';

  // New panel data
  signalData: WeeklySignalResponse | null = null;
  decayData: DecayHistoryResponse | null = null;
  correlationData: CorrelationHeatmapResponse | null = null;
  drawdownData: DrawdownResponse | null = null;
  chronosData: ChronosBandsResponse | null = null;
  yearlyData: YearlyBreakdownResponse | null = null;
  operationalStatus: OperationalStatus | null = null;
  etfPerformance: EtfPerformanceResponse | null = null;
  regimeStats: RegimeStatsResponse | null = null;
  weeklyDecomp: WeeklyDecompositionResponse | null = null;

  defaultParams: BacktestParams = {
    bet_quality: 0.50, hrp_alpha: 0.50,
    k_sigmoid: 10.0,  c_soglia: 0.50,
    k_up: 1.25,       k_down: 1.50,
  };

  constructor(
    private marketService: MarketService,
    private backtestService: BacktestService,
    private analyticsService: AnalyticsService,
    private cdr: ChangeDetectorRef,
    private toastService: ToastService,
    public exportService: ExportService,
    public themeService: ThemeService,
  ) {}

  ngOnInit(): void {
    this.secondsToFriday = this._computeSecondsToFriday();

    // Stream prezzi ogni 2 minuti
    this.marketService.snapshot$
      .pipe(takeUntil(this.destroy$))
      .subscribe(snap => {
        if (snap) {
          this.snapshot = snap;
          if (snap.seconds_to_friday_close > 0) {
            this.secondsToFriday = snap.seconds_to_friday_close;
          }
        }
        this.cdr.markForCheck();
      });

    this._sub(this.backtestService.getDefault(), bt => this.defaultBacktest = bt);

    // Regime HMM — special case: toast notification on regime change
    this.backtestService.getCurrentRegime()
      .pipe(takeUntil(this.destroy$))
      .subscribe(r => {
        if (this.regime && r && r.regime_id !== this.regime.regime_id) {
          const msg = r.is_crisis
            ? '⚠️ Regime cambiato: CRISIS STATE attivo'
            : `Regime aggiornato: Stato ${r.regime_id} (${r.regime_name})`;
          this.toastService.show(msg, r.is_crisis ? 'warning' : 'info');
        }
        this.regime = r;
        this.cdr.markForCheck();
      });

    this._sub(this.analyticsService.getWeeklySignals(), s => this.signalData = s);
    this._sub(this.analyticsService.getDecayHistory(), d => this.decayData = d);
    this._sub(this.analyticsService.getCorrelationHeatmap(), c => this.correlationData = c);
    this._sub(this.analyticsService.getDrawdown(), d => this.drawdownData = d);
    this._sub(this.analyticsService.getChronosBands(), c => this.chronosData = c);
    this._sub(this.analyticsService.getYearlyBreakdown(), y => this.yearlyData = y);
    this._sub(this.analyticsService.getOperationalStatus(), s => this.operationalStatus = s);
    this._sub(this.analyticsService.getEtfPerformance(), e => this.etfPerformance = e);
    this._sub(this.analyticsService.getRegimeStats(), r => this.regimeStats = r);
    this._sub(this.analyticsService.getWeeklyDecomposition(), w => this.weeklyDecomp = w);
  }

  onPeriodChanged(startDate: string): void {
    this.selectedPeriod = startDate;
    this.isLoadingCustom = true;
    this.cdr.markForCheck();

    // Reload default backtest with new period
    this._sub(this.backtestService.getDefault(startDate), bt => {
      this.defaultBacktest = bt;
      this.isLoadingCustom = false;
    });

    // Reload period-dependent analytics
    this._sub(this.analyticsService.getYearlyBreakdown(startDate), y => this.yearlyData = y);
    this._sub(this.analyticsService.getDecayHistory(startDate), d => this.decayData = d);
    this._sub(this.analyticsService.getDrawdown(startDate), d => this.drawdownData = d);
  }

  onParamsChanged(params: BacktestParams): void {
    // If params match defaults, clear custom line
    const d = this.defaultParams;
    if (params.bet_quality === d.bet_quality &&
        params.hrp_alpha === d.hrp_alpha &&
        params.k_sigmoid === d.k_sigmoid &&
        params.c_soglia === d.c_soglia &&
        params.k_up === d.k_up &&
        params.k_down === d.k_down) {
      this.customBacktest = null;
      this.isLoadingCustom = false;
      this.cdr.markForCheck();
      return;
    }

    this.isLoadingCustom = true;
    this.cdr.markForCheck();

    this.backtestService.compute(params, this.selectedPeriod !== '2026-01-02' ? this.selectedPeriod : undefined)
      .pipe(takeUntil(this.destroy$))
      .subscribe(bt => {
        this.customBacktest = bt;
        this.isLoadingCustom = false;
        this.cdr.markForCheck();
      });
  }

  onFridayChanged(friday: string): void {
    this.analyticsService.getWeeklySignals(friday)
      .pipe(takeUntil(this.destroy$))
      .subscribe(s => {
        this.signalData = s;
        this.cdr.markForCheck();
      });

    this.analyticsService.getChronosBands(friday)
      .pipe(takeUntil(this.destroy$))
      .subscribe(c => {
        this.chronosData = c;
        this.cdr.markForCheck();
      });
  }

  onChronosFridayChanged(friday: string): void {
    this.analyticsService.getChronosBands(friday)
      .pipe(takeUntil(this.destroy$))
      .subscribe(c => {
        this.chronosData = c;
        this.cdr.markForCheck();
      });
  }

  onAllocationFridayChanged(friday: string): void {
    this.analyticsService.getWeeklySignals(friday)
      .pipe(takeUntil(this.destroy$))
      .subscribe(s => {
        this.signalData = s;
        this.cdr.markForCheck();
      });
  }

  onCorrelationWindowChanged(window: string): void {
    this.analyticsService.getCorrelationHeatmap(window)
      .pipe(takeUntil(this.destroy$))
      .subscribe(c => {
        this.correlationData = c;
        this.cdr.markForCheck();
      });
  }

  private _sub<T>(obs$: Observable<T>, assign: (val: T) => void): void {
    obs$.pipe(takeUntil(this.destroy$)).subscribe(val => {
      assign(val);
      this.cdr.markForCheck();
    });
  }

  private _computeSecondsToFriday(): number {
    const now = new Date();
    const utcMs = now.getTime() + now.getTimezoneOffset() * 60000;
    const etOffset = -4 * 3600000;
    const etNow = new Date(utcMs + etOffset);
    let daysAhead = (5 - etNow.getDay()) % 7;
    if (daysAhead === 0 && etNow.getHours() >= 16) daysAhead = 7;
    if (daysAhead === 0) daysAhead = 0;
    const target = new Date(etNow);
    target.setDate(target.getDate() + daysAhead);
    target.setHours(16, 0, 0, 0);
    return Math.max(0, Math.floor((target.getTime() - etNow.getTime()) / 1000));
  }

  get marketStatus(): { status: 'open' | 'closed' | 'pre-close'; time: string } {
    const now = new Date();
    const etOffset = this.isDST(now) ? -4 : -5;
    const utc = now.getTime() + now.getTimezoneOffset() * 60000;
    const et = new Date(utc + etOffset * 3600000);

    const hours = et.getHours();
    const minutes = et.getMinutes();
    const day = et.getDay();
    const timeStr = `${String(hours).padStart(2,'0')}:${String(minutes).padStart(2,'0')} ET`;

    if (day >= 1 && day <= 5) {
      const minutesOfDay = hours * 60 + minutes;
      if (minutesOfDay >= 570 && minutesOfDay < 960) {
        if (day === 5 && minutesOfDay >= 930) {
          return { status: 'pre-close', time: timeStr };
        }
        return { status: 'open', time: timeStr };
      }
    }
    return { status: 'closed', time: timeStr };
  }

  private isDST(d: Date): boolean {
    const jan = new Date(d.getFullYear(), 0, 1).getTimezoneOffset();
    const jul = new Date(d.getFullYear(), 6, 1).getTimezoneOffset();
    return d.getTimezoneOffset() < Math.max(jan, jul);
  }

  ngOnDestroy(): void {
    this.destroy$.next();
    this.destroy$.complete();
  }
}

```

---


### `frontend/src/app/shared/components/allocation-treemap/allocation-treemap.component.ts`

```typescript
import { Component, Input, Output, EventEmitter, OnChanges, SimpleChanges } from '@angular/core';
import { CommonModule } from '@angular/common';
import { NgxEchartsDirective, provideEchartsCore } from 'ngx-echarts';
import * as echarts from 'echarts/core';
import { TreemapChart } from 'echarts/charts';
import { TooltipComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import { EChartsOption } from 'echarts';
import { WeeklySignalResponse } from '../../../core/models/analytics.model';
import { RegimeStatus } from '../../../core/models/backtest.model';

echarts.use([TreemapChart, TooltipComponent, CanvasRenderer]);

const ETF_NAMES: Record<string, string> = {
  SPY: 'SPDR S&P 500 ETF', QQQ: 'Invesco QQQ Trust', IWM: 'iShares Russell 2000',
  MDY: 'SPDR S&P MidCap 400', DIA: 'SPDR Dow Jones', EFA: 'iShares MSCI EAFE',
  EEM: 'iShares MSCI Emerging Markets', XLB: 'Materials Select Sector',
  XLE: 'Energy Select Sector', XLF: 'Financial Select Sector',
  XLI: 'Industrial Select Sector', XLK: 'Technology Select Sector',
  XLP: 'Consumer Staples Select', XLU: 'Utilities Select Sector',
  XLV: 'Health Care Select Sector', XLY: 'Consumer Discretionary',
  IYR: 'iShares US Real Estate', VNQ: 'Vanguard Real Estate',
  SOXX: 'iShares Semiconductor', TLT: 'iShares 20+ Year Treasury',
  IEF: 'iShares 7-10 Year Treasury', SHY: 'iShares 1-3 Year Treasury',
  LQD: 'iShares Investment Grade Corporate', SH: 'ProShares Short S&P500',
  PSQ: 'ProShares Short QQQ', RWM: 'ProShares Short Russell2000',
  VIXY: 'ProShares VIX Short-Term', UUP: 'Invesco DB US Dollar',
  GLD: 'SPDR Gold Shares', SLV: 'iShares Silver Trust', FXE: 'Invesco CurrencyShares Euro',
  Cash: 'Liquidità',
};

interface AllocItem {
  name: string;
  value: number;
  itemStyle?: { color: string };
}

@Component({
  selector: 'app-allocation-treemap',
  standalone: true,
  imports: [CommonModule, NgxEchartsDirective],
  providers: [provideEchartsCore({ echarts })],
  template: `
    <div class="treemap-controls" *ngIf="availableFridays.length > 0">
      <select class="friday-select" (change)="onFridayChange($event)">
        <option *ngFor="let f of availableFridays" [value]="f" [selected]="f === selectedFriday">
          {{ f }}
        </option>
      </select>
    </div>
    <div *ngIf="allocations.length > 0; else noData"
         echarts [options]="chartOptions" [autoResize]="true"
         class="treemap-chart"></div>
    <ng-template #noData>
      <div class="no-data">Nessuna allocazione attiva</div>
    </ng-template>
  `,
  styles: [`
    .treemap-controls {
      margin-bottom: 8px;
    }
    .friday-select {
      padding: 4px 8px; font-size: 11px; font-weight: 600;
      border: 1px solid var(--color-border);
      border-radius: 6px; background: var(--color-surface);
      color: var(--color-text-secondary);
      font-family: var(--font-numbers, monospace);
      cursor: pointer; outline: none;
    }
    .friday-select:focus {
      border-color: var(--color-accent);
    }
    .treemap-chart { height: 240px; width: 100%; }
    .no-data {
      height: 180px; display: flex; align-items: center;
      justify-content: center; color: var(--color-text-muted);
      font-size: 12px;
    }
  `]
})
export class AllocationTreemapComponent implements OnChanges {
  @Input() signals: WeeklySignalResponse | null = null;
  @Input() regime: RegimeStatus | null = null;
  @Output() fridayChanged = new EventEmitter<string>();

  chartOptions: EChartsOption = {};
  allocations: AllocItem[] = [];
  availableFridays: string[] = [];
  selectedFriday = '';

  private readonly CRISIS_BASKET: AllocItem[] = [
    { name: 'Cash', value: 80, itemStyle: { color: '#94a3b8' } },
    { name: 'SH', value: 5, itemStyle: { color: '#f87171' } },
    { name: 'PSQ', value: 5, itemStyle: { color: '#fb923c' } },
    { name: 'RWM', value: 5, itemStyle: { color: '#fbbf24' } },
    { name: 'VIXY', value: 5, itemStyle: { color: '#a78bfa' } },
  ];

  private readonly COLORS = [
    '#059669', '#0891b2', '#3b82f6', '#6366f1', '#8b5cf6',
    '#d97706', '#0d9488', '#2563eb', '#7c3aed', '#dc2626',
    '#ea580c', '#65a30d', '#0369a1', '#4f46e5', '#be185d',
  ];

  ngOnChanges(changes: SimpleChanges): void {
    if (this.signals) {
      this.availableFridays = this.signals.available_fridays ?? [];
      this.selectedFriday = this.signals.friday_date ?? '';
    }
    this.buildTreemap();
  }

  onFridayChange(event: Event): void {
    const val = (event.target as HTMLSelectElement).value;
    this.selectedFriday = val;
    this.fridayChanged.emit(val);
  }

  private buildTreemap(): void {
    // Use per-Friday crisis from signals response; fallback to global regime
    const isCrisis = this.signals?.is_crisis ?? this.regime?.is_crisis ?? false;
    if (isCrisis) {
      this.allocations = this.CRISIS_BASKET;
    } else if (this.signals) {
      const active = this.signals.signals.filter(s => s.is_active);
      if (active.length === 0) {
        this.allocations = [{ name: 'Cash', value: 100, itemStyle: { color: '#94a3b8' } }];
      } else {
        const weight = 100 / active.length;
        const tickerMap = new Map<string, number>();
        for (const s of active) {
          const t = s.long_ticker;
          tickerMap.set(t, (tickerMap.get(t) ?? 0) + weight);
        }
        this.allocations = Array.from(tickerMap.entries()).map(([name, value], i) => ({
          name,
          value: Math.round(value * 10) / 10,
          itemStyle: { color: this.COLORS[i % this.COLORS.length] }
        })).sort((a, b) => b.value - a.value);
      }
    } else {
      this.allocations = [];
      return;
    }

    this.chartOptions = {
      tooltip: {
        formatter: (info: any) => {
          const ticker = info.name;
          const fullName = ETF_NAMES[ticker] || ticker;
          const weight = info.value ? (info.value).toFixed(1) : '0';
          return `<div style="font-size:13px;line-height:1.6">
            <b>${ticker}</b> — ${fullName}<br/>
            Peso: <b>${weight}%</b>
          </div>`;
        }
      },
      series: [{
        type: 'treemap',
        left: 0, top: 0, right: 0, bottom: 0,
        roam: false,
        nodeClick: false,
        breadcrumb: { show: false },
        label: {
          show: true,
          formatter: '{b}\n{c}%',
          fontSize: 11,
          fontWeight: 600,
          fontFamily: 'Montserrat, sans-serif',
          color: '#fff',
          textShadowColor: 'rgba(0,0,0,0.3)',
          textShadowBlur: 2,
        },
        itemStyle: {
          borderColor: '#1a1d27',
          borderWidth: 2,
          gapWidth: 1,
        },
        data: this.allocations,
      }]
    };
  }
}

```

---


### `frontend/src/app/shared/components/chronos-bands/chronos-bands.component.ts`

```typescript
import {
  Component, Input, Output, EventEmitter, OnChanges, SimpleChanges
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { ChronosBandsResponse, ChronosBand } from '../../../core/models/analytics.model';

@Component({
  selector: 'app-chronos-bands',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="bands-wrapper" *ngIf="hasData; else noData">

      <div class="bands-header">
        <div class="bands-legend">
          <span class="legend-item"><span class="leg-bar band-bg"></span> Banda 5-95 perc.</span>
          <span class="legend-item"><span class="leg-line median-line"></span> Mediana Chronos</span>
          <span class="legend-item"><span class="leg-dot current-dot"></span> Valore corrente</span>
          <span class="legend-item"><span class="leg-tri tfm-tri-bull"></span> TFM t+5 ▲Rialzo</span>
          <span class="legend-item"><span class="leg-tri tfm-tri-bear"></span> TFM t+5 ▼Ribasso</span>
        </div>
        <div class="friday-selector">
          <label>Venerdì:</label>
          <select (change)="onFridayChange($event)">
            <option *ngFor="let f of data?.available_fridays" [value]="f"
                    [selected]="f === data?.friday_date">
              {{ f }}
            </option>
          </select>
        </div>
      </div>

      <div class="bands-table-wrap">
        <table class="bands-table">
          <thead>
            <tr>
              <th>Ratio</th>
              <th>Coppia</th>
              <th>Direzione</th>
              <th class="band-col">Confidence Band (5° — 95°)</th>
              <th>Corrente</th>
              <th>Mediana</th>
              <th>TFM t+5</th>
              <th>Proiezione</th>
              <th>Stato</th>
            </tr>
          </thead>
          <tbody>
            <tr *ngFor="let b of sortedBands"
                [class.active-row]="b.is_active"
                [class.filtered-row]="!b.is_active">
              <td class="ratio-id">{{ b.ratio_id }}</td>
              <td class="pair">{{ b.numerator }}/{{ b.denominator }}</td>
              <td>
                <span class="dir-badge" [class]="b.direction === 'LONG_NUM' ? 'dir-long' : 'dir-short'">
                  {{ b.direction === 'LONG_NUM' ? 'LONG ' + b.numerator : 'LONG ' + b.denominator }}
                </span>
              </td>
              <td class="band-col">
                <div class="band-visual">
                  <div class="band-range"
                       [style.left.%]="getBandLeft(b)"
                       [style.width.%]="getBandWidth(b)">
                  </div>
                  <div class="band-median"
                       [style.left.%]="getPosition(b, b.median)">
                  </div>
                  <div class="band-current"
                       [style.left.%]="getPosition(b, b.current_value)"
                       [class.above]="b.current_value > b.median"
                       [class.below]="b.current_value <= b.median">
                  </div>
                  <div class="band-tfm"
                       *ngIf="b.tfm_t5 !== null && b.tfm_t5 !== undefined"
                       [style.left.%]="getPosition(b, b.tfm_t5!)"
                       [class.tfm-bullish]="b.tfm_projection === 'BULLISH'"
                       [class.tfm-bearish]="b.tfm_projection === 'BEARISH'">
                  </div>
                </div>
              </td>
              <td class="mono-val" [class.above]="b.current_value > b.median"
                  [class.below]="b.current_value <= b.median">
                {{ b.current_value.toFixed(4) }}
              </td>
              <td class="mono-val median-val">{{ b.median.toFixed(4) }}</td>
              <td class="mono-val tfm-val"
                  [class.tfm-bull-val]="b.tfm_projection === 'BULLISH'"
                  [class.tfm-bear-val]="b.tfm_projection === 'BEARISH'">
                {{ b.tfm_t5 !== null && b.tfm_t5 !== undefined ? b.tfm_t5!.toFixed(4) : '—' }}
              </td>
              <td>
                <span class="proj-badge"
                      *ngIf="b.tfm_projection"
                      [class.proj-bull]="b.tfm_projection === 'BULLISH'"
                      [class.proj-bear]="b.tfm_projection === 'BEARISH'">
                  {{ b.tfm_projection === 'BULLISH' ? '▲ Rialzo' : '▼ Ribasso' }}
                </span>
                <span *ngIf="!b.tfm_projection" class="proj-na">—</span>
              </td>
              <td>
                <span class="status-pill" [class.active]="b.is_active">
                  {{ b.is_active ? 'Attivo' : 'Filtrato' }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <ng-template #noData>
      <div class="no-data">In attesa dei dati Chronos...</div>
    </ng-template>
  `,
  styles: [`
    .bands-wrapper { font-size: 12px; }

    .bands-header {
      display: flex; justify-content: space-between; align-items: center;
      margin-bottom: 14px; flex-wrap: wrap; gap: 10px;
    }
    .bands-legend {
      display: flex; gap: 20px;
      font-size: 11px; color: var(--color-text-muted);
    }
    .friday-selector {
      display: flex; align-items: center; gap: 8px;
    }
    .friday-selector label {
      font-size: 12px; color: var(--color-text-muted); font-weight: 600;
    }
    .friday-selector select {
      padding: 5px 10px; border: 1px solid var(--color-border); border-radius: 6px;
      font-size: 12px; color: var(--color-text-primary); background: var(--color-surface);
      cursor: pointer; font-family: var(--font-mono, monospace);
    }
    .legend-item { display: flex; align-items: center; gap: 6px; }
    .leg-bar {
      width: 24px; height: 8px; border-radius: 3px;
    }
    .band-bg { background: rgba(8, 145, 178, 0.15); border: 1px solid rgba(8, 145, 178, 0.3); }
    .leg-line {
      width: 16px; height: 2px; background: var(--color-text-secondary);
      border-top: 2px dashed var(--color-text-secondary); height: 0;
    }
    .median-line { border-top: 2px dashed var(--color-text-secondary); }
    .leg-dot {
      width: 8px; height: 8px; border-radius: 50%;
    }
    .current-dot { background: #059669; }
    .leg-tri {
      width: 0; height: 0;
      border-left: 5px solid transparent;
      border-right: 5px solid transparent;
    }
    .tfm-tri-bull { border-bottom: 8px solid #059669; }
    .tfm-tri-bear { border-top: 8px solid #dc2626; }

    .bands-table-wrap {
      overflow-x: auto; max-height: 640px; overflow-y: auto;
    }
    .bands-table-wrap::-webkit-scrollbar { width: 4px; }
    .bands-table-wrap::-webkit-scrollbar-thumb { background: rgba(161,161,170,0.3); border-radius: 4px; }

    .bands-table {
      width: 100%; border-collapse: collapse; font-size: 11px;
    }
    .bands-table th {
      padding: 7px 6px; text-align: left; font-size: 10px;
      text-transform: uppercase; letter-spacing: 0.5px;
      color: var(--color-text-muted); font-weight: 600;
      border-bottom: 2px solid var(--color-border);
      white-space: nowrap; position: sticky; top: 0;
      background: var(--color-surface); z-index: 1;
    }
    .bands-table td {
      padding: 6px 6px; border-bottom: 1px solid var(--color-border-subtle);
      white-space: nowrap; vertical-align: middle;
    }
    .active-row td { background: rgba(16, 185, 129, 0.04); }
    .filtered-row td { opacity: 0.55; }
    tr:hover td { background: rgba(8, 145, 178, 0.04) !important; }

    .ratio-id { font-weight: 700; color: var(--color-text-primary); font-family: var(--font-mono, monospace); }
    .pair { color: var(--color-text-secondary); }

    .dir-badge {
      display: inline-block; padding: 2px 8px; border-radius: 4px;
      font-size: 10px; font-weight: 600; letter-spacing: 0.3px;
    }
    .dir-long { background: rgba(5, 150, 105, 0.1); color: #059669; }
    .dir-short { background: rgba(220, 38, 38, 0.08); color: #dc2626; }

    .band-col { min-width: 200px; }

    .band-visual {
      position: relative; height: 16px; width: 100%;
      background: var(--color-bg); border-radius: 4px;
      border: 1px solid var(--color-border);
    }
    .band-range {
      position: absolute; top: 2px; bottom: 2px;
      background: rgba(8, 145, 178, 0.12);
      border: 1px solid rgba(8, 145, 178, 0.25);
      border-radius: 3px;
    }
    .band-median {
      position: absolute; top: 1px; bottom: 1px; width: 2px;
      background: var(--color-text-secondary);
      transform: translateX(-1px);
    }
    .band-current {
      position: absolute; top: 2px; width: 8px; height: 10px;
      border-radius: 50%;
      transform: translateX(-4px);
    }
    .band-current.above { background: #059669; }
    .band-current.below { background: #dc2626; }

    .band-tfm {
      position: absolute; top: 1px;
      width: 0; height: 0;
      border-left: 5px solid transparent;
      border-right: 5px solid transparent;
      border-bottom: 8px solid var(--color-text-muted);
      transform: translateX(-5px);
      z-index: 2;
    }
    .band-tfm.tfm-bullish {
      border-bottom-color: #059669;
    }
    .band-tfm.tfm-bearish {
      border-bottom-color: #dc2626;
      border-bottom: none;
      border-top: 8px solid #dc2626;
      top: auto; bottom: 1px;
    }

    .mono-val {
      font-family: var(--font-mono, 'JetBrains Mono', monospace);
      font-variant-numeric: tabular-nums;
      font-size: 11px; color: var(--color-text-secondary);
    }
    .mono-val.above { color: #059669; font-weight: 600; }
    .mono-val.below { color: #dc2626; font-weight: 600; }
    .median-val { color: var(--color-text-muted); }
    .tfm-val { color: var(--color-text-muted); font-weight: 600; }
    .tfm-bull-val { color: #059669 !important; }
    .tfm-bear-val { color: #dc2626 !important; }

    .proj-badge {
      display: inline-block; padding: 2px 8px; border-radius: 4px;
      font-size: 10px; font-weight: 700; letter-spacing: 0.3px;
    }
    .proj-bull {
      background: rgba(5, 150, 105, 0.1); color: #059669;
    }
    .proj-bear {
      background: rgba(220, 38, 38, 0.08); color: #dc2626;
    }
    .proj-na { color: var(--color-text-muted); font-size: 11px; }

    .status-pill {
      display: inline-block; padding: 2px 8px; border-radius: 10px;
      font-size: 10px; font-weight: 600;
      background: rgba(161, 161, 170, 0.12); color: var(--color-text-muted);
    }
    .status-pill.active {
      background: rgba(5, 150, 105, 0.1); color: #059669;
    }

    .no-data {
      text-align: center; padding: 48px; color: var(--color-text-muted); font-size: 13px;
    }
  `]
})
export class ChronosBandsComponent implements OnChanges {
  @Input() data: ChronosBandsResponse | null = null;
  @Output() fridayChanged = new EventEmitter<string>();

  hasData = false;
  sortedBands: ChronosBand[] = [];

  private globalMin = 0;
  private globalMax = 1;

  ngOnChanges(changes: SimpleChanges): void {
    if (this.data && this.data.bands.length > 0) {
      this.hasData = true;
      this.sortedBands = [...this.data.bands]
        .sort((a, b) => a.ratio_id.localeCompare(b.ratio_id));

      // Compute global scale for band visualization
      let allVals: number[] = [];
      for (const b of this.sortedBands) {
        allVals.push(b.lower_5, b.upper_95, b.current_value, b.median);
      }
      allVals = allVals.filter(v => !isNaN(v) && isFinite(v));
      if (allVals.length > 0) {
        this.globalMin = Math.min(...allVals);
        this.globalMax = Math.max(...allVals);
      }
    }
  }

  onFridayChange(event: Event): void {
    const target = event.target as HTMLSelectElement;
    this.fridayChanged.emit(target.value);
  }

  private toPercent(value: number, band: ChronosBand): number {
    const lo = band.lower_5;
    const hi = band.upper_95;
    const range = hi - lo;
    if (range === 0) return 50;
    // Use band range with 20% padding
    const padded_lo = lo - range * 0.2;
    const padded_hi = hi + range * 0.2;
    const padded_range = padded_hi - padded_lo;
    return Math.max(0, Math.min(100, ((value - padded_lo) / padded_range) * 100));
  }

  getBandLeft(b: ChronosBand): number {
    return this.toPercent(b.lower_5, b);
  }

  getBandWidth(b: ChronosBand): number {
    const left = this.toPercent(b.lower_5, b);
    const right = this.toPercent(b.upper_95, b);
    return Math.max(2, right - left);
  }

  getPosition(b: ChronosBand, value: number): number {
    return this.toPercent(value, b);
  }
}

```

---


### `frontend/src/app/shared/components/correlation-heatmap/correlation-heatmap.component.ts`

```typescript
import {
  Component, Input, Output, EventEmitter, OnChanges, SimpleChanges, effect, inject
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { NgxEchartsDirective, provideEchartsCore } from 'ngx-echarts';
import * as echarts from 'echarts/core';
import { HeatmapChart } from 'echarts/charts';
import {
  GridComponent, TooltipComponent, VisualMapComponent
} from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import { EChartsOption } from 'echarts';
import { CorrelationHeatmapResponse } from '../../../core/models/analytics.model';
import { ThemeService } from '../../../core/services/theme.service';
import { getChartColors } from '../../../core/utils/chart-colors';

echarts.use([
  HeatmapChart, GridComponent, TooltipComponent,
  VisualMapComponent, CanvasRenderer
]);

interface WindowTab {
  key: string;
  label: string;
}

@Component({
  selector: 'app-correlation-heatmap',
  standalone: true,
  imports: [CommonModule, NgxEchartsDirective],
  providers: [provideEchartsCore({ echarts })],
  template: `
    <div class="heatmap-wrapper">
      <div class="tab-bar">
        <button *ngFor="let tab of tabs"
                [class.active]="selectedWindow === tab.key"
                (click)="selectWindow(tab.key)">
          {{ tab.label }}
        </button>
      </div>
      <div class="kpi-row" *ngIf="hasData && data">
        <div class="kpi-card">
          <span class="kpi-label">Corr. Media</span>
          <span class="kpi-value" [style.color]="getAvgColor()">
            {{ data.avg_correlation.toFixed(3) }}
          </span>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">Corr. Massima</span>
          <span class="kpi-value" [style.color]="getMaxColor()">
            {{ data.max_correlation.toFixed(3) }}
          </span>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">Coppie |ρ| > 0.80</span>
          <span class="kpi-value" [class.high-count]="data.n_high_pairs > 20">
            {{ data.n_high_pairs }} / {{ getTotalPairs() }}
          </span>
        </div>
      </div>
      <div *ngIf="hasData; else noData"
           echarts [options]="chartOptions" [autoResize]="true"
           class="heatmap-chart"></div>
      <ng-template #noData>
        <div class="no-data">In attesa della matrice di correlazione...</div>
      </ng-template>
    </div>
  `,
  styles: [`
    .heatmap-wrapper { position: relative; }
    .tab-bar {
      display: flex; gap: 4px; margin-bottom: 14px;
    }
    .tab-bar button {
      padding: 5px 14px; border: 1px solid var(--color-border);
      background: var(--color-surface); color: var(--color-text-muted);
      font-size: 11px; font-weight: 600; border-radius: 6px; cursor: pointer;
      font-family: var(--font-mono, monospace);
      transition: all 0.2s cubic-bezier(0.16, 1, 0.3, 1);
    }
    .tab-bar button:hover {
      background: var(--color-border); color: var(--color-text-secondary);
    }
    .tab-bar button.active {
      background: #0891b2; color: #fff; border-color: #0891b2;
    }
    .kpi-row {
      display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 8px;
      margin-bottom: 14px;
    }
    .kpi-card {
      display: flex; flex-direction: column; align-items: center;
      padding: 8px 6px; border-radius: 8px;
      background: var(--color-bg); border: 1px solid var(--color-border);
    }
    .kpi-label {
      font-size: 10px; color: var(--color-text-muted); font-weight: 500;
      text-transform: uppercase; letter-spacing: 0.3px;
      margin-bottom: 4px;
    }
    .kpi-value {
      font-size: 16px; font-weight: 800;
      font-family: var(--font-numbers, monospace);
      font-variant-numeric: tabular-nums;
      color: var(--color-text-primary);
    }
    .kpi-value.high-count { color: #ef4444; }
    .heatmap-chart { height: 1080px; width: 100%; }
    .no-data {
      height: 1080px; display: flex; align-items: center;
      justify-content: center; color: var(--color-text-muted); font-size: 13px;
    }
  `]
})
export class CorrelationHeatmapComponent implements OnChanges {
  private themeService = inject(ThemeService);

  @Input() data: CorrelationHeatmapResponse | null = null;
  @Output() windowChanged = new EventEmitter<string>();

  chartOptions: EChartsOption = {};
  hasData = false;
  selectedWindow = '52w';

  tabs: WindowTab[] = [
    { key: '1w', label: '1S' },
    { key: '1m', label: '1M' },
    { key: '3m', label: '3M' },
    { key: '6m', label: '6M' },
    { key: '52w', label: '1Y' },
  ];

  constructor() {
    effect(() => {
      this.themeService.isDark();
      if (this.hasData) this.buildChart();
    });
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (this.data && this.data.tickers.length > 0) {
      this.hasData = true;
      if (this.data.window) this.selectedWindow = this.data.window;
      this.buildChart();
    }
  }

  getAvgColor(): string {
    if (!this.data) return '#e8eaf0';
    const avg = this.data.avg_correlation;
    if (avg < 0.40) return '#10b981';
    if (avg < 0.60) return '#f59e0b';
    return '#ef4444';
  }

  getMaxColor(): string {
    if (!this.data) return '#e8eaf0';
    const max = this.data.max_correlation;
    if (max < 0.70) return '#10b981';
    if (max < 0.85) return '#f59e0b';
    return '#ef4444';
  }

  getTotalPairs(): number {
    if (!this.data) return 0;
    const n = this.data.tickers.length;
    return n * (n - 1) / 2;
  }

  selectWindow(key: string): void {
    this.selectedWindow = key;
    this.windowChanged.emit(key);
  }

  private buildChart(): void {
    const c = getChartColors(this.themeService.isDark());
    const tickers = this.data!.tickers;
    const matrix = this.data!.matrix;

    const heatData: any[] = [];
    for (let i = 0; i < tickers.length; i++) {
      for (let j = 0; j < tickers.length; j++) {
        const v = matrix[i][j];
        heatData.push([j, i, v]);
      }
    }

    this.chartOptions = {
      backgroundColor: 'transparent',
      animation: false,
      visualMap: {
        show: true,
        type: 'continuous',
        min: -1,
        max: 1,
        calculable: true,
        orient: 'vertical',
        right: 0,
        top: 'center',
        itemHeight: 500,
        itemWidth: 14,
        text: ['+1.0', '−1.0'],
        textStyle: { color: c.textMuted, fontSize: 12, fontFamily: 'JetBrains Mono, monospace' },
        inRange: {
          color: [
            '#dc2626',  // -1.0  extreme negative
            '#f87171',  // -0.8
            '#22c55e',  // -0.5  moderate negative
            '#86efac',  // -0.3
            '#ffffff',  // 0.0   zero
            '#86efac',  // +0.3
            '#22c55e',  // +0.5  moderate positive
            '#f87171',  // +0.8
            '#dc2626',  // +1.0  extreme positive
          ]
        },
        outOfRange: {
          color: c.border,
          opacity: 0.12,
        },
        precision: 2,
      },
      tooltip: {
        position: 'top',
        backgroundColor: c.tooltipBg,
        borderColor: c.tooltipBorder,
        borderWidth: 1,
        borderRadius: 8,
        padding: [8, 12],
        textStyle: { color: c.tooltipText, fontSize: 12, fontFamily: 'Geist, sans-serif' },
        formatter: (params: any) => {
          const d = params.data ?? params.value;
          const x = tickers[d[0]];
          const y = tickers[d[1]];
          const v = d[2].toFixed(3);
          return `<b>${y}</b> x <b>${x}</b><br/>Corr: <b>${v}</b>`;
        }
      },
      grid: {
        left: '8%', right: '6%', top: '2%', bottom: '9%',
        containLabel: false
      },
      xAxis: {
        type: 'category',
        data: tickers,
        axisLine: { lineStyle: { color: c.axisLine } },
        axisLabel: { color: c.textSecondary, fontSize: 10, rotate: 45, fontFamily: 'JetBrains Mono, monospace' },
        axisTick: { show: false },
        splitArea: { show: false },
      },
      yAxis: {
        type: 'category',
        data: tickers,
        axisLine: { lineStyle: { color: c.axisLine } },
        axisLabel: { color: c.textSecondary, fontSize: 10, fontFamily: 'JetBrains Mono, monospace' },
        axisTick: { show: false },
        splitArea: { show: false },
      },
      series: [{
        type: 'heatmap',
        data: heatData,
        label: {
          show: tickers.length <= 26,
          fontSize: 8,
          fontFamily: 'JetBrains Mono, monospace',
          formatter: (params: any) => {
            const d = params.data ?? params.value;
            const v = d[2];
            if (d[0] === d[1]) return '';
            return v.toFixed(2);
          },
          color: '#1f2937',
        },
        emphasis: {
          itemStyle: {
            borderColor: c.textPrimary,
            borderWidth: 1,
          }
        },
        itemStyle: {
          borderColor: c.surface,
          borderWidth: 1,
          borderRadius: 1,
        },
      }]
    };
  }

  /**
   * V-shaped palette:
   *   |corr| >= 0.8  → RED (concentration risk)
   *   0.3 < |corr| < 0.8 → GREEN (healthy)
   *   |corr| <= 0.3  → WHITE (decorrelated)
   * Smooth interpolation between thresholds.
   */
  private getCorrelationColor(v: number): string {
    const abs = Math.abs(v);

    if (abs <= 0.3) {
      // White to light green: 0→0.3
      const t = abs / 0.3;
      return this.lerpColor('#ffffff', '#dcfce7', t);
    } else if (abs <= 0.8) {
      // Green range: 0.3→0.8
      const t = (abs - 0.3) / 0.5;
      return this.lerpColor('#86efac', '#22c55e', t);
    } else {
      // Green to Red: 0.8→1.0
      const t = (abs - 0.8) / 0.2;
      return this.lerpColor('#f87171', '#dc2626', t);
    }
  }

  private lerpColor(c1: string, c2: string, t: number): string {
    const r1 = parseInt(c1.slice(1, 3), 16);
    const g1 = parseInt(c1.slice(3, 5), 16);
    const b1 = parseInt(c1.slice(5, 7), 16);
    const r2 = parseInt(c2.slice(1, 3), 16);
    const g2 = parseInt(c2.slice(3, 5), 16);
    const b2 = parseInt(c2.slice(5, 7), 16);
    const r = Math.round(r1 + (r2 - r1) * t);
    const g = Math.round(g1 + (g2 - g1) * t);
    const b = Math.round(b1 + (b2 - b1) * t);
    return `rgb(${r},${g},${b})`;
  }
}

```

---


### `frontend/src/app/shared/components/countdown/countdown.component.ts`

```typescript
import {
  Component, Input, OnInit, OnDestroy, OnChanges
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { interval, Subscription } from 'rxjs';

@Component({
  selector: 'app-countdown',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="countdown" [class.imminent]="tick < 3600" [class.soon]="tick < 86400 && tick >= 3600">
      <span class="label">Prossima chiusura NYSE (venerdì)</span>
      <span class="timer">{{ display }}</span>
      <span class="sub">{{ nextFridayInfo }}</span>
    </div>
  `,
  styles: [`
    .countdown {
      text-align: right; padding: 4px 0;
      .label { display: block; font-size: 11px; color: var(--color-text-muted); font-weight: 500; }
      .timer {
        display: block; font-size: 22px; font-weight: 700;
        color: #059669; letter-spacing: 1px;
        font-variant-numeric: tabular-nums;
        margin: 4px 0;
      }
      .sub { display: block; font-size: 10px; color: var(--color-text-muted); }
      &.soon .timer { color: #f59e0b; }
      &.imminent .timer {
        color: #ef4444;
        animation: pulse-text 1.5s infinite;
      }
    }

    @keyframes pulse-text {
      0%, 100% { opacity: 1; }
      50% { opacity: 0.7; }
    }
  `]
})
export class CountdownComponent implements OnInit, OnDestroy, OnChanges {
  @Input() secondsRemaining = 0;

  display = '';
  nextFridayInfo = 'Il segnale si aggiorna al venerdì 16:00 ET';
  tick = 0;
  private sub!: Subscription;

  ngOnInit(): void {
    this.tick = this.secondsRemaining;
    this.updateDisplay();
    this.sub = interval(1000).subscribe(() => {
      if (this.tick > 0) this.tick--;
      this.updateDisplay();
    });
  }

  ngOnChanges(): void {
    this.tick = this.secondsRemaining;
    this.updateDisplay();
  }

  private updateDisplay(): void {
    const d = Math.floor(this.tick / 86400);
    const h = Math.floor((this.tick % 86400) / 3600);
    const m = Math.floor((this.tick % 3600) / 60);
    const s = this.tick % 60;

    if (this.tick >= 86400) {
      this.display = `${d}g ${h}h`;
    } else if (this.tick >= 3600) {
      this.display = `${h}h ${String(m).padStart(2,'0')}m`;
    } else {
      this.display = `${m}m ${String(s).padStart(2,'0')}s`;
    }

    const nextFriday = new Date();
    nextFriday.setTime(nextFriday.getTime() + this.tick * 1000);
    const dateStr = nextFriday.toLocaleDateString('it-IT', { weekday: 'long', day: 'numeric', month: 'short' });
    this.nextFridayInfo = `Prossimo aggiornamento: ${dateStr}`;
  }

  ngOnDestroy(): void {
    this.sub?.unsubscribe();
  }
}

```

---


### `frontend/src/app/shared/components/decay-chart/decay-chart.component.ts`

```typescript
import {
  Component, Input, OnChanges, SimpleChanges, effect, inject
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { NgxEchartsDirective, provideEchartsCore } from 'ngx-echarts';
import * as echarts from 'echarts/core';
import { LineChart } from 'echarts/charts';
import {
  GridComponent, TooltipComponent, LegendComponent,
  MarkAreaComponent, MarkLineComponent
} from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import { EChartsOption } from 'echarts';
import { DecayHistoryResponse } from '../../../core/models/analytics.model';
import { ThemeService } from '../../../core/services/theme.service';
import { getChartColors } from '../../../core/utils/chart-colors';

echarts.use([
  LineChart, GridComponent, TooltipComponent,
  LegendComponent, MarkAreaComponent, MarkLineComponent, CanvasRenderer
]);

@Component({
  selector: 'app-decay-chart',
  standalone: true,
  imports: [CommonModule, NgxEchartsDirective],
  providers: [provideEchartsCore({ echarts })],
  template: `
    <div class="decay-wrapper">
      <div class="decay-info">
        <div class="info-item">
          <span class="info-label">Decay corrente</span>
          <span class="info-val" [class.low]="currentDecay < 0.5">
            {{ currentDecay.toFixed(3) }}
          </span>
        </div>
        <div class="info-item">
          <span class="info-label">Corr. media</span>
          <span class="info-val" [class.high]="currentCorr > 0.5">
            {{ currentCorr.toFixed(3) }}
          </span>
        </div>
        <div class="info-item">
          <span class="info-label">Esposizione</span>
          <span class="info-val" [class.low]="currentDecay < 0.5">
            {{ (currentDecay * 100).toFixed(0) }}%
          </span>
        </div>
      </div>
      <div *ngIf="hasData; else noData"
           echarts [options]="chartOptions" [autoResize]="true"
           class="decay-chart"></div>
      <div class="decay-explain">
        <span>↑ Decay alto = universo decorrelato → esposizione piena</span>
        <span>↓ Decay basso = correlazioni elevate → esposizione ridotta</span>
      </div>
      <ng-template #noData>
        <div class="no-data">In attesa dei dati...</div>
      </ng-template>
    </div>
  `,
  styles: [`
    .decay-wrapper { position: relative; }
    .decay-chart { height: 420px; width: 100%; }
    .decay-info {
      display: flex; gap: 20px; margin-bottom: 10px;
    }
    .info-item {
      display: flex; flex-direction: column; gap: 2px;
    }
    .info-label {
      font-size: 10px; text-transform: uppercase; letter-spacing: 0.6px;
      color: var(--color-text-muted); font-weight: 600;
    }
    .info-val {
      font-size: 18px; font-weight: 700; color: #059669;
      font-family: var(--font-mono, 'JetBrains Mono', monospace);
    }
    .info-val.low { color: #dc2626; }
    .info-val.high { color: #d97706; }
    .decay-explain {
      display: flex; justify-content: space-between;
      font-size: 10px; color: var(--color-text-muted); margin-top: 6px; padding: 0 4px;
    }
    .no-data {
      height: 420px; display: flex; align-items: center;
      justify-content: center; color: var(--color-text-muted); font-size: 14px;
    }
  `]
})
export class DecayChartComponent implements OnChanges {
  private themeService = inject(ThemeService);

  @Input() data: DecayHistoryResponse | null = null;

  chartOptions: EChartsOption = {};
  hasData = false;
  currentDecay = 0;
  currentCorr = 0;

  constructor() {
    effect(() => {
      this.themeService.isDark();
      if (this.hasData) this.buildChart();
    });
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (this.data && this.data.series.length > 0) {
      this.hasData = true;
      const last = this.data.series[this.data.series.length - 1];
      this.currentDecay = last.decay_value;
      this.currentCorr = last.avg_correlation;
      this.buildChart();
    }
  }

  private buildChart(): void {
    const c = getChartColors(this.themeService.isDark());
    const series = this.data!.series;
    const dates = series.map(p => p.date);
    const decayVals = series.map(p => p.decay_value);
    const corrVals = series.map(p => p.avg_correlation);

    // Crisis areas
    const markAreas: [object, object][] = [];
    let start: string | null = null;
    for (const p of series) {
      if (p.regime === 4 && !start) start = p.date;
      if (p.regime !== 4 && start) {
        markAreas.push([{ xAxis: start }, { xAxis: p.date }]);
        start = null;
      }
    }
    if (start) markAreas.push([{ xAxis: start }, { xAxis: dates[dates.length - 1] }]);

    this.chartOptions = {
      backgroundColor: 'transparent',
      animation: true,
      animationDuration: 600,
      tooltip: {
        trigger: 'axis',
        backgroundColor: c.tooltipBg,
        borderColor: c.tooltipBorder,
        borderWidth: 1,
        borderRadius: 10,
        padding: [10, 14],
        textStyle: { color: c.tooltipText, fontSize: 12, fontFamily: 'Geist, sans-serif' },
        formatter: (params: any) => {
          const date = params[0]?.axisValue ?? '';
          let html = `<div style="font-weight:600;margin-bottom:4px">${date}</div>`;
          for (const p of params) {
            const v = Number(p.value);
            const label = p.seriesName;
            const pct = (v * 100).toFixed(1);
            html += `<div style="color:${p.color};margin:3px 0;font-weight:500">
              ${label}: ${v.toFixed(4)} <span style="color:${c.textMuted}">(${pct}%)</span></div>`;
          }
          return html;
        }
      },
      legend: {
        bottom: 4,
        textStyle: { color: c.textMuted, fontSize: 11, fontFamily: 'Geist, sans-serif' },
        itemGap: 24,
        data: ['Sigmoid Decay', 'Correlazione Media']
      },
      grid: { left: '6%', right: '6%', top: '4%', bottom: '13%', containLabel: true },
      xAxis: {
        type: 'category',
        data: dates,
        axisLine: { lineStyle: { color: c.axisLine } },
        axisLabel: { color: c.axisLabel, fontSize: 10, rotate: 30 },
        axisTick: { show: false },
      },
      yAxis: [
        {
          type: 'value',
          min: 0, max: 1.0,
          axisLine: { show: false },
          axisLabel: {
            color: '#10b981', fontSize: 10,
            formatter: (v: number) => (v * 100).toFixed(0) + '%'
          },
          splitLine: { lineStyle: { color: c.splitLine, type: 'dashed' } },
        },
        {
          type: 'value',
          min: -0.2, max: 1.0,
          axisLine: { show: false },
          axisLabel: {
            color: '#06b6d4', fontSize: 10,
            formatter: (v: number) => v.toFixed(1)
          },
          splitLine: { show: false },
        }
      ],
      series: [
        {
          name: 'Sigmoid Decay',
          type: 'line',
          yAxisIndex: 0,
          data: decayVals,
          lineStyle: { color: '#059669', width: 2.5 },
          itemStyle: { color: '#059669' },
          symbol: 'none',
          smooth: 0.3,
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: 'rgba(5,150,105,0.12)' },
              { offset: 1, color: 'rgba(5,150,105,0.0)' }
            ])
          },
          markArea: markAreas.length > 0 ? {
            silent: true,
            itemStyle: { color: 'rgba(239, 68, 68, 0.08)' },
            data: markAreas,
          } : undefined,
          markLine: {
            silent: true,
            symbol: 'none',
            lineStyle: { color: c.textMuted, type: 'dashed', width: 1 },
            label: {
              show: true, position: 'insideStartTop',
              formatter: 'C soglia = 0.50',
              color: c.textMuted, fontSize: 9,
              fontFamily: 'JetBrains Mono, monospace',
            },
            data: [{ yAxis: 0.50 }]
          },
        },
        {
          name: 'Correlazione Media',
          type: 'line',
          yAxisIndex: 1,
          data: corrVals,
          lineStyle: { color: '#0891b2', width: 2, type: 'dashed' },
          itemStyle: { color: '#0891b2' },
          symbol: 'none',
          smooth: 0.3,
        }
      ]
    };
  }
}

```

---


### `frontend/src/app/shared/components/drawdown-gauge/drawdown-gauge.component.ts`

```typescript
import { Component, Input, OnChanges, SimpleChanges, effect, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { NgxEchartsDirective, provideEchartsCore } from 'ngx-echarts';
import * as echarts from 'echarts/core';
import { LineChart } from 'echarts/charts';
import {
  GridComponent, TooltipComponent, MarkLineComponent
} from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import { EChartsOption } from 'echarts';
import { DrawdownResponse } from '../../../core/models/analytics.model';
import { ThemeService } from '../../../core/services/theme.service';
import { getChartColors } from '../../../core/utils/chart-colors';
import { CountUpDirective } from '../../directives/count-up.directive';

echarts.use([LineChart, GridComponent, TooltipComponent, MarkLineComponent, CanvasRenderer]);

@Component({
  selector: 'app-drawdown-gauge',
  standalone: true,
  imports: [CommonModule, NgxEchartsDirective, CountUpDirective],
  providers: [provideEchartsCore({ echarts })],
  template: `
    <div class="dd-wrapper" *ngIf="data && data.combined; else noData">
      <div class="dd-header">
        <div class="dd-big-value" [style.color]="getDdColor(data.combined.current_drawdown_pct)">
          <span [appCountUp]="data.combined.current_drawdown_pct"
                [countDecimals]="2" countSuffix="%"></span>
        </div>
        <div class="dd-meta">
          <span class="dd-days">{{ data.combined.days_since_peak }} giorni dal picco</span>
          <span class="dd-max">Max storico: {{ data.combined.max_drawdown_pct.toFixed(2) }}%</span>
        </div>
      </div>

      <div *ngIf="hasHistory" echarts [options]="chartOptions" [autoResize]="true"
           class="dd-chart"></div>
    </div>

    <ng-template #noData>
      <div class="no-data">In attesa dei dati di drawdown...</div>
    </ng-template>
  `,
  styles: [`
    .dd-wrapper {
      display: flex; flex-direction: column; gap: 12px;
    }
    .dd-header {
      display: flex; align-items: flex-end; justify-content: space-between;
      padding: 0 4px;
    }
    .dd-big-value {
      font-size: 28px; font-weight: 800;
      font-family: var(--font-numbers, monospace);
      font-variant-numeric: tabular-nums;
      line-height: 1.1;
    }
    .dd-meta {
      display: flex; flex-direction: column; align-items: flex-end; gap: 2px;
    }
    .dd-days {
      font-size: 11px; color: var(--color-text-muted);
    }
    .dd-max {
      font-size: 11px; color: var(--color-text-muted);
      font-family: var(--font-numbers, monospace);
    }
    .dd-chart { height: 140px; width: 100%; }
    .no-data {
      text-align: center; padding: 40px;
      color: var(--color-text-muted); font-size: 14px;
    }
  `]
})
export class DrawdownGaugeComponent implements OnChanges {
  private themeService = inject(ThemeService);

  @Input() data: DrawdownResponse | null = null;

  chartOptions: EChartsOption = {};
  hasHistory = false;

  constructor() {
    effect(() => {
      this.themeService.isDark();
      if (this.hasHistory) this.buildChart();
    });
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (this.data?.history && this.data.history.length > 0) {
      this.hasHistory = true;
      this.buildChart();
    }
  }

  getDdColor(dd: number): string {
    const abs = Math.abs(dd);
    if (abs < 1) return '#10b981';
    if (abs < 3) return '#f59e0b';
    if (abs < 5) return '#f97316';
    return '#ef4444';
  }

  private buildChart(): void {
    const c = getChartColors(this.themeService.isDark());
    const history = this.data!.history;
    const dates = history.map(h => h.date);
    const values = history.map(h => h.drawdown_pct);

    this.chartOptions = {
      backgroundColor: 'transparent',
      animation: true,
      animationDuration: 600,
      tooltip: {
        trigger: 'axis',
        backgroundColor: c.tooltipBg,
        borderColor: c.tooltipBorder,
        borderWidth: 1,
        borderRadius: 8,
        padding: [8, 12],
        textStyle: { color: c.tooltipText, fontSize: 11, fontFamily: 'monospace' },
        formatter: (params: any) => {
          const p = params[0];
          return `<b>${p.axisValue}</b><br/>Drawdown: <b style="color:${this.getDdColor(p.value)}">${p.value.toFixed(2)}%</b>`;
        }
      },
      grid: { left: '2%', right: '4%', top: '8%', bottom: '12%', containLabel: true },
      xAxis: {
        type: 'category',
        data: dates,
        axisLine: { lineStyle: { color: c.axisLine } },
        axisLabel: { color: c.axisLabel, fontSize: 9, rotate: 0,
          formatter: (v: string) => v.slice(5)
        },
        axisTick: { show: false },
      },
      yAxis: {
        type: 'value',
        axisLine: { show: false },
        axisLabel: {
          color: c.axisLabel, fontSize: 9,
          formatter: (v: number) => v.toFixed(1) + '%'
        },
        splitLine: { lineStyle: { color: c.splitLine, type: 'dashed' } },
      },
      series: [{
        type: 'line',
        data: values,
        lineStyle: { color: '#ef4444', width: 2 },
        itemStyle: { color: '#ef4444' },
        symbol: 'none',
        smooth: 0.3,
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(239, 68, 68, 0.20)' },
            { offset: 1, color: 'rgba(239, 68, 68, 0.02)' }
          ])
        },
        markLine: {
          silent: true,
          symbol: 'none',
          lineStyle: { color: c.textMuted, type: 'dashed', width: 1 },
          label: {
            show: true, position: 'insideEndTop',
            formatter: 'Thesis -5.67%',
            color: c.textMuted, fontSize: 9,
          },
          data: [{ yAxis: -5.67 }]
        },
      }]
    };
  }
}

```

---


### `frontend/src/app/shared/components/equity-chart/equity-chart.component.ts`

```typescript
import {
  Component, Input, Output, EventEmitter, OnChanges, SimpleChanges, effect, inject
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { NgxEchartsDirective, provideEchartsCore } from 'ngx-echarts';
import * as echarts from 'echarts/core';
import { LineChart } from 'echarts/charts';
import {
  GridComponent, TooltipComponent, LegendComponent,
  MarkAreaComponent, DataZoomComponent
} from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import { EChartsOption } from 'echarts';
import { BacktestResponse, WeeklyPoint } from '../../../core/models/backtest.model';
import { ThemeService } from '../../../core/services/theme.service';
import { getChartColors } from '../../../core/utils/chart-colors';

echarts.use([
  LineChart, GridComponent, TooltipComponent,
  LegendComponent, MarkAreaComponent, DataZoomComponent, CanvasRenderer
]);

type HorizonKey = '1M' | '3M' | '6M' | '1A' | 'MAX';

@Component({
  selector: 'app-equity-chart',
  standalone: true,
  imports: [CommonModule, NgxEchartsDirective],
  providers: [provideEchartsCore({ echarts })],
  template: `
    <div class="chart-wrapper">
      <div class="period-bar">
        <span class="period-label">Periodo backtest:</span>
        <button *ngFor="let p of periods"
                [class.active]="selectedPeriod === p.key"
                (click)="setPeriod(p.key, p.startDate)">
          {{ p.label }}
        </button>
      </div>
      <div class="horizon-bar">
        <button *ngFor="let h of horizons"
                [class.active]="selectedHorizon === h.key"
                (click)="setHorizon(h.key)">
          {{ h.label }}
        </button>
      </div>
      <div *ngIf="hasData" class="returns-box">
        <div class="ret-row algo">
          <span class="ret-dot" style="background:#059669"></span>
          <span class="ret-label">Algoritmo</span>
          <span class="ret-val" [class.positive]="algoReturn >= 0" [class.negative]="algoReturn < 0">
            {{ algoReturn >= 0 ? '+' : '' }}{{ algoReturn.toFixed(2) }}%
          </span>
        </div>
        <div class="ret-row spy">
          <span class="ret-dot" style="background:#f97316"></span>
          <span class="ret-label">S&P 500</span>
          <span class="ret-val" [class.positive]="spyReturn >= 0" [class.negative]="spyReturn < 0">
            {{ spyReturn >= 0 ? '+' : '' }}{{ spyReturn.toFixed(2) }}%
          </span>
        </div>
        <div *ngIf="hasCustom" class="ret-row custom">
          <span class="ret-dot" style="background:#3b82f6"></span>
          <span class="ret-label">Interattivo</span>
          <span class="ret-val" [class.positive]="customReturn >= 0" [class.negative]="customReturn < 0">
            {{ customReturn >= 0 ? '+' : '' }}{{ customReturn.toFixed(2) }}%
          </span>
        </div>
      </div>
      <div *ngIf="isLoadingCustom" class="loading-overlay">
        <span>Calcolo backtest con nuovi parametri...</span>
      </div>
      <div *ngIf="hasData; else noData"
           echarts
           [options]="chartOptions"
           [autoResize]="true"
           class="equity-chart">
      </div>
      <ng-template #noData>
        <div class="no-data">
          <span>In attesa dei dati del backtest...</span>
        </div>
      </ng-template>
    </div>
  `,
  styles: [`
    .chart-wrapper { position: relative; }
    .equity-chart { height: 540px; width: 100%; }
    .period-bar {
      display: flex; align-items: center; gap: 4px; margin-bottom: 8px;
    }
    .period-bar .period-label {
      font-size: 11px; color: var(--color-text-muted); margin-right: 8px;
    }
    .period-bar button {
      padding: 4px 10px; border: 1px solid var(--color-border);
      border-radius: var(--radius-sm, 6px); background: transparent;
      color: var(--color-text-secondary); font-size: 11px;
      cursor: pointer; transition: all 0.2s cubic-bezier(0.16, 1, 0.3, 1);
      font-family: var(--font-mono, monospace);
    }
    .period-bar button:hover {
      background: var(--color-border);
    }
    .period-bar button.active {
      background: var(--color-accent); color: #ffffff;
      border-color: var(--color-accent);
    }
    .horizon-bar {
      display: flex; gap: 4px; margin-bottom: 12px;
    }
    .horizon-bar button {
      padding: 5px 14px; border: 1px solid var(--color-border);
      background: var(--color-surface); color: var(--color-text-muted); font-size: 11px;
      font-weight: 600; border-radius: 6px; cursor: pointer;
      transition: all 0.2s cubic-bezier(0.16, 1, 0.3, 1);
      font-family: var(--font-mono, monospace);
    }
    .horizon-bar button:hover {
      background: var(--color-border-subtle); color: var(--color-text-secondary);
    }
    .horizon-bar button.active {
      background: var(--color-accent); color: #ffffff; border-color: var(--color-accent);
    }
    .returns-box {
      position: absolute; top: -52px; right: 0px; z-index: 5;
      background: var(--color-surface, rgba(35,38,53,0.95)); backdrop-filter: blur(8px);
      border: 1px solid var(--color-border); border-radius: 8px;
      padding: 6px 12px; display: flex; flex-direction: column; gap: 3px;
      box-shadow: 0 2px 8px rgba(0,0,0,0.3);
    }
    .ret-row {
      display: flex; align-items: center; gap: 6px; font-size: 11px;
      font-family: var(--font-mono, 'JetBrains Mono', monospace);
    }
    .ret-dot {
      width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0;
    }
    .ret-label {
      color: var(--color-text-muted); font-weight: 500; min-width: 68px;
    }
    .ret-val {
      font-weight: 700; font-size: 12px;
    }
    .ret-val.positive { color: #10b981; }
    .ret-val.negative { color: #ef4444; }
    .loading-overlay {
      position: absolute; top: 48px; left: 0; right: 0; bottom: 0;
      background: var(--color-surface, rgba(35,38,53,0.88));
      display: flex; align-items: center; justify-content: center;
      color: var(--color-warning); font-size: 13px; z-index: 10;
      border-radius: 10px; backdrop-filter: blur(4px);
    }
    .no-data {
      height: 540px; display: flex; align-items: center;
      justify-content: center; color: var(--color-text-muted); font-size: 13px;
    }
    .crisis-timeline {
      display: flex; align-items: center; gap: 8px;
      margin-top: 4px; padding: 0 4%;
    }
    .crisis-timeline-label {
      font-size: 9px; font-weight: 600; text-transform: uppercase;
      letter-spacing: 0.5px; color: var(--color-text-muted);
      white-space: nowrap;
    }
    .crisis-bar {
      flex: 1; display: flex; height: 6px; border-radius: 3px;
      overflow: hidden; background: var(--color-border-subtle);
    }
    .crisis-seg {
      height: 100%;
      transition: background 0.3s;
    }
    .crisis-seg.active {
      background: rgba(239, 68, 68, 0.55);
    }
  `]
})
export class EquityChartComponent implements OnChanges {
  private themeService = inject(ThemeService);

  @Input() defaultBacktest: BacktestResponse | null = null;
  @Input() customBacktest: BacktestResponse | null = null;
  @Input() isLoadingCustom = false;
  @Output() periodChanged = new EventEmitter<string>();

  periods = [
    { key: '2026', label: 'YTD 2026', startDate: '2026-01-02' },
    { key: '2023', label: 'Dal 2023', startDate: '2023-06-01' },
    { key: '2019', label: 'Dal 2019', startDate: '2019-01-01' },
    { key: '2006', label: 'Dal 2006', startDate: '2006-01-01' },
  ];
  selectedPeriod = '2026';

  chartOptions: EChartsOption = {};
  hasData = false;
  selectedHorizon: HorizonKey = 'MAX';

  algoReturn = 0;
  spyReturn = 0;
  customReturn = 0;
  hasCustom = false;
  crisisSegments: { isCrisis: boolean; widthPct: number }[] = [];

  horizons: { key: HorizonKey; label: string; weeks: number }[] = [
    { key: '1M',  label: '1M',  weeks: 4 },
    { key: '3M',  label: '3M',  weeks: 13 },
    { key: '6M',  label: '6M',  weeks: 26 },
    { key: '1A',  label: '1A',  weeks: 52 },
    { key: 'MAX', label: 'MAX', weeks: 9999 },
  ];

  constructor() {
    effect(() => {
      this.themeService.isDark();
      if (this.hasData) this.buildChart();
    });
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (this.defaultBacktest && this.defaultBacktest.series.length > 0) {
      this.hasData = true;
      this.buildChart();
    }
  }

  setPeriod(key: string, startDate: string): void {
    this.selectedPeriod = key;
    this.periodChanged.emit(startDate);
  }

  setHorizon(key: HorizonKey): void {
    this.selectedHorizon = key;
    this.buildChart();
  }

  private filterByHorizon<T extends { date: string }>(series: T[]): T[] {
    const h = this.horizons.find(x => x.key === this.selectedHorizon);
    if (!h || h.weeks >= 9999 || series.length <= h.weeks) return series;
    return series.slice(-h.weeks);
  }

  private buildChart(): void {
    const allDefault = this.defaultBacktest?.series ?? [];
    const allCustom  = this.customBacktest?.series  ?? [];
    const allSpy     = this.defaultBacktest?.spy_series ?? [];

    const defaultSeries = this.filterByHorizon(allDefault);
    const customSeries  = this.filterByHorizon(allCustom);
    const spySeries     = this.filterByHorizon(allSpy);

    // Rebase series to start at 1.0 for the visible window
    const rebaseVal = (series: { portfolio_value?: number; value?: number }[], key: 'portfolio_value' | 'value'): number[] => {
      if (series.length === 0) return [];
      const first = (series[0] as any)[key] || 1;
      return series.map(p => ((p as any)[key] || 1) / first);
    };

    // For MAX view, use raw values from 1.0 baseline (no rebasing)
    // For sub-periods, rebase from start of visible window
    let defValues: number[];
    let spyValues: number[];
    let custValues: number[];

    if (this.selectedHorizon === 'MAX') {
      defValues = defaultSeries.map(p => (p as any).portfolio_value || 1);
      spyValues = spySeries.map(p => (p as any).value || 1);
      custValues = customSeries.length > 0
        ? customSeries.map(p => (p as any).portfolio_value || 1) : [];
    } else {
      defValues = rebaseVal(defaultSeries, 'portfolio_value');
      spyValues = rebaseVal(spySeries, 'value');
      custValues = customSeries.length > 0 ? rebaseVal(customSeries, 'portfolio_value') : [];
    }

    // Compute returns for the returns box matching the VISIBLE period
    this.algoReturn = defValues.length > 0 ? (defValues[defValues.length - 1] - 1) * 100 : 0;
    this.spyReturn = spyValues.length > 0 ? (spyValues[spyValues.length - 1] - 1) * 100 : 0;
    this.hasCustom = custValues.length > 0;
    this.customReturn = custValues.length > 0 ? (custValues[custValues.length - 1] - 1) * 100 : 0;

    // Dynamic Y-axis: compute min/max from all visible data
    const allValues = [...defValues, ...spyValues, ...custValues].filter(v => !isNaN(v));
    const dataMin = Math.min(...allValues);
    const dataMax = Math.max(...allValues);
    const range = dataMax - dataMin || 0.01;
    const padding = range * 0.15;
    const yMin = dataMin - padding;
    const yMax = dataMax + padding;

    // Crisis state areas
    const markAreas: [object, object][] = [];
    let start: string | null = null;
    for (const p of defaultSeries) {
      if (p.is_crisis && !start) start = p.date;
      if (!p.is_crisis && start) {
        markAreas.push([{ xAxis: start }, { xAxis: p.date }]);
        start = null;
      }
    }
    if (start) {
      markAreas.push([{ xAxis: start },
                      { xAxis: defaultSeries.at(-1)?.date ?? start }]);
    }

    // Crisis timeline segments
    if (defaultSeries.length > 0) {
      const segments: { isCrisis: boolean; widthPct: number }[] = [];
      let currentCrisis = defaultSeries[0].is_crisis;
      let count = 1;
      for (let i = 1; i < defaultSeries.length; i++) {
        if (defaultSeries[i].is_crisis === currentCrisis) {
          count++;
        } else {
          segments.push({ isCrisis: currentCrisis, widthPct: (count / defaultSeries.length) * 100 });
          currentCrisis = defaultSeries[i].is_crisis;
          count = 1;
        }
      }
      segments.push({ isCrisis: currentCrisis, widthPct: (count / defaultSeries.length) * 100 });
      this.crisisSegments = segments;
    }

    // Latest value for endpoint marker
    const lastDefVal = defValues.length > 0 ? defValues[defValues.length - 1] : null;
    const lastPctStr = lastDefVal !== null ? ((lastDefVal - 1) * 100).toFixed(2) + '%' : '';
    const c = getChartColors(this.themeService.isDark());

    this.chartOptions = {
      backgroundColor: 'transparent',
      animation: true,
      animationDuration: 600,
      tooltip: {
        trigger: 'axis',
        backgroundColor: c.tooltipBg,
        borderColor: c.tooltipBorder,
        borderWidth: 1,
        borderRadius: 10,
        padding: [12, 16],
        textStyle: { color: c.tooltipText, fontSize: 12, fontFamily: 'Inter, sans-serif' },
        formatter: (params: any) => {
          const date = params[0]?.axisValue ?? '';
          let html = `<div style="font-weight:600;margin-bottom:6px;color:${c.tooltipText}">${date}</div>`;
          for (const p of params) {
            const val = ((Number(p.value) - 1) * 100).toFixed(2);
            const sign = Number(p.value) >= 1 ? '+' : '';
            html += `<div style="color:${p.color};margin:2px 0;font-weight:500">
              ${p.seriesName}: ${sign}${val}%
            </div>`;
          }
          return html;
        }
      },
      legend: {
        bottom: 4,
        textStyle: { color: c.textSecondary, fontSize: 12, fontFamily: 'Inter, sans-serif' },
        itemGap: 20,
        data: ['Sistema (parametri tesi)',
               ...(custValues.length > 0 ? ['Sistema (parametri correnti)'] : []),
               'SPY Buy & Hold']
      },
      grid: { left: '4%', right: '4%', top: '6%', bottom: '13%', containLabel: true },
      xAxis: {
        type: 'category',
        data: defaultSeries.map(p => p.date),
        axisLine: { lineStyle: { color: c.axisLine } },
        axisLabel: { color: c.axisLabel, fontSize: 10, rotate: 30 },
        axisTick: { show: false },
      },
      yAxis: {
        type: 'value',
        min: yMin,
        max: yMax,
        axisLine: { show: false },
        axisLabel: {
          color: c.axisLabel, fontSize: 11,
          formatter: (v: number) => {
            const pct = (v - 1) * 100;
            return (pct >= 0 ? '+' : '') + pct.toFixed(1) + '%';
          }
        },
        splitLine: { lineStyle: { color: c.splitLine, type: 'dashed' } },
      },
      series: [
        {
          name: 'SPY Buy & Hold',
          type: 'line',
          data: spyValues,
          lineStyle: { color: '#f97316', width: 2, type: 'dashed' },
          itemStyle: { color: '#f97316' },
          symbol: 'none',
          smooth: 0.3,
        },
        {
          name: 'Sistema (parametri tesi)',
          type: 'line',
          data: defValues,
          lineStyle: { color: '#059669', width: 2.5 },
          itemStyle: { color: '#059669' },
          symbol: 'none',
          smooth: 0.3,
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: 'rgba(5,150,105,0.12)' },
              { offset: 1, color: 'rgba(5,150,105,0.0)' }
            ])
          },
          markArea: markAreas.length > 0 ? {
            silent: true,
            itemStyle: { color: 'rgba(239, 68, 68, 0.08)' },
            data: markAreas,
          } : undefined,
        },
        ...(custValues.length > 0 ? [{
          name: 'Sistema (parametri correnti)',
          type: 'line' as const,
          data: custValues,
          lineStyle: { color: '#3b82f6', width: 2, type: 'dotted' as const },
          itemStyle: { color: '#3b82f6' },
          symbol: 'none',
          smooth: 0.3,
        }] : []),
      ],
    };
  }
}

```

---


### `frontend/src/app/shared/components/etf-glossary/etf-glossary.component.ts`

```typescript
import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';

interface EtfInfo {
  ticker: string;
  name: string;
  description: string;
  holdings: string;
}

@Component({
  selector: 'app-etf-glossary',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="glossary-grid">
      <div *ngFor="let etf of etfs"
           class="etf-cell"
           (mouseenter)="hoveredEtf = etf"
           (mouseleave)="hoveredEtf = null">
        <span class="etf-ticker">{{ etf.ticker }}</span>
        <div class="etf-tooltip" *ngIf="hoveredEtf === etf">
          <div class="tooltip-title">{{ etf.ticker }} — {{ etf.name }}</div>
          <div class="tooltip-desc">{{ etf.description }}</div>
          <div class="tooltip-holdings">
            <span class="holdings-label">Top holdings:</span> {{ etf.holdings }}
          </div>
        </div>
      </div>
    </div>
  `,
  styles: [`
    .glossary-grid {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 4px;
    }
    .etf-cell {
      position: relative;
      text-align: center;
      padding: 6px 4px;
      border-radius: 4px;
      cursor: default;
      transition: background 0.15s;
    }
    .etf-cell:hover {
      background: var(--color-accent-light);
    }
    .etf-ticker {
      font-family: var(--font-numbers, monospace);
      font-size: 11px;
      font-weight: 700;
      color: var(--color-text-primary);
      letter-spacing: 0.3px;
    }
    .etf-tooltip {
      position: absolute;
      bottom: calc(100% + 6px);
      left: 50%;
      transform: translateX(-50%);
      z-index: 1000;
      width: 280px;
      background: var(--color-surface);
      border: 1px solid var(--color-border);
      border-radius: 8px;
      box-shadow: 0 8px 24px rgba(0,0,0,0.3);
      padding: 10px 12px;
      text-align: left;
      animation: fadeUp 0.15s ease;
    }
    .tooltip-title {
      font-size: 12px;
      font-weight: 700;
      color: var(--color-text-primary);
      margin-bottom: 4px;
    }
    .tooltip-desc {
      font-size: 11px;
      color: var(--color-text-secondary);
      line-height: 1.5;
      margin-bottom: 6px;
    }
    .tooltip-holdings {
      font-size: 10.5px;
      color: var(--color-text-muted);
      line-height: 1.4;
    }
    .holdings-label {
      font-weight: 600;
      color: var(--color-text-secondary);
    }

    @keyframes fadeUp {
      from { opacity: 0; transform: translateX(-50%) translateY(4px); }
      to { opacity: 1; transform: translateX(-50%) translateY(0); }
    }
  `]
})
export class EtfGlossaryComponent {
  hoveredEtf: EtfInfo | null = null;

  readonly etfs: EtfInfo[] = [
    { ticker: 'SPY', name: 'S&P 500', description: 'Replica l\'indice S&P 500 (500 large cap USA)', holdings: 'Apple, Microsoft, Nvidia, Amazon, Meta' },
    { ticker: 'QQQ', name: 'Nasdaq 100', description: 'Replica il Nasdaq-100 (tech-heavy large cap)', holdings: 'Apple, Microsoft, Nvidia, Broadcom, Meta' },
    { ticker: 'IWM', name: 'Russell 2000', description: 'Small cap USA (2000 aziende a piccola capitalizzazione)', holdings: 'Super Micro, Carvana, Sprouts Farmers' },
    { ticker: 'MDY', name: 'S&P MidCap 400', description: 'Mid cap USA (aziende di media capitalizzazione)', holdings: 'Williams-Sonoma, Carlisle, Deckers' },
    { ticker: 'DIA', name: 'Dow Jones 30', description: 'Replica il Dow Jones Industrial Average (30 blue chip)', holdings: 'UnitedHealth, Goldman Sachs, Microsoft' },
    { ticker: 'EFA', name: 'MSCI EAFE', description: 'Mercati sviluppati ex-USA (Europa, Giappone, Australia)', holdings: 'Nestlé, ASML, Novo Nordisk, Toyota' },
    { ticker: 'EEM', name: 'MSCI Emerging', description: 'Mercati emergenti (Cina, India, Brasile, Taiwan)', holdings: 'TSMC, Tencent, Samsung, Alibaba' },
    { ticker: 'XLB', name: 'Materials', description: 'Settore materie prime e materiali USA', holdings: 'Linde, Sherwin-Williams, Air Products' },
    { ticker: 'XLE', name: 'Energy', description: 'Settore energetico USA (petrolio & gas)', holdings: 'ExxonMobil, Chevron, ConocoPhillips' },
    { ticker: 'XLF', name: 'Financials', description: 'Settore finanziario USA (banche, assicurazioni)', holdings: 'Berkshire Hathaway, JPMorgan, Visa' },
    { ticker: 'XLI', name: 'Industrials', description: 'Settore industriale USA (manifattura, difesa)', holdings: 'GE Aerospace, Caterpillar, RTX' },
    { ticker: 'XLK', name: 'Technology', description: 'Settore tecnologico USA', holdings: 'Apple, Microsoft, Nvidia, Broadcom' },
    { ticker: 'XLP', name: 'Consumer Staples', description: 'Beni di consumo essenziali (difensivo)', holdings: 'Procter & Gamble, Costco, Walmart' },
    { ticker: 'XLU', name: 'Utilities', description: 'Settore utilities USA (elettricità, gas, acqua)', holdings: 'NextEra Energy, Southern Co, Duke Energy' },
    { ticker: 'XLV', name: 'Health Care', description: 'Settore sanitario USA (pharma, biotech, ospedali)', holdings: 'UnitedHealth, Eli Lilly, Johnson & Johnson' },
    { ticker: 'XLY', name: 'Consumer Discr.', description: 'Beni di consumo discrezionali (ciclico)', holdings: 'Amazon, Tesla, Home Depot, McDonald\'s' },
    { ticker: 'IYR', name: 'US Real Estate', description: 'Real estate USA (REIT immobiliari)', holdings: 'Prologis, American Tower, Equinix' },
    { ticker: 'VNQ', name: 'Vanguard REIT', description: 'Ampio indice REIT USA (immobiliare diversificato)', holdings: 'Prologis, American Tower, Welltower' },
    { ticker: 'SOXX', name: 'Semiconductors', description: 'ETF semiconduttori (chip & equipment)', holdings: 'Nvidia, Broadcom, AMD, Intel, TSMC' },
    { ticker: 'TLT', name: 'Treasury 20Y+', description: 'Treasury USA a lungo termine (20+ anni)', holdings: 'US Treasury Bonds 20-30Y' },
    { ticker: 'IEF', name: 'Treasury 7-10Y', description: 'Treasury USA a medio termine (7-10 anni)', holdings: 'US Treasury Notes 7-10Y' },
    { ticker: 'SHY', name: 'Treasury 1-3Y', description: 'Treasury USA a breve termine (1-3 anni)', holdings: 'US Treasury Notes 1-3Y' },
    { ticker: 'LQD', name: 'Investment Grade', description: 'Obbligazioni corporate investment grade USD', holdings: 'Bond corporate AAA-BBB (diversificato)' },
    { ticker: 'GLD', name: 'Gold', description: 'Oro fisico (replica il prezzo spot dell\'oro)', holdings: 'Lingotti d\'oro in custodia HSBC Londra' },
    { ticker: 'SLV', name: 'Silver', description: 'Argento fisico (replica il prezzo spot)', holdings: 'Lingotti d\'argento in custodia JPMorgan' },
    { ticker: 'UUP', name: 'US Dollar Index', description: 'Long dollaro USA vs paniere valute (EUR, JPY, GBP)', holdings: 'Futures su Dollar Index ICE' },
    { ticker: 'SH', name: 'Short S&P 500', description: 'Inverso giornaliero -1x dell\'S&P 500 (hedge/crisis)', holdings: 'Swap su S&P 500 (posizione corta)' },
    { ticker: 'PSQ', name: 'Short Nasdaq', description: 'Inverso giornaliero -1x del Nasdaq-100', holdings: 'Swap su Nasdaq-100 (posizione corta)' },
    { ticker: 'RWM', name: 'Short Russell', description: 'Inverso giornaliero -1x del Russell 2000', holdings: 'Swap su Russell 2000 (posizione corta)' },
    { ticker: 'VIXY', name: 'VIX Short-Term', description: 'Futures VIX a breve termine (volatilità/protezione)', holdings: 'Futures VIX front-month CBOE' },
  ];
}

```

---


### `frontend/src/app/shared/components/etf-performance/etf-performance.component.ts`

```typescript
import {
  Component, Input, OnChanges
} from '@angular/core';
import { CommonModule } from '@angular/common';
import {
  EtfPerformanceResponse, EtfPerformanceItem
} from '../../../core/models/analytics.model';

@Component({
  selector: 'app-etf-performance',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="etf-perf-wrapper" *ngIf="data && data.etfs.length > 0; else noData">
      <div class="table-scroll">
        <table class="etf-table">
          <thead>
            <tr>
              <th class="sortable" (click)="sortBy('ticker')">
                Ticker {{ getSortIcon('ticker') }}
              </th>
              <th class="sortable num" (click)="sortBy('algo_return')">
                Algo Return (%) {{ getSortIcon('algo_return') }}
              </th>
              <th class="sortable num" (click)="sortBy('bh_return')">
                B&amp;H Return (%) {{ getSortIcon('bh_return') }}
              </th>
              <th class="sortable num" (click)="sortBy('alpha')">
                Alpha (%) {{ getSortIcon('alpha') }}
              </th>
              <th class="sortable num" (click)="sortBy('n_trades')">
                N. Trade {{ getSortIcon('n_trades') }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr *ngFor="let e of sortedEtfs">
              <td class="ticker-cell">{{ e.ticker }}</td>
              <td class="num">{{ (e.algo_return * 100).toFixed(2) }}%</td>
              <td class="num">{{ (e.bh_return * 100).toFixed(2) }}%</td>
              <td class="num"
                  [class.positive]="e.alpha > 0"
                  [class.negative]="e.alpha < 0">
                {{ e.alpha >= 0 ? '+' : '' }}{{ (e.alpha * 100).toFixed(2) }}%
              </td>
              <td class="num">{{ e.n_trades }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="perf-note" *ngIf="data">
        Periodo: {{ data.start_date }} → {{ data.end_date }}
      </div>
    </div>
    <ng-template #noData>
      <div class="no-data">Nessun dato ETF disponibile.</div>
    </ng-template>
  `,
  styles: [`
    .etf-perf-wrapper { font-size: 13px; }
    .table-scroll { overflow-x: auto; max-height: 460px; overflow-y: auto; }
    .table-scroll::-webkit-scrollbar { width: 4px; height: 4px; }
    .table-scroll::-webkit-scrollbar-thumb { background: rgba(148,163,184,0.3); border-radius: 4px; }

    .etf-table { width: 100%; border-collapse: collapse; font-size: 12px; }

    .etf-table th {
      padding: 8px 10px; text-align: left; font-size: 10px;
      text-transform: uppercase; letter-spacing: 0.5px;
      color: var(--color-text-muted); font-weight: 600;
      border-bottom: 2px solid var(--color-border);
      white-space: nowrap; position: sticky; top: 0;
      background: var(--color-surface); z-index: 1;
    }
    .etf-table th.sortable { cursor: pointer; user-select: none; }
    .etf-table th.sortable:hover { color: var(--color-text-primary); }

    .etf-table td {
      padding: 7px 10px; border-bottom: 1px solid var(--color-border-subtle);
      white-space: nowrap;
    }
    .etf-table tr:hover td { background: rgba(59,130,246,0.04); }

    .ticker-cell { font-weight: 700; color: var(--color-text-primary); }

    .num {
      text-align: right; font-variant-numeric: tabular-nums;
      font-family: var(--font-numbers, monospace);
    }
    .positive { color: #10b981; font-weight: 600; }
    .negative { color: #ef4444; font-weight: 600; }

    .perf-note {
      font-size: 11px; color: var(--color-text-muted);
      margin-top: 10px; text-align: right;
    }

    .no-data {
      text-align: center; padding: 40px;
      color: var(--color-text-muted); font-size: 14px;
    }
  `]
})
export class EtfPerformanceComponent implements OnChanges {
  @Input() data: EtfPerformanceResponse | null = null;

  sortedEtfs: EtfPerformanceItem[] = [];
  sortKey: 'ticker' | 'algo_return' | 'bh_return' | 'alpha' | 'n_trades' = 'alpha';
  sortDir: 'asc' | 'desc' = 'desc';

  ngOnChanges(): void {
    this.sortData();
  }

  sortBy(key: string): void {
    if (this.sortKey === key) {
      this.sortDir = this.sortDir === 'asc' ? 'desc' : 'asc';
    } else {
      this.sortKey = key as typeof this.sortKey;
      this.sortDir = 'desc';
    }
    this.sortData();
  }

  getSortIcon(key: string): string {
    if (this.sortKey !== key) return '';
    return this.sortDir === 'asc' ? '▲' : '▼';
  }

  private sortData(): void {
    if (!this.data?.etfs) { this.sortedEtfs = []; return; }
    this.sortedEtfs = [...this.data.etfs].sort((a, b) => {
      const av = (a as any)[this.sortKey];
      const bv = (b as any)[this.sortKey];
      if (typeof av === 'string') {
        return this.sortDir === 'asc'
          ? av.localeCompare(bv) : bv.localeCompare(av);
      }
      return this.sortDir === 'asc' ? (av > bv ? 1 : -1) : (av < bv ? 1 : -1);
    });
  }
}

```

---


### `frontend/src/app/shared/components/info-tooltip/info-tooltip.component.ts`

```typescript
import { Component, Input, ElementRef } from '@angular/core';
import { CommonModule } from '@angular/common';

@Component({
  selector: 'app-info-tooltip',
  standalone: true,
  imports: [CommonModule],
  template: `
    <span class="info-icon"
          (mouseenter)="isOpen = true"
          (mouseleave)="isOpen = false">i</span>
    <div class="info-popup" *ngIf="isOpen"
         (mouseenter)="isOpen = true"
         (mouseleave)="isOpen = false">
      <div class="info-popup-header">
        <span class="info-popup-title">{{ title }}</span>
      </div>
      <div class="info-popup-body" [innerHTML]="text"></div>
    </div>
  `,
  styles: [`
    :host {
      position: relative;
      display: inline-flex;
      align-items: center;
      margin-left: 8px;
    }

    .info-icon {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 16px; height: 16px;
      font-size: 10px;
      font-weight: 600;
      font-style: italic;
      font-family: 'Georgia', serif;
      color: #0891b2;
      cursor: help;
      border-radius: 50%;
      border: 1.5px solid #0891b2;
      background: transparent;
      transition: all 0.2s ease;
      user-select: none;
      opacity: 0.7;
      line-height: 1;
    }
    .info-icon:hover {
      opacity: 1;
      background: rgba(8, 145, 178, 0.1);
      transform: scale(1.1);
    }

    .info-popup {
      position: absolute;
      top: calc(100% + 8px);
      left: -8px;
      z-index: 1000;
      width: 340px;
      background: var(--color-surface);
      border: 1px solid var(--color-border);
      border-radius: 10px;
      box-shadow: 0 8px 30px rgba(0,0,0,0.3), 0 2px 8px rgba(0,0,0,0.2);
      animation: fadeIn 0.15s ease;
    }

    .info-popup-header {
      padding: 10px 14px 8px;
      border-bottom: 1px solid var(--color-border-subtle);
    }
    .info-popup-title {
      font-size: 12px;
      font-weight: 700;
      color: var(--color-text-primary);
      text-transform: uppercase;
      letter-spacing: 0.5px;
    }

    .info-popup-body {
      padding: 10px 14px 14px;
      font-size: 12.5px;
      line-height: 1.6;
      color: var(--color-text-secondary);
    }

    @keyframes fadeIn {
      from { opacity: 0; transform: translateY(-4px); }
      to { opacity: 1; transform: translateY(0); }
    }
  `]
})
export class InfoTooltipComponent {
  @Input() text = '';
  @Input() title = 'Info';
  isOpen = false;
}

```

---


### `frontend/src/app/shared/components/operational-status/operational-status.component.ts`

```typescript
import { Component, Input } from '@angular/core';
import { CommonModule } from '@angular/common';
import { OperationalStatus } from '../../../core/models/analytics.model';

@Component({
  selector: 'app-operational-status',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="op-status" *ngIf="data && data.last_friday">
      <span class="regime-pill" [class.crisis]="data.is_crisis"
            [class.growth]="data.regime_id === 0"
            [class.moderate]="data.regime_id === 1"
            [class.consolidation]="data.regime_id === 2"
            [class.stress]="data.regime_id === 3">
        {{ data.regime_name }}
      </span>
      <span class="op-item">
        <span class="op-num">{{ data.n_active_trades }}</span> trade
      </span>
      <span class="op-sep">·</span>
      <span class="op-item">
        Decay <span class="op-num">{{ data.decay_value.toFixed(3) }}</span>
      </span>
      <span class="op-sep">·</span>
      <span class="op-item op-date">
        {{ data.last_friday }}
      </span>
    </div>
  `,
  styles: [`
    .op-status {
      display: flex;
      align-items: center;
      gap: 10px;
      font-size: 12px;
      color: var(--color-text-secondary);
      font-family: var(--font-numbers, monospace);
      font-variant-numeric: tabular-nums;
      margin-top: 6px;
    }
    .regime-pill {
      padding: 2px 10px;
      border-radius: 12px;
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.5px;
    }
    .regime-pill.growth { background: rgba(16, 185, 129, 0.15); color: #10b981; }
    .regime-pill.moderate { background: rgba(34, 197, 94, 0.12); color: #22c55e; }
    .regime-pill.consolidation { background: rgba(245, 158, 11, 0.12); color: #f59e0b; }
    .regime-pill.stress { background: rgba(249, 115, 22, 0.12); color: #f97316; }
    .regime-pill.crisis { background: rgba(239, 68, 68, 0.15); color: #ef4444; }
    .op-num { font-weight: 700; color: var(--color-text-primary); }
    .op-sep { color: var(--color-border); }
    .op-date { color: var(--color-text-muted); font-size: 11px; }
  `]
})
export class OperationalStatusComponent {
  @Input() data: OperationalStatus | null = null;
}

```

---


### `frontend/src/app/shared/components/param-sidebar/param-sidebar.component.ts`

```typescript
import {
  Component, Input, Output, EventEmitter, OnInit
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { ReactiveFormsModule, FormBuilder, FormGroup } from '@angular/forms';
import { debounceTime, distinctUntilChanged } from 'rxjs';
import {
  BacktestParams, BacktestResponse
} from '../../../core/models/backtest.model';
import { InfoTooltipComponent } from '../info-tooltip/info-tooltip.component';

@Component({
  selector: 'app-param-sidebar',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule, InfoTooltipComponent],
  template: `
    <div class="card param-card">
      <h3>Parametri Interattivi
        <app-info-tooltip title="Parametri"
          text="Modifica i 6 parametri dell'algoritmo per esplorare scenari alternativi in tempo reale. La linea blu nell'equity curve mostra il risultato. <b>Bet Quality</b>: soglia di ammissione trade (Layer 2). <b>HRP Alpha</b>: blending HRP vs Equal Weight (Layer 4). <b>K Sigmoid / C Soglia</b>: steepness e soglia del Decay (Layer 5). <b>K Up / K Down</b>: moltiplicatori Take Profit e Stop Loss intra-settimanale. I valori default sono quelli ottimizzati nella tesi.">
        </app-info-tooltip>
      </h3>
      <p class="note">
        La linea blu punteggiata mostra l'equity con questi parametri.
      </p>

      <form [formGroup]="form">
        <div class="param-row" *ngFor="let p of paramDefs">
          <div class="param-label">
            <span>{{ p.label }}</span>
            <span class="param-value">
              {{ form.get(p.key)?.value | number:'1.2-2' }}
            </span>
          </div>
          <input type="range"
                 [formControlName]="p.key"
                 [min]="p.min" [max]="p.max" [step]="p.step"
                 class="slider">
          <div class="param-hint">{{ p.hint }}</div>
        </div>
      </form>

      <button class="reset-btn" (click)="resetParams()" type="button">
        ↺ Torna ai parametri originali
      </button>

      <div class="custom-metrics" *ngIf="customBacktest">
        <h4>Metriche (parametri correnti)</h4>
        <div class="metric-row">
          <span>CAGR</span>
          <span class="metric-value">
            {{ (customBacktest.cagr * 100).toFixed(2) }}%
            <span class="delta" *ngIf="defaultBacktest"
                  [class.positive]="customBacktest.cagr >= defaultBacktest.cagr"
                  [class.negative]="customBacktest.cagr < defaultBacktest.cagr">
              {{ customBacktest.cagr >= defaultBacktest.cagr ? '↑' : '↓' }}
              {{ getCagrDelta() }}
            </span>
          </span>
        </div>
        <div class="metric-row">
          <span>Sharpe</span>
          <span class="metric-value">
            {{ customBacktest.sharpe.toFixed(3) }}
            <span class="delta" *ngIf="defaultBacktest"
                  [class.positive]="customBacktest.sharpe >= defaultBacktest.sharpe"
                  [class.negative]="customBacktest.sharpe < defaultBacktest.sharpe">
              {{ customBacktest.sharpe >= defaultBacktest.sharpe ? '↑' : '↓' }}
              {{ getSharpeDelta() }}
            </span>
          </span>
        </div>
        <div class="metric-row">
          <span>Max DD</span>
          <span class="metric-value negative">
            {{ (customBacktest.max_drawdown * 100).toFixed(2) }}%
            <span class="delta" *ngIf="defaultBacktest"
                  [class.positive]="customBacktest.max_drawdown >= defaultBacktest.max_drawdown"
                  [class.negative]="customBacktest.max_drawdown < defaultBacktest.max_drawdown">
              {{ customBacktest.max_drawdown >= defaultBacktest.max_drawdown ? '↑' : '↓' }}
              {{ getMaxDdDelta() }}
            </span>
          </span>
        </div>
        <div class="metric-row">
          <span>Calmar</span>
          <span class="metric-value">
            {{ customBacktest.calmar.toFixed(3) }}
            <span class="delta" *ngIf="defaultBacktest"
                  [class.positive]="customBacktest.calmar >= defaultBacktest.calmar"
                  [class.negative]="customBacktest.calmar < defaultBacktest.calmar">
              {{ customBacktest.calmar >= defaultBacktest.calmar ? '↑' : '↓' }}
              {{ getCalmarDelta() }}
            </span>
          </span>
        </div>
      </div>

      <div class="loading-hint" *ngIf="isLoading">
        Calcolo in corso...
      </div>
    </div>
  `,
  styles: [`
    .param-card {
      font-size: 13px;
      background: var(--color-surface);
      border-top: 2px solid #10b981;
      border-left: none;
    }
    .note { font-size: 12px; color: var(--color-text-muted); margin-bottom: 16px; line-height: 1.4; }
    .param-row { margin-bottom: 18px; }
    .param-label {
      display: flex; justify-content: space-between;
      margin-bottom: 6px; color: var(--color-text-secondary);
    }
    .param-value { color: #10b981; font-weight: 700; font-family: var(--font-numbers, monospace); font-variant-numeric: tabular-nums; }
    .param-hint { font-size: 11px; color: var(--color-text-muted); margin-top: 4px; }
    .slider {
      width: 100%; height: 6px; accent-color: #10b981;
      cursor: pointer; border-radius: 3px;
    }
    .custom-metrics {
      margin-top: 20px;
      border-top: 1px solid var(--color-border);
      padding-top: 16px;
    }
    .custom-metrics h4 {
      font-size: 11px; color: var(--color-text-muted);
      text-transform: uppercase; margin: 0 0 12px;
      letter-spacing: 0.8px; font-weight: 600;
    }
    .metric-row {
      display: flex; justify-content: space-between;
      padding: 6px 0; font-size: 13px; color: var(--color-text-secondary);
    }
    .metric-value { font-weight: 700; color: #f59e0b; font-family: var(--font-numbers, monospace); font-variant-numeric: tabular-nums; }
    .metric-value.negative { color: #ef4444; }
    .delta {
      font-size: 11px; margin-left: 6px; font-weight: 600;
    }
    .delta.positive { color: #10b981; }
    .delta.negative { color: #ef4444; }
    .loading-hint {
      text-align: center; color: #f59e0b;
      font-size: 12px; padding: 12px; animation: pulse 1.5s infinite;
    }
    .reset-btn {
      width: 100%; margin-top: 12px; padding: 8px 16px;
      background: var(--color-border-subtle); border: 1px solid var(--color-border);
      color: var(--color-text-secondary); font-size: 12px; font-weight: 600;
      border-radius: 6px; cursor: pointer;
      font-family: var(--font-sans, 'Inter', sans-serif);
      transition: all 0.2s cubic-bezier(0.16, 1, 0.3, 1);
      text-align: center; display: block;
    }
    .reset-btn:hover {
      background: var(--color-border); color: var(--color-text-primary); border-color: var(--color-border);
    }
    @keyframes pulse {
      0%, 100% { opacity: 1; } 50% { opacity: 0.3; }
    }
  `]
})
export class ParamSidebarComponent implements OnInit {
  @Input() defaultParams!: BacktestParams;
  @Input() customBacktest: BacktestResponse | null = null;
  @Input() defaultBacktest: BacktestResponse | null = null;
  @Input() isLoading = false;
  @Output() paramsChanged = new EventEmitter<BacktestParams>();

  form!: FormGroup;

  paramDefs = [
    { key: 'bet_quality', label: 'Bet Quality', min: 0.40,
      max: 0.65, step: 0.01,
      hint: 'Soglia ammissione trade. Default: 0.50' },
    { key: 'hrp_alpha', label: 'HRP Alpha', min: 0.0,
      max: 1.0, step: 0.05,
      hint: '0=EW puro, 1=HRP puro. Default: 0.50' },
    { key: 'k_sigmoid', label: 'Sigmoid k', min: 1.0,
      max: 20.0, step: 0.5,
      hint: 'Steepness decay. Default: 10' },
    { key: 'c_soglia', label: 'Soglia Corr. C', min: 0.30,
      max: 0.70, step: 0.05,
      hint: 'Soglia correlazione. Default: 0.50' },
    { key: 'k_up', label: 'k_up (Take Profit)', min: 0.50,
      max: 3.00, step: 0.25,
      hint: 'Barriera superiore. Default: 1.25' },
    { key: 'k_down', label: 'k_down (Stop Loss)', min: 0.50,
      max: 3.00, step: 0.25,
      hint: 'Barriera inferiore. Default: 1.50' },
  ];

  constructor(private fb: FormBuilder) {}

  ngOnInit(): void {
    this.form = this.fb.group({
      bet_quality: [this.defaultParams.bet_quality],
      hrp_alpha:   [this.defaultParams.hrp_alpha],
      k_sigmoid:   [this.defaultParams.k_sigmoid],
      c_soglia:    [this.defaultParams.c_soglia],
      k_up:        [this.defaultParams.k_up],
      k_down:      [this.defaultParams.k_down],
    });

    // Emette dopo 800ms di inattività per non bombardare il backend
    this.form.valueChanges.pipe(
      debounceTime(800),
      distinctUntilChanged(
        (a, b) => JSON.stringify(a) === JSON.stringify(b)
      )
    ).subscribe(vals => this.paramsChanged.emit(vals));
  }

  resetParams(): void {
    this.form.patchValue({
      bet_quality: this.defaultParams.bet_quality,
      hrp_alpha: this.defaultParams.hrp_alpha,
      k_sigmoid: this.defaultParams.k_sigmoid,
      c_soglia: this.defaultParams.c_soglia,
      k_up: this.defaultParams.k_up,
      k_down: this.defaultParams.k_down,
    });
  }

  getSharpeDelta(): string {
    if (!this.customBacktest || !this.defaultBacktest) return '';
    const delta = this.customBacktest.sharpe - this.defaultBacktest.sharpe;
    return (delta >= 0 ? '+' : '') + delta.toFixed(3);
  }

  getCagrDelta(): string {
    if (!this.customBacktest || !this.defaultBacktest) return '';
    const delta = (this.customBacktest.cagr - this.defaultBacktest.cagr) * 100;
    return (delta >= 0 ? '+' : '') + delta.toFixed(2) + '%';
  }

  getMaxDdDelta(): string {
    if (!this.customBacktest || !this.defaultBacktest) return '';
    const delta = (this.customBacktest.max_drawdown - this.defaultBacktest.max_drawdown) * 100;
    return (delta >= 0 ? '+' : '') + delta.toFixed(2) + '%';
  }

  getCalmarDelta(): string {
    if (!this.customBacktest || !this.defaultBacktest) return '';
    const delta = this.customBacktest.calmar - this.defaultBacktest.calmar;
    return (delta >= 0 ? '+' : '') + delta.toFixed(3);
  }
}

```

---


### `frontend/src/app/shared/components/regime-stats/regime-stats.component.ts`

```typescript
import { Component, Input } from '@angular/core';
import { CommonModule } from '@angular/common';
import {
  RegimeStatsResponse, RegimeStatItem
} from '../../../core/models/analytics.model';

@Component({
  selector: 'app-regime-stats',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="regime-stats-wrapper" *ngIf="data && data.regimes.length > 0; else noData">
      <div class="regime-cards">
        <div class="regime-card" *ngFor="let r of data.regimes"
             [style.border-top-color]="getRegimeColor(r.regime_id)">
          <div class="regime-header">
            <span class="regime-badge" [style.background]="getRegimeColor(r.regime_id)">
              {{ r.regime_id }}
            </span>
            <span class="regime-name">{{ r.regime_name }}</span>
          </div>
          <div class="regime-metric">
            <span class="label">Win Rate</span>
            <div class="wr-bar-track">
              <div class="wr-bar-fill"
                   [style.width.%]="r.win_rate * 100"
                   [style.background]="getRegimeColor(r.regime_id)">
              </div>
            </div>
            <span class="value">{{ (r.win_rate * 100).toFixed(1) }}%</span>
          </div>
          <div class="regime-metric">
            <span class="label">Avg Return</span>
            <span class="value"
                  [class.positive]="r.avg_return >= 0"
                  [class.negative]="r.avg_return < 0">
              {{ r.avg_return >= 0 ? '+' : '' }}{{ (r.avg_return * 100).toFixed(2) }}%
            </span>
          </div>
          <div class="regime-metric">
            <span class="label">N. Trades</span>
            <span class="value">{{ r.total_trades }}</span>
          </div>
          <div class="regime-metric">
            <span class="label">N. Weeks</span>
            <span class="value">{{ r.n_weeks }}</span>
          </div>
        </div>
      </div>
    </div>
    <ng-template #noData>
      <div class="no-data">Nessun dato regime disponibile.</div>
    </ng-template>
  `,
  styles: [`
    .regime-stats-wrapper { font-size: 13px; }
    .regime-cards {
      display: flex; gap: 10px; flex-wrap: wrap;
    }
    .regime-card {
      flex: 1 1 140px; min-width: 130px;
      background: var(--color-surface);
      border: 1px solid var(--color-border);
      border-top: 3px solid var(--color-border);
      border-radius: 8px; padding: 12px;
    }
    .regime-header {
      display: flex; align-items: center; gap: 8px; margin-bottom: 10px;
    }
    .regime-badge {
      display: inline-flex; align-items: center; justify-content: center;
      width: 22px; height: 22px; border-radius: 50%;
      color: #fff; font-size: 11px; font-weight: 700;
    }
    .regime-name {
      font-size: 12px; font-weight: 600; color: var(--color-text-primary);
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    }
    .regime-metric {
      display: flex; align-items: center; justify-content: space-between;
      gap: 6px; padding: 3px 0; font-size: 11px;
    }
    .regime-metric .label { color: var(--color-text-muted); }
    .regime-metric .value {
      font-weight: 700; color: var(--color-text-primary);
      font-variant-numeric: tabular-nums;
      font-family: var(--font-numbers, monospace);
    }
    .positive { color: #10b981 !important; }
    .negative { color: #ef4444 !important; }

    .wr-bar-track {
      flex: 1; height: 5px; border-radius: 3px;
      background: var(--color-border-subtle); margin: 0 4px;
    }
    .wr-bar-fill {
      height: 100%; border-radius: 3px;
      transition: width 0.3s ease;
    }

    .no-data {
      text-align: center; padding: 30px;
      color: var(--color-text-muted); font-size: 14px;
    }
  `]
})
export class RegimeStatsComponent {
  @Input() data: RegimeStatsResponse | null = null;

  getRegimeColor(id: number): string {
    const colors: Record<number, string> = {
      0: '#10b981', // Growth — green
      1: '#14b8a6', // Moderate Growth — teal
      2: '#eab308', // Consolidation — yellow
      3: '#f97316', // Stress — orange
      4: '#ef4444', // Crisis — red
    };
    return colors[id] ?? '#6b7280';
  }
}

```

---


### `frontend/src/app/shared/components/signal-blotter/signal-blotter.component.ts`

```typescript
import {
  Component, Input, Output, EventEmitter, OnChanges, SimpleChanges
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { WeeklySignalResponse, RatioSignal } from '../../../core/models/analytics.model';

@Component({
  selector: 'app-signal-blotter',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="blotter-wrapper">
      <div class="blotter-header">
        <div class="friday-selector">
          <label>Venerdì:</label>
          <select (change)="onFridayChange($event)">
            <option *ngFor="let f of data?.available_fridays" [value]="f"
                    [selected]="f === data?.friday_date">
              {{ f }}
            </option>
          </select>
        </div>
        <div class="blotter-actions">
          <span class="stat active">{{ data?.n_active ?? 0 }} attivi</span>
          <span class="stat filtered">{{ data?.n_filtered ?? 0 }} filtrati</span>
          <button class="csv-btn" (click)="downloadCsv()" title="Scarica CSV segnali">⬇ CSV</button>
        </div>
      </div>

      <div class="blotter-regime" *ngIf="data"
           [class.crisis]="data.is_crisis">
        <span class="regime-dot"></span>
        {{ data.regime_name }} ({{ data.regime_id }})
      </div>

      <div class="blotter-table-wrap" *ngIf="data && data.signals.length > 0; else noSignals">
        <table class="blotter-table">
          <thead>
            <tr>
              <th>Ratio</th>
              <th>Coppia</th>
              <th>Direzione</th>
              <th>Long</th>
              <th>TFM</th>
              <th>Bet Quality</th>
              <th>Stato</th>
              <th>Resa</th>
            </tr>
          </thead>
          <tbody>
            <tr *ngFor="let s of data.signals"
                [class.active-row]="s.is_active"
                [class.filtered-row]="!s.is_active">
              <td class="ratio-id">{{ s.ratio_id }}</td>
              <td class="pair">{{ s.numerator }}/{{ s.denominator }}</td>
              <td>
                <span class="direction-badge" [class]="s.direction === 'LONG_NUM' ? 'long-num' : s.direction === 'LONG_DEN' ? 'long-den' : 'na'">
                  {{ s.direction === 'LONG_NUM' ? '▲ ' + s.numerator : s.direction === 'LONG_DEN' ? '▼ ' + s.denominator : '—' }}
                </span>
              </td>
              <td class="long-tick">{{ s.long_ticker || '—' }}</td>
              <td>
                <span class="tfm-proj"
                      *ngIf="s.tfm_projection"
                      [class.tfm-bull]="s.tfm_projection === 'BULLISH'"
                      [class.tfm-bear]="s.tfm_projection === 'BEARISH'">
                  {{ s.tfm_projection === 'BULLISH' ? '▲' : '▼' }}
                </span>
                <span *ngIf="!s.tfm_projection" class="tfm-na">—</span>
              </td>
              <td>
                <div class="bq-cell">
                  <div class="bq-bar" [style.width.%]="s.bet_quality * 100"
                       [style.background]="getBqColor(s.bet_quality)"></div>
                  <span class="bq-val">{{ (s.bet_quality * 100).toFixed(1) }}%</span>
                </div>
              </td>
              <td>
                <span class="status-badge" [class]="s.status">
                  {{ s.status === 'attivo' ? '● Attivo' : s.status === 'filtrato' ? '○ Filtrato' : s.status === 'crisis' ? '⚠ Crisis' : '— N/D' }}
                </span>
              </td>
              <td class="realized-cell">
                <span *ngIf="s.realized_return !== null && s.realized_return !== undefined"
                      [class.positive]="s.realized_return >= 0"
                      [class.negative]="s.realized_return < 0">
                  {{ s.realized_return >= 0 ? '+' : '' }}{{ (s.realized_return * 100).toFixed(2) }}%
                </span>
                <span *ngIf="s.realized_return === null || s.realized_return === undefined" class="no-data-cell">—</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <ng-template #noSignals>
        <div class="no-data">Nessun segnale disponibile per questo venerdì.</div>
      </ng-template>
    </div>
  `,
  styles: [`
    .blotter-wrapper { font-size: 13px; }
    .blotter-header {
      display: flex; justify-content: space-between; align-items: center;
      margin-bottom: 12px;
    }
    .friday-selector {
      display: flex; align-items: center; gap: 8px;
    }
    .friday-selector label {
      font-size: 12px; color: var(--color-text-muted); font-weight: 600;
    }
    .friday-selector select {
      padding: 5px 10px; border: 1px solid var(--color-border); border-radius: 6px;
      font-size: 12px; color: var(--color-text-primary); background: var(--color-surface);
      cursor: pointer; font-family: inherit;
    }
    .blotter-actions { display: flex; align-items: center; gap: 12px; }
    .stat {
      font-size: 12px; font-weight: 600; padding: 3px 10px;
      border-radius: 12px;
    }
    .stat.active { background: rgba(16,185,129,0.12); color: #10b981; }
    .stat.filtered { background: rgba(107,114,128,0.15); color: var(--color-text-muted); }

    .blotter-regime {
      display: flex; align-items: center; gap: 8px;
      font-size: 12px; color: var(--color-text-secondary); margin-bottom: 12px;
      padding: 6px 12px; border-radius: 8px;
      background: rgba(16,185,129,0.06);
    }
    .blotter-regime.crisis { background: rgba(239,68,68,0.06); color: #dc2626; }
    .regime-dot {
      width: 8px; height: 8px; border-radius: 50%; background: #10b981;
    }
    .blotter-regime.crisis .regime-dot { background: #ef4444; }

    .blotter-table-wrap { overflow-x: auto; max-height: 540px; overflow-y: auto; }
    .blotter-table-wrap::-webkit-scrollbar { width: 4px; height: 4px; }
    .blotter-table-wrap::-webkit-scrollbar-thumb { background: rgba(148,163,184,0.3); border-radius: 4px; }

    .blotter-table {
      width: 100%; border-collapse: collapse; font-size: 12px;
    }
    .blotter-table th {
      padding: 8px 6px; text-align: left; font-size: 10px;
      text-transform: uppercase; letter-spacing: 0.5px;
      color: var(--color-text-muted); font-weight: 600; border-bottom: 2px solid var(--color-border);
      white-space: nowrap; position: sticky; top: 0; background: var(--color-surface); z-index: 1;
    }
    .blotter-table td {
      padding: 7px 6px; border-bottom: 1px solid var(--color-border-subtle);
      white-space: nowrap;
    }
    .active-row td { background: rgba(16,185,129,0.04); }
    .filtered-row td { opacity: 0.6; }
    tr:hover td { background: rgba(59,130,246,0.04) !important; }

    .ratio-id { font-weight: 700; color: var(--color-text-primary); }
    .pair { color: var(--color-text-secondary); }
    .long-tick { font-weight: 600; color: var(--color-text-primary); }

    .direction-badge {
      display: inline-block; padding: 2px 8px; border-radius: 4px;
      font-size: 11px; font-weight: 600;
    }
    .long-num { background: rgba(5,150,105,0.1); color: #059669; }
    .long-den { background: rgba(239,68,68,0.1); color: #dc2626; }
    .na { background: rgba(148,163,184,0.1); color: var(--color-text-muted); }

    .bq-cell { position: relative; width: 100px; height: 20px; }
    .bq-bar {
      position: absolute; left: 0; top: 2px;
      height: 16px; border-radius: 3px; transition: width 0.3s ease;
    }
    .bq-val {
      position: relative; z-index: 1; font-size: 11px;
      font-weight: 600; line-height: 20px; padding-left: 4px;
    }

    .status-badge { font-size: 11px; font-weight: 600; }
    .status-badge.attivo { color: #059669; }
    .status-badge.filtrato { color: var(--color-text-muted); }
    .status-badge.crisis { color: #ef4444; }
    .status-badge.no_data { color: var(--color-text-muted); }

    .tfm-proj {
      display: inline-block; font-size: 13px; font-weight: 700;
      width: 24px; text-align: center;
    }
    .tfm-bull { color: #059669; }
    .tfm-bear { color: #dc2626; }
    .tfm-na { color: var(--color-text-muted); font-size: 11px; }

    .csv-btn {
      padding: 4px 10px; border-radius: var(--radius-sm, 4px);
      border: 1px solid var(--color-border); background: var(--color-surface);
      color: var(--color-text-secondary); font-size: 12px;
      cursor: pointer; transition: all 0.15s ease;
      font-family: inherit;
    }
    .csv-btn:hover {
      background: var(--color-border); color: var(--color-text-primary);
    }

    .realized-cell {
      font-variant-numeric: tabular-nums;
      font-family: var(--font-numbers, monospace);
      font-size: 11px; font-weight: 600;
    }
    .realized-cell .positive { color: #10b981; }
    .realized-cell .negative { color: #ef4444; }
    .no-data-cell { color: var(--color-text-muted); }

    .no-data {
      text-align: center; padding: 40px; color: var(--color-text-muted); font-size: 14px;
    }
  `]
})
export class SignalBlotterComponent implements OnChanges {
  @Input() data: WeeklySignalResponse | null = null;
  @Output() fridayChanged = new EventEmitter<string>();

  ngOnChanges(changes: SimpleChanges): void {}

  onFridayChange(event: Event): void {
    const target = event.target as HTMLSelectElement;
    this.fridayChanged.emit(target.value);
  }

  getBqColor(bq: number): string {
    if (bq >= 0.65) return 'rgba(5,150,105,0.35)';
    if (bq >= 0.55) return 'rgba(5,150,105,0.2)';
    if (bq >= 0.50) return 'rgba(245,158,11,0.2)';
    return 'rgba(148,163,184,0.15)';
  }

  downloadCsv(): void {
    if (!this.data?.friday_date) return;
    const url = `http://localhost:8000/api/signals/weekly/csv?friday=${this.data.friday_date}`;
    window.open(url, '_blank');
  }
}

```

---


### `frontend/src/app/shared/components/toast-container/toast-container.component.ts`

```typescript
import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ToastService } from '../../../core/services/toast.service';

@Component({
  selector: 'app-toast-container',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="toast-container">
      @for (toast of toastService.toasts(); track toast.id) {
        <div class="toast" [class]="'toast-' + toast.type" (click)="toastService.dismiss(toast.id)">
          <span class="toast-icon">
            {{ toast.type === 'success' ? '✓' : toast.type === 'warning' ? '⚠' : toast.type === 'error' ? '✕' : 'ℹ' }}
          </span>
          <span class="toast-msg">{{ toast.message }}</span>
        </div>
      }
    </div>
  `,
  styles: [`
    .toast-container {
      position: fixed;
      bottom: 24px;
      right: 24px;
      z-index: 9999;
      display: flex;
      flex-direction: column;
      gap: 8px;
      max-width: 380px;
    }

    .toast {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 12px 16px;
      border-radius: 8px;
      background: var(--color-surface);
      border: 1px solid var(--color-border);
      box-shadow: 0 4px 20px rgba(0,0,0,0.12);
      cursor: pointer;
      animation: slideIn 0.3s cubic-bezier(0.16, 1, 0.3, 1);
      font-size: 13px;
      color: var(--color-text-primary);
      transition: opacity 0.2s, transform 0.2s;
    }
    .toast:hover {
      transform: translateX(-4px);
    }

    .toast-icon {
      display: flex;
      align-items: center;
      justify-content: center;
      width: 22px; height: 22px;
      border-radius: 50%;
      font-size: 11px;
      font-weight: 700;
      flex-shrink: 0;
    }

    .toast-info .toast-icon { background: rgba(8, 145, 178, 0.12); color: #0891b2; }
    .toast-success .toast-icon { background: rgba(5, 150, 105, 0.12); color: #059669; }
    .toast-warning .toast-icon { background: rgba(217, 119, 6, 0.12); color: #d97706; }
    .toast-error .toast-icon { background: rgba(220, 38, 38, 0.12); color: #dc2626; }

    .toast-msg {
      flex: 1;
      line-height: 1.4;
    }

    @keyframes slideIn {
      from { opacity: 0; transform: translateX(30px); }
      to { opacity: 1; transform: translateX(0); }
    }
  `]
})
export class ToastContainerComponent {
  constructor(public toastService: ToastService) {}
}

```

---


### `frontend/src/app/shared/components/top-table/top-table.component.ts`

```typescript
import { Component, Input, Pipe, PipeTransform, OnChanges, SimpleChanges } from '@angular/core';
import { CommonModule } from '@angular/common';
import { DomSanitizer, SafeHtml } from '@angular/platform-browser';
import { MarketSnapshot, IndexSummary, AssetPrice } from '../../../core/models/market.model';

@Pipe({ name: 'sparkline', standalone: true })
export class SparklinePipe implements PipeTransform {
  constructor(private sanitizer: DomSanitizer) {}

  transform(item: IndexSummary | AssetPrice | null): SafeHtml {
    if (!item) return '';
    const pts = [
      -(item.change_1m_pct ?? 0),
      -(item.change_1w_pct ?? 0),
      0,
      item.change_1d_pct ?? 0
    ];
    const cumulative = [0, pts[0] + pts[1], pts[0] + pts[1] + pts[2], pts[0] + pts[1] + pts[2] + pts[3]];
    const min = Math.min(...cumulative);
    const max = Math.max(...cumulative);
    const range = max - min || 1;
    const w = 48, h = 18;
    const points = cumulative.map((v, i) => {
      const x = (i / 3) * w;
      const y = h - ((v - min) / range) * h;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(' ');
    const color = cumulative[3] >= cumulative[0] ? '#059669' : '#dc2626';
    const svg = `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" style="vertical-align:middle"><polyline points="${points}" fill="none" stroke="${color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
    return this.sanitizer.bypassSecurityTrustHtml(svg);
  }
}

@Component({
  selector: 'app-top-table',
  standalone: true,
  imports: [CommonModule, SparklinePipe],
  template: `
    <div class="tables-row">

      <div class="table-block">
        <h4>Indici Principali</h4>
        <table>
          <thead>
            <tr>
              <th>Asset</th><th>Trend (1M)</th><th>Prezzo</th>
              <th>1D %</th><th>1S %</th><th>1M %</th><th>1A %</th><th>YTD %</th>
            </tr>
          </thead>
          <tbody>
            <tr *ngFor="let idx of snapshot?.indices">
              <td class="ticker">{{ idx.name }}</td>
              <td class="sparkline-cell" [innerHTML]="idx | sparkline"></td>
              <td class="price">{{ idx.last_price | number:'1.2-2' }}</td>
              <td [class]="idx.change_1d_pct >= 0 ? 'pos' : 'neg'">
                {{ idx.change_1d_pct >= 0 ? '+' : '' }}{{ idx.change_1d_pct | number:'1.2-2' }}%
              </td>
              <td [class]="idx.change_1w_pct >= 0 ? 'pos' : 'neg'">
                {{ idx.change_1w_pct >= 0 ? '+' : '' }}{{ idx.change_1w_pct | number:'1.2-2' }}%
              </td>
              <td [class]="idx.change_1m_pct >= 0 ? 'pos' : 'neg'">
                {{ idx.change_1m_pct >= 0 ? '+' : '' }}{{ idx.change_1m_pct | number:'1.2-2' }}%
              </td>
              <td [class]="idx.change_1y_pct >= 0 ? 'pos' : 'neg'">
                {{ idx.change_1y_pct >= 0 ? '+' : '' }}{{ idx.change_1y_pct | number:'1.2-2' }}%
              </td>
              <td [class]="idx.change_ytd_pct >= 0 ? 'pos' : 'neg'">
                {{ idx.change_ytd_pct >= 0 ? '+' : '' }}{{ idx.change_ytd_pct | number:'1.2-2' }}%
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="table-block scrollable">
        <h4>Universo ETF ({{ snapshot?.assets?.length ?? 0 }})</h4>
        <table>
          <thead>
            <tr>
              <th>Ticker</th><th>Trend (1M)</th><th>Prezzo</th>
              <th>1D %</th><th>1S %</th><th>1M %</th><th>1A %</th><th>YTD %</th>
            </tr>
          </thead>
          <tbody>
            <tr *ngFor="let a of snapshot?.assets">
              <td class="ticker">{{ a.ticker }}</td>
              <td class="sparkline-cell" [innerHTML]="a | sparkline"></td>
              <td class="price" [class.flash-up]="flashMap[a.ticker] === 'up'" [class.flash-down]="flashMap[a.ticker] === 'down'">{{ a.last_price | number:'1.2-2' }}</td>
              <td [class]="a.change_1d_pct >= 0 ? 'pos' : 'neg'">
                {{ a.change_1d_pct >= 0 ? '+' : '' }}{{ a.change_1d_pct | number:'1.2-2' }}%
              </td>
              <td [class]="a.change_1w_pct >= 0 ? 'pos' : 'neg'">
                {{ a.change_1w_pct >= 0 ? '+' : '' }}{{ a.change_1w_pct | number:'1.2-2' }}%
              </td>
              <td [class]="a.change_1m_pct >= 0 ? 'pos' : 'neg'">
                {{ a.change_1m_pct >= 0 ? '+' : '' }}{{ a.change_1m_pct | number:'1.2-2' }}%
              </td>
              <td [class]="a.change_1y_pct >= 0 ? 'pos' : 'neg'">
                {{ a.change_1y_pct >= 0 ? '+' : '' }}{{ a.change_1y_pct | number:'1.2-2' }}%
              </td>
              <td [class]="a.change_ytd_pct >= 0 ? 'pos' : 'neg'">
                {{ a.change_ytd_pct >= 0 ? '+' : '' }}{{ a.change_ytd_pct | number:'1.2-2' }}%
              </td>
            </tr>
          </tbody>
        </table>
      </div>

    </div>
  `,
  styles: [`
    .tables-row {
      display: grid; grid-template-columns: 1fr 1fr; gap: 24px;
    }
    .table-block h4 {
      font-size: 11px; color: var(--color-text-muted); margin: 0 0 12px;
      text-transform: uppercase; letter-spacing: 0.8px; font-weight: 600;
    }
    .scrollable { max-height: 360px; overflow-y: auto; }
    .scrollable::-webkit-scrollbar { width: 4px; }
    .scrollable::-webkit-scrollbar-track { background: transparent; }
    .scrollable::-webkit-scrollbar-thumb { background: rgba(107,114,128,0.3); border-radius: 4px; }
    table { width: 100%; border-collapse: collapse; font-size: 12px; }
    th {
      color: var(--color-text-muted); font-weight: 600; padding: 7px 6px;
      text-align: right; border-bottom: 2px solid var(--color-border);
      font-size: 10px; text-transform: uppercase; letter-spacing: 0.5px;
      white-space: nowrap;
    }
    th:first-child { text-align: left; }
    td {
      padding: 6px 6px; text-align: right;
      border-bottom: 1px solid var(--color-border-subtle);
      font-family: var(--font-numbers, monospace);
      font-variant-numeric: tabular-nums;
      white-space: nowrap;
    }
    td:first-child { text-align: left; }
    .ticker { font-weight: 600; color: var(--color-text-primary); }
    .price { color: var(--color-text-secondary); }
    .pos { color: var(--color-accent); font-weight: 500; }
    .neg { color: var(--color-danger); font-weight: 500; }
    .sparkline-cell { text-align: center; padding: 4px 2px; }
    tr:hover td { background: var(--color-accent-light); }
    .flash-up {
      animation: flash-green 350ms ease-out;
    }
    .flash-down {
      animation: flash-red 350ms ease-out;
    }
    @keyframes flash-green {
      0% { background-color: rgba(16, 185, 129, 0.25); }
      100% { background-color: transparent; }
    }
    @keyframes flash-red {
      0% { background-color: rgba(239, 68, 68, 0.25); }
      100% { background-color: transparent; }
    }
  `]
})
export class TopTableComponent implements OnChanges {
  @Input() snapshot: MarketSnapshot | null = null;

  private previousPrices: Record<string, number> = {};
  flashMap: Record<string, 'up' | 'down' | ''> = {};

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['snapshot'] && this.snapshot) {
      this.detectPriceChanges();
    }
  }

  private detectPriceChanges(): void {
    if (!this.snapshot?.assets) return;
    for (const asset of this.snapshot.assets) {
      const prev = this.previousPrices[asset.ticker];
      if (prev !== undefined && prev !== asset.last_price) {
        this.flashMap[asset.ticker] = asset.last_price > prev ? 'up' : 'down';
        setTimeout(() => { this.flashMap[asset.ticker] = ''; }, 350);
      }
      this.previousPrices[asset.ticker] = asset.last_price;
    }
  }
}

```

---


### `frontend/src/app/shared/components/weekly-decomposition/weekly-decomposition.component.ts`

```typescript
import { Component, Input } from '@angular/core';
import { CommonModule } from '@angular/common';
import {
  WeeklyDecompositionResponse, ContributionItem
} from '../../../core/models/analytics.model';

@Component({
  selector: 'app-weekly-decomposition',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="decomp-wrapper" *ngIf="data && data.contributions.length > 0; else noData">
      <div class="decomp-subtitle">
        Venerdì {{ data.friday_date }} → {{ data.next_friday }}
      </div>

      <div class="bar-row" *ngFor="let item of sortedContributions">
        <span class="bar-ticker">{{ item.ticker }}</span>
        <div class="bar-track">
          <div class="bar-fill"
               [class.positive]="item.contribution >= 0"
               [class.negative]="item.contribution < 0"
               [style.width.%]="getBarWidth(item)">
          </div>
        </div>
        <span class="bar-value"
              [class.positive]="item.contribution >= 0"
              [class.negative]="item.contribution < 0">
          {{ item.contribution >= 0 ? '+' : '' }}{{ (item.contribution * 100).toFixed(3) }}%
        </span>
      </div>

      <div class="total-row">
        <span class="bar-ticker total-label">TOTALE</span>
        <span class="bar-value total-value"
              [class.positive]="data.total_return >= 0"
              [class.negative]="data.total_return < 0">
          {{ data.total_return >= 0 ? '+' : '' }}{{ (data.total_return * 100).toFixed(3) }}%
        </span>
      </div>
    </div>
    <ng-template #noData>
      <div class="no-data">Nessuna decomposizione disponibile.</div>
    </ng-template>
  `,
  styles: [`
    .decomp-wrapper { font-size: 13px; }
    .decomp-subtitle {
      font-size: 11px; color: var(--color-text-muted);
      margin-bottom: 12px; font-variant-numeric: tabular-nums;
      font-family: var(--font-numbers, monospace);
    }

    .bar-row {
      display: flex; align-items: center; gap: 8px;
      padding: 4px 0;
    }
    .bar-ticker {
      width: 44px; font-size: 11px; font-weight: 700;
      color: var(--color-text-primary); text-align: right;
      flex-shrink: 0;
    }
    .bar-track {
      flex: 1; height: 14px; border-radius: 3px;
      background: var(--color-border-subtle);
      overflow: hidden;
    }
    .bar-fill {
      height: 100%; border-radius: 3px;
      transition: width 0.3s ease;
    }
    .bar-fill.positive { background: var(--color-positive); }
    .bar-fill.negative { background: var(--color-negative); }

    .bar-value {
      width: 68px; text-align: right; font-size: 11px;
      font-weight: 600; flex-shrink: 0;
      font-variant-numeric: tabular-nums;
      font-family: var(--font-numbers, monospace);
    }
    .bar-value.positive { color: #10b981; }
    .bar-value.negative { color: #ef4444; }

    .total-row {
      display: flex; justify-content: space-between;
      align-items: center; margin-top: 10px;
      padding-top: 8px; border-top: 1px solid var(--color-border);
    }
    .total-label {
      font-size: 11px; font-weight: 700;
      text-transform: uppercase; letter-spacing: 0.5px;
      color: var(--color-text-muted);
    }
    .total-value { font-size: 13px; }

    .no-data {
      text-align: center; padding: 30px;
      color: var(--color-text-muted); font-size: 14px;
    }
  `]
})
export class WeeklyDecompositionComponent {
  @Input() data: WeeklyDecompositionResponse | null = null;

  get sortedContributions(): ContributionItem[] {
    if (!this.data?.contributions) return [];
    return [...this.data.contributions].sort((a, b) => b.contribution - a.contribution);
  }

  getBarWidth(item: ContributionItem): number {
    if (!this.data?.contributions?.length) return 0;
    const maxAbs = Math.max(
      ...this.data.contributions.map(c => Math.abs(c.contribution)),
      0.0001
    );
    return (Math.abs(item.contribution) / maxAbs) * 100;
  }
}

```

---


### `frontend/src/app/shared/components/yearly-breakdown/yearly-breakdown.component.ts`

```typescript
import { Component, Input } from '@angular/core';
import { CommonModule } from '@angular/common';
import { YearlyBreakdownResponse } from '../../../core/models/analytics.model';
import { InfoTooltipComponent } from '../info-tooltip/info-tooltip.component';

@Component({
  selector: 'app-yearly-breakdown',
  standalone: true,
  imports: [CommonModule, InfoTooltipComponent],
  template: `
    <div class="yearly-card" *ngIf="data && data.years.length > 0">
      <h3>Performance Anno per Anno
        <app-info-tooltip title="Breakdown Annuale"
          text="CAGR, Sharpe e Max Drawdown calcolati separatamente per ogni anno. Permette di verificare la consistenza dell'algoritmo: un buon sistema deve performare in modo stabile, non dominato da un singolo anno eccezionale.">
        </app-info-tooltip>
      </h3>
      <table class="yearly-table">
        <thead>
          <tr>
            <th>Anno</th>
            <th class="col-algo">CAGR</th>
            <th class="col-algo">Sharpe</th>
            <th class="col-algo">Max DD</th>
          </tr>
        </thead>
        <tbody>
          <tr *ngFor="let y of data.years">
            <td class="year-cell">{{ y.year }}{{ y.year === currentYear ? ' (YTD)' : '' }}</td>
            <td class="col-algo" [class.winner]="y.cagr >= y.spy_cagr">
              {{ (y.cagr * 100).toFixed(1) }}%
            </td>
            <td class="col-algo" [class.winner]="y.sharpe >= y.spy_sharpe">
              {{ y.sharpe.toFixed(2) }}
            </td>
            <td class="col-algo" [class.winner]="y.max_drawdown >= y.spy_max_drawdown">
              {{ (y.max_drawdown * 100).toFixed(1) }}%
            </td>
          </tr>

        </tbody>
      </table>
      <div class="yearly-legend">
        <span class="leg-algo">■ Algoritmo</span>
        <span class="leg-note">Verde = batte SPY</span>
      </div>
    </div>
  `,
  styles: [`
    .yearly-card {
      font-size: 13px;
    }
    h3 {
      margin: 0 0 12px;
      font-size: 12px;
      font-weight: 600;
      color: var(--color-text-secondary);
      text-transform: uppercase;
      letter-spacing: 0.7px;
    }
    .yearly-table {
      width: 100%;
      border-collapse: collapse;
      font-size: 12px;
    }
    .yearly-table th {
      padding: 6px 6px;
      font-weight: 600;
      text-align: right;
      color: var(--color-text-muted);
      font-size: 10px;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      border-bottom: 1px solid var(--color-border);
    }
    .yearly-table th:first-child { text-align: left; }
    .yearly-table td {
      padding: 7px 6px;
      text-align: right;
      font-family: var(--font-numbers, monospace);
      font-variant-numeric: tabular-nums;
      color: var(--color-text-secondary);
      border-bottom: 1px solid var(--color-border-subtle);
    }
    .yearly-table td:first-child {
      text-align: left;
      font-family: var(--font-sans);
      font-weight: 600;
      color: var(--color-text-primary);
    }
    .yearly-table tr:last-child td { border-bottom: none; }
    .winner {
      color: #10b981 !important;
      font-weight: 700;
    }
    .year-cell { min-width: 70px; }
    .yearly-legend {
      margin-top: 10px;
      font-size: 10px;
      color: var(--color-text-muted);
      display: flex;
      gap: 12px;
    }
    .leg-algo { color: var(--color-text-secondary); }
    .leg-note { color: #10b981; }
  `]
})
export class YearlyBreakdownComponent {
  @Input() data: YearlyBreakdownResponse | null = null;
  currentYear = new Date().getFullYear();
}

```

---


### `frontend/src/app/shared/directives/count-up.directive.ts`

```typescript
import {
  Directive, Input, ElementRef, OnChanges, SimpleChanges
} from '@angular/core';

@Directive({
  selector: '[appCountUp]',
  standalone: true,
})
export class CountUpDirective implements OnChanges {
  @Input('appCountUp') targetValue: number | string = 0;
  @Input() countDuration = 600; // ms
  @Input() countDecimals = 2;
  @Input() countPrefix = '';
  @Input() countSuffix = '';

  private currentValue = 0;
  private animationFrame: number | null = null;

  constructor(private el: ElementRef<HTMLElement>) {}

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['targetValue']) {
      const target = typeof this.targetValue === 'string'
        ? parseFloat(this.targetValue) : this.targetValue;
      if (isNaN(target)) return;
      this.animate(this.currentValue, target);
    }
  }

  private animate(from: number, to: number): void {
    if (this.animationFrame) cancelAnimationFrame(this.animationFrame);

    const start = performance.now();
    const duration = this.countDuration;

    const step = (now: number) => {
      const elapsed = now - start;
      const progress = Math.min(elapsed / duration, 1);
      // Ease-out cubic
      const eased = 1 - Math.pow(1 - progress, 3);
      const current = from + (to - from) * eased;
      this.currentValue = current;
      this.el.nativeElement.textContent =
        `${this.countPrefix}${current.toFixed(this.countDecimals)}${this.countSuffix}`;

      if (progress < 1) {
        this.animationFrame = requestAnimationFrame(step);
      } else {
        this.currentValue = to;
        this.el.nativeElement.textContent =
          `${this.countPrefix}${to.toFixed(this.countDecimals)}${this.countSuffix}`;
      }
    };

    this.animationFrame = requestAnimationFrame(step);
  }
}

```

---



## 🚀 AVVIO RAPIDO

### 1. Setup .env
Creare il file `.env` nella root `trading_dashboard/` con il percorso corretto alla cartella dei modelli:
```env
DRIVE_BASE_PATH=<percorso alla cartella con i modelli .pkl, .parquet, .json>
```

### 2. Backend:
```powershell
cd trading_dashboard/backend
pip install -r requirements.txt
python main.py
```
Il backend parte su http://localhost:8000.
Al primo avvio scarica ~2 anni di dati da YFinance (3-5 minuti).

### 3. Frontend:
```powershell
cd trading_dashboard/frontend
npm install
npx ng serve --port 4200
```
Il frontend parte su http://localhost:4200.

### 4. Verifica:
```powershell
# Backend health
curl http://localhost:8000/api/health

# Frontend (apri nel browser)
start http://localhost:4200
```

---

## ⚠️ NOTE OPERATIVE IMPORTANTI

### Primo avvio
Il backend al primo avvio:
1. Crea il database SQLite (`backend/database/trading.db`)
2. Scarica 2+ anni di prezzi YFinance per 30+ ticker (3-5 min)
3. Carica inferenze storiche dal parquet su Drive
4. Esegue il backtest iniziale con parametri default
5. Calcola i regimi HMM

Le sessioni successive sono istantanee (dati in SQLite).

### Proxy aziendale
Se dietro proxy (VPN EY, firewall corporate), potrebbe servire un certificato custom.
Il file `cacert_windows.pem` nella root del progetto gestisce questo caso.
Il `main.py` lo configura automaticamente come CA bundle per requests/yfinance.

### TimesFM non disponibile
Il sistema funziona anche SENZA TimesFM usando il proxy OLS (trend lineare dei residui).
I segnali sono meno precisi ma la dashboard è pienamente operativa.
Per attivare TimesFM reale: scaricare il checkpoint HuggingFace e chiamare `/api/inference/recompute`.

### Scheduler APScheduler
- Ogni 2 minuti: refresh prezzi YFinance
- 4x/giorno feriali (09:00, 15:30, 18:00 IT): refresh dati macro EODHD
- Venerdì 16:05 ET: full pipeline (prezzi → inferenze → backtest → segnali)

### Database SQLite
File `backend/database/trading.db` creato automaticamente.
Per reset completo: eliminare il file .db e riavviare.

### Design system note
- **Heatmap correlazioni**: Il testo nelle celle deve essere SEMPRE scuro (#1f2937) indipendentemente dal tema, perché le celle bianche (correlazione ~0) renderebbero il testo bianco illeggibile.
- **Sidebar layout**: La sidebar NON deve avere position:sticky, max-height o overflow-y. Entrambe le colonne scorrono insieme come un'unica pagina.
- **Crisis State opacity**: Le aree rosse nella equity curve hanno opacity 0.08 (non 0.15) per non dominare visivamente la curva nei periodi lunghi.
- **Font numerico**: `font-variant-numeric: tabular-nums` su tutti i valori numerici per allineamento colonnare.
- **Tema chiaro/scuro**: ThemeService usa Angular signals + localStorage. Toggle nell'header.

### Risultati attesi (sanity check)
Sul test set OOS 2023-2025 con parametri default:
- CAGR: 15.79%
- Max Drawdown: -5.67%
- Sharpe Ratio: 2.247
- Calmar Ratio: 2.782
- Total Return: 54.57%

Se i risultati si discostano significativamente, c'è un bug nel feature engineering o backtest.

---

## 🌐 INTERNAZIONALIZZAZIONE (i18n) — Italiano/Inglese Toggle

> **Aggiunta**: Bottone bandiera IT/EN nell'header della dashboard che switcha TUTTA l'interfaccia
> da italiano a inglese e viceversa, in tempo reale, senza ricaricare la pagina.
> Nessun pacchetto npm aggiuntivo: implementazione custom con Angular signals.

---

### Architettura i18n

L'implementazione usa 3 file nuovi:
1. **`language.service.ts`** — Servizio Angular signal-based (IT/EN, persistenza localStorage)
2. **`translate.pipe.ts`** — Pipe standalone impura per i template
3. **`translations.ts`** — Dizionario master con TUTTE le stringhe UI (749+ righe)

Due pattern di traduzione usati:

**Pattern A** (componenti template-only: top-table, signal-blotter, countdown, etc.):
- Importare `TranslatePipe` nell'array `imports` del componente
- Sostituire le stringhe hardcoded con `{{ 'chiave' | translate }}`

**Pattern B** (componenti ECharts: equity-chart, decay-chart, correlation-heatmap, etc.):
- NON si può usare `| translate` dentro gli oggetti EChartsOption (sono plain JS, non template Angular)
- Iniettare `LanguageService` e chiamare `this.langService.translate('chiave')` dentro `buildChart()`
- Aggiungere `this.langService.lang()` dentro un `effect()` per ricostruire i grafici al cambio lingua

---

### File CREATI

#### `frontend/src/app/core/services/language.service.ts`

```typescript
import { Injectable, signal } from '@angular/core';
import { IT, EN } from '../utils/translations';

export type Lang = 'it' | 'en';

@Injectable({ providedIn: 'root' })
export class LanguageService {
  private _lang = signal<Lang>(this.loadLang());
  lang = this._lang.asReadonly();

  toggle(): void {
    const next: Lang = this._lang() === 'it' ? 'en' : 'it';
    this._lang.set(next);
    localStorage.setItem('lang', next);
  }

  translate(key: string): string {
    const dict = this._lang() === 'it' ? IT : EN;
    return dict[key] ?? key;
  }

  private loadLang(): Lang {
    const stored = localStorage.getItem('lang');
    return (stored === 'en' || stored === 'it') ? stored : 'it';
  }
}
```

---

#### `frontend/src/app/shared/pipes/translate.pipe.ts`

```typescript
import { Pipe, PipeTransform, inject } from '@angular/core';
import { LanguageService } from '../../core/services/language.service';

@Pipe({ name: 'translate', standalone: true, pure: false })
export class TranslatePipe implements PipeTransform {
  private lang = inject(LanguageService);
  transform(key: string): string {
    return this.lang.translate(key);
  }
}
```

> **NOTA**: `pure: false` è critico — senza di esso, i componenti OnPush non si aggiornano
> al cambio lingua perché la pipe non verrebbe rieseguita.

---

#### `frontend/src/app/core/utils/translations.ts`

```typescript
// File completo: 749+ righe
// Contiene TUTTE le stringhe UI della dashboard in italiano e inglese
// Struttura: export const IT: Record<string, string> = { ... }
//            export const EN: Record<string, string> = { ... }

export const IT: Record<string, string> = {
  // Header
  'header.title': 'Trading Algoritmico — Dashboard',
  'header.subtitle_prefix': 'Dati di mercato: Yahoo Finance',
  'header.subtitle_update': 'Aggiornamento ogni 2 min',
  'header.subtitle_last': 'Ultimo',
  'header.market_open': 'Mercato aperto',
  'header.market_pre_close': 'Pre-chiusura',
  'header.market_closed': 'Mercato chiuso',
  // ... (tutte le chiavi per tutti i componenti)
  // Sezione mercato
  'market.title': 'Mercato Real-Time',
  'market.indices': 'Indici Principali',
  'market.universe': 'Universo ETF',
  // Equity chart
  'equity.title': 'Equity Curve vs S&P 500',
  'equity.green_line': 'Verde = sistema parametri tesi',
  'equity.orange_line': 'Arancio tratteggiato = SPY B&H',
  'equity.blue_line': 'Blu punteggiato = parametri interattivi',
  'equity.crisis_bg': 'Sfondo rosso = Crisis State attivo',
  // ... centinaia di altre chiavi ...
  // ETF Glossary (30 ETF × 3 chiavi = 90 chiavi)
  'etf.SPY.name': 'S&P 500',
  'etf.SPY.desc': "Replica l'indice S&P 500 (500 large cap USA)",
  'etf.SPY.holdings': 'Apple, Microsoft, Nvidia, Amazon, Meta',
  // ... tutti i 30 ETF ...
};

export const EN: Record<string, string> = {
  // Header
  'header.title': 'Algorithmic Trading — Dashboard',
  'header.subtitle_prefix': 'Market data: Yahoo Finance',
  'header.subtitle_update': 'Refresh every 2 min',
  'header.subtitle_last': 'Last',
  'header.market_open': 'Market open',
  'header.market_pre_close': 'Pre-close',
  'header.market_closed': 'Market closed',
  // ... tutte le chiavi tradotte in inglese ...
  'market.title': 'Real-Time Market',
  'market.indices': 'Major Indices',
  'market.universe': 'ETF Universe',
  'equity.title': 'Equity Curve vs S&P 500',
  'equity.green_line': 'Green = thesis parameters system',
  'equity.orange_line': 'Orange dashed = SPY B&H',
  'equity.blue_line': 'Blue dotted = interactive parameters',
  'equity.crisis_bg': 'Red background = Crisis State active',
  // ... centinaia di altre chiavi ...
  'etf.SPY.name': 'S&P 500',
  'etf.SPY.desc': 'Tracks the S&P 500 index (500 US large caps)',
  'etf.SPY.holdings': 'Apple, Microsoft, Nvidia, Amazon, Meta',
  // ... tutti i 30 ETF ...
};
```

> Il file completo contiene tutte le chiavi per:
> - Header e countdown (12 chiavi)
> - Mercato real-time (8 chiavi)
> - Equity chart (15 chiavi)
> - Signal blotter (20 chiavi)
> - Decay chart (10 chiavi)
> - Chronos bands (18 chiavi)
> - Correlation heatmap (12 chiavi)
> - Drawdown gauge (8 chiavi)
> - Allocation treemap (6 chiavi)
> - Param sidebar (18 chiavi)
> - Regime HMM (10 chiavi)
> - Performance table (12 chiavi)
> - Yearly breakdown (8 chiavi)
> - ETF performance (10 chiavi)
> - Regime stats (8 chiavi)
> - Weekly decomposition (8 chiavi)
> - ETF glossary (90 chiavi: 30 ETF × 3)
> - Info tooltips (18 tooltip lunghi)
> - Operational status (6 chiavi)
> - Toast messages (4 chiavi)
> - Varie (regimi HMM, stati segnale, etc.)

---

### File MODIFICATI

#### `frontend/src/app/pages/dashboard/dashboard.component.ts`

Modifiche:
1. Aggiunto import di `LanguageService` e `TranslatePipe`
2. Iniettato `public langService: LanguageService` nel constructor
3. Aggiunto `TranslatePipe` all'array `imports` del componente

```typescript
// Aggiunte in cima al file:
import { LanguageService } from '../../core/services/language.service';
import { TranslatePipe } from '../../shared/pipes/translate.pipe';

// Nell'array imports del @Component:
imports: [
  // ... tutti i componenti esistenti ...,
  TranslatePipe,  // <-- aggiunto
],

// Nel constructor:
constructor(
  // ... altri servizi ...,
  public langService: LanguageService,  // <-- aggiunto
) {}
```

---

#### `frontend/src/app/pages/dashboard/dashboard.component.html`

Modifiche principali:
1. Aggiunto bottone bandiera nell'header (accanto al tema):
```html
<button class="header-btn" (click)="langService.toggle()" title="IT/EN">
  {{ langService.lang() === 'it' ? '🇬🇧' : '🇮🇹' }}
</button>
```
2. Tutte le stringhe hardcoded sostituite con pipe translate:
```html
<!-- Prima: -->
<h1>Trading Algoritmico — Dashboard</h1>

<!-- Dopo: -->
<h1>{{ 'header.title' | translate }}</h1>
```

---

#### Tutti i 18 componenti shared (`frontend/src/app/shared/components/`)

Ogni componente è stato modificato con lo stesso pattern:

**Per componenti template-only (Pattern A):**
```typescript
// Aggiunto in imports del @Component:
import { TranslatePipe } from '../../pipes/translate.pipe';

@Component({
  imports: [CommonModule, TranslatePipe],  // TranslatePipe aggiunto
  // ...
})
```

**Per componenti ECharts (Pattern B):**
```typescript
import { LanguageService } from '../../../core/services/language.service';

export class MyChartComponent {
  private langService = inject(LanguageService);

  constructor() {
    effect(() => {
      this.langService.lang(); // trigger rebuild on language change
      if (this.hasData) this.buildChart();
    });
  }

  private buildChart(): void {
    // Usa this.langService.translate('key') per i testi ECharts
    const legendData = [
      this.langService.translate('equity.legend.system'),
      this.langService.translate('equity.legend.spy'),
    ];
    // ...
  }
}
```

**Lista completa dei 18 componenti modificati:**
1. `top-table/top-table.component.ts` — Pattern A
2. `equity-chart/equity-chart.component.ts` — Pattern B (ECharts)
3. `param-sidebar/param-sidebar.component.ts` — Pattern A
4. `countdown/countdown.component.ts` — Pattern A
5. `signal-blotter/signal-blotter.component.ts` — Pattern A
6. `decay-chart/decay-chart.component.ts` — Pattern B (ECharts)
7. `chronos-bands/chronos-bands.component.ts` — Pattern A
8. `correlation-heatmap/correlation-heatmap.component.ts` — Pattern B (ECharts)
9. `drawdown-gauge/drawdown-gauge.component.ts` — Pattern B (ECharts)
10. `info-tooltip/info-tooltip.component.ts` — Pattern A
11. `toast-container/toast-container.component.ts` — Pattern A
12. `allocation-treemap/allocation-treemap.component.ts` — Pattern B (ECharts)
13. `etf-glossary/etf-glossary.component.ts` — Pattern A (con getter dinamico)
14. `yearly-breakdown/yearly-breakdown.component.ts` — Pattern A
15. `operational-status/operational-status.component.ts` — Pattern A
16. `etf-performance/etf-performance.component.ts` — Pattern A
17. `regime-stats/regime-stats.component.ts` — Pattern A
18. `weekly-decomposition/weekly-decomposition.component.ts` — Pattern A

---

### Come funziona il toggle

1. L'utente clicca il bottone bandiera nell'header
2. `LanguageService.toggle()` cambia il signal da 'it' a 'en' (o viceversa)
3. Il valore viene salvato in `localStorage` (persiste tra le sessioni)
4. La `TranslatePipe` (impure) si riesegue su TUTTI i binding nei template
5. Per i grafici ECharts, l'`effect()` rileva il cambio di signal e ricostruisce il grafico
6. Il bottone mostra la bandiera della lingua OPPOSTA (🇬🇧 quando siamo in IT, 🇮🇹 quando in EN)

---

## 📓 NOTEBOOK INGLESE — THESIS_CLEAN_DATA_FINAL.ipynb

> **File creato**: `trading_dashboard/THESIS_CLEAN_DATA_FINAL.ipynb`
> **Sorgente**: `TESI DATI PULITI/TESI_DATI_PULITI_FINALE.ipynb` (READ-ONLY, mai modificato)

Il notebook è una copia esatta dell'originale con:
- **Tutte le 38 celle markdown** tradotte in inglese (stile madrelingua)
- **Tutti i commenti nel codice** tradotti in inglese
- **Ordine celle, directory, algoritmi**: invariati al 100%
- **Output delle celle**: preservati esattamente (grafici, tabelle, etc.)

Titoli principali tradotti:
- "Setup Ambiente e Importazioni" → "Environment Setup and Imports"
- "Download e Preparazione Dati" → "Data Download and Preparation"
- "Feature Engineering" → "Feature Engineering"
- "Modello HMM per Regime Detection" → "HMM Model for Regime Detection"
- "TimesFM — Forecasting Direzionale" → "TimesFM — Directional Forecasting"
- "Backtest Engine Completo" → "Complete Backtest Engine"
- "Analisi dei Risultati" → "Results Analysis"

Il file è pronto per la consegna come artefatto accademico in inglese.

---

## ⚠️ NOTE IMPORTANTI PER IL MANTENIMENTO

1. **Per aggiungere nuove stringhe**: editare `translations.ts`, aggiungere la chiave sia in `IT` che in `EN`
2. **Per nuovi componenti**: seguire Pattern A (template) o Pattern B (ECharts) come descritto sopra
3. **La lingua default è Italiano** — può essere cambiata modificando il fallback in `loadLang()`
4. **Il backend resta in italiano** — la traduzione avviene solo lato frontend
5. **I nomi dei regimi HMM** ("Bassa Volatilità", etc.) vengono dal backend ma sono mappati in `translations.ts`

---

## 🔧 FIX FOLLOW-UP — Regressioni post-i18n

> **Contesto**: dopo l'introduzione del toggle IT/EN alcune parti della dashboard mostravano chiavi raw (`header.subtitle_prefix`, `toptable.col_1d`, `params.bet_quality.label`, ecc.) invece del testo reale, alcuni tooltip erano vuoti, il pannello ETF Glossary aveva perso l'hover popup e alcuni label mostravano doppia punteggiatura.
> Le modifiche qui sotto servono **solo** a correggere queste regressioni senza toccare la logica del trading system.

### File modificati

#### `frontend/src/app/core/utils/translations.ts`

Correzioni applicate:
- aggiunte le chiavi mancanti per i testi che comparivano raw in UI:
  - `regime.label`
  - `params.bet_quality.label`
  - `params.hrp_alpha.label`
  - `params.k_sigmoid.label`
  - `params.c_soglia.label`
  - `params.k_up.label`
  - `params.k_down.label`
  - `glossary.holdings_label`
  - `toptable.col_1d`
  - `toptable.col_1w`
  - `toptable.col_1m`
  - `toptable.col_1y`
  - `toptable.col_ytd`
- corrette le label del riquadro HMM per evitare il doppio `:`:
  - `regime.last_friday`
  - `regime.prob_crisis`
  - `regime.decay_factor`
  ora **non** includono i due punti finali, perché i `:` vengono aggiunti nel template
- mantenute entrambe le lingue (`IT` e `EN`) perfettamente allineate

Effetto pratico:
- spariscono le stringhe tipo `header.subtitle_prefix`, `toptable.col_1d`, `params.bet_quality.label`
- header, tabella mercato, sidebar parametri, regime HMM e glossary tornano user-friendly

---

#### `frontend/src/app/pages/dashboard/dashboard.component.html`

Correzioni applicate:
- sostituite vecchie chiavi spezzate dell'header con la stringa completa tradotta (`header.subtitle`)
- corretto il typo `header.market_preclose` → `header.market_pre_close`
- riallacciati tutti gli `app-info-tooltip` alle chiavi corrette `*.info_title` / `*.info_text`
  invece delle vecchie `*.tooltip` che non esistevano più nel dizionario
- corretto il bottone PDF per evitare la doppia icona: ora il template non aggiunge più una seconda emoji hardcoded

Effetto pratico:
- l'header non mostra più chiavi raw
- tutti i popup informativi tornano a mostrare il testo descrittivo reale in IT/EN
- il bottone export mostra una sola icona PDF

---

#### `frontend/src/app/shared/components/etf-glossary/etf-glossary.component.ts`

Problema risolto:
- l'hover popup del glossario ETF spariva perché gli oggetti ETF venivano rigenerati e il confronto
  `hoveredEtf === etf` diventava instabile

Correzioni applicate:
- sostituito il controllo basato su object identity con `hoveredTicker`
- resa persistente la lista ETF tradotta, ricostruendola solo quando cambia lingua
- aggiunta la traduzione di `glossary.holdings_label`

Effetto pratico:
- passando il mouse sui ticker del glossario, il popup torna a comparire stabilmente
- nome, descrizione e holdings cambiano correttamente tra italiano e inglese

---

#### `frontend/src/app/shared/components/param-sidebar/param-sidebar.component.ts`

Correzioni applicate:
- ricollegati label e hint ai testi esistenti nel dizionario:
  - `params.bet_quality.label`
  - `params.hrp_alpha.label`
  - `params.k_sigmoid.label`
  - `params.c_soglia.label`
  - `params.k_up.label`
  - `params.k_down.label`
  - `params.*_hint`
- corretto il bottone reset per evitare duplicazione del simbolo `↺`

Effetto pratico:
- la sidebar parametri mostra testi leggibili e non più chiavi raw
- il pulsante reset torna graficamente corretto

---

#### `frontend/src/app/shared/components/drawdown-gauge/drawdown-gauge.component.ts`

Correzioni applicate:
- sostituite le chiavi vecchie/non allineate con la famiglia corretta `drawdown_gauge.*`

Effetto pratico:
- il pannello Drawdown mostra testi reali come "giorni dal picco" e "max storico"

---

#### `frontend/src/app/shared/components/decay-chart/decay-chart.component.ts`

Correzioni applicate:
- riallacciati legenda e testi esplicativi alle chiavi esistenti del gruppo `decay_chart.*`
- rimossi riferimenti a chiavi non più valide come `decay_chart.explain_high`
- mantenuta la label soglia `C = 0.50` in modo stabile e leggibile

Effetto pratico:
- le note sotto il grafico Decay sono di nuovo user-friendly
- la legenda non mostra più chiavi raw

---

#### `frontend/src/app/shared/components/chronos-bands/chronos-bands.component.ts`

Correzioni applicate:
- sostituita la famiglia chiavi `chronos.*` con quella realmente presente nel dizionario `chronos_bands.*`
- corretto anche un piccolo problema di template (`*ngIf`) lasciato dalla fase precedente

Effetto pratico:
- header, legenda, colonne tabella e stati del pannello Chronos tornano leggibili in entrambe le lingue

---

#### `frontend/src/app/shared/components/correlation-heatmap/correlation-heatmap.component.ts`

Correzioni applicate:
- ricollegate le label alle chiavi corrette `heatmap_chart.*` invece delle vecchie `correlation.*`

Effetto pratico:
- KPI, label e note del pannello correlazioni tornano leggibili e coerenti

---

#### `frontend/src/app/shared/components/etf-performance/etf-performance.component.ts`

Correzioni applicate:
- sostituiti header non allineati (`etf_perf_table.ticker`, ecc.) con la famiglia corretta `etf_perf_table.col_*`

Effetto pratico:
- la tabella ETF Performance mostra intestazioni user-friendly invece di chiavi raw

---

#### `frontend/src/app/shared/components/yearly-breakdown/yearly-breakdown.component.ts`

Correzioni applicate:
- riallacciate le chiavi del componente alla nomenclatura realmente esistente nel dizionario

Effetto pratico:
- il pannello Yearly Breakdown rimane coerente col resto della dashboard bilingue

---

### Risultato finale atteso dopo queste correzioni

La dashboard deve mostrare correttamente:
- header tradotto senza chiavi raw
- tooltip descrittivi reali in IT/EN
- riquadro HMM senza doppio `:`
- top table con intestazioni `1D %`, `1W %`, `1M %`, `1Y %`, `YTD %`
- param sidebar con label leggibili
- Chronos/Decay/Heatmap/ETF Performance senza chiavi raw
- ETF Glossary di nuovo interattivo all'hover
- bottone PDF con **una sola** icona

### Verifica eseguita

Comando eseguito:

```powershell
cd trading_dashboard/frontend
npm run build
```

Esito:
- build completata con successo
- rimangono solo warning non bloccanti già presenti sul progetto (budget SCSS / CommonJS di `canvg` e `html2canvas`)

---

## 🎯 FIX FOLLOW-UP 7 — correzione timing equity curve e baseline reale del primo punto

> **Contesto**: dopo l'allineamento del calendario operativo il cliente ha notato un'anomalia visiva importante nella **Equity Curve**:
> - sul primo punto visibile del 2026 **SPY** risultava correttamente a `0.00%`
> - mentre l'algoritmo appariva gia a circa `+2.10%`
>
> Questo era fuorviante, perche il primo punto mostrato sembrava l'inizio reale del periodo, ma la curva algoritmo stava gia incorporando il risultato della settimana successiva.

### Root cause trovata

Il problema non era nel calcolo del backtest, ma nel **timing semantico con cui la serie veniva esposta al frontend**.

Nel backend:
- ogni riga settimanale di `BacktestResult` era memorizzata con la data del **venerdi di ingresso**
- ma il campo `portfolio_value` rappresentava gia il valore del portafoglio **dopo** la settimana realizzata fino al venerdi operativo successivo

Effetto pratico:
- il punto etichettato `2026-01-02` mostrava gia il rendimento realizzato nel tratto `2026-01-02 -> 2026-01-09`
- SPY invece partiva da una baseline reale `1.0`

Quindi il grafico metteva a confronto:
- **SPY** = baseline vera sul primo giorno visibile
- **algoritmo** = valore gia spostato in avanti di una settimana realizzata, ma ancora etichettato con la data iniziale

Questo creava un mismatch temporale e faceva sembrare che il sistema fosse "gia in guadagno" nel momento esatto in cui il periodo iniziava.

---

### Correzione implementata

La fix e stata progettata in modo **cache-safe**:
- non vengono rigenerate o invalidate le righe gia salvate in `BacktestResult`
- viene corretta la **serie restituita al frontend**
- il database locale resta coerente e riutilizzabile senza rebuild

---

### File backend aggiornato

#### `trading_dashboard/backend/modules/backtest/service.py`

Correzioni applicate:

1. **Rimodellamento della risposta del backtest**

La funzione:

```python
_rows_to_response(...)
```

non espone piu direttamente le righe cache come se fossero gia pronte per il grafico.

Ora costruisce prima una serie display corretta tramite:

```python
_build_display_series(...)
```

2. **Nuova helper `_build_display_series(...)`**

La helper converte le righe settimanali memorizzate nel database in punti grafici coerenti con la lettura umana della curva:

- aggiunge un **primo punto baseline reale**
  - data = primo venerdi visibile
  - `portfolio_value = 1.0`
  - `weekly_return = 0.0`
- per ogni riga del backtest:
  - sposta il valore realizzato sul **venerdi operativo di uscita**
  - quindi il risultato della settimana viene mostrato quando quella settimana e davvero conclusa

Schema semplificato:

```python
display = [{
    "date": first_row.friday_date,
    "portfolio_value": 1.0,
    "weekly_return": 0.0,
    ...
}]
...
display.append({
    "date": exit_date,
    "portfolio_value": row.portfolio_value,
    "weekly_return": row.weekly_return,
    ...
})
```

Effetto pratico:
- il primo punto della curva non mostra piu profitto anticipato
- il primo rendimento reale compare sul venerdi successivo, cioe quando il trade settimanale e effettivamente maturato

3. **Allineamento della serie SPY alla stessa griglia temporale**

La funzione:

```python
_get_spy_series(...)
```

ora riceve esplicitamente i `display_dates` costruiti per l'algoritmo:

```python
display_dates=[point["date"] for point in series]
```

e genera la serie benchmark sugli **stessi identici punti visibili**.

Effetto pratico:
- SPY e algoritmo partono dalla stessa data
- SPY e algoritmo hanno la stessa lunghezza serie
- SPY e algoritmo terminano sulla stessa data finale visibile

4. **Correzione delle metriche SPY**

Sempre nello stesso file e stata corretta anche l'annualizzazione delle metriche SPY:

- prima il calcolo poteva usare il numero grezzo di punti
- ora usa il numero reale di rendimenti settimanali:

```python
n_periods = len(wr)
```

Effetto pratico:
- CAGR e Calmar del benchmark non vengono distorti dal punto baseline aggiuntivo

---

### File frontend aggiornato

#### `trading_dashboard/frontend/src/app/shared/components/equity-chart/equity-chart.component.ts`

Correzioni applicate:

1. **Metriche orizzonte rese coerenti con il nuovo baseline point**

La funzione:

```typescript
computeMetrics(values)
```

non si basa piu implicitamente sul numero di punti visibili, ma sul numero reale di rendimenti costruiti tra un punto e il successivo:

```typescript
const weeklyReturns: number[] = [];
for (let index = 1; index < values.length; index++) {
  ...
  weeklyReturns.push((current - previous) / previous);
}
const nPeriods = weeklyReturns.length;
const cagr = nPeriods > 0 ? Math.pow(1 + totalReturn, 52 / nPeriods) - 1 : 0;
```

Effetto pratico:
- l'aggiunta del punto iniziale `1.0` non gonfia o comprime artificialmente:
  - Sharpe
  - Max Drawdown
  - Calmar
  - CAGR sugli orizzonti visuali

2. **Comportamento corretto sui tab orizzonte**

Con la nuova serie:
- `1M`, `3M`, `6M`, `1A`, `YTD`, `MAX`
  mostrano sempre una baseline coerente all'inizio della finestra selezionata
- i rendimenti visualizzati non sembrano piu anticipati di una settimana

---

### Risultato finale atteso dopo la fix

La dashboard deve ora mostrare:

- primo punto visibile algoritmo:
  - `2026-01-02 -> 1.0 / 0.00%`
- primo movimento reale:
  - `2026-01-09 -> +2.0999%` circa
- serie SPY e serie algoritmo:
  - con le stesse date
  - con la stessa lunghezza
  - con allineamento temporale corretto

In altre parole:
- il grafico non suggerisce piu un profitto "magico" al primo giorno del periodo
- il rendimento appare solo quando la settimana si e davvero chiusa

---

### Perche questa correzione e importante

Per una dashboard di trading settimanale, il problema non era cosmetico:

- falsava l'interpretazione del punto iniziale
- rendeva il confronto con SPY semanticamente scorretto
- poteva far credere che l'algoritmo fosse gia esposto o gia profittevole nel momento zero del grafico

Questa fix riallinea:
- lettura umana del grafico
- timing economico del trade settimanale
- benchmark SPY
- metriche aggregate sugli orizzonti selezionati

---

### Verifica eseguita

Controlli effettuati:

1. runtime check sul database locale e sulla serie trasformata
2. verifica del primo punto algoritmo
3. verifica del primo punto SPY
4. verifica di:
   - stessa lunghezza serie
   - stessa data iniziale
   - stessa data finale
5. compile check backend
6. build check frontend

Risultati osservati:
- primo punto algoritmo: `2026-01-02 -> 1.0`
- primo punto SPY: `2026-01-02 -> 1.0`
- primo movimento algoritmo: `2026-01-09 -> +2.0999%`
- lunghezza serie allineata tra algoritmo e SPY

Comandi usati per la validazione:

```powershell
cd trading_dashboard/frontend
npm run build
```

e controlli runtime Python sul backend / database locale.

Esito:
- verifica completata con successo
- timing della equity curve corretto

---

### Come vedere la modifica sul PC locale

Poiche la correzione principale e nel backend:

- va **riavviato il backend**

Comando:

```powershell
cd trading_dashboard/backend
python main.py
```

Per il frontend:
- se `ng serve` e gia attivo, di norma basta ricaricare la pagina
- se non ha recepito il cambio, riavviare anche il frontend

---

## 🎯 FIX FOLLOW-UP 6 — parità calendario operativo tra notebook tesi e motore backend dashboard

> **Contesto**: è stato eseguito un controllo mirato sulla logica con cui il notebook originale della tesi gestisce i venerdì in cui il mercato è chiuso, per verificare se la dashboard replicasse davvero lo stesso comportamento.
>
> Obiettivo:
> - capire se il notebook spostasse il segnale al giovedì precedente o al lunedì successivo
> - verificare se il backend della dashboard applicasse la stessa accortezza
> - correggere il motore backend della dashboard dove necessario

### Esito dell'audit sul notebook della tesi

La verifica sul notebook ha mostrato che la logica originale della tesi **non sposta mai** un venerdì chiuso:

- non usa il giovedì precedente
- non usa il lunedì successivo
- **salta direttamente** il venerdì non operativo

Pattern trovati nel notebook:

```python
all_fridays = pd.date_range(start=TEST_START, end=TEST_END, freq='W-FRI')
if dt not in validation_set.index:
    continue
```

e, in altri passaggi, il notebook lavora direttamente su date già presenti in `validation_set.index`, cioè date operative di mercato.

Quindi la regola della tesi è:

- venerdì chiuso/festivo -> **skip**
- nessuna sostituzione di data

---

### Problema presente prima della correzione nella dashboard

Nel backend della dashboard alcuni moduli identificavano ancora le date settimanali con una logica grezza del tipo:

```python
index.dayofweek == 4
```

Questa regola significa semplicemente:

- "è venerdì di calendario"

ma **non** garantisce:

- che sia un venerdì operativo
- che il mercato NYSE fosse realmente aperto
- che la data sia coerente con il comportamento della tesi sui venerdì festivi

Effetto potenziale:
- la dashboard poteva considerare "valido" un venerdì di calendario senza replicare esplicitamente la protezione del notebook contro i venerdì non operativi

---

### Correzione implementata

È stata introdotta una helper centrale:

```python
def _get_operational_fridays(...)
```

nel file:

#### `backend/modules/backtest/service.py`

Nuova logica della helper:
- parte dai dati reali di `SPY` presenti in `PriceCache`
- mantiene solo le date che sono:
  - venerdì
  - presenti realmente nel database
  - con `volume > 0` quando il volume è disponibile

Questo replica la stessa idea del notebook:
- non tutti i venerdì di calendario sono validi
- sono validi solo i **venerdì operativi di mercato**

Effetto pratico:
- se un venerdì è festivo / il NYSE è chiuso, quel venerdì viene **saltato**
- la dashboard non lo sostituisce né col giorno prima né col giorno dopo

---

### File backend aggiornati

#### `backend/modules/backtest/service.py`

Correzioni applicate:
- aggiunta la helper `_get_operational_fridays(...)`
- modificata la funzione `_get_fridays(...)` per usare la nuova helper
- aggiornato anche `_get_spy_series(...)` così la serie SPY dell'equity curve si allinea ai soli venerdì operativi

Effetto pratico:
- il backtest settimanale usa solo date coerenti con la tesi
- anche la curva benchmark SPY si appoggia al calendario operativo corretto

---

#### `backend/modules/inference/service.py`

Correzioni applicate:
- `backfill_inference(...)` non seleziona più i venerdì con `dayofweek == 4`
- `trigger_fm_update(...)` non seleziona più i venerdì con `dayofweek == 4`
- entrambi i flussi usano ora `_get_operational_fridays(...)`

Effetto pratico:
- le inferenze non vengono più ancorate a un semplice venerdì di calendario
- anche la pipeline FM/Chronos segue il calendario operativo reale

---

#### `backend/modules/hmm/service.py`

Correzioni applicate:
- nel fallback live di `get_current_regime(...)` la selezione dei venerdì è stata riallineata a `_get_operational_fridays(...)`

Effetto pratico:
- il regime HMM live non si appoggia più a una definizione grezza di venerdì
- anche il filtro regime è coerente con i soli venerdì realmente operativi

---

#### `backend/modules/analytics/service.py`

Correzioni applicate:
- `_compute_rolling_correlation(...)` usa ora `_get_operational_fridays(...)`
  al posto della sola condizione `dayofweek == 4`

Effetto pratico:
- le serie settimanali derivate per analytics rispettano lo stesso calendario operativo del motore principale

---

### Regola finale del sistema dopo la fix

La dashboard ora replica la tesi con questa regola:

- se il venerdì è operativo -> il sistema lo usa
- se il venerdì non è operativo -> il sistema lo **salta**
- il sistema **non**:
  - anticipa al giovedì
  - posticipa al lunedì

Questa è esattamente la stessa filosofia del notebook originale.

---

### Perché questa correzione è importante

Senza questa accortezza si crea un mismatch sottile ma serio tra:

- notebook tesi
- dashboard live

Per un algoritmo settimanale, l'identificazione corretta del punto di decisione del venerdì è strutturale:
- influenza il backtest
- influenza il regime HMM
- influenza la pipeline inferenziale
- influenza la coerenza dei grafici e delle serie settimanali

Questa fix garantisce che la dashboard non usi un venerdì "solo perché è venerdì sul calendario", ma solo perché è un vero venerdì operativo di mercato.

---

### Copertura storica e futura

La correzione non è limitata allo storico:

- funziona sui dati passati
- funziona anche sui dati futuri

Questo perché la helper si basa sui dati reali `SPY` presenti in `PriceCache`.

Conseguenza pratica:
- se anche in futuro ci sarà un venerdì festivo o non operativo, la dashboard lo salterà automaticamente
- non serve mantenere whitelist manuali di festività

---

### Verifica eseguita

Controlli effettuati:

1. Compile/import check dei moduli backend toccati
2. Runtime smoke check su:
   - estrazione operational Fridays
   - backtest default
   - decay history
   - current regime
3. Verifica sulla cache reale del database:
   - nessun venerdì non operativo residuo in `BacktestResult`
   - nessun venerdì non operativo residuo in `InferenceCache` dal 2026 in avanti

Comandi usati per la validazione:

```powershell
cd trading_dashboard/backend
python -m py_compile modules\backtest\service.py modules\inference\service.py modules\hmm\service.py modules\analytics\service.py
```

e runtime smoke checks via Python sul database locale / servizi backend.

Esito:
- controllo completato con successo
- comportamento finale coerente con il notebook della tesi

---

## 🎯 FIX FOLLOW-UP 5 — redesign equity curve e normalizzazione barre Weekly Decomposition

> **Contesto**: dopo il rollback del tentativo daily-hover il cliente ha richiesto due ultime correzioni mirate:
> - ripulire e rendere più utile la parte alta della **Equity Curve**
> - correggere il criterio di riempimento delle barre nel pannello **Weekly Decomposition**, che in alcuni casi faceva sembrare una piccola perdita equivalente alla peggiore perdita della settimana

Questa passata **non cambia la logica settimanale del trading system**: lavora solo sulla rappresentazione frontend dei dati già esistenti.

### File modificati

#### `frontend/src/app/shared/components/equity-chart/equity-chart.component.ts`

Correzioni applicate:
- rimossi i vecchi tab di periodo backtest che comparivano sopra il grafico
- mantenuti solo i tab di **orizzonte temporale**:
  - `1M`
  - `3M`
  - `6M`
  - `1A`
  - `MAX`
  - `YTD`
- aggiunto il nuovo orizzonte `YTD` come filtro reale **dal 1 gennaio dell'anno corrente**
- aggiunto un secondo box KPI accanto al box dei rendimenti
- il nuovo box KPI mostra, sull'orizzonte selezionato:
  - `Sharpe`
  - `Max DD`
  - `Calmar`
  per:
  - algoritmo base
  - SPY
  - linea interattiva, se presente
- ricostruita la logica dell'asse Y in modo che `0%` venga sempre incluso tra i tick visibili

Dettaglio pratico:
- prima: il pannello mischiava il concetto di **periodo backtest** e **orizzonte visuale**
- ora: il grafico usa solo orizzonti visuali coerenti e il confronto resta pulito

Effetto pratico:
- l'utente legge il grafico in modo più immediato
- `YTD` significa davvero "da inizio anno"
- oltre al rendimento visibile, l'utente vede anche rischio e qualità del profilo di performance sullo stesso orizzonte

---

#### `frontend/src/app/pages/dashboard/dashboard.component.html`

Correzioni applicate:
- rimosso il binding dell'evento `periodChanged` dal componente equity chart

Effetto pratico:
- il contenitore dashboard non tenta più di gestire i vecchi period-tab rimossi dal grafico

---

#### `frontend/src/app/pages/dashboard/dashboard.component.ts`

Correzioni applicate:
- rimossa la logica residua dei vecchi periodi backtest
- eliminato il vecchio stato `selectedPeriod`
- semplificata la chiamata al backtest custom, che ora non dipende più da un periodo esterno al grafico
- ripulita la funzione `loadPeriodAnalytics()` per non dipendere da variabili non più esistenti

Effetto pratico:
- il container della dashboard torna coerente con il nuovo modello "solo orizzonte"
- niente stato morto o riferimenti legacy ai period-tab rimossi

---

#### `frontend/src/app/core/utils/translations.ts`

Correzioni applicate:
- aggiunte le chiavi di traduzione per il nuovo header controlli dell'equity chart e per il box KPI aggiuntivo:
  - `equity_chart.horizon_label`
  - `equity_chart.metrics_title`
  - `equity_chart.metric_sharpe`
  - `equity_chart.metric_max_dd`
  - `equity_chart.metric_calmar`

Effetto pratico:
- il nuovo assetto del grafico resta coerente con la dashboard bilingue IT/EN

---

#### `frontend/src/app/shared/components/weekly-decomposition/weekly-decomposition.component.ts`

Correzioni applicate:
- rimossa la regola che forzava barre a larghezza piena per:
  - `trigger_state === 'tp'`
  - `trigger_state === 'sl'`
- mantenuto il colore coerente con il segno del contributo
- introdotta una normalizzazione unica del riempimento basata sul massimo valore assoluto del pannello:

```typescript
maxAbs = max(abs(contribution_i))
width = abs(item.contribution) / maxAbs * 100
```

Effetto pratico:
- una perdita piccola come `-0.019%` non appare più "piena" come una perdita molto più grande tipo `-0.166%`
- tutte le barre positive e negative vengono confrontate sulla stessa scala assoluta
- il pannello diventa visivamente molto più onesto e leggibile

### Risultato finale atteso dopo queste correzioni

La dashboard deve ora presentare:
- una **Equity Curve** con soli tab orizzonte (`1M`, `3M`, `6M`, `1A`, `MAX`, `YTD`)
- `YTD` inteso come periodo dal primo gennaio dell'anno corrente
- un box KPI aggiuntivo con **Sharpe / Max DD / Calmar** sull'orizzonte selezionato
- asse Y del grafico con `0%` sempre visibile
- un pannello **Weekly Decomposition** in cui la larghezza delle barre è proporzionale al contributo reale su scala condivisa, senza falsi "full bar" per perdite piccole

### Verifica eseguita

Comando eseguito:

```powershell
cd trading_dashboard/frontend
npm run build
```

Esito:
- build completata con successo
- rimangono solo warning non bloccanti già presenti sul progetto (budget SCSS / CommonJS di `canvg` e `html2canvas`)

## 🎯 FIX FOLLOW-UP 4 — Signal Blotter status labels e colonna Resa adattiva

> **Contesto**: nel pannello **Segnale della Settimana / Weekly Signal** erano rimasti due problemi finali:
> - la colonna **Stato / Status** poteva mostrare stringhe raw come `blotter.status_attivo`
> - la colonna **Resa / Return** restava visibile anche quando l'ultimo venerdì non aveva ancora dati realizzati da mostrare, comprimendo inutilmente il resto della tabella

### File modificati

#### `frontend/src/app/shared/components/signal-blotter/signal-blotter.component.ts`

Correzioni applicate:

1. **Mappatura robusta dello status**

È stata aggiunta una funzione dedicata:

```typescript
getStatusLabelKey(status: string): string
```

che traduce correttamente sia gli status italiani restituiti dal backend:
- `attivo`
- `filtrato`
- `crisis`
- `no_data`

sia eventuali equivalenti inglesi:
- `active`
- `filtered`

verso le chiavi corrette del dizionario:
- `blotter.status_active`
- `blotter.status_filtered`
- `blotter.status_crisis`
- `blotter.status_no_data`

Effetto pratico:
- il blotter non mostra più chiavi raw
- la colonna **Stato / Status** visualizza sempre etichette user-friendly

2. **Colonna Resa adattiva**

È stata aggiunta la proprietà:

```typescript
hasRealizedData = false;
```

e il componente ora la ricalcola in `ngOnChanges()` verificando se almeno un segnale possiede:

```typescript
realized_return !== null && realized_return !== undefined
```

Nuovo comportamento:
- se esistono rendimenti realizzati per il venerdì selezionato, la colonna **Resa / Return** viene mostrata
- se non esiste alcun dato realizzato (tipicamente sull'ultimo venerdì disponibile), la colonna viene completamente rimossa da header e body

Effetto pratico:
- nessuna colonna vuota inutile
- la tabella respira meglio sull'ultimo venerdì

3. **Ribilanciamento larghezze tabella**

È stato aggiunto un `colgroup` con `table-layout: fixed` per stabilizzare il layout:

```html
<colgroup>
  <col class="col-ratio">
  <col class="col-pair">
  <col class="col-direction">
  <col class="col-long">
  <col class="col-tfm">
  <col class="col-bq">
  <col [class]="hasRealizedData ? 'col-status' : 'col-status-wide'">
  <col *ngIf="hasRealizedData" class="col-return">
</colgroup>
```

Comportamento:
- quando **Resa** è visibile:
  - `col-status` mantiene una larghezza standard
  - `col-return` occupa la propria colonna
- quando **Resa** è nascosta:
  - la colonna `Status` passa a `col-status-wide`
  - la larghezza liberata viene redistribuita e la tabella entra meglio nel box

Effetto pratico:
- la tabella del blotter usa meglio lo spazio disponibile
- l'interfaccia entra in modo più pulito dentro la card anche nei casi senza rendimenti realizzati

### Risultato finale atteso dopo questa correzione

Il pannello **Signal Blotter** deve ora mostrare:
- colonna **Status** con testo umano corretto, mai con chiavi raw
- colonna **Resa / Return** solo quando esistono dati da visualizzare
- tabella più equilibrata e meno compressa quando la colonna Resa non serve

### Verifica eseguita

Comando eseguito:

```powershell
cd trading_dashboard/frontend
npm run build
```

Esito:
- build completata con successo
- rimangono solo warning non bloccanti già presenti sul progetto (budget SCSS / CommonJS di `canvg` e `html2canvas`)

---

## 🎯 FIX FOLLOW-UP 3 — allineamento ETF Performance, barre TP/SL reali e guida TimesFM

> **Contesto**: dopo il polish HD il cliente ha richiesto un ultimo pass mirato:
> - valori di **Algo Return, B&H Return, Alpha e N. Trades** allineati a sinistra dentro le rispettive colonne
> - pannello **Weekly Return Decomposition** capace di evidenziare visivamente i veri trigger di **take profit / stop loss** della settimana
> - aggiornamento di `GEMINI.MD` con una guida pratica per ottenere le proiezioni **vere** di TimesFM nelle **Chronos Confidence Bands**

Questa passata mantiene invariata la logica tesi e si limita a:
- cambiare l'allineamento visuale della tabella ETF Performance
- esporre dal backend lo stato reale `tp / sl / hold` per i ticker della Weekly Decomposition
- usare quel flag nel frontend
- documentare come attivare TimesFM reale

### File modificati

#### `frontend/src/app/shared/components/etf-performance/etf-performance.component.ts`

Correzioni applicate:
- mantenuta la struttura a colonne fisse introdotta nel pass precedente
- cambiato l'allineamento delle celle numeriche da destra a sinistra
- cambiato l'allineamento anche degli header numerici tramite la classe condivisa `.num`

Dettaglio pratico:
- prima: i valori percentuali e `N. Trades` erano leggibili ma agganciati al bordo destro della colonna
- ora: partono dal lato sinistro della propria colonna, esattamente come richiesto nel mock/screenshot del cliente

Effetto visivo:
- la tabella ETF Performance appare più coerente con il layout generale della sidebar
- le metriche scorrono verticalmente in modo più naturale durante la lettura

---

#### `backend/modules/backtest/service.py`

Correzioni applicate:
- estratta una nuova helper:

```python
def _weekly_ret_with_tpsl_details(...):
```

Questa funzione riusa la stessa logica già presente nel backtest settimanale e restituisce:
- il rendimento settimanale effettivo
- lo stato del trigger:
  - `"tp"` se il take profit è stato colpito
  - `"sl"` se lo stop loss è stato colpito
  - `"hold"` se nessuna barriera è stata toccata e la posizione è stata tenuta fino a fine settimana

La funzione esistente:

```python
def _weekly_ret_with_tpsl(...):
```

non viene rimossa: ora diventa un wrapper che ritorna solo il rendimento, così il resto del backtest non cambia comportamento.

Effetto pratico:
- il backend può finalmente distinguere se il rendimento settimanale di un ticker è nato da:
  - take profit reale
  - stop loss reale
  - normale chiusura a fine settimana

---

#### `backend/modules/analytics/service.py`

Correzioni applicate nel metodo:

```python
def get_weekly_decomposition(db: Session) -> dict:
```

Nuova logica:
- import dei helper dal backtest:
  - `_get_all_prices`
  - `_get_fridays`
  - `_weekly_ret`
  - `_weekly_ret_with_tpsl_details`
- uso esplicito dei parametri default della tesi:
  - `DEFAULT_K_UP`
  - `DEFAULT_K_DOWN`
- ricostruzione della volatilità settimanale (`weekly_sigma`) per ogni ticker attivo sullo stesso schema del backtest
- per ogni ticker attivo dell'ultima settimana completata:
  - se esiste una sigma valida, viene valutato il trigger reale TP/SL intra-week
  - altrimenti il ticker viene marcato come `"hold"`

Campo aggiunto alla risposta:

```python
"trigger_state": "tp" | "sl" | "hold"
```

Effetto pratico:
- il pannello Weekly Return Decomposition non è più solo estetico
- ora riflette davvero la logica delle barriere della tesi per l'ultima settimana disponibile

---

#### `backend/modules/analytics/schemas.py`

Correzioni applicate:
- aggiunto il campo:

```python
trigger_state: str = "hold"
```

al modello Pydantic `ContributionItem`

Effetto pratico:
- l'endpoint `/api/analytics/weekly-decomposition` espone ufficialmente il nuovo attributo nel response model

---

#### `frontend/src/app/core/models/analytics.model.ts`

Correzioni applicate:
- aggiunto il nuovo campo al model TypeScript:

```typescript
trigger_state: 'tp' | 'sl' | 'hold';
```

Effetto pratico:
- il frontend può usare in modo type-safe lo stato restituito dal backend

---

#### `frontend/src/app/shared/components/weekly-decomposition/weekly-decomposition.component.ts`

Correzioni applicate:
- la barra ora legge `item.trigger_state`
- nuovo comportamento visivo:
  - se `trigger_state === 'tp'` → barra larga `100%` e completamente verde
  - se `trigger_state === 'sl'` → barra larga `100%` e completamente rossa
  - se `trigger_state === 'hold'` → barra proporzionale come prima
- aggiunte le classi dedicate:
  - `.bar-fill.trigger-tp`
  - `.bar-fill.trigger-sl`

Logica lato component:

```typescript
if (item.trigger_state === 'tp' || item.trigger_state === 'sl') {
  return 100;
}
```

Effetto pratico:
- quando un ticker ha davvero toccato il take profit della settimana, la barra è immediatamente riconoscibile come evento "chiuso bene"
- quando ha davvero toccato lo stop loss, la barra è immediatamente riconoscibile come evento "chiuso male"
- i ticker senza barriera restano comparabili visivamente tramite la larghezza proporzionale

---

## 📡 Guida operativa — Come attivare le proiezioni vere di TimesFM nelle Chronos Confidence Bands

### Situazione attuale

Il pannello **Chronos Confidence Bands** legge il valore `tfm_t5` dall'`InferenceCache`.

Se TimesFM **non** è disponibile localmente:
- il backend usa il fallback OLS
- il campo `tfm_t5` viene comunque popolato
- la dashboard continua a funzionare
- ma il triangolo/proiezione TFM **non** rappresenta l'inferenza reale del modello TimesFM

Se TimesFM **è** disponibile localmente e le inferenze vengono ricomputate:
- `tfm_t1`, `tfm_t5`, `tfm_t20` diventano forecast reali TimesFM
- le **Chronos Confidence Bands** continuano a mostrare la banda Chronos
- ma la proiezione/triangolo TFM sovrapposto diventa finalmente **quello reale**

### Prerequisiti

Sul PC del cliente devono essere disponibili:

1. Le dipendenze Python già previste dal backend:

```powershell
pip install -r trading_dashboard\backend\requirements.txt
```

`requirements.txt` contiene già:
- `timesfm>=1.2.0`
- `torch>=2.1.0`

2. Il checkpoint locale di TimesFM

Percorso atteso dal backend:

```env
TIMESFM_CHECKPOINT_PATH=~/.cache/timesfm/google--timesfm-2.0-200m-pytorch
```

Su Windows, in pratica, il checkpoint deve essere disponibile sotto la cache locale dell'utente oppure in un path esplicito passato nel `.env`.

### Come attivarlo operativamente

#### Step 1 — Verificare / impostare il checkpoint

Nel file `.env` assicurarsi che esista:

```env
TIMESFM_CHECKPOINT_PATH=<path locale al checkpoint TimesFM>
```

Esempio Windows:

```env
TIMESFM_CHECKPOINT_PATH=C:\Users\<USER>\.cache\timesfm\google--timesfm-2.0-200m-pytorch
```

#### Step 2 — Riavviare il backend

```powershell
cd trading_dashboard\backend
python main.py
```

#### Step 3 — Forzare la ricomputazione delle inferenze proxy

Chiamare l'endpoint:

```powershell
curl -X POST http://localhost:8000/api/inference/recompute
```

oppure via browser/Swagger/FastAPI docs.

### Cosa fa `POST /api/inference/recompute`

L'endpoint:
- individua i venerdì dove i dati TFM correnti sono ancora proxy/fallback
- elimina quei record dall'`InferenceCache`
- richiama il flusso di aggiornamento inferenze
- se il checkpoint TimesFM è disponibile, ricalcola `tfm_t1`, `tfm_t5`, `tfm_t20` con il **modello vero**

### Risultato atteso nella dashboard

Dopo la ricomputazione:
- il pannello **Chronos Confidence Bands** continuerà a usare le bande Chronos come prima
- ma:
  - `TFM t+5`
  - `TFM projection`
  - triangolo rialzista/ribassista

rifletteranno il forecast **reale** di TimesFM

### Fallback se TimesFM non è disponibile

Se il checkpoint manca o il caricamento fallisce:
- il backend non si rompe
- la dashboard continua a funzionare
- viene usato il fallback OLS già integrato

Questa distinzione è importante:
- **Chronos band** = sempre banda Chronos
- **overlay/proiezione TFM** = reale solo se TimesFM è attivo e le inferenze sono state ricomputate

---

### Risultato finale atteso dopo queste correzioni

La dashboard deve ora presentare:
- tabella ETF Performance con valori metrici allineati a sinistra nelle rispettive colonne
- Weekly Return Decomposition capace di distinguere visivamente:
  - TP reale → barra piena verde
  - SL reale → barra piena rossa
  - hold → barra proporzionale
- `GEMINI.MD` aggiornato anche con la procedura per trasformare l'overlay TFM delle Chronos Bands da fallback a forecast reale

### Verifica eseguita

Comando eseguito:

```powershell
cd trading_dashboard/frontend
npm run build
```

Esito:
- build completata con successo
- rimangono solo warning non bloccanti già presenti sul progetto (budget SCSS / CommonJS di `canvg` e `html2canvas`)

---

## 🎯 FIX FOLLOW-UP 2 — HD polish, allineamenti e popup laterali

> **Contesto**: dopo il ripristino i18n restavano alcuni problemi puramente visuali nella dashboard:
> - colonne numeriche non perfettamente allineate nella tabella ETF Performance
> - `weekly_decomp.friday` mostrato raw nel pannello Weekly Decomposition
> - card "Interactive Parameters" troppo vicina ai bordi laterali
> - tooltip informativi della colonna destra che uscivano dallo schermo
> - interfaccia percepita come troppo compatta
> - popup del glossario ETF troppo piccolo

Le modifiche sotto sono un **secondo pass di UI polish** e non cambiano alcuna logica di trading, backtest o inferenza.

### File modificati

#### `frontend/src/app/shared/components/etf-performance/etf-performance.component.ts`

Correzioni applicate:
- aggiunto `colgroup` alla tabella per dare larghezze stabili alle 5 colonne
- impostato `table-layout: fixed`
- assegnate larghezze dedicate:
  - ticker `16%`
  - metriche numeriche `24%`
  - numero trade `12%`
- aumentato leggermente il padding di header e celle
- tolto il `:` duplicato dal footer periodo, lasciando il testo guidato dalla traduzione

Effetto pratico:
- le colonne numeriche ora si leggono verticalmente allineate
- header e righe hanno una griglia visiva più pulita

---

#### `frontend/src/app/shared/components/weekly-decomposition/weekly-decomposition.component.ts`

Correzioni applicate:
- mantenuta la label tradotta `weekly_decomp.friday`
- aumentato lo spacing tra ticker, barra centrale e rendimento finale
- reso il track centrale più leggibile con:
  - `border-radius` pieno
  - sfondo indaco tenue
  - bordo leggero
- trasformato i fill positivi/negativi in gradienti verdi/rossi più leggibili
- allargata la colonna del rendimento finale
- aggiunto un piccolo padding laterale interno al blocco

Effetto pratico:
- sparisce il raw key `weekly_decomp.friday`
- la gerarchia visiva tra ticker, barra e rendimento diventa molto più razionale

---

#### `frontend/src/app/core/utils/translations.ts`

Correzioni applicate:
- aggiunte le chiavi mancanti:
  - `weekly_decomp.friday` in IT
  - `weekly_decomp.friday` in EN

Valori inseriti:
- IT: `Settimana:`
- EN: `Week:`

Effetto pratico:
- il sottotitolo del pannello Weekly Decomposition mostra finalmente testo umano e non la chiave interna

---

#### `frontend/src/app/shared/components/param-sidebar/param-sidebar.component.ts`

Correzioni applicate:
- aumentato il padding della card parametri a `22px 24px`

Effetto pratico:
- titoli, descrizioni, slider, hint e bottone reset non partono più attaccati ai bordi laterali
- la card "Interactive Parameters" respira meglio

---

#### `frontend/src/app/shared/components/info-tooltip/info-tooltip.component.ts`

Problema risolto:
- i tooltip dei box laterali, essendo assoluti con `left: -8px`, potevano uscire dallo schermo sul lato destro

Correzioni applicate:
- introdotta logica `open()` / `close()` nel componente
- il componente ora misura la posizione orizzontale dell'host con `getBoundingClientRect()`
- se il popup supererebbe il bordo destro del viewport, applica automaticamente la classe `align-right`
- il popup usa ora:
  - `width: min(360px, calc(100vw - 24px))`
  - `max-width: calc(100vw - 24px)`

Effetto pratico:
- i popup informativi della sidebar si riallineano verso sinistra quando serve
- il contenuto non esce più fuori schermo

---

#### `frontend/src/app/shared/components/etf-glossary/etf-glossary.component.ts`

Correzioni applicate:
- aumentata la larghezza del popup hover ETF a `min(360px, calc(100vw - 32px))`
- aumentati padding, ombra e border-radius
- ingranditi i font di:
  - titolo
  - descrizione
  - holdings
- aumentato il line-height per una lettura più "HD"

Effetto pratico:
- passando il mouse sugli ETF il popup è più grande, più leggibile e più professionale

---

#### `frontend/src/app/pages/dashboard/dashboard.component.scss`

Correzioni applicate:
- resa la dashboard più ampia e ariosa:
  - `max-width: 1920px`
  - `margin: 0 auto`
- aumentati padding e spaziature globali:
  - header da `18px 28px` a `20px 32px`
  - main grid da `18px 28px` a `20px 32px`
  - gap principali leggermente aumentati
- allargata la sidebar:
  - da `360px` a `384px`
- aumentato leggermente:
  - font del titolo
  - font del sottotitolo
  - padding delle card
  - dimensione dei heading/note

Effetto pratico:
- l'intera interfaccia risulta più "HD", meno compressa e più leggibile su schermi grandi

---

### Risultato finale atteso dopo queste correzioni

La dashboard deve ora presentare:
- tabella ETF Performance con colonne numeriche ordinate e leggibili
- Weekly Decomposition con sottotitolo tradotto e separazione visiva più pulita
- Interactive Parameters con margini laterali corretti
- tooltip laterali che non escono più dallo schermo
- glossario ETF con popup hover più grande e più leggibile
- layout complessivo più spazioso e più pulito in ottica HD

### Verifica eseguita

Comando eseguito:

```powershell
cd trading_dashboard/frontend
npm run build
```

Esito:
- build completata con successo
- rimangono solo warning non bloccanti già presenti sul progetto (budget SCSS / CommonJS di `canvg` e `html2canvas`)

---

## 🌲 STRUTTURA DEL PROGETTO

```text
tesi_trading_dashboard/           # Root del progetto
├── .env                          # Ambiente configurazione
├── config.py                     # Configurazione globale
├── CONTESTO.md                   # Contesto tesi
├── GEMINI.md                     # Guida documentazione (questo file)
├── TESI DATI PULITI/             # Dataset e modelli (Read-Only)
│   ├── Dataset/                  # File modelli (.pkl, .parquet)
│   ├── PLOTS/                    # Grafici analisi training
│   ├── requirements.txt          # Dipendenze ambiente training
│   ├── TESI_DATI_PULITI_FINALE.ipynb # Notebook originale tesi
│   └── THESIS_CLEAN_DATA_FINAL.ipynb # Notebook tradotto inglese
└── trading_dashboard/            # Cartella applicazione live
    ├── .env                      # Configurazione locale dashboard
    ├── backend/                  # API FastAPI (Python)
    │   ├── main.py               # Punto ingresso applicazione
    │   ├── config.py             # Parametri e percorsi backend
    │   ├── requirements.txt      # Dipendenze Python backend
    │   ├── database/             # Strato persistenza dati
    │   │   ├── connection.py     # Connessione database SQLite
    │   │   └── models.py         # Modelli tabelle database
    │   └── modules/              # Moduli logica business
    │       ├── analytics/        # Calcoli pannelli grafici
    │       ├── backtest/         # Motore simulazione storica
    │       ├── eodhd/            # Integrazione dati macro
    │       ├── features/         # Calcolo indicatori matematici
    │       ├── hmm/              # Modello stati mercato
    │       ├── hrp/              # Ottimizzazione pesi portafoglio
    │       ├── inference/        # Gestione predizioni AI
    │       ├── market_data/      # Recupero prezzi realtime
    │       ├── meta_labeler/     # Classificatore qualità segnali
    │       ├── scheduler/        # Gestione task periodici
    │       └── signals/          # Generazione segnali settimanali
    └── frontend/                 # Interfaccia Angular (TypeScript)
        ├── angular.json          # Configurazione build Angular
        ├── package.json          # Dipendenze e script frontend
        ├── tsconfig.json         # Configurazione TypeScript
        └── src/                  # Codice sorgente frontend
            ├── index.html        # Pagina HTML principale
            ├── main.ts           # Entry point Angular
            ├── styles.scss       # Design system globale
            └── app/              # Logica applicativa Angular
                ├── app.component.ts # Componente radice interfaccia
                ├── core/         # Servizi e modelli globali
                ├── pages/        # Schermate principali (Dashboard)
                └── shared/       # Componenti UI atomici
```

---

## 📦 AGGIORNAMENTO REPOSITORY E DOCKERIZZAZIONE (10 Maggio 2026)

### 1. Stato del Repository GitHub
Il repository è stato ripulito e preparato per il push su:
`https://github.com/SerGOLD02/msc-algo-trading-system.git`

**File inclusi nel commit:**
- **Backend**: Tutta la logica FastAPI, inclusi il nuovo `live_engine.py` e il `Dockerfile`.
- **Frontend**: Sorgenti Angular 21, configurazione Nginx e `Dockerfile`.
- **Docker**: `docker-compose.yml` per l'orchestrazione completa.
- **Modelli AI**: `LGB_FINAL_MODEL.pkl` (~179KB) e `HMM_MODEL.pkl` (~2KB) caricati correttamente.
- **Notebook**: Versioni integrale e tradotta della tesi (`.ipynb`).

**File esclusi (Sicurezza e Licenze):**
- Ambienti virtuali (`.venv`, `.venv_linux`, `node_modules`).
- File di configurazione sensibili (`*.env`).
- Database locali (`trading.db`).
- **Dati proprietari Bloomberg**: `DATI BLOOMBERG COMPLETI.xlsx` rimosso dalla staging area.

### 2. Stato della Dockerizzazione
Il sistema è ora pronto per essere eseguito in container isolati:

- **Backend**: Immagine basata su `python:3.10-slim`. Le dipendenze includono ora `pandas_market_calendars` per supportare il nuovo motore operativo.
- **Frontend**: Build multi-stage con Node 20 e serving tramite Nginx.
- **Reverse Proxy**: Nginx è configurato per inoltrare le chiamate `/api/*` al servizio backend sulla porta 8000.
- **Volume Mount**: Il dataset della tesi viene montato in sola lettura (`ro`) dal percorso relativo `../TESI DATI PULITI/Dataset`, permettendo ai modelli di rimanere fuori dall'immagine Docker.

### 3. Azioni Finali per l'Utente
Per avviare l'intero ecosistema via Docker:
```bash
cd trading_dashboard
docker-compose build
docker-compose up
```
