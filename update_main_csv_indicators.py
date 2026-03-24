import pandas as pd
import pandas_ta as ta
import os

def update_main_csv(file_path, start_line, end_line):
    if not os.path.exists(file_path):
        print(f"Error: {file_path} not found.")
        return

    print(f"Reading {file_path}...")
    # Read the file
    df = pd.read_csv(file_path)
    
    # Cache the original columns to preserve 'signal' and other text
    original_data = df.copy()

    # Convert datetime for pandas-ta
    df['datetime'] = pd.to_datetime(df['datetime'])
    
    print("Calculating indicators for the entire series...")
    # RSI-2
    df['rsi2_new'] = ta.rsi(df['close'], length=2)
    # ADX-14
    adx_df = ta.adx(df['high'], df['low'], df['close'], length=14)
    if not adx_df.empty:
        df['adx14_new'] = adx_df.iloc[:, 0]
    else:
        df['adx14_new'] = 0.0
    # SMA-5
    df['sma5_new'] = ta.sma(df['close'], length=5)
    # EMA-20
    df['ema20_new'] = ta.ema(df['close'], length=20)
    # SMA-100
    df['sma100_new'] = ta.sma(df['close'], length=100)

    # Fill NaNs with 0.0
    df.fillna(0.0, inplace=True)

    # Line numbers in the CSV view are usually 1-indexed.
    # Pandas DataFrame is 0-indexed.
    # CSV Header is row 0 in many views, but pandas skips it by default.
    # If line 799 in view_file is line 798 in DF (assuming line 1 is header).
    # Let's verify line matching by looking at a row.
    # Line 799 in the snippet: 2026-03-19 10:40:00,23461.0...
    
    # We will update rows where 'rsi2', 'adx14' etc are currently 0.0 or specifically the range.
    # But to be precise, I'll use the indices corresponding to lines 799-856.
    # Line 1 is header. Line 2 is index 0.
    # Line 799 is index 797.
    # Line 856 is index 854.
    
    start_idx = start_line - 2
    end_idx = end_line - 1 # inclusive range for slicing would be start_idx:end_idx+1
    
    print(f"Updating indices {start_idx} to {end_idx-1}...")
    
    # Update the columns in original_data with rounding
    original_data.loc[start_idx:end_idx-1, 'rsi2'] = df.loc[start_idx:end_idx-1, 'rsi2_new'].round(2)
    original_data.loc[start_idx:end_idx-1, 'adx14'] = df.loc[start_idx:end_idx-1, 'adx14_new'].round(2)
    original_data.loc[start_idx:end_idx-1, 'sma5'] = df.loc[start_idx:end_idx-1, 'sma5_new'].round(2)
    original_data.loc[start_idx:end_idx-1, 'ema20'] = df.loc[start_idx:end_idx-1, 'ema20_new'].round(2)
    original_data.loc[start_idx:end_idx-1, 'sma100'] = df.loc[start_idx:end_idx-1, 'sma100_new'].round(2)

    print(f"Saving updated CSV back to {file_path}...")
    original_data.to_csv(file_path, index=False)
    print("Done!")

if __name__ == "__main__":
    csv_file = r'd:\wamp64\www\git\projectmanagement\product-algo-trading\candlestick_2026.csv'
    # Lines 799-856
    update_main_csv(csv_file, 799, 856)
