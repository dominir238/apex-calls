# Bonnitta EA replica (YouTube aK7pcSSQqZc, René Balke review), pre-registration 2026-12-21

Video: "I Tested The $5,000 Bonnitta EA and The Profits are INSANE..." (Balke, 27 Oct 2022). Bonnitta is a closed-source
MQL5 Market EA; Balke ran it EURUSD H1, IC Markets, $10k, 2018-01 to 2022-10, default inputs. PC files:
Downloads\yt_aK7pcSSQqZc\ (video, transcript, frames, INPUTS.md, NOTES.md).

## What the video shows (frames s_0556-s_0920, trade history s_1390-s_2240)
- Inputs: AutoLot true, 0.01 lot per $1,000; TakeProfit % 1.0 (whole basket); every SL/TP $ and points input 0 (no stop);
  trailing off; Mon-Fri; news filter (cannot run in tester); Max Currencies 2; Conservative true (unexplained).
- No input for grid step, offset, stack size or max orders: all hard-coded.
- Trade history: identical stacks of ~10 orders at one level, a sell-limit stack above and a sell-stop stack below price,
  levels 20.0 pips apart (about +-10 pips around price); adds about 10 pips apart; cap 20 open positions; lot per order is
  only AutoLot (no multiplier); basket closes at +1% of balance; one direction at a time (sells Jan 2020, buys Jan 2018).
- Direction logic is hidden ("S/R, trend lines, price action"). Proxy below.

## Replica rules (frozen before any run)
- Unit lot = max(0.01, floor(balance/1000) x 0.01), balance at basket start.
- Mode: BUY if last closed H1 close > H1 EMA200, else SELL (trend proxy). Variant: counter-trend (opposite).
- Flat: stack of K orders at ref + S/2 and K at ref - S/2 (SELL: limit above, stop below; BUY: limit below, stop above);
  ref = bid; re-centred at every new H1 bar while flat (orders "repriced as price moves").
- After a fill at F: cancel the other initial stack; keep one stack against at F +- A and one in favour at F -+ A, each K orders,
  only while open + K <= 20. After each further fill, both stacks move to that fill price +- A.
- Close every position when basket P&L (incl. commission and swap) >= 1.0% of balance at basket start. No stop loss.
- No new baskets Sat/Sun (FX closed anyway). News filter not modelled (it also did not run in Balke's tester).

Primary cell: EURUSD, trend, K=10, S=20 pips, A=10 pips. Family (16 cells): symbol {EURUSD, GBPUSD} x direction
{trend, counter} x K {5, 10} x A {10, 20}; S fixed 20.

## Data and costs
FTMO M5 bid bars L5_EURUSD / L5_GBPUSD 2016-01-04 to 2026-11-20 (server time), per-bar spread column (points).
Commission $5/lot round turn. Swap from ALLD1_symbols.csv (points/lot/night, triple Wednesday): EURUSD long -8.51 short +0.20,
GBPUSD long -4.34 short -6.06. Slippage 0.1 pip on every stop fill and basket close. Stress: 2x spread + 0.5 pip.
Intrabar path: O-H-L-C if close < open else O-L-H-C; fills and target hit in price order along the path.
Leverage 1:100; stop-out when equity < 50% of used margin.

## Measures
- As coded: $200k from 2016-01, compounding, until stop-out or end. Seen period = video window 2018-01 to 2022-10;
  unseen = 2016-2017 and 2022-11 to 2026-11.
- 1R = 1% of balance (= one basket target). Per basket R = basket P&L / (1% of balance at start).
- House checks (research/EA_CHECKS_STANDARD.md): A net PF > 1 and 90% block-bootstrap LB of mean basket R > 0, all data and
  unseen; B stress mean > 0; C halves, years positive, last 12 months. D and E (Romano-Wolf/DSR, PBO) only if A and B pass.
- Prop: FTMO 2-Step limits (daily loss 5% of initial vs day-start balance incl. floating, max loss 10% of initial, equity).
  Fresh $200k Challenge started on the first trading day of every month 2016-01..2026-10: Phase 1 pass (+10%) or breach,
  then Phase 2 (+5%) from the pass date; count full passes and breaches. Day reset = server 01:00 (midnight CE(S)T).
- Verdict needs A, B and a 2-Step pass rate that beats breach rate. Grid/martingale is banned for FTMO by house rule
  regardless; this test documents why or shows an exception.
