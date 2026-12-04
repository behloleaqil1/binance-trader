"""Research script (NOT production code): KAMA (Kaufman Adaptive Moving
Average) Trend Cross, the 21st mechanically distinct strategy family
tested.

Per DISTILLED LEARNINGS after Run 130: 20 strategy families are closed
(trend_momentum, mean_reversion, grid, Donchian breakout, Supertrend,
Capitulation Wick Reversal, BB-width squeeze breakout, Price-vs-RSI
divergence, Ichimoku Cloud, VWAP Band Reversion, Keltner Channel Breakout,
Stochastic RSI Crossover, Parabolic SAR Stop-and-Reverse, OBV Trend
Confirmation, Chaikin Money Flow, Heikin-Ashi Trend Flip, CCI Band
Cross-back, Awesome Oscillator, Aroon Indicator, Linear Regression
Channel). KAMA is mechanically distinct from all of them:
  - Every prior moving-average-based family (trend_momentum's EMA,
    mean_reversion's/Keltner's SMA/EMA, Linear Regression Channel's OLS
    fit) uses a FIXED smoothing rule: a fixed lookback period, a fixed
    EMA decay constant, or a fixed-window least-squares fit. KAMA's
    smoothing constant is itself DATA-ADAPTIVE: it is recomputed every
    bar from an "efficiency ratio" (net directional displacement over the
    lookback divided by the sum of absolute bar-to-bar moves -- i.e. how
    much of the recent path was net progress vs back-and-forth noise).
    When the market is trending cleanly, ER->1 and KAMA tracks price
    almost as fast as the raw close (approaches the "fast" EMA constant,
    period 2). When the market is choppy, ER->0 and KAMA nearly freezes
    (approaches the "slow" EMA constant, period 30). No prior family in
    this programme varies its own smoothing speed based on a measured
    noise statistic -- this is the first "self-adjusting filter"
    construction, as opposed to every prior fixed-rule filter.
  - Entry/exit here is a plain price-vs-KAMA crossover (close crosses
    above/below its own adaptive average), the same crossover *framing*
    already used for trend_momentum's EMA cross, but on a line that speeds
    up in trends and slows down in chop by construction -- the hypothesis
    being that this should mechanically reduce whipsaw relative to a fixed
    EMA, if there is any edge to find at all.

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

TRAIN_START, TRAIN_END = "2026-07-07", "2026-10-05"   # 150d-60d ago (today=2026-12-04)
TEST_START, TEST_END = "2026-10-05", "2026-12-04"     # 60d-0d ago (today's anchor)


def kama(close: np.ndarray, er_period: int, fast: int = 2, slow: int = 30):
    """Causal (no-lookahead) Kaufman Adaptive Moving Average.
    ER[i] = |close[i]-close[i-er_period]| / sum(|close[j]-close[j-1]|
            for j in i-er_period+1..i)
    SC[i] = (ER[i]*(fast_sc-slow_sc) + slow_sc)^2, fast_sc=2/(fast+1),
            slow_sc=2/(slow+1)
    KAMA[i] = KAMA[i-1] + SC[i]*(close[i]-KAMA[i-1]); KAMA seeded at
    close[er_period] once the window is full, NaN before that."""
    n = len(close)
    out = np.full(n, np.nan)
    fast_sc = 2.0 / (fast + 1)
    slow_sc = 2.0 / (slow + 1)
    diffs = np.abs(np.diff(close))  # diffs[j] = |close[j+1]-close[j]|
    if n <= er_period:
        return out
    out[er_period] = close[er_period]
    for i in range(er_period + 1, n):
        change = abs(close[i] - close[i - er_period])
        volatility = diffs[i - er_period:i].sum()  # sum |close[j]-close[j-1]| for j=i-er_period+1..i
        er = change / volatility if volatility > 1e-12 else 0.0
        sc = (er * (fast_sc - slow_sc) + slow_sc) ** 2
        out[i] = out[i - 1] + sc * (close[i] - out[i - 1])
    return out


class KamaTrendCrossStrategy(Strategy):
    """BUY when close crosses from <=KAMA to >KAMA (and KAMA itself has
    been rising over the last `slope_lookback` bars, i.e. kama[i] >
    kama[i-slope_lookback], the trend filter). Exit (SELL) when close
    crosses back below KAMA. All computed causally left-to-right."""
    id = "kama_trend_cross"
    name = "KAMA Trend Cross"
    description = ("Kaufman Adaptive Moving Average: noise-adaptive "
                    "smoothing constant (fast in trends, slow in chop) "
                    "derived from an efficiency-ratio lookback. BUY on "
                    "close crossing above a rising KAMA; exit on close "
                    "crossing back below it. Unchanged exchange-side "
                    "SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("er_period", "Efficiency ratio lookback (bars)", "int", 10, min=5, max=30),
            ParamSpec("slope_lookback", "KAMA rising-filter lookback (bars)", "int", 5, min=0, max=20),
        ]

    def required_history(self) -> int:
        return int(self.params["er_period"]) + int(self.params["slope_lookback"]) + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        er_period = int(self.params["er_period"])
        out["kama"] = kama(out["close"].values.astype(float), er_period)
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
               position: PositionView | None) -> Signal:
        p = self.params
        slope_lb = int(p["slope_lookback"])
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        k_now, k_prev = row["kama"], prev["kama"]
        if pd.isna(k_now) or pd.isna(k_prev):
            return self.hold(symbol, "kama warming up", price=close)

        rising = True
        if slope_lb > 0 and i >= slope_lb:
            k_lb = df.iloc[i - slope_lb]["kama"]
            if pd.isna(k_lb):
                rising = False
            else:
                rising = k_now > k_lb
        state = f"close={close:.6g} kama={k_now:.6g} prev_close={float(prev['close']):.6g} prev_kama={k_prev:.6g} rising={rising}"

        cross_up = float(prev["close"]) <= k_prev and close > k_now
        cross_down = float(prev["close"]) >= k_prev and close < k_now

        if position is None:
            if cross_up and rising:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"kama cross-up buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if cross_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"kama cross-down exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = KamaTrendCrossStrategy(params)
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
    for tf, buffer_days in (("1h", 30), ("4h", 90)):
        for er_period in (10, 20):
            for slope_lookback in (0, 5):
                configs.append((tf, buffer_days, er_period, slope_lookback))

    cache = {}
    for tf, buffer_days, er_period, slope_lookback in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            cache[tf] = (train_dfs, test_dfs)
        train_dfs, test_dfs = cache[tf]

        params = {"timeframe": tf, "er_period": er_period, "slope_lookback": slope_lookback}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk)
        label = f"{tf} kama(er_period={er_period},slope_lookback={slope_lookback})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/ca2366a2-53e9-5069-83bc-d24e66d86a1a/scratchpad/kama_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
