"""Research script (NOT production code): Ehlers Fisher Transform signal-line
crossover, the 24th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 133: 23 strategy families are closed
(trend_momentum, mean_reversion, grid, Donchian breakout, Supertrend,
Capitulation Wick Reversal, BB-width squeeze breakout, Price-vs-RSI
divergence, Ichimoku Cloud, VWAP Band Reversion, Keltner Channel Breakout,
Stochastic RSI Crossover, Parabolic SAR Stop-and-Reverse, OBV Trend
Confirmation, Chaikin Money Flow, Heikin-Ashi Trend Flip, CCI Band Cross,
Awesome Oscillator, Aroon Indicator, Linear Regression Channel, KAMA Trend
Cross, Vortex Indicator Crossover, Money Flow Index). The Fisher Transform
is mechanically distinct from all of them:
  - Every prior oscillator in this programme is either a ratio (RSI/MFI/
    Stochastic-RSI's bounded RS-style formula), a deviation normalized by
    a dispersion statistic (CCI by MAD, Bollinger/Keltner by stddev/ATR,
    Linear Regression Channel by OLS-residual stddev), a bar-count-since-
    extreme (Aroon), a cumulative directional sum (OBV, Vortex, Chaikin
    Money Flow, Awesome Oscillator), or a raw moving-average cross
    (KAMA, Heikin-Ashi, trend_momentum). None of them apply a nonlinear
    *transcendental* transform to the normalized price. The Fisher
    Transform first min-max-normalizes price into [-1, 1] over a
    lookback window (same normalization shape as a stochastic), but then
    passes that through the inverse hyperbolic tangent, fisher =
    0.5*ln((1+x)/(1-x)) -- a transform that is linear near zero but
    diverges sharply as price approaches either extreme of its own
    recent range, deliberately re-shaping the input's distribution to be
    approximately Gaussian with sharp, high-amplitude turning points
    (per Ehlers' stated design goal). This is the first family in the
    programme built around that specific nonlinearity.
  - Signal framing is also new: entry is a crossover of the Fisher line
    against its own 1-bar-lagged value (a "trigger" line), the same
    self-referential signal-line-cross framing MACD uses internally (fast
    EMA vs EMA-of-itself) but never yet tested standalone in this
    programme as the PRIMARY entry signal -- every prior crossover family
    here crossed two independently-constructed series (Vortex: +VI vs
    -VI; KAMA: KAMA vs raw close) or a fixed band (MFI/CCI/Stoch-RSI
    vs fixed thresholds), not an oscillator against its own lag.

Entry: Fisher crosses above its 1-bar-lagged trigger value from below --
BUY (momentum turning up). Exit: Fisher crosses below its trigger from
above -- SELL (momentum turning down). Long-only (engine has no shorting
for this registry strategy). Exchange-side 2%/4% SL/TP unchanged
throughout -- never loosened.

Standalone research strategy class here, NOT registered in
app/strategies/registry.py and NOT touching any production file -- only
promoted if it clears the anti-noise bar (OOS PF > 1.1 AND >= 30 OOS
trades) on a genuine held-out window, AND survives a 3rd-window check.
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

TRAIN_START, TRAIN_END = "2026-07-08", "2026-10-06"   # 150d-60d ago (today=2026-12-06)
TEST_START, TEST_END = "2026-10-06", "2026-12-06"     # 60d-0d ago (today's anchor)


class FisherTransformStrategy(Strategy):
    """Ehlers Fisher Transform, signal-line (1-bar-lag trigger) crossover.
    median = (high+low)/2. value = 0.33*2*((median - min(median,period)) /
    (max(median,period) - min(median,period)) - 0.5) + 0.67*prev_value,
    clamped to [-0.999, 0.999] to keep the transform finite. fisher =
    0.5*ln((1+value)/(1-value)) + 0.5*prev_fisher. trigger = fisher.shift(1).
    BUY when fisher crosses above trigger from below; SELL when fisher
    crosses below trigger from above. All computed causally left-to-right
    (no lookahead: decide() at bar i only ever reads columns already
    populated using data from bars <= i)."""
    id = "fisher_transform"
    name = "Fisher Transform Signal Cross"
    description = ("Ehlers Fisher Transform of min-max-normalized median "
                    "price (inverse hyperbolic tangent reshaping toward a "
                    "Gaussian distribution with sharp turning points). BUY "
                    "when the fisher line crosses above its own 1-bar-lag "
                    "trigger from below, SELL on the reverse cross, plus "
                    "unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "Normalization lookback", "int", 10, min=3, max=100),
        ]

    def required_history(self) -> int:
        return self.params["period"] + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        p = self.params
        out = df.copy()
        period = p["period"]
        median = (out["high"] + out["low"]) / 2.0
        roll_max = median.rolling(period, min_periods=period).max()
        roll_min = median.rolling(period, min_periods=period).min()
        rng = (roll_max - roll_min).replace(0.0, float("nan"))
        raw = 2.0 * ((median - roll_min) / rng - 0.5)

        n = len(out)
        value = np.full(n, np.nan)
        fisher = np.full(n, np.nan)
        raw_arr = raw.to_numpy()
        first_valid = period - 1
        prev_value = 0.0
        prev_fisher = 0.0
        for i in range(n):
            if i < first_valid or np.isnan(raw_arr[i]):
                continue
            v = 0.33 * raw_arr[i] + 0.67 * prev_value
            v = max(-0.999, min(0.999, v))
            f = 0.5 * np.log((1 + v) / (1 - v)) + 0.5 * prev_fisher
            value[i] = v
            fisher[i] = f
            prev_value = v
            prev_fisher = f

        out["fisher"] = fisher
        out["fisher_trigger"] = out["fisher"].shift(1)
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
               position: PositionView | None) -> Signal:
        if i < 2:
            return self.hold(symbol, "not enough candles")
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        fisher, trig = row["fisher"], row["fisher_trigger"]
        prev_fisher, prev_trig = prev["fisher"], prev["fisher_trigger"]
        if pd.isna(fisher) or pd.isna(trig) or pd.isna(prev_fisher) or pd.isna(prev_trig):
            return self.hold(symbol, "fisher warming up", price=close)
        state = f"close={close:.6g} fisher={fisher:.4g} trig={trig:.4g}"

        bullish_cross = prev_fisher <= prev_trig and fisher > trig
        bearish_cross = prev_fisher >= prev_trig and fisher < trig

        if position is None:
            if bullish_cross:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"fisher crossed above trigger. {state}", price=close)
            return self.hold(symbol, f"no entry cross. {state}", price=close)

        if bearish_cross:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"fisher crossed below trigger. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = FisherTransformStrategy(params)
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
        for period in (9, 14, 21):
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
        label = f"{tf} fisher(period={period})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/dc0bfff4-ef13-5cf4-88f6-dd68d0868354/scratchpad/fisher_transform_results.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
