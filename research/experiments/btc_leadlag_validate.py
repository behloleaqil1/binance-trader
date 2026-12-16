"""Follow-up validation (NOT production code) for the one double-clearing
config found in btc_leadlag_spillover.py's sweep: 15m, lookback=5,
entry_thresh=1.5%, exit_thresh=0.0% (PROD TRAIN pf=1.173/n=126, PROD TEST
pf=1.273/n=253 -- both sides clear the anti-noise bar with ample samples).

Per the programme's standing protocol (every close-call result -- MTF
trend gate, session-hour/day-of-week gates, BB-width squeeze breakout --
is re-checked on (a) a per-symbol breakdown, to rule out single-symbol
concentration, and (b) a disjoint 3rd window before being treated as a
real finding), this script re-evaluates ONLY that one config on:
  1. Per-symbol train/test breakdown (via eval_window(..., per_symbol=True))
  2. A 3rd, older, disjoint window: 240d-150d ago (2026-04-20 to 2026-07-19)
No parameters are re-tuned here -- this is a confirm/refute check on the
exact config the sweep already produced.
"""
import asyncio
import json
import os
import sys
sys.path.insert(0, ".")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.risk.models import RiskConfig
from app.config import Settings
from app.db import database
from btc_leadlag_spillover import (
    TRAIN_START, TRAIN_END, TEST_START, TEST_END,
    fetch_all, with_btc_mom_column, eval_window,
)

OLDER_START, OLDER_END = "2026-04-20", "2026-07-19"  # 240d-150d ago


async def main():
    settings = Settings()
    database.init_engine(settings)
    await database.create_all_and_seed(settings)
    risk_prod = RiskConfig()

    params = {"timeframe": "15m", "lookback": 5, "entry_thresh": 1.5, "exit_thresh": 0.0}
    tf, lb = "15m", 5
    buffer_days = 10

    print("=== fetching train/test (15m) ===")
    raw_train_test = {
        "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
        "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
    }
    train_dfs = with_btc_mom_column(raw_train_test["train"], lb)
    test_dfs = with_btc_mom_column(raw_train_test["test"], lb)

    print("=== fetching older 3rd window (15m, 240d-150d ago) ===")
    raw_older = {"older": await fetch_all(OLDER_START, OLDER_END, tf, buffer_days)}
    older_dfs = with_btc_mom_column(raw_older["older"], lb)

    train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod, per_symbol=True)
    test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod, per_symbol=True)
    older_m = eval_window(older_dfs, OLDER_START, OLDER_END, params, risk_prod, per_symbol=True)

    print(f"\nTRAIN (2026-07-19 to 2026-10-17): pf={train_m['pf']} win%={train_m['win_pct']} "
          f"n={train_m['trades']} ret%={train_m['avg_ret_pct']}")
    for sym, s in train_m["per_symbol"].items():
        print(f"  {sym}: pf={s['pf']} n={s['trades']} ret%={s['ret_pct']}")

    print(f"\nTEST (2026-10-17 to 2026-12-16): pf={test_m['pf']} win%={test_m['win_pct']} "
          f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")
    for sym, s in test_m["per_symbol"].items():
        print(f"  {sym}: pf={s['pf']} n={s['trades']} ret%={s['ret_pct']}")

    print(f"\nOLDER 3rd WINDOW (2026-04-20 to 2026-07-19): pf={older_m['pf']} win%={older_m['win_pct']} "
          f"n={older_m['trades']} ret%={older_m['avg_ret_pct']}")
    for sym, s in older_m["per_symbol"].items():
        print(f"  {sym}: pf={s['pf']} n={s['trades']} ret%={s['ret_pct']}")

    out_path = "../research/experiments/btc_leadlag_validate_output.json"
    with open(out_path, "w") as f:
        json.dump({"params": params, "train": train_m, "test": test_m, "older_3rd_window": older_m}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
