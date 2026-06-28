import pandas as pd
import numpy as np
from base_bot import BaseBot
from metrics_engine import calculate_quantitative_metrics

class PhoenixBot(BaseBot):
    """
    Phoenix Bot: Aggressive Momentum Strategy
    Uses EMA crossover (9/21) and MACD to trade fast breakouts.
    Includes a trailing stop loss to lock in profits.
    """
    def __init__(self, initial_capital: float, name: str = "Phoenix", symbol: str = "SOL/USDT"):
        super().__init__(name=name, risk_profile="Aggressive", initial_capital=initial_capital, symbol=symbol)
        self.highest_price_since_entry = 0.0
        self.trailing_stop_pct = 2.0  # 2.0% trailing stop loss
    async def update(self, price: float, ohlcv_df: pd.DataFrame, raw_data: dict = None) -> dict:
        # --- Multi-Asset Quantitative Scan ---
        if raw_data and self.name.endswith("-Crypto") and not self.current_position:
            best_symbol = self.symbol
            best_rsi = 999.0
            
            universe = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT", "AVAX/USDT", "LINK/USDT", "ARB/USDT", "FET/USDT", "RNDR/USDT", "DOGE/USDT", "PEPE/USDT", "WIF/USDT"]
            
            for sym in universe:
                clean_name = f"crypto_{sym.replace('/', '_').lower()}"
                df = raw_data.get(clean_name)
                sym_price = raw_data.get(f"{clean_name}_price", 0.0)
                
                if df is not None and not df.empty and sym_price > 0:
                    m = calculate_quantitative_metrics(df)
                    if m and "RSI_14" in m and "BB_Lower" in m:
                        rsi_val = m["RSI_14"]
                        bb_lower_val = m["BB_Lower"]
                        
                        # Target lowest RSI < 30 piercing BB_Lower
                        if rsi_val < 30 and sym_price < bb_lower_val:
                            if rsi_val < best_rsi:
                                best_rsi = rsi_val
                                best_symbol = sym
                                
            if best_symbol != self.symbol:
                print(f"🔄 [{self.name}] Multi-Asset Scan: Rotating capital from {self.symbol} to {best_symbol} (RSI: {best_rsi:.1f})")
                self.symbol = best_symbol
                return None

        self.last_price = price
        
        metrics = calculate_quantitative_metrics(ohlcv_df)
        if not metrics or "RSI_14" not in metrics:
            return None
            
        rsi = metrics["RSI_14"]
        bb_lower = metrics.get("BB_Lower", 0.0)
        bb_upper = metrics.get("BB_Upper", 0.0)
        
        # Macro Regime Filter
        macro_freeze = False
        if raw_data:
            status = raw_data.get("macro_freeze", {})
            if isinstance(status, dict) and status.get("freeze"):
                macro_freeze = True
                self.thinking = f"MACRO FREEZE ACTIVE: {status.get('message')}. Trading halted."
            
            btc_trend = raw_data.get("macro_btc", "")
            if "BEARISH" in btc_trend and self.risk_profile.lower() != "aggressive":
                macro_freeze = True
                if not self.thinking.startswith("MACRO FREEZE"):
                    self.thinking = "BTC macro bearish — blocking new buys."
        
        # Update thinking message
        if self.current_position:
            stop_price = self.highest_price_since_entry * (1 - (self.trailing_stop_pct / 100.0))
            pos_str = f"Holding. Peak: ${self.highest_price_since_entry:.2f} | Stop: ${stop_price:.2f}"
        else:
            pos_str = "No open positions"
            
        self.thinking = f"RSI: {rsi:.1f} | BB Lower: ${bb_lower:.2f} | BB Upper: ${bb_upper:.2f} | Status: {pos_str}"
            
        action = None
        
        # Track highest price reached for trailing stop loss
        if self.current_position:
            self.highest_price_since_entry = max(self.highest_price_since_entry, price)
            
        # BUY signal: Price pierces Lower Bollinger Band AND RSI is extremely oversold
        prob_regime = metrics.get('Probabilistic_Regime', 0)
        rsi_threshold = 35 if prob_regime == 2 else 30 # Slightly more aggressive bottom fishing in a crash
        
        options_flow = raw_data.get("options_flow", "NEUTRAL") if raw_data else "NEUTRAL"
        if options_flow == "GAMMA_SQUEEZE_SHORT":
            rsi_threshold = 40  # Max Capitulation confirmed by dealer hedging. Sniping aggressive entry.
            
        if not macro_freeze and price < bb_lower and rsi < rsi_threshold and self.current_position is None:
            if self.usd_balance > 10.0:
                # Aggressive: use 95% of USD balance
                buy_amount_usd = self.usd_balance * 0.95
                trade = await self.execute_buy(buy_amount_usd, price)
                if trade:
                    action = trade
                    self.highest_price_since_entry = price
                    print(f"🟢 [{self.name}] BUY signal at ${price:.2f} (BB Lower Pierce + RSI < 30)")
                    
        # Exiting trade
        elif self.current_position:
            # SELL signal 1: Over-extended reversal (RSI > 70)
            is_overbought = rsi > 70
            
            # SELL signal 2: Trailing stop loss hit
            stop_price = self.highest_price_since_entry * (1 - (self.trailing_stop_pct / 100.0))
            is_trailing_stop_hit = price <= stop_price
            
            if is_overbought or is_trailing_stop_hit:
                reason = "Overbought RSI Reversal" if is_overbought else f"Trailing Stop Hit (Peak: ${self.highest_price_since_entry:.2f})"
                trade = await self.execute_sell(100.0, price)
                if trade:
                    action = trade
                    self.highest_price_since_entry = 0.0
                    print(f"🔴 [{self.name}] SELL signal at ${price:.2f} due to: {reason}")
                    
        return action
