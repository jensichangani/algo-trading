import json
import csv
import pandas as pd
from datetime import datetime

INPUT_FILE = 'response.json'
OUTPUT_FILE = 'candlestick_2026_jan_march.csv'

def convert_json_to_csv():
    print(f"Reading {INPUT_FILE}...")
    with open(INPUT_FILE, 'r') as f:
        data = json.load(f)
    
    candles = data['data']['candles']
    
    # Format of response.json candles: [timestamp, open, high, low, close, volume, oi]
    # Format of candlestick_2026.csv headers: 
    # datetime,open,high,low,close,volume,signal,rsi2,adx14,sma5,ema20,sma100
    
    rows = []
    for candle in candles:
        # Parse ISO timestamp 2026-03-12T15:15:00+05:30
        ts_iso = candle[0]
        # Remove timezone offset for simplicity if not needed, or parse properly
        ts = datetime.fromisoformat(ts_iso).strftime('%Y-%m-%d %H:%M:%S')
        
        rows.append({
            'datetime': ts,
            'open': candle[1],
            'high': candle[2],
            'low': candle[3],
            'close': candle[4],
            'volume': float(candle[5]),
            'signal': 'no trade',
            'rsi2': 0.0,
            'adx14': 0.0,
            'sma5': 0.0,
            'ema20': 0.0,
            'sma100': 0.0
        })
    
    # Sort by datetime ascending
    rows.sort(key=lambda x: x['datetime'])
    
    # Write to CSV
    fieldnames = ['datetime', 'open', 'high', 'low', 'close', 'volume', 'signal', 'rsi2', 'adx14', 'sma5', 'ema20', 'sma100']
    
    with open(OUTPUT_FILE, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
        
    print(f"Successfully converted {len(rows)} entries to {OUTPUT_FILE}")

if __name__ == "__main__":
    convert_json_to_csv()
