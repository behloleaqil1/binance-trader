"""Research script (NOT production code): Consecutive Close-Streak
Reversal, the 35th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 144: 34 strategy families are closed.
This family is mechanically distinct from all of them: it is a pure
RUN-LENGTH (Bernoulli streak) COUNTING statistic on the SIGN of
close-to-close change, with NO magnitude/dispersion input at all (not
price minus a band/line, not a bounded ratio, not raw delta times
volume). The closest prior family, Aroon (Run 129), counts ELAPSED BARS
SINCE AN EXTREME (a single time-since-event scalar); this family instead
counts the LENGTH OF THE CURRENT MONOTONIC RUN of same-direction closes
(a streak that resets every time direction flips) -- a classic Connors-
style "N consecutive down closes" mean-reversion setup, never tried here.

Entry/exit mechanic: track down_streak[i] = number of consecutive prior
bars (ending at i) where close[t] < close[t-1]; resets to 0 on any
up-or-flat close. BUY when down_streak[i] >= streak_len (price has closed
down `streak_len` bars in a row -- buy the capitulation/fade). Exit
(SELL) on the first bar where close[i] > close[i-1] (the streak breaks
upward -- reversal confirmed, no magnitude threshold). Long-only.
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

TRAIN_START, TRAIN_END = "2026-07-14", "2026-10-12"   # 150d-60d ago (today=2026-12-11)
TEST_START, TEST_END = "2026-10-12", "2026-12-11"     # 60d-0d ago (today's anchor)


def down_streak_lengths(closes: np.ndarray) -> np.ndarray:
    """Consecutive-down-close run length ending at each bar. Resets to 0
    on any close[i] >= close[i-1]. NaN (via -1 sentinel) for i=0."""
    n = len(closes)
    out = np.zeros(n, dtype=float)
    out[0] = np.nan
    for i in range(1, n):
        if closes[i] < closes[i - 1]:
            prev = out[i - 1] if not np.isnan(out[i - 1]) else 0.0
            out[i] = prev + 1
        else:
            out[i] = 0.0
    return out


class ConsecutiveCloseStreakReversalStrategy(Strategy):
    """BUY after `streak_len` consecutive down closes. Exit (SELL) on
    the first subsequent up close (streak breaks). All computed
    causally, no lookahead."""
    id = "consecutive_close_streak"
    name = "Consecutive Close-Streak Reversal"
    description = ("BUY after N consecutive down closes (run-length "
                    "counting statistic, no magnitude input). Exit on "
                    "the first up close. Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("streak_len", "Consecutive down closes to trigger", "int", 3, min=2, max=8),
        ]

    def required_history(self) -> int:
        return int(self.params["streak_len"]) + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        out["down_streak"] = down_streak_lengths(out["close"].values.astype(float))
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev_close = float(df.iloc[i - 1]["close"])
        close = float(row["close"])
        streak = row["down_streak"]
        if pd.isna(streak):
            return self.hold(symbol, "streak warming up", price=close)

        streak_len = int(self.params["streak_len"])
        state = f"close={close:.6g} prev_close={prev_close:.6g} down_streak={streak:.0f}"

        if position is None:
            if streak >= streak_len:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"{streak:.0f}-bar down streak buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if close > prev_close:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"up close reversal exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = ConsecutiveCloseStreakReversalStrategy(params)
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
    # underlying signal quality for the starved (n=0 under production risk)
    # fast-whipsaw streak_len=2/3 configs. Precedent: Run 134/136/143.
    # Never shipped, never changes the production decision -- read-only check.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    configs = []
    for tf, buffer_days in (("15m", 10), ("1h", 30), ("4h", 90)):
        for streak_len in (2, 3, 5):
            configs.append((tf, buffer_days, streak_len))

    cache = {}
    for tf, buffer_days, streak_len in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            cache[tf] = (train_dfs, test_dfs)
        train_dfs, test_dfs = cache[tf]

        params = {"timeframe": tf, "streak_len": streak_len}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} streak(streak_len={streak_len})"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/9a57d86e-379d-5f46-92d1-39ec14d2e513/scratchpad/streak_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
