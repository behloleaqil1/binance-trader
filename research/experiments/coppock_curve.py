"""Research script (NOT production code): Coppock Curve, zero-line cross --
the 29th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 138: 28 strategy families are closed.
Coppock Curve is mechanically distinct from all of them on TWO independent
axes at once, neither tried before:
  - Smoothing type: every prior family used SMA, EMA, Wilder's SMMA
    (alpha=1/period, Alligator Run 138), or KAMA's data-adaptive EMA (Run
    131). Coppock uses a linearly-WEIGHTED moving average (WMA): weight i
    is proportional to (i+1) for i=0..n-1 (most recent bar weighted
    heaviest, weights decay linearly rather than exponentially or
    uniformly). Never used in this programme before.
  - Input primitive: every prior momentum/oscillator family read a
    bounded ratio (RSI/CCI/MFI/StochRSI/UO), a raw price delta (Force
    Index), or a rate blended across periods via a bounded formula (TRIX
    is % rate-of-change of a triple-EMA, still a single ROC). Coppock
    SUMS TWO INDEPENDENT, DIFFERENT-PERIOD, UNBOUNDED RATE-OF-CHANGE
    series (ROC_14 + ROC_11 of close) BEFORE smoothing -- the first
    "sum of two differently-scaled raw ROCs" construction.
  - Coppock = WMA_m( ROC_p1(close) + ROC_p2(close) ), where
    ROC_p(close)[i] = 100 * (close[i] - close[i-p]) / close[i-p].
  - Entry framing matches the established zero-cross shape (Force Index
    Run 136) for direct comparability: BUY when Coppock re-crosses ABOVE
    0 from below; SELL (exit) when it re-crosses BELOW 0 from above.
    Long-only.
  - Swept THREE period triples (p1, p2, wma_len) at THREE timeframes
    (9 configs): classic monthly-chart periods adapted here (14, 11, 10),
    a faster variant (7, 5, 5), and a slower variant (21, 14, 15) -- same
    3x3 sweep shape as every prior single-family run in this programme.

Long-only (engine has no shorting for this registry strategy). Exchange-
side 2%/4% SL/TP unchanged throughout -- never loosened.

Standalone research strategy class here, NOT registered in
app/strategies/registry.py and NOT touching any production file -- only
promoted if it clears the anti-noise bar (OOS PF > 1.1 AND >= 30 OOS trades)
on a genuine held-out window, AND survives a 3rd-window check.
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

TRAIN_START, TRAIN_END = "2026-07-11", "2026-10-09"   # 150d-60d ago (today=2026-12-08)
TEST_START, TEST_END = "2026-10-09", "2026-12-08"     # 60d-0d ago (today's anchor)


def wma(series: pd.Series, length: int) -> np.ndarray:
    """Linearly-weighted moving average: weight i ~ (i+1), heaviest on the
    most recent bar. Causal, NaN until `length` bars are available."""
    weights = np.arange(1, length + 1, dtype=float)
    denom = weights.sum()
    return series.rolling(length, min_periods=length).apply(
        lambda x: np.dot(x.values, weights) / denom, raw=False
    ).to_numpy()


def coppock_curve(close: np.ndarray, p1: int, p2: int, wma_len: int) -> np.ndarray:
    """Causal Coppock Curve = WMA_wma_len(ROC_p1(close) + ROC_p2(close))."""
    n = len(close)
    close_s = pd.Series(close)
    roc1 = (close_s / close_s.shift(p1) - 1.0) * 100.0
    roc2 = (close_s / close_s.shift(p2) - 1.0) * 100.0
    roc_sum = roc1 + roc2
    return wma(roc_sum, wma_len)


class CoppockCurveStrategy(Strategy):
    """BUY when Coppock Curve re-crosses above 0 from below. SELL (exit)
    when it re-crosses below 0 from above. Causal, no lookahead."""
    id = "coppock_curve_zero_cross"
    name = "Coppock Curve Zero Cross"
    description = ("Sum of two different-period raw ROCs, smoothed by a "
                    "linearly-weighted MA. BUY when curve re-crosses above "
                    "0 from below, SELL when it re-crosses below 0 from "
                    "above, plus unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("p1", "Slow ROC period", "int", 14, min=4, max=40),
            ParamSpec("p2", "Fast ROC period", "int", 11, min=3, max=30),
            ParamSpec("wma_len", "WMA smoothing length", "int", 10, min=2, max=30),
        ]

    def required_history(self) -> int:
        return max(int(self.params["p1"]), int(self.params["p2"])) + int(self.params["wma_len"]) + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        p = self.params
        out["coppock"] = coppock_curve(
            out["close"].values.astype(float),
            int(p["p1"]), int(p["p2"]), int(p["wma_len"]),
        )
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
               position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "not enough candles")
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        cop, prev_cop = row["coppock"], prev["coppock"]
        if pd.isna(cop) or pd.isna(prev_cop):
            return self.hold(symbol, "coppock warming up", price=close)
        state = f"close={close:.6g} coppock={cop:.4g}"

        bullish_cross = prev_cop <= 0.0 and cop > 0.0
        bearish_cross = prev_cop >= 0.0 and cop < 0.0

        if position is None:
            if bullish_cross:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"coppock crossed above 0. {state}", price=close)
            return self.hold(symbol, f"no entry cross. {state}", price=close)

        if bearish_cross:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"coppock crossed below 0. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = CoppockCurveStrategy(params)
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
        for (p1, p2, wma_len) in ((14, 11, 10), (7, 5, 5), (21, 14, 15)):
            configs.append((tf, buffer_days, p1, p2, wma_len))

    cache = {}
    for tf, buffer_days, p1, p2, wma_len in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            cache[tf] = (train_dfs, test_dfs)
        train_dfs, test_dfs = cache[tf]

        params = {"timeframe": tf, "p1": p1, "p2": p2, "wma_len": wma_len}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk)
        label = f"{tf} coppock(p1={p1}/p2={p2}/wma={wma_len})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/1ffd1b0e-5f62-5213-8328-69374616076e/scratchpad/coppock_curve_results.json"
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
