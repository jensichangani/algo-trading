import json
import logging

from db_connection import get_db_connection
from stratergy_5_min import init_strategies_5_min, get_active_strategies_5_min, get_strategy_signal_5_min
from stratergy_1_hr import init_strategies_1_hr, get_active_strategies_1_hr, get_strategy_signal_1_hr
from stratergy_15_min import init_strategies_15_min, get_active_strategies_15_min, get_strategy_signal_15_min

def init_db():
    conn = get_db_connection()
    if not conn:
        return
    
    init_strategies_5_min()
    init_strategies_15_min()
    init_strategies_1_hr()

    # Create trades table
    try:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS trades (
                id INT AUTO_INCREMENT PRIMARY KEY,
                strategy_name VARCHAR(255),
                symbol VARCHAR(50) DEFAULT 'NIFTY FUT',
                entry_time DATETIME NOT NULL,
                entry_price DECIMAL(10, 2) NOT NULL,
                exit_time DATETIME,
                exit_price DECIMAL(10, 2),
                profit DECIMAL(10, 2),
                reason VARCHAR(20),
                mode VARCHAR(10) DEFAULT 'LIVE',
                basis TEXT,
                entry_order_id VARCHAR(255),
                target_order_id VARCHAR(255),
                sl_order_id VARCHAR(255),
                order_status VARCHAR(50)
            )
        ''')
        conn.commit()
    except Exception as e:
        logging.error(f"Error initializing trades table: {e}")
    finally:
        conn.close()

def get_active_strategies(table='strategies'):
    """Dispatcher to get active strategies from respective table."""
    if table == 'strategies_v2':
        return get_active_strategies_1_hr()
    elif table == 'strategies_15_min':
        return get_active_strategies_15_min()
    return get_active_strategies_5_min()

def evaluate_sql_expression(expr, context):
    """Evaluates a mathematical or logical expression using the SQL engine."""
    conn = get_db_connection()
    if not conn: return None
    
    try:
        cursor = conn.cursor()
        processed_expr = expr.lower()
        
        import re
        processed_expr = re.sub(r"curr\['([a-z0-9\_]+)'\]", r"\1", processed_expr)
        processed_expr = re.sub(r"prev\['([a-z0-9\_]+)'\]", r"prev_candle_\1", processed_expr)
        processed_expr = re.sub(r"prev2\['([a-z0-9\_]+)'\]", r"prev2_candle_\1", processed_expr)
        
        processed_expr = processed_expr.replace('min(', 'LEAST(')
        processed_expr = processed_expr.replace('max(', 'GREATEST(')

        for key in sorted(context.keys(), key=len, reverse=True):
            if key in processed_expr:
                processed_expr = processed_expr.replace(key, f"%({key})s")
        
        query = f"SELECT ({processed_expr}) as result"
        cursor.execute(query, context)
        row = cursor.fetchone()
        return row[0] if row else None
    except Exception as e:
        logging.error(f"SQL Expression Error [{expr}]: {e}")
        return None
    finally:
        conn.close()

def get_strategy_signal(candles, active_strategies=None, shared_cursor=None, external_context=None, hourly_candles=None):
    """Facade for resolving signals. Iterates over V1, V2 and 15m."""
    
    # Check 1HR (V2) First
    res_1hr = get_strategy_signal_1_hr(
        candles, 
        active_strategies=[s for s in active_strategies if s.get('table_source') == 'strategies_v2'] if active_strategies is not None else None, 
        shared_cursor=shared_cursor, 
        external_context=external_context,
        hourly_candles=hourly_candles
    )
    if res_1hr:
        return res_1hr
        
    # Check 15m
    res_15m = get_strategy_signal_15_min(
        candles, 
        active_strategies=[s for s in active_strategies if s.get('table_source') == 'strategies_15_min'] if active_strategies is not None else None, 
        shared_cursor=shared_cursor, 
        external_context=external_context
    )
    if res_15m:
        return res_15m

    # Fallback to 5m (V1)
    res_5m = get_strategy_signal_5_min(
        candles, 
        active_strategies=[s for s in active_strategies if s.get('table_source') == 'strategies'] if active_strategies is not None else None, 
        shared_cursor=shared_cursor, 
        external_context=external_context
    )
    return res_5m

def update_strategy(strat_id, name, params, is_active, table='strategies'):
    conn = get_db_connection()
    if not conn: return
    
    if table not in ['strategies', 'strategies_v2', 'strategies_15_min']: table = 'strategies'
    
    cursor = conn.cursor()
    cursor.execute(f'''
        UPDATE {table} 
        SET name = %s, params = %s, is_active = %s
        WHERE id = %s
    ''', (name, json.dumps(params), is_active, strat_id))
    conn.commit()
    conn.close()

def get_all_strategies(table='strategies'):
    conn = get_db_connection()
    if not conn: return []
    
    if table not in ['strategies', 'strategies_v2', 'strategies_15_min']: table = 'strategies'
    
    cursor = conn.cursor(dictionary=True)
    cursor.execute(f"SELECT * FROM {table}")
    rows = cursor.fetchall()
    conn.close()
    
    strategies = []
    for row in rows:
        row['params'] = json.loads(row['params'])
        row['table_source'] = table
        strategies.append(row)
    return strategies

def add_strategy(name, params, table='strategies'):
    conn = get_db_connection()
    if not conn: return
    
    if table not in ['strategies', 'strategies_v2', 'strategies_15_min']: table = 'strategies'
    
    cursor = conn.cursor()
    cursor.execute(f'''
        INSERT INTO {table} (name, params)
        VALUES (%s, %s)
    ''', (name, json.dumps(params)))
    conn.commit()
    conn.close()

def delete_strategy(strat_id, table='strategies'):
    conn = get_db_connection()
    if not conn: return
    
    if table not in ['strategies', 'strategies_v2', 'strategies_15_min']: table = 'strategies'
    
    cursor = conn.cursor()
    cursor.execute(f"DELETE FROM {table} WHERE id = %s", (strat_id,))
    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()