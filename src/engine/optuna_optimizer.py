"""
Optuna-based optimizer for candlestick pattern strategies with indicator filters.

Two-stage optimization:
  Stage A: Screen all TA-Lib candlestick patterns (no indicator filters)
  Stage B: Tune top-K patterns with 0-3 indicator filters

Uses TPE sampler with MedianPruner. Enforces constraints on drawdown and trade frequency.
Logs every trial to JSONL. Final evaluation on 30% holdout data.
"""

import json
import yaml
import argparse
import os
import copy
import numpy as np
import pandas as pd
from datetime import datetime
from typing import List, Dict, Any, Optional

import optuna
from optuna.pruners import MedianPruner
from optuna.samplers import TPESampler

from src.engine.models import (
    BacktestConfig, StrategyConfig, CostsConfig, IndicatorFilter,
    EntryMode, ExitType, TriggerRule
)
from src.engine.data_loader import DataLoader
from src.engine.features import FeatureGenerator, INDICATOR_REGISTRY, INDICATOR_CONDITIONS
from src.engine.signals import SignalGenerator
from src.engine.backtester import Backtester
from src.engine.metrics import MetricsCalculator

# Check TA-Lib availability
try:
    import talib
    HAS_TALIB = True
except ImportError:
    HAS_TALIB = False


def get_all_patterns() -> List[str]:
    """Get all available TA-Lib candlestick pattern function names."""
    if not HAS_TALIB:
        raise RuntimeError("TA-Lib is required for the Optuna optimizer. Install it first.")
    groups = talib.get_function_groups()
    return sorted(groups.get("Pattern Recognition", []))


def load_and_split(data_path: str, datetime_col: str, train_ratio: float):
    """Load CSV and split chronologically into train/eval DataFrames."""
    loader = DataLoader(data_path, datetime_col=datetime_col)
    df = loader.load()
    split_idx = int(len(df) * train_ratio)
    return df.iloc[:split_idx].copy().reset_index(drop=True), \
           df.iloc[split_idx:].copy().reset_index(drop=True)


def run_trial_backtest(config: BacktestConfig, df: pd.DataFrame):
    """Run a single backtest on a pre-loaded DataFrame. Returns (trades, summary)."""
    fg = FeatureGenerator(df)
    pattern_values = fg.compute_pattern(config.strategy.pattern_name)
    atr = fg.compute_atr(config.strategy.atr_length)

    long_signals, short_signals = SignalGenerator.generate_directional_signals(
        pattern_values, config.strategy.trigger_rule
    )

    # Apply indicator filters
    for filt in config.strategy.indicator_filters:
        output = fg.compute_indicator_flexible(filt.name, **filt.params)
        mask = FeatureGenerator.evaluate_condition(
            output, fg.close, filt.condition, filt.threshold
        )
        long_signals = long_signals & mask
        short_signals = short_signals & mask

    tester = Backtester(config)
    trades = tester.run(df, long_signals, atr, short_signals=short_signals)
    summary = MetricsCalculator.calculate(trades, initial_capital=config.initial_capital)

    return trades, summary


def check_constraints(summary, constraints: dict) -> bool:
    """Check if a trial's results satisfy all constraints."""
    if summary.num_trades == 0:
        return False
    if summary.trades_per_trading_day < constraints.get("min_trades_per_day", 0.5):
        return False
    if summary.max_drawdown_pct > constraints.get("max_drawdown_pct", 15.0):
        return False
    return True


def build_config(base_dict: dict, params: dict) -> BacktestConfig:
    """Build a BacktestConfig from base dict + trial params."""
    d = copy.deepcopy(base_dict)

    d["entry_mode"] = params.get("entry_mode", d.get("entry_mode", "next_open"))
    d["gap_through_fill"] = params.get("gap_through_fill", d.get("gap_through_fill", True))
    d["commission_mode"] = params.get("commission_mode", d.get("commission_mode", "flat"))

    strategy = d.setdefault("strategy", {})
    strategy["pattern_name"] = params["pattern_name"]
    strategy["trigger_rule"] = params.get("trigger_rule", "positive")
    strategy["sl_type"] = params.get("sl_type", "atr")
    strategy["sl_value"] = params["sl_value"]
    strategy["tp_type"] = params.get("tp_type", strategy.get("tp_type", "none"))
    if strategy["tp_type"] == "none":
        strategy["tp_value"] = None
    else:
        strategy["tp_value"] = params.get("tp_value", strategy.get("tp_value", 3.0))
    strategy["trailing_stop_type"] = params.get("trailing_stop_type", "atr")
    strategy["trailing_stop_value"] = params["trailing_stop_value"]
    strategy["ts_trigger_type"] = params.get("ts_trigger_type", "atr")
    strategy["ts_trigger_value"] = params["ts_trigger_value"]
    strategy["atr_length"] = params["atr_length"]
    strategy["risk_percent"] = params.get("risk_percent", 1.0)
    strategy["integer_shares"] = params.get("integer_shares", True)
    strategy["indicator_filters"] = params.get("indicator_filters", [])

    return BacktestConfig(**d)


def _sanitize_for_json(obj):
    """Replace inf/nan floats with None so json.dumps doesn't produce invalid JSON."""
    if isinstance(obj, dict):
        return {k: _sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_for_json(v) for v in obj]
    if isinstance(obj, float) and (obj != obj or obj == float('inf') or obj == float('-inf')):
        return None
    return obj

def log_trial(log_file, record: dict):
    """Append one JSONL record."""
    with open(log_file, "a") as f:
        f.write(json.dumps(_sanitize_for_json(record), default=str) + "\n")


# ---------------------------------------------------------------------------
# Stage A: Pattern screening (no indicators)
# ---------------------------------------------------------------------------

def objective_stage_a(trial, patterns: List[str], search_space: dict,
                      base_dict: dict, df_train: pd.DataFrame,
                      constraints: dict, log_file: str):
    """Optuna objective for Stage A: pattern + SL/TS params, no indicators."""
    pattern = trial.suggest_categorical("pattern_name", patterns)
    entry_mode = trial.suggest_categorical("entry_mode", search_space.get("entry_mode", ["close", "next_open"]))

    sl_range = search_space.get("sl_value", [0.5, 5.0])
    sl_value = trial.suggest_float("sl_value", sl_range[0], sl_range[1])

    ts_range = search_space.get("trailing_stop_value", [0.5, 3.0])
    trailing_stop_value = trial.suggest_float("trailing_stop_value", ts_range[0], ts_range[1])

    trig_range = search_space.get("ts_trigger_value", [0.5, 3.0])
    ts_trigger_value = trial.suggest_float("ts_trigger_value", trig_range[0], trig_range[1])

    atr_range = search_space.get("atr_length", [7, 21])
    atr_length = trial.suggest_int("atr_length", atr_range[0], atr_range[1])

    params = {
        "pattern_name": pattern,
        "entry_mode": entry_mode,
        "sl_value": sl_value,
        "trailing_stop_value": trailing_stop_value,
        "ts_trigger_value": ts_trigger_value,
        "atr_length": atr_length,
        "indicator_filters": [],
    }

    try:
        config = build_config(base_dict, params)
        _, summary = run_trial_backtest(config, df_train)
    except Exception as e:
        log_trial(log_file, {
            "stage": "A", "trial": trial.number, "params": params,
            "error": str(e), "constraint_pass": False
        })
        return float("inf")

    passes = check_constraints(summary, constraints)
    objective = -summary.net_profit if passes else float("inf")

    log_trial(log_file, {
        "stage": "A",
        "trial": trial.number,
        "params": params,
        "net_profit": summary.net_profit,
        "num_trades": summary.num_trades,
        "win_rate": summary.win_rate,
        "expectancy": summary.expectancy,
        "max_drawdown_pct": summary.max_drawdown_pct,
        "trades_per_day": summary.trades_per_trading_day,
        "long_trades": summary.long_trades,
        "short_trades": summary.short_trades,
        "constraint_pass": passes,
        "objective": objective,
    })

    return objective


def extract_top_patterns(study, top_k: int) -> List[str]:
    """Extract top-K distinct patterns from completed Stage A trials."""
    completed = [t for t in study.trials if t.state == optuna.trial.TrialState.COMPLETE]
    # Best objective per pattern
    pattern_best = {}
    for t in completed:
        p = t.params["pattern_name"]
        if t.value < float("inf"):
            if p not in pattern_best or t.value < pattern_best[p]:
                pattern_best[p] = t.value

    sorted_patterns = sorted(pattern_best, key=pattern_best.get)
    return sorted_patterns[:top_k]


# ---------------------------------------------------------------------------
# Stage B: Pattern + indicator filters
# ---------------------------------------------------------------------------

def suggest_indicator_filter(trial, slot: int, indicator_names: List[str]):
    """Suggest one indicator filter for a given slot.

    Parameter names include the indicator name to avoid Optuna's
    'dynamic value space' error (each categorical must have fixed choices).
    """
    name = trial.suggest_categorical(f"ind{slot}_name", indicator_names)
    meta = INDICATOR_REGISTRY[name]
    conditions = INDICATOR_CONDITIONS[name]

    # Suggest parameters — keyed by indicator name so ranges stay fixed per indicator
    params = {}
    for pkey, default_val in meta["params"].items():
        param_key = f"ind{slot}_{name}_{pkey}"
        if isinstance(default_val, float):
            params[pkey] = trial.suggest_float(param_key, default_val * 0.5, default_val * 2.0)
        else:
            params[pkey] = trial.suggest_int(param_key, max(2, default_val // 2), default_val * 2)

    condition = trial.suggest_categorical(f"ind{slot}_{name}_condition", conditions)

    # Threshold only for value-based conditions
    threshold = None
    needs_threshold = ["value_above", "value_below", "k_above", "k_below"]
    if condition in needs_threshold:
        threshold = trial.suggest_float(f"ind{slot}_{name}_threshold", 10.0, 90.0)

    return {"name": name, "params": params, "condition": condition, "threshold": threshold}


def objective_stage_b(trial, top_patterns: List[str], search_space: dict,
                      base_dict: dict, df_train: pd.DataFrame,
                      constraints: dict, log_file: str):
    """Optuna objective for Stage B: top patterns + 0-3 indicator filters."""
    pattern = trial.suggest_categorical("pattern_name", top_patterns)
    entry_mode = trial.suggest_categorical("entry_mode", search_space.get("entry_mode", ["close", "next_open"]))

    sl_range = search_space.get("sl_value", [0.5, 5.0])
    sl_value = trial.suggest_float("sl_value", sl_range[0], sl_range[1])

    ts_range = search_space.get("trailing_stop_value", [0.5, 3.0])
    trailing_stop_value = trial.suggest_float("trailing_stop_value", ts_range[0], ts_range[1])

    trig_range = search_space.get("ts_trigger_value", [0.5, 3.0])
    ts_trigger_value = trial.suggest_float("ts_trigger_value", trig_range[0], trig_range[1])

    atr_range = search_space.get("atr_length", [7, 21])
    atr_length = trial.suggest_int("atr_length", atr_range[0], atr_range[1])

    # 0-3 indicator filters
    n_filters = trial.suggest_int("n_filters", 0, 3)
    indicator_names = list(INDICATOR_REGISTRY.keys())
    indicator_filters = []
    for slot in range(n_filters):
        filt = suggest_indicator_filter(trial, slot, indicator_names)
        indicator_filters.append(filt)

    params = {
        "pattern_name": pattern,
        "entry_mode": entry_mode,
        "sl_value": sl_value,
        "trailing_stop_value": trailing_stop_value,
        "ts_trigger_value": ts_trigger_value,
        "atr_length": atr_length,
        "indicator_filters": indicator_filters,
    }

    try:
        config = build_config(base_dict, params)
        _, summary = run_trial_backtest(config, df_train)
    except Exception as e:
        log_trial(log_file, {
            "stage": "B", "trial": trial.number, "params": params,
            "error": str(e), "constraint_pass": False
        })
        return float("inf")

    passes = check_constraints(summary, constraints)
    objective = -summary.net_profit if passes else float("inf")

    log_trial(log_file, {
        "stage": "B",
        "trial": trial.number,
        "params": params,
        "net_profit": summary.net_profit,
        "num_trades": summary.num_trades,
        "win_rate": summary.win_rate,
        "expectancy": summary.expectancy,
        "max_drawdown_pct": summary.max_drawdown_pct,
        "trades_per_day": summary.trades_per_trading_day,
        "long_trades": summary.long_trades,
        "short_trades": summary.short_trades,
        "long_win_rate": summary.long_win_rate,
        "short_win_rate": summary.short_win_rate,
        "small_wins_win_rate": summary.small_wins_reclassified_win_rate,
        "constraint_pass": passes,
        "objective": objective,
    })

    return objective


# ---------------------------------------------------------------------------
# Main orchestration
# ---------------------------------------------------------------------------

def run_optimization(base_config_path: str, optuna_config_path: str):
    """Run the full two-stage Optuna optimization."""
    if not HAS_TALIB:
        raise RuntimeError("TA-Lib is required for the Optuna optimizer.")

    # Load configs
    with open(base_config_path, "r") as f:
        base_dict = yaml.safe_load(f)

    with open(optuna_config_path, "r") as f:
        opt_cfg = yaml.safe_load(f)

    train_split = opt_cfg.get("train_split", 0.7)
    n_trials_a = opt_cfg.get("n_trials_stage_a", 200)
    n_trials_b = opt_cfg.get("n_trials_stage_b", 100)
    top_k = opt_cfg.get("top_k_patterns", 10)
    constraints = opt_cfg.get("constraints", {})
    search_space = opt_cfg.get("search_space", {})

    # Setup output directory
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = os.path.join("results", f"opt_{timestamp}")
    os.makedirs(output_dir, exist_ok=True)
    log_file = os.path.join(output_dir, "trial_log.jsonl")

    # Load and split data
    data_path = base_dict.get("data_path", "data")
    datetime_col = base_dict.get("datetime_col", "Datetime")

    data_files = []
    if os.path.isdir(data_path):
        data_files = [os.path.join(data_path, f) for f in sorted(os.listdir(data_path)) if f.endswith(".csv")]
    else:
        data_files = [data_path]

    if not data_files:
        raise FileNotFoundError(f"No CSV files found at: {data_path}")

    # Use first file for optimization (multi-file averaging can be added later)
    print(f"Loading data: {data_files[0]}")
    df_train, df_eval = load_and_split(data_files[0], datetime_col, train_split)
    print(f"Train: {len(df_train)} bars, Eval: {len(df_eval)} bars")

    all_patterns = get_all_patterns()
    print(f"Available patterns: {len(all_patterns)}")

    # -----------------------------------------------------------------------
    # Stage A: Pattern screening
    # -----------------------------------------------------------------------
    print(f"\n{'='*60}")
    print(f"Stage A: Screening {len(all_patterns)} patterns ({n_trials_a} trials)")
    print(f"{'='*60}")

    optuna.logging.set_verbosity(optuna.logging.WARNING)

    study_a = optuna.create_study(
        direction="minimize",
        sampler=TPESampler(seed=42),
        pruner=MedianPruner(n_startup_trials=10),
        study_name="stage_a_pattern_screen",
    )

    study_a.optimize(
        lambda trial: objective_stage_a(
            trial, all_patterns, search_space, base_dict, df_train, constraints, log_file
        ),
        n_trials=n_trials_a,
        show_progress_bar=True,
    )

    top_patterns = extract_top_patterns(study_a, top_k)
    if not top_patterns:
        print("WARNING: No patterns passed constraints in Stage A. Using top patterns by raw score.")
        # Fallback: take patterns with lowest (best) objective even if inf
        completed = [t for t in study_a.trials if t.state == optuna.trial.TrialState.COMPLETE]
        pattern_scores = {}
        for t in completed:
            p = t.params["pattern_name"]
            if p not in pattern_scores or t.value < pattern_scores[p]:
                pattern_scores[p] = t.value
        top_patterns = sorted(pattern_scores, key=pattern_scores.get)[:top_k]

    print(f"\nTop {len(top_patterns)} patterns from Stage A: {top_patterns}")

    # -----------------------------------------------------------------------
    # Stage B: Pattern + indicator tuning
    # -----------------------------------------------------------------------
    print(f"\n{'='*60}")
    print(f"Stage B: Tuning {len(top_patterns)} patterns + indicators ({n_trials_b} trials)")
    print(f"{'='*60}")

    study_b = optuna.create_study(
        direction="minimize",
        sampler=TPESampler(seed=43),
        pruner=MedianPruner(n_startup_trials=10),
        study_name="stage_b_indicator_tune",
    )

    study_b.optimize(
        lambda trial: objective_stage_b(
            trial, top_patterns, search_space, base_dict, df_train, constraints, log_file
        ),
        n_trials=n_trials_b,
        show_progress_bar=True,
    )

    # -----------------------------------------------------------------------
    # Best config + final evaluation on holdout
    # -----------------------------------------------------------------------
    best_trial = study_b.best_trial
    print(f"\nBest trial: #{best_trial.number}, objective: {best_trial.value}")
    print(f"Best params: {best_trial.params}")

    # Reconstruct best config
    best_params = dict(best_trial.params)
    # Reconstruct indicator filters from flat params
    n_filters = best_params.get("n_filters", 0)
    indicator_filters = []
    for slot in range(n_filters):
        name = best_params.get(f"ind{slot}_name")
        if name is None:
            continue
        meta = INDICATOR_REGISTRY[name]
        params = {}
        for pkey in meta["params"]:
            val = best_params.get(f"ind{slot}_{name}_{pkey}")
            if val is not None:
                params[pkey] = val
        condition = best_params.get(f"ind{slot}_{name}_condition", "")
        threshold = best_params.get(f"ind{slot}_{name}_threshold")
        indicator_filters.append({
            "name": name, "params": params,
            "condition": condition, "threshold": threshold
        })

    best_config_params = {
        "pattern_name": best_params["pattern_name"],
        "entry_mode": best_params.get("entry_mode", "next_open"),
        "sl_value": best_params["sl_value"],
        "trailing_stop_value": best_params["trailing_stop_value"],
        "ts_trigger_value": best_params["ts_trigger_value"],
        "atr_length": best_params["atr_length"],
        "indicator_filters": indicator_filters,
    }

    best_config = build_config(base_dict, best_config_params)

    # Save best config
    best_config_path = os.path.join(output_dir, "best_config.yaml")
    with open(best_config_path, "w") as f:
        yaml.dump(best_config.model_dump(mode='json'), f, default_flow_style=False)
    print(f"Best config saved: {best_config_path}")

    # Final evaluation on holdout
    print(f"\n{'='*60}")
    print(f"Final evaluation on {len(df_eval)} bar holdout set")
    print(f"{'='*60}")

    trades_eval, summary_eval = run_trial_backtest(best_config, df_eval)

    eval_results = summary_eval.model_dump()
    eval_results["best_trial"] = best_trial.number
    eval_results["best_params"] = best_config_params

    eval_path = os.path.join(output_dir, "eval_results.csv")
    pd.DataFrame([eval_results]).to_csv(eval_path, index=False)
    print(f"Eval results saved: {eval_path}")

    # Also save eval trades
    if trades_eval:
        trades_df = pd.DataFrame([t.model_dump() for t in trades_eval])
        trades_path = os.path.join(output_dir, "eval_trades.csv")
        trades_df.to_csv(trades_path, index=False)

    # Print summary
    print(f"\n--- Final Evaluation Summary ---")
    print(f"  Net Profit:     {summary_eval.net_profit:.2f}")
    print(f"  Num Trades:     {summary_eval.num_trades}")
    print(f"  Win Rate:       {summary_eval.win_rate:.2%}")
    print(f"  Long/Short:     {summary_eval.long_trades}/{summary_eval.short_trades}")
    print(f"  Max DD:         {summary_eval.max_drawdown_pct:.2f}%")
    print(f"  Trades/Day:     {summary_eval.trades_per_trading_day:.2f}")
    print(f"  Expectancy:     {summary_eval.expectancy:.2f}")
    print(f"  Profit Factor:  {summary_eval.profit_factor:.2f}")

    return output_dir


def main():
    parser = argparse.ArgumentParser(description="Optuna Pattern Optimizer")
    parser.add_argument("--config", type=str, required=True, help="Path to base config YAML")
    parser.add_argument("--optuna-config", type=str, required=True, help="Path to Optuna config YAML")
    args = parser.parse_args()

    if not os.path.exists(args.config):
        print(f"Config file not found: {args.config}")
        return
    if not os.path.exists(args.optuna_config):
        print(f"Optuna config not found: {args.optuna_config}")
        return

    output_dir = run_optimization(args.config, args.optuna_config)
    print(f"\nDone. Results in: {output_dir}")


if __name__ == "__main__":
    main()
