"""Tests for short trade support, gap-through fill, integer shares, and POINTS exit type."""

import pytest
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

from src.engine.models import (
    BacktestConfig, StrategyConfig, CostsConfig,
    EntryMode, ExitType, TriggerRule
)
from src.engine.backtester import Backtester


def create_df(prices, base_time=None):
    """Create a simple DataFrame from close prices.
    Each bar: Open=Close=price, High=price+1, Low=price-1."""
    if base_time is None:
        base_time = datetime(2023, 1, 1, 9, 30)
    bars = []
    for i, p in enumerate(prices):
        bars.append({
            'Datetime': base_time + timedelta(minutes=i),
            'Open': p, 'High': p + 1, 'Low': p - 1,
            'Close': p, 'Volume': 1000
        })
    return pd.DataFrame(bars)


def create_df_ohlc(ohlc_list, base_time=None):
    """Create DataFrame from list of (open, high, low, close) tuples."""
    if base_time is None:
        base_time = datetime(2023, 1, 1, 9, 30)
    bars = []
    for i, (o, h, l, c) in enumerate(ohlc_list):
        bars.append({
            'Datetime': base_time + timedelta(minutes=i),
            'Open': o, 'High': h, 'Low': l,
            'Close': c, 'Volume': 1000
        })
    return pd.DataFrame(bars)


def make_config(sl_value=10.0, tp_value=10.0, entry_mode=EntryMode.CLOSE,
                trailing_stop_value=0.0, ts_trigger_value=0.0,
                sl_type=ExitType.PERCENT, tp_type=ExitType.PERCENT,
                trailing_stop_type=ExitType.PERCENT, ts_trigger_type=ExitType.PERCENT,
                gap_through_fill=False, integer_shares=False,
                commission_per_side=0.0, spread=0.0, slippage=0.0,
                commission_mode="per_unit"):
    return BacktestConfig(
        data_path="",
        entry_mode=entry_mode,
        gap_through_fill=gap_through_fill,
        commission_mode=commission_mode,
        costs=CostsConfig(
            commission_per_side=commission_per_side,
            spread=spread,
            slippage=slippage,
        ),
        strategy=StrategyConfig(
            pattern_name="", trigger_rule=TriggerRule.POSITIVE,
            sl_type=sl_type, sl_value=sl_value,
            tp_type=tp_type, tp_value=tp_value,
            trailing_stop_value=trailing_stop_value,
            trailing_stop_type=trailing_stop_type,
            ts_trigger_value=ts_trigger_value,
            ts_trigger_type=ts_trigger_type,
            integer_shares=integer_shares,
        )
    )


class TestShortEntry:
    def test_short_entry_close_no_costs(self):
        """Short entry at close, no costs. P&L should be positive when price drops."""
        df = create_df([100.0, 90.0, 90.0])
        long_signals = np.array([False, False, False])
        short_signals = np.array([True, False, False])

        config = make_config(sl_value=50.0, tp_value=50.0)
        tester = Backtester(config)
        trades = tester.run(df, long_signals, short_signals=short_signals)

        assert len(trades) == 1
        t = trades[0]
        assert t.side == "short"
        assert t.entry_price == 100.0
        assert t.exit_reason == "END_OF_DATA"
        # Short: profit when price drops. (entry - exit) * volume
        assert t.gross_pnl > 0

    def test_short_entry_with_costs(self):
        """Short entry with spread: entry price should go DOWN (worse for seller)."""
        df = create_df([100.0, 100.0, 100.0])
        short_signals = np.array([True, False, False])
        long_signals = np.array([False, False, False])

        config = make_config(sl_value=50.0, tp_value=50.0, spread=2.0, slippage=0.5)
        tester = Backtester(config)
        trades = tester.run(df, long_signals, short_signals=short_signals)

        assert len(trades) == 1
        # Short entry cost: price - (spread/2 + slippage) = 100 - 1.5 = 98.5
        assert trades[0].entry_price == pytest.approx(98.5)


class TestShortSLTP:
    def test_short_sl_hit(self):
        """Short SL is above entry. Triggers when High >= SL price."""
        # Entry at 100. SL = 10% above = 110.
        # Bar 2 high = 111 > 110 → SL hit.
        df = create_df_ohlc([
            (100, 101, 99, 100),   # bar 0: entry
            (100, 105, 98, 100),   # bar 1: no hit
            (100, 111, 99, 100),   # bar 2: SL hit (high >= 110)
        ])
        short_signals = np.array([True, False, False])
        long_signals = np.array([False, False, False])

        config = make_config(sl_value=10.0, tp_value=50.0)
        tester = Backtester(config)
        trades = tester.run(df, long_signals, short_signals=short_signals)

        assert len(trades) == 1
        assert trades[0].exit_reason == "SL"
        assert trades[0].net_pnl < 0  # Loss on SL for short

    def test_short_tp_hit(self):
        """Short TP is below entry. Triggers when Low <= TP price."""
        # Entry at 100. TP = 10% below = 90.
        # Bar 2 low = 89 < 90 → TP hit.
        df = create_df_ohlc([
            (100, 101, 99, 100),   # bar 0: entry
            (100, 101, 95, 100),   # bar 1: no hit
            (100, 101, 89, 100),   # bar 2: TP hit (low <= 90)
        ])
        short_signals = np.array([True, False, False])
        long_signals = np.array([False, False, False])

        config = make_config(sl_value=50.0, tp_value=10.0)
        tester = Backtester(config)
        trades = tester.run(df, long_signals, short_signals=short_signals)

        assert len(trades) == 1
        assert trades[0].exit_reason == "TP"
        assert trades[0].net_pnl > 0  # Profit on TP for short


class TestShortTrailingStop:
    def test_short_trailing_stop(self):
        """Trailing stop for short: tracks lowest low, SL descends with favorable movement."""
        # Entry at 100 (close). SL = 20% above = 120. TS = 5%, trigger = 0 (immediate).
        # Bar 1: Low = 90 → new peak (min) = 90. TS SL = 90 * 1.05 = 94.5 (below initial 120).
        # Bar 2: High = 95 > 94.5 → SL hit.
        df = create_df_ohlc([
            (100, 101, 99, 100),   # bar 0: entry
            (100, 101, 90, 95),    # bar 1: favorable move, peak=90
            (94, 95, 93, 94),      # bar 2: high 95 > 94.5 → SL hit
        ])
        short_signals = np.array([True, False, False])
        long_signals = np.array([False, False, False])

        config = make_config(
            sl_value=20.0, tp_value=50.0,
            trailing_stop_value=5.0, ts_trigger_value=0.0
        )
        tester = Backtester(config)
        trades = tester.run(df, long_signals, short_signals=short_signals)

        assert len(trades) == 1
        assert trades[0].exit_reason == "SL"
        # SL should have moved down from initial 120 to ~94.5
        assert trades[0].exit_price < 100  # Exited below entry = still profitable


class TestGapThroughFill:
    def test_long_gap_through_sl(self):
        """Long: Open gaps down through SL → fill at Low (worst case)."""
        # Entry at 100. SL at 95 (5% below).
        # Bar 1: Open=93 < SL=95, Low=90 → fill at 90 (gap through).
        df = create_df_ohlc([
            (100, 101, 99, 100),
            (93, 94, 90, 92),      # gap down through SL
        ])
        signals = np.array([True, False])
        config = make_config(sl_value=5.0, tp_value=50.0, gap_through_fill=True)
        tester = Backtester(config)
        trades = tester.run(df, signals)

        assert len(trades) == 1
        assert trades[0].exit_reason == "SL"
        assert trades[0].exit_price == pytest.approx(90.0)  # Filled at Low

    def test_long_no_gap_through(self):
        """Without gap_through_fill, same scenario fills at exact SL price."""
        df = create_df_ohlc([
            (100, 101, 99, 100),
            (93, 94, 90, 92),
        ])
        signals = np.array([True, False])
        config = make_config(sl_value=5.0, tp_value=50.0, gap_through_fill=False)
        tester = Backtester(config)
        trades = tester.run(df, signals)

        assert len(trades) == 1
        assert trades[0].exit_price == pytest.approx(95.0)  # Exact SL price

    def test_short_gap_through_sl(self):
        """Short: Open gaps up through SL → fill at High (worst case)."""
        # Entry at 100. SL at 105 (5% above).
        # Bar 1: Open=107 > SL=105, High=110 → fill at 110.
        df = create_df_ohlc([
            (100, 101, 99, 100),
            (107, 110, 106, 108),  # gap up through SL
        ])
        long_signals = np.array([False, False])
        short_signals = np.array([True, False])
        config = make_config(sl_value=5.0, tp_value=50.0, gap_through_fill=True)
        tester = Backtester(config)
        trades = tester.run(df, long_signals, short_signals=short_signals)

        assert len(trades) == 1
        assert trades[0].exit_reason == "SL"
        assert trades[0].exit_price == pytest.approx(110.0)  # Filled at High


class TestIntegerShares:
    def test_integer_shares_skip(self):
        """When equity is too small for even 1 share, trade is skipped."""
        df = create_df([1000.0, 1000.0, 1000.0])
        signals = np.array([True, False, False])

        # SL 1% = $10 risk per share. With $5 equity and 1% risk = $0.05 risk amount.
        # volume = 0.05 / 10 = 0.005 → floor = 0 → skip.
        config = make_config(sl_value=1.0, tp_value=50.0, integer_shares=True)
        config.initial_capital = 5.0
        tester = Backtester(config)
        trades = tester.run(df, signals)

        assert len(trades) == 0

    def test_integer_shares_rounds_down(self):
        """Integer shares mode uses floor(), resulting in whole number volume."""
        df = create_df([100.0, 100.0, 100.0])
        signals = np.array([True, False, False])

        config = make_config(sl_value=10.0, tp_value=50.0, integer_shares=True)
        config.initial_capital = 100000.0
        tester = Backtester(config)
        trades = tester.run(df, signals)

        assert len(trades) == 1
        assert trades[0].entry_volume == float(int(trades[0].entry_volume))


class TestTieBreak:
    def test_both_signals_skip(self):
        """When both long and short signal on same bar, no trade is taken."""
        df = create_df([100.0, 100.0, 100.0])
        long_signals = np.array([True, False, False])
        short_signals = np.array([True, False, False])

        config = make_config(sl_value=10.0, tp_value=10.0)
        tester = Backtester(config)
        trades = tester.run(df, long_signals, short_signals=short_signals)

        assert len(trades) == 0


class TestPointsExitType:
    def test_sl_tp_points(self):
        """SL and TP calculated as absolute price distances with POINTS type."""
        df = create_df_ohlc([
            (100, 101, 99, 100),   # entry
            (100, 101, 99, 100),   # hold
            (100, 116, 99, 110),   # TP hit at 115 (100 + 15 points)
        ])
        signals = np.array([True, False, False])

        config = make_config(
            sl_value=10.0, tp_value=15.0,
            sl_type=ExitType.POINTS, tp_type=ExitType.POINTS
        )
        tester = Backtester(config)
        trades = tester.run(df, signals)

        assert len(trades) == 1
        assert trades[0].exit_reason == "TP"
        assert trades[0].initial_sl == pytest.approx(90.0)   # 100 - 10
        assert trades[0].initial_tp == pytest.approx(115.0)  # 100 + 15


class TestFlatCommission:
    def test_flat_commission_mode(self):
        """Flat commission: 2 * commission_per_side, not multiplied by volume."""
        df = create_df([100.0, 110.0, 110.0])
        signals = np.array([True, False, False])

        config = make_config(
            sl_value=50.0, tp_value=50.0,
            commission_per_side=5.0,
            commission_mode="flat"
        )
        tester = Backtester(config)
        trades = tester.run(df, signals)

        assert len(trades) == 1
        # Flat commission = 2 * 5 = 10, regardless of volume
        expected_commission = 10.0
        assert trades[0].net_pnl == pytest.approx(trades[0].gross_pnl - expected_commission)
