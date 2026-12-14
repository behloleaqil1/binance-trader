"""Research script (NOT production code): Bullish Engulfing Pattern
Reversal, the 40th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 149: 39 strategy families are closed.
Among the candle-shape-derived signals tried, Capitulation Wick Reversal
(Run 6) reads a SINGLE candle's wick-to-range ratio plus volume, and RVI
(Run 143) differences open from close within a symmetric FIR-smoothed
ratio. Neither reads a relationship BETWEEN two consecutive candles'
bodies. Classic bullish/bearish engulfing (candlestick technical analysis,
centuries old) is mechanically distinct from both:
  - It is the first TWO-BAR body-containment comparison in this programme:
    candle i-1 must be bearish (close < open), candle i must be bullish
    (close > open), AND candle i's body must fully contain candle i-1's
    body (open_i <= close_{i-1} and close_i >= open_{i-1}).
  - No wick ratio, no volume term, no moving average, no dispersion
    statistic at all -- purely a same-bar open/close vs the PRIOR bar's
    open/close, a comparison never made in this programme (every prior
    construction either reads one bar's own shape or compares a bar/
    derived-series value to a multi-bar rolling statistic, never to the
    single immediately-prior bar's own OHLC).
  - min_body_ratio filters out doji-like weak-bodied candles on either
    side (candle body / full range must clear a floor) to avoid firing on
    noise candles, following the same "needs real participation" spirit as
    the wick-reversal volume filter, but applied to body size, not volume.

Entry (long-only, spot): bullish engulfing pattern as above with both
candles' body_ratio >= min_body_ratio.
Exit: symmetric bearish engulfing pattern (close < open, close_{i-1} >
open_{i-1}, body of i contains body of i-1), OR reversion to a short SMA
(exit_period) as a fallback so positions don't hang indefinitely waiting
for a rare opposite pattern -- same "revert-to-mean fallback" exit
design Wick Reversal (Run 6) used, kept for apples-to-apples comparability.
Exchange-side 2%/4% SL/TP unchanged throughout -- never loosened.

Standalone research strategy class here, NOT registered in
app/strategies/registry.py and NOT touching any production file -- only
promoted if it clears the anti-noise bar (OOS PF > 1.1 AND >= 30 OOS trades)
on a genuine held-out window, AND survives a 3rd-window check.
"""
import asyncio
import json
import sys
sys.path.insert(0, ".")

import pandas as pd
from app.backtest.data import fetch_klines
from app.backtest.simulator import SimConfig, run_candle_backtest
from app.core.types import PositionView, Signal, SignalAction
from app.risk.models import RiskConfig
from app.strategies.base import TIMEFRAMES, ParamSpec, Strategy
from app.strategies.indicators import sma
from app.config import Settings
from app.db import database

SYMBOLS = ["BTC", "ETH", "SOL", "BNB", "XRP", "LINK", "DOGE", "ADA"]
FEE_BPS = 7.5
SLIP_BPS = 4.0
EQUITY = 10_000.0

TRAIN_START, TRAIN_END = "2026-07-16", "2026-10-14"   # 150d-60d ago (today=2026-12-14)
TEST_START, TEST_END = "2026-10-14", "2026-12-14"     # 60d-0d ago (today's anchor)
OLDER_START, OLDER_END = "2026-04-17", "2026-07-16"   # 240d-150d ago, 3rd-window check


class EngulfingPatternStrategy(Strategy):
    id = "engulfing_pattern"
    name = "Bullish/Bearish Engulfing Pattern Reversal"
    description = ("Buys on a bullish engulfing pattern (current candle's body fully "
                    "contains and reverses the prior bearish candle's body), exits on "
                    "the mirror bearish engulfing pattern or reversion to a short SMA. "
                    "Long-only (spot).")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("min_body_ratio", "Min body fraction of range (both candles)",
                      "float", 0.3, min=0.0, max=0.9),
            ParamSpec("exit_period", "Fallback exit SMA period", "int", 10, min=3, max=100),
        ]

    def required_history(self) -> int:
        return self.params["exit_period"] + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        p = self.params
        out = df.copy()
        rng = df["high"] - df["low"]
        body = (df["close"] - df["open"]).abs()
        out["body_ratio"] = (body / rng).where(rng > 0)
        out["bullish"] = df["close"] > df["open"]
        out["exit_sma"] = sma(df["close"], p["exit_period"])
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
               position: PositionView | None) -> Signal:
        p = self.params
        if i < 1:
            return self.hold(symbol, "not enough history", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close, open_ = float(row["close"]), float(row["open"])
        exit_sma = row["exit_sma"]
        br_cur, br_prev = row["body_ratio"], prev["body_ratio"]
        if pd.isna(exit_sma) or pd.isna(br_cur) or pd.isna(br_prev):
            return self.hold(symbol, "indicators warming up", price=close)
        br_cur, br_prev = float(br_cur), float(br_prev)
        bodies_ok = br_cur >= p["min_body_ratio"] and br_prev >= p["min_body_ratio"]
        prev_open, prev_close = float(prev["open"]), float(prev["close"])

        bullish_engulf = (bodies_ok and close > open_ and prev_close < prev_open
                           and open_ <= prev_close and close >= prev_open)
        bearish_engulf = (bodies_ok and close < open_ and prev_close > prev_open
                           and open_ >= prev_close and close <= prev_open)

        if position is None:
            state = f"close={close:.6g} body_ratio={br_cur:.3f} prev_body_ratio={br_prev:.3f}"
            if bullish_engulf:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"bullish engulfing pattern. {state}", price=close)
            return self.hold(symbol, f"no engulfing setup. {state}", price=close)

        exit_sma = float(exit_sma)
        if bearish_engulf:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"bearish engulfing pattern — exit.", price=close)
        if close >= exit_sma:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"close {close:.6g} reverted to SMA{p['exit_period']} "
                          f"({exit_sma:.6g}) — take reversion profit.", price=close)
        return self.hold(symbol, f"holding, waiting for exit signal or {exit_sma:.6g}.",
                         price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = EngulfingPatternStrategy(params)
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
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    configs = []
    for tf, buffer_days in [("15m", 5), ("1h", 10), ("4h", 30)]:
        for min_body_ratio in (0.2, 0.3, 0.5):
            configs.append((tf, buffer_days, min_body_ratio))

    cache = {}
    for tf, buffer_days, min_body_ratio in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            cache[tf] = (train_dfs, test_dfs)
        train_dfs, test_dfs = cache[tf]

        params = {"timeframe": tf, "min_body_ratio": min_body_ratio, "exit_period": 10}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} engulfing(min_body_ratio={min_body_ratio})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m,
                         "diag_train": train_d, "diag_test": test_d})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']} || "
              f"DIAG train pf={train_d['pf']} n={train_d['trades']} "
              f"DIAG test pf={test_d['pf']} n={test_d['trades']}")

    survivors = [r for r in results
                 if r["train"]["pf"] is not None and r["train"]["pf"] > 1.1
                 and r["test"]["pf"] is not None and r["test"]["pf"] > 1.1
                 and r["test"]["trades"] >= 30]
    print(f"\n{len(survivors)} config(s) clear both sides of the OOS bar.")
    older_checks = []
    if survivors:
        older_cache = {}
        for r in survivors:
            tf = r["params"]["timeframe"]
            buffer_days = {"15m": 5, "1h": 10, "4h": 30}[tf]
            if tf not in older_cache:
                print(f"Fetching OLDER window for {tf}...")
                older_cache[tf] = await fetch_all(OLDER_START, OLDER_END, tf, buffer_days)
            older_dfs = older_cache[tf]
            older_m = eval_window(older_dfs, OLDER_START, OLDER_END, r["params"], risk_prod,
                                   per_symbol=True)
            train_ps = eval_window(cache[tf][0], TRAIN_START, TRAIN_END, r["params"], risk_prod,
                                    per_symbol=True)
            test_ps = eval_window(cache[tf][1], TEST_START, TEST_END, r["params"], risk_prod,
                                   per_symbol=True)
            print(f"{r['label']} OLDER window: pf={older_m['pf']} win%={older_m['win_pct']} "
                  f"n={older_m['trades']} ret%={older_m['avg_ret_pct']}")
            older_checks.append({"label": r["label"], "older": older_m,
                                  "train_per_symbol": train_ps["per_symbol"],
                                  "test_per_symbol": test_ps["per_symbol"],
                                  "older_per_symbol": older_m["per_symbol"]})

    out_path = "/home/user/binance-trader/research/experiments/engulfing_pattern_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results, "older_checks": older_checks}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
