import ccxt
import config

class BrokerClient:
    def __init__(self):
        self.api_key = config.ALPACA_API_KEY # We will reuse these config vars for now
        self.api_secret = config.ALPACA_API_SECRET
        
        try:
            creds = {}
            if self.api_key: creds['apiKey'] = self.api_key
            if self.api_secret: creds['secret'] = self.api_secret
            
            self.exchange = ccxt.mexc({
                **creds,
                'enableRateLimit': True,
                'options': {'defaultType': 'future'}
            })
            self.exchange.set_sandbox_mode(True)
        except Exception as e:
            print(f"[Broker] Failed to init MEXC CCXT: {e}")
            self.exchange = None
            
    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_secret)
        
    def is_symbol_supported(self, symbol: str) -> bool:
        """Returns True if the symbol can be traded on MEXC Futures."""
        unsupported = ["WAX", "SOL/Launchpad", "Triangular", "CrossChain", "SPY", "AAPL", "GLD"]
        for u in unsupported:
            if u in symbol:
                return False
        return True

    def submit_market_order(self, symbol: str, qty: float, side: str, notional: float = None) -> dict:
        """
        Submits a market order to MEXC Futures Testnet via CCXT.
        """
        if not self.is_configured() or not self.exchange:
            return None
            
        try:
            # Format symbol for MEXC Futures (e.g. BTC/USDT:USDT)
            mexc_sym = symbol
            if ":" not in mexc_sym and "USDT" in mexc_sym:
                mexc_sym = f"{mexc_sym}:USDT"
                
            # If notional is provided, we must convert it to quantity since CCXT market orders use qty
            if qty <= 0 and notional:
                ticker = self.exchange.fetch_ticker(mexc_sym)
                last_price = float(ticker['last'])
                qty = notional / last_price
                
            order = self.exchange.create_market_order(
                symbol=mexc_sym,
                side=side.lower(),
                amount=qty
            )
            
            # Extract filled price
            filled_price = order.get('average', order.get('price', 0))
            return {"filled_avg_price": filled_price, "raw_order": order}
            
        except Exception as e:
            print(f"[Broker - ERROR] MEXC order failed: {e}")
            return None

broker_client = BrokerClient()
