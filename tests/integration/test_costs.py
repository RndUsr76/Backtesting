import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from src.engine.backtester import Backtester
from src.engine.models import (
    BacktestConfig, StrategyConfig, EntryMode, 
    TriggerRule, CostsConfig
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

def test_costs_applied_correctly():
    # Price moves from 100 to 110
    prices = [100.0, 110.0, 110.0] 
    df = create_simple_df(prices)
    signals = np.array([True, False, False]) # Signal on bar 0
    
    config = BacktestConfig(
        data_path="",
        entry_mode=EntryMode.CLOSE,
        costs=CostsConfig(
            commission_per_side=1.0,
            spread=2.0,
            slippage=0.5
        ),
        strategy=StrategyConfig(
            pattern_name="", trigger_rule=TriggerRule.POSITIVE,
            sl_value=50.0, tp_value=50.0 # High so they don't trigger
        )
    )
    
    tester = Backtester(config)
    trades = tester.run(df, signals)
    
    assert len(trades) == 1
    t = trades[0]
    
    # Costs calculation:
    # spr/2 (1.0) + slip (0.5) = 1.5 per side
    # entry_price = 100.0 + 1.5 = 101.5
    # exit_price = 110.0 - 1.5 = 108.5 (at end of data)
    # gross_pnl = 108.5 - 101.5 = 7.0
    # net_pnl = 7.0 - (2 * 1.0) = 5.0
    
    assert t.entry_price == 101.5
    assert t.exit_price == 108.5
    assert t.gross_pnl == 7.0
    assert t.net_pnl == 5.0

def test_costs_make_profit_into_loss():
    # Price moves slightly up (100 -> 101), but costs outweigh it
    prices = [100.0, 101.0, 101.0]
    df = create_simple_df(prices)
    signals = np.array([True, False, False])
    
    config = BacktestConfig(
        data_path="",
        entry_mode=EntryMode.CLOSE,
        costs=CostsConfig(commission_per_side=2.0), # 4.0 total commission
        strategy=StrategyConfig(
            pattern_name="", trigger_rule=TriggerRule.POSITIVE,
            sl_value=10.0, tp_value=10.0
        )
    )
    
    tester = Backtester(config)
    trades = tester.run(df, signals)
    
    assert trades[0].gross_pnl == 1.0
    assert trades[0].net_pnl == -3.0
