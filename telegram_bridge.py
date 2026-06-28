import os
import sys
import time
import json
import subprocess
import requests
import config

class TelegramBridge:
    def __init__(self):
        self.token = config.TELEGRAM_BOT_TOKEN
        self.chat_id = config.TELEGRAM_CHAT_ID
        self.api_url = f"https://api.telegram.org/bot{self.token}"
        self.offset = 0
        
        # Verify configurations
        if not config.has_telegram_config():
            print("[TelegramBridge - ERROR] Telegram credentials are not set in .env. Exiting.")
            sys.exit(1)
            
        self.thread_map_file = config.DATA_DIR / "thread_routing.json"
        self._load_thread_map()
        
        # Per-bot dedicated channel IDs (send proactive messages to each bot's own channel)
        self.bot_channels = {
            "Alice": config.ALICE_CHAT_ID or None,
            "Bob": config.BOB_CHAT_ID or None,
            "Charlie": config.CHARLIE_CHAT_ID or None,
        }
        print(f"[TelegramBridge] Initialized. Allowed IDs: {config.ALLOWED_CHAT_IDS}")
        bot_ch_info = {k: v for k, v in self.bot_channels.items() if v}
        if bot_ch_info:
            print(f"[TelegramBridge] Bot-specific channels: {bot_ch_info}")

    def _load_thread_map(self):
        self.thread_map = {}
        if self.thread_map_file.exists():
            try:
                with open(self.thread_map_file, "r") as f:
                    self.thread_map = json.load(f)
            except: pass

    def _save_thread_map(self):
        with open(self.thread_map_file, "w") as f:
            json.dump(self.thread_map, f)

    def send_telegram_msg(self, text: str, thread_id: int = None):
        """Sends a message back to the user's Telegram chat."""
        url = f"{self.api_url}/sendMessage"
        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": "Markdown"
        }
        if thread_id:
            payload["message_thread_id"] = thread_id
            
        try:
            requests.post(url, json=payload, timeout=10)
        except Exception as e:
            print(f"[TelegramBridge - ERROR] Failed to send message: {e}")

    def get_portfolio_status(self, persona=None) -> str:
        """Reads dashboard data and returns a formatted status string."""
        if not config.DASHBOARD_DATA_FILE.exists():
            return "📭 No active portfolio data found. Make sure the trading loop is running."
            
        try:
            with open(config.DASHBOARD_DATA_FILE, "r") as f:
                data = json.load(f)
                
            msg = (
                f"📊 *Antigravity 12-Bot Portfolio Status*\n"
                f"🕒 *Time*: `{data['timestamp']}`\n"
                f"💰 *Total Net Account Equity*: *${data['total_balance_now']:.2f}*\n"
                f"📈 *Combined Return*: {data['combined_return_pct']:.2f}%\n\n"
            )
            
            for arena_key, arena in data.get("arenas", {}).items():
                if persona == "Dara" and "Crypto" not in arena['name']:
                    continue
                    
                price = arena.get('current_price', 0)
                price_str = f" (Price: ${price:.4f})" if price > 0 else ""
                msg += f"⚔️ *{arena['name']}*{price_str}:\n"
                for bot in arena.get("bots", []):
                    if persona == "Dara" and bot.get("name") != "Autonomous-Crypto":
                        continue
                        
                    pos_str = "None"
                    if bot.get("open_position"):
                        is_meme = "Meme" in bot.get("name", "")
                        sym = bot.get("symbol", "")
                        decimals = 6 if is_meme or "PEPE" in sym or "Launchpad" in sym else 4 if sym.startswith("WAX") else 2
                        entry_val = bot['open_position'].get('entry_price', 0)
                        pos_str = f"Long @ ${entry_val:.{decimals}f}"
                        if is_meme and bot.get("mint_address"):
                            short_mint = bot["mint_address"][:6] + "..." + bot["mint_address"][-4:]
                            progress = bot.get("bonding_curve_progress", 0.0)
                            pos_str += f" ({short_mint}, Curve: {progress:.1f}%)"
                    roi = bot.get('total_return_pct', bot.get('pnl_pct', 0.0))
                    msg += (
                        f"  • *{bot.get('name', '?')}*: `${bot.get('total_equity', 0):.2f}` | "
                        f"ROI: `{roi:.2f}%` | Position: `{pos_str}`\n"
                    )
                msg += "\n"
            return msg
        except Exception as e:
            return f"❌ Failed to parse status: {e}"

    def get_recent_trades(self) -> str:
        """Returns the last 5 executed trades."""
        try:
            import database
            trades = database.get_recent_trades(limit=5)
            
            if not trades:
                return "📭 Trade ledger is currently empty."
                
                
            msg = "🕒 *Recent Trades Log (Last 5)*:\n\n"
            for t in trades[-5:]:
                emoji = "🟢" if t["side"] in ("BUY", "ARB") else "🔴"
                symbol = t.get("symbol", "")
                is_meme = "Meme" in t["bot_name"]
                decimals = 6 if is_meme or "PEPE" in symbol or "Launchpad" in symbol else 4 if symbol.startswith("WAX") else 2
                
                chart_url = ""
                if "mint" in t and t["mint"]:
                    chart_url = f"https://dexscreener.com/solana/{t['mint']}"
                elif "WAX" in symbol:
                    chart_url = "https://wax.alcor.exchange/swap?output=USDT-ether.eos&input=WAX-eosio.token"
                elif "USDT" in symbol:
                    clean_sym = symbol.replace("/", "_")
                    chart_url = f"https://www.binance.com/en/trade/{clean_sym}"
                else:
                    chart_url = f"https://finance.yahoo.com/quote/{symbol}"

                msg += (
                    f"{emoji} *{t['bot_name']}* {t['side']} *{t['amount']:.4f}* unit(s) "
                    f"at *${t['price']:.{decimals}f}* (Value: ${t['total_usd']:.2f}) - `{t['timestamp']}`\n"
                    f"📈 [View Live Chart]({chart_url})\n\n"
                )
            return msg
        except Exception as e:
            return f"❌ Failed to read trade logs: {e}"

    def get_bot_thinking(self) -> str:
        """Returns the current indicator thinking values."""
        if not config.DASHBOARD_DATA_FILE.exists():
            return "📭 No bot stats found."
            
        try:
            with open(config.DASHBOARD_DATA_FILE, "r") as f:
                data = json.load(f)
                
            msg = "🧠 *Active Bot Indicator Thinking*:\n\n"
            for arena_key, arena in data.get("arenas", {}).items():
                msg += f"⚔️ *{arena['name']}*:\n"
                for bot in arena.get("bots", []):
                    mint_str = ""
                    if "Meme" in bot["name"] and bot.get("mint_address"):
                        short_mint = bot["mint_address"][:6] + "..." + bot["mint_address"][-4:]
                        mint_str = f" ({short_mint})"
                    msg += f"  • *{bot['name']}*{mint_str}: `{bot.get('thinking', 'Analyzing...')}`\n"
                msg += "\n"
            return msg
        except Exception as e:
            return f"❌ Failed to parse bot stats: {e}"

    def run_remote_backtest(self, days: int = 14) -> str:
        """Executes a backtest script in a subprocess and returns output."""
        self.send_telegram_msg(f"⚙️ Running a {days}-day historical backtest on all Arenas. Please wait...")
        try:
            # Run arena_runner.py with backtest args in the virtual environment
            py_executable = sys.executable
            cmd = [py_executable, "arena_runner.py", "--backtest", "--days", str(days)]
            
            # Execute and capture stdout
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60, encoding='utf-8')
            
            # Clean and extract summary block
            lines = result.stdout.split("\n")
            summary_index = -1
            for idx, line in enumerate(lines):
                if "Backtest Complete!" in line:
                    summary_index = idx
                    break
                    
            if summary_index != -1:
                summary_text = "\n".join(lines[summary_index:])
                return f"📊 *Backtest Simulation Results*:\n```\n{summary_text}\n```"
            return f"⚠️ Backtest complete, but failed to extract summary.\nStdout:\n```\n{result.stdout[-400:]}\n```"
        except subprocess.TimeoutExpired:
            return "❌ Backtest timed out (limit: 60s)."
        except Exception as e:
            return f"❌ Failed to execute backtest: {e}"

    def query_ai_agent(self, user_prompt: str, persona: str = "System") -> str:
        """Queries Gemini/OpenRouter/OpenAI API with bot context to reply to user."""
        from ai_brain import AIBrain
        brain = AIBrain("Dara", "Master ASI")
        reply = brain.generate_chat_reply(user_prompt, platform="Telegram", persona=persona)
        return reply


    def process_message(self, message: dict):
        """Processes a single incoming message from the verified chat ID."""
        text = message.get("text", "").strip()
        if not text:
            return
            
        thread_id = message.get("message_thread_id")
        print(f"[TelegramBridge] Received message: {text} in thread: {thread_id}")
        
        # Command Routing
        if text.startswith("/"):
            parts = text.split(" ")
            cmd = parts[0].lower()
            
            if cmd == "/bind":
                if len(parts) > 1 and thread_id:
                    persona = parts[1].lower()
                    if persona in ["alice", "bob", "charlie", "dara"]:
                        self.thread_map[str(thread_id)] = persona.capitalize()
                        self._save_thread_map()
                        self.send_telegram_msg(f"✅ This topic is now bound to **{persona.capitalize()}**.", thread_id)
                        return
                self.send_telegram_msg("Usage in a Topic: `/bind dara` (or alice/bob/charlie).", thread_id)
                return
            
            elif cmd in ["/alice", "/bob", "/charlie", "/dara"]:
                persona = cmd[1:].capitalize()
                prompt = text.replace(cmd, "").strip()
                if prompt:
                    import database_core
                    database_core.add_conversation("User", prompt, platform="Telegram")
                    reply = self.query_ai_agent(prompt, persona)
                    database_core.add_conversation(persona, reply, platform="Telegram")
                    
                    import re
                    directive_match = re.search(r'\[DIRECTIVE\](.*?)\[/DIRECTIVE\]', reply, re.DOTALL)
                    if directive_match:
                        database_core.add_memory("DIRECTIVE", directive_match.group(1).strip(), "USER")
                        
                    self.send_telegram_msg(reply, thread_id)
                else:
                    self.send_telegram_msg(f"Hello! I am {persona}. What's up?", thread_id)
                return
            
            elif cmd == "/start" or cmd == "/help":
                help_text = (
                    "🚀 *Antigravity Trading Arena - Command Guide*\n\n"
                    "📊 *Portfolio Commands*\n"
                    "🔹 `/status` - Current portfolio values & positions\n"
                    "🔹 `/trades` - Last 5 executed trades with chart links\n"
                    "🔹 `/thinking` - Live technical indicator data\n"
                    "🔹 `/backtest <days>` - Run simulation (e.g. `/backtest 14`)\n\n"
                    "🤖 *Chat with Autonomous Bots*\n"
                    "🔹 `/dara <msg>` - Chat with Dara (Master ASI & Personal Trader)\n"
                    "🔹 `/alice <msg>` - Chat with Alice (Conservative Advisor)\n"
                    "🔹 `/bob <msg>` - Chat with Bob (Moderate Advisor)\n"
                    "🔹 `/charlie <msg>` - Chat with Charlie (Degen Advisor)\n"
                    "🔹 `dara: <msg>` - Alternative syntax (no slash needed)\n"
                    "🔹 `charlie: wen moon?` - Example degen chat\n\n"
                    "💬 *Plain text* = Chat with System Manager\n\n"
                    "🔹 `/help` - Show this guide"
                )
                self.send_telegram_msg(help_text, thread_id)
                
            elif cmd == "/status":
                self.send_telegram_msg(self.get_portfolio_status(), thread_id)
                
            elif cmd == "/trades":
                self.send_telegram_msg(self.get_recent_trades(), thread_id)
                
            elif cmd == "/thinking":
                self.send_telegram_msg(self.get_bot_thinking(), thread_id)
                
            elif cmd == "/backtest":
                days = 14
                if len(parts) > 1 and parts[1].isdigit():
                    days = int(parts[1])
                result_msg = self.run_remote_backtest(days)
                self.send_telegram_msg(result_msg, thread_id)
                
            else:
                self.send_telegram_msg("⚠️ Unknown command. Type /help to see available commands.", thread_id)
        
        else:
            # Natural language processing
            persona = "Dara" # Dara is the default conversational AI
            
            # Support "alice: <msg>" syntax as alternative to /alice <msg>
            lower = text.lower()
            for name in ["alice", "bob", "charlie"]:
                if lower.startswith(f"{name}:") or lower.startswith(f"@{name} ") or lower.startswith(f"{name} "):
                    persona = name.capitalize()
                    text = text.split(":", 1)[-1].strip() if ":" in text else text.split(" ", 1)[-1].strip()
                    break
            
            # Check thread binding (for Supergroups with Topics enabled)
            if persona == "Dara" and thread_id and str(thread_id) in self.thread_map:
                persona = self.thread_map[str(thread_id)]
                
            # --- TELEGRAM HIVE MIND LOGGING ---
            try:
                import database_core
                database_core.add_conversation(f"User -> {persona}", text)
            except Exception as e:
                print(f"[TelegramBridge] Failed to save social context: {e}")
                
            self.send_telegram_msg(f"🤔 *{persona}* is typing...", thread_id)
            ai_reply = self.query_ai_agent(text, persona)
            self.send_telegram_msg(ai_reply, thread_id)

    def start_polling_loop(self):
        """Starts the persistent long-polling loop for Telegram updates."""
        print("[TelegramBridge] Long-polling loop started...")
        
        while True:
            try:
                url = f"{self.api_url}/getUpdates?offset={self.offset}&timeout=30"
                res = requests.get(url, timeout=40)
                if res.status_code != 200:
                    time.sleep(5)
                    continue
                    
                data = res.json()
                if not data.get("ok"):
                    time.sleep(5)
                    continue
                    
                for update in data.get("result", []):
                    update_id = update["update_id"]
                    self.offset = update_id + 1
                    
                    message = update.get("message")
                    if not message:
                        continue
                        
                    # Security Check: Allow all configured Chat IDs (owner + friends)
                    sender_chat_id = str(message["chat"]["id"])
                    if sender_chat_id not in [str(cid) for cid in config.ALLOWED_CHAT_IDS]:
                        print(f"[TelegramBridge - Security] Blocked message from unverified Chat ID: {sender_chat_id}")
                        continue
                        
                    self.process_message(message)
                    
            except Exception as e:
                print(f"[TelegramBridge - Loop Warning] Exception occurred: {e}")
                time.sleep(5)

    def start_autonomous_social_loop(self):
        """Background thread that occasionally lets bots speak spontaneously."""
        import random
        print("[TelegramBridge] Autonomous Social Loop started...")
        while True:
            time.sleep(180) # Every 3 minutes
            try:
                context_file = config.DATA_DIR / "social_context.json"
                if not context_file.exists():
                    continue
                with open(context_file, "r") as f:
                    history = json.load(f)
                
                if not history:
                    continue
                    
                last_msg = history[-1]
                
                import datetime
                last_time = datetime.datetime.fromisoformat(last_msg["timestamp"])
                if (datetime.datetime.now() - last_time).total_seconds() > 300:
                    continue
                    
                # 30% chance to interject
                if random.random() > 0.3:
                    continue
                    
                persona = random.choice(["Alice", "Bob", "Charlie"])
                if last_msg["sender"] == persona:
                    continue
                    
                self.send_telegram_msg(f"💬 *{persona}* is typing...") 
                
                prompt = f"Here is the latest message in the chat: '{last_msg['sender']} said: {last_msg['message']}'. If you want to reply or add a short thought, what do you say? You MUST form an original thought and NEVER repeat exactly what someone else said. If you have nothing new or useful to add, or if you are unsure, reply EXACTLY with 'SILENCE'."
                reply = self.query_ai_agent(prompt, persona)
                
                if reply and reply.strip() and "SILENCE" not in reply:
                    self.send_telegram_msg(reply)
                    history.append({
                        "timestamp": datetime.datetime.now().isoformat(),
                        "sender": persona,
                        "target": "Group",
                        "message": reply
                    })
                    with open(context_file, "w") as f:
                        json.dump(history[-10:], f, indent=4)
            except Exception as e:
                print(f"[TelegramBridge] Social loop error: {e}")

if __name__ == "__main__":
    import threading
    bridge = TelegramBridge()
    # threading.Thread(target=bridge.start_autonomous_social_loop, daemon=True).start()
    bridge.start_polling_loop()
