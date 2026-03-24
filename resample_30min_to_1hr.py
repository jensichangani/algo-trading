import pandas as pd
import numpy as np
import os
from datetime import datetime, timedelta, time

# Config
INPUT_FILE = r'candlestick_2026_jan_march.csv'  # User should update this as needed
OUTPUT_FILE = r'candlestick_2026_jan_march_1hrs.csv'

def resample_data():
    print(f"Reading data from {INPUT_FILE}...")
    
    if not os.path.exists(INPUT_FILE):
        print(f"Error: {INPUT_FILE} not found. Please ensure the file exists or update the INPUT_FILE variable.")
        return
    
    try:
        # Load Data
        df = pd.read_csv(INPUT_FILE)
        
        # Parse Dates
        date_col = 'date' if 'date' in df.columns else 'datetime'
        df['datetime'] = pd.to_datetime(df[date_col], format='mixed', dayfirst=False)
        df.set_index('datetime', inplace=True)
        df.sort_index(inplace=True)
        
        print(f"Loaded {len(df)} 30-min candles.")
        
        # List to store resampled candles
        resampled_rows = []
        
        # Group by Date
        grouped = df.groupby(df.index.date)
        
        for date_obj, day_data in grouped:
            start_times = [
                time(9, 15),
                time(10, 15),
                time(11, 15),
                time(12, 15),
                time(13, 15),
                time(14, 15),
                time(15, 15)
            ]
            
            for i, START_TIME in enumerate(start_times):
                try:
                    current_slot_start = datetime.combine(date_obj, START_TIME)
                    
                    if i < len(start_times) - 1:
                        next_slot_start = datetime.combine(date_obj, start_times[i+1])
                    else:
                        next_slot_start = datetime.combine(date_obj, time(15, 30))
                        
                    mask = (day_data.index >= current_slot_start) & (day_data.index < next_slot_start)
                    candle_data = day_data[mask]
                    
                    if not candle_data.empty:
                        agg_candle = {
                            'datetime': current_slot_start.strftime('%Y-%m-%d %H:%M:%S'),
                            'open': candle_data['open'].iloc[0],
                            'high': candle_data['high'].max(),
                            'low': candle_data['low'].min(),
                            'close': candle_data['close'].iloc[-1],
                            'volume': candle_data['volume'].sum() if 'volume' in candle_data else 0,
                            'signal': 'no trade',
                            'rsi2': 0.0,
                            'adx14': 0.0,
                            'sma5': 0.0,
                            'ema20': 0.0,
                            'sma100': 0.0
                        }
                        resampled_rows.append(agg_candle)
                        
                except Exception as e:
                    print(f"Error processing {current_slot_start}: {e}")

        # Create DataFrame
        res_df = pd.DataFrame(resampled_rows)
        
        # Save to CSV
        res_df.to_csv(OUTPUT_FILE, index=False)
        print(f"Successfully saved {len(res_df)} 1-hour candles to {OUTPUT_FILE}")
        
    except Exception as e:
        print(f"CRITICAL ERROR: {e}")

if __name__ == "__main__":
    resample_data()
