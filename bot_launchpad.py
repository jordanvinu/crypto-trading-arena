import time
import datetime
from base_bot import BaseBot

class LaunchpadBot(BaseBot):
    """
    Base class for pump.fun Launchpad Sniper Arena bots.
    Manages custom tracking variables for Solana launchpads.
    """
    def __init__(self, name: str, risk_profile: str, initial_capital: float):
        super().__init__(name=name, risk_profile=risk_profile, initial_capital=initial_capital, symbol="SOL/Launchpad")
        self.mint = None
        self.token_name = ""
        self.entry_price = 0.0
        self.entry_progress = 0.0
        self.highest_price = 0.0
        self.partial_sold = False

    def get_metrics(self, current_price: float) -> dict:
        m = super().get_metrics(current_price)
        if self.mint:
            m["symbol"] = f"{self.token_name} ({self.symbol})"
        return m

    async def execute_buy(self, amount_usd: float, price: float, timestamp: str = None) -> dict:
        import jito_executor
        import config
        if amount_usd > self.usd_balance:
            amount_usd = self.usd_balance
        if amount_usd <= 0 or not self.mint: return None

        actual_price = price
        engine = None
        # Route to Jito Block Engine
        jito_res = await jito_executor.execute_jito_bundle(self.mint, amount_usd, side="buy")
        if jito_res:
            if jito_res.get("filled_avg_price"):
                actual_price = float(jito_res["filled_avg_price"])
            engine = jito_res.get("engine")
            
        fee_usd = amount_usd * config.FEE_RATE
        net_buy_usd = amount_usd - fee_usd
        crypto_bought = net_buy_usd / actual_price
        
        self.usd_balance -= amount_usd
        self.crypto_balance += crypto_bought
        
        import datetime
        self.current_position = {
            "entry_price": actual_price,
            "amount": crypto_bought,
            "usd_value": net_buy_usd,
            "timestamp": timestamp or datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        return self.log_trade("BUY", crypto_bought, actual_price, timestamp, fee_usd, engine=engine)

    async def execute_sell(self, percent: float, price: float, timestamp: str = None) -> dict:
        import jito_executor
        import config
        if self.crypto_balance <= 0 or not self.mint: return None

        crypto_to_sell = self.crypto_balance * (percent / 100.0)
        actual_price = price
        gross_usd = crypto_to_sell * actual_price
        engine = None
        
        # Route to Jito Block Engine
        jito_res = await jito_executor.execute_jito_bundle(self.mint, gross_usd, side="sell")
        if jito_res:
            if jito_res.get("filled_avg_price"):
                actual_price = float(jito_res["filled_avg_price"])
                gross_usd = crypto_to_sell * actual_price
            engine = jito_res.get("engine")
            
        fee_usd = gross_usd * config.FEE_RATE
        net_usd_gained = gross_usd - fee_usd
        
        entry_price = self.current_position.get("entry_price") if self.current_position else None
        
        self.usd_balance += net_usd_gained
        self.crypto_balance -= crypto_to_sell
        
        if self.crypto_balance < 1e-8:
            self.crypto_balance = 0.0
            self.current_position = None
        elif self.current_position:
            self.current_position["amount"] -= crypto_to_sell
            self.current_position["usd_value"] = self.current_position["amount"] * actual_price
            
        realized_pnl = 0.0
        if entry_price is not None:
            realized_pnl = (actual_price - entry_price) * crypto_to_sell
            if realized_pnl > 0:
                if not hasattr(self, 'taxes_paid'): self.taxes_paid = 0.0
                self.taxes_paid += realized_pnl * 0.30
            
        trade = self.log_trade("SELL", crypto_to_sell, actual_price, timestamp, fee_usd, entry_price=entry_price, engine=engine)
        trade["realized_pnl"] = realized_pnl
        trade["taxes_paid"] = realized_pnl * 0.30 if realized_pnl > 0 else 0.0
        return trade

class AegisLaunchpadBot(LaunchpadBot):
    """Conservative: Raydium Graduation Sniper"""
    def __init__(self, initial_capital: float):
        super().__init__(name="Aegis-Meme", risk_profile="Conservative", initial_capital=initial_capital)
        self.last_complete_coins = set()
        self.tp_pct = 15.0
        self.sl_pct = -5.0
        
    async def update(self, price: float, ohlcv_df=None, raw_data: dict = None) -> dict:
        # standard update is ignored; we use update_sniper
        return None
        
    async def update_sniper(self, coins: list, held_price: float) -> dict:
        """
        coins: list of active pump.fun coins from API.
        held_price: current live price of sniped token (if holding).
        """
        action = None
        
        if self.current_position is None:
            self.thinking = "Scanning for Raydium migrations (curve complete)..."
            for coin in coins:
                mint = coin["mint"]
                if coin.get("complete") and mint not in self.last_complete_coins:
                    # Calculate price from market cap
                    price = float(coin.get("usd_market_cap", 0.0)) / 1000000000.0
                    if price <= 0: continue
                    
                    self.symbol = coin["symbol"]
                    self.mint = mint
                    self.token_name = coin["name"]
                    self.entry_price = price
                    self.last_complete_coins.add(mint)
                    
                    # Buy with 50% of USD balance
                    trade = await self.execute_buy(self.usd_balance * 0.50, price)
                    if trade:
                        action = trade
                        self.partial_sold = False
                        self.thinking = f"Sniped graduated token {coin['symbol']} at ${price:.6f}!"
                        print(f"🟢 [{self.name}] Raydium graduation snipe on {coin['name']} at ${price:.6f}")
                        break
        else:
            # We are holding. Check stop loss / profit target
            price = held_price if held_price > 0 else self.last_price
            self.last_price = price
            
            pnl_pct = ((price - self.entry_price) / self.entry_price) * 100.0
            self.thinking = f"Holding {self.symbol} | Entry: ${self.entry_price:.6f} | Current: ${price:.6f} | ROI: {pnl_pct:.2f}% (SL: {self.sl_pct}%, TP: +{self.tp_pct}%) {'[MOONBAG]' if self.partial_sold else ''}"
            
            # 1. Secure the Bag at 100% Profit (Rare for migrated tokens, but safe)
            if pnl_pct >= 100.0 and not self.partial_sold:
                trade = await self.execute_sell(50.0, price)
                if trade:
                    action = trade
                    self.partial_sold = True
                    print(f"💰 [{self.name}] SECURED THE BAG! 100% Profit Hit on {self.token_name}. Sold 50% to return capital. Riding moonbag risk-free.")
                    return action

            # 2. Regular Profit/Loss Targets
            if pnl_pct >= self.tp_pct or pnl_pct <= self.sl_pct:
                reason = f"Profit Target (+{self.tp_pct}%) Hit" if pnl_pct >= self.tp_pct else f"Stop Loss ({self.sl_pct}%) Hit"
                trade = await self.execute_sell(100.0, price)
                if trade:
                    action = trade
                    self.mint = None
                    self.symbol = "SOL/Launchpad"
                    print(f"🔴 [{self.name}] Sold {self.token_name} due to {reason} at ${price:.6f} (ROI: {pnl_pct:.2f}%)")
                    
        return action

class VanguardLaunchpadBot(LaunchpadBot):
    """Moderate: Volume Velocity Snipe"""
    def __init__(self, initial_capital: float):
        super().__init__(name="Vanguard-Meme", risk_profile="Moderate", initial_capital=initial_capital)
        self.last_mcaps = {} # mint -> last mcap to calculate velocity
        self.sl_pct = -5.0
        self.min_progress = 40.0
        self.max_progress = 80.0
        self.min_velocity = 15.0
        self.tp_progress_gain = 15.0
        
    async def update(self, price: float, ohlcv_df=None, raw_data: dict = None) -> dict:
        return None
        
    async def update_sniper(self, coins: list, held_price: float) -> dict:
        action = None
        
        # Calculate curve progress percentage
        def get_progress(coin):
            sol = float(coin.get("virtual_sol_reserves", 30000000000)) / 1e9
            return min(100.0, max(0.0, (sol - 30.0) / 55.0 * 100.0))

        if self.current_position is None:
            self.thinking = "Scanning for volume velocity breakouts (40-80% progress)..."
            for coin in coins:
                mint = coin["mint"]
                mcap = float(coin.get("usd_market_cap", 0.0))
                progress = get_progress(coin)
                
                velocity = 0.0
                if mint in self.last_mcaps:
                    prev_mcap = self.last_mcaps[mint]
                    if prev_mcap > 0:
                        velocity = ((mcap - prev_mcap) / prev_mcap) * 100.0
                        
                self.last_mcaps[mint] = mcap
                
                # Strategy: bonding curve progress between bounds, and velocity hit target
                if self.min_progress <= progress <= self.max_progress and velocity >= self.min_velocity and not coin.get("complete"):
                    price = mcap / 1000000000.0
                    if price <= 0: continue
                    
                    self.symbol = coin["symbol"]
                    self.mint = mint
                    self.token_name = coin["name"]
                    self.entry_price = price
                    self.entry_progress = progress
                    
                    # Buy with 25% of USD
                    trade = await self.execute_buy(self.usd_balance * 0.25, price)
                    if trade:
                        action = trade
                        self.partial_sold = False
                        self.thinking = f"Velocity Sniped {coin['symbol']} at ${price:.6f} (Progress: {progress:.1f}%)"
                        print(f"🟢 [{self.name}] Velocity curve snipe on {coin['name']} at ${price:.6f} (Progress: {progress:.1f}%, Velocity: +{velocity:.1f}%)")
                        break
        else:
            # We are holding. Track bonding curve progress or stop loss
            price = held_price if held_price > 0 else self.last_price
            self.last_price = price
            
            pnl_pct = ((price - self.entry_price) / self.entry_price) * 100.0
            
            coin = next((c for c in coins if c["mint"] == self.mint), None)
            current_progress = get_progress(coin) if coin else self.entry_progress
            progress_gain = current_progress - self.entry_progress
            
            self.thinking = f"Holding {self.symbol} | Progress: {current_progress:.1f}% (+{progress_gain:.1f}% vs entry) | ROI: {pnl_pct:.2f}% (SL: {self.sl_pct}%) {'[MOONBAG]' if self.partial_sold else ''}"
            
            # 1. Secure the Bag at 100% Profit
            if pnl_pct >= 100.0 and not self.partial_sold:
                trade = await self.execute_sell(50.0, price)
                if trade:
                    action = trade
                    self.partial_sold = True
                    print(f"💰 [{self.name}] SECURED THE BAG! 100% Profit Hit on {self.token_name}. Sold 50% to return capital. Riding moonbag risk-free.")
                    return action
            
            # 2. Sell if bonding curve advanced by target, or stop loss hit
            if progress_gain >= self.tp_progress_gain or pnl_pct <= self.sl_pct or (coin and coin.get("complete")):
                reason = "Curve Complete (100%)" if (coin and coin.get("complete")) else (f"Curve Goal (+{self.tp_progress_gain}%) Hit" if progress_gain >= self.tp_progress_gain else f"Stop Loss ({self.sl_pct}%) Hit")
                trade = await self.execute_sell(100.0, price)
                if trade:
                    action = trade
                    self.mint = None
                    self.symbol = "SOL/Launchpad"
                    print(f"🔴 [{self.name}] Sold {self.token_name} due to {reason} at ${price:.6f} (ROI: {pnl_pct:.2f}%)")
                    
        return action

class PhoenixLaunchpadBot(LaunchpadBot):
    """Aggressive: Dev-Buy Instant Sniper"""
    def __init__(self, initial_capital: float):
        super().__init__(name="Phoenix-Meme", risk_profile="Aggressive", initial_capital=initial_capital)
        self.trailing_stop_pct = 15.0 # 15% default trailing stop
        self.min_dev_buy_pct = 4.0
        self.max_dev_buy_pct = 9.0
        self.max_age_secs = 120.0
        
    async def update(self, price: float, ohlcv_df=None, raw_data: dict = None) -> dict:
        return None
        
    async def update_sniper(self, coins: list, held_price: float) -> dict:
        action = None
        now_ms = int(time.time() * 1000)
        
        if self.current_position is None:
            self.thinking = "Scanning for brand new launches with dev holding locks..."
            for coin in coins:
                mint = coin["mint"]
                created_ts = coin.get("created_timestamp", 0)
                age_secs = (now_ms - created_ts) / 1000.0
                
                sol_res = float(coin.get("virtual_sol_reserves", 30000000000)) / 1e9
                tok_res = float(coin.get("real_token_reserves", 1000000000000000)) / 1e15
                sold_pct = (1.0 - tok_res) * 100.0
                
                # Heuristic: newly launched, and developer bought within target % of supply
                if age_secs <= self.max_age_secs and self.min_dev_buy_pct <= sold_pct <= self.max_dev_buy_pct and not coin.get("complete"):
                    price = float(coin.get("usd_market_cap", 0.0)) / 1000000000.0
                    if price <= 0: continue
                    
                    self.symbol = coin["symbol"]
                    self.mint = mint
                    self.token_name = coin["name"]
                    self.entry_price = price
                    self.highest_price = price
                    
                    # Aggressive snipe: buy with 80% of USD balance
                    trade = await self.execute_buy(self.usd_balance * 0.80, price)
                    if trade:
                        action = trade
                        self.partial_sold = False
                        self.thinking = f"Aggressive Sniped {coin['symbol']} at ${price:.6f} (Dev buy: {sold_pct:.1f}%)"
                        print(f"🟢 [{self.name}] Aggressive dev-lock snipe on {coin['name']} at ${price:.6f} (Age: {age_secs:.1f}s, Dev buy: {sold_pct:.1f}%)")
                        break
        else:
            # We are holding. Track trailing stop or 50% target
            price = held_price if held_price > 0 else self.last_price
            self.last_price = price
            
            pnl_pct = ((price - self.entry_price) / self.entry_price) * 100.0
            self.highest_price = max(self.highest_price, price)
            
            # Dynamic trailing stop
            stop_price = self.highest_price * (1.0 - (self.trailing_stop_pct / 100.0))
            is_trailing_stop_hit = price <= stop_price
            
            self.thinking = f"Holding {self.symbol} | ROI: {pnl_pct:.2f}% (Peak: ${self.highest_price:.6f}, Trailing Stop: ${stop_price:.6f}) {'[MOONBAG]' if self.partial_sold else ''}"
            
            # 1. Secure the Bag at 100% Profit
            if pnl_pct >= 100.0 and not self.partial_sold:
                trade = await self.execute_sell(50.0, price)
                if trade:
                    action = trade
                    self.partial_sold = True
                    # Reset entry price to current so trailing stop logic isn't skewed, though we track highest_price
                    print(f"💰 [{self.name}] SECURED THE BAG! 100% Profit Hit on {self.token_name}. Sold 50% to return capital. Riding moonbag risk-free.")
                    return action

            # 2. Trailing Stop Exit
            if is_trailing_stop_hit:
                reason = f"Trailing Stop Hit (Peak: ${self.highest_price:.6f})"
                trade = await self.execute_sell(100.0, price)
                if trade:
                    action = trade
                    self.mint = None
                    self.symbol = "SOL/Launchpad"
                    print(f"🔴 [{self.name}] Sold {self.token_name} due to {reason} at ${price:.6f} (ROI: {pnl_pct:.2f}%)")
                    
        return action
