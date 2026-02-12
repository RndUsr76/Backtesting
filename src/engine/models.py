from enum import Enum
from typing import List, Optional, Literal
from pydantic import BaseModel, Field
from datetime import datetime

class EntryMode(str, Enum):
    CLOSE = "close"
    NEXT_OPEN = "next_open"

class AmbiguityMode(str, Enum):
    WORST_CASE = "worst_case"
    BEST_CASE = "best_case"
    SL_FIRST = "sl_first"
    TP_FIRST = "tp_first"

class TriggerRule(str, Enum):
    POSITIVE = "positive"
    NEGATIVE = "negative"
    NONZERO = "nonzero"

class ExitType(str, Enum):
    PERCENT = "percent"
    ATR = "atr"

class StrategyConfig(BaseModel):
    pattern_name: str
    trigger_rule: TriggerRule
    sl_type: ExitType = ExitType.PERCENT
    sl_value: float
    tp_type: ExitType = ExitType.PERCENT
    tp_value: float
    trailing_stop_value: float = 0.0  # 0.0 = disabled
    trailing_stop_type: ExitType = ExitType.PERCENT
    ts_trigger_value: float = 0.0     # Trigger level for trailing stop
    ts_trigger_type: ExitType = ExitType.PERCENT
    risk_percent: float = 1.0        # Risk per trade as % of equity
    time_stop_bars: int = 0  # 0 = disabled
    atr_length: int = 14

class CostsConfig(BaseModel):
    commission_per_side: float = 0.0
    spread: float = 0.0
    slippage: float = 0.0

class BacktestConfig(BaseModel):
    data_path: str
    datetime_col: str = "Datetime"
    price_cols: List[str] = ["Open", "High", "Low", "Close", "Volume"]
    entry_mode: EntryMode = EntryMode.NEXT_OPEN
    sl_tp_ambiguity: AmbiguityMode = AmbiguityMode.WORST_CASE
    costs: CostsConfig = CostsConfig()
    strategy: StrategyConfig
    initial_capital: float = 100000.0

class Bar(BaseModel):
    datetime: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float

class Trade(BaseModel):
    side: Literal["long", "short"] = "long"
    entry_time: datetime
    entry_price: float
    entry_volume: float = 0.0
    exit_time: Optional[datetime] = None
    exit_price: Optional[float] = None
    exit_reason: Optional[str] = None
    gross_pnl: float = 0.0
    net_pnl: float = 0.0
    pnl_percent: float = 0.0
    duration_bars: int = 0
    initial_sl: Optional[float] = None
    initial_tp: Optional[float] = None
    sl_history: List[float] = Field(default_factory=list)

class BacktestSummary(BaseModel):
    num_trades: int
    win_rate: float
    avg_win: float
    avg_loss: float
    expectancy: float
    profit_factor: float
    max_drawdown: float
    avg_duration: float
