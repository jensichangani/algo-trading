import requests
import pandas as pd
import json
import gzip
import time
from datetime import datetime, timedelta

# ── STEP 1: Get all Nifty Futures instrument keys ──────────────────────────
print("Downloading instruments file...")
url = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
r = requests.get(url)
instruments = json.loads(gzip.decompress(r.content))

# Filter Nifty Futures only
nifty_futures = [
    x for x in instruments
    if x.get('segment') == 'NSE_FO'
    and x.get('instrument_type') == 'FUT'
    and x.get('name') == 'NIFTY'
]

print(f"Found {len(nifty_futures)} Nifty Futures contracts:")
for f in sorted(nifty_futures, key=lambda x: x['expiry']):
    expiry = datetime.fromtimestamp(f['expiry'] / 1000).strftime('%Y-%m-%d')
    print(f"  Key: {f['instrument_key']}  Expiry: {expiry}  Symbol: {f['trading_symbol']}")