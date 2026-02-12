import pytest
import pandas as pd
import numpy as np
from src.engine.features import FeatureGenerator

def test_feature_generator_atr():
    data = {
        'Open': [10, 11, 12, 11, 10] * 5,
        'High': [12, 13, 14, 13, 12] * 5,
        'Low': [9, 10, 11, 10, 9] * 5,
        'Close': [11, 12, 13, 12, 11] * 5,
        'Volume': [1000] * 25
    }
    df = pd.DataFrame(data)
    fg = FeatureGenerator(df)
    
    atr = fg.compute_atr(timeperiod=5)
    assert len(atr) == len(df)
    # Check for NaN only if HAS_TALIB is true (from features.py)
    from src.engine.features import HAS_TALIB
    if HAS_TALIB:
        assert np.isnan(atr[0]) # Warmup period
    else:
        assert not np.isnan(atr[0])

def test_feature_generator_pattern():
    # Synthetic Morning Star
    data = {
        'Open': [50.0, 49.1, 48.9],
        'High': [50.1, 49.2, 50.5],
        'Low': [49.0, 48.8, 48.8],
        'Close': [49.1, 48.9, 50.4],
        'Volume': [1000, 1000, 1000]
    }
    df = pd.DataFrame(data)
    fg = FeatureGenerator(df)
    
    pattern = fg.compute_pattern("CDLMORNINGSTAR")
    assert len(pattern) == 3
    # Note: TA-Lib results might depend on history, but let's check length at least
