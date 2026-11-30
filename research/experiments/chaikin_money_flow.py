"""Research script (NOT production code): Chaikin Money Flow (CMF) zero-line
cross, the 15th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 122: 14 strategy families are closed
(trend_momentum, mean_reversion, grid, Donchian breakout, Supertrend,
Capitulation Wick Reversal, BB-width squeeze breakout, Price-vs-RSI
divergence, Ichimoku Cloud, VWAP Band Reversion, Keltner Channel Breakout,
Stochastic RSI Crossover, Parabolic SAR Stop-and-Reverse, OBV Trend
Confirmation). CMF is mechanically distinct from all of them:
  - vs OBV Trend Confirmation (Run 121): OBV accumulates
    `sign(close.diff()) * volume` -- a binary direction (up/down close only,
    ignoring HOW far within the bar's range price closed) times volume, with
    an unbounded cumulative running total requiring its own moving-average
    crossover to generate signals. CMF instead computes, per bar, the
    "Close Location Value" `((close-low)-(high-close))/(high-low)` -- a
    continuous value in [-1, 1] measuring WHERE in the bar's high-low range
    the close landed (buying vs selling pressure *within* the bar, not just
    its sign vs the prior close) -- multiplies by that bar's volume, and
    takes a BOUNDED rolling-window ratio (sum of money flow volume / sum of
    volume) that oscillates in [-1, 1] and mean-reverts around 0 by
    construction. No unbounded accumulation, no derived moving average
    needed -- the CMF line itself is the oscillator.
  - vs VWAP Band Reversion (Run 113): VWAP weights the actual PRICE LEVEL by
    volume (a volume-weighted average price compared to a deviation band).
    CMF never touches price level at all -- only the close's relative
    position inside its own bar's range -- so it carries no price-level
    information whatsoever, just a pressure/direction reading.
  - vs every oscillator family (Stochastic RSI, RSI divergence): those are
    built from RSI (price-change-derived). CMF has no RSI step; it is built
    directly from raw OHLCV geometry (location of close within the H-L
    range) weighted by volume -- a volume-and-intrabar-shape construction
    with no momentum/price-change transform in its lineage at all.
  - vs price/volatility-band families (Bollinger/Donchian/Keltner/Ichimoku):
    none of those touch volume; CMF is fundamentally a volume-pressure
    indicator, just like OBV, but computed from intrabar shape rather than
    inter-bar direction.

Entry: CMF crosses above 0 (net buying pressure over the window) -- BUY.
Exit: CMF crosses below 0 (net selling pressure) -- SELL. A threshold
variant (`use_band=True`) requires crossing above/below +-band instead of
0, to filter out marginal near-zero noise. Long-only (engine has no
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

TRAIN_START, TRAIN_END = "2026-07-03", "2026-10-01"   # 150d-60d ago (today=2026-11-30)
TEST_START, TEST_END = "2026-10-01", "2026-11-30"     # 60d-0d ago (today's anchor)


class ChaikinMoneyFlowStrategy(Strategy):
    """Chaikin Money Flow: per-bar money-flow-volume = CLV * volume, where
    CLV = ((close-low)-(high-close)) / (high-low), summed over `period` bars
    and divided by the period's total volume -> a bounded [-1,1] oscillator.
    BUY on CMF crossing above `band` (default 0 = plain zero-cross). SELL on
    CMF crossing below `-band`. All computed causally left-to-right (no
    lookahead: decide() at bar i only ever reads columns already populated
    using data from bars <= i)."""
    id = "chaikin_money_flow"
    name = "Chaikin Money Flow"
    description = ("Volume-weighted intrabar close-location oscillator. BUY "
                    "on CMF crossing above the buy band, SELL on CMF "
                    "crossing below the sell band, plus unchanged "
                    "exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "CMF lookback", "int", 20, min=2, max=100),
            ParamSpec("band", "Buy/sell band (0=zero-cross)", "float", 0.0, min=0.0, max=0.3),
        ]

    def required_history(self) -> int:
        return self.params["period"] + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        p = self.params
        out = df.copy()
        high, low, close, vol = out["high"], out["low"], out["close"], out["volume"]
        hl_range = (high - low).replace(0.0, float("nan"))
        clv = ((close - low) - (high - close)) / hl_range
        clv = clv.fillna(0.0)  # a zero-range bar (high==low) contributes no pressure
        mfv = clv * vol
        period = p["period"]
        mfv_sum = mfv.rolling(period, min_periods=period).sum()
        vol_sum = vol.rolling(period, min_periods=period).sum().replace(0.0, float("nan"))
        out["cmf"] = mfv_sum / vol_sum
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
               position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "not enough candles")
        p = self.params
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        cmf, prev_cmf = row["cmf"], prev["cmf"]
        if pd.isna(cmf) or pd.isna(prev_cmf):
            return self.hold(symbol, "cmf warming up", price=close)
        band = p["band"]
        state = f"close={close:.6g} cmf={cmf:.4g}"

        bullish_cross = prev_cmf <= band and cmf > band
        bearish_cross = prev_cmf >= -band and cmf < -band

        if position is None:
            if bullish_cross:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"cmf crossed above +{band}. {state}", price=close)
            return self.hold(symbol, f"no entry cross. {state}", price=close)

        if bearish_cross:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"cmf crossed below -{band}. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = ChaikinMoneyFlowStrategy(params)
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
        for period in (20, 50):
            for band in (0.0, 0.05):
                configs.append((tf, buffer_days, period, band))

    cache = {}
    for tf, buffer_days, period, band in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            cache[tf] = (train_dfs, test_dfs)
        train_dfs, test_dfs = cache[tf]

        params = {"timeframe": tf, "period": period, "band": band}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk)
        label = f"{tf} cmf(period={period},band={band})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/e694c507-eb80-5bf8-bddd-0020f256961c/scratchpad/chaikin_money_flow_results.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
