import os
import ast
import json
import yaml
import subprocess
from datetime import datetime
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
OPTUNA_CONFIG_PATH = os.path.join(BASE_DIR, 'config', 'optuna_config.yaml')

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(RESULTS_DIR, exist_ok=True)

def _safe_data_filename(filename: str):
    safe_name = os.path.basename((filename or "").replace("\\", "/"))
    if not safe_name or safe_name in {".", ".."}:
        return None
    full_path = os.path.join(DATA_DIR, safe_name)
    if not os.path.exists(full_path):
        return None
    return safe_name, full_path

def _read_csv_validity(path: str):
    """Return (is_valid, error_message_or_none)."""
    try:
        df = pd.read_csv(path)
    except Exception as e:
        return False, str(e)

    col_map = {c.lower(): c for c in df.columns}
    required_lower = ["datetime", "open", "high", "low", "close", "volume"]
    missing_cols = [c for c in required_lower if c not in col_map]
    if missing_cols:
        return False, f"Missing columns: {', '.join(missing_cols)}"
    return True, None

def _best_effort_parse_datetime(series: pd.Series):
    candidates = []

    # Mixed format parser (pandas >= 2.0)
    try:
        s0 = pd.to_datetime(series, errors='coerce', format='mixed')
        candidates.append(s0)
    except TypeError:
        pass

    try:
        s0b = pd.to_datetime(series, errors='coerce', format='mixed', dayfirst=True)
        candidates.append(s0b)
    except TypeError:
        pass

    # Generic parser (month-first heuristics)
    s1 = pd.to_datetime(series, errors='coerce')
    candidates.append(s1)

    # Generic parser (day-first heuristics)
    s2 = pd.to_datetime(series, errors='coerce', dayfirst=True)
    candidates.append(s2)

    # Unix epoch fallback for numeric-looking values
    num = pd.to_numeric(series, errors='coerce')
    if num.notna().any():
        s3 = pd.to_datetime(num, errors='coerce', unit='s')
        s4 = pd.to_datetime(num, errors='coerce', unit='ms')
        candidates.extend([s3, s4])

    best = max(candidates, key=lambda s: int(s.notna().sum()))
    return best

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

@app.route('/api/optuna_config', methods=['GET', 'POST'])
def handle_optuna_config():
    if request.method == 'GET':
        if os.path.exists(OPTUNA_CONFIG_PATH):
            with open(OPTUNA_CONFIG_PATH, 'r') as f:
                return jsonify(yaml.safe_load(f))
        return jsonify({})
    else:
        new_config = request.json
        with open(OPTUNA_CONFIG_PATH, 'w') as f:
            yaml.dump(new_config, f, default_flow_style=False)
        return jsonify({"status": "success"})

@app.route('/api/enums', methods=['GET'])
def get_enums():
    from src.engine.models import EntryMode, AmbiguityMode, TriggerRule, ExitType
    take_profit_types = [e.value for e in ExitType] + ["none"]
    return jsonify({
        "entry_mode": [e.value for e in EntryMode],
        "sl_tp_ambiguity": [e.value for e in AmbiguityMode],
        "trigger_rule": [e.value for e in TriggerRule],
        "exit_type": [e.value for e in ExitType],
        "take_profit_type": take_profit_types,
    })

@app.route('/api/patterns', methods=['GET'])
def get_patterns():
    try:
        import talib
        all_funcs = talib.get_function_groups()
        patterns = all_funcs.get('Pattern Recognition', [])
        return jsonify({"patterns": sorted(patterns)})
    except ImportError:
        fallback = [
            "CDL2CROWS", "CDL3BLACKCROWS", "CDL3INSIDE", "CDL3LINESTRIKE",
            "CDL3OUTSIDE", "CDL3STARSINSOUTH", "CDL3WHITESOLDIERS",
            "CDLABANDONEDBABY", "CDLADVANCEBLOCK", "CDLBELTHOLD",
            "CDLBREAKAWAY", "CDLCLOSINGMARUBOZU", "CDLCONCEALBABYSWALL",
            "CDLCOUNTERATTACK", "CDLDARKCLOUDCOVER", "CDLDOJI",
            "CDLDOJISTAR", "CDLDRAGONFLYDOJI", "CDLENGULFING",
            "CDLEVENINGDOJISTAR", "CDLEVENINGSTAR", "CDLGAPSIDESIDEWHITE",
            "CDLGRAVESTONEDOJI", "CDLHAMMER", "CDLHANGINGMAN",
            "CDLHARAMI", "CDLHARAMICROSS", "CDLHIGHWAVE",
            "CDLHIKKAKE", "CDLHIKKAKEMOD", "CDLHOMINGPIGEON",
            "CDLIDENTICAL3CROWS", "CDLINNECK", "CDLINVERTEDHAMMER",
            "CDLKICKING", "CDLKICKINGBYLENGTH", "CDLLADDERBOTTOM",
            "CDLLONGLEGGEDDOJI", "CDLLONGLINE", "CDLMARUBOZU",
            "CDLMATCHINGLOW", "CDLMATHOLD", "CDLMORNINGDOJISTAR",
            "CDLMORNINGSTAR", "CDLONNECK", "CDLPIERCING",
            "CDLRICKSHAWMAN", "CDLRISEFALL3METHODS", "CDLSEPARATINGLINES",
            "CDLSHOOTINGSTAR", "CDLSHORTLINE", "CDLSPINNINGTOP",
            "CDLSTALLEDPATTERN", "CDLSTICKSANDWICH", "CDLTAKURI",
            "CDLTASUKIGAP", "CDLTHRUSTING", "CDLTRISTAR",
            "CDLUNIQUE3RIVER", "CDLUPSIDEGAP2CROWS", "CDLXSIDEGAP3METHODS"
        ]
        return jsonify({"patterns": fallback})

@app.route('/api/indicators', methods=['GET'])
def get_indicators():
    from src.engine.features import INDICATOR_REGISTRY, INDICATOR_CONDITIONS
    result = {}
    for name, meta in INDICATOR_REGISTRY.items():
        result[name] = {
            "params": meta["params"],
            "conditions": INDICATOR_CONDITIONS[name],
        }
    return jsonify(result)

@app.route('/api/data/analyze/<filename>', methods=['GET'])
def analyze_file(filename):
    resolved = _safe_data_filename(filename)
    if not resolved:
        return jsonify({"error": "File not found"}), 404
    _, path = resolved
    
    try:
        is_valid, validity_error = _read_csv_validity(path)
        if not is_valid:
            return jsonify({"valid": False, "error": validity_error})

        df = pd.read_csv(path)
        # Normalize columns to expected names for analysis
        col_map = {c.lower(): c for c in df.columns}

        # Standardize columns to expected names for analysis
        required_lower = ["datetime", "open", "high", "low", "close", "volume"]
        rename_map = {col_map[c]: c.capitalize() for c in required_lower if c != "datetime"}
        rename_map[col_map["datetime"]] = "Datetime"
        df = df.rename(columns=rename_map)

        df['Datetime'] = pd.to_datetime(df['Datetime'], errors='coerce')
        df = df.sort_values('Datetime', na_position='last')
        valid_dt = df['Datetime'].dropna()
        
        # Calculate timeframe
        deltas = valid_dt.diff().dropna()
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
            "start": valid_dt.iloc[0].strftime('%Y-%m-%d %H:%M') if not valid_dt.empty else "Unknown",
            "end": valid_dt.iloc[-1].strftime('%Y-%m-%d %H:%M') if not valid_dt.empty else "Unknown",
            "price_range": f"{df['Low'].min():.2f} - {df['High'].max():.2f}",
            "has_nans": bool(df.isnull().values.any()),
            "invalid_datetimes": int(df['Datetime'].isna().sum())
        }
        return jsonify(analysis)
    except Exception as e:
        return jsonify({"valid": False, "error": str(e)})

@app.route('/api/data/preview/<filename>', methods=['GET'])
def preview_file(filename):
    resolved = _safe_data_filename(filename)
    if not resolved:
        return jsonify({"error": "File not found"}), 404
    safe_name, path = resolved

    rows = request.args.get('rows', default=5, type=int)
    rows = max(1, min(rows, 50))

    try:
        df = pd.read_csv(path)
        head = df.head(rows).replace([np.inf, -np.inf], np.nan).where(pd.notnull(df.head(rows)), None)
        return jsonify({
            "filename": safe_name,
            "columns": list(df.columns),
            "rows": head.to_dict('records')
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route('/api/data/editor/apply', methods=['POST'])
def apply_file_edits():
    payload = request.json or {}
    filename = payload.get("filename")
    resolved = _safe_data_filename(filename)
    if not resolved:
        return jsonify({"error": "File not found"}), 404
    safe_name, path = resolved

    rename_map = payload.get("rename_map") or {}
    datetime_column = payload.get("datetime_column")
    parse_datetime = bool(payload.get("parse_datetime", False))
    ensure_volume = bool(payload.get("ensure_volume", False))

    try:
        df = pd.read_csv(path)
        volume_initially_missing = "Volume" not in df.columns
        dt_col = None

        # Clean and validate rename map
        cleaned = {}
        for old_name, new_name in rename_map.items():
            if old_name not in df.columns:
                continue
            if not isinstance(new_name, str):
                continue
            target = new_name.strip()
            if not target or target == old_name:
                continue
            cleaned[old_name] = target

        if cleaned:
            # Avoid collisions in destination names
            new_names = list(cleaned.values())
            if len(set(new_names)) != len(new_names):
                return jsonify({"error": "Duplicate destination column names in rename map"}), 400
            df = df.rename(columns=cleaned)

        if parse_datetime:
            if isinstance(datetime_column, str) and datetime_column in df.columns:
                dt_col = datetime_column
            elif "Datetime" in df.columns:
                dt_col = "Datetime"
            else:
                # Best effort guess
                for c in df.columns:
                    lc = c.lower()
                    if lc in {"datetime", "date", "time", "timestamp"}:
                        dt_col = c
                        break

            if dt_col is None:
                return jsonify({"error": "No datetime column found to parse"}), 400

            parsed = _best_effort_parse_datetime(df[dt_col])
            valid_count = int(parsed.notna().sum())
            if valid_count == 0:
                return jsonify({"error": f"Could not parse any datetime values in column '{dt_col}'"}), 400

            # Normalize format for parsed values, preserve original text for unparsed rows
            normalized = parsed.dt.strftime('%Y-%m-%d %H:%M:%S')
            original_text = df[dt_col].astype(str)
            df[dt_col] = np.where(parsed.notna(), normalized, original_text)

        if ensure_volume and "Volume" not in df.columns:
            df["Volume"] = 0

        expected_columns = list(df.columns)
        expected_dt_values = None
        if parse_datetime and dt_col is not None and dt_col in df.columns:
            expected_dt_values = df[dt_col].astype(str).tolist()

        df.to_csv(path, index=False)

        # Read-after-write verification before returning success
        verify_df = pd.read_csv(path)
        verify_errors = []

        if list(verify_df.columns) != expected_columns:
            verify_errors.append("Saved file columns do not match requested edits.")

        for old_name, new_name in cleaned.items():
            if old_name in verify_df.columns:
                verify_errors.append(f"Column '{old_name}' still exists after rename.")
            if new_name not in verify_df.columns:
                verify_errors.append(f"Renamed column '{new_name}' not found after save.")

        if parse_datetime:
            if dt_col is None or dt_col not in verify_df.columns:
                verify_errors.append("Datetime column is missing after save.")
            elif expected_dt_values is not None:
                actual_dt_values = verify_df[dt_col].astype(str).tolist()
                if actual_dt_values != expected_dt_values:
                    verify_errors.append("Datetime normalization values were not persisted as expected.")

        if ensure_volume and volume_initially_missing:
            if "Volume" not in verify_df.columns:
                verify_errors.append("Volume column was not added.")
            else:
                vol = pd.to_numeric(verify_df["Volume"], errors='coerce')
                if vol.isna().any() or (vol != 0).any():
                    verify_errors.append("Volume column was added but not filled with 0 for all rows.")

        if verify_errors:
            return jsonify({
                "status": "error",
                "error": "Verification failed after saving file.",
                "details": verify_errors
            }), 400

        # Reuse analyzer after save so frontend can update status immediately
        analysis_resp = analyze_file(safe_name)
        if isinstance(analysis_resp, tuple):
            analysis_data, status_code = analysis_resp
            if status_code >= 400:
                return jsonify({"status": "success", "analysis": {"valid": False}})
            analysis = analysis_data.get_json()
        else:
            analysis = analysis_resp.get_json()

        return jsonify({
            "status": "success",
            "filename": safe_name,
            "analysis": analysis,
            "verified": True
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 400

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
        return jsonify({"status": "success", "filename": filename})

@app.route('/api/data/files', methods=['GET'])
def list_files():
    files = [f for f in os.listdir(DATA_DIR) if f.endswith('.csv')]
    state = get_state()
    active_file = None
    invalid_files = {}

    for f in files:
        full_path = os.path.join(DATA_DIR, f)
        is_valid, err = _read_csv_validity(full_path)
        if not is_valid:
            invalid_files[f] = err or "Invalid format"

    state_active = state.get('last_file')
    if state_active in files and state_active not in invalid_files:
        active_file = state_active

    # Prefer currently configured data file if it exists and is valid.
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, 'r') as f:
                cfg = yaml.safe_load(f) or {}
            data_path = cfg.get("data_path")
            if isinstance(data_path, str) and data_path.lower().endswith(".csv"):
                cfg_file = os.path.basename(data_path.replace("\\", "/"))
                if cfg_file in files and cfg_file not in invalid_files:
                    active_file = cfg_file
        except Exception:
            pass

    return jsonify({
        "files": files,
        "last_file": active_file,
        "invalid_files": invalid_files
    })

@app.route('/api/data/delete/<filename>', methods=['DELETE'])
def delete_data_file(filename):
    safe_name = os.path.basename(filename.replace("\\", "/"))
    if not safe_name or safe_name in {".", ".."}:
        return jsonify({"error": "Invalid filename"}), 400
    full_path = os.path.join(DATA_DIR, safe_name)
    if not os.path.exists(full_path):
        return jsonify({"error": "File not found"}), 404

    try:
        os.remove(full_path)
    except OSError as e:
        return jsonify({"error": f"Could not delete file: {e}"}), 500

    state = get_state()
    if state.get("last_file") == safe_name:
        state["last_file"] = None
        save_state(state)

    # If deleted file is currently configured as active data file, reset to data directory.
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r") as f:
                cfg = yaml.safe_load(f) or {}
            data_path = cfg.get("data_path")
            if isinstance(data_path, str):
                active_name = os.path.basename(data_path.replace("\\", "/"))
                if active_name == safe_name:
                    cfg["data_path"] = "data"
                    with open(CONFIG_PATH, "w") as f:
                        yaml.dump(cfg, f, default_flow_style=False)
        except Exception:
            pass

    return jsonify({"status": "success", "deleted": safe_name})

@app.route('/api/data/select', methods=['POST'])
def select_data_file():
    data = request.json or {}
    filename = data.get("filename")
    if not filename:
        return jsonify({"error": "filename required"}), 400

    safe_name = secure_filename(filename)
    full_path = os.path.join(DATA_DIR, safe_name)
    if not os.path.exists(full_path):
        return jsonify({"error": "File not found"}), 404

    is_valid, validity_error = _read_csv_validity(full_path)
    if not is_valid:
        return jsonify({
            "status": "error",
            "error": validity_error or "Invalid file format"
        }), 400

    # Persist selected file in GUI state
    state = get_state()
    state["last_file"] = safe_name
    save_state(state)

    # Persist selected file as active backtest data_path
    cfg = {}
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r") as f:
            cfg = yaml.safe_load(f) or {}
    cfg["data_path"] = f"data/{safe_name}"
    with open(CONFIG_PATH, "w") as f:
        yaml.dump(cfg, f, default_flow_style=False)

    return jsonify({"status": "success", "data_path": cfg["data_path"], "last_file": safe_name})

@app.route('/api/run/<task>', methods=['POST'])
def run_task(task):
    # task can be 'backtest' or 'optuna_optimize'
    scripts = {
        'backtest': ['src/engine/launcher.py', '--config', 'config/default_config.yaml'],
        'optuna_optimize': ['src/engine/optuna_optimizer.py', '--config', 'config/default_config.yaml', '--optuna-config', 'config/optuna_config.yaml']
    }
    
    if task not in scripts:
        return jsonify({"error": "Unknown task"}), 400
    
    cmd = ['python'] + scripts[task]
    try:
        env = os.environ.copy()
        env['PYTHONPATH'] = BASE_DIR
        result = subprocess.run(cmd, capture_output=True, text=True, env=env)
        
        # Try to find latest result folder (match prefix of what we just ran)
        prefix = 'run_' if task == 'backtest' else 'opt_'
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
    requested_dir = request.args.get('dir')
    requested_filename = request.args.get('filename')

    # Resolve run folder
    if requested_dir:
        latest_dir = os.path.join(RESULTS_DIR, requested_dir)
        if not os.path.isdir(latest_dir):
            return jsonify({"error": "Result directory not found"}), 404
    else:
        runs = sorted(
            [d for d in os.listdir(RESULTS_DIR)
             if os.path.isdir(os.path.join(RESULTS_DIR, d)) and d.startswith('run_')],
            reverse=True
        )
        if not runs:
            return jsonify([])
        latest_dir = os.path.join(RESULTS_DIR, runs[0])

    trade_files = [f for f in os.listdir(latest_dir) if f.startswith('trades_') and f.endswith('.csv')]
    if not trade_files:
        return jsonify([])

    # If caller requested a specific data file, prioritize that trade file.
    trade_file = None
    if requested_filename:
        normalized_name = os.path.basename(requested_filename.replace("\\", "/"))
        expected_trade_file = f"trades_{normalized_name}"
        if expected_trade_file in trade_files:
            trade_file = expected_trade_file

    # Otherwise, if config points to a single csv, prefer matching trade file.
    if trade_file is None and os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, 'r') as f:
                cfg = yaml.safe_load(f) or {}
            cfg_data_path = cfg.get("data_path")
            if isinstance(cfg_data_path, str) and cfg_data_path.lower().endswith(".csv"):
                cfg_name = os.path.basename(cfg_data_path.replace("\\", "/"))
                expected_trade_file = f"trades_{cfg_name}"
                if expected_trade_file in trade_files:
                    trade_file = expected_trade_file
        except Exception:
            pass

    # Final fallback: deterministic pick
    if trade_file is None:
        trade_file = sorted(trade_files)[0]

    data_filename = trade_file.replace('trades_', '')
    
    df = pd.read_csv(os.path.join(latest_dir, trade_file))
    
    # Parse list columns from CSV (may use single quotes from Python repr)
    def parse_list_col(x):
        if not isinstance(x, str) or not x.startswith('['):
            return x
        try:
            return json.loads(x)
        except json.JSONDecodeError:
            return ast.literal_eval(x)

    for col in ['sl_history', 'bar_log']:
        if col in df.columns:
            df[col] = df[col].apply(parse_list_col)
        
    # Replace NaN/Inf with None so jsonify produces valid JSON
    df = df.where(df.notna(), other=None)

    records = df.to_dict('records')
    # Inject filename into each record so the GUI knows where to get bars
    for r in records:
        r['data_file'] = data_filename
        # Sanitize any remaining float NaN/Inf (e.g. from parsed list columns)
        for k, v in r.items():
            if isinstance(v, float) and (v != v or v == float('inf') or v == float('-inf')):
                r[k] = None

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

@app.route('/api/optuna_results', methods=['GET'])
def get_optuna_results():
    """Return latest Optuna optimization results (best config, eval metrics, trial log)."""
    result_dir = request.args.get('dir')
    if not result_dir:
        # Find latest opt_ folder
        runs = sorted([d for d in os.listdir(RESULTS_DIR)
                       if os.path.isdir(os.path.join(RESULTS_DIR, d)) and d.startswith('opt_')], reverse=True)
        if not runs:
            return jsonify({"error": "No optimization results found"}), 404
        result_dir = runs[0]

    dir_path = os.path.join(RESULTS_DIR, result_dir)
    if not os.path.isdir(dir_path):
        return jsonify({"error": "Result directory not found"}), 404

    result = {"result_dir": result_dir}

    # Best config
    best_cfg_path = os.path.join(dir_path, "best_config.yaml")
    if os.path.exists(best_cfg_path):
        with open(best_cfg_path, 'r') as f:
            result["best_config"] = yaml.safe_load(f)

    # Eval results
    eval_path = os.path.join(dir_path, "eval_results.csv")
    if os.path.exists(eval_path):
        df = pd.read_csv(eval_path)
        if len(df) > 0:
            row = df.iloc[0].to_dict()
            for k, v in row.items():
                if isinstance(v, float) and (np.isnan(v) or np.isinf(v)):
                    row[k] = None
            result["eval_summary"] = row

    # Trial log (may contain Infinity/NaN from older runs)
    log_path = os.path.join(dir_path, "trial_log.jsonl")
    if os.path.exists(log_path):
        import re
        trials = []
        with open(log_path, 'r') as f:
            for line in f:
                line = line.strip()
                if line:
                    # Replace JavaScript-invalid float literals before parsing
                    line = re.sub(r'\bInfinity\b', 'null', line)
                    line = re.sub(r'-Infinity\b', 'null', line)
                    line = re.sub(r'\bNaN\b', 'null', line)
                    trials.append(json.loads(line))
        result["trial_log"] = trials

    return jsonify(result)

@app.route('/api/optuna_runs', methods=['GET'])
def get_optuna_runs():
    """List available Optuna result folders (latest first)."""
    runs = []
    for d in os.listdir(RESULTS_DIR):
        dir_path = os.path.join(RESULTS_DIR, d)
        if not (os.path.isdir(dir_path) and d.startswith('opt_')):
            continue
        # Keep only Optuna-like result folders
        has_optuna_artifacts = (
            os.path.exists(os.path.join(dir_path, "trial_log.jsonl")) or
            os.path.exists(os.path.join(dir_path, "best_config.yaml")) or
            os.path.exists(os.path.join(dir_path, "eval_results.csv"))
        )
        if not has_optuna_artifacts:
            continue

        parsed_dt = None
        try:
            parsed_dt = datetime.strptime(d, "opt_%Y%m%d_%H%M%S")
        except ValueError:
            pass

        if parsed_dt is not None:
            ended_at = parsed_dt.strftime("%Y-%m-%d %H:%M:%S")
            sort_ts = parsed_dt.timestamp()
        else:
            mtime = os.path.getmtime(dir_path)
            ended_at = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")
            sort_ts = mtime

        runs.append({
            "dir": d,
            "ended_at": ended_at,
            "_sort_ts": sort_ts
        })

    runs.sort(key=lambda x: x["_sort_ts"], reverse=True)
    for r in runs:
        r.pop("_sort_ts", None)

    return jsonify({"runs": runs})

@app.route('/api/apply_config', methods=['POST'])
def apply_config():
    """Copy best_config.yaml from an optimization run into default_config.yaml."""
    data = request.json
    source_dir = data.get('source_dir')
    if not source_dir:
        return jsonify({"error": "source_dir required"}), 400

    best_path = os.path.join(RESULTS_DIR, source_dir, "best_config.yaml")
    if not os.path.exists(best_path):
        return jsonify({"error": "best_config.yaml not found in " + source_dir}), 404

    with open(best_path, 'r') as f:
        best_config = yaml.safe_load(f)

    with open(CONFIG_PATH, 'w') as f:
        yaml.dump(best_config, f, default_flow_style=False)

    return jsonify({"status": "success"})

@app.route('/api/results/<folder>/<filename>', methods=['GET'])
def get_result_file(folder, filename):
    return send_from_directory(os.path.join(RESULTS_DIR, folder), filename)

@app.route('/')
def serve_index():
    return send_from_directory('static', 'index.html')

if __name__ == '__main__':
    app.run(port=5000, debug=True)
