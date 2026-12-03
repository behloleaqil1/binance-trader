"""Research script (NOT production code): Aroon Indicator, the 19th
mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 127/128: 18 strategy families are closed
(trend_momentum, mean_reversion, grid, Donchian breakout, Supertrend,
Capitulation Wick Reversal, BB-width squeeze breakout, Price-vs-RSI
divergence, Ichimoku Cloud, VWAP Band Reversion, Keltner Channel Breakout,
Stochastic RSI Crossover, Parabolic SAR Stop-and-Reverse, OBV Trend
Confirmation, Chaikin Money Flow, Heikin-Ashi Trend Flip, CCI Band
Cross-back, Awesome Oscillator). Aroon (Tushar Chande) is mechanically
distinct from all of them:
  - Input: neither price MAGNITUDE (close/median/typical/4-way-OHLC/VWAP)
    nor VOLUME. Aroon reads only the ELAPSED TIME (bar count) since the
    most recent N-period high and the most recent N-period low. No prior
    family in the programme is built on a time-since-extreme measure --
    every other oscillator/band/channel family (Bollinger, Keltner, CCI,
    Donchian, Supertrend, Stochastic RSI, Awesome Oscillator, OBV, CMF,
    Parabolic SAR) is a function of price or volume LEVEL/DISPERSION, not
    of elapsed bars since an extreme.
  - Construction: AroonUp = 100*(period - bars_since_highest_high)/period,
    AroonDown = 100*(period - bars_since_lowest_low)/period, both bounded
    [0,100] by construction (no stddev/ATR/MAD normalization needed -- the
    bound comes from the bar-counting arithmetic itself, distinct from
    every other bounded oscillator in the programme which bounds via
    division by a dispersion statistic).
  - Donchian breakout (closed, Run 15ish) also uses N-period
    high/low, but reads the LEVEL of the channel edge for a breakout
    signal; Aroon instead reads HOW RECENTLY each edge was set, a
    different read of the same rolling-high/low primitive.
  - Two mechanically distinct entry framings swept here: a crossover mode
    (AroonUp crosses above AroonDown -- a new-high-more-recent-than-new-low
    regime change) vs a threshold mode (AroonUp>=70 and AroonDown<=30 --
    both lines confirming a persistent strong-trend state, not just a
    momentary cross). Exit (both modes): AroonDown crosses above AroonUp
    (trend-recency flips the other way).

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

TRAIN_START, TRAIN_END = "2026-07-06", "2026-10-04"   # 150d-60d ago (today=2026-12-03)
TEST_START, TEST_END = "2026-10-04", "2026-12-03"     # 60d-0d ago (today's anchor)

TREND_SMA = 50


class AroonStrategy(Strategy):
    """Aroon: AroonUp=100*(period-bars_since_HH)/period, AroonDown likewise
    for the lowest low. mode="crossover": BUY when AroonUp crosses above
    AroonDown; mode="threshold": BUY when AroonUp>=70 and AroonDown<=30.
    Exit (both modes): AroonDown crosses above AroonUp. Optional
    use_trend_filter requires close > 50-bar SMA to allow a BUY. All
    computed causally left-to-right (no lookahead: decide() at bar i only
    ever reads columns already populated using data from bars <= i)."""
    id = "aroon_indicator"
    name = "Aroon Indicator"
    description = ("Time-since-N-period-extreme oscillator. crossover mode: "
                    "BUY when AroonUp crosses above AroonDown. threshold "
                    "mode: BUY when AroonUp>=70 and AroonDown<=30. Exit: "
                    "AroonDown crosses above AroonUp. Unchanged exchange-"
                    "side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "Aroon lookback period", "int", 25, min=5, max=50),
            ParamSpec("mode", "Entry mode", "select", "crossover",
                      choices=["crossover", "threshold"]),
            ParamSpec("use_trend_filter", "Require close>SMA50 for BUY", "bool", False),
        ]

    def required_history(self) -> int:
        return int(self.params["period"]) + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        period = int(self.params["period"])
        high, low = out["high"], out["low"]
        # bars since the highest high / lowest low within the trailing window
        # (inclusive of the current bar), via rolling apply over the index offset.
        bars_since_hh = high.rolling(period + 1, min_periods=period + 1).apply(
            lambda w: period - w.argmax(), raw=True)
        bars_since_ll = low.rolling(period + 1, min_periods=period + 1).apply(
            lambda w: period - w.argmin(), raw=True)
        out["aroon_up"] = 100.0 * (period - bars_since_hh) / period
        out["aroon_down"] = 100.0 * (period - bars_since_ll) / period
        if self.params["use_trend_filter"]:
            out["trend_sma"] = out["close"].rolling(TREND_SMA, min_periods=TREND_SMA).mean()
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
               position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "not enough candles")
        p = self.params
        row = df.iloc[i]
        close = float(row["close"])
        up, down = row["aroon_up"], row["aroon_down"]
        prev = df.iloc[i - 1]
        up_prev, down_prev = prev["aroon_up"], prev["aroon_down"]
        if pd.isna(up) or pd.isna(down) or pd.isna(up_prev) or pd.isna(down_prev):
            return self.hold(symbol, "aroon warming up", price=close)

        state = f"close={close:.6g} up={up:.1f} down={down:.1f}"
        bearish_cross = down_prev <= up_prev and down > up

        if p["mode"] == "crossover":
            bullish_signal = up_prev <= down_prev and up > down
        else:
            bullish_signal = up >= 70.0 and down <= 30.0

        if p["use_trend_filter"]:
            trend_sma = row.get("trend_sma")
            if pd.isna(trend_sma) or close <= trend_sma:
                bullish_signal = False

        if position is None:
            if bullish_signal:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"aroon {p['mode']} buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if bearish_cross:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"aroon down crossed above up. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = AroonStrategy(params)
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
        for period in (14, 25):
            for mode in ("crossover", "threshold"):
                for use_trend_filter in (False, True):
                    configs.append((tf, buffer_days, period, mode, use_trend_filter))

    cache = {}
    for tf, buffer_days, period, mode, use_trend_filter in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            cache[tf] = (train_dfs, test_dfs)
        train_dfs, test_dfs = cache[tf]

        params = {"timeframe": tf, "period": period, "mode": mode,
                  "use_trend_filter": use_trend_filter}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk)
        label = f"{tf} aroon(period={period},mode={mode},trend_filter={use_trend_filter})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/351f3269-8417-5839-806f-c4219b3a5be7/scratchpad/aroon_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
