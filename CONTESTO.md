# CONTESTO.MD — Guida di Sistema alla Trading Dashboard (Progetto di Tesi)

Questo documento serve a fornire il contesto completo, architettonico e filosofico del progetto. È la risorsa primaria per qualsiasi agente AI o sviluppatore che debba operare su questa codebase.

---

## 🎓 1. NATURA DEL PROGETTO
Il progetto rappresenta una **tesi magistrale in Finanza Quantitativa**. Lo scopo è l'implementazione di un algoritmo di trading settimanale su un universo di 30 ETF americani, basato su un approccio multi-layer che combina Machine Learning (LightGBM), Deep Learning (TimesFM, Chronos), Probabilistic Modeling (HMM) e Portfolio Optimization (HRP).

### Il "Vero" Progetto (Notebooks)
Il cuore pulsante della ricerca è contenuto nella cartella `TESI DATI PULITI/`:
*   **`TESI_DATI_PULITI_FINALE.ipynb`**: È il notebook originale e definitivo. Contiene tutto il processo: dall'estrazione dati Bloomberg (2004-2025) al feature engineering, al training dei modelli e alla validazione storica.
*   **`THESIS_CLEAN_DATA_FINAL.ipynb`**: È la versione tradotta integralmente in inglese del notebook sopra citato, destinata alla consegna accademica internazionale.

**Regola d'oro**: Questi notebook sono il riferimento teorico e pratico. Qualsiasi logica implementata nel software deve essere conforme a quanto documentato nei notebook.

---

## 🏗️ 2. ARCHITETTURA DEL SISTEMA
Mentre i notebook rappresentano la fase di ricerca, la cartella `trading_dashboard/` contiene l'**implementazione operativa**. Il sistema è progettato per essere un'interfaccia professionale che permette di monitorare l'algoritmo in tempo reale.

### I Componenti:
1.  **Backend (FastAPI + Python)**:
    *   Gestisce la pipeline di inferenza settimanale.
    *   Interfaccia i modelli pre-addestrati (LightGBM, HMM).
    *   Esegue lo scheduler (APScheduler) per il refresh dei prezzi ogni 2 minuti e la pipeline del venerdì sera.
    *   Espone API REST per il frontend.
2.  **Frontend (Angular 21 + TypeScript)**:
    *   Dashboard professionale ad alta densità informativa.
    *   Visualizzazione dell'Equity Curve (ECharts) con confronto benchmark.
    *   Gestione multilingua (IT/EN) integrata.
3.  **Database (SQLite)**:
    *   `trading.db`: Utilizzato come strato di persistenza e cache.
    *   Memorizza i prezzi storici di Yahoo Finance, i risultati dei backtest e le inferenze calcolate.
    *   **Importanza**: Serve a "alleggerire" il sistema; una volta che un dato (come un'inferenza TimesFM) è calcolato o caricato dai notebook, viene cachato qui per non dover rieseguire pesanti calcoli ogni volta.

---

## 🧠 3. LOGICA DELL'ALGORITMO (I 5 LAYER)
Il sistema replica fedelmente i 5 livelli decisionali della tesi:

1.  **Layer 1 — Direzionalità (TimesFM)**: Previsione a 5 giorni sui 20 ratio di forza relativa.
2.  **Layer 2 — Filtro Qualità (LightGBM Meta-Labeler)**: Valuta la probabilità che il segnale del Layer 1 sia corretto. Solo i trade con Bet Quality > 50% (default) passano.
3.  **Layer 3 — Regime Detection (HMM)**: Classifica il mercato in 5 stati. Se lo stato è "Crisis" (Stato 4), l'algoritmo sospende il trading normale e attiva il **Crisis Basket** (protezione).
4.  **Layer 4 — Position Sizing (HRP)**: Distribuisce i pesi tra i ticker attivi usando l'Hierarchical Risk Parity per minimizzare il rischio di portafoglio.
5.  **Layer 5 — Risk Management (Sigmoid Decay)**: Riduce l'esposizione totale del portafoglio se la correlazione media tra gli ETF dell'universo aumenta eccessivamente.

---

## 🚨 4. REGOLE CRITICHE PER L'AGENTE
Se stai lavorando su questo progetto, devi rispettare questi vincoli immutabili:

*   **Niente Retraining**: I modelli (`LGB_FINAL_MODEL`, `HMM_MODEL.pkl`, ecc.) sono stati addestrati su dati Bloomberg non più accessibili. Non devono essere riaddestrati. Vengono caricati solo per **inferenza**.
*   **Anti Look-ahead Bias**: Tutte le feature devono avere un **lag di +1**. Il segnale generato il venerdì deve basarsi solo su informazioni disponibili fino a quel momento.
*   **Ordine delle Feature**: LightGBM richiede 174 feature in un ordine specifico. Questo ordine è sacro e definito nel file `DATASET_INFERENCE_READY.parquet`.
*   **Calendario Operativo**: Il sistema opera solo sui **venerdì operativi** (NYSE aperto). Se il venerdì è festivo, il segnale viene saltato (come da logica tesi).
*   **Sincronia IT/EN**: Qualsiasi modifica testuale al frontend deve essere riflessa in `translations.ts` sia in `IT` che in `EN`.

---

## 📂 5. MAPPATURA CARTELLE (RAPIDA)
*   `TESI DATI PULITI/Dataset/`: Contiene i "mattoni" (file .pkl, .parquet) esportati dal notebook core.
*   `trading_dashboard/backend/modules/`: Qui risiede la logica business divisa per domini (backtest, hmm, inference, etc.).
*   `trading_dashboard/frontend/src/app/shared/components/`: Tutti i componenti visuali atomici (grafici, tabelle, tooltip).

---

## 📈 6. OBIETTIVO FINALE
Fornire uno strumento di supporto alle decisioni che trasformi una ricerca accademica complessa in una dashboard operativa, fluida e visivamente impeccabile, garantendo al contempo il rigore matematico del backtest originale.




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

