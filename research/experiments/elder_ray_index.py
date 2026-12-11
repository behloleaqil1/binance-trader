"""Research script (NOT production code): Elder Ray Index (Bull
Power / Bear Power) zero-cross, the 34th mechanically distinct strategy
family tested.

Per DISTILLED LEARNINGS after Run 143: 33 strategy families are closed.
Elder Ray (Alexander Elder, 1990s) is mechanically distinct from every
closed family:
  - Not a ratio of two accumulated sums (RSI/MFI/CMO) or a bounded
    rescaling of raw price position (Stochastic/Stochastic RSI).
  - Not a single deviation-from-a-band-center statistic (BB/Keltner/CCI/
    VWAP Band all compute ONE spread series, price vs ONE band center).
    Elder Ray computes TWO INDEPENDENT spread series simultaneously --
    Bull Power = high - EMA(close), Bear Power = low - EMA(close) -- and
    the entry/exit rule is each series crossing ITS OWN zero line, not a
    crossover between the two series (that would collapse to the plain
    high-low range, not a signal) and not either series crossing the
    other (that's the already-closed EMA-cross framing).
  - Not a directional-movement primitive (ADX/DMI/Vortex) or an
    oscillator built from up/down-move sums.

Entry/exit mechanic: BUY when Bear Power crosses up through zero (price's
low has stopped undershooting the EMA -- selling pressure within the bar
is fading). Exit (SELL) when Bull Power crosses down through zero (price's
high has stopped overshooting the EMA -- buying pressure within the bar is
fading). Long-only (engine has no shorting for this registry strategy).
Exchange-side 2%/4% SL/TP unchanged throughout -- never loosened.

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

TRAIN_START, TRAIN_END = "2026-07-14", "2026-10-12"   # 150d-60d ago (today=2026-12-11)
TEST_START, TEST_END = "2026-10-12", "2026-12-11"     # 60d-0d ago (today's anchor)


def ema(values: np.ndarray, period: int) -> np.ndarray:
    """Causal EMA, NaN until the seed window is full (SMA seed)."""
    n = len(values)
    out = np.full(n, np.nan)
    if n < period:
        return out
    alpha = 2.0 / (period + 1)
    seed = values[:period].mean()
    out[period - 1] = seed
    for i in range(period, n):
        out[i] = alpha * values[i] + (1 - alpha) * out[i - 1]
    return out


class ElderRayZeroCrossStrategy(Strategy):
    """BUY when Bear Power (low - EMA) crosses up through zero. Exit
    (SELL) when Bull Power (high - EMA) crosses down through zero. All
    computed causally."""
    id = "elder_ray_zero_cross"
    name = "Elder Ray Index Zero Cross"
    description = ("Bull Power=high-EMA, Bear Power=low-EMA. BUY on Bear "
                    "Power crossing up through zero; exit on Bull Power "
                    "crossing down through zero. Unchanged exchange-side "
                    "SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "EMA lookback (bars)", "int", 13, min=5, max=50),
        ]

    def required_history(self) -> int:
        return int(self.params["period"]) + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        period = int(self.params["period"])
        e = ema(out["close"].values.astype(float), period)
        out["ema"] = e
        out["bull_power"] = out["high"].values.astype(float) - e
        out["bear_power"] = out["low"].values.astype(float) - e
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        bull_now, bull_prev = row["bull_power"], prev["bull_power"]
        bear_now, bear_prev = row["bear_power"], prev["bear_power"]
        if pd.isna(bull_now) or pd.isna(bear_now) or pd.isna(bull_prev) or pd.isna(bear_prev):
            return self.hold(symbol, "elder ray warming up", price=close)

        state = (f"close={close:.6g} bull={bull_now:.4g} prev_bull={bull_prev:.4g} "
                 f"bear={bear_now:.4g} prev_bear={bear_prev:.4g}")
        bear_cross_up_zero = bear_prev <= 0 and bear_now > 0
        bull_cross_down_zero = bull_prev >= 0 and bull_now < 0

        if position is None:
            if bear_cross_up_zero:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"bear power cross-up zero buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if bull_cross_down_zero:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"bull power cross-down zero exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = ElderRayZeroCrossStrategy(params)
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
        for period in (13, 21, 34):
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
        label = f"{tf} elder_ray(period={period})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/scratchpad/elder_ray_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
