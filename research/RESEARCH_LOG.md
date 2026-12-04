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

**130 runs, ~628+ configs, one standing positive finding (DCA dip-buy,
already shipped), zero adopted signal changes.** Full narrative for Run
1-123 is archived (see the archive-index paragraph and the "Run N-M —
archived" stub sections below); Run 124-130 are below in full. The
DISTILLED LEARNINGS block just below was rewritten in Run 36 to be a
compact index of *conclusions*, not a re-derivation — see
`research/decisions.jsonl` and the archived run sections for full evidence
on any closed item.

---

## DISTILLED LEARNINGS (read this first; refreshed every run)

**Headline: no robust, generalizing edge has been found in 130 runs / ~628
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
All 20 tried are rejected at every TF swept (mostly 1h/4h, full 1m-4h sweep
for the first 3). Condensed Run 128 (memory-hygiene pass — full
per-family prose for Run 112-127 preserved verbatim in
`research/archive/` per the run-section pointers below; nothing lost, only
narrative repetition trimmed): **trend_momentum** (EMA-cross+RSI+MACD,
best train PF ever 0.99@15m); **mean_reversion** (BB+RSI, chronic
train-clears/test-fails regime-luck signature, reproduced on 10+
orthogonal levers since Run 16); **grid** (range ladder — a directional
bet in disguise, `flatten_on_stop=False` trade-PF is an accounting
artifact — read account-level return for that mode); **Donchian
breakout** (fixed N-period channel, cleanest reject in the programme, win
rates 4-38%); **Supertrend** (ATR-adaptive trailing band, same whipsaw
failure as Donchian); **Capitulation Wick Reversal** (candlestick-shape+
volume, 12/12 reject); **BB-width squeeze breakout** (volatility-
contraction precondition — the programme's one TEST+3rd-window
double-clear while TRAIN failed, resolved as noise via per-symbol
breakdown, 3-18 trades/symbol); **Price-vs-RSI Bullish Divergence** (0/8
cleared); **Ichimoku Cloud** (Run 112, Tenkan/Kijun+Senkou-cloud filter,
first multi-line confluence construction, 10/10 rejected on TRAIN alone,
best train PF only 0.965@4h); **VWAP Band Reversion** (Run 113,
volume-weighted VWAP+deviation band, first volume-weighted price-*level*
construction, 0/36, best adequate pair train PF 1.702/n=73 → test
0.547/n=109); **Keltner Channel Breakout** (Run 116, EMA±ATR*mult
BREAKOUT, 0/36, 1h mult=2.0-2.5 set an all-time train-PF record
1.74-1.97/n=142-198 while 1h test PF collapsed to 0.08-0.23, sharpest
train/test divergence recorded); **Stochastic RSI Crossover** (Run 117,
RSI through stochastic %K/%D, first 2nd-order RSI-oscillator, 0/12, best
adequate train PF 1.167-1.225@15m → test 0.396-0.457); **Parabolic SAR
Stop-and-Reverse** (Run 120, Wilder's accelerating dot flip, first
stateful accel-memory construction, 0/24, best train only 0.976@1h);
**OBV Trend Confirmation** (Run 121, cumulative volume-flow line vs its
own MA, first pure volume-direction construction, 0/18, train PF never
reached 1.1 even with trend filter, 0.513-0.631@4h); **Chaikin Money
Flow** (Run 123, bounded [-1,1] volume-weighted close-location
oscillator, first intrabar-close-location construction, 0/12, best train
PF 1.564@4h → test 0.331); **Heikin-Ashi Trend Flip** (Run 124,
reconstructs candles themselves before signaling, first
candle-reconstruction family, 0/12 — also the first family partly
rejected by the shipped adaptive-risk PROBATION lock itself on the
unfiltered variant, confirmed not a bug via debug run; best train
PF 1.387@4h → test 0.211); **CCI band-cross-back** (Run 126,
MAD-normalized typical-price oscillator fading from extremes, first
MAD-normalized construction, 0/12, best train PF 1.597@1h/n=146 → test
0.282/n=88); **Awesome Oscillator** (Run 127, unbounded SMA-of-
median-price difference, first zero-dispersion-normalization
construction, 0/12, didn't even clear the train side, best train PF only
1.029@4h); **Aroon Indicator** (Run 129, time-since-N-period-high/low
construction — bounded [0,100] by bar-count arithmetic rather than any
dispersion statistic, the first family built on elapsed-time-since-extreme
rather than price/volume level; crossover vs threshold entry framings,
0/24, best train PF 1.169@4h/n=46 → test 0.175/n=46, and uniquely low win
rates throughout the whole sweep, 3-42%, vs typically-higher-but-still-
losing win rates in most prior families); **Linear Regression Channel**
(Run 130, OLS least-squares trend-line fit over a trailing window with a
residual-stddev band, the first construction using a least-squares fit
rather than a moving average or raw rolling-high/low level as its center
line, and the first dispersion statistic based on fit residuals rather
than price-around-an-average, ATR, or MAD; reversion vs breakout entry
framings on the same channel, 0/16, set new train-PF records for the
programme at 4h (breakout, period=50, k=2.0: TRAIN pf=1.889/n=79 → TEST
pf=0.0/n=6; period=50, k=1.5: TRAIN pf=1.818/n=111 → TEST pf=0.177/n=13)
while every test side on an adequately-sized config still collapsed to
0.08-0.37). Generalization (20/20 families): the over-arbitraged-at-7.5bps
train-clears/test-craters failure mode is independent of dispersion
statistic (none/stddev/ATR/MAD/OLS-residual), price input (close/median/
typical/4-way-OHLC/volume-weighted), entry framing (fade/breakout/
trend-follow/divergence/candle-reconstruction), whether the signal reads
price LEVEL at all (Aroon reads only elapsed bars since an extreme), and
now also independent of whether the trend line itself is a moving average
or a least-squares fit (Linear Regression Channel is the first to use the
latter). 1m/5m are catastrophic at any strategy (fee drag dominates, PF 0.01-0.09@1m).
1d starves trend_momentum/mean_reversion on trade count; grid@1d has no
economically meaningful return.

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
mechanism break) and **ticked down once more at Run 128** (+0.2581pp,
dip-count *again unchanged* at 34 vs Run 125 — a FOURTH exception, and the
second **consecutive** one on this side: two checks running now with an
identical test-side dip-count (34) yielding two different deltas,
strengthening the read that dip-count is a strong but imperfect proxy, not
an exact determinant) — always in the *same* direction (ON beats OFF) the
shipped default was built on, always a one-time, non-compounding fraction
of a percent of invested capital, never a reversal. Train-window (rally)
deltas have independently run negative for thirteen straight checks (Run
86 through 128: -0.0143pp to -0.1679pp, the magnitude record still held by
**Run 125** at -0.1679pp; **Run 128** ticked back down to -0.1558pp at an
*unchanged* dip-count of 15 vs Run 125 — the first documented exception on
the train side specifically, mirroring the test-side pattern and
confirming the same-dip-count-can-still-shift-delta finding holds on both
sides of the protocol, not just the test window), still two orders of
magnitude below anything economically meaningful. **No reversal across 24
checks (Run 32-128); shipped default kept unchanged throughout. Next
actionable date: 2026-12-05 or later** (set by Run 128). See
`research/archive/log-2026-10-22_to_2026-10-27_run67-75.md.gz` (Run
67-75), `log-2026-10-28_to_2026-10-31_run76-80.md.gz` (Run 76-80),
`log-2026-11-04_to_2026-11-09_run86-88.md.gz` (Run 86-88),
`log-2026-11-09_to_2026-11-10_run89-91.md.gz` (Run 89-91),
`log-2026-11-11_to_2026-11-14_run92-97.md.gz` (Run 92-97),
`log-2026-11-14_to_2026-11-17_run98-103.md.gz` (Run 98-103) for full
per-run narrative; Run 104-114 are below in full.

### Where this programme stands
Every concretely-scoped axis — 20 strategy families (Linear Regression
Channel closed Run 130, the first construction to use a least-squares fit
as its center line rather than any moving average or raw rolling-high/low
level, and the first dispersion statistic based on OLS-fit residuals;
Aroon Indicator closed Run 129, the first construction built on elapsed
time since an extreme rather than any price/volume level; Awesome Oscillator
closed Run 127, the first construction with no dispersion-statistic
normalization at all and the first to use median price as its input; CCI
band-cross-back closed Run 126, the first construction normalized by mean
absolute deviation rather than stddev or ATR; Heikin-Ashi Trend Flip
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

## Run 121-123 — archived

See `research/archive/log-2026-11-28_to_2026-11-30_run121-123.md.gz` (Run 121
OBV Trend Confirmation, Run 122 on-schedule DCA self-correction re-check no
reversal, Run 123 Chaikin Money Flow — all decisive rejects, zero adopted
changes. Every conclusion already folded into the DISTILLED LEARNINGS block
above; archived purely for file size (RESEARCH_LOG.md had grown past the
~40KB soft guideline again by Run 126).

---

## Run 124-127 — archived

See `research/archive/log-2026-11-30_to_2026-12-02_run124-127.md.gz` (Run 124 Heikin-Ashi Trend Flip, Run 125 on-schedule DCA self-correction re-check no reversal, Run 126 CCI Band Cross, Run 127 Awesome Oscillator — all decisive rejects / no-reversal, zero adopted changes. Every conclusion already folded into the DISTILLED LEARNINGS block above; archived purely for file size — RESEARCH_LOG.md had grown past the ~40KB soft guideline again by Run 128, and this memory-hygiene pass also condensed the DISTILLED LEARNINGS strategy-families paragraph to drop repetitive connective prose while keeping every family, run number, and reject number).

---

## Run 128 — 2026-12-03, on-schedule DCA self-correction re-check, no reversal

**Housekeeping.** Scheduled firing, fresh container. Found repo `HEAD`
detached three commits ahead of local `main` (`fce3164`, Run 127's commit;
`6f176ad` Run 126; `c221a5b` Run 125 — none had been fast-forwarded into
`main` or pushed to `origin` by prior sessions, the same recurring pattern
as Run 109/111/119/126). Fixed: `git checkout main && git merge --ff-only
fce3164 && git push origin main` — `origin/main` now carries Run 125-127's
work; no commits lost. Read `research/RESEARCH_LOG.md` DISTILLED LEARNINGS
and `research/decisions.jsonl` tail per the standing protocol: 18 strategy
families closed as of Run 127, next DCA self-correction actionable date
2026-12-03 — **today, exactly due** — so this run performs the genuine
re-check rather than picking a new strategy family. Rebuilt backend venv
(`python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt`),
no behavior change. `decisions.jsonl` at 133 entries after this run's
addition, still under the 250-entry rotation trigger, so
`research/rotate_archive.py` was a no-op this run (checked, not forced).
Memory-hygiene pass: `RESEARCH_LOG.md` had grown to ~64KB after this
run's own addition, well over the ~40KB soft guideline, with only 5
full-text run sections (124-128) and the rest already stub pointers — so
instead of another stub-archive pass, this run (a) condensed the
DISTILLED LEARNINGS "Closed — strategy families" paragraph (lines 39-241
previously) to drop repetitive "distinct from X because Y" connective
prose while keeping every family name, run number, swept-config count,
and the key train/test PF+n reject numbers, and (b) archived Run
124-127's full sections (already condensed in (a), nothing new lost) to
`research/archive/log-2026-11-30_to_2026-12-02_run124-127.md.gz`. Net:
~64KB → ~31KB, zero conclusions dropped (verified the archive's
decompressed content byte-matches the extracted original text before
replacing it with the pointer stub).

**Research.** Standing self-correction protocol: DCA dip-buy ON-vs-OFF
re-check, `research/experiments/dca_self_correction_run128.py`, same
capital-normalized-ROI methodology as every prior check (Run
4/14/27/32/.../122/125). All 3 windows shifted forward +2 days vs Run 125
(older 2026-04-07..2026-07-06, train 2026-07-06..2026-10-04, test
2026-10-04..2026-12-03, anchor=today). Full numbers in
`research/decisions.jsonl` (1 new entry, date 2026-12-03,
`strategy: dca`).

Older window delta **+0.1187pp**, dips=27 (identical dip-count to Run
125's 27), win-fraction 6/8. Train window (rally, OFF +26.3700%) delta
**-0.1558pp**, dips=15 (identical dip-count to Run 125's 15) yet a
*smaller* magnitude than Run 125's record -0.1679pp — the first
documented dip-count-drives-delta exception on the train side specifically
(win-fraction 0/8, matching the regime signature exactly) — still a
THIRTEENTH consecutive negative-in-rally reading, two orders of magnitude
below anything economically meaningful. Test window (decline, OFF
-19.5586%) delta **+0.2581pp**, dips=34 (identical dip-count to Run 125's
34) yet again a *smaller* delta than Run 125's +0.3012pp — the SECOND
CONSECUTIVE exception on the test side (Run 125 itself vs Run 122 was the
first), win-fraction 7/8 — a TWELFTH consecutive positive-in-decline
reading, unchanged sign. Notable: this run is the cleanest instance yet of
the dip-count-proxy limit — all three windows matched Run 125's dip-count
exactly (27/15/34) while every single delta moved down slightly, showing
that an identical *count* of dip-buys does not guarantee an identical
*delta* (the window shifted +2 days, so the specific dip-days firing
differ even though the count matches). Read as window-to-window noise on
disjoint historical data, not a mechanism break: dip-count remains a
strong but imperfect proxy, not an exact determinant, and the sign/rough
magnitude of every reading is unaffected.

**Decision: noise** (no reversal, no action). Every delta remains in the
same direction established since Run 32 (ON beats OFF in decline,
small/trivial negative in rally). The bar for a revert — a clear,
economically meaningful, compounding reversal, not a sub-0.3pp sign
pattern — is not met. Shipped default (`dip_threshold_pct=5.0,
dip_multiplier=1.5`) kept unchanged.

**Verdict.** Full backend test suite re-run clean (`cd backend &&
PYTHONPATH=. .venv/bin/python -m pytest -q`): 107 passed, 0 failed, exit 0
(matches Run 124/127's count). Security re-check: no `.vscode/` anywhere
in the repo, no `eval(` under `public/` — the Run 37 incident remains
remediated. No production code or default params changed this run
(research-only script, `dca.py` untouched); no revert needed. $ impact on
the shipped default remains economically trivial regardless of window
(test-window delta +0.2581pp → +$0.26 per $100 invested, +$2.58 per
$1000, one-time and non-compounding since DCA has no round-trip trades).
Next DCA self-correction actionable date: **2026-12-05 or later** (2+ days
of new data). Commit: (see git log after this file is committed). Honesty
over optimism: the 24th consecutive self-correction check (counting Run
32's original validation) continues to show the same thing — a small,
noisy, economically trivial dip-buy effect, never a reversal, and this
run's simultaneous same-dip-count/different-delta exception on *both*
sides of the protocol sharpens rather than weakens that "noisy, not a
mechanism" read.

---

## Run 129 — 2026-12-03, Aroon Indicator (new strategy family), decisive reject

**Housekeeping.** Scheduled firing, fresh container. Found repo `HEAD`
detached four commits ahead of local `main` (Run 125-128's commits never
fast-forwarded into `main` or pushed to `origin` by the prior session —
the same recurring pattern as Run 109/111/119/126/128). Fixed:
`git branch -f main <HEAD> && git checkout main && git push origin main`
— `origin/main` now carries Run 125-128's work; no commits lost. Read
`research/RESEARCH_LOG.md` DISTILLED LEARNINGS and the tail of
`research/decisions.jsonl` per the standing protocol: 18 strategy families
closed as of Run 128, next DCA self-correction actionable date
2026-12-05 — **not yet due** — so this run tests a new strategy family
rather than repeating the self-correction check. Rebuilt backend venv
(`python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt`),
no behavior change.

**Research.** Picked the **Aroon Indicator** (Tushar Chande) as the 19th
mechanically distinct family: AroonUp/AroonDown read only the elapsed bar
count since the most recent N-period high/low, bounded [0,100] by the
bar-counting arithmetic itself — no prior family in the programme is built
on a time-since-extreme measure rather than a price- or volume-LEVEL
statistic (Donchian, the closest relative, reads the *level* of the same
rolling high/low channel, not how recently each edge was set).
`research/experiments/aroon_indicator.py` (standalone, not registered in
`app/strategies/registry.py`, no production files touched). Swept
period∈{14,25} × mode∈{crossover: AroonUp crosses above AroonDown,
threshold: AroonUp≥70 and AroonDown≤30} × trend_filter∈{False,True} ×
timeframe∈{15m,1h,4h} = 24 configs, same train/test split, universe, fees,
and anti-noise bar as every prior family test. Full numbers in
`research/decisions.jsonl` (24 new entries, `strategy: aroon_indicator`)
and `research/experiments/aroon_indicator_run129_output.json`.

**Result: 0/24 cleared both OOS bars.** Best train-side config was 4h
period=25 threshold/no-trend-filter: TRAIN pf=1.169/n=46 (the only train
PF to clear 1.1 in the whole sweep) → TEST pf=0.175/n=46 — the same
train-clears/test-craters divergence seen in every prior family. One
15m/period=14/threshold/trend_filter=True config showed TEST pf=1.395, but
on only 7 test trades (TRAIN pf=0.03, decisively failing on the train side
too) — classic small-sample noise, not a signal. Win rates were uniformly
low across the entire sweep (3-42%, median ~25%), markedly lower than most
prior families' near-miss configs (which often had 30-45% win rates with
a few large winners) — Aroon's bar-count signal fires more false starts
per real trend change than price-magnitude signals do, a new qualitative
observation worth keeping even though the quantitative conclusion is the
same reject.

**Decision: reject** (all 24 configs). Rationale: fails the standard
anti-noise bar by a wide margin on every config that has adequate sample
size; the one test-side PF>1.1 reading is on too few trades to mean
anything and is contradicted by a failing train side. No new mechanism
avoids the over-arbitraged-at-7.5bps failure mode — this generalizes the
finding to a construction with no price-magnitude or volume term
whatsoever, the most mechanically distinct family tried yet.

**Verdict.** Full backend test suite re-run clean (`cd backend &&
PYTHONPATH=. .venv/bin/python -m pytest -q`): all tests passed, exit 0.
Security re-check: no `.vscode/` anywhere in the repo, no `eval(` under
`public/` — the Run 37 incident remains remediated.
`research/rotate_archive.py` run: 157 entries, still under the 250-entry
rotation trigger, no-op this run. `RESEARCH_LOG.md` at ~37KB after this
section, still under the ~40KB soft guideline — no archive pass needed
this run. No production code or default params changed (research-only
script, nothing in `app/` touched); no revert needed. Commit: (see git log
after this file is committed). Honesty over optimism: a 19th consecutive
mechanically-distinct-family reject, with zero surviving candidates
anywhere in the programme — the only standing positive finding remains
DCA's already-shipped dip-buy feature, re-validated on its own schedule
(next check due 2026-12-05 or later).

---

## Run 130 — 2026-12-04, Linear Regression Channel (new strategy family), decisive reject

**Housekeeping.** Scheduled firing, fresh container. Found repo `HEAD`
detached six commits ahead of local `main` (Run 125-129's commits never
fast-forwarded into `main` or pushed to `origin` by the prior session —
the same recurring pattern as Run 109/111/119/126/128/129). Fixed:
`git checkout main && git merge --ff-only 2429813 && git push origin main`
— `origin/main` now carries Run 125-129's work; no commits lost. Read
`research/RESEARCH_LOG.md` DISTILLED LEARNINGS and the tail of
`research/decisions.jsonl` per the standing protocol: 19 strategy families
closed as of Run 129, next DCA self-correction actionable date 2026-12-05
— **not yet due** (today is 2026-12-04) — so this run tests a new
strategy family rather than repeating the self-correction check. Built
backend venv fresh (`python3 -m venv .venv && .venv/bin/pip install -q -r
requirements.txt`), no behavior change.

**Research.** Picked the **Linear Regression Channel** as the 20th
mechanically distinct family: an OLS least-squares line fit to the
trailing `period` closes each bar (closed-form slope/intercept via the
standard rolling-sums formula, no lookahead — each bar's fit only uses
bars `<= i`), with a band = fit-residual stddev × `k`. No prior family in
the programme derives its center line from a least-squares fit (every
moving-average family uses SMA/EMA; Donchian/Supertrend/Aroon read the raw
level or elapsed-time of a rolling high/low) or uses fit-residual
dispersion as its band width (vs price-around-SMA for Bollinger, ATR for
Keltner/Supertrend, MAD for CCI). `research/experiments/
linear_regression_channel.py` (standalone, not registered in
`app/strategies/registry.py`, no production files touched). Swept
period∈{20,50} × k∈{1.5,2.0} × mode∈{reversion: buy a dip to the lower
band within an uptrend (slope>0), exit at the fitted line; breakout: buy a
break above the upper band within an uptrend, exit when price falls back
through the fitted line} × timeframe∈{1h,4h} = 16 configs (15m skipped
this run — the rolling OLS fit is a Python-loop computation per bar,
O(period) per bar, and 15m's ~4x bar count over the same calendar window
wasn't worth the runtime given every other family's 15m results have
tracked 1h/4h's conclusion directly). Same train/test split, universe,
fees, and anti-noise bar as every prior family test. Windows shifted +1
day vs Run 129 (today=2026-12-04): train 2026-07-07..2026-10-05, test
2026-10-05..2026-12-04. Full numbers in `research/decisions.jsonl` (16 new
entries, `strategy: linear_regression_channel`).

**Result: 0/16 cleared both OOS bars.** This family set new all-time
train-PF records for the whole programme: 4h breakout period=50 k=2.0
TRAIN pf=1.889/n=79 (highest train PF recorded in 130 runs) and k=1.5
TRAIN pf=1.818/n=111 (highest train PF on an adequate-sample config, i.e.
not just a thin outlier) — yet both test sides collapsed completely (k=2.0
TEST pf=0.0/n=6, too thin to be decisive alone but zero wins out of 6;
k=1.5 TEST pf=0.177/n=13, also thin but decisively negative). The best
adequately-sized (n>=30 both sides) pair was 1h period=50 k=2.0 breakout:
TRAIN pf=1.245/n=181 → TEST pf=0.295/n=33 — still a decisive craters-on-
test result, and the sharpest train/test divergence on a genuinely
large-sample config recorded since Keltner Channel Breakout (Run 116).
Every reversion-mode config also failed outright: best reversion train PF
was 4h period=50 k=2.0 at 1.451/n=64 → test 0.228/n=23. No config cleared
even the train-side bar with an adequate test-side sample at the same
time — the one pattern consistent with every prior family.

**Decision: reject** (all 16 configs). Rationale: fails the standard
anti-noise bar by a wide margin on every adequately-sized config, and sets
the programme's highest-ever train PF while doing so — the strongest
train-side confirmation yet that this failure mode tracks *how well a
construction can fit the train window's regime*, not whether it has found
real predictive structure. A least-squares trend fit is, almost by
definition, the best-possible in-sample fit to a price path of any
construction tried so far (minimizing squared residuals is literally what
OLS optimizes for), which is exactly why it produced the biggest train/test
gap: fitting the train window better than every moving-average or
rolling-high/low construction before it bought no out-of-sample edge at
all. Generalizes the over-arbitraged-at-7.5bps finding to a construction
whose center line is a statistical fit rather than any kind of moving
average or price-level read — the 20th mechanically distinct construction
to hit the exact same wall.

**Verdict.** Full backend test suite re-run clean (`cd backend &&
PYTHONPATH=. .venv/bin/python -m pytest -q`): 111 passed, 0 failed, exit
0. Security re-check: no `.vscode/` anywhere in the repo, no `eval(`
under `public/` — the Run 37 incident remains remediated.
`research/rotate_archive.py` run: 173 entries, still under the 250-entry
rotation trigger, no-op this run. `RESEARCH_LOG.md` at ~41KB after this
section, just over the ~40KB soft guideline — flagged for the next run's
memory-hygiene pass rather than archived here (no urgency; only ~1KB over).
No production code or default params changed (research-only script,
nothing in `app/` touched); no revert needed. Commit: (see git log after
this file is committed). Honesty over optimism: a 20th consecutive
mechanically-distinct-family reject — and the one that pushed train-side
fit quality to its highest point yet in the programme while still
cratering on held-out data, the clearest illustration so far that
in-sample fit quality and out-of-sample edge are not the same thing at
7.5bps fees on these majors. The only standing positive finding remains
DCA's already-shipped dip-buy feature, re-validated on its own schedule
(next check due 2026-12-05 or later).
