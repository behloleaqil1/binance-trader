"""Research script (NOT production code): Connors RSI (CRSI) composite
mean-reversion, the 58th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 169: every oscillator/blend construction
tried so far derives ONE signal series, either directly (RSI/CCI/CMO/MFI/
Stochastic/Williams %R-equivalent/Fisher/RVI/BOP) or as a weighted SUM of
several SAME-TYPE sub-components (KST blends 4 ROC series; Ultimate
Oscillator blends 3 same-formula BP/TR ratios; Coppock sums 2 ROCs), then
crosses that single series against a threshold or its own signal line. None
of the 57 closed families takes an unweighted ARITHMETIC MEAN of several
HETEROGENEOUSLY-NORMALIZED sub-indicators -- each already bounded 0-100 by
a *different* normalization mechanism -- and reads the blended composite
directly. This closes that gap with Connors RSI (Connors/Alvarez, "Short
Term Trading Strategies That Work"):

  CRSI = ( RSI(close, 3)                                   # classic Wilder RSI
         + RSI(streak, 2)                                  # RSI of the signed
                                                             # consecutive up/down
                                                             # close streak length
                                                             # (distinct series,
                                                             # same RSI formula)
         + PercentRank(ROC(1), 100) )                        # percentile rank of
                                                             # the 1-bar return
                                                             # within a trailing
                                                             # 100-bar window
         / 3

Each term is independently bounded ~0-100 by a different mechanism (Wilder
smoothing, Wilder smoothing of a counting/streak series, and an empirical
percentile rank) before the unweighted average is taken -- distinct from
every prior family's single-mechanism normalization.

Entry/exit mechanic (long-only mean reversion, deliberately simple to
isolate the composite primitive): BUY when CRSI crosses below buy_thresh
(oversold composite). Exit (SELL) when CRSI crosses back above exit_thresh
(classic Connors recipe: buy_thresh in {5,10,15}, exit_thresh=50 or 70).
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
from app.strategies.indicators import rsi
from app.config import Settings
from app.db import database

SYMBOLS = ["BTC", "ETH", "SOL", "BNB", "XRP", "LINK", "DOGE", "ADA"]
FEE_BPS = 7.5
SLIP_BPS = 4.0
EQUITY = 10_000.0

TRAIN_START, TRAIN_END = "2026-07-29", "2026-10-27"   # 150d-60d ago (today=2026-12-28)
TEST_START, TEST_END = "2026-10-27", "2026-12-28"     # 60d-0d ago (today's anchor)


def compute_streak(close: pd.Series) -> pd.Series:
    """Signed consecutive up/down close streak length. +N after N
    consecutive higher closes, -N after N consecutive lower closes, 0 on
    an unchanged close (resets the count either direction)."""
    delta = close.diff()
    sign = np.sign(delta.fillna(0.0))
    streak = np.zeros(len(close))
    cur = 0
    for i in range(len(close)):
        s = sign.iloc[i]
        if i == 0 or pd.isna(delta.iloc[i]):
            cur = 0
        elif s > 0:
            cur = cur + 1 if cur > 0 else 1
        elif s < 0:
            cur = cur - 1 if cur < 0 else -1
        else:
            cur = 0
        streak[i] = cur
    return pd.Series(streak, index=close.index)


def compute_crsi(df: pd.DataFrame, rsi_p: int, streak_p: int, rank_p: int) -> pd.DataFrame:
    out = df.copy()
    close = out["close"]
    rsi_close = rsi(close, rsi_p)
    streak = compute_streak(close)
    rsi_streak = rsi(streak, streak_p)
    roc1 = close.pct_change(1)
    pct_rank = roc1.rolling(rank_p).rank(pct=True) * 100.0
    out["crsi"] = (rsi_close + rsi_streak + pct_rank) / 3.0
    return out


class ConnorsRSIStrategy(Strategy):
    """Connors RSI composite mean-reversion, long-only. BUY when the
    3-term composite (price RSI(3) + streak RSI(2) + 100-bar percentile
    rank of the 1-bar return) crosses below buy_thresh; exit when it
    crosses back above exit_thresh."""
    id = "connors_rsi"
    name = "Connors RSI Composite"
    description = ("BUY when the Connors RSI composite (avg of price "
                    "RSI(3), streak RSI(2), and 100-bar %-rank of 1-bar "
                    "return) crosses below buy_thresh; exit on crossing "
                    "back above exit_thresh. Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("buy_thresh", "CRSI oversold entry threshold", "number", 10),
            ParamSpec("exit_thresh", "CRSI exit threshold", "number", 50),
        ]

    def required_history(self) -> int:
        return 110

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        return compute_crsi(df, rsi_p=3, streak_p=2, rank_p=100)

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        crsi = row["crsi"]
        prev_crsi = prev["crsi"]
        buy_thresh = float(self.params["buy_thresh"])
        exit_thresh = float(self.params["exit_thresh"])

        if pd.isna(crsi) or pd.isna(prev_crsi):
            return self.hold(symbol, "warming up", price=close)

        state = f"close={close:.6g} crsi={crsi:.3g} prev_crsi={prev_crsi:.3g}"

        if position is None:
            if prev_crsi >= buy_thresh and crsi < buy_thresh:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"CRSI crossed below oversold threshold. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if prev_crsi <= exit_thresh and crsi > exit_thresh:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"CRSI crossed back above exit threshold. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = ConnorsRSIStrategy(params)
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
    # mean-reversion entry (precedent: many prior families). Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    # buy_thresh swept x3 (classic Connors values 5/10/15), exit_thresh
    # fixed at 50 (classic "return to median" exit), across 3 TFs = 9 configs.
    configs = [(tf, bt) for tf in ["15m", "1h", "4h"] for bt in [5, 10, 15]]
    buffer_days_by_tf = {"15m": 10, "1h": 30, "4h": 90}

    cache = {}
    for tf, buy_thresh in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            buffer_days = buffer_days_by_tf[tf]
            cache[tf] = {
                "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
                "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
            }
        train_dfs, test_dfs = cache[tf]["train"], cache[tf]["test"]

        params = {"timeframe": tf, "buy_thresh": buy_thresh, "exit_thresh": 50}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} buy_thresh={buy_thresh} exit_thresh=50"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/connors_rsi_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
