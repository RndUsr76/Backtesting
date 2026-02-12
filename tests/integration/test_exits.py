import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from src.engine.backtester import Backtester
from src.engine.models import (
    BacktestConfig, StrategyConfig, EntryMode, 
    TriggerRule, ExitType
)

def create_simple_df(prices):
    base_time = datetime(2023, 1, 1, 9, 30)
    bars = []
    for i, p in enumerate(prices):
        bars.append({
            'Datetime': base_time + timedelta(minutes=i),
            'Open': p, 'High': p + 1.0, 'Low': p - 1.0, 'Close': p, 'Volume': 1000
        })
    return pd.DataFrame(bars)

def test_time_stop():
    # Long at 100 on Bar 0. Time stop = 2 bars.
    # Bar 0: Enter at 100. (Duration 0)
    # Bar 1: (Duration 1)
    # Bar 2: (Duration 2) -> Exit at Close
    prices = [100.0, 105.0, 110.0, 115.0]
    df = create_simple_df(prices)
    signals = np.array([True, False, False, False])
    
    config = BacktestConfig(
        data_path="",
        entry_mode=EntryMode.CLOSE,
        strategy=StrategyConfig(
            pattern_name="", trigger_rule=TriggerRule.POSITIVE,
            sl_value=50.0, tp_value=50.0,
            time_stop_bars=2
        )
    )
    
    tester = Backtester(config)
    trades = tester.run(df, signals)
    
    assert len(trades) == 1
    assert trades[0].exit_reason == "TIME"
    assert trades[0].duration_bars == 2
    assert trades[0].exit_price == 110.0

def test_trailing_stop_percent():
    # Long at 100 (Bar 0). Peak = 100 initially.
    # TS = 5%. SL price = 95.
    # Bar 1: High 110. New peak = 110. New TS price = 110 * 0.95 = 104.5.
    # Bar 2: Low 104. TS triggered at 104.5.
    base_time = datetime(2023, 1, 1, 9, 30)
    bars = [
        {'Datetime': base_time, 'Open': 100.0, 'High': 101.0, 'Low': 99.0, 'Close': 100.0, 'Volume': 1000},
        {'Datetime': base_time + timedelta(minutes=1), 'Open': 100.0, 'High': 110.0, 'Low': 99.0, 'Close': 105.0, 'Volume': 1000},
        {'Datetime': base_time + timedelta(minutes=2), 'Open': 105.0, 'High': 106.0, 'Low': 104.0, 'Close': 105.0, 'Volume': 1000}
    ]
    df = pd.DataFrame(bars)
    signals = np.array([True, False, False])
    
    config = BacktestConfig(
        data_path="",
        entry_mode=EntryMode.CLOSE,
        strategy=StrategyConfig(
            pattern_name="", trigger_rule=TriggerRule.POSITIVE,
            sl_value=20.0, tp_value=20.0,
            trailing_stop_value=5.0,
            trailing_stop_type=ExitType.PERCENT
        )
    )
    
    tester = Backtester(config)
    trades = tester.run(df, signals)
    
    assert len(trades) == 1
    assert trades[0].exit_reason == "TS"
    assert trades[0].exit_price == 104.5
