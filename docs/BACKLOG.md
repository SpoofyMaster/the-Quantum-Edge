# Backlog

Legend: `[ ]` open · `[x]` done · `[!]` blocked (reason) · `[?]` needs user decision/approval

## Research (Days 1–3)
- [x] R-1 Repository scaffold, rules (CLAUDE.md), config, CI — Day 1
- [x] R-2a Literature review draft (docs/research/literature_review.md) — Day 1
- [ ] R-2b Verify every citation's bibliographic details and key numbers (needs web access to journals/SSRN)
- [!] R-3 Official IC Markets Raw specs per symbol (icmarkets.com blocked) → user can verify via MT5 Specification (see broker_specs.md)
- [x] R-4 Hypothesis register H-01…H-10 with measurable definitions — Day 1
- [ ] R-5 Economic-calendar source for tier-1 news blackout (H-10) — find a licensed/free historical calendar with timestamps
- [x] R-6 De-seasonalised impulse (qe.features.seasonal_sigma) + causality test — Day 2

## Infrastructure (done Day 1, all unit-tested)
- [x] I-1 Canonical M1 bid/ask schema + quality report
- [x] I-2 Dukascopy .bi5 decoder + M1 aggregation; HistData parser; MT5 spread export script (uncompiled)
- [x] I-3 DST-correct sessions, FX day (17:00 NY), rollover blackout
- [x] I-4 Cost model (spread + commission + slippage, USD conversion) and cost-in-R
- [x] I-5 Risk engine (0.20% sizing incl. costs, 1% daily lockout, open-risk cap, correlation guard, breaker)
- [x] I-6 Execution-aware trade simulator (next-bar fill, stop-first, gap fills, time exit ≤120m, rollover exit)
- [x] I-7 Purged/embargoed walk-forward, final-test lock, trial registry
- [x] I-8 Stats: stationary bootstrap, PSR, DSR, MC drawdown, calibration (Brier/ECE)

## Data (Days 4–7)
- [x] D-1 M1 2020-01→2025-06 for 5 symbols via GitHub Actions (HistData, bid-only) — Day 2. Dukascopy returned HTTP 503 to GitHub runners → [!] D-1b observed bid/ask source still missing
- [?] D-2 User exports IC Markets MT5 M1 + spread (`tools/mql5/ExportM1WithSpread.mq5`) to measure broker-specific spreads
- [x] D-3 Volatility seasonality + cost-in-R by session (EXP004) — Day 2. Spread part blocked (no observed spreads)
- [x] D-4 Data-quality report per symbol/year (EXP004) — Day 2; [ ] D-4b reconcile against a second source
- [?] D-5 User runs `pine/tools/m1_coverage_probe.pine` on TradingView M1 for each symbol and reports first-bar date

## Probability engine (Days 8–12)
- [x] P-1 Event-conditional meta-label models on strategy trades (EXP006) — no OOS value → rejected
- [x] P-2 Cost/regime-only baseline implemented and compared (EXP006)
- [x] P-3 Competing-risks cumulative incidence tooling (qe.survival) — Day 2; [ ] apply to a future candidate
- [ ] P-4 Candidate models: calibrated logistic, HMM regime, GARCH vol forecast, CUSUM change-points — keep only what adds OOS value
- [x] P-5 SNR/cost frontier on real data (EXP008): best net IR ≈ 0.02 → 20–40 years for t=3

## Validation / later
- [x] V-1 Cost stress: spread ×2, slippage 3 ticks, +1 bar latency (EXP006/007)
- [ ] V-2 Parameter-stability heatmaps
- [x] V-3 Per-year breakdowns (EXP006/007); session split built into families
- [ ] V-4 Probability of Backtest Overfitting (CSCV)
- [x] T-1 Pine v6 research prototype + dashboard (pine/quantum_edge_impulse_reversion.pine) — NOT compiled; demo/paper only
- [x] Q-1 MQL5 EA — APPROVED by the project owner on 2026-09-26 for Strategy Tester/demo testing; implemented as mql5/QuantumEdgeImpulseReversion.mq5 (NOT compiled; real accounts log-only). [?] U-4 User: compile + run the tester per mql5/README.md and send the report + QE_tester_summary.csv

## Day 2 outcome and next research cycle (needs user input or new data)
- [x] EXP005 event study (275 cells, FDR), EXP006 executable strategies + stress + meta-labels, EXP007 pre-registered validation look, EXP008 SNR frontier
- [x] Final deliverables: docs/deliverables/{FINAL_REPORT, REPRODUCE, paper_trading_plan, mql5_spec}.md
- [?] U-1 User: compile `pine/quantum_edge_impulse_reversion.pine` and `pine/tools/m1_coverage_probe.pine` on TradingView; report errors or first-bar dates
- [?] U-2 User: verify IC Markets specs in MT5 (docs/research/broker_specs.md); export M1 + spread with tools/mql5/ExportM1WithSpread.mq5
- [?] U-3 User: decide whether to run the forward paper test (docs/deliverables/paper_trading_plan.md)
- [ ] N-1 Re-run EXP005/006 with observed spreads once U-2 data exists (new trial family; validation already used once for H-11 only)
- [ ] N-2 New information sources for new hypotheses: economic-calendar surprises; order-flow data
- [ ] N-3 Retry Dukascopy from CI with low concurrency (503 may be rate-limiting); reconcile vs HistData (D-4b)

## Video strategy reconstruction — tomtrades "I Made $1.4M Trading Gold" (session 2026-10-04, journal day03)
- [x] VS-1 Access the video: metadata, chapters, full auto-captions, storyboard frames. Video stream blocked (YouTube
  bot-check / HTTP 403 from the sandbox) → frames are 320×180 only; prices/times unreadable.
- [x] VS-2 Research docs in `research/`: transcript map, supplementary definitions (S1–S9, same author), rulebook,
  trade database (6 examples), ambiguity register (21 items), algorithm spec, pseudocode, Phase-14 replication test.
- [x] VS-3 Python reference `qe/video_strategy/` + tests (structure, causality, 6 video-example fixtures) — CI green.
- [x] VS-4 MQL5 EA `mql5/VideoStrategyEA/` (9 files) — **NOT compiled**; mechanical check `tools/mql5_static_check.py` passes.
- [x] VS-5 EXP009 pre-registered reference backtest: **REJECTED** (V0 −0.164R, CI [−0.262, −0.061]; DXY gate adds
  nothing; M15 variant 0 trades) — `reports/BACKTEST_REPORT.md`.
- [?] U-5 User: compile `mql5/VideoStrategyEA` in MetaEditor; send the full Errors tab (errors + warnings).
- [?] U-6 User: Strategy Tester (XAUUSD M1, real ticks, 2020-01 → 2025-06): defaults + `PULLBACK_50`, `M15`,
  `H1_AND_M15`; send the tester report and `VSEA_trades_*.csv` / `VSEA_events_*.csv` from Common/Files.
- [?] U-7 User decision on the two CRITICAL ambiguities: default entry (A-01: BREAK vs PULLBACK_50) and candle mode
  (A-07: H1 vs H1_AND_M15).
- [?] U-8 User (optional): a higher-resolution copy of the video or the exact dates/times of the "Monday" and
  "Wednesday" live trades, for a real-price replay (those dates are in the locked final-test period → freeze first).
- [ ] VS-6 Tick-built 10-second bars for the "shift within the shift" refinement (A-17).
- [ ] VS-7 Check IC Markets MT5 for a dollar-index symbol; else confirm the six synthetic-DXY components are listed.
- [ ] VS-8 Python ↔ EA parity run on the same MT5-exported data once U-6 exists (compare signal times and reason codes).

## Indicator port — "ICT Concepts [LuxAlgo]" Balance Price Range (session 2026-10-07, journal day04)
- [x] LX-1 Parameter reference of the whole script (`research/indicators/ICT_CONCEPTS_PARAMETERS.md`) and exact
  BPR spec, revision 2 after an independent re-derivation (`research/indicators/LUXALGO_BPR_SPEC.md`).
- [x] LX-2 Python reference `qe/indicators/luxalgo_bpr.py` + 42 scenario tests.
- [x] LX-3 MT5 indicator `mql5/Indicators/LuxAlgo_BPR/` (live forming-bar emulation, Fibonacci-BPR, alert, parity
  export) — **NOT compiled**. Logic checked bar by bar against the reference via the C++ harness test.
- [x] LX-4 Browser live replay `research/indicators/preview/LuxAlgo_BPR_live_replay.html` (+ JS parity test).
- [?] U-9 User: compile `LuxAlgo_BPR.mq5` in MetaEditor; send all compiler messages.
- [?] U-10 User (optional): run with `InpExportCSV=true`, send `MQL5/Files/LuxAlgo_BPR_<symbol>_<period>.csv` →
  `python tools/luxbpr_parity.py <file>`.
- [?] U-11 User (optional): TradingView screenshot (same symbol/timeframe, BPR on) for a visual cross-check.
- [x] LX-5 Owner sketch "BPR retest long" read and turned into an execution playbook
  (`research/indicators/BPR_RETEST_PLAYBOOK.md`), registered as **H-13 HYPOTHESIS**.
- [x] LX-6 EXP010: pre-registered backtest of H-13 (XAUUSD M1 2020-01 → 2025-06, 7 trials): **REJECTED**
  (V0 −0.368R, CI [−0.705, +0.030]; every variant negative) — `reports/EXP010_BPR_FVG_EA_REPORT.md`.

## BPR + FVG Expert Advisor (session 2026-10-08, journal day05)
- [x] EA-1 Spec `research/indicators/BPR_FVG_EA_SPEC.md` (setups, life cycle, execution, risk, display, parity contract).
- [x] EA-2 MQL5 EA `mql5/BprFvgEA/` (LuxAlgo zones on chart + BPR/FVG retest setups; tester/demo only, real accounts
  log-only) — **NOT compiled**.
- [x] EA-3 Python reference `qe/strategies/bpr_fvg.py` (detector + simulator, 63 tests) and EA-vs-Python parity harness
  (`tests/test_bpr_fvg_ea_harness.py`, 10 configurations, mutation-checked).
- [x] EA-4 Adversarial review (24 findings; 4 critical/major trading-safety issues in the execution layer) → fixed.
- [?] U-12 User: compile `mql5/BprFvgEA` in MetaEditor; run the Strategy Tester (XAUUSD M1, real ticks,
  2020-01-01 → 2025-06-30, defaults) and send the report + `BFEA_trades_*_TESTER.csv` for comparison with EXP010.

## BprFvgEA v2: the owner's BPR rejection → breakout → Fibonacci setup (session 2026-10-09, journal day06)
- [x] EA-5 Diagnose "the EA is not placing limit orders" (owner test of v1): the cost (≤ 0.15 R) and reward:risk
  (≥ 1) checks failed silently on most M1 zones, so setups stayed ARMED without a log line. v1 is frozen in
  `mql5/archive/BprFvgEA_v1_H13` (REJECTED by EXP010).
- [x] EA-6 Spec of the owner's rule, with each phrase's reading: `research/indicators/BPR_BREAKOUT_FIB_SPEC.md`.
  H-14 registered as HYPOTHESIS.
- [x] EA-7 `mql5/BprFvgEA` v2. **NOT compiled.**
  - New pure detector, with up to three limit orders per setup at 50 / 61.8 / 71 %.
  - Robust placement: RETURN filling for limits, GTC fallback, algo-trading checks.
  - Diagnostics panel, `DIAG` log lines and a start-up self-check.
  - Per-setup drawings: touches, breakout, Fibonacci.
- [x] EA-8 Python reference `qe/strategies/bpr_breakout.py`.
  - 50 tests, including causality.
  - C++ parity harness with simulated fills and exits: 55 cases + coverage test; 22 mutations caught.
- [x] EA-9 Adversarial review of v2 (compile, execution, conformance) + fixes (journal day06).
- [?] U-13 User: compile `mql5/BprFvgEA` v2 and send every compiler message. Then run the Strategy Tester on XAUUSD
  M1, real ticks, any period up to 2025-06-30. Send:
  - the `[BFEA]` Experts lines (`SELF-CHECK`, `DIAG`);
  - the report;
  - `BFEA2_*_TESTER.csv`.
- [ ] EXP011 Pre-register a backtest of H-14 (XAUUSD M1 2020-01 → 2025-06, spec defaults, bar-based simulator of the
  three entries). It needs a Python execution simulator for v2 first. Do not look at results before the
  pre-registration commit.
- [x] EA-10 v3 (2026-10-10, journal day07): on/off switches `InpUseCostFilter`, `InpUseRRFilter`, `InpEntriesAfterSessionEnd`,
  `InpCancelAtSessionEnd`. They are MQL5 only and mapped in the executor; the detector and Python are unchanged.
- [?] U-14 User: compile v3. Optionally run the tester with the switches off and send the `[BFEA]` lines and the CSVs.
- [x] EA-11 v4 (2026-10-10, journal day07): exit switches `InpUseTimeStop` and `InpFlatBeforeRollover` (default on =
  v3). Off departs from the ≤ 120-min hard rule at the owner's request (tester / demo only); such runs are not research
  trials of H-14. MQL5 only; the detector and Python are unchanged.
- [?] U-15 User: compile v4 and send every compiler message.
- [x] EA-12 v5 (2026-10-11, journal day08): entry switches `InpAnticipateEntries` (limits from the confirmation, moved
  at every new extreme, same-bar re-decision through `env.slotOwner`) and `InpLegBreakOnClose`. Both default off = v4.
  The MQL5 detector is changed; the Python reference is not (owner: MQL5 only). They are checked on the C++
  transliteration by `tests/test_bpr_breakout_v5_switches.py`.
- [?] U-16 User: compile v5 and send every compiler message. Then try `InpAnticipateEntries = true` in the tester
  and send the `[BFEA]` lines of a setup that used to end in `LEG_BROKEN`.
- [x] EA-13 v6 (2026-10-12, journal day09): `InpSetupType` CONTINUATION / REVERSAL / BOTH (H-15) and `InpTouchEntry`
  (market entry after T1, H-16), MQL5 only; checked on the C++ transliteration
  (`tests/test_bpr_breakout_v6_setups.py`), defaults = v5 (parity set).
- [?] U-17 User: compile v6 and send every compiler message. Then confirm the choices the rule left open (reversal
  level = the touch candle's low / high; reversal leg origin; touch entry stop beyond the BPR, target 1.5 R, T1 only).
- [x] EA-14 v7 (2026-10-15, journal day10): the reversal setup redone from the owner's screenshot (level = the deeper
  T1 / T2 wick, rejection first, the pullback is no third touch, 100 % = top of the last bounce, BOTH = two setups per
  BPR); inputs `InpRevLevel`, `InpRevNeedRejection`; MQL5 only, checked on the C++ transliteration
  (`tests/test_bpr_breakout_v7_reversal.py`), defaults = v6 = v5 (parity set).
- [?] U-18 User: compile v7 and send every compiler message. Run the tester with `InpSetupType = REVERSAL` (and
  `BOTH`) and send the `[BFEA]` lines and the `BFEA7_*` CSV files; check the reversal trades against your example
  (`research/indicators/preview/bpr_reversal_example.svg`).
- [x] EA-15 v8 (2026-10-16, journal day11): every BPR tracked until its first touch (`InpMaxBarsToT1`), limits on the
  confirming close (`InpAnticipateEntries` default true, `InpRevNeedFvg` default false); after the v8 review: the
  breakout window runs only while price is at the BPR, a candle closing back beyond the BPR inside a visit is the
  reversal's rejection, the setup idle the longest makes room at capacity, warm-up BPRs go on and are listed / drawn
  at the start; MQL5 only, checked on the C++ transliteration (`tests/test_bpr_breakout_v8_tracking.py`); research
  defaults unchanged (parity set).
- [?] U-19 User: compile v8 and send every compiler message. Run the tester with the defaults (`InpSetupType =
  REVERSAL`, then `BOTH`) and send the `[BFEA]` lines and the `BFEA8_*` CSV files; check a BPR first tapped long
  after it formed and the limits on the second close.
- [?] U-20 Owner decision: with `BOTH`, the continuation's position on the same BPR can still be open when the
  reversal confirms (its stop is beyond the touch low, below the T1 wick); the reversal then waits for the slot (one
  setup at a time) and can miss its first pullback. Keep this, or close the continuation's position at the reversal's
  confirmation? (v8 review, journal day11.) v10: with `InpMaxSetups` > 1 (the default 5) the reversal no longer waits:
  on a hedging account both positions can be open together (opposite directions, each with its own stop). Closing
  the continuation at the reversal's confirmation is still the owner's call.
- [x] EA-16 v9 (2026-10-17, journal day12): the reversal needs a rejection of at least 2 candles in the BPR's
  direction after T1 (green for a bullish BPR, red for a bearish one), successive or not, before the breakout
  (`InpRevRejCandles`, default 2; a close beyond the reversal level that is not the breakout restarts the count and is
  no touch; a failed breakout keeps the count; `C1` / `C2` on the chart); MQL5 only, checked on the C++
  transliteration (`tests/test_bpr_breakout_v9_rejection.py`); research defaults unchanged (parity set).
- [x] EA-17 9.01 (2026-10-18, journal day13): owner's bug report: `InpCancelAtSessionEnd = false` still cancelled
  pending orders (the 16:44 rollover cut and delete, the 16:44 expiry, and a re-anchor that could not be sent after
  14:45). Fixed: with the switch false no time-based cancel, and no re-anchor while no order can be sent
  (`env.keepOrders`); `tests/test_bpr_breakout_v901_keep_orders.py`. Defaults unchanged.
- [x] EA-18 v10 (2026-10-19, journal day14): owner request: a time limit for the limit orders (`InpPendingMaxMin`,
  from the setup's first placement, default off) and trade every confirmed setup (`InpMaxSetups`, default 5, max 10,
  hedging; 1 = v9), all within the 1.00 % planned daily loss; `tests/test_bpr_breakout_v10_multi.py`.
- [x] EA-19 v11 (2026-10-21, journal day15): owner's rule: for a reversal, the bodies of the T1 / T2 candles (every
  candle of the touch) and of C1 .. C`InpRevRejCandles` must stay in the BPR box or on its side (tapped from above:
  not below it), else no trade (`InpRevBodyInBox`, default true; false = v10); `tests/test_bpr_breakout_v11_body.py`;
  chart `research/indicators/preview/bpr_body_rule_example.svg`. Review fixes (same day): an early tap (v9: no touch)
  is checked like T2; later candles of a touch are reported as such (code 1000 + n); warm-up count; log /
  label wording; tapped-from-below orders tested.
- [?] U-24 User: compile v11; run the tester with `InpSetupType = REVERSAL`; check that no reversal trades after a
  T1 / T2 or C1 / C2 body out of the box (also an early tap through the box after one green candle) and
  that a T1 with only its wick out still trades; send the compiler
  messages, the `[BFEA]` lines and the `BFEA11_*` CSV files.
- [?] U-23 User: compile v10 and send every compiler message (the multi-setup executor is new code). Run the tester
  with `InpSetupType = REVERSAL` (many overlapping setups) and `InpPendingMaxMin = 30`; check that two setups confirmed
  on the same candle both place their limits, that the panel never shows more than `InpMaxSetups` setups, that no
  limit order lives longer than 30 minutes (`EXPIRED: pending-order time limit`), and send the `[BFEA]` lines and the
  `BFEA10_*` CSV files.
- [?] U-22 User: compile 9.01; run the tester with `InpCancelAtSessionEnd = false` and check that pending orders are
  only removed by fills, the leg rules or the target (no `SESSION_END`, no rollover delete).
- [?] U-21 User: compile v9 and send every compiler message. Run the tester with `InpSetupType = REVERSAL` and check
  that no reversal comes without 2 rejection candles after T1 (the `REJECT` / `BREAKOUT` log lines show the count);
  send the `[BFEA]` lines and the `BFEA9_*` CSV files.
- [x] R-7 EXP011 (2026-12-25, journal day16): Pine replica of the v11 reversal rules on OANDA:USDJPY 4H, compiled on
  TradingView; 109 / 109 entries identical to the detector.
- [x] U-25 Owner's 63 replay trades read and replayed (EXP012, `pine/badr_replay.pine`): 54 of 54 equal on TradingView
  and in Python; 9 after 2025-07-01 are locked and not evaluated.
- [?] U-26 Owner: explain the entries the written rules miss (list: `results/exp012_owner_trades.csv`), so that they can be
  written as rules. No tested rule set reproduces the list. EXP013 explains 36 of 54 by two Fibonacci patterns.
- [x] R-17 H-17 leg rule: test unchanged on data not used to design it (other pairs, 4H, before 2025-07-01). REJECTED, EXP014.
- [?] U-27 Owner: blind replay on EURCAD (no trades there yet): decide before the next candle, never step back, note the
  reason for each entry and each skipped setup. About 30 trades; then compare with the 91 % of the older replay trades.
- [?] U-28 Owner: v11 finds 52 of their 262 trades. Decide which wins where the trades break the written rules: retests of a
  box that the body rule had ruled out (44 trades), and stops tighter than 100 % (reward:risk above 2.45 in 254 trades).
- [?] U-29 Owner: how the entry at about 80 %, the stop at about 107 % and the target at about -19 % of the silver example are
  chosen (EXP016: as fixed levels they lose).
- [ ] U-30 Owner watches pine/bpr_v11_strategy.pine and sends corrections by setup number; test each as a rule on the ten pairs of EXP019.
  - [x] 2026-12-27: T1 / T2 red from above, green from below (EXP023, version 7, on by default)
- [?] U-31 Owner: open the locked period (2025-07-01 to 2025-12-01) for the 50 % entry on ten pairs, or keep it for the final test
