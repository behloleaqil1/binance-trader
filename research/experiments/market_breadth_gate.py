"""Research script (NOT production code): Cross-Sectional Market-Breadth
Regime Filter, the 61st mechanically distinct strategy family tested.

Per DISTILLED LEARNINGS after Run 172: three cross-symbol constructions are
closed -- momentum ROTATION (rank-and-buy-the-leader, Run 20/65), two-legged
PAIRS mean-reversion (long-the-laggard/short-the-leader on a price-ratio
spread, Run 20/66), and BTC LEAD-LAG momentum spillover (a single reference
asset's return regressed onto each altcoin with a lag, Run 155). All three
compare symbols PAIRWISE or RANK them against each other. None of them
computes a single AGGREGATE statistic across the whole universe and applies
it uniformly to every symbol's own, independent entry signal. This run tests
that missing cell: classic equity-market "breadth" (% of constituents above
their own moving average) adapted to the 8-symbol crypto universe --

  Breadth(t) = (# of the 8 symbols with close > EMA(close, breadth_period)
                at time t) / 8

applied as a shared, symbol-agnostic regime gate: every symbol's own RSI(14)
oversold-bounce entry (long-only mean reversion, same trigger reused from
mean_reversion/Connors RSI/MTF-RSI-gate) fires only while breadth >=
breadth_threshold (i.e. a MAJORITY-style confirmation that the broad market
is already trending up before buying a local dip), not while this symbol
alone looks "in an uptrend". This is mechanically distinct from the already-
closed per-symbol trend gates (trend_momentum/EMA-pullback/VWMA/HMA/KAMA/
Vortex/DMI/MTF-RSI-gate all read a trend line computed from ONLY that
symbol's own candles) and from BTC lead-lag (a single reference asset, not
an aggregate vote across the whole universe) and from rotation/pairs (which
compare symbols to EACH OTHER, not to a shared market-wide threshold).

Breadth is computed once per bar from all 8 symbols' own same-timeframe
EMA-vs-close reads (no cross-timeframe fetch, no lookahead: breadth at bar i
uses only data available as of close[i], same point-in-time every symbol's
own entry signal already uses).

Swept: timeframe in {1h, 4h} x breadth_period in {20, 50} x breadth_threshold
in {0.5, 0.625} = 8 configs (one fewer than the usual 9-config sweep since
this is a 2x2x2 cube rather than a 3-TF sweep -- 1h/4h chosen because 15m
breadth flips too fast across only 8 constituents to carry much regime
information, a precedent already seen in the Run 172 MTF-gate's 15m/1h cell).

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
BUFFER_DAYS = {"1h": 30, "4h": 120}


def build_breadth_df(raw: dict[str, pd.DataFrame], breadth_period: int) -> dict[str, pd.DataFrame]:
    """For each symbol, attach a `breadth` column = fraction of the 8 symbols
    (itself included) with close > EMA(close, breadth_period) at this bar's
    open_time, read only from data available as of that same bar (no lookahead:
    breadth[i] uses close[i] from every symbol's own already-printing candle,
    exactly the same point-in-time every symbol's own RSI entry already uses).
    All 8 symbols share the same candle grid (same exchange, same TF), so a
    straight outer-join on open_time is lookahead-safe."""
    uptrend = {}
    for sym, df in raw.items():
        d = df.sort_values("open_time").reset_index(drop=True)
        up = (d["close"] > ema(d["close"], breadth_period)).astype(float)
        uptrend[sym] = pd.Series(up.values, index=d["open_time"].values)
    panel = pd.DataFrame(uptrend)
    breadth = panel.mean(axis=1, skipna=True)
    out = {}
    for sym, df in raw.items():
        d = df.sort_values("open_time").reset_index(drop=True)
        d["breadth"] = d["open_time"].map(breadth)
        out[sym] = d
    return out


class MarketBreadthGateStrategy(Strategy):
    """RSI(14) oversold-bounce, long-only, gated by a cross-sectional
    market-breadth vote (fraction of the 8-symbol universe above its own
    EMA) rather than any per-symbol or single-reference-asset trend read."""
    id = "market_breadth_gate"
    name = "Cross-Sectional Market-Breadth Regime Filter"
    description = ("BUY when RSI(14) crosses back up through the oversold "
                    "floor while >= breadth_threshold of the 8-symbol "
                    "universe trades above its own EMA(breadth_period). "
                    "Exit on RSI crossing back above 50. Unchanged "
                    "exchange-side SL/TP.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [ParamSpec("oversold", "RSI oversold floor", "number", OVERSOLD),
                ParamSpec("breadth_threshold", "min market-breadth fraction", "number", 0.5)]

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
        breadth = row.get("breadth")

        if pd.isna(r) or pd.isna(prev_r) or breadth is None or pd.isna(breadth):
            return self.hold(symbol, "warming up", price=close)

        state = f"close={close:.6g} rsi={r:.3g} breadth={breadth:.3g}"

        if position is None:
            oversold = float(self.params.get("oversold", OVERSOLD))
            thresh = float(self.params.get("breadth_threshold", 0.5))
            crossed_up = prev_r < oversold and r >= oversold
            if crossed_up and breadth >= thresh:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"RSI oversold bounce + market breadth gate. {state}",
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


def eval_window(breadth_dfs: dict, start, end, params: dict, risk: RiskConfig):
    strategy = MarketBreadthGateStrategy(params)
    cfg = SimConfig(initial_equity=EQUITY, fee_bps=FEE_BPS, slippage_bps=SLIP_BPS)
    start_ms = int(pd.Timestamp(start, tz="UTC").timestamp() * 1000)
    end_ms = int(pd.Timestamp(end, tz="UTC").timestamp() * 1000)
    all_trades = []
    for sym, df in breadth_dfs.items():
        result = run_candle_backtest(strategy, risk, df, cfg, symbol=sym)
        window_trades = [t for t in result.trades if start_ms <= t["opened_at"] < end_ms]
        all_trades.extend(window_trades)

    wins = [t for t in all_trades if t["pnl"] > 0]
    losses = [t for t in all_trades if t["pnl"] <= 0]
    gross_win = sum(t["pnl"] for t in wins)
    gross_loss = -sum(t["pnl"] for t in losses)
    pf = gross_win / gross_loss if gross_loss > 1e-9 else (float("inf") if gross_win > 0 else 0.0)
    win_pct = len(wins) / len(all_trades) * 100 if all_trades else 0.0
    ret_usd = sum(t["pnl"] for t in all_trades)
    return {"pf": round(pf, 3) if pf != float("inf") else None, "win_pct": round(win_pct, 2),
            "trades": len(all_trades), "ret_usd": round(ret_usd, 4)}


async def main():
    settings = Settings()
    database.init_engine(settings)
    await database.create_all_and_seed(settings)
    risk_prod = RiskConfig()
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    configs = [(tf, bp, bt) for tf in ("1h", "4h") for bp in (20, 50) for bt in (0.5, 0.625)]
    raw_cache = {}

    for tf, breadth_period, breadth_threshold in configs:
        if tf not in raw_cache:
            print(f"\n=== fetching tf={tf} ===")
            raw_cache[tf] = {
                "train": await fetch_all(TRAIN_START, TRAIN_END, tf, BUFFER_DAYS[tf]),
                "test": await fetch_all(TEST_START, TEST_END, tf, BUFFER_DAYS[tf]),
            }
        raw = raw_cache[tf]
        train_b = build_breadth_df(raw["train"], breadth_period)
        test_b = build_breadth_df(raw["test"], breadth_period)

        params = {"oversold": OVERSOLD, "breadth_threshold": breadth_threshold}
        train_m = eval_window(train_b, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_b, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_b, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_b, TEST_START, TEST_END, params, risk_diag)
        label = f"tf={tf} breadth_period={breadth_period} breadth_threshold={breadth_threshold}"
        results.append({"label": label,
                         "params": {"timeframe": tf, "breadth_period": breadth_period,
                                    **params},
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG TRAIN pf={train_d['pf']} n={train_d['trades']} || "
              f"DIAG TEST pf={test_d['pf']} n={test_d['trades']}")

    out_path = "../research/experiments/market_breadth_gate_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
