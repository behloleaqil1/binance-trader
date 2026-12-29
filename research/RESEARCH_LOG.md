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

**173 runs, ~1013 configs, one standing positive finding (DCA dip-buy,
already shipped), zero adopted signal changes.** Full narrative for Run
1-123 is archived (see the archive-index paragraph and the "Run N-M —
archived" stub sections below); Run 159-173 are below in full (Run 158
further consolidated to a stub this run to hold the "~15 runs kept in
full" floor). The
DISTILLED LEARNINGS block just below was rewritten in Run 36 to be a
compact index of *conclusions*, not a re-derivation — see
`research/decisions.jsonl` and the archived run sections for full evidence
on any closed item.

---

## DISTILLED LEARNINGS (read this first; refreshed every run)

**Headline: no robust, generalizing edge has been found in 173 runs / ~1013
configs, across two disjoint historical eras (2025-2026 and 2023), two
disjoint 8-symbol universes, and every TF from 1m-1d.** Simple OHLCV
signals (price-level/band, moving-average, price-shape, volume/cross-symbol,
calendar/session-time, oscillator-divergence) on these majors are
over-arbitraged at 7.5bps fees — near-breakeven setups go negative. This
now also covers multi-timeframe (higher-TF-confirmation) and cross-sectional
market-breadth constructions, not just single-resolution signals. The one
positive, mechanically-explicable, already-shipped finding is **DCA's
dip-buy feature** — not a new adopted change. Full evidence for everything
below lives in `research/decisions.jsonl` (active + `research/archive/*.gz`)
and the archived run-section prose; this block states conclusions only.

### Closed — strategy families (do not re-test without a materially new signal)
All 61 tried are rejected at every TF swept (mostly 1h/4h, full 1m-4h sweep
for the first 3). One line each below — full per-family construction
detail and numbers are preserved verbatim in `research/decisions.jsonl`
and the archived run-section prose pointed to further down this file;
nothing lost here, only narrative repetition trimmed (condensed Run 136):

- **trend_momentum** (EMA-cross+RSI+MACD): best train PF ever 0.99@15m.
- **mean_reversion** (BB+RSI): chronic train-clears/test-fails regime-luck
  signature, reproduced on 10+ orthogonal levers since Run 16.
- **grid** (range ladder): a directional bet in disguise;
  `flatten_on_stop=False` trade-PF is an accounting artifact.
- **Donchian breakout**: cleanest reject in the programme, win rates 4-38%.
- **Supertrend** (ATR-adaptive trailing band): same whipsaw failure as
  Donchian.
- **Capitulation Wick Reversal** (candlestick-shape+volume): 12/12 reject.
- **BB-width squeeze breakout**: the programme's one TEST+3rd-window
  double-clear while TRAIN failed — resolved as noise (3-18 trades/symbol).
- **Price-vs-RSI Bullish Divergence**: 0/8 cleared.
- **Ichimoku Cloud** (Run 112, multi-line confluence): 10/10 TRAIN reject,
  best 0.965@4h.
- **VWAP Band Reversion** (Run 113, first volume-weighted price-level
  construction): 0/36, best adequate train 1.702/n=73 → test 0.547/n=109.
- **Keltner Channel Breakout** (Run 116, EMA±ATR BREAKOUT): 0/36, 1h
  mult=2.0-2.5 train-PF 1.74-1.97/n=142-198 → test collapsed 0.08-0.23.
- **Stochastic RSI Crossover** (Run 117, first 2nd-order RSI
  construction): 0/12, best adequate train 1.167-1.225@15m → test
  0.396-0.457.
- **Parabolic SAR Stop-and-Reverse** (Run 120, first stateful
  accel-memory construction): 0/24, best train only 0.976@1h.
- **OBV Trend Confirmation** (Run 121, first pure volume-direction
  construction): 0/18, train PF never reached 1.1, 0.513-0.631@4h.
- **Chaikin Money Flow** (Run 123, first intrabar close-location
  volume-pressure construction): 0/12, best train 1.564@4h → test 0.331.
- **Heikin-Ashi Trend Flip** (Run 124, first candle-reconstruction
  family, also the first partly rejected by the shipped adaptive-risk
  PROBATION lock itself — confirmed not a bug via debug run): 0/12, best
  train PF 1.387@4h → test 0.211.
- **CCI band-cross-back** (Run 126, first MAD-normalized construction):
  0/12, best train PF 1.597@1h/n=146 → test 0.282/n=88.
- **Awesome Oscillator** (Run 127, first zero-dispersion-normalization
  construction): 0/12, didn't even clear the train side, best train PF
  only 1.029@4h.
- **Aroon Indicator** (Run 129, first elapsed-time-since-extreme
  construction): 0/24, best train PF 1.169@4h/n=46 → test 0.175/n=46, and
  uniquely low win rates throughout (3-42%).
- **Linear Regression Channel** (Run 130, first least-squares-fit
  center line, first OLS-residual dispersion statistic): 0/16, set
  programme train-PF records at 4h (breakout k=2.0: train 1.889/n=79 →
  test 0.0/n=6; k=1.5: train 1.818/n=111 → test 0.177/n=13).
- **KAMA Trend Cross** (Run 131, first data-adaptive smoothing-speed
  construction): 0/8, unfiltered variant probation-starved in 3/4
  TF×er_period pairs; best train PF only 0.583@1h n=54.
- **Vortex Indicator Crossover** (Run 132, first cross-bar [rather than
  same-side] directional-movement construction): 0/9, cleanest "signal
  barely fires" reject — 5/9 configs zero trades on one or both sides;
  best adequate config train PF 0.513@4h/n=44 → test 0.083/n=7.
- **Money Flow Index band-cross** (Run 133, first RSI-formula-on-
  volume-weighted-input construction): 0/6, best-attendance config
  (1h/p=14) train PF 1.211/n=87 → test 0.367/n=92; p=25@1h set an
  all-time train-PF high-water mark among 30+-trade configs (2.053/n=31)
  → test still collapsed to 0.481/n=71.
- **Fisher Transform signal cross** (Run 134, first transcendental-
  nonlinearity oscillator, first self-vs-own-lag crossover framing): 0/9
  under production risk — the first family where the probation lock
  starves ALL configs (TRAIN n=0 universally); lock-disabled diagnostic
  confirms a decisive reject anyway (train PF never exceeds ~1.2, test
  collapses to 0.37-0.53 on an ample sample).
- **TRIX signal-line crossover** (Run 135, first rate-of-change-of-a-
  triple-cascaded-EMA construction): 0/9, probation lock did NOT starve
  this slower signal; only one config cleared train PF>1.1 (1h p=12,
  1.402) and it failed the trade-count floor (n=17) — test on that same
  config collapsed to 0.168/n=33 anyway.
- **Elder Force Index zero-cross** (Run 136, first raw-price-delta-
  times-volume construction): 0/9 under production risk — the most total
  starvation yet (TRAIN n=0 on literally all 9 configs, 6/9 TEST configs
  also n=0-1); lock-disabled diagnostic confirms a decisive reject
  regardless (PF never clears 0.72, win rate never exceeds ~26%, ample
  samples n=116-12692 across the sweep).
- **Ultimate Oscillator band-cross** (Run 137, first same-primitive-at-
  three-periods weighted-blend construction — BP/TR summed at 7/14/28,
  4:2:1 weighted, vs Ichimoku's multi-LINE confluence of structurally
  different lines): 0/9, best adequate-sample train PF 1.274@15m
  (p=10/20/40, n=53) → test collapsed to 0.676/n=52; classic Williams
  periods (7/14/28) never cleared train PF 1.1 at any TF.
- **Williams Alligator fan cross** (Run 138, first Wilder-SMMA [alpha=
  1/period, slower-decaying than EMA] AND first forward-time-displaced-line
  construction — Jaw/Teeth/Lips each plotted `offset` bars stale):
  0/9 (7 reject, 2 noise for a thin side), best adequate-both-sides config
  train PF only 1.063@1h (fib-scaled 21/13/8, n=99, just under the 1.1
  floor) → test 0.189/n=13; one config (4h, fast 8/5/3) did clear train
  PF>1.1 with n=60 but its held-out test window had only 5 trades (PF=0.0)
  — too thin to confirm or refute, logged `noise` not a win.
- **Coppock Curve zero-line cross** (Run 139, first linearly-weighted-MA
  [WMA, weights decay linearly rather than exponentially/uniformly] AND
  first sum-of-two-independent-raw-ROC construction): 0/9, train PF never
  reached 1.1 at any TF (best adequate-sample train 0.799@15m slow
  variant n=38, 0.728@4h classic n=70); the fast variant (p1=7/p2=5/
  wma=5) produced literally zero trades at both 15m and 1h on both train
  and test — the signal essentially never fires at that period
  combination, a "signal barely fires" shape matching Vortex (Run 132).
- **DMI +DI/-DI Crossover** (Run 140, first promotion of the
  directional-movement primitive from gate-only to a primary entry
  signal — distinct from the already-closed ADX(14) gate and from
  Vortex's cross-bar +VM/-VM): 0/9, 15m and 1h were severe "signal barely
  fires" cases (n=0-3 on most configs); only 4h fired adequately
  (n=20-68), best train PF just 0.865@period=28/n=59 → test 0.213/n=29,
  never approaching the 1.1 floor at any period/TF.
- **Stochastic Oscillator zone crossover** (Run 141, first raw-price
  RANGE-POSITION statistic promoted to a primary signal — distinct from
  Stochastic RSI's [Run 117] application of the same formula to RSI's
  OUTPUT rather than raw price): 0/9, two 4h configs (k=9/14) nominally
  cleared train PF>1.1 with n>=30 (1.122/n=39, 1.166/n=30) but both
  collapsed on test (0.076/n=37, 0.134/n=30) — the clearest train-clears/
  test-craters pair in the programme; 4h k=21 set the sweep's best train
  PF (1.929) but at n=19, below the trade-count floor — logged `noise`,
  and its test PF (0.364) failed anyway, reinforcing the noise read.
- **Chande Momentum Oscillator (CMO) zone-band crossover** (Run 142,
  first RAW UNSMOOTHED up/down-sum ratio construction — distinct from
  RSI/MFI's Wilder-smoothed running average, bounded symmetrically
  +/-100 around zero rather than 0-100): 0/9, best adequate-sample train
  config (4h, period=9, train PF 1.787/n=48, win% 58.33) → test
  collapsed to 0.204/n=62 — another clean train-clears/test-craters
  pair; no config cleared both bars, no config was even noise-filtered
  (every train-failing config also failed on trade count or PF, no
  thin-sample near-miss to flag).
- **Relative Vigor Index (RVI) signal-line crossover** (Run 143, first
  construction to use the OPEN price as a signal input at all — a
  candle-body-vs-range ratio (close-open)/(high-low), smoothed with a
  symmetric (1,2,2,1)/6 FIR filter on numerator and denominator before
  ratioing, plus a second FIR-smoothed signal line for the crossover):
  0/9 under production risk — probation lock starves TRAIN n=0 on all 9
  configs and TEST n=0 on 6/9 (the fast whipsaw entry racks up 6
  consecutive losses within the pre-TRAIN buffer window on 15m/1h at
  every period, and on TRAIN at every 4h period too); lock-disabled
  diagnostic confirms a decisive reject regardless — 15m/1h train PF
  never exceeds 0.75 on a very large sample (n=1566-6477), and all three
  4h configs show the clearest train-clears/test-craters shape in the
  diagnostic set (best: period=10, train PF 1.664/n=342 → test
  PF 0.546/n=269).
- **Elder Ray Index (Bull Power/Bear Power) zero-cross** (Run 144, first
  construction to compute TWO independent spread series [high-EMA,
  low-EMA] each crossing its OWN zero line, rather than one deviation
  statistic or a crossover between two lines): 0/9, no config reached an
  adequate sample with train PF>1.1 — best adequate-sample config (4h
  period=21, n=49/47 both sides) sat at breakeven (train PF 1.008 → test
  0.598); one thin 15m config (period=34, train PF 1.51/n=4) logged
  `noise`.
- **Consecutive Close-Streak Reversal** (Run 145, first pure run-length/
  Bernoulli-streak COUNTING construction with NO magnitude or dispersion
  input at all — distinct from Aroon's [Run 129] elapsed-bars-since-
  extreme scalar): BUY after N consecutive down closes, exit on first up
  close. 0/9, the fast streak_len=2/3 configs hit total probation-lock
  starvation (TRAIN/TEST n=0 at 15m/1h, 4h streak_len=2) exactly as
  documented for Fisher Transform/Force Index/RVI; lock-disabled
  diagnostics confirm a decisive reject regardless on huge samples
  (train PF never exceeds 0.63, e.g. 15m streak_len=2 diag TRAIN
  pf=0.151/n=8739). The one adequately-sampled production config with
  real trades on both sides (1h streak_len=5, train n=67/test n=144)
  failed decisively on train (pf=0.296) despite a near-breakeven test
  (pf=0.973) — no train-side support to even test, so the test number is
  moot.
- **Classic Floor-Trader Pivot Point S1 Bounce** (Run 146, first
  PERIOD-ANCHORED, piecewise-constant reference-level construction —
  PP/S1/R1 computed once from the PRIOR calendar day's (or ISO week's,
  for 4h) fixed H/L/C via the floor-trader formula and held static for
  the whole next period, distinct from every rolling every-bar-
  recomputed center line/band tried before it): BUY on close crossing
  up through S1, exit at PP or on a close back below S1. 0/3, the
  cleanest "no train support at any granularity" reject yet — best
  train PF only 0.584@4h/weekly (n=26), win rates 17-44% across the
  board; 1h/daily reached the largest sample (train n=39, test n=169,
  diagnostic n=307-328) and still never approached the 1.1 floor on
  either side.
- **Opening Range Breakout (ORB)** (Run 147, first construction anchored
  to the CURRENT period's own first k bars rather than the prior
  period's fixed H/L/C [Pivot Points], and the first family with its
  own session-bound flatten-at-period-end exit): BUY on close breaking
  above the opening-range high, exit on close back below the
  opening-range low or at period end. 0/6, best train PF only 0.746@4h/
  weekly k=6 (n=83, this family's largest sample) → test craters to
  0.086/n=44 (win% 6.82, worst win rate in the sweep); every k_bars
  width tried (4/8@15m, 2/4@1h, 2/6@4h) failed decisively, and
  lock-disabled diagnostics on ample samples (n=296-893) confirm none
  of the rejects are probation-lock artifacts.
- **Ease of Movement (EMV) zero-cross** (Run 148, first DIVISION-based
  price/volume construction — distance_moved=midpoint delta DIVIDED by a
  volume-per-unit-range density term, vs every prior volume family's
  multiplication [Force Index] or ratio-of-sums [CMF/MFI] or direction-
  only cumsum [OBV]): 0/9, the one adequate-sample train-clearing config
  (4h period=34, train PF 1.182/n=88) collapsed to test PF 0.682/n=43 —
  this sweep's headline train-clears/test-craters pair; every other
  config either failed train outright or was starved to n=0 by the
  probation lock, with lock-disabled diagnostics (ample samples,
  n=480-4123) confirming train PF never exceeds 0.73 and test PF never
  exceeds 0.52 regardless of the lock.

- **Negative Volume Index (NVI) cross-over-its-own-SMA** (Run 149, first
  CONDITIONAL-UPDATE cumulative construction — volume GATES whether a
  percent-return compounds into the index at all [only on volume-down
  bars, holds exactly flat otherwise], rather than every prior volume
  construction which updates UNCONDITIONALLY every bar, scaled by
  magnitude/ratio/sign of volume): 0/6, 15m/period=50 and 1h/period=20
  and 4h/period=14 hit total probation-lock starvation (TRAIN n=0);
  the one adequate-sample diagnostic train-clearer (1h/period=50,
  lock-disabled train PF 1.052/n=555) collapsed to test PF 0.32/n=398 —
  across the full diagnostic sweep train PF never exceeded 1.052 and test
  PF never exceeded 0.579 regardless of TF/period/lock state.

- **Bullish/Bearish Engulfing Pattern Reversal** (Run 150, first TWO-BAR
  body-containment comparison construction — candle i's body must fully
  contain and reverse the immediately-prior candle's body
  [open_i<=close_{i-1}, close_i>=open_{i-1}], distinct from Capitulation
  Wick's single-candle wick+volume and RVI's FIR-smoothed open-vs-close
  ratio, and the first signal that compares a bar directly to the single
  immediately-prior bar's own OHLC rather than to a multi-bar rolling
  statistic): 0/9, no config cleared train PF>1.1 at any TF/body-filter
  (best adequate-sample train PF 0.899@4h/min_body_ratio=0.3/n=92 → test
  0.374/n=92); every config's win rate stayed in the 10-44% band and
  lock-disabled diagnostics (ample samples, n=188-2732) confirm train PF
  never exceeded 0.864 and test PF never exceeded 0.5 regardless of the
  production probation lock.

- **Volume Price Trend (VPT) cross-over-its-own-SMA** (Run 151, the
  final cell in the volume-construction matrix — cumulative like OBV/
  NVI, but UNCONDITIONAL update every bar like OBV [never skips, unlike
  NVI's volume-down-only gate], scaled by the bar's PERCENT price return
  like NVI [not sign-only like OBV, not raw delta like Force Index, not
  a divisive density term like EMV]): 0/9, no config cleared train
  PF>1.1 at any TF/period; best adequate-sample train config (4h,
  period=50, train PF 0.94/n=71, lock-disabled diagnostic train PF
  1.001/n=82 — essentially exact breakeven) collapsed to test PF
  0.305/n=45; every other config's train PF stayed materially below 1.0
  (0.0-0.94), the weakest train-side showing of any volume family yet
  despite closing the matrix's last untested combination.

- **Williams Fractal Breakout** (Run 152, first SPARSE, EVENT-CONFIRMED
  local-extremum reference level — a bar is a confirmed swing high/low
  only once n bars on each side have printed and it's the strict extreme
  of that centered window, known n bars after the fact, vs every rolling
  band/extreme [Donchian/Keltner/BB/VWAP] recomputed every bar or every
  calendar-anchored level [Pivot Points/ORB] updated once per period):
  BUY on close breaking above the last confirmed fractal swing high,
  exit on close breaking below the last confirmed fractal swing low.
  0/9, no config — production or lock-disabled diagnostic — cleared
  train PF>1.1 at any TF/n_bars; best production train config (4h,
  n_bars=5, train PF 1.027/n=76) is unmasked by its own ample-sample
  diagnostic (PF 0.96/n=87, below the floor) as lock-selected luck, not
  edge; the full diagnostic sweep tops out at train PF 1.018 (1h,
  n_bars=5, n=302) — the cleanest "no train-side support anywhere,
  confirmed on ample samples" reject since Pivot Points (Run 146).

- **Volume Profile Point-of-Control (POC) Mean Reversion** (Run 153,
  first construction to read the MODE of a volume-weighted PRICE
  DISTRIBUTION — bin typical price into 20 bins over a rolling lookback
  window, sum volume per bin, take the highest-volume bin as POC — rather
  than any time-ordered running statistic [VWAP's mean; OBV/CMF/MFI/
  Force-Index/EMV/NVI/VPT's cumulative sums] or price-only rolling
  extreme/moving-average [Donchian/Fractal/Keltner/BB/CCI/Linear-
  Regression-Channel]): BUY when close trades `dev_pct` below rolling
  POC, exit on close crossing back above POC. 0/9, 4h hit full
  probation-lock starvation (TRAIN n=0 on all 3 configs) exactly as seen
  for every prior fast-whipsaw-adjacent family; lock-disabled diagnostics
  (ample samples, n=221-787) show the clearest train-clears/test-craters
  split of this close of the programme — the best diagnostic train PFs
  (4h, n=248-334) nominally clear the 1.1 floor (1.006-1.122) but every
  paired diagnostic test PF collapses to 0.581-0.586; no production
  config (15m/1h, n=39-261) ever approached 1.1 either (best 1.005@1h/
  lookback=100).

- **Chaikin Oscillator zero-line crossover** (Run 154, first construction
  to fill the one cell the Run 151 volume-construction-matrix closure
  never covered — a close-location-value [CLV] weighted magnitude [same
  magnitude as CMF/MFI] combined CUMULATIVELY and UNCONDITIONALLY every
  bar [the Accumulation/Distribution Line] rather than CMF/MFI's
  ratio-of-sums form of that same magnitude; and the first cumulative-
  index family read via a MACD-style DUAL-EMA spread rather than a
  single-line-vs-own-SMA crossover [OBV/NVI/VPT]): 0/9, the cleanest
  reject of the volume category yet — no config, production or
  lock-disabled diagnostic, even nominally cleared train PF>1.1 anywhere
  in the sweep (best diagnostic train PF only 1.033@4h fast=5/slow=20,
  n=119, paired diagnostic test PF 0.469; best production train PF
  0.984, same config, n=55, paired production test PF 0.359/n=36); 15m
  and two of three 1h/4h configs were starved to full TRAIN n=0 by the
  probation lock (precedent: Run 134/136/143-153), confirmed not a lock
  artifact by lock-disabled diagnostics on ample samples (n=119-7224)
  which independently never exceeded the same PF ceiling. This fully
  closes the Chaikin/ADL cell and, with it, every mechanically distinct
  way of folding CLV-weighted volume into a signal tried so far
  (ratio-of-sums form: CMF/MFI, both closed; cumulative form: Chaikin/
  ADL, closed this run).

- **Volume-Weighted Moving Average (VWMA) Crossover** (Run 156, first
  construction to weight a moving average's lookback window by TRADED
  VOLUME rather than by recency/age at all — distinct from every prior
  weighting scheme [SMA=uniform, EMA=exponential-decay, Wilder
  SMMA=slower exponential-decay, WMA=linear-decay, KAMA=data-adaptive-
  decay] and from VWAP Band Reversion's [Run 113] volume-weighted
  session-reset mean-reversion framing): BUY when fast VWMA crosses up
  through slow VWMA, exit on crossing back down, same two-line-cross
  framing as trend_momentum/Vortex/KAMA/DMI. 0/9, the one nominal
  train-side clear (4h, fast=10/slow=30, train PF 1.111/n=57) collapsed
  decisively on an equally-ample held-out test (PF 0.377/n=51) — the
  clearest train-clears/test-craters pair of the sweep; every other
  config's train PF never reached 1.1 (best adequate-sample alternative
  0.866@1h fast=10/slow=30, n=103); fast/slow pairs set too close
  together (5/15) were starved to full TRAIN+TEST n=0 by the probation
  lock at every TF, confirmed not a lock artifact by lock-disabled
  diagnostics (train PF never exceeded 0.716, test PF never exceeded
  0.552 on ample samples n=750-3134). Win rates stayed in the 0-35% band
  throughout. Closes the VWMA-weighting cell: every mechanically
  distinct moving-average weighting scheme tried so far (uniform/
  exponential/Wilder-exponential/linear/adaptive/volume) now fails
  identically at 7.5bps fees.
- **Klinger Volume Oscillator (KVO) signal-line cross** (Run 157, first
  volume construction whose cumulative accumulator carries its own
  trend-conditioned RESET state machine — `cm[i]` sums bar range `dm`
  while the hlc3 trend direction persists and resets to `dm[i-1]+dm[i]`
  on a trend flip, distinct from every prior cumulative volume index's
  unconditional [OBV/VPT/ADL] or simple-binary-gated [NVI] update with
  no reset mechanic, and from VWMA's use of volume purely as an MA
  weight): VF=volume*abs(2*dm/cm-1)*trend*100, KVO=EMA(VF,fast)-
  EMA(VF,slow), signal=EMA(KVO,sig). 0/9, the cleanest reject shape yet —
  no train-clears/test-craters ambiguity, no noise flag needed anywhere;
  15m and 1h were starved to full production TRAIN/TEST n=0 by the
  probation lock at every param triple (precedent: Run 134/136/143-154),
  confirmed not a lock artifact by lock-disabled diagnostics on ample
  samples (train PF never exceeded 1.0/n=367, test PF never exceeded
  0.634, win rates 22-34% throughout); 4h fired adequately but best
  production train PF was only 0.812-0.13 (n=19-46) → test 0.108-0.702.
  Closes the trend-reset-accumulator cell: every mechanically distinct
  way of folding volume into a signal tried so far now fails identically
  at 7.5bps fees.
- **Balance of Power (BOP) smoothed zero-line cross** (Run 159; NOT the
  first use of open price — that was RVI, Run 143 — but mechanically
  distinct on ratio ORDER: BOP computes the per-bar ratio
  (close-open)/(high-low) first, then SMA-smooths that ratio
  [ratio-then-smooth], vs RVI's separate-smooth-then-divide
  [smooth-then-ratio]; BOP also crosses its own zero line rather than a
  derived signal line): 0/9, decisive reject with no ambiguity — the
  probation lock starved 7/9 production configs to TRAIN n=0 (precedent:
  Run 134/136/143-154/157/158), and the 2 that fired (4h period=14/25)
  gave thin, unprofitable samples below the trade-count floor;
  lock-disabled diagnostics on ample samples (n=177-6607) confirm the
  underlying signal never clears train PF 1.1 anywhere (best
  0.875@4h/period=7), win rates stuck in the 14-26% whipsaw band
  throughout, slightly worse at shorter TFs/periods. Closes the
  ratio-then-smooth-of-open-vs-range cell — combined with RVI's
  smooth-then-ratio, both orderings of folding open price into a signal
  now fail identically.

- **MACD standalone signal-line cross** (Run 160, first isolation of
  MACD as the SOLE entry/exit signal — `trend_momentum` has used MACD
  since the earliest runs but only as one of 3 required votes in a combo
  with EMA20/50-cross + RSI, never tested alone; also the first
  raw-PRICE instance of the "dual-EMA-spread crossed against its own
  EMA-signal signal line" shape, whose other two instances [Chaikin
  Oscillator Run 154, Klinger Volume Oscillator Run 157] both applied the
  EMA spread to a volume-derived series rather than price itself): 0/9
  under production risk, 0/9 in the lock-disabled diagnostic — the
  probation lock starves 15m/1h to full TRAIN n=0 at every (fast,slow,
  signal) triple tried (classic 12/26/9, fast 5/13/5, slow 19/39/9;
  precedent: Run 134/136/143-154/157/159), and the 4h configs that fire
  under production risk give thin, unprofitable samples (n=14-26, PF
  0.11-0.64) below the 30-trade floor; the diagnostic confirms this is
  not purely a lock artifact — train PF never exceeds 0.943 anywhere in
  the sweep (4h fast=5/slow=13/signal=5, n=344) and test PF never exceeds
  0.743, with no train-clears/test-craters ambiguity and no noise flag
  needed. Confirms the `trend_momentum` combo's failure was not diluting
  a real MACD-alone edge, and closes the raw-price cell of the
  dual-EMA-spread-vs-own-signal-line shape.

- **Hull Moving Average (HMA) crossover** (Run 161, first double-WMA
  lag-reduction construction — raw=2*WMA(p/2)-WMA(p) then resmoothed by
  a third WMA at period sqrt(p) — distinct from every prior MA family:
  not a single exponential/linear/uniform decay [EMA/WMA/SMA/SMMA], not
  a volume- or dispersion-adaptive weight [VWMA/KAMA], not a
  least-squares fit [Linear Regression Channel, Run 130]): fast/slow HMA
  two-line cross, 0/9, best adequate-both-sides config (4h fast=10/
  slow=30, n=99/36) nominally cleared train PF>1.1 (1.237) but collapsed
  on test (0.519) — this sweep's headline train-clears/test-craters
  pair, confirmed not a lock artifact by the matching lock-disabled
  diagnostic (train PF 1.116/n=228 → test PF 0.474/n=152); every other
  config's train PF stayed at/below 0.805 (production) or 0.943 across
  all diagnostics — no config anywhere in the sweep held up out-of-
  sample.

- **Know Sure Thing (KST) signal-line cross** (Run 162, first
  "blend-of-blends" construction — a weighted sum of 4 INDEPENDENTLY
  SMA-smoothed rate-of-change series at 4 different lookback/smoothing
  pairs, crossed against its own SMA signal line — distinct from
  Coppock's [Run 139] sum-then-smooth-once of 2 raw ROCs, Ultimate
  Oscillator's [Run 137] 3-period same-formula blend, and every
  single-series signal-line cross [TRIX/MACD, Run 135/160]): 0/9, the
  cleanest "no train support at any granularity" reject since Pivot
  Points/Williams Fractal — production train PF never cleared 1.1
  anywhere in the sweep (best 0.698@4h/slower, n=17, too thin to even
  count), and the lock-disabled diagnostic's best train PF (1.086@4h/
  slower, n=89) stayed just under the floor too, with its paired
  diagnostic test (0.85/n=60) confirming no edge regardless.
- **Renko Brick Trend-Flip** (Run 163, first construction whose derived
  series has NO time/bar-index axis at all — price re-gridded into
  fixed-percentage bricks, same-direction bricks print at 1x brick_size,
  a reversal requires 2x [classic Renko rule], trade the trend-state
  flip — distinct from Heikin-Ashi's [Run 124] same-time-axis OHLC
  reconstruction and Williams Fractal's [Run 152] local-extremum
  detection on the original time-indexed series): 0/9, the one config to
  clear BOTH anti-noise bars on the train side (4h brick_pct=2%, train PF
  1.224/n=35) collapsed decisively out-of-sample (test PF 0.663/n=46) —
  this sweep's headline train-clears/test-craters pair, the same shape
  documented for all 50 prior families; every other config either never
  reached train PF 1.1 (15m/1h at tighter brick sizes) or was noise-thin
  (n=8-22 at the widest brick sizes, where few bricks print at all).
- **Zigzag Percentage Swing Breakout** (Run 164, first level-breakout
  construction confirmed by a PRICE-PERCENTAGE retracement filter from the
  running extreme since the last confirmed pivot, applied on the ORIGINAL
  time-indexed series — distinct from Donchian's no-confirmation rolling
  window, Pivot Points/ORB's calendar-anchored static levels, Williams
  Fractal's bar-count-only confirmation, and Renko's same percentage
  threshold but time-axis-discarding brick reconstruction): 0/9, five of
  nine configs nominally cleared train PF>1.1 at an adequate sample (best:
  1h zigzag_pct=0.01, train PF 1.825/n=42, this sweep's highest train PF
  and win% 50.0) and every one collapsed on an equally-ample held-out test
  (that same config: test PF 0.203/n=31) — the headline train-clears/
  test-craters pair, with 4 more (15m 0.02, 1h 0.04, 4h 0.02, 4h 0.04)
  showing the identical shape at lesser magnitude; the tightest thresholds
  never cleared train PF 1.1 at all, and the widest (4h 0.08) nominally
  cleared train (PF 1.356/n=30) but its test was too thin (n=13) to
  confirm or refute, logged `noise`.
- **ROC Acceleration ("Jerk") Zero-Cross** (Run 165, first construction to
  difference a derivative series against its own lag — a genuine discrete
  SECOND derivative of price — rather than smooth a derivative (MACD/
  TRIX) or sum/blend multiple independent first derivatives (Coppock/KST):
  0/9, the cleanest no-ambiguity reject since Williams Fractal (Run 152) —
  no config, production or lock-disabled diagnostic, ever nominally
  cleared train PF>1.1 anywhere in the sweep (best 1.008@4h p1=10/p2=5,
  n=426, near-exact breakeven) and its paired test still collapsed to
  0.686; win rates stayed low throughout (19-33%), the fast whipsaw entry
  starved most configs to full production TRAIN/TEST n=0.
- **Fibonacci Retracement Bounce** (Run 166, first construction whose trade
  level is a FIXED-RATIO interior point computed BETWEEN two confirmed
  swing points rather than one of the swing points itself — and the first
  to enter on a BOUNCE off that interior level during a retracement, the
  opposite trade direction from every prior extreme-based family
  [Donchian/Williams Fractal/Zigzag all breakout PAST the extreme]): 0/9,
  no config anywhere — production or lock-disabled diagnostic — ever
  nominally cleared train PF>1.1 (best adequate-sample train 0.574@15m/
  ratio=0.618, n=6, too thin anyway); uniquely, every adequately-sampled
  4h TEST PF looked fine in isolation (1.019-1.707) while the paired TRAIN
  PF decisively failed (0.049-0.303) — a train-craters/test-looks-fine
  inversion of the programme's usual shape, rejected on train-side grounds
  per the no-curve-fitting mandate (params are chosen on train data only;
  promoting on a good-looking test number alone is exactly the look-ahead
  bias the split exists to prevent).
- **NR (Narrow-Range) Inside-Bar Volatility-Contraction Breakout** (Run
  167, first construction to select a reference bar by RANKING bars' OWN
  RANGE [high-low] within a trailing window — the bar with the SMALLEST
  range among the last `lookback` bars including itself — rather than
  aggregating highs/lows across the whole window [Donchian] or requiring
  future bars to confirm a centered local extremum with a fixed lag
  [Williams Fractal, Run 152]; also the first reference level with ZERO
  confirmation lag at all — a bar's own range is knowable the instant it
  closes, so it self-confirms the same bar it forms): BUY on close
  breaking above the most recent NR bar's high, exit on close breaking
  below its low. 0/9 under production risk, 0/9 in the lock-disabled
  diagnostic — the cleanest total-starvation reject since Fisher
  Transform/Force Index/RVI: 15m and 1h were starved to full production
  TRAIN+TEST n=0 at every lookback (4/7/10), confirmed not a lock
  artifact by diagnostics on ample samples (n=655-4837, train PF never
  exceeded 0.788, test PF never exceeded 0.569); 4h fired only thinly in
  production (n=0-25), with the one non-trivial sample (lookback=10,
  train PF 1.346/n=5) unmasked as lock-selected luck by its own
  ample-sample diagnostic (train PF 0.774/n=264, still under 1.1) —
  logged `noise`, not a win.
- **Raw Rate-of-Change (ROC) Threshold Crossover** (Run 168, first
  construction to use a SINGLE, UNBLENDED, UNSMOOTHED raw percent
  rate-of-change at one period as the primary signal, read via a
  MAGNITUDE-THRESHOLD crossing — distinct from TRIX's [Run 135]
  smoothed-ROC zero-cross, Coppock's [Run 139] sum-of-two-ROCs then
  WMA-smoothed, KST's [Run 162] blend-of-four-smoothed-ROCs, and Jerk's
  [Run 165] ROC-of-ROC 2nd derivative — this is the first ROC-family
  member with NO smoothing stage anywhere): BUY when ROC(period) crosses
  up through +entry_thresh%, exit on crossing back down through
  +exit_thresh% (0.0%). 0/9, but the MOST adequately-sampled train-side
  nominal clears of any recent family (5/9): headline train-clears/
  test-craters pair at 1h period=20/entry=5.0% (train PF 1.858/n=91, the
  sweep's best train PF, confirmed not a lock artifact by a matching
  diagnostic train PF 1.862/n=91) → test PF 0.618/n=71; 4 more configs
  (15m 10/2.0%, 1h 14/3.0%, 1h 10/2.0%, 4h 20/5.0%) showed the identical
  shape, two of them (1h 14/3.0%, 1h 10/2.0%) with the probation lock
  starving their test side to n=11/n=2 at PF=0.0 — decisively bad, not
  an ambiguous thin-sample near-miss, so logged `reject` not `noise`.
- **Volume Z-Score Climax Reversal** (Run 169, first construction to
  normalize VOLUME ITSELF via a rolling z-score of raw traded volume —
  distinct from every prior volume family's magnitude-scaling [Force
  Index/EMV/CMF/MFI], cumulative-index [OBV/NVI/VPT/Chaikin-ADL], MA-
  weighting [VWMA], trend-reset accumulator [Klinger VO], or
  volume-weighted price-distribution mode [Volume Profile POC]; z-score
  normalization itself was previously only applied to a BTC/alt price
  ratio [Pairs Mean Reversion]): BUY on a down candle whose volume
  z-score exceeds +z_thresh (climax exhaustion, no wick-geometry
  component, distinct from Capitulation Wick Reversal), exit on close
  crossing back above a short SMA(5). 0/9, the cleanest "no train-side
  support anywhere" reject since KST (Run 162) — no config, production
  or lock-disabled diagnostic, ever nominally cleared train PF>1.1 at any
  TF/z_thresh (best adequate-sample train PF 0.92@15m/z=3.0, n=36; best
  diagnostic train PF 0.714@1h/z=2.5, n=381); 15m/z=2.0 was starved to
  full production TRAIN+TEST n=0 by the probation lock, and 15m/z=2.5
  produced a too-thin (n=6/8) pair logged `noise` despite an eye-catching
  test PF of 3.392.

**Generalization (57/57 families):** also now independent of whether a
volume-derived statistic is scaled against price change (Force Index/
EMV/CMF/MFI), accumulated cumulatively (OBV/NVI/VPT/ADL), used as an MA
weight (VWMA), run through a trend-conditioned reset accumulator
(Klinger VO), binned by price level (Volume Profile POC), or
normalized against its OWN time-series distribution via a z-score
(Volume Z-Score Climax Reversal, Run 169) — every way of folding volume
into a signal now fails identically at 7.5bps fees; this closes the
volume-construction matrix a second time (first closed, for the
magnitude/cumulative/weighting/reset/binning cells, at Run 157) with the
one remaining normalization scheme (self-referential z-score) added and
rejected.

- **Connors RSI Composite mean-reversion** (Run 170, first construction to
  take an UNWEIGHTED ARITHMETIC MEAN of three heterogeneously-normalized
  sub-indicators -- price RSI(3), RSI(2) of the signed consecutive
  up/down close-streak length, and the 100-bar percentile rank of the
  1-bar return -- each already bounded ~0-100 by a different
  normalization mechanism, distinct from every prior blend [KST's
  weighted sum of 4 same-type ROCs, Ultimate Oscillator's weighted sum of
  3 same-formula BP/TR ratios, Coppock's sum of 2 ROCs]): BUY when the
  composite crosses below buy_thresh, exit on crossing back above
  exit_thresh=50. 0/9 against the stated bar, but produced the closest
  near-miss in many runs: 1h/buy_thresh=5 train PF 1.235/n=63 (win%
  55.56) genuinely cleared the 1.1 floor, and its held-out test PF
  1.043/n=77 landed just under the floor -- near-breakeven, not a
  collapse, and nearly identical to its lock-disabled diagnostic (train
  1.195/n=63, test 1.06/n=77), confirming it is the real underlying
  signal rather than a probation-lock artifact. Still rejected per the
  stated bar (OOS PF must exceed 1.1, not merely approach it) -- every
  other config in the sweep failed decisively (train PF 0.0-0.624, tight
  buy_thresh=15 whipsaw-starved to n=0-10 at 15m/1h).

- **Trend-Filtered EMA Pullback Bounce** (Run 171, first construction to
  combine a persistent TREND-STATE GATE [close vs. a slow EMA(100) defines
  regime] with an entry trigger requiring price to touch down to and then
  bounce back above a *different*, faster EMA -- distinct from every
  two-line-cross family [trend_momentum/VWMA/HMA/KAMA/Vortex/DMI], which
  trades the crossover EVENT between the two lines themselves, and from
  every breakout family [Donchian/Keltner/NR-Inside-Bar/Williams-Fractal/
  Zigzag/Renko/ORB/Pivot-Points], which trades a close clearing a rolling
  or calendar-anchored EXTREME): the classic practitioner "EMA pullback"
  setup -- BUY on close dipping below the fast EMA then recovering back
  above it while close>trend_ema(100) holds; exit on close breaking back
  below the fast EMA. 0/9, the cleanest "no train-side support anywhere"
  reject since KST/Volume Z-Score (Run 162/169) -- production train PF
  never nominally cleared 1.1 at any TF/fast_period (best adequate-sample
  production train PF only 0.598@4h/fast=21, n=30, and that config's test
  side was n=0); 15m was starved to full production TRAIN n=0 at every
  fast_period, confirmed not a lock artifact by lock-disabled diagnostics
  on very ample samples (n=1106-3542) which independently topped out at
  train PF 0.794@4h/fast=10 -- below the floor regardless of the
  probation lock. Win rates stayed low throughout (13-23% production and
  diagnostic alike), consistent with a shallow-pullback entry getting
  stopped out by the 2% SL before the trend resumes more often than it
  pays off.
- **Multi-Timeframe Trend-Gated RSI Mean-Reversion** (Run 172, first
  construction to join TWO INDEPENDENTLY FETCHED candle series at
  different resolutions via an as-of merge -- a genuine, already-closed
  higher-timeframe candle's close-vs-own-EMA read gating a lower-TF RSI
  oversold-bounce entry, distinct from every prior trend gate [EMA
  Pullback's same-TF slow EMA; every two-line-cross family], which reads
  its regime filter off the SAME single-resolution series the entry
  trades on): three entry/gate TF pairs (15m/1h, 1h/4h, 4h/1d) x
  gate_trend_period in {20,50,100} = 9 configs. 0/9 clears the bar outright,
  but not a clean reject shape -- 15m/1h decisively fails train at every
  gate period (best train PF 0.3/n=112); 1h/4h and 4h/1d each produced one
  THIN near-miss where train PF nominally cleared 1.1 (1h/4h
  trend_period=100: train PF 1.113/n=58, clearing both bars) but the held-out
  test window only fired 2-3 trades -- far too thin to confirm or refute,
  logged `noise` per the Run 138 precedent, not promising. The
  higher-TF-confirmation technique does not generate enough signal
  frequency at these TF pairs to produce a verdict either way; it neither
  clearly fails nor clearly passes the anti-noise bar, which is itself a
  distinct failure shape (low signal frequency rather than train-clears/
  test-craters) from every prior family.

- **Cross-Sectional Market-Breadth Regime Filter** (Run 173, first
  construction to compute a single AGGREGATE statistic across the WHOLE
  8-symbol universe and apply it as one shared regime gate to every
  symbol's own entry, distinct from the three already-closed cross-symbol
  constructions [ROTATION ranks symbols against each other; PAIRS trades a
  two-legged spread between two specific symbols; BTC LEAD-LAG regresses
  each altcoin onto ONE reference asset] and from every per-symbol trend
  gate [each of which reads a line computed from only that symbol's own
  candles]): breadth(t) = fraction of the 8 symbols with close >
  EMA(close, breadth_period) at the same bar, gating an RSI(14)
  oversold-bounce entry. Swept timeframe in {1h,4h} x breadth_period in
  {20,50} x breadth_threshold in {0.5,0.625} = 8 configs. 0/8 clears the
  bar — but unlike most prior families this isn't a train-clears/
  test-craters or flat-below-1.1 shape, it's total SIGNAL STARVATION: no
  config reached anywhere near the 30-trade floor on either side (best
  n=13 train/n=9 test; most configs n=0-4), because requiring a MAJORITY
  of only 8 constituents to simultaneously sit in an EMA-uptrend, ANDed
  with an already-rare RSI dip-buy trigger, is too restrictive a
  conjunction at this universe size to fire often enough to judge — a
  distinct failure mode from the MTF-gate's (Run 172) "fires adequately on
  one side, too thin on the other" shape. 2 of 8 configs (1h,
  breadth_period=20, both thresholds) nominally cleared train PF>1.1 at
  n=10-13 — classic small-sample noise, logged `noise`; the other 6 are
  clean signal-starvation rejects (several configs had literally 0-2
  trades in a 90-day train window).

**Generalization (61/61 families):** also now independent of whether a
cross-symbol signal compares symbols PAIRWISE/by RANK (rotation, pairs,
BTC lead-lag, all closed) or folds all 8 into one AGGREGATE vote applied
uniformly (market-breadth regime filter, Run 173) — at only 8
constituents, an aggregate majority-vote statistic is too coarse to pair
usefully with an already-selective per-symbol entry trigger, producing
total signal starvation rather than a PF read either way; the
over-arbitraged-at-7.5bps conclusion has so far never needed a different
explanation (train-clears/test-craters regime luck, flat sub-1.1 ceiling,
or signal starvation) to hold across all 61 families tried.

**Generalization (60/60 families):** also now independent of whether the
regime/trend gate is read from the SAME single-resolution OHLCV series
the entry trades on (every prior trend-gated family, EMA Pullback
included) or from a genuinely DIFFERENT, coarser, independently-fetched
higher-timeframe candle series joined via an as-of merge (Multi-Timeframe
RSI Gate, Run 172) -- cross-timeframe confirmation does not surface edge
either; it mainly suffers from low signal frequency at the TF-pair
combinations tried, producing thin/inconclusive samples rather than a
clean reject, but clears neither anti-noise bar criterion (OOS PF>1.1 AND
>=30 OOS trades) at any config.

**Generalization (57/57 families):** also now independent of whether a
trend-following entry fires on a crossover EVENT between a fast and slow
line (trend_momentum/VWMA/HMA/KAMA/Vortex/DMI) or on a shallower
touch-and-bounce off a single faster line while a *separate*, independently-
defined trend-state gate holds (EMA Pullback Bounce, Run 171, the first
construction to decouple the regime filter from the entry trigger's own
line) -- adding a dedicated trend gate on top of a bounce-off-a-moving-
average entry fares no better than trading the two-line cross directly.

**Generalization (56/56 families):** also now independent of whether a
rate-of-change primitive is smoothed before being read (TRIX), summed/
blended across several independently-parameterized periods before being
read (Coppock/KST), differenced against its own lag into a genuine 2nd
derivative (Jerk), or used completely RAW at a single period with a
MAGNITUDE-THRESHOLD crossing rather than any zero-line or signal-line
cross (ROC Threshold Crossover, Run 168, the first ROC-family member
with zero smoothing anywhere in its construction) — the
train-clears/test-craters failure mode reproduces identically at 7.5bps
fees, and threshold-crossing framing produced the most adequately-sampled
train-side nominal clears (5/9) of any recent family without any of them
surviving the held-out test.

**Generalization (55/55 families):** also now independent of whether a
reference level is selected by aggregating extremes across a whole
rolling window (Donchian), confirmed at a fixed future lag after a
centered local extremum (Williams Fractal), or picked with ZERO lag by
ranking individual bars' own range within a trailing window (NR
Inside-Bar, Run 167, the first zero-latency reference-level construction
in the programme) — the self-confirming bar's H/L fares no better than
any lagged or aggregated alternative; best diagnostic train PF anywhere
in the sweep (0.842@4h/lookback=4, ample sample) stayed well under the
1.1 floor.

**Generalization (54/54 families):** also now independent of derivative
order — differencing a rate-of-change series against its own lag (a 2nd
derivative / "jerk") fails identically to every 1st-derivative
construction tried (smoothed-series derivative: MACD/TRIX; multi-ROC
blend: Coppock/KST). The over-arbitraged-at-7.5bps
train-clears/test-craters failure mode is independent of dispersion
statistic (none/stddev/ATR/MAD/OLS-residual), price input (close/median/
typical/4-way-OHLC/volume-weighted), entry framing (fade/breakout/
trend-follow/divergence/candle-reconstruction/self-vs-own-lag), whether
the signal reads price LEVEL at all (Aroon reads only elapsed bars since
an extreme), whether the trend line is a moving average or a
least-squares fit (Linear Regression Channel), whether that average's
smoothing speed is fixed or data-adaptive (KAMA), whether the
directional-movement primitive compares same-side or cross-bars
(ADX/DMI vs Vortex), whether a bounded RS-style ratio's input is raw
price (RSI) or volume-weighted money flow (MFI), whether the
normalization nonlinearity is algebraic or transcendental (Fisher
Transform), whether the oscillator input is a bounded ratio/deviation or
a raw percent rate-of-change of a heavily-smoothed average (TRIX), and
now also independent of whether a volume term is combined with price via
direction-only cumulative sum (OBV), close-location-value weighting
(CMF), a bounded RSI-style ratio (MFI), or direct multiplication by the
RAW, unbounded price delta (Force Index) — every mechanically distinct
way tried of folding volume into a signal fares the same. Now also
independent of the moving-average smoothing formula itself: Wilder's SMMA
(alpha=1/period, Run 138) fares the same as SMA/EMA/KAMA, and independent
of whether the trend line reads the freshest bar or a deliberately
forward-displaced, already-stale one (Williams Alligator, Run 138 — the
first and only deliberately-stale-input construction tried). Also confirmed:
the shipped adaptive-risk probation lock (loss-streak pause) can fully
starve a high-frequency whipsaw signal of any trades at all under
production risk settings (Fisher Transform, Force Index) — this is a
feature of the lock working as designed, not a research-script bug, and
does not change the underlying reject (diagnostic sweeps with the lock
disabled always confirm the starved signal was decisively bad anyway:
Run 124/131/134/136). Also independent of whether an oscillator reads a
single lookback period or blends the SAME primitive at multiple periods
into one weighted scalar (Ultimate Oscillator, Run 137). Now also
independent of whether the moving average weights its lookback window
uniformly/exponentially/adaptively or *linearly* (WMA, weight ~ recency
rank, Coppock Curve Run 139), and of whether a momentum primitive is a
single bounded rate-of-change blended with other periods via a formula
(TRIX) or the RAW, UNBOUNDED sum of two independently-computed
different-period rate-of-change series (Coppock, Run 139) — both reduce
to the same train-clears/test-craters (or never-fires) shape. Now also
confirmed independent of whether a directional-movement primitive is used
only as a GATE on top of another signal (ADX(14), already closed) or
promoted to the PRIMARY entry/exit signal itself via a two-line crossover
(DMI +DI/-DI, Run 140) — the primitive fares the same either way, and
Wilder's original same-side DM construction fails identically to Vortex's
cross-bar VM construction (Run 132) despite being mechanically distinct.
Now also confirmed independent of whether the oscillator's normalization
uses a derived central-tendency-plus-dispersion statistic (every
deviation-style family: BB/Keltner/CCI/VWAP) or the rolling extremes
themselves as the band edges, linearly rescaling raw price's RAW POSITION
within that range (Stochastic Oscillator, Run 141, the primitive
Stochastic RSI [Run 117] applies to RSI's output rather than price) — the
same train-clears/test-craters shape reproduces on the one dispersion-free,
extremes-anchored construction left untried. Now also confirmed
independent of whether a flow-ratio oscillator's up/down-move inputs are
combined via Wilder's exponential-decay running average (RSI, MFI — both
already closed) or a raw, unsmoothed rolling SUM with no exponential decay
at all (CMO, Run 142, also the first flow-ratio statistic bounded
symmetrically around zero rather than centered at 50) — the smoothing
method of the two inputs being ratioed doesn't matter either. Now also
confirmed independent of whether a signal uses the OPEN price at all
(Relative Vigor Index, Run 143, the first and only construction to
differ close from open rather than from a lagged value of itself or
another price series) and of whether the smoothing filter's weights are
symmetric/peaked-in-the-middle (RVI's (1,2,2,1)/6 FIR) rather than
monotonically decaying from the most-recent bar (every EMA/Wilder-SMMA/
WMA family) — a candle-body-vs-range vigor statistic fares the same as
every price-level, momentum, or volume statistic tried before it; RVI is
also the clearest case yet of the adaptive-risk probation lock starving
a signal under production risk (TRAIN n=0 on all 9 configs) while the
lock-disabled diagnostic still confirms a decisive reject. Now also
confirmed independent of whether a signal computes a SINGLE deviation
statistic against one band/center line (every BB/Keltner/CCI/VWAP/RVI-
style family) or TWO independent spread series each tested against its
own zero line rather than against each other (Elder Ray's Bull Power/Bear
Power, Run 144, the first two-independent-series-each-self-crossing
construction) — the extra degree of freedom doesn't surface edge either;
best adequate-sample Elder Ray config sat at exact breakeven on train
(PF 1.008/n=49) before falling to 0.598 on test. Now also confirmed
independent of whether the reference level is recomputed every bar from a
rolling window at all, or held STATIC for an entire calendar period and
anchored to that period's fixed prior H/L/C (classic floor-trader Pivot
Points, Run 146, the first piecewise-constant, period-anchored
construction) — a level that never moves intrabar fares no better than one
that moves every bar; train PF never exceeded 0.584 at any anchor
granularity (daily or weekly). Now also confirmed independent of whether
the reference range is anchored to the PRIOR period's close (Pivot
Points) or built fresh each period from the CURRENT period's own first k
bars (Opening Range Breakout, Run 147), and independent of whether the
exit is signal-only or also carries a session-bound flatten-at-period-end
clock — the extra degree of freedom of a time-boxed exit does not
surface edge either; train PF never exceeded 0.746 at any k_bars width
tried. Now also confirmed independent of whether a price/volume
construction combines the two terms by multiplication (Force Index), a
bounded ratio of volume-weighted sums (CMF/MFI), a direction-only
cumulative sum (OBV), or — the one remaining arithmetic combination —
DIVISION of a price-displacement term by a volume-density term (Ease of
Movement, Run 148, the first divisive price/volume construction tried):
train PF never exceeded 1.182 (n=88, the sweep's one adequate-sample
train-clearer, which still collapsed to test PF 0.682), and every other
config's lock-disabled diagnostic (ample samples throughout) capped train
PF at 0.73 and test PF at 0.52 regardless of the production probation
lock's starvation of several configs to n=0. Now also confirmed
independent of whether a cumulative volume-conditioned index updates
UNCONDITIONALLY every bar (OBV, every bar's full volume signed by price
direction) or only CONDITIONALLY on a volume-based gate, compounding a
pure percent price return rather than a volume-derived magnitude (NVI,
Run 149, the first construction where volume decides whether to update at
all rather than how much/which direction to add): train PF never exceeded
1.052 (n=555, the sweep's one adequate-sample lock-disabled diagnostic
train-clearer, which still collapsed to test PF 0.32/n=398), half the
production configs (15m/period=50, 1h/period=20, 4h/period=14) were
starved to TRAIN n=0 by the probation lock exactly as seen for every prior
fast-whipsaw family, and the full lock-disabled diagnostic sweep capped
train PF at 1.052 and test PF at 0.579 throughout. Now also confirmed
independent of whether a pattern reads a derived series/statistic at all
versus a raw TWO-BAR comparison of consecutive candles' own OHLC values
with no moving average, dispersion statistic, or volume term anywhere in
the construction (Bullish/Bearish Engulfing, Run 150, the first
construction of this kind) — a pure same-vs-prior-bar body-containment
rule fares the same as every indicator-derived signal tried before it;
train PF never exceeded 0.899 at any TF/body-filter combination. Now also
confirmed independent of whether a cumulative volume index updates
UNCONDITIONALLY every bar scaled by only the SIGN of the price move (OBV)
or UNCONDITIONALLY every bar scaled by the bar's full PERCENT return
(Volume Price Trend, Run 151, the last untested cell in the volume-
construction matrix: unconditional-update x percent-return-scaled x
cumulative) — using the move's actual magnitude instead of just its sign
does not help; VPT's train PF never exceeded 0.94, the weakest train-side
showing of any volume family in the programme. This closes the full
2x2x2-ish volume-construction matrix (update condition: unconditional/
conditional; magnitude: sign-only/raw-delta/percent-return/ratio; form:
cumulative/bounded-ratio/EMA/divisive) with zero surviving cells. Now also
confirmed independent of whether a reference level is updated every bar
(every rolling band/extreme/MA), once per calendar period (Pivot
Points/ORB), or only at SPARSE, IRREGULARLY-SPACED confirmation events
tied to a fixed-lag local-extremum detector rather than any clock (Williams
Fractal, Run 152, the first event-confirmed-cadence construction): train PF
never exceeded 1.027 in production (itself unmasked as lock-selected luck
by its own larger-sample diagnostic, which tops out at 1.018) across the
full 9-config sweep — the update cadence of a reference level doesn't
matter any more than its shape, input, or anchoring already didn't. Now
also confirmed independent of whether volume is folded in via ANY
time-ordered per-bar operation (every prior volume family: cumulative
sum, weighted-mean [VWAP], ratio-of-sums, division, multiplication) or
via a cross-sectional, time-order-discarding volume-weighted PRICE
DISTRIBUTION whose MODE (not mean) is read off directly (Volume Profile
POC, Run 153, the first construction of this kind): the clearest
train-clears/test-craters split of the volume category yet (lock-
disabled diagnostic train PF nominally clears 1.1 at 4h in 2/3 configs,
but the paired test PF still collapses to ~0.58 every time) — reading a
distribution's mode instead of a running mean doesn't surface edge any
better than any prior volume construction did. Now also confirmed
independent of whether a close-location-value [CLV] weighted volume
magnitude is combined via a bounded ratio-of-sums over a fixed window
(CMF/MFI, already closed) or a cumulative index with no window at all
(the Accumulation/Distribution Line, Chaikin Oscillator, Run 154), and
independent of whether a cumulative volume index is read via a
single-line-vs-own-SMA crossover (OBV/NVI/VPT) or a MACD-style dual-EMA
spread of two different smoothing periods applied to that same index
(Chaikin Oscillator, Run 154, the first dual-EMA read of a cumulative
volume index) — train PF never exceeded 1.033 across the full 9-config
sweep, the lowest best-train-PF ceiling of any volume family tested, and
this closes the CLV-cumulative cell left open by Run 151's matrix
closure with zero surviving cells remaining anywhere in the volume
category. Now also confirmed independent of whether a moving average's
lookback window weights each bar by its RECENCY (uniform/exponential/
Wilder-exponential/linear/data-adaptive-decay — every prior crossover
family: trend_momentum/Vortex/KAMA/DMI/Williams Alligator) or by its
TRADED VOLUME instead, with no recency weighting at all (VWMA Crossover,
Run 156, the first non-recency-weighted moving-average construction) —
the one nominal train-side clear (4h, n=57) collapsed on an equally-ample
test (PF 0.377, n=51), the same shape as every recency-weighted cross
before it; this closes the moving-average-weighting axis with zero
surviving weighting schemes. Now also confirmed independent of whether a
cumulative volume accumulator updates unconditionally every bar with no
reset mechanic at all (OBV/VPT/ADL/Chaikin Osc) or carries its own
trend-conditioned RESET state machine, summing while trend direction
persists and resetting on a flip (Klinger Volume Oscillator, Run 157,
the first stateful-reset volume construction) — 0/9, the cleanest reject
of any volume family (no train-clears/test-craters pair, win rates
22-34% throughout, train PF never exceeded 1.0 even under the
lock-disabled diagnostic on ample samples), closing the volume category
with zero surviving accumulator designs of any kind. Now also confirmed
independent of whether a moving average reduces lag by a double-WMA
differencing-then-resmoothing construction rather than any recency-
weighting scheme at all (Hull Moving Average crossover, Run 161) — the
one train-clears config (4h fast=10/slow=30) collapsed on test exactly
like every other crossover family before it, closing the lag-reduction
axis alongside the recency- and volume-weighting axes. Now also
confirmed independent of whether an oscillator's underlying series is a
single primitive at one or several periods, or itself a WEIGHTED BLEND of
several independently-parameterized sub-indicators combined before any
crossover logic runs (KST, Run 162, the first "blend-of-blends"
construction) — stacking independent smoothing stages does not
manufacture an edge that wasn't in any one of the stages alone; this
family didn't even nominally clear the train-side floor anywhere in its
sweep. Now also confirmed independent of whether the derived series keeps
the original time/bar-index axis at all (every prior family, including
every reconstruction like Heikin-Ashi) or discards it entirely in favor of
a fixed-price-displacement grid (Renko bricks, Run 163, the first
construction where sub-threshold noise is structurally invisible to the
series itself, not merely smoothed) — re-gridding the x-axis by price
instead of time reproduces the identical train-clears/test-craters shape
on its one adequately-sampled train-clearing config (4h, train PF
1.224/n=35 → test PF 0.663/n=46). Now also confirmed independent of
whether a reference level's confirmation rule is a fixed bar-count window
(Donchian), a calendar-period anchor (Pivot Points/ORB), a symmetric
bar-count local extremum (Williams Fractal), a price-displacement grid
reconstruction (Renko), or a PRICE-PERCENTAGE retracement filter from the
running extreme applied directly to the original time-indexed series with
no reconstruction at all (Zigzag Swing Breakout, Run 164) — the sweep's
strongest-looking train-side config anywhere in this whole swing/level
category (train PF 1.825/n=42) still collapsed to test PF 0.203/n=31,
closing the percentage-retracement-confirmed-level cell and, with it,
every mechanically distinct way of defining and trading a swing/reference
price level tried so far.
1m/5m are catastrophic at any strategy (fee drag dominates, PF 0.01-0.09@1m).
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
different train-window leaders — not repeatable), **pairs mean
reversion** (BTC/alt log-ratio z-score, buy the laggard — 11/42 near-misses
all had train PF<1, the cleanest "no train support" rejection in the
programme; a true market-neutral pairs trade needs short-selling, which
this engine doesn't have for live trading — closed anyway via a
research-only `allow_short` capability, Run 66), and **BTC lead-lag
momentum spillover** (Run 155, first construction with ZERO reference to
the traded symbol's own price/volume — trades each of 7 alts purely off
BTC's own lagged lookback-return crossing a threshold): 0/9 production
configs, but ONE (15m, lookback=5, entry=1.5%) produced this programme's
most convincing double-clear ever on its very first sweep (train PF
1.173/n=126, test PF 1.273/n=253, broad-based 6/7 alts) — caught and
closed by the standing 3rd-window protocol (240d-150d-ago window:
decisive fail, PF 0.214/n=70, 7/7 symbols losing/flat). All 3 cross-symbol
constructions now closed.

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
magnitude below anything economically meaningful. **Run 132 (2026-12-05,
25th check): test-window dip-count jumped sharply to 43 (from 34), the
largest single-check jump yet, driven by a genuinely severe test-window
decline (avg ROI -33.17% across the universe) — delta rose in lockstep to
+0.3475pp (up from +0.2581pp), still short of Run 110's all-time record
+0.3771pp/dips=37, so dip-count and delta magnitude are not simply
monotonic across the whole history either, only directionally correlated
most of the time. Train-side delta -0.1635pp at dip-count 14 (down from 15
at Run 128), continuing the unbroken 15-check negative train-side streak
(Run 86-132) at a magnitude in-range of prior checks. Sign unchanged on
both sides (ON beats OFF on test, OFF beats ON on train), 8/8 test-side
symbol win-fraction. No reversal across 25 checks (Run 32-132); shipped
default kept unchanged throughout.** **Run 136 (2026-12-07, 26th check):
test-window delta and dip-count both set new all-time records for the
protocol (+0.5654pp, dips=50 — prior records +0.3771pp/dips=37 at Run
110) on the steepest decline sampled yet (OFF-side avg ROI -29.28%);
train-side delta -0.1649pp at dip-count 15 continued the then-16-check
negative train streak. **Run 140 (2026-12-09, 27th check, windows rolled
forward 2 more days): test-window dip-count held EXACTLY UNCHANGED at 50
vs Run 136, yet delta DROPPED to +0.4914pp — the first time an identical
(not merely similar) dip-count produced a different delta on the test
side, ending the two-check record-setting streak rather than extending it
(the all-time test-side record stays with Run 136). The same
identical-dip-count-different-delta pattern showed up on the train side
in the SAME run (dip-count unchanged at 15 vs Run 136, delta moved from
-0.1649pp to -0.1492pp, now a 17-check negative streak) — the strongest
single-run evidence yet that dip-count is a strong but genuinely inexact
proxy, not a near-exact determinant, of delta magnitude on both sides of
the protocol at once.** Sign unchanged on both sides across all 27 checks
(ON beats OFF on test, OFF beats ON on train), 8/8 test-side symbol
win-fraction every check since Run 32. No reversal across 27 checks (Run
32-140); shipped default kept unchanged throughout.** **Run 144
(2026-12-11, 28th check): both multi-check plateaus (train dip-count 15
since Run 136, test dip-count 50 since Run 136) held exactly unchanged a
third consecutive time, with delta still ticking on both sides (test
+0.4218pp, train -0.1438pp) — the strongest same-dip-count-different-delta
evidence yet, on both sides in the same run.** **Run 148 (2026-12-13, 29th
check): both multi-check dip-count plateaus finally broke (train 15→16,
test 50→52) — confirmed coincidental, not structural, exactly as Run 144's
finding predicted; no reversal (sign unchanged both sides, 19-check
negative train streak).** **Run 152 (2026-12-15, 30th check, this run):
test dip-count eased to 48 (delta +0.4301pp, down from +0.4481pp) and train
dip-count rose to 20 (delta -0.1461pp, a 20-check unbroken negative
streak) — both moved in the same direction as their dip-count this time,
unlike several recent same-dip-count-different-delta exceptions. Sign
unchanged on both sides across all 30 checks since Run 32 (ON beats OFF on
test, OFF beats ON on train), 8/8 test-side symbol win-fraction every
check. No reversal. Shipped default kept unchanged throughout. Next
actionable date: 2026-12-17 or later** (set by Run 152). See
`research/archive/log-2026-10-22_to_2026-10-27_run67-75.md.gz` (Run
67-75), `log-2026-10-28_to_2026-10-31_run76-80.md.gz` (Run 76-80),
`log-2026-11-04_to_2026-11-09_run86-88.md.gz` (Run 86-88),
`log-2026-11-09_to_2026-11-10_run89-91.md.gz` (Run 89-91),
`log-2026-11-11_to_2026-11-14_run92-97.md.gz` (Run 92-97),
`log-2026-11-14_to_2026-11-17_run98-103.md.gz` (Run 98-103) for full
per-run narrative; Run 104-114 are below in full.

### Where this programme stands
Every concretely-scoped axis is closed with zero surviving candidates:
61 strategy families (full list with one-line results in the "Closed —
strategy families" block above), 5 signal-source categories, 3
confirmation gates (+ 1 stacked combo), 4 cross-symbol constructions
(rotation and pairs re-tested with real shorting too, per Run 65/66; BTC
lead-lag spillover, Run 155, closed via the 3rd-window protocol after
producing the programme's strongest-ever double-clear; cross-sectional
market-breadth regime filter, Run 173, closed on total signal starvation),
sizing, exit mechanism
(including a volume-weighted trailing-stop variant, Run 115), cost level,
symbol universe, TF range, historical era, and DCA's dip-buy
trend-conditioning. Short-selling is no longer structurally out of reach
(backtest-only `allow_short` capability added 2026-10-21) but has itself
been exhaustively tried and closed (trend-following shorts: Run 65; pairs
mean-reversion shorts: Run 66) — fees apply symmetrically, so the
over-arbitraged-at-7.5bps conclusion transfers from longs to shorts
without exception found so far. The only remaining structurally
out-of-reach item is futures/funding data (geo-blocked).
**Going forward: default to the self-correction protocol** (DCA dip-buy
ON-vs-OFF re-check on rolling-forward windows, roughly every 2+ days of new
data since the last check, per Run 31/32/35/36/38/50; Run 158 was the
first run to follow this literally — no new strategy family was opened,
only the self-correction check ran; Run 159's self-correction check was
not yet due (next actionable 2026-12-23), so it opened a 47th family
[Balance of Power] instead; Run 160's self-correction check was still
not due (next actionable 2026-12-23, unchanged), so it opened a 48th
family [MACD standalone signal-line cross] instead, per the standing
"new-family research when self-correction isn't due" pattern; Run 162
(2026-12-23) ran the 35th self-correction check (due that day) AND opened
a 50th family [KST] in the same run, the dual-task pattern this programme
now defaults to whenever the check happens to land on a new-family run;
Run 163-165 opened families 51-53 with self-correction not yet due; Run
166 (2026-12-25) ran the 35th self-correction check (due that day, per
Run 162's 2026-12-25-or-later note) AND opened a 54th family
[Fibonacci Retracement Bounce] in the same run, continuing the dual-task
pattern; **Run 167 (2026-12-25, a second same-day firing) found the
self-correction check not yet due (next actionable 2026-12-27, per Run
166's note) and opened a 55th family [NR Inside-Bar Breakout] instead,
per the standing "new-family research when self-correction isn't due"
pattern; **Run 168 (2026-12-26) likewise found the check not yet due
(next actionable 2026-12-27, unchanged from Run 167's note) and opened a
56th family [Raw ROC Threshold Crossover] instead; Run 169 (2026-12-26,
a second same-day firing) opened a 57th family [Volume Z-Score Climax
Reversal], still with self-correction not yet due; Run 170 (2026-12-28)
found the 36th self-correction check due (next actionable 2026-12-27 or
later, per Run 166's note) AND opened a 58th family [Connors RSI
Composite mean-reversion] in the same run, continuing the dual-task
pattern; Run 171 (2026-12-28, a second same-day firing) found the
self-correction check not yet due (next actionable 2026-12-30, per Run
170's note) and opened a 59th family [Trend-Filtered EMA Pullback Bounce]
instead, per the standing "new-family research when self-correction isn't
due" pattern; Run 172 (2026-12-29) found the self-correction check still
not yet due (next actionable 2026-12-30, unchanged from Run 171's note)
and opened a 60th family [Multi-Timeframe Trend-Gated RSI Mean-Reversion]
instead, the first family built on two independently-fetched, different-
resolution candle series joined via an as-of merge rather than one
single-resolution OHLCV series; Run 173 (2026-12-29, a second same-day
firing) found the self-correction check still not yet due (next
actionable 2026-12-30, unchanged) and opened a 61st family
[Cross-Sectional Market-Breadth Regime Filter] instead, the first
cross-symbol construction to fold all 8 symbols into one aggregate vote
rather than comparing them pairwise or by rank**) **and the top-of-file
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

## Run 128-130 — archived

See `research/archive/log-2026-12-03_to_2026-12-04_run128-130.md.gz` (Run
128 on-schedule DCA self-correction re-check, no reversal; Run 129 Aroon
Indicator, decisive reject; Run 130 Linear Regression Channel, decisive
reject — all zero adopted changes. Every conclusion already folded into
the DISTILLED LEARNINGS block above; archived purely for file size
(RESEARCH_LOG.md had grown to ~47KB after Run 131's own addition, over the
~40KB soft guideline — flagged but not acted on at the end of Run 130;
this run performs the deferred memory-hygiene pass. Byte-match of the
decompressed archive against the original extracted text was verified
before replacing it with this stub).

---

## Run 131 — archived

See `research/archive/log-2026-12-04_run131.md.gz` (KAMA Trend Cross, 21st
strategy family, decisive reject — zero adopted changes). Conclusion
already folded into the DISTILLED LEARNINGS block above; archived purely
for file size (RESEARCH_LOG.md had grown to ~133KB after Run 145/146,
well over the ~40KB soft guideline, and Run 131 is the oldest full
run-section at the "~15 runs kept in full" floor — archiving it keeps
Run 132-146 at exactly that floor). Byte-match of the decompressed
archive against the original extracted text was verified before
replacing it with this stub.

---

## Run 132 — archived (see `research/archive/log-2026-12-05_run132.md.gz`)

Vortex Indicator Crossover (first cross-bar directional-movement
construction) + DCA self-correction check. 0/9, decisive reject, no
reversal. Conclusions folded into DISTILLED LEARNINGS above; full
run-section prose preserved verbatim in the archive.

## Run 133 — archived (see `research/archive/log-2026-12-05_run133.md.gz`)

Money Flow Index (MFI) band-cross (23rd mechanically distinct family,
first RSI-formula-on-volume-weighted-input construction). 0/6, decisive
reject. Conclusions folded into DISTILLED LEARNINGS above; full
run-section prose preserved verbatim in the archive.

## Run 134 — archived (see `research/archive/log-2026-12-06_run134.md.gz`)

Ehlers Fisher Transform signal-line (1-bar-lag trigger) crossover (24th
mechanically distinct family, first transcendental-nonlinearity
oscillator, first self-vs-own-lag crossover framing). 0/9, decisive
reject under production risk (TRAIN n=0 on all 9 — first clean case of
the probation lock starving a whole family before the TRAIN window even
starts); lock-disabled diagnostic confirms the reject regardless.
Conclusions folded into DISTILLED LEARNINGS above; full run-section prose
preserved verbatim in the archive.

## Run 135 — archived (see `research/archive/log-2026-12-06_run135.md.gz`)

TRIX signal-line crossover (25th mechanically distinct family, first
rate-of-change-of-a-triple-cascaded-EMA construction). 0/9, probation
lock did NOT starve this slower signal; only one config cleared train
PF>1.1 (1h p=12, 1.402) and it failed the trade-count floor (n=17) —
test on that same config collapsed to 0.168/n=33 anyway. Conclusions
folded into DISTILLED LEARNINGS above; full run-section prose preserved
verbatim in the archive.

## Run 136 — archived (see `research/archive/log-2026-12-07_run136.md.gz`)

Elder Force Index zero-cross (26th mechanically distinct family, first
raw-price-delta-times-volume construction). 0/9 under production risk —
the most total probation-lock starvation yet recorded (TRAIN n=0 on all 9
configs); lock-disabled diagnostic confirms a decisive reject regardless
(train PF never exceeds 0.72). DCA self-correction re-check: no reversal.
Conclusions folded into DISTILLED LEARNINGS above; full run-section prose
preserved verbatim in the archive.


## Run 137 — archived (see `research/archive/log-2026-12-07_run137.md.gz`)

Ultimate Oscillator Band Cross (27th mechanically distinct family, first
same-primitive-at-three-periods weighted-blend construction). 0/9, decisive
reject (one 15m near-miss train-clears/test-craters config, two thin-sample
noise flags). Conclusions folded into DISTILLED LEARNINGS above; full
run-section prose preserved verbatim in the archive.
## Run 138 — archived (see `research/archive/log-2026-12-08_run138.md.gz`)

Williams Alligator Fan Cross (28th mechanically distinct family, first
Wilder-SMMA AND first forward-time-displaced-line construction). 0/9 (7
reject, 2 thin-sample noise flags), best adequate-both-sides config train
PF only 1.063@1h (just under the 1.1 floor) -> test 0.189/n=13. Conclusions
folded into DISTILLED LEARNINGS above; full run-section prose preserved
verbatim in the archive.
## Run 139 — archived (see `research/archive/log-2026-12-08_run139.md.gz`)

Coppock Curve Zero-Line Cross (29th strategy family, first linearly-weighted
WMA AND first raw-sum-of-two-ROCs construction). 0/9, train PF never
reached 1.1 at any TF, fast variant (p1=7/p2=5/wma=5) had literally zero
trades at 15m/1h on both sides. Conclusions folded into DISTILLED
LEARNINGS above; full run-section prose preserved verbatim in the archive.

## Run 140 — archived (see `research/archive/log-2026-12-09_run140.md.gz`)

DMI +DI/-DI Crossover (30th strategy family, promoted DMI from an
already-closed gate role to a primary two-line crossover signal): 0/9,
15m/1h severe "signal barely fires", 4h best train PF only 0.865/n=59 →
test 0.213/n=29. Plus on-schedule DCA self-correction re-check (no
reversal, 27th check). Moved to archive this run purely for file size
(byte-match verified before replacing with this stub), to hold the "~15
runs kept in full" floor. Every conclusion already folded into the
DISTILLED LEARNINGS block above.

## Run 141 — archived (see `research/archive/log-2026-12-09_run141.md.gz`)

Stochastic Oscillator Zone Crossover (31st strategy family), decisive
reject: 0/9, two 4h configs (k=9, k=14) nominally cleared train PF>1.1
with ample samples (1.122/n=39, 1.166/n=30) but both collapsed on test
(0.076/n=37, 0.134/n=30) — the sharpest two-config train-clears/
test-craters pair recorded to date; k=21 set the sweep's best train PF
(1.929) but at n=19, below the trade-count floor, logged `noise`, and its
test PF (0.364) failed anyway. Full prose/table in the archive.

---

## Run 142 — archived (see `research/archive/log-2026-12-10_run142.md.gz`)

Chande Momentum Oscillator (CMO) Zone Cross (32nd strategy family, first
RAW UNSMOOTHED up/down-sum ratio construction, bounded symmetrically
-100..+100): 0/9, best adequate-sample train config (4h, period=9, train
PF 1.787/n=48) collapsed to test PF 0.204/n=62 — a clean train-clears/
test-craters pair; also corrected an imprecise Run 141 parenthetical that
had mis-named CMO as already closed when it hadn't been tested yet. Moved
to archive this run purely for file size (byte-match verified before
replacing with this stub), to hold the "~15 runs kept in full" floor.
Every conclusion already folded into the DISTILLED LEARNINGS block above.

---

## Run 143 — archived (see `research/archive/log-2026-12-10_run143.md.gz`)

Relative Vigor Index (RVI) Signal-Line Cross (33rd strategy family, first
construction to use the OPEN price as a signal input at all): 0/9 under
production risk — probation lock starves TRAIN n=0 on all 9 configs and
TEST n=0 on 6/9; lock-disabled diagnostic confirms a decisive reject
regardless (15m/1h train PF never exceeds 0.75 on n=1566-6477; best 4h
config train PF 1.664/n=342 → test PF 0.546/n=269, a train-clears/
test-craters pair). Moved to archive this run purely for file size
(byte-match verified before replacing with this stub), to hold the
"~15 runs kept in full" floor. Every conclusion already folded into the
DISTILLED LEARNINGS block above.

---

## Run 144 — archived (see `research/archive/log-2026-12-11_run144.md.gz`)

Elder Ray Index (Bull Power/Bear Power) zero-cross (34th strategy family,
first TWO-independent-series-each-crossing-its-own-zero-line
construction): 0/12, best adequate-sample config (4h period=21, train
PF 1.008/n=49) sits at breakeven, never clearing 1.1; TEST pf=0.598/n=47
confirms no edge on an ample sample. DCA self-correction re-check also
ran this cycle (28th consecutive non-reversal). Moved to archive this
run purely for file size (byte-match verified before replacing with this
stub), to hold the "~15 runs kept in full" floor. Every conclusion
already folded into the DISTILLED LEARNINGS block above.

---

## Run 145 — archived (see `research/archive/log-2026-12-11_run145.md.gz`)

Consecutive Close-Streak Reversal (35th strategy family), decisive
reject: a classic Connors-style "N consecutive down closes" fade,
the first pure run-length/Bernoulli-streak counting statistic with
no magnitude input at all. 0/9; probation lock starved streak_len=2/3
to TRAIN/TEST n=0 on all 3 TFs; lock-disabled diagnostic confirmed the
underlying signal decisively bad regardless (train PF never exceeded
0.63 on samples n=57-8739). Full detail archived verbatim.

## Run 146 — archived (see `research/archive/log-2026-12-12_run146.md.gz`)

Classic Floor-Trader Pivot Point S1 Bounce (36th strategy family), decisive reject -- 0/3, best train PF only 0.584@4h/weekly (n=26); no config approached the 1.1 floor at any granularity. Full detail archived verbatim.

## Run 147 — archived (see `research/archive/log-2026-12-12_run147.md.gz`)

Opening Range Breakout (37th strategy family), decisive reject -- 0/6, best train PF only 0.746@4h/weekly k=6 (n=83) -> test craters to 0.086/n=44 (win% 6.82, worst win rate in the sweep). Full detail archived verbatim.

## Run 148 — archived (see `research/archive/log-2026-12-13_run148.md.gz`)

Ease of Movement zero-cross (38th strategy family) + DCA self-correction, decisive reject / no reversal -- 0/9, headline train-clears/test-craters pair at 4h period=34 (train PF 1.182/n=88 -> test PF 0.682/n=43), unmasked as a lock artifact by its own lock-disabled diagnostic (train PF 0.934/n=166, below the floor). Self-correction: 29th check, no reversal, both multi-run dip-count plateaus broke without a sign/magnitude change. Full detail archived verbatim.

## Run 149 — archived (see `research/archive/log-2026-12-13_run149.md.gz`)

Negative Volume Index cross-over-its-own-SMA (39th strategy family), decisive reject -- 0/6, first CONDITIONAL-UPDATE volume construction (updates only on volume-down bars, holds exactly flat otherwise). Half the sweep starved to production TRAIN/TEST n=0 by the probation lock; lock-disabled diagnostic's one nominal train-clearer (1h/period=50, train PF 1.052/n=555) collapsed to test PF 0.32/n=398. Full detail archived verbatim.

## Run 150 — archived (see `research/archive/log-2026-12-14_run150.md.gz`)

2026-12-14, Bullish/Bearish Engulfing Pattern Reversal (40th strategy
family): 0/9, decisive reject, no config reached train PF>1.1 (best
adequate-sample 0.899@4h/min_body_ratio=0.3/n=92 → test 0.374/n=92).

## Run 151 — archived (see `research/archive/log-2026-12-14_run151.md.gz`)

2026-12-14, Volume Price Trend Cross (41st strategy family), decisive
reject -- 0/9, no config cleared train PF>1.1 at any TF/period, the
weakest train-side showing of any volume family tested; best
adequate-sample config (4h, period=50) train PF 0.94/n=71 -> test PF
0.305/n=45. Closes the volume-construction matrix with zero surviving
cells. Full detail archived verbatim.

## Run 152 — archived (see `research/archive/log-2026-12-15_run152.md.gz`)

2026-12-15, Williams Fractal Breakout (42nd strategy family) + DCA
self-correction (30th check), decisive reject / no reversal -- 0/9, no
config (production or lock-disabled diagnostic) cleared train PF>1.1 at
any TF/n_bars; best production train config (4h, n_bars=5, train PF
1.027/n=76) unmasked by its own ample-sample diagnostic (PF 0.96/n=87)
as lock-selected luck, not edge. 30th self-correction check: no
reversal, sign unchanged both sides. Full detail archived verbatim.

## Run 153 — archived (see `research/archive/log-2026-12-15_run153.md.gz`)

Volume Profile Point-of-Control (POC) Mean Reversion (43rd strategy
family, first cross-sectional time-order-discarding volume-weighted
price-DISTRIBUTION construction, reading the MODE rather than a mean):
0/9, 4h production configs starved to TRAIN n=0 by the probation lock;
lock-disabled diagnostics gave the cleanest train-clears/test-craters
split since EMV/RVI (2/3 4h configs nominally cleared train PF>1.1 on
ample samples, both collapsed to test PF ~0.58). Moved to archive this
run purely for file size (byte-match verified before replacing with this
stub), to hold the "~15 runs kept in full" floor. Every conclusion
already folded into the DISTILLED LEARNINGS block above.

## Run 154 — archived (see `research/archive/log-2026-12-16_run154.md.gz`)

Chaikin Oscillator Zero-Line Crossover (44th strategy family), decisive
reject, the cleanest one in the volume category -- no config even got
close to the train-side floor, nominal or diagnostic. Moved to archive
this run purely for file size, to hold the "~15 runs kept in full" floor.
Every conclusion already folded into the DISTILLED LEARNINGS block above.

## Run 155 — archived (see `research/archive/log-2026-12-16_run155.md.gz`)

BTC Lead-Lag Momentum Spillover (3rd cross-symbol construction), the
programme's strongest-looking double-clear ever (15m, lookback=5,
entry=1.5%: train PF 1.173/n=126, test PF 1.273/n=253, 6/7 alts
individually PF>1 on test) -- closed decisively by the standing
3rd-window validation protocol (PF 0.214/n=70 on a disjoint window,
7/7 symbols losing or flat). Confirms the protocol catches regime
luck even on the best-looking result the programme has produced. Full
detail archived verbatim.

---

## Run 156 — archived (see `research/archive/log-2026-12-17_run156.md.gz`)

Volume-Weighted Moving Average Crossover (45th strategy family) + DCA
self-correction (32nd check). Decisive reject (one train-clears/
test-craters pair at 4h fast=10/slow=30, train PF 1.111/n=57 → test PF
0.377/n=51); closed the moving-average-weighting axis (uniform/
exponential/Wilder-exponential/linear/adaptive/volume all now fail
identically). DCA check: no reversal, test delta +0.5439pp (largest
positive magnitude recorded in the series at that point). Full prose,
sweep table and per-config numbers preserved verbatim in the archive and
`research/decisions.jsonl`/`research/archive/*.gz`.

---

## Run 157 — archived (see `research/archive/log-2026-12-17_run157.md.gz`)

Klinger Volume Oscillator signal-line cross (46th strategy family).
Decisive, unambiguous reject — no train-clears/test-craters pair
anywhere in the sweep (every train PF, production or diagnostic, stayed
below 1.1; best production 0.812@4h/45-70-20/n=46 → test 0.702/n=31).
15m/1h fully starved to production TRAIN/TEST n=0 by the probation lock,
confirmed not a lock artifact by lock-disabled diagnostics on ample
samples (n=968-5799, train PF never exceeded 0.851). Closed the
"trend-conditioned reset-accumulator" volume-construction axis. Full
prose, sweep table and per-config numbers preserved verbatim in the
archive and `research/decisions.jsonl`/`research/archive/*.gz`.

---

## Run 158 — archived (see `research/archive/log-2026-12-21_run158.md.gz`)

Self-correction-only run (no new strategy family), no reversal of the shipped DCA dip-buy default. Full narrative moved to the archive per the "~15 runs kept in full" floor; durable conclusions already folded into DISTILLED LEARNINGS.

---

## Run 159 — 2026-12-21, Balance of Power smoothed zero-line cross (47th strategy family), decisive reject

**Housekeeping.** Scheduled firing, same day as Run 158. Found the
container in a detached-HEAD state at `c1d3c9f` (Run 158's own commit);
checked out `main` and fast-forwarded to `origin/main` (no conflicts, no
uncommitted work lost). Built backend venv fresh
(`python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt`).

**Memory check (per top-of-file mandate).** Read `research/RESEARCH_LOG.md`
DISTILLED LEARNINGS and the tail of `decisions.jsonl`. Run 158 (earlier
today) was a self-correction-only run; its own note set the next
actionable DCA self-correction check at 2026-12-23 or later — **not due
today** — so this run opened a new strategy family instead (same pattern
as Run 137/138/139/141/142/143/145-157).

**Research (new family).** Surveyed the 46 closed families for an unused
axis and initially picked **Balance of Power (BOP)**, framed as "the
first construction to use the OPEN price." **That framing was wrong and
was caught before committing**: re-reading the archived Run 143 section
showed RVI (Relative Vigor Index) already used `close-open` and
`high-low` as its numerator/denominator back on 2026-12-10. Corrected the
framing in the experiment script's docstring and in every decision-log
entry before writing them: BOP is still mechanically distinct from RVI,
just on a different axis — **ratio order**. BOP computes the per-bar
ratio first, then smooths it once with an SMA (ratio-then-smooth):

    BOP[i] = (close[i] - open[i]) / (high[i] - low[i])
    BOP_smoothed[i] = SMA(BOP, period)
    BUY  when BOP_smoothed crosses up through 0
    SELL when BOP_smoothed crosses down through 0 (exit long)

RVI instead smooths the numerator and denominator *separately* with a
symmetric FIR4 filter and only then divides the two smoothed series
(smooth-then-ratio), and crosses against a derived signal line rather
than zero — the same ratio-of-sums-vs-sum-then-ratio distinction already
drawn elsewhere in this programme (e.g. CMF vs MFI). Standalone class in
`research/experiments/balance_of_power.py`
(`BalanceOfPowerStrategy`), not registered in `app/strategies/registry.py`.
Long-only, exchange-side 2%/4% SL/TP unchanged. Swept 3 TFs (15m/1h/4h) x
3 SMA periods (7/14/25) = 9 configs, train 2026-07-24→2026-10-22 / test
2026-10-22→2026-12-21 (today's anchor), same 8-symbol universe, fees
7.5bps, slippage 4bps. Evaluated under both production risk defaults
(adaptive probation ON) and, as a diagnostic only (never shipped, never
changes the production decision — same convention as Run
124/131/134/136/143/157), with the probation lock disabled, because the
production-risk run came back with TRAIN n=0 on 7/9 configs.

| TF | period | PROD TRAIN pf/n | PROD TEST pf/n | DIAG TRAIN pf/win%/n | DIAG TEST pf/win%/n |
|----|--------|-----------------|-----------------|------------------------|------------------------|
| 15m | 7  | 0.0/0 | 0.0/0  | 0.415/17.65/6607 | 0.355/17.18/4284 |
| 15m | 14 | 0.0/0 | 0.0/0  | 0.436/16.32/4895 | 0.382/15.89/3058 |
| 15m | 25 | 0.0/0 | 0.0/0  | 0.449/15.93/3691 | 0.330/14.50/2400 |
| 1h  | 7  | 0.0/0 | 0.0/0  | 0.656/22.08/1680 | 0.494/20.66/1060 |
| 1h  | 14 | 0.0/0 | 0.0/0  | 0.620/21.87/1253 | 0.451/18.85/780  |
| 1h  | 25 | 0.0/0 | 0.0/0  | 0.691/22.14/899  | 0.391/18.77/602  |
| 4h  | 7  | 0.0/0 | 0.0/0  | 0.875/26.48/423  | 0.438/19.52/292  |
| 4h  | 14 | 0.0/0 | 0.639/14 | 0.601/22.62/305 | 0.347/16.19/210  |
| 4h  | 25 | 0.0/3 | 0.026/7  | 0.562/21.95/246 | 0.309/19.77/177  |

**Result: 0/9 under production risk, 0/9 in the diagnostic.** The
probation lock starves 7/9 production configs to full TRAIN n=0
(precedent: Run 134/136/143-154/157/158), and the 2 that fire (4h
period=14, period=25) give thin test samples (n=14, n=7) both below the
30-trade floor and both unprofitable regardless (PF 0.639 and 0.026).
The lock-disabled diagnostic confirms this is not purely a lock-starvation
artifact: train PF never clears 0.9 anywhere in the sweep (best 0.875 at
4h/period=7), win rates are stuck in a 14-26% whipsaw band throughout,
and every config's test-side PF is lower than its train-side PF — a
clean, decisive reject with no train-clears/test-craters ambiguity, no
noise-flag needed anywhere in the sweep. All 9 entries logged to
`decisions.jsonl` as `reject` (consistent with the Run 134/136/143/157
convention — a disabled-safety-lock diagnostic figure is informational
only, folded into the same reject row's rationale rather than a separate
logged row, since the diagnostic never nominally cleared the PF bar to
begin with and so needed no separate `noise` entries this time).

**Generalization.** Closes the ratio-then-smooth-of-(open,range) cell;
combined with RVI's smooth-then-ratio ordering of the same two inputs
(close-open, high-low), both ways of folding the open price into a
signal now fail identically at 7.5bps fees. Updated DISTILLED LEARNINGS
(47th family entry, corrected to not claim "first use of open price";
generalization count bumped 46/46 → 47/47).

**Self-correction (top-of-file mandate).** Checked git log: clean history
through Run 158's commit, no un-pushed or reverted work pending, no other
committed research conclusion flagged as suspect this run. DCA
self-correction itself not due until 2026-12-23 per Run 158 — not
re-checked this run, consistent with that note.

**Tests.** No production code was touched this run, only `research/`
files — `backend/app/` and `backend/tests/` are unmodified, so the full
pytest suite was not re-run (nothing in it could have changed); would
have been required and must pass before any code/param change, per the
AUTO-IMPROVE mandate, had one been made.

**Memory hygiene.** `research/decisions.jsonl`: appended 9 BOP entries
(one set written, then deleted and re-appended with the corrected
ratio-order framing before commit, so the file on disk only ever reflects
the corrected text) — now at 159 active entries, still under
`rotate_archive.py`'s 250-entry trigger (ran it this run — "159 entries,
no rotation needed"). `RESEARCH_LOG.md`: headline run count bumped to
159 (~887 configs); file-size housekeeping performed this run — moved
Run 144 (Elder Ray Index zero-cross) into
`research/archive/log-2026-12-11_run144.md.gz` (byte-match verified
before replacing it with a stub) to hold the "~15 runs kept in full"
floor, since adding Run 159 without archiving something would have pushed
the full-section count to 16. No production code or default params
changed; no revert needed.

Honesty over optimism: a 47th consecutive mechanically-distinct-family
reject — and, more importantly, an honest record of a research mistake
caught and corrected before it reached the permanent log: the initial
"first to use open price" framing for BOP was wrong, Run 143 (RVI) got
there first, and every artifact (experiment script docstring,
decision-log rationale, DISTILLED LEARNINGS entry) was fixed to say so
before this commit rather than after. Zero surviving candidates anywhere
in the programme beyond the already-shipped DCA dip-buy feature.

---

## Run 160 — 2026-12-22, MACD standalone signal-line cross (48th strategy family), decisive reject

**Housekeeping.** Scheduled firing, fresh container. Built backend venv
fresh (`python3 -m venv .venv && .venv/bin/pip install -q -r
requirements.txt`); full test suite baseline confirmed passing (107
passed) before any change. `git status`/`git log` showed `main` already
attached and up to date with `origin/main` at `580f4b7` (Run 159's
commit) — no detached-HEAD recovery needed this time (unlike Run 159).

**Memory check (per top-of-file mandate).** Read `research/RESEARCH_LOG.md`
DISTILLED LEARNINGS and the tail of `research/decisions.jsonl` (168
active entries pre-run): 47 strategy families closed as of Run 159, DCA
self-correction next actionable date 2026-12-23 or later — **not due
today**, so this run opened a new strategy family instead (same pattern
as Run 137/138/139/141/142/143/145-157/159).

**Research (new family).** Surveyed the 47 closed families for an unused
axis and picked **MACD, used standalone as the sole signal** — the one
gap left by the combo-strategy history of this repo: `trend_momentum`
(closed since the earliest runs, best train PF ever 0.99@15m) has used
MACD as one of 3 required votes (EMA20/50 cross + RSI + MACD, all three
required together) since the programme began, but no run had ever
isolated MACD alone to test whether the combo's reject was just diluting
a real MACD-only edge. Also closes a cell in the "dual-EMA-spread crossed
against its own EMA-signal signal line" construction shape introduced by
Chaikin Oscillator (Run 154, EMA spread of the Accumulation/Distribution
Line) and Klinger Volume Oscillator (Run 157, EMA spread of a
trend-reset volume accumulator) — both of those applied the EMA spread to
a volume-derived auxiliary series; MACD is the only instance of this
shape that reads raw price directly.

    MACD_line[i]   = EMA(close, fast)[i] - EMA(close, slow)[i]
    signal_line[i] = EMA(MACD_line, signal)[i]
    BUY  when MACD_line crosses up through signal_line
    SELL when MACD_line crosses down through signal_line (exit long)

Long-only, exchange-side 2%/4% SL/TP unchanged. Standalone class in
`research/experiments/macd_standalone.py` (`MacdCrossStrategy`), not
registered in `app/strategies/registry.py`. Swept 3 TFs (15m/1h/4h) x 3
(fast,slow,signal) triples — classic (12,26,9), fast (5,13,5), slow
(19,39,9) — = 9 configs, train 2026-07-25→2026-10-23 / test
2026-10-23→2026-12-22 (today's anchor), same 8-symbol universe, fees
7.5bps, slippage 4bps. Evaluated under both production risk defaults
(adaptive probation ON) and, as a diagnostic only (never shipped, never
changes the production decision — same convention as Run
124/131/134/136/143/157/159), with the probation lock disabled, because
the production-risk run came back with TRAIN n=0 on 7/9 configs.

| TF | fast/slow/signal | PROD TRAIN pf/n | PROD TEST pf/n | DIAG TRAIN pf/win%/n | DIAG TEST pf/win%/n |
|----|-------------------|-----------------|-----------------|------------------------|------------------------|
| 15m | 12/26/9 | 0.0/0 | 0.0/0 | 0.627/25.26/2739 | 0.5/23.73/1850 |
| 15m | 5/13/5  | 0.0/0 | 0.0/0 | 0.436/20.99/5711 | 0.47/23.22/3604 |
| 15m | 19/39/9 | 0.0/0 | 0.0/0 | 0.669/26.09/2116 | 0.48/22.82/1420 |
| 1h  | 12/26/9 | 0.0/0 | 0.0/0 | 0.827/29.66/671  | 0.517/22.49/458 |
| 1h  | 5/13/5  | 0.0/0 | 0.0/0 | 0.719/28.91/1401 | 0.481/22.07/956 |
| 1h  | 19/39/9 | 0.0/0 | 0.0/3 | 0.776/26.97/534  | 0.674/27.73/321 |
| 4h  | 12/26/9 | 0.589/26 | 0.111/14 | 0.748/28.65/192 | 0.422/17.65/119 |
| 4h  | 5/13/5  | 0.0/0 | 0.0/6   | 0.943/29.36/344 | 0.743/30.33/211 |
| 4h  | 19/39/9 | 0.484/24 | 0.643/21 | 0.757/28.17/142 | 0.708/27.27/99 |

**Result: 0/9 under production risk, 0/9 in the diagnostic.** The
probation lock starves 15m/1h to full TRAIN n=0 at every (fast,slow,
signal) triple tried (precedent: Run 134/136/143-154/157/159); the 4h
configs that fire under production risk give thin, unprofitable samples
(n=14-26, PF 0.11-0.64, all below the 30-trade floor). The lock-disabled
diagnostic confirms this is not purely a lock-starvation artifact: train
PF never exceeds 0.943 anywhere in the sweep (4h fast=5/slow=13/signal=5,
n=344 — this family's single best adequate-sample train figure, still far
under the 1.1 floor), win rates are stuck in a 17-30% whipsaw band
throughout, and every config's test-side diagnostic PF is lower than its
train-side diagnostic PF — a clean, decisive reject with no
train-clears/test-craters ambiguity and no noise flag needed anywhere in
the sweep. All 9 entries logged to `decisions.jsonl` as `reject`
(consistent with the Run 134/136/143/157/159 convention — the
disabled-safety-lock diagnostic figures are informational only, folded
into the same reject row's rationale rather than a separate logged row).

**Generalization.** Confirms the `trend_momentum` combo's longstanding
failure was not diluting a real MACD-only edge — isolating MACD from its
EMA-cross/RSI co-signals does not surface anything the combo was hiding.
Also closes the raw-price cell of the dual-EMA-spread-vs-own-signal-line
shape: all three instances tried (MACD on price, Chaikin Osc on ADL, KVO
on a trend-reset volume accumulator) now fail identically at 7.5bps fees,
independent of what series the EMA spread is computed on. Updated
DISTILLED LEARNINGS (48th family entry; generalization count bumped
47/47 → 48/48).

**Self-correction (top-of-file mandate).** Checked git log: clean history
through Run 159's commit, no un-pushed or reverted work pending.
Re-checked for the Run 37 security-incident pattern (disguised
C2 loader + VS Code auto-run trigger): no `.vscode/` anywhere in the
repo, no `eval(` under `public/` — still remediated. DCA self-correction
itself not due until 2026-12-23 per Run 158/159 — not re-checked this
run, consistent with that note.

**Tests.** No production code was touched this run, only `research/`
files — `backend/app/` and `backend/tests/` are unmodified, so the full
pytest suite was not re-run beyond the pre-run baseline (`cd backend &&
.venv/bin/python -m pytest` → **107 passed, 0 failed**, confirmed before
any research work this run); would have been required and must pass
before any code/param change, per the AUTO-IMPROVE mandate, had one been
made.

**Memory hygiene.** `research/decisions.jsonl`: appended 9 MACD entries,
now at 168 active entries, still under `rotate_archive.py`'s 250-entry
trigger (ran it this run — "168 entries, no rotation needed").
`RESEARCH_LOG.md`: headline run count bumped to 160 (~896 configs);
file-size housekeeping performed this run — Run 145-159 had reached 15
full run-sections (the "~15 runs kept in full" floor) and adding Run 160
would have pushed it to 16, so moved Run 145 (Consecutive Close-Streak
Reversal) into `research/archive/log-2026-12-11_run145.md.gz` (byte-match
verified before replacing it with a stub), keeping Run 146-160 at the
floor. No production code or default params changed; no revert needed.

Honesty over optimism: a 48th consecutive mechanically-distinct-family
reject, and the cleanest possible confirmation that this programme's one
multi-indicator combo (`trend_momentum`) was never hiding a real
component edge behind its AND-gate — pulling MACD out on its own and
testing it in isolation changes nothing. Zero surviving candidates
anywhere in the programme beyond the already-shipped DCA dip-buy feature.

## Run 161 — 2026-12-22, Hull Moving Average crossover (49th strategy family), decisive reject

**Housekeeping.** Scheduled firing, fresh container (second firing today,
~12h after Run 160's 02:10 UTC commit). `git status`/`git log` showed
`HEAD` detached one commit ahead of the local `main` ref (`fe2f0bb`, Run
160's commit) — `git fetch origin main` confirmed `fe2f0bb` was already
on `origin/main`, so this was a stale local branch pointer only, not
un-pushed work; fast-forwarded local `main` to `fe2f0bb` (`git checkout
main && git merge --ff-only fe2f0bb`) and re-pushed to resync, no data
lost. Built backend venv fresh (`python3 -m venv .venv && .venv/bin/pip
install -q -r requirements.txt`); full test suite baseline confirmed
passing (107 passed) before any change.

**Memory check (per top-of-file mandate).** Read `research/RESEARCH_LOG.md`
DISTILLED LEARNINGS and the tail of `research/decisions.jsonl` (177
active entries pre-run): 48 strategy families closed as of Run 160, DCA
self-correction next actionable date 2026-12-23 — **not due today**, so
this run opened a new strategy family instead (same pattern as Run
137-143/145-157/159/160).

**Research (new family).** Surveyed the 48 closed families for an unused
construction axis and picked the **Hull Moving Average (HMA)**, used as a
fast/slow two-line crossover — the moving-average-weighting survey closed
in Run 156 (VWMA) covered RECENCY-based weighting schemes (uniform/
exponential/Wilder-exponential/linear/data-adaptive-decay) and
volume-based weighting, but no run had tried a pure LAG-REDUCTION
construction that keeps recency weighting but cancels out a single WMA's
inherent lag via differencing and resmoothing at a smaller period:

    raw[i] = 2 * WMA(close, p/2)[i] - WMA(close, p)[i]
    HMA[i] = WMA(raw, round(sqrt(p)))[i]
    BUY  when fast HMA crosses up through slow HMA
    SELL when fast HMA crosses down through slow HMA (exit long)

Long-only, exchange-side 2%/4% SL/TP unchanged. Standalone class in
`research/experiments/hull_ma_cross.py` (`HmaCrossStrategy`), not
registered in `app/strategies/registry.py`. Swept 3 TFs (15m/1h/4h) x 3
(fast,slow) pairs — classic-ish (10,30), slower (20,50), faster (5,15),
same sweep shape as VWMA (Run 156) — = 9 configs, train
2026-07-25→2026-10-23 / test 2026-10-23→2026-12-22 (today's anchor),
same 8-symbol universe, fees 7.5bps, slippage 4bps. Evaluated under both
production risk defaults (adaptive probation ON) and, as a diagnostic
only (never shipped, never changes the production decision — same
convention as Run 124/131/134/136/143/157/159/160), with the probation
lock disabled, because several configs came back with PROD TRAIN n=0.

| TF | fast/slow | PROD TRAIN pf/n | PROD TEST pf/n | DIAG TRAIN pf/win%/n | DIAG TEST pf/win%/n |
|----|-----------|------------------|------------------|------------------------|------------------------|
| 15m | 10/30 | 0.0/0   | 0.0/0   | 0.55/25.68/3657  | 0.515/27.78/2379 |
| 15m | 20/50 | 0.0/0   | 0.214/4 | 0.715/31.19/2068 | 0.486/26.81/1436 |
| 15m | 5/15  | 0.0/0   | 0.0/0   | 0.39/21.98/7294  | 0.418/24.21/4718 |
| 1h  | 10/30 | 0.0/0   | 0.0/0   | 0.775/32.31/913  | 0.509/25.91/602  |
| 1h  | 20/50 | 0.669/63| 0.024/10| 0.805/35.18/523  | 0.625/28.86/350  |
| 1h  | 5/15  | 0.0/0   | 0.0/0   | 0.779/31.59/1760 | 0.506/26.41/1208 |
| 4h  | 10/30 | 1.237/99| 0.519/36| 1.116/37.72/228  | 0.474/22.37/152  |
| 4h  | 20/50 | 0.398/83| 0.439/43| 0.589/25.35/142  | 0.487/21.28/94   |
| 4h  | 5/15  | 0.0/0   | 0.0/0   | 0.802/32.48/431  | 0.693/32.2/295   |

**Result: 0/9 under production risk, 0/9 in the diagnostic.** The
headline pair is 4h fast=10/slow=30: both train and test are adequately
sampled (n=99/n=36, both ≥30), PROD TRAIN pf=1.237 nominally clears the
1.1 floor, but PROD TEST pf=0.519 collapses — a clean train-clears/
test-craters reject, confirmed not a lock artifact by the matching
lock-disabled diagnostic (DIAG TRAIN pf=1.116/n=228 → DIAG TEST
pf=0.474/n=152, same collapse on an independent, much larger sample).
The probation lock starves 15m and most of 1h to full TRAIN n=0
(precedent: Run 134/136/143-154/157/159/160); every other config's train
PF stays at or below 0.805 (production) or 0.943 (diagnostic across the
sweep, matching MACD's Run 160 ceiling almost exactly). No config
anywhere in the sweep held up out-of-sample; the one 15m/20-50 test-side
near-miss (pf=0.214/n=4) is far too thin to read as anything (train side
n=0, no train support to even test). All 9 entries logged to
`decisions.jsonl` as `reject` (consistent with the Run 134/136/143/157/
159/160 convention — disabled-safety-lock diagnostic figures are
informational only, folded into the same reject row's rationale rather
than a separate logged row).

**Generalization.** Closes the lag-reduction axis of the moving-average-
construction space: Run 156 (VWMA) already closed the recency-vs-volume
weighting axis; this run confirms that cancelling a single WMA's inherent
lag via 2*WMA(p/2)-WMA(p) differencing, then resmoothing with a third,
smaller-period WMA, fares identically to every plain recency-weighted
cross tried before it (trend_momentum's EMA cross, Vortex, KAMA, DMI,
Williams Alligator, VWMA) — faster/less-laggy signal construction does
not turn a non-edge into an edge at 7.5bps fees. Updated DISTILLED
LEARNINGS (49th family entry; generalization count bumped 48/48 → 49/49).

**Self-correction (top-of-file mandate).** Checked git log/status after
the detached-HEAD resync above: clean history through Run 160's commit
once re-synced, no further un-pushed or reverted work pending.
Re-checked for the Run 37 security-incident pattern (disguised C2 loader
+ VS Code auto-run trigger): no `.vscode/` anywhere in the repo, no
`eval(` under `public/` — still remediated. DCA self-correction itself
not due until 2026-12-23 per Run 158/159/160 — not re-checked this run,
consistent with that note.

**Tests.** No production code was touched this run, only `research/`
files — `backend/app/` and `backend/tests/` are unmodified, so the full
pytest suite was not re-run beyond the pre-run baseline (`cd backend &&
.venv/bin/python -m pytest` → **107 passed, 0 failed**, confirmed before
any research work this run); would have been required and must pass
before any code/param change, per the AUTO-IMPROVE mandate, had one been
made.

**Memory hygiene.** `research/decisions.jsonl`: appended 9 HMA entries,
now at 177 active entries, still under `rotate_archive.py`'s 250-entry
trigger (ran it this run — "177 entries, no rotation needed").
`RESEARCH_LOG.md`: headline run count bumped to 161 (~905 configs);
file-size housekeeping performed this run — Run 146-160 had reached 15
full run-sections (the "~15 runs kept in full" floor) and adding Run 161
would have pushed it to 16, so moved Run 146 (Classic Floor-Trader Pivot
Point S1 Bounce) into `research/archive/log-2026-12-12_run146.md.gz`
(byte-match verified before replacing it with a stub), keeping Run 147-161
at the floor. No production code or default params changed; no revert
needed.

Honesty over optimism: a 49th consecutive mechanically-distinct-family
reject, and the clearest demonstration yet that a dedicated lag-reduction
smoothing technique (as opposed to a plain recency- or volume-weighted
average) does not help a moving-average crossover clear 7.5bps fees —
the 4h 10/30 train-side nominal clear (PF 1.237, n=99) is exactly the
kind of lock-selected train-side luck this programme has learned to
distrust, and the held-out test (PF 0.519, n=36) confirms it. Zero
surviving candidates anywhere in the programme beyond the already-shipped
DCA dip-buy feature.

## Run 162 — 2026-12-23, Know Sure Thing signal-line cross (50th strategy family) + DCA self-correction, decisive reject / no reversal

**Housekeeping.** Scheduled firing, fresh container. `git status`/`git
log` showed `HEAD` detached one commit ahead of the local `main` ref
(`fc57b45`, Run 161's commit) — `git fetch origin main` confirmed
`fc57b45` was already on `origin/main`, the same stale-local-branch-
pointer pattern noted in Run 161 (and several runs before it), not
un-pushed work; fast-forwarded local `main` to `fc57b45` (`git checkout
main && git merge --ff-only fc57b45`), no data lost. Built backend venv
fresh (`python3 -m venv .venv && .venv/bin/pip install -q -r
requirements.txt`); full test suite baseline confirmed passing (107
passed) before any change.

**Memory check (per top-of-file mandate).** Read `research/RESEARCH_LOG.md`
DISTILLED LEARNINGS and the tail of `research/decisions.jsonl` (177 active
entries pre-run): 49 strategy families closed as of Run 161, DCA
self-correction last genuine check Run 158 (2026-12-21), next actionable
date 2026-12-23 — **due today**, so this run did both: the standing DCA
self-correction check AND a new strategy family (same dual-task pattern as
Run 148/152/156).

**Self-correction (DCA dip-buy ON-vs-OFF, 34th check).** Due today per the
~2-day cadence. Rolled all 3 windows forward 2 days vs Run 158 (older
2026-04-27→2026-07-26, train 2026-07-26→2026-10-24, test
2026-10-24→2026-12-23, anchor=today); script
`research/experiments/dca_self_correction_run162.py`. ON(dip_enabled=True)
vs OFF avg capital-normalized ROI delta: older +0.0555pp (dips=27,
win-fraction 5/8), train -0.1036pp (dips=20, win-fraction 0/8, now a
23-check unbroken negative train-delta streak Run 86-162), test
+0.3892pp (dips=56, win-fraction 8/8 — ON beats OFF on test for a 34th
consecutive check since Run 32). Test dip-count (56) up slightly from Run
158's 55, delta down somewhat (+0.3892pp vs +0.4429pp) but same order of
magnitude and same direction — no reversal. Magnitude still economically
trivial (sub-0.5pp on $100-$1000 positions). Shipped default
(dip_enabled=True, dip_threshold_pct=5.0, dip_multiplier=1.5) kept
unchanged — no revert needed. Next actionable check 2026-12-25 or later.

**Research (new family).** Surveyed the 49 closed families for an unused
construction axis and picked the **Know Sure Thing (KST)**, Martin
Pring's weighted blend of four independently-smoothed rate-of-change
series, used as a signal-line crossover:

    RCMA_k = SMA(ROC(close, r_k), s_k)   for k = 1..4
    KST    = 1*RCMA_1 + 2*RCMA_2 + 3*RCMA_3 + 4*RCMA_4
    Signal = SMA(KST, sig)
    BUY  when KST crosses up through Signal
    SELL when KST crosses down through Signal (exit long)

This is the first "blend-of-blends" construction: every prior
ROC-adjacent family folded either one ROC series (TRIX's triple-cascaded-
EMA rate-of-change) or two-to-three *raw* series combined with a single
final smoothing step (Coppock's sum-then-WMA-once of 2 raw ROCs; Ultimate
Oscillator's 3-period BP/TR blend using the identical formula at each
period) — KST instead smooths each of its 4 sub-series *independently*,
at 4 different lookback/smoothing-length pairs, *before* weighting and
summing them, and only then derives a signal line from the composite.
Long-only, exchange-side 2%/4% SL/TP unchanged. Standalone class in
`research/experiments/kst_signal_cross.py` (`KstSignalCrossStrategy`), not
registered in `app/strategies/registry.py`. Swept 3 TFs (15m/1h/4h) x 3
period-sets (classic Pring 10/15/20/30, faster 5/8/10/15, slower
15/20/30/45) = 9 configs, train 2026-07-26→2026-10-24 / test
2026-10-24→2026-12-23 (today's anchor), same 8-symbol universe, fees
7.5bps, slippage 4bps. Evaluated under both production risk defaults
(adaptive probation ON) and, as a diagnostic only (never shipped, never
changes the production decision — same convention as Run
124/131/134/136/143/157/159/160/161), with the probation lock disabled,
because several configs came back with PROD TRAIN n=0.

| TF | period_set | PROD TRAIN pf/n | PROD TEST pf/n | DIAG TRAIN pf/win%/n | DIAG TEST pf/win%/n |
|----|-----------|------------------|------------------|------------------------|------------------------|
| 15m | classic | 0.0/0   | 0.0/0   | 0.705/30.39/1922 | 0.534/26.07/1281 |
| 15m | faster  | 0.0/0   | 0.0/0   | 0.545/26.14/3726 | 0.557/28.97/2409 |
| 15m | slower  | 0.0/0   | 0.576/30| 0.745/30.74/1386 | 0.459/24.23/945  |
| 1h  | classic | 0.038/14| 0.0/0   | 0.751/29.59/463  | 0.636/27.85/316  |
| 1h  | faster  | 0.0/0   | 0.0/0   | 0.789/32.98/940  | 0.526/24.69/644  |
| 1h  | slower  | 0.112/41| 0.0/4   | 0.863/30.11/352  | 0.432/23.47/213  |
| 4h  | classic | 0.297/17| 0.35/17 | 0.648/25.76/132  | 0.637/25.0/88    |
| 4h  | faster  | 0.0/0   | 0.382/8 | 0.946/34.05/232  | 0.477/20.13/149  |
| 4h  | slower  | 0.698/17| 0.878/44| 1.086/40.45/89   | 0.85/31.67/60    |

**Result: 0/9 under production risk, 0/9 in the diagnostic.** This is the
cleanest flavor of reject in the programme — unlike many prior families
(HMA, VWMA, MFI) there is no train-clears/test-craters pair to resolve:
production train PF never nominally cleared the 1.1 floor anywhere in the
sweep (best 0.698@4h/slower, n=17, also too thin on trade count), and the
lock-disabled diagnostic's single best train-side figure (1.086@4h/slower,
n=89) stayed just under the floor on an ample sample, with its paired
diagnostic test (0.85/n=60) confirming no edge regardless. 15m classic/
faster and 1h faster and 4h faster were starved to full PROD TRAIN n=0 by
the probation lock (precedent: Run 134/136/143-154/157/159-161), confirmed
not a lock artifact by the matching diagnostics. Win rates stayed low
throughout (11.76-40.45%). All 9 entries logged to `decisions.jsonl` as
`reject`.

**Generalization.** Closes the "blend-of-blends" cell of the oscillator-
construction space: independently smoothing several rate-of-change series
at different periods *before* weighting and summing them fares identically
to summing raw series once (Coppock) or blending one primitive at several
periods with a shared formula (Ultimate Oscillator) — stacking extra
independent smoothing stages does not create an edge that wasn't present
in any one stage alone. Updated DISTILLED LEARNINGS (50th family entry;
generalization count bumped 49/49 → 50/50).

**Self-correction (top-of-file mandate, general).** Checked git log/status
after the detached-HEAD resync above: clean history through Run 161's
commit once re-synced, no further un-pushed or reverted work pending.
Re-checked for the Run 37 security-incident pattern (disguised C2 loader +
VS Code auto-run trigger): no `.vscode/` anywhere in the repo, no `eval(`
under `public/` — still remediated.

**Tests.** No production code was touched this run, only `research/`
files — `backend/app/` and `backend/tests/` are unmodified, so the full
pytest suite was not re-run beyond the pre-run baseline (`cd backend &&
.venv/bin/python -m pytest` → **107 passed, 0 failed**, confirmed before
any research work this run); would have been required and must pass
before any code/param change, per the AUTO-IMPROVE mandate, had one been
made.

**Memory hygiene.** `research/decisions.jsonl`: appended 9 KST entries + 1
DCA self-correction entry (10 total), now at 187 active entries, still
under `rotate_archive.py`'s 250-entry trigger (ran it this run — "187
entries, no rotation needed"). `RESEARCH_LOG.md`: headline run count
bumped to 162 (~914 configs); file-size housekeeping performed this run —
Run 147-161 had reached 15 full run-sections (the "~15 runs kept in full"
floor) and adding Run 162 would have pushed it to 16, so moved Run 147
(Opening Range Breakout) into `research/archive/log-2026-12-12_run147.md.gz`
(byte-match verified before replacing it with a stub), keeping Run
148-162 at the floor. No production code or default params changed; no
revert needed.

Honesty over optimism: a 50th consecutive mechanically-distinct-family
reject, and the cleanest demonstration yet that stacking independent
smoothing stages into a weighted composite oscillator does not manufacture
an edge at 7.5bps fees — no config anywhere in the 9-config sweep even
nominally cleared the train-side floor on an adequate sample. The DCA
dip-buy self-correction check (34th consecutive, due today) again found no
reversal: the shipped default still shows a small, consistent, but
economically trivial positive edge on the most recent data. Zero surviving
candidates anywhere in the programme beyond the already-shipped DCA
dip-buy feature.

## Run 163 — 2026-12-23, Renko Brick Trend-Flip (51st strategy family), decisive reject

**Housekeeping.** Scheduled firing. Working tree clean, `HEAD` detached at
Run 162's commit (`afaec76`) — the recurring detached-HEAD pattern already
documented since Run 109. Checked out `main`, fast-forward (no divergence).
Built backend venv fresh (`python3 -m venv .venv && .venv/bin/pip install
-q -r requirements.txt`), no behavior change. Read `research/RESEARCH_LOG.md`
DISTILLED LEARNINGS and the tail of `research/decisions.jsonl` per the
standing protocol: 50 strategy families closed as of Run 162, DCA
self-correction next actionable date "2026-12-25 or later" (set by Run
162) — **not due yet** (today is 2026-12-23), so this run opens only a new
strategy family, no self-correction re-check.

**Research (new family).** Picked **Renko Brick Trend-Flip** as the 51st
mechanically distinct family. Per DISTILLED LEARNINGS after Run 162, every
prior construction — including every candle/series reconstruction tried
(Heikin-Ashi, Run 124) — keeps the original time/bar-index axis: one
derived value per original time-indexed bar, always. Renko is the first
construction to discard that axis entirely: starting from an anchor price,
a brick (fixed size = `anchor_price * brick_pct`) prints only once price
has moved by a full brick in the current trend direction (continuation) or
by 2 full bricks against it (reversal — the classic Renko rule); noise
below the brick threshold is structurally invisible to the series, not
merely smoothed out of it. Entry/exit: BUY when the renko trend state
flips down→up, exit (SELL) on the opposite flip — long-only, exchange-side
2%/4% SL/TP unchanged. Standalone class in
`research/experiments/renko_brick_trend.py` (`RenkoBrickTrendStrategy`),
not registered in `app/strategies/registry.py`. Swept 3 TFs (15m/1h/4h) ×
3 brick_pct each, scaled per TF to roughly match typical bar-to-bar
volatility (15m: 0.5/1/2%, 1h: 1/2/4%, 4h: 2/4/8%) = 9 configs, train
2026-07-26→2026-10-24 / test 2026-10-24→2026-12-23, same 8-symbol
universe, fees 7.5bps, slippage 4bps. A lock-disabled diagnostic
(`RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)`) was run
for all 9 configs up front.

| TF | brick_pct | PROD TRAIN pf | n | PROD TEST pf | n | DIAG TRAIN pf | n | DIAG TEST pf | n |
|----|-----------|--------------|-----|--------------|-----|--------------|-----|--------------|-----|
| 15m | 0.5% | 0.726 | 96 | 0.298 | 50 | 0.884 | 951 | 0.662 | 876 |
| 15m | 1%   | 1.023 | 170 | 0.305 | 58 | 1.077 | 315 | 0.741 | 324 |
| 15m | 2%   | 0.852 | 89 | 0.723 | 68 | 0.725 | 111 | 0.755 | 107 |
| 1h  | 1%   | 0.0   | 5  | 0.122 | 36 | 1.241 | 237 | 0.686 | 222 |
| 1h  | 2%   | 1.084 | 66 | 0.363 | 51 | 0.882 | 97  | 0.747 | 89  |
| 1h  | 4%   | 1.479 | 22 | 0.471 | 29 | 1.492 | 22  | 0.467 | 29  |
| 4h  | 2%   | 1.224 | 35 | 0.663 | 46 | 1.278 | 60  | 0.8   | 62  |
| 4h  | 4%   | 1.567 | 15 | 1.091 | 22 | 1.567 | 15  | 0.956 | 23  |
| 4h  | 8%   | 4.48  | 8  | 0.0   | 1  | 2.988 | 8   | 0.0   | 1   |

**Result: 0/9 cleared both OOS bars.** 4h brick_pct=2% is the headline
train-clears/test-craters pair — the ONLY config to clear BOTH anti-noise
bars on the train side (PF 1.224, n=35) — which collapses decisively
out-of-sample (test PF 0.663, n=46, equally ample), the identical shape
documented for all 50 prior families. 15m brick_pct=1% nominally clears
train PF just barely (1.023 production / 1.077 diagnostic, both ample
samples n=170-315) but never actually reaches the 1.1 floor, and its test
PF (0.305-0.741) confirms no edge regardless. 1h brick_pct=4% and 4h
brick_pct=4%/8% nominally clear train PF (1.479/1.567/4.48) but at n=8-22,
below the 30-trade floor — wider bricks mean fewer total trend flips, so
the signal fires too rarely to trust even when it looks good; both their
paired test samples are also thin (n=1-29) and mostly fail the PF bar too
(1h 4%: 0.471; 4h 8%: 0.0; only 4h 4% nominally approaches 1.1 at 1.091 but
at n=22, moot either way). 1h brick_pct=1% is a "signal barely fires under
production risk" case (train n=5) whose equally-thin production test
(n=36, PF 0.122) and ample diagnostic (train n=237/PF 1.241 → test
n=222/PF 0.686) both confirm a decisive reject, not a lock artifact. Win
rates stayed in the 0-63% band with no consistent pattern tied to brick
size. $100/$1000 P&L: every adequately-sampled test-side config is
negative (worst 1h brick_pct=1%, test ret -10.87%/-$108.7 per
$100/$1000); the two nominally-positive test configs (4h 4%: +0.56%; 15m
2%: -5.59%, mixed) are both below the trade-count floor or marginal.

**Decision: reject**, 6 configs `reject` and 3 configs `noise` (thin
train-side clears at n=8-22) — see `research/decisions.jsonl` for the
per-config entries with full rationale. Generalizes the
over-arbitraged-at-7.5bps finding to the first construction whose derived
series discards the time/bar-index axis entirely in favor of a
fixed-price-displacement grid — re-gridding by price instead of time still
produces the identical train-clears/test-craters shape on its one
adequately-sampled train-clearing config, and still cannot manufacture
edge out of pure OHLCV at these fees.

**Verdict.** `cd backend && .venv/bin/python -m pytest` → **107 passed, 0
failed** (unchanged — no production code touched this run, only
`research/` files). `research/rotate_archive.py` run: 196 entries
before this run's 9 new ones (205 after), still under the 250-entry
rotation trigger, no-op this run. Memory-hygiene: `RESEARCH_LOG.md`
DISTILLED LEARNINGS block got one new one-line family entry (51st) plus a
generalization clause closing the time-axis-vs-price-axis question;
headline run/config counts bumped to 163/~923/51; the stale "48 strategy
families" count in the "Where this programme stands" section (last
updated Run 159, not kept in sync by Run 160-162) was also corrected to
51 while here. File-size housekeeping: Run 148-162 had grown to 15
run-sections (at the "~15 runs kept in full" floor) and Run 163 would have
pushed it to 16, so moved Run 148 (Ease of Movement zero-cross) into
`research/archive/log-2026-12-13_run148.md.gz`, keeping Run 149-163 at the
floor. File is still well over the ~40KB soft guideline (driven mainly by
the now-51-family-long DISTILLED LEARNINGS block itself, which no prior
run has actually condensed despite the stated goal of "durable conclusions
only" — each family still gets a multi-line construction-detail paragraph)
— noted again as a standing, not-yet-addressed gap, same observation as
Run 139-148.

Honesty over optimism: a 51st consecutive mechanically-distinct-family
reject — the first to discard the time axis from the derived series
entirely — reproducing the exact same train-clears/test-craters failure
shape documented for every family before it. No self-correction check this
run (not due until 2026-12-25). Zero surviving candidates anywhere in the
programme beyond the already-shipped DCA dip-buy feature.

## Run 164 — 2026-12-24, Zigzag Percentage Swing Breakout (52nd strategy family), decisive reject

**Housekeeping.** Scheduled firing, fresh container. Found HEAD detached 4
commits ahead of local `main` (Run 160-163 had been committed and already
pushed to `origin/main`, but the local `main` branch pointer was stale) —
another instance of the recurring detached-HEAD pattern (Run
109/111/119/126/128/129/130/134/144/148/149): `git checkout main && git
fetch origin && git merge --ff-only origin/main` fast-forwarded to
`0a99c44`, no content change, push was already up to date. Built backend
venv fresh (`python3 -m venv .venv && .venv/bin/pip install -q -r
requirements.txt`), no behavior change. Read `research/RESEARCH_LOG.md`
DISTILLED LEARNINGS and the tail of `research/decisions.jsonl` per the
standing protocol: 51 strategy families closed as of Run 163, DCA
self-correction next actionable date "2026-12-25 or later" (set by Run
162) — **not due yet** (today is 2026-12-24), so this run opens only a new
strategy family, no self-correction re-check.

**Research (new family).** Picked **Zigzag Percentage Swing Breakout** as
the 52nd mechanically distinct family. Per DISTILLED LEARNINGS after Run
163, every reference-price-level construction tried so far is either a
no-confirmation rolling window (Donchian), a calendar-period anchor
(Pivot Points/ORB), a bar-count-only local-extremum confirmation (Williams
Fractal), or — discarding the time axis entirely — a fixed-percentage
price-displacement brick reconstruction (Renko, Run 163). Zigzag fills
the one remaining cell: confirm a swing pivot using a PRICE-PERCENTAGE
retracement filter from the running extreme since the last confirmed
pivot, while keeping the ORIGINAL time-indexed series fully intact (no
reconstruction) — a pivot is only flagged once price has actually
retraced by >= `zigzag_pct` from the extreme reached since the prior
pivot, and the resulting swing-high/swing-low price LEVELS are then
traded as breakout references, the same high-level framing as
Donchian/Pivot-Points/ORB/Fractal but with a fundamentally different
confirmation rule. Entry/exit: BUY on close breaking above the last
CONFIRMED swing high, exit (SELL) on close breaking below the last
CONFIRMED swing low — long-only, exchange-side 2%/4% SL/TP unchanged.
Standalone class in `research/experiments/zigzag_swing_breakout.py`
(`ZigzagSwingBreakoutStrategy`), not registered in
`app/strategies/registry.py`. Swept 3 TFs (15m/1h/4h) × 3 retracement
thresholds each, scaled per TF the same way Renko's brick_pct sweep was
(15m: 0.5/1/2%, 1h: 1/2/4%, 4h: 2/4/8%) = 9 configs, train
2026-07-27→2026-10-25 / test 2026-10-25→2026-12-24, same 8-symbol
universe, fees 7.5bps, slippage 4bps. A lock-disabled diagnostic
(`RiskConfig(adaptive_enabled=False, auto_pause_enabled=False)`) was run
for all 9 configs up front.

| TF | zigzag_pct | PROD TRAIN pf | n | PROD TEST pf | n | DIAG TRAIN pf | n | DIAG TEST pf | n |
|----|-----------|--------------|-----|--------------|-----|--------------|-----|--------------|-----|
| 15m | 0.5% | 0.752 | 95  | 0.015 | 24 | 0.843 | 1035 | 0.642 | 802 |
| 15m | 1%   | 0.922 | 105 | 0.24  | 58 | 0.944 | 499  | 0.634 | 411 |
| 15m | 2%   | 1.224 | 117 | 0.193 | 51 | 0.914 | 238  | 0.674 | 195 |
| 1h  | 1%   | 1.825 | 42  | 0.203 | 31 | 1.013 | 338  | 0.643 | 257 |
| 1h  | 2%   | 0.977 | 135 | 0.292 | 25 | 0.954 | 187  | 0.624 | 150 |
| 1h  | 4%   | 1.166 | 79  | 0.651 | 44 | 1.218 | 79   | 0.659 | 52  |
| 4h  | 2%   | 1.239 | 83  | 0.381 | 46 | 1.193 | 121  | 0.652 | 83  |
| 4h  | 4%   | 1.3   | 56  | 0.646 | 30 | 1.343 | 56   | 0.733 | 31  |
| 4h  | 8%   | 1.356 | 30  | 0.244 | 13 | 1.369 | 30   | 0.325 | 13  |

**Result: 0/9 cleared both OOS bars.** Five of nine configs nominally
cleared train PF>1.1 at an adequate sample: 15m 2% (train 1.224/n=117),
1h 1% (train 1.825/n=42, this sweep's highest train PF and win% 50.0%),
1h 4% (train 1.166/n=79), 4h 2% (train 1.239/n=83), and 4h 4% (train
1.3/n=56). Every one collapsed on an equally-ample held-out test — 1h 1%
is the headline train-clears/test-craters pair (test PF 0.203/n=31, win%
dropping from 50.0% to 12.9%), and the other four show the identical
shape at lesser magnitude (test PF 0.193-0.651). The two tightest
thresholds (15m 0.5%/1%, 1h 2%) never cleared train PF 1.1 at all — too
small a retracement still lets noise through. The widest threshold (4h
8%) nominally cleared train (PF 1.356/n=30, exactly at the trade-count
floor — wider thresholds mean fewer confirmed pivots) but its paired test
was too thin (n=13) to confirm or refute either way. Win rates stayed in
the 4-50% band, generally rising with threshold width on the train side
(as expected — fewer, more decisive breakouts) but with no corresponding
rise on the test side. $100/$1000 P&L: every test-side config is
negative (worst 15m 1%, test ret -13.15%/-$131.5 per $100/$1000; best 4h
4%, -3.42%/-$34.2, still a loss).

**Decision: reject**, 8 configs `reject` and 1 config `noise` (4h 8%,
thin train-side clear with an even thinner, inconclusive test) — see
`research/decisions.jsonl` for the per-config entries with full
rationale. Generalizes the over-arbitraged-at-7.5bps finding to the first
construction whose level-confirmation rule is a price-percentage
retracement filter applied directly on the original time-indexed series
(as opposed to a fixed bar-count window, a calendar anchor, a bar-count
local-extremum, or Renko's percentage threshold combined with discarding
the time axis) — confirming pivots by actual price retracement rather
than any clock or bar count still cannot manufacture edge out of pure
OHLCV at these fees, and this closes the swing/reference-price-level
category with zero surviving confirmation mechanisms of any kind.

**Verdict.** `cd backend && .venv/bin/python -m pytest -q` → **107
passed, 0 failed** (unchanged — no production code touched this run, only
`research/` files). `research/rotate_archive.py` run: 205 entries before
this run's 9 new ones (214 after), still under the 250-entry rotation
trigger, no-op this run. Memory-hygiene: `RESEARCH_LOG.md` DISTILLED
LEARNINGS block got one new one-line family entry (52nd) plus a
generalization clause closing the swing/reference-price-level-
confirmation axis; headline run/config/family counts bumped to
164/~932/52. File-size housekeeping: Run 149-163 had grown to 15
run-sections (at the "~15 runs kept in full" floor) and Run 164 would
have pushed it to 16, so moved Run 149 (Negative Volume Index cross) into
`research/archive/log-2026-12-13_run149.md.gz` (byte-match verified
before replacing it with a stub), keeping Run 150-164 at the floor. File
remains well over the ~40KB soft guideline (driven mainly by the
now-52-family-long DISTILLED LEARNINGS block itself) — noted again as a
standing, not-yet-addressed gap, same observation as Run 139-163.

Honesty over optimism: a 52nd consecutive mechanically-distinct-family
reject, closing the swing/reference-price-level-confirmation axis with
zero surviving mechanisms — reproducing the exact same train-clears/
test-craters failure shape documented for every family before it, in some
configs (1h zigzag_pct=0.01) more dramatically than almost any prior
family. No self-correction check this run (not due until 2026-12-25).
Zero surviving candidates anywhere in the programme beyond the
already-shipped DCA dip-buy feature.

## Run 165 — 2026-12-24, ROC Acceleration ("Jerk") Zero-Cross (53rd strategy family), decisive reject

**Housekeeping.** Scheduled firing (`binance-trader nightly quant
research`), fresh container, clean checkout of `main` at `f84f7e1` (up to
date with `origin/main`, nothing uncommitted). Read `research/
RESEARCH_LOG.md` DISTILLED LEARNINGS and the tail of `research/
decisions.jsonl` per the standing protocol. DCA self-correction last
checked Run 162 (2026-12-23); next actionable date set then was
2026-12-25, so today (2026-12-24) is not yet due — skipped this run, same
as Run 164.

**New strategy family: ROC Acceleration ("Jerk") Zero-Cross.** Computes a
standard %ROC series (`roc1[i] = (close[i]-close[i-p1])/close[i-p1]*100`),
then DIFFERENCES that ROC series against its own `p2`-bar-lagged value
(`accel[i] = roc1[i] - roc1[i-p2]`) — a genuine discrete SECOND derivative
of price ("jerk" in the physics sense: the rate of change of the rate of
change). BUY when `accel` crosses up through zero (momentum is
accelerating upward, regardless of `roc1`'s own sign, so this also fires
on early reversals where `roc1` is still negative but shrinking fast);
exit (SELL) when `accel` crosses back down through zero. Mechanically new
to this programme: every prior rate-of-change-flavored family either
takes a derivative of an already-SMOOTHED series (MACD standalone, Run
160: EMA-spread vs its own EMA-signal; TRIX, Run 135: ROC of a
triple-cascaded EMA) or SUMS/blends multiple independent first
derivatives (Coppock Curve, Run 139: WMA-smoothed sum of two raw ROCs at
different periods; KST, Run 162: weighted sum of four SMA-smoothed ROCs).
None of them difference a derivative series against its own lag — see
`research/experiments/roc_acceleration.py` (`ROCAccelerationStrategy`,
standalone, not registered in `app/strategies/registry.py`).

Swept 3 TFs (15m/1h/4h) x 3 `(p1, p2)` pairs (`(10,5)`/`(14,7)`/`(20,10)`,
same pair ladder across every TF since this is a period-count signal, not
a price-amplitude one) = 9 configs, each run under both production risk
(`RiskConfig()`, adaptive probation lock enabled) and a lock-disabled
diagnostic (`adaptive_enabled=False, auto_pause_enabled=False`) to
separate "signal is bad" from "lock starved it," per the pattern
established since Run 124. Train window 2026-07-27→2026-10-25 (150d-60d
ago), test window 2026-10-25→2026-12-24 (60d-0d ago, today's anchor).

**Results — 0/9 cleared the OOS bar, and 0/9 even nominally cleared the
TRAIN-side bar (production or diagnostic):**

| TF  | p1 | p2 | PROD TRAIN n | PROD TEST n | DIAG train pf (n, win%) | DIAG test pf (n, win%) |
|-----|----|----|--------------|-------------|--------------------------|---------------------------|
| 15m | 10 | 5  | 0 | 0 | 0.378 (7353, 19.69%) | 0.414 (4742, 21.89%) |
| 15m | 14 | 7  | 0 | 0 | 0.431 (6195, 19.94%) | 0.411 (4011, 22.54%) |
| 15m | 20 | 10 | 0 | 0 | 0.451 (5167, 20.26%) | 0.405 (3450, 20.38%) |
| 1h  | 10 | 5  | 0 | 0 | 0.589 (1861, 26.11%) | 0.556 (1203, 27.60%) |
| 1h  | 14 | 7  | 0 | 0 | 0.587 (1545, 26.60%) | 0.505 (1042, 24.28%) |
| 1h  | 20 | 10 | 0 | 0 | 0.698 (1288, 27.17%) | 0.549 (859, 28.29%)  |
| 4h  | 10 | 5  | 0 | 0 | **1.008** (426, 33.10%) | 0.686 (296, 30.74%) |
| 4h  | 14 | 7  | 0 | 0 | 0.720 (373, 30.83%)  | 0.615 (245, 28.16%)  |
| 4h  | 20 | 10 | 0 | 6 | 0.848 (324, 32.72%)  | 0.516 (201, 25.37%)  |

Production risk starved every single config to TRAIN n=0 (and TEST n=0
for 8/9), a total-starvation shape matching the precedent set by Run
134/136/143-154/157/159-163 for fast whipsaw entries — the zero-crossing
of a doubly-differenced series fires often enough to rack up consecutive
losses inside the pre-TRAIN buffer window at every period/TF. The
lock-disabled diagnostics confirm this is not a lock artifact: the
underlying signal never nominally clears train PF 1.1 anywhere in the
sweep. The single closest approach is 4h p1=10/p2=5 (diagnostic train PF
1.008/n=426, near-exact breakeven) — and even that config's paired
diagnostic test collapses to PF 0.686/n=296. Win rates stayed low
throughout (19.69-33.10%), consistent with a fast, high-frequency
whipsaw signal. No config reached anywhere near the trade-count-and-PF
floor simultaneously, so no 3rd-window or per-symbol check was
triggered, and no `noise` flag was needed anywhere in the sweep — this
is the cleanest, least-ambiguous reject since Williams Fractal (Run 152).

**Decision: reject**, all 9 configs `reject` — see `research/
decisions.jsonl` for the per-config entries with full rationale,
including the lock-disabled diagnostic numbers. Generalizes the
over-arbitraged-at-7.5bps finding to the first construction whose signal
is a literal second derivative of price (a difference of a derivative
against its own lag), closing the derivative-order dimension: 1st-order
(MACD/TRIX/Coppock/KST, all closed) and 2nd-order (this run) rate-of-
change constructions now both fail identically at these fees.

**Verdict.** `cd backend && .venv/bin/python -m pytest -q` → **107
passed, 0 failed** (unchanged — no production code touched this run, only
`research/` files). `research/rotate_archive.py` run: 214 entries (205 +
9 new), still under the 250-entry rotation trigger, no-op this run.
Memory-hygiene: `RESEARCH_LOG.md` DISTILLED LEARNINGS block got one new
one-line family entry (53rd) plus a generalization clause closing the
derivative-order axis; headline run/config/family counts bumped to
165/~941/53. File-size housekeeping: Run 150-164 had grown to 15
run-sections (at the "~15 runs kept in full" floor) and Run 165 would
have pushed it to 16, so moved Run 150 (Bullish/Bearish Engulfing Pattern
Reversal) into `research/archive/log-2026-12-14_run150.md.gz`
(byte-match verified before replacing it with a stub), keeping Run
151-165 at the floor. File remains well over the ~40KB soft guideline
(driven mainly by the now-53-family-long DISTILLED LEARNINGS block
itself) — noted again as a standing, not-yet-addressed gap, same
observation as Run 139-164.

Honesty over optimism: a 53rd consecutive mechanically-distinct-family
reject, the cleanest no-ambiguity shape in a while, reproducing the exact
same train-clears/test-craters (or here, train-never-clears) failure
documented for every family before it. No self-correction check this run
(not due until 2026-12-25). Zero surviving candidates anywhere in the
programme beyond the already-shipped DCA dip-buy feature.

## Run 166 — 2026-12-25, Fibonacci Retracement Bounce (54th strategy family) + DCA self-correction, decisive reject / no reversal

**Housekeeping.** Scheduled firing, fresh container. `git status` clean,
local `main` already matched `origin/main` at Run 165's commit
(`361e030`) — no stale-ref resync needed this time. Built backend venv
fresh (`python3 -m venv .venv && .venv/bin/pip install -q -r
requirements.txt`); full test suite baseline confirmed passing (107
passed) before any change.

**Memory check (per top-of-file mandate).** Read `research/RESEARCH_LOG.md`
DISTILLED LEARNINGS and the tail of `research/decisions.jsonl` (214 active
entries pre-run): 53 strategy families closed as of Run 165, DCA
self-correction last genuine check Run 162 (2026-12-23, 34th check), next
actionable date 2026-12-25 — **due today**, so this run did both: the
standing DCA self-correction check AND a new strategy family (same
dual-task pattern as Run 148/152/156/162).

**Self-correction (DCA dip-buy ON-vs-OFF, 35th check).** Due today per the
~2-day cadence. Rolled all 3 windows forward 2 days vs Run 162 (older
2026-04-29→2026-07-28, train 2026-07-28→2026-10-26, test
2026-10-26→2026-12-25, anchor=today); script
`research/experiments/dca_self_correction_run166.py`. ON(dip_enabled=True)
vs OFF avg capital-normalized ROI delta: older +0.0472pp (dips=27,
win-fraction 5/8), train -0.1184pp (dips=19, win-fraction 0/8, extending
the unbroken negative train-delta streak since Run 86), test +0.3288pp
(dips=56, win-fraction 8/8 — ON beats OFF on test for a 35th consecutive
check since Run 32). Test dip-count (56) unchanged vs Run 162's 56, delta
down somewhat (+0.3288pp vs +0.3892pp) — another same-dip-count-different-
delta instance (precedent: Run 114/118/125/128/144), reinforcing that
dip-count is a strong but inexact proxy, not an exact determinant, of
delta magnitude. Magnitude still economically trivial (sub-0.5pp on
$100-$1000 positions), sign unchanged on both sides. Shipped default
(dip_enabled=True, dip_threshold_pct=5.0, dip_multiplier=1.5) kept
unchanged — no revert needed. Next actionable check 2026-12-27 or later.

**Research (new family).** Surveyed the 53 closed families for an unused
construction axis and picked **Fibonacci Retracement Bounce** — the first
construction whose trade level is a FIXED-RATIO INTERIOR point computed
BETWEEN two confirmed swing points, rather than one of the swing points
themselves:

    swing low, swing high <- last two confirmed Williams-Fractal-style
                              swing points (n_bars=3 each side), when the
                              most recent is a HIGH following a LOW
    level = swing_high - (swing_high - swing_low) * fib_ratio
    BUY  when close crosses UP through level (a bounce off the retracement)
    SELL when close crosses back DOWN through level, or when the
         up-swing/pullback regime is invalidated by a fresh swing low
         printing before the next swing high

This is the opposite trade direction from every prior extreme-based
family (Donchian, Williams Fractal [Run 152], Zigzag Swing Breakout [Run
164] all enter on a BREAKOUT past the extreme; this enters on a REVERSAL
before reaching it) and distinct from Zigzag's retracement-depth PIVOT-
CONFIRMATION filter (zigzag_pct there gates which swings count as pivots
at all; fib_ratio here never affects which swings are confirmed — it only
places an interior level between two already-confirmed swings). Long-only,
exchange-side 2%/4% SL/TP unchanged. Standalone class in
`research/experiments/fib_retracement_bounce.py`
(`FibRetracementBounceStrategy`), not registered in
`app/strategies/registry.py`. Swept 3 TFs (15m/1h/4h) x 3 classic fib
ratios (0.382/0.5/0.618) = 9 configs, train 2026-07-28→2026-10-26 / test
2026-10-26→2026-12-25 (today's anchor), same 8-symbol universe, fees
7.5bps, slippage 4bps. Evaluated under both production risk defaults
(adaptive probation ON) and, as a diagnostic only (never shipped, never
changes the production decision — same convention as Run
124/131/134/136/143/157/159-162/165), with the probation lock disabled.

| TF | fib_ratio | PROD TRAIN pf/n | PROD TEST pf/n | DIAG TRAIN pf/win%/n | DIAG TEST pf/win%/n |
|----|-----------|------------------|------------------|------------------------|------------------------|
| 15m | 0.382 | 0.0/0   | 0.0/0   | 0.235/18.52/2009 | 0.332/20.90/1220 |
| 15m | 0.5   | 0.0/0   | 0.0/0   | 0.218/18.87/1924 | 0.285/19.85/1164 |
| 15m | 0.618 | 0.574/6 | 0.0/0   | 0.230/20.44/1673 | 0.279/19.88/1036 |
| 1h  | 0.382 | 0.530/17| 0.022/11| 0.747/30.33/478  | 0.636/29.47/285  |
| 1h  | 0.5   | 0.119/21| 0.356/15| 0.573/28.99/414  | 0.495/31.97/294  |
| 1h  | 0.618 | 0.400/30| 0.354/27| 0.345/25.97/362  | 0.464/30.66/274  |
| 4h  | 0.382 | 0.049/21| 1.019/34| 0.209/20.93/86   | 1.054/41.79/67   |
| 4h  | 0.5   | 0.117/20| 1.032/50| 0.426/27.59/87   | 1.103/48.44/64   |
| 4h  | 0.618 | 0.303/20| 1.707/28| 0.406/22.58/62   | 1.244/50.00/58   |

**Result: 0/9 under production risk, 0/9 in the diagnostic.** No config
anywhere — production or lock-disabled diagnostic — ever nominally
cleared train PF>1.1: the best production train showing (15m ratio=0.618,
PF 0.574) is thin (n=6) and still well below the floor regardless; the
best diagnostic train (1h ratio=0.382, PF 0.747/n=478) stays under 1.1 on
an ample sample too. The notable curiosity is the reverse of this
programme's usual shape: all three 4h configs' TEST PF looks fine in
isolation (1.019-1.707, win% 41.79-50.00) while the paired TRAIN PF
decisively fails (0.049-0.303) — a train-craters/test-looks-fine
inversion. Per the anti-noise / no-curve-fitting mandate (params are
selected on TRAIN data only, then validated once on held-out TEST), a
config with no train-side support is rejected regardless of how its test
window happened to land; promoting on the test number alone here would be
exactly the look-ahead bias the train/test split exists to prevent. All 9
entries logged to `decisions.jsonl` as `reject`, each rationale explicitly
noting the train-craters/test-looks-fine shape where it occurred.

**Generalization.** Closes the "interior-retracement-level vs
extreme-point" cell: whether a trade level is one of two confirmed swing
points (Donchian/Fractal/Zigzag) or a fixed-ratio point computed between
them (this run), and whether the trade is a breakout past the level or a
bounce off it, the construction fails identically at 7.5bps fees. Also
the clearest demonstration yet of why the train/test split order matters:
a good-looking OOS number is not itself promotable evidence when the
train side never supported picking that configuration in the first
place. Updated DISTILLED LEARNINGS (54th family entry; generalization
count bumped 53/53 → 54/54).

**Self-correction (top-of-file mandate, general).** Re-checked git
log/status: clean history through Run 165's commit, no un-pushed or
reverted work pending. Re-checked for the Run 37 security-incident
pattern (disguised C2 loader + VS Code auto-run trigger): no `.vscode/`
anywhere in the repo, no `eval(` under `public/` — still remediated.

**Tests.** No production code was touched this run, only `research/`
files — `backend/app/` and `backend/tests/` are unmodified, so the full
pytest suite was not re-run beyond the pre-run baseline (`cd backend &&
.venv/bin/python -m pytest` → **107 passed, 0 failed**, confirmed before
any research work this run); would have been required and must pass
before any code/param change, per the AUTO-IMPROVE mandate, had one been
made.

**Memory hygiene.** `research/decisions.jsonl`: appended 9 Fibonacci
Retracement Bounce entries + 1 DCA self-correction entry (10 total), now
at 224 active entries, still under `rotate_archive.py`'s 250-entry
trigger (ran it this run — "224 entries, no rotation needed").
`RESEARCH_LOG.md`: headline run count bumped to 166 (~950 configs);
file-size housekeeping performed this run — Run 151-165 had reached 15
full run-sections (the "~15 runs kept in full" floor) and adding Run 166
would have pushed it to 16, so moved Run 151 (Volume Price Trend Cross)
into `research/archive/log-2026-12-14_run151.md.gz` (byte-match verified
before replacing it with a stub), keeping Run 152-166 at the floor. File
remains well over the ~40KB soft guideline (driven mainly by the
now-54-family-long DISTILLED LEARNINGS block itself, which cannot shrink
without losing durable conclusions) — noted again as a standing,
not-yet-addressed gap, same observation as Run 139-165. No production
code or default params changed; no revert needed.

Honesty over optimism: a 54th consecutive mechanically-distinct-family
reject, and the first run to show a clean train-craters/test-looks-fine
inversion rather than the usual train-clears/test-craters shape —
underscoring exactly why params must be chosen on train data alone, not
picked because a held-out number happens to look good. The DCA dip-buy
self-correction check (35th consecutive, due today) again found no
reversal: the shipped default still shows a small, consistent, but
economically trivial positive edge on the most recent data. Zero
surviving candidates anywhere in the programme beyond the already-shipped
DCA dip-buy feature.

## Run 167 — 2026-12-25, NR Inside-Bar Volatility-Contraction Breakout (55th strategy family), decisive reject (second same-day firing)

**Housekeeping.** Scheduled firing (nightly routine), fresh container,
~12 hours after Run 166's firing the same calendar day. `git status`
clean, local `main` already matched `origin/main` at Run 166's commit
(`beab39c`) — no stale-ref resync needed. Built backend venv fresh
(`python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt`);
full test suite baseline confirmed passing (107 passed) before any
change, matching Run 166's baseline exactly.

**Memory check (per top-of-file mandate).** Read `research/RESEARCH_LOG.md`
DISTILLED LEARNINGS and the tail of `research/decisions.jsonl` (224 active
entries pre-run): 54 strategy families closed as of Run 166, DCA
self-correction last genuine check Run 166 (2026-12-25, 35th check), next
actionable date 2026-12-27 — **not yet due**. Per the standing
"new-family research when self-correction isn't due" pattern (precedent:
Run 159/160/163/164/165), this run opened a new strategy family only, no
self-correction re-check.

**Research (new family).** Surveyed the 54 closed families for an unused
construction axis. Every prior "reference level" family either aggregates
extremes across a whole rolling window (Donchian: rolling max/min of every
bar's high/low) or requires future bars to confirm a centered local
extremum with a fixed, non-zero lag (Williams Fractal, Run 152: known only
n bars after the fact). Picked **NR (Narrow-Range) Inside-Bar Volatility-
Contraction Breakout** — the first construction to select a single
reference bar by RANKING bars' OWN RANGE within a trailing window, with
ZERO confirmation lag:

    range[j] = high[j] - low[j]
    bar j is an NR bar  <=>  range[j] == min(range[j-lookback+1 .. j])
    (knowable the instant bar j closes -- no future bars needed)
    ref_high, ref_low <- forward-filled high/low of the most recent NR bar
    BUY  when close crosses UP through ref_high
    SELL when close crosses DOWN through ref_low (exit)

This generalizes the classic "inside bar" (lookback=2, today's range fully
inside yesterday's) to the single tightest bar among the last `lookback`
bars. Distinct from Donchian (which aggregates ALL bars' highs/lows in the
window, not one bar's own range), Williams Fractal (same-family "select a
specific bar" idea, but confirmed only with a FIXED LAG via a centered
window — NR has zero lag since a bar's own range needs no future
confirmation), Renko (price-grid, discards time axis entirely), Zigzag
(percentage-retracement-confirmed pivots on raw price, not a range-
ranking rule) and Engulfing (two-bar body-containment comparison, not a
range-ranking selection over an N-bar window). Long-only, exchange-side
2%/4% SL/TP unchanged. Standalone class in
`research/experiments/nr_inside_bar_breakout.py`
(`NarrowRangeBreakoutStrategy`), not registered in
`app/strategies/registry.py`. Swept 3 TFs (15m/1h/4h) x 3 lookback
widths (4/7/10, where 7 is the classic "NR7") = 9 configs, train
2026-07-28→2026-10-26 / test 2026-10-26→2026-12-25 (same windows as Run
166 — this is a second firing the same calendar day, so the anchor date
is unchanged), same 8-symbol universe, fees 7.5bps, slippage 4bps.
Evaluated under both production risk defaults (adaptive probation ON)
and, as a diagnostic only (never shipped, never changes the production
decision — same convention as every prior family), with the probation
lock disabled.

| TF | lookback | PROD TRAIN pf/n | PROD TEST pf/n | DIAG TRAIN pf/win%/n | DIAG TEST pf/win%/n |
|----|----------|------------------|------------------|------------------------|------------------------|
| 15m | 4  | 0.0/0   | 0.0/0   | 0.469/21.56/4837 | 0.528/25.02/3029 |
| 15m | 7  | 0.0/0   | 0.0/0   | 0.504/21.40/4210 | 0.550/24.23/2608 |
| 15m | 10 | 0.0/0   | 0.0/0   | 0.522/21.25/3816 | 0.546/23.49/2350 |
| 1h  | 4  | 0.0/0   | 0.0/0   | 0.788/28.29/1262 | 0.558/25.06/830  |
| 1h  | 7  | 0.0/0   | 0.0/0   | 0.742/25.84/1076 | 0.569/24.66/726  |
| 1h  | 10 | 0.0/0   | 0.0/0   | 0.729/25.18/949  | 0.538/21.68/655  |
| 4h  | 4  | 0.0/0   | 0.795/7 | 0.842/29.55/379  | 0.638/25.89/224  |
| 4h  | 7  | 0.0/0   | 0.550/20| 0.734/27.88/312  | 0.748/28.43/197  |
| 4h  | 10 | 1.346/5 | 0.985/25| 0.774/28.79/264  | 0.868/32.57/175  |

**Result: 0/9 under production risk, 0/9 in the diagnostic.** This is the
cleanest total-starvation reject since Fisher Transform/Force Index/RVI
(Run 134/136/143): the fast whipsaw NR entry starves 15m and 1h to full
production TRAIN+TEST n=0 at every lookback tried, and the lock-disabled
diagnostics (ample samples throughout, n=655-4837) confirm this is not a
lock artifact — train PF never exceeded 0.788 (1h/lookback=4), test PF
never exceeded 0.569, at any 15m/1h config. 4h fired only thinly under
production risk (n=0-25); the one config with any train-side trades at
all (lookback=10, train PF 1.346/n=5) is unmasked as lock-selected luck
by its own ample-sample diagnostic (train PF 0.774/n=264, still well
under the 1.1 floor) — logged `noise`, not a win, consistent with the
no-curve-fitting mandate (a 5-trade sample cannot support a decision
either way). No config anywhere in the sweep — production or diagnostic —
ever reached an adequate sample with train PF>1.1. All 9 entries logged to
`decisions.jsonl` (8 `reject`, 1 `noise` for the thin 4h/lookback=10
production train sample).

**Generalization.** Closes the "zero-confirmation-lag reference level"
cell: whether a swing/reference level is an aggregate across a whole
window (Donchian), a lagged centered-extremum confirmation (Williams
Fractal), or a same-bar, zero-lag range-ranking selection (NR Inside-Bar,
this run), the construction fails identically at 7.5bps fees. Updated
DISTILLED LEARNINGS (55th family entry; generalization count bumped
54/54 → 55/55).

**Self-correction (top-of-file mandate, general).** Re-checked git
log/status: clean history through Run 166's commit, no un-pushed or
reverted work pending. Re-checked for the Run 37 security-incident
pattern (disguised C2 loader + VS Code auto-run trigger): no `.vscode/`
anywhere in the repo, no `eval(` under `public/` — still remediated. DCA
self-correction check itself was not due this run (next actionable
2026-12-27, set by Run 166) — not re-run, per the standing dual-task
pattern (only re-run when due).

**Tests.** No production code was touched this run, only `research/`
files — `backend/app/` and `backend/tests/` are unmodified, so the full
pytest suite was not re-run beyond the pre-run baseline (`cd backend &&
.venv/bin/python -m pytest` → **107 passed, 0 failed**, confirmed before
any research work this run, matching Run 166's baseline exactly); would
have been required and must pass before any code/param change, per the
AUTO-IMPROVE mandate, had one been made.

**Memory hygiene.** `research/decisions.jsonl`: appended 9 NR Inside-Bar
Breakout entries, now at 233 active entries, still under
`rotate_archive.py`'s 250-entry trigger (ran it this run — "233 entries,
no rotation needed"). `RESEARCH_LOG.md`: headline run count bumped to 167
(~960 configs); file-size housekeeping performed this run — Run 152-166
had reached 15 full run-sections (the "~15 runs kept in full" floor) and
adding Run 167 would have pushed it to 16, so moved Run 152 (Williams
Fractal Breakout) into `research/archive/log-2026-12-15_run152.md.gz`
(byte-match verified before replacing it with a stub), keeping Run
153-167 at the floor. File remains well over the ~40KB soft guideline
(driven mainly by the now-55-family-long DISTILLED LEARNINGS block
itself, which cannot shrink without losing durable conclusions) — noted
again as a standing, not-yet-addressed gap, same observation as Run
139-166. No production code or default params changed; no revert needed.

Honesty over optimism: a 55th consecutive mechanically-distinct-family
reject, and the cleanest total-starvation shape (both fast TFs fully
starved to zero production trades at every param) since the Fisher
Transform/Force Index/RVI cluster. Zero surviving candidates anywhere in
the programme beyond the already-shipped DCA dip-buy feature.

## Run 168 — 2026-12-26, Raw Rate-of-Change (ROC) Threshold Crossover (56th strategy family), decisive reject

**Housekeeping.** Scheduled firing, fresh container. Found HEAD detached
at `f5a93f0` (Run 167's commit) with local `main` 1 commit behind — the
same recurring stale-local-ref pattern (Run 109/111/119/126/128/129/130/
134/144/148/151/152/153): `git checkout main && git merge --ff-only
f5a93f0` reattached the branch; `origin/main` was already at `f5a93f0`
(push had succeeded, only the local branch ref was stale), so `git push`
was a no-op. Built backend venv fresh, full test suite confirmed green
before any change (107 passed). Read `research/RESEARCH_LOG.md`
DISTILLED LEARNINGS and the tail of `research/decisions.jsonl` (233
active entries) per the standing protocol: 55 strategy families closed
as of Run 167, DCA self-correction next actionable date "2026-12-27 or
later" (set by Run 167) — not due yet (today is 2026-12-26), so this run
is a new strategy family test only, per the standing "new-family research
when self-correction isn't due" pattern. Also re-checked the Run 37
security-incident pattern (disguised C2 loader + VS Code auto-run
trigger): no `.vscode/` anywhere in the repo, no `eval(` under `public/`,
and the only `.woff2` files present are the three legitimately-named
FontAwesome files (`fa-solid-900`, `fa-brands-400`, `fa-regular-400`) —
still remediated, no recurrence.

**Research (new family): Raw ROC Threshold Crossover.** Per DISTILLED
LEARNINGS after Run 167, every momentum/derivative construction tried so
far applies at least one extra transformation on top of a plain
period-over-period percent price change before turning it into a signal:
TRIX (Run 135) takes the ROC of a triple-cascaded EMA; Coppock Curve (Run
139) sums two independent raw ROCs and WMA-smooths the sum; KST (Run 162)
blends four independently SMA-smoothed ROC series; ROC Acceleration/
"Jerk" (Run 165) differences a ROC series against its own lag (a genuine
2nd derivative). None of the 55 closed families tests a SINGLE,
UNBLENDED, UNSMOOTHED raw ROC at one period as the primary signal, read
via a MAGNITUDE-THRESHOLD crossing (rather than a zero-line cross, a
signal-line cross, or a sum-of-independents). This run closes that gap
directly: `ROC(p) = (close[i]/close[i-p] - 1) * 100`, the simplest
possible momentum primitive, with NO smoothing stage anywhere in its
construction. Entry/exit (long-only, mirroring the BTC Lead-Lag
Spillover framing of Run 155 but applied to the symbol's own price
series): BUY when ROC(period) crosses up through `+entry_thresh%`, exit
(SELL) when it crosses back down through `+exit_thresh%` (fixed at 0.0%
throughout, giving hysteresis against the entry threshold itself).
Exchange-side 2%/4% SL/TP unchanged throughout. Standalone class in
`research/experiments/roc_threshold_crossover.py`
(`ROCThresholdCrossoverStrategy`), not registered in
`app/strategies/registry.py`, no production files touched. Swept 3
(period, entry_thresh%) pairs — (14, 3.0%), (10, 2.0%), (20, 5.0%) — x 3
TFs (15m/1h/4h) = 9 configs, train 2026-07-29→2026-10-27 / test
2026-10-27→2026-12-26 (today), standard 8-symbol universe, fees 7.5bps,
slippage 4bps. Both production risk settings and a lock-disabled
diagnostic (`adaptive_enabled=False, auto_pause_enabled=False`) run per
config, per established precedent for fast-whipsaw-prone entries.

**Results (full sweep):**

| TF  | period/entry | PROD TRAIN pf | n   | PROD TEST pf | n   | DIAG TRAIN pf | n   | DIAG TEST pf | n   |
|-----|---------------|---------------|-----|--------------|-----|---------------|-----|---------------|-----|
| 15m | 14 / 3.0%     | 1.019         | 124 | 0.225        | 96  | 0.840         | 220 | 0.572         | 181 |
| 15m | 10 / 2.0%     | 1.280         | 175 | 0.443        | 143 | 0.951         | 365 | 0.766         | 358 |
| 15m | 20 / 5.0%     | 0.681         | 80  | 0.187        | 60  | 0.686         | 84  | 0.189         | 65  |
| 1h  | 14 / 3.0%     | 1.530         | 176 | 0.0          | 11  | 1.236         | 202 | 0.546         | 177 |
| 1h  | 10 / 2.0%     | 1.181         | 182 | 0.0          | 2   | 0.848         | 326 | 0.764         | 259 |
| 1h  | 20 / 5.0%     | **1.858**     | 91  | 0.618        | 71  | 1.862         | 91  | 0.766         | 85  |
| 4h  | 14 / 3.0%     | 0.927         | 54  | 0.407        | 41  | 0.918         | 112 | 0.641         | 112 |
| 4h  | 10 / 2.0%     | 0.530         | 23  | 0.683        | 43  | 0.989         | 164 | 0.658         | 142 |
| 4h  | 20 / 5.0%     | 1.130         | 51  | 0.473        | 35  | 1.229         | 74  | 0.397         | 61  |

**Result: 0/9 cleared both OOS bars.** Five of nine production configs
nominally cleared the train-side PF>1.1 floor on an adequate sample
(15m 10/2.0%, 1h 14/3.0%, 1h 10/2.0%, 1h 20/5.0%, 4h 20/5.0%) — the most
train-side support any family has shown since Zigzag (Run 164) — and
every one of them failed on test. The headline train-clears/test-craters
pair is 1h/period=20/entry=5.0% (train PF 1.858/n=91, the sweep's best
train PF and best win% at 50.55%, confirmed not a lock artifact by its
matching lock-disabled diagnostic train PF 1.862/n=91) → test PF
0.618/n=71, an ample and decisive collapse. 4h/20/5.0% shows the
identical shape at lesser magnitude (train 1.130/n=51 → test 0.473/n=35).
15m/10/2.0% also train-clears (1.280/n=175) → test collapses to
0.443/n=143. The two 1h/3% and 1h/2% (period=14, period=10) configs
nominally train-clear (1.530/n=176 and 1.181/n=182) but their test
windows were starved to a handful of trades by the probation lock
(n=11, n=2) with PF=0.0 on both — too thin to be a trade-count-floor
ambiguity (a PF of exactly 0.0 is already a decisive failure, not a
near-miss that could flip with more data), so logged `reject` rather
than `noise`. The three remaining configs (15m 14/3.0%, 15m 20/5.0%, 4h
10/2.0%) never reached the train-side floor at an adequate sample at
all. Win rates stayed in the 0-51% band throughout, and every test-side
$100/$1000 print was negative except the two thinnest 1h configs' tiny
near-zero prints (1h/14/3.0% at -$0.0206/-$0.206; 1h/10/2.0% at
-$0.0042/-$0.042).

**Decision: reject**, all 9 configs `reject` — see
`research/decisions.jsonl` for the per-config entries with full
rationale, including the lock-disabled diagnostic numbers. Closes the
"single unsmoothed raw ROC via magnitude-threshold crossing" cell of the
momentum-primitive matrix: whether a rate-of-change primitive is smoothed
before thresholding (TRIX), summed/blended across periods before
thresholding (Coppock/KST), differenced against its own lag (Jerk), or
used completely raw at a single period with a magnitude threshold instead
of a zero/signal-line cross (this run), the train-clears/test-craters
failure mode reproduces identically at 7.5bps fees — and this run in
particular shows that threshold-crossing framing doesn't help either,
despite producing more adequately-sampled train-side nominal clears
(5/9) than most prior single-ROC-based families managed.

**Verdict.** `cd backend && .venv/bin/python -m pytest` → **107 passed, 0
failed** (unchanged — no production code touched this run, only
`research/` files). `research/rotate_archive.py` run: 242 entries (233 +
9 ROC Threshold Crossover), still under the 250-entry rotation trigger,
no-op this run. Memory-hygiene: `RESEARCH_LOG.md` DISTILLED LEARNINGS
block got one new one-line family entry (56th) plus a generalization
clause closing the raw-unsmoothed-threshold-crossing cell of the
momentum-primitive matrix; headline run/config counts bumped to
168/~969/56; "Where this programme stands" family count corrected to 56.
File-size housekeeping: Run 153-167 had reached 15 full run-sections (the
"~15 runs kept in full" floor) and adding Run 168 would have pushed it to
16, so moved Run 153 (Volume Profile POC Mean Reversion) into
`research/archive/log-2026-12-15_run153.md.gz` (byte-match verified
before replacing it with a stub), keeping Run 154-168 at the floor. File
remains well over the ~40KB soft guideline (driven mainly by the
now-56-family-long DISTILLED LEARNINGS block itself, which cannot shrink
without losing durable conclusions) — noted again as a standing,
not-yet-addressed gap, same observation as Run 139-167. No production
code or default params changed; no revert needed.

Honesty over optimism: a 56th consecutive mechanically-distinct-family
reject — and, notably, the sweep with the MOST adequately-sampled
train-side nominal clears (5/9) of any recent family, all five still
collapsing decisively out-of-sample. Zero surviving candidates anywhere
in the programme beyond the already-shipped DCA dip-buy feature.

## Run 169 — 2026-12-26, Volume Z-Score Climax Reversal (57th strategy family), decisive reject

**Setup.** Scheduled firing, fresh container. Built backend venv fresh
(`python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt`),
reused nothing since the container starts clean each firing. `git log`/
`git status`: clean history through Run 168's commit, no un-pushed or
uncommitted changes. Read `RESEARCH_LOG.md` DISTILLED LEARNINGS (56
strategy families closed as of Run 168) and the tail of
`decisions.jsonl` (242 entries pre-run). Checked `fapi.binance.com`
(Binance Futures funding-rate public endpoint, no keys) as a candidate
fresh *data source* rather than another OHLCV reshuffle — returned HTTP
451 (geo-blocked from this container's network), so funding-rate-based
signals remain infeasible here; stayed within spot OHLCV, the only
reliably reachable public data source (`data-api.binance.vision`).

**Idea.** Volume Z-Score Climax Reversal — the 57th mechanically
distinct construction, and the first to apply a rolling z-score (mean/
std normalization) directly to raw traded VOLUME itself, rather than to
a price ratio (the only prior use of a z-score was Pairs Mean
Reversion's BTC/alt log-ratio) or folding volume into a price-change
magnitude (Force Index/EMV/CMF/MFI), a cumulative index (OBV/NVI/VPT/
Chaikin-ADL), an MA weight (VWMA), or a trend-reset accumulator (Klinger
VO). BUY on a down candle (`close<open`) whose volume z-score exceeds
`+z_thresh` — interpreted as a panic-selling exhaustion climax, distinct
from Capitulation Wick Reversal's wick-geometry+raw-volume-threshold
shape detector since there is no wick component here at all. Exit when
close crosses back above a short SMA(5). Long-only, exchange-side 2%/4%
SL/TP unchanged throughout. Standalone class in
`research/experiments/volume_zscore_climax_reversal.py`
(`VolumeZScoreClimaxReversalStrategy`), not registered in
`app/strategies/registry.py`.

**Sweep.** `vol_window=20` and `exit_sma=5` held fixed; swept
`z_thresh` in {2.0, 2.5, 3.0} x 3 TFs (15m/1h/4h) = 9 configs. Standard
8-symbol universe (BTC/ETH/SOL/BNB/XRP/LINK/DOGE/ADA vs USDT), fees
7.5bps, slippage 4bps, train `2026-07-29`→`2026-10-27` (150d-60d ago),
test `2026-10-27`→`2026-12-26` (60d-0d ago, today's anchor). Both a
production-risk run (adaptive probation lock ON, the live defaults) and
a lock-disabled diagnostic (`adaptive_enabled=False,
auto_pause_enabled=False`, never shipped, informational only) per
config, per established precedent for reversal/exhaustion entries that
risk probation-lock starvation.

**Results (full sweep):**

| TF  | z_thresh | PROD TRAIN pf | n    | PROD TEST pf | n    | DIAG TRAIN pf | n    | DIAG TEST pf | n    |
|-----|----------|---------------|------|--------------|------|---------------|------|---------------|------|
| 15m | 2.0      | 0.0 (starved) | 0    | 0.0 (starved)| 0    | 0.307         | 1811 | 0.337         | 1381 |
| 15m | 2.5      | 0.299         | 6    | 3.392        | 8    | 0.332         | 1247 | 0.320         | 971  |
| 15m | 3.0      | 0.920         | 36   | 0.222        | 38   | 0.343         | 857  | 0.295         | 652  |
| 1h  | 2.0      | 0.893         | 144  | 0.342        | 12   | 0.627         | 548  | 0.456         | 418  |
| 1h  | 2.5      | 0.884         | 167  | 0.257        | 41   | 0.714         | 381  | 0.439         | 282  |
| 1h  | 3.0      | 0.568         | 128  | 0.463        | 87   | 0.694         | 250  | 0.396         | 185  |
| 4h  | 2.0      | 0.841         | 43   | 0.514        | 55   | 0.533         | 119  | 0.397         | 124  |
| 4h  | 2.5      | 0.437         | 56   | 0.391        | 58   | 0.480         | 67   | 0.310         | 91   |
| 4h  | 3.0      | 0.275         | 30   | 0.169        | 41   | 0.283         | 30   | 0.239         | 57   |

**Result: 0/9 cleared both OOS bars**, the cleanest "no train-side
support anywhere" reject since KST (Run 162) — no config, production or
lock-disabled diagnostic, ever nominally cleared train PF>1.1 at any
TF/z_thresh. 15m/z=2.0 was starved to full production TRAIN+TEST n=0 by
the probation lock (the fast whipsaw entry triggers too often at tight
thresholds), confirmed not a lock artifact by its diagnostic (ample
samples, train 0.307/n=1811 → test 0.337/n=1381, decisively bad
regardless). 15m/z=2.5 produced a too-thin production pair (train
n=6, test n=8) with an eye-catching test PF of 3.392 — pure noise on 8
trades, logged as `noise` not a win; its diagnostic (ample samples)
confirms no real edge (train 0.332/n=1247 → test 0.320/n=971). Every
other config (15m/z=3.0 and all of 1h/4h) reached an adequate production
sample (n=30-167) but never approached the 1.1 train floor — best
adequate-sample production train PF only 0.92 (15m/z=3.0, n=36), best
diagnostic train PF only 0.714 (1h/z=2.5, n=381). Win rates and test-side
PFs stayed uniformly weak (test PF 0.169-0.514 outside the two
starved/noise cells), with no train-clears/test-craters ambiguity to
resolve anywhere — this sweep fails on the train side alone, before the
held-out test is even a relevant question.

**Decision: reject** (8 configs) / **noise** (1 config, 15m/z=2.5) — see
`research/decisions.jsonl` for the per-config entries with full
rationale, including the lock-disabled diagnostic numbers. Closes the
self-referential-z-score-of-volume cell, completing a second pass over
the volume-construction matrix (first closed, for the magnitude/
cumulative/weighting/reset/binning cells, at Run 157) with the one
remaining normalization scheme added and rejected: every mechanically
distinct way of folding volume into a signal tried so far — magnitude
scaling, cumulative accumulation (conditional or not), MA weighting,
trend-reset accumulation, price-distribution binning, and now
self-referential z-score normalization — fails identically at 7.5bps
fees.

**DCA self-correction:** not due this run (last genuine check Run 166,
2026-12-25, per the ~4-run cadence; next actionable check unchanged at
2026-12-27 per Run 167/168's note) — no-op, consistent with the standing
cadence.

**Verdict.** `cd backend && .venv/bin/python -m pytest` → **107 passed, 0
failed** (unchanged — no production code touched this run, only
`research/` files). `research/rotate_archive.py` run: 251 entries (242 +
9 Volume Z-Score Climax Reversal) crossed the 250-entry rotation trigger
— archived 131 old entries to
`research/archive/decisions-2026-12-09_to_2026-12-17.jsonl.gz`, kept 120
active. Memory-hygiene: `RESEARCH_LOG.md` DISTILLED LEARNINGS block got
one new one-line family entry (57th) plus a generalization clause
closing the volume-construction matrix's z-score cell; headline
run/config counts bumped to 169/~978/57. File-size housekeeping: Run
154-168 had reached 15 full run-sections (the "~15 runs kept in full"
floor) and adding Run 169 would have pushed it to 16, so moved Run 154
(Chaikin Oscillator Zero-Line Crossover) into
`research/archive/log-2026-12-16_run154.md.gz` (byte-match verified
before replacing it with a stub), keeping Run 155-169 at the floor. File
remains well over the ~40KB soft guideline (driven mainly by the
now-57-family-long DISTILLED LEARNINGS block itself, which cannot shrink
without losing durable conclusions) — noted again as a standing,
not-yet-addressed gap, same observation as Run 139-168. No production
code or default params changed; no revert needed.

Honesty over optimism: a 57th consecutive mechanically-distinct-family
reject, and the cleanest shape yet — no train-side support at any
TF/threshold, production or diagnostic, and the sweep's one thin,
eye-catching PF (3.392 on 8 trades) is exactly the kind of small-sample
noise this programme's anti-noise bar exists to filter out, not a near-
miss worth another look. Zero surviving candidates anywhere in the
programme beyond the already-shipped DCA dip-buy feature.

---

## Run 170 — 2026-12-28, Connors RSI Composite mean-reversion (58th strategy family) + DCA self-correction, decisive reject (closest near-miss yet) / no reversal

**Setup.** Scheduled firing, fresh container. Built backend venv fresh
(`.venv/bin/pip install -q -r requirements.txt`), full test suite
baseline confirmed passing (107 passed, 0 failed) before any change.
Read `research/RESEARCH_LOG.md` DISTILLED LEARNINGS (as of Run 169, 57
closed strategy families, 36th self-correction check due 2026-12-27 or
later) and `research/decisions.jsonl` (130 active entries) per the
standing memory protocol; did not read `research/archive/*.gz`.

**New construction.** Every oscillator/blend family closed so far derives
ONE signal series — directly (RSI/CCI/CMO/MFI/Stochastic/Fisher/RVI/BOP)
or as a weighted SUM of several SAME-TYPE sub-components (KST's 4
independently-smoothed ROCs; Ultimate Oscillator's 3 same-formula BP/TR
ratios; Coppock's 2 raw ROCs) — then crosses that single series against a
threshold or its own signal line. This run tests Connors RSI (CRSI;
Connors/Alvarez, *Short Term Trading Strategies That Work*), the first
construction to take an **unweighted arithmetic mean of three
heterogeneously-normalized sub-indicators**, each already bounded ~0-100
by a *different* normalization mechanism before the average is taken:
`CRSI = (RSI(close,3) + RSI(streak,2) + PercentRank(ROC(1),100)) / 3`,
where `streak` is the signed consecutive up/down close-streak length
(+N after N higher closes, -N after N lower closes). Long-only mean
reversion: BUY when CRSI crosses below `buy_thresh` (oversold), exit
(SELL) when CRSI crosses back above `exit_thresh=50`. Standalone research
class in `research/experiments/connors_rsi.py` (`ConnorsRSIStrategy`),
reusing the production `rsi()` helper from `app/strategies/indicators.py`
for both RSI terms; not registered in `app/strategies/registry.py`.
Swept `buy_thresh` ∈ {5, 10, 15} (classic Connors values) × TF ∈
{15m, 1h, 4h} = 9 configs, `exit_thresh=50` fixed, train
2026-07-29→2026-10-27 / test 2026-10-27→2026-12-28 (today), standard
8-symbol universe, fees 7.5bps, slippage 4bps. Evaluated under both
production risk defaults (adaptive probation ON) and, as a diagnostic
only (never shipped, never changes the production decision), with the
probation lock disabled.

**Results (full sweep):**

| TF  | buy_thresh | PROD TRAIN pf | n   | PROD TEST pf | n   | DIAG TRAIN pf | n   | DIAG TEST pf | n   |
|-----|-----------|---------------|-----|--------------|-----|---------------|-----|--------------|-----|
| 15m | 5         | 0.231         | 78  | 0.5          | 104 | 0.151         | 233 | 0.637        | 264 |
| 15m | 10        | 0.238         | 10  | 0.026        | 11  | 0.274         | 1117| 0.276        | 932 |
| 15m | 15        | 0.0           | 0   | 0.0          | 0   | 0.205         | 2589| 0.192        | 1898|
| 1h  | 5         | **1.235**     | 63  | **1.043**    | 77  | 1.195         | 63  | 1.06         | 77  |
| 1h  | 10        | 0.554         | 67  | 0.359        | 42  | 0.703         | 275 | 0.663        | 288 |
| 1h  | 15        | 0.007         | 10  | 0.0          | 1   | 0.494         | 639 | 0.565        | 578 |
| 4h  | 5         | 0.623         | 15  | 0.212        | 14  | 0.616         | 15  | 0.212        | 14  |
| 4h  | 10        | 0.548         | 58  | 0.509        | 54  | 0.742         | 80  | 0.541        | 54  |
| 4h  | 15        | 0.43          | 37  | 0.586        | 37  | 0.532         | 182 | 0.548        | 139 |

8/9 configs are clean rejects (train PF 0.0-0.623, mostly well under the
1.1 floor; `buy_thresh=15` at 15m starved to full production TRAIN+TEST
n=0 — the composite's 3-term average rarely dips that low at that TF).
**One config (1h, buy_thresh=5) is the closest near-miss this programme
has produced since the BTC Lead-Lag double-clear (Run 155, since closed
by the 3rd-window protocol):** PROD TRAIN pf=1.235/n=63 (win% 55.56)
genuinely clears the 1.1 floor at an adequate sample, and PROD TEST
pf=1.043/n=77 — an equally ample, held-out sample — lands just *under*
the floor: near-breakeven, not a collapse. Critically, this is nearly
identical to its lock-disabled diagnostic (train 1.195/n=63, test
1.06/n=77 — production and diagnostic numbers match almost exactly,
since n is identical on both), confirming the probation lock did not
distort this particular config and that 1.043 is the genuine underlying
out-of-sample signal, not a lock artifact in either direction.

**Decision: reject**, all 9 sweep configs — see `research/decisions.jsonl`
for full per-config rationale. The 1h/buy_thresh=5 config is explicitly
*not* promoted despite clearing train and coming within 0.06 of the test
floor: the anti-noise bar is OOS PF > 1.1, not "OOS PF approximately
1.1" — relaxing the bar for a promising-looking miss is exactly the kind
of curve-fitting-by-exception the train/test split exists to prevent.
Logged as `reject`, not `noise` (the sample is ample, not thin — this is
a genuine small-but-real underperformance, not an inconclusive thin
sample). Closes the "unweighted average of heterogeneously-normalized
sub-indicators" blend-construction cell: distinct from every
same-type-weighted-sum blend already closed (KST/Ultimate
Oscillator/Coppock), this shape also fails to generalize, though by the
narrowest margin recorded in the programme (0.057 short of the test PF
floor) — the composite nudges the signal closer to breakeven than any
single-mechanism oscillator tried before it, but does not cross into
genuine edge.

**Self-correction (top-of-file mandate + standing DCA protocol).**
Re-checked git log: local `main` matched `origin/main` at start of this
run, no un-pushed or reverted work pending. DCA self-correction standing
check (36th, due 2026-12-27 or later per Run 166's note) — due today
(2026-12-28, 3 days after Run 166's 2026-12-25 check). Ran
`research/experiments/dca_self_correction_run170.py`, all 3 windows
rolled forward 3 days vs Run 166 (older 2026-05-02→2026-07-31, train
2026-07-31→2026-10-29, test 2026-10-29→2026-12-28, anchor=today).
ON(dip_enabled=True, shipped) vs OFF avg capital-normalized ROI delta:
older +0.0385pp (dips=28, win-fraction 5/8), train -0.1097pp (dips=19,
win-fraction 0/8, now a **25-check unbroken negative train-delta streak,
Run 86-170**), test +0.2261pp (dips=56, win-fraction 8/8 — ON beats OFF
on test for a **36th consecutive check since Run 32**). Test dip-count
(56) unchanged vs Run 166's 56, delta down from +0.3288pp to +0.2261pp —
same order of magnitude, no reversal. Magnitude still economically
trivial (sub-0.5pp on $100/$1000 positions). **Shipped default
(dip_enabled=True, dip_threshold_pct=5.0, dip_multiplier=1.5) kept
unchanged — no revert needed.** Next actionable check 2026-12-30 or
later.

**$ impact.** Connors RSI: not adopted, so $0 change to live behavior on
any $100/$1000 position. DCA self-correction: reconfirms the existing
shipped dip-buy feature's small positive test-window tilt (+0.2261pp on
test-window capital, i.e. ~$0.23 per $100 invested in that window) —
unchanged from prior checks, no action taken.

**Tests.** `cd backend && .venv/bin/python -m pytest` → **107 passed, 0
failed, exit 0** — no regressions; no production code was touched this
run, only `research/` files, so no new tests were needed.

**Memory hygiene.** `research/decisions.jsonl`: appended 9 Connors RSI
sweep configs + 1 DCA self-correction entry (10 total), now at 130
active entries, still under `rotate_archive.py`'s 250-entry trigger
(checked this run via the script — no rotation fired). `RESEARCH_LOG.md`
DISTILLED LEARNINGS block updated: one new one-line family entry (58th,
Connors RSI) with its near-miss numbers; headline run/config/family
counts bumped to 170/~987/58; "Where this programme stands" narrative
chain extended with Run 169 (57th family) and Run 170 (58th family + 36th
self-correction check). File-size housekeeping: Run 155-169 had reached
15 full run-sections (the "~15 runs kept in full" floor) and adding Run
170 would have pushed it to 16, so moved Run 155 (BTC Lead-Lag Momentum
Spillover) into `research/archive/log-2026-12-16_run155.md.gz`
(byte-match verified before replacing it with a stub), keeping Run
156-170 at the floor. File remains well over the ~40KB soft guideline
(driven mainly by the now-58-family-long DISTILLED LEARNINGS block
itself, which cannot shrink without losing durable conclusions) — noted
again as a standing, not-yet-addressed gap, same observation as Run
139-169. No production code or default params changed; no revert needed.

Honesty over optimism: this run produced the closest approach to the
anti-noise bar since the BTC Lead-Lag double-clear that the 3rd-window
protocol later caught — and it was rejected anyway, on the stated rule
(test PF must *exceed* 1.1), not relaxed because the miss was narrow.
That is the discipline the bar exists to enforce. Zero surviving
candidates anywhere in the programme beyond the already-shipped DCA
dip-buy feature.

---

## Run 171 — 2026-12-28, Trend-Filtered EMA Pullback Bounce (59th strategy family), decisive reject (second same-day firing)

**Setup.** Scheduled firing, fresh container. Found `main` one commit
behind the detached `HEAD` it started on (Run 170's commit had landed on
`HEAD` but never fast-forwarded `main` or been pushed); fast-forwarded
local `main` to include it before starting new work — see
Self-correction below. Built backend venv fresh (`pip install -q -r
requirements.txt`), full test suite baseline confirmed passing (107
passed, 0 failed, exit 0) before any change. Read `research/RESEARCH_LOG.md`
DISTILLED LEARNINGS (as of Run 170, 58 closed strategy families, 36th
self-correction check done 2026-12-28, next actionable 2026-12-30) and
`research/decisions.jsonl` (139 active entries) per the standing memory
protocol; did not read `research/archive/*.gz`. DCA self-correction not
yet due (next actionable 2026-12-30, per Run 170's note), so this run
opens a 59th family instead, per the standing "new-family research when
self-correction isn't due" pattern.

**New construction (EMA Pullback Bounce).** Every two-line-cross
trend-following family closed so far (trend_momentum, VWMA, HMA, KAMA,
Vortex, DMI) enters on the CROSSOVER EVENT between a fast and slow line;
every breakout family (Donchian, Keltner, NR Inside-Bar, Williams
Fractal, Zigzag, Renko, ORB, Pivot Points) enters when price clears a
rolling or calendar-anchored EXTREME; every mean-reversion/oscillator
family fades a deviation with no separate trend-state gate. This run
tests the classic practitioner "EMA pullback" setup, never isolated here
as its own primary signal: a persistent TREND-STATE GATE (close above a
slow EMA(100) defines the regime) combined with an entry that requires
price to dip below a *different*, faster EMA and then recover back above
it — a bounce within an established trend, not a crossover between the
two lines and not a breakout past a channel extreme. `trend_ema =
EMA(close, 100)`, `fast_ema = EMA(close, fast_period)`. BUY when
`prev_close < prev_fast_ema AND close > fast_ema` while `close >
trend_ema` holds on the signal bar; exit (SELL) on `close < fast_ema`.
Standalone research class in `research/experiments/ema_pullback.py`
(`EmaPullbackStrategy`), reusing the production `ema()` helper from
`app/strategies/indicators.py`; not registered in
`app/strategies/registry.py`. Swept `fast_period` ∈ {10, 21, 34}
(`trend_period=100` fixed) × TF ∈ {15m, 1h, 4h} = 9 configs, same sweep
shape as every prior cross/trend family. Train 2026-07-29→2026-10-27,
test 2026-10-27→2026-12-28 (today), standard 8-symbol universe, fees
7.5bps, slippage 4bps. Both production risk defaults and a lock-disabled
diagnostic per config, per established precedent.

**Results (full sweep):**

| TF  | fast_period | PROD TRAIN pf | n  | PROD TEST pf | n  | DIAG TRAIN pf | n    | DIAG TEST pf | n    |
|-----|-------------|---------------|----|--------------|----|---------------|------|--------------|------|
| 15m | 10          | 0.0           | 0  | 0.0          | 0  | 0.435         | 3542 | 0.397        | 1903 |
| 15m | 21          | 0.0           | 0  | 0.0          | 3  | 0.466         | 2549 | 0.413        | 1334 |
| 15m | 34          | 0.0           | 0  | 0.0          | 0  | 0.456         | 2113 | 0.441        | 1106 |
| 1h  | 10          | 0.0           | 0  | 0.534        | 50 | 0.704         | 762  | 0.477        | 303  |
| 1h  | 21          | 0.0           | 0  | 0.325        | 17 | 0.637         | 536  | 0.633        | 221  |
| 1h  | 34          | 0.0           | 6  | 0.447        | 41 | 0.694         | 455  | 0.648        | 182  |
| 4h  | 10          | 0.0           | 0  | 0.0          | 0  | 0.794         | 277  | 0.361        | 35   |
| 4h  | 21          | **0.598**     | 30 | 0.0          | 0  | 0.734         | 187  | 0.286        | 20   |
| 4h  | 34          | 0.0           | 12 | 0.199        | 6  | 0.702         | 157  | 0.154        | 14   |

9/9 are clean rejects — no config, production or lock-disabled
diagnostic, ever nominally cleared train PF>1.1 anywhere in the sweep,
the cleanest "no train-side support at any granularity" reject since
KST/Volume Z-Score Climax Reversal (Run 162/169). 15m was starved to
full production TRAIN n=0 at every `fast_period` — the bounce-and-filter
entry rarely both pulls back and recovers within the same 15m bar often
enough to fire under the adaptive-risk probation lock — confirmed not a
lock artifact by lock-disabled diagnostics on very ample samples
(n=2113-3542), which independently topped out at train PF 0.466 (still
decisively under the floor). The best production train-side showing
anywhere in the sweep (4h, fast_period=21, train PF 0.598/n=30) stayed
well under 1.1; its own diagnostic (train PF 0.734/n=187, test PF
0.286/n=20) confirms no hidden edge either. Win rates stayed low
throughout (13-23% in both production and diagnostic), consistent with
the SL getting hit on a meaningful fraction of pullback entries before
the trend resumes — a fast, mechanically-explicable whipsaw shape, not a
train-clears/test-craters ambiguity.

**Decision: reject**, all 9 sweep configs — see `research/decisions.jsonl`
for full per-config rationale. Closes the "trend-gate decoupled from
entry-trigger line" construction: adding a dedicated, independently-
defined regime filter (slow EMA) on top of a bounce-off-a-faster-EMA
entry does not surface edge any better than trading the fast/slow
crossover directly (VWMA/HMA/KAMA/Vortex/DMI, all closed) or fading a
rolling extreme (Donchian/Keltner/etc., all closed).

**Self-correction (top-of-file mandate).** Re-checked git log at start of
run: local `main` was one commit behind the `HEAD` ref it had been left
on — Run 170's commit (`17c791f`) existed only on a detached `HEAD`, not
on `main` or `origin/main`, meaning it had been committed but never
fast-forwarded onto the branch or pushed in the prior session.
Fast-forwarded local `main` to `17c791f` (clean fast-forward, no
conflicts, nothing discarded) before starting this run's work; both Run
170's and this run's commits will be pushed together at the end of this
run so no work is lost. No strategy/param conclusion needed re-validating
this run (that is the standing DCA self-correction protocol's job, not
due until 2026-12-30 per Run 170's note).

**$ impact.** Not adopted, so $0 change to live trading behavior on any
$100/$1000 position.

**Tests.** `cd backend && .venv/bin/python -m pytest` → **107 passed, 0
failed, exit 0** — no regressions; no production code was touched this
run, only `research/` files, so no new tests were needed.

**Memory hygiene.** `research/decisions.jsonl`: appended 9 EMA Pullback
sweep configs, now at 139 active entries, still under
`rotate_archive.py`'s 250-entry trigger (ran it this run — "139 entries,
no rotation needed"). `RESEARCH_LOG.md` DISTILLED LEARNINGS block
updated: one new one-line family entry (59th, EMA Pullback Bounce) plus
a generalization clause closing the trend-gate-decoupled-from-entry-line
construction; headline run/config/family counts bumped to 171/~996/59;
"Where this programme stands" family count corrected to 59 and narrative
chain extended with Run 171 (59th family, self-correction not due).
File-size housekeeping: Run 156-170 had reached 15 full run-sections (the
"~15 runs kept in full" floor) and adding Run 171 would have pushed it to
16, so moved Run 156 (Volume-Weighted Moving Average Crossover) into
`research/archive/log-2026-12-17_run156.md.gz` (byte-match verified
before replacing it with a stub), keeping Run 157-171 at the floor. File
remains well over the ~40KB soft guideline (driven mainly by the now-
59-family-long DISTILLED LEARNINGS block itself, which cannot shrink
without losing durable conclusions) — noted again as a standing,
not-yet-addressed gap, same observation as Run 139-170. No production
code or default params changed; no revert needed.

Honesty over optimism: a 59th consecutive mechanically-distinct-family
reject, the cleanest "no train-side support anywhere" shape since
KST/Volume Z-Score, closing the trend-gate-decoupled-from-entry-line
construction cleanly. Zero surviving candidates anywhere in the
programme beyond the already-shipped DCA dip-buy feature.

---

## Run 172 — 2026-12-29, Multi-Timeframe Trend-Gated RSI Mean-Reversion (60th strategy family), decisive reject (inconclusive-by-thinness, not clean)

**Setup.** Scheduled firing, fresh container. Built backend venv fresh
(`python3 -m venv .venv && pip install -q -r requirements.txt`); full test
suite baseline confirmed passing (107 passed, 0 failed, exit 0) before any
change. Read `research/RESEARCH_LOG.md` DISTILLED LEARNINGS (as of Run
171, 59 closed strategy families, 36th self-correction check done
2026-12-28, next actionable 2026-12-30) and `research/decisions.jsonl`
(139 active entries) per the standing memory protocol; did not read
`research/archive/*.gz`. Re-checked git log: local `main` matched
`origin/main` at start of this run (both at Run 171's commit `1ba05b3`),
no un-pushed or reverted work pending — no fast-forward issue this time
(unlike Run 171's start-of-run finding). DCA self-correction not yet due
(next actionable 2026-12-30, per Run 171's note), so this run opens a
60th family instead, per the standing "new-family research when
self-correction isn't due" pattern.

**New construction (Multi-Timeframe Trend-Gated RSI Mean-Reversion).**
Every trend-gated family closed so far — `trend_momentum`'s EMA20/50
vote, EMA Pullback's `trend_ema=EMA(close,100)` (Run 171), every
two-line-cross family (VWMA/HMA/KAMA/Vortex/DMI) — computes its regime
filter from the SAME single-resolution OHLCV series the entry trades on:
one candle stream in, every derived line on one clock. `mean_reversion`
(BB+RSI, closed since Run 16) has a chronic train-clears/test-fails
"regime-luck" signature with no separate trend gate at all. No family so
far has joined TWO INDEPENDENTLY FETCHED candle series at two DIFFERENT
resolutions. This run tests the classic practitioner "higher-timeframe
confirmation" technique, never isolated here as its own primary
construction: an RSI(14) oversold-bounce entry (long-only mean reversion,
BUY when RSI crosses back up through an oversold floor, exit when RSI
crosses back above 50) fires only while a genuine, already-CLOSED
higher-timeframe candle's close sits above its own EMA(gate_trend_period)
— joined via `pd.merge_asof` (direction="backward") on the entry bar's
`open_time` against the gate candle's `open_time + gate_interval_ms`, so
the gate value used on any entry bar is always read from a candle that
finished printing strictly before that bar opened (no cross-timeframe
lookahead). Standalone research strategy class in
`research/experiments/mtf_rsi_gate.py` (`MtfRsiGateStrategy`), reusing
the production `ema()`/`rsi()` helpers and `interval_ms()` from
`app/backtest/data.py`; not registered in `app/strategies/registry.py`.
Swept three entry/gate TF pairs, each one practitioner "octave" apart
(15m entry/1h gate, 1h entry/4h gate, 4h entry/1d gate) x
`gate_trend_period` ∈ {20, 50, 100} = 9 configs. Train
2026-07-31→2026-10-30, test 2026-10-30→2026-12-29 (today), standard
8-symbol universe, fees 7.5bps, slippage 4bps. Both production risk
defaults and a lock-disabled diagnostic per config, per established
precedent.

**Results (full sweep):**

| entry/gate | trend_period | PROD TRAIN pf | n   | PROD TEST pf | n  | DIAG TRAIN pf | n   | DIAG TEST pf | n  |
|------------|--------------|---------------|-----|--------------|----|---------------|-----|---------------|----|
| 15m/1h     | 20           | 0.055         | 12  | 0.649        | 26 | 0.055         | 12  | 0.649         | 26 |
| 15m/1h     | 50           | 0.22          | 65  | 0.759        | 51 | 0.221         | 65  | 0.761         | 51 |
| 15m/1h     | 100          | 0.3           | 112 | 0.815        | 61 | 0.322         | 116 | 0.82          | 61 |
| 1h/4h      | 20           | 1.624         | 6   | 0.346        | 4  | 1.624         | 6   | 0.346         | 4  |
| 1h/4h      | 50           | 1.245         | 29  | 0.16         | 3  | 1.245         | 29  | 0.16          | 3  |
| 1h/4h      | 100          | **1.113**     | 58  | 0.321        | 2  | 1.11          | 58  | 0.321         | 2  |
| 4h/1d      | 20           | 0.447         | 5   | 0.0          | 0  | 0.447          | 5  | 0.0           | 0  |
| 4h/1d      | 50           | 1.289         | 21  | 0.0          | 0  | 1.379          | 21 | 0.0           | 0  |
| 4h/1d      | 100          | 0.774         | 28  | 0.0          | 0  | 0.83           | 28 | 0.0           | 0  |

0/9 clears the anti-noise bar outright, but this sweep has a different
shape from almost every prior family: production and diagnostic numbers
are nearly identical throughout (the adaptive-sizing probation lock was
*not* a material factor here, unlike the majority of recent families),
and instead of a clean train-clears/test-craters pair or a flat below-1.1
ceiling, the dominant failure mode is **signal infrequency**. 15m/1h
decisively fails train at every `gate_trend_period` (best 0.3/n=112,
ample sample) despite a healthier-looking test PF (0.815/n=61) — no
train-side support to even confirm, so the test number is moot there.
1h/4h and 4h/1d each produced a THIN near-miss where train PF nominally
cleared 1.1: 1h/4h `trend_period=20` (1.624/n=6), `=50` (1.245/n=29, one
trade short of the 30-trade floor), and the sweep's headline case
`=100` (1.113/n=58, clearing BOTH train-side bars) — but its held-out
test window produced only 2 trades (PF 0.321), several times thinner than
even the 30-trade floor requires, let alone enough to judge. 4h/1d
`trend_period=50` similarly clears train (1.289/n=21, just under the
trade floor) while test is completely silent (n=0) — the slowest TF pair
fires too rarely in the 60-day test window for any read at all. Per the
anti-noise bar (OOS PF>1.1 AND >=30 OOS trades), none of these configs
clears — the thin test samples cannot confirm generalization, matching
the Run 138 Williams Alligator precedent for a train-clearing/
test-too-thin configuration — but they also cannot be dismissed as a
clean, confident reject the way the 15m/1h and 4h/1d-at-periods-20/100
configs can. Win rates on the 1h/4h near-misses were elevated on train
(63.79-66.67%) consistent with a real, small bounce edge that simply
doesn't fire often enough at this TF-pair/gate-period combination to
accumulate a usable out-of-sample sample in a 60-day window.

**Decision: reject** for 6/9 configs (clean fails: 15m/1h all three
periods, 4h/1d periods 20 and 100) and **noise** for 3/9 (1h/4h all three
periods, 4h/1d period 50 — thin-sample train nominal clears with
inconclusive or silent test sides) — see `research/decisions.jsonl` for
full per-config rationale. Not promising: no config reaches the required
>=30 OOS trades with OOS PF>1.1 simultaneously. Closes the "regime gate
read from a genuinely different, coarser, independently-fetched
timeframe" construction as the 60th mechanically distinct strategy
family — see new DISTILLED LEARNINGS generalization clause. The
headline-cell result (1h/4h, trend_period=100) is flagged for awareness
rather than as a reversible open question: were a future run to revisit
multi-timeframe gating, a longer OOS window (not just a wider test range
but more total historical span, since the 1h/4h pair only fires ~60
times a quarter) would be needed before this cell could be judged either
way — not planned as follow-up work absent new evidence changing the
cost/benefit of re-opening a closed axis.

**Self-correction (top-of-file mandate).** Re-checked git log at start of
run: local `main` matched `origin/main` exactly (Run 171's commit), no
fast-forward or un-pushed-work issue this run. DCA self-correction
standing check: last genuine check Run 170 (2026-12-28, 36th check), next
actionable date 2026-12-30 per Run 171's note — not due today
(2026-12-29), skipped on schedule, continuing the "new-family research
when self-correction isn't due" pattern (precedent: Run 159/160/163-165/
167-169/171).

**$ impact.** Not adopted, so $0 change to live trading behavior on any
$100/$1000 position.

**Tests.** `cd backend && .venv/bin/python -m pytest` → **107 passed, 0
failed, exit 0** — no regressions; no production code was touched this
run, only `research/` files, so no new tests were needed.

**Memory hygiene.** `research/decisions.jsonl`: appended 9 Multi-Timeframe
RSI Gate sweep configs (6 reject, 3 noise), now at 148 active entries,
still under `rotate_archive.py`'s 250-entry trigger (ran it this run —
"148 entries, no rotation needed"). `RESEARCH_LOG.md` DISTILLED LEARNINGS
block updated: one new family entry (60th) plus a new generalization
clause closing the cross-timeframe-regime-gate construction; headline
run/config/family counts bumped to 172/~1005/60; "Where this programme
stands" family count corrected to 60 and narrative chain extended with
Run 172 (60th family, self-correction not due). File-size housekeeping:
Run 157-171 had reached 15 full run-sections (the "~15 runs kept in
full" floor) and adding Run 172 would have pushed it to 16, so moved Run
157 (Klinger Volume Oscillator) into
`research/archive/log-2026-12-17_run157.md.gz` (byte-match verified
before replacing it with a stub), keeping Run 158-172 at the floor. File
remains well over the ~40KB soft guideline (driven mainly by the
60-family-long DISTILLED LEARNINGS block itself, which cannot shrink
without losing durable conclusions) — noted again as a standing,
not-yet-addressed gap, same observation as Run 139-171. No production
code or default params changed; no revert needed.

Honesty over optimism: a 60th consecutive mechanically-distinct-family
closure, but the least clean-cut reject shape in several runs — three
thin train-side nominal clears that the held-out data was simply too
sparse to confirm or refute, rather than a flat below-1.1 ceiling or a
decisive train-clears/test-craters collapse. Logged as inconclusive-by-
thinness (noise), not a win: the anti-noise bar requires both OOS PF>1.1
AND >=30 OOS trades, and no config reached both simultaneously. Zero
surviving candidates anywhere in the programme beyond the already-shipped
DCA dip-buy feature.

---

## Run 173 — 2026-12-29, Cross-Sectional Market-Breadth Regime Filter (61st strategy family), decisive reject (second same-day firing)

**Setup.** Scheduled firing (`0 2,14 * * *`, so a second firing today after
Run 172 at 02:02 UTC), fresh container. Built backend venv fresh
(`python3 -m venv .venv && pip install -q -r requirements.txt`); full test
suite baseline confirmed passing (107 passed, 0 failed, exit 0) before any
change. Read `research/RESEARCH_LOG.md` DISTILLED LEARNINGS (as of Run 172,
60 closed strategy families, 36th self-correction check done 2026-12-28,
next actionable 2026-12-30) and `research/decisions.jsonl` (148 active
entries) per the standing memory protocol; did not read
`research/archive/*.gz`. Re-checked git log at start of run: this fresh
container's local `main` was still pointed at Run 171's commit (`1ba05b3`)
with Run 172's commit (`df672ff`) sitting as a detached `HEAD` not yet
fast-forwarded onto the local branch — same shape as the Run 171 start-of-run
finding, expected here since each scheduled firing gets a fresh container
cloned before the prior firing's in-container branch state is necessarily
reflected. Confirmed `df672ff` was already fast-forward-merged into
`origin/main` on GitHub (`git fetch` + `merge-base --is-ancestor` both
confirmed yes), so no work was at risk of being lost; fast-forwarded local
`main` to `origin/main` (clean fast-forward, nothing discarded) before
starting this run's work. DCA self-correction not yet due (next actionable
2026-12-30, per Run 172's note), so this run opens a 61st family instead,
per the standing "new-family research when self-correction isn't due"
pattern.

**New construction (Cross-Sectional Market-Breadth Regime Filter).** Three
cross-symbol constructions are closed: momentum ROTATION (rank the 8
symbols by return, buy the leader, Run 20/65), two-legged PAIRS
mean-reversion (long-the-laggard/short-the-leader on a price-ratio spread,
Run 20/66), and BTC LEAD-LAG momentum spillover (regress each altcoin's
return onto ONE reference asset [BTC] with a lag, Run 155). All three
compare symbols PAIRWISE or RANK them against each other or a single
reference. None computes one AGGREGATE statistic across the WHOLE universe
and applies it uniformly to every symbol's own, independent entry signal —
the classic equity-market "breadth" technique (% of constituents trading
above their own moving average), adapted here to the 8-symbol crypto
universe:

  breadth(t) = (# of the 8 symbols with close > EMA(close, breadth_period)
                at time t) / 8

Gate: every symbol's own RSI(14) oversold-bounce entry (long-only mean
reversion, the classic trigger closed since Run 16, reused here with a new
gate — same entry shape as Connors RSI/MTF-RSI-gate) fires only while
breadth >= breadth_threshold — i.e. a majority-style vote that the broad
market is already trending up before buying a local dip in one symbol.
Mechanically distinct from every already-closed per-symbol trend gate
(trend_momentum/EMA-Pullback/VWMA/HMA/KAMA/Vortex/DMI/MTF-RSI-gate all read
a trend line computed from only THAT symbol's own candles, even MTF-gate's
higher-TF read) and from BTC lead-lag (one reference asset, not an
8-way aggregate vote). Breadth is computed once per bar from all 8 symbols'
own same-timeframe closes (same exchange, same TF, same candle grid — a
straight outer-join on `open_time`, no cross-timeframe fetch, no
lookahead: breadth at bar i only ever uses close[i] data every symbol's own
entry signal already has). Standalone research strategy class in
`research/experiments/market_breadth_gate.py` (`MarketBreadthGateStrategy`),
reusing the production `ema()`/`rsi()` helpers from `app/strategies/
indicators.py`; not registered in `app/strategies/registry.py`. Swept
timeframe in {1h, 4h} x breadth_period in {20, 50} x breadth_threshold in
{0.5, 0.625} = 8 configs (a 2x2x2 cube rather than the usual 9-config
3-TF sweep — 15m excluded because an only-8-constituent breadth read flips
too fast at 15m to carry regime information, precedent: Run 172's thin
15m/1h cell). Train 2026-07-31→2026-10-30, test 2026-10-30→2026-12-29
(today), standard 8-symbol universe, fees 7.5bps, slippage 4bps. Both
production risk defaults and a lock-disabled diagnostic per config, per
established precedent.

**Results (full sweep):**

| TF | breadth_period | breadth_threshold | PROD TRAIN pf | n  | PROD TEST pf | n | decision |
|----|-----------------|--------------------|---------------|----|--------------|---|----------|
| 1h | 20              | 0.5                 | 1.668         | 13 | 0.421        | 9 | noise    |
| 1h | 20              | 0.625               | 3.354         | 10 | 0.331        | 6 | noise    |
| 1h | 50              | 0.5                 | 0.082         | 4  | n/a          | 2 | reject   |
| 1h | 50              | 0.625               | 0.0           | 1  | n/a          | 2 | reject   |
| 4h | 20              | 0.5                 | 0.56          | 2  | 0.0          | 0 | reject   |
| 4h | 20              | 0.625               | 0.0           | 0  | 0.0          | 0 | reject   |
| 4h | 50              | 0.5                 | 0.0           | 2  | 0.0          | 0 | reject   |
| 4h | 50              | 0.625               | 0.0           | 0  | 0.0          | 0 | reject   |

Diagnostic (lock-disabled) numbers were IDENTICAL to production throughout
for every config — the probation lock never engaged once, confirming the
result is a genuine property of the construction's signal frequency, not a
lock artifact (unlike most prior families). 0/8 clears the anti-noise bar,
but the dominant failure mode here is neither a train-clears/test-craters
collapse (Chande/MFI/BOP/etc.) nor a flat sub-1.1 ceiling (most families)
nor the MTF-gate's (Run 172) "fires adequately on one side only" shape — it
is total SIGNAL STARVATION on an extreme scale: no config reached anywhere
near the 30-trade floor on EITHER side (best n=13 train/n=9 test; half the
cube produced 0-2 trades total in a 90-day train window). Requiring a
MAJORITY of only 8 constituents to simultaneously sit in an EMA-uptrend,
ANDed with an already-selective RSI oversold-bounce trigger, is simply too
restrictive a conjunction at this universe size: real equity-market breadth
works because it aggregates thousands of constituents into a smoothly
varying statistic, but with only 8 symbols the majority-vote fraction can
only take 9 discrete values (0/8, 1/8, ..., 8/8) and tends to sit for long
stretches on one side of a 0.5 or 0.625 threshold, starving the gated entry
almost completely at the slower breadth_period=50 setting and at 4h
resolution. The 2 configs that did fire a nominal amount (1h,
breadth_period=20, both thresholds) show the sweep's highest train PFs
(1.668 and 3.354) at n=10-13 — the purest small-sample-high-PF noise shape
in the cube, not evidence of edge, and their test sides (n=6-9) collapse
to PF 0.3-0.4 anyway.

**Decision: reject** for 6/8 configs (clean signal-starvation fails: both
1h/breadth_period=50 configs and all four 4h configs) and **noise** for 2/8
(1h/breadth_period=20, both thresholds — thin-sample train nominal clears,
inconclusive/collapsing test sides) — see `research/decisions.jsonl` for
full per-config rationale. Not promising: no config reaches the required
>=30 OOS trades with OOS PF>1.1 simultaneously; most configs don't reach
30 trades even summed across train+test. Closes the "aggregate cross-
sectional vote across the whole universe" construction as the 61st
mechanically distinct strategy family — see new DISTILLED LEARNINGS
generalization clause. Unlike the Run 172 MTF-gate near-misses, no cell
here is flagged for awareness as a longer-window follow-up candidate: the
signal starvation is severe enough (literal zero-trade cells) at every
param combination tried that a materially larger breadth-period/threshold
grid would need to approach the already-closed ungated `mean_reversion`
baseline's behavior to fire more often, which would just re-test an axis
already closed since Run 16 — not a new question worth reopening.

**Self-correction (top-of-file mandate).** Verified `df672ff` (Run 172) was
already pushed to `origin/main` before doing any new work this run (see
Setup above) — no work was at risk, just a local fast-forward needed in
this fresh container. DCA self-correction standing check: last genuine
check Run 170 (2026-12-28, 36th check), next actionable date 2026-12-30 per
Run 171's note — not due today (2026-12-29, second firing), skipped on
schedule, continuing the "new-family research when self-correction isn't
due" pattern (precedent: Run 159/160/163-165/167-169/171/172).

**$ impact.** Not adopted, so $0 change to live trading behavior on any
$100/$1000 position.

**Tests.** `cd backend && .venv/bin/python -m pytest` → **107 passed, 0
failed, exit 0** — no regressions; no production code was touched this
run, only `research/` files, so no new tests were needed.

**Memory hygiene.** `research/decisions.jsonl`: appended 8 Market-Breadth
Gate sweep configs (6 reject, 2 noise), now at 156 active entries, still
under `rotate_archive.py`'s 250-entry trigger (ran it this run — "156
entries, no rotation needed"). `RESEARCH_LOG.md` DISTILLED LEARNINGS block
updated: one new family entry (61st) plus a new generalization clause
closing the aggregate-cross-sectional-vote construction; headline
run/config/family counts bumped to 173/~1013/61; "Where this programme
stands" cross-symbol-construction count corrected to 4 and narrative chain
extended with Run 173 (61st family, self-correction not due). File-size
housekeeping: Run 158-172 had reached 15 full run-sections (the "~15 runs
kept in full" floor) and adding Run 173 would have pushed it to 16, so
moved Run 158 (self-correction-only run) into
`research/archive/log-2026-12-21_run158.md.gz` (byte-match verified before
replacing it with a stub), keeping Run 159-173 at the floor. File remains
well over the ~40KB soft guideline (driven mainly by the 61-family-long
DISTILLED LEARNINGS block itself, which cannot shrink without losing
durable conclusions) — noted again as a standing, not-yet-addressed gap,
same observation as Run 139-172. No production code or default params
changed; no revert needed.

Honesty over optimism: a 61st consecutive mechanically-distinct-family
reject, and the cleanest signal-starvation shape yet — not a thin
near-miss like the Run 172 MTF-gate, but a flat wall of zero-to-single-
digit trade counts across nearly the whole sweep, closing the "aggregate
cross-sectional vote" construction with no cell worth flagging for later
follow-up. Zero surviving candidates anywhere in the programme beyond the
already-shipped DCA dip-buy feature.
