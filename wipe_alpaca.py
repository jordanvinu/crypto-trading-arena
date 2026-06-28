import requests
import config

def wipe_alpaca():
    if not config.ALPACA_API_KEY or not config.ALPACA_API_SECRET:
        print("Alpaca keys are not configured.")
        return

    base_url = "https://paper-api.alpaca.markets"
    headers = {
        "APCA-API-KEY-ID": config.ALPACA_API_KEY,
        "APCA-API-SECRET-KEY": config.ALPACA_API_SECRET
    }

    print("Canceling all open orders...")
    res = requests.delete(f"{base_url}/v2/orders", headers=headers)
    print(f"Orders wiped: {res.status_code}")

    print("Closing all open positions...")
    res = requests.delete(f"{base_url}/v2/positions", headers=headers)
    print(f"Positions wiped: {res.status_code}")

if __name__ == "__main__":
    wipe_alpaca()
