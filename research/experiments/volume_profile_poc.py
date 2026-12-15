"""Research script (NOT production code): Volume Profile Point-of-Control
(POC) Mean Reversion, the 43rd mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 152: every prior family that used volume
at all combined it with price via a TIME-SERIES operation -- direction-only
cumulative sum (OBV), close-location-value weighted sum (CMF), a bounded
RSI-style ratio of volume-weighted up/down sums (MFI), raw multiplication
by price delta (Force Index), division of a price-displacement term by a
volume-density term (EMV), or a conditionally/unconditionally updated
cumulative index scaled by sign/percent-return (NVI/VPT). VWAP (Run 113)
is also a time-series operation: a running volume-WEIGHTED MEAN of price.
In every one of those constructions, volume enters as a per-bar SCALAR
that modulates or accumulates with a time-ordered statistic.

Volume Profile is mechanically distinct: it discards time ordering within
the lookback window entirely and instead builds a cross-sectional
histogram of volume BY PRICE LEVEL (bin typical price into N bins, sum
the volume that traded at each price level over the window), then reads
off the MODE of that distribution -- the Point of Control (POC), the price
level where the most volume changed hands -- rather than any MEAN
(VWAP), EXTREME (Donchian/Fractal/Keltner-band-edge), or MOVING-AVERAGE-
derived center line (BB/Keltner/CCI/Linear-Regression-Channel) computed
over the same window. No prior family in this programme reads a
volume-weighted price DISTRIBUTION'S mode; all read either a time-ordered
running statistic or a price-only rolling extreme/average.

Entry/exit mechanic (long-only mean reversion, mirroring the fade framing
of mean_reversion/VWAP-Band/BB): BUY when close trades more than
`dev_pct` below the current rolling-window POC (price has moved away from
the level where the most volume transacted -- a classic volume-profile
"low-volume node, expect reversion to the high-volume node" setup). Exit
(SELL) when close crosses back up through POC (reversion target reached).
Exchange-side 2%/4% SL/TP unchanged throughout -- never loosened.

Standalone research strategy class here, NOT registered in
app/strategies/registry.py and NOT touching any production file -- only
promoted if it clears the anti-noise bar (OOS PF > 1.1 AND >= 30 OOS
trades) on a genuine held-out window, AND survives a 3rd-window check.
"""
import asyncio
import json
import os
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

TRAIN_START, TRAIN_END = "2026-07-17", "2026-10-16"   # 150d-60d ago (today=2026-12-15)
TEST_START, TEST_END = "2026-10-16", "2026-12-15"     # 60d-0d ago (today's anchor)

N_BINS = 20


def compute_poc(df: pd.DataFrame, lookback: int, n_bins: int = N_BINS) -> pd.DataFrame:
    """Causal rolling volume-profile Point of Control. For each bar i, bin
    the typical price ((H+L+C)/3) of the trailing `lookback` bars
    [i-lookback+1, i] into n_bins equal-width price bins spanning that
    window's own [min, max] typical price, sum each bin's volume, and take
    the bin with the most volume as POC[i]. Uses only bars up to and
    including i -- no lookahead."""
    out = df.copy()
    tp = ((out["high"] + out["low"] + out["close"]) / 3.0).to_numpy()
    vol = out["volume"].to_numpy()
    n = len(out)
    poc = np.full(n, np.nan)
    for i in range(lookback - 1, n):
        w_tp = tp[i - lookback + 1: i + 1]
        w_vol = vol[i - lookback + 1: i + 1]
        lo, hi = w_tp.min(), w_tp.max()
        if hi <= lo:
            poc[i] = w_tp[-1]
            continue
        bins = np.linspace(lo, hi, n_bins + 1)
        idx = np.clip(np.digitize(w_tp, bins) - 1, 0, n_bins - 1)
        vol_per_bin = np.zeros(n_bins)
        np.add.at(vol_per_bin, idx, w_vol)
        best = np.argmax(vol_per_bin)
        poc[i] = (bins[best] + bins[best + 1]) / 2.0
    out["poc"] = poc
    return out


class VolumeProfilePOCReversionStrategy(Strategy):
    """Volume Profile POC mean reversion, long-only. BUY when close trades
    more than dev_pct below the rolling-window POC; exit when close
    crosses back up through POC."""
    id = "volume_profile_poc_reversion"
    name = "Volume Profile POC Mean Reversion"
    description = ("BUY when close is more than dev_pct below the rolling "
                    "volume-profile Point of Control (the price level with "
                    "the most traded volume in the lookback window); exit "
                    "when close crosses back above POC. Unchanged "
                    "exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("lookback", "Volume profile lookback (bars)", "number", 50),
            ParamSpec("dev_pct", "Entry deviation below POC (%)", "number", 1.5),
        ]

    def required_history(self) -> int:
        return int(self.params.get("lookback", 50)) + 5

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        return compute_poc(df, int(self.params["lookback"]))

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        close = float(row["close"])
        poc = row["poc"]
        if pd.isna(poc):
            return self.hold(symbol, "poc warming up", price=close)

        dev_pct = float(self.params["dev_pct"])
        dev = (close - poc) / poc * 100.0
        state = f"close={close:.6g} poc={poc:.6g} dev_pct={dev:.3f}"

        if position is None:
            if dev <= -dev_pct:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"close below POC low-volume-node buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if close >= poc:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"reversion to POC exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = VolumeProfilePOCReversionStrategy(params)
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
    # entry (precedent: Run 134/136/143/144/145/146/147/148/149/150/151/152).
    # Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    configs = [(tf, lb, dev) for tf in ["15m", "1h", "4h"]
               for lb, dev in [(50, 1.5), (100, 1.5), (50, 2.5)]]
    buffer_days_by_tf = {"15m": 10, "1h": 30, "4h": 90}

    cache = {}
    for tf, lb, dev in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            buffer_days = buffer_days_by_tf[tf]
            cache[tf] = {
                "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
                "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
            }
        train_dfs, test_dfs = cache[tf]["train"], cache[tf]["test"]

        params = {"timeframe": tf, "lookback": lb, "dev_pct": dev}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} lookback={lb} dev_pct={dev}"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/volume_profile_poc_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
