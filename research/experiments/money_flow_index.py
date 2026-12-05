"""Research script (NOT production code): Money Flow Index (MFI) band-cross,
the 23rd mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 132: 22 strategy families are closed
(trend_momentum, mean_reversion, grid, Donchian breakout, Supertrend,
Capitulation Wick Reversal, BB-width squeeze breakout, Price-vs-RSI
divergence, Ichimoku Cloud, VWAP Band Reversion, Keltner Channel Breakout,
Stochastic RSI Crossover, Parabolic SAR Stop-and-Reverse, OBV Trend
Confirmation, Chaikin Money Flow, Heikin-Ashi Trend Flip, CCI Band Cross,
Awesome Oscillator, Aroon Indicator, Linear Regression Channel, KAMA Trend
Cross, Vortex Indicator Crossover). MFI is mechanically distinct from all
of them:
  - vs RSI (mean_reversion's oscillator) and Stochastic RSI: both are
    bounded [0,100] via the same "100 - 100/(1+ratio)" RS-style formula,
    but RSI's ratio is avg-up-price-change / avg-down-price-change --
    pure price, no volume anywhere. MFI's ratio is avg-up-MONEY-FLOW /
    avg-down-MONEY-FLOW, where money flow = typical_price * volume for
    each bar. This is the first family to apply the RSI smoothing *formula*
    itself to a volume-weighted input rather than a raw price input.
  - vs OBV (cumulative running total, direction-only, no price magnitude
    in the flow value beyond sign) and Chaikin Money Flow (close-location-
    value weighted by volume, summed over a window, bounded [-1,1] by
    construction): MFI sums a periodic typical-price*volume flow bucketed
    by the SIGN of the typical-price change bar-over-bar, then runs that
    through the RSI ratio -- a different bucketing rule (price-direction
    sign, not close-location-within-bar) and a different normalization
    (RSI ratio, not a direct volume-weighted sum).
  - vs CCI (typical price vs its own SMA, deviation normalized by mean
    absolute deviation, no volume term at all): MFI's typical price never
    gets compared to its own moving average; it only ever gets bucketed by
    its own bar-over-bar sign and weighted by volume.

Entry: MFI crosses back above the oversold threshold from below (money
flow exhaustion to the downside resolving) -- BUY. Exit: MFI crosses back
below the overbought threshold from above (money flow exhaustion to the
upside, reversal taken) -- SELL. Long-only (engine has no shorting for this
registry strategy). Exchange-side 2%/4% SL/TP unchanged throughout -- never
loosened.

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

TRAIN_START, TRAIN_END = "2026-07-08", "2026-10-06"   # 150d-60d ago (today=2026-12-05)
TEST_START, TEST_END = "2026-10-06", "2026-12-05"     # 60d-0d ago (today's anchor)


class MoneyFlowIndexStrategy(Strategy):
    """Money Flow Index band-cross-back (volume-weighted RSI-style oscillator).
    typical_price = (H+L+C)/3. raw_flow = typical_price * volume. Each bar's
    flow is bucketed as positive (typical_price rose vs prior bar) or
    negative (fell); money_ratio = sum(pos_flow, period) / sum(neg_flow,
    period); MFI = 100 - 100/(1+money_ratio). BUY when MFI crosses back
    ABOVE the oversold threshold from below (downside exhaustion resolving).
    SELL when MFI crosses back BELOW the overbought threshold from above
    (upside exhaustion, reversal taken), i.e. the same long-only
    dip-buy-then-exit-on-bounce-back-down framing used by CCI band-cross.
    All computed causally left-to-right (no lookahead: decide() at bar i
    only ever reads columns already populated using data from bars <= i)."""
    id = "money_flow_index"
    name = "Money Flow Index Band Cross"
    description = ("Volume-weighted RSI-style oscillator (typical price * "
                    "volume, bucketed by price-direction sign, RSI ratio "
                    "formula). BUY when MFI re-crosses above the oversold "
                    "threshold from below, SELL when MFI re-crosses below "
                    "the overbought threshold from above, plus unchanged "
                    "exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "MFI lookback", "int", 14, min=2, max=100),
            ParamSpec("oversold", "Oversold threshold", "float", 20.0, min=5.0, max=45.0),
            ParamSpec("overbought", "Overbought threshold", "float", 80.0, min=55.0, max=95.0),
        ]

    def required_history(self) -> int:
        return self.params["period"] + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        p = self.params
        out = df.copy()
        period = p["period"]
        tp = (out["high"] + out["low"] + out["close"]) / 3.0
        raw_flow = tp * out["volume"]
        tp_delta = tp.diff()
        pos_flow = raw_flow.where(tp_delta > 0, 0.0)
        neg_flow = raw_flow.where(tp_delta < 0, 0.0)
        pos_sum = pos_flow.rolling(period, min_periods=period).sum()
        neg_sum = neg_flow.rolling(period, min_periods=period).sum()
        neg_sum_safe = neg_sum.replace(0.0, float("nan"))
        money_ratio = pos_sum / neg_sum_safe
        mfi = 100.0 - 100.0 / (1.0 + money_ratio)
        mfi = mfi.where(~(neg_sum == 0.0) | pos_sum.isna(), 100.0)
        out["mfi"] = mfi
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
               position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "not enough candles")
        p = self.params
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        mfi, prev_mfi = row["mfi"], prev["mfi"]
        if pd.isna(mfi) or pd.isna(prev_mfi):
            return self.hold(symbol, "mfi warming up", price=close)
        os_, ob_ = p["oversold"], p["overbought"]
        state = f"close={close:.6g} mfi={mfi:.4g}"

        bullish_recross = prev_mfi <= os_ and mfi > os_
        bearish_recross = prev_mfi >= ob_ and mfi < ob_

        if position is None:
            if bullish_recross:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"mfi re-crossed above {os_} from oversold. {state}", price=close)
            return self.hold(symbol, f"no entry cross. {state}", price=close)

        if bearish_recross:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"mfi re-crossed below {ob_} from overbought. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = MoneyFlowIndexStrategy(params)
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
            configs.append((tf, buffer_days, period, 20.0, 80.0))

    cache = {}
    for tf, buffer_days, period, oversold, overbought in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            cache[tf] = (train_dfs, test_dfs)
        train_dfs, test_dfs = cache[tf]

        params = {"timeframe": tf, "period": period, "oversold": oversold, "overbought": overbought}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk)
        label = f"{tf} mfi(period={period},os={oversold},ob={overbought})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/75664da6-ef59-5fe9-ad78-918f92ef3186/scratchpad/money_flow_index_results.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
