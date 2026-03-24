import json
import logging
from db_connection import get_db_connection
from strategy_evaluator import build_market_context, resample_candles
from strategy_shared import evaluate_strategy_rules, format_basis
import pandas as pd

def init_strategies_1_hr():
    conn = get_db_connection()
    if not conn: return
    try:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS strategies_v2 (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(150) UNIQUE NOT NULL,
                params TEXT NOT NULL,
                is_active TINYINT(1) DEFAULT 1
            )
        ''')
        
        default_strategies_1_hr = [
            ("Connors RSI-2", json.dumps({
                "target_mode": "sql",
                "target": "hourly_sma_5",
                "sl_mode": "sql",
                "sl": "curr_low - 10",
                "protocol_rules": [
                    {"f1": "hourly_close", "op": ">", "f2": "hourly_sma_100", "log": "AND"},
                    {"f1": "hourly_rsi_2", "op": "<", "f2": "5", "log": "NONE"}
                ]
            })),
            ("Holy Grail ADX", json.dumps({
                "target_mode": "sql",
                "target": "hourly_swing_high_20",
                "sl_mode": "sql",
                "sl": "LEAST(prev_candle_low, second_prev_candle_low) - 5",
                "trailing": {
                     "type": "ema",
                     "period": 20,
                     "timeframe": "hourly",
                     "partial_exit_pct": 0.50
                },
                "protocol_rules": [
                    {"f1": "hourly_adx_14", "op": ">", "f2": "30", "log": "AND"},
                    {"f1": "hourly_low", "op": "<=", "f2": "hourly_ema_20", "log": "AND"},
                    {"f1": "hourly_close", "op": ">", "f2": "hourly_ema_20", "log": "NONE"}
                ]
            }))
        ]
        
        for name, params in default_strategies_1_hr:
            cursor.execute("SELECT id FROM strategies_v2 WHERE name = %s", (name,))
            row = cursor.fetchone()
            if not row:
                cursor.execute("INSERT INTO strategies_v2 (name, params) VALUES (%s, %s)", (name, params))

        conn.commit()
    except Exception as e:
        logging.error(f"Error initializing strategies V2 (1hr) table: {e}")
    finally:
        conn.close()

def get_active_strategies_1_hr():
    conn = get_db_connection()
    if not conn: return []
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM strategies_v2 WHERE is_active = 1")
        rows = cursor.fetchall()
        
        strategies = []
        for row in rows:
            row['params'] = json.loads(row['params'])
            row['table_source'] = 'strategies_v2'
            strategies.append(row)
        return strategies
    finally:
        conn.close()

def evaluate_custom_sql(custom_sql, context, cursor):
    import re
    processed_sql = custom_sql
    for key in sorted(context.keys(), key=len, reverse=True):
        pattern = r'\b' + re.escape(key) + r'\b'
        if re.search(pattern, processed_sql, re.IGNORECASE):
            processed_sql = re.sub(pattern, f"%({key})s", processed_sql, flags=re.IGNORECASE)
    
    query = f"SELECT 1 WHERE {processed_sql}"
    cursor.execute(query, context)
    return bool(cursor.fetchone())

def calc_dynamic_target_sl(p, is_target, context, cursor):
    mode_key = 'target_mode' if is_target else 'sl_mode'
    val_key = 'target' if is_target else 'sl'
    cap_key = 'target_cap' if is_target else 'sl_cap'
    
    mode = p.get(mode_key, 'fixed')
    raw_val = p.get(val_key, 100 if is_target else 35)
    cap = float(p.get(cap_key, 1000))
    
    if mode == 'fixed':
        try: return float(raw_val)
        except: return 100.0 if is_target else 35.0
    
    processed_formula = str(raw_val).lower()
    import re
    processed_formula = re.sub(r"curr\['([a-z0-9\_]+)'\]", r"\1", processed_formula)
    processed_formula = re.sub(r"prev\['([a-z0-9\_]+)'\]", r"prev_candle_\1", processed_formula)
    processed_formula = processed_formula.replace('min(', 'LEAST(').replace('max(', 'GREATEST(')
    
    for key in sorted(context.keys(), key=len, reverse=True):
        pattern = r'\b' + re.escape(key) + r'\b'
        if re.search(pattern, processed_formula):
            processed_formula = re.sub(pattern, f"%({key})s", processed_formula)
    
    try:
        cursor.execute(f"SELECT ({processed_formula})", context)
        res = cursor.fetchone()
        
        res_val = list(res.values())[0] if isinstance(res, dict) else res[0]
        level = float(res_val if res_val is not None else raw_val)
        curr_close = context['curr_close']
        
        dist = (level - curr_close) if is_target else (curr_close - level)
        return min(float(dist), cap)
    except Exception as e:
        logging.error(f"SQL Target Error: {e}")
        return 100.0 if is_target else 35.0

def get_strategy_signal_1_hr(candles, active_strategies=None, shared_cursor=None, external_context=None, hourly_candles=None):
    cursor = shared_cursor
    conn = None
    if cursor is None:
        conn = get_db_connection()
        if not conn: return None
        cursor = conn.cursor(dictionary=True)
        
    try:
        if active_strategies is None:
            active_strategies = get_active_strategies_1_hr()
            
        if not active_strategies or len(candles) < 4:
            return None
            
        # Strict Timeframe Guard (Skipped during Backtests)
        is_backtest = (external_context or {}).get('is_backtest', False)
        if not is_backtest and candles:
            try:
                from datetime import datetime, timedelta
                last_candle_time_str = candles[-1].get('datetime', '')
                if last_candle_time_str:
                    last_dt = datetime.strptime(last_candle_time_str, '%Y-%m-%d %H:%M:%S')
                    # Live candles are 5-minute intervals. 
                    # For Hourly strategies, we only act on the candle that completes the hour.
                    # Since we use offset 15m, the hourly candles are 09:15-10:15, 10:15-11:15 etc.
                    # The 5m candle that CLOSES at 10:15 is the one with start time 10:10.
                    if last_dt.minute != 10: # This means the NEXT candle start is 10:15
                        return None
            except Exception as e:
                pass
            
        # Resample the incoming 1-minute candles array to 1-hour timeframe Offset 15m
        df = pd.DataFrame(candles)
        resampled_df = resample_candles(df, '1h', offset='15min')
        
        if len(resampled_df) < 4:
            return None
            
        resampled_candles = resampled_df.to_dict('records')
        # Ensure strategy_table is in external_context for optimized evaluator logging
        ext_ctx = (external_context or {}).copy()
        ext_ctx['strategy_table'] = 'strategies_v2'
            
        context = build_market_context(resampled_candles, ext_ctx, hourly_candles=hourly_candles)
        if not context: return None

        for s in active_strategies:
            p = s['params']

            custom_sql = p.get('protocol_sql')
            rules = p.get('protocol_rules', [])
            
            if custom_sql:
                if not evaluate_custom_sql(custom_sql, context, cursor):
                    continue
                basis = f"Custom SQL Matched: {custom_sql}"
            elif rules:
                if not evaluate_strategy_rules(rules, context, cursor):
                    continue
                basis = format_basis(rules, context)
            else:
                continue

            target = calc_dynamic_target_sl(p, True, context, cursor)
            sl = calc_dynamic_target_sl(p, False, context, cursor)

            return s['name'], target, sl, basis
                
    except Exception as e:
        logging.error(f"1-Hr Strategy Error: {e}")
    finally:
        if conn:
            conn.close()
    return None
