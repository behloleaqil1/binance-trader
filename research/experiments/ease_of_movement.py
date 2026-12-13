"""Research script (NOT production code): Ease of Movement (EMV)
zero-line crossover, the 38th mechanically distinct strategy family
tested.

Per DISTILLED LEARNINGS after Run 147: 37 strategy families are closed,
including every mechanically distinct way of folding volume into a
signal tried so far: direction-only cumulative sum (OBV), close-
location-value ratio-of-sums (CMF/MFI), and raw unbounded price delta
MULTIPLIED by volume (Force Index). EMV (Richard Arms, 1960s) is
mechanically distinct from all three:
  - It is not a multiplication of a price-change term by volume (Force
    Index: delta_close * volume) or a bounded ratio of volume-weighted
    sums over a window (CMF/MFI). EMV DIVIDES a price-range-midpoint
    displacement by a volume-density term (volume scaled by the bar's
    high-low range) -- the first DIVISION-based price/volume combination
    tried in this programme, not a product or a ratio-of-sums.
  - The price term itself is also new: distance_moved = midpoint(t) -
    midpoint(t-1), where midpoint = (high+low)/2 -- not close, not a
    band-deviation, not a candle-body ratio (RVI).
  - "box_ratio" = (volume / high-low) measures how much volume it took
    to move price through a given range on that bar -- a volume-per-
    unit-range DENSITY, the inverse framing of every volume primitive
    tried so far (which all read volume magnitude directly, never
    volume relative to the range it produced).

Entry/exit mechanic: smooth raw per-bar EMV with an SMA(period) (standard
practice -- raw EMV is extremely noisy). BUY when the smoothed EMV
crosses up through zero (price movement is becoming "easy", i.e.
cheap in volume terms, to the upside). Exit (SELL) when it crosses back
down through zero. Long-only (engine has no shorting for this registry
strategy). Exchange-side 2%/4% SL/TP unchanged throughout -- never
loosened.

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


def raw_emv(high: np.ndarray, low: np.ndarray, volume: np.ndarray, scale: float = 1e8) -> np.ndarray:
    """Per-bar Ease of Movement. distance_moved = midpoint delta;
    box_ratio = (volume/scale) / (high-low). EMV = distance_moved /
    box_ratio. NaN (no movement info) on the first bar and on zero-range
    bars (box_ratio undefined -> treated as NaN, holds through)."""
    n = len(high)
    out = np.full(n, np.nan)
    mid = (high + low) / 2.0
    rng = high - low
    for i in range(1, n):
        if rng[i] <= 0 or volume[i] <= 0:
            continue
        dist = mid[i] - mid[i - 1]
        box_ratio = (volume[i] / scale) / rng[i]
        if box_ratio <= 0:
            continue
        out[i] = dist / box_ratio
    return out


class EaseOfMovementZeroCrossStrategy(Strategy):
    """BUY when SMA(EMV, period) crosses up through zero. Exit (SELL)
    when it crosses back down through zero. All computed causally."""
    id = "emv_zero_cross"
    name = "Ease of Movement Zero Cross"
    description = ("EMV = midpoint-displacement / (volume/range density). "
                    "BUY on SMA(EMV) crossing up through zero; exit on "
                    "crossing back down. Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "EMV smoothing SMA period (bars)", "int", 14, min=5, max=50),
        ]

    def required_history(self) -> int:
        return int(self.params["period"]) + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        period = int(self.params["period"])
        high = out["high"].values.astype(float)
        low = out["low"].values.astype(float)
        vol = out["volume"].values.astype(float)
        e = raw_emv(high, low, vol)
        # Treat NaN raw bars (zero-range/zero-volume) as 0 contribution to
        # the smoothing window rather than poisoning it, matching how a
        # live indicator library would skip a degenerate bar.
        e_filled = np.where(np.isnan(e), 0.0, e)
        out["emv_smooth"] = sma(e_filled, period)
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        emv_now, emv_prev = row["emv_smooth"], prev["emv_smooth"]
        if pd.isna(emv_now) or pd.isna(emv_prev):
            return self.hold(symbol, "emv warming up", price=close)

        state = f"close={close:.6g} emv={emv_now:.4g} prev_emv={emv_prev:.4g}"
        cross_up_zero = emv_prev <= 0 and emv_now > 0
        cross_down_zero = emv_prev >= 0 and emv_now < 0

        if position is None:
            if cross_up_zero:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"emv cross-up zero buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if cross_down_zero:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"emv cross-down zero exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = EaseOfMovementZeroCrossStrategy(params)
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
    # risk) by the fast-whipsaw lock. Precedent: Run 124/131/134/136/143/145.
    # Never shipped, never changes the production decision -- read-only check.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    configs = []
    for tf, buffer_days in (("15m", 10), ("1h", 30), ("4h", 90)):
        for period in (14, 21, 34):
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
        label = f"{tf} emv(period={period})"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/scratchpad/emv_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
