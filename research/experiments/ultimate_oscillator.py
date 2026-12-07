"""Research script (NOT production code): Williams' Ultimate Oscillator (UO),
band-cross-back -- the 27th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 136: 26 strategy families are closed.
Ultimate Oscillator is mechanically distinct from all of them:
  - Every prior oscillator in this programme (RSI inside StochRSI, CCI,
    MFI, Fisher Transform) is built from a SINGLE lookback period applied
    to a single primitive series. Ultimate Oscillator is the first
    construction to compute the SAME bounded primitive -- buying pressure
    over true range, BP[i]/TR[i] summed -- at THREE different lookback
    periods (7, 14, 28 bars) and combine them into one series via a fixed
    4:2:1 weighted average. This is categorically different from Ichimoku
    (Run 112, multi-LINE confluence of structurally different lines: a
    cloud, two trend lines, a lagging plot) -- here it's the identical
    primitive sampled at multiple periods, blended into a single scalar.
  - BP[i] = close[i] - min(low[i], close[i-1])
    TR[i]  = max(high[i], close[i-1]) - min(low[i], close[i-1])
    Avg_p  = sum(BP, p) / sum(TR, p)   for p in {7, 14, 28}
    UO = 100 * (4*Avg_7 + 2*Avg_14 + 1*Avg_28) / 7
  - Entry framing matches the established CCI/StochRSI band-cross-back
    shape (Run 117/126) for direct comparability: BUY when UO re-crosses
    ABOVE 30 from an oversold extreme; SELL (exit) when UO re-crosses
    BELOW 70 from an overbought extreme. Long-only dip-buy-then-exit-on-
    bounce-back-down.
  - Swept THREE period triples at THREE timeframes (9 configs): classic
    Williams (7,14,28), a faster variant (4,8,16), and a slower variant
    (10,20,40) -- same 3x3 sweep shape as every prior single-family run
    in this programme (Force Index Run 136, TRIX Run 135, etc).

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

TRAIN_START, TRAIN_END = "2026-07-10", "2026-10-08"   # 150d-60d ago (today=2026-12-07)
TEST_START, TEST_END = "2026-10-08", "2026-12-07"     # 60d-0d ago (today's anchor)


def ultimate_oscillator(high: np.ndarray, low: np.ndarray, close: np.ndarray,
                         p1: int, p2: int, p3: int) -> np.ndarray:
    """Causal Ultimate Oscillator. NaN until index >= p3 (the longest period)."""
    n = len(close)
    bp = np.full(n, np.nan)
    tr = np.full(n, np.nan)
    for i in range(1, n):
        prev_close = close[i - 1]
        lo_min = min(low[i], prev_close)
        hi_max = max(high[i], prev_close)
        bp[i] = close[i] - lo_min
        tr[i] = hi_max - lo_min
    bp_s = pd.Series(bp)
    tr_s = pd.Series(tr)
    uo = np.full(n, np.nan)
    sums_bp = {p: bp_s.rolling(p, min_periods=p).sum() for p in (p1, p2, p3)}
    sums_tr = {p: tr_s.rolling(p, min_periods=p).sum().replace(0.0, np.nan) for p in (p1, p2, p3)}
    avg1 = (sums_bp[p1] / sums_tr[p1]).to_numpy()
    avg2 = (sums_bp[p2] / sums_tr[p2]).to_numpy()
    avg3 = (sums_bp[p3] / sums_tr[p3]).to_numpy()
    uo = 100.0 * (4.0 * avg1 + 2.0 * avg2 + 1.0 * avg3) / 7.0
    return uo


class UltimateOscillatorStrategy(Strategy):
    """BUY when Ultimate Oscillator re-crosses above 30 from an oversold
    extreme. SELL (exit) when it re-crosses below 70 from an overbought
    extreme. Causal, no lookahead."""
    id = "ultimate_oscillator_band_cross"
    name = "Ultimate Oscillator Band Cross"
    description = ("3-period (7/14/28) weighted-blend buying-pressure/"
                    "true-range oscillator. BUY when UO re-crosses above "
                    "30 from oversold, SELL when UO re-crosses below 70 "
                    "from overbought, plus unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("p1", "Fast period", "int", 7, min=2, max=20),
            ParamSpec("p2", "Medium period", "int", 14, min=4, max=40),
            ParamSpec("p3", "Slow period", "int", 28, min=8, max=80),
            ParamSpec("oversold", "Oversold threshold", "float", 30.0, min=10.0, max=45.0),
            ParamSpec("overbought", "Overbought threshold", "float", 70.0, min=55.0, max=90.0),
        ]

    def required_history(self) -> int:
        return int(self.params["p3"]) * 2 + 10

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        p = self.params
        out["uo"] = ultimate_oscillator(
            out["high"].values.astype(float),
            out["low"].values.astype(float),
            out["close"].values.astype(float),
            int(p["p1"]), int(p["p2"]), int(p["p3"]),
        )
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
               position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "not enough candles")
        p = self.params
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        uo, prev_uo = row["uo"], prev["uo"]
        if pd.isna(uo) or pd.isna(prev_uo):
            return self.hold(symbol, "uo warming up", price=close)
        os_th, ob_th = p["oversold"], p["overbought"]
        state = f"close={close:.6g} uo={uo:.3g}"

        bullish_recross = prev_uo <= os_th and uo > os_th
        bearish_recross = prev_uo >= ob_th and uo < ob_th

        if position is None:
            if bullish_recross:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"uo re-crossed above {os_th} from oversold. {state}", price=close)
            return self.hold(symbol, f"no entry cross. {state}", price=close)

        if bearish_recross:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"uo re-crossed below {ob_th} from overbought. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = UltimateOscillatorStrategy(params)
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
        for (p1, p2, p3) in ((7, 14, 28), (4, 8, 16), (10, 20, 40)):
            configs.append((tf, buffer_days, p1, p2, p3))

    cache = {}
    for tf, buffer_days, p1, p2, p3 in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            train_dfs = await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days)
            test_dfs = await fetch_all(TEST_START, TEST_END, tf, buffer_days)
            cache[tf] = (train_dfs, test_dfs)
        train_dfs, test_dfs = cache[tf]

        params = {"timeframe": tf, "p1": p1, "p2": p2, "p3": p3,
                  "oversold": 30.0, "overbought": 70.0}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk)
        label = f"{tf} uo(p={p1}/{p2}/{p3})"
        results.append({"label": label, "params": params, "train": train_m, "test": test_m})
        print(f"{label} | TRAIN pf={train_m['pf']} win%={train_m['win_pct']} "
              f"n={train_m['trades']} ret%={train_m['avg_ret_pct']} || "
              f"TEST pf={test_m['pf']} win%={test_m['win_pct']} "
              f"n={test_m['trades']} ret%={test_m['avg_ret_pct']}")

    out_path = "/tmp/claude-0/-home-user-binance-trader/1f98d357-8294-5396-be3d-03016c559a9e/scratchpad/ultimate_oscillator_results.json"
    import os
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
