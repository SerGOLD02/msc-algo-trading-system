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
import math
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
DB_PATH = REPO_ROOT / "trading_dashboard" / "backend" / "database" / "trading.db"
MOCK_DATA_PATH = REPO_ROOT / "trading_dashboard" / "frontend" / "src" / "app" / "core" / "utils" / "mock-data.ts"

CRISIS_BASKET: dict[str, float] = {
    "SH": 0.05,
    "PSQ": 0.05,
    "RWM": 0.05,
    "VIXY": 0.05,
}

OTHER_BACKTEST_KEYS: list[str] = [
    "timesfm3Backtest",
    "tfm3XgbOptunaBacktest",
    "tfm25XgbBaseBacktest",
    "timestralXgbOptunaBacktest",
    "timestralXgbBaseBacktest",
    "timestralChrXgbOptunaBacktest",
]


def load_mock_data(path: Path) -> tuple[str, dict, str]:
    text = path.read_text(encoding="utf-8")
    start = text.index("{")
    end = text.rindex("}") + 1
    return text[:start], json.loads(text[start:end]), text[end:]


def save_mock_data(path: Path, prefix: str, data: dict, suffix: str) -> None:
    dumped = json.dumps(data, indent=2, ensure_ascii=False)
    path.write_text(f"{prefix}{dumped}{suffix}", encoding="utf-8")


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


def get_week_holdings(
    fri_start: str,
    bt_meta: dict[str, dict],
    weekly_signals_mock: dict,
    ratio_map: dict[str, tuple[str, str]],
    conn: sqlite3.Connection | None = None,
    prices_df: pd.DataFrame | None = None,
) -> tuple[str, list[str]]:
    """
    Determina il portafoglio detenuto durante la settimana che inizia a `fri_start`:
    - ('crisis', ['SH', 'PSQ', 'RWM', 'VIXY']) se Crisis State attivo
    - ('cash', []) se nessun trade attivo
    - ('long', [tickers]) per portafoglio long-only sui ticker selezionati
    """
    meta = bt_meta.get(fri_start, {})
    ws_block = weekly_signals_mock.get(fri_start, {})

    if "is_crisis" in meta:
        is_crisis = bool(meta["is_crisis"])
    else:
        is_crisis = bool(ws_block.get("is_crisis", False))

    if is_crisis:
        return "crisis", list(CRISIS_BASKET.keys())

    n_trades = meta.get("n_trades")
    if n_trades is not None and int(n_trades) == 0:
        return "cash", []

    long_tickers: list[str] = []
    for sig in ws_block.get("signals", []):
        if sig.get("is_active") and sig.get("long_ticker"):
            long_tickers.append(sig["long_ticker"])

    if n_trades is not None and int(n_trades) > 0 and len(long_tickers) > int(n_trades):
        long_tickers = long_tickers[: int(n_trades)]

    if not long_tickers and conn is not None and ratio_map:
        limit = int(n_trades) if (n_trades is not None and int(n_trades) > 0) else len(ratio_map)
        rows = conn.execute(
            """
            SELECT ratio_id, tfm_t5
            FROM inference_cache
            WHERE friday_date = ?
            """,
            (fri_start,),
        ).fetchall()
        scored: list[tuple[float, str]] = []
        for rid, tfm_t5 in rows:
            if rid not in ratio_map or tfm_t5 is None:
                continue
            num, den = ratio_map[rid]
            cur_ratio = 0.0
            if (
                prices_df is not None
                and fri_start in prices_df.index
                and num in prices_df.columns
                and den in prices_df.columns
            ):
                p_num = prices_df.loc[fri_start, num]
                p_den = prices_df.loc[fri_start, den]
                if pd.notna(p_num) and pd.notna(p_den) and p_num > 0 and p_den > 0:
                    cur_ratio = math.log(float(p_num) / float(p_den))
            long_tick = num if float(tfm_t5) > cur_ratio else den
            scored.append((abs(float(tfm_t5) - cur_ratio), long_tick))
        scored.sort(key=lambda x: x[0], reverse=True)
        long_tickers = [t for _, t in scored[:limit]]

    if long_tickers:
        return "long", long_tickers
    return "cash", []


def compute_proxy_return(
    mode: str,
    holdings: list[str],
    prices_df: pd.DataFrame,
    start_date: str,
    target_date: str,
) -> float | None:
    if mode == "cash":
        return 0.0
    if start_date not in prices_df.index or target_date not in prices_df.index:
        return None

    if mode == "crisis":
        total = 0.0
        valid = 0
        for ticker, weight in CRISIS_BASKET.items():
            if ticker in prices_df.columns:
                p0 = prices_df.loc[start_date, ticker]
                pt = prices_df.loc[target_date, ticker]
                if pd.notna(p0) and pd.notna(pt) and float(p0) > 0:
                    total += weight * (float(pt) / float(p0) - 1.0)
                    valid += 1
        return total if valid > 0 else None

    rets: list[float] = []
    for ticker in holdings:
        if ticker in prices_df.columns:
            p0 = prices_df.loc[start_date, ticker]
            pt = prices_df.loc[target_date, ticker]
            if pd.notna(p0) and pd.notna(pt) and float(p0) > 0:
                rets.append(float(pt) / float(p0) - 1.0)
    if not rets:
        return None
    return sum(rets) / len(rets)


def fetch_yfinance_closes(tickers: list[str], start_date: str) -> pd.DataFrame:
    if not tickers:
        return pd.DataFrame()
    import yfinance as yf

    end_date = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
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


def backfill_ytd_from_db(data: dict) -> tuple[bool, str, tuple[str, list[str]]]:
    """Ricostruisce i punti giornalieri intra-settimana da inizio anno usando sqlite3 puro (read-only)."""
    if not DB_PATH.exists():
        return False, "", ("cash", [])

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        default_series = data.get("defaultBacktest", {}).get("series", [])
        if not default_series:
            return False, "", ("cash", [])

        weekly_points = {p["date"]: p for p in default_series}

        bt_rows = conn.execute(
            """
            SELECT friday_date, MAX(is_crisis), MAX(regime), MAX(n_trades)
            FROM backtest_results
            GROUP BY friday_date
            ORDER BY friday_date ASC
            """
        ).fetchall()
        if not bt_rows:
            return False, "", ("cash", [])

        bt_meta: dict[str, dict] = {
            r[0]: {"is_crisis": bool(r[1]), "regime": int(r[2] or 0), "n_trades": int(r[3] or 0)}
            for r in bt_rows
        }
        bt_fris = [r[0] for r in bt_rows]

        spy_fris = [
            r[0]
            for r in conn.execute(
                """
                SELECT date FROM price_cache
                WHERE ticker = 'SPY' AND strftime('%w', date) = '5' AND volume > 0 AND date >= ?
                ORDER BY date ASC
                """,
                (bt_fris[0],),
            ).fetchall()
        ]

        fridays = [f for f in bt_fris if f in weekly_points]
        next_exit = next((f for f in spy_fris if f > bt_fris[-1]), None)
        if next_exit and next_exit in weekly_points:
            fridays.append(next_exit)

        if len(fridays) < 2:
            return False, (fridays[-1] if fridays else ""), ("cash", [])

        ratio_map = build_ratio_map(data)
        weekly_signals_mock = data.get("weeklySignals", {})

        # Pre-load all tickers used by ratios, crisis basket, and SPY
        universe_tickers = set(CRISIS_BASKET.keys()) | {"SPY"}
        for num, den in ratio_map.values():
            universe_tickers.add(num)
            universe_tickers.add(den)
        for ws_block in weekly_signals_mock.values():
            for sig in ws_block.get("signals", []):
                if sig.get("long_ticker"):
                    universe_tickers.add(sig["long_ticker"])

        prices_df = load_db_prices(conn, sorted(universe_tickers), fridays[0])
        if prices_df.empty:
            last_fri = fridays[-1]
            last_holdings = get_week_holdings(last_fri, bt_meta, weekly_signals_mock, ratio_map, conn, None)
            return False, last_fri, last_holdings

        spy_series = data.get("defaultBacktest", {}).get("spy_series", [])
        spy_weekly_map = {p["date"]: p for p in spy_series}

        other_weekly_maps = {
            k: {p["date"]: p for p in data.get(k, {}).get("series", [])}
            for k in OTHER_BACKTEST_KEYS
            if isinstance(data.get(k), dict) and "series" in data[k]
        }

        updated = False
        for i in range(len(fridays) - 1):
            fri_start = fridays[i]
            fri_end = fridays[i + 1]
            base_point = weekly_points.get(fri_start)
            end_point = weekly_points.get(fri_end)
            if not base_point or not end_point or fri_start not in prices_df.index:
                continue

            mode, holdings = get_week_holdings(
                fri_start, bt_meta, weekly_signals_mock, ratio_map, conn, prices_df
            )
            week_meta = bt_meta.get(fri_start, {})
            week_is_crisis = week_meta.get("is_crisis", end_point.get("is_crisis", False))
            week_regime = week_meta.get("regime", end_point.get("regime", 0))
            week_n_trades = week_meta.get("n_trades", end_point.get("n_trades", len(holdings)))
            week_decay = end_point.get("decay_value", base_point.get("decay_value", 1.0))

            base_val = float(base_point["portfolio_value"])
            end_val = float(end_point["portfolio_value"])
            r_exact = (end_val / base_val - 1.0) if base_val > 0 else 0.0

            r_proxy_end = compute_proxy_return(mode, holdings, prices_df, fri_start, fri_end)
            if r_proxy_end is None:
                r_proxy_end = r_exact

            intra_dates = [d for d in prices_df.index if fri_start < d < fri_end]
            n_intra = len(intra_dates)
            prev_val = base_val

            for idx, d in enumerate(intra_dates):
                r_proxy = compute_proxy_return(mode, holdings, prices_df, fri_start, d)
                if r_proxy is None:
                    r_proxy = r_proxy_end * ((idx + 1) / (n_intra + 1))

                if mode == "cash" and abs(r_exact) < 1e-9:
                    adj_ret = 0.0
                else:
                    t = (idx + 1) / (n_intra + 1)
                    adj_ret = r_proxy + t * (r_exact - r_proxy_end)

                cur_val = round(base_val * (1.0 + adj_ret), 6)
                step_ret = (cur_val / prev_val - 1.0) if prev_val > 0 else 0.0
                prev_val = cur_val

                point = {
                    "date": d,
                    "portfolio_value": cur_val,
                    "weekly_return": round(step_ret, 6),
                    "regime": week_regime,
                    "decay_value": week_decay,
                    "n_trades": week_n_trades,
                    "is_crisis": week_is_crisis,
                }
                upsert_series_point(default_series, d, point)

                # Backfill proporzionale/bridged anche per le altre pipeline AI
                t_frac = (idx + 1) / (n_intra + 1)
                for k, w_map in other_weekly_maps.items():
                    k_base = w_map.get(fri_start)
                    k_end = w_map.get(fri_end)
                    if k_base and k_end:
                        val_key = "portfolio_value" if "portfolio_value" in k_base else ("value" if "value" in k_base else None)
                        if val_key:
                            k_v0 = float(k_base[val_key])
                            k_v1 = float(k_end[val_key])
                            k_exact = (k_v1 / k_v0 - 1.0) if k_v0 > 0 else 0.0
                            if abs(k_exact) < 1e-9 and not week_is_crisis:
                                k_adj = 0.0
                            else:
                                k_adj = r_proxy + t_frac * (k_exact - r_proxy_end)
                            k_point = dict(k_base)
                            k_point["date"] = d
                            k_point[val_key] = round(k_v0 * (1.0 + k_adj), 6)
                            if "weekly_return" in k_point:
                                k_point["weekly_return"] = round(step_ret, 6)
                            upsert_series_point(data[k]["series"], d, k_point)

                # Backfill giornaliero per S&P 500 (spy_series)
                if "SPY" in prices_df.columns and fri_start in prices_df.index and d in prices_df.index:
                    spy_base = spy_weekly_map.get(fri_start)
                    p_spy0 = prices_df.loc[fri_start, "SPY"]
                    p_spyd = prices_df.loc[d, "SPY"]
                    if spy_base and pd.notna(p_spy0) and pd.notna(p_spyd) and float(p_spy0) > 0:
                        spy_val_key = "value" if "value" in spy_base else ("portfolio_value" if "portfolio_value" in spy_base else None)
                        if spy_val_key:
                            spy_ret = float(p_spyd) / float(p_spy0) - 1.0
                            spy_pt = dict(spy_base)
                            spy_pt["date"] = d
                            spy_pt[spy_val_key] = round(float(spy_base[spy_val_key]) * (1.0 + spy_ret), 6)
                            upsert_series_point(spy_series, d, spy_pt)

                updated = True

        # Assicura che anche vwceBacktest includa eventuali prezzi VWCE presenti nel DB
        vwce_series = data.get("vwceBacktest", {}).get("series", []) if isinstance(data.get("vwceBacktest"), dict) else []
        if vwce_series:
            vwce_rows = conn.execute(
                "SELECT date, close FROM price_cache WHERE ticker = 'VWCE' ORDER BY date ASC"
            ).fetchall()
            if vwce_rows:
                for dt_str, close_val in vwce_rows:
                    if close_val is not None:
                        upsert_series_point(vwce_series, dt_str, {"date": dt_str, "value": float(close_val)})
                vwce_series.sort(key=lambda x: x["date"])

        default_series.sort(key=lambda x: x["date"])
        for k in other_weekly_maps:
            data[k]["series"].sort(key=lambda x: x["date"])
        if spy_series:
            spy_series.sort(key=lambda x: x["date"])

        last_fri = fridays[-1]
        last_holdings = get_week_holdings(last_fri, bt_meta, weekly_signals_mock, ratio_map, conn, prices_df)
        return updated, last_fri, last_holdings
    finally:
        conn.close()


def main() -> int:
    if not MOCK_DATA_PATH.exists():
        print(f"File non trovato: {MOCK_DATA_PATH}", file=sys.stderr)
        return 1

    prefix, data, suffix = load_mock_data(MOCK_DATA_PATH)

    # 1. Backfill YTD regressivo da trading.db (read-only)
    updated_ytd, last_fri, (last_mode, last_holdings) = backfill_ytd_from_db(data)

    # Fallback se DB non disponibile o vuoto
    if not last_fri:
        weekly_signals = data.get("weeklySignals", {})
        if not weekly_signals:
            print("Nessun dato in weeklySignals, uscita.")
            return 0
        last_fri = sorted(weekly_signals.keys())[-1]
        last_mode, last_holdings = get_week_holdings(last_fri, {}, weekly_signals, build_ratio_map(data))

    # 2. Append live da yfinance per i giorni successivi all'ultimo venerdì
    updated_live = False
    vwce_ticker = "VWCE.DE"
    vwce_series_cur = data.get("vwceBacktest", {}).get("series", []) if isinstance(data.get("vwceBacktest"), dict) else []
    vwce_last_date = vwce_series_cur[-1].get("date") if vwce_series_cur else last_fri
    yf_start = min(last_fri, vwce_last_date) if vwce_last_date else last_fri

    tickers_needed = set(last_holdings) | {"SPY", vwce_ticker}
    if last_mode == "crisis":
        tickers_needed |= set(CRISIS_BASKET.keys())

    closes = fetch_yfinance_closes(sorted(tickers_needed), yf_start)
    if not closes.empty:
        # Backfill/append VWCE.DE dal suo ultimo punto disponibile fino a oggi
        if vwce_ticker in closes.columns and isinstance(data.get("vwceBacktest"), dict):
            vwce_series = data["vwceBacktest"].setdefault("series", [])
            for d in sorted(d for d in closes.index if not vwce_last_date or d > vwce_last_date):
                vwce_val = closes.loc[d, vwce_ticker]
                if pd.notna(vwce_val):
                    upsert_series_point(vwce_series, d, {"date": d, "value": float(vwce_val)})
                    updated_live = True
            vwce_series.sort(key=lambda x: x["date"])

    if not closes.empty and last_fri in closes.index:
        default_series = data.get("defaultBacktest", {}).get("series", [])
        base_point = next((p for p in default_series if p.get("date") == last_fri), None)
        ws_last = data.get("weeklySignals", {}).get(last_fri, {})
        live_is_crisis = (last_mode == "crisis") or bool(ws_last.get("is_crisis", False))

        if base_point:
            base_val = float(base_point["portfolio_value"])
            prev_val = base_val
            spy_series = data.get("defaultBacktest", {}).get("spy_series", [])
            spy_base = next((p for p in spy_series if p.get("date") == last_fri), None)

            other_bases: dict[str, dict] = {}
            for k in OTHER_BACKTEST_KEYS:
                if isinstance(data.get(k), dict) and "series" in data[k]:
                    k_base = next((p for p in data[k]["series"] if p.get("date") == last_fri), None)
                    if k_base:
                        other_bases[k] = k_base

            new_dates = sorted(d for d in closes.index if d > last_fri)
            for d in new_dates:
                port_ret = compute_proxy_return(last_mode, last_holdings, closes, last_fri, d)
                if port_ret is not None:
                    cur_val = round(base_val * (1.0 + port_ret), 6)
                    step_ret = (cur_val / prev_val - 1.0) if prev_val > 0 else 0.0
                    prev_val = cur_val

                    point = {
                        "date": d,
                        "portfolio_value": cur_val,
                        "weekly_return": round(step_ret, 6),
                        "regime": ws_last.get("regime_id", base_point.get("regime", 0)),
                        "decay_value": base_point.get("decay_value", 1.0),
                        "n_trades": len(CRISIS_BASKET) if live_is_crisis else len(last_holdings),
                        "is_crisis": live_is_crisis,
                    }
                    upsert_series_point(default_series, d, point)

                    for k, k_base in other_bases.items():
                        val_key = "portfolio_value" if "portfolio_value" in k_base else ("value" if "value" in k_base else None)
                        if val_key:
                            k_val = float(k_base[val_key])
                            k_point = dict(k_base)
                            k_point["date"] = d
                            k_point[val_key] = round(k_val * (1.0 + port_ret), 6)
                            if "weekly_return" in k_point:
                                k_point["weekly_return"] = round(step_ret, 6)
                            upsert_series_point(data[k]["series"], d, k_point)

                    updated_live = True

                if spy_base and "SPY" in closes.columns:
                    p_spy0 = closes.loc[last_fri, "SPY"]
                    p_spyd = closes.loc[d, "SPY"]
                    if pd.notna(p_spy0) and pd.notna(p_spyd) and float(p_spy0) > 0:
                        spy_val_key = "value" if "value" in spy_base else ("portfolio_value" if "portfolio_value" in spy_base else None)
                        if spy_val_key:
                            spy_ret = float(p_spyd) / float(p_spy0) - 1.0
                            spy_pt = dict(spy_base)
                            spy_pt["date"] = d
                            spy_pt[spy_val_key] = round(float(spy_base[spy_val_key]) * (1.0 + spy_ret), 6)
                            upsert_series_point(spy_series, d, spy_pt)
                            updated_live = True

                if vwce_ticker in closes.columns:
                    vwce_val = closes.loc[d, vwce_ticker]
                    if pd.notna(vwce_val) and isinstance(data.get("vwceBacktest"), dict):
                        vwce_series = data["vwceBacktest"].setdefault("series", [])
                        upsert_series_point(vwce_series, d, {"date": d, "value": float(vwce_val)})
                        updated_live = True

            default_series.sort(key=lambda x: x["date"])
            if spy_series:
                spy_series.sort(key=lambda x: x["date"])
            for k in other_bases:
                data[k]["series"].sort(key=lambda x: x["date"])
            if isinstance(data.get("vwceBacktest"), dict) and "series" in data["vwceBacktest"]:
                data["vwceBacktest"]["series"].sort(key=lambda x: x["date"])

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
