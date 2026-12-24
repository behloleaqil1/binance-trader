"""Research script (NOT production code): Run 164, Zigzag Percentage Swing
Breakout -- a 52nd mechanically distinct strategy family.

The DCA self-correction check is NOT due this run (next actionable date set
by Run 162 was 2026-12-25; today is 2026-12-24) -- this run covers only the
new-family half.

Zigzag construction: a confirmed swing pivot (high or low) is recorded only
once price has retraced >= pct_threshold from the running extreme since the
last confirmed pivot (classic zigzag filter -- discards any move smaller than
the threshold as noise). Entry/exit: BUY when close breaks above the last
CONFIRMED swing high, exit (SELL) when close breaks below the last CONFIRMED
swing low -- a support/resistance breakout framing, same high-level shape as
Donchian/Pivot-Points/ORB/Fractal, but mechanically distinct from all of
them:
  - Donchian (closed): a rolling N-BAR window extreme, recomputed every bar,
    no retracement/confirmation logic at all -- the "last N bars' high" is a
    swing level only by construction, not by any price-behavior criterion.
  - Pivot Points / ORB (closed): levels anchored to a fixed CALENDAR period
    boundary (prior day/week, or the current session's opening bars), not to
    the sequence of price moves itself.
  - Williams Fractal (closed): confirmation is purely a BAR-COUNT symmetric
    window (n bars either side must be less extreme) -- it can and does
    confirm pivots a few ticks apart if the bar pattern is right, with no
    regard for how far price actually moved.
  - Renko (closed): also uses a PERCENTAGE price-displacement threshold like
    zigzag, but Renko discards the time axis entirely and reconstructs a new
    brick series; zigzag keeps the original time-indexed series intact and
    only flags certain bars as confirmed pivots, trading breakouts of the
    resulting swing-high/swing-low PRICE LEVELS (support/resistance), not a
    brick trend-state flip.
Zigzag is therefore the first level-breakout construction whose confirmation
rule is a PRICE-PERCENTAGE retracement filter applied to the running
extreme-since-last-pivot, on the ORIGINAL time-indexed series.

Long-only (engine registry strategy has no shorting); exchange-side 2%/4%
SL/TP unchanged throughout -- never loosened. Standalone research strategy
class here, NOT registered in app/strategies/registry.py and NOT touching
any production file -- only promoted if it clears the anti-noise bar (OOS
PF > 1.1 AND >= 30 OOS trades) on a genuine held-out window, AND survives a
3rd-window check.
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

TRAIN_START, TRAIN_END = "2026-07-27", "2026-10-25"   # 150d-60d ago (today=2026-12-24)
TEST_START, TEST_END = "2026-10-25", "2026-12-24"     # 60d-0d ago (today's anchor)

# Retracement threshold as a percentage of the running extreme. Scaled per TF
# to roughly match each TF's typical swing amplitude (same "tight/classic/
# wide"-style ladder shape used by every prior multi-param sweep, e.g. Renko's
# BRICK_PCTS, Run 163).
ZIGZAG_PCTS = {
    "15m": [0.005, 0.01, 0.02],
    "1h":  [0.01, 0.02, 0.04],
    "4h":  [0.02, 0.04, 0.08],
}


def zigzag_levels(high: np.ndarray, low: np.ndarray, close: np.ndarray,
                   pct: float) -> tuple[np.ndarray, np.ndarray]:
    """Return per-bar (last_confirmed_swing_high, last_confirmed_swing_low)
    arrays, using only information available up to and including bar i (no
    lookahead -- a pivot is only "confirmed" once the retracement has
    actually happened on a later bar, and the confirmed level is attributed
    starting at the bar where the retracement condition fires, not at the
    pivot bar itself).

    State machine: track the running extreme since the last confirmed pivot
    and its direction. While tentatively in an "up leg" (looking for a swing
    high), any new bar high above the running extreme resets it; once close
    retraces down from that extreme by >= pct, the running extreme is
    confirmed as a swing HIGH and the machine flips to looking for a swing
    low (and vice versa). This is the standard zigzag/percentage-filter
    pivot algorithm.
    """
    n = len(close)
    last_high = np.full(n, np.nan)
    last_low = np.full(n, np.nan)
    if n == 0:
        return last_high, last_low

    # direction: 1 = looking for a swing high (running extreme is a high),
    # -1 = looking for a swing low. Seed from the first bar.
    direction = 1
    extreme = high[0]
    extreme_idx = 0
    confirmed_high = np.nan
    confirmed_low = np.nan

    for i in range(n):
        h, l, c = high[i], low[i], close[i]
        if direction == 1:
            if h > extreme:
                extreme = h
                extreme_idx = i
            elif extreme > 0 and (extreme - c) / extreme >= pct:
                confirmed_high = extreme
                direction = -1
                extreme = l
                extreme_idx = i
        else:
            if l < extreme:
                extreme = l
                extreme_idx = i
            elif extreme > 0 and (c - extreme) / extreme >= pct:
                confirmed_low = extreme
                direction = 1
                extreme = h
                extreme_idx = i
        last_high[i] = confirmed_high
        last_low[i] = confirmed_low
    return last_high, last_low


class ZigzagSwingBreakoutStrategy(Strategy):
    """BUY on close breaking above the last CONFIRMED zigzag swing high.
    Exit (SELL) on close breaking below the last CONFIRMED zigzag swing low.
    Long-only."""
    id = "zigzag_swing_breakout"
    name = "Zigzag Percentage Swing Breakout"
    description = ("Confirms swing highs/lows only after a >=pct retracement "
                    "from the running extreme (classic zigzag filter) and "
                    "trades breakouts of those confirmed levels. Unchanged "
                    "exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("zigzag_pct", "Retracement threshold (% of extreme)", "number", 0.02),
        ]

    def required_history(self) -> int:
        return 50

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        h = out["high"].values.astype(float)
        l = out["low"].values.astype(float)
        c = out["close"].values.astype(float)
        sh, sl = zigzag_levels(h, l, c, float(self.params["zigzag_pct"]))
        out["zz_high"] = sh
        out["zz_low"] = sl
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        zh, zl = row["zz_high"], row["zz_low"]
        prev_zh, prev_zl = prev["zz_high"], prev["zz_low"]
        state = f"close={close:.6g} zz_high={zh} zz_low={zl}"

        broke_up = (not pd.isna(zh)) and (not pd.isna(prev_zh)) and \
            close > zh and prev["close"] <= prev_zh
        broke_down = (not pd.isna(zl)) and (not pd.isna(prev_zl)) and \
            close < zl and prev["close"] >= prev_zl

        if position is None:
            if broke_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"Close broke above confirmed swing high. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if broke_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"Close broke below confirmed swing low. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = ZigzagSwingBreakoutStrategy(params)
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
    # entry (precedent: Run 134/136/143-154/157/159-163). Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    configs = [(tf, pct) for tf in ["15m", "1h", "4h"] for pct in ZIGZAG_PCTS[tf]]
    buffer_days_by_tf = {"15m": 15, "1h": 45, "4h": 120}

    cache = {}
    for tf, pct in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            buffer_days = buffer_days_by_tf[tf]
            cache[tf] = {
                "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
                "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
            }
        train_dfs, test_dfs = cache[tf]["train"], cache[tf]["test"]

        params = {"timeframe": tf, "zigzag_pct": pct}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} zigzag_pct={pct}"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/zigzag_swing_breakout_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
