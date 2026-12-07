"""Diagnostic-only companion to force_index.py (Run 136). NOT production
code, NOT a new strategy/config under consideration -- same method as the
Fisher Transform (Run 134) and Heikin-Ashi (Run 124) diagnostics.

force_index.py's production-risk sweep showed TRAIN n=0 on 7/9 configs:
the EFI zero-cross entry fires rapidly in the first days of the backtest
buffer (confirmed: BTC/1h/period=13 racks up a 6-consecutive-loss streak by
2026-06-12, just 2 days into a buffer starting 2026-06-10, and gets
PAUSED by the shipped adaptive-risk PROBATION lock
(pause_after_consecutive_losses=6) for the entire remainder of the
backtest -- there is no "re-save" event in a backtest to lift probation).
This script re-runs the same sweep with RiskConfig(auto_pause_enabled=False)
to characterize the underlying signal quality with the lock out of the way.
This is a read-only backtest diagnostic: SL/TP/daily-loss-halt/drawdown-
kill-switch/position caps are all left untouched, and auto_pause_enabled
is never changed in any shipped default or production file -- it only ever
exists inside this throwaway research script invocation.
"""
import asyncio
import json
import sys
sys.path.insert(0, ".")

import pandas as pd
from app.backtest.data import fetch_klines
from app.backtest.simulator import SimConfig, run_candle_backtest
from app.risk.models import RiskConfig
from app.config import Settings
from app.db import database
from force_index import ForceIndexStrategy, TRAIN_START, TRAIN_END, TEST_START, TEST_END

SYMBOLS = ["BTC", "ETH", "SOL", "BNB", "XRP", "LINK", "DOGE", "ADA"]
FEE_BPS = 7.5
SLIP_BPS = 4.0
EQUITY = 10_000.0


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig):
    strategy = ForceIndexStrategy(params)
    cfg = SimConfig(initial_equity=EQUITY, fee_bps=FEE_BPS, slippage_bps=SLIP_BPS)
    start_ms = int(pd.Timestamp(start, tz="UTC").timestamp() * 1000)
    end_ms = int(pd.Timestamp(end, tz="UTC").timestamp() * 1000)
    all_trades = []
    for sym, df in dfs.items():
        result = run_candle_backtest(strategy, risk, df, cfg, symbol=sym)
        window_trades = [t for t in result.trades if start_ms <= t["opened_at"] < end_ms]
        all_trades.extend(window_trades)
    wins = [t for t in all_trades if t["pnl"] > 0]
    losses = [t for t in all_trades if t["pnl"] <= 0]
    gross_win = sum(t["pnl"] for t in wins)
    gross_loss = -sum(t["pnl"] for t in losses)
    pf = gross_win / gross_loss if gross_loss > 1e-9 else (float("inf") if gross_win > 0 else 0.0)
    win_pct = len(wins) / len(all_trades) * 100 if all_trades else 0.0
    return {"pf": round(pf, 3) if pf != float("inf") else None, "win_pct": round(win_pct, 2),
            "trades": len(all_trades)}


async def main():
    settings = Settings()
    database.init_engine(settings)
    await database.create_all_and_seed(settings)
    risk_noprobation = RiskConfig(auto_pause_enabled=False)

    results = []
    for tf, buffer_days in (("15m", 10), ("1h", 30), ("4h", 90)):
        for period in (2, 13, 20):
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            params = {"timeframe": tf, "period": period}
            train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_noprobation)
            test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_noprobation)
            label = f"{tf} force_index(period={period}) [no-probation diag]"
            results.append({"label": label, "params": params, "train": train_m, "test": test_m})
            print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} n={train_m['trades']} "
                  f"|| TEST pf={test_m['pf']} win%={test_m['win_pct']} n={test_m['trades']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/fdb7eddd-56ce-5775-97c2-1eaf031a0866/scratchpad/force_index_diag_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
