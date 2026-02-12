try:
    import talib
    HAS_TALIB = True
except ImportError:
    HAS_TALIB = False
    print("WARNING: TA-Lib not found. Using dummy feature generator for demonstration.")

import numpy as np
import pandas as pd
from typing import Dict, Any

class FeatureGenerator:
    def __init__(self, df: pd.DataFrame):
        self.df = df
        self.open = df['Open'].values.astype(np.float64)
        self.high = df['High'].values.astype(np.float64)
        self.low = df['Low'].values.astype(np.float64)
        self.close = df['Close'].values.astype(np.float64)
        self.volume = df['Volume'].values.astype(np.float64)

    def compute_pattern(self, pattern_name: str) -> np.ndarray:
        if HAS_TALIB:
            func = getattr(talib, pattern_name, None)
            if func is None:
                raise ValueError(f"Pattern {pattern_name} not found in TA-Lib")
            return func(self.open, self.high, self.low, self.close)
        else:
            # Dummy pattern detection for demonstration
            # Returns 100 if close > open for 3 consecutive bars
            signals = np.zeros(len(self.close), dtype=int)
            for i in range(2, len(self.close)):
                if self.close[i] > self.open[i] and self.close[i-1] > self.open[i-1]:
                    signals[i] = 100
            return signals

    def compute_indicator(self, indicator_name: str, **params) -> np.ndarray:
        if HAS_TALIB:
            func = getattr(talib, indicator_name, None)
            if func is None:
                raise ValueError(f"Indicator {indicator_name} not found in TA-Lib")
            return func(self.close, **params)
        else:
            return np.full(len(self.close), np.nan)

    def compute_atr(self, timeperiod: int = 14) -> np.ndarray:
        if HAS_TALIB:
            return talib.ATR(self.high, self.low, self.close, timeperiod=timeperiod)
        else:
            # Extremely simple ATR approx
            return np.full(len(self.close), 1.0)
