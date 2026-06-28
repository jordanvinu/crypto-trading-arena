import datetime
import time
import asyncio
from broker import broker_client

class BaseBot:
    def __init__(self, name: str, risk_profile: str, initial_capital: float, symbol: str = ""):
        self.name = name
        self.risk_profile = risk_profile
        self.initial_capital = initial_capital
        self.symbol = symbol
        
        # Portfolio balance state
        self.usd_balance = initial_capital
        self.crypto_balance = 0.0
        
        # Performance tracking
        self.trades = []
        self.equity_history = []
        self.current_position = None  # None or Dict containing details of open trade
        self.last_price = 0.0
        self.thinking = "Initializing..."
        self.taxes_paid = 0.0
        
    def get_total_equity(self, current_price: float) -> float:
        """Returns the total value of the bot's portfolio in USD."""
        self.last_price = current_price
        return self.usd_balance + (self.crypto_balance * current_price)

    def log_trade(self, side: str, amount: float, price: float, timestamp: str = None, fee_usd: float = 0.0, entry_price: float = None, engine: str = None) -> dict:
        """Helper to append a trade to the history log."""
        if not timestamp:
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
        trade = {
            "timestamp": timestamp,
            "bot_name": self.name,
            "side": side.upper(),
            "amount": amount,
            "price": price,
            "total_usd": amount * price,
            "fee_usd": fee_usd,
            "usd_balance_after": self.usd_balance,
            "crypto_balance_after": self.crypto_balance,
            "symbol": self.symbol
        }
        if entry_price is not None:
            trade["entry_price"] = entry_price
            
        if hasattr(self, "mint") and self.mint:
            trade["mint"] = self.mint
            
        if engine:
            trade["engine"] = engine
            
        self.trades.append(trade)
        return trade

    async def execute_buy(self, amount_usd: float, price: float, timestamp: str = None) -> dict:
        """Executes a buy order, routing to Paper API if configured."""
        import config
        
        # --- FRACTIONAL KELLY CONSTRAINT ---
        wins = 0
        losses = 0
        last_buy = None
        for t in self.trades:
            if t["side"] == "BUY": last_buy = t
            elif t["side"] == "SELL" and last_buy:
                pnl = (t["price"] * t["amount"]) - (last_buy["price"] * t["amount"])
                if pnl > 0: wins += 1
                else: losses += 1
                last_buy = None
                
        total_trades = wins + losses
        if total_trades > 5:
            win_rate = wins / total_trades
            reward_risk_ratio = 1.5 # Institutional baseline assumption
            kelly_fraction = win_rate - ((1 - win_rate) / reward_risk_ratio)
            
            # Fractional Kelly: Half-Kelly for safety
            half_kelly = kelly_fraction * 0.5
            # Cap maximum allocation to 25% of bankroll, floor at 1%
            optimal_allocation_pct = max(0.01, min(0.25, half_kelly))
            
            max_allowed_usd = self.usd_balance * optimal_allocation_pct
            if amount_usd > max_allowed_usd:
                # Throttle position size down to mathematically safe levels
                self.thinking += f" [Kelly Override: Risk throttled to {optimal_allocation_pct*100:.1f}%]"
                amount_usd = max_allowed_usd
        # -----------------------------------

        if amount_usd > self.usd_balance:
            amount_usd = self.usd_balance  # Use maximum available balance
            
        if amount_usd <= 0:
            return None

        actual_price = price
        fee_usd = amount_usd * config.FEE_RATE
        net_buy_usd = amount_usd - fee_usd
        crypto_bought = net_buy_usd / actual_price
        
        # Paper Trading API Routing
        if config.USE_PAPER_TRADING and broker_client.is_symbol_supported(self.symbol):
            # Send live paper order using notional
            order_res = await asyncio.to_thread(broker_client.submit_market_order, self.symbol, qty=0, side="buy", notional=amount_usd)
            if order_res:
                # In market orders, Alpaca fills immediately, or we can use the returned filled_avg_price if available
                filled_price = order_res.get("filled_avg_price")
                if filled_price is not None and float(filled_price) > 0:
                    actual_price = float(filled_price)
                    crypto_bought = net_buy_usd / actual_price

        self.usd_balance -= amount_usd
        self.crypto_balance += crypto_bought
        
        self.current_position = {
            "entry_price": actual_price,
            "amount": crypto_bought,
            "usd_value": net_buy_usd,
            "timestamp": timestamp or datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        
        return self.log_trade("BUY", crypto_bought, actual_price, timestamp, fee_usd)

    async def execute_sell(self, percent: float, price: float, timestamp: str = None) -> dict:
        """Executes a sell order, routing to Paper API if configured."""
        import config
        if self.crypto_balance <= 0:
            return None

        crypto_to_sell = self.crypto_balance * (percent / 100.0)
        actual_price = price
        
        # Paper Trading API Routing
        if config.USE_PAPER_TRADING and broker_client.is_symbol_supported(self.symbol):
            # Send live paper order using quantity
            order_res = await asyncio.to_thread(broker_client.submit_market_order, self.symbol, qty=crypto_to_sell, side="sell")
            if order_res:
                filled_price = order_res.get("filled_avg_price")
                if filled_price is not None and float(filled_price) > 0:
                    actual_price = float(filled_price)

        gross_usd = crypto_to_sell * actual_price
        fee_usd = gross_usd * config.FEE_RATE
        net_usd_gained = gross_usd - fee_usd
        
        entry_price = None
        if self.current_position:
            entry_price = self.current_position.get("entry_price")
            
        self.usd_balance += net_usd_gained
        self.crypto_balance -= crypto_to_sell
        
        if self.crypto_balance < 1e-8:
            self.crypto_balance = 0.0
            self.current_position = None
        else:
            if self.current_position:
                self.current_position["amount"] -= crypto_to_sell
                self.current_position["usd_value"] = self.current_position["amount"] * actual_price
                
        # Calculate Realized PNL vs cost basis
        realized_pnl = 0.0
        if entry_price is not None:
            # (Exit - Entry) * Amount
            realized_pnl = (actual_price - entry_price) * crypto_to_sell
            if realized_pnl > 0:
                self.taxes_paid += realized_pnl * 0.30
            
        trade = self.log_trade("SELL", crypto_to_sell, actual_price, timestamp, fee_usd, entry_price=entry_price)
        trade["realized_pnl"] = realized_pnl
        trade["taxes_paid"] = realized_pnl * 0.30 if realized_pnl > 0 else 0.0
        return trade

    def get_metrics(self, current_price: float) -> dict:
        """Calculates win rate, return, and performance metrics."""
        total_equity = self.get_total_equity(current_price)
        total_return_pct = ((total_equity - self.initial_capital) / self.initial_capital * 100.0) if self.initial_capital > 0 else 0.0
        
        # Calculate wins vs losses
        wins = 0
        losses = 0
        pnl_sum = 0.0
        
        # Simple win/loss calculation based on matched buy/sell pairs in history
        last_buy = None
        for trade in self.trades:
            if trade["side"] == "BUY":
                last_buy = trade
            elif trade["side"] == "SELL" and last_buy:
                buy_val = last_buy["price"] * trade["amount"]
                sell_val = trade["price"] * trade["amount"]
                trade_pnl = sell_val - buy_val
                pnl_sum += trade_pnl
                if trade_pnl > 0:
                    wins += 1
                else:
                    losses += 1
                last_buy = None
                
        total_trades = wins + losses
        win_rate = (wins / total_trades * 100.0) if total_trades > 0 else 0.0
        
        return {
            "name": self.name,
            "risk_profile": self.risk_profile,
            "initial_capital": self.initial_capital,
            "usd_balance": self.usd_balance,
            "crypto_balance": self.crypto_balance,
            "total_equity": total_equity,
            "total_return_pct": total_return_pct,
            "total_trades": len(self.trades),
            "win_rate": win_rate,
            "open_position": self.current_position,
            "thinking": self.thinking,
            "symbol": self.symbol,
            "taxes_paid": self.taxes_paid
        }

    async def update(self, price: float, ohlcv_df, raw_data: dict = None) -> dict:
        """
        Abstract method to be overridden by child classes.
        Must analyze market and execute trades.
        """
        raise NotImplementedError("Each bot must implement its own update() method.")

    def receive_directive(self, setting: str, value: float, reason: str) -> bool:
        """
        Validates and applies a directive from the Overseer AI.
        Returns True if successful, False if invalid.
        """
        if hasattr(self, setting):
            try:
                # Type cast based on existing attribute type
                current_val = getattr(self, setting)
                if isinstance(current_val, float):
                    setattr(self, setting, float(value))
                elif isinstance(current_val, int):
                    setattr(self, setting, int(value))
                elif isinstance(current_val, bool):
                    setattr(self, setting, str(value).lower() in ["true", "1", "yes"])
                else:
                    setattr(self, setting, value)
                return True
            except ValueError:
                return False
        return False
