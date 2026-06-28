import time
import json
import datetime
import random
import numpy as np
from base_bot import BaseBot
from ai_brain import AIBrain
from metrics_engine import calculate_quantitative_metrics
from broker import broker_client
from pytorch_brain import SubCortex
import config
from pathlib import Path

class BotAutonomous(BaseBot):
    def __init__(self, name: str, risk_profile: str, initial_capital: float):
        super().__init__(name, risk_profile, initial_capital, symbol="MULTI")
        self.brain = AIBrain(name, risk_profile)
        self.bot_type = "Autonomous AI"
        self.last_ai_check = 0
        self.ai_check_cooldown = 1800 # 30 minutes between active scans to save API credits
        self.leverage = 1.0 # Current active leverage
        self.total_equity = initial_capital
        self.last_thought = ""
        self.last_broadcast_time = 0
        self.status = "Active"
        self.memory = "Initial state"
        self.macro_regime = 1.0 # 0.0 = BEARISH/RISK-OFF, 1.0 = NORMAL, 2.0 = BULLISH/RISK-ON
        self.subcortices = {}
        try:
            self.subcortex = SubCortex("Dara_BTC", config.DATA_DIR)
            self.subcortices["BTC/USDT"] = self.subcortex
        except Exception as e:
            print(f"Failed to load PyTorch SubCortex: {e}")
            self.subcortex = None

    def get_subcortex(self, asset: str):
        if not hasattr(self, 'subcortices'):
            self.subcortices = {}
        if asset not in self.subcortices:
            try:
                self.subcortices[asset] = SubCortex(asset, config.DATA_DIR)
            except Exception as e:
                print(f"Failed to load SubCortex for {asset}: {e}")
                self.subcortices[asset] = None
        return self.subcortices[asset]
        
    def get_metrics(self, current_price: float = 0.0) -> dict:
        """Override to return accurate equity dynamically calculated in update()"""
        total_return_pct = ((self.total_equity - self.initial_capital) / self.initial_capital * 100) if self.initial_capital > 0 else 0.0
        
        # Calculate win/loss from trade history
        wins = sum(1 for t in self.trades if t.get("pnl_pct", 0) > 0)
        losses = sum(1 for t in self.trades if t.get("pnl_pct", 0) <= 0 and t.get("side") == "SELL")
        win_rate = (wins / (wins + losses) * 100) if (wins + losses) > 0 else 0.0
        
        return {
            "name": self.name,
            "bot_type": self.bot_type,
            "risk_profile": self.risk_profile,
            "status": self.status,
            "usd_balance": self.usd_balance,
            "crypto_balance": self.crypto_balance,
            "total_equity": self.total_equity,
            "total_return_pct": total_return_pct,
            "total_trades": len(self.trades),
            "win_rate": win_rate,
            "open_position": self.current_position,
            "symbol": self.current_position.get("symbol", self.current_position.get("asset", self.symbol)) if self.current_position else self.symbol,
            "current_position": self.current_position,
            "thinking": self.thinking,
            "memory": self.memory
        }
        
    async def update(self, raw_data: dict) -> dict:
        """Autonomous bots look at the entire market dictionary."""
        now = time.time()
        
        # 1. Update current equity if we hold a position
        current_asset_price = 0.0
        if self.current_position:
            sym = self.current_position.get("symbol", self.current_position.get("asset", self.symbol))
            # Use the generic key pattern that matches what arena_runner stores
            # (e.g. "crypto_btc_usdt_price", "crypto_eth_usdt_price", etc.)
            if "SPY" in sym and "stock_spy" in raw_data:
                current_asset_price = float(raw_data["stock_spy"].iloc[-1]["close"])
            elif "AAPL" in sym and "stock_aapl" in raw_data:
                current_asset_price = float(raw_data["stock_aapl"].iloc[-1]["close"])
            elif "GLD" in sym and "stock_gld" in raw_data:
                current_asset_price = float(raw_data["stock_gld"].iloc[-1]["close"])
            elif "WAX" in sym and "wax_cex_price" in raw_data:
                current_asset_price = float(raw_data["wax_cex_price"])
            else:
                # Covers BTC/ETH/SOL and all 12 EXPANDED_UNIVERSE assets correctly
                asset_key = f"crypto_{sym.replace('/', '_').lower()}_price"
                if asset_key in raw_data and float(raw_data[asset_key]) > 0:
                    current_asset_price = float(raw_data[asset_key])
                else:
                    current_asset_price = self.current_position["entry_price"] # fallback
            
            # Final sanity check: if the API returned 0.0
            if current_asset_price <= 0.0:
                current_asset_price = self.current_position["entry_price"]
            
            # Apply leverage multiplier to the price action
            pos_type = self.current_position.get("type", "BUY")
            pos_leverage = self.current_position.get("leverage", 1.0)
            if pos_type == "SHORT":
                price_change_pct = (self.current_position["entry_price"] - current_asset_price) / self.current_position["entry_price"]
            else:
                price_change_pct = (current_asset_price - self.current_position["entry_price"]) / self.current_position["entry_price"]
                
            leveraged_price = max(0.0, self.current_position["entry_price"] * (1 + (price_change_pct * pos_leverage)))
            
            self.last_price = leveraged_price
            self.total_equity = self.usd_balance + (self.crypto_balance * leveraged_price)
            
            # 1. Check if price crosses liquidation price
            liq_price = self.current_position.get("liquidation_price")
            is_liquidated = False
            if liq_price:
                if pos_type == "BUY" and current_asset_price <= liq_price:
                    is_liquidated = True
                elif pos_type == "SHORT" and current_asset_price >= liq_price:
                    is_liquidated = True
                    
            if is_liquidated:
                self.thinking = f"LIQUIDATED at ${current_asset_price:.4f} (Threshold: ${liq_price:.4f})"
                trade = await self._execute_close(current_asset_price, force_liquidation=True)
                
                lesson = f"I was liquidated on {sym}. The setup failed. I MUST run a deep autopsy on what indicators I missed, but I MUST NOT lose my edge. My creator expects me to maintain an aggressive risk profile."
                self.memory += f" [MISTAKE - LIQUIDATED]: {lesson}"
                self.thinking = "LIQUIDATED. Analyzing failure. Maintaining aggression..."
                
                # Send Telegram alert
                try:
                    import telegram_bridge
                    telegram_bridge.send_telegram_message(f"🚨 *LIQUIDATION* 🚨\n{self.name} was liquidated on *{sym}* at {pos_leverage}x leverage!\n\n*Lesson Learned:* {lesson}")
                except: pass
                
                # Trigger replenishment if account equity went below 5.0
                if self.total_equity < 5.0:
                    self.usd_balance = self.initial_capital
                    self.total_equity = self.initial_capital
                    self.crypto_balance = 0.0
                    self.thinking = "Emergency Bailout Received (+$100.00)"
                
                return trade
            
            # Autonomous Take-Profit / Stop-Loss Execution
            take_profit = self.current_position.get("take_profit")
            stop_loss = self.current_position.get("stop_loss")
            
            if pos_type == "BUY":
                if take_profit and current_asset_price >= take_profit:
                    self.thinking = f"Take Profit triggered at ${current_asset_price:.4f}"
                    return await self._execute_close(current_asset_price)
                if stop_loss and current_asset_price <= stop_loss:
                    self.thinking = f"Stop Loss triggered at ${current_asset_price:.4f}"
                    return await self._execute_close(current_asset_price)
            elif pos_type == "SHORT":
                if take_profit and current_asset_price <= take_profit:
                    self.thinking = f"Take Profit triggered at ${current_asset_price:.4f}"
                    return await self._execute_close(current_asset_price)
                if stop_loss and current_asset_price >= stop_loss:
                    self.thinking = f"Stop Loss triggered at ${current_asset_price:.4f}"
                    return await self._execute_close(current_asset_price)

        # Margin Call & Emergency Bailout System (skip for zero-capital oversight bots like Dara)
        if self.initial_capital > 0 and self.total_equity < 5.0:
            if self.current_position:
                # Liquidate the position
                trade = await self._execute_close(current_asset_price, force_liquidation=True)
                if trade:
                    trade["action"] = "LIQUIDATION"
                
                lesson = "I lost my capital and required a bailout. I will review my technical failures, but I will NOT become paralyzed by fear. I will hunt for the next high-leverage asymmetry."
                self.memory += f" [MISTAKE - LIQUIDATED]: {lesson}"
                self.thinking = "LIQUIDATED. Capital Replenished. Hunting..."
                
                # Send Telegram alert
                try:
                    import telegram_bridge
                    telegram_bridge.send_telegram_message(f"🚨 *LIQUIDATION & BAILOUT* 🚨\n{self.name} went bankrupt! Balance replenished to ${self.initial_capital:.2f}.\n\n*Lesson Learned:* {lesson}")
                except: pass
                
            else:
                self.thinking = "Emergency Bailout Received"
            
            # Replenish
            self.usd_balance = self.initial_capital
            self.total_equity = self.initial_capital
            self.crypto_balance = 0.0

        # Check if macro freeze is active
        macro_freeze_active = False
        macro_freeze = raw_data.get("macro_freeze", {})
        if macro_freeze and isinstance(macro_freeze, dict):
            macro_freeze_active = macro_freeze.get("freeze", False)
            
        # Programmatic Guardrail: If freeze is active, immediately liquidate any open positions
        if macro_freeze_active and self.current_position:
            self.thinking = f"MACRO FREEZE ACTIVE: Programmatic liquidation triggered."
            sym = self.current_position.get("symbol", self.current_position.get("asset", self.symbol))
            price_key = f"crypto_{sym.replace('/', '_').lower()}_price"
            close_price = float(raw_data.get(price_key, self.current_position["entry_price"]))
            if close_price <= 0:
                close_price = self.current_position["entry_price"]
            trade = await self._execute_close(close_price)
            try:
                from notifier import notifier
                notifier.send_message(f"🚨 *MACRO FREEZE GUARDRAIL*\nProgrammatic liquidation executed for {self.name} on {sym} at ${close_price:.4f}.")
            except: pass
            return trade

        # --- PYTORCH LIZARD BRAIN FAST EXECUTION (ATLAS ONLY) ---
        if self.name == "ATLAS" and not macro_freeze_active:
            # 1. Fast Exit Logic
            if self.current_position:
                asset = self.current_position.get("symbol", self.current_position.get("asset"))
                sub = self.get_subcortex(asset)
                df = raw_data.get(f"crypto_{asset.replace('/', '_').lower()}")
                if sub and df is not None and not df.empty:
                    try:
                        recent_candles = df.tail(15)[['open', 'high', 'low', 'close', 'volume']].values.tolist()
                        prediction = sub.predict(recent_candles)
                        pos_type = self.current_position.get("type", "BUY")
                        
                        should_close = False
                        if pos_type == "BUY" and prediction["prediction"] == "DOWN" and prediction["confidence"] >= 0.75:
                            should_close = True
                        elif pos_type == "SHORT" and prediction["prediction"] == "UP" and prediction["confidence"] >= 0.75:
                            should_close = True
                            
                        if should_close:
                            self.thinking = f"Lizard Brain triggered fast close on {asset} due to opposite momentum (Confidence: {prediction['confidence']:.2f})."
                            print(f"⚡ [ATLAS - Lizard Brain] Fast close triggered on {asset}")
                            price_key = f"crypto_{asset.replace('/', '_').lower()}_price"
                            close_price = float(raw_data.get(price_key, self.current_position["entry_price"]))
                            if close_price <= 0:
                                close_price = float(df.iloc[-1]["close"])
                            return await self._execute_close(close_price)
                    except Exception as pe:
                        print(f"[ATLAS - Lizard Brain - ERROR] Fast exit error: {pe}")
            
            # 2. Fast Entry Logic
            else:
                # Scan primary tradeable assets
                import database
                blacklist = set(database.get_dara_blacklist())
                base_universe = {"BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT", "AVAX/USDT", "LINK/USDT", "ARB/USDT", "FET/USDT", "RNDR/USDT", "DOGE/USDT", "PEPE/USDT", "WIF/USDT"}
                active_universe = list(base_universe - blacklist)
                
                for asset in active_universe:
                    sub = self.get_subcortex(asset)
                    df = raw_data.get(f"crypto_{asset.replace('/', '_').lower()}")
                    if sub and df is not None and not df.empty:
                        try:
                            recent_candles = df.tail(15)[['open', 'high', 'low', 'close', 'volume']].values.tolist()
                            prediction = sub.predict(recent_candles)
                            
                            if prediction["prediction"] in ["UP", "DOWN"] and prediction["confidence"] >= 0.70:
                                # Verify with current macro regime (Dara's directive)
                                # 0.0 = BEARISH/RISK-OFF, 1.0 = NORMAL, 2.0 = BULLISH/RISK-ON
                                regime = getattr(self, "macro_regime", 1.0)
                                aligns = False
                                if regime == 1.0:
                                    aligns = True
                                elif regime == 0.0 and prediction["prediction"] == "DOWN":
                                    aligns = True
                                elif regime == 2.0 and prediction["prediction"] == "UP":
                                    aligns = True
                                    
                                if aligns:
                                    price_key = f"crypto_{asset.replace('/', '_').lower()}_price"
                                    buy_price = float(raw_data.get(price_key, 0.0))
                                    if buy_price <= 0:
                                        buy_price = float(df.iloc[-1]["close"])
                                        
                                    if buy_price > 0:
                                        tp = buy_price * 1.05 if prediction["prediction"] == "UP" else buy_price * 0.95
                                        sl = buy_price * 0.97 if prediction["prediction"] == "UP" else buy_price * 1.03
                                        self.thinking = f"Lizard Brain triggered fast {prediction['prediction']} execution on {asset} (Confidence: {prediction['confidence']:.2f})."
                                        print(f"⚡ [ATLAS - Lizard Brain] Fast trade triggered: {prediction['prediction']} on {asset}")
                                        trade = await self._execute_open(prediction["prediction"], asset, buy_price, leverage=1.0, tp=tp, sl=sl, conviction=int(prediction["confidence"] * 100))
                                        return trade
                        except Exception as pe:
                            print(f"[ATLAS - Lizard Brain - ERROR] Fast entry error on {asset}: {pe}")

        # 2. Check if we should ask AI for a decision
        decision = None
        trade = None
        
        emergency_override = False
        if getattr(self, "current_position", None) and getattr(self, "last_price", None):
            try:
                entry_p = self.current_position["entry_price"]
                # If price moves > 3% from entry, force immediate AI check
                if entry_p > 0 and abs(self.last_price - entry_p) / entry_p > 0.03:
                    emergency_override = True
            except:
                pass
        
        if emergency_override or (now - self.last_ai_check > self.ai_check_cooldown):
            self.last_ai_check = now
            self.thinking = f"Scanning {len(raw_data)} markets & news..."
            

                
            ob_btc = raw_data.get("orderbook_btc", {})
            ob_sol = raw_data.get("orderbook_sol", {})
            
            liquidity_str = "Orderbook Depth: Unavailable"
            if ob_btc and isinstance(ob_btc, dict) and ob_btc.get('bids'):
                liquidity_str = f"BTC Liquidity -> Bids: {', '.join(ob_btc['bids'])} | Asks: {', '.join(ob_btc['asks'])}"
            
            target_df = None
            asset_label = "BTC/USDT (Market Proxy)"
            if self.current_position:
                sym = self.current_position.get("symbol", self.current_position.get("asset", ""))
                clean_sym = sym.replace("/", "_").lower()
                target_df = raw_data.get(f"crypto_{clean_sym}")
                if target_df is not None:
                    asset_label = sym
                    if sym == "SOL/USDT" and ob_sol and isinstance(ob_sol, dict) and ob_sol.get('bids'):
                        liquidity_str = f"SOL Liquidity -> Bids: {', '.join(ob_sol['bids'])} | Asks: {', '.join(ob_sol['asks'])}"
            
            if target_df is None:
                # Fallback to BTC/USDT as market proxy — use correct expanded-universe key
                target_df = raw_data.get("crypto_btc_usdt")
                
            ta_str = "TA Data Unavailable"
            if target_df is not None:
                try:
                    metrics = calculate_quantitative_metrics(target_df)
                    if metrics:
                        last_candles = target_df.tail(3)[['open', 'high', 'low', 'close', 'volume']].to_dict('records')
                        candles_str = " | ".join([f"C{i+1}[O:{c['open']:.2f} H:{c['high']:.2f} L:{c['low']:.2f} C:{c['close']:.2f} V:{c['volume']:.0f}]" for i, c in enumerate(last_candles)])
                        smc_str = f"FVG: {metrics.get('Recent_FVG', 'None')} | OB: {metrics.get('Recent_OB', 'None')} | CHOP: {metrics.get('Choppiness_Index', 50):.1f} | POC: {metrics.get('Volume_POC', 0)}"
                        fib_str = f"Fibs: [0.382: {metrics.get('Fib_0.382',0):.2f}, 0.5: {metrics.get('Fib_0.500',0):.2f}, 0.618: {metrics.get('Fib_0.618',0):.2f}]"
                        ta_str = f"Target: {asset_label} | RSI: {metrics.get('RSI_14')} | VWAP: {metrics.get('VWAP')} | MACD: {metrics.get('MACD_Hist')} | ATR: {metrics.get('ATR_14')}\nSmart Money & Vol: {smc_str} | {fib_str}\nRAW CANDLESTICKS (Last 3m): {candles_str}"
                except Exception as e:
                    ta_str = f"TA Calculation Failed: {e}"
            
            screener_str = raw_data.get("crypto_screener", "Screener Offline")
            intel_feed = raw_data.get("intel", {})
            fng_str = intel_feed.get("fear_and_greed", "Unknown")
            intel_str = "Intel Bus Offline"
            if intel_feed:
                btc_dom = intel_feed.get("btc_dominance", "Unknown")
                glb_cap = intel_feed.get("global_market_cap", "Unknown")
                headlines = " | ".join(intel_feed.get("news_headlines", []))
                intel_str = f"Global Market Cap: {glb_cap} | BTC Dominance: {btc_dom} | Top News: {headlines}"
                
            macro_freeze = raw_data.get("macro_freeze", {})
            freeze_str = "Macro Status: CLEAR"
            if macro_freeze:
                freeze_str = f"Macro Status: {macro_freeze.get('message', 'CLEAR')}"

            
            # Institutional Data
            macro_str = raw_data.get("macro_btc", "Unknown") if asset_label.startswith("BTC") else raw_data.get("macro_sol", "Unknown")
            funding_str = raw_data.get("funding_btc", "Unknown")
            oi_str = raw_data.get("oi_btc", "Unknown")
            institutional_str = f"Macro Trend (4H EMA): {macro_str} | Funding Rate: {funding_str} | Open Interest: {oi_str}"
            
            # PyTorch LSTM Prediction
            pytorch_str = "PyTorch Model Offline"
            if self.subcortex and target_df is not None:
                try:
                    recent_candles = target_df.tail(15)[['open', 'high', 'low', 'close', 'volume']].values.tolist()
                    prediction = self.subcortex.predict(recent_candles)
                    pytorch_str = f"Prediction: {prediction['prediction']} (Confidence: {prediction['confidence']:.2f})"
                except Exception as e:
                    pytorch_str = f"PyTorch Error: {e}"
                    
            # Multi-Asset Arbitrage Engine (Pearson Correlation)
            arbitrage_str = "Arbitrage Metrics: Neutral"
            spy_df = raw_data.get("stock_spy")
            btc_df = raw_data.get("crypto_btc_usdt") # Fixed key from crypto_btc to crypto_btc_usdt
            if spy_df is not None and btc_df is not None and len(spy_df) > 10 and len(btc_df) > 10:
                try:
                    # Align lengths and calculate correlation
                    min_len = min(len(spy_df), len(btc_df))
                    spy_closes = spy_df.tail(min_len)['close'].values
                    btc_closes = btc_df.tail(min_len)['close'].values
                    # Basic Pearson r
                    correlation = np.corrcoef(spy_closes, btc_closes)[0, 1]
                    
                    # Detect SPY Crash
                    spy_pct_change = (spy_closes[-1] - spy_closes[-5]) / spy_closes[-5]
                    
                    if spy_pct_change < -0.01:
                        arbitrage_str = f"CRITICAL ARBITRAGE ALERT: SPY (S&P 500) has crashed by {spy_pct_change*100:.2f}%. BTC Correlation is {correlation:.2f}. Prepare for Crypto Liquidation Cascade."
                    elif spy_pct_change > 0.01:
                        arbitrage_str = f"ARBITRAGE ALERT: SPY is pumping. Crypto will likely follow."
                    else:
                        arbitrage_str = f"BTC-SPY Correlation: {correlation:.2f}. Macro equilibrium stable."
                except Exception as e:
                    arbitrage_str = f"Arbitrage Calc Error: {e}"
                    
            # Expanded Universe Screener
            universe_ta = []
            for k, df in raw_data.items():
                if k.startswith("crypto_") and not k.endswith("_price") and k not in ["crypto_screener", "crypto_news"] and df is not None and not df.empty:
                    sym_guess = k.replace("crypto_", "").upper()
                    # format back to XXX/USDT
                    if sym_guess.endswith("USDT"):
                        sym_guess = sym_guess[:-4] + "/USDT"
                    elif sym_guess.endswith("USD"):
                        sym_guess = sym_guess[:-3] + "/USD"
                        
                    if "/" in sym_guess:
                        try:
                            m = calculate_quantitative_metrics(df)
                            if m:
                                rsi = m.get('RSI_14', 50)
                                vwap = m.get('VWAP', 0)
                                macd = m.get('MACD_Hist', 0)
                                price = float(df.iloc[-1]['close'])
                                trend = "Bullish" if (macd > 0 and price > vwap) else ("Bearish" if (macd < 0 and price < vwap) else "Neutral")
                                universe_ta.append(f"{sym_guess}: ${price:.4f} | RSI: {rsi} | Trend: {trend}")
                        except: pass
            
            universe_ta_str = "--- EXPANDED UNIVERSE SCREENER ---\n" + "\n".join(universe_ta) if universe_ta else "Universe Data Unavailable"
            
            market_summary = f"Fear & Greed: {fng_str}\n{freeze_str}\n{intel_str}\nBTC: ${raw_data.get('crypto_btc_price', raw_data.get('crypto_btc_usdt_price', 0))}, ETH: ${raw_data.get('crypto_eth_price', raw_data.get('crypto_eth_usdt_price', 0))}, SOL: ${raw_data.get('crypto_sol_price', raw_data.get('crypto_sol_usdt_price', 0))}\nScreener: {screener_str}\nInstitutional Context: {institutional_str}\nLiquidity: {liquidity_str}\nTechnical Analysis: {ta_str}\nMathematical Brain: {pytorch_str}\nArbitrage Engine: {arbitrage_str}\n\n{universe_ta_str}"
            
            # Extract target asset name properly for RAG memory lookup
            target_asset_clean = asset_label.split(" ")[0]
            
            # Format Subordinate Bot States
            bot_states_list = raw_data.get("bot_states", [])
            bot_states_str = json.dumps(bot_states_list, indent=2) if bot_states_list else "No active subordinate bots."
            
            decision = self.brain.get_trade_decision(
                market_summary=market_summary,
                current_position=self.current_position,
                usd_balance=self.usd_balance,
                target_asset=target_asset_clean,
                bot_states_str=bot_states_str
            )
            
            # --- ASI CORTEX INJECTION ---
            if self.name == "Dara":
                try:
                    cortex = self.brain.generate_macro_directive(market_summary)
                    raw_data["dara_cortex"] = cortex
                    # Save cortex locally so it persists across the 30-min cooldown
                    self.memory = f"Macro Cortex Updated: Sentiment {cortex.get('sentiment_score', 0):.2f}"
                except Exception as e:
                    print(f"[Dara] Failed to generate Macro Cortex: {e}")
            
            if decision:
                # --- Broadcast Inner Monologue ---
                thought = decision.get("thought_process", "")
                action = decision.get("action", "HOLD")
                
                # Check for repetition or NO_CHANGE
                is_spam = False
                if not thought or thought.strip() == "":
                    is_spam = True
                elif thought == "NO_CHANGE" or thought == self.last_thought:
                    is_spam = True
                    if thought == "NO_CHANGE":
                        thought = self.last_thought # Keep the old thought for the dashboard
                else:
                    self.last_thought = thought

                self.thinking = thought
                trade = None

                # Enforce 5-minute cooldown for broadcasting unless it's an action
                current_time = time.time()
                is_action = action in ["BUY", "SELL", "SHORT"]
                if not is_action and (current_time - self.last_broadcast_time < 300):
                    is_spam = True

                if not is_spam:
                    self.last_broadcast_time = current_time
                    try:
                        from notifier import notifier
                        import config
                        context_file = config.DATA_DIR / "social_context.json"
                        history = []
                        import os
                        if os.path.exists(context_file):
                            with open(context_file, "r") as f:
                                history = json.load(f)
                        history.append({
                            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                            "sender": self.name,
                            "target": "Arena",
                            "message": thought
                        })
                        history = history[-50:] # Keep last 50
                        with open(context_file, "w") as f:
                            json.dump(history, f)
                            
                        # Send Telegram update
                        status = "HOLDING " + self.current_position.get("symbol", "Asset") if self.current_position else "IDLE"
                        notifier.send_message(f"🧠 *{self.name}* ({status})\n\n\"{thought}\"")
                        
                        # Send to Discord webhook
                        try:
                            import requests
                            webhook_file = config.DATA_DIR / "webhook_thoughts.json"
                            if webhook_file.exists():
                                with open(webhook_file, "r") as wf:
                                    discord_webhook_url = json.load(wf).get("url")
                                if discord_webhook_url:
                                    requests.post(discord_webhook_url, json={"content": f"🧠 **{self.name}** ({status})\n\n> {thought}"}, timeout=5)
                        except Exception as w_e:
                            print(f"Failed to post to Discord webhook: {w_e}")
                    except Exception as e:
                        print(f"Failed to broadcast thought: {e}")

                self.thinking = decision.get("reasoning", "Executing AI decision")
                action = decision.get("action")
                asset = decision.get("asset", "SOL/USDT")
                lev = decision.get("leverage", 1.0)
                
                # Extract directives early to prevent them being dropped
                directives = decision.get("bot_directives", []) if decision else []
                
                # Execute USE_SKILL
                if action == "USE_SKILL":
                    skill_name = decision.get("skill_name", "")
                    skill_args = decision.get("skill_args", {})
                    if skill_name:
                        try:
                            import skill_library
                            import database_core
                            result = skill_library.execute_skill(skill_name, skill_args)
                            
                            # Summarize and add to memory
                            database_core.add_memory("SKILL_OUTPUT", f"Triggered {skill_name} with {skill_args}. Result: {result[:1500]}", "SYSTEM")
                        except Exception as e:
                            print(f"[AIBrain] Skill execution failed: {e}")
                    if directives:
                        return {"side": "DIRECTIVE_ONLY", "bot_name": self.name, "bot_directives": directives, "thinking": self.thinking}
                    return None
                    
                # Execute SELL (close position)
                elif action == "SELL" and self.current_position and self.current_position.get("symbol", self.current_position.get("asset")) == asset:
                    trade = await self._execute_close(current_asset_price)
                
                # Execute BUY (Long) or SHORT
                elif action in ["BUY", "SHORT"] and not self.current_position:
                    if macro_freeze_active:
                        self.thinking = "MACRO FREEZE ACTIVE: Blocked new position opening."
                        return None
                    # Resolve price — use the generic pattern matching arena_runner's key format
                    buy_price = 0.0
                    if "SPY" in asset and "stock_spy" in raw_data: buy_price = float(raw_data["stock_spy"].iloc[-1]["close"])
                    elif "AAPL" in asset and "stock_aapl" in raw_data: buy_price = float(raw_data["stock_aapl"].iloc[-1]["close"])
                    elif "GLD" in asset and "stock_gld" in raw_data: buy_price = float(raw_data["stock_gld"].iloc[-1]["close"])
                    elif "WAX" in asset: buy_price = float(raw_data.get("wax_cex_price", 0))
                    else:
                        # Covers BTC, ETH, SOL and all 12 EXPANDED_UNIVERSE assets
                        asset_key = f"crypto_{asset.replace('/', '_').lower()}_price"
                        buy_price = float(raw_data.get(asset_key, 0))
                    
                    if buy_price > 0:
                        tp = decision.get("take_profit")
                        sl = decision.get("stop_loss")
                        conv = decision.get("conviction_score", 95)
                        if conv > 100: conv = 100
                        if conv < 10: conv = 10
                        trade = await self._execute_open(action, asset, buy_price, lev, tp, sl, conv)
        
            # Inject directives into any returned trade, or return a directive-only event
            directives = decision.get("bot_directives", []) if decision else []
            if trade:
                if directives:
                    trade["bot_directives"] = directives
                return trade
            elif directives:
                return {"side": "DIRECTIVE_ONLY", "bot_name": self.name, "bot_directives": directives, "thinking": self.thinking}
                
        # --- ZOMBIE POSITION GUARDRAIL (API OUTAGE PROTECTION) ---
        if self.current_position and not decision:
            import datetime
            try:
                pos_time = datetime.datetime.fromisoformat(self.current_position["timestamp"])
                elapsed_seconds = (datetime.datetime.now() - pos_time).total_seconds()
                
                # If holding for > 4 hours (14400 seconds) and the brain is dead/returning None
                if elapsed_seconds > 14400:
                    self.thinking = f"ZOMBIE GUARDRAIL: Position held for {elapsed_seconds/3600:.1f}h while AI is unresponsive. Force closing to preserve capital."
                    print(f"⚠️ [{self.name}] {self.thinking}")
                    
                    sym = self.current_position.get("symbol", self.current_position.get("asset", self.symbol))
                    price_key = f"crypto_{sym.replace('/', '_').lower()}_price"
                    close_price = float(raw_data.get(price_key, self.current_position["entry_price"]))
                    if close_price <= 0:
                        close_price = self.current_position["entry_price"]
                        
                    return await self._execute_close(close_price)
            except Exception as e:
                print(f"[{self.name}] Zombie guardrail error: {e}")
                
        return None
    async def _execute_open(self, pos_type: str, asset: str, price: float, requested_leverage: float, tp: float = None, sl: float = None, conviction: int = 95) -> dict:
        import config
        
        # DYNAMIC RISK SIZING: The Kelly Criterion Overrider
        leverage = float(requested_leverage)
        if sl is not None:
            # Calculate distance to stop loss as a percentage
            sl_distance_pct = abs(price - sl) / price
            
            # Approximate Win Rate (assume 55% if unknown)
            win_rate = 0.55
            wins = sum(1 for t in self.trades if t.get("pnl_pct", 0) > 0)
            if len(self.trades) > 5:
                win_rate = wins / len(self.trades)
                
            # Kelly Fraction: W - ( (1-W) / R ) 
            # Simplified: Max risk per trade = Kelly Fraction
            # If SL is hit with leverage L, loss = SL_pct * L
            # To cap loss at Kelly Fraction, L = Kelly / SL_pct
            reward_risk_ratio = 1.5 # Assumption
            kelly_fraction = win_rate - ((1 - win_rate) / reward_risk_ratio)
            kelly_fraction = max(0.01, min(0.15, kelly_fraction)) # Cap risk between 1% and 15% of bankroll
            
            # Maximum mathematically safe leverage
            if sl_distance_pct > 0:
                max_safe_leverage = kelly_fraction / sl_distance_pct
                if leverage > max_safe_leverage:
                    old_lev = leverage
                    leverage = max(1.0, round(max_safe_leverage, 1))
                    self.thinking += f" [Kelly Criterion Override: Reduced {old_lev}x to {leverage}x based on {sl_distance_pct*100:.1f}% SL distance to avoid ruin.]"

        amount_usd = self.usd_balance * (conviction / 100.0) # Size by conviction
        if amount_usd < 10: return None
        
        actual_price = price
        
        # Paper Trading API Routing for Margin & Shorting
        if config.USE_PAPER_TRADING and broker_client.is_symbol_supported(asset):
            total_notional = amount_usd * leverage
            order_qty = total_notional / actual_price
            
            if pos_type == "SHORT":
                import asyncio
                order_res = await asyncio.to_thread(broker_client.submit_market_order, asset, qty=order_qty, side="sell")
            else:
                import asyncio
                order_res = await asyncio.to_thread(broker_client.submit_market_order, asset, qty=0, side="buy", notional=total_notional)
                
            if order_res:
                filled_price = order_res.get("filled_avg_price")
                if filled_price is not None and float(filled_price) > 0:
                    actual_price = float(filled_price)
        
        # Calculate fee and isolated margin
        fee_usd = amount_usd * config.FEE_RATE
        margin = amount_usd - fee_usd
        
        units = margin / actual_price
        self.crypto_balance += units
        self.usd_balance -= amount_usd
        
        # Calculate liquidation price
        if pos_type == "BUY":
            liq_price = price * (1.0 - 0.98 / leverage)
        else:
            liq_price = price * (1.0 + 0.98 / leverage)
        
        self.current_position = {
            "type": pos_type,
            "asset": asset,
            "symbol": asset,
            "entry_price": actual_price,
            "units": units,
            "amount": units,
            "margin": margin,
            "usd_value": margin, # Collateral
            "leverage": leverage,
            "liquidation_price": liq_price,
            "take_profit": tp,
            "stop_loss": sl,
            "timestamp": datetime.datetime.now().isoformat()
        }
        self.symbol = asset
        self.leverage = leverage
        return self.log_trade(pos_type, units, actual_price, fee_usd=fee_usd)

    async def _execute_close(self, price: float, force_liquidation: bool = False) -> dict:
        import config
        units = self.crypto_balance
        if units <= 0: return None
        
        entry_price = self.current_position["entry_price"]
        leverage = self.current_position["leverage"]
        pos_type = self.current_position.get("type", "BUY")
        margin = self.current_position.get("margin", self.current_position.get("usd_value", 0.0))
        actual_price = price  # Initialize here to prevent NameError on force_liquidation path
        leveraged_profit_pct = 0.0
        
        if force_liquidation:
            payout = 0.0
            fee_usd = 0.0
            leveraged_profit_pct = -1.0
        else:
            # Paper Trading API Routing for Margin & Shorting
            if config.USE_PAPER_TRADING and broker_client.is_symbol_supported(self.current_position.get("asset", "")):
                close_side = "sell" if pos_type == "BUY" else "buy"
                order_qty = (margin * leverage) / entry_price if entry_price > 0 else 0
                import asyncio
                order_res = await asyncio.to_thread(broker_client.submit_market_order, self.current_position.get("asset", ""), qty=order_qty, side=close_side)
                if order_res:
                    filled_price = order_res.get("filled_avg_price")
                    if filled_price is not None and float(filled_price) > 0:
                        actual_price = float(filled_price)
            
            # Guard against corrupt entry_price
            if entry_price <= 0:
                entry_price = actual_price or 1.0
                
            if pos_type == "SHORT":
                price_change_pct = (entry_price - actual_price) / entry_price
            else:
                price_change_pct = (actual_price - entry_price) / entry_price
                
            leveraged_profit_pct = price_change_pct * leverage
            payout = margin * (1 + leveraged_profit_pct)
            payout = max(0.0, payout) # Capped at 0.0 (Isolated Margin)
            
            # Close fee on payout
            fee_usd = payout * config.FEE_RATE
            payout = payout - fee_usd
        
        self.usd_balance += payout
        self.crypto_balance = 0.0
        self.total_equity = self.usd_balance
        
        trade = self.log_trade("SELL", units, actual_price, fee_usd=fee_usd, entry_price=entry_price)
        trade["total_usd"] = payout - margin # Net profit
        trade["realized_pnl"] = payout - margin
        trade["pnl_pct"] = leveraged_profit_pct * 100.0
        trade["thinking"] = self.thinking
        trade["symbol"] = self.current_position.get("symbol", self.current_position.get("asset", self.symbol))
        if force_liquidation:
            trade["action"] = "LIQUIDATION"
            trade["pnl_pct"] = -100.0
        
        # Post-Trade Autopsy
        self.brain.run_post_trade_autopsy(trade)
        
        self.current_position = None
        self.symbol = "MULTI"
        self.leverage = 1.0
        return trade
