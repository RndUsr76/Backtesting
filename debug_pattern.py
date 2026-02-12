import pandas as pd
import numpy as np
import talib
import os
import yaml

def debug_pattern():
    with open('config/default_config.yaml', 'r') as f:
        config = yaml.safe_load(f)
    
    data_path = config['data_path']
    pattern = config['strategy']['pattern_name']
    
    if os.path.isdir(data_path):
        files = [os.path.join(data_path, f) for f in os.listdir(data_path) if f.endswith('.csv')]
    else:
        files = [data_path]
    
    print(f"Checking pattern: {pattern}")
    
    for file in files:
        print(f"\nProcessing {file}...")
        df = pd.read_csv(file)
        # Handle case-insensitive columns
        col_map = {c.lower(): c for c in df.columns}
        o = df[col_map['open']].values.astype(np.float64)
        h = df[col_map['high']].values.astype(np.float64)
        l = df[col_map['low']].values.astype(np.float64)
        c = df[col_map['close']].values.astype(np.float64)
        
        func = getattr(talib, pattern, None)
        if func is None:
            print(f"Error: {pattern} not in TA-Lib")
            continue
            
        res = func(o, h, l, c)
        hits = np.nonzero(res)[0]
        
        print(f"Total bars: {len(df)}")
        print(f"Matches found: {len(hits)}")
        if len(hits) > 0:
            print(f"First 5 hits at indices: {hits[:5]}")
            for idx in hits[:5]:
                print(f"Index {idx}: Value {res[idx]}")
        else:
            # Check for ANY other candle pattern
            print("Trying any other candle pattern (CDL3LINESTRIKE)...")
            res2 = talib.CDL3LINESTRIKE(o, h, l, c)
            hits2 = np.nonzero(res2)[0]
            print(f"CDL3LINESTRIKE hits: {len(hits2)}")

if __name__ == "__main__":
    debug_pattern()
