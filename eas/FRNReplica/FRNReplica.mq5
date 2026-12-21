//+------------------------------------------------------------------+
//| FRNReplica.mq5                                                    |
//| Replica of the free "FRN Scalping Bot" shown in YouTube           |
//| TvWks6oJ-9U (Trade with Pat), built from its visible inputs.      |
//| The original is closed source: the entry rule is inferred         |
//| (SMA 60/100/200 trend order + RSI 14 crossing 50, H1).            |
//| Martingale removed on purpose (house rule).                       |
//| Rules: research/frn_scalper_2026-12-21/PREREG.md                  |
//+------------------------------------------------------------------+
#property copyright "D / Trading EAs project"
#property version   "1.00"
#property strict

#include <Trade/Trade.mqh>

enum ENUM_SIGNAL { SIG_RSI_CROSS = 0,   // S1: RSI crosses 50 inside an aligned trend
                   SIG_NEW_TREND = 1 }; // S2: SMA order newly forms, RSI on that side

input group "Signal"
input ENUM_TIMEFRAMES InpTF        = PERIOD_H1;     // Signal timeframe
input ENUM_SIGNAL InpSignal        = SIG_RSI_CROSS; // Entry rule
input int    InpFastMA             = 60;            // Fast SMA
input int    InpMedMA              = 100;           // Medium SMA
input int    InpSlowMA             = 200;           // Slow SMA
input int    InpRSIPeriod          = 14;            // RSI period
input double InpRSILevel           = 50.0;          // RSI level
input bool   InpUseADX             = false;         // Use ADX filter
input int    InpADXPeriod          = 14;            // ADX period
input double InpADXLevel           = 20.0;          // ADX minimum

input group "Exits"
input double InpTPpips             = 10.0;          // Take profit (pips)
input double InpSLpips             = 41.0;          // Stop loss (pips)
input bool   InpOppositeClose      = true;          // Close on opposite signal

input group "Size"
input double InpRiskPct            = 0.25;          // Risk % of balance per trade (0 = fixed lot)
input double InpFixedLot           = 0.10;          // Fixed lot when risk % = 0
input double InpMaxSpreadPips      = 5.0;           // Max spread (pips)

input group "Time (server)"
input bool   InpUseTime            = true;          // Use time filter
input int    InpStartHour          = 10;            // Start hour (inclusive)
input int    InpEndHour            = 18;            // End hour (exclusive)
input bool   InpMon                = true;
input bool   InpTue                = true;
input bool   InpWed                = false;
input bool   InpThu                = false;
input bool   InpFri                = false;

input group "Other"
input long   InpMagic              = 26122101;      // Magic number

CTrade trade;
int hFast, hMed, hSlow, hRSI, hADX = INVALID_HANDLE;
datetime lastBar = 0;
double pip;

int OnInit()
{
   pip = (_Digits == 3 || _Digits == 5) ? _Point * 10.0 : _Point;
   hFast = iMA(_Symbol, InpTF, InpFastMA, 0, MODE_SMA, PRICE_CLOSE);
   hMed  = iMA(_Symbol, InpTF, InpMedMA,  0, MODE_SMA, PRICE_CLOSE);
   hSlow = iMA(_Symbol, InpTF, InpSlowMA, 0, MODE_SMA, PRICE_CLOSE);
   hRSI  = iRSI(_Symbol, InpTF, InpRSIPeriod, PRICE_CLOSE);
   if(InpUseADX) hADX = iADX(_Symbol, InpTF, InpADXPeriod);
   if(hFast == INVALID_HANDLE || hMed == INVALID_HANDLE || hSlow == INVALID_HANDLE || hRSI == INVALID_HANDLE ||
      (InpUseADX && hADX == INVALID_HANDLE))
      return INIT_FAILED;
   trade.SetExpertMagicNumber(InpMagic);
   trade.SetDeviationInPoints(30);
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   IndicatorRelease(hFast); IndicatorRelease(hMed); IndicatorRelease(hSlow); IndicatorRelease(hRSI);
   if(hADX != INVALID_HANDLE) IndicatorRelease(hADX);
}

bool Get(int h, int buf, double &v[], int n)
{
   ArraySetAsSeries(v, true);
   return CopyBuffer(h, buf, 1, n, v) == n;   // closed bars only: v[0] = bar 1
}

// +1 long, -1 short, 0 none, from the last closed bar
int Signal()
{
   double f[], m[], s[], r[];
   if(!Get(hFast, 0, f, 2) || !Get(hMed, 0, m, 2) || !Get(hSlow, 0, s, 2) || !Get(hRSI, 0, r, 2)) return 0;
   bool up  = f[0] > m[0] && m[0] > s[0], dn  = f[0] < m[0] && m[0] < s[0];
   bool upP = f[1] > m[1] && m[1] > s[1], dnP = f[1] < m[1] && m[1] < s[1];
   int sig = 0;
   if(InpSignal == SIG_RSI_CROSS)
   {
      if(up && r[1] <= InpRSILevel && r[0] > InpRSILevel) sig = 1;
      if(dn && r[1] >= InpRSILevel && r[0] < InpRSILevel) sig = -1;
   }
   else
   {
      if(up && !upP && r[0] > InpRSILevel) sig = 1;
      if(dn && !dnP && r[0] < InpRSILevel) sig = -1;
   }
   if(sig != 0 && InpUseADX)
   {
      double a[];
      if(!Get(hADX, 0, a, 1) || a[0] < InpADXLevel) sig = 0;
   }
   return sig;
}

bool TimeOK()
{
   MqlDateTime t; TimeToStruct(TimeCurrent(), t);
   bool day = (t.day_of_week == 1 && InpMon) || (t.day_of_week == 2 && InpTue) || (t.day_of_week == 3 && InpWed) ||
              (t.day_of_week == 4 && InpThu) || (t.day_of_week == 5 && InpFri);
   if(!day) return false;
   if(!InpUseTime) return true;
   return t.hour >= InpStartHour && t.hour < InpEndHour;
}

int OpenDir()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tk = PositionGetTicket(i);
      if(tk == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol || PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      return PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
   }
   return 0;
}

void CloseAll()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tk = PositionGetTicket(i);
      if(tk == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) == _Symbol && PositionGetInteger(POSITION_MAGIC) == InpMagic)
         trade.PositionClose(tk);
   }
}

double Lots()
{
   double vmin = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN), vmax = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   double lot = InpFixedLot;
   if(InpRiskPct > 0)
   {
      double tv = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE_LOSS), ts = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
      if(tv <= 0 || ts <= 0) return 0;
      double lossPerLot = InpSLpips * pip / ts * tv;
      lot = AccountInfoDouble(ACCOUNT_BALANCE) * InpRiskPct / 100.0 / lossPerLot;
   }
   lot = MathFloor(lot / step) * step;
   if(lot < vmin) return 0;
   return MathMin(lot, vmax);
}

void OnTick()
{
   datetime bt = iTime(_Symbol, InpTF, 0);
   if(bt == lastBar) return;
   lastBar = bt;

   int sig = Signal();
   int pos = OpenDir();
   if(pos != 0 && InpOppositeClose && sig == -pos) { CloseAll(); pos = 0; }
   if(pos != 0 || sig == 0 || !TimeOK()) return;

   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK), bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   if((ask - bid) > InpMaxSpreadPips * pip) return;
   double lot = Lots();
   if(lot <= 0) return;
   if(sig > 0)
      trade.Buy(lot, _Symbol, ask, NormalizeDouble(ask - InpSLpips * pip, _Digits), NormalizeDouble(ask + InpTPpips * pip, _Digits), "FRNReplica");
   else
      trade.Sell(lot, _Symbol, bid, NormalizeDouble(bid + InpSLpips * pip, _Digits), NormalizeDouble(bid - InpTPpips * pip, _Digits), "FRNReplica");
}
//+------------------------------------------------------------------+
