"""Research script (NOT production code): Klinger Volume Oscillator (KVO)
signal-line cross, a new volume construction tested after Run 156 closed
the VWMA-weighting cell.

Per DISTILLED LEARNINGS after Run 156, every volume construction tried so
far folds volume into a signal via one of: direction-only cumulative sum
(OBV), close-location-value ratio-of-sums (CMF/MFI), direct multiplication
by the raw unbounded price delta (Force Index), a divisive density term
(EMV), a volume-down-only CONDITIONAL-UPDATE cumulative index (NVI), an
unconditional percent-return-scaled cumulative index (VPT), a
close-location-value-weighted cumulative index read via a dual-EMA MACD-
style spread (Chaikin Oscillator/ADL), or volume used as the WEIGHT inside
a moving average (VWMA). None of those give the cumulative accumulator its
own internal STATE MACHINE that resets based on trend-direction flips --
every prior cumulative volume index (OBV/NVI/VPT/ADL) updates every bar
unconditionally (OBV/VPT/ADL) or via a simple binary volume-direction gate
(NVI) with no reset mechanic at all.

Klinger's Volume Force (VF) construction is mechanically distinct: it
carries a secondary accumulator `cm` (cumulative measurement of bar range)
that keeps summing while the bar-to-bar trend direction (sign of
(H+L+C)/3 change) persists, and RESETS to `dm[i-1] + dm[i]` the instant
the trend flips -- a stateful, trend-conditioned reset mechanic closer in
spirit to Parabolic SAR's (Run 120) stateful acceleration memory than to
any prior volume index. `dm/cm` is then used as a scaling ratio (not a
ratio-of-sums like CMF/MFI, and not a density divisor like EMV) applied
multiplicatively to raw volume and signed by trend:

    hlc3[i]  = (high[i]+low[i]+close[i]) / 3
    trend[i] = +1 if hlc3[i] > hlc3[i-1] else -1      (trend[0] = +1)
    dm[i]    = high[i] - low[i]
    cm[i]    = cm[i-1] + dm[i]        if trend[i] == trend[i-1]
             = dm[i-1] + dm[i]        otherwise (trend flip -- reset)
    VF[i]    = volume[i] * abs(2*(dm[i]/cm[i]) - 1) * trend[i] * 100
    KVO       = EMA(VF, fast) - EMA(VF, slow)
    Signal    = EMA(KVO, signal_period)

Entry/exit (classic oscillator signal-line cross, long-only -- engine has
no shorting for this registry strategy): BUY when KVO crosses up through
its own Signal line, exit (SELL) when KVO crosses back down through
Signal. Exchange-side 2%/4% SL/TP unchanged throughout -- never loosened.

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

TRAIN_START, TRAIN_END = "2026-07-19", "2026-10-18"   # 150d-60d ago (today=2026-12-17)
TEST_START, TEST_END = "2026-10-18", "2026-12-17"     # 60d-0d ago (today's anchor)


def _ema(arr: np.ndarray, period: int) -> np.ndarray:
    alpha = 2.0 / (period + 1.0)
    out = np.full(len(arr), np.nan)
    if len(arr) == 0:
        return out
    out[0] = arr[0]
    for i in range(1, len(arr)):
        out[i] = alpha * arr[i] + (1 - alpha) * out[i - 1]
    return out


def klinger_vf(high: np.ndarray, low: np.ndarray, close: np.ndarray,
               volume: np.ndarray) -> np.ndarray:
    n = len(close)
    hlc3 = (high + low + close) / 3.0
    dm = high - low
    trend = np.ones(n)
    cm = np.zeros(n)
    vf = np.zeros(n)
    cm[0] = dm[0] if dm[0] > 1e-12 else 1e-12
    for i in range(1, n):
        trend[i] = 1.0 if hlc3[i] > hlc3[i - 1] else -1.0
        if trend[i] == trend[i - 1]:
            cm[i] = cm[i - 1] + dm[i]
        else:
            cm[i] = dm[i - 1] + dm[i]
        if cm[i] < 1e-12:
            cm[i] = 1e-12
        vf[i] = volume[i] * abs(2.0 * (dm[i] / cm[i]) - 1.0) * trend[i] * 100.0
    return vf


class KlingerVolumeOscillatorStrategy(Strategy):
    """BUY when KVO (fast EMA - slow EMA of Volume Force) crosses up
    through its own EMA signal line. Exit (SELL) on the opposite cross.
    Long-only."""
    id = "klinger_vo_cross"
    name = "Klinger Volume Oscillator Signal-Line Cross"
    description = ("Trend-conditioned cumulative volume-force oscillator "
                    "(dual-EMA spread of a trend-reset volume accumulator) "
                    "crossed against its own EMA signal line. Unchanged "
                    "exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("fast", "Fast EMA period (bars)", "int", 34, min=5, max=100),
            ParamSpec("slow", "Slow EMA period (bars)", "int", 55, min=10, max=200),
            ParamSpec("signal_period", "Signal EMA period (bars)", "int", 13, min=3, max=60),
        ]

    def required_history(self) -> int:
        return int(self.params["slow"]) * 3 + 50

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        fast = int(self.params["fast"])
        slow = int(self.params["slow"])
        sig = int(self.params["signal_period"])
        high = out["high"].values.astype(float)
        low = out["low"].values.astype(float)
        close = out["close"].values.astype(float)
        vol = out["volume"].values.astype(float)
        vf = klinger_vf(high, low, close, vol)
        kvo = _ema(vf, fast) - _ema(vf, slow)
        signal = _ema(kvo, sig)
        out["kvo"] = kvo
        out["kvo_signal"] = signal
        return out

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
                position: PositionView | None) -> Signal:
        warmup = int(self.params["slow"]) * 2
        if i < max(1, warmup):
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        row = df.iloc[i]
        prev = df.iloc[i - 1]
        close = float(row["close"])
        k_now, s_now = row["kvo"], row["kvo_signal"]
        k_prev, s_prev = prev["kvo"], prev["kvo_signal"]
        if pd.isna(k_now) or pd.isna(s_now) or pd.isna(k_prev) or pd.isna(s_prev):
            return self.hold(symbol, "kvo warming up", price=close)
        state = f"close={close:.6g} kvo_prev={k_prev:.6g} sig_prev={s_prev:.6g} kvo_now={k_now:.6g} sig_now={s_now:.6g}"

        crossed_up = k_prev <= s_prev and k_now > s_now
        crossed_down = k_prev >= s_prev and k_now < s_now

        if position is None:
            if crossed_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"KVO crossed up through signal line. {state}", price=close)
            return self.hold(symbol, f"no entry signal. {state}", price=close)

        if crossed_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"KVO crossed down through signal line. {state}", price=close)
        return self.hold(symbol, f"holding long. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in SYMBOLS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = KlingerVolumeOscillatorStrategy(params)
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
    # entry (precedent: Run 134/136/143-154). Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    # Classic (34,55,13), faster (21,34,8), slower (45,70,20) -- same 3x3
    # sweep shape (3 param triples x 3 timeframes) used by prior families.
    configs = [(tf, fast, slow, sig) for tf in ["15m", "1h", "4h"]
               for fast, slow, sig in [(34, 55, 13), (21, 34, 8), (45, 70, 20)]]
    buffer_days_by_tf = {"15m": 15, "1h": 45, "4h": 120}

    cache = {}
    for tf, fast, slow, sig in configs:
        if tf not in cache:
            print(f"\n=== fetching timeframe {tf} ===")
            buffer_days = buffer_days_by_tf[tf]
            cache[tf] = {
                "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
                "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
            }
        train_dfs, test_dfs = cache[tf]["train"], cache[tf]["test"]

        params = {"timeframe": tf, "fast": fast, "slow": slow, "signal_period": sig}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} fast={fast} slow={slow} sig={sig}"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/klinger_volume_oscillator_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
