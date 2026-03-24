import pandas as pd
import logging

def resample_candles(source_df, tf, offset=None):
    try:
        if 'datetime' not in source_df.columns:
            if 'time' in source_df.columns:
                 source_df['datetime'] = pd.to_datetime(source_df['time'], unit='s')
            else:
                 return pd.DataFrame()
                 
        # Explicitly convert to datetime, specifying format if needed or letting pandas infer
        source_df['datetime'] = pd.to_datetime(source_df['datetime'])
        
        # Drop rows where datetime parsing failed
        source_df.dropna(subset=['datetime'], inplace=True)
        source_df.set_index('datetime', inplace=True)
        source_df.sort_index(inplace=True)
        
        # Resample logic
        # Open: First, High: Max, Low: Min, Close: Last
        agg_map = {
            'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last'
        }
        
        # Preserve other columns (indicators) if they exist
        for col in source_df.columns:
            if col not in agg_map and col not in ['datetime', 'time', 'signal']:
                # For indicators, we usually want the last value in the bucket
                agg_map[col] = 'last'

        res = source_df.resample(tf, offset=offset).agg(agg_map).dropna()
        
        source_df.reset_index(inplace=True)
        return res
    except Exception as e:
        logging.error(f"Resample Failed: {e}")
        return pd.DataFrame()

def build_market_context(candles, external_context=None):
    """
    Takes a list of candles and calculates multi-timeframe indicators.
    Returns the context dictionary containing all parameters needed for SQL evaluation.
    """
    if not candles or len(candles) < 4:
        return None

    # --- Data Quality Check: Prevent re-entry on exactly identical candles ---
    curr_c, prev_c = candles[-1], candles[-2]
    if (curr_c['open'] == prev_c['open'] and 
        curr_c['high'] == prev_c['high'] and 
        curr_c['low'] == prev_c['low'] and 
        curr_c['close'] == prev_c['close']):
        return None
        
    df = pd.DataFrame(candles)
    df['body'] = abs(df['close'] - df['open'])
    df['tail'] = df[['open', 'close']].min(axis=1) - df['low']
    df['head'] = df['high'] - df[['open', 'close']].max(axis=1)
    df['is_bullish'] = df['close'] > df['open']
    df['tail_body_ratio'] = df['tail'] / df['body'].replace(0, 0.001)
    df['head_body_ratio'] = df['head'] / df['body'].replace(0, 0.001)
    df['tail_head_ratio'] = df['tail'] / df['head'].replace(0, 0.001)
    
    curr = df.iloc[-1]
    prev = df.iloc[-2]
    prev2 = df.iloc[-3]
    prev3 = df.iloc[-4]
    
    def get_last(dataframe, col, default=0):
        if dataframe is None or dataframe.empty: return default
        if col not in dataframe.columns: return default
        return float(dataframe[col].iloc[-1])
    
    def get_ind(name, default=0, min_len=0):
        # Check if indicator exists in the latest candle (pre-calculated during backtest)
        if name in curr and curr[name] is not None and not pd.isna(curr[name]):
            val = curr[name]
            if val != 0: return float(val)
        
        # Fallback to calculation if enough history
        if 'df_1h' in locals() and len(df_1h) < min_len: return default
        return None

    try:
        import pandas_ta as ta
        
        df_15m = resample_candles(df.copy(), '15min')
        df_1h = resample_candles(df.copy(), '1h', offset='15min')

        # RSI-2
        rsi_2 = get_ind('hourly_rsi_2', 50, 2)
        if rsi_2 is None:
            try: rsi_2 = ta.rsi(df_1h['close'], length=2).iloc[-1]
            except: rsi_2 = 50
            
        # SMA 200
        sma_200 = get_ind('hourly_sma_200', 0, 200)
        if sma_200 is None:
            try: sma_200 = ta.sma(df_1h['close'], length=200).iloc[-1]
            except: sma_200 = df['close'].mean()
             
        # SMA 5
        sma_5 = get_ind('hourly_sma_5', 0, 5)
        if sma_5 is None:
            try: sma_5 = ta.sma(df_1h['close'], length=5).iloc[-1]
            except: sma_5 = 0

        # EMA 20
        ema_20 = get_ind('hourly_ema_20', 0, 20)
        if ema_20 is None:
            try: ema_20 = ta.ema(df_1h['close'], length=20).iloc[-1]
            except: ema_20 = 0
            
        # ADX 14
        adx_14 = get_ind('hourly_adx_14', 0, 14)
        if adx_14 is None:
            try: 
                adx_df = ta.adx(df_1h['high'], df_1h['low'], df_1h['close'], length=14)
                if not adx_df.empty: adx_14 = adx_df.iloc[-1, 0]
                else: adx_14 = 0
            except: adx_14 = 0

        # Swing High/Low
        swing_high_20 = get_ind('hourly_swing_high_20', 0, 20)
        if swing_high_20 is None:
            try: swing_high_20 = float(df_1h['high'].tail(20).max())
            except: swing_high_20 = 0
            
        swing_low_20 = get_ind('hourly_swing_low_20', 0, 20)
        if swing_low_20 is None:
            try: swing_low_20 = float(df_1h['low'].tail(20).min())
            except: swing_low_20 = 0
            
    except ImportError:
        rsi_2, sma_200, sma_5, ema_20, adx_14 = 50, 0, 0, 0, 0
        swing_high_20, swing_low_20 = 0, 0
        df_1h, df_15m = pd.DataFrame(), pd.DataFrame()

    context = {
        'curr_open': float(curr['open']), 'curr_high': float(curr['high']), 'curr_low': float(curr['low']), 'curr_close': float(curr['close']),
        'prev_candle_open': float(prev['open']), 'prev_candle_high': float(prev['high']), 'prev_candle_low': float(prev['low']), 'prev_candle_close': float(prev['close']),
        'second_prev_candle_open': float(prev2['open']), 'second_prev_candle_high': float(prev2['high']), 'second_prev_candle_low': float(prev2['low']), 'second_prev_candle_close': float(prev2['close']),
        'third_prev_candle_open': float(prev3['open']), 'third_prev_candle_high': float(prev3['high']), 'third_prev_candle_low': float(prev3['low']), 'third_prev_candle_close': float(prev3['close']),
        'prev_head': float(prev['head']), 'prev_body': float(prev['body']), 'prev_tail': float(prev['tail']),
        'second_prev_head': float(prev2['head']), 'second_prev_body': float(prev2['body']), 'second_prev_tail': float(prev2['tail']),
        'third_prev_head': float(prev3['head']), 'third_prev_body': float(prev3['body']), 'third_prev_tail': float(prev3['tail']),
        'body': float(curr['body']), 'tail': float(curr['tail']), 'head': float(curr['head']),
        'is_bullish': 1 if curr['is_bullish'] else 0,
        'tail_body_ratio': float(curr['tail_body_ratio']),
        'cls_low': float(curr['close'] - curr['low']),
        'body_tail': float(curr['body'] + curr['tail']),
        'tail_dist': float(curr['close'] - curr['low']),
        
        # --- V2 INDICATORS ---
        'hourly_close': get_last(df_1h, 'close', float(curr['close'])),
        'hourly_rsi_2': float(rsi_2),
        'hourly_sma_200': float(sma_200),
        'hourly_sma_5': float(sma_5),
        'hourly_adx_14': float(adx_14),
        'hourly_ema_20': float(ema_20),
        'hourly_low': get_last(df_1h, 'low', float(curr['low'])),
        'swing_high_20': float(swing_high_20),
        'swing_low_20': float(swing_low_20),
        'hourly_swing_high_20': float(swing_high_20),
        'hourly_swing_low_20': float(swing_low_20),
        
        # 15m
        'min15_close': get_last(df_15m, 'close'),
        'min15_open': get_last(df_15m, 'open'),
        
        # Hammer Logic
        'min15_is_hammer': 0,
        
        'min15_pierced_prev_low': 0,
        'min15_closed_above_prev_low': 0,
        'min15_vol_spike': 0,

        # Strategy 4 Specific Fields
        'current_tail_body_ratio': float(curr['tail_body_ratio']),
        'prev_tail_body_ratio': float(prev['tail_body_ratio']),
        'current_head_body_ratio': float(curr['head_body_ratio']),
        'prev_head_body_ratio': float(prev['head_body_ratio']),
        'current_tail_head_ratio': float(curr['tail_head_ratio']),
        'prev_tail_head_ratio': float(prev['tail_head_ratio']),
        'both_last_2_positive': 1 if (prev['is_bullish'] and prev2['is_bullish']) else 0,
        'any_last_2_negative': 1 if (not prev['is_bullish'] or not prev2['is_bullish']) else 0,
        'sum_last_2_bodies': float(prev['body']) + float(prev2['body']),
        
    }
    
    if not df_15m.empty:
        c15 = df_15m.iloc[-1]
        try:
            c15_open, c15_close, c15_low, c15_high = float(c15['open']), float(c15['close']), float(c15['low']), float(c15['high'])
            c15_range = c15_high - c15_low
            c15_tail = min(c15_open, c15_close) - c15_low
            if c15_range > 0 and c15_tail / c15_range >= 0.6:
                 context['min15_is_hammer'] = 1
        except: pass

    for k, v in curr.items():
        if k not in context:
            try:
                context[k] = float(v)
            except:
                context[k] = v

    try:
        raw_time = curr.get('time') or curr.get('datetime')
        if isinstance(raw_time, (int, float)):
            ts = raw_time / 1000.0 if raw_time > 2000000000 else raw_time
            from datetime import datetime
            dt = datetime.fromtimestamp(ts)
        else:
            from datetime import datetime
            dt = pd.to_datetime(raw_time)
        
        context['curr_time'] = int(dt.strftime('%H%M'))
        context['curr_time_m'] = dt.hour * 60 + dt.minute
        context['Day'] = dt.strftime('%a')
        context['Time'] = dt.strftime('%H:%M')
        
        for missing in ['Gap_Pct', 'RS_Slope', 'RS_Slope_Nifty', 'CE_Delta', 'PE_Delta', 'SMA_200']:
             if missing not in context: context[missing] = 0.0

    except:
        context['curr_time'] = 0
        context['curr_time_m'] = 0

    try:
        if 'datetime' not in df.columns:
             if 'time' in df.columns: df['datetime'] = pd.to_datetime(df['time'], unit='s')
             else: df['datetime'] = pd.to_datetime(df.index)

        curr_date = dt.date()
        
        # --- TODAY BENCHMARKS ---
        today_df = df[df['datetime'].dt.date == curr_date]
        if not today_df.empty:
            t_high = float(today_df['high'].max())
            t_low = float(today_df['low'].min())
            t_open = float(today_df.iloc[0]['open'])
            context['today_high'] = t_high
            context['today_low'] = t_low
            
            curr_price = float(curr['close'])
            if curr_price > t_open: context['today_market'] = 1 # Positive
            elif curr_price < t_open: context['today_market'] = -1 # Negative
            else: context['today_market'] = 0 # Neutral
            context['current_price'] = curr_price
        else:
            context.update({'today_high': float(curr['high']), 'today_low': float(curr['low']), 'today_market': 0, 'current_price': float(curr['close'])})

        prev_days_df = df[df['datetime'].dt.date < curr_date]
        
        if not prev_days_df.empty:
            prev_day_last_close = float(prev_days_df.iloc[-1]['close'])
            curr_open = float(curr['open'])
            
            if prev_day_last_close > 0:
                gap_pct = ((curr_open - prev_day_last_close) / prev_day_last_close) * 100
                context['Gap_Pct'] = gap_pct
            else:
                context['Gap_Pct'] = 0.0
                
            context['daily_prev_close'] = prev_day_last_close
        else:
            context['Gap_Pct'] = 0.0
            context['daily_prev_close'] = 0.0
    except Exception as e:
        context['Gap_Pct'] = 0.0
        context['daily_prev_close'] = 0.0

    if external_context:
        context.update(external_context)

    context.update({
        'current_candle_open': context['curr_open'], 'current_candle_high': context['curr_high'],
        'current_candle_low': context['curr_low'], 'current_candle_close': context['curr_close'],
        'current_body': context['body'], 'current_head': context['head'], 'current_tail': context['tail'],
        'current_is_bullish': context['is_bullish'],
        
        'prev_is_bullish': 1 if prev['is_bullish'] else 0,
        'prev2_is_bullish': 1 if prev2['is_bullish'] else 0,
        'prev3_is_bullish': 1 if prev3['is_bullish'] else 0,
        
        'prev2_body': context['second_prev_body'], 'prev2_head': context['second_prev_head'], 'prev2_tail': context['second_prev_tail'],
        'prev2_candle_open': context['second_prev_candle_open'], 'prev2_candle_high': context['second_prev_candle_high'],
        'prev2_candle_low': context['second_prev_candle_low'], 'prev2_candle_close': context['second_prev_candle_close'],
        
        'prev3_body': context['third_prev_body'], 'prev3_head': context['third_prev_head'], 'prev3_tail': context['third_prev_tail'],
        'prev3_candle_open': context['third_prev_candle_open'], 'prev3_candle_high': context['third_prev_candle_high'],
        'prev3_candle_low': context['third_prev_candle_low'], 'prev3_candle_close': context['third_prev_candle_close'],

        'close': context['curr_close'], 'open': context['curr_open'], 'high': context['curr_high'], 'low': context['curr_low'],
        'Close': context['curr_close'], 'Open': context['curr_open'], 'High': context['curr_high'], 'Low': context['curr_low'],
        'Body': context['body'], 'Head': context['head'], 'Tail': context['tail']
    })

    return context
