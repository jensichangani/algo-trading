import pandas as pd
import numpy as np
import logging
from datetime import datetime, timedelta

def resample_candles(source_df, tf, offset=None):
    try:
        if source_df.empty: return pd.DataFrame()
        
        # Ensure we don't modify the original outside scope more than needed
        df = source_df.copy()
        
        # Find time column case-insensitively
        time_col = next((c for c in df.columns if c.lower() in ['datetime', 'time', 'date', 'timestamp']), None)
        if not time_col: return pd.DataFrame()
        
        if pd.api.types.is_numeric_dtype(df[time_col]):
            max_val = df[time_col].max()
            unit = 'ms' if max_val > 2000000000 else 's'
            df['datetime'] = pd.to_datetime(df[time_col], unit=unit)
        else:
            df['datetime'] = pd.to_datetime(df[time_col], format='mixed', dayfirst=False, errors='coerce')
            
        df.dropna(subset=['datetime'], inplace=True)
        df.set_index('datetime', inplace=True)
        df.sort_index(inplace=True)
        
        # Build agg_map case-insensitively
        agg_map = {}
        mapping_funcs = {'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last', 'volume': 'sum'}
        
        # Identify volume column once to ensure it gets 'sum'
        volume_col = next((c for c in df.columns if c.lower() == 'volume'), None)

        for col in df.columns:
            cl = col.lower()
            if col == volume_col:
                agg_map[col] = 'sum'
            elif cl in mapping_funcs:
                agg_map[col] = mapping_funcs[cl]
            elif cl not in ['datetime', 'time', 'signal']:
                agg_map[col] = 'last'
        
        if not agg_map: return pd.DataFrame()
        
        res = df.resample(tf, offset=offset).agg(agg_map)
        
        # Robust dropna: require at least one price field (case-insensitive check)
        price_cols = [c for c in res.columns if c.lower() in ['open', 'close']]
        if price_cols:
            res.dropna(subset=price_cols, inplace=True)
        
        res.reset_index(inplace=True)
        return res
    except Exception as e:
        logging.error(f"Resample Failed: {e}")
        return pd.DataFrame()

def build_market_context(candles, external_context=None, hourly_candles=None):
    """
    Takes a list of candles and calculates multi-timeframe indicators.
    Returns the context dictionary containing all parameters needed for SQL evaluation.
    """
    if not candles or len(candles) < 4:
        return None
        
    df = pd.DataFrame(candles)
    # --- Robust Column Normalization ---
    # Convert all columns to lowercase to handle varying source formats (CSV, API, etc.)
    df.columns = [c.lower() for c in df.columns]
    
    if 'open' not in df.columns or 'close' not in df.columns:
        # Fallback if names are completely different (rare)
        mapping = {'Open': 'open', 'High': 'high', 'Low': 'low', 'Close': 'close', 'Volume': 'volume', 'DateTime': 'datetime'}
        df = df.rename(columns=mapping)

    # Basic Column Normalization
    if 'close' in df.columns and 'open' in df.columns:
        df['body'] = abs(df['close'] - df['open'])
    else:
        df['body'] = 0

    if 'low' in df.columns:
         df['tail'] = df[['open', 'close']].min(axis=1) - df['low']
    else:
         df['tail'] = 0

    if 'high' in df.columns:
         df['head'] = df['high'] - df[['open', 'close']].max(axis=1)
    else:
         df['head'] = 0
         
    df['is_bullish'] = df['close'] > df['open']
    df['tail_body_ratio'] = df['tail'] / df['body'].replace(0, 0.001)
    
    curr = df.iloc[-1]
    prev = df.iloc[-2]
    prev2 = df.iloc[-3]
    prev3 = df.iloc[-4]

    def get_last(dataframe, col, default=0):
        if dataframe is None or dataframe.empty: return default
        target = next((c for c in dataframe.columns if c.lower() == col.lower()), None)
        if not target: return default
        return float(dataframe[target].iloc[-1])

    def get_ind(name, default=0, min_len=0, df_hourly=None):
        name_lower = name.lower()
        # 1. Check if indicator exists in the current candle (5m)
        val = next((curr[k] for k in curr.keys() if k.lower() == name_lower), None)
        if val is not None and not pd.isna(val): return float(val)
        # 2. Check if we have enough hourly data if provided
        if df_hourly is not None and not df_hourly.empty:
            if len(df_hourly) >= min_len: return None # Signal to calculate it from df_hourly
        return default

    def find_col(row, names):
        if hasattr(row, 'get'): # If it's a dict or similar
            for n in names:
                val = row.get(n)
                if val is not None: return val
                # try lowercase search if not found
                for k in row.keys():
                    if str(k).lower() == n.lower(): return row[k]
        else: # Handle Pandas Series (iloc row)
            idx = row.index
            for n in names:
                if n in idx: return row[n]
                # Case-insensitive search
                for k in idx:
                    if str(k).lower() == n.lower(): return row[k]
        return 0

    # --- 1. TIME AND DAILY BENCHMARKS (MUST BE FIRST) ---
    context = {}
    try:
        # Robust Current Time Extraction
        def parse_to_ist(val):
             import numpy as np
             if val is None or pd.isna(val) or (isinstance(val, (int, float)) and val == 0): 
                 return datetime.now()
             if isinstance(val, (int, float, np.integer, np.floating)):
                 ts = float(val) / 1000.0 if float(val) > 2000000000 else float(val)
                 return datetime.fromtimestamp(ts)
             if isinstance(val, (pd.Timestamp, datetime)):
                 return val.to_pydatetime() if hasattr(val, 'to_pydatetime') else val
             try:
                 return pd.to_datetime(val).to_pydatetime()
             except:
                 return datetime.now()

        raw_time = curr.get('time') or curr.get('datetime') or curr.get('date') or curr.get('timestamp')
        dt = parse_to_ist(raw_time)
        
        context['curr_time'] = int(dt.strftime('%H%M'))
        context['curr_time_m'] = dt.hour * 60 + dt.minute
        context['Day'] = dt.strftime('%a')
        context['Time'] = dt.strftime('%H:%M')
        
        # Robust Dataframe Time Normalization
        target_time_col = next((c for c in df.columns if c.lower() in ['datetime', 'time', 'date', 'timestamp']), None)
        if target_time_col:
            if pd.api.types.is_numeric_dtype(df[target_time_col]):
                max_val = df[target_time_col].max()
                unit = 'ms' if max_val > 2000000000 else 's'
                df['datetime'] = pd.to_datetime(df[target_time_col], unit=unit)
            else:
                df['datetime'] = pd.to_datetime(df[target_time_col], format='mixed', dayfirst=False, errors='coerce')
        else:
            df['datetime'] = pd.to_datetime(df.index, errors='coerce')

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
            last_trading_day = prev_days_df['datetime'].dt.date.max()
            last_day_df = prev_days_df[prev_days_df['datetime'].dt.date == last_trading_day]
            
            p_close = float(last_day_df.iloc[-1]['close'])
            p_low = float(last_day_df['low'].min())
            p_high = float(last_day_df['high'].max())
            
            context['Gap_Pct'] = ((float(curr['open']) - p_close) / p_close * 100) if p_close > 0 else 0.0
            context['daily_prev_close'] = p_close
            context['daily_prev_low'] = p_low
            context['daily_prev_high'] = p_high
            context['DAILY_LOW'] = p_low
            context['DAILY_HIGH'] = p_high
            context['DAILY_CLOSE'] = p_close
        else:
            context.update({'Gap_Pct': 0.0, 'daily_prev_close': 0.0, 'daily_prev_low': 0.0, 'daily_prev_high': 0.0, 'DAILY_LOW': 0.0, 'DAILY_HIGH': 0.0, 'DAILY_CLOSE': 0.0})

    except Exception as e:
        logging.error(f"Time/Daily Calc Error: {e}")
        context.update({'curr_time': 0, 'curr_time_m': 0, 'daily_prev_low': 0})

    if external_context:
        context.update(external_context)

    # --- 2. MULTI-TIMEFRAME RESAMPLING ---
    try:
        import pandas_ta as ta
        df_15m = resample_candles(df.copy(), '15min')
        
        df_1h = pd.DataFrame()
        if hourly_candles is not None:
            try:
                # Ensure it's a list for scalar extraction safety
                if isinstance(hourly_candles, dict):
                    h_data_to_df = [hourly_candles]
                elif isinstance(hourly_candles, list):
                    h_data_to_df = hourly_candles
                else: h_data_to_df = []

                if len(h_data_to_df) > 0:
                    df_1h = pd.DataFrame(h_data_to_df)
                    # Normalize hourly datetime
                    h_time_col = next((c for c in df_1h.columns if c.lower() in ['datetime', 'time', 'date']), None)
                    if h_time_col:
                        if h_time_col.lower() == 'time':
                            df_1h['datetime'] = pd.to_datetime(df_1h[h_time_col], unit='s')
                        else:
                            df_1h['datetime'] = pd.to_datetime(df_1h[h_time_col], format='mixed', dayfirst=False, errors='coerce')
            except Exception as e:
                logging.error(f"Hourly Buffer DataFrame Error: {e}")
                df_1h = pd.DataFrame()

        if df_1h.empty:
            df_1h = resample_candles(df.copy(), '1h', offset='15min')
        
        # Indicators
        rsi_2 = get_ind('hourly_rsi_2', 50, 2, df_hourly=df_1h)
        if rsi_2 is None:
            try: rsi_2 = ta.rsi(df_1h['close'], length=2).iloc[-1]
            except: rsi_2 = 50
            
        sma_200 = get_ind('hourly_sma_200', 0, 200, df_hourly=df_1h)
        if sma_200 is None:
            try: sma_200 = ta.sma(df_1h['close'], length=200).iloc[-1]
            except: sma_200 = df_1h['close'].mean()

        sma_100 = get_ind('hourly_sma_100', 0, 100, df_hourly=df_1h)
        if sma_100 is None:
            try: sma_100 = ta.sma(df_1h['close'], length=100).iloc[-1]
            except: sma_100 = df_1h['close'].mean()
             
        sma_5 = get_ind('hourly_sma_5', 0, 5, df_hourly=df_1h)
        if sma_5 is None:
            try: sma_5 = ta.sma(df_1h['close'], length=5).iloc[-1]
            except: sma_5 = 0

        ema_20 = get_ind('hourly_ema_20', 0, 20, df_hourly=df_1h)
        if ema_20 is None:
            try: ema_20 = ta.ema(df_1h['close'], length=20).iloc[-1]
            except: ema_20 = 0
            
        # Adding Hourly SMA 50
        sma_50 = get_ind('hourly_sma_50', 0, 50, df_hourly=df_1h)
        if sma_50 is None:
            try: sma_50 = ta.sma(df_1h['close'], length=50).iloc[-1]
            except: sma_50 = 0
            
        adx_14 = get_ind('hourly_adx_14', 0, 14, df_hourly=df_1h)
        if adx_14 is None:
            try: 
                adx_df = ta.adx(df_1h['high'], df_1h['low'], df_1h['close'], length=14)
                adx_14 = adx_df.iloc[-1, 0] if not adx_df.empty else 0
            except: adx_14 = 0

        swing_high_20 = get_ind('hourly_swing_high_20', 0, 20, df_hourly=df_1h)
        if swing_high_20 is None:
            try: swing_high_20 = float(df_1h['high'].tail(20).max())
            except: swing_high_20 = 0
            
        swing_low_20 = get_ind('hourly_swing_low_20', 0, 20, df_hourly=df_1h)
        if swing_low_20 is None:
            try: swing_low_20 = float(df_1h['low'].tail(20).min())
            except: swing_low_20 = 0
            
        # Origin High for 15m Sweep (Target 1)
        origin_high_20 = 0
        if not df_15m.empty:
            try: origin_high_20 = float(df_15m['high'].tail(20).max())
            except: origin_high_20 = 0

        # --- EXTRACT 5m INDICATORS (FOR LOGGING) ---
        # Ensure data is sorted for proper calculation
        df_calc = df.sort_values('datetime') if 'datetime' in df.columns else df
        
        rsi2_5m = 50
        adx14_5m = 0
        sma5_5m, ema20_5m, sma50_5m, sma100_5m = 0, 0, 0, 0
        try:
            # RSI/ADX
            rsi2_5m_all = ta.rsi(df_calc['close'], length=2)
            if rsi2_5m_all is not None and not rsi2_5m_all.empty:
                rsi2_5m = float(rsi2_5m_all.iloc[-1])
            
            adx14_5m_all = ta.adx(df_calc['high'], df_calc['low'], df_calc['close'], length=14)
            if adx14_5m_all is not None and not adx14_5m_all.empty:
                adx14_5m = float(adx14_5m_all.iloc[-1, 0])

            # New 5m Indicators
            s5_5m = ta.sma(df_calc['close'], length=5)
            if s5_5m is not None and not s5_5m.empty: sma5_5m = float(s5_5m.iloc[-1])
            
            e20_5m = ta.ema(df_calc['close'], length=20)
            if e20_5m is not None and not e20_5m.empty: ema20_5m = float(e20_5m.iloc[-1])
            
            s50_5m = ta.sma(df_calc['close'], length=50)
            if s50_5m is not None and not s50_5m.empty: sma50_5m = float(s50_5m.iloc[-1])
            
            s100_5m = ta.sma(df_calc['close'], length=100)
            if s100_5m is not None and not s100_5m.empty: sma100_5m = float(s100_5m.iloc[-1])
        except:
            pass
            
    except Exception as e:
        rsi_2, sma_200, sma_100, sma_5, ema_20, adx_14, sma_50 = 50, 0, 0, 0, 0, 0, 0
        rsi2_5m, adx14_5m, sma5_5m, ema20_5m, sma50_5m, sma100_5m = 50, 0, 0, 0, 0, 0
        swing_high_20, swing_low_20, origin_high_20 = 0, 0, 0
        df_1h, df_15m = pd.DataFrame(), pd.DataFrame()

    # --- 3. CONSTRUCT CONTEXT ---
    context.update({
        'curr_open': float(curr['open']), 'curr_high': float(curr['high']), 'curr_low': float(curr['low']), 'curr_close': float(curr['close']),
        'prev_candle_open': float(prev['open']), 'prev_candle_high': float(prev['high']), 'prev_candle_low': float(prev['low']), 'prev_candle_close': float(prev['close']),
        'second_prev_candle_open': float(prev2['open']), 'second_prev_candle_high': float(prev2['high']), 'second_prev_candle_low': float(prev2['low']), 'second_prev_candle_close': float(prev2['close']),
        'third_prev_candle_open': float(prev3['open']), 'third_prev_candle_high': float(prev3['high']), 'third_prev_candle_low': float(prev3['low']), 'third_prev_candle_close': float(prev3['close']),
        'prev_head': float(prev['head']), 'prev_body': float(prev['body']), 'prev_tail': float(prev['tail']),
        'body': float(curr['body']), 'tail': float(curr['tail']), 'head': float(curr['head']),
        'is_bullish': 1 if curr['is_bullish'] else 0,
        'tail_body_ratio': float(curr['tail_body_ratio']),
        'hourly_rsi_2': float(rsi_2), 'hourly_sma_200': float(sma_200), 'hourly_sma_100': float(sma_100), 'hourly_sma_5': float(sma_5),
        'hourly_adx_14': float(adx_14), 'hourly_ema_20': float(ema_20), 'hourly_sma_50': float(sma_50),
        'swing_high_20': float(swing_high_20), 'swing_low_20': float(swing_low_20),
        'origin_high_20': float(origin_high_20),
        'rsi2_5m': float(rsi2_5m), 'adx14_5m': float(adx14_5m),
        'sma5_5m': sma5_5m, 'ema20_5m': ema20_5m, 'sma50_5m': sma50_5m, 'sma100_5m': sma100_5m,
        'min15_close': get_last(df_15m, 'close'), 'min15_open': get_last(df_15m, 'open'),
        'min15_is_hammer': 0, 'min15_pierced_prev_low': 0, 'min15_closed_above_prev_low': 0, 'min15_vol_spike': 0
    })

    # Process 15m Specifics
    if not df_15m.empty:
        c15 = df_15m.iloc[-1]
        try:
            c15_open = float(find_col(c15, ['open', 'Open']))
            c15_close = float(find_col(c15, ['close', 'Close']))
            c15_low = float(find_col(c15, ['low', 'Low']))
            c15_high = float(find_col(c15, ['high', 'High']))
            c15_vol = float(find_col(c15, ['volume', 'min15_volume']))
            
            if len(df_15m) >= 2:
                p15 = df_15m.iloc[-2]
                p15_vol = float(find_col(p15, ['volume', 'min15_volume']))
                if p15_vol == 0: p15_vol = 1
                context['min15_vol_spike'] = round(c15_vol / p15_vol, 2)

                # SWEEP LOGIC (Only logged/important for 15m strategies)
                strategy_table = (external_context or {}).get('strategy_table', 'strategies_15_min')
                daily_low = context.get('daily_prev_low', 0)
                
                if daily_low > 0:
                    if c15_low < daily_low: context['min15_pierced_prev_low'] = 1
                    if c15_close > daily_low: context['min15_closed_above_prev_low'] = 1
                    
                    if (external_context or {}).get('is_backtest') and strategy_table == 'strategies_15_min':
                         logging.info(f"DEBUG (Sweep): LOW={c15_low}, DAILY_LOW={daily_low} | PIERCED={context['min15_pierced_prev_low']} | VOL={c15_vol}, P_VOL={p15_vol}, SPIKE={context['min15_vol_spike']}")

            # Hammer
            c15_range = c15_high - c15_low
            c15_tail = min(c15_open, c15_close) - c15_low
            if c15_range > 0 and c15_tail / c15_range >= 0.6: context['min15_is_hammer'] = 1
        except Exception as e:
            logging.error(f"15m Logic Error: {e}")

    # Fallback/Alignment for SQL fields from the current candle
    for k, v in curr.items():
        if k not in context:
            if isinstance(v, pd.Timestamp):
                context[k] = v.strftime('%Y-%m-%d %H:%M:%S')
            else:
                try:
                    # Explicitly cast to standard Python float/int to avoid numpy types
                    val = float(v)
                    context[k] = int(val) if val == int(val) else val
                except:
                    context[k] = v

    # Explicit mapping for common SQL field names (Restored Aliases)
    context.update({
        # Current Candle Aliases
        'close': float(context['curr_close']), 
        'open': float(context['curr_open']), 
        'high': float(context['curr_high']), 
        'low': float(context['curr_low']),
        'Close': float(context['curr_close']), 
        'Open': float(context['curr_open']), 
        'High': float(context['curr_high']), 
        'Low': float(context['curr_low']),
        'current_candle_open': float(context['curr_open']),
        'current_candle_high': float(context['curr_high']),
        'current_candle_low': float(context['curr_low']),
        'current_candle_close': float(context['curr_close']),
        
        'Body': float(context['body']), 
        'Head': float(context['head']), 
        'Tail': float(context['tail']),
        'current_body': float(context['body']),
        'current_head': float(context['head']),
        'current_tail': float(context['tail']),
        'current_is_bullish': 1 if curr['is_bullish'] else 0,
        
        # Hourly Indicators (Aliased)
        'hourly_low': get_last(df_1h, 'low', float(curr['low'])),
        'hourly_close': get_last(df_1h, 'close', float(curr['close'])),
        'hourly_swing_high_20': float(context['swing_high_20']),
        'hourly_swing_low_20': float(context['swing_low_20']),
        
        # Previous Candles
        'prev_is_bullish': 1 if prev['is_bullish'] else 0,
        'prev2_is_bullish': 1 if prev2['is_bullish'] else 0,
        'prev3_is_bullish': 1 if prev3['is_bullish'] else 0,
        'second_prev_body': float(prev2['body']), 
        'third_prev_body': float(prev3['body']),
        'prev2_body': float(prev2['body']),
        'prev2_head': float(prev2['head']),
        'prev2_tail': float(prev2['tail']),
        'prev2_candle_open': float(prev2['open']),
        'prev2_candle_high': float(prev2['high']),
        'prev2_candle_low': float(prev2['low']),
        'prev2_candle_close': float(prev2['close']),
        'prev3_body': float(prev3['body']),
        'prev3_head': float(prev3['head']),
        'prev3_tail': float(prev3['tail']),
        'prev3_candle_open': float(prev3['open']),
        'prev3_candle_high': float(prev3['high']),
        'prev3_candle_low': float(prev3['low']),
        'prev3_candle_close': float(prev3['close']),
        
        # Technical Indicator Aliases
        'cls_low': float(context['curr_close']),
        'body_tail': float(context['body']) + float(context['tail']),
        'tail_dist': float(context['tail'])
    })

    # --- 4. FINAL SANITIZATION (Ensure MySQL Compatibility) ---
    import numpy as np
    for k, v in list(context.items()):
        if isinstance(v, (np.float64, np.float32)):
            context[k] = float(v)
        elif isinstance(v, (np.int64, np.int32)):
            context[k] = int(v)
        elif pd.isna(v):
            context[k] = 0.0

    return context
