import pandas as pd
import numpy as np
import os
from datetime import datetime

def reproduce():
    filename = "DAX1M_Clean_250000.csv"
    start_time = "2016-01-05 08:50:00"
    padding_bars = 60
    DATA_DIR = "data"
    
    path = os.path.join(DATA_DIR, filename)
    print(f"Reading {path}...")
    df = pd.read_csv(path)
    
    col_map = {c.lower(): c for c in df.columns}
    dt_col = col_map.get("datetime")
    print(f"Datetime column: {dt_col}")
    
    df[dt_col] = pd.to_datetime(df[dt_col])
    df = df.sort_values(dt_col).drop_duplicates(subset=[dt_col]).reset_index(drop=True)
    
    target_dt = pd.to_datetime(start_time)
    print(f"Target DT: {target_dt}")
    
    idx = (df[dt_col] - target_dt).abs().idxmin()
    print(f"Closest index: {idx}")
    
    start_idx = max(0, idx - padding_bars)
    end_idx = min(len(df), idx + padding_bars)
    
    subset = df.iloc[start_idx:end_idx].copy()
    print(f"Subset size: {len(subset)}")
    
    subset = subset.rename(columns={
        dt_col: 'time',
        col_map.get('open'): 'open',
        col_map.get('high'): 'high',
        col_map.get('low'): 'low',
        col_map.get('close'): 'close',
        col_map.get('volume', 'Volume'): 'volume'
    })
    
    subset = subset[['time', 'open', 'high', 'low', 'close', 'volume']]
    
    print("Converting timestamps...")
    subset['time'] = subset['time'].apply(lambda x: int(x.timestamp()))
    print("Success!")

if __name__ == "__main__":
    reproduce()
