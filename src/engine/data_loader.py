import pandas as pd
import numpy as np
from typing import List, Optional
from .models import Bar

class DataLoader:
    def __init__(self, file_path: str, datetime_col: str = "Datetime", datetime_format: Optional[str] = None):
        self.file_path = file_path
        self.datetime_col = datetime_col
        self.datetime_format = datetime_format

    def load(self) -> pd.DataFrame:
        df = pd.read_csv(self.file_path)
        
        # Normalize column names to find matches case-insensitively
        col_map = {c.lower(): c for c in df.columns}
        required_lower = [self.datetime_col.lower(), "open", "high", "low", "close", "volume"]
        
        for col_lower in required_lower:
            if col_lower not in col_map:
                raise ValueError(f"Missing required column: {col_lower}")
            
        # Standardize the dataframe columns to expected case for the engine
        new_names = {
            col_map[self.datetime_col.lower()]: self.datetime_col,
            col_map["open"]: "Open",
            col_map["high"]: "High",
            col_map["low"]: "Low",
            col_map["close"]: "Close",
            col_map["volume"]: "Volume"
        }
        df = df.rename(columns=new_names)

        # Parse datetime
        if self.datetime_format:
            df[self.datetime_col] = pd.to_datetime(df[self.datetime_col], format=self.datetime_format)
        else:
            df[self.datetime_col] = pd.to_datetime(df[self.datetime_col])
        
        # Sort and validate
        df = df.sort_values(self.datetime_col).reset_index(drop=True)
        if not df[self.datetime_col].is_unique:
            raise ValueError("Duplicate timestamps found in data")
            
        # Validate numeric columns
        numeric_cols = ["Open", "High", "Low", "Close", "Volume"]
        for col in numeric_cols:
            df[col] = pd.to_numeric(df[col], errors='coerce')
            if df[col].isnull().any():
                raise ValueError(f"Non-numeric values found in column: {col}")

        return df

    @staticmethod
    def to_bars(df: pd.DataFrame, datetime_col: str = "Datetime") -> List[Bar]:
        bars = []
        for _, row in df.iterrows():
            bars.append(Bar(
                datetime=row[datetime_col],
                open=row["Open"],
                high=row["High"],
                low=row["Low"],
                close=row["Close"],
                volume=row["Volume"]
            ))
        return bars
