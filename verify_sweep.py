import pandas as pd
import numpy as np
from datetime import datetime
import logging

def build_market_context_sim(candles):
    df = pd.DataFrame(candles)
    df.columns = [c.lower() for c in df.columns]
    
    curr = df.iloc[-1]
    
    # 1. TIME AND DAILY BENCHMARKS
    raw_time = curr.get('time') or curr.get('datetime')
    if isinstance(raw_time, str):
        dt = pd.to_datetime(raw_time)
    else:
        dt = datetime.fromtimestamp(raw_time)
    
    # Normalize df['datetime']
    target_time_col = next((c for c in df.columns if c.lower() in ['datetime', 'time', 'date']), None)
    if target_time_col:
        df['datetime'] = pd.to_datetime(df[target_time_col], format='mixed', dayfirst=False, errors='coerce')
    else:
        df['datetime'] = pd.to_datetime(df.index)

    curr_date = dt.date()
    print(f"Current Date: {curr_date}")
    
    # TODAY BENCHMARKS
    today_df = df[df['datetime'].dt.date == curr_date]
    print(f"Today Candles: {len(today_df)}")
    
    # PREV DAYS
    prev_days_df = df[df['datetime'].dt.date < curr_date]
    print(f"Prev Days Candles: {len(prev_days_df)}")
    
    if not prev_days_df.empty:
        last_trading_day = prev_days_df['datetime'].dt.date.max()
        last_day_df = prev_days_df[prev_days_df['datetime'].dt.date == last_trading_day]
        p_low = float(last_day_df['low'].min())
        print(f"Last Trading Day: {last_trading_day}")
        print(f"Daily Prev Low: {p_low}")
        return p_low
    else:
        print("Prev days empty!")
        return 0

# Test Case 1: Standard dates
candles = [
    {'datetime': '2026-03-18 15:15:00', 'low': 100}, # Yesterday
    {'datetime': '2026-03-19 09:15:00', 'low': 110}, # Today
    {'datetime': '2026-03-19 09:30:00', 'low': 105}
]
print("--- Test Standard ---")
build_market_context_sim(candles)

# Test Case 2: Numeric timestamps (UTC vs Local)
# Assume System is UTC. IST 9:15 AM = 03:45 UTC
ist_915 = 1773911100 # Thursday, March 19, 2026 9:15:00 AM IST
ist_prev_1515 = 1773846300 # Wednesday, March 18, 2026 3:15:00 PM IST

candles_num = [
    {'time': ist_prev_1515, 'low': 200},
    {'time': ist_915, 'low': 210}
]
print("\n--- Test Numeric (Timestamp) ---")
build_market_context_sim(candles_num)

# Test Case 3: Mixed Parsing?
# What if dates are DD-MM-YYYY in the source?
candles_mixed = [
    {'datetime': '18-03-2026 15:15:00', 'low': 300},
    {'datetime': '19-03-2026 09:15:00', 'low': 310}
]
print("\n--- Test Mixed Dates ---")
build_market_context_sim(candles_mixed)
