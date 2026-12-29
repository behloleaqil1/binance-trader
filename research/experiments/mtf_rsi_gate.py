"""Research script (NOT production code): Multi-Timeframe Trend-Gated RSI
Mean-Reversion, the 60th mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 171: every trend-gated family tried so far
(trend_momentum's EMA20/50 vote, EMA Pullback's trend_ema=EMA(close,100),
VWMA/HMA/KAMA/Vortex/DMI's two-line cross) computes its regime filter from
the SAME single-resolution OHLCV series as the entry trigger -- one candle
stream in, one set of derived lines, all on one clock. `mean_reversion`
(BB+RSI, closed since Run 16) has a chronic train-clears/test-fails
"regime-luck" signature with NO separate trend gate at all. No family so
far has joined TWO INDEPENDENTLY FETCHED candle series at two DIFFERENT
resolutions -- i.e. an actual higher-timeframe regime read from real,
closed higher-TF candles (not a slower moving average computed on the same
bars the entry trades on). This is the classic practitioner "higher-
timeframe confirmation" technique, never isolated here as its own primary
construction:

  Entry TF (fast clock): RSI(14) oversold bounce, long-only mean reversion.
    BUY when prev RSI < oversold_level AND RSI >= oversold_level (crossing
    back up through the floor) while the higher-TF gate reads "uptrend".
    Exit on RSI crossing back above 50, or exchange-side 2%/4% SL/TP
    (unchanged, never loosened).
  Gate TF (slow clock, independently fetched): close > EMA(close,
    gate_trend_period) on the LAST FULLY CLOSED gate-TF candle as of the
    entry bar's open time -- joined via an as-of (backward) merge on
    open_time + gate-TF-interval, so the gate value used on any entry bar
    is always from a candle that has already finished printing (no
    lookahead across timeframes).

Three TF pairs swept (entry/gate): 15m/1h, 1h/4h, 4h/1d -- each pair one
"octave" apart, the natural practitioner ratio. gate_trend_period swept at
{20, 50, 100} per pair = 9 configs, same sweep shape as every prior family.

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
from app.backtest.data import fetch_klines, interval_ms
from app.backtest.simulator import SimConfig, run_candle_backtest
from app.core.types import PositionView, Signal, SignalAction
from app.risk.models import RiskConfig
from app.strategies.base import ParamSpec, Strategy
from app.strategies.indicators import ema, rsi
from app.config import Settings
from app.db import database

SYMBOLS = ["BTC", "ETH", "SOL", "BNB", "XRP", "LINK", "DOGE", "ADA"]
FEE_BPS = 7.5
SLIP_BPS = 4.0
EQUITY = 10_000.0

TRAIN_START, TRAIN_END = "2026-07-31", "2026-10-30"   # ~150d-60d ago (today=2026-12-29)
TEST_START, TEST_END = "2026-10-30", "2026-12-29"     # ~60d-0d ago

RSI_PERIOD = 14
OVERSOLD = 30.0
EXIT_RSI = 50.0


def _gate_df(gate_raw: pd.DataFrame, gate_tf: str, trend_period: int) -> pd.DataFrame:
    """Higher-TF regime series: close > EMA(trend_period) on each gate candle,
    exposed under an `avail_time` = open_time + gate interval so a merge_asof
    on the entry TF's open_time only ever sees a CLOSED gate candle."""
    g = gate_raw.copy()
    g["gate_ema"] = ema(g["close"], trend_period)
    g["gate_uptrend"] = g["close"] > g["gate_ema"]
    g["avail_time"] = g["open_time"] + interval_ms(gate_tf)
    return g[["avail_time", "gate_uptrend"]].dropna().sort_values("avail_time")


def build_mtf_df(entry_raw: pd.DataFrame, gate_raw: pd.DataFrame, gate_tf: str,
                  trend_period: int) -> pd.DataFrame:
    e = entry_raw.sort_values("open_time").reset_index(drop=True)
    g = _gate_df(gate_raw, gate_tf, trend_period)
    merged = pd.merge_asof(e, g, left_on="open_time", right_on="avail_time",
                            direction="backward")
    merged["gate_uptrend"] = merged["gate_uptrend"].fillna(False)
    merged = merged.drop(columns=["avail_time"])
    return merged


class MtfRsiGateStrategy(Strategy):
    """RSI(14) oversold-bounce, long-only, gated by an independently-fetched
    higher-timeframe EMA trend read (the higher-TF gate column is pre-merged
    into the df before compute_indicators runs)."""
    id = "mtf_rsi_gate"
    name = "Multi-Timeframe Trend-Gated RSI Mean-Reversion"
    description = ("BUY when RSI(14) crosses back up through the oversold "
                    "floor while a real, closed higher-timeframe candle's "
                    "close is above its own EMA (uptrend gate). Exit on RSI "
                    "crossing back above 50. Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [ParamSpec("oversold", "RSI oversold floor", "number", OVERSOLD)]

    def required_history(self) -> int:
        return RSI_PERIOD + 5

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        out["rsi"] = rsi(out["close"], RSI_PERIOD)
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        r = row["rsi"]
        prev_r = prev["rsi"]
        gate_up = bool(row["gate_uptrend"])

        if pd.isna(r) or pd.isna(prev_r):
            return self.hold(symbol, "warming up", price=close)

        state = f"close={close:.6g} rsi={r:.3g} gate_up={gate_up}"

        if position is None:
            oversold = float(self.params.get("oversold", OVERSOLD))
            crossed_up = prev_r < oversold and r >= oversold
            if crossed_up and gate_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"RSI oversold bounce + higher-TF uptrend gate. {state}",
                              price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if r >= EXIT_RSI:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"RSI back above {EXIT_RSI}. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(entry_dfs: dict, gate_dfs: dict, gate_tf: str, trend_period: int,
                 start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = MtfRsiGateStrategy(params)
    cfg = SimConfig(initial_equity=EQUITY, fee_bps=FEE_BPS, slippage_bps=SLIP_BPS)
    start_ms = int(pd.Timestamp(start, tz="UTC").timestamp() * 1000)
    end_ms = int(pd.Timestamp(end, tz="UTC").timestamp() * 1000)
    all_trades, rets = [], []
    sym_stats = {}
    for sym in entry_dfs:
        mdf = build_mtf_df(entry_dfs[sym], gate_dfs[sym], gate_tf, trend_period)
        result = run_candle_backtest(strategy, risk, mdf, cfg, symbol=sym)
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


# (entry_tf, gate_tf, entry_buffer_days, gate_buffer_days_per_100period)
PAIRS = [("15m", "1h", 10, 0.05), ("1h", "4h", 30, 0.2), ("4h", "1d", 120, 1.0)]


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
    configs = [(entry_tf, gate_tf, tp) for (entry_tf, gate_tf, _, _) in PAIRS
               for tp in [20, 50, 100]]
    cache = {}

    for entry_tf, gate_tf, trend_period in configs:
        pair_key = (entry_tf, gate_tf)
        if pair_key not in cache:
            entry_buf, gate_buf_per_100 = next(
                (eb, gb) for (etf, gtf, eb, gb) in PAIRS if (etf, gtf) == pair_key)
            gate_buf = max(30, int(100 * gate_buf_per_100 * 1.5))
            print(f"\n=== fetching entry={entry_tf} gate={gate_tf} ===")
            cache[pair_key] = {
                "entry_train": await fetch_all(TRAIN_START, TRAIN_END, entry_tf, entry_buf),
                "entry_test": await fetch_all(TEST_START, TEST_END, entry_tf, entry_buf),
                "gate_train": await fetch_all(TRAIN_START, TRAIN_END, gate_tf, gate_buf),
                "gate_test": await fetch_all(TEST_START, TEST_END, gate_tf, gate_buf),
            }
        c = cache[pair_key]

        params = {"oversold": OVERSOLD}
        train_m = eval_window(c["entry_train"], c["gate_train"], gate_tf, trend_period,
                               TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(c["entry_test"], c["gate_test"], gate_tf, trend_period,
                              TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(c["entry_train"], c["gate_train"], gate_tf, trend_period,
                               TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(c["entry_test"], c["gate_test"], gate_tf, trend_period,
                              TEST_START, TEST_END, params, risk_diag)
        label = f"entry={entry_tf} gate={gate_tf} trend_period={trend_period}"
        results.append({"label": label,
                         "params": {"entry_tf": entry_tf, "gate_tf": gate_tf,
                                    "trend_period": trend_period, **params},
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/mtf_rsi_gate_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
