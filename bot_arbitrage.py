import datetime
from base_bot import BaseBot

class ArbitrageBot(BaseBot):
    """
    Base class for Arbitrage Arena bots.
    Manages spread tracking and customized logs.
    """
    def __init__(self, name: str, risk_profile: str, initial_capital: float, symbol: str):
        super().__init__(name=name, risk_profile=risk_profile, initial_capital=initial_capital)
        self.symbol = symbol

    def get_metrics(self, current_price: float) -> dict:
        m = super().get_metrics(current_price)
        m["symbol"] = self.symbol
        return m

class AegisArbitrageBot(ArbitrageBot):
    """Conservative Bot: Cross-Exchange WAX Spread Tracker"""
    def __init__(self, initial_capital: float, symbol: str = "WAX/USDT"):
        super().__init__(name="Aegis-Arb", risk_profile="Conservative", initial_capital=initial_capital, symbol=symbol)
        self.arb_threshold_pct = 1.5  # 1.5% profit threshold before fees

    def update(self, price: float, market_data: dict) -> dict:
        """
        Receives current WAX price (price on Alcor DEX) and market_data (containing Kraken WAX price).
        """
        self.last_price = price
        cex_price = market_data.get("cex_price", price * 1.002)
        
        # Calculate percentage gap
        price_gap_pct = ((cex_price - price) / price) * 100.0
        
        # Deduct 1.5% fee friction (CEX trade fee + DEX swap fee + transfer slippage)
        net_spread_pct = price_gap_pct - 1.5
        
        # Update thinking message
        self.thinking = f"Alcor DEX: ${price:.5f} | Kraken CEX: ${cex_price:.5f} | Net Spread: {net_spread_pct:.2f}% (Threshold: >{self.arb_threshold_pct}%)"
        
        action = None
        # Arbitrage Opportunity: net spread must exceed threshold
        if net_spread_pct >= self.arb_threshold_pct and self.usd_balance > 5.0:
            capital_to_use = self.usd_balance * 0.50 # Use 50% of USD
            
            # Buy on Alcor: pay Alcor swap fee (0.3%)
            net_capital_alcor = capital_to_use * (1.0 - 0.003)
            amount_bought = net_capital_alcor / price
            
            # Sell on Kraken CEX: pay Kraken trade fee (0.2%) + CEX slippage (total 1.2% additional)
            usd_returned = (amount_bought * cex_price) * (1.0 - 0.012)
            net_profit = usd_returned - capital_to_use
            fee_usd = capital_to_use * 0.015
            
            self.usd_balance += net_profit
            
            action = {
                "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "bot_name": self.name,
                "side": "ARB",
                "amount": amount_bought,
                "price": price,
                "total_usd": net_profit,
                "fee_usd": fee_usd,
                "usd_balance_after": self.usd_balance,
                "crypto_balance_after": 0.0
            }
            self.trades.append(action)
            print(f"🚀 [{self.name}] ARB triggered at ${price:.5f} | Net Profit: +${net_profit:.4f} (Net Spread: {net_spread_pct:.2f}%)")
            
        return action

class VanguardArbitrageBot(ArbitrageBot):
    """Moderate Bot: Triangular Alcor DEX Arbitrage Tracker"""
    def __init__(self, initial_capital: float, symbol: str = "WAX/Triangular"):
        super().__init__(name="Vanguard-Arb", risk_profile="Moderate", initial_capital=initial_capital, symbol=symbol)
        self.arb_threshold_pct = 1.0  # 1.0% triangular loop net profit threshold

    def update(self, price: float, market_data: dict) -> dict:
        """
        Calculates triangular path yield: WAX -> Token A -> Token B -> WAX
        """
        self.last_price = price
        
        # Simulate pool price ratios
        ratio_a = market_data.get("pool_a_rate", 1.0) # WAX/BRWL
        ratio_b = market_data.get("pool_b_rate", 1.0) # BRWL/USDF
        ratio_c = market_data.get("pool_c_rate", 1.0) # USDF/WAX
        
        # Triangular product (should be 1.0 in efficient markets)
        triangular_yield = ratio_a * ratio_b * ratio_c
        
        # Deduct 0.9% cumulative swap fees (0.3% * 3 pools on Alcor)
        net_triangular_yield = triangular_yield * (1.0 - 0.009)
        yield_pct = (net_triangular_yield - 1.0) * 100.0
        
        # Update thinking message
        self.thinking = f"Triangular Pool Yield (Net of 0.9% Fees): {yield_pct:.3f}% | Path: WAX -> BRWL -> USDF -> WAX | Threshold: >{self.arb_threshold_pct}%"
        
        action = None
        if yield_pct >= self.arb_threshold_pct and self.usd_balance > 5.0:
            capital_to_use = self.usd_balance * 0.40
            net_profit = capital_to_use * (yield_pct / 100.0)
            fee_usd = capital_to_use * 0.009
            
            self.usd_balance += net_profit
            
            action = {
                "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "bot_name": self.name,
                "side": "ARB",
                "amount": capital_to_use / price,
                "price": price,
                "total_usd": net_profit,
                "fee_usd": fee_usd,
                "usd_balance_after": self.usd_balance,
                "crypto_balance_after": 0.0
            }
            self.trades.append(action)
            print(f"🚀 [{self.name}] TRIANGULAR ARB triggered | Net Profit: +${net_profit:.4f} (Net Yield: {yield_pct:.2f}%)")
            
        return action

class PhoenixArbitrageBot(ArbitrageBot):
    """Aggressive Bot: Cross-Chain WAX/BSC Bridge Spread Tracker"""
    def __init__(self, initial_capital: float, symbol: str = "WAX/CrossChain"):
        super().__init__(name="Phoenix-Arb", risk_profile="Aggressive", initial_capital=initial_capital, symbol=symbol)
        self.arb_threshold_pct = 2.0  # 2.0% cross-chain net profit threshold

    def update(self, price: float, market_data: dict) -> dict:
        """
        WAX price on WAX mainnet vs WAX price wrapped on Binance Smart Chain (BSC).
        """
        self.last_price = price
        bsc_price = market_data.get("bsc_price", price * 0.995)
        
        # Calculate gap
        price_gap_pct = ((price - bsc_price) / bsc_price) * 100.0
        
        # Deduct 1.5% cumulative bridge fee + transfer slippage
        net_gap_pct = price_gap_pct - 1.5
        
        # Update thinking
        self.thinking = f"WAX Net: ${price:.5f} | BSC Wrapped: ${bsc_price:.5f} | Net Spread: {net_gap_pct:.2f}% (Threshold: >{self.arb_threshold_pct}%)"
        
        action = None
        if net_gap_pct >= self.arb_threshold_pct and self.usd_balance > 5.0:
            capital_to_use = self.usd_balance * 0.80  # Aggressive: use 80%
            
            # Buy on BSC: pay gas + trade fee (0.5% combined)
            net_bsc = capital_to_use * (1.0 - 0.005)
            amount_bsc = net_bsc / bsc_price
            
            # Bridge wrapped token to WAX Mainnet and Sell: pay bridge fee (1.0%)
            usd_returned = (amount_bsc * price) * (1.0 - 0.010)
            net_profit = usd_returned - capital_to_use
            fee_usd = capital_to_use * 0.015
            
            self.usd_balance += net_profit
            
            action = {
                "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "bot_name": self.name,
                "side": "ARB",
                "amount": amount_bsc,
                "price": price,
                "total_usd": net_profit,
                "fee_usd": fee_usd,
                "usd_balance_after": self.usd_balance,
                "crypto_balance_after": 0.0
            }
            self.trades.append(action)
            print(f"🚀 [{self.name}] CROSS-CHAIN ARB triggered | Net Profit: +${net_profit:.4f} (Net Spread: {net_gap_pct:.2f}%)")
            
        return action
