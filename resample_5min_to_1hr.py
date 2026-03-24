import pandas as pd
import numpy as np
import os
from datetime import datetime, timedelta, time

# Config
INPUT_FILE = r'candlestick_2021.csv'
OUTPUT_FILE = r'candlestick_2021_1hrs.csv'

def resample_data():
    print(f"Reading data from {INPUT_FILE}...")
    
    try:
        # Load Data
        df = pd.read_csv(INPUT_FILE)
        
        # Parse Dates - Handle mixed formats (DD-MM-YYYY, YYYY-MM-DD, etc.)
        date_col = 'date' if 'date' in df.columns else 'datetime'
        df['datetime'] = pd.to_datetime(df[date_col], format='mixed', dayfirst=False)
        df.set_index('datetime', inplace=True)
        df.sort_index(inplace=True)
        
        print(f"Loaded {len(df)} 5-min candles.")
        print(f"Date Range: {df.index.min()} to {df.index.max()}")
        
        # List to store resampled candles
        resampled_rows = []
        
        # Group by Date to handle each trading day separately
        grouped = df.groupby(df.index.date)
        
        print("Resampling...")
        
        for date_obj, day_data in grouped:
            # filters for market hours just in case, though data seems clean
            day_str = date_obj.strftime('%Y-%m-%d')
            
            # Define exact start times for 1-hour candles starting 9:15
            # 09:15, 10:15, 11:15, 12:15, 13:15, 14:15, 15:15
            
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
                        # Full Hour Candle
                        next_slot_start = datetime.combine(date_obj, start_times[i+1])
                    else:
                        # Last Candle (15:15 - 15:30)
                        next_slot_start = datetime.combine(date_obj, time(15, 30))
                        
                    # Filter data for this window
                    # Logic: We want candles that START at 'current_slot_start' or after, 
                    #        but BEFORE 'next_slot_start'.
                    #        The 5-min candle at 09:15 represents 09:15-09:20. It belongs to 09:15-10:15 bar.
                    #        The 5-min candle at 10:10 represents 10:10-10:15. It belongs to 09:15-10:15 bar.
                    #        The 5-min candle at 10:15 represents 10:15-10:20. It belongs to 10:15-11:15 bar.
                    
                    mask = (day_data.index >= current_slot_start) & (day_data.index < next_slot_start)
                    candle_data = day_data[mask]
                    
                    if not candle_data.empty:
                        agg_candle = {
                            'date': current_slot_start.strftime('%Y-%m-%d %H:%M'),
                            'open': candle_data['open'].iloc[0],
                            'high': candle_data['high'].max(),
                            'low': candle_data['low'].min(),
                            'close': candle_data['close'].iloc[-1],
                            'volume': candle_data['volume'].sum() if 'volume' in candle_data else 0
                        }
                        resampled_rows.append(agg_candle)
                        
                except Exception as e:
                    print(f"Error processing {current_slot_start}: {e}")

        # Create DataFrame
        res_df = pd.DataFrame(resampled_rows)
        
        # Save to CSV
        res_df.to_csv(OUTPUT_FILE, index=False)
        print(f"Successfully saved {len(res_df)} 1-hour candles to {OUTPUT_FILE}")
        
        # Validation
        print("\n--- VALIDATION ---")
        print("First 5 Rows:")
        print(res_df.head().to_string())
        
        if not res_df.empty:
            first_open = res_df.iloc[0]['open']
            original_first_open = df.iloc[0]['open']
            print(f"\nCheck Start 09:15: {res_df.iloc[0]['date']}")
            print(f"First Open Logic: {first_open} (Resampled) vs {original_first_open} (Original) -> {'MATCH' if first_open == original_first_open else 'MISMATCH'}")
            
    except Exception as e:
        print(f"CRITICAL ERROR: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    resample_data()
