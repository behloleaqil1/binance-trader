"""Research script (NOT production code): classic Stochastic Oscillator
(%K/%D) zone crossover, the 31st mechanically distinct strategy family
tested.

Per DISTILLED LEARNINGS after Run 140: 30 strategy families are closed,
including Stochastic RSI (Run 117, "first 2nd-order RSI construction" --
i.e. RSI's output re-normalized through the stochastic formula). The
PLAIN Stochastic Oscillator (George Lane, 1950s) has never been tested:
it applies the stochastic normalization directly to RAW PRICE (close vs
the rolling high/low range), not to RSI's output. Mechanically distinct
from every closed family's dispersion/position statistic:
  - RSI/MFI/CMO-style: ratio of average up-move to average down-move
    (or volume-weighted equivalent) -- a FLOW ratio.
  - Bollinger/Keltner/CCI/VWAP-band: deviation from a central average,
    scaled by a dispersion statistic (stddev/ATR/MAD) -- a DEVIATION.
  - Aroon: elapsed bars since the rolling extreme -- a TIME statistic,
    no price magnitude at all.
  - Stochastic %K (this run): close's RAW POSITION within the rolling
    [low_n, high_n] RANGE itself, linearly rescaled to 0-100 -- a RANGE
    POSITION statistic, using the extremes themselves as the band edges
    rather than a derived central tendency + dispersion. This is also
    the primitive Stochastic RSI (Run 117) applies to RSI's output
    instead of raw price -- this run isolates the original raw-price
    construction for the first time.
  - %D = 3-period SMA of %K (Lane's own smoothing), distinct from every
    prior oscillator's own smoothing choice.

Classic trading rule (not merely "any %K/%D cross", which would be the
whipsaw-prone naive form already generalized-away by every other
crossover family): BUY on %K crossing above %D while in the oversold
zone (<=20); exit (SELL) on %K crossing below %D while in the overbought
zone (>=80). This zone-gated form is specifically Lane's intended usage
and is a materially different entry condition from an unconditional
cross, so it is not redundant with the "any crossover" shape already
rejected elsewhere.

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

TRAIN_START, TRAIN_END = "2026-07-12", "2026-10-10"   # 150d-60d ago (today=2026-12-09)
TEST_START, TEST_END = "2026-10-10", "2026-12-09"     # 60d-0d ago (today's anchor)

OVERSOLD = 20.0
OVERBOUGHT = 80.0
D_PERIOD = 3


def stochastic_kd(high: np.ndarray, low: np.ndarray, close: np.ndarray, k_period: int, d_period: int):
    """Causal (no-lookahead) classic Stochastic Oscillator.
    %K[i] = 100 * (close[i] - min(low[i-k_period+1:i+1])) /
            (max(high[i-k_period+1:i+1]) - min(low[i-k_period+1:i+1]))
    %D[i] = simple moving average of %K over d_period bars.
    NaN until the rolling window is full."""
    n = len(close)
    k = np.full(n, np.nan)
    for i in range(k_period - 1, n):
        hh = high[i - k_period + 1:i + 1].max()
        ll = low[i - k_period + 1:i + 1].min()
        rng = hh - ll
        k[i] = 100.0 * (close[i] - ll) / rng if rng > 1e-12 else 50.0
    d = pd.Series(k).rolling(d_period, min_periods=d_period).mean().values
    return k, d


class StochasticCrossStrategy(Strategy):
    """BUY when %K crosses above %D while %K<=OVERSOLD. Exit (SELL) when
    %K crosses below %D while %K>=OVERBOUGHT. All computed causally."""
    id = "stochastic_cross"
    name = "Stochastic Oscillator Zone Crossover"
    description = ("Classic Lane Stochastic %K/%D on raw price range "
                    "position. BUY on %K crossing above %D in the "
                    "oversold zone; exit on %K crossing below %D in the "
                    "overbought zone. Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("k_period", "%K lookback (bars)", "int", 14, min=5, max=30),
        ]

    def required_history(self) -> int:
        return int(self.params["k_period"]) + D_PERIOD + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        k_period = int(self.params["k_period"])
        k, d = stochastic_kd(
            out["high"].values.astype(float),
            out["low"].values.astype(float),
            out["close"].values.astype(float),
            k_period, D_PERIOD,
        )
        out["pct_k"] = k
        out["pct_d"] = d
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        k_now, d_now = row["pct_k"], row["pct_d"]
        k_prev, d_prev = prev["pct_k"], prev["pct_d"]
        if pd.isna(k_now) or pd.isna(d_now) or pd.isna(k_prev) or pd.isna(d_prev):
            return self.hold(symbol, "stochastic warming up", price=close)

        state = f"close={close:.6g} %k={k_now:.2f} %d={d_now:.2f} prev_%k={k_prev:.2f} prev_%d={d_prev:.2f}"
        cross_up = k_prev <= d_prev and k_now > d_now
        cross_down = d_prev <= k_prev and d_now > k_now

        if position is None:
            if cross_up and k_now <= OVERSOLD:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"%k cross-up in oversold zone buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if cross_down and k_now >= OVERBOUGHT:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"%k cross-down in overbought zone exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = StochasticCrossStrategy(params)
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
        for k_period in (9, 14, 21):
            configs.append((tf, buffer_days, k_period))

    cache = {}
    for tf, buffer_days, k_period in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            cache[tf] = (train_dfs, test_dfs)
        train_dfs, test_dfs = cache[tf]

        params = {"timeframe": tf, "k_period": k_period}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk)
        label = f"{tf} stochastic(k_period={k_period})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/b9aba32a-ddae-5bae-9928-504b1e946882/scratchpad/stochastic_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
