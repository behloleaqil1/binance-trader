"""Research script (NOT production code): Williams Alligator (Jaw/Teeth/Lips
fanned-SMMA trend confirmation) -- the 28th mechanically distinct strategy
family tested.

Per DISTILLED LEARNINGS after Run 137: 27 strategy families are closed.
Alligator is mechanically distinct from all of them in TWO ways at once:
  - Moving-average TYPE: every prior trend line in this programme used a
    simple MA, EMA, or (KAMA) a volatility-scaled adaptive EMA. Alligator's
    three lines (Jaw/Teeth/Lips) are Wilder's SMMA (smoothed moving
    average): smma[i] = smma[i-1] + (price[i] - smma[i-1]) / period,
    seeded with a plain SMA of the first `period` closes. This is a
    different recursive smoothing constant than EMA (alpha = 1/period vs
    2/(period+1)) -- slower-decaying memory of old prices for the same
    nominal period.
  - FORWARD TIME DISPLACEMENT: uniquely among every family tried, each
    Alligator line is plotted shifted forward in time by a fixed offset
    (Jaw +8, Teeth +5, Lips +3 bars in the classic/slow variants). Causally
    replayed here, the value "displayed" at bar i is smma computed as of
    bar i - offset -- i.e. the strategy intentionally looks at an older,
    already-settled smoothing value rather than the freshest one. No other
    family in the programme has used a deliberately-stale displaced input.
  - Entry framing: BUY when Lips (fast, most displaced-forward) crosses
    above Teeth while Teeth is already above Jaw (mouth already opening
    upward -- trend-following confirmation, same intent as trend_momentum's
    EMA20/50 cross but on a structurally different line construction).
    SELL (exit) on the mirror bearish Lips-under-Teeth cross. Long-only.
  - Swept THREE period/offset triples (classic Williams 13/8/5 offsets
    8/5/3; fast halved-period 8/5/3 offsets 5/3/2; slow Fibonacci-scaled
    21/13/8 offsets 8/5/3) x THREE timeframes (15m/1h/4h) = 9 configs, same
    sweep shape as every prior single-family run in this programme.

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

TRAIN_START, TRAIN_END = "2026-07-11", "2026-10-09"   # 150d-60d ago (today=2026-12-08)
TEST_START, TEST_END = "2026-10-09", "2026-12-08"     # 60d-0d ago (today's anchor)


def smma(price: np.ndarray, period: int) -> np.ndarray:
    """Wilder's smoothed MA. NaN until index >= period-1."""
    n = len(price)
    out = np.full(n, np.nan)
    if n < period:
        return out
    out[period - 1] = price[:period].mean()
    for i in range(period, n):
        out[i] = out[i - 1] + (price[i] - out[i - 1]) / period
    return out


def displaced(line: np.ndarray, offset: int) -> np.ndarray:
    """Causal forward-shift: value 'displayed' at bar i is line[i - offset]."""
    n = len(line)
    out = np.full(n, np.nan)
    if offset < n:
        out[offset:] = line[: n - offset]
    return out


class AlligatorStrategy(Strategy):
    """BUY when (displaced) Lips crosses above Teeth while Teeth > Jaw
    (mouth already open upward). SELL (exit) on the mirror bearish
    Lips-under-Teeth cross. Causal, no lookahead."""
    id = "alligator_fan_cross"
    name = "Williams Alligator Fan Cross"
    description = ("Wilder-SMMA Jaw/Teeth/Lips, each forward-displaced by a "
                    "fixed bar offset. BUY when Lips crosses above Teeth "
                    "with Teeth>Jaw (mouth opening up), SELL when Lips "
                    "crosses below Teeth, plus unchanged exchange-side "
                    "SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("jaw_period", "Jaw period", "int", 13, min=3, max=60),
            ParamSpec("jaw_offset", "Jaw offset", "int", 8, min=1, max=30),
            ParamSpec("teeth_period", "Teeth period", "int", 8, min=2, max=40),
            ParamSpec("teeth_offset", "Teeth offset", "int", 5, min=1, max=20),
            ParamSpec("lips_period", "Lips period", "int", 5, min=1, max=30),
            ParamSpec("lips_offset", "Lips offset", "int", 3, min=1, max=15),
        ]

    def required_history(self) -> int:
        p = self.params
        return int(p["jaw_period"]) + int(p["jaw_offset"]) + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        p = self.params
        close = out["close"].values.astype(float)
        jaw = displaced(smma(close, int(p["jaw_period"])), int(p["jaw_offset"]))
        teeth = displaced(smma(close, int(p["teeth_period"])), int(p["teeth_offset"]))
        lips = displaced(smma(close, int(p["lips_period"])), int(p["lips_offset"]))
        out["jaw"] = jaw
        out["teeth"] = teeth
        out["lips"] = lips
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
               position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "not enough candles")
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        jaw, teeth, lips = row["jaw"], row["teeth"], row["lips"]
        p_teeth, p_lips = prev["teeth"], prev["lips"]
        if pd.isna(jaw) or pd.isna(teeth) or pd.isna(lips) or pd.isna(p_teeth) or pd.isna(p_lips):
            return self.hold(symbol, "alligator warming up", price=close)
        state = f"close={close:.6g} jaw={jaw:.6g} teeth={teeth:.6g} lips={lips:.6g}"

        bullish_cross = p_lips <= p_teeth and lips > teeth and teeth > jaw
        bearish_cross = p_lips >= p_teeth and lips < teeth

        if position is None:
            if bullish_cross:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"lips crossed above teeth, mouth opening up. {state}", price=close)
            return self.hold(symbol, f"no entry cross. {state}", price=close)

        if bearish_cross:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"lips crossed below teeth. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = AlligatorStrategy(params)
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
    variants = {
        "classic": (13, 8, 8, 5, 5, 3),
        "fast": (8, 5, 5, 3, 3, 2),
        "fib_slow": (21, 8, 13, 5, 8, 3),
    }
    for tf, buffer_days in (("15m", 10), ("1h", 30), ("4h", 90)):
        for vname, (jp, jo, tp, to, lp, lo) in variants.items():
            configs.append((tf, buffer_days, vname, jp, jo, tp, to, lp, lo))

    cache = {}
    for tf, buffer_days, vname, jp, jo, tp, to, lp, lo in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            cache[tf] = (train_dfs, test_dfs)
        train_dfs, test_dfs = cache[tf]

        params = {"timeframe": tf, "jaw_period": jp, "jaw_offset": jo,
                  "teeth_period": tp, "teeth_offset": to,
                  "lips_period": lp, "lips_offset": lo}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk)
        label = f"{tf} {vname}(jaw={jp}/{jo} teeth={tp}/{to} lips={lp}/{lo})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/bdfd2359-e59c-564c-baff-3e3ea08d4ff3/scratchpad/alligator_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
