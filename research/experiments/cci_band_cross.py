"""Research script (NOT production code): Commodity Channel Index (CCI)
band-cross, the 16th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 125: 16 strategy families are closed
(trend_momentum, mean_reversion, grid, Donchian breakout, Supertrend,
Capitulation Wick Reversal, BB-width squeeze breakout, Price-vs-RSI
divergence, Ichimoku Cloud, VWAP Band Reversion, Keltner Channel Breakout,
Stochastic RSI Crossover, Parabolic SAR Stop-and-Reverse, OBV Trend
Confirmation, Chaikin Money Flow, Heikin-Ashi Trend Flip). CCI is
mechanically distinct from all of them:
  - vs Bollinger/mean_reversion (stddev-normalized) and Keltner (ATR-
    normalized): CCI normalizes the typical price's deviation from its own
    SMA by the MEAN ABSOLUTE DEVIATION of typical price over the same
    window, times a fixed constant (0.015, chosen historically so ~70-80%
    of readings fall inside +-100). Mean absolute deviation is a different
    dispersion statistic from both standard deviation and ATR (ATR is
    range-based, stddev squares deviations) -- the first family to use it.
  - vs VWAP Band Reversion: VWAP bands weight price by volume; CCI's
    typical price (H+L+C)/3 and its band carry no volume term anywhere.
  - vs OBV/CMF (volume-pressure) and Stochastic RSI (RSI-of-RSI): CCI's
    lineage is pure price-geometry (typical price vs its own SMA), no
    volume, no RSI transform.
  - vs Donchian/Keltner/VWAP breakout-or-fade framing: CCI here is used as
    a MEAN-REVERSION band-fade (enter on CCI re-crossing back inside the
    extreme band from beyond it, i.e. a momentum exhaustion/reversal read),
    distinct from Keltner's fresh-breakout-continuation framing and from
    VWAP's reversion-to-the-mean-line framing (CCI never reverts to 0, it
    reverts to re-crossing the band boundary itself).

Entry: CCI crosses back below +threshold from above it (overbought
exhaustion, short-only would apply -- long-only engine instead treats a
cross back ABOVE -threshold from below as a dip-buy reversal signal) --
BUY. Exit: CCI crosses above +threshold again (back into overbought,
treated as a take-the-reversal-win exit) -- SELL. Long-only (engine has no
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


class CCIBandCrossStrategy(Strategy):
    """Commodity Channel Index band-cross-back (mean-reversion-from-extreme).
    typical_price = (H+L+C)/3. CCI = (TP - SMA(TP, period)) /
    (0.015 * mean_abs_dev(TP, period)). BUY when CCI crosses back ABOVE
    -threshold from below (oversold exhaustion resolving). SELL when CCI
    crosses back BELOW +threshold from above (overbought reversal taken),
    i.e. the long-only dip-buy-then-exit-on-bounce-back-down framing. All
    computed causally left-to-right (no lookahead: decide() at bar i only
    ever reads columns already populated using data from bars <= i)."""
    id = "cci_band_cross"
    name = "CCI Band Cross"
    description = ("Mean-absolute-deviation-normalized typical-price "
                    "oscillator. BUY when CCI re-crosses above -threshold "
                    "from an oversold extreme, SELL when CCI re-crosses "
                    "below +threshold from an overbought extreme, plus "
                    "unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "CCI lookback", "int", 20, min=2, max=100),
            ParamSpec("threshold", "Overbought/oversold threshold", "float", 100.0, min=50.0, max=200.0),
        ]

    def required_history(self) -> int:
        return self.params["period"] + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        p = self.params
        out = df.copy()
        tp = (out["high"] + out["low"] + out["close"]) / 3.0
        period = p["period"]
        sma_tp = tp.rolling(period, min_periods=period).mean()
        import numpy as np
        mad = tp.rolling(period, min_periods=period).apply(
            lambda x: np.mean(np.abs(x - x.mean())), raw=True
        )
        mad = mad.replace(0.0, float("nan"))
        out["cci"] = (tp - sma_tp) / (0.015 * mad)
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
               position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "not enough candles")
        p = self.params
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        cci, prev_cci = row["cci"], prev["cci"]
        if pd.isna(cci) or pd.isna(prev_cci):
            return self.hold(symbol, "cci warming up", price=close)
        th = p["threshold"]
        state = f"close={close:.6g} cci={cci:.4g}"

        bullish_recross = prev_cci <= -th and cci > -th
        bearish_recross = prev_cci >= th and cci < th

        if position is None:
            if bullish_recross:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"cci re-crossed above -{th} from oversold. {state}", price=close)
            return self.hold(symbol, f"no entry cross. {state}", price=close)

        if bearish_recross:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"cci re-crossed below +{th} from overbought. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = CCIBandCrossStrategy(params)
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
            for threshold in (100.0, 150.0):
                configs.append((tf, buffer_days, period, threshold))

    cache = {}
    for tf, buffer_days, period, threshold in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            cache[tf] = (train_dfs, test_dfs)
        train_dfs, test_dfs = cache[tf]

        params = {"timeframe": tf, "period": period, "threshold": threshold}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk)
        label = f"{tf} cci(period={period},threshold={threshold})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/5743404b-455c-5488-bcbb-6c07e795c086/scratchpad/cci_band_cross_results.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
