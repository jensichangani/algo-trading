import pandas as pd
import os

def convert_1m_to_5m(input_file, output_file):
    if not os.path.exists(input_file):
        print(f"Error: Input file {input_file} not found.")
        return

    print(f"Reading {input_file}...")
    df = pd.read_csv(input_file)

    # Convert datetime and strip timezone (+05:30)
    df['datetime'] = pd.to_datetime(df['datetime']).dt.tz_localize(None)

    # Drop indicator columns — they must be recalculated on 5-min data
    indicator_cols = ['signal', 'rsi2', 'adx14', 'sma5', 'ema20', 'sma100', 'oi']
    df.drop(columns=[c for c in indicator_cols if c in df.columns], inplace=True)

    # Set datetime as index
    df.set_index('datetime', inplace=True)

    # OHLCV aggregation rules only
    aggregation_rules = {
        'open'  : 'first',
        'high'  : 'max',
        'low'   : 'min',
        'close' : 'last',
        'volume': 'sum'
    }

    print("Resampling to 5-minute intervals...")
    df_5m = df.resample('5min', label='left', closed='left').agg(aggregation_rules)

    # Drop empty candles
    df_5m.dropna(subset=['open', 'close'], inplace=True)

    # Reset index
    df_5m.reset_index(inplace=True)

    print(f"Saving to {output_file}...")
    df_5m.to_csv(output_file, index=False)

    print(f"Done! {len(df_5m)} five-minute candles saved.")
    print(f"From : {df_5m['datetime'].iloc[0]}")
    print(f"To   : {df_5m['datetime'].iloc[-1]}")

if __name__ == "__main__":
    input_csv  = r'd:\wamp64\www\git\projectmanagement\product-algo-trading\nifty_march2026_1min.csv'
    output_csv = r'd:\wamp64\www\git\projectmanagement\product-algo-trading\nifty_march2026_5min.csv'

    convert_1m_to_5m(input_csv, output_csv)