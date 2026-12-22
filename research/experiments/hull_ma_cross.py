"""Research script (NOT production code): Hull Moving Average (HMA)
crossover, the 49th mechanically distinct strategy family tested.

Why this is a genuinely new cell. Every moving-average construction tried
so far either weights bars by pure recency (SMA/EMA/WMA/SMMA/KAMA/VWMA --
see Run 156's VWMA closure note for the weighting-axis survey) or fits a
line by least squares (Linear Regression Channel, Run 130). The Hull
Moving Average is a different LAG-REDUCTION technique entirely: it
computes two WMAs at period p and p/2, takes 2*WMA(p/2) - WMA(p) to
extrapolate past the lag of a single WMA, then smooths that extrapolated
series with a THIRD WMA at period sqrt(p):

    raw[i]  = 2 * WMA(close, p/2)[i] - WMA(close, p)[i]
    HMA[i]  = WMA(raw, round(sqrt(p)))[i]

This nested double-differencing-then-resmoothing construction (WMA of a
linear combination of two other WMAs, at a THIRD, smaller period) is
distinct from every prior MA family: it does not read a volume or
dispersion input (unlike VWMA/KAMA's adaptive-speed input), it is not a
single exponential/linear/uniform decay (unlike EMA/WMA/SMA/SMMA), and it
is not a least-squares fit (unlike the Linear Regression Channel).

Entry/exit mechanic (classic two-line MA cross, long-only -- engine has
no shorting for this registry strategy, same framing as VWMA/KAMA/Vortex/
DMI/trend_momentum's EMA cross): BUY when fast HMA crosses up through
slow HMA, exit (SELL) when fast HMA crosses back down through slow HMA.
Exchange-side 2%/4% SL/TP unchanged throughout -- never loosened.

Standalone research strategy class here, NOT registered in
app/strategies/registry.py and NOT touching any production file -- only
promoted if it clears the anti-noise bar (OOS PF > 1.1 AND >= 30 OOS
trades) on a genuine held-out window, AND survives a 3rd-window check.
"""
import asyncio
import json
import math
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

TRAIN_START, TRAIN_END = "2026-07-25", "2026-10-23"   # 150d-60d ago (today=2026-12-22)
TEST_START, TEST_END = "2026-10-23", "2026-12-22"     # 60d-0d ago (today's anchor)


def _wma(arr: np.ndarray, period: int) -> np.ndarray:
    weights = np.arange(1, period + 1, dtype=float)
    s = pd.Series(arr)
    return s.rolling(period).apply(
        lambda w: np.dot(w, weights) / weights.sum(), raw=True
    ).values


def hma(close: np.ndarray, period: int) -> np.ndarray:
    half = max(1, int(period / 2))
    sqrt_p = max(1, int(round(math.sqrt(period))))
    wma_half = _wma(close, half)
    wma_full = _wma(close, period)
    raw = 2 * wma_half - wma_full
    return _wma(raw, sqrt_p)


class HmaCrossStrategy(Strategy):
    """BUY when the fast Hull MA crosses up through the slow Hull MA.
    Exit (SELL) on the opposite cross. Long-only."""
    id = "hma_cross"
    name = "Hull Moving Average Crossover"
    description = ("Fast/slow Hull Moving Average (double-WMA lag-reduced "
                    "trend line) two-line crossover. Unchanged exchange-side "
                    "SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("fast", "Fast HMA period", "int", 10, min=3, max=60),
            ParamSpec("slow", "Slow HMA period", "int", 30, min=5, max=150),
        ]

    def required_history(self) -> int:
        return int(self.params["slow"]) * 3 + 30

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        fast = int(self.params["fast"])
        slow = int(self.params["slow"])
        c = out["close"].values.astype(float)
        out["hma_fast"] = hma(c, fast)
        out["hma_slow"] = hma(c, slow)
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        slow = int(self.params["slow"])
        warmup = slow + int(round(math.sqrt(slow))) + 5
        if i < warmup:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        f_now, s_now = row["hma_fast"], row["hma_slow"]
        f_prev, s_prev = prev["hma_fast"], prev["hma_slow"]
        if pd.isna(f_now) or pd.isna(s_now) or pd.isna(f_prev) or pd.isna(s_prev):
            return self.hold(symbol, "hma warming up", price=close)
        state = f"close={close:.6g} fast_prev={f_prev:.6g} slow_prev={s_prev:.6g} fast_now={f_now:.6g} slow_now={s_now:.6g}"

        crossed_up = f_prev <= s_prev and f_now > s_now
        crossed_down = f_prev >= s_prev and f_now < s_now

        if position is None:
            if crossed_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"fast HMA crossed up through slow HMA. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if crossed_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"fast HMA crossed down through slow HMA. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = HmaCrossStrategy(params)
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
    # entry (precedent: Run 134/136/143-154/157/159/160). Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    # Classic-ish (10,30), slower (20,50), faster (5,15) -- same 3x3 sweep
    # shape (3 param pairs x 3 timeframes) used by VWMA (Run 156) and
    # other cross families.
    configs = [(tf, fast, slow) for tf in ["15m", "1h", "4h"]
               for fast, slow in [(10, 30), (20, 50), (5, 15)]]
    buffer_days_by_tf = {"15m": 10, "1h": 30, "4h": 90}

    cache = {}
    for tf, fast, slow in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            buffer_days = buffer_days_by_tf[tf]
            cache[tf] = {
                "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
                "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
            }
        train_dfs, test_dfs = cache[tf]["train"], cache[tf]["test"]

        params = {"timeframe": tf, "fast": fast, "slow": slow}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} fast={fast}/slow={slow}"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/hull_ma_cross_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
