"""Research script (NOT production code): Opening Range Breakout (ORB),
the 37th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 146: 36 strategy families are closed,
including classic floor-trader Pivot Points (Run 146, a level anchored
to the PRIOR period's fixed H/L/C, held static for the whole next
period) and the UTC session-hour BUY gate (closed, a gate applied on top
of another signal, not a standalone entry).

ORB is mechanically distinct from both: the reference range is anchored
to the CURRENT period's own first K bars (the "opening range"), not the
prior period's aggregate H/L/C, and it is a breakout of that fresh range
rather than a bounce off a derived pivot level. It also carries its own
session-bound exit (flatten at period end) layered on top of the
exchange-side 2%/4% SL/TP, which is a different exit mechanism from every
prior family (none flattens on a fixed intraday/intraperiod clock).

Mechanic (long-only): for each UTC day (15m/1h) or ISO week (4h), the
opening range = max(high)/min(low) of the first K bars of that period.
Once the opening range is fixed (after bar K), BUY on a close crossing
above the opening-range high. Exit on a close crossing back below the
opening-range low (failed breakout), OR when the period ends (flatten --
no overnight/overweek hold), whichever comes first. Exchange-side 2%/4%
SL/TP unchanged throughout -- never loosened.

Standalone research strategy class here, NOT registered in
app/strategies/registry.py and NOT touching any production file -- only
promoted if it clears the anti-noise bar (OOS PF > 1.1 AND >= 30 OOS
trades) on a genuine held-out window, AND survives a 3rd-window check.
"""
import asyncio
import json
import os
import sys
sys.path.insert(0, ".")

import numpy as np
import pandas as pd
from app.backtest.data import fetch_klines
from app.backtest.simulator import SimConfig, run_candle_backtest
from app.core.types import PositionView, Signal, SignalAction
from app.risk.models import RiskConfig
from app.strategies.base import TIMEFRAMES, ParamSpec, Strategy
from app.config import Settings
from app.db import database

SYMBOLS = ["BTC", "ETH", "SOL", "BNB", "XRP", "LINK", "DOGE", "ADA"]
FEE_BPS = 7.5
SLIP_BPS = 4.0
EQUITY = 10_000.0

TRAIN_START, TRAIN_END = "2026-07-14", "2026-10-12"   # 150d-60d ago (today=2026-12-12)
TEST_START, TEST_END = "2026-10-12", "2026-12-12"     # 60d-0d ago (today's anchor)


def compute_orb_levels(df: pd.DataFrame, anchor: str, k_bars: int) -> pd.DataFrame:
    """Causal opening-range levels. `anchor` is 'D' (daily, for 15m/1h)
    or 'W' (ISO-week, for 4h). Within each period, the first `k_bars`
    bars define the opening range (high/low); every bar in that period
    (including the first k_bars themselves) sees the SAME range value,
    computed only from bars at-or-before the period's k-th bar -- no
    lookahead past bar k. `bar_in_period` (0-indexed) and `period_len`
    (total bars in that period) are also attached so decide() can flatten
    at period end."""
    out = df.copy()
    ts = pd.to_datetime(out["open_time"], unit="ms", utc=True)
    if anchor == "D":
        period_key = ts.dt.date
    else:
        period_key = ts.dt.to_period("W").apply(lambda p: p.start_time.date())
    out["_period"] = period_key
    out["_bar_in_period"] = out.groupby("_period").cumcount()
    period_len = out.groupby("_period")["_bar_in_period"].transform("size")
    out["_period_len"] = period_len

    # Opening range = high/low of bars [0, k_bars) within the period.
    opening = out[out["_bar_in_period"] < k_bars]
    rng = opening.groupby("_period").agg(orb_high=("high", "max"), orb_low=("low", "min"))
    out = out.join(rng, on="_period")
    return out.drop(columns=["_period"])


class OpeningRangeBreakoutStrategy(Strategy):
    """Opening Range Breakout, long-only. BUY on a close breaking above
    the current period's own opening-range high (first k_bars of the
    UTC day/ISO week). Exit on a close breaking back below the opening-
    range low, or on the last bar of the period (flatten, no carry
    across periods). Unchanged exchange-side SL/TP."""
    id = "opening_range_breakout"
    name = "Opening Range Breakout"
    description = ("BUY on close breaking above the current UTC day/"
                    "week's own opening-range high (first k bars); exit "
                    "on a close back below the opening-range low or at "
                    "period end (flatten). Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("anchor", "ORB anchor period", "select", "D", choices=["D", "W"]),
            ParamSpec("k_bars", "Opening-range bar count", "number", 2, min=1, max=20),
        ]

    def required_history(self) -> int:
        return 5

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        return compute_orb_levels(df, self.params["anchor"], int(self.params["k_bars"]))

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        prev_close = float(prev["close"])
        orb_high, orb_low = row["orb_high"], row["orb_low"]
        is_last_bar = int(row["_bar_in_period"]) == int(row["_period_len"]) - 1

        if pd.isna(orb_high) or pd.isna(orb_low) or pd.isna(prev["orb_high"]) or pd.isna(prev["orb_low"]):
            return self.hold(symbol, "opening range warming up", price=close)

        state = (f"close={close:.6g} prev_close={prev_close:.6g} "
                 f"orb_high={orb_high:.6g} orb_low={orb_low:.6g} "
                 f"bar_in_period={int(row['_bar_in_period'])}/{int(row['_period_len'])}")

        if position is None:
            if is_last_bar:
                return self.hold(symbol, f"no entry on period's last bar. {state}", price=close)
            if prev_close <= prev["orb_high"] and close > orb_high:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"opening-range breakout buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if is_last_bar:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"period-end flatten exit signal. {state}", price=close)
        if prev_close >= prev["orb_low"] and close < orb_low:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"failed-breakout exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = OpeningRangeBreakoutStrategy(params)
    cfg = SimConfig(initial_equity=EQUITY, fee_bps=FEE_BPS, slippage_bps=SLIP_BPS)
    start_ms = int(pd.Timestamp(start, tz="UTC").timestamp() * 1000)
    end_ms = int(pd.Timestamp(end, tz="UTC").timestamp() * 1000)
    all_trades, rets = [], []
    sym_stats = {}
    for sym, df in dfs.items():
        result = run_candle_backtest(strategy, risk, df, cfg, symbol=sym)
        window_trades = [t for t in result.trades if start_ms <= t["opened_at"] < end_ms]
        all_trades.extend(window_trades)
        eq = result.equity
        in_win = [(ts, v) for ts, v in zip(eq.index, eq.values) if start_ms <= ts < end_ms]
        ret = (in_win[-1][1] / in_win[0][1] - 1) * 100 if len(in_win) >= 2 else 0.0
        rets.append(ret)
        sw = [t for t in window_trades if t["pnl"] > 0]
        sl = [t for t in window_trades if t["pnl"] <= 0]
        gw = sum(t["pnl"] for t in sw)
        gl = -sum(t["pnl"] for t in sl)
        spf = gw / gl if gl > 1e-9 else (float("inf") if gw > 0 else None)
        sym_stats[sym] = {"pf": round(spf, 3) if spf not in (None, float("inf")) else spf,
                           "trades": len(window_trades), "ret_pct": round(ret, 4)}

    wins = [t for t in all_trades if t["pnl"] > 0]
    losses = [t for t in all_trades if t["pnl"] <= 0]
    gross_win = sum(t["pnl"] for t in wins)
    gross_loss = -sum(t["pnl"] for t in losses)
    pf = gross_win / gross_loss if gross_loss > 1e-9 else (float("inf") if gross_win > 0 else 0.0)
    win_pct = len(wins) / len(all_trades) * 100 if all_trades else 0.0
    avg_ret = sum(rets) / len(rets) if rets else 0.0
    out = {"pf": round(pf, 3) if pf != float("inf") else None, "win_pct": round(win_pct, 2),
           "trades": len(all_trades), "avg_ret_pct": round(avg_ret, 4)}
    if per_symbol:
        out["per_symbol"] = sym_stats
    return out


async def main():
    settings = Settings()
    database.init_engine(settings)
    await database.create_all_and_seed(settings)
    risk_prod = RiskConfig()
    # Diagnostic only: disable the adaptive-sizing/probation lock to see
    # underlying signal quality in case the production lock starves this
    # entry (precedent: Run 134/136/143/144/145/146). Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    # Daily anchor for 15m/1h, weekly anchor for 4h (a day is only 6 bars
    # at 4h -- too few for a meaningful "opening range" vs "rest of day").
    # k_bars sweep: a tight opening range (fast, more noise) vs a wider
    # one (slower, steadier) at each TF.
    configs = [
        ("15m", 10, "D", 4),   # first 1h of the UTC day
        ("15m", 10, "D", 8),   # first 2h
        ("1h", 30, "D", 2),    # first 2h
        ("1h", 30, "D", 4),    # first 4h
        ("4h", 90, "W", 2),    # first 8h of the ISO week
        ("4h", 90, "W", 6),    # first 24h (1 day) of the week
    ]

    for tf, buffer_days, anchor, k_bars in configs:
        print(f"\n=== fetching timeframe {tf} k_bars={k_bars} ===")
        train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
        test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)

        params = {"timeframe": tf, "anchor": anchor, "k_bars": k_bars}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} orb(anchor={anchor},k={k_bars})"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/a85d1719-4ffe-58fe-bf39-f127f446eec1/scratchpad/orb_results.json"
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
