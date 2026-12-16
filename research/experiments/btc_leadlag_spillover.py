"""Research script (NOT production code): BTC-lead-lag momentum spillover
into altcoins, a mechanically new cross-symbol construction (45th family
tested overall, 3rd cross-symbol construction).

Per DISTILLED LEARNINGS: the only 2 cross-symbol constructions tried so far
are (a) relative-strength rotation (Run 18-20) -- a symbol's OWN
cross-sectional rank among the 8-symbol universe at the SAME bar -- and
(b) pairs mean reversion (Run 20, +real shorting Run 66) -- the RATIO
between two symbols' own prices, faded via a z-score. Both constructions
still depend, at least partly, on the TRADED symbol's own price history
(rotation needs its own return to rank it; pairs needs its own leg of the
ratio). This script tests a third, mechanically distinct construction:
BUY/SELL an altcoin using a signal computed ENTIRELY from a *different*
symbol's (BTC's) own lagged return, with ZERO reference anywhere to the
traded altcoin's own price or volume history. This operationalizes the
common "BTC leads alts" market-structure belief: BTC's own K-bar momentum,
lagged into the alt by construction (BTC's return up to and including bar
i predicts the alt's behaviour starting at bar i, i.e. one full bar of
real lag given candle-close signal timing), either does or does not
propagate into tradeable alt momentum once fees are paid.

Mechanism: compute BTC's own lookback-period return at every bar
(btc_mom[i] = close_BTC[i]/close_BTC[i-lookback] - 1), merge this single
column into each of the 7 altcoins' own dataframe by timestamp (same
cross-symbol-merge technique as relative_strength_rotation.py's
with_universe_columns, see build() below), then trade each altcoin purely
off BTC's momentum crossing entry_thresh (BUY) / exit_thresh (SELL),
entry_thresh > exit_thresh giving hysteresis (same crossing+hysteresis
shape as rs_rotation's top_k/exit_k, applied to a continuous external
value instead of a discrete own-rank). BTC itself is never traded in this
sweep (it is the signal, not a tradeable leg) -- the universe traded is
the 7 alts only.

No lookahead: bar i's signal uses BTC closes up to and including bar i,
which is already known when decide() is called for the alt's row i -- same
convention as every existing strategy and as rs_rotation. Exchange-side
2%/4% SL/TP and every risk control unchanged throughout -- never loosened.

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

LEADER = "BTC"
ALTS = ["ETH", "SOL", "BNB", "XRP", "LINK", "DOGE", "ADA"]
FEE_BPS = 7.5
SLIP_BPS = 4.0
EQUITY = 10_000.0

TRAIN_START, TRAIN_END = "2026-07-18", "2026-10-17"   # 150d-60d ago (today=2026-12-16)
TEST_START, TEST_END = "2026-10-17", "2026-12-16"     # 60d-0d ago (today's anchor)


class BtcLeadLagSpilloverStrategy(Strategy):
    """BUY an altcoin when BTC's OWN lookback-period return crosses up
    through entry_thresh. SELL when BTC's return crosses back down through
    exit_thresh (exit_thresh < entry_thresh gives hysteresis). The traded
    symbol's own price/volume never enters the signal at all -- btc_mom
    column must already be merged onto df by the caller (see build())."""
    id = "btc_leadlag_spillover"
    name = "BTC Lead-Lag Momentum Spillover"
    description = ("Trade an altcoin purely off BTC's own lagged "
                    "lookback-period return crossing a threshold -- no "
                    "reference to the traded symbol's own price history.")

    @classmethod
    def param_specs(cls) -> list[ParamSpec]:
        return [
            ParamSpec("timeframe", "Timeframe", "select", "1h", choices=TIMEFRAMES),
            ParamSpec("lookback", "BTC momentum lookback (bars)", "int", 10, min=2, max=200),
            ParamSpec("entry_thresh", "BTC return entry threshold (pct)", "float", 2.0, min=0.1, max=20.0),
            ParamSpec("exit_thresh", "BTC return exit threshold (pct)", "float", 0.0, min=-20.0, max=20.0),
        ]

    def required_history(self) -> int:
        return int(self.params["lookback"]) + 5

    def compute_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        return df  # btc_mom already merged in by the caller

    def decide(self, symbol: str, df: pd.DataFrame, i: int,
               position: PositionView | None) -> Signal:
        if i < 1:
            return self.hold(symbol, "warming up", price=float(df.iloc[i]["close"]))
        p = self.params
        row, prev = df.iloc[i], df.iloc[i - 1]
        close = float(row["close"])
        mom_now, mom_prev = row.get("btc_mom"), prev.get("btc_mom")
        if pd.isna(mom_now) or pd.isna(mom_prev):
            return self.hold(symbol, "btc_mom warming up", price=close)
        entry_t, exit_t = p["entry_thresh"] / 100.0, p["exit_thresh"] / 100.0
        state = f"close={close:.6g} btc_mom_prev={mom_prev:.4%} btc_mom_now={mom_now:.4%}"

        crossed_up = mom_prev <= entry_t and mom_now > entry_t
        crossed_down = mom_prev >= exit_t and mom_now < exit_t

        if position is None:
            if crossed_up:
                return Signal(SignalAction.BUY, symbol, self.id,
                              f"BTC momentum crossed up through entry thresh. {state}", price=close)
            return self.hold(symbol, f"no spillover signal. {state}", price=close)

        if crossed_down:
            return Signal(SignalAction.SELL, symbol, self.id,
                          f"BTC momentum crossed down through exit thresh. {state}", price=close)
        return self.hold(symbol, f"holding, BTC momentum still elevated. {state}", price=close)


async def fetch_all(start, end, tf, buffer_days):
    buf_start = (pd.Timestamp(start, tz="UTC") - pd.Timedelta(days=buffer_days)).isoformat()
    out = {}
    for sym in [LEADER] + ALTS:
        out[sym] = await fetch_klines(f"{sym}USDT", tf, buf_start, end)
    return out


def with_btc_mom_column(dfs: dict, lookback: int) -> dict:
    """Merge BTC's own lookback-period return into each alt's df by
    open_time. BTC's df itself is left untouched (and never traded)."""
    btc_close = dfs[LEADER].set_index("open_time")["close"].sort_index()
    btc_mom = btc_close / btc_close.shift(lookback) - 1
    out = {}
    for sym in ALTS:
        d = dfs[sym].copy()
        d["btc_mom"] = d["open_time"].map(btc_mom)
        out[sym] = d
    return out


def eval_window(dfs: dict, start, end, params: dict, risk: RiskConfig, per_symbol=False):
    strategy = BtcLeadLagSpilloverStrategy(params)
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
    # entry (precedent: Run 134/136/143-153). Never shipped.
    risk_diag = RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)

    results = []
    # 3 (lookback, entry_thresh%, exit_thresh%) triples x 3 TFs = 9 configs,
    # same sweep shape as every prior family.
    param_triples = [(10, 2.0, 0.0), (20, 3.0, 0.0), (5, 1.5, 0.0)]
    configs = [(tf, lb, et, xt) for tf in ["15m", "1h", "4h"] for lb, et, xt in param_triples]
    buffer_days_by_tf = {"15m": 10, "1h": 30, "4h": 90}

    cache = {}
    for tf, lb, et, xt in configs:
        cache_key = (tf, lb)
        if cache_key not in cache:
            if (tf, "raw") not in cache:
                print(f"\n=== fetching timeframe {tf} ===")
                buffer_days = buffer_days_by_tf[tf]
                cache[(tf, "raw")] = {
                    "train": await fetch_all(TRAIN_START, TRAIN_END, tf, buffer_days),
                    "test": await fetch_all(TEST_START, TEST_END, tf, buffer_days),
                }
            raw = cache[(tf, "raw")]
            cache[cache_key] = {
                "train": with_btc_mom_column(raw["train"], lb),
                "test": with_btc_mom_column(raw["test"], lb),
            }
        train_dfs, test_dfs = cache[cache_key]["train"], cache[cache_key]["test"]

        params = {"timeframe": tf, "lookback": lb, "entry_thresh": et, "exit_thresh": xt}
        train_m = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_prod)
        test_m = eval_window(test_dfs, TEST_START, TEST_END, params, risk_prod)
        train_d = eval_window(train_dfs, TRAIN_START, TRAIN_END, params, risk_diag)
        test_d = eval_window(test_dfs, TEST_START, TEST_END, params, risk_diag)
        label = f"{tf} lookback={lb} entry={et}% exit={xt}%"
        results.append({"label": label, "params": params,
                         "train": train_m, "test": test_m,
                         "train_diag": train_d, "test_diag": test_d})
        print(f"{label} | PROD TRAIN pf={train_m['pf']} n={train_m['trades']} || "
              f"PROD TEST pf={test_m['pf']} n={test_m['trades']} || "
              f"DIAG(lock off) TRAIN pf={train_d['pf']} win%={train_d['win_pct']} "
              f"n={train_d['trades']} ret%={train_d['avg_ret_pct']} || "
              f"DIAG TEST pf={test_d['pf']} win%={test_d['win_pct']} "
              f"n={test_d['trades']} ret%={test_d['avg_ret_pct']}")

    out_path = "../research/experiments/btc_leadlag_spillover_output.json"
    with open(out_path, "w") as f:
        json.dump({"sweep": results}, f, indent=2)
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
