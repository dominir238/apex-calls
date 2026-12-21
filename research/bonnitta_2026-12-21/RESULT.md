# Bonnitta EA replica (YouTube aK7pcSSQqZc), result 2026-12-21: FAIL

Rules: PREREG.md (frozen before any run). Original EA is closed source; entry direction approximated by H1 EMA200 (and counter-trend).
Grid as shown in the video: stacks of K orders, 20-pip initial bracket, adds every A pips, max 20 positions at 0.01 lot per $1,000,
whole basket closed at +1% of balance, no stop loss. PC outputs: Downloads\yt_aK7pcSSQqZc\replica\ (out\summary.csv, challenges.csv,
baskets_*.csv, MT5 reports).

## Python sim, FTMO M5 EURUSD/GBPUSD 2016-01 to 2026-11, $200k, 16 cells (+16 stress)
- Every cell hits a margin stop-out within the first 1-5 months (Jan-May 2016). Worst basket -86 to -93R (1R = 1% of balance).
- Restarting at $200k after each stop-out: 21-35 stop-outs per EURUSD cell and 53-78 per GBPUSD cell over 11 years, spread across
  every year including 2025-26. Restart totals -$1.8M to -$12.3M.
- Best cell EURUSD counter K5 A20: PF 1.02 to first stop-out, then 27 stop-outs 2016-05 to 2026-09.
- Mechanics alone explain it: 20 x 2 lots on $200k = 40 lots; ~445 pips against the basket triggers stop-out at 50% margin level,
  and EURUSD/GBPUSD run that far without a 1% pullback several times a decade. No entry rule removes that tail without a stop.
- House checks: A fails (PF < 1 in 30 of 32 cells, every cell negative after restarts); B fails. D/E not run.

## FTMO 2-Step ladder (fresh $200k each month, 130 starts per cell)
Phase 1 passes 12-22 of 130; 107-117 breach the 5% daily loss. Full pass (P1 then P2) at best ~9 of 130 (7%).

## MT5 Strategy Tester (C:\MT5_FintokeiTest, BonnittaReplica.ex5, 0 errors)
- 2018-01 to 2022-10 (video window): invalid, this broker has only daily bars before 2024.
- 2024-07-01 to 2026-11-30, EURUSDp H1, real ticks 100%, $10k 1:100, default inputs: net -$8,224 (balance $1,775), PF 0.46,
  1,060 trades, 95.3% winners, avg win $6.87 vs avg loss -$287.58, max equity DD 89%, stop-out 2024-10-23 10:02.
  The Python sim's EURUSD trend cells also stop out on 2024-10-23 (EA and sim agree).
- Known EA quirk: Fintokei rejects orders at the 00:00 H1 bar (market closed), so the first grid of some days is skipped.

## Verdict
Reject. Same family as the 8 Dec "99% win" grid (balke99_2026-12-08). Not for any FTMO or Fintokei account.
Caveat: the original's hidden entry logic may differ from the EMA200 proxy, but without a stop the 20-position basket has the same tail.
