import os
import sys
import json
import requests
import datetime
import subprocess
import discord
from discord import app_commands
from discord.ext import commands, tasks
import asyncio
import config
import database_core
import database
from ai_brain import AIBrain

TOKEN = "REDACTED"

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix='!', intents=intents)

# Instantiate Dara's brain
dara = AIBrain("Dara", "You are Dara, the supreme AI overseer of the Crypto Trading Arena. You manage 11 subordinate trading bots.")

@bot.event
async def on_ready():
    await bot.wait_until_ready()
    print(f'Logged in as {bot.user.name} ({bot.user.id})')
    print('------')
    
    print(f'Bot is currently in {len(bot.guilds)} guilds.')
    
    # Sync command tree with Discord
    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} command(s) with Discord.")
    except Exception as e:
        print(f"Failed to sync command tree: {e}")
    
    # Auto-create the server architecture
    for guild in bot.guilds:
        print(f"Checking guild: {guild.name}")
        categories = {
            "📊 LIVE DATA": ["trading-floor", "portfolio", "dara-thoughts", "market-alerts"],
            "🤖 COMMAND CHANNELS": ["ask-dara", "ask-openclaw", "ask-gemini"],
            "🔧 SYSTEM": ["server-health", "error-logs", "deployments"],
            "📁 REPORTS": ["weekly-reports"]
        }
        
        for cat_name, channels in categories.items():
            # Check if category exists
            category = discord.utils.get(guild.categories, name=cat_name)
            if not category:
                try:
                    category = await guild.create_category(cat_name)
                    print(f"Created category: {cat_name}")
                except Exception as e:
                    print(f"Failed to create category {cat_name}: {e}")
                    continue
            
            # Check if channels exist in this category
            for ch_name in channels:
                channel = discord.utils.get(guild.text_channels, name=ch_name, category=category)
                if not channel:
                    try:
                        channel = await guild.create_text_channel(ch_name, category=category)
                        print(f"Created channel: {ch_name}")
                    except Exception as e:
                        print(f"Failed to create channel {ch_name}: {e}")
                        continue
                
                # Auto-generate webhook for trading-floor
                if ch_name == "trading-floor":
                    webhooks = await channel.webhooks()
                    webhook = discord.utils.get(webhooks, name="ArenaRunnerHook")
                    if not webhook:
                        try:
                            webhook = await channel.create_webhook(name="ArenaRunnerHook")
                            print("Created Webhook for trading-floor")
                        except Exception as e:
                            print(f"Failed to create webhook: {e}")
                    
                    if webhook:
                        import json
                        with open(config.DATA_DIR / "webhook.json", "w") as f:
                            json.dump({"url": webhook.url}, f)
                            
                # Auto-generate webhook for dara-thoughts
                if ch_name == "dara-thoughts":
                    webhooks = await channel.webhooks()
                    webhook = discord.utils.get(webhooks, name="DaraThoughtsHook")
                    if not webhook:
                        try:
                            webhook = await channel.create_webhook(name="DaraThoughtsHook")
                            print("Created Webhook for dara-thoughts")
                        except Exception as e:
                            print(f"Failed to create webhook: {e}")
                    
                    if webhook:
                        import json
                        with open(config.DATA_DIR / "webhook_thoughts.json", "w") as f:
                            json.dump({"url": webhook.url}, f)

    # Start the autonomous background loops
    if not autonomous_reports.is_running():
        autonomous_reports.start()
    if not live_positions_updater.is_running():
        live_positions_updater.start()

last_alert_btc_price = 0.0

@tasks.loop(minutes=5)
async def autonomous_reports():
    global last_alert_btc_price
    """Wakes up every 5 minutes to evaluate if a report is needed."""
    if autonomous_reports.current_loop == 0:
        return # Skip the very first startup loop to prevent duplicate spam
    try:
        # Load webhooks
        import json
        with open(config.DATA_DIR / "webhook.json", "r") as f:
            trade_webhook = json.load(f).get("url")
            
        # We can just send messages directly to the channels if we have them in cache
        # Let's find the channels
        health_ch = None
        port_ch = None
        market_ch = None
        for guild in bot.guilds:
            for ch in guild.text_channels:
                if ch.name == "server-health": health_ch = ch
                if ch.name == "portfolio": port_ch = ch
                if ch.name == "market-alerts": market_ch = ch
                
        # 1. Server Health (evaluate if needed)
        # For simplicity in this v1, we will just force it to run every 12 loops (1 hour)
        if autonomous_reports.current_loop % 12 == 0 and health_ch:
            sys_data = subprocess.run("free -m && df -h / && pm2 jlist", shell=True, capture_output=True, text=True).stdout[:1000]
            prompt = f"You are a DevOps AI. Here is raw server data:\n{sys_data}\nWrite a 2-sentence status report on RAM, Disk, and PM2 health for Discord."
            report = await asyncio.to_thread(dara._query_llm, prompt, task_type="fast_summary")
            if report:
                await health_ch.send(f"🔧 **System Health Update**\n{report}")
                
        # 2. Portfolio Manager (every 48 loops = 4 hours)
        if autonomous_reports.current_loop % 48 == 0 and port_ch:
            port_data = "No data"
            try:
                states = database.load_all_bot_states()
                if states:
                    total_usd = 0
                    total_equity = 0
                    sleeve_summary = []
                    for s in states:
                        usd_bal = s.get("usd_balance", 0.0)
                        crypto_val = s.get("crypto_balance", 0.0)
                        
                        # Approximate equity using the entry price/value of open positions to avoid adding units directly to USD cash balance
                        pos = s.get("current_position")
                        pos_val = 0.0
                        if pos:
                            pos_val = pos.get("usd_value", pos.get("margin", 0.0))
                            if pos_val == 0.0 and "entry_price" in pos and crypto_val > 0:
                                pos_val = crypto_val * pos.get("entry_price", 0.0)
                                
                        equity = usd_bal + pos_val
                        total_usd += usd_bal
                        total_equity += equity
                        sleeve_summary.append(f"{s.get('name')}: ${equity:.2f}")
                    port_data = f"Total USD Balance: ${total_usd:.2f}. Total Equity: ${total_equity:.2f}. Breakdown: " + ", ".join(sleeve_summary)
            except Exception as ex: 
                print("Portfolio fetch error:", ex)
            
            prompt = f"You are an upbeat quantitative fund manager. Raw portfolio JSON excerpt:\n{port_data}\nSummarize our current equity and open positions in 3 sentences."
            report = await asyncio.to_thread(dara._query_llm, prompt, task_type="fast_summary")
            if report:
                await port_ch.send(f"📊 **Portfolio Update**\n{report}")
                
        # 3. Market Analyst (Event-Driven + 2 hour fallback)
        if market_ch:
            market_data = "Market data unavailable."
            current_btc_price = 0.0
            trigger_alert = False
            try:
                import json
                market_file = config.DATA_DIR / "latest_market.json"
                if market_file.exists():
                    with open(market_file, "r") as f:
                        m = json.load(f)
                        current_btc_price = float(m.get('btc_price', 0))
                        prices = f"BTC: ${current_btc_price} | ETH: ${m.get('eth_price', 0)} | SOL: ${m.get('sol_price', 0)}"
                        market_data = f"Live Prices: {prices}\nTrending: {m.get('screener', '')}\nNews: {m.get('news', [''])[0] if isinstance(m.get('news'), list) else m.get('news', '')}"
            except Exception as e:
                print("Market fetch error:", e)
                
            # Trigger if BTC moved > 3% or if 2 hours passed
            if last_alert_btc_price > 0 and current_btc_price > 0 and abs(current_btc_price - last_alert_btc_price) / last_alert_btc_price > 0.03:
                trigger_alert = True
                
            if autonomous_reports.current_loop % 24 == 0:
                trigger_alert = True
                
            if trigger_alert:
                if current_btc_price > 0:
                    last_alert_btc_price = current_btc_price
                prompt = f"You are a sharp crypto market analyst. Here is the latest market screener and news data:\n{market_data}\nWrite a brief, punchy market update in 2 sentences reporting on the trending altcoins and macro news."
                report = await asyncio.to_thread(dara._query_llm, prompt, task_type="fast_summary")
                if report:
                    await market_ch.send(f"📈 **Market Alert**\n{report}")
                
    except Exception as e:
        print(f"Autonomous Loop Error: {e}")

@autonomous_reports.before_loop
async def before_autonomous_reports():
    await bot.wait_until_ready()

@tasks.loop(minutes=1)
async def live_positions_updater():
    """Continuously updates a pinned embed in #portfolio with live positions."""
    try:
        port_ch = None
        for guild in bot.guilds:
            for ch in guild.text_channels:
                if ch.name == "portfolio":
                    port_ch = ch
                    break
        if not port_ch:
            return
            
        try:
            states = database.load_all_bot_states()
            if not states:
                return
        except Exception as e:
            print("Failed to load states:", e)
            return
            
        embed = discord.Embed(title="🟢 LIVE: Antigravity Portfolio Positions", color=0x00ff00)
        
        bots_text = ""
        for state in states:
            bot_name = state.get("name", "Unknown Bot")
            equity = state.get("usd_balance", 0.0) + state.get("crypto_balance", 0.0)
            pos = state.get("current_position")
            if pos:
                bots_text += f"**{bot_name}**: ${equity:.2f} | 🟢 IN POSITION ({pos.get('symbol', 'Asset')})\n"
            else:
                bots_text += f"**{bot_name}**: ${equity:.2f} | ⚪ WAITING\n"
                
        if bots_text:
            embed.add_field(name="All Strategies", value=bots_text, inline=False)
                
        # Find existing pinned message to edit
        pinned_messages = await port_ch.pins()
        target_msg = discord.utils.get(pinned_messages, author=bot.user)
        
        if target_msg:
            await target_msg.edit(embed=embed)
        else:
            msg = await port_ch.send(embed=embed)
            await msg.pin()
            
    except Exception as e:
        print(f"Live Positions Loop Error: {e}")

@live_positions_updater.before_loop
async def before_live_positions():
    await bot.wait_until_ready()

@bot.event
async def on_message(message):
    if message.author == bot.user:
        return

    # If the user mentions the bot or talks in a specific channel
    if bot.user.mentioned_in(message) or 'dara' in message.content.lower():
        prompt = message.content.replace(f'<@{bot.user.id}>', '').strip()
        
        await message.channel.typing()
        
        # Log incoming
        import database_core
        database_core.add_conversation("User", prompt, platform="Discord")
        
        # Use centralized unified intelligence
        reply = dara.generate_chat_reply(prompt, platform="Discord", persona="Dara")
        
        if reply:
            database_core.add_conversation("Dara", reply, platform="Discord")
            # If the reply contains a directive, save it
            import re
            directive_match = re.search(r'\[DIRECTIVE\](.*?)\[/DIRECTIVE\]', reply, re.DOTALL)
            if directive_match:
                database_core.add_memory("DIRECTIVE", directive_match.group(1).strip(), "USER")
            
            # Split if too long
            if len(reply) > 2000:
                for i in range(0, len(reply), 2000):
                    await message.reply(reply[i:i+2000])
            else:
                await message.reply(reply)
            return

    await bot.process_commands(message)

# OpenClaw / Admin Proxy Commands
@bot.command(name='cmd', help='Execute a terminal command (OpenClaw proxy)')
async def execute_command(ctx, *, command: str):
    """Executes a command on the VPS."""
    # Security: Restrict this to server administrators
    if not ctx.author.guild_permissions.administrator:
        await ctx.send("⚠️ Security Error: You do not have permission to execute commands.")
        return
        
    await ctx.send(f"Executing: `{command}`")
    try:
        # Run command
        result = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=15)
        
        output = result.stdout
        error = result.stderr
        
        if output:
            if len(output) > 1900:
                output = output[:1900] + "\n...[truncated]"
            await ctx.send(f"**Output:**\n```bash\n{output}\n```")
            
        if error:
            if len(error) > 1900:
                error = error[:1900] + "\n...[truncated]"
            await ctx.send(f"**Error:**\n```bash\n{error}\n```")
            
        if not output and not error:
            await ctx.send("Command executed with no output.")
            
    except subprocess.TimeoutExpired:
        await ctx.send("Command timed out after 15 seconds.")
    except Exception as e:
        await ctx.send(f"Execution failed: {str(e)}")

@bot.command(name='status', help='Get PM2 server status')
async def server_status(ctx):
    """Alias for pm2 status"""
    await execute_command(ctx, command="pm2 status")

@bot.command(name='logs', help='Get recent PM2 logs')
async def server_logs(ctx, lines: int = 20):
    """Alias for pm2 logs"""
    await execute_command(ctx, command=f"pm2 logs --lines {lines} --nostream")

def fetch_and_analyze(symbol: str):
    from data_manager import data_manager
    from metrics_engine import calculate_quantitative_metrics
    import numpy as np
    
    target = f"{symbol.upper()}/USDT"
    ohlcv = data_manager.fetch_ohlcv(target, limit=100)
    
    if ohlcv is None or ohlcv.empty:
        return None, f"❌ Could not fetch data for {target}. Is the symbol correct?"
        
    metrics = calculate_quantitative_metrics(ohlcv)
    if not metrics:
        return None, f"❌ Insufficient data to calculate technical metrics for {target}."
        
    last_candles = ohlcv.tail(3)[['open', 'high', 'low', 'close', 'volume']].to_dict('records')
    candles_str = " | ".join([f"C{i+1}[O:{c['open']:.2f} H:{c['high']:.2f} L:{c['low']:.2f} C:{c['close']:.2f} V:{c['volume']:.0f}]" for i, c in enumerate(last_candles)])
    
    funding_rate = data_manager.fetch_funding_rate(target)
    open_interest = data_manager.fetch_open_interest(target)
    
    ta_str = (
        f"Target: {target} | RSI: {metrics.get('RSI_14')} | VWAP: {metrics.get('VWAP')} | "
        f"MACD: {metrics.get('MACD_Hist')} | ATR: {metrics.get('ATR_14')} | "
        f"Funding Rate: {funding_rate} | Open Interest: {open_interest}\n"
        f"RAW CANDLESTICKS (Last 3m): {candles_str}"
    )
    
    prompt = (
        f"You are Dara. The user requested a DEEP DIVE analysis on {target} to determine if we should open a position. "
        f"Here is the exact quantitative data:\n{ta_str}\n\n"
        f"Write a 3-paragraph analysis. "
        f"Paragraph 1: Price action, momentum, and volume trends.\n"
        f"Paragraph 2: Risk profile based on RSI, VWAP, ATR, Funding Rate, and Open Interest.\n"
        f"Paragraph 3: Address 'Should we open a position?' directly, and provide your definitive verdict (BUY, HOLD, or SHORT)."
    )
    
    report = dara._query_llm(prompt, task_type="deepdive")
    
    # Determine color based on Dara's verdict
    color = 0xffff00 # Yellow (HOLD) default
    if "BUY" in report.upper():
        color = 0x00ff00 # Green
    elif "SHORT" in report.upper():
        color = 0xff0000 # Red
        
    # Build the rich embed
    last_price = float(ohlcv.iloc[-1]["close"])
    vwap_val = metrics.get("VWAP", 0.0)
    rsi_val = metrics.get("RSI_14", 0.0)
    atr_val = metrics.get("ATR_14", 0.0)
    macd_val = metrics.get("MACD_Hist", 0.0)
    
    embed = discord.Embed(
        title=f"📊 Dara's Deep Dive Analysis: {target}",
        description=report,
        color=color,
        timestamp=datetime.datetime.utcnow()
    )
    embed.add_field(name="Current Price", value=f"${last_price:,.4f}", inline=True)
    embed.add_field(name="VWAP (20)", value=f"${vwap_val:,.4f}", inline=True)
    embed.add_field(name="RSI (14)", value=f"{rsi_val:.2f}", inline=True)
    embed.add_field(name="ATR (14)", value=f"{atr_val:.4f}", inline=True)
    embed.add_field(name="Funding Rate", value=str(funding_rate), inline=True)
    embed.add_field(name="Open Interest", value=str(open_interest), inline=True)
    embed.add_field(name="MACD Hist", value=f"{macd_val:.4f}", inline=True)
    
    embed.set_footer(text="Quantitative Intelligence Bot | Antigravity")
    
    return embed, None

@bot.command(name='deepdive', help='Ask Dara for a deep dive analysis on a specific symbol')
async def deepdive(ctx, symbol: str):
    await ctx.send(f"🔍 Dara is running a deep quantitative analysis on **{symbol.upper()}**... Please wait.")
    try:
        embed, err_msg = await asyncio.to_thread(fetch_and_analyze, symbol)
        if err_msg:
            await ctx.send(content=err_msg)
        else:
            await ctx.send(embed=embed)
    except Exception as e:
        await ctx.send(f"❌ Analysis failed: {e}")

@bot.tree.command(name='deepdive', description='Request Dara\'s deep-dive quantitative analysis on a symbol')
@app_commands.describe(symbol='The trading pair symbol (e.g. BTC, ETH, SOL)')
async def deepdive_slash(interaction: discord.Interaction, symbol: str):
    await interaction.response.defer()
    try:
        embed, err_msg = await asyncio.to_thread(fetch_and_analyze, symbol)
        if err_msg:
            await interaction.followup.send(content=err_msg)
        else:
            await interaction.followup.send(embed=embed)
    except Exception as e:
        await interaction.followup.send(content=f"❌ Analysis failed: {e}")

if __name__ == "__main__":
    bot.run(TOKEN)
