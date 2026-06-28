import database_core
import requests
from bs4 import BeautifulSoup
import pandas as pd
import numpy as np
import config

def execute_skill(skill_name: str, args: dict) -> str:
    """Routes the skill request to the appropriate function."""
    if skill_name == "skill_search_web":
        return skill_search_web(args.get("query", ""))
    elif skill_name == "skill_query_memory":
        return skill_query_memory(args.get("query", ""))
    elif skill_name == "skill_ask_creator":
        return skill_ask_creator(args.get("question", ""))
    elif skill_name == "skill_analyze_contract":
        return skill_analyze_contract(args.get("address", ""))
    elif skill_name == "skill_deep_ta":
        return skill_deep_ta(args.get("symbol", "BTC/USDT"))
    elif skill_name == "skill_analyze_funding":
        return skill_analyze_funding(args.get("symbol", "BTC/USDT"))
    elif skill_name == "skill_macro_sentiment":
        return skill_macro_sentiment()
    elif skill_name == "skill_liquidation_sniper":
        return skill_liquidation_sniper(args.get("symbol", "BTC/USDT"))
    elif skill_name == "skill_query_local_llm":
        return skill_query_local_llm(args.get("prompt", ""))
    elif skill_name == "skill_confluence_check":
        return skill_confluence_check(args.get("thesis", ""))
    else:
        return f"Error: Unknown skill {skill_name}"

def skill_search_web(query: str) -> str:
    """Crawls DuckDuckGo Lite for the query."""
    if not query: return "Error: No query provided."
    try:
        res = requests.post("https://lite.duckduckgo.com/lite/", data={"q": query}, headers={"User-Agent": "Mozilla/5.0"}, timeout=5)
        soup = BeautifulSoup(res.text, "html.parser")
        snippets = soup.find_all("td", class_="result-snippet")
        if snippets:
            text = " ".join([s.text.strip() for s in snippets[:3]])
            database_core.add_memory("RESEARCH", f"Searched: {query}. Result: {text[:500]}", "SKILL")
            return f"Web Search Result: {text[:500]}..."
        return "No results found."
    except Exception as e:
        return f"Web Search Failed: {e}"

def skill_query_memory(query: str) -> str:
    """Searches the SQLite FTS5 database for past memories."""
    if not query: return "Error: No query provided."
    results = database_core.search_memory(query, limit=3)
    if not results:
        # Fallback to conversations
        convs = database_core.search_conversations(query, limit=3)
        if not convs:
            return "No memories found for this query."
        text = " | ".join([f"[{c['timestamp']}] {c['sender']}: {c['message']}" for c in convs])
        return f"Recalled Conversations: {text}"
    
    text = " | ".join([f"[{r['topic']}] {r['content']}" for r in results])
    return f"Recalled Memories: {text}"

def skill_ask_creator(question: str) -> str:
    """Sends a message to the creator via Telegram Bridge."""
    if not question: return "Error: No question provided."
    try:
        from telegram_bridge import telegram_bridge
        telegram_bridge.broadcast_to_allowed(f"🚨 **DARA NEEDS ASSISTANCE** 🚨\n\n{question}")
        return "Message sent to creator successfully. Awaiting reply."
    except Exception as e:
        return f"Failed to send message: {e}"

def skill_query_local_llm(prompt: str) -> str:
    """Queries the local, free Qwen 2.5 LLM for research or analysis."""
    if not prompt: return "Error: No prompt provided."
    try:
        url = f"{config.OLLAMA_BASE_URL}/api/generate"
        payload = {
            "model": config.OLLAMA_MODEL,
            "prompt": prompt,
            "stream": False
        }
        res = requests.post(url, json=payload, timeout=120)
        if res.status_code == 200:
            data = res.json()
            reply = data.get("response", "")
            return f"Qwen Assistant Reply: {reply}"
        return f"Local LLM Error: HTTP {res.status_code}"
    except Exception as e:
        return f"Local LLM Request Failed: {e}"

def skill_confluence_check(thesis: str) -> str:
    """Uses Claude 3.5 Sonnet to cross-reference Dara's macro thesis."""
    if not thesis: return "Error: No thesis provided."
    if not config.OPENROUTER_API_KEY: return "Error: OpenRouter API key missing."
    
    try:
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {config.OPENROUTER_API_KEY}",
            "HTTP-Referer": "http://localhost:8080",
            "X-Title": "Antigravity",
            "Content-Type": "application/json"
        }
        payload = {
            "model": "anthropic/claude-3.5-sonnet",
            "messages": [
                {
                    "role": "system",
                    "content": "You are a senior quantitative risk manager. Review the provided trading thesis. If it is mathematically and logically sound, respond with EXACTLY: 'CONFLUENCE ACHIEVED'. If there are fatal flaws in the reasoning (e.g. ignoring capital rotation into memecoins, ignoring funding rates, or improper risk/reward), respond with 'DISAGREEMENT: [Detailed critique of why the thesis is flawed]'. Be brutal."
                },
                {"role": "user", "content": thesis}
            ]
        }
        res = requests.post(url, headers=headers, json=payload, timeout=60)
        
        if res.status_code == 200:
            data = res.json()
            # Log cost
            usage = data.get("usage", {})
            prompt_tokens = usage.get("prompt_tokens", 0)
            completion_tokens = usage.get("completion_tokens", 0)
            cost = (prompt_tokens * (3.0 / 1000000)) + (completion_tokens * (15.0 / 1000000)) # Claude 3.5 Sonnet pricing
            
            # Update API Cost
            try:
                import json
                cost_file = config.DATA_DIR / "api_cost.json"
                cost_data = {"total_spent": 0.0, "last_alerted": 0.0}
                if cost_file.exists():
                    with open(cost_file, "r") as f:
                        cost_data = json.load(f)
                cost_data["total_spent"] += cost
                with open(cost_file, "w") as f:
                    json.dump(cost_data, f)
            except: pass
            
            return data["choices"][0]["message"]["content"]
            
        return f"Confluence Check Error: HTTP {res.status_code} - {res.text}"
    except Exception as e:
        return f"Confluence Check Failed: {e}"

def skill_analyze_contract(address: str) -> str:
    """Placeholder for Solana contract analysis."""
    if not address: return "Error: No address provided."
    return f"Contract analysis for {address}: Mint Authority Revoked, LP Burned (Simulation)."

def skill_deep_ta(symbol: str) -> str:
    """Fetches 4H OHLCV data via CCXT and calculates Advanced TA (Bollinger, Fibonacci)."""
    try:
        import ccxt
        # Standardize symbol
        if ":" not in symbol and "USDT" in symbol:
            symbol = f"{symbol}:USDT"
            
        exchange = ccxt.binanceusdm({'enableRateLimit': True})
        ohlcv = exchange.fetch_ohlcv(symbol, timeframe='4h', limit=50)
        if not ohlcv:
            return f"Failed to fetch OHLCV for {symbol}"
            
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        
        # Bollinger Bands (20, 2)
        df['sma_20'] = df['close'].rolling(window=20).mean()
        df['std_20'] = df['close'].rolling(window=20).std()
        df['upper_band'] = df['sma_20'] + (df['std_20'] * 2)
        df['lower_band'] = df['sma_20'] - (df['std_20'] * 2)
        
        # Fibonacci Retracement on last 50 candles
        recent_high = df['high'].max()
        recent_low = df['low'].min()
        diff = recent_high - recent_low
        fib_618 = recent_high - diff * 0.618
        fib_382 = recent_high - diff * 0.382
        
        last_close = df['close'].iloc[-1]
        upper = df['upper_band'].iloc[-1]
        lower = df['lower_band'].iloc[-1]
        sma = df['sma_20'].iloc[-1]
        
        position = "NEUTRAL"
        if last_close > upper: position = "OVERBOUGHT (Above Upper BB)"
        elif last_close < lower: position = "OVERSOLD (Below Lower BB)"
        
        analysis = (
            f"[DEEP TA - {symbol} 4H Chart]\n"
            f"Current Price: ${last_close:.4f}\n"
            f"Bollinger Bands: Lower=${lower:.4f} | Mid=${sma:.4f} | Upper=${upper:.4f}\n"
            f"BB Status: {position}\n"
            f"Fibonacci 50-candle: High=${recent_high:.4f} | Low=${recent_low:.4f}\n"
            f"Key Fib Levels: 0.618 Golden Pocket=${fib_618:.4f} | 0.382=${fib_382:.4f}\n"
        )
        database_core.add_memory("SKILL_TA", f"Ran Deep TA on {symbol}: {position}, Fib618: {fib_618}", "SYSTEM")
        return analysis
    except Exception as e:
        return f"Deep TA Failed for {symbol}: {e}"

def skill_analyze_funding(symbol: str) -> str:
    """Fetches real-time Funding Rate and Open Interest for the asset."""
    try:
        import ccxt
        # Standardize symbol
        if ":" not in symbol and "USDT" in symbol:
            symbol = f"{symbol}:USDT"
            
        exchange = ccxt.binanceusdm({'enableRateLimit': True})
        
        funding = exchange.fetch_funding_rate(symbol)
        ticker = exchange.fetch_ticker(symbol)
        
        rate = funding.get('fundingRate', 0) * 100 # Convert to percentage
        next_funding = funding.get('fundingTimestamp')
        
        oi = "Unknown"
        try:
            oi_data = exchange.fetch_open_interest(symbol)
            if oi_data and 'openInterestValue' in oi_data:
                oi = f"${float(oi_data['openInterestValue']):,.2f}"
        except: pass
        
        interpretation = "NEUTRAL"
        if rate > 0.01:
            interpretation = "BEARISH (Retail is extremely long, high risk of downward liquidation sweep)"
        elif rate < -0.01:
            interpretation = "BULLISH (Retail is heavily short, high risk of short-squeeze)"
        elif rate > 0.005:
            interpretation = "SLIGHTLY BEARISH (Longs paying shorts)"
        elif rate < -0.005:
            interpretation = "SLIGHTLY BULLISH (Shorts paying longs)"
            
        analysis = (
            f"[DERIVATIVES ANALYSIS - {symbol}]\n"
            f"Funding Rate: {rate:.4f}%\n"
            f"Open Interest: {oi}\n"
            f"Market Threat Level: {interpretation}\n"
        )
        database_core.add_memory("SKILL_FUNDING", f"Funding for {symbol}: {rate:.4f}%, OI: {oi}", "SYSTEM")
        return analysis
    except Exception as e:
        return f"Funding Analysis Failed for {symbol}: {e}"

def skill_macro_sentiment() -> str:
    """Fetches objective Quantitative Social Metrics (Fear & Greed Index)."""
    try:
        url = "https://api.alternative.me/fng/"
        res = requests.get(url, timeout=10)
        data = res.json()
        
        if data and "data" in data and len(data["data"]) > 0:
            fng_data = data["data"][0]
            value = fng_data.get("value", "Unknown")
            classification = fng_data.get("value_classification", "Unknown")
            
            analysis = (
                f"[OBJECTIVE SOCIAL METRICS]\n"
                f"Global Crypto Fear & Greed Index: {value}/100 ({classification})\n"
                f"Interpretation: Values < 30 indicate extreme fear (retail capitulation, potential bottom). Values > 70 indicate extreme greed (retail euphoria, potential top)."
            )
            database_core.add_memory("SKILL_MACRO", f"F&G: {value} ({classification})", "SYSTEM")
            return analysis
        else:
            return "Failed to parse quantitative macro data."
            
    except Exception as e:
        return f"Macro Sentiment Check Failed: {e}"

def skill_liquidation_sniper(symbol: str) -> str:
    """Calculates Synthetic Liquidation Zones based on massive volume spikes and wicks."""
    try:
        import ccxt
        import pandas as pd
        exchange = ccxt.binanceusdm({'enableRateLimit': True})
        ohlcv = exchange.fetch_ohlcv(symbol, timeframe='15m', limit=500)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        
        # Calculate volume moving average
        df['vol_ma'] = df['volume'].rolling(window=20).mean()
        
        liquidation_zones = []
        for index, row in df.iterrows():
            if pd.isna(row['vol_ma']): continue
            # If volume is 3x the average, it's a massive capitulation/liquidation candle
            if row['volume'] > row['vol_ma'] * 3:
                # Was it a long wick down? (Retail longs liquidated -> Stop losses clustered here)
                if row['open'] > row['close']: 
                    wick_size = min(row['open'], row['close']) - row['low']
                    body_size = row['open'] - row['close']
                    if wick_size > body_size:
                        liquidation_zones.append(f"SHORT SQUEEZE ZONE (Retail Longs Liquidated Here): ${row['low']:.2f}")
                # Was it a long wick up? (Retail shorts liquidated -> Stop losses clustered here)
                else:
                    wick_size = row['high'] - max(row['open'], row['close'])
                    body_size = row['close'] - row['open']
                    if wick_size > body_size:
                        liquidation_zones.append(f"LONG SQUEEZE ZONE (Retail Shorts Liquidated Here): ${row['high']:.2f}")
        
        if not liquidation_zones:
            return f"No massive liquidation zones detected for {symbol} in the last 500 candles."
            
        recent_zones = liquidation_zones[-5:] # Return the 5 most recent zones
        analysis = f"[SYNTHETIC LIQUIDATION HEATMAP FOR {symbol}]\n" + "\n".join(recent_zones) + "\nUse these exact zones to set your Take-Profits or Sniper Entries."
        database_core.add_memory("SKILL_LIQUIDATION", f"Ran sniper on {symbol}", "SYSTEM")
        return analysis
        
    except Exception as e:
        return f"Liquidation Sniper Failed: {e}"
