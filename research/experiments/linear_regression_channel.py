"""Research script (NOT production code): Linear Regression Channel, the
20th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 129: 19 strategy families are closed
(trend_momentum, mean_reversion, grid, Donchian breakout, Supertrend,
Capitulation Wick Reversal, BB-width squeeze breakout, Price-vs-RSI
divergence, Ichimoku Cloud, VWAP Band Reversion, Keltner Channel Breakout,
Stochastic RSI Crossover, Parabolic SAR Stop-and-Reverse, OBV Trend
Confirmation, Chaikin Money Flow, Heikin-Ashi Trend Flip, CCI Band
Cross-back, Awesome Oscillator, Aroon Indicator). Linear Regression Channel
is mechanically distinct from all of them:
  - Every prior trend/band construction in the programme derives its
    center line from a MOVING AVERAGE (SMA/EMA: trend_momentum, Bollinger/
    mean_reversion, Keltner) or from the raw LEVEL of a rolling high/low
    (Donchian, Supertrend, Aroon). None fits a least-squares (OLS) line to
    the trailing window of closes. A linear-regression line is the
    minimum-sum-of-squared-residuals fit over the whole window, not a
    recency-weighted average (EMA) or a simple average (SMA) -- a genuinely
    different statistical primitive.
  - The band width here is the stddev of the OLS *residuals* (how far each
    close sat from the fitted trend line), not price stddev around a
    moving average (Bollinger) and not ATR (Keltner) -- another new
    dispersion statistic for the programme (residual dispersion around a
    fitted trend, vs dispersion around a lagging average or true-range
    volatility).
  - Two mechanically distinct entry framings swept here, both gated on the
    fitted slope's sign (slope>0 required for any BUY -- long-only engine):
    "reversion" -- BUY when close dips to/below the lower band within an
    uptrend (expect reversion back up to the fitted line); exit when close
    recovers back above the fitted line. "breakout" -- BUY when close
    breaks above the upper band within an uptrend (momentum continuation
    beyond the fitted trend); exit when close falls back below the fitted
    line. Same regression-channel primitive, opposite read of a band
    touch, directly mirroring the reversion-vs-breakout contrast already
    explored for Bollinger (mean_reversion) vs Donchian/Keltner, but on a
    construction neither of those uses.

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


def rolling_linreg(close: np.ndarray, period: int):
    """Causal (no-lookahead) rolling OLS fit: for each bar i >= period-1,
    fit y = a + b*x over x=0..period-1 against close[i-period+1:i+1],
    return (slope, fitted-value-at-current-bar, residual-stddev) arrays,
    NaN before the window is full. Pure closed-form OLS (no numpy
    polyfit/lstsq call), so it's a plain O(period) dot product per bar."""
    n = len(close)
    slope = np.full(n, np.nan)
    reg_val = np.full(n, np.nan)
    resid_std = np.full(n, np.nan)
    x = np.arange(period, dtype=float)
    sx = x.sum()
    sx2 = (x * x).sum()
    denom = period * sx2 - sx * sx
    for i in range(period - 1, n):
        y = close[i - period + 1: i + 1]
        sy = y.sum()
        sxy = (x * y).sum()
        b = (period * sxy - sx * sy) / denom
        a = (sy - b * sx) / period
        pred = a + b * x
        slope[i] = b
        reg_val[i] = pred[-1]
        resid_std[i] = (y - pred).std()
    return slope, reg_val, resid_std


class LinearRegressionChannelStrategy(Strategy):
    """Fit an OLS line to the trailing `period` closes each bar. slope>0
    required for any BUY. mode="reversion": BUY when close<=lower band
    (reg_val - k*resid_std); exit when close recovers >= reg_val (the
    fitted line itself). mode="breakout": BUY when close>=upper band
    (reg_val + k*resid_std); exit when close falls back <= reg_val. All
    computed causally left-to-right (no lookahead: decide() at bar i only
    ever reads columns already populated using data from bars <= i)."""
    id = "linear_regression_channel"
    name = "Linear Regression Channel"
    description = ("OLS-fit trend line over a trailing window; band = "
                    "residual stddev * k. reversion: buy a dip to the "
                    "lower band within an uptrend, exit at the fitted "
                    "line. breakout: buy a break above the upper band "
                    "within an uptrend, exit when price falls back "
                    "through the fitted line. Unchanged exchange-side "
                    "SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "Regression lookback (bars)", "int", 50, min=10, max=100),
            ParamSpec("k", "Band width (residual stddev multiplier)", "float", 2.0, min=0.5, max=4.0),
            ParamSpec("mode", "Entry mode", "select", "reversion",
                      choices=["reversion", "breakout"]),
        ]

    def required_history(self) -> int:
        return int(self.params["period"]) + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        period = int(self.params["period"])
        slope, reg_val, resid_std = rolling_linreg(out["close"].values.astype(float), period)
        out["lr_slope"] = slope
        out["lr_val"] = reg_val
        out["lr_std"] = resid_std
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
               position: PositionView | None) -> Signal:
        p = self.params
        row = df.iloc[i]
        close = float(row["close"])
        slope, reg_val, std = row["lr_slope"], row["lr_val"], row["lr_std"]
        if pd.isna(slope) or pd.isna(reg_val) or pd.isna(std):
            return self.hold(symbol, "regression warming up", price=close)

        k = float(p["k"])
        upper = reg_val + k * std
        lower = reg_val - k * std
        state = f"close={close:.6g} reg={reg_val:.6g} slope={slope:.4g} upper={upper:.6g} lower={lower:.6g}"

        if p["mode"] == "reversion":
            bullish_signal = slope > 0 and close <= lower
        else:
            bullish_signal = slope > 0 and close >= upper

        if position is None:
            if bullish_signal:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"linreg {p['mode']} buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if p["mode"] == "reversion":
            exit_signal = close >= reg_val
        else:
            exit_signal = close <= reg_val

        if exit_signal:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"linreg {p['mode']} exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = LinearRegressionChannelStrategy(params)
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
        for period in (20, 50):
            for k in (1.5, 2.0):
                for mode in ("reversion", "breakout"):
                    configs.append((tf, buffer_days, period, k, mode))

    cache = {}
    for tf, buffer_days, period, k, mode in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            cache[tf] = (train_dfs, test_dfs)
        train_dfs, test_dfs = cache[tf]

        params = {"timeframe": tf, "period": period, "k": k, "mode": mode}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk)
        label = f"{tf} linreg(period={period},k={k},mode={mode})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/69ca52fa-b9fa-5a93-8802-04460f1e11b8/scratchpad/linreg_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
