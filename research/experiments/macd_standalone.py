"""Research script (NOT production code): standalone MACD (12/26/9-style)
signal-line crossover, a new strategy family tested Run 160.

Why this is a genuinely new cell, not a rehash. `trend_momentum` (closed
since the earliest runs, best train PF ever 0.99@15m) already uses MACD,
but only as ONE vote inside a 3-indicator combo (EMA20/50 cross + RSI +
MACD all required together) -- the combo's failure never isolated whether
the MACD component ALONE, as its own standalone entry/exit signal, carries
edge; it could in principle be a good signal diluted by the other two
votes. This script isolates MACD as the SOLE signal for the first time:

    EMA_fast, EMA_slow (price, not a volume-derived series)
    MACD_line = EMA_fast - EMA_slow
    signal_line = EMA(MACD_line, signal_period)
    BUY  when MACD_line crosses up through signal_line
    SELL when MACD_line crosses down through signal_line (exit long)

Mechanically this is also distinct from the programme's other two
dual-EMA-spread-vs-own-signal-line constructions -- Chaikin Oscillator
(Run 154, EMA spread of the Accumulation/Distribution Line) and Klinger
Volume Oscillator (Run 157, EMA spread of a trend-reset volume
accumulator) -- both of which computed the EMA spread on a
VOLUME-DERIVED auxiliary series, never on raw price itself. MACD is the
one cell in that "EMA-spread-crossing-own-signal-line" family that reads
price directly; closing it closes the family.

Long-only (engine registry strategy has no shorting); exchange-side
2%/4% SL/TP unchanged throughout -- never loosened.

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

TRAIN_START, TRAIN_END = "2026-07-25", "2026-10-23"   # 150d-60d ago (today=2026-12-22)
TEST_START, TEST_END = "2026-10-23", "2026-12-22"     # 60d-0d ago (today's anchor)


def _ema(arr: np.ndarray, period: int) -> np.ndarray:
    s = pd.Series(arr)
    return s.ewm(span=period, adjust=False, min_periods=period).mean().values


def macd_lines(close: np.ndarray, fast: int, slow: int, signal: int):
    macd_line = _ema(close, fast) - _ema(close, slow)
    signal_line = _ema(macd_line, signal)
    return macd_line, signal_line


class MacdCrossStrategy(Strategy):
    """BUY when the raw-price MACD line crosses up through its own
    EMA-smoothed signal line. Exit (SELL) on the opposite cross.
    Long-only. No RSI/EMA-cross gate -- MACD is the sole signal."""
    id = "macd_standalone_cross"
    name = "MACD Standalone Signal-Line Cross"
    description = ("Classic EMA(fast)-EMA(slow) MACD line crossed against "
                    "its own EMA(signal) signal line, used as the SOLE "
                    "entry/exit signal (no RSI/trend-cross gate). "
                    "Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("fast", "Fast EMA period", "int", 12, min=3, max=50),
            ParamSpec("slow", "Slow EMA period", "int", 26, min=5, max=100),
            ParamSpec("signal", "Signal EMA period", "int", 9, min=2, max=40),
        ]

    def required_history(self) -> int:
        return int(self.params["slow"]) * 3 + int(self.params["signal"]) * 2 + 20

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        fast = int(self.params["fast"])
        slow = int(self.params["slow"])
        signal = int(self.params["signal"])
        c = out["close"].values.astype(float)
        macd_line, signal_line = macd_lines(c, fast, slow, signal)
        out["macd_line"] = macd_line
        out["macd_signal"] = signal_line
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        slow = int(self.params["slow"])
        signal = int(self.params["signal"])
        warmup = slow + signal + 2
        if i < warmup:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        m_now, s_now = row["macd_line"], row["macd_signal"]
        m_prev, s_prev = prev["macd_line"], prev["macd_signal"]
        if pd.isna(m_now) or pd.isna(s_now) or pd.isna(m_prev) or pd.isna(s_prev):
            return self.hold(symbol, "macd warming up", price=close)
        state = f"close={close:.6g} macd_prev={m_prev:.6g} sig_prev={s_prev:.6g} macd_now={m_now:.6g} sig_now={s_now:.6g}"

        crossed_up = m_prev <= s_prev and m_now > s_now
        crossed_down = m_prev >= s_prev and m_now < s_now

        if position is None:
            if crossed_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"MACD crossed up through signal line. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if crossed_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"MACD crossed down through signal line. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = MacdCrossStrategy(params)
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
    # entry (precedent: Run 134/136/143-154/157/159). Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    # 3 TF x 3 (fast,slow,signal) triples: classic (12,26,9), a faster
    # variant (5,13,5), and a slower variant (19,39,9) -- same
    # fast/classic/slow sweep shape used by prior families.
    triples = [(12, 26, 9), (5, 13, 5), (19, 39, 9)]
    configs = [(tf, triple) for tf in ["15m", "1h", "4h"] for triple in triples]
    buffer_days_by_tf = {"15m": 15, "1h": 45, "4h": 120}

    cache = {}
    for tf, (fast, slow, signal) in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            buffer_days = buffer_days_by_tf[tf]
            cache[tf] = {
                "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
                "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
            }
        train_dfs, test_dfs = cache[tf]["train"], cache[tf]["test"]

        params = {"timeframe": tf, "fast": fast, "slow": slow, "signal": signal}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} fast={fast}/slow={slow}/signal={signal}"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/macd_standalone_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
