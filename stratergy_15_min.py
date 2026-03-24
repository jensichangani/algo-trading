import json
import logging
from db_connection import get_db_connection
from strategy_evaluator import build_market_context, resample_candles
from strategy_shared import evaluate_strategy_rules, format_basis
import pandas as pd
from stratergy_1_hr import calc_dynamic_target_sl, evaluate_custom_sql

def init_strategies_15_min():
    conn = get_db_connection()
    if not conn: return
    try:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS strategies_15_min (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(150) UNIQUE NOT NULL,
                params TEXT NOT NULL,
                is_active TINYINT(1) DEFAULT 1
            )
        ''')
        
        default_strategies_15_min = [
            ("Liquidity Sweep 15m", json.dumps({
                "target_mode": "sql",
                "target": "origin_high_20",
                "sl_mode": "sql",
                "sl": "curr_low - 2",
                "protocol_rules": [
                     {"f1": "min15_pierced_prev_low", "op": "=", "f2": "1", "log": "AND"},
                     {"f1": "min15_closed_above_prev_low", "op": "=", "f2": "1", "log": "AND"},
                     {"f1": "min15_is_hammer", "op": "=", "f2": "1", "log": "AND"},
                     {"f1": "min15_vol_spike", "op": ">", "f2": "1.5", "log": "NONE"}
                ]
            }))
        ]
        
        for name, params in default_strategies_15_min:
            cursor.execute("SELECT id FROM strategies_15_min WHERE name = %s", (name,))
            row = cursor.fetchone()
            if not row:
                cursor.execute("INSERT INTO strategies_15_min (name, params) VALUES (%s, %s)", (name, params))

        conn.commit()
    except Exception as e:
        logging.error(f"Error initializing strategies 15_min table: {e}")
    finally:
        conn.close()

def get_active_strategies_15_min():
    conn = get_db_connection()
    if not conn: return []
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM strategies_15_min WHERE is_active = 1")
        rows = cursor.fetchall()
        
        strategies = []
        for row in rows:
            row['params'] = json.loads(row['params'])
            row['table_source'] = 'strategies_15_min'
            strategies.append(row)
        return strategies
    finally:
        conn.close()

def get_strategy_signal_15_min(candles, active_strategies=None, shared_cursor=None, external_context=None):
    cursor = shared_cursor
    conn = None
    if cursor is None:
        conn = get_db_connection()
        if not conn: return None
        cursor = conn.cursor(dictionary=True)
        
    try:
        if active_strategies is None:
            active_strategies = get_active_strategies_15_min()
            
        if not active_strategies or len(candles) < 4:
            return None
            
        # Strict Timeframe Guard
        if candles:
            try:
                from datetime import datetime, timedelta
                last_candle_time_str = candles[-1].get('datetime', '')
                if last_candle_time_str:
                    last_dt = datetime.strptime(last_candle_time_str, '%Y-%m-%d %H:%M:%S')
                    # Base candles are 5-minute intervals. Close time is +5 mins.
                    close_dt = last_dt + timedelta(minutes=5)
                    if close_dt.minute not in [0, 15, 30, 45]:
                        return None
            except Exception as e:
                pass
            
        # Resample the incoming 1-minute candles array to 15-minute timeframe
        df = pd.DataFrame(candles)
        resampled_df = resample_candles(df, '15min')
        
        is_backtest = (external_context or {}).get('is_backtest', False)
        if is_backtest:
            logging.info(f"DEBUG (15m): Processing {len(candles)} candles. Resampled to {len(resampled_df)} candles.")

        # We need at least 4 candles of 15-min to perform evaluation (for prev3 logic)
        if len(resampled_df) < 4:
            return None
            
        # Convert resampled DataFrame back to a list of dicts for market context processor
        resampled_candles = resampled_df.to_dict('records')
        # Ensure strategy_table is in external_context for optimized evaluator logging
        ext_ctx = (external_context or {}).copy()
        ext_ctx['strategy_table'] = 'strategies_15_min'
            
        context = build_market_context(resampled_candles, ext_ctx)
        if not context: return None

        for s in active_strategies:
            p = s['params']

            custom_sql = p.get('protocol_sql')
            rules = p.get('protocol_rules', [])
            
            basis = ""
            if custom_sql:
                if not evaluate_custom_sql(custom_sql, context, cursor):
                    if is_backtest:
                        logging.info(f"DEBUG (15m): Strategy {s['name']} [FAIL] - Custom SQL: {custom_sql}")
                    continue
                basis = f"Custom SQL Matched: {custom_sql}"
            elif rules:
                if not evaluate_strategy_rules(rules, context, cursor):
                    if is_backtest:
                        basis_fail = format_basis(rules, context)
                        logging.info(f"DEBUG (15m): Strategy {s['name']} {basis_fail}")
                    continue
                basis = format_basis(rules, context)
            else:
                continue

            target = calc_dynamic_target_sl(p, True, context, cursor)
            sl = calc_dynamic_target_sl(p, False, context, cursor)

            return s['name'], target, sl, basis
                
    except Exception as e:
        logging.error(f"15-Min Strategy Error: {e}")
    finally:
        if conn:
            conn.close()
    return None
