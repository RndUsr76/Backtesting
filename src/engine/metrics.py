from typing import List
import numpy as np
import pandas as pd
from .models import Trade, BacktestSummary

class MetricsCalculator:
    @staticmethod
    def calculate(trades: List[Trade]) -> BacktestSummary:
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
        
        gross_profit = sum(wins)
        gross_loss = abs(sum(losses))
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else (float('inf') if gross_profit > 0 else 1.0)
        
        durations = [t.duration_bars for t in trades]
        avg_duration = np.mean(durations)
        
        # Drawdown calculation
        equity = [0.0]
        for p in pnls:
            equity.append(equity[-1] + p)
        
        equity_series = pd.Series(equity)
        rolling_max = equity_series.expanding().max()
        drawdowns = rolling_max - equity_series
        max_drawdown = drawdowns.max()

        return BacktestSummary(
            num_trades=num_trades,
            win_rate=win_rate,
            avg_win=avg_win,
            avg_loss=avg_loss,
            expectancy=expectancy,
            profit_factor=profit_factor,
            max_drawdown=max_drawdown,
            avg_duration=avg_duration
        )
