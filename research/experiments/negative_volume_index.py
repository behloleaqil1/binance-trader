"""Research script (NOT production code): Negative Volume Index (NVI)
cross-over-its-own-moving-average, the 39th mechanically distinct
strategy family tested.

Per DISTILLED LEARNINGS after Run 148: 38 strategy families are closed,
including every mechanically distinct way of folding volume into a
signal tried so far -- direction-only cumulative sum (OBV), ratio-of-sums
(CMF/MFI), raw delta MULTIPLIED by volume (Force Index), and
displacement DIVIDED by a volume-density term (EMV). NVI (Paul Dysart,
1930s / popularized by Norman Fosback) is mechanically distinct from all
four:
  - It is a cumulative index like OBV, but OBV updates UNCONDITIONALLY
    every single bar (by +-volume). NVI updates CONDITIONALLY: it only
    changes on bars where volume FELL versus the prior bar, and holds
    exactly flat (not decayed, not zeroed -- literally unchanged) on
    every bar where volume rose or was flat. This is the first
    conditional-update (bar-skipping) cumulative construction tried.
  - The update itself is also new: when volume falls, NVI compounds by
    the bar's PERCENT price return (NVI *= (1 + close_pct_change)) --
    not a +-volume delta (OBV), not a volume-weighted ratio (CMF/MFI),
    not a price-delta*volume product (Force Index). It is a pure
    percent-return compounding index that volume only gates (decides
    WHETHER to compound), never scales (how MUCH).
  - Rationale (classic technical-analysis folklore, tested here on its
    own merits, not assumed): low-volume days are presumed to be
    "smart money" accumulation/distribution days, so compounding returns
    only on those days is meant to isolate a cleaner directional signal
    than raw price. This has never been tested in this programme.

Entry/exit mechanic: BUY when NVI crosses up through its own SMA(period)
(classic Fosback NVI>EMA(255) bull-market signal, rescaled to a much
shorter period for intraday/4h crypto bars since 255 bars of 4h data is
~42 days -- far too slow for this universe's typical holding periods, and
255 bars of 15m data is also tested as the un-rescaled classic case for
completeness). Exit (SELL) when it crosses back down through the SMA.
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

TRAIN_START, TRAIN_END = "2026-07-15", "2026-10-13"   # 150d-60d ago (today=2026-12-13)
TEST_START, TEST_END = "2026-10-13", "2026-12-13"     # 60d-0d ago (today's anchor)


def sma(values: np.ndarray, period: int) -> np.ndarray:
    n = len(values)
    out = np.full(n, np.nan)
    if n < period:
        return out
    csum = np.cumsum(np.insert(values, 0, 0.0))
    out[period - 1:] = (csum[period:] - csum[:-period]) / period
    return out


def raw_nvi(close: np.ndarray, volume: np.ndarray, base: float = 1000.0) -> np.ndarray:
    """Negative Volume Index. nvi[0] = base. For i>0: if volume[i] <
    volume[i-1], nvi[i] = nvi[i-1] * (1 + pct_change); else nvi[i] =
    nvi[i-1] unchanged (flat, not decayed)."""
    n = len(close)
    out = np.full(n, base)
    for i in range(1, n):
        if volume[i] < volume[i - 1] and close[i - 1] > 0:
            pct_change = (close[i] - close[i - 1]) / close[i - 1]
            out[i] = out[i - 1] * (1.0 + pct_change)
        else:
            out[i] = out[i - 1]
    return out


class NVICrossStrategy(Strategy):
    """BUY when NVI crosses up through SMA(NVI, period). Exit (SELL)
    when it crosses back down. All computed causally."""
    id = "nvi_cross"
    name = "Negative Volume Index Cross"
    description = ("NVI compounds pct-return only on volume-down bars, "
                    "holds flat otherwise. BUY on NVI crossing up through "
                    "its own SMA(period); exit on crossing back down. "
                    "Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "NVI smoothing SMA period (bars)", "int", 50, min=10, max=255),
        ]

    def required_history(self) -> int:
        return int(self.params["period"]) + 20

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        period = int(self.params["period"])
        close = out["close"].values.astype(float)
        vol = out["volume"].values.astype(float)
        nvi = raw_nvi(close, vol)
        out["nvi"] = nvi
        out["nvi_sma"] = sma(nvi, period)
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        nvi_now, nvi_prev = row["nvi"], prev["nvi"]
        sma_now, sma_prev = row["nvi_sma"], prev["nvi_sma"]
        if pd.isna(sma_now) or pd.isna(sma_prev):
            return self.hold(symbol, "nvi sma warming up", price=close)

        state = f"close={close:.6g} nvi={nvi_now:.6g} sma={sma_now:.6g}"
        cross_up = nvi_prev <= sma_prev and nvi_now > sma_now
        cross_down = nvi_prev >= sma_prev and nvi_now < sma_now

        if position is None:
            if cross_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"nvi cross-up sma buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if cross_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"nvi cross-down sma exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = NVICrossStrategy(params)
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
    # underlying signal quality for configs starved (n=0 under production
    # risk) by the fast-whipsaw lock. Precedent: Run 124/131/134/136/143/145/148.
    # Never shipped, never changes the production decision -- read-only check.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    configs = []
    # period chosen per-TF: classic Fosback period (255) on 15m as the
    # un-rescaled baseline, plus much shorter rescaled periods appropriate
    # to each TF's typical holding horizon for this universe.
    for tf, buffer_days, periods in (
        ("15m", 15, (50, 255)),
        ("1h", 40, (20, 50)),
        ("4h", 120, (14, 30)),
    ):
        for period in periods:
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
        label = f"{tf} nvi(period={period})"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/scratchpad/nvi_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
