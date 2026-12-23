"""Research script (NOT production code): Run 162, Know Sure Thing (KST)
signal-line crossover -- a 50th mechanically distinct strategy family.

The DCA self-correction check for this run (due today, 2026-12-23, last
genuine check Run 158 2026-12-21) is handled separately in
dca_self_correction_run162.py. This script covers the new-family half of
the run.

Know Sure Thing (Martin Pring), classic formula:

    ROC_k(close, n)[i] = (close[i]/close[i-n] - 1) * 100
    RCMA1 = SMA(ROC(close, r1), s1)
    RCMA2 = SMA(ROC(close, r2), s2)
    RCMA3 = SMA(ROC(close, r3), s3)
    RCMA4 = SMA(ROC(close, r4), s4)
    KST   = 1*RCMA1 + 2*RCMA2 + 3*RCMA3 + 4*RCMA4
    Signal = SMA(KST, sig)

    BUY  when KST crosses up through Signal
    SELL when KST crosses down through Signal (exit long)

This is mechanically distinct from every prior ROC-adjacent or multi-period
blend family tried so far:
  - Coppock Curve (Run 139): sums exactly TWO raw ROC series (no secondary
    SMA smoothing of each ROC before summing) then applies a SINGLE WMA to
    the sum. KST independently SMA-smooths FOUR separate ROC series (each
    at its own lookback AND its own smoothing length) BEFORE weighting and
    summing them -- smooth-each-then-weight-sum, vs Coppock's sum-then-
    smooth-once.
  - Ultimate Oscillator (Run 137): blends THREE periods of a buying-
    pressure/true-range RATIO (BP/TR), not of raw percentage ROC, and all
    three sub-series share the identical formula at different periods;
    KST's four sub-series are themselves additionally smoothed at four
    INDEPENDENT (non-matching) SMA lengths.
  - TRIX (Run 135): a single triple-cascaded-EMA rate-of-change value
    crossing its own signal line -- one ROC-like series, not a weighted
    blend of four.
  - MACD standalone (Run 160): a single EMA-spread crossing its signal
    line -- one series, no multi-period ROC blend at all.
This is also the first family whose underlying series is itself a WEIGHTED
SUM of 4 independently-parameterized sub-indicators before any crossover
logic is applied -- a genuinely new "blend-of-blends" construction axis.

Long-only (engine registry strategy has no shorting); exchange-side 2%/4%
SL/TP unchanged throughout -- never loosened. Standalone research strategy
class here, NOT registered in app/strategies/registry.py and NOT touching
any production file -- only promoted if it clears the anti-noise bar (OOS
PF > 1.1 AND >= 30 OOS trades) on a genuine held-out window, AND survives a
3rd-window check.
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

TRAIN_START, TRAIN_END = "2026-07-26", "2026-10-24"   # 150d-60d ago (today=2026-12-23)
TEST_START, TEST_END = "2026-10-24", "2026-12-23"     # 60d-0d ago (today's anchor)

# 3 period-sets, same "classic/faster/slower" sweep shape used by prior
# multi-parameter families (VWMA/HMA/MACD): scale the classic Pring periods
# up and down by a constant factor.
PERIOD_SETS = {
    "classic": {"roc": (10, 15, 20, 30), "sma": (10, 10, 10, 15), "sig": 9},
    "faster":  {"roc": (5, 8, 10, 15),   "sma": (5, 5, 5, 8),     "sig": 5},
    "slower":  {"roc": (15, 20, 30, 45), "sma": (15, 15, 15, 20), "sig": 12},
}


def _sma(arr: np.ndarray, period: int) -> np.ndarray:
    s = pd.Series(arr)
    return s.rolling(period, min_periods=period).mean().values


def _roc(close: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(close), np.nan)
    out[n:] = (close[n:] / close[:-n] - 1.0) * 100.0
    return out


def kst_series(close: np.ndarray, roc_periods, sma_periods) -> np.ndarray:
    r1, r2, r3, r4 = roc_periods
    s1, s2, s3, s4 = sma_periods
    rcma1 = _sma(_roc(close, r1), s1)
    rcma2 = _sma(_roc(close, r2), s2)
    rcma3 = _sma(_roc(close, r3), s3)
    rcma4 = _sma(_roc(close, r4), s4)
    return rcma1 * 1 + rcma2 * 2 + rcma3 * 3 + rcma4 * 4


class KstSignalCrossStrategy(Strategy):
    """BUY when the Know Sure Thing (weighted blend of 4 independently
    smoothed ROC series) crosses up through its own SMA signal line. Exit
    (SELL) on the opposite cross. Long-only."""
    id = "kst_signal_cross"
    name = "Know Sure Thing (KST) Signal-Line Cross"
    description = ("Weighted sum of four independently-smoothed rate-of-"
                    "change series (Pring's KST), crossed against its own "
                    "SMA signal line. Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period_set", "Period set", "select", "classic",
                      choices=["classic", "faster", "slower"]),
        ]

    def required_history(self) -> int:
        ps = PERIOD_SETS[self.params["period_set"]]
        return max(ps["roc"]) + max(ps["sma"]) + ps["sig"] + 20

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        ps = PERIOD_SETS[self.params["period_set"]]
        c = out["close"].values.astype(float)
        kst = kst_series(c, ps["roc"], ps["sma"])
        out["kst"] = kst
        out["kst_signal"] = _sma(kst, ps["sig"])
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        k_now, k_prev = row["kst"], prev["kst"]
        s_now, s_prev = row["kst_signal"], prev["kst_signal"]
        if pd.isna(k_now) or pd.isna(k_prev) or pd.isna(s_now) or pd.isna(s_prev):
            return self.hold(symbol, "kst warming up", price=close)
        state = f"close={close:.6g} kst_prev={k_prev:.6g} kst_now={k_now:.6g} sig_now={s_now:.6g}"

        crossed_up = k_prev <= s_prev and k_now > s_now
        crossed_down = k_prev >= s_prev and k_now < s_now

        if position is None:
            if crossed_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"KST crossed up through signal line. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if crossed_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"KST crossed down through signal line. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = KstSignalCrossStrategy(params)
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
    # entry (precedent: Run 134/136/143-154/157/159-161). Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    configs = [(tf, pset) for tf in ["15m", "1h", "4h"] for pset in ["classic", "faster", "slower"]]
    buffer_days_by_tf = {"15m": 15, "1h": 45, "4h": 120}

    cache = {}
    for tf, pset in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            buffer_days = buffer_days_by_tf[tf]
            cache[tf] = {
                "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
                "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
            }
        train_dfs, test_dfs = cache[tf]["train"], cache[tf]["test"]

        params = {"timeframe": tf, "period_set": pset}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} period_set={pset}"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/kst_signal_cross_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
