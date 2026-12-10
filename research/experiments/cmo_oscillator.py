"""Research script (NOT production code): Chande Momentum Oscillator
(CMO) zone-band crossover, the 32nd mechanically distinct strategy family
tested.

Per DISTILLED LEARNINGS after Run 141: 31 strategy families are closed.
CMO was previously only name-checked in Run 141's rationale text as an
analogous "flow-ratio" family alongside RSI/MFI -- it has never actually
been built or backtested. This run closes that gap.

Mechanically distinct from every closed flow-ratio family:
  - RSI (closed, part of mean_reversion): average up-move / average
    down-move using WILDER SMOOTHING (an exponential-decay running
    average of gains/losses, alpha=1/period) -- bounded 0-100.
  - MFI (Run 133, closed): RSI's exact formula applied to volume-weighted
    typical price instead of raw price -- still Wilder-smoothed, 0-100.
  - CMO (Tushar Chande, 1994, this run): (sum(up moves) - sum(down
    moves)) / (sum(up moves) + sum(down moves)) * 100 over a RAW,
    UNSMOOTHED rolling window (plain sum, not an exponential running
    average) -- bounded -100 to +100, SYMMETRIC around zero rather than
    centered at 50. No prior family in this programme has used a raw
    unsmoothed sum-of-differences ratio (RSI/MFI smooth; TRIX/Coppock use
    ROC of smoothed averages; Force Index multiplies raw delta by volume
    rather than ratioing two raw sums).

Entry/exit mechanic: classic Chande oversold/overbought ZONE-BAND cross
(same methodological shape already used for MFI/CCI band-cross, so this
run isolates the NEW variable -- the CMO statistic itself -- while
holding the crossing mechanic constant): BUY when CMO crosses up through
the oversold band (-50); exit (SELL) when CMO crosses down through the
overbought band (+50). Chande's own suggested zones are +/-50.

Long-only (engine has no shorting for this registry strategy). Exchange-
side 2%/4% SL/TP unchanged throughout -- never loosened.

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

TRAIN_START, TRAIN_END = "2026-07-13", "2026-10-11"   # 150d-60d ago (today=2026-12-10)
TEST_START, TEST_END = "2026-10-11", "2026-12-10"     # 60d-0d ago (today's anchor)

OVERSOLD = -50.0
OVERBOUGHT = 50.0


def cmo(close: np.ndarray, period: int):
    """Causal (no-lookahead) Chande Momentum Oscillator.
    CMO[i] = 100 * (Su - Sd) / (Su + Sd) where Su/Sd are the RAW
    (unsmoothed) sums of up/down bar-to-bar price changes over the
    trailing `period` bars. NaN until the rolling window is full."""
    n = len(close)
    out = np.full(n, np.nan)
    diff = np.diff(close, prepend=close[0])
    diff[0] = 0.0
    up = np.where(diff > 0, diff, 0.0)
    down = np.where(diff < 0, -diff, 0.0)
    for i in range(period, n):
        su = up[i - period + 1:i + 1].sum()
        sd = down[i - period + 1:i + 1].sum()
        denom = su + sd
        out[i] = 100.0 * (su - sd) / denom if denom > 1e-12 else 0.0
    return out


class CmoZoneCrossStrategy(Strategy):
    """BUY when CMO crosses up through the oversold band (-50). Exit
    (SELL) when CMO crosses down through the overbought band (+50). All
    computed causally."""
    id = "cmo_zone_cross"
    name = "Chande Momentum Oscillator Zone Cross"
    description = ("CMO (raw unsmoothed up/down-sum ratio, +/-100 bound). "
                    "BUY on CMO crossing up through -50; exit on CMO "
                    "crossing down through +50. Unchanged exchange-side "
                    "SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "CMO lookback (bars)", "int", 14, min=5, max=30),
        ]

    def required_history(self) -> int:
        return int(self.params["period"]) + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        period = int(self.params["period"])
        out["cmo"] = cmo(out["close"].values.astype(float), period)
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        cmo_now, cmo_prev = row["cmo"], prev["cmo"]
        if pd.isna(cmo_now) or pd.isna(cmo_prev):
            return self.hold(symbol, "cmo warming up", price=close)

        state = f"close={close:.6g} cmo={cmo_now:.2f} prev_cmo={cmo_prev:.2f}"
        cross_up_oversold = cmo_prev <= OVERSOLD and cmo_now > OVERSOLD
        cross_down_overbought = cmo_prev >= OVERBOUGHT and cmo_now < OVERBOUGHT

        if position is None:
            if cross_up_oversold:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"cmo cross-up through oversold band buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if cross_down_overbought:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"cmo cross-down through overbought band exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = CmoZoneCrossStrategy(params)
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
        for period in (9, 14, 20):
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
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk)
        label = f"{tf} cmo(period={period})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/36e4ece3-0d96-5373-893f-f6641dfd661f/scratchpad/cmo_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
