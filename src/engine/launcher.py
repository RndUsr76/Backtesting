import yaml
import argparse
import os
import pandas as pd
from datetime import datetime
import numpy as np
from src.engine.models import BacktestConfig
from src.engine.data_loader import DataLoader
from src.engine.features import FeatureGenerator
from src.engine.signals import SignalGenerator
from src.engine.backtester import Backtester
from src.engine.metrics import MetricsCalculator

def run_backtest(config: BacktestConfig, data_path: str) -> tuple:
    # 1. Load Data
    loader = DataLoader(data_path)
    df = loader.load()

    # 2. Generate Features
    fg = FeatureGenerator(df)
    pattern_values = fg.compute_pattern(config.strategy.pattern_name)
    atr = fg.compute_atr(config.strategy.atr_length)

    # 3. Generate Signals (directional: long + short)
    long_signals, short_signals = SignalGenerator.generate_directional_signals(
        pattern_values, config.strategy.trigger_rule
    )
    print(f"  Signal generation: {np.sum(long_signals)} long, {np.sum(short_signals)} short alerts found.")

    # 3b. Apply indicator filters (AND with both signal arrays)
    for filt in config.strategy.indicator_filters:
        indicator_output = fg.compute_indicator_flexible(filt.name, **filt.params)
        condition_mask = FeatureGenerator.evaluate_condition(
            indicator_output, fg.close, filt.condition, filt.threshold
        )
        long_signals = long_signals & condition_mask
        short_signals = short_signals & condition_mask
        print(f"  After {filt.name} filter ({filt.condition}): {np.sum(long_signals)} long, {np.sum(short_signals)} short signals remain.")

    # 4. Run Backtest
    tester = Backtester(config)
    trades = tester.run(df, long_signals, atr, short_signals=short_signals)

    # 5. Compute Metrics
    summary = MetricsCalculator.calculate(trades)
    
    return trades, summary

def main():
    parser = argparse.ArgumentParser(description="Bar-based Backtesting System")
    parser.add_argument("--config", type=str, required=True, help="Path to YAML config file")
    args = parser.parse_args()

    if not os.path.exists(args.config):
        print(f"Config file not found: {args.config}")
        return

    with open(args.config, 'r') as f:
        config_dict = yaml.safe_load(f)
    
    base_config = BacktestConfig(**config_dict)
    
    # Batch handling
    data_path = base_config.data_path
    data_files = []
    if os.path.isdir(data_path):
        data_files = [os.path.join(data_path, f) for f in os.listdir(data_path) if f.endswith('.csv')]
    else:
        data_files = [data_path]

    if not data_files:
        print(f"No CSV files found at: {data_path}")
        return

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = os.path.join("results", f"run_{timestamp}")
    os.makedirs(output_dir, exist_ok=True)
    
    batch_summary = []

    for file in data_files:
        print(f"Running backtest on: {file}")
        try:
            trades, summary = run_backtest(base_config, file)
            
            # Save individual trade log
            if trades:
                filename = os.path.basename(file).replace('.csv', '')
                trade_log = pd.DataFrame([t.model_dump() for t in trades])
                trade_log.to_csv(os.path.join(output_dir, f"trades_{filename}.csv"), index=False)
            
            summary_dict = summary.model_dump()
            summary_dict['file'] = os.path.basename(file)
            batch_summary.append(summary_dict)
            
        except Exception as e:
            print(f"Error processing {file}: {e}")

    # Save Batch Results
    if batch_summary:
        batch_df = pd.DataFrame(batch_summary)
        batch_path = os.path.join(output_dir, "batch_summary.csv")
        batch_df.to_csv(batch_path, index=False)
        print(f"\nBatch summary saved to: {batch_path}")
        
        # Print aggregate metrics
        print("\n--- Batch Aggregates ---")
        print(batch_df.drop(columns=['file']).mean())

    # Save Config Snapshot
    config_path = os.path.join(output_dir, "config.yaml")
    with open(config_path, 'w') as f:
        yaml.dump(base_config.model_dump(), f)
    print(f"\nConfig snapshot saved to: {config_path}")

if __name__ == "__main__":
    main()
