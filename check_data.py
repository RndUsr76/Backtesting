import pandas as pd
import os

def check_data():
    filename = "DAX1M_Clean_250000.csv"
    start_time = "2016-01-04 08:42:00"
    path = os.path.join("data", filename)
    df = pd.read_csv(path)
    col_map = {c.lower(): c for c in df.columns}
    dt_col = col_map.get("datetime")
    df[dt_col] = pd.to_datetime(df[dt_col])
    
    target_dt = pd.to_datetime(start_time)
    print(f"Target: {target_dt}")
    
    # Check if this exact time exists
    exact = df[df[dt_col] == target_dt]
    if not exact.empty:
        print(f"Exact bar found at index {exact.index[0]}")
    else:
        print("Exact bar NOT found.")
        # Find closest
        idx = (df[dt_col] - target_dt).abs().idxmin()
        print(f"Closest bar: {df[dt_col].iloc[idx]} at index {idx}")
        
    # Check range around it
    idx = (df[dt_col] - target_dt).abs().idxmin()
    subset = df.iloc[max(0, idx-5):idx+5]
    print("\nRange around target:")
    print(subset[dt_col])

if __name__ == "__main__":
    check_data()
