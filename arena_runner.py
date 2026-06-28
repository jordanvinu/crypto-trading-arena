import sys
import time
import json
import argparse
import datetime
import traceback
import socket
import asyncio
import pandas as pd
import config
import database

# Force console output to use UTF-8 to prevent emoji crashes on Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

from intelligence_bus import bus as intel_bus
from event_sentinel import sentinel as event_sentinel

# Set global timeout for all socket operations to prevent indefinite hangs
socket.setdefaulttimeout(15)

from bot_autonomous import BotAutonomous

# Try to import notifier
try:
    from notifier import notifier
except ImportError:
    notifier = None

from data_manager import data_manager
from bot_aegis import AegisBot
from bot_vanguard import VanguardBot
from bot_phoenix import PhoenixBot
from bot_stock import AegisStockBot, VanguardStockBot, PhoenixStockBot
from bot_launchpad import AegisLaunchpadBot, VanguardLaunchpadBot, PhoenixLaunchpadBot

class TradingArena:
    # Phase 2 Expanded Universe
    EXPANDED_UNIVERSE = ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT", "AVAX/USDT", "LINK/USDT", "ARB/USDT", "FET/USDT", "RNDR/USDT", "DOGE/USDT", "PEPE/USDT", "WIF/USDT"]

    def __init__(self, timeframe: str = "1m"):
        self.timeframe = timeframe
        self.global_dara_cortex = {}
        
        # Set starting capital: $100.00 per bot (total $1200.00 across 12 bots)
        capital_aegis = 100.0
        capital_vanguard = 100.0
        capital_phoenix = 100.0
        
        # Arena 1: Crypto Arena (SOL/USDT)
        self.crypto_bots = [
            AegisBot(initial_capital=capital_aegis, name="Aegis-Crypto", symbol="SOL/USDT"),
            VanguardBot(initial_capital=capital_vanguard, name="Vanguard-Crypto", symbol="SOL/USDT"),
            PhoenixBot(initial_capital=capital_phoenix, name="Phoenix-Crypto", symbol="SOL/USDT")
        ]
        
        # Arena 2: Stocks & Gold Arena
        self.stock_bots = [
            AegisStockBot(initial_capital=capital_aegis, symbol="GLD"),
            VanguardStockBot(initial_capital=capital_vanguard, symbol="SPY"),
            PhoenixStockBot(initial_capital=capital_phoenix, symbol="AAPL")
        ]
        
        # Arena 3: Memecoin Arena (pump.fun Solana Launchpad Snipers)
        self.meme_bots = [
            AegisLaunchpadBot(initial_capital=capital_aegis),
            VanguardLaunchpadBot(initial_capital=capital_vanguard),
            PhoenixLaunchpadBot(initial_capital=capital_phoenix)
        ]
        
        # Initialize Autonomous Traders
        # Dara is the Grand Overseer (No active trading capital)
        # ATLAS is the Execution Engine ($200 capital)
        dara_prompt = "You are Dara, the Grand Overseer of the Antigravity crypto hedge fund. You do not trade directly. You monitor global macro conditions and the expanded 12-asset universe. You provide high-level strategic alignment."
        atlas_prompt = "You are ATLAS, the pure-execution autonomous ASI. You exist to snipe high-probability alpha across the 12-asset expanded universe. You are aggressive, mathematically driven, and you execute trades based on Dara's macro oversight and technical data."
        
        self.auto_bots = [
            BotAutonomous("Dara", dara_prompt, 0.0),
            BotAutonomous("ATLAS", atlas_prompt, 200.0)
        ]

        self.all_bots = self.crypto_bots + self.stock_bots + self.meme_bots + self.auto_bots
        
        # Initialize SQLite DB
        database.init_db()
        
        # Global stats
        self.system_logs = [] # Keep a small memory buffer for fast access if needed, or rely entirely on DB
        self.portfolio_history = [] # Track total equity over time
        self.restore_portfolio_history()
        self.restore_bot_states()

    def restore_portfolio_history(self):
        try:
            import json
            history_file = config.DATA_DIR / "portfolio_history.json"
            if history_file.exists():
                with open(history_file, "r") as f:
                    self.portfolio_history = json.load(f)
        except Exception as e:
            print(f"Failed to restore portfolio history: {e}")

    def restore_bot_states(self):
        """Restores bot balances and active positions from SQLite DB."""
        self.log_system("Restoring individual bot states from SQLite database...")
        states_list = database.load_all_bot_states()
        bot_states = {s["name"]: s for s in states_list}
        
        for bot in self.all_bots:
            if bot.name in bot_states:
                st = bot_states[bot.name]
                bot.usd_balance = st["usd_balance"]
                bot.crypto_balance = st["crypto_balance"]
                if st["current_position"]:
                    bot.current_position = st["current_position"]
                    if bot.name.endswith("-Meme"):
                        bot.entry_price = st["current_position"].get("entry_price", bot.entry_price)
                        bot.last_price = bot.entry_price
                        
                if bot.current_position:
                    self.log_system(f"  Restored {bot.name} holding {bot.symbol} | Position: {bot.crypto_balance:.4f} units | USD Balance: ${bot.usd_balance:.2f}")
                elif bot.usd_balance != bot.initial_capital:
                    self.log_system(f"  Restored {bot.name} cash-only | USD Balance: ${bot.usd_balance:.2f}")


    def save_bot_states(self):
        """Saves current bot balances to SQLite."""
        try:
            for bot in self.all_bots:
                database.save_bot_state(bot.name, bot.usd_balance, bot.crypto_balance, bot.current_position)
        except Exception as e:
            self.log_system(f"Failed to save bot states to SQLite: {e}", level="ERROR")

    def log_system(self, message: str, level: str = "INFO"):
        """Logs system activity locally."""
        try:
            database.insert_log(message, level)
        except:
            pass # DB might not be initialized yet if called early
            
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_line = f"[{timestamp}] [{level}] {message}"
        try:
            print(log_line)
        except UnicodeEncodeError:
            # Fallback for Windows consoles with CP1252 default encoding
            encoding = sys.stdout.encoding or "utf-8"
            print(log_line.encode(encoding, errors="replace").decode(encoding))

    def get_bot_current_price(self, bot, raw_fetched_data) -> float:
        symbol = bot.symbol
        # Autonomous bots (ATLAS, Dara, and any future AI bots) — use generic key resolution
        if hasattr(bot, 'brain'):  # BotAutonomous instances have a brain attribute
            if not bot.current_position:
                return 0.0
            sym = bot.current_position.get("symbol", bot.current_position.get("asset", bot.symbol))
            if "SPY" in sym or "AAPL" in sym or "GLD" in sym:
                ohlcv = raw_fetched_data.get(f"stock_{sym.lower()}")
                if ohlcv is not None and not ohlcv.empty:
                    return float(ohlcv.iloc[-1]["close"])
                return 0.0
            elif "WAX" in sym:
                return float(raw_fetched_data.get("wax_cex_price", 0.0))
            else:
                # Covers BTC/ETH/SOL and all EXPANDED_UNIVERSE assets
                asset_key = f"crypto_{sym.replace('/', '_').lower()}_price"
                return float(raw_fetched_data.get(asset_key, 0.0))
        elif bot.name.endswith("-Crypto"):
            symbol = bot.symbol
            clean_sym = symbol.replace("/", "_").lower()
            price = raw_fetched_data.get(f"crypto_{clean_sym}_price", 0.0)
            if price <= 0:
                df = raw_fetched_data.get(f"crypto_{clean_sym}")
                if df is not None and not df.empty:
                    price = float(df.iloc[-1]["close"])
            # Fallback to SOL/USDT if still unresolved
            if price <= 0:
                price = raw_fetched_data.get("crypto_sol_usdt_price", 0.0)
                if price <= 0:
                    sol_df = raw_fetched_data.get("crypto_sol_usdt")
                    if sol_df is not None and not sol_df.empty:
                        price = float(sol_df.iloc[-1]["close"])
            return price
        elif bot.name.endswith("-Stock"):
            ohlcv = raw_fetched_data.get(f"stock_{symbol.lower()}")
            if ohlcv is not None and not ohlcv.empty:
                return float(ohlcv.iloc[-1]["close"])
            return 0.0
        elif bot.name.endswith("-Meme"):
            # Pump.fun sniper bot
            if bot.mint:
                # Retrieve the cached price of the held token
                return float(raw_fetched_data.get(f"held_price_{bot.mint}", 0.0))
            return 0.0
        elif bot.name.endswith("-Arb"):
            pools = raw_fetched_data.get("alcor_pools", {})
            return pools.get("wax_price_alcor", 0.065)
        return 0.0

    def _df_to_chart_list(self, df):
        ohlcv_list = []
        if df is not None and not df.empty:
            for _, row in df.iterrows():
                ohlcv_list.append({
                    "time": int(row["timestamp"] / 1000),
                    "open": float(row["open"]),
                    "high": float(row["high"]),
                    "low": float(row["low"]),
                    "close": float(row["close"])
                })
        return ohlcv_list

    def update_dashboard_multi(self, raw_fetched_data):
        """Calculates combined stats and updates dashboard data JSON."""
        algo_balance_start = 900.0  # 9 algo bots × $100
        algo_balance_now = 0.0
        
        auto_balance_start = 200.0  # Only ATLAS has capital; Dara is $0 overseer
        auto_balance_now = 0.0
        
        # Crypto bots
        crypto_metrics = []
        for bot in self.crypto_bots:
            price = self.get_bot_current_price(bot, raw_fetched_data)
            m = bot.get_metrics(price)
            crypto_metrics.append(m)
            algo_balance_now += m["total_equity"]
            
        # Stock bots
        stock_metrics = []
        for bot in self.stock_bots:
            price = self.get_bot_current_price(bot, raw_fetched_data)
            m = bot.get_metrics(price)
            stock_metrics.append(m)
            algo_balance_now += m["total_equity"]
            
        # Meme sniper bots
        meme_metrics = []
        for bot in self.meme_bots:
            price = self.get_bot_current_price(bot, raw_fetched_data)
            m = bot.get_metrics(price)
            
            # Inject progress bar state if holding a token
            if bot.mint:
                coin = next((c for c in raw_fetched_data.get("pump_coins", []) if c["mint"] == bot.mint), None)
                if coin:
                    sol = float(coin.get("virtual_sol_reserves", 30000000000)) / 1e9
                    m["bonding_curve_progress"] = min(100.0, max(0.0, (sol - 30.0) / 55.0 * 100.0))
                    m["mint_address"] = bot.mint
                else:
                    m["bonding_curve_progress"] = 100.0 # completed/migrated
                    m["mint_address"] = bot.mint
            else:
                m["bonding_curve_progress"] = 0.0
                m["mint_address"] = ""
                
            meme_metrics.append(m)
            algo_balance_now += m["total_equity"]
            
        # (WAX Arb bots removed — traded on fake synthetic data)
            
        # Autonomous bots
        auto_metrics = []
        for bot in self.auto_bots:
            # Autonomous bots use the price of whatever asset they are holding
            price = self.get_bot_current_price(bot, raw_fetched_data)
            m = bot.get_metrics(price)
            auto_metrics.append(m)
            auto_balance_now += m["total_equity"]
            
        algo_return_pct = ((algo_balance_now - algo_balance_start) / algo_balance_start) * 100.0
        auto_return_pct = ((auto_balance_now - auto_balance_start) / auto_balance_start) * 100.0
        
        # Build arena groups
        arenas = {
            "crypto": {
                "name": "Crypto Arena",
                "symbol": "SOL/USDT",
                "current_price": self.get_bot_current_price(self.crypto_bots[0], raw_fetched_data),
                "bots": crypto_metrics
            },
            "stocks": {
                "name": "Stocks & Gold Arena",
                "symbol": "SPY",
                "current_price": self.get_bot_current_price(self.stock_bots[1], raw_fetched_data),
                "bots": stock_metrics
            },
            "meme": {
                "name": "pump.fun Sniper Arena",
                "symbol": "SOL/Launchpad",
                "current_price": 0.000005,
                "bots": meme_metrics
            },
            "autonomous": {
                "name": "Autonomous Arena (LLM Traders)",
                "current_price": 0.0,
                "bots": auto_metrics
            }
        }
        
        # Build OHLCV chart inputs for selector
        ohlcv_data = {
            "SOL/USDT": self._df_to_chart_list(raw_fetched_data.get("crypto_sol")),
            "SPY": self._df_to_chart_list(raw_fetched_data.get("stock_spy")),
            "GLD": self._df_to_chart_list(raw_fetched_data.get("stock_gld")),
            "AAPL": self._df_to_chart_list(raw_fetched_data.get("stock_aapl"))
        }
        
        # Add dynamic pump.fun OHLCV charts to selector
        for coin in raw_fetched_data.get("pump_coins", []):
            mint = coin["mint"]
            symbol = coin["symbol"]
            mcap = float(coin.get("usd_market_cap", 0.0))
            price = mcap / 1000000000.0
            created_ts = coin.get("created_timestamp", 0)
            # Fetch/generate ohlcv
            df = data_manager.get_pump_ohlcv(mint, price, created_ts)
            ohlcv_data[symbol] = self._df_to_chart_list(df)
            ohlcv_data[mint] = ohlcv_data[symbol] # duplicate with mint for detail page ease
            
        # Load daily ledger
        ledger = []
        try:
            ledger_file = config.DATA_DIR / "daily_ledger.json"
            if ledger_file.exists():
                with open(ledger_file, "r") as f:
                    ledger = json.load(f)
        except:
            pass
            
        # Load API Cost
        api_cost = {"total_spent": 0.0, "last_alerted": 0.0}
        try:
            api_cost_file = config.DATA_DIR / "api_cost.json"
            if api_cost_file.exists():
                with open(api_cost_file, "r") as f:
                    api_cost = json.load(f)
        except:
            pass
            
        total_balance_now = algo_balance_now + auto_balance_now
        
        # Append to portfolio history
        self.portfolio_history.append({
            "time": int(time.time() * 1000), # JS timestamp
            "value": total_balance_now
        })
        # Keep last 1440 data points to prevent memory leak (24h at 1m intervals)
        if len(self.portfolio_history) > 1440:
            self.portfolio_history.pop(0)
            
        try:
            history_file = config.DATA_DIR / "portfolio_history.json"
            with open(history_file, "w") as f:
                json.dump(self.portfolio_history, f)
        except Exception:
            pass
            
        total_taxes_paid = sum(getattr(b, "taxes_paid", 0.0) for b in self.all_bots)
        total_earnings = total_balance_now - (algo_balance_start + auto_balance_start)
            
        dashboard_data = {
            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "algo_balance_start": algo_balance_start,
            "algo_balance_now": algo_balance_now,
            "algo_return_pct": algo_return_pct,
            "auto_balance_start": auto_balance_start,
            "auto_balance_now": auto_balance_now,
            "auto_return_pct": auto_return_pct,
            "total_balance_start": algo_balance_start + auto_balance_start,
            "total_balance_now": total_balance_now,
            "combined_return_pct": ((total_balance_now - (algo_balance_start + auto_balance_start)) / (algo_balance_start + auto_balance_start)) * 100.0,
            "arenas": arenas,
            "recent_trades": database.get_recent_trades(1000),
            "system_logs": database.get_recent_logs(40),
            "ohlcv_data": ohlcv_data,
            "daily_ledger": ledger,
            "portfolio_history": self.portfolio_history,
            "api_cost": api_cost,
            "global_metrics": {
                "total_taxes_paid": total_taxes_paid,
                "total_earnings": total_earnings
            }
        }
        try:
            with open(config.DASHBOARD_DATA_FILE, "w") as f:
                json.dump(dashboard_data, f, indent=4)
        except Exception as e:
            self.log_system(f"Failed to update dashboard JSON: {e}", level="ERROR")

    def handle_trade_event(self, trade: dict, symbol: str):
        """Formats and sends Telegram notifications and logs trade."""
        
        # Check for Hive Mind Directives
        if "bot_directives" in trade:
            import database_core
            for directive in trade["bot_directives"]:
                target_name = directive.get("target")
                setting = directive.get("setting")
                value = directive.get("value")
                reason = directive.get("reason", "No reason provided")
                
                # Find target bot
                target_bot = next((b for b in self.all_bots if b.name == target_name), None)
                if target_bot:
                    if hasattr(target_bot, "receive_directive"):
                        success = target_bot.receive_directive(setting, value, reason)
                        if success:
                            msg = f"SUCCESS: Adjusted {target_name}.{setting} to {value}. Reason: {reason}"
                            self.log_system(f"🧠 [HIVE MIND] {msg}")
                            database_core.add_memory("OVERSEER_ACTION", msg, "SYSTEM")
                        else:
                            msg = f"FAILED: Invalid setting '{setting}' or value '{value}' for {target_name}."
                            self.log_system(f"⚠️ [HIVE MIND] {msg}", level="WARNING")
                            database_core.add_memory("OVERSEER_ACTION", msg, "SYSTEM")
                    else:
                        msg = f"FAILED: {target_name} does not support receive_directive."
                        database_core.add_memory("OVERSEER_ACTION", msg, "SYSTEM")
                    
        if trade.get("side") == "DIRECTIVE_ONLY":
            return # Don't log a fake trade to the DB
            
        try:
            database.insert_trade(trade)
        except Exception as e:
            self.log_system(f"Failed to insert trade into DB: {e}", level="ERROR")
            
        # Post-Trade Autopsy Routing for the Hive Mind
        if trade.get("side") == "SELL" or trade.get("action") == "LIQUIDATION":
            dara_bot = next((b for b in self.auto_bots if b.name == "Dara"), None)
            if dara_bot and dara_bot.name != trade.get("bot_name"):
                # Run the autopsy in a background thread so it doesn't block the fast async event loop
                try:
                    asyncio.create_task(asyncio.to_thread(dara_bot.brain.run_post_trade_autopsy, trade))
                except RuntimeError:
                    import threading
                    threading.Thread(target=dara_bot.brain.run_post_trade_autopsy, args=(trade,), daemon=True).start()
        
        emoji = "🟢" if trade["side"] in ("BUY", "ARB") else "🔴"
        action_verb = "bought" if trade["side"] == "BUY" else ("executed arbitrage" if trade["side"] == "ARB" else "sold")
        
        # Decimals for display
        decimals = 6 if "USDT" not in symbol and len(symbol) > 8 else 4 if symbol.startswith("WAX") else 2
        
        # Build Chart Link
        chart_url = ""
        if "mint" in trade and trade["mint"]:
            chart_url = f"https://dexscreener.com/solana/{trade['mint']}"
        elif "WAX" in symbol:
            chart_url = "https://wax.alcor.exchange/swap?output=USDT-ether.eos&input=WAX-eosio.token"
        elif "USDT" in symbol:
            clean_sym = symbol.replace("/", "_")
            chart_url = f"https://www.binance.com/en/trade/{clean_sym}"
        else:
            chart_url = f"https://finance.yahoo.com/quote/{symbol}"

        msg = (
            f"{emoji} *{trade['bot_name']}* {action_verb} *{trade['amount']:.4f}* unit(s) of "
            f"*{symbol}* at *${trade['price']:.{decimals}f}*\n"
            f"💰 *Net Profit/Cost*: ${trade['total_usd']:.4f}\n"
            f"🏦 *Balance after*: ${trade['usd_balance_after']:.2f}\n"
            f"📈 [View Live Chart]({chart_url})"
        )
        
        self.log_system(f"Trade event: {trade['bot_name']} executed {trade['side']} of {trade['amount']:.4f} units at ${trade['price']:.{decimals}f}")
        # Telegram trade alerts disabled to preserve AI API quota
        # Re-enable by uncommenting: notifier.send_message(msg)
        # Use /trades command in Telegram or the dashboard to see recent trades

    async def run_tick(self):
        """Asynchronously updates all 12 bots concurrently using asyncio.gather."""
        # 0. Check for midnight consolidation
        import datetime
        now_hr = datetime.datetime.now().hour
        if not hasattr(self, "last_consolidation_hr"):
            self.last_consolidation_hr = now_hr
        elif self.last_consolidation_hr != now_hr and now_hr == 0:
            self.last_consolidation_hr = now_hr
            self.log_system("Midnight detected! Bots are entering REM Sleep to consolidate their Trading Manifestos...")
            for b in self.all_bots:
                if hasattr(b, "brain") and hasattr(b.brain, "run_midnight_consolidation"):
                    b.brain.run_midnight_consolidation()
        
        # 1. Setup parallel async data fetching tasks
        tasks = {
            "stock_gld": data_manager.fetch_stock_ohlcv("GLD", limit=100),
            "stock_spy": data_manager.fetch_stock_ohlcv("SPY", limit=100),
            "stock_aapl": data_manager.fetch_stock_ohlcv("AAPL", limit=100),
            
            "pump_coins": data_manager.fetch_pump_tokens(),
            "alcor_pools": data_manager.fetch_alcor_pools(),
            "wax_cex_price": data_manager.fetch_price("WAX/USDT"),
            "crypto_screener": data_manager.fetch_screener(),
            "orderbook_btc": data_manager.fetch_order_book("BTC/USDT"),
            "orderbook_sol": data_manager.fetch_order_book("SOL/USDT"),
            "funding_btc": data_manager.fetch_funding_rate("BTC/USDT"),
            "oi_btc": data_manager.fetch_open_interest("BTC/USDT"),
            "macro_btc": data_manager.fetch_macro_trend("BTC/USDT"),
            "macro_sol": data_manager.fetch_macro_trend("SOL/USDT"),
            "onchain_metrics": data_manager.fetch_onchain_heuristics("BTC/USDT"),
            "options_flow": data_manager.fetch_synthetic_options_flow("BTC/USDT")
        }
        
        # Inject Expanded Universe
        for sym in self.EXPANDED_UNIVERSE:
            clean_sym = sym.replace("/", "_").lower()
            tasks[f"crypto_{clean_sym}"] = data_manager.fetch_ohlcv(sym, timeframe=self.timeframe, limit=100)
            tasks[f"crypto_{clean_sym}_price"] = data_manager.fetch_price(sym)
        
        # Dynamically fetch prices for any open positions in autonomous bots
        for b in self.crypto_bots:
            if hasattr(b, "brain") and b.current_position:
                sym = b.current_position.get("symbol", b.current_position.get("asset", ""))
                if "crypto" in b.name.lower() or "MULTI" in b.symbol:
                    key = f"crypto_{sym.replace('/', '_').lower()}_price"
                    if key not in tasks:
                        tasks[key] = data_manager.fetch_price(sym)
                        
        keys = list(tasks.keys())
        results = await asyncio.gather(*[tasks[k] for k in keys], return_exceptions=True)
        
        raw_data = {}
        for k, res in zip(keys, results):
            if isinstance(res, Exception):
                self.log_system(f"Error fetching data source '{k}': {res}. Using fallback.", level="WARNING")
                # Fallbacks
                if k.startswith("stock_") or (k.startswith("crypto_") and not k.endswith("_price") and k not in ["crypto_screener"]):
                    symbol = k.split("_")[1].upper()
                    raw_data[k] = data_manager._generate_synthetic_ohlcv(symbol, limit=100)
                elif "price" in k:
                    raw_data[k] = 0.0
                elif k == "alcor_pools":
                    raw_data[k] = {
                        "wax_price_alcor": 0.065,
                        "pool_a_rate": 1.002,
                        "pool_b_rate": 0.998,
                        "pool_c_rate": 1.004,
                        "bsc_price": 0.0635
                    }

                elif k == "crypto_screener":
                    raw_data[k] = "Screener offline."
                elif k == "pump_coins":
                    raw_data[k] = []
            else:
                raw_data[k] = res
                
        # Inject the persistent ASI Cortex
        raw_data["dara_cortex"] = self.global_dara_cortex
        if self.global_dara_cortex.get("emergency_kill_switch") is True:
            raw_data["macro_freeze"] = {"freeze": True, "message": "ASI OVERSEER KILL SWITCH ACTIVATED (BLACK SWAN)"}
            self.log_system("🚨 ASI OVERSEER KILL SWITCH ACTIVATED. Market freeze forced. 🚨", level="ERROR")
                
        # Save latest market data for Telegram Bridge
        try:
            with open(config.DATA_DIR / "latest_market.json", "w") as f:
                json.dump({
                    "screener": raw_data.get("crypto_screener", "Offline"),
                    "btc_price": float(raw_data.get("crypto_btc_price", 0.0)),
                    "eth_price": float(raw_data.get("crypto_eth_price", 0.0)),
                    "sol_price": float(raw_data.get("crypto_sol_price", 0.0))
                }, f)
        except Exception as e:
            self.log_system(f"Failed to save latest market data: {e}", level="WARNING")
            
        # 1.5 Extract Bot States for the Hive Mind
        bot_states_list = []
        for b in self.all_bots:
            if b.name == "Dara": continue
            
            b_type = "Unknown"
            if hasattr(self, "meme_bots") and b in self.meme_bots: b_type = "Meme Launchpad Sniper"
            elif hasattr(self, "crypto_bots") and b in self.crypto_bots: b_type = "Crypto Futures"
            elif hasattr(self, "stock_bots") and b in self.stock_bots: b_type = "Stock Equities"
            
            # Only export states that might be adjustable by Dara
            state = {
                "name": b.name,
                "bot_type": b_type,
                "asset": b.symbol,
                "position": b.current_position,
                "usd_balance": b.usd_balance,
            }
            if hasattr(b, "highest_price"):
                state["highest_price"] = b.highest_price
            if hasattr(b, "partial_sold"):
                state["partial_sold"] = b.partial_sold
            bot_states_list.append(state)
        raw_data["bot_states"] = bot_states_list
        
        # Inject Intel & Macro status
        intel_file = config.DATA_DIR / "intel_feed.json"
        if intel_file.exists():
            try:
                with open(intel_file, "r") as f:
                    raw_data["intel"] = json.load(f)
            except: pass
                
        macro_file = config.DATA_DIR / "macro_status.json"
        if macro_file.exists():
            try:
                with open(macro_file, "r") as f:
                    raw_data["macro_freeze"] = json.load(f)
            except: pass
                
        # 2. Update Crypto Bots
        sol_price = raw_data.get("crypto_sol_usdt_price", 0.0)
        sol_ohlcv = raw_data.get("crypto_sol_usdt")
        if sol_price <= 0 and sol_ohlcv is not None and not sol_ohlcv.empty:
            sol_price = float(sol_ohlcv.iloc[-1]["close"])
            
        for bot in self.crypto_bots:
            try:
                symbol = bot.symbol
                clean_sym = symbol.replace("/", "_").lower()
                
                price = raw_data.get(f"crypto_{clean_sym}_price", 0.0)
                ohlcv = raw_data.get(f"crypto_{clean_sym}")
                
                if price <= 0 and ohlcv is not None and not ohlcv.empty:
                    price = float(ohlcv.iloc[-1]["close"])
                    
                # Skip if data is missing or invalid to avoid cross-asset price corruption
                if price <= 0 or ohlcv is None or ohlcv.empty:
                    continue
                    
                trade = await bot.update(price, ohlcv, raw_data)
                if trade:
                    self.handle_trade_event(trade, bot.symbol)
            except Exception as e:
                self.log_system(f"Error updating crypto bot {bot.name}: {e}\n{traceback.format_exc()}", level="ERROR")
                
        # 3. Update Stock Bots
        now_utc = datetime.datetime.utcnow()
        # EDT is UTC-4: 9:30 AM EDT = 13:30 UTC. 4:00 PM EDT = 20:00 UTC.
        is_market_open = now_utc.weekday() < 5 and (now_utc.hour > 13 or (now_utc.hour == 13 and now_utc.minute >= 30)) and now_utc.hour < 20
        
        if is_market_open:
            for bot in self.stock_bots:
                symbol = bot.symbol
                ohlcv = raw_data.get(f"stock_{symbol.lower()}")
                if ohlcv is not None and not ohlcv.empty:
                    price = float(ohlcv.iloc[-1]["close"])
                    try:
                        trade = await bot.update(price, ohlcv, raw_data)
                        if trade:
                            self.handle_trade_event(trade, symbol)
                    except Exception as e:
                        self.log_system(f"Error updating stock bot {bot.name}: {e}\n{traceback.format_exc()}", level="ERROR")
                else:
                    self.log_system(f"Stock data missing for {symbol}", level="WARNING")
                
        # 4. Update Memecoin Launchpad Sniper Bots (100% Real Live Data)
        pump_coins = raw_data.get("pump_coins", [])
        
        # Resolve live prices for currently held positions
        held_prices_tasks = {}
        for bot in self.meme_bots:
            if bot.mint:
                # Check if present in the latest 15 coins
                coin = next((c for c in pump_coins if c["mint"] == bot.mint), None)
                if coin:
                    if coin.get("complete"):
                        # If migrated, fetch real live price from DexScreener
                        held_prices_tasks[bot.mint] = data_manager.fetch_dex_price(bot.mint)
                    else:
                        # Otherwise calculate from bonding curve reserves
                        mcap = float(coin.get("usd_market_cap", 0.0))
                        price_val = mcap / 1000000000.0
                        async def _immediate(v=price_val): return v
                        held_prices_tasks[bot.mint] = _immediate()
                else:
                    # Fallback lookup on DexScreener (if fell off latest list)
                    held_prices_tasks[bot.mint] = data_manager.fetch_dex_price(bot.mint)

        # Run price queries concurrently
        if held_prices_tasks:
            mints = list(held_prices_tasks.keys())
            resolved_prices = await asyncio.gather(*[held_prices_tasks[m] for m in mints], return_exceptions=True)
            for m, p in zip(mints, resolved_prices):
                if isinstance(p, Exception) or p <= 0:
                    # Find the correct bot for this mint to avoid stale loop-variable bug
                    owner_bot = next((b for b in self.meme_bots if b.mint == m), None)
                    raw_data[f"held_price_{m}"] = (owner_bot.last_price if owner_bot else 0) or 0.000002
                else:
                    raw_data[f"held_price_{m}"] = p

        for bot in self.meme_bots:
            try:
                held_price = float(raw_data.get(f"held_price_{bot.mint}", 0.0))
                trade = await bot.update_sniper(pump_coins, held_price)
                if trade:
                    self.handle_trade_event(trade, bot.symbol)
            except Exception as e:
                self.log_system(f"Error updating meme sniper bot {bot.name}: {e}\n{traceback.format_exc()}", level="ERROR")
                
        # WAX Arbitrage Arena removed — bots traded on synthetically generated
        # random pool data (random.uniform), not real on-chain prices. Removed
        # to prevent fake trades from polluting Dara's teacher-trade context.
                
        # 6. Update Autonomous Bots
        for bot in self.auto_bots:
            try:
                trade = await bot.update(raw_data)
                if trade:
                    self.handle_trade_event(trade, bot.symbol)
            except Exception as e:
                self.log_system(f"Error updating autonomous bot {bot.name}: {e}\n{traceback.format_exc()}", level="ERROR")
                
        # Persist Dara's Cortex updates
        if "dara_cortex" in raw_data:
            self.global_dara_cortex = raw_data["dara_cortex"]
                
        # 7. Save Dashboard Metrics
        self.update_dashboard_multi(raw_data)
        
        # 8. Save persistent DB states
        self.save_bot_states()

    async def run_live_loop(self, tick_seconds: int = 15):
        """Starts the persistent bot execution loop."""
        self.log_system(f"🚀 Starting 12-Bot Multi-Arena Engine...")
        self.log_system(f"Mode: {'Dry-Run (Paper)' if config.IS_DRY_RUN else 'LIVE trading!'}")
        self.log_system(f"Starting capital: $100.00 per bot ($1200.00 total across 12 bots)")
        
        # Start intelligence background loops
        asyncio.create_task(intel_bus.start())
        asyncio.create_task(event_sentinel.start())
        
        # Start WebSocket streaming for real-time memecoin launch detection
        asyncio.create_task(data_manager.start_pump_websocket())
        
        if config.has_telegram_config():
            notifier.send_message(
                f"🚀 *Antigravity Engine Started* \u2014 Use /status to check portfolio, /trades for recent trades."
            )
            
        last_day = datetime.datetime.now().day
            
        while True:
            try:
                await self.run_tick()
                
                # ---------------- INACTIVITY WATCHDOG ----------------
                now = datetime.datetime.now()
                if not hasattr(self, "last_watchdog_check"):
                    self.last_watchdog_check = now
                    self.watchdog_cache = {}
                
                # Check every hour (3600 seconds)
                if (now - self.last_watchdog_check).total_seconds() > 3600:
                    self.last_watchdog_check = now
                    if not hasattr(self, "start_time"):
                        self.start_time = now
                        
                    for bot in self.all_bots:
                        last_trade_time = None
                        if bot.trades:
                            try:
                                last_trade_time = datetime.datetime.strptime(bot.trades[-1]["timestamp"], "%Y-%m-%d %H:%M:%S")
                            except:
                                pass
                                
                        hours_inactive = 0
                        if last_trade_time:
                            hours_inactive = (now - last_trade_time).total_seconds() / 3600.0
                        else:
                            hours_inactive = (now - self.start_time).total_seconds() / 3600.0
                            
                        if hours_inactive >= 48.0:
                            last_alert = self.watchdog_cache.get(bot.name)
                            if not last_alert or (now - last_alert).total_seconds() > 86400: # Max 1 alert per 24h
                                msg = f"[WARNING] 🕒 Bot {bot.name} has not executed a trade in {int(hours_inactive)} hours."
                                self.log_system(msg, level="WARNING")
                                if config.has_telegram_config():
                                    try:
                                        notifier.send_message(f"⚠️ *Inactivity Warning*\nBot *{bot.name}* has not executed any trades in {int(hours_inactive)} hours.")
                                    except:
                                        pass
                                self.watchdog_cache[bot.name] = now
                
                # Check for daily ledger rollover
                current_day = datetime.datetime.now().day
                if current_day != last_day:
                    last_day = current_day
                    self._record_daily_ledger()
                    
            except asyncio.CancelledError:
                self.log_system("Arena engine execution loop cancelled.")
                break
            except Exception as e:
                err_msg = f"Error in execution loop tick: {e}"
                self.log_system(err_msg, level="CRITICAL")
                
                if config.has_telegram_config():
                    try:
                        notifier.send_message(f"🚨 *CRITICAL ENGINE CRASH*\n\n`{err_msg}`\n\nThe engine loop crashed. Attempting to recover...")
                    except:
                        pass
                
                # Failsafe flush of logs to dashboard so the UI shows the CRITICAL error instantly
                try:
                    if config.DASHBOARD_DATA_FILE.exists():
                        with open(config.DASHBOARD_DATA_FILE, "r") as f:
                            dash_data = json.load(f)
                        dash_data["system_logs"] = database.get_recent_logs(40)
                        dash_data["timestamp"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        with open(config.DASHBOARD_DATA_FILE, "w") as f:
                            json.dump(dash_data, f, indent=4)
                except Exception as flush_err:
                    print(f"Failed to flush crash log to dashboard: {flush_err}")
                
            await asyncio.sleep(tick_seconds)

    def _record_daily_ledger(self):
        """Records the total realized PnL at the end of the day."""
        ledger_file = config.DATA_DIR / "daily_ledger.json"
        ledger = []
        if ledger_file.exists():
            with open(ledger_file, "r") as f:
                ledger = json.load(f)
                
        # Calculate total realized PnL across all bots
        total_pnl = 0.0
        for bot in self.all_bots:
            total_pnl += (bot.usd_balance - bot.initial_capital)
            
        entry = {
            "date": datetime.datetime.now().strftime("%Y-%m-%d"),
            "realized_pnl": total_pnl
        }
        ledger.append(entry)
        
        with open(ledger_file, "w") as f:
            json.dump(ledger[-30:], f, indent=4) # Keep last 30 days
        self.log_system(f"Recorded Daily Ledger: ${total_pnl:.2f}")

    def run_backtest_multi(self, days: int = 30):
        """Simulates trading over historical data to compare strategies."""
        self.log_system(f"📊 Running multi-arena backtest simulation over the last {days} days...")
        self.backtest_trades = []
        
        limit = days * 24
        
        self.log_system("Generating backtest candle streams...")
        sol_ohlcv = data_manager._generate_synthetic_ohlcv("SOL/USDT", limit=limit, base_price=65.0)
        gld_ohlcv = data_manager._generate_synthetic_ohlcv("GLD", limit=limit, base_price=230.0)
        spy_ohlcv = data_manager._generate_synthetic_ohlcv("SPY", limit=limit, base_price=520.0)
        aapl_ohlcv = data_manager._generate_synthetic_ohlcv("AAPL", limit=limit, base_price=180.0)
        
        # Simulate simulated pump.fun listings for backtesting
        backtest_coins = []
        for idx in range(15):
            backtest_coins.append({
                "mint": f"mock_mint_address_hash_{idx}pump",
                "name": f"Mock Launchpad Coin {idx}",
                "symbol": f"MOCK{idx}",
                "complete": False,
                "virtual_sol_reserves": 30000000000,
                "virtual_token_reserves": 1000000000000000,
                "real_token_reserves": 1000000000000000,
                "created_timestamp": int(time.time() * 1000) - (idx * 60000),
                "usd_market_cap": 5000.0
            })

        for i in range(50, limit):
            # Update Crypto bots
            sol_price = float(sol_ohlcv.iloc[i-1]["close"])
            
            # Determine macro trend using Sol as proxy during backtest
            ema_val = sol_ohlcv.iloc[:i]["close"].ewm(span=20, adjust=False).mean().iloc[-1]
            mock_trend = "BULLISH" if sol_price > ema_val else "BEARISH"
            
            mock_raw_data = {
                "macro_btc": f"{mock_trend} (Backtest Proxy)",
                "crypto_screener": f"Top Trending Assets: SOL/USDT at ${sol_price:.2f} (Vol: 1000000 USDT)",
                "crypto_sol_usdt_price": sol_price,
                "crypto_sol_usdt": sol_ohlcv.iloc[:i],
                "macro_freeze": {"freeze": False}
            }
            
            for bot in self.crypto_bots:
                symbol = bot.symbol
                clean_sym = symbol.replace("/", "_").lower()
                
                # In backtests, resolve target asset data, falling back to SOL/USDT
                price = mock_raw_data.get(f"crypto_{clean_sym}_price", sol_price)
                ohlcv = mock_raw_data.get(f"crypto_{clean_sym}", sol_ohlcv.iloc[:i])
                
                trade = bot.update(price, ohlcv, mock_raw_data)
                if trade: self.backtest_trades.append(trade)
                
            # Update Stock bots
            for bot in self.stock_bots:
                symbol = bot.symbol
                df = gld_ohlcv if symbol == "GLD" else (spy_ohlcv if symbol == "SPY" else aapl_ohlcv)
                price = float(df.iloc[i-1]["close"])
                trade = bot.update(price, df.iloc[:i], mock_raw_data)
                if trade: self.backtest_trades.append(trade)
                
            # Update Meme Launchpad bots
            # Simulate slight progression of bonding curve
            for coin in backtest_coins:
                if not coin["complete"]:
                    coin["virtual_sol_reserves"] += 200000000 # add 0.2 SOL reserves
                    coin["usd_market_cap"] += 15.0
                    sol = coin["virtual_sol_reserves"] / 1e9
                    if sol >= 85.0:
                        coin["complete"] = True
            
            # Feed current price of held token
            for bot in self.meme_bots:
                held_price = 0.0
                if bot.mint:
                    coin = next((c for c in backtest_coins if c["mint"] == bot.mint), None)
                    if coin:
                        held_price = float(coin["usd_market_cap"]) / 1000000000.0
                trade = bot.update_sniper(backtest_coins, held_price)
                if trade: self.backtest_trades.append(trade)
                
            # Update Arb bots
            gap_shift = (i % 60 - 30) / 1000.0
            pools = {
                "wax_price_alcor": 0.065 + (i % 100 - 50) / 5000.0,
                "pool_a_rate": 1.005 + gap_shift,
                "pool_b_rate": 0.998,
                "pool_c_rate": 1.004,
                "bsc_price": 0.0638
            }
            wax_price = pools["wax_price_alcor"]
            cex_price = wax_price * (1.015 if i % 10 > 7 else 0.995)
            market_data_arb = {
                "cex_price": cex_price,
                "pool_a_rate": pools["pool_a_rate"],
                "pool_b_rate": pools["pool_b_rate"],
                "pool_c_rate": pools["pool_c_rate"],
                "bsc_price": pools["bsc_price"]
            }
            for bot in getattr(self, 'arb_bots', []):
                trade = bot.update(wax_price, market_data_arb)
                if trade: self.backtest_trades.append(trade)
                
        # Format final dashboard state
        final_fetched = {
            "crypto_sol_usdt": sol_ohlcv,
            "crypto_sol_usdt_price": float(sol_ohlcv.iloc[-1]["close"]),
            "stock_gld": gld_ohlcv,
            "stock_spy": spy_ohlcv,
            "stock_aapl": aapl_ohlcv,
            "pump_coins": backtest_coins,
            "alcor_pools": {
                "wax_price_alcor": 0.065,
                "pool_a_rate": 1.002,
                "pool_b_rate": 0.998,
                "pool_c_rate": 1.004,
                "bsc_price": 0.0635
            },
            "wax_cex_price": 0.066
        }
        self.update_dashboard_multi(final_fetched)
        # Log trades to DB instead of missing save_trade_logs()
        try:
            for t in getattr(self, 'backtest_trades', []):
                database.insert_trade(t)
        except: pass
        
        print("\nBacktest Simulation Complete!")
        print("====================================================================")
        for bot in self.all_bots:
            price = self.get_bot_current_price(bot, final_fetched)
            m = bot.get_metrics(price)
            print(f"Bot: {m['name']} ({m['risk_profile']}) | Symbol: {m['symbol']}")
            print(f"  Final Equity: ${m['total_equity']:.2f}")
            print(f"  Net Return  : {m['total_return_pct']:.2f}%")
            print(f"  Trades Count: {m['total_trades']}")
            print(f"  Win Rate    : {m['win_rate']:.1f}%")
            print("--------------------------------------------------------------------")
        print("====================================================================")

async def test_credentials():
    print("=================== Connection Verification ===================")
    print(f"Exchange configured: {config.EXCHANGE_ID}")
    print(f"Dry-run mode: {config.IS_DRY_RUN}")
    
    try:
        print("1. Fetching public price ticket from Kraken...")
        price = await data_manager.fetch_price("BTC/USDT")
        if price > 0:
            print(f"   Success! Current BTC/USDT price: ${price:.2f}")
        else:
            print("   Warning: Fetched price was 0 or negative.")
    except Exception as e:
        print(f"   Failed to fetch ticker: {e}")
        
    print("\n2. Checking Telegram credentials...")
    if config.has_telegram_config():
        print(f"   Telegram config is present.")
        print("   Sending ping message to phone...")
        success = notifier.send_message("🏓 *Trading Arena Ping* - 12-Bot Engine verified successfully!")
        if success:
            print("   Success! Telegram alert delivered.")
        else:
            print("   Failed: Telegram message not sent. Check API credentials.")
    else:
        print("   Telegram notifier is offline. Alerts will only log to console.")
    print("==============================================================")

async def main():
    parser = argparse.ArgumentParser(description="Multi-Arena 12-Bot Trading System")
    parser.add_argument("--backtest", action="store_true", help="Run backtest on historical data")
    parser.add_argument("--days", type=int, default=30, help="Number of days to backtest")
    parser.add_argument("--test", action="store_true", help="Run connection and credential tests")
    parser.add_argument("--interval", type=int, default=30, help="Update interval in seconds")
    
    args = parser.parse_args()
    
    if args.test:
        try:
            await test_credentials()
        finally:
            await data_manager.close()
    elif args.backtest:
        arena = TradingArena()
        arena.run_backtest_multi(days=args.days)
    else:
        arena = TradingArena()
        try:
            await arena.run_live_loop(tick_seconds=args.interval)
        finally:
            await data_manager.close()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Arena stopped by user.")
