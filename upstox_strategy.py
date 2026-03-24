
import upstox_client
from upstox_client.rest import ApiException
import os
import json
import logging
import csv
import threading
import requests
import pandas as pd
import numpy as np
import time as time_module
from datetime import datetime, timedelta, time as dtime, timezone
from dotenv import load_dotenv
from flask import Flask, jsonify, send_from_directory, request
from flask_cors import CORS
import webbrowser
import sys
import ctypes
import time as time_module
import uuid

# --- MONKEY PATCH FOR UPSTOX SDK ---
# Upstox V3 WebSocket often requires 'Api-Version' header which is missing in some SDK versions.
import upstox_client.feeder.market_data_feeder_v3 as feeder_module
import websocket
import ssl
import threading

def patched_connect(self):
    if self.ws and self.ws.sock:
        return

    sslopt = {
        "cert_reqs": ssl.CERT_NONE,
        "check_hostname": False,
    }
    ws_url = "wss://api.upstox.com/v3/feed/market-data-feed"
    
    # Construct headers with both Auth and Api-Version
    auth_value = self.api_client.configuration.auth_settings().get("OAUTH2")["value"]
    headers = {
        'Authorization': auth_value,
        'Api-Version': '2.0'
    }
    
    logging.info(f"Connecting to Upstox WebSocket (v3) with Api-Version: 2.0")
    self.ws = websocket.WebSocketApp(ws_url,
                                     header=headers,
                                     on_open=self.on_open,
                                     on_message=self.on_message,
                                     on_error=self.on_error,
                                     on_close=self.on_close)

    threading.Thread(target=self.ws.run_forever,
                     kwargs={"sslopt": sslopt}).start()

# Apply the patch
feeder_module.MarketDataFeederV3.connect = patched_connect
# -----------------------------------

# Ensure Windows terminal supports emojis/UTF-8
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except AttributeError:
        # Fallback for older python versions if necessary
        pass

app = Flask(__name__, static_folder='.', template_folder='.')
CORS(app)

# Import isolated logic
from strategies import TradingConfig, StrategyEngine
from database import get_strategy_signal, get_active_strategies, get_all_strategies, update_strategy, add_strategy, delete_strategy, init_db
import market_math

# --- LOAD CONFIG ---
# Get the absolute path of the directory where database.py is located
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Build the absolute path to the config file
CONFIG_PATH = os.path.join(BASE_DIR, 'config', 'config.json')

with open(CONFIG_PATH) as f:
    APP_CONFIG = json.load(f)
    BASE_URL = APP_CONFIG.get('base_url')
    PORT = APP_CONFIG.get('port')

# --- LOGGING SETUP ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s', handlers=[
    logging.FileHandler("trading_bot.log", encoding='utf-8'),
    logging.StreamHandler()
])
# Suppress Flask/Werkzeug access logs to keep trading log clean
logging.getLogger('werkzeug').setLevel(logging.ERROR)

# --- GLOBAL VARIABLES ---
current_candlestick = None
last_candlestick_time = None
current_1hr_candlestick = None
last_1hr_candlestick_time = None
candlestick_data = [] 
hourly_candlestick_data = []
current_signal = "" # Track signal for the current candle
position = None
entry_price = 0
entry_time = None
trades = []
last_trade_candle = None
running = True
bot_thread = None
bot_stop_event = threading.Event()
access_token = None
access_token_timestamp = None
active_date = None
active_strategy_table = None # Track source table (strategies, strategies_v2, etc)
auth_event = threading.Event()
received_auth_code = None
login_url = None
active_strategies_cache = [] # Cache for live trading performance
active_basis = "" # Track basis for the active trade
candle_start_vtt = None # Track start volume for candlestick
candle_1hr_start_vtt = None # Track start volume for 1-hour candlestick
current_quantity = 0 # Track open quantity for partial exits
target_1_hit = False # Flag for Target 1 (50%) hit
trailing_sl = False # Flag to trail SL after T1
bot_trailing_enabled = False # Flag to check if current active strategy uses a trailing rule

# --- ASYNC BACKTEST TRACKING ---
BACKTEST_JOBS = {}
BACKTEST_LOCK = threading.Lock()

# --- ORDER TRACKING ---
active_entry_order_id = None
active_target_order_id = None
active_sl_order_id = None
orders_replaced_today = False

# --- ALERTING & NOTIFICATIONS ---
last_siren_time = 0
last_siren_timestamp = 0 # Unix TS for Client-side siren syncing

def play_siren():
    """Plays siren.mp3 using Windows Multimedia API with throttling."""
    global last_siren_time
    current_time = time_module.time()
    
    # Throttle to avoid continuous sound (30s cooldown)
    if current_time - last_siren_time < 30:
        return
        
    last_siren_time = current_time
    try:
        siren_path = os.path.join(BASE_DIR, 'siren.mp3')
        if os.path.exists(siren_path):
            logging.info(f"🔊 SYNCING SIREN TO UI (Backend Audio Disabled): {siren_path}")
            # Backend Audio Disabled as requested for verification
            # ctypes.windll.winmm.mciSendStringW(f'open "{siren_path}" type mpegvideo alias siren', None, 0, 0)
            # ctypes.windll.winmm.mciSendStringW('play siren from 0', None, 0, 0)
            
            # Stop the siren after 30 seconds
            # def stop_siren():
            #     ctypes.windll.winmm.mciSendStringW('stop siren', None, 0, 0)
            #     ctypes.windll.winmm.mciSendStringW('close siren', None, 0, 0)
            
            # threading.Timer(30.0, stop_siren).start()
        else:
            logging.warning(f"Siren file not found: {siren_path}")
            # Fallback to system beep if mp3 missing
            # ctypes.windll.kernel32.Beep(1000, 500)
    except Exception as e:
        logging.error(f"Failed to play siren: {e}")
    finally:
        global last_siren_timestamp
        last_siren_timestamp = time_module.time()

# --- AUTHENTICATION ---
def get_access_token():
    global access_token, login_url, received_auth_code
    
    try:
        UPSTOX_CONFIG_PATH = os.path.join(BASE_DIR, 'config', 'upstox-api-key.json')
        with open(UPSTOX_CONFIG_PATH) as f:
            creds = json.load(f)
            api_key = creds.get('api_key')
            api_secret = creds.get('api_secret')
            redirect_uri = creds.get('redirect_uri')
    except Exception as e:
        logging.error(f"Failed to load API credentials: {e}")
        return None

    login_url = f"https://api-v2.upstox.com/login/authorization/dialog?response_type=code&client_id={api_key}&redirect_uri={redirect_uri}"
    
    logging.info("Waiting for dashboard authentication...")
    auth_event.clear() # Ensure we wait for a fresh code
    # Wait for the UI to submit the code
    auth_event.wait() 
    
    auth_code = received_auth_code
    token_url = "https://api-v2.upstox.com/login/authorization/token"
    headers = {"Api-Version": "2.0", "Content-Type": "application/x-www-form-urlencoded"}
    data = {
        "code": auth_code,
        "client_id": api_key,
        "client_secret": api_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code"
    }
    
    try:
        response = requests.post(token_url, headers=headers, data=data)
        if response.status_code == 200:
            token = response.json()["access_token"]
            logging.info("Authentication Successful!")
            auth_event.clear() # Reset for future potential logins
            return token
        else:
            logging.error(f"Login failed: {response.text}")
            auth_event.clear() # Reset to allow retry
            return None
    except Exception as e:
        logging.error(f"Login error: {e}")
        return None

# --- NOTIFICATIONS ---
def send_whatsapp_message(message):
    """Sends a WhatsApp notification via the configured API."""
    return
    try:
        url = getattr(TradingConfig, 'WHATSAPP_URL', None)
        phone = getattr(TradingConfig, 'WHATSAPP_PHONE', None)
        
        if not url or not phone:
            logging.warning("WhatsApp config missing. Skipping notification.")
            return

        payload = {
            'phone_number': phone,
            'message': f"🤖 ALGO BOT ALERT\n\n{message}"
        }
        
        # Using a 10s timeout to avoid blocking the bot/streamer
        response = requests.post(url, json=payload, timeout=10)
        if response.status_code == 200:
            logging.info(f"WhatsApp Notification Sent: {message[:40]}...")
        else:
            logging.error(f"WhatsApp API Error: {response.status_code} - {response.text}")
            
    except Exception as e:
        logging.error(f"Failed to send WhatsApp message: {e}")

# --- UTILS for Robust Time Handling ---
def decode_ts(timestamp):
    """Converts timestamp (ms) to IST datetime accurately regardless of system time."""
    from pytz import timezone
    ist = timezone('Asia/Kolkata')
    dt_utc = datetime.fromtimestamp(int(timestamp) / 1000, tz=timezone('UTC'))
    return dt_utc.astimezone(ist).replace(tzinfo=None)

def get_next_candle_start_time(timestamp):
    dt = decode_ts(timestamp)
    market_open = datetime.combine(dt.date(), TradingConfig.MARKET_OPEN_TIME)
    if dt < market_open: return market_open
    minutes_since_open = (dt - market_open).total_seconds() / 60
    next_candle_number = int(minutes_since_open / TradingConfig.CANDLE_INTERVAL) + 1
    return market_open + timedelta(minutes=next_candle_number * TradingConfig.CANDLE_INTERVAL)

def get_next_1hr_candle_start_time(timestamp):
    """Calculates the end-time boundaries for standard NSE 1-hour candles starting 9:15."""
    dt = decode_ts(timestamp)
    date_obj = dt.date()
    # Boundaries: 10:15, 11:15, 12:15, 13:15, 14:15, 15:15, 15:30
    start_times = [
        dtime(10, 15),
        dtime(11, 15),
        dtime(12, 15),
        dtime(13, 15),
        dtime(14, 15),
        dtime(15, 15),
        dtime(15, 30)
    ]
    for t in start_times:
        boundary = datetime.combine(date_obj, t)
        if dt < boundary:
            return boundary
    return datetime.combine(date_obj, dtime(15, 30))

def is_market_open(timestamp):
    if TradingConfig.MODE == 'MOCK': return True
    dt = decode_ts(timestamp)
    market_open = datetime.combine(dt.date(), TradingConfig.MARKET_OPEN_TIME)
    market_close = datetime.combine(dt.date(), TradingConfig.MARKET_CLOSE_TIME)
    return market_open <= dt < market_close

# --- CANDLESTICK LOGIC ---
def write_candlestick_to_csv(candlestick):
    candle_file = TradingConfig.get_candle_file(active_date)
    file_exists = os.path.isfile(candle_file)
    try:
        with open(candle_file, mode='a', newline='') as file:
            fieldnames = ['datetime', 'open', 'high', 'low', 'close', 'volume', 'signal', 'rsi2', 'adx14', 'sma5', 'ema20', 'sma100']
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            if not file_exists: writer.writeheader()
            writer.writerow(candlestick)
    except Exception as e:
        logging.error(f"Failed to write candlestick: {e}")

def write_1hr_candlestick_to_csv(candlestick):
    candle_file = TradingConfig.get_1hr_candle_file(active_date)
    file_exists = os.path.isfile(candle_file)
    try:
        # Match resample_5min_to_1hr.py format: ['date', 'open', 'high', 'low', 'close', 'volume', 'rsi2', 'adx14', 'sma5', 'ema20', 'sma50']
        with open(candle_file, mode='a', newline='') as file:
            fieldnames = ['date', 'open', 'high', 'low', 'close', 'volume', 'signal', 'rsi2', 'adx14', 'sma5', 'ema20', 'sma100']
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            if not file_exists: writer.writeheader()
            # Map 'datetime' to 'date' for consistency
            row = {
                'date': candlestick['datetime'],
                'open': candlestick['open'],
                'high': candlestick['high'],
                'low': candlestick['low'],
                'close': candlestick['close'],
                'volume': candlestick['volume'],
                'signal': candlestick.get('signal', ""),
                'rsi2': candlestick.get('rsi2', 0),
                'adx14': candlestick.get('adx14', 0),
                'sma5': candlestick.get('sma5', 0),
                'ema20': candlestick.get('ema20', 0),
                'sma100': candlestick.get('sma100', 0)
            }
            writer.writerow(row)
    except Exception as e:
        logging.error(f"Failed to write 1hr candlestick: {e}")

def create_candlestick(ltp, timestamp, vtt=0):
    global current_candlestick, last_candlestick_time, candlestick_data, hourly_candlestick_data, position, active_date, last_trade_candle, candle_start_vtt
    
    current_time = decode_ts(timestamp)
    active_date = current_time.strftime("%Y")
    
    if last_candlestick_time and current_time.date() > last_candlestick_time.date():
        logging.info(f"New Day Detected: {current_time.date()}. Preserving last 2000 candles for priming.")
        # Keep last 2000 candles to ensure indicators (RSI, ADX) have enough warmup data for the new day
        candlestick_data = candlestick_data[-2000:] 
        last_trade_candle = None 
        # Persistence: Do NOT reset position/strat here to allow morning order re-placement
        # position = None 
        global orders_replaced_today
        orders_replaced_today = False
        candle_start_vtt = None
    
    if last_candlestick_time is None:
        last_candlestick_time = get_next_candle_start_time(timestamp)
        candle_start_vtt = vtt
        current_candlestick = {
            'datetime': (last_candlestick_time - timedelta(minutes=TradingConfig.CANDLE_INTERVAL)).strftime('%Y-%m-%d %H:%M:%S'),
            'open': ltp, 'high': ltp, 'low': ltp, 'close': ltp, 'volume': 0, 'signal': "",
            'rsi2': 0, 'adx14': 0, 'sma5': 0, 'ema20': 0, 'sma100': 0
        }
        return

    if current_time >= last_candlestick_time:
        if current_candlestick:
            if candle_start_vtt is not None and vtt >= candle_start_vtt:
                current_candlestick['volume'] = vtt - candle_start_vtt
            else:
                current_candlestick['volume'] = 0

            candlestick_data.append(current_candlestick)
            if len(candlestick_data) > 2000: candlestick_data.pop(0)
            
            if not current_candlestick.get('signal'):
                # Reload strategy cache only on candle close if no signal yet
                global active_strategies_cache
                active_strategies_cache = get_active_strategies('strategies') + get_active_strategies('strategies_v2') + get_active_strategies('strategies_15_min')

            # --- CALCULATE INDICATORS (ALWAYS on Candle Close) ---
            try:
                from strategy_evaluator import build_market_context
                context = build_market_context(candlestick_data, hourly_candles=hourly_candlestick_data)
                if context:
                    def safe_round(val, default=0):
                        try:
                            if val is None or np.isnan(val): return default
                            return round(float(val), 2)
                        except: return default

                    current_candlestick['rsi2'] = safe_round(context.get('rsi2_5m'), 50)
                    current_candlestick['adx14'] = safe_round(context.get('adx14_5m'), 0)
                    current_candlestick['sma5'] = safe_round(context.get('sma5_5m'), 0)
                    current_candlestick['ema20'] = safe_round(context.get('ema20_5m'), 0)
                    current_candlestick['sma100'] = safe_round(context.get('sma100_5m'), 0)
            except Exception as e:
                logging.error(f"Live Indicator Error: {e}")

            # --- SIGNAL DETECTION ---
            if not current_candlestick.get('signal') or current_candlestick.get('signal') == "no trade":
                # Only detect/log signal if we are NOT in a position of THIS timeframe
                isInThisTimeframePos = (position == "LONG" and active_strategy_table != 'strategies_v2')
                if not isInThisTimeframePos:
                    active_5m_strategies = [s for s in active_strategies_cache if s.get('table_source') != 'strategies_v2']
                    result = get_strategy_signal(candlestick_data, active_strategies=active_5m_strategies, hourly_candles=hourly_candlestick_data)
                    if result:
                        strat_name, target, sl, basis = result
                        time_str = current_time.strftime('%H:%M:%S')
                        current_candlestick['signal'] = f"SIGNAL: {strat_name} ({time_str}) Basis: {basis}"
                    else:
                        current_candlestick['signal'] = "no trade"
                else:
                    current_candlestick['signal'] = "in position"
                    
                    # Evaluate Trailing Stop Loss on Candle Close
                    if trailing_sl and current_quantity > 0:
                        try:
                            from strategy_evaluator import build_market_context
                            context = build_market_context(candlestick_data, hourly_candles=hourly_candlestick_data)
                            if context and 'hourly_ema_20' in context:
                                ema_20 = context['hourly_ema_20']
                                if current_candlestick['close'] < ema_20:
                                    execute_trade_log("SELL", current_candlestick['close'], timestamp, active_strategy, reason="TSL")
                        except Exception as e:
                            logging.error(f"Trailing SL evaluation error: {e}")
            
            write_candlestick_to_csv(current_candlestick)
            update_chart_file()
            
        last_candlestick_time = get_next_candle_start_time(timestamp)
        candle_start_vtt = vtt
        current_candlestick = {
            'datetime': (last_candlestick_time - timedelta(minutes=TradingConfig.CANDLE_INTERVAL)).strftime('%Y-%m-%d %H:%M:%S'),
            'open': ltp, 'high': ltp, 'low': ltp, 'close': ltp, 'volume': 0, 'signal': "",
            'rsi2': 0, 'adx14': 0, 'sma5': 0, 'ema20': 0, 'sma100': 0
        }
    else:
        if current_candlestick:
            current_candlestick['high'] = max(current_candlestick['high'], ltp)
            current_candlestick['low'] = min(current_candlestick['low'], ltp)
            current_candlestick['close'] = ltp
            if candle_start_vtt is not None and vtt >= candle_start_vtt:
                current_candlestick['volume'] = vtt - candle_start_vtt

def create_1hr_candlestick(ltp, timestamp, vtt=0):
    global current_1hr_candlestick, last_1hr_candlestick_time, hourly_candlestick_data, candle_1hr_start_vtt
    
    current_time = decode_ts(timestamp)
    
    if last_1hr_candlestick_time and current_time.date() > last_1hr_candlestick_time.date():
        candle_1hr_start_vtt = None
    
    if last_1hr_candlestick_time is None:
        last_1hr_candlestick_time = get_next_1hr_candle_start_time(timestamp)
        candle_1hr_start_vtt = vtt
        # Candle start time: logic from resample script (9:15, 10:15 etc)
        start_time_candidates = [dtime(9,15), dtime(10,15), dtime(11,15), dtime(12,15), dtime(13,15), dtime(14,15), dtime(15,15)]
        start_time = datetime.combine(current_time.date(), dtime(9, 15))
        for t in reversed(start_time_candidates):
            cand = datetime.combine(current_time.date(), t)
            if current_time >= cand:
                start_time = cand
                break

        current_1hr_candlestick = {
            'datetime': start_time.strftime('%Y-%m-%d %H:%M'),
            'open': ltp, 'high': ltp, 'low': ltp, 'close': ltp, 'volume': 0, 
            'rsi2': 0, 'adx14': 0, 'sma5': 0, 'ema20': 0, 'sma100': 0, 'signal': ""
        }
        return

    if current_time >= last_1hr_candlestick_time:
        if current_1hr_candlestick:
            if candle_1hr_start_vtt is not None and vtt >= candle_1hr_start_vtt:
                current_1hr_candlestick['volume'] = vtt - candle_1hr_start_vtt
            else:
                current_1hr_candlestick['volume'] = 0
            
            # ADDED: Calculate Indicators for 1hr candle
            try:
                from strategy_evaluator import build_market_context
                context = build_market_context(candlestick_data, hourly_candles=hourly_candlestick_data)
                if context:
                    current_1hr_candlestick['rsi2'] = round(context.get('hourly_rsi_2', 0), 2)
                    current_1hr_candlestick['adx14'] = round(context.get('hourly_adx_14', 0), 2)
                    current_1hr_candlestick['sma5'] = round(context.get('hourly_sma_5', 0), 2)
                    current_1hr_candlestick['ema20'] = round(context.get('hourly_ema_20', 0), 2)
                    current_1hr_candlestick['sma100'] = round(context.get('hourly_sma_100', 0), 2)
            except Exception as e:
                logging.error(f"Live 1Hr Indicator Error: {e}")
            
            # Maintain hourly buffer
            hourly_candlestick_data.append(current_1hr_candlestick.copy())
            if len(hourly_candlestick_data) > 200: hourly_candlestick_data.pop(0)

            # --- SIGNAL DETECTION (ALWAYS on Candle Close) ---
            if not current_1hr_candlestick.get('signal') or current_1hr_candlestick.get('signal') == "no trade":
                isInThisTimeframePos = (position == "LONG" and active_strategy_table == 'strategies_v2')
                if not isInThisTimeframePos:
                    active_1hr_strategies = [s for s in active_strategies_cache if s.get('table_source') == 'strategies_v2']
                    result = get_strategy_signal(candlestick_data, active_strategies=active_1hr_strategies, hourly_candles=hourly_candlestick_data)
                    if result:
                        strat_name, target, sl, basis = result
                        time_str = current_time.strftime('%H:%M:%S')
                        current_1hr_candlestick['signal'] = f"SIGNAL: {strat_name} ({time_str}) Basis: {basis}"
                    else:
                        current_1hr_candlestick['signal'] = "no trade"
                else:
                    current_1hr_candlestick['signal'] = "in position"

            write_1hr_candlestick_to_csv(current_1hr_candlestick)
            
        # Determine next start time
        start_time = last_1hr_candlestick_time
        last_1hr_candlestick_time = get_next_1hr_candle_start_time(timestamp)
        candle_1hr_start_vtt = vtt
        current_1hr_candlestick = {
            'datetime': start_time.strftime('%Y-%m-%d %H:%M'),
            'open': ltp, 'high': ltp, 'low': ltp, 'close': ltp, 'volume': 0, 
            'rsi2': 0, 'adx14': 0, 'sma5': 0, 'ema20': 0, 'sma100': 0, 'signal': ""
        }
    else:
        if current_1hr_candlestick:
            current_1hr_candlestick['high'] = max(current_1hr_candlestick['high'], ltp)
            current_1hr_candlestick['low'] = min(current_1hr_candlestick['low'], ltp)
            current_1hr_candlestick['close'] = ltp
            if candle_1hr_start_vtt is not None and vtt >= candle_1hr_start_vtt:
                current_1hr_candlestick['volume'] = vtt - candle_1hr_start_vtt
            else:
                current_1hr_candlestick['volume'] = 0

# --- UPSTOX ORDER API HELPERS ---
def place_upstox_order(transaction_type, quantity, product='I', order_type='MARKET', price=0.0, trigger_price=0.0):
    """
    Helper to place an order via Upstox API.
    transaction_type: 'BUY' or 'SELL'
    order_type: 'MARKET', 'LIMIT', 'SL-M'
    """
    global access_token
    if not access_token:
        logging.error("No access token available for order placement.")
        return None

    configuration = upstox_client.Configuration()
    configuration.access_token = access_token
    api_instance = upstox_client.OrderApi(upstox_client.ApiClient(configuration))
    
    # instrument_token from config
    instrument_token = TradingConfig.INSTRUMENT_TOKEN
    
    body = upstox_client.PlaceOrderRequest(
        quantity=int(quantity),
        product=product,
        validity='DAY',
        price=float(price),
        tag='ALGO_BOT',
        instrument_token=instrument_token,
        order_type=order_type,
        transaction_type=transaction_type,
        disclosed_quantity=0,
        trigger_price=float(trigger_price),
        is_amo=False
    )
    
    try:
        api_response = api_instance.place_order(body, '2.0')
        order_id = api_response.data.order_id
        logging.info(f"Order Placed successfully: {transaction_type} {order_type} | OrderID: {order_id}")
        return order_id
    except ApiException as e:
        logging.error(f"Exception when calling OrderApi->place_order: {e}")
        return None

def cancel_upstox_order(order_id):
    """Cancels a pending order on Upstox."""
    global access_token
    if not order_id or not access_token: return False
    
    configuration = upstox_client.Configuration()
    configuration.access_token = access_token
    api_instance = upstox_client.OrderApi(upstox_client.ApiClient(configuration))
    
    try:
        api_response = api_instance.cancel_order(order_id, '2.0')
        logging.info(f"Order Cancelled successfully: {order_id}")
        return True
    except ApiException as e:
        logging.error(f"Exception when calling OrderApi->cancel_order: {e}")
        return False

def get_order_status(order_id):
    """Fetches the current status of an order."""
    global access_token
    if not order_id or not access_token: return None
    
    configuration = upstox_client.Configuration()
    configuration.access_token = access_token
    api_instance = upstox_client.OrderApi(upstox_client.ApiClient(configuration))
    
    try:
        api_response = api_instance.get_order_details(order_id=order_id, api_version='2.0')
        # api_response.data is a list of OrderDetailsData for this order_id
        if api_response.data and isinstance(api_response.data, list):
            # The latest status is in the last element of the history list
            return api_response.data[-1].status
        elif hasattr(api_response, 'data') and api_response.data:
            return getattr(api_response.data, 'status', None)
        return None
    except ApiException as e:
        logging.error(f"Exception when calling OrderApi->get_order_details: {e}")
        return None
    except Exception as e:
        logging.error(f"Unexpected error in get_order_status: {e}")
        return None

# --- EXECUTION ---
def update_trade_log(trade_data):
    """Updates or inserts a trade record in the CSV based on entry_time."""
    global active_strategy_table
    if active_strategy_table == 'strategies_v2':
        trade_file = TradingConfig.get_1hr_trade_file(active_date)
    else:
        trade_file = TradingConfig.get_trade_file(active_date)
    fieldnames = ['entry_time', 'entry_price', 'quantity', 'exit_time', 'exit_price', 'profit', 'strategy', 'exit_reason', 'target_price', 'sl_price', 'basis', 'entry_order_id', 'target_order_id', 'sl_order_id', 'order_status']
    
    rows = []
    updated = False
    
    # Read existing trades
    if os.path.exists(trade_file):
        try:
            with open(trade_file, mode='r', newline='') as file:
                reader = csv.DictReader(file)
                rows = list(reader)
        except Exception as e:
            logging.error(f"Error reading trade log: {e}")
            return

    # Update or Append
    entry_time_key = str(trade_data.get('entry_time'))
    for row in rows:
        if row.get('entry_time') == entry_time_key:
            row.update(trade_data) # Update existing record
            updated = True
            break
    
    if not updated:
        rows.append(trade_data) # Append new record

    # Write back
    try:
        with open(trade_file, mode='w', newline='') as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(rows)
        logging.info(f"Trade Log Updated: {trade_data.get('strategy')} ({trade_data.get('entry_time')})")
    except Exception as e:
        logging.error(f"Error writing to trade log: {e}")


def replace_carryover_orders(timestamp):
    """Re-places Target and SL orders for positions carried over from a previous day."""
    global position, target_price_level, sl_price_level, active_strategy, entry_time
    global active_target_order_id, active_sl_order_id, orders_replaced_today, current_quantity
    
    if position == "LONG" and TradingConfig.MODE == 'LIVE' and TradingConfig.IS_ORDER_PLACE and current_quantity > 0:
        logging.info(f">>> MORNING RE-PLACEMENT: Carry-over Position detected [{active_strategy}] with Qty {current_quantity}. Re-placing Target/SL orders. <<<")
        
        # 1. Place Target Order (Limit Sell)
        target_price_rounded = round(target_price_level * 20) / 20 
        active_target_order_id = place_upstox_order('SELL', current_quantity, order_type='LIMIT', price=target_price_rounded)
        
        # 2. Place StopLoss Order (SL-M Sell)
        sl_price_rounded = round(sl_price_level * 20) / 20
        active_sl_order_id = place_upstox_order('SELL', current_quantity, order_type='SL-M', trigger_price=sl_price_rounded)
        
        # 3. Update Trade Log with NEW Order IDs (using entry_time as key)
        trade_data = {
            'entry_time': entry_time.strftime('%Y-%m-%d %H:%M:%S'),
            'target_order_id': active_target_order_id,
            'sl_order_id': active_sl_order_id,
            'order_status': 'OPEN (REPLACED)',
            'strategy': active_strategy,
            'quantity': current_quantity
        }
        update_trade_log(trade_data)
        
        logging.info(f"Morning Orders Placed: Target={active_target_order_id}, SL={active_sl_order_id} | Qty: {current_quantity}")
        send_whatsapp_message(f"🔄 MORNING RE-PLACEMENT\nPosition: {active_strategy}\nQty: {current_quantity}\nTarget: {target_price_level}\nSL: {sl_price_level}\nOrders re-placed successfully.")
        
    global orders_replaced_today
    orders_replaced_today = True # Mark as done to stop checking for today

def execute_trade_log(action, price, timestamp, strategy_name, risk=(0,0), reason="SQUARE OFF", basis="", qty=None):
    global position, entry_price, entry_time, active_strategy, active_basis, target_dist, sl_dist, target_price_level, sl_price_level
    global current_quantity, target_1_hit, trailing_sl, bot_trailing_enabled, active_strategies_cache
    global active_entry_order_id, active_target_order_id, active_sl_order_id, active_strategy_table
    current_time = decode_ts(timestamp)
    
    if action == "BUY" and position is None:
        position = "LONG"
        entry_price = price
        entry_time = current_time
        active_strategy = strategy_name
        active_basis = basis
        target_dist, sl_dist = risk
        target_price_level = entry_price + target_dist
        sl_price_level = entry_price - sl_dist
        
        current_quantity = TradingConfig.QUANTITY
        target_1_hit = False
        trailing_sl = False
        bot_trailing_enabled = False
        active_strategy_table = None
        
        # Check active strategy config for trailing setup and table source
        for s in active_strategies_cache:
            if s['name'] == strategy_name:
                active_strategy_table = s.get('table_source')
                p = s.get('params', {})
                if 'trailing' in p:
                    bot_trailing_enabled = True
                break
        
        # --- ACTUAL UPSTOX ORDER PLACEMENT ---
        if TradingConfig.MODE == 'LIVE' and TradingConfig.IS_ORDER_PLACE:
            # 1. Place Entry Order (Market)
            active_entry_order_id = place_upstox_order('BUY', TradingConfig.QUANTITY, order_type='MARKET')
            
            # 2. Place Target Order (Limit Sell)
            target_price_rounded = round(target_price_level * 20) / 20 # Round to nearest 0.05
            active_target_order_id = place_upstox_order('SELL', TradingConfig.QUANTITY, order_type='LIMIT', price=target_price_rounded)
            
            # 3. Place StopLoss Order (SL-M Sell)
            sl_price_rounded = round(sl_price_level * 20) / 20
            active_sl_order_id = place_upstox_order('SELL', TradingConfig.QUANTITY, order_type='SL-M', trigger_price=sl_price_rounded)
        
        # Log OPEN Trade immediately
        trade = {
            'entry_time': entry_time.strftime('%Y-%m-%d %H:%M:%S'),
            'entry_price': entry_price, 'quantity': TradingConfig.QUANTITY,
            'exit_time': '', 'exit_price': '', 'profit': '', 
            'strategy': active_strategy, 'exit_reason': '', 
            'target_price': target_price_level, 'sl_price': sl_price_level,
            'basis': active_basis,
            'entry_order_id': active_entry_order_id,
            'target_order_id': active_target_order_id,
            'sl_order_id': active_sl_order_id,
            'order_status': 'OPEN'
        }
        update_trade_log(trade)
        
        time_str = current_time.strftime('%H:%M:%S')
        log_msg = f"SIGNAL: [{time_str}] LONG entry at {price} [{strategy_name}] Basis: {basis}"
        logging.info(log_msg)
        print(f"--- [PAPER] LONG ENTRY: {price} ({strategy_name}) --- Basis: {basis}")
        
        # WhatsApp on BUY
        wa_msg = f"🚀 BUY SIGNAL\nSymbol: {TradingConfig.SYMBOL_NAME}\nStrategy: {strategy_name}\nPrice: {price}\nTime: {time_str}\nBasis: {basis}"
        send_whatsapp_message(wa_msg)
        
        # Trigger Siren for the client-side UI
        play_siren()

        if active_strategy_table != 'strategies_v2' and current_candlestick:
            current_candlestick['signal'] = f"BUY @ {price} ({strategy_name}) [{time_str}] Basis: {basis}"
        elif active_strategy_table == 'strategies_v2' and current_1hr_candlestick:
             current_1hr_candlestick['signal'] = f"BUY @ {price} ({strategy_name}) [{time_str}] Basis: {basis}"
        
    elif action == "SELL" and position == "LONG":
        exit_price = price
        exec_qty = qty if qty is not None else current_quantity
        profit_per_unit = (exit_price - entry_price)
        profit = profit_per_unit * exec_qty - (2 * TradingConfig.BROKERAGE)
        current_quantity -= exec_qty
        
        # Mapping short reasons to clear log messages
        reason_map = {"T": "Target Hit", "T1": "Target 1 Hit", "SL": "Stop Loss Hit", "TSL": "Trailing Stop Hit", "SQUARE OFF": "Market Close Square-Off"}
        full_reason = reason_map.get(reason, reason)
        
        trade = {
            'entry_time': entry_time.strftime('%Y-%m-%d %H:%M:%S'),
            'entry_price': entry_price, 'quantity': exec_qty,
            'exit_time': current_time.strftime('%Y-%m-%d %H:%M:%S'),
            'exit_price': exit_price, 'profit': profit, 'strategy': active_strategy,
            'exit_reason': reason, 'target_price': target_price_level, 'sl_price': sl_price_level,
            'basis': active_basis,
            'entry_order_id': active_entry_order_id,
            'target_order_id': active_target_order_id,
            'sl_order_id': active_sl_order_id,
            'order_status': 'CLOSED'
        }
        
        # If SQUARE OFF, cancel any pending orders
        if reason == "SQUARE OFF" and TradingConfig.MODE == 'LIVE' and TradingConfig.IS_ORDER_PLACE:
            if active_target_order_id: cancel_upstox_order(active_target_order_id)
            if active_sl_order_id: cancel_upstox_order(active_sl_order_id)
        trades.append(trade)
        update_trade_log(trade)
        
        time_str = current_time.strftime('%H:%M:%S')
        log_msg = f"SIGNAL: [{time_str}] LONG exit ({exec_qty} units) at {price}. Profit: {profit:.2f} | Reason: {full_reason}"
        logging.info(log_msg)
        print(f"--- [PAPER] LONG EXIT ({exec_qty} units): {price}. PnL: {profit} ---")

        # WhatsApp on SELL
        wa_msg = f"📉 SELL SIGNAL\nSymbol: {TradingConfig.SYMBOL_NAME}\nPrice: {price}\nPnL: ₹{profit:.2f}\nReason: {full_reason}\nTime: {time_str}"
        send_whatsapp_message(wa_msg)

        if active_strategy_table != 'strategies_v2' and current_candlestick:
            current_candlestick['signal'] = f"SELL @ {price} (PnL: {profit:.2f}) {time_str}"
        elif active_strategy_table == 'strategies_v2' and current_1hr_candlestick:
            current_1hr_candlestick['signal'] = f"SELL @ {price} (PnL: {profit:.2f}) {time_str}"
            
        if current_quantity <= 0:
            active_strategy = None
            active_basis = ""
            position = None
            entry_price = 0
            bot_trailing_enabled = False
            active_strategy_table = None
            
            # Reset Order Tracking
            active_entry_order_id = None
            active_target_order_id = None
            active_sl_order_id = None

# --- MAIN HANDLER ---
def on_message(message):
    global last_trade_candle, sl_price_level, target_1_hit, trailing_sl, position
    global active_target_order_id, active_sl_order_id
    try:
        data = message if isinstance(message, dict) else json.loads(message)
        if "feeds" in data:
            for _, feed_data in data["feeds"].items():
                ltp = feed_data.get("ltpc", {}).get("ltp")
                if not ltp:
                    # In 'full' mode, data is under 'fullFeed', in 'ltpc' it's under 'ff'
                    ff = feed_data.get("fullFeed", feed_data.get("ff", {}))
                    if "marketFF" in ff:
                        ltp = ff["marketFF"].get("ltp", ff["marketFF"].get("ltpc", {}).get("ltp"))
                    elif "indexFF" in ff:
                        ltp = ff["indexFF"].get("ltp", ff["indexFF"].get("ltpc", {}).get("ltp"))
                
                if not ltp:
                    # Final attempt: check if it's a top-level ltp
                    ltp = feed_data.get("ltp")
                
                # if not ltp:
                #     logging.warning(f"DEBUG: No LTP found in feed_data. Keys: {list(feed_data.keys())}")

                vtt = 0
                ff_data = feed_data.get("fullFeed", feed_data.get("ff", {}))
                if ff_data:
                    # More robust vtt extraction
                    if "marketFF" in ff_data:
                        vtt_val = ff_data["marketFF"].get("vtt", ff_data["marketFF"].get("v", 0))
                    elif "indexFF" in ff_data:
                        vtt_val = ff_data["indexFF"].get("marketFF", {}).get("vtt", ff_data["indexFF"].get("marketFF", {}).get("v", 0))
                    else:
                        vtt_val = 0
                    
                    try:
                        vtt = float(vtt_val)
                    except (ValueError, TypeError):
                        vtt = 0

                # logging.info(f"DEBUG: Ticker message received for instrument: {_} | ltp: {ltp} | vtt: {vtt}")
                
                timestamp = data.get("currentTs") or str(int(datetime.now().timestamp() * 1000))
                
                # We always process ticks if a position is open (to allow square-off/target/sl even after market close)
                # but only allow NEW BUY signals if market is open and within buy window.
                can_process = is_market_open(timestamp) or position == "LONG"
                
                if not can_process:
                     logging.debug(f"DEBUG: Ticker ignored. Market Open: {is_market_open(timestamp)} | Position: {position}")

                if ltp and can_process:
                    # Morning Carry-over Order Re-placement
                    global orders_replaced_today
                    if not orders_replaced_today and is_market_open(timestamp):
                        replace_carryover_orders(timestamp)

                    create_candlestick(ltp, timestamp, vtt)
                    create_1hr_candlestick(ltp, timestamp, vtt)
                    if candlestick_data:
                        candle_time = current_candlestick['datetime'] if current_candlestick else None
                        curr_time = decode_ts(timestamp).time()
                        
                        # ENTRY LOGIC (Real-time Evaluation)
                        # We evaluate on every tick to ensure mid-candle triggers.
                        is_within_buy_window = (curr_time >= TradingConfig.MARKET_BUY_START_TIME and 
                                                curr_time < TradingConfig.MARKET_BUY_END_TIME)
                        
                        if (position is None and candle_time != last_trade_candle and is_within_buy_window):
                            # We evaluate based on completed candles to ensure protocols (like body size) have stabilized
                            result = get_strategy_signal(candlestick_data, active_strategies=active_strategies_cache)
                            
                            if result:
                                strat_name, target, sl, basis = result
                                execute_trade_log("BUY", ltp, timestamp, strat_name, (target, sl), basis=basis)
                                last_trade_candle = candle_time
                            else:
                                if current_candlestick:
                                    current_candlestick['signal'] = "no trade"
                                
                        # EXIT LOGIC
                        elif position == "LONG":
                            current_dt = decode_ts(timestamp)
                            # Square off at or after 3:20 PM (SKIP for V2 strategies)
                            if (current_dt.time() >= TradingConfig.MARKET_SQUARE_OFF_TIME and 
                                active_strategy_table != 'strategies_v2'):
                                execute_trade_log("SELL", ltp, timestamp, active_strategy, reason="SQUARE OFF")
                            
                            # TIME-EXIT: (Liquidity sweep 15m rule)
                            # If not +1% within 3 candles (45 mins), exit at market.
                            elif active_strategy_table == 'strategies_15_min':
                                time_held = (current_dt - entry_time).total_seconds()
                                if time_held >= 2700: # 45 minutes
                                    perf = (ltp - entry_price) / entry_price
                                    if perf < 0.01:
                                        logging.info(f"TIME-EXIT: 45m passed, Perf {perf*100:.2f}% < 1%. Exiting.")
                                        execute_trade_log("SELL", ltp, timestamp, active_strategy, reason="TIME EXIT")
                            
                            # TARGET/SL HIT CHECKS
                            elif ltp >= target_price_level:
                                if bot_trailing_enabled and not target_1_hit:
                                    # Target 1 (50% Qty) Hit - Move to trailing
                                    target_1_hit = True
                                    trailing_sl = True
                                    sl_price_level = entry_price # Move SL to Cost
                                    execute_trade_log("SELL", ltp, timestamp, active_strategy, reason="T1", qty=int(current_quantity * 0.5))
                                elif not bot_trailing_enabled:
                                    # Regular Full Target - Verify IF Target Order is FILLED on Upstox
                                    if TradingConfig.MODE == 'LIVE' and TradingConfig.IS_ORDER_PLACE:
                                        status = get_order_status(active_target_order_id)
                                        if status and status.lower() == 'complete':
                                            logging.info("Target Order FILLED. Cancelling StopLoss.")
                                            cancel_upstox_order(active_sl_order_id)
                                            execute_trade_log("SELL", ltp, timestamp, active_strategy, reason="T")
                                        else:
                                            # SIREN & WHATSAPP IF NOT FILLED
                                            logging.warning(f"⚠️ TARGET HIT but order {active_target_order_id} status is {status}. Action required!")
                                            play_siren()
                                            send_whatsapp_message(f"⚠️ TARGET HIT @ {ltp} but order status is {status or 'unknown'}. PLEASE CHECK UPSTOX!")
                                    else:
                                        execute_trade_log("SELL", ltp, timestamp, active_strategy, reason="T")

                            elif ltp <= sl_price_level:
                                # Regular Stop Loss - Verify IF SL Order is FILLED on Upstox
                                if TradingConfig.MODE == 'LIVE' and TradingConfig.IS_ORDER_PLACE:
                                    status = get_order_status(active_sl_order_id)
                                    if status and status.lower() == 'complete':
                                        logging.info("StopLoss Order FILLED. Cancelling Target.")
                                        cancel_upstox_order(active_target_order_id)
                                        execute_trade_log("SELL", ltp, timestamp, active_strategy, reason="SL")
                                    else:
                                        # SIREN & WHATSAPP IF NOT FILLED
                                        logging.warning(f"⚠️ SL HIT but order {active_sl_order_id} status is {status}. Action required!")
                                        play_siren()
                                        send_whatsapp_message(f"⚠️ SL HIT @ {ltp} but order status is {status or 'unknown'}. PLEASE CHECK UPSTOX!")
                                else:
                                    execute_trade_log("SELL", ltp, timestamp, active_strategy, reason="SL")
                
                # --- SPECIAL STRATEGIES (Gap, Options, Scanner) ---
                if can_process:
                     check_special_strategies(ltp, timestamp)

    except Exception as e:
        logging.error(f"Error processing tick: {e}")

# --- SPECIAL STRATEGIES HANDLER ---
last_special_check_minute = None

def check_special_strategies(ltp, timestamp):
    """
    Checks time-based triggers for Options (Iron Condor), Scanner (RS Titan), and Intraday (Gap).
    Runs once per minute to avoid redundant processing.
    """
    global last_special_check_minute, active_strategies_cache
    
    curr_dt = decode_ts(timestamp)
    curr_minute = curr_dt.strftime('%Y-%m-%d %H:%M')
    
    if curr_minute == last_special_check_minute:
        return
        
    last_special_check_minute = curr_minute
    time_str = curr_dt.strftime('%H:%M')
    day_str = curr_dt.strftime('%A') # Wednesday, Thursday
    
    if not active_strategies_cache:
        active_strategies_cache = get_active_strategies('strategies') + get_active_strategies('strategies_v2') + get_active_strategies('strategies_15_min')

    for s in active_strategies_cache:
        p = s.get('params', {})
        pass

# --- DASHBOARD DATA PROVIDER ---
def clean_nan(obj):
    """Highly optimized NaN/Inf replacement for large scale JSON serialization."""
    if isinstance(obj, float):
        if obj != obj or obj == float('inf') or obj == float('-inf'):
            return None
        return obj
    elif isinstance(obj, list):
        return [clean_nan(i) for i in obj]
    elif isinstance(obj, dict):
        # Dictionary comprehension is generally fast
        return {k: clean_nan(v) for k, v in obj.items()}
    return obj

def get_dashboard_data():
    """Compiles all current trading data for the dashboard."""
    try:
        candle_file = TradingConfig.get_candle_file(active_date)
        trade_file = TradingConfig.get_trade_file(active_date)
        
        chart_data = []
        if os.path.exists(candle_file):
            try:
                # Read CSV robustly
                df = pd.read_csv(candle_file, on_bad_lines='skip')
                if not df.empty:
                    df['datetime'] = pd.to_datetime(df['datetime'], format='mixed', errors='coerce')
                    df = df.dropna(subset=['datetime'])
                    df = df.sort_values('datetime').drop_duplicates(subset=['datetime'], keep='last')
                    
                    # Fill NaN with None for valid JSON serialization
                    df = df.where(pd.notnull(df), None)
                    
                    for _, row in df.iterrows():
                        chart_data.append({
                            'time': int(row['datetime'].to_pydatetime().timestamp()),
                            'open': float(row['open']) if row['open'] is not None else 0,
                            'high': float(row['high']) if row['high'] is not None else 0,
                            'low': float(row['low']) if row['low'] is not None else 0,
                            'close': float(row['close']) if row['close'] is not None else 0,
                            'volume': int(row['volume']) if 'volume' in row and row['volume'] is not None and not pd.isna(row['volume']) else 0,
                            'signal': str(row['signal'] or ""),
                            'rsi2': float(row['rsi2']) if 'rsi2' in row and row['rsi2'] is not None and not pd.isna(row['rsi2']) else None,
                            'adx14': float(row['adx14']) if 'adx14' in row and row['adx14'] is not None and not pd.isna(row['adx14']) else None,
                            'sma5': float(row['sma5']) if 'sma5' in row and row['sma5'] is not None and not pd.isna(row['sma5']) else None,
                            'ema20': float(row['ema20']) if 'ema20' in row and row['ema20'] is not None and not pd.isna(row['ema20']) else None,
                            'sma100': float(row['sma100']) if 'sma100' in row and row['sma100'] is not None and not pd.isna(row['sma100']) else (float(row['sma50']) if 'sma50' in row and row['sma50'] is not None and not pd.isna(row['sma50']) else None)
                        })
            except Exception as e:
                logging.error(f"Error reading candle file: {e}")
        
        if current_candlestick:
            import calendar
            dt_obj = datetime.strptime(current_candlestick['datetime'], '%Y-%m-%d %H:%M:%S')
            current_ts = int(dt_obj.timestamp())
            
            # If the last candle in chart_data has the same timestamp, replace it (unlikely with 5m candles but good for robustness)
            if chart_data and chart_data[-1]['time'] == current_ts:
                chart_data[-1] = {
                    'time': current_ts,
                    'open': float(current_candlestick['open']),
                    'high': float(current_candlestick['high']),
                    'low': float(current_candlestick['low']),
                    'close': float(current_candlestick['close']),
                    'volume': int(current_candlestick.get('volume', 0)),
                    'signal': str(current_candlestick['signal'] or "")
                }
            else:
                chart_data.append({
                    'time': current_ts,
                    'open': float(current_candlestick['open']),
                    'high': float(current_candlestick['high']),
                    'low': float(current_candlestick['low']),
                    'close': float(current_candlestick['close']),
                    'volume': int(current_candlestick.get('volume', 0)),
                    'signal': str(current_candlestick['signal'] or "")
                })

        markers = []
        total_pnl = 0
        trade_count = 0
        trade_history = []
        
        # Identify all relevant trade files to integrate
        trade_files = []
        if os.path.exists(trade_file):
            trade_files.append(trade_file)
        
        # Integrate trades from the 'stratergy/' folder if they exist
        strat_trade_file = os.path.join('stratergy', os.path.basename(trade_file))
        if os.path.exists(strat_trade_file) and strat_trade_file != trade_file:
            trade_files.append(strat_trade_file)

        for t_file in trade_files:
            try:
                # Use on_bad_lines='skip' to be robust against corrupt CSV lines
                trade_df = pd.read_csv(t_file, on_bad_lines='skip')
                if not trade_df.empty:
                    # Normalize headers for files with alternate format (like those in stratergy/)
                    if 'Entry Time' in trade_df.columns:
                        trade_df = trade_df.rename(columns={
                            'Entry Time': 'entry_time',
                            'Strategy': 'strategy',
                            'Entry Price': 'entry_price',
                            'Exit Time': 'exit_time',
                            'Exit Price': 'exit_price',
                            'Reason': 'exit_reason',
                            'PnL': 'profit'
                        })

                    # REPLACE NaN WITH None FOR VALID JSON
                    trade_df_clean = trade_df.replace({np.nan: None})
                    
                    # Accumulate stats
                    trade_count += len(trade_df)
                    file_pnl = float(pd.to_numeric(trade_df['profit'], errors='coerce').fillna(0).sum())
                    total_pnl += file_pnl
                    
                    # Accumulate history
                    trade_history.extend(trade_df_clean.to_dict('records'))
                    
                for _, t in trade_df.iterrows():
                        try:
                            # Parse Entry Time
                            e_dt_naive = pd.to_datetime(t['entry_time'], errors='coerce')
                            if pd.isna(e_dt_naive): continue
                            
                            # Fix: Localize to Indian Timezone ('Asia/Kolkata') before getting UTC timestamp
                            # This ensures that "14:24" is treated as 14:24 IST, not 14:24 UTC (which would look like 19:54 IST)
                            try:
                                e_dt_aware = e_dt_naive.tz_localize('Asia/Kolkata')
                            except TypeError:
                                # Already aware (e.g., from DB with TZ info)
                                e_dt_aware = e_dt_naive.tz_convert('Asia/Kolkata')
                                
                            e_time = (int(e_dt_aware.timestamp()) // 300) * 300
                            
                            exit_time_str = "OPEN"
                            if not pd.isna(t.get('exit_time')):
                                exit_time_str = pd.to_datetime(t['exit_time']).strftime('%H:%M:%S')
                            
                            reason = str(t.get('exit_reason') or 'SQUARE OFF')
                            target_p = float(t.get('target_price') or 0)
                            sl_p = float(t.get('sl_price') or 0)
                            entry_p = float(t.get('entry_price') or 0)
                            strat_label = t.get('strategy') or 'Unknown'
                            if reason == 'SQUARE OFF':
                                entry_text = f"BUY [{strat_label}] @ {entry_p:.1f} (SQ: {exit_time_str})"
                            else:
                                entry_text = f"BUY [{strat_label}] @ {entry_p:.1f} (T: {target_p:.1f}, SL: {sl_p:.1f})"

                            markers.append({
                                'time': e_time, 'position': 'belowBar', 
                                'color': '#3fb950', 'shape': 'arrowUp', 'text': entry_text,
                                'size': 2
                            })
                            
                            if not pd.isna(t.get('exit_time')) and str(t.get('exit_time')).strip() not in ['', 'None', 'nan', 'NaT']:
                                x_dt_naive = pd.to_datetime(t['exit_time'], errors='coerce')
                                if not pd.isna(x_dt_naive):
                                    # Fix: Localize Exit Time too
                                    try:
                                        x_dt_aware = x_dt_naive.tz_localize('Asia/Kolkata')
                                    except TypeError:
                                        x_dt_aware = x_dt_naive.tz_convert('Asia/Kolkata')
                                        
                                    x_time = (int(x_dt_aware.timestamp()) // 300) * 300
                                    safe_exit_price = float(t.get('exit_price') or 0)
                                    safe_profit = float(t.get('profit') or 0)
                                    entry_time_str = pd.to_datetime(t['entry_time']).strftime('%H:%M')
                                    markers.append({
                                        'time': x_time, 'position': 'aboveBar', 
                                        'color': '#f85149', 'shape': 'arrowDown', 
                                        'text': f"SELL @ {safe_exit_price:.1f} ({safe_profit:.2f}) [Buy: {entry_time_str}]",
                                        'size': 2
                                    })
                        except Exception as e:
                            logging.warning(f"Skipping trade marker due to error: {e}")
            except Exception as e:
                logging.error(f"Error reading trade file {t_file}: {e}")

        # Sort trade history by entry_time descending for a consistent view
        try:
            trade_history.sort(key=lambda x: str(x.get('entry_time', '')), reverse=False)
        except: pass


        # Removed the extra signal markers loop to solve duplication (single show)

        return clean_nan({
            "candles": chart_data, "markers": markers, "trades": trade_history,
            "stats": {"pnl": total_pnl, "trades": trade_count, "mode": TradingConfig.MODE, "symbol": TradingConfig.SYMBOL_NAME, "last_siren_ts": last_siren_timestamp}
        })
    except Exception as e:
        logging.error(f"Snapshot error: {e}")
        return None



@app.route('/api/backtest/status/<job_id>')
def get_backtest_status(job_id):
    """Checks the status of a background backtest job."""
    with BACKTEST_LOCK:
        job = BACKTEST_JOBS.get(job_id)
    
    if not job:
        return jsonify({"error": "Job not found"}), 404
        
    if job['status'] == 'running':
        return jsonify({"status": "running"})
    elif job['status'] == 'error':
        return jsonify({"status": "error", "error": job.get('error')}), 500
    else:
        # Return complete result and then potentially cleanup (or keep for 'viewer' mode)
        return jsonify({
            "status": "complete",
            "result": job['result']
        })

@app.route('/api/backtest', methods=['POST'])
def run_python_backtest():
    """Starts a high-fidelity Python Strategy logic backtest in the background."""
    data = request.json
    job_id = str(uuid.uuid4())
    
    with BACKTEST_LOCK:
        BACKTEST_JOBS[job_id] = {"status": "running", "start_time": time_module.time()}
    
    def background_backtest(jid, payload):
        db_conn = None
        try:
            candles = payload.get('candles', [])
            if len(candles) < 3:
                with BACKTEST_LOCK:
                    BACKTEST_JOBS[jid] = {"status": "error", "error": "Too few candles"}
                return

            # 0. Load Active Strategies & Initialize Shared Connection
            from database import get_db_connection
            db_conn = get_db_connection()
            if not db_conn:
                with BACKTEST_LOCK:
                    BACKTEST_JOBS[jid] = {"status": "error", "error": "Failed to connect to Strategy Database"}
                return

            # --- DEDUPLICATE CANDLES ---
            seen_times = set()
            clean_candles = []
            for c in candles:
                if c['time'] not in seen_times:
                    clean_candles.append(c)
                    seen_times.add(c['time'])
            candles = clean_candles

            shared_cursor = db_conn.cursor(dictionary=True)
            table = payload.get('table', 'strategies')
            active_strats = get_active_strategies(table=table)
            
            logging.info(f"BACKTEST [{jid}]: Processing {len(candles)} candles using {len(active_strats)} active strategies from {table}...")

            # --- ENRICH CANDLES WITH INDICATORS ---
            try:
                import pandas as pd
                import pandas_ta as ta
                df = pd.DataFrame(candles)
                cols = ['open', 'high', 'low', 'close', 'volume']
                for col in cols:
                    if col in df.columns:
                        df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0).astype(float)
                if 'datetime' not in df.columns and 'time' in df.columns:
                    df['datetime'] = pd.to_datetime(df['time'], unit='s')
                df.set_index('datetime', inplace=True)
                
                from strategy_evaluator import resample_candles
                
                # Resample 1h using robust helper
                df_1h = resample_candles(df, '1h', offset='15min')
                if not df_1h.empty:
                    df_1h.set_index('datetime', inplace=True)
                    df_1h.columns = [f'hourly_{col}' for col in df_1h.columns]
                    # ... (indicators calculation follows below)
                if not df_1h.empty:
                    df_1h['hourly_rsi_2'] = ta.rsi(df_1h['hourly_close'], length=2)
                    df_1h['hourly_sma_200'] = ta.sma(df_1h['hourly_close'], length=200)
                    df_1h['hourly_sma_5'] = ta.sma(df_1h['hourly_close'], length=5)
                    df_1h['hourly_ema_20'] = ta.ema(df_1h['hourly_close'], length=20)
                    df_1h['hourly_sma_100'] = ta.sma(df_1h['hourly_close'], length=100)
                    adx = ta.adx(df_1h['hourly_high'], df_1h['hourly_low'], df_1h['hourly_close'], length=14)
                    if adx is not None and not adx.empty:
                        df_1h['hourly_adx_14'] = adx.iloc[:, 0]
                    df_1h['hourly_swing_high_20'] = df_1h['hourly_high'].rolling(20).max()
                    df_1h['hourly_swing_low_20'] = df_1h['hourly_low'].rolling(20).min()

                # Resample 15m using robust helper
                df_15m = resample_candles(df, '15min')
                if not df_15m.empty:
                    df_15m.set_index('datetime', inplace=True)
                
                lookup_1h = {int(idx.timestamp()): row.to_dict() for idx, row in df_1h.iterrows()}
                lookup_15m = {int(idx.timestamp()): row.to_dict() for idx, row in df_15m.iterrows()}
                    
                for c in candles:
                    c_time = c['time']
                    prev_1h_ts = ((c_time - 2700) // 3600) * 3600 + 2700 - 3600
                    if h_data := lookup_1h.get(prev_1h_ts):
                       c.update(h_data)
                    prev_15m_ts = (c_time // 900) * 900 - 900
                    if m15_data := lookup_15m.get(prev_15m_ts):
                        c.update(m15_data)
                        c['min15_high'] = m15_data.get('hourly_high', m15_data.get('high', 0))
                        c['min15_low'] = m15_data.get('hourly_low', m15_data.get('low', 0))
                        c['min15_close'] = m15_data.get('hourly_close', m15_data.get('close', 0))
                        # Helper for robust lookup
                        def get_v(d, keys, fallback=0):
                             for k in keys:
                                 if v := d.get(k): return v
                                 # Case-insensitive
                                 for dk in d.keys():
                                     if str(dk).lower() == k.lower(): return d[dk]
                             return fallback

                        c['min15_volume'] = get_v(m15_data, ['hourly_volume', 'volume'])
                        c_body = abs(c['min15_close'] - c['min15_open'])
                        c_range = c['min15_high'] - c['min15_low']
                        c_tail = min(c['min15_open'], c['min15_close']) - c['min15_low']
                        c['min15_is_hammer'] = 1 if (c_range > 0 and c_tail / c_range >= 0.6) else 0
            except Exception as e:
                logging.error(f"Backtest Indicator Calc Failed: {e}")

            # Simulation variables
            pos = None
            entry_p = 0
            target_p = 0
            sl_p = 0
            s_name = ""
            total_pnl = 0
            e_time_ts = 0
            a_basis = ""
            
            res_obj = {"markers": [], "trades": [], "totalPnL": 0}

            for i in range(3, len(candles)):
                curr = candles[i]
                curr_dt = datetime.fromtimestamp(curr['time'])
                curr_tod = curr_dt.time()
                
                if pos == "LONG":
                    exit_price = 0
                    reason = ""
                    high, low, close = float(curr['high']), float(curr['low']), float(curr['close'])
                    
                    if high >= target_p:
                        exit_price = target_p
                        reason = "T"
                    elif low <= sl_p:
                        exit_price = sl_p
                        reason = "SL"
                    elif curr_tod >= TradingConfig.MARKET_SQUARE_OFF_TIME and table != 'strategies_v2':
                        exit_price, reason = close, "SQUARE OFF"
                    elif i == len(candles) - 1:
                        exit_price, reason = close, "SQUARE OFF"
                    
                    if reason:
                        pnl = (exit_price - entry_p) * TradingConfig.QUANTITY - (2 * TradingConfig.BROKERAGE)
                        res_obj["trades"].append({
                            "strategy": s_name,
                            "entry_time": datetime.fromtimestamp(e_time_ts).strftime('%Y-%m-%d %H:%M:%S'),
                            "entry_unix": e_time_ts, "entry_price": entry_p,
                            "exit_time": curr_dt.strftime('%Y-%m-%d %H:%M:%S'),
                            "exit_unix": curr['time'], "exit_price": exit_price,
                            "profit": pnl, "exit_reason": reason, "basis": a_basis
                        })
                        res_obj["markers"].append({
                            "time": e_time_ts, "position": "belowBar", "color": "#3fb950", "shape": "arrowUp",
                            "text": f"BUY {s_name} @ {entry_p:.1f} (T: {target_p:.1f}, SL: {sl_p:.1f})", "size": 2
                        })
                        results_e_time = datetime.fromtimestamp(e_time_ts).strftime('%H:%M')
                        res_obj["markers"].append({
                            "time": curr['time'], "position": "aboveBar", "color": "#f85149", "shape": "arrowDown",
                            "text": f"SELL {reason} @ {exit_price:.1f} ({pnl:+.1f}) [Buy: {results_e_time}]", "size": 2
                        })
                        total_pnl += pnl
                        pos = None
                        continue

                if pos is None and TradingConfig.MARKET_BUY_START_TIME <= curr_tod < TradingConfig.MARKET_BUY_END_TIME:
                    valid_signals = active_strats
                    if table == 'strategies_v2':
                        interval = 300
                        if i > 0: interval = candles[i]['time'] - candles[i-1]['time']
                        if interval <= 905 and curr_dt.minute != 10: valid_signals = []
                    elif table == 'strategies_15_min':
                        interval = 300
                        if i > 0: interval = candles[i]['time'] - candles[i-1]['time']
                        if interval <= 305 and curr_dt.minute not in [10, 25, 40, 55]: valid_signals = []
                    
                    if valid_signals:
                        signal = get_strategy_signal(candles[:i+1], active_strategies=valid_signals, shared_cursor=shared_cursor, external_context={'is_backtest': True})
                        if signal:
                            s_name, target_dist, sl_dist, a_basis = signal
                            curr['signal'] = s_name
                            pos, entry_p = "LONG", float(curr['close'])
                            e_time_ts = candles[i+1]['time'] if i + 1 < len(candles) else curr['time'] + (TradingConfig.CANDLE_INTERVAL * 60)
                            target_p, sl_p = entry_p + target_dist, entry_p - sl_dist
            
            res_obj["totalPnL"] = total_pnl
            enriched = []
            for c in candles:
                enriched.append({
                    'time': c['time'], 'open': c['open'], 'high': c['high'], 'low': c['low'], 'close': c['close'],
                    'volume': c.get('volume', 0), 'signal': c.get('signal', ""),
                    'rsi2': c.get('hourly_rsi_2', c.get('rsi2')), 'adx14': c.get('hourly_adx_14', c.get('adx14')),
                    'sma5': c.get('hourly_sma_5', c.get('sma5')), 'ema20': c.get('hourly_ema_20', c.get('ema20')),
                    'sma100': c.get('hourly_sma_100', c.get('sma100'))
                })
            res_obj["candles"] = enriched
            
            with BACKTEST_LOCK:
                BACKTEST_JOBS[jid] = {"status": "complete", "result": clean_nan(res_obj), "end_time": time_module.time()}
            logging.info(f"BACKTEST [{jid}] COMPLETE: Found {len(res_obj['trades'])} trades. totalPnL: {total_pnl}")

        except Exception as e:
            import traceback
            err_msg = traceback.format_exc()
            logging.error(f"Backtest Job [{jid}] Error: {err_msg}")
            with BACKTEST_LOCK:
                BACKTEST_JOBS[jid] = {"status": "error", "error": str(e)}
        finally:
            if db_conn: db_conn.close()

    # Start the job in a background thread
    threading.Thread(target=background_backtest, args=(job_id, data)).start()
    return jsonify({"job_id": job_id, "status": "running"})


@app.route('/api/auth-status')
def get_auth_status():
    """Checks if the bot is waiting for authentication with 12-hour timeout."""
    global access_token, access_token_timestamp
    
    is_authenticated = access_token is not None
    
    # Enforce 12-hour session timeout
    if is_authenticated and access_token_timestamp:
        elapsed = time_module.time() - access_token_timestamp
        if elapsed > 12 * 3600: # 12 hours
            logging.info("Session expired (12-hour limit). Clearing access token.")
            access_token = None
            access_token_timestamp = None
            is_authenticated = False

    logging.debug(f"Auth Status Check: MODE={TradingConfig.MODE}, is_authenticated={is_authenticated}, token_present={access_token is not None}")

    response = jsonify({
        "needs_auth": TradingConfig.MODE == 'LIVE' and not is_authenticated,
        "login_url": login_url,
        "is_authenticated": is_authenticated
    })
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '-1'
    return response

@app.route('/api/submit-auth', methods=['POST'])
def submit_auth():
    """Receives the auth code from the UI and triggers the bot thread."""
    global received_auth_code
    code = request.json.get('code')
    if code:
        received_auth_code = code
        auth_event.set()
        return jsonify({"status": "received"})
    return jsonify({"error": "No code provided"}), 400

def get_dashboard_data_1hr():
    """Compiles trading data for the 1hr dashboard."""
    try:
        from strategies import TradingConfig
        import os, pandas as pd, numpy as np
        from datetime import datetime
        
        candle_file = TradingConfig.get_1hr_candle_file(active_date)
        trade_file = TradingConfig.get_1hr_trade_file(active_date)
        
        chart_data = []
        if os.path.exists(candle_file):
            try:
                # Read CSV robustly
                df = pd.read_csv(candle_file, on_bad_lines='skip')
                if not df.empty:
                    df['date'] = pd.to_datetime(df['date'], format='mixed', errors='coerce')
                    df = df.dropna(subset=['date'])
                    df = df.sort_values('date').drop_duplicates(subset=['date'], keep='last')
                    
                    # Fill NaN with None for valid JSON serialization
                    df = df.where(pd.notnull(df), None)
                    
                    for _, row in df.iterrows():
                        chart_data.append({
                            'time': int(row['date'].to_pydatetime().timestamp()),
                            'open': float(row['open']) if row['open'] is not None else 0,
                            'high': float(row['high']) if row['high'] is not None else 0,
                            'low': float(row['low']) if row['low'] is not None else 0,
                            'close': float(row['close']) if row['close'] is not None else 0,
                            'volume': int(row['volume']) if 'volume' in row and row['volume'] is not None and not pd.isna(row['volume']) else 0,
                            'signal': str(row.get('signal', "")) if row.get('signal') else "",
                            'rsi2': float(row['rsi2']) if 'rsi2' in row and row['rsi2'] is not None else None,
                            'adx14': float(row['adx14']) if 'adx14' in row and row['adx14'] is not None else None,
                            'sma5': float(row['sma5']) if 'sma5' in row and row['sma5'] is not None else None,
                            'ema20': float(row['ema20']) if 'ema20' in row and row['ema20'] is not None else None,
                            'sma100': float(row['sma100']) if 'sma100' in row and row['sma100'] is not None else None,
                        })
            except Exception as e:
                logging.error(f"Error reading 1hr candle file: {e}")
                
        markers = []
        total_pnl = 0
        trade_count = 0
        trade_history = []
        
        trade_files = []
        if os.path.exists(trade_file):
            trade_files.append(trade_file)

        for t_file in trade_files:
            try:
                trade_df = pd.read_csv(t_file, on_bad_lines='skip')
                if not trade_df.empty:
                    trade_df_clean = trade_df.replace({np.nan: None})
                    trade_count += len(trade_df)
                    file_pnl = float(pd.to_numeric(trade_df['profit'], errors='coerce').fillna(0).sum())
                    total_pnl += file_pnl
                    trade_history.extend(trade_df_clean.to_dict('records'))
                    
                for _, t in trade_df.iterrows():
                    try:
                        e_dt_naive = pd.to_datetime(t['entry_time'], errors='coerce')
                        if pd.isna(e_dt_naive): continue
                        try:
                            e_dt_aware = e_dt_naive.tz_localize('Asia/Kolkata')
                        except TypeError:
                            e_dt_aware = e_dt_naive.tz_convert('Asia/Kolkata')
                            
                        e_time = (int(e_dt_aware.timestamp()) // 3600) * 3600
                        exit_time_str = "OPEN"
                        if not pd.isna(t.get('exit_time')):
                            exit_time_str = pd.to_datetime(t['exit_time']).strftime('%H:%M:%S')
                            
                        reason = str(t.get('exit_reason') or 'SQUARE OFF')
                        target_p = float(t.get('target_price') or 0)
                        sl_p = float(t.get('sl_price') or 0)
                        entry_p = float(t.get('entry_price') or 0)
                        strat_label = t.get('strategy') or 'Unknown'
                        
                        if reason == 'SQUARE OFF':
                            entry_text = f"BUY [{strat_label}] @ {entry_p:.1f} (SQ: {exit_time_str})"
                        else:
                            entry_text = f"BUY [{strat_label}] @ {entry_p:.1f} (T: {target_p:.1f}, SL: {sl_p:.1f})"

                        markers.append({
                            'time': e_time, 'position': 'belowBar', 
                            'color': '#3fb950', 'shape': 'arrowUp', 'text': entry_text,
                            'size': 2
                        })
                            
                        if not pd.isna(t.get('exit_time')) and str(t.get('exit_time')).strip() not in ['', 'None', 'nan', 'NaT']:
                            x_dt_naive = pd.to_datetime(t['exit_time'], errors='coerce')
                            if not pd.isna(x_dt_naive):
                                try:
                                    x_dt_aware = x_dt_naive.tz_localize('Asia/Kolkata')
                                except TypeError:
                                    x_dt_aware = x_dt_naive.tz_convert('Asia/Kolkata')
                                    
                                x_time = (int(x_dt_aware.timestamp()) // 3600) * 3600
                                safe_exit_price = float(t.get('exit_price') or 0)
                                safe_profit = float(t.get('profit') or 0)
                                entry_time_str = pd.to_datetime(t['entry_time']).strftime('%H:%M')
                                markers.append({
                                    'time': x_time, 'position': 'aboveBar', 
                                    'color': '#f85149', 'shape': 'arrowDown', 
                                    'text': f"SELL @ {safe_exit_price:.1f} ({safe_profit:.2f}) [Buy: {entry_time_str}]",
                                    'size': 2
                                })
                    except Exception as e:
                        logging.warning(f"Skipping 1hr trade marker due to error: {e}")
            except Exception as e:
                logging.error(f"Error reading 1hr trade file {t_file}: {e}")

        try:
            trade_history.sort(key=lambda x: str(x.get('entry_time', '')), reverse=False)
        except: pass

        return clean_nan({
            "candles": chart_data, "markers": markers, "trades": trade_history,
            "stats": {"pnl": total_pnl, "trades": trade_count, "mode": TradingConfig.MODE, "symbol": TradingConfig.SYMBOL_NAME + " (1 HR)", "last_siren_ts": last_siren_timestamp}
        })
    except Exception as e:
        logging.error(f"1hr Snapshot error: {e}")
        return None

# --- CHART DATA EXPORT ---
def update_chart_file():
    """Generates JS files for legacy support and dashboards."""
    # 1. GENERATE DEFAULT DASHBOARD DATA (5-MIN)
    data = get_dashboard_data()
    if data and data['candles']:
        import datetime
        first_candle_time = data['candles'][0]['time']
        year = datetime.datetime.fromtimestamp(first_candle_time, tz=datetime.timezone.utc).year
        filename = f'current_data_{year}.js'
        
        js_content = f"window.CANDLE_DATA = {json.dumps(data['candles'])};\nwindow.MARKER_DATA = {json.dumps(data['markers'])};\nwindow.TRADE_HISTORY = {json.dumps(data['trades'])};\nwindow.STATS = {json.dumps(data['stats'])};"
        try:
            records_dir = APP_CONFIG.get('records_dir', './')
            if not os.path.exists(records_dir):
                os.makedirs(records_dir)
                
            full_path = os.path.join(records_dir, filename)
            with open(full_path, 'w', encoding='utf-8') as f: f.write(js_content)
            # Maintain generic file for default dropdown view
            with open('current_data.js', 'w', encoding='utf-8') as f: f.write(js_content)
        except Exception as e: logging.error(f"JS Export error (5min): {e}")

    # 2. GENERATE 1-HR DASHBOARD DATA
    data_1hr = get_dashboard_data_1hr()
    if data_1hr and data_1hr['candles']:
        import datetime
        first_candle_time = data_1hr['candles'][0]['time']
        year = datetime.datetime.fromtimestamp(first_candle_time, tz=datetime.timezone.utc).year
        filename_1hr = f'current_data_{year}_1hr.js'
        
        js_content_1hr = f"window.CANDLE_DATA = {json.dumps(data_1hr['candles'])};\nwindow.MARKER_DATA = {json.dumps(data_1hr['markers'])};\nwindow.TRADE_HISTORY = {json.dumps(data_1hr['trades'])};\nwindow.STATS = {json.dumps(data_1hr['stats'])};"
        try:
            records_dir = APP_CONFIG.get('records_dir', './')
            if not os.path.exists(records_dir):
                os.makedirs(records_dir)
                
            full_path_1hr = os.path.join(records_dir, filename_1hr)
            with open(full_path_1hr, 'w', encoding='utf-8') as f: f.write(js_content_1hr)
            # Maintain generic 1hr file
            with open('current_data_1hr.js', 'w', encoding='utf-8') as f: f.write(js_content_1hr)
        except Exception as e: logging.error(f"JS Export error (1hr): {e}")


@app.route('/api/save-record', methods=['POST', 'OPTIONS'])
def save_chart_record():
    """Saves backtest/dashboard records directly to the project folder."""
    if request.method == 'OPTIONS':
        return jsonify({"status": "ok"})
        
    try:
        data = request.json
        filename = data.get('filename')
        content = data.get('content')
        
        if not filename or not content:
            return jsonify({"error": "Missing filename or content"}), 400
            
        # Security: Prevent path traversal
        filename = os.path.basename(filename)
        if not filename.endswith('.js'):
             return jsonify({"error": "Only .js files allowed"}), 400

        records_dir = APP_CONFIG.get('records_dir', './')
        if not os.path.exists(records_dir):
            os.makedirs(records_dir)
            
        full_path = os.path.join(records_dir, filename)
        with open(full_path, 'w', encoding='utf-8') as f:
            f.write(content)
            
        logging.info(f"Record saved directly to project: {full_path}")
        return jsonify({"status": "success", "path": full_path})
    except Exception as e:
        logging.error(f"Failed to save record: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/')
def home():
    return send_from_directory('', 'chart.html')

@app.route('/api/test-siren', methods=['POST'])
def test_siren_api():
    """Manually triggers the siren timestamp for testing UI alerts."""
    global last_siren_timestamp
    last_siren_timestamp = time_module.time()
    logging.info("Siren triggered via Test API")
    return jsonify({"status": "triggered", "ts": last_siren_timestamp})

@app.route('/api/data')
def get_live_data():
    """Returns data as JSON."""
    data = get_dashboard_data()
    return jsonify(data) if data else (jsonify({"error": "No data"}), 404)

@app.route('/api/data_1hr')
def get_live_data_1hr():
    """Returns 1hr dashboard data as JSON."""
    data = get_dashboard_data_1hr()
    return jsonify(data) if data else (jsonify({"error": "No data"}), 404)

@app.route('/api/strategies', methods=['GET'])
def list_strategies():
    """Lists all strategies from the database."""
    table = request.args.get('table', 'strategies')
    strategies = get_all_strategies(table=table)
    return jsonify(strategies)

def reload_active_strategies_cache():
    global active_strategies_cache
    try:
        active_strategies_cache = get_active_strategies('strategies') + get_active_strategies('strategies_v2')
        logging.info(f"Dynamically reloaded {len(active_strategies_cache)} strategies into live cache.")
    except Exception as e:
        logging.error(f"Failed to reload strategies cache: {e}")

@app.route('/api/strategies/add', methods=['POST'])
def add_new_strategy():
    data = request.json
    table = data.get('table', 'strategies')
    add_strategy(data['name'], data['params'], table=table)
    reload_active_strategies_cache()
    return jsonify({"status": "success"})

@app.route('/api/strategies/update', methods=['POST'])
def update_existing_strategy():
    data = request.json
    table = data.get('table', 'strategies')
    update_strategy(data['id'], data['name'], data['params'], data.get('is_active', 1), table=table)
    reload_active_strategies_cache()
    return jsonify({"status": "success"})

@app.route('/api/strategies/delete/<int:strat_id>', methods=['POST', 'OPTIONS'])
def remove_strategy(strat_id):
    if request.method == 'OPTIONS':
        return jsonify({"status": "ok"})
    
    # Try getting table from JSON body first, then query args
    table = 'strategies'
    if request.is_json:
        data = request.json
        if data: table = data.get('table', 'strategies')
    else:
        table = request.args.get('table', 'strategies')
        
    delete_strategy(strat_id, table=table)
    reload_active_strategies_cache()
    return jsonify({"status": "success"})


@app.route('/api/delete-trade', methods=['POST'])
def remove_trade_record():
    """Deletes a specific trade from the active CSV log based on entry time and strategy name."""
    try:
        data = request.json
        strategy_name = data.get('strategy')
        entry_time = data.get('entry_time')

        if not strategy_name or not entry_time:
            return jsonify({"error": "Missing trade identifiers"}), 400

        from strategies import TradingConfig
        from datetime import datetime
        import pandas as pd
        import os

        # Active trade file assumption
        active_date = datetime.now().strftime("%Y")
        trade_file = TradingConfig.get_trade_file(active_date)
        
        if not os.path.exists(trade_file):
             return jsonify({"error": "Trade log file not found"}), 404
             
        # Use stratergy alternate path check identical to snapshot builder
        trade_files_to_check = [trade_file]
        strat_trade_file = os.path.join('stratergy', os.path.basename(trade_file))
        if os.path.exists(strat_trade_file) and strat_trade_file != trade_file:
             trade_files_to_check.append(strat_trade_file)
             
        deleted = False
        for t_file in trade_files_to_check:
             try:
                 df = pd.read_csv(t_file, on_bad_lines='skip')
                 # Normalize headers identically to `update_chart_file` logic
                 if 'Entry Time' in df.columns:
                     df = df.rename(columns={'Entry Time': 'entry_time', 'Strategy': 'strategy'})
                     
                 # Drop row matching string values
                 original_len = len(df)
                 df = df[~((df['strategy'] == strategy_name) & (df['entry_time'] == entry_time))]
                 
                 if len(df) < original_len:
                      df.to_csv(t_file, index=False)
                      deleted = True
                      logging.info(f"Deleted trade [{strategy_name} @ {entry_time}] from {t_file}")
             except Exception as e:
                 logging.error(f"Failed processing {t_file} for deletion: {e}")
                 
        if deleted:
            # Rebuild chart js data instantly
            update_chart_file()
            return jsonify({"status": "success"})
        else:
            return jsonify({"error": "Trade not found in logs"}), 404

    except Exception as e:
        import traceback
        logging.error(f"Delete Trade API Error: {traceback.format_exc()}")
        return jsonify({"error": str(e)}), 500


@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

@app.route('/<path:path>')
def serve_static(path):
    return send_from_directory('.', path)

# --- CHART PREPARATION UTILS ---
def prepare_initial_charts():
    logging.info("Preparing initial charts...")
    update_chart_file()

def run_bot():
    """Wrapper to run the trading bot logic with state recovery."""
    global candlestick_data, hourly_candlestick_data, trades, position, active_strategy, active_basis, last_trade_candle, entry_price, entry_time
    global target_price_level, sl_price_level, target_dist, sl_dist, active_date, current_quantity
    global active_entry_order_id, active_target_order_id, active_sl_order_id, active_strategy_table, bot_trailing_enabled
    
    # 1. Reset base buffers
    candlestick_data = []
    trades = []
    position = None
    active_strategy = None
    active_basis = ""
    last_trade_candle = None
    active_date = datetime.now().strftime("%Y") 

    # 2. STATE RECOVERY: Load last trade from CSV to prevent re-entry on restart
    try:
        t_file_5m = TradingConfig.get_trade_file(active_date)
        t_file_1h = TradingConfig.get_1hr_trade_file(active_date)
        
        last_trades = []
        for t_file in [t_file_5m, t_file_1h]:
            if os.path.exists(t_file):
                try:
                    df = pd.read_csv(t_file, on_bad_lines='skip')
                    if not df.empty:
                        last_trades.append(df.iloc[-1])
                except Exception as e:
                    pass

        if last_trades:
            last_trade = sorted(last_trades, key=lambda x: pd.to_datetime(x['entry_time']))[-1]
            
            # A. Set last_trade_candle to prevent re-entry on the same candle
            last_entry_dt = pd.to_datetime(last_trade['entry_time'])
            last_trade_candle = last_entry_dt.strftime('%Y-%m-%d %H:%M:%S')
            
            # B. RECOVER OPEN POSITION (if no exit price exists)
            exit_val = last_trade.get('exit_price')
            if pd.isna(exit_val) or str(exit_val).strip() == "":
                logging.info(f"RECOVERING OPEN POSITION: Strategy={last_trade['strategy']} @ {last_trade['entry_price']}")
                position = "LONG" # Bot currently only calculates LONG entries
                entry_price = float(last_trade['entry_price'])
                entry_time = last_entry_dt.to_pydatetime()
                active_strategy = str(last_trade['strategy'])
                active_basis = str(last_trade.get('basis', ''))
                target_price_level = float(last_trade.get('target_price', 0))
                sl_price_level = float(last_trade.get('sl_price', 0))
                current_quantity = int(last_trade.get('quantity', TradingConfig.QUANTITY))
                active_entry_order_id = last_trade.get('entry_order_id')
                active_target_order_id = last_trade.get('target_order_id')
                active_sl_order_id = last_trade.get('sl_order_id')
                
                # Deduce table and trailing from cache (loaded in main)
                global active_strategy_table
                for s in active_strategies_cache:
                    if s['name'] == active_strategy:
                        active_strategy_table = s.get('table_source')
                        if 'trailing' in s.get('params', {}):
                            bot_trailing_enabled = True
                        break
                logging.info("Position fully restored. Bot will continue monitoring Target and SL.")

            logging.info(f"State recovered: Last trade candle was {last_trade_candle}")
    except Exception as e:
        logging.error(f"Trade log recovery failed: {e}")
                
    # 2b. Always load current year's candles for priming indicators
    try:
        candle_file = TradingConfig.get_candle_file(active_date)
        if os.path.exists(candle_file):
            try:
                c_df = pd.read_csv(candle_file, on_bad_lines='skip')
                if not c_df.empty:
                    # Load last 2000 candles into buffer for immediate strategy evaluation
                    past_candles = c_df.tail(2000).to_dict('records')
                    # Ensure the loaded signal column doesn't interfere with new signals
                    for c in past_candles:
                        if 'signal' not in c: c['signal'] = ""
                    
                    candlestick_data = past_candles
                    logging.info(f"State recovered: Loaded {len(candlestick_data)} past 5-min candles.")
                    
                    last_c = c_df.iloc[-1]
                    if "SELL" not in str(last_c.get('signal', '')) and "BUY" in str(last_c.get('signal', '')):
                        if not position: # Only log if we didn't already recover it from trade log
                            logging.warning("Detected potentially unclosed BUY signal in logs. Please verify position.")
            except Exception as e:
                logging.error(f"Candle data recovery failed: {e}")
        
        # Load 1-hour candles for priming indicators (SMA100 needs 100 hours)
        h_candle_file = TradingConfig.get_1hr_candle_file(active_date)
        if os.path.exists(h_candle_file):
            try:
                h_df = pd.read_csv(h_candle_file, on_bad_lines='skip')
                if not h_df.empty:
                    # Rename 'date' back to 'datetime' for strategy_evaluator compatibility if needed
                    if 'date' in h_df.columns:
                        h_df = h_df.rename(columns={'date': 'datetime'})
                    
                    past_h_candles = h_df.tail(200).to_dict('records')
                    hourly_candlestick_data = past_h_candles
                    logging.info(f"State recovered: Loaded {len(hourly_candlestick_data)} past hourly candles for SMA100.")
            except Exception as e:
                logging.error(f"Hourly candle recovery failed: {e}")
    except Exception as e:
        logging.error(f"State recovery failed: {e}")

    # 3. Initialize Live Connection
    logging.info(">>> SYSTEM START: INITIALIZING LIVE UPSTOX DATA STREAM <<<")
    global access_token, access_token_timestamp
    access_token = get_access_token()
    if not access_token:
        logging.error("CRITICAL: Failed to get access token. Retrying in 30 seconds...")
        time_module.sleep(30)
        return run_bot() # Recursive retry for robust startup
    
    access_token_timestamp = time_module.time()
        
    configuration = upstox_client.Configuration()
    configuration.access_token = access_token
    api_client = upstox_client.ApiClient(configuration)

    # 4. Diagnostic Check: Verify token validity before starting stream
    try:
        from upstox_client import UserApi
        user_api = UserApi(api_client)
        profile = user_api.get_profile("2.0")
        logging.info(f"Successfully authenticated as: {profile.data.user_name} ({profile.data.email})")
    except Exception as e:
        logging.error(f"AUTHENTICATION DIAGNOSTIC FAILED: {e}")
        logging.warning("Continuing to attempt WebSocket, but handshake might fail due to invalid token.")

    from upstox_client.feeder.market_data_streamer_v3 import MarketDataStreamerV3
    
    # Initialize streamer without instruments in constructor to ensure clean handshake
    streamer = MarketDataStreamerV3(api_client)
    
    def on_open():
        logging.info("WebSocket Handshake Successful! Connected to Upstox.")
        # Subscribe to instruments after connection is established
        instrument = TradingConfig.INSTRUMENT_TOKEN
        logging.info(f"Subscribing to Market Data for: {instrument}")
        streamer.subscribe([instrument], "full")

    def handle_stream_error(e):
        logging.error(f"WebSocket Error: {e}")
        if "403" in str(e):
            logging.error(">>> CRITICAL 403: Rejection by Upstox. Possible reasons:")
            logging.error("1. 'Market Data' permission missing in your Upstox App settings (Check Developer Console).")
            logging.error("2. Another instance of this bot is already connected with the same API Key.")
            logging.error("3. The Instrument Token (NSE_FO|51714) might be invalid for your current subscription/market.")

    streamer.on("message", on_message)
    streamer.on("open", on_open)
    streamer.on("error", handle_stream_error)
    streamer.on("close", lambda code, reason: logging.warning(f"WebSocket Closed: {code} - {reason}"))
    
    # Start connection
    try:
        streamer.connect()
    except Exception as e:
        logging.error(f"Failed to initiate streamer connection: {e}")
        time_module.sleep(10)
        return run_bot()
        
    # Maintain connection until bot is stopped
    while not bot_stop_event.is_set():
        time_module.sleep(5)
    
    logging.info("Disconnecting streamer...")
    streamer.disconnect()

# --- MAIN ---
def main():
    global bot_thread
    # Force Live Mode Setup
    TradingConfig.MODE = 'LIVE'
    logging.info(f">>> CRITICAL: INITIALIZING IN {TradingConfig.MODE} MODE <<<")
    
    init_db()
    
    # 0. Cache strategies immediately on start for performance
    # 0. Cache strategies from ALL tables
    global active_strategies_cache
    try:
        # Load V1
        strategies_v1 = get_active_strategies(table='strategies')
        # Load V2 
        strategies_v2 = get_active_strategies(table='strategies_v2')
        # Load 15m
        strategies_15m = get_active_strategies(table='strategies_15_min')
        
        # Merge lists
        active_strategies_cache = strategies_v1 + strategies_v2 + strategies_15m
        
        logging.info(f"Loaded {len(active_strategies_cache)} strategies (V1: {len(strategies_v1)}, 1Hr_V2: {len(strategies_v2)}, 15m: {len(strategies_15m)}) into live cache.")
    except Exception as e:
        logging.error(f"Initial strategy cache failed: {e}")
        active_strategies_cache = []

    prepare_initial_charts()
    
    records_path = os.path.abspath(APP_CONFIG.get('records_dir', '.'))
    logging.info(f">>> RECORDS DIRECTORY: {records_path}")
    
    bot_thread = threading.Thread(target=run_bot)
    bot_thread.daemon = True
    bot_thread.start()
    
    display_url = BASE_URL.rstrip('/')
    webbrowser.open(display_url) 
    logging.info(f"Dashboard @ {display_url}")
    logging.info("Strategy API Routes Registered & Ready.")
    app.run(host='0.0.0.0', port=PORT, debug=False, use_reloader=False)

if __name__ == "__main__":
    main()