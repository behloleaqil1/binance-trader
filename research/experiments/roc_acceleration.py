"""Research script (NOT production code): Run 165, Rate-of-Change Acceleration
("Jerk") Zero-Cross -- a 53rd mechanically distinct strategy family.

The DCA self-correction check is NOT due this run (next actionable date set
by Run 162 was 2026-12-25; today is 2026-12-24) -- this run covers only the
new-family half, same split as Run 164.

Construction: roc1[i] = pct change of close over p1 bars (standard %ROC).
accel[i] = roc1[i] - roc1[i-p2]  -- i.e. the RAW, UNSMOOTHED first difference
of the ROC series itself over p2 bars: a genuine discrete SECOND derivative
of price (acceleration of momentum), not a first derivative. Entry: BUY when
accel crosses from <=0 to >0 (momentum is accelerating upward, regardless of
roc1's own sign -- so this also catches early reversals, where roc1 is still
negative but shrinking fast). Exit: SELL when accel crosses back from >0 to
<=0. Long-only.

Mechanically distinct from every prior momentum/oscillator family:
  - MACD standalone (closed, Run 160) / TRIX (closed, Run 135): both take a
    SPREAD or rate-of-change of an EXPONENTIALLY SMOOTHED price series (EMA
    spread, or ROC of a triple-cascaded EMA) -- a first derivative of a
    smoothed input, never a derivative of the ROC series itself.
  - Coppock Curve (closed, Run 139): SUMS two independent raw ROCs at
    different periods (p1, p2), then WMA-smooths the sum -- a weighted
    blend of two first derivatives, not a difference of one ROC against its
    own lagged value.
  - KST (closed, Run 162): a weighted SUM of four SMA-smoothed ROCs at four
    periods, then a signal-line cross on the sum -- again a blend, not a
    differencing operation.
  - CMO (closed, Run 142) / RSI-family: ratio-of-sums of raw up/down moves,
    bounded, never a literal difference of a derivative against its own
    lag.
This is therefore the first construction whose signal is produced by
DIFFERENCING a derivative series against itself (ROC of ROC = discrete 2nd
derivative / "jerk"), rather than smoothing, summing, or ratio-forming any
first-derivative input.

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

TRAIN_START, TRAIN_END = "2026-07-27", "2026-10-25"   # 150d-60d ago (today=2026-12-24)
TEST_START, TEST_END = "2026-10-25", "2026-12-24"     # 60d-0d ago (today's anchor)

# (p1 = ROC lookback, p2 = second-difference lag) ladder, same pair set
# reused across all three TFs since this is a period-count signal, not a
# price-amplitude one (unlike e.g. zigzag_pct's per-TF scaling, Run 164).
PARAM_PAIRS = [(10, 5), (14, 7), (20, 10)]


class ROCAccelerationStrategy(Strategy):
    """BUY when the second difference of %ROC (roc1[i] - roc1[i-p2]) crosses
    up through zero; exit (SELL) when it crosses back down through zero.
    Long-only."""
    id = "roc_acceleration_cross"
    name = "ROC Acceleration (Jerk) Zero-Cross"
    description = ("Second discrete derivative of price: differences the "
                    "%ROC series against its own p2-bar-lagged value and "
                    "trades the resulting acceleration series crossing "
                    "zero. Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("p1", "ROC lookback (bars)", "number", 14),
            ParamSpec("p2", "Second-difference lag (bars)", "number", 7),
        ]

    def required_history(self) -> int:
        return int(self.params["p1"]) + int(self.params["p2"]) + 5

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        c = out["close"].astype(float)
        p1 = int(self.params["p1"])
        p2 = int(self.params["p2"])
        roc1 = (c - c.shift(p1)) / c.shift(p1) * 100.0
        accel = roc1 - roc1.shift(p2)
        out["roc1"] = roc1
        out["accel"] = accel
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        accel, prev_accel = row["accel"], prev["accel"]
        if pd.isna(accel) or pd.isna(prev_accel):
            return self.hold(symbol, "warming up", price=close)
        state = f"close={close:.6g} accel={accel:.6g} prev_accel={prev_accel:.6g}"

        crossed_up = prev_accel <= 0 and accel > 0
        crossed_down = prev_accel > 0 and accel <= 0

        if position is None:
            if crossed_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"Acceleration crossed up through zero. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if crossed_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"Acceleration crossed down through zero. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = ROCAccelerationStrategy(params)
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
    # entry (precedent: Run 134/136/143-154/157/159-163). Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    configs = [(tf, p1, p2) for tf in ["15m", "1h", "4h"] for (p1, p2) in PARAM_PAIRS]
    buffer_days_by_tf = {"15m": 15, "1h": 45, "4h": 120}

    cache = {}
    for tf, p1, p2 in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            buffer_days = buffer_days_by_tf[tf]
            cache[tf] = {
                "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
                "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
            }
        train_dfs, test_dfs = cache[tf]["train"], cache[tf]["test"]

        params = {"timeframe": tf, "p1": p1, "p2": p2}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} p1={p1} p2={p2}"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/roc_acceleration_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
