"""Research script (NOT production code): Fibonacci Retracement Bounce, the
54th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 165: 53 strategy families are closed,
including every rolling-window band/extreme (Donchian/Keltner/BB/VWAP/
Linear Regression Channel), every period-anchored static level (Pivot
Points/ORB), the one sparse event-confirmed local-extremum detector
(Williams Fractal, Run 152 -- BUY on breaking OUT of the confirmed extreme
itself), and the one percentage-retracement-FILTERED pivot confirmation
(Zigzag Swing Breakout, Run 164 -- retracement depth gates which pivots
COUNT as confirmed, then trades breakouts of those levels, same
breakout-of-the-extreme framing as Donchian/Fractal).

Fibonacci Retracement Bounce is mechanically distinct from all of those: it
is the first construction whose trade level is NOT one of the two anchor
points themselves (a confirmed swing high or low) but a FIXED-RATIO
interior point COMPUTED BETWEEN two confirmed swing points
(level = high - (high-low)*ratio), and the entry is a BOUNCE off that
interior level (price retraces INTO the level and reverses), the opposite
trade direction from every prior extreme-based family (Donchian/Fractal/
Zigzag all enter on a BREAKOUT past the extreme; this enters on a
REVERSAL before reaching it). Also distinct from Zigzag: zigzag_pct governs
which swings are confirmed as pivots at all (an event-filter), while
fib_ratio here does not affect which swings are confirmed -- it only
places an interior level BETWEEN two already-confirmed swings (reusing
Williams Fractal's n-bar-each-side local-extremum confirmation, n_bars=3
fixed, since the free variable under test is the ratio, not the window).

Construction: using Williams-Fractal-style confirmed swing highs/lows
(n_bars=3 each side, same causal n-bar-later confirmation as Run 152),
track whichever swing point (high or low) was confirmed MOST RECENTLY.
When the most recent confirmed swing is a HIGH and the one immediately
before it (chronologically) was a LOW -- i.e. we are in a pullback phase
after an up-swing -- compute the retracement level:
    level = swing_high - (swing_high - swing_low) * fib_ratio
BUY when close crosses UP through `level` from below (a bounce: price
dipped into the retracement zone and is turning back up). Exit (SELL) when
either (a) close crosses back DOWN through the current `level`, or (b) the
up-swing/pullback regime itself is invalidated by a fresh confirmed swing
low printing before the next swing high (the reference pair goes stale).
Long-only. Exchange-side 2%/4% SL/TP unchanged throughout -- never
loosened.

Standalone research strategy class here, NOT registered in
app/strategies/registry.py and NOT touching any production file -- only
promoted if it clears the anti-noise bar (OOS PF > 1.1 AND >= 30 OOS
trades) on a genuine held-out window, AND survives a 3rd-window check.
"""
import asyncio
import json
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
N_BARS = 3   # fixed fractal half-window; fib_ratio is the swept variable

TRAIN_START, TRAIN_END = "2026-07-28", "2026-10-26"   # 150d-60d ago (today=2026-12-25)
TEST_START, TEST_END = "2026-10-26", "2026-12-25"     # 60d-0d ago (today's anchor)


def compute_fib_levels(df: pd.DataFrame, n: int, ratio: float) -> pd.DataFrame:
    """Causal, event-confirmed fractal swing points (same lag-n confirmation
    as Williams Fractal, Run 152), then a fib retracement level computed
    between the two most recently confirmed swing points whenever the most
    recent is a HIGH following a LOW (up-swing pullback regime). No
    lookahead: every value used at bar i was knowable at or before i."""
    out = df.copy()
    window = 2 * n + 1
    roll_max = out["high"].rolling(window, center=True).max()
    roll_min = out["low"].rolling(window, center=True).min()
    is_frac_high = out["high"] == roll_max
    is_frac_low = out["low"] == roll_min

    idx = np.arange(len(out))
    # Confirmation index: the bar position (not value) at which each fractal
    # was knowable, i.e. idx of the extreme bar + n, forward-filled.
    high_val = out["high"].where(is_frac_high)
    low_val = out["low"].where(is_frac_low)
    high_confirm_idx = pd.Series(np.where(is_frac_high, idx, np.nan), index=out.index).shift(n)
    low_confirm_idx = pd.Series(np.where(is_frac_low, idx, np.nan), index=out.index).shift(n)
    # "origin index" (the actual swing bar, pre-shift) travels with ffill so
    # we can compare WHICH swing (high vs low) is chronologically more recent.
    high_origin_idx = pd.Series(np.where(is_frac_high, idx, np.nan), index=out.index).shift(n).ffill()
    low_origin_idx = pd.Series(np.where(is_frac_low, idx, np.nan), index=out.index).shift(n).ffill()
    last_high = high_val.shift(n).ffill()
    last_low = low_val.shift(n).ffill()

    up_pullback = (high_origin_idx.notna() & low_origin_idx.notna()
                   & (low_origin_idx < high_origin_idx))
    valid = up_pullback & (last_high > last_low)
    level = last_high - (last_high - last_low) * ratio
    out["fib_level"] = level.where(valid)
    out["up_pullback"] = valid
    return out


class FibRetracementBounceStrategy(Strategy):
    """Fibonacci retracement bounce, long-only. BUY when close crosses up
    through a fib level computed between the most recent confirmed swing
    low and the swing high that followed it; exit on a close crossing back
    down through that level, or on regime invalidation (a fresh swing low
    prints before the next swing high)."""
    id = "fib_retracement_bounce"
    name = "Fibonacci Retracement Bounce"
    description = ("BUY on close bouncing back up through a fib retracement "
                    "level between the last confirmed swing low->high pair; "
                    "exit on close crossing back below that level or on "
                    "regime invalidation. Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("fib_ratio", "Retracement ratio", "number", 0.5),
        ]

    def required_history(self) -> int:
        return max(20, 8 * N_BARS)

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        return compute_fib_levels(df, N_BARS, float(self.params["fib_ratio"]))

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        prev_close = float(prev["close"])
        level, prev_level = row["fib_level"], prev["fib_level"]
        valid, prev_valid = bool(row["up_pullback"]), bool(prev["up_pullback"])

        state = f"close={close:.6g} prev_close={prev_close:.6g} level={level} valid={valid}"

        if position is None:
            if valid and prev_valid and prev_close <= prev_level and close > level:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"fib retracement bounce buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if not valid:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"regime invalidated (fresh swing low before next high). {state}",
                          price=close)
        if prev_valid and prev_close >= prev_level and close < level:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"fib level breakdown exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = FibRetracementBounceStrategy(params)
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
    # entry (precedent: Run 134/136/143-154/157/159-163/165).
    # Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    configs = [(tf, r) for tf in ["15m", "1h", "4h"] for r in [0.382, 0.5, 0.618]]
    buffer_days_by_tf = {"15m": 10, "1h": 30, "4h": 90}

    cache = {}
    for tf, ratio in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            buffer_days = buffer_days_by_tf[tf]
            cache[tf] = {
                "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
                "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
            }
        train_dfs, test_dfs = cache[tf]["train"], cache[tf]["test"]

        params = {"timeframe": tf, "fib_ratio": ratio}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} fib_ratio={ratio}"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/fib_retracement_bounce_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
