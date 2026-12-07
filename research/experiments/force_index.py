"""Research script (NOT production code): Elder's Force Index (EFI),
EMA-smoothed, zero-line crossover -- the 26th mechanically distinct
strategy family tested.

Per DISTILLED LEARNINGS after Run 135: 25 strategy families are closed.
Force Index is mechanically distinct from all of them:
  - Every prior volume construction in this programme uses either pure
    direction (OBV: cumulative running sum of +/-volume by close-vs-prev-
    close sign only, no price MAGNITUDE), close-location-within-the-bar
    weighting (Chaikin Money Flow: ((close-low)-(high-close))/(high-low) *
    volume, summed and bounded [-1,1]), or an RSI-style bounded ratio fed a
    volume-weighted typical-price input (Money Flow Index). Force Index
    instead multiplies the RAW bar-over-bar close CHANGE (not just its
    sign, the actual magnitude) directly by that bar's volume:
    raw_force[i] = (close[i] - close[i-1]) * volume[i]. This is the first
    construction in the programme to combine a raw, unbounded price
    DELTA (rather than a direction sign, a close-location fraction, or a
    ratio) with a volume term by direct multiplication.
  - The raw series is extremely noisy (one bar's full volume times that
    bar's price move), so Elder's original design EMA-smooths it before
    use. Entry framing: BUY when the smoothed Force Index crosses above
    zero (sustained net buying pressure outweighs selling pressure); SELL
    (exit) when it crosses back below zero. This is a zero-line crossover
    (same framing shape as Chaikin Money Flow Run 123) but applied to an
    unbounded raw-delta*volume quantity rather than a bounded
    close-location-value sum.
  - Swept smoothing period: 2 (Elder's "short" / high-frequency variant),
    13 (Elder's own "standard" trend-confirmation variant), 20 (a slower
    control). Three materially different smoothing speeds on the same
    underlying raw signal.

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

TRAIN_START, TRAIN_END = "2026-07-10", "2026-10-08"   # 150d-60d ago (today=2026-12-07)
TEST_START, TEST_END = "2026-10-08", "2026-12-07"     # 60d-0d ago (today's anchor)


def force_index(close: np.ndarray, volume: np.ndarray, period: int) -> np.ndarray:
    """Causal EMA-smoothed Elder Force Index.
    raw[i] = (close[i]-close[i-1]) * volume[i], raw[0] = nan.
    EFI = EMA(raw, span=period). NaN until index >= 1."""
    n = len(close)
    raw = np.full(n, np.nan)
    for i in range(1, n):
        raw[i] = (close[i] - close[i - 1]) * volume[i]
    efi = pd.Series(raw).ewm(span=period, adjust=False, min_periods=period).mean().to_numpy()
    return efi


class ForceIndexStrategy(Strategy):
    """BUY when EMA-smoothed Force Index crosses from <=0 to >0.
    Exit (SELL) when it crosses back from >=0 to <0. Causal, no lookahead."""
    id = "force_index_cross"
    name = "Elder Force Index Zero-Cross"
    description = ("Elder's Force Index: (close-prev_close)*volume, EMA-"
                    "smoothed. BUY on zero-line cross-up; exit on "
                    "cross-down. Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "EMA smoothing period (bars)", "int", 13, min=2, max=30),
        ]

    def required_history(self) -> int:
        return int(self.params["period"]) * 3 + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        period = int(self.params["period"])
        out["efi"] = force_index(
            out["close"].values.astype(float),
            out["volume"].values.astype(float),
            period,
        )
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
               position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        efi_now, efi_prev = row["efi"], prev["efi"]
        if pd.isna(efi_now) or pd.isna(efi_prev):
            return self.hold(symbol, "efi warming up", price=close)

        state = f"close={close:.6g} efi={efi_now:.4f} prev_efi={efi_prev:.4f}"
        cross_up = efi_prev <= 0 and efi_now > 0
        cross_down = efi_prev >= 0 and efi_now < 0

        if position is None:
            if cross_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"efi zero cross-up buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if cross_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"efi zero cross-down exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = ForceIndexStrategy(params)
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
        for period in (2, 13, 20):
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
        label = f"{tf} force_index(period={period})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/fdb7eddd-56ce-5775-97c2-1eaf031a0866/scratchpad/force_index_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
