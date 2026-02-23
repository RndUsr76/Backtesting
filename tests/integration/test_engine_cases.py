import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from src.engine.backtester import Backtester
from src.engine.models import BacktestConfig, StrategyConfig, EntryMode, AmbiguityMode, ExitType, TriggerRule

def create_bars(prices):
    base_time = datetime(2023, 1, 1, 9, 30)
    bars = []
    for i, p in enumerate(prices):
        bars.append({
            'Datetime': base_time + timedelta(minutes=i),
            'Open': p, 'High': p + 0.5, 'Low': p - 0.5, 'Close': p, 'Volume': 1000
        })
    return pd.DataFrame(bars)

def test_engine_entry_close():
    prices = [100.0, 101.0, 102.0, 103.0]
    df = create_bars(prices)
    signals = np.array([True, False, False, False]) # Signal on bar 0
    
    config = BacktestConfig(
        data_path="",
        entry_mode=EntryMode.CLOSE,
        strategy=StrategyConfig(
            pattern_name="", trigger_rule=TriggerRule.POSITIVE,
            sl_value=5.0, tp_value=5.0
        )
    )
    
    tester = Backtester(config)
    trades = tester.run(df, signals)
    
    assert len(trades) == 1
    # Fills at close of bar 0 (100.0)
    assert trades[0].entry_price == 100.0 

def test_engine_entry_next_open():
    prices = [100.0, 101.0, 102.0, 103.0]
    df = create_bars(prices)
    signals = np.array([True, False, False, False]) # Signal on bar 0
    
    config = BacktestConfig(
        data_path="",
        entry_mode=EntryMode.NEXT_OPEN,
        strategy=StrategyConfig(
            pattern_name="", trigger_rule=TriggerRule.POSITIVE,
            sl_value=5.0, tp_value=5.0
        )
    )
    
    tester = Backtester(config)
    trades = tester.run(df, signals)
    
    assert len(trades) == 1
    # Fills at open of bar 1 (101.0)
    assert trades[0].entry_price == 101.0

def test_engine_sl_tp_hit():
    # Entry at 100, SL at 95, TP at 105
    prices = [100.0, 106.0] 
    df = create_bars(prices)
    # Mock bar 1 to hit TP
    df.loc[1, 'High'] = 110.0
    
    signals = np.array([True, False])
    
    config = BacktestConfig(
        data_path="", entry_mode=EntryMode.CLOSE,
        strategy=StrategyConfig(
            pattern_name="", trigger_rule=TriggerRule.POSITIVE,
            sl_value=5.0, tp_value=5.0
        )
    )
    
    tester = Backtester(config)
    trades = tester.run(df, signals)
    
    assert len(trades) == 1
    assert trades[0].exit_reason == "TP"
    assert trades[0].exit_price == 105.0

def test_engine_ambiguity_sl_first():
    # Long at 100, SL=95, TP=105. Bar 1 has Low=90, High=110.
    prices = [100.0, 100.0]
    df = create_bars(prices)
    df.loc[1, 'Low'] = 90.0
    df.loc[1, 'High'] = 110.0
    
    signals = np.array([True, False])
    
    config = BacktestConfig(
        data_path="", entry_mode=EntryMode.CLOSE,
        sl_tp_ambiguity=AmbiguityMode.SL_FIRST,
        strategy=StrategyConfig(
            pattern_name="", trigger_rule=TriggerRule.POSITIVE,
            sl_value=5.0, tp_value=5.0
        )
    )
    
    tester = Backtester(config)
    trades = tester.run(df, signals)
    
    assert len(trades) == 1
    assert trades[0].exit_reason == "SL"
    assert trades[0].exit_price == 95.0

def test_engine_no_take_profit_option():
    # TP disabled: even if price rallies strongly, trade should not exit on TP.
    prices = [100.0, 120.0]
    df = create_bars(prices)
    df.loc[1, 'High'] = 130.0

    signals = np.array([True, False])

    config = BacktestConfig(
        data_path="", entry_mode=EntryMode.CLOSE,
        strategy=StrategyConfig(
            pattern_name="", trigger_rule=TriggerRule.POSITIVE,
            sl_value=5.0, tp_type="none", tp_value=None
        )
    )

    tester = Backtester(config)
    trades = tester.run(df, signals)

    assert len(trades) == 1
    assert trades[0].exit_reason == "END_OF_DATA"
    assert trades[0].initial_tp is None
