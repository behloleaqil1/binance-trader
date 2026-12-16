"""Research script (NOT production code): Chaikin Oscillator zero-line
crossover, the 44th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 153: Run 151 closed "the full
2x2x2-ish volume-construction matrix (update condition: unconditional/
conditional; magnitude: sign-only/raw-delta/percent-return/ratio; form:
cumulative/bounded-ratio/EMA/divisive) with zero surviving cells" using
these per-bar magnitudes: sign-only (OBV), raw price delta (Force Index),
percent return (NVI/VPT), and bounded ratio-of-sums (CMF/MFI). Chaikin
Money Flow (Run 123) already uses a close-location-value (CLV) magnitude,
but only inside a RATIO-OF-SUMS form (not cumulative). The Accumulation/
Distribution Line (ADL) underlying the Chaikin Oscillator fills a cell
that matrix never covered: CLV-weighted magnitude (not sign-only, not raw
delta, not percent-return) combined CUMULATIVELY (not ratio-of-sums) and
UNCONDITIONALLY (every bar, no gate) -- i.e.
    clv[i] = ((close[i]-low[i]) - (high[i]-close[i])) / (high[i]-low[i])
    ad[i]  = ad[i-1] + clv[i] * volume[i]
On top of that NEW cumulative-index cell, the Chaikin Oscillator itself is
also a mechanically distinct READ of a cumulative volume index: every
prior cumulative family (OBV/NVI/VPT) traded a single-line crossover
against the index's OWN SMA. The Chaikin Oscillator instead takes the
DIFFERENCE of two EMAs of the index at two different periods (fast=3,
slow=10 classic) -- i.e. a MACD-style dual-EMA spread applied to a
cumulative VOLUME index, rather than to price (MACD, part of the already-
closed trend_momentum family) or to a single SMA crossover (OBV/NVI/VPT).
No prior family combines a CLV-weighted cumulative magnitude with a
dual-EMA spread read.

Entry/exit mechanic (classic zero-line crossover, long-only -- engine has
no shorting for this registry strategy): BUY when the oscillator
(fast_ema(AD) - slow_ema(AD)) crosses up through zero; exit (SELL) when
it crosses back down through zero. Exchange-side 2%/4% SL/TP unchanged
throughout -- never loosened.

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

TRAIN_START, TRAIN_END = "2026-07-18", "2026-10-17"   # 150d-60d ago (today=2026-12-16)
TEST_START, TEST_END = "2026-10-17", "2026-12-16"     # 60d-0d ago (today's anchor)


def raw_ad_line(high: np.ndarray, low: np.ndarray, close: np.ndarray,
                 volume: np.ndarray) -> np.ndarray:
    """Accumulation/Distribution Line. clv[i] is 0 when high==low (no
    intrabar range to locate the close within). Cumulative, unconditional
    update every bar -- the matrix cell CMF/MFI's ratio-of-sums form never
    covered."""
    n = len(close)
    rng = high - low
    clv = np.where(rng > 1e-12, ((close - low) - (high - close)) / np.where(rng > 1e-12, rng, 1.0), 0.0)
    out = np.zeros(n)
    acc = 0.0
    for i in range(n):
        acc += clv[i] * volume[i]
        out[i] = acc
    return out


def ema(values: np.ndarray, period: int) -> np.ndarray:
    n = len(values)
    out = np.full(n, np.nan)
    if n == 0:
        return out
    alpha = 2.0 / (period + 1)
    out[0] = values[0]
    for i in range(1, n):
        out[i] = alpha * values[i] + (1 - alpha) * out[i - 1]
    return out


class ChaikinOscillatorStrategy(Strategy):
    """BUY when fast_ema(AD) - slow_ema(AD) crosses up through zero.
    Exit (SELL) when it crosses back down through zero. Long-only."""
    id = "chaikin_oscillator_cross"
    name = "Chaikin Oscillator Zero-Line Crossover"
    description = ("Chaikin Oscillator = EMA(fast) of the Accumulation/"
                    "Distribution Line minus EMA(slow) of it. BUY on "
                    "crossing up through zero, exit on crossing back "
                    "down. Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("fast", "Fast EMA period (bars)", "int", 3, min=2, max=50),
            ParamSpec("slow", "Slow EMA period (bars)", "int", 10, min=5, max=100),
        ]

    def required_history(self) -> int:
        return int(self.params["slow"]) * 5 + 20

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        fast = int(self.params["fast"])
        slow = int(self.params["slow"])
        high = out["high"].values.astype(float)
        low = out["low"].values.astype(float)
        close = out["close"].values.astype(float)
        vol = out["volume"].values.astype(float)
        ad = raw_ad_line(high, low, close, vol)
        out["ad"] = ad
        out["co"] = ema(ad, fast) - ema(ad, slow)
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        co_now, co_prev = row["co"], prev["co"]
        if pd.isna(co_now) or pd.isna(co_prev):
            return self.hold(symbol, "co warming up", price=close)
        state = f"close={close:.6g} co_prev={co_prev:.6g} co_now={co_now:.6g}"

        crossed_up = co_prev <= 0 and co_now > 0
        crossed_down = co_prev >= 0 and co_now < 0

        if position is None:
            if crossed_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"CO crossed up through zero. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if crossed_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"CO crossed down through zero. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = ChaikinOscillatorStrategy(params)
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
    # entry (precedent: Run 134/136/143-153). Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    # Classic (3,10), slower (5,20), faster (2,5) -- same 3x3 sweep shape
    # (3 param pairs x 3 timeframes) used by prior oscillator families.
    configs = [(tf, fast, slow) for tf in ["15m", "1h", "4h"]
               for fast, slow in [(3, 10), (5, 20), (2, 5)]]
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
        label = f"{tf} fast={fast} slow={slow}"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/chaikin_oscillator_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
