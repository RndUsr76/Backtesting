try:
    import talib
    HAS_TALIB = True
except ImportError:
    HAS_TALIB = False
    print("WARNING: TA-Lib not found. Using dummy feature generator for demonstration.")

import numpy as np
import pandas as pd
from typing import Dict, Any

# Registry of supported indicators with their input type, default params, and TA-Lib function name
INDICATOR_REGISTRY = {
    "SMA":   {"input": "close", "params": {"timeperiod": 14}, "talib_func": "SMA"},
    "EMA":   {"input": "close", "params": {"timeperiod": 14}, "talib_func": "EMA"},
    "WMA":   {"input": "close", "params": {"timeperiod": 14}, "talib_func": "WMA"},
    "DEMA":  {"input": "close", "params": {"timeperiod": 14}, "talib_func": "DEMA"},
    "TEMA":  {"input": "close", "params": {"timeperiod": 14}, "talib_func": "TEMA"},
    "KAMA":  {"input": "close", "params": {"timeperiod": 14}, "talib_func": "KAMA"},
    "TRIMA": {"input": "close", "params": {"timeperiod": 14}, "talib_func": "TRIMA"},
    "RSI":   {"input": "close", "params": {"timeperiod": 14}, "talib_func": "RSI"},
    "MACD":  {"input": "close", "params": {"fastperiod": 12, "slowperiod": 26, "signalperiod": 9}, "talib_func": "MACD"},
    "STOCH": {"input": "hlc",   "params": {"fastk_period": 5, "slowk_period": 3, "slowd_period": 3}, "talib_func": "STOCH"},
    "ADX":   {"input": "hlc",   "params": {"timeperiod": 14}, "talib_func": "ADX"},
    "BBANDS":{"input": "close", "params": {"timeperiod": 20, "nbdevup": 2.0, "nbdevdn": 2.0}, "talib_func": "BBANDS"},
    "CCI":   {"input": "hlc",   "params": {"timeperiod": 20}, "talib_func": "CCI"},
    "WILLR": {"input": "hlc",   "params": {"timeperiod": 14}, "talib_func": "WILLR"},
}

# Valid conditions per indicator type
INDICATOR_CONDITIONS = {
    "SMA":   ["close_above", "close_below"],
    "EMA":   ["close_above", "close_below"],
    "WMA":   ["close_above", "close_below"],
    "DEMA":  ["close_above", "close_below"],
    "TEMA":  ["close_above", "close_below"],
    "KAMA":  ["close_above", "close_below"],
    "TRIMA": ["close_above", "close_below"],
    "RSI":   ["value_above", "value_below"],
    "MACD":  ["histogram_positive", "histogram_negative", "macd_above_signal", "macd_below_signal"],
    "STOCH": ["k_above", "k_below", "k_crosses_above_d", "k_crosses_below_d"],
    "ADX":   ["value_above", "value_below"],
    "BBANDS":["close_below_lower", "close_above_upper", "close_above_middle", "close_below_middle"],
    "CCI":   ["value_above", "value_below"],
    "WILLR": ["value_above", "value_below"],
}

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

    def compute_indicator_flexible(self, indicator_name: str, **params) -> dict:
        """Compute a TA-Lib indicator with appropriate inputs.
        Returns a dict of named arrays for multi-output indicators,
        or {"value": array} for single-output."""
        meta = INDICATOR_REGISTRY.get(indicator_name)
        if meta is None:
            raise ValueError(f"Unknown indicator: {indicator_name}")

        if not HAS_TALIB:
            return {"value": np.full(len(self.close), np.nan)}

        func = getattr(talib, meta["talib_func"])
        input_type = meta["input"]

        if input_type == "hlc":
            result = func(self.high, self.low, self.close, **params)
        else:
            result = func(self.close, **params)

        # Normalize output to dict
        if indicator_name == "MACD":
            return {"macd": result[0], "signal": result[1], "histogram": result[2]}
        elif indicator_name == "STOCH":
            return {"k": result[0], "d": result[1]}
        elif indicator_name == "BBANDS":
            return {"upper": result[0], "middle": result[1], "lower": result[2]}
        else:
            if isinstance(result, tuple):
                return {"value": result[0]}
            return {"value": result}

    @staticmethod
    def evaluate_condition(indicator_output: dict, close: np.ndarray,
                           condition: str, threshold: float = None) -> np.ndarray:
        """Evaluate an indicator condition, returning a boolean mask."""
        if condition == "close_above":
            return close > indicator_output["value"]
        elif condition == "close_below":
            return close < indicator_output["value"]
        elif condition == "value_above":
            return indicator_output["value"] > threshold
        elif condition == "value_below":
            return indicator_output["value"] < threshold
        elif condition == "histogram_positive":
            return indicator_output["histogram"] > 0
        elif condition == "histogram_negative":
            return indicator_output["histogram"] < 0
        elif condition == "macd_above_signal":
            return indicator_output["macd"] > indicator_output["signal"]
        elif condition == "macd_below_signal":
            return indicator_output["macd"] < indicator_output["signal"]
        elif condition == "k_above":
            return indicator_output["k"] > threshold
        elif condition == "k_below":
            return indicator_output["k"] < threshold
        elif condition == "k_crosses_above_d":
            k, d = indicator_output["k"], indicator_output["d"]
            prev_below = np.roll(k, 1) <= np.roll(d, 1)
            curr_above = k > d
            result = prev_below & curr_above
            result[0] = False
            return result
        elif condition == "k_crosses_below_d":
            k, d = indicator_output["k"], indicator_output["d"]
            prev_above = np.roll(k, 1) >= np.roll(d, 1)
            curr_below = k < d
            result = prev_above & curr_below
            result[0] = False
            return result
        elif condition == "close_below_lower":
            return close < indicator_output["lower"]
        elif condition == "close_above_upper":
            return close > indicator_output["upper"]
        elif condition == "close_above_middle":
            return close > indicator_output["middle"]
        elif condition == "close_below_middle":
            return close < indicator_output["middle"]
        else:
            raise ValueError(f"Unknown condition: {condition}")
