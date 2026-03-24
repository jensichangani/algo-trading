import pandas as pd
import pandas_ta as ta
import os
import sys
import re

def calculate_indicators(filename, warmup_file=None):
    if not os.path.exists(filename):
        print(f"Error: File {filename} not found.")
        return

    warmup_df = None
    if warmup_file and os.path.exists(warmup_file):
        print(f"Loading warm-up data from {warmup_file}...")
        warmup_df = pd.read_csv(warmup_file).tail(200)

    print(f"Reading {filename}...")
    df = pd.read_csv(filename)
    
    original_len = len(df)
    if warmup_df is not None:
        df = pd.concat([warmup_df, df], ignore_index=True)
        print(f"Chained data: {len(warmup_df)} rows from previous year added.")
    
    # Ensure correct columns exist
    required = ['open', 'high', 'low', 'close']
    if not all(col in df.columns for col in required):
        print(f"Error: File must contain {required} columns.")
        return

    print("Calculating indicators...")
    
    # 1. RSI 2
    df['rsi2'] = ta.rsi(df['close'], length=2)
    
    # 2. ADX 14
    adx_df = ta.adx(df['high'], df['low'], df['close'], length=14)
    if adx_df is not None:
        df['adx14'] = adx_df.iloc[:, 0]
    
    # 3. SMA 5
    df['sma5'] = ta.sma(df['close'], length=5)
    
    # 4. EMA 20
    df['ema20'] = ta.ema(df['close'], length=20)
    
    # 5. SMA 50
    df['sma50'] = ta.sma(df['close'], length=50)
    
    # 6. SMA 100
    df['sma100'] = ta.sma(df['close'], length=100)
    
    # Fill NaNs with 0 and round to 2 decimals
    cols_to_fix = ['rsi2', 'adx14', 'sma5', 'ema20', 'sma50', 'sma100']
    for col in cols_to_fix:
        if col in df.columns:
            df[col] = df[col].fillna(0).round(2)
        else:
            df[col] = 0.0


    # Remove warm-up rows before saving
    if warmup_df is not None:
        df = df.iloc[-original_len:]

    # Save back to CSV
    df.to_csv(filename, index=False)
    print(f"Success! Updated indicators in {filename}")
    print(f"New Columns: {df.columns.tolist()}")

def get_previous_year_file(current_file):
    """
    Attempts to find the previous year's file.
    Example: candlestick_2022_1hrs.csv -> candlestick_2021_1hrs.csv
    """
    match = re.search(r'candlestick_(\d{4})_1hrs\.csv', current_file)
    if match:
        year = int(match.group(1))
        prev_file = current_file.replace(str(year), str(year - 1))
        if os.path.exists(prev_file):
            return prev_file
    return None

if __name__ == "__main__":
    target_file = 'candlestick_2021_1hrs.csv'
    if len(sys.argv) > 1:
        target_file = sys.argv[1]
    
    prev_year_file = get_previous_year_file(target_file)
    calculate_indicators(target_file, warmup_file=prev_year_file)
