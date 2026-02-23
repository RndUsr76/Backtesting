"""Tests for extended metrics: per-side stats, small wins rule, trades/day, drawdown %."""

import pytest
from datetime import datetime, timedelta
from src.engine.models import Trade, BacktestSummary
from src.engine.metrics import MetricsCalculator


def make_trade(side="long", net_pnl=100.0, pnl_percent=1.0,
               entry_time=None, duration_bars=1):
    if entry_time is None:
        entry_time = datetime(2023, 6, 15, 10, 0)
    return Trade(
        side=side,
        entry_time=entry_time,
        entry_price=100.0,
        entry_volume=1.0,
        exit_time=entry_time + timedelta(hours=1),
        exit_price=100.0 + net_pnl,
        exit_reason="TP",
        gross_pnl=net_pnl,
        net_pnl=net_pnl,
        pnl_percent=pnl_percent,
        duration_bars=duration_bars,
    )


class TestPerSideMetrics:
    def test_long_short_win_rates(self):
        """Win rates are computed separately for long and short trades."""
        trades = [
            make_trade("long", net_pnl=50.0, pnl_percent=5.0),
            make_trade("long", net_pnl=-20.0, pnl_percent=-2.0),
            make_trade("short", net_pnl=30.0, pnl_percent=3.0),
            make_trade("short", net_pnl=-10.0, pnl_percent=-1.0),
            make_trade("short", net_pnl=15.0, pnl_percent=1.5),
        ]
        summary = MetricsCalculator.calculate(trades)

        assert summary.long_trades == 2
        assert summary.short_trades == 3
        assert summary.long_win_rate == pytest.approx(0.5)       # 1/2
        assert summary.short_win_rate == pytest.approx(2.0 / 3)  # 2/3

    def test_no_short_trades(self):
        """Short win rate is 0 when there are no short trades."""
        trades = [make_trade("long", net_pnl=50.0, pnl_percent=5.0)]
        summary = MetricsCalculator.calculate(trades)

        assert summary.long_trades == 1
        assert summary.short_trades == 0
        assert summary.short_win_rate == 0.0


class TestSmallWinsReclassification:
    def test_small_win_counted_as_loss(self):
        """Trades with pnl_percent < 0.1% are not counted as wins in reclassified rate."""
        trades = [
            make_trade(pnl_percent=0.05, net_pnl=5.0),   # Small win → loss
            make_trade(pnl_percent=0.5, net_pnl=50.0),    # Real win
            make_trade(pnl_percent=-1.0, net_pnl=-100.0),  # Loss
        ]
        summary = MetricsCalculator.calculate(trades)

        # Standard win rate: 2/3 (both positive pnl trades are "wins")
        assert summary.win_rate == pytest.approx(2.0 / 3)
        # Reclassified: only 1/3 (the 0.05% trade doesn't count)
        assert summary.small_wins_reclassified_win_rate == pytest.approx(1.0 / 3)


class TestTradesPerDay:
    def test_trades_per_trading_day(self):
        """Trades per day = total trades / number of business days in range."""
        base = datetime(2023, 6, 12, 10, 0)  # Monday
        trades = [
            make_trade(entry_time=base),                                    # Mon
            make_trade(entry_time=base + timedelta(days=1)),                # Tue
            make_trade(entry_time=base + timedelta(days=1, hours=1)),       # Tue (2nd trade)
            make_trade(entry_time=base + timedelta(days=4)),                # Fri
        ]
        summary = MetricsCalculator.calculate(trades)

        # Mon to Fri = 5 business days
        assert summary.trades_per_trading_day == pytest.approx(4.0 / 5)


class TestMaxDrawdownPct:
    def test_drawdown_percentage(self):
        """Max drawdown % calculated relative to peak equity."""
        trades = [
            make_trade(net_pnl=1000.0, pnl_percent=1.0),   # equity: 101000
            make_trade(net_pnl=-5000.0, pnl_percent=-5.0),  # equity: 96000
            make_trade(net_pnl=2000.0, pnl_percent=2.0),    # equity: 98000
        ]
        summary = MetricsCalculator.calculate(trades, initial_capital=100000.0)

        # Peak = 101000, trough = 96000
        # DD% = (101000 - 96000) / 101000 * 100 ≈ 4.95%
        assert summary.max_drawdown_pct == pytest.approx(4.9505, rel=0.01)

    def test_no_drawdown(self):
        """No drawdown when all trades are profitable."""
        trades = [
            make_trade(net_pnl=100.0, pnl_percent=0.1),
            make_trade(net_pnl=200.0, pnl_percent=0.2),
        ]
        summary = MetricsCalculator.calculate(trades)
        assert summary.max_drawdown_pct == 0.0


class TestNetProfit:
    def test_net_profit_sum(self):
        """Net profit is the sum of all trade net_pnl values."""
        trades = [
            make_trade(net_pnl=500.0, pnl_percent=5.0),
            make_trade(net_pnl=-200.0, pnl_percent=-2.0),
            make_trade(net_pnl=300.0, pnl_percent=3.0),
        ]
        summary = MetricsCalculator.calculate(trades)
        assert summary.net_profit == pytest.approx(600.0)
