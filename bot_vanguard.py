import pandas as pd
import numpy as np
from base_bot import BaseBot
from metrics_engine import calculate_quantitative_metrics

class VanguardBot(BaseBot):
    """
    Vanguard Bot: Moderate Mean Reversion Strategy
    Uses RSI (14) and Bollinger Bands (20, 2) to buy dips and sell peaks.
    """
    def __init__(self, initial_capital: float, name: str = "Vanguard", symbol: str = "SOL/USDT"):
        super().__init__(name=name, risk_profile="Moderate", initial_capital=initial_capital, symbol=symbol)
        self.trade_allocation = 0.50 # Invest 50% of cash per position

    async def update(self, price: float, ohlcv_df: pd.DataFrame, raw_data: dict = None) -> dict:
        """Runs the strategy logic based on FVG and VWAP from metrics engine."""
        self.last_price = price
        
        # --- Multi-Asset Quantitative Scan ---
        if raw_data and self.name.endswith("-Crypto") and not self.current_position:
            best_symbol = self.symbol
            best_score = -99999.0
            
            universe = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT", "AVAX/USDT", "LINK/USDT", "ARB/USDT", "FET/USDT", "RNDR/USDT", "DOGE/USDT", "PEPE/USDT", "WIF/USDT"]
            
            for sym in universe:
                clean_name = f"crypto_{sym.replace('/', '_').lower()}"
                df = raw_data.get(clean_name)
                sym_price = raw_data.get(f"{clean_name}_price", 0.0)
                
                if df is not None and not df.empty and sym_price > 0:
                    m = calculate_quantitative_metrics(df)
                    if m and "VWAP" in m:
                        vwap = m["VWAP"]
                        macd = m.get("MACD_Hist", 0.0)
                        fvg = m.get("Recent_FVG", "None")
                        
                        # Score is % discount to VWAP. Require MACD>0 or Bullish FVG to confirm reversal.
                        if sym_price < vwap and (macd > 0 or "Bullish FVG" in fvg):
                            discount_pct = (vwap - sym_price) / sym_price
                            if discount_pct > best_score:
                                best_score = discount_pct
                                best_symbol = sym
                                
            if best_symbol != self.symbol:
                print(f"🔄 [{self.name}] Multi-Asset Scan: Rotating capital from {self.symbol} to {best_symbol} (VWAP Discount: {best_score*100:.2f}%)")
                self.symbol = best_symbol
                return None

        metrics = calculate_quantitative_metrics(ohlcv_df)
        if not metrics or "VWAP" not in metrics:
            return None
            
        vwap = metrics["VWAP"]
        fvg = metrics.get("Recent_FVG", "None") # FVG string from engine
        
        # Institutional Order Flow Toxicity (VPIN) Check
        vpin_toxicity = metrics.get("VPIN_Toxicity", 0.5) if metrics else 0.5
        macro_freeze = False
        
        prob_regime = metrics.get('Probabilistic_Regime', 0)
        if prob_regime == 1:
            macro_freeze = True
            self.thinking = "GMM Regime 1 (Range). Trend following halted."
        elif prob_regime == 2:
            macro_freeze = True
            self.thinking = "GMM Regime 2 (Tail Event). Preserving capital."
        
        if vpin_toxicity > 0.70:
            macro_freeze = True
            self.thinking = f"CRITICAL: VPIN Toxicity at {vpin_toxicity:.2f}. Informed toxic flow detected. Halting buys."
            
        # Macro Regime Filter
        kelly_multiplier = 1.0
        if raw_data:
            onchain = raw_data.get("onchain_metrics", {})
            mvrv_z = onchain.get("mvrv_z_score", 0.0)
            ribbons = onchain.get("hash_ribbons", "NORMAL")
            
            if mvrv_z > 3.0:
                macro_freeze = True
                self.thinking = f"MACRO TOP DETECTED (MVRV Z: {mvrv_z:.2f}). Capital preservation active. "
            elif ribbons == "CAPITULATION":
                macro_freeze = True
                self.thinking = f"MINER CAPITULATION DETECTED. Blocking buys until recovery. "
            elif ribbons == "RECOVERING":
                kelly_multiplier = 2.0
                self.thinking = f"MINER RECOVERY DETECTED. Aggressive scaling enabled. "
                
            if raw_data.get("options_flow") == "GAMMA_SQUEEZE_LONG":
                kelly_multiplier = 2.0
                self.thinking += "GAMMA SQUEEZE LONG. Aggressive scaling enabled. "
                
            # --- DARA CORTEX INJECTION ---
            cortex = raw_data.get("dara_cortex", {})
            if cortex:
                sentiment = cortex.get("sentiment_score", 0.0)
                dara_scalar = max(0.1, 1.0 + sentiment)
                kelly_multiplier *= dara_scalar
                
            status = raw_data.get("macro_freeze", {})
            if isinstance(status, dict) and status.get("freeze"):
                macro_freeze = True
                if "MACRO" not in self.thinking and "MINER" not in self.thinking:
                    self.thinking = f"MACRO FREEZE ACTIVE: {status.get('message')}. Trading halted."
            
            btc_trend = raw_data.get("macro_btc", "")
            if "BEARISH" in btc_trend and self.risk_profile.lower() != "aggressive":
                macro_freeze = True
                if "MACRO" not in self.thinking and "MINER" not in self.thinking:
                    self.thinking = "BTC macro bearish — blocking new buys."
        
        # We need MACD to confirm momentum
        macd_hist = metrics.get("MACD_Hist", 0.0)
            
        # Update thinking message
        pos_str = f"Holding from ${self.current_position['entry_price']:.2f}" if self.current_position else "No positions"
        self.thinking = f"VWAP: ${vwap:.2f} | FVG: {fvg} | MACD Hist: {macd_hist:.4f} | Status: {pos_str}"
            
        action = None
        
        # BUY signal: Price is below VWAP AND there is a Bullish FVG (MACD > 0 provides optional confirmation)
        if not macro_freeze and price < vwap and ("Bullish FVG" in fvg or macd_hist > 0):
            if self.usd_balance > 10.0 and self.current_position is None:
                # Buy position using allocation and dynamic Kelly multiplier
                buy_amount_usd = self.usd_balance * self.trade_allocation * kelly_multiplier
                trade = await self.execute_buy(buy_amount_usd, price)
                if trade:
                    action = trade
                    print(f"🟢 [{self.name}] BUY signal at ${price:.2f} (Bullish FVG detected below VWAP)")
                    
        # SELL signal: Price is above VWAP AND there is a Bearish FVG OR MACD momentum turns negative
        elif self.crypto_balance > 0 and (("Bearish FVG" in fvg and price > vwap) or macd_hist < -0.05):
            # Liquidate position
            trade = await self.execute_sell(100.0, price)
            if trade:
                action = trade
                print(f"🔴 [{self.name}] SELL signal at ${price:.2f} (Bearish FVG or MACD reversal)")
                    
        # Hard Stop Loss: exit if position drops 5% below entry price
        elif self.current_position:
            entry_price = self.current_position["entry_price"]
            loss_pct = ((entry_price - price) / entry_price) * 100.0
            if loss_pct >= 5.0:
                trade = await self.execute_sell(100.0, price)
                if trade:
                    action = trade
                    print(f"⚠️ [{self.name}] STOP LOSS triggered at ${price:.2f} (-5.0% loss)")
                    
        return action
