from base_bot import BaseBot
from bot_aegis import AegisBot
from bot_vanguard import VanguardBot
from bot_phoenix import PhoenixBot

class StockBot(BaseBot):
    """
    Base class for bots trading in the Stock & Gold Arena.
    Adapts BaseBot's crypto vocabulary to stocks (shares instead of crypto).
    """
    def __init__(self, name: str, risk_profile: str, initial_capital: float, symbol: str):
        super().__init__(name=name, risk_profile=risk_profile, initial_capital=initial_capital)
        self.symbol = symbol

    @property
    def share_balance(self) -> float:
        return self.crypto_balance

    @share_balance.setter
    def share_balance(self, val: float):
        self.crypto_balance = val

    def get_metrics(self, current_price: float) -> dict:
        m = super().get_metrics(current_price)
        # Rename keys in output for the dashboard
        m["share_balance"] = m.pop("crypto_balance")
        m["symbol"] = self.symbol
        return m

class AegisStockBot(AegisBot):
    """Conservative Grid Trading Bot for Gold (GLD)"""
    def __init__(self, initial_capital: float, symbol: str = "GLD"):
        super().__init__(initial_capital=initial_capital)
        self.name = "Aegis-Stock"
        self.symbol = symbol
        self.grid_spacing = 0.0050  # 0.50% spacing (tighter for gold/indices)
        self.grid_levels = 4
        self.trade_allocation = 0.20

    def get_metrics(self, current_price: float) -> dict:
        m = super().get_metrics(current_price)
        m["symbol"] = self.symbol
        return m

class VanguardStockBot(VanguardBot):
    """Moderate Mean Reversion Bot for US Market Index (SPY)"""
    def __init__(self, initial_capital: float, symbol: str = "SPY"):
        super().__init__(initial_capital=initial_capital)
        self.name = "Vanguard-Stock"
        self.symbol = symbol
        self.trade_allocation = 0.60  # Invest 60% of cash

    def get_metrics(self, current_price: float) -> dict:
        m = super().get_metrics(current_price)
        m["symbol"] = self.symbol
        return m

class PhoenixStockBot(PhoenixBot):
    """Aggressive Momentum Breakout Bot for Tech Stock (AAPL)"""
    def __init__(self, initial_capital: float, symbol: str = "AAPL"):
        super().__init__(initial_capital=initial_capital)
        self.name = "Phoenix-Stock"
        self.symbol = symbol
        self.trailing_stop_pct = 1.5  # 1.5% trailing stop (tighter for stocks)

    def get_metrics(self, current_price: float) -> dict:
        m = super().get_metrics(current_price)
        m["symbol"] = self.symbol
        return m
