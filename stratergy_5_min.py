import json
import logging
from db_connection import get_db_connection
from strategy_evaluator_5m import build_market_context

def init_strategies_5_min():
    """Initializes the strategies table."""
    conn = get_db_connection()
    if not conn: return
    try:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS strategies (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(150) UNIQUE NOT NULL,
                params TEXT NOT NULL,
                is_active TINYINT(1) DEFAULT 1
            )
        ''')
        conn.commit()
    except Exception as e:
        logging.error(f"Error initializing strategies table: {e}")
    finally:
        conn.close()

def get_active_strategies_5_min():
    conn = get_db_connection()
    if not conn: return []
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM strategies WHERE is_active = 1")
        rows = cursor.fetchall()
        
        strategies = []
        for row in rows:
            row['params'] = json.loads(row['params'])
            row['table_source'] = 'strategies'
            strategies.append(row)
        return strategies
    finally:
        conn.close()

def evaluate_strategy_rules(rules, context, cursor):
    """Evaluates JSON rules against the context."""
    sql_where = ""
    for i, r in enumerate(rules):
        f1, op, f2 = r.get('f1'), r.get('op'), r.get('f2')
        if not f1 or not op: continue
        
        pf1 = f"%({f1})s" if f1 in context else f1
        
        if op.upper() == 'IN' and ',' in str(f2) and not "'" in str(f2) and f2 not in context:
             parts = [p.strip() for p in str(f2).split(',')]
             pf2 = "(" + ", ".join([f"'{p}'" for p in parts]) + ")"
        else:
             pf2 = f"%({f2})s" if f2 in context else f2

        if op in ('==', '='): op = '='
        if str(f2).lower() == 'true': pf2 = '1'
        if str(f2).lower() == 'false': pf2 = '0'
        
        stmt = f"{pf1} {op} {pf2}"
        
        if i == 0:
            # Check for prefix brackets in the first rule's log field
            log0 = r.get('log', '').upper()
            prefix = "".join([c for c in log0 if c == '('])
            sql_where = f"{prefix} {stmt}" if prefix else stmt
        else:
            # Dynamic Joining: Use the previous rule's log field as the connector
            logic_op = rules[i-1].get('log', 'AND').upper()
            if logic_op == 'NONE' or not logic_op: 
                logic_op = 'AND'
            
            sql_where = f"{sql_where} {logic_op} {stmt}"
    
    if rules:
        # Dynamic Suffix: Append last log if it contains brackets
        last_log = rules[-1].get('log', 'NONE').upper()
        if last_log != 'NONE' and last_log:
            if any(c in last_log for c in '()'):
                sql_where = f"{sql_where} {last_log}"
    
    # Final balancing check
    open_count = sql_where.count('(')
    close_count = sql_where.count(')')
    if open_count > close_count:
        sql_where += ")" * (open_count - close_count)
    elif close_count > open_count:
        sql_where = "(" * (close_count - open_count) + sql_where
    
    if not sql_where: return False
    
    query = f"SELECT 1 WHERE {sql_where}"
    try:
        cursor.execute(query, context)
        return bool(cursor.fetchone())
    except Exception as e:
        logging.error(f"SQL RULE ERROR: {query} | {e}")
        return False

def evaluate_custom_sql(custom_sql, context, cursor):
    """Evaluates a raw SQL condition against the context."""
    import re
    processed_sql = custom_sql
    # Substitute every context key with a %(key)s placeholder (longest keys first)
    for key in sorted(context.keys(), key=len, reverse=True):
        pattern = r'\b' + re.escape(key) + r'\b'
        if re.search(pattern, processed_sql, re.IGNORECASE):
            processed_sql = re.sub(pattern, f"%({key})s", processed_sql, flags=re.IGNORECASE)
    
    query = f"SELECT 1 WHERE {processed_sql}"
    try:
        cursor.execute(query, context)
        return bool(cursor.fetchone())
    except Exception as e:
        logging.error(f"CUSTOM SQL ERROR: {query} | {e}")
        return False

def calc_dynamic_target_sl(p, is_target, context, cursor):
    """
    Evaluates a target or stop-loss value from strategy params.
    Supports 'fixed' mode (plain number) and 'sql' mode (formula string
    evaluated via MySQL SELECT, e.g. 'current_candle_close + min(100, 2 * current_tail)').
    """
    import re
    mode_key = 'target_mode' if is_target else 'sl_mode'
    val_key  = 'target'      if is_target else 'sl'
    cap_key  = 'target_cap'  if is_target else 'sl_cap'

    mode    = p.get(mode_key, 'fixed')
    raw_val = p.get(val_key, 100 if is_target else 35)
    try:
        cap = float(p.get(cap_key, 1000))
    except (ValueError, TypeError):
        cap = 1000.0

    # --- Fixed numeric mode ---
    if mode == 'fixed':
        try:
            return float(raw_val)
        except (ValueError, TypeError):
            return 100.0 if is_target else 35.0

    # --- SQL formula mode ---
    processed_formula = str(raw_val).lower()
    # Normalise any Python-style curr['x'] / prev['x'] references
    processed_formula = re.sub(r"curr\['([a-z0-9_]+)'\]",     r"\1",             processed_formula)
    processed_formula = re.sub(r"prev\['([a-z0-9_]+)'\]",     r"prev_candle_\1", processed_formula)
    # Python builtins → MySQL equivalents (handle spaces like min (...))
    processed_formula = re.sub(r'\bmin\s*\(', 'LEAST(', processed_formula)
    processed_formula = re.sub(r'\bmax\s*\(', 'GREATEST(', processed_formula)

    # Substitute every context key with a %(key)s placeholder (longest keys first
    # to avoid partial replacements, e.g. 'close' inside 'curr_close').
    for key in sorted(context.keys(), key=len, reverse=True):
        pattern = r'\b' + re.escape(key) + r'\b'
        if re.search(pattern, processed_formula):
            processed_formula = re.sub(pattern, f'%({key})s', processed_formula)

    try:
        cursor.execute(f"SELECT ({processed_formula})", context)
        res = cursor.fetchone()
        res_val = list(res.values())[0] if isinstance(res, dict) else res[0]
        level = float(res_val if res_val is not None else raw_val)
        curr_close = context['curr_close']
        dist = (level - curr_close) if is_target else (curr_close - level)
        return min(float(dist), cap)
    except Exception as e:
        logging.error(f"5m SQL Target/SL Error: {e} | formula: {processed_formula}")
        return 100.0 if is_target else 35.0


def format_basis(rules, context):
    """Format the basis explanation."""
    basis_parts = []
    for idx, r in enumerate(rules):
        f1_orig = r['f1']
        f2_orig = r['f2']
        f1_val = context.get(f1_orig, f1_orig)
        f2_val = context.get(f2_orig, f2_orig)
        
        is_met = False
        try:
            op = r['op']
            op_upper = op.upper().strip()
            
            def to_val(v):
                if str(v).lower() == 'true': return 1.0
                if str(v).lower() == 'false': return 0.0
                try: return float(v)
                except: return str(v).lower()
                
            v1, v2 = to_val(f1_val), to_val(f2_val)

            # Basis display formatting
            def disp_val(v):
                if isinstance(v, float):
                    if v == 1.0: return "1"
                    if v == 0.0: return "0"
                    return f"{v:.2f}"
                return str(v)
            
            f1_disp = disp_val(v1)
            f2_disp = disp_val(v2)

            if op in ('=', '=='): is_met = (v1 == v2)
            elif op == '!=': is_met = (v1 != v2)
            elif op == '>':  is_met = (v1 > v2)
            elif op == '<':  is_met = (v1 < v2)
            elif op == '>=': is_met = (v1 >= v2)
            elif op == '<=': is_met = (v1 <= v2)
            elif op_upper == 'IN':
                raw_f2 = str(f2_orig)
                candidates = [c.strip().lower() for c in raw_f2.split(',')]
                is_met = str(v1).lower() in candidates
        except Exception:
            is_met = str(f1_val).lower() == str(f2_val).lower()

        status = "[MET]" if is_met else "[FAIL]"
        f1_name = f1_orig.replace("_", " ")
        f2_name = str(f2_orig).replace("_", " ") if f2_orig in context else str(f2_orig)
        
        rule_text = f"{f1_name}({f1_disp}) {r['op']} {f2_name}({f2_disp})"
        
        if idx == 0:
            log0 = r.get('log', '').upper()
            prefix = "".join([c for c in log0 if c == '('])
            basis_parts.append(f"{status} {prefix} {rule_text}" if prefix else f"{status} {rule_text}")
        else:
            logic = rules[idx-1].get('log', 'AND').upper()
            if logic == 'NONE' or not logic: 
                logic = 'AND'
            basis_parts.append(f"{status} {logic} {rule_text}")

    # Final suffix for basis
    if rules:
        last_log = rules[-1].get('log', 'NONE').upper()
        if last_log != 'NONE' and last_log:
            if any(c in last_log for c in '()'):
                basis_parts[-1] += f" {last_log}"
    
    return "Protocol Verified: " + " ".join(basis_parts)

def get_strategy_signal_5_min(candles, active_strategies=None, shared_cursor=None, external_context=None):
    cursor = shared_cursor
    conn = None
    if cursor is None:
        conn = get_db_connection()
        if not conn: return None
        cursor = conn.cursor(dictionary=True)
        
    try:
        if active_strategies is None:
            active_strategies = get_active_strategies_5_min()
            
        if not active_strategies or len(candles) < 4:
            return None
        # Ensure strategy_table is in external_context for optimized evaluator logging
        ext_ctx = (external_context or {}).copy()
        ext_ctx['strategy_table'] = 'strategies'
            
        context = build_market_context(candles, ext_ctx)
        if not context: return None

        for s in active_strategies:
            p = s['params']
            
            custom_sql = p.get('protocol_sql')
            rules = p.get('protocol_rules', [])
            
            if custom_sql:
                if not evaluate_custom_sql(custom_sql, context, cursor):
                    continue
                basis = f"Analysis Code Matched: {custom_sql}"
            elif rules:
                if not evaluate_strategy_rules(rules, context, cursor):
                    continue
                basis = format_basis(rules, context)
            else:
                continue

            target = calc_dynamic_target_sl(p, True, context, cursor)
            sl     = calc_dynamic_target_sl(p, False, context, cursor)

            return s['name'], target, sl, basis
                
    except Exception as e:
        logging.error(f"5-Min Strategy Error: {e}")
    finally:
        if conn:
            conn.close()
    return None
