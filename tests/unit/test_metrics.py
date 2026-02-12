import pytest
from datetime import datetime
from src.engine.metrics import MetricsCalculator
from src.engine.models import Trade

def test_metrics_calculator_basic():
    trades = [
        Trade(entry_time=datetime(2023,1,1), entry_price=100, exit_time=datetime(2023,1,1), exit_price=110, net_pnl=10, duration_bars=2),
        Trade(entry_time=datetime(2023,1,2), entry_price=100, exit_time=datetime(2023,1,2), exit_price=95, net_pnl=-5, duration_bars=3)
    ]
    
    summary = MetricsCalculator.calculate(trades)
    
    assert summary.num_trades == 2
    assert summary.win_rate == 0.5
    assert summary.avg_win == 10.0
    assert summary.avg_loss == -5.0
    assert summary.expectancy == 2.5
    assert summary.profit_factor == 2.0
    assert summary.avg_duration == 2.5

def test_metrics_no_trades():
    summary = MetricsCalculator.calculate([])
    assert summary.num_trades == 0
    assert summary.win_rate == 0
