import math
from scipy.stats import norm, linregress
import numpy as np

def calculate_greeks(S, K, T, r, sigma, option_type):
    """
    Calculates Delta, Gamma, and Theta for an option using Black-Scholes.
    
    S: Spot Price (Underlying)
    K: Strike Price
    T: Time to Expiration (in years) -> Days/365
    r: Risk-free rate (approx 0.07 for India)
    sigma: Implied Volatility (IV) - Get this from broker API (e.g., 0.20 for 20%)
    option_type: 'call' or 'put' (case insensitive)
    
    Returns:
        delta, gamma, theta (daily)
    """
    if option_type is None: return 0,0,0

    # Ensure inputs are float
    try:
        S, K, T, r, sigma = float(S), float(K), float(T), float(r), float(sigma)
    except:
        return 0,0,0

    # Handle edge case where T is 0 (Expiry day) or negative
    if T <= 0.0001: 
        # On expiry, delta is 0 or 1 (or -1) based on moneyness
        if option_type.lower().startswith('c'):
            return (1.0 if S > K else 0.0), 0.0, 0.0
        else:
            return (-1.0 if S < K else 0.0), 0.0, 0.0

    d1 = (np.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * np.sqrt(T))
    d2 = d1 - sigma * np.sqrt(T)

    # DELTA CALCULATION
    if option_type.lower().startswith('c'):
        delta = norm.cdf(d1)
        theta = (- (S * norm.pdf(d1) * sigma) / (2 * np.sqrt(T)) 
                 - r * K * np.exp(-r * T) * norm.cdf(d2))
    else:
        delta = -norm.cdf(-d1)
        theta = (- (S * norm.pdf(d1) * sigma) / (2 * np.sqrt(T)) 
                 + r * K * np.exp(-r * T) * norm.cdf(-d2))
        
    # GAMMA CALCULATION (Same for Call & Put)
    gamma = norm.pdf(d1) / (S * sigma * np.sqrt(T))
    
    return delta, gamma, theta / 365.0  # Return daily theta

def get_rs_slope(stock_prices, nifty_series, window=50):
    """
    Calculates the Linear Regression Slope of the Relative Strength Ratio (Stock/Index).
    
    stock_prices: List or Series of stock closing prices
    nifty_series: List or Series of index closing prices (aligned)
    window: Lookback period
    
    Returns:
        slope (float)
    """
    try:
        # Convert to list if series
        if hasattr(stock_prices, 'tolist'): stock_prices = stock_prices.tolist()
        if hasattr(nifty_series, 'tolist'): nifty_series = nifty_series.tolist()

        if len(stock_prices) < window or len(nifty_series) < window:
            return 0.0
            
        # Get last 'window' days
        s_vals = np.array(stock_prices[-window:], dtype=float)
        n_vals = np.array(nifty_series[-window:], dtype=float)
        
        # Avoid division by zero
        with np.errstate(divide='ignore', invalid='ignore'):
            rs_series = s_vals / n_vals
            # Replace inf/nan with 0
            rs_series = np.nan_to_num(rs_series)
        
        # X axis is just time (0, 1, 2... window-1)
        x = np.arange(len(rs_series))
        y = rs_series
        
        # Calculate Slope
        slope, intercept, r_value, p_value, std_err = linregress(x, y)
        
        return slope
    except Exception as e:
        print(f"Error calculating RS Slope: {e}")
        return 0.0

def check_gap_strategy(today_open, today_low, today_high, today_close, prev_open, prev_high, prev_low, prev_close):
    """
    Evaluates Strategy 10: Gap-Fill Reversion.
    
    Returns:
        action (str): "SHORT", "LONG", or "NO_TRADE"
        entry_price (float)
        stop_loss (float)
        target (float)
    """
    try:
        # 1. GAP CALCULATION
        gap_val = today_open - prev_close
        if prev_close == 0: return "NO_TRADE", 0, 0, 0
        
        gap_pct = (gap_val / prev_close) * 100
        
        action = "NO_TRADE"
        entry_p = 0.0
        sl_p = 0.0
        tgt_p = 0.0
        
        # Filter 1: Gap Size (0.5% to 2.0%)
        if 0.5 < abs(gap_pct) < 2.0:
            
            # GAP UP CASE
            if gap_pct > 0:
                # Trap Check: Opened inside range (Below yesterday's High)
                if today_open < prev_high:
                    # Candle Color Check: First 5-min candle is RED (Close < Open)
                    if today_close < today_open:
                        action = "SHORT"
                        entry_p = today_low - 0.05 # Break of low
                        sl_p = today_high          # High of candle
                        tgt_p = prev_close      # Gap Fill
            
            # GAP DOWN CASE
            elif gap_pct < 0:
                # Trap Check: Opened inside range (Above yesterday's Low)
                if today_open > prev_low:
                    # Candle Color Check: First 5-min candle is GREEN (Close > Open)
                    if today_close > today_open:
                        action = "LONG"
                        entry_p = today_high + 0.05 # Break of high
                        sl_p = today_low            # Low of candle
                        tgt_p = prev_close       # Gap Fill
                        
        return action, entry_p, sl_p, tgt_p
    except:
        return "NO_TRADE", 0, 0, 0
