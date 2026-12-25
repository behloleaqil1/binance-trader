"""Research script (NOT production code): NR (Narrow-Range) Inside-Bar
Volatility-Contraction Breakout, the 55th mechanically distinct strategy
family tested.

Per DISTILLED LEARNINGS after Run 166: 54 strategy families are closed,
including every prior "reference level" construction's selection rule --
Donchian (rolling-window MAX/MIN, an AGGREGATE across every bar in the
window, recomputed every bar), Williams Fractal (Run 152: a SPARSE,
event-confirmed centered-window local extremum, known only n bars LATER --
a fixed, non-zero confirmation lag), Pivot Points/ORB (calendar-period
anchors), Renko (price-displacement grid, time axis discarded), Zigzag
(percentage-retracement-confirmed pivot on the raw time axis), and
Fibonacci Retracement Bounce (Run 166: a fixed-ratio INTERIOR point
computed between two already-confirmed swing points).

NR Inside-Bar Breakout is mechanically distinct from every one of those:
the reference level is not an aggregate across a window (Donchian), not a
multi-bar interior fraction (Fibonacci), not anchored to a fixed
display-independent grid (Renko) or a calendar boundary (Pivot/ORB), and
critically it carries ZERO confirmation lag, unlike Williams Fractal's
fixed n-bar lag -- a bar's own range (high-low) is known the INSTANT it
closes, so a bar can be identified as a "narrow range" (NR) bar and its
H/L promoted to the standing reference level in the very same bar, with
no need to wait for future bars to confirm anything. The selection rule
itself is also new: pick the single bar, among the trailing `lookback`
bars (including itself), whose OWN RANGE is the SMALLEST -- a RANKING by a
derived per-bar dispersion statistic (range), not a raw price extremum
(Donchian's high/low) and not a candle-shape comparison against the
single immediately-prior bar (Engulfing, Run 150; the two-bar
"inside bar" special case lookback=2 is nested inside this family as a
degenerate case, but the general NR(lookback) rule generalizes it to
picking the single tightest bar among more than two).

Entry/exit mechanic (long-only breakout, deliberately mirroring Donchian's
and Williams Fractal's framing for direct comparability): BUY when close
crosses up through the most recently confirmed NR bar's HIGH. Exit (SELL)
when close crosses down through that same bar's LOW. The standing
reference level is re-armed the instant a new, more recent NR bar forms
(zero lag), and otherwise holds the last confirmed NR bar's H/L (a step
function, like Fractal's, but with no latency between occurrence and
confirmation). Exchange-side 2%/4% SL/TP unchanged throughout -- never
loosened.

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
from app.config import Settings
from app.db import database

SYMBOLS = ["BTC", "ETH", "SOL", "BNB", "XRP", "LINK", "DOGE", "ADA"]
FEE_BPS = 7.5
SLIP_BPS = 4.0
EQUITY = 10_000.0

TRAIN_START, TRAIN_END = "2026-07-28", "2026-10-26"   # 150d-60d ago (today=2026-12-25)
TEST_START, TEST_END = "2026-10-26", "2026-12-25"     # 60d-0d ago (today's anchor)


def compute_nr_levels(df: pd.DataFrame, lookback: int) -> pd.DataFrame:
    """Causal, zero-lag narrow-range reference levels. Bar j is an NR bar
    iff its own (high-low) range is the strict minimum of the trailing
    `lookback`-bar window ending at and including j -- knowable the
    instant bar j closes (no future bars needed, unlike Williams
    Fractal's centered-window confirmation). The confirmed level is
    forward-filled as the standing resistance/support reference until the
    next NR bar re-arms it."""
    out = df.copy()
    rng = out["high"] - out["low"]
    roll_min_rng = rng.rolling(lookback, min_periods=lookback).min()
    is_nr = rng == roll_min_rng
    raw_high = out["high"].where(is_nr)
    raw_low = out["low"].where(is_nr)
    out["nr_res"] = raw_high.ffill()
    out["nr_sup"] = raw_low.ffill()
    return out


class NarrowRangeBreakoutStrategy(Strategy):
    """NR(lookback) inside-bar breakout, long-only. BUY on a close
    crossing up through the most recent confirmed narrow-range bar's
    high; exit on a close crossing down through that bar's low."""
    id = "nr_inside_bar_breakout"
    name = "NR Inside-Bar Breakout"
    description = ("BUY on close crossing above the high of the most "
                    "recent narrow-range (volatility-contraction) bar; "
                    "exit on close crossing below that bar's low. "
                    "Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("lookback", "NR lookback window (bars)", "number", 7),
        ]

    def required_history(self) -> int:
        return max(10, 3 * int(self.params.get("lookback", 7)))

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        return compute_nr_levels(df, int(self.params["lookback"]))

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        prev_close = float(prev["close"])
        res, sup = row["nr_res"], row["nr_sup"]
        prev_res, prev_sup = prev["nr_res"], prev["nr_sup"]

        if pd.isna(res) or pd.isna(sup) or pd.isna(prev_res) or pd.isna(prev_sup):
            return self.hold(symbol, "NR levels warming up", price=close)

        state = f"close={close:.6g} prev_close={prev_close:.6g} res={res:.6g} sup={sup:.6g}"

        if position is None:
            if prev_close <= prev_res and close > res:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"NR-bar resistance breakout buy signal. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if prev_close >= prev_sup and close < sup:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"NR-bar support breakdown exit signal. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = NarrowRangeBreakoutStrategy(params)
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
    # fast-whipsaw-adjacent entry (precedent: many prior families).
    # Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    configs = [(tf, lb) for tf in ["15m", "1h", "4h"] for lb in [4, 7, 10]]
    buffer_days_by_tf = {"15m": 10, "1h": 30, "4h": 90}

    cache = {}
    for tf, lb in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            buffer_days = buffer_days_by_tf[tf]
            cache[tf] = {
                "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
                "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
            }
        train_dfs, test_dfs = cache[tf]["train"], cache[tf]["test"]

        params = {"timeframe": tf, "lookback": lb}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} lookback={lb}"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/nr_inside_bar_breakout_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
