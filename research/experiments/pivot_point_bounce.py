"""Research script (NOT production code): Classic Floor-Trader Pivot
Point Support/Resistance Bounce, the 36th mechanically distinct strategy
family tested.

Per DISTILLED LEARNINGS after Run 145: 35 strategy families are closed.
This family is mechanically distinct from all of them: every prior
family computes its reference level/band as a ROLLING statistic
recomputed every bar (SMA/EMA/Wilder-SMMA/WMA/KAMA center lines, rolling
stddev/ATR/MAD/OLS-residual dispersion, rolling extremes). Pivot points
instead anchor S/R levels to the PRIOR CALENDAR PERIOD's fixed H/L/C
(previous day for 15m/1h, previous ISO week for 4h) via the classic
floor-trader formula, and hold those levels STATIC for the entire next
period -- the level does not move intrabar or even bar-to-bar within
the period. No prior family here has used a period-anchored, piecewise-
constant reference level.

Formula (per period, computed once from the PRIOR period's H/L/C):
  PP = (H + L + C) / 3
  R1 = 2*PP - L      S1 = 2*PP - H
  R2 = PP + (H - L)  S2 = PP - (H - L)

Entry/exit mechanic (long-only bounce trade): BUY when close crosses up
through S1 (prev close <= S1, this close > S1 -- a rejection/bounce off
support). Exit (SELL) when close crosses up through PP (take-profit at
the pivot) OR crosses back down through S1 (failed bounce / breakdown).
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

TRAIN_START, TRAIN_END = "2026-07-14", "2026-10-12"   # 150d-60d ago (today=2026-12-12)
TEST_START, TEST_END = "2026-10-12", "2026-12-12"     # 60d-0d ago (today's anchor)


def compute_pivot_levels(df: pd.DataFrame, anchor: str) -> pd.DataFrame:
    """Causal, period-anchored pivot levels. `anchor` is 'D' (daily, for
    15m/1h) or 'W' (ISO-week, for 4h). Each bar gets the PP/R1/S1/R2/S2
    computed from the immediately PRIOR completed period's H/L/C -- no
    lookahead (the current period's own H/L/C is never used for its own
    levels)."""
    out = df.copy()
    ts = pd.to_datetime(out["open_time"], unit="ms", utc=True)
    if anchor == "D":
        period_key = ts.dt.date
    else:
        period_key = ts.dt.to_period("W").apply(lambda p: p.start_time.date())
    out["_period"] = period_key

    period_hlc = out.groupby("_period").agg(H=("high", "max"), L=("low", "min"),
                                             C=("close", "last"))
    period_hlc["PP"] = (period_hlc["H"] + period_hlc["L"] + period_hlc["C"]) / 3.0
    period_hlc["R1"] = 2 * period_hlc["PP"] - period_hlc["L"]
    period_hlc["S1"] = 2 * period_hlc["PP"] - period_hlc["H"]
    period_hlc["R2"] = period_hlc["PP"] + (period_hlc["H"] - period_hlc["L"])
    period_hlc["S2"] = period_hlc["PP"] - (period_hlc["H"] - period_hlc["L"])
    # Shift by one period so bar in period N uses period N-1's levels.
    prior = period_hlc[["PP", "R1", "S1", "R2", "S2"]].shift(1)
    prior.columns = [f"piv_{c}" for c in prior.columns]

    out = out.join(prior, on="_period")
    return out.drop(columns=["_period"])


class PivotPointBounceStrategy(Strategy):
    """Classic floor-trader pivot S1-bounce, long-only. BUY on a close
    crossing up through the prior period's S1 level; exit on a close
    crossing up through PP (take-profit) or back down through S1
    (failed-bounce stop). Levels are static for the whole period and
    recomputed causally from the PRIOR period's H/L/C only."""
    id = "pivot_point_bounce"
    name = "Pivot Point S1 Bounce"
    description = ("BUY on close crossing up through the prior day/week's "
                    "classic floor-trader S1 support level; exit at the "
                    "pivot (PP) or on a close back below S1. Unchanged "
                    "exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("anchor", "Pivot anchor period", "select", "D", choices=["D", "W"]),
        ]

    def required_history(self) -> int:
        return 5

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        return compute_pivot_levels(df, self.params["anchor"])

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        prev_close = float(prev["close"])
        pp, s1 = row["piv_PP"], row["piv_S1"]

        if pd.isna(pp) or pd.isna(s1) or pd.isna(prev["piv_S1"]) or pd.isna(prev["piv_PP"]):
            return self.hold(symbol, "pivot levels warming up", price=close)

        state = f"close={close:.6g} prev_close={prev_close:.6g} PP={pp:.6g} S1={s1:.6g}"

        if position is None:
            if prev_close <= prev["piv_S1"] and close > s1:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"S1 bounce buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if prev_close <= prev["piv_PP"] and close > pp:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"pivot take-profit exit signal. {state}", price=close)
        if prev_close >= prev["piv_S1"] and close < s1:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"failed-bounce breakdown exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = PivotPointBounceStrategy(params)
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
    # entry (precedent: Run 134/136/143/144/145). Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    # Daily anchor for 15m/1h (levels recompute once per UTC day), weekly
    # anchor for 4h (levels recompute once per ISO week -- a day only has
    # 6 bars at 4h, too few/too close to the 30-trade floor per period).
    configs = [("15m", 10, "D"), ("1h", 30, "D"), ("4h", 90, "W")]

    cache = {}
    for tf, buffer_days, anchor in configs:
        print(f"\n=== fetching timeframe {tf} ===")
        train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
        test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)

        params = {"timeframe": tf, "anchor": anchor}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} pivot(anchor={anchor})"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/e0ee943b-ba7c-53d4-8913-3dc26d983613/scratchpad/pivot_results.json"
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
