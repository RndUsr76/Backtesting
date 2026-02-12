import os
import json
import yaml
import subprocess
import pandas as pd
import numpy as np
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename

app = Flask(__name__, static_folder='static', static_url_path='')
CORS(app)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, 'data')
CONFIG_PATH = os.path.join(BASE_DIR, 'config', 'default_config.yaml')
RESULTS_DIR = os.path.join(BASE_DIR, 'results')
STATE_FILE = os.path.join(BASE_DIR, 'config', 'gui_state.json')

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(RESULTS_DIR, exist_ok=True)

def get_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, 'r') as f:
            return json.load(f)
    return {"last_file": None}

def save_state(state):
    with open(STATE_FILE, 'w') as f:
        json.dump(state, f)

@app.route('/api/config', methods=['GET', 'POST'])
def handle_config():
    if request.method == 'GET':
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH, 'r') as f:
                return jsonify(yaml.safe_load(f))
        return jsonify({})
    else:
        new_config = request.json
        with open(CONFIG_PATH, 'w') as f:
            yaml.dump(new_config, f)
        return jsonify({"status": "success"})

@app.route('/api/data/analyze/<filename>', methods=['GET'])
def analyze_file(filename):
    path = os.path.join(DATA_DIR, filename)
    if not os.path.exists(path):
        return jsonify({"error": "File not found"}), 404
    
    try:
        df = pd.read_csv(path)
        # Normalize column names for validation
        col_map = {c.lower(): c for c in df.columns}
        required_lower = ["datetime", "open", "high", "low", "close", "volume"]
        missing_cols = [c for c in required_lower if c not in col_map]
        
        if missing_cols:
            return jsonify({
                "valid": False,
                "error": f"Missing columns: {', '.join(missing_cols)}"
            })

        # Standardize columns to expected names for analysis
        rename_map = {col_map[c]: c.capitalize() for c in required_lower if c != "datetime"}
        rename_map[col_map["datetime"]] = "Datetime"
        df = df.rename(columns=rename_map)

        df['Datetime'] = pd.to_datetime(df['Datetime'])
        df = df.sort_values('Datetime')
        
        # Calculate timeframe
        deltas = df['Datetime'].diff().dropna()
        if not deltas.empty:
            mode_delta = deltas.mode()[0]
            minutes = int(mode_delta.total_seconds() / 60)
            if minutes < 60:
                timeframe = f"{minutes}m"
            elif minutes < 1440:
                timeframe = f"{minutes//60}h"
            else:
                timeframe = f"{minutes//1440}d"
        else:
            timeframe = "Unknown"

        analysis = {
            "valid": True,
            "rows": len(df),
            "timeframe": timeframe,
            "start": df['Datetime'].iloc[0].strftime('%Y-%m-%d %H:%M'),
            "end": df['Datetime'].iloc[-1].strftime('%Y-%m-%d %H:%M'),
            "price_range": f"{df['Low'].min():.2f} - {df['High'].max():.2f}",
            "has_nans": bool(df.isnull().values.any())
        }
        return jsonify(analysis)
    except Exception as e:
        return jsonify({"valid": False, "error": str(e)})

@app.route('/api/data/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({"error": "No file part"}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
    if file:
        filename = secure_filename(file.filename)
        path = os.path.join(DATA_DIR, filename)
        file.save(path)
        state = get_state()
        state['last_file'] = filename
        save_state(state)
        return jsonify({"status": "success", "filename": filename})

@app.route('/api/data/files', methods=['GET'])
def list_files():
    files = [f for f in os.listdir(DATA_DIR) if f.endswith('.csv')]
    state = get_state()
    return jsonify({"files": files, "last_file": state.get('last_file')})

@app.route('/api/run/<task>', methods=['POST'])
def run_task(task):
    # task can be 'backtest', 'optimize', 'walk_forward'
    scripts = {
        'backtest': ['src/engine/launcher.py', '--config', 'config/default_config.yaml'],
        'optimize': ['src/engine/optimizer.py', '--config', 'config/default_config.yaml', '--params', 'config/params_grid.yaml'],
        'walk_forward': ['src/engine/walk_forward.py', '--config', 'config/default_config.yaml']
    }
    
    if task not in scripts:
        return jsonify({"error": "Unknown task"}), 400
    
    cmd = ['python'] + scripts[task]
    try:
        env = os.environ.copy()
        env['PYTHONPATH'] = BASE_DIR
        result = subprocess.run(cmd, capture_output=True, text=True, env=env)
        
        # Try to find latest result folder (match prefix of what we just ran)
        prefix = 'run_' if task == 'backtest' else ('opt_' if task == 'optimize' else 'wf_')
        runs = sorted([d for d in os.listdir(RESULTS_DIR) if os.path.isdir(os.path.join(RESULTS_DIR, d)) and d.startswith(prefix)], reverse=True)
        latest_results = None
        if runs:
            latest_dir = os.path.join(RESULTS_DIR, runs[0])
            files = os.listdir(latest_dir)
            latest_results = {"dir": runs[0], "files": files}
            
        return jsonify({
            "status": "success" if result.returncode == 0 else "error",
            "stdout": result.stdout,
            "stderr": result.stderr,
            "latest_results": latest_results
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/results/latest/trades', methods=['GET'])
def get_latest_trades():
    # Find latest run folder starting with 'run_'
    runs = sorted([d for d in os.listdir(RESULTS_DIR) if os.path.isdir(os.path.join(RESULTS_DIR, d)) and d.startswith('run_')], reverse=True)
    if not runs:
        return jsonify([])
    
    latest_dir = os.path.join(RESULTS_DIR, runs[0])
    trade_files = [f for f in os.listdir(latest_dir) if f.startswith('trades_')]
    if not trade_files:
        return jsonify([])
    
    # Just take the first trade file for now
    trade_file = trade_files[0]
    data_filename = trade_file.replace('trades_', '')
    
    df = pd.read_csv(os.path.join(latest_dir, trade_file))
    
    # Parse sl_history if it exists (it might be a string-encoded list from CSV)
    if 'sl_history' in df.columns:
        df['sl_history'] = df['sl_history'].apply(lambda x: json.loads(x) if isinstance(x, str) and x.startswith('[') else x)
        
    records = df.to_dict('records')
    # Inject filename into each record so the GUI knows where to get bars
    for r in records:
        r['data_file'] = data_filename
        
    return jsonify(records)

@app.route('/api/data/range', methods=['GET'])
def get_data_range():
    filename = request.args.get('filename')
    start_time = request.args.get('start')
    end_time = request.args.get('end')
    padding_bars = int(request.args.get('padding', 50))
    
    path = os.path.join(DATA_DIR, filename)
    if not os.path.exists(path):
        return jsonify({"error": "File not found"}), 404
    
    try:
        df = pd.read_csv(path)
        # Standardize column names case-insensitively
        col_map = {c.lower(): c for c in df.columns}
        dt_col = col_map.get("datetime")
        if not dt_col:
            return jsonify({"error": "No datetime column found"}), 400
            
        df[dt_col] = pd.to_datetime(df[dt_col])
        df = df.sort_values(dt_col).drop_duplicates(subset=[dt_col]).reset_index(drop=True)
        
        # Find indices
        start_dt = pd.to_datetime(start_time)
        start_idx = (df[dt_col] - start_dt).abs().idxmin()
        
        if end_time:
            end_dt = pd.to_datetime(end_time)
            end_idx = (df[dt_col] - end_dt).abs().idxmin()
        else:
            end_idx = start_idx
            
        final_start_idx = max(0, min(start_idx, end_idx) - padding_bars)
        final_end_idx = min(len(df), max(start_idx, end_idx) + padding_bars)
        
        subset = df.iloc[final_start_idx:final_end_idx].copy()
        
        # Rename columns for lightweight charts
        subset = subset.rename(columns={
            dt_col: 'time',
            col_map.get('open'): 'open',
            col_map.get('high'): 'high',
            col_map.get('low'): 'low',
            col_map.get('close'): 'close',
            col_map.get('volume', 'Volume'): 'volume'
        })
        
        # Drop columns that are now duplicated or unwanted
        subset = subset[['time', 'open', 'high', 'low', 'close', 'volume']]
        
        # Convert time to ISO string for JS to avoid timezone shifts
        subset['time'] = subset['time'].dt.strftime('%Y-%m-%dT%H:%M:%S')
        
        # Final cleanup: ensure no NaNs or Inf that break JSON/Charts
        subset = subset.fillna(0.0).replace([np.inf, -np.inf], 0.0)
        
        result = subset[['time', 'open', 'high', 'low', 'close', 'volume']].to_dict('records')
        
        if result:
            print(f"  Returning {len(result)} bars for chart. First time: {result[0]['time']} ({start_time})")
        else:
            print(f"  Warning: No bars found for range {start_time}")
            
        return jsonify(result)
    except Exception as e:
        import traceback
        error_msg = f"Error in get_data_range: {str(e)}\n{traceback.format_exc()}"
        print(error_msg)
        with open("api_errors.log", "a") as f:
            f.write(f"\n--- {datetime.now()} ---\n{error_msg}\n")
        return jsonify({"error": str(e), "trace": traceback.format_exc()}), 500

@app.route('/api/results/<folder>/<filename>', methods=['GET'])
def get_result_file(folder, filename):
    return send_from_directory(os.path.join(RESULTS_DIR, folder), filename)

@app.route('/')
def serve_index():
    return send_from_directory('static', 'index.html')

if __name__ == '__main__':
    app.run(port=5000, debug=True)
