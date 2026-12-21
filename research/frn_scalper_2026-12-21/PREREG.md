# PREREG: FRN Scalping Bot replica (YouTube TvWks6oJ-9U, Trade with Pat), frozen 21 Dec 2026 before any run

## Source
Video "3 Best Forex Robots for 2026 that ACTUALLY Work" ranks three existing robots; none is a tutorial.
- #3 Dark Venus (free MQL5 55393): Bollinger fade, stacked basket, no SL; his live test went to -99.9%. Same family as
  Bonnitta grid (21 Dec) and NightFade (2 Dec), both rejected. No new evidence: NOT re-tested.
- #1 Forex Fury (paid, $249): one hour a night (03:00 or 04:00), TP 5 pips, SL 888-8888 pips. Entry rule not shown; same
  family as NightFade (rejected). Not re-tested; a 5-pip TP vs 888-pip SL needs >99.4% wins to break even before costs.
- #2 FRN Scalping Bot (free .ex4/.ex5, closed source): full input set shown at 7:53 for EURUSD H1:
  SMA 60/100/200 close, RSI 14 level 50, ADX off, TP 10, SL 41 (pips), Opposite Signal on, Max spread 5,
  time filter 10:00-18:00, Monday + Tuesday only, martingale on with lot multiplier 0.1 (i.e. smaller after a loss).
  Live myfxbook (Dec 2024-Feb 2025): +15%, DD 6.9%. This is the one we can rebuild; entry rule is inferred.

## Replica rules (primary cell P)
- EURUSD, H1 bars built from FTMO M5 bid (server time), indicators on closed H1 bars.
- Signal S1 (primary): long when SMA60 > SMA100 > SMA200 and RSI14 crosses above 50 on the closed bar (prev <= 50 < now);
  short mirror. S2 (variant): alignment newly forms on the closed bar and RSI on the same side of 50.
- Entry at the open of the next bar if that time is Mon/Tue and hour in [10,18) server; one position at a time.
- TP 10 pips, SL 41 pips from fill. Long fills at ask, exits on bid; short opposite. SL before TP inside a bar; TP not on the
  entry M5 bar. Opposite signal (any time) closes at the next bar open. Martingale OFF (house rule: never martingale).
- 1R = SL distance. Costs: bar spread via bid/ask, commission 0.003% of notional per side, slippage 0.17 bp of price on entry
  and on SL/opposite exits, FTMO swap points per night held (ALLD1_symbols.csv) where present.
- Stress (B): extra 1x spread (2x total) and 0.56 bp slippage.

## Grid / family (E, D)
EURUSD: signal {S1,S2} x days {Mon-Tue, Mon-Fri} x hours {10-18, all day} x TP {5,10,20} x SL {20,41,60} = 72 cells.
Other instruments (F), cell P rules: GBPUSD, AUDUSD, USDCAD, USDJPY. Family for Romano-Wolf/SPA/DSR = 76 cells.

## Period
FTMO L5 M5 from start of file (2016) to Nov 2026. Rules come from the video, not tuned here; sealed slice for A = 2024-07-01 on
(same as the 21 Dec schools study). Halves 2016-20 / 2021-26.

## Verdict
House standard research/EA_CHECKS_STANDARD.md: PASS needs A (PF>1, LB>0 full and sealed), B (stress mean>0), D (RW p<0.10,
DSR>=0.95), E (PBO<0.5), F (report other pairs). Report trades/month and max DD (D's goal: more frequency, low DD).
