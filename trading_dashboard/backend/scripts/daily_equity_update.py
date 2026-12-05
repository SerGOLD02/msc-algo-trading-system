"""
Daily Equity Curve Update (Lightweight + YTD Backfill)
------------------------------------------------------
Ricostruisce i punti giornalieri intra-settimana da inizio anno (YTD) fino
all'ultimo venerdì usando `trading.db` in sola lettura (`sqlite3` puro, zero
dipendenze ML/FastAPI), e fa append dei giorni successivi all'ultimo venerdì
via `yfinance`.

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

REPO_ROOT = Path(__file__).resolve().parents[3]
DB_PATH = REPO_ROOT / "trading_dashboard" / "backend" / "database" / "trading.db"
MOCK_DATA_PATH = REPO_ROOT / "trading_dashboard" / "frontend" / "src" / "app" / "core" / "utils" / "mock-data.ts"


def load_mock_data(path: Path) -> tuple[str, dict, str]:
    text = path.read_text(encoding="utf-8")
    start = text.index("{")
    end = text.rindex("}") + 1
    return text[:start], json.loads(text[start:end]), text[end:]


def save_mock_data(path: Path, prefix: str, data: dict, suffix: str) -> None:
    dumped = json.dumps(data, indent=2, ensure_ascii=False)
    path.write_text(f"{prefix}{dumped}{suffix}", encoding="utf-8")


def get_active_pairs_from_signals(signals: list[dict]) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for sig in signals:
        if sig.get("is_active"):
            long_t = sig.get("long_ticker")
            short_t = sig.get("short_ticker")
            if long_t and short_t:
                pairs.append((long_t, short_t))
    return pairs


def build_ratio_map(data: dict) -> dict[str, tuple[str, str]]:
    ratio_map: dict[str, tuple[str, str]] = {}
    for _, block in data.get("weeklySignals", {}).items():
        for sig in block.get("signals", []):
            rid = sig.get("ratio_id")
            num = sig.get("numerator")
            den = sig.get("denominator")
            if rid and num and den:
                ratio_map[rid] = (num, den)
        if ratio_map:
            break
    return ratio_map


def compute_portfolio_return(
    pairs: list[tuple[str, str]],
    prices_df: pd.DataFrame,
    start_date: str,
    target_date: str,
) -> float | None:
    if not pairs or start_date not in prices_df.index or target_date not in prices_df.index:
        return None
    pair_returns: list[float] = []
    for long_t, short_t in pairs:
        if long_t in prices_df.columns and short_t in prices_df.columns:
            p_l0 = prices_df.loc[start_date, long_t]
            p_lt = prices_df.loc[target_date, long_t]
            p_s0 = prices_df.loc[start_date, short_t]
            p_st = prices_df.loc[target_date, short_t]
            if (
                pd.notna(p_l0) and pd.notna(p_lt) and p_l0 > 0
                and pd.notna(p_s0) and pd.notna(p_st) and p_s0 > 0
            ):
                r_long = float(p_lt) / float(p_l0) - 1.0
                r_short = float(p_st) / float(p_s0) - 1.0
                pair_returns.append(r_long - r_short)
    if not pair_returns:
        return None
    return sum(pair_returns) / len(pair_returns)


def fetch_yfinance_closes(tickers: list[str], start_date: str) -> pd.DataFrame:
    if not tickers:
        return pd.DataFrame()
    import yfinance as yf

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


def backfill_ytd_from_db(data: dict) -> tuple[bool, str, list[tuple[str, str]]]:
    """Ricostruisce i punti giornalieri intra-settimana da inizio anno usando sqlite3 puro (read-only)."""
    if not DB_PATH.exists():
        return False, "", []

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        default_series = data.get("defaultBacktest", {}).get("series", [])
        if not default_series:
            return False, "", []

        weekly_points = {p["date"]: p for p in default_series}
        fridays = sorted(
            [r[0] for r in conn.execute("SELECT DISTINCT friday_date FROM backtest_results ORDER BY friday_date").fetchall()]
        )
        if not fridays:
            return False, "", []

        ratio_map = build_ratio_map(data)
        weekly_signals_mock = data.get("weeklySignals", {})
        weekly_pairs: dict[str, list[tuple[str, str]]] = {}
        all_tickers: set[str] = set()

        for fri in fridays:
            pairs: list[tuple[str, str]] = []
            # 1) Se presente in weeklySignals, usa i segnali esatti
            if fri in weekly_signals_mock:
                pairs = get_active_pairs_from_signals(weekly_signals_mock[fri].get("signals", []))
            # 2) Altrimenti ricostruisci da inference_cache + n_trades
            if not pairs and ratio_map:
                n_trades = int(weekly_points.get(fri, {}).get("n_trades", 0) or 0)
                if n_trades > 0:
                    rows = conn.execute(
                        """
                        SELECT ratio_id, tfm_t5
                        FROM inference_cache
                        WHERE friday_date = ?
                        ORDER BY ABS(tfm_t5) DESC
                        LIMIT ?
                        """,
                        (fri, n_trades),
                    ).fetchall()
                    for rid, tfm_t5 in rows:
                        if rid in ratio_map:
                            num, den = ratio_map[rid]
                            if (tfm_t5 or 0.0) >= 0:
                                pairs.append((num, den))
                            else:
                                pairs.append((den, num))
            if pairs:
                weekly_pairs[fri] = pairs
                for l_t, s_t in pairs:
                    all_tickers.add(l_t)
                    all_tickers.add(s_t)

        if not all_tickers:
            return False, fridays[-1], []

        spy_series = data.get("defaultBacktest", {}).get("spy_series", [])
        spy_weekly_map = {p["date"]: p for p in spy_series}
        all_tickers_with_spy = sorted(all_tickers | {"SPY"})
        prices_df = load_db_prices(conn, all_tickers_with_spy, fridays[0])
        if prices_df.empty:
            return False, fridays[-1], weekly_pairs.get(fridays[-1], [])

        other_backtest_keys = [
            "timesfm3Backtest",
            "tfm3XgbOptunaBacktest",
            "tfm25XgbBaseBacktest",
            "timestralXgbOptunaBacktest",
            "timestralXgbBaseBacktest",
            "timestralChrXgbOptunaBacktest",
        ]
        other_weekly_maps = {
            k: {p["date"]: p for p in data.get(k, {}).get("series", [])}
            for k in other_backtest_keys
            if isinstance(data.get(k), dict) and "series" in data[k]
        }

        updated = False
        for i in range(len(fridays) - 1):
            fri_start = fridays[i]
            fri_end = fridays[i + 1]
            pairs = weekly_pairs.get(fri_start)
            base_point = weekly_points.get(fri_start)
            if not pairs or not base_point or fri_start not in prices_df.index:
                continue

            base_val = float(base_point["portfolio_value"])
            intra_dates = [d for d in prices_df.index if fri_start < d < fri_end]
            for d in intra_dates:
                port_ret = compute_portfolio_return(pairs, prices_df, fri_start, d)
                if port_ret is not None:
                    point = {
                        "date": d,
                        "portfolio_value": round(base_val * (1.0 + port_ret), 6),
                        "weekly_return": round(port_ret, 6),
                        "regime": base_point.get("regime", 0),
                        "decay_value": base_point.get("decay_value", 1.0),
                        "n_trades": base_point.get("n_trades", len(pairs)),
                        "is_crisis": base_point.get("is_crisis", False),
                    }
                    upsert_series_point(default_series, d, point)

                    for k, w_map in other_weekly_maps.items():
                        k_base = w_map.get(fri_start)
                        if k_base:
                            val_key = "portfolio_value" if "portfolio_value" in k_base else ("value" if "value" in k_base else None)
                            if val_key:
                                k_val = float(k_base[val_key])
                                k_point = dict(k_base)
                                k_point["date"] = d
                                k_point[val_key] = round(k_val * (1.0 + port_ret), 6)
                                if "weekly_return" in k_point:
                                    k_point["weekly_return"] = round(port_ret, 6)
                                upsert_series_point(data[k]["series"], d, k_point)

                # Backfill giornaliero anche per S&P 500 (spy_series)
                if "SPY" in prices_df.columns and fri_start in prices_df.index and d in prices_df.index:
                    spy_base = spy_weekly_map.get(fri_start)
                    p_spy0 = prices_df.loc[fri_start, "SPY"]
                    p_spyd = prices_df.loc[d, "SPY"]
                    if spy_base and pd.notna(p_spy0) and pd.notna(p_spyd) and p_spy0 > 0:
                        spy_val_key = "value" if "value" in spy_base else ("portfolio_value" if "portfolio_value" in spy_base else None)
                        if spy_val_key:
                            spy_ret = float(p_spyd) / float(p_spy0) - 1.0
                            spy_pt = dict(spy_base)
                            spy_pt["date"] = d
                            spy_pt[spy_val_key] = round(float(spy_base[spy_val_key]) * (1.0 + spy_ret), 6)
                            upsert_series_point(spy_series, d, spy_pt)

                    updated = True

        default_series.sort(key=lambda x: x["date"])
        for k in other_weekly_maps:
            data[k]["series"].sort(key=lambda x: x["date"])
        if spy_series:
            spy_series.sort(key=lambda x: x["date"])
        last_fri = fridays[-1]
        return updated, last_fri, weekly_pairs.get(last_fri, [])
    finally:
        conn.close()


def main() -> int:
    if not MOCK_DATA_PATH.exists():
        print(f"File non trovato: {MOCK_DATA_PATH}", file=sys.stderr)
        return 1

    prefix, data, suffix = load_mock_data(MOCK_DATA_PATH)

    # 1. Backfill YTD regressivo da trading.db (read-only)
    updated_ytd, last_fri, last_pairs = backfill_ytd_from_db(data)

    # Fallback se DB non disponibile o vuoto
    if not last_fri:
        weekly_signals = data.get("weeklySignals", {})
        if not weekly_signals:
            print("Nessun dato in weeklySignals, uscita.")
            return 0
        last_fri = sorted(weekly_signals.keys())[-1]
        last_pairs = get_active_pairs_from_signals(weekly_signals[last_fri].get("signals", []))

    # 2. Append live da yfinance per i giorni successivi all'ultimo venerdì
    updated_live = False
    if last_pairs:
        vwce_ticker = "VWCE.DE"
        pair_tickers = {t for pair in last_pairs for t in pair}
        tickers_to_fetch = sorted(pair_tickers | {vwce_ticker})
        closes = fetch_yfinance_closes(tickers_to_fetch, last_fri)
        if not closes.empty and last_fri in closes.index:
            default_series = data.get("defaultBacktest", {}).get("series", [])
            base_point = next((p for p in default_series if p.get("date") == last_fri), None)
            if base_point:
                base_val = float(base_point["portfolio_value"])
                new_dates = [d for d in closes.index if d > last_fri]
                for d in new_dates:
                    port_ret = compute_portfolio_return(last_pairs, closes, last_fri, d)
                    if port_ret is not None:
                        point = {
                            "date": d,
                            "portfolio_value": round(base_val * (1.0 + port_ret), 6),
                            "weekly_return": round(port_ret, 6),
                            "regime": base_point.get("regime", 0),
                            "decay_value": base_point.get("decay_value", 1.0),
                            "n_trades": base_point.get("n_trades", len(last_pairs)),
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
        print(f"Aggiornamento completato (YTD backfill={updated_ytd}, live append={updated_live}, punti={len(default_series)}).")
    else:
        print("Nessuna modifica applicata.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
