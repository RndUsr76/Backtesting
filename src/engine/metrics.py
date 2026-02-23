from typing import List
import numpy as np
import pandas as pd
from .models import Trade, BacktestSummary


class MetricsCalculator:
    @staticmethod
    def calculate(trades: List[Trade], initial_capital: float = 100000.0) -> BacktestSummary:
        if not trades:
            return BacktestSummary(
                num_trades=0, win_rate=0, avg_win=0, avg_loss=0,
                expectancy=0, profit_factor=0, max_drawdown=0, avg_duration=0
            )

        pnls = [t.net_pnl for t in trades]
        wins = [p for p in pnls if p > 0]
        losses = [p for p in pnls if p <= 0]

        num_trades = len(trades)
        win_rate = len(wins) / num_trades if num_trades > 0 else 0
        avg_win = np.mean(wins) if wins else 0
        avg_loss = np.mean(losses) if losses else 0
        expectancy = np.mean(pnls)
        net_profit = sum(pnls)

        gross_profit = sum(wins)
        gross_loss = abs(sum(losses))
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else (float('inf') if gross_profit > 0 else 1.0)

        durations = [t.duration_bars for t in trades]
        avg_duration = np.mean(durations)

        # Drawdown calculation (absolute)
        equity = [0.0]
        for p in pnls:
            equity.append(equity[-1] + p)

        equity_series = pd.Series(equity)
        rolling_max = equity_series.expanding().max()
        drawdowns = rolling_max - equity_series
        max_drawdown = drawdowns.max()

        # Drawdown as % of peak equity
        equity_abs = pd.Series([initial_capital + e for e in equity])
        peak_abs = equity_abs.expanding().max()
        dd_pct = ((peak_abs - equity_abs) / peak_abs * 100)
        max_drawdown_pct = dd_pct.max()

        # Per-side metrics
        long_trades_list = [t for t in trades if t.side == "long"]
        short_trades_list = [t for t in trades if t.side == "short"]

        long_wins = [t for t in long_trades_list if t.net_pnl > 0]
        short_wins = [t for t in short_trades_list if t.net_pnl > 0]

        long_win_rate = len(long_wins) / len(long_trades_list) if long_trades_list else 0.0
        short_win_rate = len(short_wins) / len(short_trades_list) if short_trades_list else 0.0

        # "Small wins count as losses" reclassification (< 0.1% return)
        real_wins = [t for t in trades if t.pnl_percent >= 0.1]
        small_wins_reclassified_win_rate = len(real_wins) / num_trades if num_trades > 0 else 0.0

        # Trades per trading day
        trades_per_trading_day = 0.0
        if len(trades) >= 1 and trades[0].entry_time is not None:
            entry_dates = set()
            for t in trades:
                if t.entry_time is not None:
                    dt = pd.Timestamp(t.entry_time)
                    if dt.weekday() < 5:  # Mon-Fri
                        entry_dates.add(dt.date())
            if entry_dates:
                # Count all weekday dates in the data range, not just dates with trades
                first_date = min(entry_dates)
                last_date = max(entry_dates)
                all_weekdays = pd.bdate_range(first_date, last_date)
                num_trading_days = len(all_weekdays) if len(all_weekdays) > 0 else 1
                trades_per_trading_day = num_trades / num_trading_days

        return BacktestSummary(
            num_trades=num_trades,
            win_rate=win_rate,
            avg_win=avg_win,
            avg_loss=avg_loss,
            expectancy=expectancy,
            profit_factor=profit_factor,
            max_drawdown=max_drawdown,
            avg_duration=avg_duration,
            long_trades=len(long_trades_list),
            short_trades=len(short_trades_list),
            long_win_rate=long_win_rate,
            short_win_rate=short_win_rate,
            trades_per_trading_day=trades_per_trading_day,
            max_drawdown_pct=max_drawdown_pct,
            net_profit=net_profit,
            small_wins_reclassified_win_rate=small_wins_reclassified_win_rate,
        )
