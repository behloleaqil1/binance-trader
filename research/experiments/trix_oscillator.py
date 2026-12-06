"""Research script (NOT production code): TRIX (Triple Exponential
Average rate-of-change) signal-line crossover, the 25th mechanically
distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 134: 24 strategy families are closed
(trend_momentum, mean_reversion, grid, Donchian breakout, Supertrend,
Capitulation Wick Reversal, BB-width squeeze breakout, Price-vs-RSI
divergence, Ichimoku Cloud, VWAP Band Reversion, Keltner Channel Breakout,
Stochastic RSI Crossover, Parabolic SAR Stop-and-Reverse, OBV Trend
Confirmation, Chaikin Money Flow, Heikin-Ashi Trend Flip, CCI Band
Cross-back, Awesome Oscillator, Aroon Indicator, Linear Regression
Channel, KAMA Trend Cross, Vortex Indicator Crossover, Money Flow Index
band-cross, Fisher Transform signal cross). TRIX is mechanically distinct
from all of them:
  - Every prior moving-average-based construction (trend_momentum's EMA,
    KAMA's adaptive EMA, Linear Regression Channel's OLS fit) reads
    price LEVEL relative to the average (crossover or band distance).
    TRIX instead reads the bar-over-bar PERCENT RATE OF CHANGE of a
    triple-smoothed EMA (EMA of an EMA of an EMA) -- the first
    rate-of-change-of-a-smoothed-average construction in the programme,
    and the first to apply three cascaded layers of exponential smoothing
    before computing anything.
  - Entry/exit framing is a signal-line crossover (TRIX crosses its own
    9-period EMA, "the signal line") -- mechanically similar in SHAPE to
    MACD's line-vs-signal-line cross (MACD is only ever used as a gate
    inside trend_momentum in this programme, never isolated as a primary
    signal) and to Fisher Transform's self-vs-lag cross (Run 134), but
    applied to a percent-ROC-of-triple-EMA input rather than a raw EMA
    difference (MACD) or a transcendental-nonlinearity-reshaped bounded
    oscillator (Fisher). The triple-EMA smoothing is specifically designed
    to filter out short-term noise before the ROC is even taken, which
    should in principle produce a *slower, cleaner* signal than any prior
    family -- testing whether "cleaner but slower" fares any better than
    "fast and whipsaw-prone" against the same fee drag.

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

TRAIN_START, TRAIN_END = "2026-07-08", "2026-10-06"   # 150d-60d ago (today=2026-12-06)
TEST_START, TEST_END = "2026-10-06", "2026-12-06"     # 60d-0d ago (today's anchor)


def trix(close: np.ndarray, period: int, signal_period: int = 9):
    """Causal (no-lookahead) TRIX: percent rate-of-change of a triple-
    cascaded EMA, plus its own EMA signal line.
      ema1 = EMA(close, period)
      ema2 = EMA(ema1, period)
      ema3 = EMA(ema2, period)
      trix[i] = (ema3[i] - ema3[i-1]) / ema3[i-1] * 100
      signal[i] = EMA(trix, signal_period)
    pandas .ewm(adjust=False) is causal -- each value depends only on
    current and past bars, never future ones."""
    s = pd.Series(close)
    ema1 = s.ewm(span=period, adjust=False).mean()
    ema2 = ema1.ewm(span=period, adjust=False).mean()
    ema3 = ema2.ewm(span=period, adjust=False).mean()
    trix_line = ema3.pct_change() * 100.0
    signal_line = trix_line.ewm(span=signal_period, adjust=False).mean()
    return trix_line.values, signal_line.values


class TrixSignalCrossStrategy(Strategy):
    """BUY when TRIX crosses from <=signal to >signal (bullish momentum
    turn). Exit (SELL) when TRIX crosses back below signal. All computed
    causally left-to-right."""
    id = "trix_signal_cross"
    name = "TRIX Signal-Line Crossover"
    description = ("TRIX: percent rate-of-change of a triple-cascaded EMA. "
                    "BUY when TRIX crosses above its own EMA signal line; "
                    "exit on the reverse cross. Unchanged exchange-side "
                    "SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "EMA smoothing period (bars)", "int", 12, min=5, max=30),
            ParamSpec("signal_period", "Signal-line EMA period (bars)", "int", 9, min=3, max=20),
        ]

    def required_history(self) -> int:
        return int(self.params["period"]) * 4 + int(self.params["signal_period"]) + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        period = int(self.params["period"])
        signal_period = int(self.params["signal_period"])
        trix_line, signal_line = trix(out["close"].values.astype(float), period, signal_period)
        out["trix"] = trix_line
        out["trix_signal"] = signal_line
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        t_now, s_now = row["trix"], row["trix_signal"]
        t_prev, s_prev = prev["trix"], prev["trix_signal"]
        if pd.isna(t_now) or pd.isna(s_now) or pd.isna(t_prev) or pd.isna(s_prev):
            return self.hold(symbol, "trix warming up", price=close)

        state = f"close={close:.6g} trix={t_now:.5f} signal={s_now:.5f} prev_trix={t_prev:.5f} prev_signal={s_prev:.5f}"
        cross_up = t_prev <= s_prev and t_now > s_now
        cross_down = s_prev <= t_prev and s_now > t_now

        if position is None:
            if cross_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"trix cross-up buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if cross_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"trix cross-down exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = TrixSignalCrossStrategy(params)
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
        for period in (9, 12, 18):
            configs.append((tf, buffer_days, period))

    cache = {}
    for tf, buffer_days, period in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            cache[tf] = (train_dfs, test_dfs)
        train_dfs, test_dfs = cache[tf]

        params = {"timeframe": tf, "period": period, "signal_period": 9}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk)
        label = f"{tf} trix(period={period},signal=9)"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/0151b19e-d38a-5f1f-9172-46f6b3c26aec/scratchpad/trix_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
