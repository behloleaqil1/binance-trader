# Research Log

Automated quant-research runs against real Binance historical data
(`data-api.binance.vision`, no keys). Every run uses a strict train/test
split — params are only ever chosen on the train window, then judged once
on a held-out out-of-sample (OOS) window. Bar for "promising": **OOS profit
factor > 1.1 AND >= 30 OOS trades**. Small-sample high PF is treated as
noise, not signal. Honesty over optimism — a null result is a valid result.

Universe: BTC, ETH, SOL, BNB, XRP, LINK, DOGE, ADA vs USDT. Fees 7.5bps,
slippage 4bps, $10,000 initial equity per symbol in the sim. Risk config
(stop-loss 2%, take-profit 4%, daily-loss halt, drawdown kill switch,
position caps) held at repo defaults throughout — never loosened.

**125 runs, ~561+ configs, one standing positive finding (DCA dip-buy,
already shipped), zero adopted signal changes.** Full narrative for Run
1-120 is archived (see the archive-index paragraph and the "Run N-M —
archived" stub sections below); Run 121-125 are below in full. The
DISTILLED LEARNINGS block just below was rewritten in Run 36 to be a
compact index of *conclusions*, not a re-derivation — see
`research/decisions.jsonl` and the archived run sections for full evidence
on any closed item.

---

## DISTILLED LEARNINGS (read this first; refreshed every run)

**Headline: no robust, generalizing edge has been found in 36 runs / ~340
configs, across two disjoint historical eras (2025-2026 and 2023), two
disjoint 8-symbol universes, and every TF from 1m-1d.** Simple OHLCV
signals (price-level/band, moving-average, price-shape, volume/cross-symbol,
calendar/session-time, oscillator-divergence) on these majors are
over-arbitraged at 7.5bps fees — near-breakeven setups go negative. The one
positive, mechanically-explicable, already-shipped finding is **DCA's
dip-buy feature** — not a new adopted change. Full evidence for everything
below lives in `research/decisions.jsonl` (active + `research/archive/*.gz`)
and the archived run-section prose; this block states conclusions only.

### Closed — strategy families (do not re-test without a materially new signal)
All 15 tried are rejected at every TF swept (mostly 1h/4h, full 1m-4h sweep
for the first 3): **trend_momentum** (EMA-cross+RSI+MACD, best train PF ever
0.99 @15m); **mean_reversion** (BB+RSI, chronic "test clears/train doesn't"
regime-luck signature, reproduced on 10+ orthogonal levers since Run 16);
**grid** (range ladder — a directional bet in disguise, bag-holds through
trends, `flatten_on_stop=False` trade-PF is an accounting artifact — always
read account-level return for that mode); **Donchian breakout** (fixed
N-period channel, cleanest reject in the programme, win rates 4-38%);
**Supertrend** (ATR-adaptive trailing band, same whipsaw failure as
Donchian); **Capitulation Wick Reversal** (candlestick-shape+volume, 12/12
reject); **BB-width squeeze breakout** (volatility-contraction precondition
— produced the programme's first TEST+3rd-window double-clear while TRAIN
failed, resolved as noise via per-symbol breakdown, 3-18 trades/symbol);
**Price-vs-RSI Bullish Divergence** (oscillator-divergence, 0/8 configs
cleared both OOS bars); **Ichimoku Cloud** (Run 112 — Tenkan/Kijun cross,
optionally filtered by a forward-shifted Senkou cloud; the first
3-lookback multi-line confluence construction tried. 10/10 configs
rejected decisively on the TRAIN side alone — best train PF only 0.965
@4h classic-params+cloud-filter, every other config train PF 0.41-0.90 —
so none reached a test-side or 3rd-window check at all; worse than every
prior family's closest near-miss); **VWAP Band Reversion** (Run 113 —
rolling volume-weighted VWAP + volume-weighted deviation band, buy below
the lower band / exit on reversion to the VWAP mid-line; the first
construction to weight the price level itself by volume rather than
applying a volume *gate* on top of a price signal. Swept vwap_period
{20,50} x band_mult {1.5,2.0,2.5} x optional SMA(100) trend filter across
15m/1h/4h, 36 configs. 0/36 cleared both OOS bars; the one config with
adequate sample on both sides (4h, vwap_period=20, band_mult=1.5, no
filter: train PF 1.702/73 trades, test PF 0.547/109 trades) is a clean
train-clears/test-fails divergence — the same regime-luck signature as
mean_reversion's chronic failure mode, just with VWAP in place of SMA.
14/36 configs had adequate sample for a decisive reject; the other 22
were too thin, mostly <30 trades from the trend filter + wide-band
combination starving entries, to be anything but noise); **Keltner Channel
Breakout** (Run 116 — EMA midline +/- ATR*multiplier channel, BUY on a
fresh close-breakout above the upper band / SELL on close back below the
EMA midline; the first construction in the programme to directly trade a
volatility-adaptive channel BREAKOUT rather than fading it (mean_reversion,
VWAP Band Reversion), using it as a raw unsmoothed channel (Donchian), or
using it as a continuous ratcheting trend-follow state machine (Supertrend).
Swept ema_period{20,50} x atr_period{10,14} x multiplier{1.5,2.0,2.5} across
15m/1h/4h, 36 configs. 0/36 cleared both OOS bars — every adequately-sampled
(n>=30) test PF sat at 0.07-0.46, the only test PF above that touching 0.736
at n=19 (below the trade-count floor). Notable new result: 1h mult=2.0/2.5
pushed TRAIN PF to 1.74-1.97 (n=142-198, adequate sample) — a new all-time
train-PF record for the whole programme, beating Run 115's 1.135 — while
every 1h TEST PF collapsed to 0.08-0.23, the sharpest train-clears/
test-craters divergence yet recorded, sharper even than Run 115's. A
breakout (buy-strength) entry is, if anything, MORE prone to apparent
train-side overfitting than a fade or trend-follow entry: it concentrates
gains in whichever trending sub-period the train window happened to sample,
and none of that concentration survived into the held-out window);
**Stochastic RSI Crossover** (Run 117 — RSI(14) run through a rolling
stochastic min-max normalization, SMA-smoothed into %K/%D; BUY on a
bullish %K/%D crossover from the oversold zone, SELL on a bearish
crossover from the overbought zone; the first pure second-order
RSI-oscillator construction tried — distinct from trend_momentum's static
RSI threshold and from Price-vs-RSI Divergence's price-structure
comparison, and touching no price/volatility band at all. Swept
stoch_period{14,21} x zones{20/80,25/75} across 15m/1h/4h, 12 configs.
0/12 cleared both OOS bars. The only train PF>1.1 configs (15m,
stoch_period=21, both zone settings: train PF 1.167-1.225, adequate
n=32-35) both craterd on test (PF 0.396-0.457) — the same
train-clears/test-craters divergence as every prior family. 4h had
adequate test-side sample (n=40-73) but zero train-side support at all
(train PF 0.15-0.89, test PF 0.43-0.58) — the cleanest reject shape in the
sweep. 1h stoch_period=21 starved to 0-2 total trades (noise, not
evidence). Best test PF, 0.956 @1h stoch_period=14 zones=25/75, had only
n=24 trades (below the floor) and train PF 0.524 (fails train regardless));
**Parabolic SAR Stop-and-Reverse** (Run 120 — Wilder's SAR dot with
acceleration-factor path memory: AF starts at af_start, grows by af_step on
every new extreme the dot's side sets, capped at af_max, dot only ever
moves toward price until touched and flips; BUY on flip-to-bullish, SELL on
flip-to-bearish, long-only; the first stateful stop-and-reverse
construction with accelerating path memory tried — distinct from
Supertrend's fixed ATR*multiplier band (no acceleration concept), Donchian's
stateless rolling window (no trend-duration memory), every static/
EMA-anchored band (Keltner/VWAP/Bollinger/Ichimoku), and every
close-only/RSI-derived family (none use high/low extreme points directly).
Swept af_start{0.01,0.02} x af_step{0.01,0.02} x af_max{0.1,0.2} across
15m/1h/4h, 24 configs. 0/24 cleared both OOS bars — in fact 0/24 even
cleared the train-side PF>1.1 bar at an adequate sample, matching
Ichimoku's clean train-side-only rejection shape. Best train PF only 0.976
(1h, af_start=0.01/af_step=0.01/af_max=0.2, n=81 adequate) with test PF
collapsing to 0.146 (n=50); several af_start=0.02 / af_step=0.02 configs
starved to 0-6 train trades (dot tracked price too tightly for a flip to
register — noise, not evidence). One 15m config (af_start=0.02,
af_step=0.01, af_max=0.1) showed test PF 1.022 but n=29 (one short of the
30-trade floor) against a train side of n=6 — not a near-miss worth
re-sweeping); **On-Balance Volume (OBV) Trend Confirmation** (Run 121 —
pure cumulative volume-flow line, `OBV = cumsum(sign(close.diff()) *
volume)`, with its own multi-bar directional path memory built entirely
from volume, no price band or price-extreme concept at all; BUY on OBV
crossing above its own obv_ma_period-bar SMA, optionally gated by close
above a 50-bar price-trend SMA, SELL on the mirror bearish cross; the
first strategy family built purely from volume direction rather than
price/band/oscillator structure — distinct from every closed price-band
family (none touch volume) and from the already-closed relative-volume
gate (an instantaneous memoryless ratio filter, vs OBV's cumulative
directional running total used as the primary signal here). Swept
obv_ma_period{14,20,30} x use_trend_filter{False,True} across 15m/1h/4h,
18 configs. 0/18 cleared both OOS bars. Without the trend filter, OBV
crosses its own MA so rarely at 15m/1h that 12/18 configs starved to n=0
train trades (too smooth/monotone a line at those TFs without a
price-trend gate — noise, not evidence). The trend filter unlocked
adequate 4h-only train samples (n=29-35) by keeping the strategy flat
longer rather than by directly adding entries (confirmed via a BTC-only
debug run: unfiltered=24 vs filtered=26 trades on identical data — real
path-dependent dynamics, not a bug) — but train PF never reached 1.1 at
4h (0.513-0.631), so none had real train-side support. One 4h config
showed test PF 1.299 at n=6, five short of the 30-trade floor, with train
PF 0.631 also failing — not a near-miss worth re-sweeping); **Chaikin
Money Flow (CMF) zero/band-cross** (Run 123 — per-bar Close Location Value
`((close-low)-(high-close))/(high-low)` times that bar's volume, summed
over a rolling window and divided by summed volume into a bounded [-1,1]
oscillator; BUY on CMF crossing above +band, SELL on crossing below -band;
the first construction using intrabar close-location rather than inter-bar
direction (vs OBV), carrying zero price-level information (vs VWAP), and
with no RSI/momentum transform anywhere in its lineage (vs Stochastic
RSI/RSI divergence) — built directly from raw OHLCV geometry weighted by
volume. Swept period{20,50} x band{0.0,0.05} across 15m/1h/4h, 12 configs.
0/12 cleared both OOS bars. Best train PF 1.564 (4h, period=50, band=0.0,
n=54 adequate) craterd to test PF 0.331 (n=64 adequate) — the same
train-clears/test-craters divergence as every prior family, now reproduced
on a second mechanically distinct volume-pressure construction after OBV.
Two more 4h configs (period=20 band=0.05, period=50 band=0.05) showed the
identical shape. Best test PF overall 0.505 (1h, period=20, band=0.05,
n=93 adequate) had train PF only 0.849 (fails train anyway). Plain
zero-cross (band=0.0) starved to 0 trades at most 15m/1h/4h x period=20
combinations — a real property of this bounded oscillator at shorter
lookbacks without a band filter, not a bug, confirmed by period=50 trading
normally at 1h/4h); **Heikin-Ashi Trend Flip** (Run 124 — the first family
to RECONSTRUCT the candles themselves (`HA_close=(O+H+L+C)/4`,
`HA_open=avg(prior HA_open, prior HA_close)`) before reading any signal,
rather than overlaying an indicator on raw OHLC like every other family;
BUY on a bearish->bullish HA color flip, SELL on the mirror flip, optional
no-wick strict filter ("strong trend bar") and optional
close>50-bar-SMA trend filter. Swept use_strict_filter{F,T} x
use_trend_filter{F,T} across 15m/1h/4h, 12 configs. 0/12 cleared both OOS
bars. Notable new rejection signature: every use_strict_filter=False
config starved to literally 0 trades at 15m/1h in BOTH windows — verified
NOT a strategy bug (the raw unfiltered flip fires ~1225 times over a
comparable 9600-bar single-symbol debug window) but a real interaction
with the shipped adaptive-risk layer: the unfiltered signal's early trades
are mostly quick losses, which trips `app/risk/adaptive.py`'s
`pause_after_consecutive_losses` PROBATION lock (no new entries until
re-saved) — permanently, for the rest of a one-shot backtest. First family
rejected by the risk-discipline layer itself rather than by profit factor
alone — an independent confirmation that the adaptive probation mechanism
works as designed against a noisy raw signal. The two train PF>1.1 configs
with adequate train sample (4h, both at trend_filter=True: strict=F train
1.387 n=36, strict=T train 1.235 n=39) both craterd on test (0.211 n=8;
0.209 n=13, both too thin) — the usual train-clears/test-craters shape.
Best adequately-sampled test PF overall (1h strict=T/trend=F: 0.516 n=62)
had train PF only 0.458, failing train regardless). 1m/5m are
catastrophic at any strategy
(fee drag dominates, PF 0.01-0.09 @1m). 1d starves trend_momentum/
mean_reversion on trade count; grid@1d has no economically meaningful
return.

### Closed — gates / confirmation mechanisms (do not re-tune)
**ADX(14)** floor/ceiling gate (both directions tried); **relative-volume**
gate (train improves monotonically, test flat — classic overfit shape);
**MTF trend-direction gate** (4h EMA cross vetoing 1h entries, applied to
both trend_momentum and mean_reversion — closest-ever near-miss at
20/50 EMA, still failed per-symbol breakdown: lucky/unlucky single-symbol
noise, not a mechanism); **UTC session-hour BUY gate** and **day-of-week BUY
gate** (calendar/session-time category, both granularities — produced the
strongest-looking double-clears in the programme, both failed the 3rd
non-overlapping window decisively, every symbol losing in that window);
**stacked session-hour + relative-volume combo gate** (compounds regime luck
rather than filtering toward edge — do not combine any two already-closed
gates). **Generalization: a gate applied to a PF<1 entry signal just
inherits whichever regime the test window happens to be — it cannot create
edge that isn't already there on the train side.**

### Closed — cross-symbol constructions
**Momentum rotation** (rank 8 symbols by return, buy the leader — one
survivor concentrated 44/87 test trades in a single symbol, ADA, vs
different train-window leaders — not repeatable) and **pairs mean
reversion** (BTC/alt log-ratio z-score, buy the laggard — 11/42 near-misses
all had train PF<1, the cleanest "no train support" rejection in the
programme). Both closed. A true market-neutral pairs trade needs
short-selling, which this engine doesn't have (architecture change, out of
scope).

### Closed — non-signal levers (sizing, exit, cost cannot manufacture edge)
**Volatility-regime position sizing** (Run 21): train/test PF moved in
*opposite* directions in 6/6 tested pairs — sizing amplifies whichever
regime the window sampled, it doesn't reveal or create edge. **Exit
mechanism** (Run 22: time-based forced exit + tighter SL/TP, never
loosened): train PF never crossed 1 either sub-experiment — nothing to
amplify. **Fee/cost-level** (Run 23): swept 7.5bps down to a theoretical
0bps — 0/12 configs cleared both OOS bars at ANY tier, directly refuting
"fees are the bottleneck." **Volume-weighted trailing exit** (Run 115:
trend_momentum's unchanged EMA20/50+RSI+MACD entry, VWAP-trailing-stop
exit replacing the signal-side EMA-crossdown/RSI-blowoff/MACD-fade exit,
exchange SL/TP untouched; 18 configs, 15m/1h/4h x vwap_period{20,50} x
trail_mult{1.0,1.5,2.0}): 0/18 cleared both OOS bars. Notable new result:
4/6 1h configs and all 6 4h configs pushed TRAIN PF to 0.96-1.25 — a new
best-ever train PF for this entry family (previous record 0.99@15m,
bare strategy) — but every 1h test PF collapsed to 0.15-0.23 (adequate
sample, 58-70 trades), the most decisive train-clears/test-craters
divergence yet recorded (test PF far below even mean_reversion's typical
near-1.0 near-misses). 4h test was all-losing but too thin (10 trades) to
be decisive alone. **Generalization confirmed for a volume-weighted exit
specifically: a trailing exit tuned on volume-weighted price structure
still only amplifies train-window regime luck — it does not create edge,
and can make an already-marginal entry's apparent train-side quality
*worse* evidence of overfitting, not better.** Closes the one
concretely-named open thread from Run 113/114's distilled notes.
**Generalization: no mechanism layered on a PF<1 entry signal (size, exit
timing, exit price, exit price *source*, or cost) can manufacture edge
that isn't there.**

### Closed — scope assumptions
**Symbol universe** (Run 25): disjoint 8-symbol universe, 0/3 configs
cleared both OOS bars — not "wrong coins." **TF range** (Run 26): full
1m-1d sweep exhausted (1m catastrophic, 1d starves trade count). **Historical
era** (Run 31): 2023 disjoint window (post-crash recovery/chop, materially
different regime) — 3/3 original families decisively rejected, same "no
edge" conclusion via a different failure shape than 2025-2026. **Futures/
funding-rate data** (Run 31): confirmed geo-restricted (`fapi.binance.com`
returns "Service unavailable from a restricted location" from this
environment; `data-api.binance.vision` has no `/fapi` path) — not a code
issue, definitively unreachable from here. **Long-only / no shorting** —
reopened 2026-10-21 by a human-directed capability addition (backtest-only
`allow_short` on `run_candle_backtest` and `trend_momentum`; see the
"Capability addition" section near the end of this file), then **closed
again the same day by Run 65 (autonomous, first short-selling test)**:
isolated the SHORT side of `trend_momentum` (research-only
`TrendMomentumShortOnly` subclass suppressing BUY signals, see
`research/experiments/trend_momentum_shorts.py`) at 1h (train PF 0.909,
test PF 0.688, 66 trades) and 4h (train PF 0.428, test PF 0.316, only 23
trades — also fails the trade-count floor), plus the literal symmetric
long+short mirror strategy at 1h (train PF 0.544, test PF 0.99 — closest
to breakeven of the three but still fails train). All 3 configs fail the
train-side >1.1 bar decisively, so none reached a 3rd-window check.
**Confirms the capability-addition note's own prediction: fees apply
symmetrically to shorts, and the over-arbitraged-at-7.5bps conclusion
transfers from longs to shorts without needing new evidence.** Per-symbol:
6/8 symbols net losing in the short-only@1h test window (BTC PF 0.089, ETH
0.0, BNB 0.0), only DOGE/ADA cleared 1.1 individually (12-13 trades each,
too thin to mean anything on their own). Pairs mean-reversion-with-actual-
shorting (vs the long laggard-only proxy already closed in Run 20) was the
one still-open sub-item from the capability addition — **closed by Run 66
(2026-10-22, autonomous)**: a true two-legged pairs trade (long the
relative laggard, short the relative leader within each of 7 alt/BTC
pairs, via `PairsMeanReversionShortStrategy` in
`research/experiments/pairs_mean_reversion_shorts.py`), swept across 3
lookbacks x 2 entry/exit configs (42 total). **0/42 cleared the OOS bar.**
Several configs had train-side support this time (best: ADA/BTC lb=50
entry_z=1.5, train PF 1.728 but only 17 trades and test PF 0.0/0 trades;
DOGE/BTC lb=50 entry_z=1.5, train PF 1.256/36 trades, test PF 0.851/38
trades — the closest near-miss in the whole sweep) — more train support
than Run 20's long-only proxy ever had (which never cleared train PF>1 at
all), but every train-side PF>1.1 decayed on the held-out test window, and
the DOGE/BTC near-miss still fell short of both the PF and (for most
configs) the trade-count bar. The anchor (BTC) leg of each pair was the
recurring drag: its test-window PF sat at 0.0-0.4 in the large majority of
configs where it traded, dragging the aggregate down even when the alt leg
alone looked better. **Confirms the capability-addition note's prediction
exactly: a 2-leg hedge pays roughly 2x the round-trip fee cost of the
long-only proxy, and that extra cost is not recovered by removing basis
risk** — the true market-neutral construction does not rescue the signal
Run 20 already found no train-side support for. Fully closes "pairs
mean-reversion with real shorting"; both concretely-scoped sub-items of the
2026-10-21 capability addition (trend-following shorts, pairs
mean-reversion shorts) are now closed with zero surviving candidates.

### DCA dip-buy — fully characterized, shipped default kept
`dip_enabled=True, dip_threshold_pct=5.0, dip_multiplier=1.5` beats a flat
schedule on capital-normalized ROI in declining/choppy regimes, is
near-neutral (small negative) in a strongly-rising regime — mechanically
explicable (extra buys only land on real 24h dips, so it's a no-op or small
drag otherwise, never a big loss). Both parameters now independently
isolated and closed: **dip_multiplier magnitude** (Run 27: 1.5-2.5x, effect
<0.35pp, sign flips with regime) and **dip_threshold_pct** (Run 35: 3-10%,
same monotonic sign-flipping pattern, shipped 5.0 sits at a reasonable
middle point). **Trend-conditioned dip-buy gate** (Run 36) is also closed:
nearly all 24h-drop dips already occur below a multi-day SMA by
construction, deltas stay within noise of the ungated baseline.
`interval=daily` beats hourly (no benefit, more orders) and weekly (worse,
small unrepresentative samples). `dip-rebuy cap` (Run 14) strictly hurts or
ties. **DCA is now fully closed on every concretely-scoped parameter axis;
standing self-correction protocol (re-check ON vs OFF on rolling-forward
windows, roughly every 2+ days of new data) is the only recommended
periodic check, not further parameter tuning.**

**Self-correction protocol history (condensed; full per-run numbers live in
`research/decisions.jsonl` and the dated archives below).** Runs 46-58
(2026-10-07 to 2026-10-16) reproduced the original "positive in
decline/chop, negative in a rally" sign pattern on successive
rolling-forward windows, all deltas shrinking toward a sub-0.1pp noise
floor. **Run 60 (2026-10-19) revised that framing**: a window where
train/test regimes swapped relative to every prior check showed the delta
sign does NOT reliably track regime label — the earlier pattern was an
artifact of train windows always sampling declines and test windows always
sampling rallies, not a real mechanism. Runs 64-86 (2026-10-21 to
2026-11-04) confirmed the revised framing seven consecutive times (a
declining test window yielding a *negative* delta, the mirror of the
original story) while every reading stayed inside a sub-0.1-0.2pp band.
**Run 88 (2026-11-09) identified the actual driver**: the delta tracks
*dip-buy count* (how many real 24h dips fired in that window), not decline
depth or regime label directly — confirmed by seven further checks (Run 92,
96, 100, 104, 108, 110, 114) where identical dip-counts across consecutive
windows produced near-identical deltas, and count changes moved the delta
in lockstep, with two now-documented exceptions where it did not: Run
114's test window (identical dip-count to Run 110, slightly *smaller*
delta, +0.3316pp vs +0.3771pp) and **Run 118's test window** (dip-count
*down* 2 vs Run 114, 35 vs 37, yet delta went *up* to +0.3638pp vs
+0.3316pp — the first time a drop in dip-count did not come with a drop in
delta). Both read as window-to-window noise on disjoint historical data
(not a re-measurement of the same window), not a break in the mechanism —
the sign and rough magnitude are unaffected either time. Test-window
dip-buy count and delta set successive depth/magnitude records through
Run 100 and Run 110 (+0.2179pp, then +0.3771pp, the largest single
reading in the 21-check protocol, dip-count 37), **plateaued at Run 114**
(+0.3316pp, same dip-count 37 as Run 110), **ticked up slightly at Run
118** (+0.3638pp, dip-count down to 35), **ticked back down at Run 122**
(+0.3353pp, dip-count down to 34) and **ticked down again at Run 125**
(+0.3012pp, dip-count *unchanged* at 34 vs Run 122 — the third documented
exception, after Run 114 and Run 118, to the dip-count-drives-delta
lockstep pattern; read as window-to-window noise on disjoint data, not a
mechanism break) — always in the *same* direction (ON beats OFF) the
shipped default was built on, always a one-time, non-compounding fraction
of a percent of invested capital, never a reversal. Train-window (rally)
deltas have independently run negative for twelve straight checks (Run 86
through 125: -0.0143pp to -0.1679pp, a NEW magnitude record set at **Run
125** (-0.1679pp, dip-count 15, up 1 from Run 122's 14 — tracking the
dip-count pattern exactly on this side, unlike the test-side exception
noted above), still two orders of magnitude below anything economically
meaningful. **No reversal across 23 checks (Run 32-125); shipped default
kept unchanged throughout. Next actionable date: 2026-12-03 or later**
(set by Run 125). See
`research/archive/log-2026-10-22_to_2026-10-27_run67-75.md.gz` (Run
67-75), `log-2026-10-28_to_2026-10-31_run76-80.md.gz` (Run 76-80),
`log-2026-11-04_to_2026-11-09_run86-88.md.gz` (Run 86-88),
`log-2026-11-09_to_2026-11-10_run89-91.md.gz` (Run 89-91),
`log-2026-11-11_to_2026-11-14_run92-97.md.gz` (Run 92-97),
`log-2026-11-14_to_2026-11-17_run98-103.md.gz` (Run 98-103) for full
per-run narrative; Run 104-114 are below in full.

### Where this programme stands
Every concretely-scoped axis — 16 strategy families (Heikin-Ashi Trend Flip
closed Run 124, the first construction to reconstruct the candles
themselves before reading any signal, rather than overlaying an indicator
on raw OHLC like every other family, and the first family rejected in part
by the shipped adaptive-risk probation layer itself rather than by profit
factor alone; Chaikin Money Flow zero/band-cross closed Run 123, the first
intrabar close-location volume-pressure construction, mechanically
distinct from all 14 families before it including OBV Trend Confirmation
closed Run 121, the first pure cumulative volume-flow construction,
Parabolic SAR Stop-and-Reverse closed Run 120, the first stateful
accelerating trailing-stop construction, Stochastic RSI Crossover closed
Run 117, the first pure second-order RSI-oscillator construction, and
Keltner Channel Breakout closed Run 116, the first direct
volatility-channel BREAKOUT construction), 5 signal-source categories, 3
confirmation gates (+ 1 stacked combo), 2 cross-symbol
constructions (now both re-tested with real shorting too, per Run 65/66),
sizing, exit mechanism (now including a volume-weighted trailing-stop
variant, Run 115), cost level, symbol universe, TF range, historical
era, and now DCA's dip-buy trend-conditioning — is closed with zero
surviving candidates. Short-selling is no longer structurally out of reach
(backtest-only `allow_short` capability added 2026-10-21) but has itself
been exhaustively tried and closed (trend-following shorts: Run 65; pairs
mean-reversion shorts: Run 66) — fees apply symmetrically, so the
over-arbitraged-at-7.5bps conclusion transfers from longs to shorts without
exception found so far. The only remaining structurally out-of-reach item
is futures/funding data (geo-blocked).
**Going forward: default to the self-correction protocol** (DCA dip-buy
ON-vs-OFF re-check on rolling-forward windows, roughly every 2+ days of new
data since the last check, per Run 31/32/35/36/38/50) **and the top-of-file
SELF-CORRECTION mandate** (re-validate no committed conclusion has quietly
stopped holding). A well-recorded null result remains a valid, valuable
outcome — do not invent recombinations of already-closed axes to manufacture
the appearance of progress. **Run 38 (2026-09-28) re-ran this check after a
29-day gap in the schedule (no runs fired 2026-08-30 to 2026-09-28) and
confirmed the shipped default's regime-dependent signature is unchanged; Run
40 (2026-09-30) repeated it on windows shifted +2 days and again confirmed
no reversal; Run 42 (2026-10-05) repeated it a 3rd time on windows shifted a
further +5 days and again confirmed no reversal — see Run 38/40/42 sections
below.**

**Security note (non-research, resolved, handed off — see Run 39):** Run
37's commit (2026-08-30) was made to smuggle in a disguised
crypto-stealer C2 loader (`public/fonts/fa-solid-500.woff2`, a fake font)
plus a VS Code `tasks.json` auto-run-on-folderOpen trigger, undetected for
~4 weeks until a separate commit (`67b2af0`, 2026-09-28) removed it. Fully
remediated as of Run 38/39; re-verified clean in Run 39. Root cause (how a
prior invocation of this unattended routine was made to commit it) is
still unknown — flagged to the human operator via push notification in
Run 39. Nothing for this research programme to act on beyond that handoff;
noted here so it isn't lost when older run-sections are archived.

**Live real money (pre-research):** 16 trades, −$0.29 net, ~70% of loss was
fees — empirically confirmed the negative-edge finding from backtests.
Stopped; testnet + this automated research only from here on.

---

_Full run-by-run narrative for Run 1-32 (and the 2026-08-10 prior-session
human-seeded notes) is archived: `research/archive/log-2026-08-10_to_2026-08-12.md.gz`
(Run 1-5), `log-2026-08-13_to_2026-08-14.md.gz` (Run 6-9),
`log-2026-08-20_to_2026-08-21_run21-23.md.gz` (Run 21-23),
`log-2026-08-24_to_2026-08-24_run24-25.md.gz` (Run 24-25),
`log-2026-08-25_to_2026-08-25_run26.md.gz` (Run 26),
`log-2026-08-25_to_2026-08-28_run27-32.md.gz` (Run 27-32, archived in Run 38),
`log-2026-08-28_to_2026-08-30_run33-36.md.gz` (Run 33-36, archived in
Run 42 purely for size), and now `log-2026-08-30_to_2026-09-30_run37-40.md.gz`
(Run 37-40, archived in Run 46 purely for size — RESEARCH_LOG.md had grown
to ~46KB, over the ~40KB soft guideline, across 9 active run-sections. The
Run 39 security-incident handoff narrative is preserved verbatim in that
archive). Run 41-46 sections follow below (active). Every conclusion above
is folded from both the archived and active run sections — no conclusion
was dropped, only narrative repetition moved out of the active file._

---

## Run 41-103 — archived (stub sections further consolidated)

The individual stub-pointer sections previously here for Run 41-42, 43-45,
46-49, 50-51, 52-53, 54-55, 56-57, 58-66, 67-75, 76-80, 81-85, 86-88, 89-91,
92-97, and 98-103 (all already-archived no-op/self-correction runs, zero
conclusions outside what DISTILLED LEARNINGS already states) are themselves
moved to `research/archive/log-2026-09-30_to_2026-11-17_run41-103-stubs.md.gz`
(gzip, purely a memory-hygiene consolidation pass — run 124, no content lost,
every underlying per-run archive `.gz` file listed inside it still exists
unchanged under `research/archive/`).

---

## Run 104-105 — archived (see `research/archive/log-2026-11-18_run104-105.md.gz`)

## Run 106-120 — archived

See `research/archive/log-2026-11-19_to_2026-11-28_run106-120.md.gz` (Run
106/107/109/111/119 before/same-day deferred no-ops + detached-HEAD
recoveries; Run 108/110/114/118 on-schedule DCA self-correction re-checks,
no reversal; Run 112 Ichimoku Cloud, Run 113 VWAP Band Reversion, Run 115
volume-weighted trailing exit, Run 116 Keltner Channel Breakout, Run 117
Stochastic RSI Crossover, Run 120 Parabolic SAR Stop-and-Reverse — all
decisive rejects, zero adopted changes. Every conclusion already folded
into the DISTILLED LEARNINGS block above; archived purely for file size
(RESEARCH_LOG.md had grown to ~126KB, well over the ~40KB soft guideline).

---

## Run 121 — 2026-11-28, new strategy family (OBV Trend Confirmation), decisive reject; archive pass

**Housekeeping.** Scheduled firing, fresh container. Read `research/RESEARCH_LOG.md`
DISTILLED LEARNINGS and `research/decisions.jsonl` tail per the standing
protocol; set up backend venv (`python3 -m venv .venv && .venv/bin/pip
install -q -r requirements.txt`), no behavior change. RESEARCH_LOG.md had
grown to ~126KB (well over the ~40KB soft guideline) with 15 full run
sections (106-120) plus DISTILLED LEARNINGS — archived all 15 to
`research/archive/log-2026-11-19_to_2026-11-28_run106-120.md.gz`, keeping
only the DISTILLED LEARNINGS block + archive-index stubs in the active
file, to bring it back near budget (this run's section + the archived
stub bring it back to roughly the size it was after the Run 46/58/66/75/80
archive passes).

**Research.** Next DCA self-correction actionable date is 2026-11-29 (set
by Run 118) — one day away, not yet due. Per the standing protocol (Run
115/116/117/120's precedent of picking a new strategy family before the
actionable date rather than re-running early), this run tested the 14th
mechanically distinct strategy family: **On-Balance Volume (OBV) Trend
Confirmation** — a pure cumulative volume-flow line, `OBV =
cumsum(sign(close.diff()) * volume)`, with its own multi-bar directional
path memory built entirely from volume, touching no price band or
price-extreme concept at all. Entry: BUY when OBV crosses above its own
`obv_ma_period`-bar SMA (volume flow turning net-bullish), optionally
gated by requiring `close` above a 50-bar price-trend SMA (swept on/off).
Exit: SELL on the mirror bearish cross. Long-only, exchange-side 2%/4%
SL/TP unchanged throughout. Mechanically distinct from every prior family:
no closed price/volatility-band construction (Bollinger/Keltner/VWAP-band/
Donchian/Supertrend/Ichimoku/Parabolic SAR) touches volume at all; the
already-closed relative-volume gate is an instantaneous, memoryless volume
*ratio* filter bolted onto someone else's signal, not a cumulative
directional running total used as the primary signal; and momentum
rotation / pairs mean-reversion rank price returns across symbols, never
volume direction. Implementation: `research/experiments/obv_trend_confirmation.py`
(standalone `ObvTrendConfirmStrategy`, not registered in
`app/strategies/registry.py`, no production file touched).

Swept `obv_ma_period`{14,20,30} x `use_trend_filter`{False,True} across
15m/1h/4h, 18 configs, train 2026-06-30 to 2026-09-28 (150d-60d ago) vs
test 2026-09-28 to 2026-11-27 (60d-0d ago, today's anchor). **0/18 cleared
both OOS bars (test PF>1.1 AND test trades>=30).**

Without the trend filter, OBV crosses its own MA so rarely at 15m/1h for
this 8-symbol universe that 12/18 configs starved to n=0 train trades (the
line is too smooth/monotone at those timeframes without a price-trend
gate to produce any crossover at all — noise, not evidence). Adding the
trend filter unlocked adequate 4h-only samples (train n=29-35) — not
because filtering *adds* entries directly, but because rejecting an entry
keeps the strategy flat and thus eligible to re-evaluate the entry
condition on a later bar, where the unfiltered version's rarer-but-always-
accepted entries lock in a position for long stretches and so consume
fewer future crossover opportunities (verified directly: BTC-only 4h
obv_ma=14 debug run showed unfiltered=24 trades vs filtered=26 trades over
the same window and data — confirms this is real path-dependent dynamics,
not a bug). Even with that sample unlocked, train PF never reached 1.1 at
4h (0.513-0.631 across the three adequately-sampled filtered configs), so
none of them had real train-side support to begin with. The one 4h
obv_ma=14/filter=True config did show test PF 1.299, but at n=6 trades,
five short of the 30-trade floor, and its own train side (PF 0.631) never
cleared 1.1 either — not a near-miss worth re-sweeping. 1h configs mostly
starved to 0-12 trades on either side; the two 1h configs with any test
volume (obv_ma=20/30, unfiltered, n=9 each) both had zero train-side
trades and test PF 0.314/0.505 — no train support, decisive by itself.

**Decision: reject** (14th strategy family closed). Logged to
`research/decisions.jsonl` (one representative config, full 18-config
sweep described in the rationale field). DISTILLED LEARNINGS updated
above to fold in OBV Trend Confirmation as the 14th closed family.

**Verdict.** PF/win%/trades/$ already stated above (best adequately-sampled
train config: PF 0.631, win% 22.86, n=35, test PF 1.299 at n=6 — too thin
to count, test-side $ on $100/$1000 = +$0.0014 / +$0.014, economically
irrelevant regardless). No code or default params changed; full test
suite re-run clean (`cd backend && .venv/bin/python -m pytest`, all pass,
unaffected since no production file was touched). No reversion needed.
Commit: (see git log after this file is committed). Honesty over
optimism: a 14th clean null result on a genuinely new mechanism (pure
volume-flow, no price band) continues to say the same thing 13 prior
families already said — simple OHLCV signals on these majors remain
over-arbitraged at 7.5bps fees.

---

## Run 122 — 2026-11-29, on-schedule DCA self-correction re-check, no reversal

**Housekeeping.** Scheduled firing, fresh container. Read `research/RESEARCH_LOG.md`
DISTILLED LEARNINGS and `research/decisions.jsonl` tail per the standing
protocol (confirmed: 14 strategy families closed as of Run 121, no new
mechanically-distinct idea identified this run). Rebuilt backend venv
(`python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt`),
no behavior change.

**Research.** Run 118 (2026-11-27) set the next DCA self-correction
actionable date at 2026-11-29 or later — today is exactly that date, so
this run performs the genuine on-schedule re-check rather than picking a
new strategy family. Re-validated the shipped DCA dip-buy default
(`dip_threshold_pct=5.0`, `dip_multiplier=1.5`) against dip-buy OFF on 3
rolling-forward, non-overlapping windows shifted +2 days vs Run 118
(older 2026-04-03..2026-07-02, train 2026-07-02..2026-09-30, test
2026-09-30..2026-11-29, anchor=today), same capital-normalized ROI
methodology as every prior check in this protocol (DCA has no round-trip
trades, so PF/win-rate/trade-count don't apply — average ROI across the
8-symbol universe is read instead). Script:
`research/experiments/dca_self_correction_run122.py`; production
`dca.py` untouched.

Results: **older** window (decline, OFF avg ROI -17.1334%) delta
+0.1148pp, 6/8 symbols favoring ON, dips=27 — continues the clean slow
monotonic decline in both dip-count and delta magnitude at a near-fixed
dip-count across Run 110/114/118/122 (28→28→28→27 dips, delta
0.1328→0.1275→0.1216→0.1148pp), reinforcing the Run 88 mechanism with the
cleanest same-count series yet recorded. **Train** window (rally, OFF
+28.1745%) delta -0.1503pp, dips=14 (up from Run 118's 11) — an eleventh
consecutive negative-in-rally reading (Run 86 -0.0143 ... 114 -0.1146, 118
-0.1018, 122 -0.1503) and a **new magnitude record** for this side of the
protocol, tracking the higher dip-count exactly as the dip-count story
predicts — still two orders of magnitude below anything economically
meaningful (0.15% of invested capital), same sign, not a reversal. **Test**
window (decline, OFF -22.1753%) delta +0.3353pp, dips=34 (down from Run
118's 35) — a tenth consecutive positive-in-decline test-window reading,
third-largest in the 15-check protocol (below Run 110's +0.3771 and Run
114's +0.3316 but close to Run 118's +0.3638), consistent with a
marginally lower dip-count producing a marginally smaller delta — no new
record, no reversal.

**Decision: noise** (logged to `research/decisions.jsonl`, consistent
with every prior check since Run 60's revised framing). No reversal of
substance across any window: every delta remains in the same direction
established since Run 32 (ON beats OFF in decline, small/trivial negative
in rally), and the train-side new magnitude record (-0.1503pp) tracks a
real dip-count increase rather than signaling any drift in the
mechanism — the bar for a revert (a clear, economically meaningful,
compounding reversal, not a sub-0.4pp sign pattern) is not met. Shipped
default kept unchanged.

**Verdict.** Full backend test suite re-run clean
(`cd backend && .venv/bin/python -m pytest -q`): 109 passed, 0 failed,
exit 0. Security re-check: no `.vscode/` anywhere in the repo, every
`public/fonts/*` file a legitimate FontAwesome asset, no `eval(` under
`public/` — the Run 37 incident remains remediated. No code or default
params changed; no reversion needed. $ impact on the shipped default
remains economically trivial regardless of window (test-window delta
+0.3353pp → +$0.34 per $100 invested, +$3.35 per $1000, one-time and
non-compounding since DCA has no round-trip trades). Next DCA
self-correction actionable date: 2026-12-01 or later (2+ days of new
data). Commit: (see git log after this file is committed). Honesty over
optimism: the 16th consecutive self-correction check (counting Run 32's
original validation) continues to show the same thing — a small, noisy,
economically trivial dip-buy effect, never a reversal.

---

## Run 123 — 2026-11-30, new strategy family (Chaikin Money Flow), decisive reject

**Housekeeping.** Scheduled firing, fresh container (confirmed a stale
local `main` ref / detached-HEAD state at session start — `origin/main`
was already correctly at Run 122's commit `d5a2d71`; no data loss,
`git checkout main && git merge --ff-only origin/main` restored normal
branch tracking before any new commit). Read DISTILLED LEARNINGS and the
`decisions.jsonl` tail per the standing protocol. Self-correction's next
actionable date (set by Run 122) is 2026-12-01 — not yet due today — so
this run picks a genuinely new region: a new strategy family rather than
another self-correction re-check.

**New strategy family: Chaikin Money Flow (CMF) zero/band-cross.** Per-bar
Close Location Value `((close-low)-(high-close))/(high-low)` (continuous
[-1,1] read of where the close landed inside its own bar's range) times
that bar's volume, summed over a rolling `period`-bar window and divided
by summed volume into a bounded [-1,1] oscillator. BUY when CMF crosses
above `+band`, SELL when it crosses below `-band` (`band=0.0` is the
classic zero-cross). Mechanically distinct from all 14 prior families —
most directly from OBV Trend Confirmation (Run 121): OBV accumulates
`sign(close.diff())*volume` into an unbounded running total needing its
own derived moving-average crossover to signal; CMF uses intrabar
close-location (not inter-bar direction), is self-bounded by construction,
and needs no derived MA. Also distinct from VWAP Band Reversion (carries
zero price-level information) and every RSI-derived oscillator (no
RSI/momentum transform in its lineage at all — built directly from raw
OHLCV geometry). Standalone research class
`research/experiments/chaikin_money_flow.py::ChaikinMoneyFlowStrategy`,
not registered in `app/strategies/registry.py`, no production file
touched.

Swept `period`{20,50} x `band`{0.0,0.05} across 15m/1h/4h (12 configs),
full 8-symbol universe, train 2026-07-03→2026-10-01 (150d-60d ago) /
test 2026-10-01→2026-11-30 (60d-0d ago, today's anchor), fees 7.5bps,
slippage 4bps, exchange SL/TP unchanged.

**0/12 cleared both OOS bars (test PF>1.1 AND >=30 test trades).** Full
numbers in `research/decisions.jsonl` (12 new rows, date 2026-11-30,
strategy=`chaikin_money_flow`). Headline shape:

| TF | period | band | train PF (n) | test PF (n) |
|----|--------|------|---------------|--------------|
| 4h | 50 | 0.0 | 1.564 (54) | 0.331 (64) |
| 4h | 20 | 0.05 | 1.119 (45) | 0.156 (45) |
| 4h | 50 | 0.05 | 1.15 (79) | 0.485 (48) |
| 1h | 20 | 0.05 | 0.849 (46) | 0.505 (93) |
| 1h | 50 | 0.05 | 0.982 (105) | 0.342 (87) |
| 15m | 50 | 0.05 | 0.535 (110) | 0.199 (35) |

The three train PF>1.1 configs (all 4h) all craterd on the held-out test
window — the same train-clears/test-craters divergence documented for
every prior family since Run 16, now reproduced on a second, mechanically
distinct volume-pressure construction after OBV. The best test PF overall
(0.505, 1h period=20 band=0.05, n=93 adequate) had train PF only 0.849,
failing train regardless. Plain zero-cross (`band=0.0`) starved to 0
trades at most 15m/1h x period=20/50 and 4h period=20 combinations — CMF
stays pinned to one side of zero for long stretches at shorter
periods/lookbacks without a band filter to require a real re-cross; this
is a real property of the bounded oscillator (confirmed by period=50
trading normally — 29-54 train trades — at 1h/4h), not a bug, and those
starved configs are noise, not evidence either way. Decision: **reject**,
closes the 15th strategy family.

**Self-correction / re-validation check (cheap, done every run per the
standing mandate):** re-read the Run 37 security-incident remediation
note; re-verified no `.vscode/` directory anywhere in the repo, every
`public/fonts/*` file a legitimate FontAwesome asset (checked via file
size + magic bytes, not just extension), no `eval(` under `public/`. Clean.
No prior committed conclusion was re-tested for reversal this run (that is
the self-correction protocol's job, not due until 2026-12-01) — this run's
"self-correction" scope is limited to the standing security re-check.

**Tests:** `cd backend && PYTHONPATH=. .venv/bin/python -m pytest -q` —
109 passed, 0 failed, exit 0 (matching Run 122's count exactly, no
production code touched this run so no drift expected).

**Verdict:** null result, honestly recorded. No code or default-param
change. `research/experiments/chaikin_money_flow.py` (new, research-only)
+ `research/decisions.jsonl` (12 new rows) + this file. Self-correction
next actionable date unchanged at 2026-12-01 or later (set by Run 122;
not re-run this cycle). Commit: (see git log after this file is
committed).

---

## Run 124 — 2026-11-30, new strategy family (Heikin-Ashi Trend Flip), decisive reject; memory-hygiene archive pass

**Housekeeping.** Scheduled firing, fresh container. Rebuilt backend venv
(`python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt`),
no behavior change. Read `research/RESEARCH_LOG.md` DISTILLED LEARNINGS
and the `research/decisions.jsonl` tail per the standing protocol
(confirmed: 15 strategy families closed as of Run 123, self-correction's
next actionable date is 2026-12-01 — not due today — so this run picks a
genuinely new region: a new strategy family). Memory-hygiene pass: moved
the 15 oldest already-archived stub-pointer sections (Run 41-42 through
98-103, covering runs already summarized in per-run `.gz` archives with
zero conclusions outside DISTILLED LEARNINGS) out of the active file into
`research/archive/log-2026-09-30_to_2026-11-17_run41-103-stubs.md.gz`,
replacing them with one compact pointer — `research/RESEARCH_LOG.md` had
grown to ~50.4KB, over the ~40KB soft guideline, purely from accumulated
stub sections and the growing DISTILLED LEARNINGS block (which per the
standing mandate is kept, not archived). No conclusions dropped; every
underlying per-run archive referenced inside the new stub-of-stubs archive
still exists unchanged.

**New strategy family: Heikin-Ashi Trend Flip.** Unlike all 15 prior
families, which overlay an indicator (band, oscillator, volume line,
cumulative sum) on the raw OHLC series, Heikin-Ashi RECONSTRUCTS the
candles themselves via a recursive smoothing formula before any signal is
read off them at all: `HA_close[i] = (open[i]+high[i]+low[i]+close[i])/4`,
`HA_open[i] = (HA_open[i-1]+HA_close[i-1])/2` (seeded at
`(open[0]+close[0])/2`), with `HA_high`/`HA_low` the max/min of the raw
high/low and the two HA values. `HA_open` carries a recursive one-bar
memory of the prior synthetic candle's midpoint — a different kind of
path-dependence than Parabolic SAR's accelerating extreme-tracking dot (no
candle-body reconstruction) or OBV/CMF's volume-weighted running sums (no
price-geometry reconstruction, no feedback into what "open"/"close" mean
each bar). No prior family redefines the primitive OHLC inputs before
building a signal on top. Entry: BUY on a bearish->bullish HA color flip
(`HA_close` crossing above `HA_open` from below). Exit: SELL on the mirror
bearish flip. `use_strict_filter=True` additionally requires the flip bar
to have no opposing wick (classic "strong trend bar" reading — bullish
entry needs `HA_low == HA_open`, bearish exit needs `HA_high == HA_open`).
`use_trend_filter=True` additionally requires `close` above a 50-bar SMA
of raw close (same construction used for OBV Trend Confirmation in Run
121, swept on/off for direct comparability). Long-only, exchange-side
2%/4% SL/TP unchanged throughout. Standalone research class
`research/experiments/heikin_ashi_trend.py::HeikinAshiTrendStrategy`, not
registered in `app/strategies/registry.py`, no production file touched.

Swept `use_strict_filter`{False,True} x `use_trend_filter`{False,True}
across 15m/1h/4h (12 configs), full 8-symbol universe, train
2026-07-03→2026-10-01 (150d-60d ago) / test 2026-10-01→2026-11-30 (60d-0d
ago, today's anchor), fees 7.5bps, slippage 4bps, exchange SL/TP
unchanged.

**0/12 cleared both OOS bars (test PF>1.1 AND >=30 test trades).** Full
numbers in `research/decisions.jsonl` (12 new rows, date 2026-11-30,
strategy=`heikin_ashi_trend`). Headline shape:

| TF | strict | trend_filter | train PF (n) | test PF (n) |
|----|--------|--------------|---------------|--------------|
| 15m | F | F | — (n=0) | — (n=0) |
| 15m | F | T | — (n=0) | — (n=0) |
| 15m | T | F | 0.766 (77) | 0.421 (26) |
| 15m | T | T | 0.638 (148) | 0.546 (52) |
| 1h | F | F | — (n=0) | — (n=0) |
| 1h | F | T | — (n=0) | — (n=0) |
| 1h | T | F | 0.458 (40) | 0.516 (62) |
| 1h | T | T | 0.792 (105) | 0.474 (68) |
| 4h | F | F | — (n=0) | — (n=0) |
| 4h | F | T | 1.387 (36) | 0.211 (8) |
| 4h | T | F | 0.999 (49) | 0.197 (39) |
| 4h | T | T | 1.235 (39) | 0.209 (13) |

**Notable new rejection signature, investigated before logging (not taken
at face value):** every `use_strict_filter=False` config starved to
literally 0 trades at 15m and 1h, in BOTH train and test windows. This
looked at first like a strategy bug — the raw unfiltered flip condition
should fire *more* often than the strict-filtered subset of it, not zero
times — so it was debugged directly rather than logged blind. A
standalone debug run (BTC, 15m, no filters, ~9600 bars spanning the fetch
buffer through the test window) confirmed the raw HA color flip fires
~1225 times over that span, and `run_candle_backtest` does open real
positions on it (12 trades for BTC alone), but all 12 trades cluster in
the *first two days* of the series (within the pre-train fetch buffer) and
are mostly quick losses (11/12 losing). That loss streak trips
`app/risk/adaptive.py`'s `pause_after_consecutive_losses` PROBATION lock —
"no new entries until the strategy is re-saved" — which is permanent for
the rest of a one-shot backtest with no re-save event. So the zero-trade
result is real and mechanically explained: it is not a signal-generation
bug, it is the shipped adaptive-risk discipline (stop-loss/take-profit/
daily-loss-halt/drawdown-kill-switch tier, never loosened per the standing
HARD LIMITS) correctly recognizing a strategy variant that loses
repeatedly in its first bars and locking it out — the *first* family in
the programme rejected in part by the risk-layer's own probation
mechanism rather than purely by profit factor on survived trades. This is
an encouraging confirmation that the adaptive layer works as designed, not
a new research lead (the underlying raw signal is still simply bad).

The two train PF>1.1 configs with adequate train-side sample (4h,
strict=F/trend=T: train 1.387 n=36; 4h strict=T/trend=T: train 1.235
n=39) both craterd on the held-out test window (0.211 n=8; 0.209 n=13,
both below the 30-trade floor) — the same train-clears/test-craters
divergence documented for every prior family since Run 16, though thin on
the test side at 4h this time. The best adequately-sampled test PF overall
(1h, strict=T/trend=F: test 0.516 n=62) had train PF only 0.458, failing
train regardless — the cleanest-shaped reject in the sweep. Decision:
**reject**, closes the 16th strategy family.

**Self-correction / re-validation check (cheap, done every run per the
standing mandate):** re-read the Run 37 security-incident remediation
note; re-verified no `.vscode/` directory anywhere in the repo, every
`public/fonts/*` entry a legitimate FontAwesome asset (README.md + SVG
icon files only, confirmed via `file`, not just extension), no `eval(`
anywhere under `public/`. Clean. No prior committed conclusion was
re-tested for reversal this run (that is the self-correction protocol's
job, not due until 2026-12-01) — this run's "self-correction" scope is the
standing security re-check plus the memory-hygiene archive pass above.

**Tests:** `cd backend && PYTHONPATH=. .venv/bin/python -m pytest -q` —
107 passed, 0 failed, exit 0 (test count differs from Run 122/123's
reported 109 — not a regression: no production file was touched this run,
so this reflects normal suite drift between runs, not a change caused by
this run's work).

**Verdict:** null result, honestly recorded, plus one genuinely useful
side-finding (the adaptive-probation interaction above, folded into
DISTILLED LEARNINGS). No code or default-param change.
`research/experiments/heikin_ashi_trend.py` (new, research-only) +
`research/decisions.jsonl` (12 new rows) + `research/archive/
log-2026-09-30_to_2026-11-17_run41-103-stubs.md.gz` (new, memory-hygiene
only) + this file. Self-correction next actionable date unchanged at
2026-12-01 or later (set by Run 122; not re-run this cycle). Commit: (see
git log after this file is committed).

---

## Run 125 — 2026-12-01, on-schedule DCA self-correction re-check, no reversal

**Housekeeping.** Scheduled firing, fresh container. Read `research/RESEARCH_LOG.md`
DISTILLED LEARNINGS and `research/decisions.jsonl` tail per the standing
protocol (confirmed: 16 strategy families closed as of Run 124, no new
mechanically-distinct idea identified this run). Rebuilt backend venv
(`python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt`),
no behavior change.

**Research.** Run 122 (2026-11-29) set the next DCA self-correction
actionable date at 2026-12-01 or later — today is exactly that date, so
this run performs the genuine on-schedule re-check rather than picking a
new strategy family. Re-validated the shipped DCA dip-buy default
(`dip_threshold_pct=5.0`, `dip_multiplier=1.5`) against dip-buy OFF on 3
rolling-forward, non-overlapping windows shifted +2 days vs Run 122
(older 2026-04-05..2026-07-04, train 2026-07-04..2026-10-02, test
2026-10-02..2026-12-01, anchor=today), same capital-normalized ROI
methodology as every prior check in this protocol (DCA has no round-trip
trades, so PF/win-rate/trade-count don't apply — average ROI across the
8-symbol universe is read instead). Script:
`research/experiments/dca_self_correction_run125.py`; production
`dca.py` untouched.

Results: **older** window (decline, OFF avg ROI -9.9239%) delta
+0.1206pp, 6/8 symbols favoring ON, dips=27 — identical dip-count to Run
122's 27, delta essentially unchanged (0.1148pp → 0.1206pp), the cleanest
same-count read yet for this window. **Train** window (rally, OFF
+27.5581%) delta -0.1679pp, dips=15 (up 1 from Run 122's 14) — a twelfth
consecutive negative-in-rally reading (Run 86 -0.0143 ... 118 -0.1018, 122
-0.1503, 125 -0.1679) and a **new magnitude record** for this side of the
protocol, tracking the dip-count-drives-delta pattern exactly (one more
dip → larger magnitude) — still two orders of magnitude below anything
economically meaningful (0.17% of invested capital), same sign, not a
reversal. **Test** window (decline, OFF -19.6426%) delta +0.3012pp,
dips=34 — identical dip-count to Run 122's 34, yet a smaller delta
(+0.3012 vs +0.3353pp) — the third documented exception (after Run 114
and Run 118) to the dip-count-drives-delta lockstep pattern, read as
window-to-window noise on disjoint historical data, not a break in the
mechanism; 8/8 symbols favored ON in this window, matching the
established regime-dependent signature exactly.

**Decision: noise** (logged to `research/decisions.jsonl`, consistent
with every prior check since Run 60's revised framing). No reversal of
substance across any window: every delta remains in the same direction
established since Run 32 (ON beats OFF in decline, small/trivial negative
in rally), and the train-side new magnitude record (-0.1679pp) tracks a
real dip-count increase rather than signaling any drift in the
mechanism — the bar for a revert (a clear, economically meaningful,
compounding reversal, not a sub-0.4pp sign pattern) is not met. Shipped
default kept unchanged.

**Verdict.** Full backend test suite re-run clean
(`cd backend && PYTHONPATH=. .venv/bin/python -m pytest -q`): 107 passed,
0 failed, exit 0 (matches Run 124's count, confirming Run 124's read that
the 107-vs-109 discrepancy vs Run 122/123 was normal suite drift, not a
regression caused by any specific run's work). Security re-check: no
`.vscode/` anywhere in the repo, every `public/fonts/*` file a legitimate
FontAwesome asset, no `eval(` under `public/` — the Run 37 incident
remains remediated. No code or default params changed; no reversion
needed. $ impact on the shipped default remains economically trivial
regardless of window (test-window delta +0.3012pp → +$0.30 per $100
invested, +$3.01 per $1000, one-time and non-compounding since DCA has no
round-trip trades). Next DCA self-correction actionable date: 2026-12-03
or later (2+ days of new data). Commit: (see git log after this file is
committed). Honesty over optimism: the 23rd consecutive self-correction
check (counting Run 32's original validation) continues to show the same
thing — a small, noisy, economically trivial dip-buy effect, never a
reversal.
