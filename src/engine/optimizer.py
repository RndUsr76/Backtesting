import yaml
import argparse
import os
import pandas as pd
import itertools
from datetime import datetime
from src.engine.models import BacktestConfig
from src.engine.launcher import run_backtest

def main():
    parser = argparse.ArgumentParser(description="Grid Search Optimizer")
    parser.add_argument("--config", type=str, required=True, help="Path to base config")
    parser.add_argument("--params", type=str, required=True, help="Path to params grid YAML")
    args = parser.parse_args()

    with open(args.config, 'r') as f:
        base_dict = yaml.safe_load(f)
    
    with open(args.params, 'r') as f:
        params_grid = yaml.safe_load(f)

    # Generate all combinations
    keys = list(params_grid.keys())
    values = list(params_grid.values())
    combinations = list(itertools.product(*values))
    
    print(f"Starting Grid Search: {len(combinations)} combinations")
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = os.path.join("results", f"opt_{timestamp}")
    os.makedirs(output_dir, exist_ok=True)
    
    all_results = []
    
    for i, combo in enumerate(combinations):
        current_params = dict(zip(keys, combo))
        print(f"Iteration {i+1}/{len(combinations)}: {current_params}")
        
        # Merge params into base_dict (nested update)
        test_dict = base_dict.copy()
        for k, v in current_params.items():
            if '.' in k: # Handle nested keys like strategy.sl_value
                parts = k.split('.')
                d = test_dict
                for part in parts[:-1]:
                    d = d[part]
                d[parts[-1]] = v
            else:
                test_dict[k] = v
        
        config = BacktestConfig(**test_dict)
        
        # Run on all files in data_path
        data_path = config.data_path
        data_files = []
        if os.path.isdir(data_path):
            data_files = [os.path.join(data_path, f) for f in os.listdir(data_path) if f.endswith('.csv')]
        else:
            data_files = [data_path]
            
        file_metrics = []
        for file in data_files:
            _, summary = run_backtest(config, file)
            file_metrics.append(summary.model_dump())
        
        # Average metrics across files
        avg_metrics = pd.DataFrame(file_metrics).mean().to_dict()
        avg_metrics.update(current_params)
        avg_metrics['iteration'] = i
        all_results.append(avg_metrics)

    # Save Results
    results_df = pd.DataFrame(all_results)
    # Rank by expectancy
    results_df = results_df.sort_values(by='expectancy', ascending=False)
    results_path = os.path.join(output_dir, "opt_results.csv")
    results_df.to_csv(results_path, index=False)
    
    print(f"\nOptimization results saved to: {results_path}")
    print("\nTop 5 combinations:")
    print(results_df.head(5))

if __name__ == "__main__":
    main()
