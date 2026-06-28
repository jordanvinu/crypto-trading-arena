import pandas as pd
import numpy as np

def calculate_quantitative_metrics(df: pd.DataFrame) -> dict:
    """
    Calculates institutional trading metrics from OHLCV DataFrame.
    Expects columns: ['timestamp', 'open', 'high', 'low', 'close', 'volume']
    Returns a dictionary of technical indicators.
    """
    if df is None or len(df) < 20:
        return {}
        
    try:
        metrics = {}
        
        # Ensure correct types
        df['close'] = df['close'].astype(float)
        df['high'] = df['high'].astype(float)
        df['low'] = df['low'].astype(float)
        df['open'] = df['open'].astype(float)
        df['volume'] = df['volume'].astype(float)

        # 1. RSI (14)
        delta = df['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        metrics['RSI_14'] = float(rsi.iloc[-1])

        # 2. MACD (12, 26, 9)
        ema12 = df['close'].ewm(span=12, adjust=False).mean()
        ema26 = df['close'].ewm(span=26, adjust=False).mean()
        macd_line = ema12 - ema26
        signal_line = macd_line.ewm(span=9, adjust=False).mean()
        metrics['MACD_Line'] = float(macd_line.iloc[-1])
        metrics['MACD_Signal'] = float(signal_line.iloc[-1])
        metrics['MACD_Hist'] = float(macd_line.iloc[-1] - signal_line.iloc[-1])

        # 3. Bollinger Bands (20, 2)
        sma20 = df['close'].rolling(window=20).mean()
        std20 = df['close'].rolling(window=20).std()
        metrics['BB_Upper'] = float((sma20 + (std20 * 2)).iloc[-1])
        metrics['BB_Lower'] = float((sma20 - (std20 * 2)).iloc[-1])
        metrics['BB_Middle'] = float(sma20.iloc[-1])

        # 4. ATR (14)
        high_low = df['high'] - df['low']
        high_close = np.abs(df['high'] - df['close'].shift())
        low_close = np.abs(df['low'] - df['close'].shift())
        ranges = pd.concat([high_low, high_close, low_close], axis=1)
        true_range = np.max(ranges, axis=1)
        atr = true_range.rolling(14).mean()
        metrics['ATR_14'] = float(atr.iloc[-1])

        # 5. VWAP (Volume Weighted Average Price)
        typical_price = (df['high'] + df['low'] + df['close']) / 3
        df['vwap_num'] = typical_price * df['volume']
        vwap = df['vwap_num'].sum() / df['volume'].sum() if df['volume'].sum() > 0 else df['close'].iloc[-1]
        metrics['VWAP'] = float(vwap)

        # 6. Fair Value Gaps (FVG) Detection (Last 5 candles)
        # Bullish FVG: Low of candle 3 is higher than High of candle 1
        # Bearish FVG: High of candle 3 is lower than Low of candle 1
        fvg = "None"
        if len(df) >= 3:
            for i in range(-3, 0): # Look at recent 3 setups
                c1_high = df['high'].iloc[i-2]
                c1_low = df['low'].iloc[i-2]
                c3_high = df['high'].iloc[i]
                c3_low = df['low'].iloc[i]
                
                if c3_low > c1_high:
                    gap_size = c3_low - c1_high
                    if gap_size > (atr.iloc[i] * 0.5): # Ensure it's a significant gap
                        fvg = f"Bullish FVG support at {c1_high:.4f} - {c3_low:.4f}"
                elif c3_high < c1_low:
                    gap_size = c1_low - c3_high
                    if gap_size > (atr.iloc[i] * 0.5):
                        fvg = f"Bearish FVG resistance at {c3_high:.4f} - {c1_low:.4f}"
        metrics['Recent_FVG'] = fvg

        # 7. Fibonacci Retracements (Last 100 periods)
        recent_high = df['high'].rolling(window=100, min_periods=20).max().iloc[-1]
        recent_low = df['low'].rolling(window=100, min_periods=20).min().iloc[-1]
        fib_range = recent_high - recent_low
        metrics['Fib_0.618'] = float(recent_high - (fib_range * 0.618))
        metrics['Fib_0.500'] = float(recent_high - (fib_range * 0.500))
        metrics['Fib_0.382'] = float(recent_high - (fib_range * 0.382))

        # 8. Choppiness Index (CHOP) - 14 period
        if len(df) >= 15:
            tr_sum = true_range.rolling(14).sum().iloc[-1]
            max_h14 = df['high'].rolling(14).max().iloc[-1]
            min_l14 = df['low'].rolling(14).min().iloc[-1]
            if max_h14 - min_l14 > 0:
                chop = 100 * np.log10(tr_sum / (max_h14 - min_l14)) / np.log10(14)
                metrics['Choppiness_Index'] = float(chop)
            else:
                metrics['Choppiness_Index'] = 50.0
        
        # 9. Volume Profile (Point of Control) - last 50 periods
        if len(df) >= 50:
            vol_df = df.iloc[-50:].copy()
            vol_df['price_bin'] = pd.cut(vol_df['close'], bins=10)
            vp = vol_df.groupby('price_bin', observed=False)['volume'].sum()
            if not vp.empty:
                poc_bin = vp.idxmax()
                metrics['Volume_POC'] = float(poc_bin.mid)
        
        # 10. Smart Money Order Blocks (OB) Detection
        ob = "None"
        if len(df) >= 10:
            for i in range(-10, -1):
                # Bullish OB: strong up move after a down candle
                if df['close'].iloc[i-1] < df['open'].iloc[i-1] and df['close'].iloc[i] > df['open'].iloc[i]:
                    displacement = df['close'].iloc[i] - df['open'].iloc[i]
                    if displacement > (atr.iloc[i] * 1.5):
                        ob = f"Bullish OB at {df['low'].iloc[i-1]:.4f}"
                # Bearish OB: strong down move after an up candle
                elif df['close'].iloc[i-1] > df['open'].iloc[i-1] and df['close'].iloc[i] < df['open'].iloc[i]:
                    displacement = df['open'].iloc[i] - df['close'].iloc[i]
                    if displacement > (atr.iloc[i] * 1.5):
                        ob = f"Bearish OB at {df['high'].iloc[i-1]:.4f}"
        metrics['Recent_OB'] = ob

        # 11. VPIN (Volume-Synchronized Probability of Informed Trading) - Approx via BVC
        vpin = 0.5
        if len(df) >= 50:
            import math
            price_changes = df['close'].diff().dropna()
            if not price_changes.empty:
                sigma_dp = float(price_changes.std())
                if sigma_dp > 0:
                    last_50 = df.iloc[-50:].copy()
                    last_50['dp'] = last_50['close'].diff().fillna(0)
                    last_50['buy_frac'] = last_50['dp'].apply(lambda x: 0.5 * (1 + math.erf((x / sigma_dp) / 1.41421356)))
                    last_50['buy_vol'] = last_50['volume'] * last_50['buy_frac']
                    last_50['sell_vol'] = last_50['volume'] * (1 - last_50['buy_frac'])
                    total_vol = float(last_50['volume'].sum())
                    if total_vol > 0:
                        imbalance = abs(float(last_50['buy_vol'].sum()) - float(last_50['sell_vol'].sum()))
                        vpin = imbalance / total_vol
        metrics['VPIN_Toxicity'] = float(vpin)

        # 12. Ornstein-Uhlenbeck (OU) Stochastic Process for Mean Reversion
        ou_theta = 0.0
        ou_z_score = 0.0
        if len(df) >= 100:
            log_prices = np.log(df['close'].iloc[-100:].replace(0, np.nan).dropna())
            if len(log_prices) > 50:
                X = log_prices.iloc[:-1].values
                Y = log_prices.iloc[1:].values - X
                
                b, a = np.polyfit(X, Y, 1)
                
                if b < 0:
                    ou_theta = -b
                    mu_log = -a / b
                    residuals = Y - (a + b * X)
                    sigma_e = np.std(residuals)
                    
                    if sigma_e > 0:
                        sigma_eq = sigma_e / np.sqrt(-2 * b)
                        current_log = log_prices.iloc[-1]
                        ou_z_score = (current_log - mu_log) / sigma_eq
                        
        metrics['OU_Theta'] = float(ou_theta)
        metrics['OU_Z_Score'] = float(ou_z_score)

        # 13. Probabilistic Regime Detection (GMM)
        regime = 1 # Default: Range
        if len(df) >= 100:
            try:
                from sklearn.mixture import GaussianMixture
                returns = df['close'].pct_change().fillna(0)
                volatility = returns.rolling(window=14).std().fillna(0)
                
                if len(returns) > 50:
                    X = np.column_stack((returns.values[-80:], volatility.values[-80:]))
                    gmm = GaussianMixture(n_components=3, random_state=42, n_init=1)
                    gmm.fit(X)
                    
                    means = gmm.means_
                    tail_idx = int(np.argmax(means[:, 1]))
                    
                    rem_idx = [i for i in range(3) if i != tail_idx]
                    if abs(means[rem_idx[0]][0]) > abs(means[rem_idx[1]][0]):
                        trend_idx = rem_idx[0]
                        range_idx = rem_idx[1]
                    else:
                        trend_idx = rem_idx[1]
                        range_idx = rem_idx[0]
                        
                    latest_pt = np.array([[returns.iloc[-1], volatility.iloc[-1]]])
                    probs = gmm.predict_proba(latest_pt)[0]
                    
                    regime_probs = {
                        0: probs[trend_idx],
                        1: probs[range_idx],
                        2: probs[tail_idx]
                    }
                    regime = max(regime_probs, key=regime_probs.get)
            except Exception as e:
                pass
                
        metrics['Probabilistic_Regime'] = int(regime)

        # Round all float values for clean JSON output
        for k, v in metrics.items():
            if isinstance(v, float):
                metrics[k] = round(v, 6)

        return metrics
    except Exception as e:
        print(f"[MetricsEngine] Error calculating metrics: {e}")
        return {}
