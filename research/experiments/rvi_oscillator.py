"""Research script (NOT production code): Relative Vigor Index (RVI)
signal-line crossover, the 33rd mechanically distinct strategy family
tested.

Per DISTILLED LEARNINGS after Run 142: 32 strategy families are closed,
spanning every combination of price input, dispersion statistic, smoothing
method and entry framing tried so far. RVI (John Ehlers / classic TA
indicator) has never been built or backtested in this programme.

Mechanically distinct from every closed family:
  - Input is (close - open) scaled by (high - low), i.e. a CANDLE-BODY-
    VS-RANGE "vigor" statistic on EACH bar -- no prior family has used the
    OPEN price as a signal input at all (every oscillator/MA family used
    close/high/low/typical/volume-weighted price; Heikin-Ashi [Run 124]
    reconstructed OHLC but fed the reconstructed CLOSE into a trend-flip
    rule, never differenced close-vs-open directly; Wick Reversal [closed]
    read candle shape but as a discrete single-bar PATTERN detector, not a
    continuous smoothed oscillator).
  - Smoothing is a symmetric 4-bar FIR filter with weights (1,2,2,1)/6 on
    both the numerator and denominator *before* taking their ratio, then
    the same (1,2,2,1)/6 filter again on the resulting ratio's rolling-SMA
    to build a signal line. No prior family used a symmetric weight shape
    (Coppock's WMA, Run 139, decays linearly by recency rank; every EMA/
    Wilder-SMMA family decays exponentially from most-recent; none has
    peaked in the MIDDLE of its window the way (1,2,2,1) does).
  - Entry mechanic is a signal-LINE crossover (RVI vs its own smoothed
    signal line), distinct from: zone-band crossing a fixed threshold
    (RSI/MFI/CMO/Stochastic), crossing a different underlying statistic
    like a price/MA (trend_momentum, KAMA, Williams Alligator), or a
    zero-line cross (TRIX, Coppock, Force Index, DMI). The only prior
    signal-line-of-itself construction was MACD-inside-trend_momentum
    (never isolated on its own) and Stochastic %K/%D (Run 141, but %D is
    a plain SMA of %K, not a symmetric FIR of a close/open-vs-range ratio).

Entry/exit mechanic: BUY when RVI crosses up through its signal line
(bullish vigor turning up); exit (SELL) when RVI crosses down through its
signal line. Long-only (engine has no shorting for this registry
strategy). Exchange-side 2%/4% SL/TP unchanged throughout -- never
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

TRAIN_START, TRAIN_END = "2026-07-13", "2026-10-11"   # 150d-60d ago (today=2026-12-10)
TEST_START, TEST_END = "2026-10-11", "2026-12-10"     # 60d-0d ago (today's anchor)


def _fir4(x: np.ndarray) -> np.ndarray:
    """Causal symmetric (1,2,2,1)/6 FIR filter: out[i] uses x[i], x[i-1],
    x[i-2], x[i-3] only (no lookahead). NaN for i<3."""
    n = len(x)
    out = np.full(n, np.nan)
    for i in range(3, n):
        out[i] = (x[i] + 2 * x[i - 1] + 2 * x[i - 2] + x[i - 3]) / 6.0
    return out


def rvi(open_: np.ndarray, high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int):
    """Causal Relative Vigor Index + signal line.
    num = FIR4(close-open); den = FIR4(high-low)
    rvi = SMA(num, period) / SMA(den, period)
    signal = FIR4(rvi)
    """
    body = close - open_
    rng = high - low
    num_f = _fir4(body)
    den_f = _fir4(rng)
    n = len(close)
    rvi_out = np.full(n, np.nan)
    num_sma = pd.Series(num_f).rolling(period).mean().values
    den_sma = pd.Series(den_f).rolling(period).mean().values
    for i in range(n):
        if np.isnan(num_sma[i]) or np.isnan(den_sma[i]):
            continue
        rvi_out[i] = num_sma[i] / den_sma[i] if abs(den_sma[i]) > 1e-12 else 0.0
    signal_out = _fir4(rvi_out)
    return rvi_out, signal_out


class RviSignalCrossStrategy(Strategy):
    """BUY when RVI crosses up through its own signal line. Exit (SELL)
    when RVI crosses down through its signal line. All computed causally."""
    id = "rvi_signal_cross"
    name = "Relative Vigor Index Signal-Line Cross"
    description = ("RVI: symmetric-FIR-smoothed (close-open)/(high-low) "
                    "ratio vs its own FIR-smoothed signal line. BUY on "
                    "RVI crossing up through signal; exit on RVI crossing "
                    "down through signal. Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "RVI SMA lookback (bars)", "int", 10, min=5, max=30),
        ]

    def required_history(self) -> int:
        return int(self.params["period"]) + 15

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        period = int(self.params["period"])
        rvi_vals, sig_vals = rvi(
            out["open"].values.astype(float),
            out["high"].values.astype(float),
            out["low"].values.astype(float),
            out["close"].values.astype(float),
            period,
        )
        out["rvi"] = rvi_vals
        out["rvi_signal"] = sig_vals
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        rvi_now, rvi_prev = row["rvi"], prev["rvi"]
        sig_now, sig_prev = row["rvi_signal"], prev["rvi_signal"]
        if pd.isna(rvi_now) or pd.isna(rvi_prev) or pd.isna(sig_now) or pd.isna(sig_prev):
            return self.hold(symbol, "rvi warming up", price=close)

        state = f"close={close:.6g} rvi={rvi_now:.4f} sig={sig_now:.4f}"
        cross_up = rvi_prev <= sig_prev and rvi_now > sig_now
        cross_down = rvi_prev >= sig_prev and rvi_now < sig_now

        if position is None:
            if cross_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"rvi cross-up through signal line buy. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if cross_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"rvi cross-down through signal line exit. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = RviSignalCrossStrategy(params)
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
    # Diagnostic only: disable the adaptive-sizing/probation lock to see the
    # underlying signal quality when the high-frequency whipsaw signal gets
    # starved of trades under production risk (precedent: Run 134/136).
    # Never shipped, never changes the production decision -- read-only check.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    configs = []
    for tf, buffer_days in (("15m", 10), ("1h", 30), ("4h", 90)):
        for period in (10, 14, 20):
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
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} rvi(period={period})"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/b60c3527-9274-5512-9972-679e5d5ac88d/scratchpad/rvi_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
