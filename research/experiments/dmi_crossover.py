"""Research script (NOT production code): Wilder's DMI (+DI/-DI) Crossover,
the 30th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 139: 29 strategy families are closed.
DMI (Directional Movement Index) is mechanically distinct from all of them,
and specifically from the already-closed **ADX(14) gate**:
  - The ADX gate (closed, "Closed - gates" section) used ADX -- the
    SMOOTHED, UNSIGNED trend-strength scalar derived from +DI/-DI -- as a
    FILTER applied on top of other strategies' entry signals. It never
    traded the +DI/-DI lines themselves.
  - This run instead uses the classic Wilder two-line SIGNED crossover
    (+DI crosses above -DI => bullish; -DI crosses above +DI => bearish)
    as the PRIMARY entry/exit signal, exactly the way Vortex's +VI/-VI
    crossover (Run 132) was tested as a primary signal rather than a gate.
  - +DM/-DM (same-side consecutive high-high / low-low differences, Wilder
    1978) is mechanically distinct from Vortex's +VM/-VM (cross-bar
    high-vs-prev-low / low-vs-prev-high differences, Run 132) despite both
    being rolling-sum ratios against summed true range -- this is the
    "DMI/ADX used only as a gate" case finally promoted to a primary
    signal, explicitly flagged as an open mechanical variant in Run 132's
    writeup ("every prior directional-movement-style construction ... used
    only as a GATE, never as the primary entry signal").
  - Smoothing: Wilder's original uses the SMMA (alpha=1/period) exactly as
    Williams Alligator (Run 138) used for its three lines -- same smoothing
    formula, different primitive (directional movement sums here, raw
    price there) and different framing (two-line cross here, three-line
    fan here vs there).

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

TRAIN_START, TRAIN_END = "2026-07-12", "2026-10-10"   # 150d-60d ago (today=2026-12-09)
TEST_START, TEST_END = "2026-10-10", "2026-12-09"     # 60d-0d ago (today's anchor)


def wilder_smma(values: np.ndarray, period: int) -> np.ndarray:
    """Wilder's smoothed MA: seed = SMA of first `period` values, then
    smma[i] = smma[i-1] + (values[i] - smma[i-1]) / period. Causal."""
    n = len(values)
    out = np.full(n, np.nan)
    if n <= period:
        return out
    seed = values[1:period + 1].sum() / period
    out[period] = seed
    for i in range(period + 1, n):
        out[i] = out[i - 1] + (values[i] - out[i - 1]) / period
    return out


def dmi(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int):
    """Causal (no-lookahead) Wilder DMI: +DI/-DI (0-100 scale).
    +DM[i] = max(high[i]-high[i-1], 0) if it exceeds the low-side move
             and is positive, else 0 (same-side, Wilder's original rule,
             distinct from Vortex's cross-bar +VM=|high[i]-low[i-1]|).
    -DM[i] mirrors it on the low side.
    TR[i] = max(high-low, |high-prev_close|, |low-prev_close|).
    +DI[i] = 100 * SMMA(+DM, period)[i] / SMMA(TR, period)[i], -DI mirrors.
    NaN until SMMA seeds at index `period`."""
    n = len(close)
    plus_di = np.full(n, np.nan)
    minus_di = np.full(n, np.nan)
    if n <= period + 1:
        return plus_di, minus_di
    tr = np.zeros(n)
    plus_dm = np.zeros(n)
    minus_dm = np.zeros(n)
    for i in range(1, n):
        up_move = high[i] - high[i - 1]
        down_move = low[i - 1] - low[i]
        plus_dm[i] = up_move if (up_move > down_move and up_move > 0) else 0.0
        minus_dm[i] = down_move if (down_move > up_move and down_move > 0) else 0.0
        tr[i] = max(high[i] - low[i], abs(high[i] - close[i - 1]), abs(low[i] - close[i - 1]))

    smma_tr = wilder_smma(tr, period)
    smma_pdm = wilder_smma(plus_dm, period)
    smma_mdm = wilder_smma(minus_dm, period)
    for i in range(period, n):
        if smma_tr[i] is not np.nan and smma_tr[i] > 1e-12:
            plus_di[i] = 100.0 * smma_pdm[i] / smma_tr[i]
            minus_di[i] = 100.0 * smma_mdm[i] / smma_tr[i]
    return plus_di, minus_di


class DMICrossStrategy(Strategy):
    """BUY when +DI crosses from <=-DI to >-DI. Exit (SELL) when -DI
    crosses back above +DI. All computed causally left-to-right."""
    id = "dmi_cross"
    name = "DMI +DI/-DI Crossover"
    description = ("Wilder DMI: SMMA-smoothed ratio of same-side "
                    "directional movement to true range. BUY on +DI "
                    "crossing above -DI; exit on -DI crossing back above "
                    "+DI. Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "DMI lookback (bars)", "int", 14, min=10, max=30),
        ]

    def required_history(self) -> int:
        return int(self.params["period"]) * 3 + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        period = int(self.params["period"])
        plus_di, minus_di = dmi(
            out["high"].values.astype(float),
            out["low"].values.astype(float),
            out["close"].values.astype(float),
            period,
        )
        out["plus_di"] = plus_di
        out["minus_di"] = minus_di
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        pd_now, md_now = row["plus_di"], row["minus_di"]
        pd_prev, md_prev = prev["plus_di"], prev["minus_di"]
        if pd.isna(pd_now) or pd.isna(md_now) or pd.isna(pd_prev) or pd.isna(md_prev):
            return self.hold(symbol, "dmi warming up", price=close)

        state = f"close={close:.6g} +di={pd_now:.4f} -di={md_now:.4f} prev_+di={pd_prev:.4f} prev_-di={md_prev:.4f}"
        cross_up = pd_prev <= md_prev and pd_now > md_now
        cross_down = md_prev <= pd_prev and md_now > pd_now

        if position is None:
            if cross_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"+di cross-up buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if cross_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"-di cross-down exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = DMICrossStrategy(params)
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
        for period in (14, 21, 28):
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
        label = f"{tf} dmi(period={period})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/edcf52a5-3098-55a2-ba7d-3125ffe5d2ff/scratchpad/dmi_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
