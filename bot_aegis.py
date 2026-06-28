from base_bot import BaseBot
from metrics_engine import calculate_quantitative_metrics

class AegisBot(BaseBot):
    """
    Aegis Bot: Ornstein-Uhlenbeck Mean Reversion Strategy
    Calculates stochastic equilibrium and snipes extreme statistical deviations.
    """
    def __init__(self, initial_capital: float, name: str = "Aegis", symbol: str = "SOL/USDT"):
        super().__init__(name=name, risk_profile="Conservative", initial_capital=initial_capital, symbol=symbol)
        self.trade_allocation = 0.50 # Allocate 50% per trade (Fractional Kelly throttles this if needed)

    async def update(self, price: float, ohlcv_df, raw_data: dict = None) -> dict:
        """Executes stochastic mean-reversion based on OU mathematics."""
        # --- Multi-Asset Quantitative Scan ---
        if raw_data and self.name.endswith("-Crypto") and not self.current_position:
            best_symbol = self.symbol
            best_z = 0.0
            
            universe = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT", "AVAX/USDT", "LINK/USDT", "ARB/USDT", "FET/USDT", "RNDR/USDT", "DOGE/USDT", "PEPE/USDT", "WIF/USDT"]
            
            for sym in universe:
                clean_name = f"crypto_{sym.replace('/', '_').lower()}"
                df = raw_data.get(clean_name)
                sym_price = raw_data.get(f"{clean_name}_price", 0.0)
                
                if df is not None and not df.empty and sym_price > 0:
                    m = calculate_quantitative_metrics(df)
                    if m:
                        theta = m.get('OU_Theta', 0.0)
                        z = m.get('OU_Z_Score', 0.0)
                        if theta > 0 and z < -2.0 and z < best_z:
                            best_z = z
                            best_symbol = sym
                            
            if best_symbol != self.symbol:
                print(f"🔄 [{self.name}] Multi-Asset Scan: Rotating capital from {self.symbol} to {best_symbol} (OU Z-Score: {best_z:.2f})")
                self.symbol = best_symbol
                return None # Pause for 1 tick to let arena_runner sync the new symbol state
                
        self.last_price = price
        
        metrics = calculate_quantitative_metrics(ohlcv_df)
        if not metrics:
            return None
            
        ou_theta = metrics.get('OU_Theta', 0.0)
        ou_z_score = metrics.get('OU_Z_Score', 0.0)
        vpin_toxicity = metrics.get('VPIN_Toxicity', 0.5)
        
        # --- Institutional Risk Guards ---
        macro_freeze = False
        freeze_reason = ""
        
        prob_regime = metrics.get('Probabilistic_Regime', 1)
        if prob_regime == 0:
            macro_freeze = True
            freeze_reason = "GMM Regime 0 (Trend). Mean reversion halted."
        elif prob_regime == 2:
            macro_freeze = True
            freeze_reason = "GMM Regime 2 (Tail Event). Preserving capital."
            
        options_flow = raw_data.get("options_flow", "NEUTRAL") if raw_data else "NEUTRAL"
        if options_flow == "GAMMA_SQUEEZE_SHORT":
            macro_freeze = True
            freeze_reason = "GAMMA SQUEEZE SHORT: Dealer forced selling detected. Mean reversion halted."
        
        if vpin_toxicity > 0.70:
            macro_freeze = True
            freeze_reason = f"VPIN Toxicity Critical ({vpin_toxicity:.2f})."
            
        if ou_theta <= 0 and self.current_position is None:
            # Asset has lost stationarity (structural break). It is trending, not reverting.
            macro_freeze = True
            freeze_reason = "Loss of Stationarity (Theta <= 0). Asset is trending."
            
        if raw_data:
            status = raw_data.get("macro_freeze", {})
            if isinstance(status, dict) and status.get("freeze"):
                macro_freeze = True
                freeze_reason = status.get('message', 'System Freeze')
                
            btc_trend = raw_data.get("macro_btc", "")
            if "BEARISH" in btc_trend and self.risk_profile.lower() != "aggressive":
                macro_freeze = True
                freeze_reason = "BTC Macro Bearish."
                
        # --- AI Thinking State ---
        if macro_freeze:
            self.thinking = f"MACRO FREEZE: {freeze_reason} Halting OU buys."
        else:
            self.thinking = f"OU Z-Score: {ou_z_score:.2f} | Speed (Theta): {ou_theta:.4f} | Status: {'Holding' if self.current_position else 'Waiting for deviation (-2.0)'}"
            
        action = None
        
        # --- Execution Logic ---
        if not macro_freeze:
            long_threshold = -2.0
            cortex = raw_data.get("dara_cortex", {}) if raw_data else {}
            if cortex:
                if cortex.get("gamma_squeeze_bias") == "LONG_SQUEEZE":
                    long_threshold = -1.0 # Relax requirements to ride the squeeze
                    
            # BUY: Statistically oversold by 2 standard deviations relative to the equilibrium
            if ou_z_score < long_threshold and self.current_position is None and self.usd_balance > 10.0:
                buy_amount_usd = self.usd_balance * self.trade_allocation
                trade = await self.execute_buy(buy_amount_usd, price)
                if trade:
                    action = trade
                    print(f"🟢 [{self.name}] OU BUY executed. Z-Score: {ou_z_score:.2f} (Oversold)")
                    
        # SELL: Asset has reverted back to its equilibrium mean (Z-Score >= 1.0 indicates overbought rebound)
        if self.crypto_balance > 0 and self.current_position:
            if ou_z_score > 1.0 or (ou_theta <= 0 and ou_z_score > 0):
                # Liquidate if taking profit OR if structural break forces us to abandon position early
                trade = await self.execute_sell(100.0, price)
                if trade:
                    action = trade
                    reason = "Overbought Reversion" if ou_z_score > 1.0 else "Emergency Stationarity Break"
                    print(f"🔴 [{self.name}] OU SELL executed. Reason: {reason}")
                    
            # Hard Stop Loss just in case of fat tails
            else:
                entry_price = self.current_position["entry_price"]
                loss_pct = ((entry_price - price) / entry_price) * 100.0
                if loss_pct >= 5.0:
                    trade = await self.execute_sell(100.0, price)
                    if trade:
                        action = trade
                        print(f"⚠️ [{self.name}] STOP LOSS triggered at ${price:.2f} (-5.0%)")
                        
        return action
