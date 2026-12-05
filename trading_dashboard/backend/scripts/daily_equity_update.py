"""
Daily Equity Curve Update (Lightweight)
---------------------------------------
Aggiorna quotidianamente (lun-ven) la sola visualizzazione della equity curve
in `mock-data.ts` facendo append dei punti giornalieri tra un venerdì e l'altro.

- NON modifica il database SQLite (`trading.db`)
- NON esegue inferenze TFM/Chronos/XGBoost/LGBM
- Mantiene congelati i pesi e i segnali dell'ultimo venerdì (`weeklySignals[last_fri]`)
"""

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import yfinance as yf

REPO_ROOT = Path(__file__).resolve().parents[3]
MOCK_DATA_PATH = REPO_ROOT / "trading_dashboard" / "frontend" / "src" / "app" / "core" / "utils" / "mock-data.ts"


def load_mock_data(path: Path) -> tuple[str, dict, str]:
    text = path.read_text(encoding="utf-8")
    start = text.index("{")
    end = text.rindex("}") + 1
    prefix = text[:start]
    suffix = text[end:]
    data = json.loads(text[start:end])
    return prefix, data, suffix


def save_mock_data(path: Path, prefix: str, data: dict, suffix: str) -> None:
    dumped = json.dumps(data, indent=2, ensure_ascii=False)
    path.write_text(f"{prefix}{dumped}{suffix}", encoding="utf-8")


def get_active_weights(data: dict, last_fri: str) -> dict[str, float]:
    signals_block = data.get("weeklySignals", {}).get(last_fri, {})
    signals = signals_block.get("signals", [])
    weights: dict[str, float] = {}
    for sig in signals:
        ticker = sig.get("ticker") or sig.get("etf") or sig.get("symbol")
        w = float(sig.get("weight", 0.0) or 0.0)
        is_active = sig.get("is_active", w > 0)
        if ticker and is_active and w > 0:
            weights[ticker] = weights.get(ticker, 0.0) + w
    return weights


def fetch_daily_closes(tickers: list[str], start_date: str) -> pd.DataFrame:
    if not tickers:
        return pd.DataFrame()
    end_date = (datetime.utcnow() + timedelta(days=1)).strftime("%Y-%m-%d")
    raw = yf.download(
        tickers=tickers,
        start=start_date,
        end=end_date,
        interval="1d",
        progress=False,
        auto_adjust=True,
    )
    if raw.empty:
        return pd.DataFrame()
    if isinstance(raw.columns, pd.MultiIndex):
        closes = raw["Close"]
    else:
        closes = raw[["Close"]].rename(columns={"Close": tickers[0]})
    closes.index = pd.to_datetime(closes.index).strftime("%Y-%m-%d")
    return closes.ffill()


def upsert_series_point(series: list[dict], date_str: str, point: dict) -> None:
    for idx, item in enumerate(series):
        if item.get("date") == date_str:
            series[idx] = point
            return
    series.append(point)
    series.sort(key=lambda x: x["date"])


def main() -> int:
    if not MOCK_DATA_PATH.exists():
        print(f"File non trovato: {MOCK_DATA_PATH}", file=sys.stderr)
        return 1

    prefix, data, suffix = load_mock_data(MOCK_DATA_PATH)
    weekly_signals = data.get("weeklySignals", {})
    if not weekly_signals:
        print("Nessun dato in weeklySignals, uscita.")
        return 0

    last_fri = sorted(weekly_signals.keys())[-1]
    weights = get_active_weights(data, last_fri)
    if not weights:
        print(f"Nessun peso attivo per {last_fri}, uscita.")
        return 0

    vwce_ticker = "VWCE.DE"
    tickers_to_fetch = sorted(set(list(weights.keys()) + [vwce_ticker]))
    closes = fetch_daily_closes(tickers_to_fetch, last_fri)
    if closes.empty or last_fri not in closes.index:
        print(f"Dati yfinance non disponibili a partire da {last_fri}.")
        return 0

    # Trova il valore base di defaultBacktest all'ultimo venerdì
    default_series = data.get("defaultBacktest", {}).get("series", [])
    base_point = next((p for p in default_series if p.get("date") == last_fri), None)
    if not base_point:
        print(f"Punto base {last_fri} non trovato in defaultBacktest.series.")
        return 0

    base_value = float(base_point["portfolio_value"])
    base_regime = base_point.get("regime", 0)
    base_decay = base_point.get("decay_value", 1.0)
    base_trades = base_point.get("n_trades", len(weights))
    base_crisis = base_point.get("is_crisis", False)

    new_dates = [d for d in closes.index if d > last_fri]
    if not new_dates:
        print("Nessun nuovo giorno lavorativo da aggiungere.")
        return 0

    updated = False
    for d in new_dates:
        port_ret = 0.0
        valid_weights = 0.0
        for ticker, w in weights.items():
            if ticker in closes.columns:
                p0 = closes.loc[last_fri, ticker]
                pd_val = closes.loc[d, ticker]
                if pd.notna(p0) and pd.notna(pd_val) and p0 > 0:
                    port_ret += w * (float(pd_val) / float(p0) - 1.0)
                    valid_weights += w

        if valid_weights > 0:
            new_val = round(base_value * (1.0 + port_ret), 6)
            point = {
                "date": d,
                "portfolio_value": new_val,
                "weekly_return": round(port_ret, 6),
                "regime": base_regime,
                "decay_value": base_decay,
                "n_trades": base_trades,
                "is_crisis": base_crisis,
            }
            upsert_series_point(default_series, d, point)
            updated = True

        # Aggiorna anche VWCE benchmark se disponibile
        if vwce_ticker in closes.columns:
            vwce_val = closes.loc[d, vwce_ticker]
            if pd.notna(vwce_val):
                vwce_series = data.get("vwceBacktest", {}).get("series", [])
                upsert_series_point(vwce_series, d, {"date": d, "value": float(vwce_val)})
                updated = True

    if updated:
        # Aggiorna total_return di defaultBacktest
        if default_series:
            last_val = float(default_series[-1]["portfolio_value"])
            data["defaultBacktest"]["total_return"] = round(last_val - 1.0, 6)
        save_mock_data(MOCK_DATA_PATH, prefix, data, suffix)
        print(f"Aggiornamento giornaliero completato: aggiunti/aggiornati {len(new_dates)} giorni dopo {last_fri}.")
    else:
        print("Nessuna modifica applicata.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
