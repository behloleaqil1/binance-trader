"""Research script (NOT production code): Williams Fractal Breakout, the
42nd mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 151: 41 strategy families are closed,
including the full volume-construction matrix (Run 151 explicitly closes
that axis with zero surviving cells) and two "reference level" families --
Pivot Points (Run 146, a level anchored to the PRIOR period's fixed H/L/C,
held STATIC for the whole next period) and Opening Range Breakout (Run 147,
a range rebuilt fresh each period from the CURRENT period's own first k
bars). Both of those are *period-anchored* (calendar-boxed) constructions.

Williams Fractal is mechanically distinct from every prior family,
including both period-anchored ones and every *rolling-window* band/extreme
(Donchian, Keltner, BB, VWAP, Linear Regression Channel, CCI, Stochastic):
it is a SPARSE, EVENT-BASED local-extremum detector with a FIXED
confirmation lag, entirely independent of calendar periods or any
continuously-recomputed rolling statistic. A bar at index j is a confirmed
"fractal high" iff its high is the strict max of the 2n+1-bar window
centered on it (n bars either side) -- known only n bars LATER, once the
n bars after j have actually printed (the fixed lag that makes this
causal). The reference level it produces is a step function that only
updates at sparse, irregularly-spaced confirmation events, unlike Donchian's
every-bar-recomputed rolling max/min or Pivot Points' once-per-calendar-
period update -- no prior family in this programme has an UPDATE CADENCE
driven by a local-extremum confirmation event rather than either every bar
or a fixed calendar boundary.

Entry/exit mechanic (long-only breakout, deliberately mirroring Donchian's
framing for direct comparability against a different reference-level
construction): BUY when close crosses up through the last CONFIRMED
fractal-high level (resistance broken). Exit (SELL) when close crosses
down through the last CONFIRMED fractal-low level (support broken).
Exchange-side 2%/4% SL/TP unchanged throughout -- never loosened.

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

TRAIN_START, TRAIN_END = "2026-07-17", "2026-10-16"   # 150d-60d ago (today=2026-12-15)
TEST_START, TEST_END = "2026-10-16", "2026-12-15"     # 60d-0d ago (today's anchor)


def compute_fractal_levels(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """Causal, event-confirmed fractal swing levels. A bar at index j is a
    fractal high iff high[j] is the strict max of the centered 2n+1-bar
    window [j-n, j+n] -- but that fact is only KNOWABLE at index j+n (once
    the n bars after j have printed), so the confirmed value is shifted
    forward by n bars before being forward-filled as the standing
    resistance/support reference. No lookahead: the value used at any bar
    i was confirmed at or before i."""
    out = df.copy()
    window = 2 * n + 1
    roll_max = out["high"].rolling(window, center=True).max()
    roll_min = out["low"].rolling(window, center=True).min()
    is_frac_high = out["high"] == roll_max
    is_frac_low = out["low"] == roll_min
    raw_high = out["high"].where(is_frac_high)
    raw_low = out["low"].where(is_frac_low)
    out["frac_res"] = raw_high.shift(n).ffill()
    out["frac_sup"] = raw_low.shift(n).ffill()
    return out


class WilliamsFractalBreakoutStrategy(Strategy):
    """Williams Fractal breakout, long-only. BUY on a close crossing up
    through the last confirmed fractal-high (resistance); exit on a close
    crossing down through the last confirmed fractal-low (support)."""
    id = "williams_fractal_breakout"
    name = "Williams Fractal Breakout"
    description = ("BUY on close crossing above the last confirmed "
                    "Williams-fractal swing high; exit on close crossing "
                    "below the last confirmed fractal swing low. Unchanged "
                    "exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("n_bars", "Fractal half-window (bars each side)", "number", 2),
        ]

    def required_history(self) -> int:
        return max(10, 4 * int(self.params.get("n_bars", 2)))

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        return compute_fractal_levels(df, int(self.params["n_bars"]))

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        prev_close = float(prev["close"])
        res, sup = row["frac_res"], row["frac_sup"]
        prev_res, prev_sup = prev["frac_res"], prev["frac_sup"]

        if pd.isna(res) or pd.isna(sup) or pd.isna(prev_res) or pd.isna(prev_sup):
            return self.hold(symbol, "fractal levels warming up", price=close)

        state = f"close={close:.6g} prev_close={prev_close:.6g} res={res:.6g} sup={sup:.6g}"

        if position is None:
            if prev_close <= prev_res and close > res:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"fractal resistance breakout buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if prev_close >= prev_sup and close < sup:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"fractal support breakdown exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = WilliamsFractalBreakoutStrategy(params)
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
    # entry (precedent: Run 134/136/143/144/145/146/147/148/149/150/151).
    # Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    configs = [(tf, n) for tf in ["15m", "1h", "4h"] for n in [2, 3, 5]]
    buffer_days_by_tf = {"15m": 10, "1h": 30, "4h": 90}

    cache = {}
    for tf, n in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            buffer_days = buffer_days_by_tf[tf]
            cache[tf] = {
                "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
                "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
            }
        train_dfs, test_dfs = cache[tf]["train"], cache[tf]["test"]

        params = {"timeframe": tf, "n_bars": n}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} n_bars={n}"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/williams_fractal_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
