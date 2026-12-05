"""Research script (NOT production code): Vortex Indicator (VI+/VI-)
Crossover, the 22nd mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 131: 21 strategy families are closed
(trend_momentum, mean_reversion, grid, Donchian breakout, Supertrend,
Capitulation Wick Reversal, BB-width squeeze breakout, Price-vs-RSI
divergence, Ichimoku Cloud, VWAP Band Reversion, Keltner Channel Breakout,
Stochastic RSI Crossover, Parabolic SAR Stop-and-Reverse, OBV Trend
Confirmation, Chaikin Money Flow, Heikin-Ashi Trend Flip, CCI Band
Cross-back, Awesome Oscillator, Aroon Indicator, Linear Regression
Channel, KAMA Trend Cross). Vortex is mechanically distinct from all of
them:
  - Every prior directional-movement-style construction in this programme
    (ADX/DMI, used only as a GATE, never as the primary entry signal) reads
    consecutive HIGH-HIGH and LOW-LOW differences (+DM = this high - prev
    high if positive and larger than the low-side move; -DM mirrors it on
    lows). Vortex instead reads CROSS differences: +VM = |high - prev_low|
    (how far this bar's high reached above the *previous* bar's low) and
    -VM = |low - prev_high| (how far this bar's low reached below the
    *previous* bar's high). This is the first construction in the
    programme built on cross-bar high/low differences rather than
    same-side (high-vs-high, low-vs-low) differences, true-range deviation
    from a moving average/band, or any single-price-series (close/median/
    typical/volume-weighted) statistic.
  - +VI and -VI are each a ROLLING-SUM ratio: sum(+VM over N bars) /
    sum(true range over N bars), and the mirror for -VI. This is also the
    first construction using a ratio of two independently-accumulated
    rolling sums (rather than a single rolling stat compared to price, or
    a single bounded oscillator formula).
  - Entry/exit: classic Vortex signal is a crossover of the two lines
    themselves (BUY when +VI crosses above -VI; exit when -VI crosses back
    above +VI) -- the same crossover *framing* already used elsewhere
    (EMA cross, KAMA cross, Stochastic RSI %K/%D cross) but applied to two
    independently-normalized directional-pressure ratios instead of a
    price-vs-average or oscillator-vs-oscillator-of-itself comparison.

Long-only (engine has no shorting for this registry strategy). Exchange-
side 2%/4% SL/TP unchanged throughout -- never loosened.

Standalone research strategy class here, NOT registered in
app/strategies/registry.py and NOT touching any production file -- only
promoted if it clears the anti-noise bar (OOS PF > 1.1 AND >= 30 OOS trades)
on a genuine held-out window, AND survives a 3rd-window check.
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

TRAIN_START, TRAIN_END = "2026-07-08", "2026-10-06"   # 150d-60d ago (today=2026-12-05)
TEST_START, TEST_END = "2026-10-06", "2026-12-05"     # 60d-0d ago (today's anchor)


def vortex(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int):
    """Causal (no-lookahead) Vortex Indicator.
    TR[i] = max(high[i]-low[i], |high[i]-close[i-1]|, |low[i]-close[i-1]|)
    +VM[i] = |high[i] - low[i-1]|
    -VM[i] = |low[i] - high[i-1]|
    +VI[i] = sum(+VM, i-period+1..i) / sum(TR, i-period+1..i)
    -VI[i] = sum(-VM, i-period+1..i) / sum(TR, i-period+1..i)
    NaN until index >= period (need period prior bars plus the i-1 shift)."""
    n = len(close)
    plus_vi = np.full(n, np.nan)
    minus_vi = np.full(n, np.nan)
    if n <= period:
        return plus_vi, minus_vi
    tr = np.zeros(n)
    plus_vm = np.zeros(n)
    minus_vm = np.zeros(n)
    for i in range(1, n):
        tr[i] = max(high[i] - low[i], abs(high[i] - close[i - 1]), abs(low[i] - close[i - 1]))
        plus_vm[i] = abs(high[i] - low[i - 1])
        minus_vm[i] = abs(low[i] - high[i - 1])
    for i in range(period, n):
        sum_tr = tr[i - period + 1:i + 1].sum()
        sum_pvm = plus_vm[i - period + 1:i + 1].sum()
        sum_mvm = minus_vm[i - period + 1:i + 1].sum()
        if sum_tr > 1e-12:
            plus_vi[i] = sum_pvm / sum_tr
            minus_vi[i] = sum_mvm / sum_tr
    return plus_vi, minus_vi


class VortexCrossStrategy(Strategy):
    """BUY when +VI crosses from <=-VI to >-VI. Exit (SELL) when -VI
    crosses back above +VI. All computed causally left-to-right."""
    id = "vortex_cross"
    name = "Vortex Indicator Crossover"
    description = ("Vortex +VI/-VI: rolling-sum ratio of cross-bar "
                    "high/low directional movement to true range. BUY on "
                    "+VI crossing above -VI; exit on -VI crossing back "
                    "above +VI. Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "Vortex lookback (bars)", "int", 14, min=10, max=30),
        ]

    def required_history(self) -> int:
        return int(self.params["period"]) + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        period = int(self.params["period"])
        plus_vi, minus_vi = vortex(
            out["high"].values.astype(float),
            out["low"].values.astype(float),
            out["close"].values.astype(float),
            period,
        )
        out["plus_vi"] = plus_vi
        out["minus_vi"] = minus_vi
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
               position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        pv_now, mv_now = row["plus_vi"], row["minus_vi"]
        pv_prev, mv_prev = prev["plus_vi"], prev["minus_vi"]
        if pd.isna(pv_now) or pd.isna(mv_now) or pd.isna(pv_prev) or pd.isna(mv_prev):
            return self.hold(symbol, "vortex warming up", price=close)

        state = f"close={close:.6g} +vi={pv_now:.4f} -vi={mv_now:.4f} prev_+vi={pv_prev:.4f} prev_-vi={mv_prev:.4f}"
        cross_up = pv_prev <= mv_prev and pv_now > mv_now
        cross_down = mv_prev <= pv_prev and mv_now > pv_now

        if position is None:
            if cross_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"+vi cross-up buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if cross_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"-vi cross-down exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = VortexCrossStrategy(params)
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
    risk = RiskConfig()

    results = []
    configs = []
    for tf, buffer_days in (("15m", 10), ("1h", 30), ("4h", 90)):
        for period in (14, 21, 28):
            configs.append((tf, buffer_days, period))

    cache = {}
    for tf, buffer_days, period in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            cache[tf] = (train_dfs, test_dfs)
        train_dfs, test_dfs = cache[tf]

        params = {"timeframe": tf, "period": period}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk)
        label = f"{tf} vortex(period={period})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/0726dd30-5f70-51b1-8dfc-068a7130a9f2/scratchpad/vortex_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
