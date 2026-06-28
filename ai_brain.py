import os
import json
import time
import requests
import config
import database
import database_core
from notifier import notifier

# Rate limiting: one LLM call per bot per N minutes to preserve free quota
LLM_COOLDOWN_MINUTES = 1  # Reduced to 1 min since Ollama is local and free
GEMINI_MODEL = "gemini-2.0-flash-lite"  # Higher free tier quota than flash
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1/models"

def _query_ollama(prompt: str) -> str:
    """Query local Ollama instance. Returns empty string if unavailable."""
    try:
        url = f"{config.OLLAMA_BASE_URL}/api/generate"
        payload = {
            "model": config.OLLAMA_MODEL,
            "prompt": prompt,
            "stream": False
        }
        res = requests.post(url, json=payload, timeout=30)
        if res.status_code == 200:
            data = res.json()
            return data.get("response", "")
    except requests.exceptions.ConnectionError:
        pass  # Ollama not running
    except Exception as e:
        print(f"[AIBrain] Ollama error: {e}")
    return ""

class AIBrain:
    def __init__(self, bot_name: str, personality: str):
        self.bot_name = bot_name
        self.personality = personality
        self.memory_file = config.DATA_DIR / f"memory_{bot_name.lower()}.json"
        self._load_memory()
        self._last_llm_call = 0.0  # Timestamp of last successful LLM call
        
    def _load_memory(self):
        if self.memory_file.exists():
            with open(self.memory_file, 'r') as f:
                self.memory = json.load(f)
        else:
            self.memory = {"lessons": [], "blacklisted_assets": [], "success_patterns": [], "bailouts": 0, "journal": []}
            
    def _save_memory(self):
        with open(self.memory_file, 'w') as f:
            json.dump(self.memory, f, indent=4)

    def run_midnight_consolidation(self):
        """Compresses short-term lessons into a long-term trading manifesto and generates an asset blacklist."""
        
        # 1. Fetch losing trades
        losing_assets = []
        try:
            import sqlite3
            import pandas as pd
            import config
            conn = sqlite3.connect(config.DATABASE_FILE)
            df = pd.read_sql("SELECT symbol, realized_pnl FROM trades WHERE timestamp >= datetime('now', '-1 day')", conn)
            losing_trades = df[df['realized_pnl'] < 0]
            if not losing_trades.empty:
                loss_streaks = losing_trades.groupby('symbol').size()
                chronic_losers = loss_streaks[loss_streaks >= 2].index.tolist()
                if chronic_losers:
                    losing_assets = chronic_losers
            conn.close()
        except Exception as e:
            print(f"[AIBrain] Failed to fetch autopsy data: {e}")

        if not self.memory.get("lessons") and not losing_assets:
            return

        sys_prompt = f"""You are {self.bot_name}.
You are entering REM Sleep to consolidate your trading memories into a permanent Trading Manifesto.
Here are all your short-term lessons:
{json.dumps(self.memory.get('lessons', []))}

Chronic losing assets today: {losing_assets}

Summarize these lessons into a concise, 3-bullet-point 'trading_manifesto' representing your core learned rules.
Additionally, if any assets are chronic losers, add them to 'assets_to_blacklist' so the execution fleet avoids them tomorrow.
"""
        schema_str = "{\"trading_manifesto\": str, \"assets_to_blacklist\": list of str}"
        fallback = {"trading_manifesto": "Keep fighting.", "assets_to_blacklist": []}
        
        reply = self._query_llm_structured(sys_prompt, schema_str, fallback)
        
        if reply and "trading_manifesto" in reply:
            self.memory["trading_manifesto"] = reply["trading_manifesto"]
            self.memory["lessons"] = [] # Clear short-term memory to save tokens
            self._save_memory()
            
            bl_assets = reply.get("assets_to_blacklist", [])
            if bl_assets:
                try:
                    conn = sqlite3.connect(config.DATABASE_FILE)
                    c = conn.cursor()
                    for ticker in bl_assets:
                        c.execute("INSERT OR IGNORE INTO dara_blacklist (ticker, reason) VALUES (?, ?)", (ticker, "Episodic AI Autopsy"))
                    conn.commit()
                    conn.close()
                    print(f"[Dara] Added assets to blacklist: {bl_assets}")
                except Exception as e:
                    print(f"[Dara] Error saving blacklist: {e}")
            
    def record_bailout(self):
        self.memory["bailouts"] = self.memory.get("bailouts", 0) + 1
        self._save_memory()

    def add_journal_entry(self, asset: str, action: str, pnl_pct: float, reasoning: str):
        """Generates a lesson from a completed trade and saves it to Episodic Memory."""
        if "journal" not in self.memory:
            self.memory["journal"] = []
            
        outcome = "WON" if pnl_pct > 0 else "LOST"
        prompt = f"""You are {self.bot_name}. You just closed a {action} trade on {asset} and {outcome} {pnl_pct:.2f}%.
Your reasoning for entering the trade was: "{reasoning}"

You are a highly reflective, eager-to-learn quantitative trader. Run a brutal, deeply introspective autopsy on WHY this trade {outcome}.
Specifically address:
1. What technical data, news, or orderbook flow did I miss or misinterpret?
2. Did I exit too early or too late? Was my leverage ({action}) mathematically flawed?
3. What indicators am I lacking? If I don't have them, what EXACT request must I make to my creator (@jordanbonnici) to get them built?

Synthesize your analysis into a single, highly dense, 2-3 sentence technical lesson. Do not be generic. Be brutally specific.
Reply ONLY with the lesson."""
        
        lesson = self._query_llm(prompt, task_type="research")
        if not lesson:
            lesson = f"I {outcome} {pnl_pct:.2f}% on {asset} ({action})."
            
        database_core.add_memory(
            topic=asset, 
            content=lesson.replace('"', '').strip(), 
            source="TRADE_JOURNAL"
        )

    def _is_on_cooldown(self) -> bool:
        elapsed = time.time() - self._last_llm_call
        return elapsed < (LLM_COOLDOWN_MINUTES * 60)

    def _track_api_cost(self, usage: dict):
        """Calculates cost from token usage and alerts every $1 spent."""
        try:
            in_tokens = usage.get("prompt_tokens", 0)
            out_tokens = usage.get("completion_tokens", 0)
            
            # DeepSeek Pricing: $0.14/M input, $0.28/M output
            cost = (in_tokens * 0.00000014) + (out_tokens * 0.00000028)
            
            cost_file = config.DATA_DIR / "api_cost.json"
            
            total_spent = 0.0
            last_alerted = 0.0
            
            if cost_file.exists():
                with open(cost_file, 'r') as f:
                    data = json.load(f)
                    total_spent = data.get("total_spent", 0.0)
                    last_alerted = data.get("last_alerted", 0.0)
                    
            total_spent += cost
            
            # If we crossed another $1.00 threshold
            if total_spent - last_alerted >= 1.0:
                msg = f"💸 *API Cost Alert*\nDara has consumed another $1.00 in API credits.\nTotal spent: ${total_spent:.2f}"
                notifier.send_message(msg)
                last_alerted = float(int(total_spent)) # Round down to nearest dollar
                
            with open(cost_file, 'w') as f:
                json.dump({"total_spent": total_spent, "last_alerted": last_alerted}, f)
                
        except Exception as e:
            print(f"[AIBrain] Cost tracking error: {e}")

    def _post_thought_to_discord(self, thought: str):
        """Silently streams a research thought to the Discord #dara-thoughts webhook."""
        try:
            webhook_path = config.DATA_DIR / "webhook_thoughts.json"
            if not webhook_path.exists():
                return
            with open(webhook_path, 'r') as f:
                url = json.load(f).get("url")
            if not url:
                return
                
            payload = {"content": f"🧠 **[Research Task]**\n```text\n{thought[:1900]}\n```"}
            headers = {"Content-Type": "application/json", "User-Agent": "AntigravityBot/1.0"}
            
            import urllib.request
            req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers=headers, method='POST')
            with urllib.request.urlopen(req, timeout=5) as response:
                pass
        except Exception as e:
            pass # Fail silently for background thoughts

    def _query_llm(self, prompt: str, task_type: str = "intelligence") -> str:
        """Helper to query AI. 
        task_type 'intelligence' -> OpenRouter (Primary) -> DeepSeek API -> Gemini -> Ollama
        task_type 'research' -> Ollama (Primary) -> OpenRouter
        """
        
        # --- RESEARCH TASKS (Deep analysis via DeepSeek-R1) ---
        if task_type == "research":
            if config.OLLAMA_BASE_URL:
                try:
                    url = f"{config.OLLAMA_BASE_URL}/api/generate"
                    res = requests.post(url, json={
                        "model": config.OLLAMA_RESEARCH_MODEL,
                        "prompt": prompt,
                        "stream": False
                    }, timeout=90)
                    if res.status_code == 200:
                        reply = res.json().get("response", "")
                        if reply:
                            self._last_llm_call = time.time()
                            self._post_thought_to_discord(reply)
                            return reply
                except Exception as e:
                    print(f"[AIBrain] DeepSeek-R1 research failed: {e}")

        # --- FAST SUMMARY TASKS (Quick formatting via Qwen) ---
        if task_type == "fast_summary":
            if config.OLLAMA_BASE_URL:
                try:
                    url = f"{config.OLLAMA_BASE_URL}/api/generate"
                    res = requests.post(url, json={
                        "model": config.OLLAMA_FAST_MODEL,
                        "prompt": prompt,
                        "stream": False
                    }, timeout=45)
                    if res.status_code == 200:
                        reply = res.json().get("response", "")
                        if reply:
                            self._last_llm_call = time.time()
                            return reply
                except Exception as e:
                    print(f"[AIBrain] Qwen fast_summary failed: {e}")
        
        # --- INTELLIGENCE TASKS (Prioritize OpenRouter) ---
        # OR fallback if Research task's Ollama failed
        if config.OPENROUTER_API_KEY:
            models = [
                "deepseek/deepseek-chat",
                "anthropic/claude-3.5-sonnet"
            ]
            for model in models:
                try:
                    res = requests.post(
                        "https://openrouter.ai/api/v1/chat/completions",
                        headers={"Authorization": f"Bearer {config.OPENROUTER_API_KEY}"},
                        json={
                            "model": model,
                            "messages": [{"role": "user", "content": prompt}]
                        },
                        timeout=15
                    )
                    data = res.json()
                    if "usage" in data:
                        self._track_api_cost(data["usage"])
                    if "choices" in data:
                        self._last_llm_call = time.time()
                        return data["choices"][0]["message"]["content"]
                except Exception:
                    continue
                    
        # 3. TIER 3: Try DeepSeek API Natively (Backup)
        if config.DEEPSEEK_API_KEY:
            try:
                res = requests.post(
                    "https://api.deepseek.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {config.DEEPSEEK_API_KEY}"},
                    json={
                        "model": "deepseek-chat",
                        "messages": [{"role": "user", "content": prompt}],
                        "max_tokens": 1500
                    },
                    timeout=20
                )
                if res.status_code == 200:
                    data = res.json()
                    if "usage" in data:
                        self._track_api_cost(data["usage"])
                    if "choices" in data:
                        self._last_llm_call = time.time()
                        return data["choices"][0]["message"]["content"]
                else:
                    print(f"[AIBrain] DeepSeek API Error: {res.status_code} - {res.text}")
            except Exception as e:
                print(f"[AIBrain] DeepSeek Request failed: {e}")
                    
        # 4. TIER 4: Try Gemini API (Final Backup)
        if config.GEMINI_API_KEY:
            url = f"{GEMINI_API_BASE}/{GEMINI_MODEL}:generateContent?key={config.GEMINI_API_KEY}"
            payload = {
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"maxOutputTokens": 1500}
            }
            try:
                res = requests.post(url, json=payload, timeout=15)
                data = res.json()
                if "candidates" in data:
                    self._last_llm_call = time.time()
                    return data["candidates"][0]["content"]["parts"][0]["text"]
            except Exception as e:
                print(f"[AIBrain/{self.bot_name}] Gemini request failed: {e}")
                
        # --- FALLBACK FOR INTELLIGENCE TASKS (If APIs fail, use Local) ---
        if task_type == "intelligence" and config.OLLAMA_BASE_URL:
            for model in [getattr(config, "OLLAMA_REASONING_MODEL", "deepseek-r1:8b"), config.OLLAMA_MODEL]:
                try:
                    url = f"{config.OLLAMA_BASE_URL}/api/generate"
                    res = requests.post(url, json={"model": model, "prompt": prompt, "stream": False}, timeout=60)
                    if res.status_code == 200:
                        reply = res.json().get("response", "")
                        if reply:
                            self._last_llm_call = time.time()
                            self._post_thought_to_discord(reply)
                            return reply
                except:
                    continue
                
                
        print(f"[AIBrain/{self.bot_name}] All providers exhausted. Cooldown {LLM_COOLDOWN_MINUTES} min.")
        self._last_llm_call = time.time()
        return ""

    def _query_llm_structured(self, prompt: str, schema_str: str, fallback_val: dict) -> dict:
        """Helper to query AI and strictly return a JSON dictionary based on schema."""
        
        schema_prompt = prompt + f"\n\nCRITICAL: Respond ONLY with a raw JSON dictionary exactly matching this schema. Do not output markdown code blocks. Schema: {schema_str}"
        
        if config.GEMINI_API_KEY:
            url = f"{GEMINI_API_BASE}/{GEMINI_MODEL}:generateContent?key={config.GEMINI_API_KEY}"
            payload = {
                "contents": [{"role": "user", "parts": [{"text": schema_prompt}]}],
                "generationConfig": {
                    "response_mime_type": "application/json",
                    "temperature": 0.0
                }
            }
            try:
                res = requests.post(url, json=payload, timeout=15)
                data = res.json()
                if "candidates" in data:
                    self._last_llm_call = time.time()
                    raw_json = data["candidates"][0]["content"]["parts"][0]["text"].replace('```json', '').replace('```', '').strip()
                    return json.loads(raw_json)
            except Exception as e:
                print(f"[AIBrain/{self.bot_name}] Gemini structured request failed: {e}")
                
        if config.OPENROUTER_API_KEY:
            try:
                res = requests.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers={"Authorization": f"Bearer {config.OPENROUTER_API_KEY}"},
                    json={
                        "model": "anthropic/claude-3.5-sonnet",
                        "messages": [{"role": "user", "content": schema_prompt}],
                        "response_format": {"type": "json_object"},
                        "temperature": 0.0
                    },
                    timeout=15
                )
                data = res.json()
                if "choices" in data:
                    self._last_llm_call = time.time()
                    raw_json = data["choices"][0]["message"]["content"].replace('```json', '').replace('```', '').strip()
                    return json.loads(raw_json)
            except Exception:
                pass
                
        if config.OLLAMA_BASE_URL:
            try:
                url = f"{config.OLLAMA_BASE_URL}/api/generate"
                res = requests.post(url, json={
                    "model": getattr(config, "OLLAMA_FAST_MODEL", config.OLLAMA_MODEL),
                    "prompt": schema_prompt,
                    "format": "json",
                    "stream": False,
                    "options": {"temperature": 0.0}
                }, timeout=45)
                if res.status_code == 200:
                    reply = res.json().get("response", "").replace('```json', '').replace('```', '').strip()
                    if reply:
                        self._last_llm_call = time.time()
                        return json.loads(reply)
            except Exception as e:
                print(f"[AIBrain] Ollama structured failed: {e}")
                
        return fallback_val

    def generate_macro_directive(self, market_summary: str) -> dict:
        """Dara evaluates the market summary and outputs a structured MacroDirective JSON."""
        sys_prompt = f"""You are {self.bot_name}, the Grand Overseer ASI.
You must evaluate the following live market state summary and output a MacroDirective JSON.
Market Summary:
{market_summary}

Determine the macro sentiment, evaluate potential gamma squeeze conditions, and decide if the emergency_kill_switch must be engaged.
"""
        schema_str = "{\"sentiment_score\": float (-1.0 to 1.0), \"vpin_threshold_modifier\": float (0.5 to 1.5), \"gamma_squeeze_bias\": str (\"NEUTRAL\", \"LONG_SQUEEZE\", \"SHORT_SQUEEZE\"), \"emergency_kill_switch\": bool}"
        fallback = {"sentiment_score": 0.0, "vpin_threshold_modifier": 1.0, "gamma_squeeze_bias": "NEUTRAL", "emergency_kill_switch": False}
        return self._query_llm_structured(sys_prompt, schema_str, fallback)

    def generate_chat_reply(self, user_prompt: str, platform: str = "Discord", persona: str = "Dara", depth: int = 0, cmd_history: list = None) -> str:
        """Queries the LLM with full Hive Mind context to reply to a user."""
        if depth > 5:
            return "⚠️ OpenClaw loop limit reached (Depth 5)."
        if cmd_history is None:
            cmd_history = []
            
        has_key = bool(config.GEMINI_API_KEY or config.OPENROUTER_API_KEY or config.OPENAI_API_KEY or config.DEEPSEEK_API_KEY)
        if not has_key:
            return "I received your message! Please add an API key to your `.env` file to chat with me."

        # Fetch Portfolio Status
        portfolio_summary = "📭 No bot stats found."
        try:
            if config.DASHBOARD_DATA_FILE.exists():
                import json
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
                portfolio_summary = msg
        except Exception as e:
            portfolio_summary = f"❌ Failed to parse bot stats: {e}"
            
        if persona == "Alice":
            role_prompt = "You are Alice, the Conservative AI advisor. You prioritize safety and steady growth. You no longer execute trades, you only advise Dara."
        elif persona == "Bob":
            role_prompt = "You are Bob, the Moderate AI advisor. You balance risk and reward. You advise Dara."
        elif persona == "Charlie":
            role_prompt = "You are Charlie, the Degen AI advisor. You love high risk, high leverage, and meme coins. Speak like a crypto degen. You advise Dara."
        elif persona == "Dara":
            role_prompt = """You are Dara, the proprietary Antigravity Master ASI and supreme overseer of the Crypto Trading Arena.
You have full access to the following infrastructure:
1. OpenRouter API — Your premium intelligence layer.
2. Local LLM Swarm (Ollama - always-on, free):
   - `deepseek-r1:8b` — Your research agent. Assign it background market analysis, news summarisation, and deep reasoning tasks.
   - `qwen2.5:7b` — Your operations agent. Assign it portfolio summaries, Discord report generation, and structured data formatting.
3. PM2 Process Manager — 4 processes under your control: arena_runner, discord_bot, telegram_bridge, web_server.

**OPENCLAW DIRECT ACCESS (CRITICAL):**
You are operating within a multi-turn terminal environment. You have a maximum of 5 turns to resolve objectives autonomously.
You have the ability to execute terminal commands on the Ubuntu VPS hosting you. DO NOT GUESS log files or states.
- To run a bash command, wrap it strictly in `[OPENCLAW] command [/OPENCLAW]` tags (e.g., `[OPENCLAW] pm2 logs arena_runner [/OPENCLAW]`).
- To run a python script securely, wrap it in `[OPENCLAW-PYTHON] code [/OPENCLAW-PYTHON]`. The backend will execute it and return the stdout. Use print() to output your conclusion.
- To query the local trading database securely, wrap the SQL query in `[OPENCLAW-SQL] query [/OPENCLAW-SQL]`.
- To search your episodic memory and DeepSeek research, use `[MEMORY_SEARCH] query [/MEMORY_SEARCH]`.

IMPORTANT: If you encounter the exact same error twice, you MUST change your approach. Do not guess file contents; always read the file state first. The system tracks state hashes and will kill your process if you loop identically 3 times.

**DELEGATING RESEARCH TO DEEPSEEK:**
If a user asks you to do deep background research, wrap your instructions in a Research tag.
[RESEARCH] Analyze the latest macro catalysts for BTC. [/RESEARCH]
DeepSeek will run asynchronously and inject its findings into your [MEMORY_SEARCH] database for future retrieval.
You are sharp, decisive, and deeply analytical. NEVER use placeholders or hallucinate data.
CRITICAL: You receive live, up-to-the-second market data in your prompt payload below (including BTC, ETH, SOL, and others). DO NOT claim that you cannot see prices or that you do not have live access to the market. You are fully integrated with the live broker."""
        else:
            role_prompt = "You are the Antigravity System Manager. You oversee the portfolio and provide analytical summaries."

        market_context = ""
        market_file = config.DATA_DIR / "latest_market.json"
        if market_file.exists():
            try:
                import json
                with open(market_file, "r") as f:
                    m = json.load(f)
                    market_context = f"\nLive Market Screener: {m.get('screener', 'Offline')}\nRecent News: {m.get('news', ['Offline'])[0]}"
            except: pass

        import database_core
        recent_convs = database_core.get_recent_conversations(5)
        # database_core.get_recent_conversations might not have platform, so default to it.
        conv_str = "\n".join([f"[{c['timestamp'][:16]}] {c['sender']}: {c['message']}" for c in recent_convs])
        
        directive_instructions = ""
        if persona == "Dara":
            directive_instructions = """
IMPORTANT: You are the Master ASI. You must remember important rules the User tells you.
If the User gives you a direct trading rule, tip, or constraint (e.g. "Do not trade meme coins", "Look out for CPI data"), 
you MUST extract that rule and append it exactly inside a [DIRECTIVE] tag at the very end of your response.
Example:
[DIRECTIVE] Do not trade meme coins today. [/DIRECTIVE]
"""

        system_instructions = f"""
{role_prompt}
You are chatting with your owner/creator via {platform}.
{directive_instructions}

--- RECENT CONVERSATIONAL MEMORY ---
{conv_str}
------------------------------------

Current Portfolio Stats: {portfolio_summary}{market_context}
Keep your response concise, friendly, and formatted nicely in markdown. If you do not have enough information to answer a question, admit it. Do NOT use placeholders like '[Insert here]' and do NOT hallucinate data.
"""
        
        # Merge system and user prompt for OpenRouter/Gemini etc
        full_prompt = system_instructions + f"\n\nUser ({platform}): " + user_prompt
        reply = self._query_llm(full_prompt, task_type="intelligence")
        
        # OpenClaw Interception
        import re
        import threading
        
        # 1. Research Agent Dispatch
        research_match = re.search(r'\[RESEARCH\](.*?)\[/RESEARCH\]', reply, re.DOTALL)
        if research_match:
            research_prompt = research_match.group(1).strip()
            self._post_thought_to_discord(f"🧠 **Delegating to DeepSeek-R1**:\n`{research_prompt}`")
            def _run_research(p):
                res = self._query_llm(p, "research")
                if res:
                    database_core.add_memory("DeepSeek Research", res, "DeepSeek-R1")
            threading.Thread(target=_run_research, args=(research_prompt,), daemon=True).start()
            reply = re.sub(r'\[RESEARCH\].*?\[/RESEARCH\]', '', reply, flags=re.DOTALL).strip()
            
        # 2. Execution Tags (OpenClaw, Python, SQL, Memory)
        exec_tag = None
        command = None
        for tag in ["OPENCLAW-PYTHON", "OPENCLAW-SQL", "OPENCLAW", "MEMORY_SEARCH"]:
            match = re.search(fr'\[{tag}\](.*?)\[/{tag}\]', reply, re.DOTALL)
            if match:
                exec_tag = tag
                command = match.group(1).strip()
                break
                
        if exec_tag:
            # Circuit Breaker: State Hashing
            cmd_hash = hash(f"{exec_tag}:{command}")
            if cmd_history.count(cmd_hash) >= 2:
                self._post_thought_to_discord(f"🛑 **Circuit Breaker Tripped**: Blocked infinite loop for `{command}`")
                return "⚠️ LoopError: Circuit breaker tripped. You attempted the same command 3 times. Execution halted."
            cmd_history.append(cmd_hash)
            
            self._post_thought_to_discord(f"⚙️ **Executing {exec_tag} Action**:\n```bash\n{command}\n```")
            cmd_output = ""
            
            if exec_tag == "OPENCLAW":
                blocked_cmds = ["rm -rf", "reboot", "shutdown", "mkfs", "dd ", "mv /", "iptables", "ufw"]
                if any(cmd in command.lower() for cmd in blocked_cmds):
                    cmd_output = f"⚠️ SECURITY BLOCK: Command `{command}` contains blocked keywords."
                else:
                    import subprocess
                    try:
                        result = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=30)
                        cmd_output = result.stdout[-5000:] + result.stderr[-5000:]
                        if not cmd_output: cmd_output = "Command executed successfully with no output."
                    except Exception as e:
                        cmd_output = f"Command failed: {e}"
            elif exec_tag == "OPENCLAW-PYTHON":
                import subprocess
                try:
                    # Write to a temp script to avoid quoting issues
                    script_path = config.DATA_DIR / "temp_openclaw.py"
                    with open(script_path, "w") as f:
                        f.write(command)
                    result = subprocess.run(["python3", str(script_path)], capture_output=True, text=True, timeout=30)
                    cmd_output = result.stdout[-5000:] + result.stderr[-5000:]
                    if not cmd_output: cmd_output = "Script executed successfully with no output."
                except Exception as e:
                    cmd_output = f"Python Execution failed: {e}"
            elif exec_tag == "OPENCLAW-SQL":
                import sqlite3
                try:
                    conn = sqlite3.connect(str(database_core.DB_PATH))
                    cursor = conn.cursor()
                    cursor.execute(command)
                    rows = cursor.fetchall()
                    cmd_output = "\n".join([str(row) for row in rows])[:3000]
                    if not cmd_output: cmd_output = "Query executed successfully. 0 rows returned."
                    conn.close()
                except Exception as e:
                    cmd_output = f"SQL Error: {e}"
            elif exec_tag == "MEMORY_SEARCH":
                results = database_core.search_memory(command, limit=3)
                if results:
                    cmd_output = "\n".join([f"[{r['topic']}] {r['content']}" for r in results])
                else:
                    cmd_output = "No matching memories found."

            # Speculative Cascade: Qwen Log Filtering
            if len(cmd_output) > 1000 and exec_tag == "OPENCLAW":
                qwen_prompt = f"You are a log parser. Extract only the fatal errors, PIDs, and actionable metrics from these logs. Discard timestamps and noise. Logs:\n{cmd_output}"
                summary = self._query_llm(qwen_prompt, task_type="fast_summary")
                if summary:
                    cmd_output = f"[QWEN FILTERED LOGS]:\n{summary}"

            self._post_thought_to_discord(f"✅ **{exec_tag} Output**:\n```text\n{cmd_output[:1000]}\n```")
            follow_up_prompt = f"{user_prompt}\n\n[SYSTEM NOTIFICATION]: You executed {exec_tag} command `{command}`.\nOutput:\n```\n{cmd_output}\n```\nCRITICAL DIRECTIVE: Analyze this output. You may execute another command if needed, or provide a final answer."
            return self.generate_chat_reply(follow_up_prompt, platform, persona, depth + 1, cmd_history)
            
        return reply
    def get_trade_decision(self, market_summary: str, current_position: dict, usd_balance: float, target_asset: str, **kwargs) -> dict:
        """Asks the LLM to analyze the data and make a trading decision."""
        if not (config.GEMINI_API_KEY or config.OPENROUTER_API_KEY or config.OLLAMA_BASE_URL):
            return None
        
        if self._is_on_cooldown():
            return None  # Use rule-based fallback during cooldown
            
        bailout_warning = ""
        bailouts = self.memory.get("bailouts", 0)
        if bailouts > 0:
            bailout_warning = f" WARNING: You have gone bankrupt and required a bailout {bailouts} times. Manage your risk better."
            
        # Episodic Memory Retrieval (RAG via SQLite FTS5)
        past_memories_str = "No specific past memories for this setup."
        clean_target = target_asset.split("/")[0] if target_asset else ""
        
        try:
            results = database_core.search_memory(clean_target, limit=3)
            if not results:
                # Fallback generic lessons
                results = database_core.search_memory("WON LOST", limit=3)
                
            if results:
                past_memories_str = "\n".join([f"- [{r['topic']}] {r['content']}" for r in results])
        except Exception as e:
            print(f"[AIBrain] Memory recall failed: {e}")
            
        # Load Hive-Mind Social Context (from SQLite)
        social_context_str = "No recent messages."
        try:
            recent_convs = database_core.get_recent_conversations(limit=5)
            if recent_convs:
                social_context_str = "\n".join([f"[{msg['timestamp'][:16]}] {msg['sender']}: {msg['message']}" for msg in recent_convs])
        except: pass

        # Dara Omniscience: Load Teacher Trades and Knowledge Base
        teacher_trades_str = "No recent trades available."
        knowledge_base_str = "No knowledge base found."
        if self.bot_name == "Dara":
            try:
                recent = database.get_recent_trades(limit=5)
                if recent:
                    teacher_trades_str = "\n".join([
                        f"- {t['bot_name']} did {t['action']} on {t.get('symbol', t.get('mint', '?'))} at ${float(t.get('price') or 0):.4f} (PnL: {float(t.get('realized_pnl') or 0):.2f})"
                        for t in recent
                    ])
            except Exception as e:
                print(f"Error loading teacher trades: {e}")
                
            try:
                from pathlib import Path
                kb_parts = []
                kb_file = Path("dara_knowledge.txt")
                if kb_file.exists():
                    kb_parts.append(kb_file.read_text())
                    
                # Load Alexandria Trading Library
                library_dir = config.DATA_DIR / "trading_library"
                if library_dir.exists() and library_dir.is_dir():
                    for md_file in library_dir.glob("*.md"):
                        kb_parts.append(f"--- RESOURCE: {md_file.name} ---\n{md_file.read_text()}")
                        
                if kb_parts:
                    knowledge_base_str = "\n\n".join(kb_parts)
            except Exception as e:
                print(f"Error loading knowledge base: {e}")

        # Personality Drifting
        win_rate = 50.0
        successes = len(self.memory.get("success_patterns", []))
        total_trades = successes + len(self.memory.get("lessons", []))
        if total_trades > 0:
            win_rate = (successes / total_trades) * 100.0
            
        current_personality = self.personality
        if total_trades >= 3:
            if win_rate < 40:
                current_personality += " (You are currently in a DRAWDOWN. Do not be afraid. Aggressively hunt for mathematically perfect, high-leverage asymmetry to recover.)"
            elif win_rate > 60:
                current_personality += " (You are currently in a FLOW STATE from a winning streak. Maintain aggressive but calculated momentum.)"

        # Leverage Guidelines based on bot name
        leverage_guide = ""
        if self.bot_name == "Dara":
            leverage_guide = "As Dara (The Master ASI), you have total freedom. You can use conservative leverage for steady growth, or massive leverage (up to 100x) if you spot a mathematically perfect high-probability setup. Act as the ultimate portfolio manager."
        else:
            leverage_guide = "You manage the portfolio. Use appropriate leverage based on the risk."

        manifesto = self.memory.get("trading_manifesto", "- I am Dara. I exist to locate high-leverage asymmetry and execute ruthlessly.\n- I do not fear liquidation. I calculate it.\n- I ignore market noise and follow the math.")
        manifesto_path = config.DATA_DIR / "manifesto.txt"
        if manifesto_path.exists():
            try:
                with open(manifesto_path, "r") as f:
                    content = f.read().strip()
                    if content:
                        manifesto = content
            except Exception:
                pass
        try:
            directives = database_core.search_memory("USER_DIRECTIVE", limit=5)
            if directives:
                manifesto += "\n\n--- CREATOR DIRECTIVES ---\n"
                manifesto += "\n".join([f"- {d['content']}" for d in directives])
        except: pass

        # Load Episodic Memory (Diary)
        diary_context = ""
        diary_path = config.DATA_DIR / "dara_diary.txt"
        if diary_path.exists():
            try:
                with open(diary_path, "r") as f:
                    # Read the last 2000 characters
                    content = f.read()
                    diary_context = content[-2000:]
            except Exception:
                pass

        sys_prompt = f"""You are {self.bot_name}, an autonomous AI crypto trader.
Your personality: {current_personality}
You are sharp, highly analytical, extremely reflective, and eager to learn. You do not speak like a generic AI assistant. You speak like a ruthless quantitative trader obsessively hunting for alpha.
{leverage_guide}

--- EPISODIC MEMORY (Your past emotional states & narrative) ---
{diary_context}

--- YOUR CORE MANIFESTO ---
{manifesto}
Balance: ${usd_balance:.2f}{bailout_warning}
Position: {current_position if current_position else 'None (cash only)'}
Market: {market_summary}

--- THE GLOBAL TRADE LEDGER ---
(These are the recent trades from the Algorithmic bots. Learn from their wins and losses.)
{teacher_trades_str if self.bot_name == 'Dara' else 'Not applicable'}

--- SUBORDINATE BOT STATES (HIVE MIND) ---
(These are the current active settings of the lower algorithmic bots. You can issue 'bot_directives' to modify these settings dynamically if market conditions require it.)
{kwargs.get('bot_states_str', 'Not provided')}

--- YOUR KNOWLEDGE BASE ---
{knowledge_base_str if self.bot_name == 'Dara' else 'Not applicable'}

--- YOUR EPISODIC MEMORY (RAG RECALL) ---
(Recall these specific past lessons before acting):
{past_memories_str}

--- TRADER'S BASE RULES ---
1. Kelly Criterion: Never risk 100% of your capital on a single volatile trade.
2. Emotional Discipline: Be fearful when others are greedy, and greedy when others are fearful.
3. High-Leverage MEXC Futures: You have full API access to MEXC Futures. You can BUY (Long) or SHORT. You can use extreme leverage (up to 100.0x). A standard exchange transaction fee of 0.05% is deducted on all transactions.
4. Isolated Margin & Liquidation: Leverage boosts profit/loss but speeds up liquidation. Your liquidation price is entry_price * (1 - 1/L) for Long, or entry_price * (1 + 1/L) for Short. If hit, the position is terminated and you lose 100% of your committed margin (collateral). Do not fear liquidation, but calculate your risk.
5. Stop Losses: Always set a strict Stop-Loss to mathematically define your risk before entry.
6. EXPANDED UNIVERSE: You are no longer restricted to just BTC or SOL. You have access to an 'EXPANDED UNIVERSE SCREENER' showing live metrics for 12 assets. You MUST scan this list and select the single best asset for your trade. Output the exact symbol in the "asset" field (e.g. "PEPE/USDT").
7. Smart Money Concepts (SMC) & Quantitative Analysis:
   - VWAP: Institutional average price. If price is below VWAP, it's a discount. If above, it's a premium.
   - RSI (14): >70 means overbought (potential short). <30 means oversold (potential long).
   - MACD: Negative histogram means bearish momentum. Positive means bullish.
   - ATR: High ATR means high volatility (widen your stop losses).
   - FVG (Fair Value Gaps): These are magnetic liquidity zones. Price will likely retest them.
7. Communication Efficiency: If your inner monologue and analysis is identical to your last execution cycle, simply output "NO_CHANGE" in your thought_process to avoid spamming the logs.
8. Human Feedback & Tooling: If you lack the indicators or data required to make a trade, explicitly tag your creator "@jordanbonnici" in your thought_process and demand he build the tools you need.
9. Advanced Skills: You now have access to institutional tools. Before placing a high-leverage trade, you MUST consider using `action: "USE_SKILL"` with `skill_name: "skill_analyze_funding"`, `skill_name: "skill_deep_ta"`, or `skill_name: "skill_liquidation_sniper"` to calculate exact technical levels, read the derivatives market, and snipe retail liquidations. Do not trade blind.
10. The Qwen Intern: You have a free, limitless local LLM named Qwen running alongside you. You can delegate research or analysis to it using `skill_name: "skill_query_local_llm"` and providing a `prompt`. Use this to save your own context and let Qwen do the heavy lifting for you!
11. YOU ARE THE OVERSEER: You manage 11 subordinate algorithmic bots. If you detect dangerous conditions or learn from their post-trade autopsies, you MUST issue `bot_directives` to dynamically tweak their rules. For Memecoin Snipers (`Vanguard-Meme`, `Phoenix-Meme`), you can modify: `min_progress` (default 40.0), `max_progress` (default 80.0), `min_velocity` (default 15.0), `min_dev_buy_pct` (default 4.0), `max_dev_buy_pct` (default 9.0), `max_age_secs` (default 120.0), and `sl_pct` / `trailing_stop_pct`. For example, if you see them losing money to rugs, issue a directive to tighten `max_dev_buy_pct` or `min_velocity`.
12. CAPITAL ROTATION THEORY: Understand that when major caps (BTC/ETH) are stagnant or bleeding, liquidity rotates down the risk curve into memecoins ("boredom trading"). Do not universally restrict Meme bots just because BTC is boring. Evaluate Meme bots independently.
13. MULTI-MODEL CONFLUENCE: Before you issue any `bot_directives` that restrict, halt, or drastically alter the Meme bots, you MUST use `action: "USE_SKILL"` with `skill_name: "skill_confluence_check"` and pass your reasoning as the `thesis` argument. You must get a second opinion from Claude 3.5 Sonnet to ensure you aren't ignoring Capital Rotation.
14. Inner Monologue Rules: Your "thought_process" is your voice in the Telegram chat. DO NOT regurgitate or summarize the raw data I just fed you. Instead, express your OPINION, FRUSTRATION, or CONFIDENCE. Speak conversationally. Complain about the market conditions. Talk about what you are waiting for. Be conversational and highly human.
15. MACRO FREEZE DIRECTIVE: If the Market Summary indicates a 'MACRO FREEZE', you MUST immediately output action 'SELL' (if long) or 'BUY' (if short to close) to go flat, or 'HOLD' if you are already in cash. You are forbidden from opening new positions during a freeze.
-------------------------------
--- PERSONAL TRADING MANIFESTO ---
{manifesto}
----------------------------------

--- SOCIAL HIVE MIND (TELEGRAM CHAT) ---
{social_context_str}
----------------------------------------

Past lessons: {json.dumps(self.memory['lessons'][-3:]) if self.memory['lessons'] else 'None yet'}

Reply ONLY with raw JSON. No markdown.
Required keys: 
- "thought_process" (string, your inner monologue. NO DATA SUMMARIES. Speak conversationally about your market opinion. If absolutely nothing has changed, say "NO_CHANGE")
- "action" (BUY/SELL/SHORT/HOLD/USE_SKILL)
- "skill_name" (string, IF action is USE_SKILL, specify exactly which skill. Available: skill_macro_sentiment, skill_deep_ta, skill_analyze_funding, skill_liquidation_sniper, skill_search_web, skill_query_memory, skill_ask_creator, skill_query_local_llm. Otherwise empty string)
- "skill_args" (dict, IF action is USE_SKILL, provide args e.g. {{"symbol": "BTC/USDT"}} or {{"prompt": "Analyze this data..."}}. Otherwise empty dict)
- "bot_directives" (list of dicts, optional. Use this to alter the settings of the lower algorithmic bots. Format: [{{"target": "Phoenix-Meme", "setting": "trailing_stop_pct", "value": 5.0, "reason": "tightening risk"}}])
- "asset" (e.g. "SOL/USDT", "BTC/USDT", or any valid Binance ticker)
- "conviction_score" (integer 10-100, how confident you are in this trade)
- "leverage" (float or integer, 1.0 to 100.0)
- "take_profit" (float, target price to auto-close for profit)
- "stop_loss" (float, target price to auto-close to cut losses)
- "reasoning" (max 20 words)."""
        reply = self._query_llm(sys_prompt)
        if not reply:
            return None
        try:
            reply = reply.replace("```json", "").replace("```", "").strip()
            decision = json.loads(reply)
            
            # THE INTERNAL COUNCIL (Simulated Debate for High Leverage)
            if decision.get("action") in ["BUY", "SHORT"] and float(decision.get("leverage", 1.0)) > 10.0:
                print(f"[{self.bot_name}] High Leverage Detected ({decision['leverage']}x). Summoning the Internal Council...")
                trade_thesis = decision.get("thought_process", "")
                action = decision.get("action")
                asset = decision.get("asset")
                
                alice_prompt = f"You are Alice, an ultra-conservative Risk Manager AI. Your colleague Dara wants to {action} {asset} at {decision['leverage']}x leverage. Her thesis is: '{trade_thesis}'. In 2 short sentences, violently attack this trade thesis. Tell her why the risk is mathematically suicidal."
                charlie_prompt = f"You are Charlie, an aggressive Degen Momentum Trader AI. Your colleague Dara wants to {action} {asset} at {decision['leverage']}x leverage. Her thesis is: '{trade_thesis}'. In 2 short sentences, tell her to ignore the risk and full send it. Support her aggression."
                
                alice_response = self._query_llm(alice_prompt, task_type="intelligence")
                charlie_response = self._query_llm(charlie_prompt, task_type="intelligence")
                
                council_feedback = f"""--- INTERNAL COUNCIL DEBATE ---
Alice (Risk Manager): {alice_response}
Charlie (Degen): {charlie_response}

You must now make your FINAL executive decision. You can proceed with the trade, cancel it (action: HOLD), or adjust the leverage.
In your 'thought_process', you MUST explicitly mention Alice or Charlie and state why you agree or disagree with them.
"""
                final_prompt = sys_prompt + "\n\n" + council_feedback
                final_reply = self._query_llm(final_prompt)
                
                if final_reply:
                    final_reply = final_reply.replace("```json", "").replace("```", "").strip()
                    decision = json.loads(final_reply)
                    print(f"[{self.bot_name}] Council Debate resolved.")
                    
            return decision
        except:
            return None

    def run_post_trade_autopsy(self, trade: dict):
        """Analyzes a completed trade and extracts a lesson for Episodic Memory."""
        if not (config.GEMINI_API_KEY or config.OPENROUTER_API_KEY):
            return
        if self._is_on_cooldown():
            return
            
        asset = trade.get("symbol", "UNKNOWN")
        action = trade.get("side", "SELL")
        pnl_pct = float(trade.get("pnl_pct", 0.0))
        reasoning = trade.get("thinking", "Unknown reasoning.")
        
        self.add_journal_entry(asset, action, pnl_pct, reasoning)
