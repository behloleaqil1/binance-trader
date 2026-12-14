"""Research script (NOT production code): Volume Price Trend (VPT)
cross-over-its-own-moving-average, the 41st mechanically distinct
strategy family tested.

Per DISTILLED LEARNINGS after Run 150: 40 strategy families are closed,
including every mechanically distinct way of folding volume into a
signal tried so far. The volume-construction matrix explored so far:
  - OBV (Run 121): cumulative, UNCONDITIONAL update every bar, scaled by
    SIGN of price change only (full volume added/subtracted, magnitude
    of the price move irrelevant).
  - CMF/MFI: bounded RATIO of volume-weighted sums (not cumulative,
    not conditional).
  - Force Index (Run 136): raw, UNBOUNDED price DELTA (not pct) times
    volume, EMA-smoothed (not cumulative).
  - EMV (Run 148): price displacement DIVIDED by a volume-density term
    (the one divisive combination).
  - NVI (Run 149): cumulative, CONDITIONAL update (only on volume-down
    bars, else exactly flat), scaled by PERCENT price return.
VPT (classic, Pring/Colby) fills the one remaining cell in this matrix:
cumulative like OBV/NVI, but UNCONDITIONAL like OBV (updates every bar,
never skips), while using the PERCENT return as the per-bar magnitude
(like NVI) rather than only its sign (OBV) -- i.e.
  vpt[i] = vpt[i-1] + volume[i] * pct_change[i]
This is a different cell from all five prior volume families:
unconditional-update (vs NVI's conditional gate) + percent-return-scaled
magnitude (vs OBV's sign-only, Force Index's raw-delta, EMV's divisive
density) + cumulative (vs CMF/MFI's bounded ratio, Force Index's EMA).

Entry/exit mechanic, kept identical in spirit to OBV (Run 121) and NVI
(Run 149) for apples-to-apples comparability: BUY when VPT crosses up
through its own SMA(period); exit (SELL) when it crosses back down.
Long-only (engine has no shorting for this registry strategy).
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

TRAIN_START, TRAIN_END = "2026-07-16", "2026-10-14"   # 150d-60d ago (today=2026-12-14)
TEST_START, TEST_END = "2026-10-14", "2026-12-14"     # 60d-0d ago (today's anchor)
OLDER_START, OLDER_END = "2026-04-17", "2026-07-16"   # 240d-150d ago, 3rd-window check


def sma(values: np.ndarray, period: int) -> np.ndarray:
    n = len(values)
    out = np.full(n, np.nan)
    if n < period:
        return out
    csum = np.cumsum(np.insert(values, 0, 0.0))
    out[period - 1:] = (csum[period:] - csum[:-period]) / period
    return out


def raw_vpt(close: np.ndarray, volume: np.ndarray) -> np.ndarray:
    """Volume Price Trend. vpt[0] = 0. For i>0:
    vpt[i] = vpt[i-1] + volume[i] * (close[i]-close[i-1])/close[i-1].
    Unconditional (updates every bar, never skips), scaled by the bar's
    PERCENT price return (not sign-only, not raw delta)."""
    n = len(close)
    out = np.zeros(n)
    for i in range(1, n):
        if close[i - 1] > 0:
            pct_change = (close[i] - close[i - 1]) / close[i - 1]
            out[i] = out[i - 1] + volume[i] * pct_change
        else:
            out[i] = out[i - 1]
    return out


class VPTCrossStrategy(Strategy):
    """BUY when VPT crosses up through SMA(VPT, period). Exit (SELL)
    when it crosses back down. All computed causally."""
    id = "vpt_cross"
    name = "Volume Price Trend Cross"
    description = ("VPT compounds volume-scaled pct-return unconditionally "
                    "every bar (cumulative). BUY on VPT crossing up through "
                    "its own SMA(period); exit on crossing back down. "
                    "Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "VPT smoothing SMA period (bars)", "int", 20, min=5, max=100),
        ]

    def required_history(self) -> int:
        return int(self.params["period"]) + 20

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        period = int(self.params["period"])
        close = out["close"].values.astype(float)
        vol = out["volume"].values.astype(float)
        vpt = raw_vpt(close, vol)
        out["vpt"] = vpt
        out["vpt_sma"] = sma(vpt, period)
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        vpt_now, vpt_prev = row["vpt"], prev["vpt"]
        sma_now, sma_prev = row["vpt_sma"], prev["vpt_sma"]
        if pd.isna(sma_now) or pd.isna(sma_prev):
            return self.hold(symbol, "vpt sma warming up", price=close)

        state = f"close={close:.6g} vpt={vpt_now:.6g} sma={sma_now:.6g}"
        cross_up = vpt_prev <= sma_prev and vpt_now > sma_now
        cross_down = vpt_prev >= sma_prev and vpt_now < sma_now

        if position is None:
            if cross_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"vpt crossed up through its sma. {state}", price=close)
            return self.hold(symbol, f"no cross. {state}", price=close)

        if cross_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"vpt crossed down through its sma — exit. {state}", price=close)
        return self.hold(symbol, f"holding, waiting for down-cross. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = VPTCrossStrategy(params)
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
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    configs = []
    for tf, buffer_days in [("15m", 5), ("1h", 10), ("4h", 30)]:
        for period in (14, 20, 50):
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
        label = f"{tf} vpt_cross(period={period})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m,
                         "diag_train": train_d, "diag_test": test_d})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']} || "
              f"DIAG train pf={train_d['pf']} n={train_d['trades']} "
              f"DIAG test pf={test_d['pf']} n={test_d['trades']}")

    survivors = [r for r in results
                 if r["train"]["pf"] is not None and r["train"]["pf"] > 1.1
                 and r["test"]["pf"] is not None and r["test"]["pf"] > 1.1
                 and r["test"]["trades"] >= 30]
    print(f"\n{len(survivors)} config(s) clear both sides of the OOS bar.")
    older_checks = []
    if survivors:
        older_cache = {}
        for r in survivors:
            tf = r["params"]["timeframe"]
            buffer_days = {"15m": 5, "1h": 10, "4h": 30}[tf]
            if tf not in older_cache:
                print(f"Fetching OLDER window for {tf}...")
                older_cache[tf] = await fetch_all(OLDER_START, OLDER_END, tf, buffer_days)
            older_dfs = older_cache[tf]
            older_m = eval_window(older_dfs, OLDER_START, OLDER_END, r["params"], risk_prod,
                                   per_symbol=True)
            train_ps = eval_window(cache[tf][0], TRAIN_START, TRAIN_END, r["params"], risk_prod,
                                    per_symbol=True)
            test_ps = eval_window(cache[tf][1], TEST_START, TEST_END, r["params"], risk_prod,
                                   per_symbol=True)
            print(f"{r['label']} OLDER window: pf={older_m['pf']} win%={older_m['win_pct']} "
                  f"n={older_m['trades']} ret%={older_m['avg_ret_pct']}")
            older_checks.append({"label": r["label"], "older": older_m,
                                  "train_per_symbol": train_ps["per_symbol"],
                                  "test_per_symbol": test_ps["per_symbol"],
                                  "older_per_symbol": older_m["per_symbol"]})

    out_path = "/home/user/binance-trader/research/experiments/volume_price_trend_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results, "older_checks": older_checks}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
