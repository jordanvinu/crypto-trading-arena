import json
import os
import sqlite3
import config
from database import init_db, insert_trade, save_bot_state

def migrate():
    print("Initializing database schema...")
    init_db()
    
    # Migrate system logs if they exist
    if config.SYSTEM_LOGS_FILE.exists():
        print(f"Reading logs from {config.SYSTEM_LOGS_FILE}...")
        # Since system.log is just text lines, we won't import it as structured db logs for now,
        # or we could parse it. It's not critical. Let's focus on trades.
        
    trades = []
    if config.TRADE_LOGS_FILE.exists():
        print(f"Reading trades from {config.TRADE_LOGS_FILE}...")
        try:
            with open(config.TRADE_LOGS_FILE, 'r') as f:
                trades = json.load(f)
            print(f"Found {len(trades)} historical trades. Migrating to SQLite...")
        except Exception as e:
            print(f"Failed to load trades json: {e}")
            
    # Insert trades into DB
    conn = sqlite3.connect(config.DATABASE_FILE)
    c = conn.cursor()
    c.execute("SELECT count(*) FROM trades")
    if c.fetchone()[0] == 0:
        for t in trades:
            insert_trade(t)
        print("Trades migrated successfully.")
    else:
        print("Trades table already populated, skipping trade migration.")
        
    # Reconstruct Bot State
    print("Reconstructing bot state from trades...")
    bot_states = {}
    for t in trades:
        bot_name = t.get("bot_name")
        if bot_name not in bot_states:
            bot_states[bot_name] = {
                "usd_balance": config.STARTING_CAPITAL,
                "crypto_balance": 0.0,
                "current_position": None,
                "symbol": t.get("symbol", ""),
                "mint": None
            }
            
        st = bot_states[bot_name]
        st["usd_balance"] = t.get("usd_balance_after", st["usd_balance"])
        st["crypto_balance"] = t.get("crypto_balance_after", st["crypto_balance"])
        
        side = t.get("side")
        if side in ("BUY", "ARB"):
            st["current_position"] = {
                "entry_price": t.get("price"),
                "amount": st["crypto_balance"],
                "usd_value": st["crypto_balance"] * t.get("price"),
                "timestamp": t.get("timestamp")
            }
        elif side in ("SELL", "LIQUIDATION"):
            if st["crypto_balance"] <= 0.00000001:
                st["crypto_balance"] = 0.0
                st["current_position"] = None
            else:
                if st["current_position"]:
                    st["current_position"]["amount"] = st["crypto_balance"]
                    st["current_position"]["usd_value"] = st["crypto_balance"] * t.get("price")
                    
    # Save bot states to DB
    for bot_name, st in bot_states.items():
        save_bot_state(bot_name, st["usd_balance"], st["crypto_balance"], st["current_position"])
        
    print("Migration complete!")

if __name__ == "__main__":
    migrate()
