import pandas as pd
from datetime import time
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class TradingConfig:
    """Central configuration for trading parameters."""
    MODE = 'LIVE'
    CANDLE_INTERVAL = 5 # minutes
    MARKET_OPEN_TIME = time(9, 15)
    MARKET_CLOSE_TIME = time(15, 30)
    MARKET_BUY_START_TIME = time(9, 30)
    MARKET_BUY_END_TIME = time(14, 45)
    MARKET_SQUARE_OFF_TIME = time(15, 20)
    
    # Load dynamic config
    import json
    _BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    _CONFIG_PATH = os.path.join(_BASE_DIR, 'config', 'config.json')
    try:
        with open(_CONFIG_PATH) as f:
            _CONF = json.load(f)
            IS_ORDER_PLACE = _CONF.get('is_order_place', False)
    except:
        IS_ORDER_PLACE = False

    # Files (Dynamic Mode & Date-Based)
    @staticmethod
    def get_candle_file(date_str=None):
        from datetime import datetime
        if not date_str:
            date_str = datetime.now().strftime("%Y-%m-%d")
        
        # DATE BASED: return f'candlestick_{date_str}.csv'
        return f'candlestick_{date_str[:4]}.csv' # <--- YEAR BASED (Active)

    @staticmethod
    def get_1hr_candle_file(date_str=None):
        from datetime import datetime
        if not date_str:
            date_str = datetime.now().strftime("%Y-%m-%d")
        
        return f'candlestick_{date_str[:4]}_1hrs.csv' # <--- YEAR BASED (Active)
        
    @staticmethod
    def get_trade_file(date_str=None):
        from datetime import datetime
        if not date_str:
            date_str = datetime.now().strftime("%Y-%m-%d")
            
        # DATE BASED: return f'trade_{date_str}.csv'
        return f'trade_{date_str[:4]}.csv' # <--- YEAR BASED (Active)

    @staticmethod
    def get_1hr_trade_file(date_str=None):
        from datetime import datetime
        if not date_str:
            date_str = datetime.now().strftime("%Y-%m-%d")
            
        return f'trade_{date_str[:4]}_1hr.csv'

    # Get the absolute path of the directory where database.py is located
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

    # Build the absolute path to the config file
    CONFIG_PATH = os.path.join(BASE_DIR, 'config', 'upstox-api-key.json')

    
    # Trading
    QUANTITY = int(os.getenv("TRADING_QUANTITY", 65*5))
    BROKERAGE = int(os.getenv("TRADING_BROKERAGE", 2500))
    INSTRUMENT_TOKEN = os.getenv("TRADING_INSTRUMENT_TOKEN", "NSE_FO|51714") # Dynamic based on Nifty Futures Expiry
    SYMBOL_NAME = os.getenv("TRADING_SYMBOL_NAME", "NIFTY FUT 30 MAR 26 · 5 · NSE")
    
    # WhatsApp API
    WHATSAPP_URL = "https://www.vedikin.com/wa-schedule-message/schedule-message/"
    WHATSAPP_PHONE = "917698555774"

class StrategyEngine:
    """Dynamic execution engine for rule-based strategies."""
    
    @staticmethod
    def get_signal(candles):
        """Redirecting to Direct SQL based evaluation for consistency."""
        from database import get_strategy_signal
        return get_strategy_signal(candles)