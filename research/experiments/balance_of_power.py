"""Research script (NOT production code): Balance of Power (BOP) smoothed
zero-line crossover, a new strategy family tested after Run 158 (standing
self-correction check only, next actionable 2026-12-23 or later -- today's
run opens a 47th mechanically distinct family instead of re-running
self-correction early).

CORRECTION (caught before commit, left here for an honest record): this
family was initially framed as "the first to use the OPEN price" -- that
is wrong. Run 143 (Relative Vigor Index, archived in
research/archive/log-2026-12-10_run143.md.gz) already used OPEN, via
`num=FIR4(close-open)`, `den=FIR4(high-low)`, `RVI=SMA(num)/SMA(den)`. BOP
is still a mechanically distinct construction from RVI, just not on the
"uses open" axis: BOP computes the per-bar ratio (close-open)/(high-low)
FIRST and then applies a single SMA to that ratio (ratio-then-smooth);
RVI instead smooths the numerator and denominator SEPARATELY (with a
symmetric FIR4 filter) and only then divides the two smoothed series
(smooth-then-ratio) -- the same ratio-of-sums-vs-sum-then-ratio
distinction already drawn elsewhere in this programme (e.g. CMF vs MFI).
BOP also crosses its own ZERO line, whereas RVI crosses a derived
signal line (a second smoothing of RVI itself) -- a different entry
mechanic.

Balance of Power (BOP), a classic from Igor Livshin:

    BOP[i] = (close[i] - open[i]) / (high[i] - low[i])

-- then smooths with a simple moving average (classic period=14) to
reduce single-bar noise, and the entry signal is the smoothed series
crossing its own zero line:

    BOP_smoothed[i] = SMA(BOP, period)
    BUY  when BOP_smoothed crosses up through 0 (body-strength turns net
          bullish)
    SELL when BOP_smoothed crosses down through 0 (exit long)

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

TRAIN_START, TRAIN_END = "2026-07-24", "2026-10-22"   # 150d-60d ago (today=2026-12-21)
TEST_START, TEST_END = "2026-10-22", "2026-12-21"     # 60d-0d ago (today's anchor)


def _sma(arr: np.ndarray, period: int) -> np.ndarray:
    s = pd.Series(arr)
    return s.rolling(period, min_periods=period).mean().values


def balance_of_power(open_: np.ndarray, high: np.ndarray, low: np.ndarray,
                      close: np.ndarray) -> np.ndarray:
    rng = high - low
    rng = np.where(rng < 1e-12, 1e-12, rng)
    return (close - open_) / rng


class BalanceOfPowerStrategy(Strategy):
    """BUY when the SMA-smoothed Balance of Power (body spread / bar range)
    crosses up through zero. Exit (SELL) on the opposite cross. Long-only."""
    id = "bop_zero_cross"
    name = "Balance of Power Smoothed Zero-Line Cross"
    description = ("Open-to-close body spread normalized by bar range, "
                    "smoothed with an SMA and crossed against its own zero "
                    "line. Unchanged exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("period", "Smoothing SMA period (bars)", "int", 14, min=3, max=60),
        ]

    def required_history(self) -> int:
        return int(self.params["period"]) * 3 + 20

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        period = int(self.params["period"])
        o = out["open"].values.astype(float)
        h = out["high"].values.astype(float)
        l = out["low"].values.astype(float)
        c = out["close"].values.astype(float)
        bop = balance_of_power(o, h, l, c)
        out["bop_smoothed"] = _sma(bop, period)
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        period = int(self.params["period"])
        if i < max(1, period + 1):
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        b_now, b_prev = row["bop_smoothed"], prev["bop_smoothed"]
        if pd.isna(b_now) or pd.isna(b_prev):
            return self.hold(symbol, "bop warming up", price=close)
        state = f"close={close:.6g} bop_prev={b_prev:.6g} bop_now={b_now:.6g}"

        crossed_up = b_prev <= 0 and b_now > 0
        crossed_down = b_prev >= 0 and b_now < 0

        if position is None:
            if crossed_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"BOP crossed up through zero. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if crossed_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"BOP crossed down through zero. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = BalanceOfPowerStrategy(params)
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
    # entry (precedent: Run 134/136/143-154/157). Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    # 3 TF x 3 smoothing periods (fast/classic/slow), same 3x3 sweep shape
    # used by prior families.
    configs = [(tf, period) for tf in ["15m", "1h", "4h"] for period in [7, 14, 25]]
    buffer_days_by_tf = {"15m": 15, "1h": 45, "4h": 120}

    cache = {}
    for tf, period in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            buffer_days = buffer_days_by_tf[tf]
            cache[tf] = {
                "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
                "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
            }
        train_dfs, test_dfs = cache[tf]["train"], cache[tf]["test"]

        params = {"timeframe": tf, "period": period}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} period={period}"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/balance_of_power_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
