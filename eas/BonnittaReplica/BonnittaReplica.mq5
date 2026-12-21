//+------------------------------------------------------------------+
//| BonnittaReplica.mq5                                              |
//| Replica of the closed-source Bonnitta EA as shown in René Balke's |
//| review (YouTube aK7pcSSQqZc). Rules: research/bonnitta_2026-12-21 |
//| /PREREG.md. Direction logic of the original is hidden: proxy =   |
//| H1 EMA200 trend. Grid basket, NO stop loss by default.           |
//| FOR TESTING ONLY. Do not attach to a prop account.               |
//+------------------------------------------------------------------+
#property copyright "D / Claude research replica"
#property version   "1.00"
#property strict

#include <Trade/Trade.mqh>

input bool   InpAutoLot        = true;    // AutoLot
input double InpMoneyAutoLot   = 1000.0;  // Money per 0.01 lot
input double InpLots           = 0.01;    // Fixed lots if AutoLot false
input double InpTakeProfitPct  = 1.0;     // Basket target, % of balance at basket start
input int    InpStackOrders    = 10;      // Orders per grid level (K)
input double InpInitialGapPips = 20.0;    // Distance between first limit and stop stacks (S)
input double InpAddStepPips    = 10.0;    // Distance to next stacks after a fill (A)
input int    InpMaxPositions   = 20;      // Max open positions
input bool   InpCounterTrend   = false;   // false = trade with H1 EMA200, true = against
input int    InpEmaPeriod      = 200;     // EMA period on H1
input double InpEquityStopPct  = 0.0;     // Optional basket stop, % of balance (0 = none, as original)
input string InpDaysToTrade    = "1,2,3,4,5";
input long   InpMagic          = 200000;  // Magic
input string InpComment        = "BonnittaReplica";

CTrade trade;
int    emaHandle = INVALID_HANDLE;
double pip;
datetime lastH1 = 0;
double basketStartBal = 0.0;
double lastFill = 0.0;
int    basketSide = 0;   // +1 buy, -1 sell, 0 flat

//+------------------------------------------------------------------+
int OnInit()
{
   trade.SetExpertMagicNumber(InpMagic);
   trade.SetDeviationInPoints(10);
   pip = (_Digits == 3 || _Digits == 5) ? _Point * 10 : _Point;
   emaHandle = iMA(_Symbol, PERIOD_H1, InpEmaPeriod, 0, MODE_EMA, PRICE_CLOSE);
   if(emaHandle == INVALID_HANDLE) return INIT_FAILED;
   return INIT_SUCCEEDED;
}
void OnDeinit(const int reason) { if(emaHandle != INVALID_HANDLE) IndicatorRelease(emaHandle); }

//+------------------------------------------------------------------+
bool DayAllowed()
{
   MqlDateTime t; TimeToStruct(TimeCurrent(), t);
   string parts[]; int n = StringSplit(InpDaysToTrade, ',', parts);
   for(int i = 0; i < n; i++) if((int)StringToInteger(parts[i]) == t.day_of_week) return true;
   return false;
}

double UnitLot()
{
   double lot = InpLots;
   if(InpAutoLot) lot = MathFloor(AccountInfoDouble(ACCOUNT_BALANCE) / InpMoneyAutoLot) * 0.01;
   double mn = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN), mx = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   double st = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   lot = MathFloor(lot / st) * st;
   return MathMax(mn, MathMin(mx, lot));
}

int CountPositions(double &profit, int &side)
{
   int n = 0; profit = 0; side = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tk = PositionGetTicket(i);
      if(!PositionSelectByTicket(tk)) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic || PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      n++;
      profit += PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP);
      side = (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY) ? 1 : -1;
   }
   return n;
}

int CountPending()
{
   int n = 0;
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong tk = OrderGetTicket(i);
      if(!OrderSelect(tk)) continue;
      if(OrderGetInteger(ORDER_MAGIC) == InpMagic && OrderGetString(ORDER_SYMBOL) == _Symbol) n++;
   }
   return n;
}

void DeletePending()
{
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong tk = OrderGetTicket(i);
      if(!OrderSelect(tk)) continue;
      if(OrderGetInteger(ORDER_MAGIC) == InpMagic && OrderGetString(ORDER_SYMBOL) == _Symbol) trade.OrderDelete(tk);
   }
}

void CloseAll()
{
   DeletePending();
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tk = PositionGetTicket(i);
      if(!PositionSelectByTicket(tk)) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic || PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      trade.PositionClose(tk);
   }
   basketSide = 0; lastFill = 0; basketStartBal = 0;
}

// place one stack of n orders of given type at price
void PlaceStack(ENUM_ORDER_TYPE type, double price, int n)
{
   double lot = UnitLot();
   price = NormalizeDouble(price, _Digits);
   for(int i = 0; i < n; i++)
      trade.OrderOpen(_Symbol, type, lot, 0, price, 0, 0, ORDER_TIME_GTC, 0, InpComment);
}

int Mode()
{
   double ema[1];
   if(CopyBuffer(emaHandle, 0, 1, 1, ema) != 1) return 0;
   double c = iClose(_Symbol, PERIOD_H1, 1);
   int m = (c > ema[0]) ? 1 : -1;
   return InpCounterTrend ? -m : m;
}

void PlaceInitial()
{
   int side = Mode(); if(side == 0) return;
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID), ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double half = InpInitialGapPips * pip / 2.0;
   if(side < 0) { PlaceStack(ORDER_TYPE_SELL_LIMIT, bid + half, InpStackOrders); PlaceStack(ORDER_TYPE_SELL_STOP, bid - half, InpStackOrders); }
   else         { PlaceStack(ORDER_TYPE_BUY_LIMIT,  ask - half, InpStackOrders); PlaceStack(ORDER_TYPE_BUY_STOP,  ask + half, InpStackOrders); }
}

void DeletePendingExcept(double keepPrice)
{
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong tk = OrderGetTicket(i);
      if(!OrderSelect(tk)) continue;
      if(OrderGetInteger(ORDER_MAGIC) != InpMagic || OrderGetString(ORDER_SYMBOL) != _Symbol) continue;
      if(MathAbs(OrderGetDouble(ORDER_PRICE_OPEN) - keepPrice) < pip / 2.0) continue;  // rest of the stack still filling
      trade.OrderDelete(tk);
   }
}

void PlaceAdds(int side, double fill, int open)
{
   DeletePendingExcept(fill);
   int n = MathMin(InpStackOrders, InpMaxPositions - open);
   if(open + InpStackOrders > InpMaxPositions || n <= 0) return;
   double a = InpAddStepPips * pip;
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID), ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   if(side < 0)
   {
      if(fill + a > bid) PlaceStack(ORDER_TYPE_SELL_LIMIT, fill + a, n);
      if(fill - a < bid) PlaceStack(ORDER_TYPE_SELL_STOP,  fill - a, n);
   }
   else
   {
      if(fill - a < ask) PlaceStack(ORDER_TYPE_BUY_LIMIT, fill - a, n);
      if(fill + a > ask) PlaceStack(ORDER_TYPE_BUY_STOP,  fill + a, n);
   }
}

//+------------------------------------------------------------------+
void OnTradeTransaction(const MqlTradeTransaction &tr, const MqlTradeRequest &rq, const MqlTradeResult &rs)
{
   if(tr.type != TRADE_TRANSACTION_DEAL_ADD) return;
   if(!HistoryDealSelect(tr.deal)) return;
   if(HistoryDealGetInteger(tr.deal, DEAL_MAGIC) != InpMagic) return;
   if(HistoryDealGetInteger(tr.deal, DEAL_ENTRY) != DEAL_ENTRY_IN) return;
   double px = HistoryDealGetDouble(tr.deal, DEAL_PRICE);
   int side = (HistoryDealGetInteger(tr.deal, DEAL_TYPE) == DEAL_TYPE_BUY) ? 1 : -1;
   if(basketSide == 0) basketStartBal = AccountInfoDouble(ACCOUNT_BALANCE);
   basketSide = side;
   lastFill = px;   // stacks are re-placed in OnTick once the whole stack has filled
}

void OnTick()
{
   double profit; int side;
   int open = CountPositions(profit, side);

   if(open > 0)
   {
      if(basketStartBal <= 0) basketStartBal = AccountInfoDouble(ACCOUNT_BALANCE);
      if(profit >= basketStartBal * InpTakeProfitPct / 100.0) { CloseAll(); return; }
      if(InpEquityStopPct > 0 && profit <= -basketStartBal * InpEquityStopPct / 100.0) { CloseAll(); return; }
      // after a fill: keep exactly one stack against and one in favour, 'A' pips from the last fill
      static double placedFor = 0.0;
      if(lastFill != 0.0 && lastFill != placedFor)
      {
         placedFor = lastFill;
         PlaceAdds(side, lastFill, open);
      }
      return;
   }

   // flat
   if(basketSide != 0) { DeletePending(); basketSide = 0; basketStartBal = 0; lastFill = 0; }
   datetime h1 = iTime(_Symbol, PERIOD_H1, 0);
   if(h1 != lastH1)
   {
      lastH1 = h1;
      DeletePending();                 // re-centre while flat
      if(DayAllowed()) PlaceInitial();
   }
}
//+------------------------------------------------------------------+
