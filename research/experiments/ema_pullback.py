"""Research script (NOT production code): Trend-Filtered EMA Pullback
Bounce, the 59th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 170: every two-line-cross trend-following
family tried so far (trend_momentum, VWMA, HMA, KAMA, Vortex, DMI) enters on
the CROSSOVER EVENT between a fast and slow line; every breakout family
(Donchian, Keltner, NR Inside-Bar, Williams Fractal, Zigzag, Renko, ORB,
Pivot Points) enters when price clears a rolling or calendar-anchored
EXTREME; every mean-reversion family (BB, RSI-family, CCI, oscillators)
fades a deviation with NO separate trend-state gate. None of the 58 closed
families combines (a) a persistent, independently-defined TREND-STATE GATE
(close vs. a slow EMA) with (b) an entry trigger that requires price to
TOUCH DOWN TO and then BOUNCE BACK ABOVE a *different*, faster moving
average -- i.e. buying a shallow pullback *within* an already-established
uptrend, rather than trading the crossover of the two lines against each
other or a breakout past a channel extreme. This is the classic practitioner
"20/50 EMA pullback" setup (trend filter + dip-buy to a faster MA), never
isolated here as its own primary signal:

  trend_ema = EMA(close, trend_period)     # regime gate, e.g. 100
  fast_ema  = EMA(close, fast_period)       # bounce level, e.g. 10/21/34

  Regime: uptrend active while close > trend_ema (checked on the signal bar).
  Entry (long-only): previous close < previous fast_ema AND current close
    crosses back above current fast_ema, while uptrend regime holds on the
    current bar. (The fast EMA is touched/pierced from above, then
    recovered -- a bounce, not a crossover between fast and slow EMA, and
    not a breakout past a rolling extreme.)
  Exit: close crosses back below fast_ema (classic trail-the-fast-MA exit),
    or exchange-side 2%/4% SL/TP (unchanged, never loosened).

If price never pulls back below fast_ema during an uptrend, or the uptrend
ends, no trade fires -- distinct failure/trigger shape from every prior
family.

Standalone research strategy class here, NOT registered in
app/strategies/registry.py and NOT touching any production file -- only
promoted if it clears the anti-noise bar (OOS PF > 1.1 AND >= 30 OOS
trades) on a genuine held-out window, AND survives a 3rd-window check.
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
from app.strategies.indicators import ema
from app.config import Settings
from app.db import database

SYMBOLS = ["BTC", "ETH", "SOL", "BNB", "XRP", "LINK", "DOGE", "ADA"]
FEE_BPS = 7.5
SLIP_BPS = 4.0
EQUITY = 10_000.0

TRAIN_START, TRAIN_END = "2026-07-29", "2026-10-27"   # 150d-60d ago (today=2026-12-28)
TEST_START, TEST_END = "2026-10-27", "2026-12-28"     # 60d-0d ago (today's anchor)


def compute_emas(df: pd.DataFrame, fast_p: int, trend_p: int) -> pd.DataFrame:
    out = df.copy()
    out["fast_ema"] = ema(out["close"], fast_p)
    out["trend_ema"] = ema(out["close"], trend_p)
    return out


class EmaPullbackStrategy(Strategy):
    """Trend-filtered EMA pullback bounce, long-only. Regime gate: close
    above a slow trend EMA. Entry: close dips below the fast EMA then
    recovers back above it while the trend gate holds (a bounce, not a
    fast/slow crossover). Exit: close crosses back below the fast EMA."""
    id = "ema_pullback"
    name = "Trend-Filtered EMA Pullback Bounce"
    description = ("While close > trend EMA (uptrend gate), BUY when close "
                    "dips below the fast EMA then recovers back above it "
                    "(a pullback bounce). Exit on close crossing back below "
                    "the fast EMA. Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("fast_period", "Fast EMA (bounce level)", "number", 21),
            ParamSpec("trend_period", "Trend EMA (regime gate)", "number", 100),
        ]

    def required_history(self) -> int:
        return int(self.params.get("trend_period", 100)) + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        return compute_emas(df, fast_p=int(self.params["fast_period"]),
                             trend_p=int(self.params["trend_period"]))

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        fast_ema = row["fast_ema"]
        trend_ema = row["trend_ema"]
        prev_close = float(prev["close"])
        prev_fast_ema = prev["fast_ema"]

        if pd.isna(fast_ema) or pd.isna(trend_ema) or pd.isna(prev_fast_ema):
            return self.hold(symbol, "warming up", price=close)

        state = (f"close={close:.6g} fast_ema={fast_ema:.6g} "
                 f"trend_ema={trend_ema:.6g}")

        if position is None:
            in_uptrend = close > trend_ema
            bounced = prev_close < prev_fast_ema and close > fast_ema
            if in_uptrend and bounced:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"pullback bounce off fast EMA in uptrend. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if close < fast_ema:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"close broke back below fast EMA. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = EmaPullbackStrategy(params)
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
    # Diagnostic only: disable the adaptive-sizing/probation lock to see
    # underlying signal quality in case the production lock starves this
    # entry (precedent: many prior families). Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    # fast_period swept x3 (10/21/34, common practitioner values), trend_period
    # fixed at 100 (classic slow regime filter), across 3 TFs = 9 configs.
    configs = [(tf, fp) for tf in ["15m", "1h", "4h"] for fp in [10, 21, 34]]
    buffer_days_by_tf = {"15m": 10, "1h": 30, "4h": 120}

    cache = {}
    for tf, fast_period in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            buffer_days = buffer_days_by_tf[tf]
            cache[tf] = {
                "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
                "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
            }
        train_dfs, test_dfs = cache[tf]["train"], cache[tf]["test"]

        params = {"timeframe": tf, "fast_period": fast_period, "trend_period": 100}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} fast_period={fast_period} trend_period=100"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/ema_pullback_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
