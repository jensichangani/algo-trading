import requests
import pandas as pd

key = "NSE_FO%7C66691"

# Correct ranges based on actual data
ranges = [
    ("2026-01-27", "2026-02-26"),
    ("2026-02-27", "2026-03-27"),
]

all_candles = []
for from_d, to_d in ranges:
    url = f"https://api.upstox.com/v2/historical-candle/{key}/1minute/{to_d}/{from_d}"
    r = requests.get(url, headers={"Accept": "application/json"})
    candles = r.json().get('data', {}).get('candles', [])
    all_candles.extend(candles)
    print(f"{from_d} → {to_d}: {len(candles)} candles")

# Build DataFrame
df = pd.DataFrame(all_candles, columns=['datetime','open','high','low','close','volume','oi'])
df['datetime'] = pd.to_datetime(df['datetime'])
df = df.sort_values('datetime').drop_duplicates('datetime').reset_index(drop=True)

print(f"\nTotal : {len(df)} candles")
print(f"From  : {df['datetime'].iloc[0]}")
print(f"To    : {df['datetime'].iloc[-1]}")

# Save to CSV
df.to_csv("nifty_march2026_1min.csv", index=False)
print("Saved: nifty_march2026_1min.csv")