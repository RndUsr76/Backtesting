# Antigravity - Backtesting Research System

A bar-by-bar backtesting framework for evaluating candlestick-pattern-based trading strategies on historical OHLCV data. Built with a Python/Flask backend and a vanilla JavaScript single-page application frontend with Plotly.js charts.

The system supports both long and short trades, risk-based position sizing, configurable stop-loss/take-profit (percent, ATR, absolute points, or disabled TP), trailing stops with trigger activation, transaction cost modeling, and parameter optimization via Optuna TPE.

---

## Table of Contents

1. [Quick Start](#quick-start)
2. [Project Structure](#project-structure)
3. [Architecture Overview](#architecture-overview)
4. [Data Pipeline](#data-pipeline)
5. [Core Engine](#core-engine)
6. [Configuration Reference](#configuration-reference)
7. [GUI & API](#gui--api)
8. [Running Modes](#running-modes)
9. [Tests](#tests)
10. [Known Limitations & Tech Debt](#known-limitations--tech-debt)
11. [Development Notes](#development-notes)

---

## Quick Start

### Prerequisites

- Python 3.10+
- pip packages: `flask`, `flask-cors`, `pandas`, `numpy`, `pydantic`, `pyyaml`, `optuna`
- Optional: `TA-Lib` (Python bindings) for real candlestick pattern detection. Without it, a dummy fallback is used. **Required** for the Optuna optimizer.

### Install dependencies

```bash
pip install flask flask-cors pandas numpy pydantic pyyaml optuna
```

To install TA-Lib (optional but recommended):
- Windows: download the `.whl` from [unofficial binaries](https://github.com/cgohlke/talib-build) and `pip install <file>.whl`
- Linux/macOS: install the C library first (`brew install ta-lib` or build from source), then `pip install TA-Lib`

### Run the GUI

```bash
python gui_app.py
```

Open `http://localhost:5000` in a browser.

### Run from CLI

```bash
python src/engine/launcher.py --config config/default_config.yaml
```

---

## Project Structure

```
Backtesting/
├── gui_app.py                    # Flask web server (API + static file serving)
├── config/
│   ├── default_config.yaml       # Active backtest configuration
│   ├── optuna_config.yaml        # Optuna optimizer settings (search space, constraints)
│   └── gui_state.json            # GUI state (last selected file, auto-generated)
├── data/                         # CSV data files (uploaded via GUI or placed manually)
├── results/                      # Output folders (auto-generated per run)
│   ├── run_YYYYMMDD_HHMMSS/      # Backtest results
│   │   ├── trades_<filename>.csv # Trade log
│   │   ├── batch_summary.csv     # Aggregated metrics
│   │   └── config.yaml           # Config snapshot
│   ├── opt_YYYYMMDD_HHMMSS/      # Optimization results
├── src/engine/
│   ├── launcher.py               # CLI entry point + run_backtest() orchestrator
│   ├── models.py                 # Pydantic data models (config, trade, summary)
│   ├── data_loader.py            # CSV loading, validation, column normalization
│   ├── features.py               # TA-Lib pattern/indicator/ATR computation
│   ├── signals.py                # Pattern values -> boolean entry signals (long + short)
│   ├── backtester.py             # Core bar-by-bar backtesting loop (long + short)
│   ├── metrics.py                # Post-trade performance metrics (per-side stats)
│   └── optuna_optimizer.py       # Optuna TPE two-stage pattern optimizer
├── static/
│   ├── index.html                # SPA HTML shell
│   ├── app.js                    # All frontend logic (navigation, API calls, charts)
│   └── style.css                 # Dark theme styling
└── tests/
    ├── unit/                     # Unit tests (signals, features, metrics, data_loader, short trades)
    └── integration/              # Integration tests (engine cases, exits, costs)
```

---

## Architecture Overview

The system follows a linear pipeline:

```
CSV File
  │
  ▼
DataLoader          Load CSV, validate columns, parse datetimes, sort
  │
  ▼
FeatureGenerator    Compute TA-Lib candlestick patterns + ATR + indicators
  │
  ▼
SignalGenerator     Convert pattern values to directional entry signals
  │                 (long: value > 0, short: value < 0)
  ▼
Indicator Filters   AND entry signals with supporting indicator conditions
  │                 (e.g. RSI < 70, close > SMA(50), MACD histogram > 0)
  ▼
Backtester          Bar-by-bar loop: manage entries, exits, trailing stops
  │
  ▼
MetricsCalculator   Compute win rate, expectancy, profit factor, drawdown
  │
  ▼
CSV Output          Trade log + summary saved to timestamped results folder
```

This pipeline is orchestrated by `run_backtest()` in `launcher.py`, called both from CLI and GUI.

---

## Data Pipeline

### Input Format

CSV files with these columns (case-insensitive, auto-normalized):

| Column   | Description                        |
|----------|------------------------------------|
| Datetime | Timestamp (parseable by pandas)    |
| Open     | Opening price                      |
| High     | Highest price in bar               |
| Low      | Lowest price in bar                |
| Close    | Closing price                      |
| Volume   | Trade volume                       |

### DataLoader (`data_loader.py`)

- Reads CSV into a Pandas DataFrame
- Normalizes column names case-insensitively (e.g. `close` -> `Close`)
- Parses datetime with optional format string
- Validates: no missing columns, no duplicate timestamps, no non-numeric price values
- Sorts by datetime ascending

### FeatureGenerator (`features.py`)

- Wraps TA-Lib for candlestick pattern detection and indicator computation
- Has a **fallback mode** if TA-Lib is not installed:
  - `compute_pattern()` returns a simple "2 consecutive bullish bars" heuristic (signal = 100)
  - `compute_atr()` returns a constant 1.0 for all bars
  - `compute_indicator()` returns NaN
- The fallback is functional but not useful for real analysis

#### Indicator Registry

`INDICATOR_REGISTRY` defines all available technical indicators with their input types and default parameters:

| Indicator | Input | Default Params | Conditions |
|-----------|-------|----------------|------------|
| SMA, EMA, WMA, DEMA, TEMA, KAMA, TRIMA | close | `timeperiod: 14` | `close_above`, `close_below` |
| RSI | close | `timeperiod: 14` | `value_above`, `value_below` |
| MACD | close | `fastperiod: 12, slowperiod: 26, signalperiod: 9` | `histogram_positive/negative`, `macd_above/below_signal` |
| STOCH | hlc | `fastk_period: 5, slowk_period: 3, slowd_period: 3` | `k_above/below`, `k_crosses_above/below_d` |
| ADX | hlc | `timeperiod: 14` | `value_above`, `value_below` |
| BBANDS | close | `timeperiod: 20, nbdevup: 2.0, nbdevdn: 2.0` | `close_below_lower`, `close_above_upper`, `close_above/below_middle` |
| CCI | hlc | `timeperiod: 20` | `value_above`, `value_below` |
| WILLR | hlc | `timeperiod: 14` | `value_above`, `value_below` |

- `compute_indicator_flexible(name, **params)` routes to the correct TA-Lib function with proper inputs (close-only vs HLC), returns a dict of named output arrays (single value or multi-output like MACD/STOCH/BBANDS)
- `evaluate_condition(output, close, condition, threshold)` evaluates an indicator condition and returns a boolean numpy array

### SignalGenerator (`signals.py`)

Converts raw pattern values (e.g. TA-Lib returns 100/-100/0) into directional entry signals.

`generate_directional_signals()` returns two boolean arrays `(long_signals, short_signals)`:

| Rule       | Long signal | Short signal |
|------------|-------------|--------------|
| `positive` | value > 0   | value < 0    |
| `negative` | value < 0   | value > 0    |
| `nonzero`  | value > 0   | value < 0    |

The legacy `generate_signals()` method (single boolean array) is preserved for backward compatibility.

---

## Core Engine

### Backtester (`backtester.py`)

The core loop iterates through all bars sequentially. It manages one position at a time (no pyramiding). Both long and short trades are supported.

#### Direction-Aware Design

All direction-dependent calculations use a `sign` variable (`+1` for long, `−1` for short) to unify the math:

```
SL price    = entry - sign * D_stop
TP price    = entry + sign * D_tp
SL hit      = sign * (bar_extreme - sl_price) <= 0
Peak track  = max(peak, High) for long, min(peak, Low) for short
P&L         = sign * (exit - entry) * volume
```

#### Entry Logic

1. Both `long_signals` and `short_signals` are checked on bar `i`
   - If both are true on the same bar → skip (tie-break = no trade)
   - Otherwise, enter in the signaled direction
2. Depending on `entry_mode`:
   - `close`: enter at bar `i` Close price
   - `next_open`: enter at bar `i+1` Open price (more realistic)
3. Entry cost applied: `entry_price = raw_price + sign * (spread/2 + slippage)`
   - Long: price goes up (worse buy). Short: price goes down (worse sell).
4. SL level is always calculated from entry price. TP level is calculated only when `tp_type != none`.
5. Position size calculated via risk-based sizing:
   ```
   risk_per_unit = abs(entry_price - sl_price)
   risk_amount = equity * (risk_percent / 100)
   volume = risk_amount / risk_per_unit
   ```
   With `integer_shares=True`: `volume = floor(volume)`, skip trade if `volume <= 0`.
6. Trailing stop trigger price computed

#### Exit Logic (checked every bar while in position)

Checked in this order:

1. **Time stop**: if `duration >= time_stop_bars`, exit at Close
2. **SL/TP check** (direction-aware):
   - SL is always checked.
   - TP is checked only when TP is enabled (`tp_type` is `percent`, `atr`, or `points`).
   - Long with TP enabled: `high >= tp_price` (TP)
   - Short with TP enabled: `low <= tp_price` (TP)
3. **Gap-through fill** (when `gap_through_fill=True`):
   - Long SL: if Open < sl_price → fill at Low (worst case instead of exact SL)
   - Short SL: if Open > sl_price → fill at High (worst case)
4. **Ambiguity resolution** (when both SL and TP hit on same bar):
   - `worst_case` / `sl_first`: exit at SL (conservative)
   - `best_case` / `tp_first`: exit at TP (optimistic)
5. **End of data**: if position still open at last bar, exit at Close

Exit cost applied: `exit_price = raw_price - sign * (spread/2 + slippage)`

#### Trailing Stop Logic

The trailing stop is evaluated **after** the exit check (so changes apply on the next bar, not the current one):

1. **Peak tracking**: Long: `peak = max(peak, High)`. Short: `peak = min(peak, Low)`.
2. **Trigger activation**: trailing stop activates when `sign * (peak - trigger_price) >= 0`
   - Trigger price = entry + sign * `ts_trigger_value` (in ATR, percent, or points)
3. **SL ratcheting**: once active, `new_sl = peak - sign * trailing_stop_distance`
   - Only tightens: `if sign * (new_sl - current_sl) > 0: current_sl = new_sl`
4. When price hits the ratcheted SL, it exits with reason `"SL"` (not a separate "TS" reason)

#### Cost Model

```
Entry cost per side:  spread/2 + slippage
Exit cost per side:   spread/2 + slippage

Commission (per_unit mode): commission_per_side * volume * 2  (both sides)
Commission (flat mode):     commission_per_side * 2           (fixed per trade)

gross_pnl = sign * (exit_price - entry_price) * volume
net_pnl   = gross_pnl - total_commission
```

#### Debug Data

Each trade stores:
- `sl_history`: list of SL price at each bar (used to draw the trailing SL line in the chart)
- `bar_log`: list of dicts with OHLC + current SL per bar (shown in Position Details table)
- `ts_trigger_price`: the price level at which trailing stop activates

### MetricsCalculator (`metrics.py`)

Computes from a list of completed trades. Accepts optional `initial_capital` parameter for percentage-based drawdown.

| Metric          | Description                                                |
|-----------------|------------------------------------------------------------|
| `num_trades`    | Total number of closed trades                              |
| `win_rate`      | Fraction of trades with net_pnl > 0                        |
| `avg_win`       | Mean P&L of winning trades                                 |
| `avg_loss`      | Mean P&L of losing trades                                  |
| `expectancy`    | Mean P&L across all trades                                 |
| `profit_factor` | gross_profit / gross_loss                                  |
| `max_drawdown`  | Maximum peak-to-trough decline in cumulative P&L (absolute)|
| `avg_duration`  | Mean trade duration in bars                                |
| `net_profit`    | Sum of all trade net_pnl values                            |
| `long_trades`   | Number of long trades                                      |
| `short_trades`  | Number of short trades                                     |
| `long_win_rate` | Win rate for long trades only                              |
| `short_win_rate`| Win rate for short trades only                             |
| `max_drawdown_pct` | Max drawdown as % of peak equity                       |
| `trades_per_trading_day` | Total trades / business days in data range        |
| `small_wins_reclassified_win_rate` | Win rate where trades < 0.1% return are counted as losses |

---

## Configuration Reference

All config lives in `config/default_config.yaml`. The GUI reads/writes this file via the API.

### Top-level

| Key               | Type   | Default      | Description                                           |
|--------------------|--------|--------------|-------------------------------------------------------|
| `data_path`        | string | `"data"`     | Path to CSV file or directory of CSVs                 |
| `datetime_col`     | string | `"Datetime"` | Name of the datetime column in the CSV                |
| `entry_mode`       | enum   | `next_open`  | `close` or `next_open`                                |
| `sl_tp_ambiguity`  | enum   | `worst_case` | `worst_case`, `best_case`, `sl_first`, `tp_first`     |
| `initial_capital`  | float  | `100000.0`   | Starting equity for position sizing                   |
| `gap_through_fill` | bool   | `false`      | Fill at worst-case price when open gaps past stop      |
| `commission_mode`  | enum   | `per_unit`   | `per_unit` (comm * volume * 2) or `flat` (comm * 2)   |

### `strategy`

| Key                    | Type   | Default        | Description                                         |
|------------------------|--------|----------------|-----------------------------------------------------|
| `pattern_name`         | string | `CDLMORNINGSTAR` | TA-Lib function name for pattern detection          |
| `trigger_rule`         | enum   | `positive`     | When to enter: `positive`, `negative`, `nonzero`      |
| `sl_type`              | enum   | `atr`          | SL calculation: `percent`, `atr`, or `points`         |
| `sl_value`             | float  | `1.5`          | SL distance (ATR multiplier or percentage)            |
| `tp_type`              | enum   | `none`         | TP mode: `percent`, `atr`, `points`, or `none` (disabled) |
| `tp_value`             | float/null | `null`     | TP distance when TP is enabled; `null` when `tp_type: none` |
| `trailing_stop_value`  | float  | `1.0`          | TS distance from peak (0.0 = disabled)                |
| `trailing_stop_type`   | enum   | `atr`          | TS calculation: `percent`, `atr`, or `points`         |
| `ts_trigger_value`     | float  | `1.0`          | Distance from entry to activate TS                    |
| `ts_trigger_type`      | enum   | `atr`          | TS trigger calculation: `percent`, `atr`, or `points` |
| `integer_shares`       | bool   | `false`        | Round position size down to whole shares               |
| `risk_percent`         | float  | `1.0`          | Risk per trade as % of equity                         |
| `time_stop_bars`       | int    | `0`            | Max bars in trade (0 = disabled)                      |
| `atr_length`           | int    | `14`           | ATR indicator period                                  |
| `indicator_filters`    | list   | `[]`           | Supporting indicator filters (see below)              |

#### `indicator_filters` (list of objects)

Each filter is ANDed with the entry signal. All must be true for a signal to pass.

| Key         | Type           | Description                                         |
|-------------|----------------|-----------------------------------------------------|
| `name`      | string         | Indicator name (e.g. `"RSI"`, `"SMA"`, `"MACD"`)    |
| `params`    | dict           | Parameters (e.g. `{"timeperiod": 14}`)               |
| `condition` | string         | Condition to evaluate (e.g. `"value_below"`)         |
| `threshold` | float or null  | Threshold for value-based conditions                 |

Example:
```yaml
indicator_filters:
  - name: RSI
    params: {timeperiod: 14}
    condition: value_below
    threshold: 70
  - name: SMA
    params: {timeperiod: 50}
    condition: close_above
    threshold: null
```

### `costs`

| Key                  | Type  | Default | Description                           |
|----------------------|-------|---------|---------------------------------------|
| `commission_per_side`| float | `0.01`  | Commission per unit per side (entry/exit) |
| `spread`             | float | `0.02`  | Bid-ask spread (split equally entry/exit) |
| `slippage`           | float | `0.01`  | Estimated slippage per side           |

### Optuna Config (`config/optuna_config.yaml`)

| Key                          | Type   | Default | Description                                  |
|------------------------------|--------|---------|----------------------------------------------|
| `train_split`                | float  | `0.7`   | Fraction of data for training (chronological)|
| `n_trials_stage_a`           | int    | `200`   | Number of Optuna trials for pattern screening|
| `n_trials_stage_b`           | int    | `100`   | Number of trials for pattern + indicator tuning |
| `top_k_patterns`             | int    | `10`    | Number of top patterns to advance to Stage B |
| `constraints.min_trades_per_day` | float | `0.5` | Minimum trades per business day              |
| `constraints.max_drawdown_pct`   | float | `15.0`| Maximum allowed drawdown %                   |
| `search_space`               | dict   |         | Parameter ranges for Optuna suggestions      |

---

## GUI & API

### Frontend (`static/`)

Single-page application with five sections:

| Section           | Purpose                                                   |
|-------------------|-----------------------------------------------------------|
| **Backtest**      | Run backtest or Optuna optimization, view equity curve and metrics |
| **Data Management** | Upload CSV files, select active file, view file analysis  |
| **Configuration** | Edit strategy config: entry signal, indicator filters, risk, SL/TP, trailing stop, costs |
| **Optuna Config** | Configure trial counts, constraints, and Optuna search space |
| **Backtest Log**  | View all trades, click any trade to open detail modal      |

The trade detail modal shows:
- Candlestick chart (Plotly.js) with entry/exit markers, initial SL/TP lines, trailing SL line
- Entry/exit/result summary cards
- Position Details table: bar-by-bar debug data (OHLC, entry, TP, initial SL, TS trigger, current SL)

After an Optuna run, the dashboard also shows:
- Best configuration summary with actions (`Apply Best Config`, `Apply & Run Backtest`, `View Details`)
- Trial log table where each row is clickable
- Trial-details modal with the trial's settings/hyperparameters and `Apply settings and Backtest`

### API Endpoints

All endpoints are prefixed with `/api`.

| Method | Endpoint                          | Description                                      |
|--------|-----------------------------------|--------------------------------------------------|
| GET    | `/config`                         | Get current YAML config as JSON                   |
| POST   | `/config`                         | Save JSON config to YAML file                     |
| GET    | `/optuna_config`                  | Get current Optuna config as JSON                 |
| POST   | `/optuna_config`                  | Save Optuna config to YAML                         |
| GET    | `/enums`                          | Get enum values (entry_mode, exit_type, etc.)     |
| GET    | `/patterns`                       | List all available TA-Lib candlestick patterns    |
| GET    | `/indicators`                     | Get indicator registry (params + conditions)      |
| GET    | `/data/files`                     | List available CSV files + last selected file     |
| POST   | `/data/upload`                    | Upload a CSV file (multipart form)                |
| GET    | `/data/analyze/<filename>`        | Validate and analyze a CSV file                   |
| GET    | `/data/range`                     | Get OHLCV bars for a time range (for trade chart) |
| POST   | `/run/<task>`                     | Run `backtest` or `optuna_optimize`               |
| GET    | `/optuna_results`                 | Get latest (or selected) Optuna result payload    |
| POST   | `/apply_config`                   | Apply `best_config.yaml` from an Optuna run       |
| GET    | `/results/latest/trades`          | Get trades from the latest backtest run           |
| GET    | `/results/<folder>/<filename>`    | Download a specific result file                   |

#### `/data/range` query parameters

| Param      | Description                                    |
|------------|------------------------------------------------|
| `filename` | CSV filename in `data/` directory              |
| `start`    | Start datetime (ISO format)                    |
| `end`      | End datetime (ISO format, optional)            |
| `padding`  | Number of extra bars before/after (default 50) |

#### `/run/<task>` response

```json
{
  "status": "success",
  "stdout": "...",
  "stderr": "...",
  "latest_results": {
    "dir": "run_20260214_020017",
    "files": ["trades_filename.csv", "batch_summary.csv", "config.yaml"]
  }
}
```

The GUI runs each task as a subprocess (`python src/engine/launcher.py ...`), so any print output appears in `stdout`.

---

## Running Modes

### Single Backtest

Runs the pipeline once with the current config. If `data_path` points to a directory, it runs on all CSVs and produces batch aggregates.

```bash
python src/engine/launcher.py --config config/default_config.yaml
```

Output: `results/run_YYYYMMDD_HHMMSS/`

### Optuna Optimization

Two-stage Bayesian optimization using Optuna's TPE sampler:

1. **Stage A** (pattern screening): tests all TA-Lib candlestick patterns with SL/TS parameter tuning. Selects top-K patterns by net profit.
2. **Stage B** (pattern + indicators): tunes the top-K patterns with 0–3 indicator filters per trial.

Data is split chronologically (default 70/30). Constraints enforce minimum trades/day and maximum drawdown %. Every trial is logged to JSONL. Final evaluation runs on the holdout set.

```bash
python src/engine/optuna_optimizer.py --config config/default_config.yaml --optuna-config config/optuna_config.yaml
```

Output: `results/opt_YYYYMMDD_HHMMSS/` containing `trial_log.jsonl`, `best_config.yaml`, and eval results.

---

## Tests

Tests use pytest and are located in `tests/unit/` and `tests/integration/`.

```bash
pytest tests/ -v
```

### Unit Tests

| File                  | Tests                                              |
|-----------------------|----------------------------------------------------|
| `test_signals.py`     | SignalGenerator: positive, negative, nonzero rules  |
| `test_features.py`    | FeatureGenerator: ATR computation, pattern detection|
| `test_metrics.py`     | MetricsCalculator: basic metrics, empty trades      |
| `test_data_loader.py` | DataLoader: valid CSV, missing columns, bad datetime|
| `test_backtester_short.py` | Short trades, gap-through fill, integer shares, POINTS exit, flat commission |
| `test_metrics_extended.py` | Per-side stats, small wins rule, trades/day, drawdown %, net profit |

### Integration Tests

| File                    | Tests                                                   |
|-------------------------|---------------------------------------------------------|
| `test_engine_cases.py`  | Entry modes (close/next_open), SL/TP hit, ambiguity     |
| `test_exits.py`         | Time stop, trailing stop behavior                        |
| `test_costs.py`         | Cost application, costs turning profit into loss         |

### Known Test Issues

Some tests were written before risk-based position sizing was added and assume `volume=1`. Tests that check exact P&L values (e.g. `gross_pnl == 7.0`) will fail because volume is now calculated dynamically. The trailing stop test expects exit reason `"TS"` but the engine uses `"SL"` for all stop-loss exits including trailing stops.

---

## Known Limitations & Tech Debt

- **No pyramiding**: only one position at a time (long or short). No portfolio-level management.
- **In-memory data**: entire CSV is loaded into a Pandas DataFrame. No streaming for very large files.
- **Single position**: only one trade can be open at a time (no portfolio-level tracking).
- **No package `__init__.py` files**: the `src/engine/` directory has no `__init__.py`. Imports work via `PYTHONPATH` manipulation (`gui_app.py` sets this for subprocesses).
- **Subprocess execution**: the GUI runs backtests as subprocesses (`subprocess.run`), which means the server blocks during execution. Long optimizations will cause the HTTP request to hang.
- **No authentication**: the Flask server runs in debug mode on localhost only. Not suitable for production deployment.
- **TA-Lib dependency**: without TA-Lib, pattern detection falls back to a trivial heuristic. This is acceptable for testing but not for real strategy evaluation.
- **Optimization objective**: Optuna currently optimizes net profit with constraint pruning; there is no multi-objective optimization.
- **CSV persistence for complex types**: `sl_history` and `bar_log` (Python lists/dicts) are stored in CSV cells as string representations. The GUI backend parses them back with `json.loads` + `ast.literal_eval` fallback. This is fragile.

---

## Development Notes

### Adding a New TA-Lib Pattern

1. Find the pattern name in [TA-Lib docs](https://ta-lib.github.io/ta-lib-python/func_groups/pattern_recognition.html) (e.g. `CDLENGULFING`)
2. Set `strategy.pattern_name` in `config/default_config.yaml`
3. Adjust `trigger_rule` if needed (most bullish patterns use `positive`)

### Adding a New Supporting Indicator

1. Add the indicator to `INDICATOR_REGISTRY` in `features.py` with its `input` type (`"close"` or `"hlc"`), default `params`, and `talib_func` name
2. Add valid conditions for it in `INDICATOR_CONDITIONS` in the same file
3. If the indicator has multi-output (like MACD returns 3 arrays), handle the output mapping in `compute_indicator_flexible()`
4. If a new condition type is needed, add evaluation logic in `evaluate_condition()`
5. The GUI will automatically pick up the new indicator via the `/api/indicators` endpoint

### Adding a New Exit Type

1. Add the exit type to `ExitType` enum in `models.py`
2. Add a branch in `_exit_distance(exit_type, value, entry_price, atr)` in `backtester.py` — this single helper is used for SL, TP, trailing stop, and trigger calculations

### Adding New Metrics

1. Add fields to `BacktestSummary` in `models.py`
2. Compute them in `MetricsCalculator.calculate()` in `metrics.py`

### Modifying the GUI

- HTML structure: `static/index.html`
- All JS logic (API calls, chart rendering, navigation): `static/app.js`
- Styling: `static/style.css` (CSS custom properties for theming)
- Charts use Plotly.js (loaded from CDN)
- No build step, no bundler. Edit files and refresh the browser (Flask debug mode auto-reloads Python changes).

### Data Models (Pydantic)

All data contracts are in `src/engine/models.py`:

- `BacktestConfig` (composed of `StrategyConfig` + `CostsConfig`): validated config
- `IndicatorFilter`: defines a supporting indicator with params and condition
- `Trade`: represents a single completed trade with all fields
- `BacktestSummary`: aggregated performance metrics
- `Bar`: single OHLCV bar (used by DataLoader)
- Enums: `EntryMode`, `AmbiguityMode`, `TriggerRule`, `ExitType`
