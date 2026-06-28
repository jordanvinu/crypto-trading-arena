import requests
import json
import config

def verify_alpaca():
    if not config.ALPACA_API_KEY or not config.ALPACA_API_SECRET:
        print("Alpaca keys are not configured.")
        return

    base_url = "https://paper-api.alpaca.markets"
    headers = {
        "APCA-API-KEY-ID": config.ALPACA_API_KEY,
        "APCA-API-SECRET-KEY": config.ALPACA_API_SECRET
    }

    # 1. Check Account
    print("=== Alpaca Account ===")
    res = requests.get(f"{base_url}/v2/account", headers=headers)
    if res.status_code == 200:
        acc = res.json()
        print(f"Status: {acc.get('status')}")
        print(f"Equity: ${acc.get('equity')}")
        print(f"Buying Power: ${acc.get('buying_power')}")
    else:
        print(f"Failed to fetch account: {res.text}")

    # 2. Check Open Positions
    print("\n=== Open Positions ===")
    res = requests.get(f"{base_url}/v2/positions", headers=headers)
    if res.status_code == 200:
        positions = res.json()
        if not positions:
            print("No open positions found.")
        for p in positions:
            print(f"- {p['symbol']}: {p['qty']} shares @ ${p['avg_entry_price']} (Current: ${p['current_price']}) | Unrealized PnL: ${p['unrealized_pl']}")
    else:
        print(f"Failed to fetch positions: {res.text}")
        
    # 3. Check Recent Orders
    print("\n=== Recent Orders (Last 5) ===")
    res = requests.get(f"{base_url}/v2/orders?status=all&limit=5", headers=headers)
    if res.status_code == 200:
        orders = res.json()
        if not orders:
            print("No recent orders found.")
        for o in orders:
            print(f"- {o['created_at'][:19]} | {o['side'].upper()} {o['symbol']} | Qty: {o['qty'] or o['notional']} | Status: {o['status']} | Filled Avg: {o['filled_avg_price']}")
    else:
        print(f"Failed to fetch orders: {res.text}")

if __name__ == "__main__":
    verify_alpaca()
