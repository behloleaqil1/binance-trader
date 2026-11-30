"""Research script (NOT production code): Heikin-Ashi Trend Flip, the 16th
mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 123: 15 strategy families are closed
(trend_momentum, mean_reversion, grid, Donchian breakout, Supertrend,
Capitulation Wick Reversal, BB-width squeeze breakout, Price-vs-RSI
divergence, Ichimoku Cloud, VWAP Band Reversion, Keltner Channel Breakout,
Stochastic RSI Crossover, Parabolic SAR Stop-and-Reverse, OBV Trend
Confirmation, Chaikin Money Flow). Heikin-Ashi is mechanically distinct
from all of them in a way none of the 15 are distinct from each other:
every prior family computes an indicator (band, oscillator, volume line,
cumulative sum) OVERLAID on the raw OHLC series, but still reads raw
open/high/low/close for its own entry logic. Heikin-Ashi instead
RECONSTRUCTS the candles themselves via a recursive smoothing formula
before any signal is read off them at all:

    HA_close[i] = (open[i] + high[i] + low[i] + close[i]) / 4
    HA_open[i]  = (HA_open[i-1] + HA_close[i-1]) / 2   (seed: (open[0]+close[0])/2)
    HA_high[i]  = max(high[i], HA_open[i], HA_close[i])
    HA_low[i]   = min(low[i], HA_open[i], HA_close[i])

HA_open carries a recursive one-bar memory of the PRIOR synthetic candle's
midpoint -- a different kind of path-dependence than Parabolic SAR's
accelerating extreme-tracking dot (SAR only remembers an extreme price and
an acceleration factor, never a candle body) or OBV/CMF's volume-weighted
running sums (no price-geometry reconstruction at all, and no feedback
into what "open"/"close" mean each bar). No prior family in this programme
redefines the primitive OHLC inputs before building a signal on top.

Entry: BUY on a bullish trend flip -- previous HA candle bearish
(HA_close <= HA_open) and current HA candle bullish (HA_close > HA_open).
Exit: SELL on the mirror bearish flip. A `use_strict_filter=True` variant
requires the flip candle to additionally have no opposing wick (bullish
entry needs HA_low == HA_open i.e. no lower wick -- the classic "strong
trend bar" reading many Heikin-Ashi traders use to avoid weak/indecisive
flips; bearish exit needs HA_high == HA_open, no upper wick), swept against
the plain flip with no wick requirement. A `use_trend_filter=True` variant
additionally requires close > a 50-bar SMA of raw close for entry (price
trend confirmation layered on top, same construction used for OBV Trend
Confirmation in Run 121, swept on/off for direct comparability). Long-only
(engine has no shorting for this registry strategy). Exchange-side 2%/4%
SL/TP unchanged throughout -- never loosened.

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
from app.config import Settings
from app.db import database

SYMBOLS = ["BTC", "ETH", "SOL", "BNB", "XRP", "LINK", "DOGE", "ADA"]
FEE_BPS = 7.5
SLIP_BPS = 4.0
EQUITY = 10_000.0

TRAIN_START, TRAIN_END = "2026-07-03", "2026-10-01"   # 150d-60d ago (today=2026-11-30)
TEST_START, TEST_END = "2026-10-01", "2026-11-30"     # 60d-0d ago (today's anchor)

WICK_EPS = 1e-9


class HeikinAshiTrendStrategy(Strategy):
    """Heikin-Ashi synthetic-candle trend flip. BUY on a bearish->bullish
    HA flip, SELL on a bullish->bearish HA flip. Optional no-wick strict
    filter and optional raw-close-vs-SMA trend filter. All computed
    causally left-to-right (no lookahead: decide() at bar i only ever reads
    columns already populated using data from bars <= i)."""
    id = "heikin_ashi_trend"
    name = "Heikin-Ashi Trend Flip"
    description = ("Synthetic Heikin-Ashi candle trend-flip entry/exit, "
                    "optional no-wick strict filter and SMA trend filter, "
                    "plus unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("use_strict_filter", "Require no opposing wick", "bool", False),
            ParamSpec("use_trend_filter", "Require close above 50-bar SMA", "bool", False),
            ParamSpec("trend_filter_period", "Trend filter SMA period", "int", 50, min=5, max=200),
        ]

    def required_history(self) -> int:
        return self.params["trend_filter_period"] + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        o, h, l, c = out["open"].to_numpy(), out["high"].to_numpy(), \
            out["low"].to_numpy(), out["close"].to_numpy()
        n = len(out)
        ha_open = [0.0] * n
        ha_close = [0.0] * n
        ha_high = [0.0] * n
        ha_low = [0.0] * n
        for i in range(n):
            ha_close[i] = (o[i] + h[i] + l[i] + c[i]) / 4.0
            ha_open[i] = (o[i] + c[i]) / 2.0 if i == 0 else (ha_open[i - 1] + ha_close[i - 1]) / 2.0
            ha_high[i] = max(h[i], ha_open[i], ha_close[i])
            ha_low[i] = min(l[i], ha_open[i], ha_close[i])
        out["ha_open"] = ha_open
        out["ha_close"] = ha_close
        out["ha_high"] = ha_high
        out["ha_low"] = ha_low
        out["ha_bullish"] = out["ha_close"] > out["ha_open"]
        p = self.params
        out["trend_sma"] = out["close"].rolling(
            p["trend_filter_period"], min_periods=p["trend_filter_period"]).mean()
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
               position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "not enough candles")
        p = self.params
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        if pd.isna(row["ha_open"]) or pd.isna(prev["ha_open"]):
            return self.hold(symbol, "ha warming up", price=close)

        bullish_flip = (not bool(prev["ha_bullish"])) and bool(row["ha_bullish"])
        bearish_flip = bool(prev["ha_bullish"]) and (not bool(row["ha_bullish"]))

        if p["use_strict_filter"]:
            bullish_flip = bullish_flip and (row["ha_low"] >= row["ha_open"] - WICK_EPS)
            bearish_flip = bearish_flip and (row["ha_high"] <= row["ha_open"] + WICK_EPS)

        if p["use_trend_filter"] and not pd.isna(row["trend_sma"]):
            bullish_flip = bullish_flip and close > row["trend_sma"]

        state = (f"close={close:.6g} ha_open={row['ha_open']:.6g} "
                 f"ha_close={row['ha_close']:.6g}")

        if position is None:
            if bullish_flip:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"bearish->bullish HA flip. {state}", price=close)
            return self.hold(symbol, f"no entry flip. {state}", price=close)

        if bearish_flip:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"bullish->bearish HA flip. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = HeikinAshiTrendStrategy(params)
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
        for use_strict in (False, True):
            for use_trend in (False, True):
                configs.append((tf, buffer_days, use_strict, use_trend))

    cache = {}
    for tf, buffer_days, use_strict, use_trend in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            cache[tf] = (train_dfs, test_dfs)
        train_dfs, test_dfs = cache[tf]

        params = {"timeframe": tf, "use_strict_filter": use_strict,
                  "use_trend_filter": use_trend, "trend_filter_period": 50}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk)
        label = f"{tf} ha(strict={use_strict},trend_filter={use_trend})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/cf83a1b2-0836-511c-a71e-d76aed4ebc70/scratchpad/heikin_ashi_results.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
