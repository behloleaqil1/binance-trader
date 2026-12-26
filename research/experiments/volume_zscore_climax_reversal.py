"""Research script (NOT production code): Volume Z-Score Climax
Reversal, the 57th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 168: every volume-based construction
tried so far folds volume into the signal either as a MULTIPLIER/divisor
on a price-change magnitude (Force Index, EMV, Chaikin Money Flow,
Money Flow Index), a conditional or unconditional CUMULATIVE index (OBV,
NVI, VPT, Chaikin Oscillator/ADL), an MA-weighting scheme (VWMA), a
trend-conditioned reset accumulator (Klinger VO), or a volume-weighted
PRICE DISTRIBUTION mode (Volume Profile POC). None of the 56 closed
families treats volume's own cross-sectional (time-series) DISTRIBUTION
as the signal via a Z-SCORE (mean/std normalization of volume itself,
not of a price ratio -- that normalization was only ever applied to a
BTC/alt price ratio in the closed Pairs Mean Reversion family) and reads
an abnormally large standardized volume reading, paired with candle
DIRECTION, as a capitulation/climax exhaustion signal to fade. This
closes that gap: z = (volume - rolling_mean(volume, window)) /
rolling_std(volume, window). A "climax" bar is one with z > z_thresh on
a DOWN candle (close < open) -- interpreted as panic-selling exhaustion,
distinct from Capitulation Wick Reversal's (closed family) raw
wick-length + raw-volume-threshold shape detector, since here there is
no wick-geometry component at all, only the volume distribution
statistic and candle direction.

Entry/exit mechanic (long-only reversal-on-exhaustion, deliberately
simple to isolate the volume-z-score primitive): BUY on a down candle
whose volume z-score exceeds +z_thresh. Exit (SELL) when close crosses
back above a short SMA(exit_sma) -- the same "revert to a short average"
exit shape used by other reversal families (mean_reversion's BB mid-band,
Capitulation Wick's fixed-bar exit substituted here for a adaptive one).
Exchange-side 2%/4% SL/TP unchanged throughout -- never loosened.

Standalone research strategy class here, NOT registered in
app/strategies/registry.py and NOT touching any production file -- only
promoted if it clears the anti-noise bar (OOS PF > 1.1 AND >= 30 OOS
trades) on a genuine held-out window, AND survives a 3rd-window check.
"""
import asyncio
import json
import sys
sys.path.insert(0, ".")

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

TRAIN_START, TRAIN_END = "2026-07-29", "2026-10-27"   # 150d-60d ago (today=2026-12-26)
TEST_START, TEST_END = "2026-10-27", "2026-12-26"     # 60d-0d ago (today's anchor)


def compute_vol_zscore(df: pd.DataFrame, window: int, exit_sma: int) -> pd.DataFrame:
    """Rolling z-score of raw traded volume -- mean/std normalization of
    volume ITSELF, not of a price ratio (Pairs Mean Reversion) or a
    price-change magnitude scaled by volume (Force Index/EMV/CMF/MFI).
    No price-derived term enters this statistic at all."""
    out = df.copy()
    vol_mean = out["volume"].rolling(window).mean()
    vol_std = out["volume"].rolling(window).std()
    out["vol_z"] = (out["volume"] - vol_mean) / vol_std
    out["exit_sma"] = out["close"].rolling(exit_sma).mean()
    return out


class VolumeZScoreClimaxReversalStrategy(Strategy):
    """Volume z-score climax exhaustion reversal, long-only. BUY on a
    down candle whose volume z-score exceeds +z_thresh (panic-selling
    climax); exit when close crosses back above a short SMA."""
    id = "volume_zscore_climax_reversal"
    name = "Volume Z-Score Climax Reversal"
    description = ("BUY on a down candle with an abnormally high "
                    "standardized volume reading (climax exhaustion); "
                    "exit when close crosses back above a short SMA. "
                    "Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("vol_window", "Volume z-score lookback (bars)", "number", 20),
            ParamSpec("z_thresh", "Volume z-score climax threshold", "number", 2.5),
            ParamSpec("exit_sma", "Exit SMA period (bars)", "number", 5),
        ]

    def required_history(self) -> int:
        return max(10, 2 * int(self.params.get("vol_window", 20)))

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        return compute_vol_zscore(df, int(self.params["vol_window"]),
                                   int(self.params["exit_sma"]))

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        close = float(row["close"])
        open_ = float(row["open"])
        vol_z = row["vol_z"]
        exit_sma = row["exit_sma"]
        z_thresh = float(self.params["z_thresh"])

        if pd.isna(vol_z) or pd.isna(exit_sma):
            return self.hold(symbol, "warming up", price=close)

        state = f"close={close:.6g} vol_z={vol_z:.3g} exit_sma={exit_sma:.6g}"

        if position is None:
            if close < open_ and vol_z > z_thresh:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"volume climax exhaustion on down candle. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if close > exit_sma:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"close crossed back above exit SMA. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = VolumeZScoreClimaxReversalStrategy(params)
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
    # reversal entry (precedent: many prior families). Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    # vol_window fixed at 20, z_thresh swept x3, exit_sma fixed at 5,
    # swept across 3 TFs = 9 configs.
    configs = [(tf, z) for tf in ["15m", "1h", "4h"] for z in [2.0, 2.5, 3.0]]
    buffer_days_by_tf = {"15m": 10, "1h": 30, "4h": 90}

    cache = {}
    for tf, z_thresh in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            buffer_days = buffer_days_by_tf[tf]
            cache[tf] = {
                "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
                "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
            }
        train_dfs, test_dfs = cache[tf]["train"], cache[tf]["test"]

        params = {"timeframe": tf, "vol_window": 20, "z_thresh": z_thresh, "exit_sma": 5}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} vol_window=20 z_thresh={z_thresh}"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/volume_zscore_climax_reversal_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
