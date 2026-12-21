# FRN Scalping Bot replica (YouTube TvWks6oJ-9U), result 21 Dec 2026: FAIL

Run on D's PC (C:\Python312\python.exe -E -P frn.py Common\Files out), FTMO M5 2016-01 to 2026-11-20, rules frozen in PREREG.md.
PC files: Downloads\frn_scalper_2026-12-21\out\ (summary.txt, results.csv, trades_primary.csv).
EA: eas/FRNReplica/FRNReplica.mq5 v1.00, magic 26122101, compiled 0 errors 0 warnings in FTMO MQL5\Experts\FRNReplica\.

## Primary cell (his set: EURUSD H1, SMA 60/100/200 + RSI 50 cross, Mon-Tue 10-18, TP 10 / SL 41, no martingale)
397 trades (3.1/month), win 77%, mean -0.067R, PF 0.72, -0.21R/month, max DD 27.6R, t -2.5.
Positive in 2 of 11 years (2018, 2020). Halves -0.047 / -0.083. Sealed Jul 2024+: 85 trades, -0.087R (LB -0.17).
A fail, B fail (stress -0.096R), D fail (RW p 1.00, DSR 0.00), E: PBO 0.05 but only 19% of the 72 EURUSD cells > 0.
F: GBPUSD -0.036, AUDUSD -0.062, USDCAD -0.031, USDJPY -0.061 R/trade (all lose).
Family: 76 cells, N_eff 12.8, SPA p 0.53. Best cells are S2 (new trend order) Mon-Tue 10-18, 42 trades in 11 years,
+0.05..+0.11R, all-positive first half, negative second half and after the seal: noise.

## Not re-tested (no new evidence)
- Dark Venus (#3, free MQL5 55393): Bollinger fade, stacked orders, no SL; his own live test -99.9%. Same family as Bonnitta grid / NightFade.
- Forex Fury (#1, $249): one night hour, TP 5 pips vs SL 888-8888 pips; needs >99.4% wins before costs. Same family as NightFade.

## Verdict
Reject. The 77% win rate comes from TP 10 vs SL 41 (break-even needs ~81% after costs). His +15% in 2.5 live months
fits a normal lucky run of this profile (2018 and 2020 also looked good).
