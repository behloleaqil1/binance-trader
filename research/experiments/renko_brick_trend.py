"""Research script (NOT production code): Run 163, Renko Brick Trend-Flip --
a 51st mechanically distinct strategy family.

The DCA self-correction check is NOT due this run (next actionable date set
by Run 162 was 2026-12-25; today is 2026-12-23) -- this run covers only the
new-family half.

Renko construction (percentage-brick variant): discard the time axis
entirely from the underlying series and reconstruct it purely from PRICE
DISPLACEMENT. Starting from an anchor price, a new "up brick" prints only
once close has moved up by >= brick_pct * anchor; a new "down brick" prints
only once close has moved down by >= brick_pct * anchor. A brick in the
*same* direction as the current trend continues it (1x threshold); a brick
against the current trend requires a 2x threshold (classic Renko reversal
rule) before the trend direction flips. This is mechanically distinct from
every prior reconstruction/event-based family tried so far:
  - Heikin-Ashi (Run 124): reconstructs each bar's own OHLC via an average
    of itself and the prior HA bar, but keeps the ORIGINAL time axis --
    one HA bar per original time-indexed bar, always.
  - Williams Fractal (Run 152): sparse/event-confirmed, but the event is a
    LOCAL-EXTREMUM pattern (n bars either side) detected on the ORIGINAL
    time-indexed series -- no reconstruction of the series itself.
  - Parabolic SAR (Run 120): stateful and adaptive, but reads one value per
    original time-indexed bar; its "state" is an acceleration factor, not a
    re-gridding of the price axis.
Renko is the first construction where the x-axis of the derived series is
NOT time or bar-index at all, but a fixed quantum of PRICE MOVEMENT --
noise below the brick threshold is structurally invisible to the signal,
not merely smoothed. Entry/exit logic: BUY when the renko trend direction
flips from down to up, exit (SELL) when it flips from up to down -- a
trend-following framing, same high-level shape as every crossover family,
but the "cross" here is a discrete trend-state flip of a re-gridded series
rather than two continuous lines crossing.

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

# Brick size as a percentage of the current anchor price. Scaled per TF to
# roughly match each TF's typical bar-to-bar volatility (same "classic/
# faster/slower"-style ladder shape used by every prior multi-param sweep).
BRICK_PCTS = {
    "15m": [0.005, 0.01, 0.02],
    "1h":  [0.01, 0.02, 0.04],
    "4h":  [0.02, 0.04, 0.08],
}


def renko_direction(close: np.ndarray, brick_pct: float) -> np.ndarray:
    """Return a per-bar trend-state array: 0=none, 1=up, -1=down.

    Same-direction bricks print at 1x brick_size; a reversal brick (against
    the current trend) requires 2x brick_size (classic Renko rule), which is
    what gives Renko its characteristic noise-filtering lag-vs-whipsaw
    tradeoff.
    """
    n = len(close)
    out = np.zeros(n, dtype=int)
    if n == 0:
        return out
    anchor = close[0]
    state = 0
    for i in range(n):
        price = close[i]
        brick = anchor * brick_pct
        if brick <= 0:
            out[i] = state
            continue
        diff = price - anchor
        if state >= 0:
            if diff >= brick:
                bricks = int(diff // brick)
                anchor += bricks * brick
                state = 1
            elif state == 1 and diff <= -2 * brick:
                bricks = int((-diff) // brick)
                anchor -= bricks * brick
                state = -1
            elif state == 0 and diff <= -brick:
                bricks = int((-diff) // brick)
                anchor -= bricks * brick
                state = -1
        else:
            if diff <= -brick:
                bricks = int((-diff) // brick)
                anchor -= bricks * brick
                state = -1
            elif diff >= 2 * brick:
                bricks = int(diff // brick)
                anchor += bricks * brick
                state = 1
        out[i] = state
    return out


class RenkoBrickTrendStrategy(Strategy):
    """BUY when the percentage-brick Renko trend state flips from down to
    up. Exit (SELL) on the opposite flip. Long-only."""
    id = "renko_brick_trend"
    name = "Renko Brick Trend-Flip"
    description = ("Reconstructs price as fixed-percentage bricks (time axis "
                    "discarded, only price displacement advances the series) "
                    "and trades trend-state flips. Unchanged exchange-side "
                    "SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("brick_pct", "Brick size (% of price)", "number", 0.02),
        ]

    def required_history(self) -> int:
        return 50

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        c = out["close"].values.astype(float)
        out["renko_dir"] = renko_direction(c, float(self.params["brick_pct"]))
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        d_now, d_prev = int(row["renko_dir"]), int(prev["renko_dir"])
        state = f"close={close:.6g} renko_prev={d_prev} renko_now={d_now}"

        flipped_up = d_prev <= 0 and d_now == 1
        flipped_down = d_prev >= 0 and d_now == -1

        if position is None:
            if flipped_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"Renko trend flipped up. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if flipped_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"Renko trend flipped down. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = RenkoBrickTrendStrategy(params)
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
    # entry (precedent: Run 134/136/143-154/157/159-162). Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    configs = [(tf, pct) for tf in ["15m", "1h", "4h"] for pct in BRICK_PCTS[tf]]
    buffer_days_by_tf = {"15m": 15, "1h": 45, "4h": 120}

    cache = {}
    for tf, pct in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            buffer_days = buffer_days_by_tf[tf]
            cache[tf] = {
                "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
                "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
            }
        train_dfs, test_dfs = cache[tf]["train"], cache[tf]["test"]

        params = {"timeframe": tf, "brick_pct": pct}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} brick_pct={pct}"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/renko_brick_trend_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
