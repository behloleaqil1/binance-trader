"""Research script (NOT production code): Awesome Oscillator (AO), the
18th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 126: 17 strategy families are closed
(trend_momentum, mean_reversion, grid, Donchian breakout, Supertrend,
Capitulation Wick Reversal, BB-width squeeze breakout, Price-vs-RSI
divergence, Ichimoku Cloud, VWAP Band Reversion, Keltner Channel Breakout,
Stochastic RSI Crossover, Parabolic SAR Stop-and-Reverse, OBV Trend
Confirmation, Chaikin Money Flow, Heikin-Ashi Trend Flip, CCI Band
Cross-back). Awesome Oscillator (Bill Williams) is mechanically distinct
from all of them:
  - Price input: AO is built on MEDIAN PRICE `(high+low)/2`. No other
    family in the programme uses this input -- trend_momentum/MACD-lineage
    and Heikin-Ashi use close (or a 4-way OHLC average for HA), CCI/VWAP use
    typical price `(H+L+C)/3`, Bollinger/mean_reversion/Keltner/Donchian use
    close or raw high/low directly.
  - Construction: AO = SMA(median_price, 5) - SMA(median_price, 34), a raw
    UNBOUNDED SUBTRACTION of two differently-lengthed SIMPLE moving averages
    of the same series, with no normalization/division by any dispersion
    statistic at all. This is distinct from every band/oscillator family
    that divides by stddev (Bollinger/mean_reversion), ATR (Keltner/
    Supertrend/Parabolic SAR), or mean absolute deviation (CCI) to get a
    bounded reading, and distinct from MACD (used only as a trend_momentum
    confirmation filter, never swept standalone) which uses EXPONENTIAL
    moving averages of CLOSE, not simple moving averages of median price.
  - No volume term anywhere (distinct from VWAP/OBV/CMF) and no RSI/
    stochastic transform in its lineage (distinct from Stochastic RSI/RSI
    divergence).
  - Two mechanically distinct entry framings swept here: a plain zero-line
    cross (histogram flips sign -- momentum direction change) vs a "twin
    peaks"/saucer continuation pattern (a dip-then-two-rises shape in the
    histogram while it stays on one side of zero -- a pullback-resumption
    read, structurally different from every prior family's single-condition
    cross/band-touch signal).

Entry (zero_cross=False i.e. saucer mode): BUY when AO > 0 and forms a
local dip-then-two-rises shape (AO[i] > AO[i-1] > AO[i-2] <= AO[i-3]).
Entry (zero_cross=True): BUY when AO crosses from <=0 to >0.
Exit (both modes): AO crosses back below 0. Optional use_trend_filter only
allows BUY when close > 50-bar SMA (mirrors the trend-filter axis already
used in OBV/Heikin-Ashi for direct comparability). Long-only (engine has no
shorting for this registry strategy). Exchange-side 2%/4% SL/TP unchanged
throughout -- never loosened.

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

TRAIN_START, TRAIN_END = "2026-07-05", "2026-10-03"   # 150d-60d ago (today=2026-12-02)
TEST_START, TEST_END = "2026-10-03", "2026-12-02"     # 60d-0d ago (today's anchor)

FAST, SLOW, TREND_SMA = 5, 34, 50


class AwesomeOscillatorStrategy(Strategy):
    """Awesome Oscillator: AO = SMA(median_price,5) - SMA(median_price,34),
    median_price=(high+low)/2. zero_cross=True: BUY on AO crossing above 0,
    SELL on AO crossing below 0. zero_cross=False: BUY on a "saucer" dip-
    then-two-rises shape in AO while AO>0, SELL on AO crossing below 0 (same
    exit both modes). Optional use_trend_filter requires close > 50-bar SMA
    to allow a BUY. All computed causally left-to-right (no lookahead:
    decide() at bar i only ever reads columns already populated using data
    from bars <= i)."""
    id = "awesome_oscillator"
    name = "Awesome Oscillator"
    description = ("Median-price SMA(5)-SMA(34) unbounded momentum "
                    "histogram. zero_cross mode: BUY/SELL on sign flip. "
                    "saucer mode: BUY on a dip-then-two-rises continuation "
                    "shape while AO>0. Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("zero_cross", "Use plain zero-cross (vs saucer)", "bool", True),
            ParamSpec("use_trend_filter", "Require close>SMA50 for BUY", "bool", False),
        ]

    def required_history(self) -> int:
        return SLOW + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        median_price = (out["high"] + out["low"]) / 2.0
        out["ao"] = (median_price.rolling(FAST, min_periods=FAST).mean()
                     - median_price.rolling(SLOW, min_periods=SLOW).mean())
        if self.params["use_trend_filter"]:
            out["trend_sma"] = out["close"].rolling(TREND_SMA, min_periods=TREND_SMA).mean()
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
               position: PositionView | None) -> Signal:
        if i < 3:
            return self.hold(symbol, "not enough candles")
        p = self.params
        row = df.iloc[i]
        close = float(row["close"])
        ao = row["ao"]
        if pd.isna(ao) or pd.isna(df.iloc[i - 3]["ao"]):
            return self.hold(symbol, "ao warming up", price=close)

        ao_prev1, ao_prev2, ao_prev3 = df.iloc[i - 1]["ao"], df.iloc[i - 2]["ao"], df.iloc[i - 3]["ao"]
        state = f"close={close:.6g} ao={ao:.6g}"

        bearish_cross = ao_prev1 >= 0 and ao < 0

        if p["zero_cross"]:
            bullish_signal = ao_prev1 <= 0 and ao > 0
        else:
            # saucer: dip then two rises, histogram currently positive
            bullish_signal = (ao > 0 and ao > ao_prev1 and ao_prev1 > ao_prev2
                               and ao_prev2 <= ao_prev3)

        if p["use_trend_filter"]:
            trend_sma = row.get("trend_sma")
            if pd.isna(trend_sma) or close <= trend_sma:
                bullish_signal = False

        if position is None:
            if bullish_signal:
                mode = "zero-cross" if p["zero_cross"] else "saucer"
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"ao {mode} buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if bearish_cross:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"ao crossed below 0. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = AwesomeOscillatorStrategy(params)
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
        for zero_cross in (True, False):
            for use_trend_filter in (False, True):
                configs.append((tf, buffer_days, zero_cross, use_trend_filter))

    cache = {}
    for tf, buffer_days, zero_cross, use_trend_filter in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            cache[tf] = (train_dfs, test_dfs)
        train_dfs, test_dfs = cache[tf]

        params = {"timeframe": tf, "zero_cross": zero_cross, "use_trend_filter": use_trend_filter}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk)
        label = f"{tf} ao(zero_cross={zero_cross},trend_filter={use_trend_filter})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/6e766c03-3261-540e-a75f-60408edd03e7/scratchpad/awesome_oscillator_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
