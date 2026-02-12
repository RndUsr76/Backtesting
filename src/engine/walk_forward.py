import yaml
import argparse
import os
import pandas as pd
from datetime import datetime
from src.engine.models import BacktestConfig
from src.engine.launcher import run_backtest

def main():
    parser = argparse.ArgumentParser(description="Walk-Forward Evaluation")
    parser.add_argument("--config", type=str, required=True, help="Path to base config")
    parser.add_argument("--params", type=str, required=True, help="Path to optimized params (from Grid Search top result)")
    parser.add_argument("--split", type=float, default=0.7, help="Train/Test split ratio (0.7 = 70% train)")
    args = parser.parse_args()

    with open(args.config, 'r') as f:
        base_dict = yaml.safe_load(f)
    
    # In a real system, we'd run optimization here. 
    # For now, let's assume we use the provided config (or top params) and just evaluate OOS.
    
    config = BacktestConfig(**base_dict)
    
    # Load all data
    # ... handle multiple files separately ...
    # For MVP slice, let's just do it on one file or all files combined?
    # Logic: for each file, split it.
    
    data_path = config.data_path
    data_files = []
    if os.path.isdir(data_path):
        data_files = [os.path.join(data_path, f) for f in os.listdir(data_path) if f.endswith('.csv')]
    else:
        data_files = [data_path]

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = os.path.join("results", f"wf_{timestamp}")
    os.makedirs(output_dir, exist_ok=True)
    
    wf_results = []

    for file in data_files:
        print(f"Split evaluation on: {file}")
        df = pd.read_csv(file)
        split_idx = int(len(df) * args.split)
        
        train_df = df.iloc[:split_idx]
        test_df = df.iloc[split_idx:]
        
        # Save temporary CSVs for the runner
        train_path = "tmp_train.csv"
        test_path = "tmp_test.csv"
        train_df.to_csv(train_path, index=False)
        test_df.to_csv(test_path, index=False)
        
        # Run Train (to simulate optimization if we had it)
        _, train_summary = run_backtest(config, train_path)
        
        # Run Test (Out-of-sample)
        _, test_summary = run_backtest(config, test_path)
        
        res = {
            'file': os.path.basename(file),
            'train_expectancy': train_summary.expectancy,
            'test_expectancy': test_summary.expectancy,
            'train_trades': train_summary.num_trades,
            'test_trades': test_summary.num_trades
        }
        wf_results.append(res)
        
        os.remove(train_path)
        os.remove(test_path)

    results_df = pd.DataFrame(wf_results)
    results_path = os.path.join(output_dir, "wf_report.csv")
    results_df.to_csv(results_path, index=False)
    print(f"\nWalk-forward report saved to: {results_path}")
    print(results_df)

if __name__ == "__main__":
    main()
