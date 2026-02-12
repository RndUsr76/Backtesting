from typing import List, Optional
import numpy as np
import pandas as pd
from .models import (
    BacktestConfig, Bar, Trade, EntryMode, 
    AmbiguityMode, ExitType
)

class Backtester:
    def __init__(self, config: BacktestConfig):
        self.config = config
        self.trades: List[Trade] = []
        self.current_equity = config.initial_capital

    def run(self, df: pd.DataFrame, signals: np.ndarray, atr: Optional[np.ndarray] = None) -> List[Trade]:
        bars = df.to_dict('records')
        n = len(bars)
        position: Optional[Trade] = None
        
        # Pre-calculate costs
        commission = self.config.costs.commission_per_side
        spread = self.config.costs.spread
        slippage = self.config.costs.slippage
        total_entry_cost = spread / 2 + slippage
        total_exit_cost = spread / 2 + slippage

        for i in range(n):
            current_bar = bars[i]
            current_atr = atr[i] if atr is not None else 0.0
            
            # 1. Check for exit if in position
            if position:
                # Update peak price for trailing stop trigger
                self._peak_price = max(self._peak_price, current_bar['High'])
                
                # Check for TS trigger
                if not self._ts_active and self.config.strategy.trailing_stop_value > 0:
                    if self._peak_price >= self._ts_trigger_price:
                        self._ts_active = True
                
                # Update trailing stop if active
                if self._ts_active:
                    new_sl = self._calculate_trailing_sl(current_atr)
                    if new_sl > self._sl_price:
                        self._sl_price = new_sl
                
                # Log SL history
                position.sl_history.append(float(self._sl_price))
                
                duration = i - self._entry_index
                exit_price, exit_reason = self._check_exit(
                    position, current_bar, current_atr, duration
                )
                
                if exit_price:
                    position.exit_time = current_bar[self.config.datetime_col]
                    # Apply costs to exit
                    final_exit_price = exit_price - total_exit_cost
                    position.exit_price = final_exit_price
                    position.exit_reason = exit_reason
                    
                    # Calculate P&L based on units
                    position.gross_pnl = (final_exit_price - position.entry_price) * position.entry_volume
                    # Commission is usually per unit or contract, here we'll apply it per "trade unit" (2 sides)
                    # or keep it simple as before if it was per side fixed. 
                    # Let's stick to the previous logic but multiply by volume if it's meant to be per unit.
                    # Assuming commission is USD per contract/unit:
                    total_commission = 2 * commission * position.entry_volume
                    position.net_pnl = position.gross_pnl - total_commission
                    
                    # For long: (Price Diff / Entry Price) * 100
                    position.pnl_percent = ((final_exit_price - position.entry_price) / position.entry_price) * 100
                    position.duration_bars = duration
                    
                    self.current_equity += position.net_pnl
                    self.trades.append(position)
                    position = None
                    continue # One position at a time

            # 2. Check for entry if not in position
            if not position and signals[i]:
                entry_price_raw = None
                entry_time = None
                
                if self.config.entry_mode == EntryMode.CLOSE:
                    entry_price_raw = current_bar['Close']
                    entry_time = current_bar[self.config.datetime_col]
                    self._entry_index = i
                elif self.config.entry_mode == EntryMode.NEXT_OPEN and i + 1 < n:
                    next_bar = bars[i+1]
                    entry_price_raw = next_bar['Open']
                    entry_time = next_bar[self.config.datetime_col]
                    self._entry_index = i + 1
                
                if entry_price_raw:
                    final_entry_price = entry_price_raw + total_entry_cost
                    
                    # Calculate SL first to determine position size
                    # Use current ATR for sizing
                    sl_price, tp_price = self._calculate_targets(final_entry_price, current_atr)
                    
                    # Position Sizing based on Risk
                    risk_per_unit = final_entry_price - sl_price
                    if risk_per_unit > 0:
                        risk_amount = self.current_equity * (self.config.strategy.risk_percent / 100)
                        volume = risk_amount / risk_per_unit
                    else:
                        volume = 1.0 # Fallback
                    
                    position = Trade(
                        entry_time=entry_time,
                        entry_price=final_entry_price,
                        entry_volume=float(volume),
                        initial_sl=sl_price,
                        initial_tp=tp_price
                    )
                    
                    self._sl_price = sl_price
                    self._tp_price = tp_price
                    self._peak_price = entry_price_raw
                    
                    # Initialize Trailing Stop Trigger
                    self._ts_active = False
                    self._ts_trigger_price = self._calculate_ts_trigger(final_entry_price, current_atr)
                    
                    # Log initial SL
                    position.sl_history.append(float(self._sl_price))

            if i % 100000 == 0 and i > 0:
                print(f"  Processed {i}/{n} bars...")

        # Close open position at end of data if any
        if position:
            last_bar = bars[-1]
            duration = n - 1 - self._entry_index
            position.exit_time = last_bar[self.config.datetime_col]
            position.exit_price = last_bar['Close'] - total_exit_cost
            position.exit_reason = "END_OF_DATA"
            position.gross_pnl = (position.exit_price - position.entry_price) * position.entry_volume
            position.net_pnl = position.gross_pnl - (2 * commission * position.entry_volume)
            position.pnl_percent = ((position.exit_price - position.entry_price) / position.entry_price) * 100
            position.duration_bars = duration
            self.trades.append(position)

        return self.trades

    def _calculate_targets(self, entry_price: float, atr_val: float):
        cfg = self.config.strategy
        sl_price = 0.0
        tp_price = 0.0
        
        if cfg.sl_type == ExitType.PERCENT:
            sl_price = entry_price * (1 - cfg.sl_value / 100)
        elif cfg.sl_type == ExitType.ATR:
            sl_price = entry_price - (cfg.sl_value * atr_val)
            
        if cfg.tp_type == ExitType.PERCENT:
            tp_price = entry_price * (1 + cfg.tp_value / 100)
        elif cfg.tp_type == ExitType.ATR:
            tp_price = entry_price + (cfg.tp_value * atr_val)
            
        return sl_price, tp_price

    def _calculate_ts_trigger(self, entry_price: float, atr_val: float):
        cfg = self.config.strategy
        if cfg.ts_trigger_value <= 0:
            return entry_price # Trigger immediately if not set
            
        if cfg.ts_trigger_type == ExitType.PERCENT:
            return entry_price * (1 + cfg.ts_trigger_value / 100)
        elif cfg.ts_trigger_type == ExitType.ATR:
            return entry_price + (cfg.ts_trigger_value * atr_val)
        return entry_price

    def _calculate_trailing_sl(self, atr_val: float):
        cfg = self.config.strategy
        if cfg.trailing_stop_type == ExitType.PERCENT:
            return self._peak_price * (1 - cfg.trailing_stop_value / 100)
        elif cfg.trailing_stop_type == ExitType.ATR:
            return self._peak_price - (cfg.trailing_stop_value * atr_val)
        return self._sl_price

    def _check_exit(self, position: Trade, bar: dict, atr_val: float, duration: int):
        low = bar['Low']
        high = bar['High']
        cfg = self.config.strategy
        
        # 1. Time stop check
        if cfg.time_stop_bars > 0 and duration >= cfg.time_stop_bars:
            return bar['Close'], "TIME"

        # 2. SL / TP check
        hit_sl = low <= self._sl_price
        hit_tp = high >= self._tp_price
        
        # Ambiguity resolution
        if hit_sl and hit_tp:
            mode = self.config.sl_tp_ambiguity
            if mode == AmbiguityMode.WORST_CASE or mode == AmbiguityMode.SL_FIRST:
                return self._sl_price, "SL"
            elif mode == AmbiguityMode.BEST_CASE or mode == AmbiguityMode.TP_FIRST:
                return self._tp_price, "TP"
        
        if hit_sl:
            return self._sl_price, "SL"
        if hit_tp:
            return self._tp_price, "TP"
            
        return None, None
