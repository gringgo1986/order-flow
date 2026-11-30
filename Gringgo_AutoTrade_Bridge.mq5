//+------------------------------------------------------------------+
//|                                   Gringgo_AutoTrade_Bridge.mq5   |
//|        GRINGGO ORDERFLOW v103.0 - Multi-User MT5 Auto-Trader     |
//|        Dedicated Per-User Account Settings & Auto-BreakEven (BE) |
//+------------------------------------------------------------------+
#property copyright "Gringgo OrderFlow Institutional v103.0"
#property link      "https://gringgo-orderflow.enzonic.dev"
#property version   "1.03"
#property strict

#include <Trade\Trade.mqh>

//--- Input Parameters (Dikaitkan Terus Dengan ID Login Aplikasi Anda)
input string   InpServerUrl      = "https://gringgo-orderflow.enzonic.dev"; // URL Pelayan Gringgo OrderFlow
input string   InpUsername       = "admin";    // ID Login Aplikasi Anda (Wajib Sama Dengan ID Login Web)
input string   InpAccountToken   = "AUTO"; // Token Keselamatan Akaun Anda (Auto-Generated)
input string   InpSymbol         = "";               // Simbol MT5 (Kosongkan = Guna Simbol Carta Ini)
input double   InpDefaultLot     = 0.05;  // Saiz Lot Default Akaun Anda
input bool     InpUseWebSettings = true;             // Ikut Tetapan Lot/TP/Filter Akaun Anda Dari Panel Web
input int      InpMaxPositions   = 2;      // Had Maksimum Posisi Serentak
input int      InpSlPips         = 50;               // Stop Loss (50 Pip = $5.00 pada XAUUSD)
input int      InpTpPips         = 100;      // Take Profit (Pip)
input bool     InpAutoBE         = true;             // Aktifkan Auto Break-Even (BE) Pada +50 Pip (TP1)
input int      InpBeTriggerPips  = 50;               // Pips Untuk Aktifkan Auto-BE (50 Pip = $5.00)
input int      InpBeLockPips     = 2;                // Kunci Profit Tambahan Semasa BE (+2 Pip = $0.20)
input int      InpMagicNumber    = 777999;           // Magic Number Gringgo OrderFlow
input int      InpSlippagePoints = 35;               // Max Slippage (Points)

CTrade         ExtTrade;
string         ExtLastExecutedSigId = "";

//+------------------------------------------------------------------+
//| Expert initialization function                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   ExtTrade.SetExpertMagicNumber(InpMagicNumber);
   ExtTrade.SetDeviationInPoints(InpSlippagePoints);
   EventSetTimer(1); // Poll signal baharu & urus Auto-BE setiap 1 saat
   Print("🤖 [GRINGGO AUTO-TRADE v103.0] EA Jambatan MT5 Aktif untuk ID Pengguna: [", InpUsername, "]! Pastikan URL dibenarkan di Tools -> Options -> Expert Advisors -> Allow WebRequest: ", InpServerUrl);
   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
//| Expert deinitialization function                                 |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   EventKillTimer();
}

//+------------------------------------------------------------------+
//| Simple JSON String Value Extractor                               |
//+------------------------------------------------------------------+
string GetJsonString(const string &json, const string &key)
{
   string pattern = "\"" + key + "\":";
   int pos = StringFind(json, pattern);
   if(pos < 0) return "";
   int start = pos + StringLen(pattern);
   while(start < StringLen(json) && (StringGetCharacter(json, start) == ' ')) start++;
   if(StringGetCharacter(json, start) == '"')
   {
      start++;
      int end = StringFind(json, "\"", start);
      if(end < 0) return "";
      return StringSubstr(json, start, end - start);
   }
   else
   {
      int end = start;
      while(end < StringLen(json))
      {
         ushort ch = StringGetCharacter(json, end);
         if(ch == ',' || ch == '}' || ch == ']' || ch == ' ' || ch == '\n' || ch == '\r') break;
         end++;
      }
      return StringSubstr(json, start, end - start);
   }
}

//+------------------------------------------------------------------+
//| Count Active Positions Managed By This EA                        |
//+------------------------------------------------------------------+
int CountActivePositions(const string &sym)
{
   int count = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket > 0 && PositionSelectByTicket(ticket))
      {
         if(PositionGetString(POSITION_SYMBOL) == sym && PositionGetInteger(POSITION_MAGIC) == InpMagicNumber)
            count++;
      }
   }
   return count;
}

//+------------------------------------------------------------------+
//| Manage Auto Break-Even (BE) At +50 Pips ($5.00 on Gold)          |
//+------------------------------------------------------------------+
void ManageAutoBreakEven(const string &sym, bool autoBeActive)
{
   if(!autoBeActive) return;
   double triggerDist = InpBeTriggerPips * 0.10; // 50 pips = $5.00
   double lockDist    = InpBeLockPips * 0.10;    // 2 pips  = $0.20
   int digits         = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket <= 0 || !PositionSelectByTicket(ticket)) continue;
      if(PositionGetString(POSITION_SYMBOL) != sym) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagicNumber) continue;

      long   pType = PositionGetInteger(POSITION_TYPE);
      double openP = PositionGetDouble(POSITION_PRICE_OPEN);
      double curSL = PositionGetDouble(POSITION_SL);
      double curTP = PositionGetDouble(POSITION_TP);
      double bid   = SymbolInfoDouble(sym, SYMBOL_BID);
      double ask   = SymbolInfoDouble(sym, SYMBOL_ASK);

      if(pType == POSITION_TYPE_BUY)
      {
         if(bid - openP >= triggerDist)
         {
            double newSL = NormalizeDouble(openP + lockDist, digits);
            if(curSL < openP || curSL == 0.0)
            {
               if(ExtTrade.PositionModify(ticket, newSL, curTP))
                  Print("🛡️ [GRINGGO AUTO-BE • ", InpUsername, "] BUY #", ticket, " mencapai +", InpBeTriggerPips, " pip! SL dikunci ke BE @ $", DoubleToString(newSL, digits));
            }
         }
      }
      else if(pType == POSITION_TYPE_SELL)
      {
         if(openP - ask >= triggerDist)
         {
            double newSL = NormalizeDouble(openP - lockDist, digits);
            if(curSL > openP || curSL == 0.0)
            {
               if(ExtTrade.PositionModify(ticket, newSL, curTP))
                  Print("🛡️ [GRINGGO AUTO-BE • ", InpUsername, "] SELL #", ticket, " mencapai +", InpBeTriggerPips, " pip! SL dikunci ke BE @ $", DoubleToString(newSL, digits));
            }
         }
      }
   }
}

//+------------------------------------------------------------------+
//| Timer Event: Poll User-Specific Signal & Manage Auto-BE          |
//+------------------------------------------------------------------+
void OnTimer()
{
   string sym = (InpSymbol == "" ? _Symbol : InpSymbol);
   string url = InpServerUrl + "/api/mt5_bridge/pending?username=" + InpUsername + "&token=" + InpAccountToken;
   char   post[], result[];
   string headers = "Accept: application/json\r\n";
   string resHeaders;

   ResetLastError();
   int res = WebRequest("GET", url, headers, 1500, post, result, resHeaders);
   if(res != 200)
   {
      ManageAutoBreakEven(sym, InpAutoBE);
      return;
   }

   string json = CharArrayToString(result, 0, WHOLE_ARRAY, CP_UTF8);
   string webBeStr = GetJsonString(json, "auto_be");
   bool useAutoBE = (InpUseWebSettings && webBeStr != "") ? (webBeStr == "true") : InpAutoBE;
   ManageAutoBreakEven(sym, useAutoBE);

   string enabledStr = GetJsonString(json, "enabled");
   if(enabledStr != "true") return;

   string hasSignal = GetJsonString(json, "has_signal");
   if(hasSignal != "true") return;

   string sigId = GetJsonString(json, "signal_id");
   if(sigId == "" || sigId == ExtLastExecutedSigId) return;

   string dir = GetJsonString(json, "direction");
   double lot = InpDefaultLot;
   int    slP = InpSlPips;
   int    tpP = InpTpPips;
   int    maxPos = InpMaxPositions;

   if(InpUseWebSettings)
   {
      double webLot = StringToDouble(GetJsonString(json, "lot_size"));
      int    webSl  = (int)StringToInteger(GetJsonString(json, "sl_pips"));
      int    webTp  = (int)StringToInteger(GetJsonString(json, "tp_pips"));
      int    webMax = (int)StringToInteger(GetJsonString(json, "max_positions"));
      if(webLot >= 0.01) lot = webLot;
      if(webSl >= 10)    slP = webSl;
      if(webTp >= 20)    tpP = webTp;
      if(webMax >= 1)    maxPos = webMax;
   }

   if(CountActivePositions(sym) >= maxPos)
   {
      return;
   }

   int    digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
   double ask    = SymbolInfoDouble(sym, SYMBOL_ASK);
   double bid    = SymbolInfoDouble(sym, SYMBOL_BID);
   bool   ok     = false;

   if(dir == "BUY")
   {
      double sl = NormalizeDouble(ask - (slP * 0.10), digits);
      double tp = NormalizeDouble(ask + (tpP * 0.10), digits);
      ok = ExtTrade.Buy(lot, sym, ask, sl, tp, "GRINGGO_" + InpUsername + "_" + sigId);
   }
   else if(dir == "SELL")
   {
      double sl = NormalizeDouble(bid + (slP * 0.10), digits);
      double tp = NormalizeDouble(bid - (tpP * 0.10), digits);
      ok = ExtTrade.Sell(lot, sym, bid, sl, tp, "GRINGGO_" + InpUsername + "_" + sigId);
   }

   if(ok)
   {
      ExtLastExecutedSigId = sigId;
      ulong ticket = ExtTrade.ResultOrder();
      Print("🚀 [GRINGGO AUTO-TRADE • ", InpUsername, "] Berjaya buka posisi ", dir, " ", DoubleToString(lot, 2), " Lot (#", ticket, ") untuk Signal ", sigId);

      // Hantar pengesahan (ACK) khusus untuk ID Pengguna ini ke pelayan web
      string ackUrl = InpServerUrl + "/api/mt5_bridge/ack?username=" + InpUsername + "&token=" + InpAccountToken + "&signal_id=" + sigId + "&ticket=" + IntegerToString(ticket);
      char ackPost[], ackRes[];
      string ackHdr;
      WebRequest("GET", ackUrl, headers, 1500, ackPost, ackRes, ackHdr);
   }
}
//+------------------------------------------------------------------+
