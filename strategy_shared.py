import json
import logging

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
        
        stmt = f"({pf1} {op} {pf2})"
        
        if i == 0:
            sql_where = stmt
        else:
            logic_op = rules[i-1].get('log', 'AND').upper()
            if logic_op == 'NONE': logic_op = 'AND'
            sql_where = f"{sql_where} {logic_op} {stmt}"
    
    if rules:
        last_log = rules[-1].get('log', '').strip()
        if ')' in last_log:
            closing_brackets = "".join([c for c in last_log if c == ')'])
            sql_where += " " + closing_brackets
    
    open_count = sql_where.count('(')
    close_count = sql_where.count(')')
    if open_count > close_count:
        sql_where += ")" * (open_count - close_count)
    
    if not sql_where: return False
    
    query = f"SELECT 1 WHERE {sql_where}"
    try:
        cursor.execute(query, context)
        return bool(cursor.fetchone())
    except Exception as e:
        logging.error(f"SQL RULE ERROR: {query} | {e}")
        return False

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
        
        f1_disp = f"{f1_val:.2f}" if isinstance(f1_val, float) else str(f1_val)
        f2_disp = f"{f2_val:.2f}" if isinstance(f2_val, float) else str(f2_val)
        
        prefix = ""
        if idx > 0:
            prev_log = rules[idx-1].get('log', 'AND').upper()
            prefix = f"{prev_log} " if 'NONE' not in prev_log else "AND "

        basis_parts.append(f"{status} {prefix}{f1_name}({f1_disp}) {r['op']} {f2_name}({f2_disp})")
    
    return "Protocol Verified: " + ", ".join(basis_parts)
