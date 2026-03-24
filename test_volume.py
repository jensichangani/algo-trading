import json
import time
from datetime import datetime, timedelta

# Import the strategy script (ensure it doesn't auto-start the live bot)
import upstox_strategy

# Patch is_market_open to always be True for our test
upstox_strategy.is_market_open = lambda ts: True

print("--- Testing Volume Data Processing ---")

# Let's create timestamps that simulate crossing a 5-minute boundary
now = datetime.now()
# Start of a 5-minute candle
candle_start = now.replace(minute=(now.minute // 5) * 5, second=0, microsecond=0)

ts1 = int(candle_start.timestamp() * 1000)
ts2 = int((candle_start + timedelta(minutes=2)).timestamp() * 1000)
ts3 = int((candle_start + timedelta(minutes=5)).timestamp() * 1000) # Crosses the boundary to close the first candle

# Tick 1: Start of candle, cumulative volume from Upstox is 10050.
msg1 = {
    "currentTs": str(ts1),
    "feeds": {
        "NSE_FO|12345": {
            "ff": {
                "marketFF": {"v": 10050}
            },
            "ltpc": {"ltp": 25000.0}
        }
    }
}

# Tick 2: Mid-candle, cumulative volume goes up to 10150 (traded 100 quantity).
msg2 = {
    "currentTs": str(ts2),
    "feeds": {
        "NSE_FO|12345": {
            "ff": {
                "marketFF": {"v": 10150}
            },
            "ltpc": {"ltp": 25010.5}
        }
    }
}

# Tick 3: Starts NEW candle, closing the previous one. Cumulative volume is now 10200
msg3 = {
    "currentTs": str(ts3),
    "feeds": {
        "NSE_FO|12345": {
            "ff": {
                "marketFF": {"v": 10200}
            },
            "ltpc": {"ltp": 25020.0}
        }
    }
}

print("\nSending Tick 1 (Start Volume: 10050)...")
upstox_strategy.on_message(json.dumps(msg1))
print("Current Candlestick State:", upstox_strategy.current_candlestick)

print("\nSending Tick 2 (Mid-candle Volume: 10150)...")
upstox_strategy.on_message(json.dumps(msg2))
print("Current Candlestick State:", upstox_strategy.current_candlestick)

print("\nSending Tick 3 (New Candle, closes previous)...")
upstox_strategy.on_message(json.dumps(msg3))
print("Current Candlestick State:", upstox_strategy.current_candlestick)

print("\nLast closed candlestick added to history:", upstox_strategy.candlestick_data[-1] if upstox_strategy.candlestick_data else "None")
