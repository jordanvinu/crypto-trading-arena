import sys
import config
from broker import broker_client

def run_test():
    print(f"USE_PAPER_TRADING: {config.USE_PAPER_TRADING}")
    print(f"ALPACA_API_KEY Configured: {bool(config.ALPACA_API_KEY)}")
    print(f"Broker Is Configured: {broker_client.is_configured()}")
    
    if not broker_client.is_configured():
        print("Skipping active order test because Alpaca keys are not set.")
        return
        
    print("\nAttempting paper trade: BUY $10.00 of SOL/USDT...")
    res = broker_client.submit_market_order("SOL/USDT", qty=0, side="buy", notional=10.0)
    
    if res:
        print("Success! Order Response:")
        import json
        print(json.dumps(res, indent=4))
    else:
        print("Failed to place order.")

if __name__ == "__main__":
    run_test()
