import math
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

    def run(self, df: pd.DataFrame, signals: np.ndarray,
            atr: Optional[np.ndarray] = None,
            short_signals: Optional[np.ndarray] = None) -> List[Trade]:
        bars = df.to_dict('records')
        n = len(bars)
        position: Optional[Trade] = None

        # Pre-calculate costs
        commission = self.config.costs.commission_per_side
        spread = self.config.costs.spread
        slippage = self.config.costs.slippage
        cost_per_side = spread / 2 + slippage

        for i in range(n):
            current_bar = bars[i]
            current_atr = atr[i] if atr is not None else 0.0

            # 1. Check for exit if in position
            if position:
                sign = self._sign

                # Log current SL to history
                position.sl_history.append(float(self._sl_price))

                # Log bar details for debug
                position.bar_log.append({
                    'time': str(current_bar[self.config.datetime_col]),
                    'open': current_bar['Open'],
                    'high': current_bar['High'],
                    'low': current_bar['Low'],
                    'close': current_bar['Close'],
                    'current_sl': float(self._sl_price),
                })

                # Check exit with CURRENT levels
                duration = i - self._entry_index
                exit_price, exit_reason = self._check_exit(
                    position, current_bar, current_atr, duration
                )

                if exit_price:
                    position.exit_time = current_bar[self.config.datetime_col]
                    # Apply exit cost (direction-aware)
                    final_exit_price = exit_price - sign * cost_per_side
                    position.exit_price = final_exit_price

                    position.exit_reason = exit_reason

                    # P&L: sign * (exit - entry) * volume
                    position.gross_pnl = sign * (final_exit_price - position.entry_price) * position.entry_volume

                    if self.config.commission_mode == "flat":
                        total_commission = 2 * commission
                    else:
                        total_commission = 2 * commission * position.entry_volume

                    position.net_pnl = position.gross_pnl - total_commission
                    position.pnl_percent = sign * ((final_exit_price - position.entry_price) / position.entry_price) * 100
                    position.duration_bars = duration

                    self.current_equity += position.net_pnl
                    self.trades.append(position)
                    position = None
                    continue

                # No exit: update peak and trailing stop for NEXT bar
                if sign == 1:
                    self._peak_price = max(self._peak_price, current_bar['High'])
                else:
                    self._peak_price = min(self._peak_price, current_bar['Low'])

                if not self._ts_active and self.config.strategy.trailing_stop_value > 0:
                    # Activation: peak moved far enough from entry in favorable direction
                    if sign * (self._peak_price - self._ts_trigger_price) >= 0:
                        self._ts_active = True

                if self._ts_active:
                    new_sl = self._calculate_trailing_sl(current_atr)
                    # Only tighten: long SL moves up, short SL moves down
                    if sign * (new_sl - self._sl_price) > 0:
                        self._sl_price = new_sl

            # 2. Check for entry if not in position
            if not position:
                is_long = bool(signals[i]) if signals is not None else False
                is_short = bool(short_signals[i]) if short_signals is not None else False

                # Tie-break: both signals → skip
                if is_long and is_short:
                    pass
                elif is_long or is_short:
                    direction = "long" if is_long else "short"
                    sign = 1 if direction == "long" else -1

                    entry_price_raw = None
                    entry_time = None

                    if self.config.entry_mode == EntryMode.CLOSE:
                        entry_price_raw = current_bar['Close']
                        entry_time = current_bar[self.config.datetime_col]
                        self._entry_index = i
                    elif self.config.entry_mode == EntryMode.NEXT_OPEN and i + 1 < n:
                        next_bar = bars[i + 1]
                        entry_price_raw = next_bar['Open']
                        entry_time = next_bar[self.config.datetime_col]
                        self._entry_index = i + 1

                    if entry_price_raw:
                        # Entry cost: long price goes up, short price goes down
                        final_entry_price = entry_price_raw + sign * cost_per_side

                        # Calculate SL/TP (direction-aware)
                        sl_price, tp_price = self._calculate_targets(final_entry_price, current_atr, sign)

                        # Position sizing based on risk
                        risk_per_unit = abs(final_entry_price - sl_price)
                        if risk_per_unit > 0:
                            risk_amount = self.current_equity * (self.config.strategy.risk_percent / 100)
                            volume = risk_amount / risk_per_unit
                        else:
                            volume = 1.0

                        # Integer shares mode
                        if self.config.strategy.integer_shares:
                            volume = math.floor(volume)
                            if volume <= 0:
                                continue

                        # Initialize trailing stop state
                        self._ts_active = False
                        self._sign = sign
                        self._ts_trigger_price = self._calculate_ts_trigger(final_entry_price, current_atr, sign)

                        position = Trade(
                            side=direction,
                            entry_time=entry_time,
                            entry_price=final_entry_price,
                            entry_volume=float(volume),
                            initial_sl=sl_price,
                            initial_tp=tp_price,
                            ts_trigger_price=float(self._ts_trigger_price),
                        )

                        self._sl_price = sl_price
                        self._tp_price = tp_price
                        self._peak_price = entry_price_raw

                        # Log initial SL
                        position.sl_history.append(float(self._sl_price))

            if i % 100000 == 0 and i > 0:
                print(f"  Processed {i}/{n} bars...")

        # Close open position at end of data
        if position:
            sign = self._sign
            last_bar = bars[-1]
            duration = n - 1 - self._entry_index
            position.exit_time = last_bar[self.config.datetime_col]

            final_exit_price = last_bar['Close'] - sign * cost_per_side
            position.exit_price = final_exit_price
            position.exit_reason = "END_OF_DATA"
            position.gross_pnl = sign * (final_exit_price - position.entry_price) * position.entry_volume

            if self.config.commission_mode == "flat":
                total_commission = 2 * commission
            else:
                total_commission = 2 * commission * position.entry_volume

            position.net_pnl = position.gross_pnl - total_commission
            position.pnl_percent = sign * ((final_exit_price - position.entry_price) / position.entry_price) * 100
            position.duration_bars = duration
            self.trades.append(position)

        return self.trades

    def _exit_distance(self, exit_type: ExitType, value: float, price: float, atr_val: float) -> float:
        """Calculate distance for SL/TP/TS given the exit type."""
        if exit_type == ExitType.PERCENT:
            return price * (value / 100)
        elif exit_type == ExitType.ATR:
            return value * atr_val
        elif exit_type == ExitType.POINTS:
            return value
        return 0.0

    def _calculate_targets(self, entry_price: float, atr_val: float, sign: int = 1):
        cfg = self.config.strategy

        sl_dist = self._exit_distance(cfg.sl_type, cfg.sl_value, entry_price, atr_val)

        sl_price = entry_price - sign * sl_dist
        tp_price = None
        if cfg.tp_type != "none":
            tp_dist = self._exit_distance(cfg.tp_type, cfg.tp_value or 0.0, entry_price, atr_val)
            tp_price = entry_price + sign * tp_dist

        return sl_price, tp_price

    def _calculate_ts_trigger(self, entry_price: float, atr_val: float, sign: int = 1):
        cfg = self.config.strategy
        if cfg.ts_trigger_value <= 0:
            return entry_price

        trigger_dist = self._exit_distance(cfg.ts_trigger_type, cfg.ts_trigger_value, entry_price, atr_val)
        return entry_price + sign * trigger_dist

    def _calculate_trailing_sl(self, atr_val: float):
        cfg = self.config.strategy
        sign = self._sign

        ts_dist = self._exit_distance(cfg.trailing_stop_type, cfg.trailing_stop_value, self._peak_price, atr_val)
        return self._peak_price - sign * ts_dist

    def _check_exit(self, position: Trade, bar: dict, atr_val: float, duration: int):
        low = bar['Low']
        high = bar['High']
        open_price = bar['Open']
        cfg = self.config.strategy
        sign = self._sign

        # 1. Time stop check
        if cfg.time_stop_bars > 0 and duration >= cfg.time_stop_bars:
            return bar['Close'], "TIME"

        # 2. SL / TP check (direction-aware)
        if sign == 1:
            hit_sl = low <= self._sl_price
        else:
            hit_sl = high >= self._sl_price

        hit_tp = False
        if self._tp_price is not None:
            if sign == 1:
                hit_tp = high >= self._tp_price
            else:
                hit_tp = low <= self._tp_price

        # Determine fill prices (with optional gap-through logic)
        sl_fill = self._sl_price
        tp_fill = self._tp_price

        if self.config.gap_through_fill:
            if sign == 1:
                # Long: gap down through SL → fill at Low
                if hit_sl and open_price < self._sl_price:
                    sl_fill = low
                # Long: gap up through TP → fill at High
                if hit_tp and open_price > self._tp_price:
                    tp_fill = high
            else:
                # Short: gap up through SL → fill at High
                if hit_sl and open_price > self._sl_price:
                    sl_fill = high
                # Short: gap down through TP → fill at Low
                if hit_tp and open_price < self._tp_price:
                    tp_fill = low

        # Ambiguity resolution
        if hit_sl and hit_tp:
            mode = self.config.sl_tp_ambiguity
            if mode == AmbiguityMode.WORST_CASE or mode == AmbiguityMode.SL_FIRST:
                return sl_fill, "SL"
            elif mode == AmbiguityMode.BEST_CASE or mode == AmbiguityMode.TP_FIRST:
                return tp_fill, "TP"

        if hit_sl:
            return sl_fill, "SL"
        if hit_tp:
            return tp_fill, "TP"

        return None, None
