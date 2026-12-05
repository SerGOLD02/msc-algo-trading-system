"""
Daily Equity Curve Update (Lightweight + YTD Backfill)
------------------------------------------------------
Ricostruisce i punti giornalieri intra-settimana da inizio anno (YTD) fino
all'ultimo venerdì usando `trading.db` in sola lettura (`price_cache` + pesi
settimanali), e fa append dei giorni successivi all'ultimo venerdì via `yfinance`.

- NON modifica il database SQLite (`trading.db`)
- NON esegue inferenze TFM/Chronos/XGBoost/LGBM
- Aggiorna solo `mock-data.ts` per la visualizzazione della equity curve
"""

import json
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import yfinance as yf

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = REPO_ROOT / "trading_dashboard" / "backend"
DB_PATH = BACKEND_DIR / "database" / "trading.db"
MOCK_DATA_PATH = REPO_ROOT / "trading_dashboard" / "frontend" / "src" / "app" / "core" / "utils" / "mock-data.ts"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def load_mock_data(path: Path) -> tuple[str, dict, str]:
    text = path.read_text(encoding="utf-8")
    start = text.index("{")
    end = text.rindex("}") + 1
    return text[:start], json.loads(text[start:end]), text[end:]


def save_mock_data(path: Path, prefix: str, data: dict, suffix: str) -> None:
    dumped = json.dumps(data, indent=2, ensure_ascii=False)
    path.write_text(f"{prefix}{dumped}{suffix}", encoding="utf-8")


def get_weights_from_signals(signals: list[dict]) -> dict[str, float]:
    weights: dict[str, float] = {}
    for sig in signals:
        ticker = sig.get("ticker") or sig.get("etf") or sig.get("symbol")
        w = float(sig.get("weight", 0.0) or 0.0)
        is_active = sig.get("is_active", w > 0)
        if ticker and is_active and w > 0:
            weights[ticker] = weights.get(ticker, 0.0) + w
    return weights


def fetch_yfinance_closes(tickers: list[str], start_date: str) -> pd.DataFrame:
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


def load_db_prices(conn: sqlite3.Connection, tickers: list[str], start_date: str) -> pd.DataFrame:
    if not tickers:
        return pd.DataFrame()
    placeholders = ",".join("?" for _ in tickers)
    query = f"""
        SELECT date, ticker, close
        FROM price_cache
        WHERE ticker IN ({placeholders}) AND date >= ?
        ORDER BY date ASC
    """
    df = pd.read_sql_query(query, conn, params=[*tickers, start_date])
    if df.empty:
        return pd.DataFrame()
    pivoted = df.pivot(index="date", columns="ticker", values="close").sort_index()
    return pivoted.ffill()


def upsert_series_point(series: list[dict], date_str: str, point: dict) -> None:
    for idx, item in enumerate(series):
        if item.get("date") == date_str:
            series[idx] = point
            return
    series.append(point)


def backfill_ytd_from_db(data: dict) -> tuple[bool, str, dict[str, float]]:
    """Ricostruisce i punti giornalieri intra-settimana da inizio anno usando trading.db (read-only)."""
    if not DB_PATH.exists():
        return False, "", {}

    from config import DEFAULT_BET_QUALITY
    from database.connection import SessionLocal
    from modules.signals.service import get_weekly_signals

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    db_session = SessionLocal()
    try:
        default_series = data.get("defaultBacktest", {}).get("series", [])
        if not default_series:
            return False, "", {}

        # Punti settimanali ufficiali presenti in defaultBacktest
        weekly_points = {p["date"]: p for p in default_series}
        fridays = sorted(
            [r[0] for r in conn.execute("SELECT DISTINCT friday_date FROM backtest_results ORDER BY friday_date").fetchall()]
        )
        if not fridays:
            return False, "", {}

        # Calcola i pesi settimanali per ogni venerdì da inizio anno
        weekly_weights: dict[str, dict[str, float]] = {}
        all_tickers: set[str] = set()
        for fri in fridays:
            try:
                sig_res = get_weekly_signals(db_session, fri, DEFAULT_BET_QUALITY)
                w = get_weights_from_signals(sig_res.get("signals", []))
                if w:
                    weekly_weights[fri] = w
                    all_tickers.update(w.keys())
            except Exception:
                continue

        if not all_tickers:
            return False, fridays[-1], {}

        prices_df = load_db_prices(conn, sorted(all_tickers), fridays[0])
        if prices_df.empty:
            return False, fridays[-1], weekly_weights.get(fridays[-1], {})

        updated = False
        for i in range(len(fridays) - 1):
            fri_start = fridays[i]
            fri_end = fridays[i + 1]
            weights = weekly_weights.get(fri_start)
            base_point = weekly_points.get(fri_start)
            if not weights or not base_point or fri_start not in prices_df.index:
                continue

            base_val = float(base_point["portfolio_value"])
            intra_dates = [d for d in prices_df.index if fri_start < d < fri_end]
            for d in intra_dates:
                port_ret = 0.0
                valid_w = 0.0
                for ticker, w in weights.items():
                    if ticker in prices_df.columns:
                        p0 = prices_df.loc[fri_start, ticker]
                        pd_val = prices_df.loc[d, ticker]
                        if pd.notna(p0) and pd.notna(pd_val) and p0 > 0:
                            port_ret += w * (float(pd_val) / float(p0) - 1.0)
                            valid_w += w
                if valid_w > 0:
                    point = {
                        "date": d,
                        "portfolio_value": round(base_val * (1.0 + port_ret), 6),
                        "weekly_return": round(port_ret, 6),
                        "regime": base_point.get("regime", 0),
                        "decay_value": base_point.get("decay_value", 1.0),
                        "n_trades": base_point.get("n_trades", len(weights)),
                        "is_crisis": base_point.get("is_crisis", False),
                    }
                    upsert_series_point(default_series, d, point)
                    updated = True

        default_series.sort(key=lambda x: x["date"])
        last_fri = fridays[-1]
        return updated, last_fri, weekly_weights.get(last_fri, {})
    finally:
        db_session.close()
        conn.close()


def main() -> int:
    if not MOCK_DATA_PATH.exists():
        print(f"File non trovato: {MOCK_DATA_PATH}", file=sys.stderr)
        return 1

    prefix, data, suffix = load_mock_data(MOCK_DATA_PATH)

    # 1. Backfill YTD regressivo da trading.db (read-only)
    updated_ytd, last_fri, last_weights = backfill_ytd_from_db(data)

    # Fallback se DB non disponibile o vuoto
    if not last_fri:
        weekly_signals = data.get("weeklySignals", {})
        if not weekly_signals:
            print("Nessun dato in weeklySignals, uscita.")
            return 0
        last_fri = sorted(weekly_signals.keys())[-1]
        last_weights = get_weights_from_signals(weekly_signals[last_fri].get("signals", []))

    # 2. Append live da yfinance per i giorni successivi all'ultimo venerdì
    updated_live = False
    if last_weights:
        vwce_ticker = "VWCE.DE"
        tickers_to_fetch = sorted(set(list(last_weights.keys()) + [vwce_ticker]))
        closes = fetch_yfinance_closes(tickers_to_fetch, last_fri)
        if not closes.empty and last_fri in closes.index:
            default_series = data.get("defaultBacktest", {}).get("series", [])
            base_point = next((p for p in default_series if p.get("date") == last_fri), None)
            if base_point:
                base_val = float(base_point["portfolio_value"])
                new_dates = [d for d in closes.index if d > last_fri]
                for d in new_dates:
                    port_ret = 0.0
                    valid_w = 0.0
                    for ticker, w in last_weights.items():
                        if ticker in closes.columns:
                            p0 = closes.loc[last_fri, ticker]
                            pd_val = closes.loc[d, ticker]
                            if pd.notna(p0) and pd.notna(pd_val) and p0 > 0:
                                port_ret += w * (float(pd_val) / float(p0) - 1.0)
                                valid_w += w
                    if valid_w > 0:
                        point = {
                            "date": d,
                            "portfolio_value": round(base_val * (1.0 + port_ret), 6),
                            "weekly_return": round(port_ret, 6),
                            "regime": base_point.get("regime", 0),
                            "decay_value": base_point.get("decay_value", 1.0),
                            "n_trades": base_point.get("n_trades", len(last_weights)),
                            "is_crisis": base_point.get("is_crisis", False),
                        }
                        upsert_series_point(default_series, d, point)
                        updated_live = True

                    if vwce_ticker in closes.columns:
                        vwce_val = closes.loc[d, vwce_ticker]
                        if pd.notna(vwce_val):
                            vwce_series = data.get("vwceBacktest", {}).get("series", [])
                            upsert_series_point(vwce_series, d, {"date": d, "value": float(vwce_val)})
                            vwce_series.sort(key=lambda x: x["date"])
                            updated_live = True

                default_series.sort(key=lambda x: x["date"])

    if updated_ytd or updated_live:
        default_series = data.get("defaultBacktest", {}).get("series", [])
        if default_series:
            data["defaultBacktest"]["total_return"] = round(float(default_series[-1]["portfolio_value"]) - 1.0, 6)
        save_mock_data(MOCK_DATA_PATH, prefix, data, suffix)
        print(f"Aggiornamento completato (YTD backfill={updated_ytd}, live append={updated_live}).")
    else:
        print("Nessuna modifica applicata.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
