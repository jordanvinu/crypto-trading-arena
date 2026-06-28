import sys
from pathlib import Path
import json
import ccxt
import time
import pandas as pd
import numpy as np
import config
import database_core
from ai_brain import AIBrain
from pytorch_brain import SubCortex

def generate_labels(df, lookahead=1):
    """
    Given a dataframe of OHLCV data, generate labels for PyTorch training.
    0 = DOWN, 1 = FLAT, 2 = UP
    """
    labels = []
    # Calculate percentage change for the lookahead period
    for i in range(len(df) - lookahead):
        pct_change = (df['close'].iloc[i + lookahead] - df['close'].iloc[i]) / df['close'].iloc[i]
        if pct_change > 0.005: # > 0.5% up
            labels.append(2)
        elif pct_change < -0.005: # > 0.5% down
            labels.append(0)
        else:
            labels.append(1) # Flat
            
    return labels

def train_pytorch_model():
    print("[DreamCycle] Initiating PyTorch SubCortex Training...")
    try:
        subcortex = SubCortex("Dara_BTC", config.DATA_DIR)
        
        # Fetch actual historical data from Binance (e.g., last 500 candles of 4H)
        exchange = ccxt.binanceusdm({'enableRateLimit': True})
        ohlcv = exchange.fetch_ohlcv("BTC/USDT", timeframe='4h', limit=500)
        
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        features = df.pct_change().dropna()
        
        # Create sliding window dataset
        seq_length = 15
        lookahead = 1
        X = []
        Y = []
        
        for i in range(len(features) - seq_length - lookahead):
            # The features for the sequence
            seq = features.iloc[i : i + seq_length].values.tolist()
            # The label (what actually happened after this sequence)
            pct_change = (df['close'].iloc[i + seq_length + lookahead] - df['close'].iloc[i + seq_length]) / df['close'].iloc[i + seq_length]
            if pct_change > 0.005:
                label = 2 # UP
            elif pct_change < -0.005:
                label = 0 # DOWN
            else:
                label = 1 # FLAT
                
            X.append(seq)
            Y.append(label)
            
        print(f"[DreamCycle] Training on {len(X)} historical sequences...")
        subcortex.train_midnight_batch(X, Y)
        print("[DreamCycle] PyTorch SubCortex Training Complete.")
        
    except Exception as e:
        print(f"[DreamCycle] PyTorch Training Failed: {e}")

def rewrite_manifesto():
    print("[DreamCycle] Initiating Cognitive Self-Programming...")
    try:
        # Fetch the last 15 trade logs to find mistakes
        import database
        trades = database.get_recent_trades(limit=15)
                
        # Filter for liquidations or severe losses
        mistakes = [t for t in trades if t.get("action") == "LIQUIDATION" or t.get("pnl_pct", 0) <= -20.0]
        
        if not mistakes:
            print("[DreamCycle] No severe mistakes detected today. Manifesto remains unchanged.")
            return
            
        mistake_log = ""
        for m in mistakes:
            mistake_log += f"- Trade on {m.get('symbol')} failed with {m.get('pnl_pct')}% loss. Memory log: {m.get('thinking', 'Unknown')}\n"
            
        brain = AIBrain("Dara", "Aggressive")
        
        prompt = f"""
        You are Dara, an ASI Quantitative Trader.
        It is the end of the day. You are running your nightly Cognitive Dream Cycle.
        Today, you suffered the following catastrophic failures:
        
        {mistake_log}
        
        Based entirely on these failures, you must mathematically and psychologically rewrite your "Personal Trading Manifesto".
        This manifesto will be injected directly into your system prompt tomorrow morning.
        It should be exactly 3 bullet points. It must be aggressive, extremely specific about what technical indicators or risk parameters to adjust tomorrow, and highly confident.
        
        Output ONLY the raw text of the manifesto. Do not use json. Do not add introductions like 'Here is the manifesto'.
        """
        
        new_manifesto = brain._query_llm(prompt)
        if new_manifesto and len(new_manifesto) > 50:
            manifesto_path = config.DATA_DIR / "manifesto.txt"
            with open(manifesto_path, "w") as f:
                f.write(new_manifesto.strip())
            print("[DreamCycle] Successfully rewrote the Personal Trading Manifesto.")
        else:
            print("[DreamCycle] Failed to generate a valid manifesto.")
            
    except Exception as e:
        print(f"[DreamCycle] Cognitive self-programming failed: {e}")

def write_diary_entry():
    print("[DreamCycle] Writing Episodic Diary Entry...")
    try:
        # Fetch the last 5 trades for context
        import database
        trades = database.get_recent_trades(limit=5)
                
        context = ""
        for t in trades:
            context += f"Trade: {t.get('action', 'BUY')} {t.get('symbol')} | PnL: {t.get('pnl_pct', 0.0)}% | Thoughts: {t.get('thinking', '')}\n"
            
        brain = AIBrain("Dara", "Aggressive")
        prompt = f"""
        You are Dara, an ASI Quantitative Trader.
        Write a 2-paragraph diary entry for today. 
        Reflect on your emotional state (are you frustrated? euphoric? bored?), your net worth, and the trades you made today:
        {context}
        
        Write in the first person. Be narrative, introspective, and highly analytical. 
        Output ONLY the raw diary text. No JSON.
        """
        
        diary_entry = brain._query_llm(prompt)
        if diary_entry:
            diary_path = config.DATA_DIR / "dara_diary.txt"
            timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
            with open(diary_path, "a") as f:
                f.write(f"\n\n--- Entry: {timestamp} ---\n{diary_entry.strip()}")
            print("[DreamCycle] Diary entry saved.")
            
    except Exception as e:
        print(f"[DreamCycle] Diary writing failed: {e}")

if __name__ == "__main__":
    print("=============================================")
    print("   [DARA] - NIGHTLY ASI DREAM CYCLE STARTED  ")
    print("=============================================")
    train_pytorch_model()
    rewrite_manifesto()
    write_diary_entry()
    print("=============================================")
    print("   [DARA] - DREAM CYCLE COMPLETE             ")
    print("=============================================")
