const API_BASE = 'http://localhost:5000/api';

async function fetchData(endpoint) {
    const res = await fetch(`${API_BASE}${endpoint}`);
    return res.json();
}

async function postData(endpoint, data) {
    const res = await fetch(`${API_BASE}${endpoint}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
    });
    const raw = await res.text();
    let parsed = null;
    try {
        parsed = raw ? JSON.parse(raw) : {};
    } catch (_) {
        parsed = { status: 'error', error: raw || `HTTP ${res.status}` };
    }
    if (!res.ok && (!parsed || typeof parsed !== 'object')) {
        return { status: 'error', error: `HTTP ${res.status}` };
    }
    if (!res.ok && parsed && parsed.status == null) {
        parsed.status = 'error';
    }
    return parsed;
}

// Navigation
function showSection(sectionId) {
    document.querySelectorAll('.main-view').forEach(s => s.classList.add('hidden'));
    document.getElementById(`${sectionId}-section`).classList.remove('hidden');
    
    document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
    const activeNav = document.querySelector(`.nav-item[data-section="${sectionId}"]`);
    if (activeNav) activeNav.classList.add('active');

    if (sectionId === 'backtest') {
        loadResultsPage();
        loadTrades();
    }
}

function _toggleModal(modalId, show) {
    const modal = document.getElementById(modalId);
    if (!modal) return;
    modal.classList.toggle('hidden', !show);
}

function openDataSetupModal() { _toggleModal('data-setup-modal', true); }
function closeDataSetupModal() { _toggleModal('data-setup-modal', false); }
function openGeneralSetupModal() { _toggleModal('general-setup-modal', true); }
function closeGeneralSetupModal() { _toggleModal('general-setup-modal', false); }
function openOptunaSetupModal() { _toggleModal('optuna-setup-modal', true); }
function closeOptunaSetupModal() { _toggleModal('optuna-setup-modal', false); }

// Config
let _enumOptions = null;
let _patternList = null;
let _indicatorMeta = null;
let _currentDataPath = 'data';
let _currentDatetimeCol = 'Datetime';
let _indicatorRowCounter = 0;
let _optunaTrials = [];
let _optunaRuns = [];
let _trialSort = { key: 'trial', dir: 'desc' };
let _currentResultsDir = null;

function _basename(pathValue) {
    if (!pathValue || typeof pathValue !== 'string') return null;
    const parts = pathValue.split(/[\\/]/);
    return parts[parts.length - 1] || null;
}

async function _buildTradesEndpoint() {
    const params = [];
    if (_currentResultsDir) {
        params.push(`dir=${encodeURIComponent(_currentResultsDir)}`);
    }
    try {
        const cfg = await fetchData('/config');
        const file = _basename(cfg?.data_path);
        if (file && file.toLowerCase().endsWith('.csv')) {
            params.push(`filename=${encodeURIComponent(file)}`);
        }
    } catch (_) {
        // Non-fatal: fallback to server default.
    }
    return params.length ? `/results/latest/trades?${params.join('&')}` : '/results/latest/trades';
}

async function loadConfig() {
    const [config, enums, patterns, indicators] = await Promise.all([
        fetchData('/config'),
        fetchData('/enums'),
        fetchData('/patterns'),
        fetchData('/indicators')
    ]);

    _enumOptions = enums;
    _patternList = patterns.patterns;
    _indicatorMeta = indicators;
    _currentDataPath = config.data_path || 'data';
    _currentDatetimeCol = config.datetime_col || 'Datetime';

    renderEntrySignal(config);
    renderRiskManagement(config);
    renderSlTp(config);
    renderTrailingStop(config);
    renderCosts(config);
    renderIndicatorFilters(config.strategy?.indicator_filters || []);
}

function populateSelect(selectId, options, selectedValue) {
    const sel = document.getElementById(selectId);
    sel.innerHTML = '';
    options.forEach(opt => {
        const o = document.createElement('option');
        o.value = opt;
        o.textContent = opt;
        if (opt === selectedValue) o.selected = true;
        sel.appendChild(o);
    });
}

function bindTypeToUnit(selectId, unitSpanId) {
    const sel = document.getElementById(selectId);
    const span = document.getElementById(unitSpanId);
    const update = () => {
        if (sel.value === 'atr') span.textContent = 'ATR multiples';
        else if (sel.value === 'points') span.textContent = 'pts';
        else if (sel.value === 'none') span.textContent = 'N/A';
        else span.textContent = '%';
    };
    sel.addEventListener('change', update);
    update();
}

function syncTakeProfitControls() {
    const tpType = document.getElementById('cfg-tp-type').value;
    const tpValueInput = document.getElementById('cfg-tp-value');
    const disabled = tpType === 'none';
    tpValueInput.disabled = disabled;
    if (disabled) {
        tpValueInput.value = '';
        tpValueInput.placeholder = 'Disabled';
    } else {
        tpValueInput.placeholder = '';
        if (tpValueInput.value === '') tpValueInput.value = '3.0';
    }
}

function renderEntrySignal(config) {
    populateSelect('cfg-pattern-name', _patternList, config.strategy?.pattern_name);
    populateSelect('cfg-trigger-rule', _enumOptions.trigger_rule, config.strategy?.trigger_rule);
}

function renderRiskManagement(config) {
    document.getElementById('cfg-initial-capital').value = config.initial_capital ?? 100000;
    document.getElementById('cfg-risk-percent').value = config.strategy?.risk_percent ?? 1.0;
    populateSelect('cfg-entry-mode', _enumOptions.entry_mode, config.entry_mode);
    populateSelect('cfg-sl-tp-ambiguity', _enumOptions.sl_tp_ambiguity, config.sl_tp_ambiguity);
}

function renderSlTp(config) {
    const s = config.strategy || {};
    populateSelect('cfg-sl-type', _enumOptions.exit_type, s.sl_type);
    document.getElementById('cfg-sl-value').value = s.sl_value ?? 1.5;
    populateSelect('cfg-tp-type', _enumOptions.take_profit_type || _enumOptions.exit_type, s.tp_type ?? 'none');
    document.getElementById('cfg-tp-value').value = s.tp_type === 'none' ? '' : (s.tp_value ?? 3.0);
    document.getElementById('cfg-time-stop-bars').value = s.time_stop_bars ?? 0;
    document.getElementById('cfg-atr-length').value = s.atr_length ?? 14;
    bindTypeToUnit('cfg-sl-type', 'cfg-sl-unit');
    bindTypeToUnit('cfg-tp-type', 'cfg-tp-unit');
    const tpTypeSelect = document.getElementById('cfg-tp-type');
    tpTypeSelect.removeEventListener('change', syncTakeProfitControls);
    tpTypeSelect.addEventListener('change', syncTakeProfitControls);
    syncTakeProfitControls();
}

function renderTrailingStop(config) {
    const s = config.strategy || {};
    populateSelect('cfg-trailing-stop-type', _enumOptions.exit_type, s.trailing_stop_type);
    document.getElementById('cfg-trailing-stop-value').value = s.trailing_stop_value ?? 0;
    populateSelect('cfg-ts-trigger-type', _enumOptions.exit_type, s.ts_trigger_type);
    document.getElementById('cfg-ts-trigger-value').value = s.ts_trigger_value ?? 0;
    bindTypeToUnit('cfg-trailing-stop-type', 'cfg-ts-unit');
    bindTypeToUnit('cfg-ts-trigger-type', 'cfg-ts-trigger-unit');
}

function renderCosts(config) {
    const c = config.costs || {};
    document.getElementById('cfg-spread').value = c.spread ?? 0;
    document.getElementById('cfg-slippage').value = c.slippage ?? 0;
    document.getElementById('cfg-commission').value = c.commission_per_side ?? 0;
}

// --- Indicator filter rows ---

function renderIndicatorFilters(filters) {
    const container = document.getElementById('indicator-rows-container');
    container.innerHTML = '';
    _indicatorRowCounter = 0;
    if (filters && filters.length > 0) {
        filters.forEach(f => addIndicatorRow(f));
    }
}

function addIndicatorRow(existingFilter) {
    const container = document.getElementById('indicator-rows-container');
    const rowId = `ind-row-${_indicatorRowCounter++}`;
    const row = document.createElement('div');
    row.className = 'indicator-row';
    row.id = rowId;

    const indicatorNames = Object.keys(_indicatorMeta);
    const selectedName = existingFilter?.name || indicatorNames[0];

    row.innerHTML = `
        <div style="display: grid; grid-template-columns: 140px 1fr 160px 90px 40px; gap: 10px; align-items: end;">
            <div class="form-group">
                <label>Indicator</label>
                <select class="ind-name" onchange="onIndicatorChange('${rowId}')">
                    ${indicatorNames.map(n => `<option value="${n}" ${n === selectedName ? 'selected' : ''}>${n}</option>`).join('')}
                </select>
            </div>
            <div class="form-group">
                <label>Parameters</label>
                <div class="ind-params" style="display: flex; gap: 8px; flex-wrap: wrap;"></div>
            </div>
            <div class="form-group">
                <label>Condition</label>
                <select class="ind-condition"></select>
            </div>
            <div class="form-group ind-threshold-container">
                <label>Threshold</label>
                <input type="number" class="ind-threshold" step="0.1" value="${existingFilter?.threshold ?? ''}">
            </div>
            <button class="btn btn-secondary" onclick="removeIndicatorRow('${rowId}')" style="padding: 8px 10px; margin-bottom: 15px;" title="Remove">
                <i class="fas fa-trash"></i>
            </button>
        </div>
    `;

    container.appendChild(row);
    updateIndicatorParams(rowId, selectedName, existingFilter?.params);
    updateIndicatorConditions(rowId, selectedName, existingFilter?.condition);
}

function onIndicatorChange(rowId) {
    const row = document.getElementById(rowId);
    const name = row.querySelector('.ind-name').value;
    updateIndicatorParams(rowId, name, null);
    updateIndicatorConditions(rowId, name, null);
}

function updateIndicatorParams(rowId, indicatorName, existingParams) {
    const row = document.getElementById(rowId);
    const paramsContainer = row.querySelector('.ind-params');
    const defaults = _indicatorMeta[indicatorName].params;

    paramsContainer.innerHTML = '';
    for (const [key, defaultVal] of Object.entries(defaults)) {
        const val = existingParams?.[key] ?? defaultVal;
        const isFloat = typeof defaultVal === 'number' && !Number.isInteger(defaultVal);
        paramsContainer.innerHTML += `
            <div style="display: flex; flex-direction: column; gap: 2px;">
                <span style="font-size: 0.7rem; color: var(--text-primary);">${key}</span>
                <input type="number" class="ind-param" data-param="${key}"
                       value="${val}" step="${isFloat ? '0.1' : '1'}"
                       style="width: 75px; padding: 6px;">
            </div>
        `;
    }
}

function updateIndicatorConditions(rowId, indicatorName, selectedCondition) {
    const row = document.getElementById(rowId);
    const condSelect = row.querySelector('.ind-condition');
    const conditions = _indicatorMeta[indicatorName].conditions;

    condSelect.innerHTML = '';
    conditions.forEach(c => {
        const opt = document.createElement('option');
        opt.value = c;
        opt.textContent = c.replace(/_/g, ' ');
        if (c === selectedCondition) opt.selected = true;
        condSelect.appendChild(opt);
    });

    condSelect.onchange = () => updateThresholdVisibility(rowId, condSelect.value);
    updateThresholdVisibility(rowId, selectedCondition || conditions[0]);
}

function updateThresholdVisibility(rowId, condition) {
    const row = document.getElementById(rowId);
    const threshContainer = row.querySelector('.ind-threshold-container');
    const needsThreshold = ['value_above', 'value_below', 'k_above', 'k_below'];
    threshContainer.style.visibility = (condition && needsThreshold.includes(condition)) ? 'visible' : 'hidden';
}

function removeIndicatorRow(rowId) {
    document.getElementById(rowId).remove();
}

// --- Save Config ---

async function saveConfig() {
    const indicatorFilters = [];
    document.querySelectorAll('.indicator-row').forEach(row => {
        const name = row.querySelector('.ind-name').value;
        const condition = row.querySelector('.ind-condition').value;
        const threshInput = row.querySelector('.ind-threshold');
        const threshold = threshInput.value !== '' ? parseFloat(threshInput.value) : null;

        const params = {};
        row.querySelectorAll('.ind-param').forEach(input => {
            const key = input.dataset.param;
            const val = input.value;
            params[key] = isNaN(val) || val === '' ? val : parseFloat(val);
        });

        indicatorFilters.push({ name, params, condition, threshold });
    });

    const config = {
        data_path: _currentDataPath,
        datetime_col: _currentDatetimeCol,
        entry_mode: document.getElementById('cfg-entry-mode').value,
        sl_tp_ambiguity: document.getElementById('cfg-sl-tp-ambiguity').value,
        initial_capital: parseFloat(document.getElementById('cfg-initial-capital').value),
        costs: {
            spread: parseFloat(document.getElementById('cfg-spread').value),
            slippage: parseFloat(document.getElementById('cfg-slippage').value),
            commission_per_side: parseFloat(document.getElementById('cfg-commission').value),
        },
        strategy: {
            pattern_name: document.getElementById('cfg-pattern-name').value,
            trigger_rule: document.getElementById('cfg-trigger-rule').value,
            sl_type: document.getElementById('cfg-sl-type').value,
            sl_value: parseFloat(document.getElementById('cfg-sl-value').value),
            tp_type: document.getElementById('cfg-tp-type').value,
            tp_value: document.getElementById('cfg-tp-type').value === 'none'
                ? null
                : parseFloat(document.getElementById('cfg-tp-value').value),
            trailing_stop_type: document.getElementById('cfg-trailing-stop-type').value,
            trailing_stop_value: parseFloat(document.getElementById('cfg-trailing-stop-value').value),
            ts_trigger_type: document.getElementById('cfg-ts-trigger-type').value,
            ts_trigger_value: parseFloat(document.getElementById('cfg-ts-trigger-value').value),
            risk_percent: parseFloat(document.getElementById('cfg-risk-percent').value),
            time_stop_bars: parseInt(document.getElementById('cfg-time-stop-bars').value) || 0,
            atr_length: parseInt(document.getElementById('cfg-atr-length').value) || 14,
            indicator_filters: indicatorFilters,
        }
    };

    await postData('/config', config);
    setStatus('Configuration Saved!', 'success');
}

// Optuna Config
async function loadOptunaConfig() {
    const cfg = await fetchData('/optuna_config');
    document.getElementById('opt-train-split').value = cfg.train_split ?? 0.7;
    document.getElementById('opt-trials-a').value = cfg.n_trials_stage_a ?? 200;
    document.getElementById('opt-trials-b').value = cfg.n_trials_stage_b ?? 100;
    document.getElementById('opt-top-k').value = cfg.top_k_patterns ?? 10;

    const c = cfg.constraints || {};
    document.getElementById('opt-min-trades-day').value = c.min_trades_per_day ?? 0.5;
    document.getElementById('opt-max-dd').value = c.max_drawdown_pct ?? 15.0;

    const ss = cfg.search_space || {};
    const em = ss.entry_mode || ['close', 'next_open'];
    document.getElementById('opt-em-close').checked = em.includes('close');
    document.getElementById('opt-em-next-open').checked = em.includes('next_open');

    const sl = ss.sl_value || [0.5, 5.0];
    document.getElementById('opt-sl-min').value = sl[0];
    document.getElementById('opt-sl-max').value = sl[1];

    const ts = ss.trailing_stop_value || [0.5, 3.0];
    document.getElementById('opt-ts-min').value = ts[0];
    document.getElementById('opt-ts-max').value = ts[1];

    const trig = ss.ts_trigger_value || [0.5, 3.0];
    document.getElementById('opt-trig-min').value = trig[0];
    document.getElementById('opt-trig-max').value = trig[1];

    const atr = ss.atr_length || [7, 21];
    document.getElementById('opt-atr-min').value = atr[0];
    document.getElementById('opt-atr-max').value = atr[1];
}

async function saveOptunaConfig() {
    const entryModes = [];
    if (document.getElementById('opt-em-close').checked) entryModes.push('close');
    if (document.getElementById('opt-em-next-open').checked) entryModes.push('next_open');
    if (entryModes.length === 0) entryModes.push('close');

    const cfg = {
        train_split: parseFloat(document.getElementById('opt-train-split').value),
        n_trials_stage_a: parseInt(document.getElementById('opt-trials-a').value),
        n_trials_stage_b: parseInt(document.getElementById('opt-trials-b').value),
        top_k_patterns: parseInt(document.getElementById('opt-top-k').value),
        constraints: {
            min_trades_per_day: parseFloat(document.getElementById('opt-min-trades-day').value),
            max_drawdown_pct: parseFloat(document.getElementById('opt-max-dd').value),
        },
        search_space: {
            entry_mode: entryModes,
            sl_value: [parseFloat(document.getElementById('opt-sl-min').value), parseFloat(document.getElementById('opt-sl-max').value)],
            trailing_stop_value: [parseFloat(document.getElementById('opt-ts-min').value), parseFloat(document.getElementById('opt-ts-max').value)],
            ts_trigger_value: [parseFloat(document.getElementById('opt-trig-min').value), parseFloat(document.getElementById('opt-trig-max').value)],
            atr_length: [parseInt(document.getElementById('opt-atr-min').value), parseInt(document.getElementById('opt-atr-max').value)],
        }
    };

    await postData('/optuna_config', cfg);
    setStatus('Optuna Configuration Saved!', 'success');
}

function _formatRunLabel(run) {
    if (!run) return '-';
    return `${run.ended_at} (${run.dir})`;
}

async function loadOptunaRunHistory(selectedDir = null, autoLoad = false) {
    const sel = document.getElementById('optuna-run-select');
    if (!sel) return;

    try {
        const data = await fetchData('/optuna_runs');
        const runs = Array.isArray(data.runs) ? data.runs : [];
        _optunaRuns = runs;

        sel.innerHTML = '';
        if (runs.length === 0) {
            const opt = document.createElement('option');
            opt.value = '';
            opt.textContent = 'No Optuna runs found';
            sel.appendChild(opt);
            return;
        }

        runs.forEach(r => {
            const opt = document.createElement('option');
            opt.value = r.dir;
            opt.textContent = _formatRunLabel(r);
            sel.appendChild(opt);
        });

        const desired = selectedDir && runs.some(r => r.dir === selectedDir)
            ? selectedDir
            : runs[0].dir;
        sel.value = desired;

        if (autoLoad && desired) {
            await loadOptunaResults(desired);
        }
    } catch (err) {
        console.error('Failed to load Optuna run history:', err);
        sel.innerHTML = '';
        const opt = document.createElement('option');
        opt.value = '';
        opt.textContent = 'Failed to load run history';
        sel.appendChild(opt);
    }
}

async function onOptunaRunSelected() {
    const sel = document.getElementById('optuna-run-select');
    if (!sel || !sel.value) return;
    await loadOptunaResults(sel.value);
}

// Data
async function loadFiles() {
    const data = await fetchData('/data/files');
    const list = document.getElementById('file-list');
    if (!list) return;
    list.innerHTML = '';
    const invalidFiles = data.invalid_files || {};
    
    data.files.forEach(f => {
        const isInvalid = Object.prototype.hasOwnProperty.call(invalidFiles, f);
        const item = document.createElement('div');
        item.className = 'nav-item';
        item.style.justifyContent = 'space-between';
        if (!isInvalid) {
            item.onclick = () => selectFile(f);
        } else {
            item.style.cursor = 'not-allowed';
            item.title = invalidFiles[f] || 'Invalid file format';
        }

        const left = document.createElement('span');
        left.innerHTML = `<i class="fas fa-file-csv"></i> ${f}`;
        if (isInvalid) {
            left.style.color = 'var(--error)';
            left.style.fontWeight = '700';
        }

        const right = document.createElement('div');
        right.style.display = 'flex';
        right.style.alignItems = 'center';
        right.style.gap = '8px';

        if (isInvalid) {
            const invalidBadge = document.createElement('span');
            invalidBadge.className = 'metric-label';
            invalidBadge.style.color = 'var(--error)';
            invalidBadge.textContent = 'Invalid';
            right.appendChild(invalidBadge);
        }

        if (f === data.last_file) {
            const activeBadge = document.createElement('span');
            activeBadge.className = 'metric-label';
            activeBadge.style.color = 'var(--success)';
            activeBadge.textContent = 'Active';
            right.appendChild(activeBadge);
        }

        const delBtn = document.createElement('button');
        delBtn.className = 'btn btn-secondary';
        delBtn.style.padding = '4px 8px';
        delBtn.style.fontSize = '0.75rem';
        delBtn.innerHTML = '<i class="fas fa-trash"></i> Delete';
        delBtn.onclick = (e) => {
            e.stopPropagation();
            deleteFile(f);
        };
        right.appendChild(delBtn);

        item.appendChild(left);
        item.appendChild(right);
        list.appendChild(item);
    });
    
    if (data.last_file) {
        document.getElementById('active-file').innerText = `Active: ${data.last_file}`;
        const optLabel = document.getElementById('mode-opt-file');
        const backLabel = document.getElementById('mode-back-file');
        if (optLabel) optLabel.textContent = data.last_file;
        if (backLabel) backLabel.textContent = data.last_file;
        analyzeFile(data.last_file);
    } else {
        const activeFileLabel = document.getElementById('active-file');
        if (activeFileLabel) activeFileLabel.innerText = 'Active: Ingen fil vald';
        const optLabel = document.getElementById('mode-opt-file');
        const backLabel = document.getElementById('mode-back-file');
        if (optLabel) optLabel.textContent = 'Ingen fil vald';
        if (backLabel) backLabel.textContent = 'Ingen fil vald';
    }
}

async function deleteFile(filename) {
    if (!confirm(`Delete file "${filename}"?`)) return;
    try {
        const res = await fetch(`${API_BASE}/data/delete/${encodeURIComponent(filename)}`, {
            method: 'DELETE'
        });
        const data = await res.json();
        if (!res.ok || data.status !== 'success') {
            setStatus(`Failed to delete file: ${data.error || 'Unknown error'}`, 'error');
            return;
        }

        if (_basename(_currentDataPath) === filename) {
            _currentDataPath = 'data';
            _currentResultsDir = null;
            const optLabel = document.getElementById('mode-opt-file');
            const backLabel = document.getElementById('mode-back-file');
            if (optLabel) optLabel.textContent = 'Ingen fil vald';
            if (backLabel) backLabel.textContent = 'Ingen fil vald';
            const activeFileLabel = document.getElementById('active-file');
            if (activeFileLabel) activeFileLabel.innerText = 'Active: Ingen fil vald';
            const analysis = document.getElementById('file-analysis');
            if (analysis) analysis.innerHTML = '';
        }

        await loadFiles();
        setStatus(`Deleted ${filename}`, 'success');
    } catch (err) {
        setStatus(`Failed to delete file: ${err.message}`, 'error');
    }
}

async function analyzeFile(filename) {
    const analysis = await fetchData(`/data/analyze/${filename}`);
    const container = document.getElementById('file-analysis');
    if (!container) return;
    
    if (analysis.valid) {
        container.innerHTML = `
            <div class="card" style="border-left: 4px solid var(--success)">
                <h4 style="color: var(--success); margin-bottom: 10px;">
                    <i class="fas fa-check-circle"></i> File Verified
                </h4>
                <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 10px; font-size: 0.85rem;">
                    <div><strong>Rows:</strong> ${analysis.rows}</div>
                    <div><strong>Interval:</strong> ${analysis.timeframe}</div>
                    <div><strong>Start:</strong> ${analysis.start}</div>
                    <div><strong>End:</strong> ${analysis.end}</div>
                    <div><strong>Price Range:</strong> ${analysis.price_range}</div>
                    <div><strong>Issues:</strong> ${analysis.has_nans ? 'Contains NaNs' : 'Clean'}</div>
                </div>
            </div>
        `;
    } else {
        container.innerHTML = `
            <div class="card" style="border-left: 4px solid var(--error)">
                <h4 style="color: var(--error)">
                    <i class="fas fa-exclamation-triangle"></i> Invalid Format
                </h4>
                <p style="font-size: 0.85rem; margin-top: 5px;">${analysis.error}</p>
            </div>
        `;
    }

    return analysis;
}

async function selectFile(filename) {
    const res = await postData('/data/select', { filename });
    if (res.status !== 'success') {
        setStatus(`Failed to select file: ${res.error || 'Unknown error'}`, 'error');
        return;
    }
    _currentDataPath = res.data_path || `data/${filename}`;
    _currentResultsDir = null;
    
    // Update local storage and UI
    document.getElementById('active-file').innerText = `Active: ${filename}`;
    const optLabel = document.getElementById('mode-opt-file');
    const backLabel = document.getElementById('mode-back-file');
    if (optLabel) optLabel.textContent = filename;
    if (backLabel) backLabel.textContent = filename;
    analyzeFile(filename);
    loadFiles(); // Refresh list to show 'Active' label
    setStatus(`Selected ${filename}`, 'success');
}

async function uploadFile() {
    const fileInput = document.getElementById('csv-upload');
    if (!fileInput.files[0]) return;
    
    const formData = new FormData();
    formData.append('file', fileInput.files[0]);
    
    setStatus('Uploading...', 'info');
    const res = await fetch(`${API_BASE}/data/upload`, {
        method: 'POST',
        body: formData
    });
    const data = await res.json();
    
    if (data.status === 'success') {
        setStatus('Upload Complete', 'success');
        loadFiles();
    }
}

// Trades & Logging
async function loadTrades() {
    try {
        const endpoint = await _buildTradesEndpoint();
        const trades = await fetchData(endpoint);
        if (trades && trades.error) {
            setStatus(trades.error, 'error');
            return;
        }
        const tbody = document.querySelector('#log-table tbody');
        if (!tbody) return;
        tbody.innerHTML = '';
        
        if (trades.length === 0) {
            tbody.innerHTML = '<tr><td colspan="8" style="text-align: center;">No trades found in latest run.</td></tr>';
            return;
        }

        trades.forEach(t => {
            const tr = document.createElement('tr');
            tr.onclick = () => openTradeDetail(t);
            tr.style.cursor = 'pointer';
            
            const netPnl = typeof t.net_pnl === 'number' ? t.net_pnl : 0;
            const entryPrice = typeof t.entry_price === 'number' ? t.entry_price : 0;
            const exitPrice = typeof t.exit_price === 'number' ? t.exit_price : null;
            const side = t.side || 'long';
            const sign = side === 'short' ? -1 : 1;
            const pnlPct = (exitPrice !== null && entryPrice !== 0)
                ? sign * ((exitPrice - entryPrice) / entryPrice) * 100
                : 0;

            const pnlColor = netPnl > 0 ? 'var(--success)' : (netPnl < 0 ? 'var(--error)' : 'var(--text-primary)');
            const sideColor = side === 'long' ? 'var(--success)' : 'var(--error)';

            tr.innerHTML = `
                <td style="color: ${sideColor}; font-weight: 600;">${side.toUpperCase()}</td>
                <td>${t.entry_time}</td>
                <td>${entryPrice.toFixed(2)}</td>
                <td>${t.exit_time || '-'}</td>
                <td>${exitPrice !== null ? exitPrice.toFixed(2) : '-'}</td>
                <td>${t.exit_reason || 'Open'}</td>
                <td style="color: ${pnlColor}; font-weight: bold;">${netPnl.toFixed(2)}</td>
                <td style="color: ${pnlColor}; font-weight: bold;">${pnlPct.toFixed(2)}%</td>
            `;
            tbody.appendChild(tr);
        });
        setStatus(`Loaded ${trades.length} trades`, 'success');
    } catch (err) {
        console.error('Failed to load trades:', err);
        setStatus('Failed to load trade log', 'error');
    }
}

// Chart instance handled by Plotly now

let _currentTrade = null;

async function openTradeDetail(trade) {
    _currentTrade = trade;
    document.getElementById('trade-modal').classList.remove('hidden');
    document.getElementById('position-details-container').classList.add('hidden');
    document.getElementById('position-details-container').innerHTML = '';
    
    // Display summary info
    document.getElementById('modal-entry-info').innerText = `Time: ${trade.entry_time}\nPrice: ${trade.entry_price.toFixed(2)}\nVolume: ${trade.entry_volume.toFixed(4)}`;
    document.getElementById('modal-exit-info').innerText = `Time: ${trade.exit_time || 'N/A'}\nPrice: ${trade.exit_price ? trade.exit_price.toFixed(2) : 'N/A'}\nReason: ${trade.exit_reason || 'N/A'}`;
    
    const pnlPercent = trade.pnl_percent || 0;
    const pnlColor = trade.net_pnl > 0 ? 'var(--success)' : (trade.net_pnl < 0 ? 'var(--error)' : '#adbac7');
    document.getElementById('modal-result-info').innerHTML = `${trade.net_pnl.toFixed(2)} <span style="font-size:0.8em; color:#adbac7">(${pnlPercent.toFixed(2)}%)</span>`;
    document.getElementById('modal-result-info').style.color = pnlColor;

    // Load and render chart
    let filename = trade.data_file;
    if (!filename) {
        // Fallback for older runs
        const dataPath = (await fetchData('/config')).data_path;
        filename = dataPath.split('/').pop().split('\\').pop();
    }
    
    const exitParam = trade.exit_time ? `&end=${encodeURIComponent(trade.exit_time)}` : '';
    const bars = await fetchData(`/data/range?filename=${encodeURIComponent(filename)}&start=${encodeURIComponent(trade.entry_time)}${exitParam}&padding=40`);
    if (!bars || bars.length === 0 || bars.error) {
        const msg = bars && bars.error ? bars.error : "No data found for this period.";
        document.getElementById('trade-chart').innerHTML = `<div style="display:flex; flex-direction:column; align-items:center; justify-content:center; height:100%; color:var(--error); padding: 20px; text-align:center;">
            <i class="fas fa-exclamation-circle" style="font-size: 2rem; margin-bottom: 10px;"></i>
            <div>${msg}</div>
        </div>`;
        return;
    }
    
    // Safety delay to ensure modal is rendered and dimensions are valid
    setTimeout(() => {
        renderTradeChart(bars, trade);
    }, 400);
}

function renderTradeChart(bars, trade) {
    const container = document.getElementById('trade-chart');
    container.innerHTML = '';
    
    if (typeof Plotly === 'undefined') {
        container.innerHTML = `<div style="display:flex; align-items:center; justify-content:center; height:100%; color:var(--error)">Plotly failed to load. Please check internet connection.</div>`;
        return;
    }

    // 1. Prepare Data
    // Format: "MM-DD HH:mm" for better readability on categorical axis
    const times = bars.map(b => b.time.replace('T', ' ').substring(5, 16));
    const opens = bars.map(b => b.open);
    const highs = bars.map(b => b.high);
    const lows = bars.map(b => b.low);
    const closes = bars.map(b => b.close);

    // Helper to find closest bar for marker
    const findExactBarStr = (targetTimeStr) => {
        if (!targetTimeStr) return null;
        const targetTs = new Date(targetTimeStr).getTime();
        let closestIdx = 0;
        let minDiff = Infinity;
        
        bars.forEach((b, i) => {
            const diff = Math.abs(new Date(b.time).getTime() - targetTs);
            if (diff < minDiff) {
                minDiff = diff;
                closestIdx = i;
            }
        });
        
        // If the closest bar is more than 1 hour away, it's probably not the right match
        if (minDiff > 3600000) return null;
        return times[closestIdx];
    };

    const trace = {
        x: times,
        open: opens,
        high: highs,
        low: lows,
        close: closes,
        type: 'candlestick',
        xaxis: 'x',
        yaxis: 'y',
        increasing: { line: { color: '#3fb950' }, fillcolor: '#3fb950' },
        decreasing: { line: { color: '#f85149' }, fillcolor: '#f85149' },
        name: 'Price'
    };

    const traces = [trace];

    // Robust index finder helper
    const findIdx = (targetTimeStr) => {
        if (!targetTimeStr) return -1;
        const targetTs = new Date(targetTimeStr).getTime();
        let closestIdx = -1;
        let minDiff = Infinity;
        for (let j = 0; j < bars.length; j++) {
            const diff = Math.abs(new Date(bars[j].time).getTime() - targetTs);
            if (diff < minDiff) {
                minDiff = diff;
                closestIdx = j;
            }
        }
        return minDiff < 600000 ? closestIdx : -1;
    };

    // Trailing SL History Trace
    if (trade.sl_history && Array.isArray(trade.sl_history) && trade.sl_history.length > 0) {
        // Use proximity search for entry index
        const entryIdx = findIdx(trade.entry_time);
        
        if (entryIdx !== -1) {
            const slX = [];
            const slY = [];
            trade.sl_history.forEach((val, i) => {
                const barIdx = entryIdx + i;
                if (barIdx < times.length) {
                    slX.push(times[barIdx]);
                    slY.push(val);
                }
            });
            
            if (slX.length > 0) {
                traces.push({
                    x: slX,
                    y: slY,
                    type: 'scatter',
                    mode: 'lines',
                    name: 'Trailing SL',
                    line: {
                        color: '#f85149',
                        width: 1.5,
                        shape: 'hv'
                    }
                });
            }
        }
    }
    // 2. Add Annotations and Shapes for Entry/Exit/Levels
    const annotations = [];
    const shapes = [];
    
    // Entry Marker
    const entryLabel = findExactBarStr(trade.entry_time);
    if (entryLabel) {
        annotations.push({
            x: entryLabel,
            y: trade.entry_price,
            xref: 'x', yref: 'y',
            text: 'ENTRY',
            showarrow: true, arrowhead: 2, ax: 0, ay: 35,
            bgcolor: '#58a6ff', bordercolor: '#58a6ff',
            font: { color: 'white', size: 10 }
        });
    }

    // Initial SL Line
    if (trade.initial_sl) {
        shapes.push({
            type: 'line',
            x0: 0, x1: 1, xref: 'paper',
            y0: trade.initial_sl, y1: trade.initial_sl, yref: 'y',
            line: { color: '#f85149', width: 1, dash: 'dash' }
        });
        annotations.push({
            x: 0, y: trade.initial_sl, xref: 'paper', yref: 'y',
            text: 'Initial SL', showarrow: false, xanchor: 'left', yanchor: 'top',
            font: { color: '#f85149', size: 9 }
        });
    }

    // Initial TP Line (since it doesn't move)
    if (trade.initial_tp != null) {
        shapes.push({
            type: 'line',
            x0: 0, x1: 1, xref: 'paper',
            y0: trade.initial_tp, y1: trade.initial_tp, yref: 'y',
            line: { color: '#3fb950', width: 1, dash: 'dash' }
        });
        annotations.push({
            x: 0, y: trade.initial_tp, xref: 'paper', yref: 'y',
            text: 'TP', showarrow: false, xanchor: 'left', yanchor: 'bottom',
            font: { color: '#3fb950', size: 9 }
        });
    }

    if (trade.exit_time) {
        const exitLabel = findExactBarStr(trade.exit_time);
        if (exitLabel) {
            annotations.push({
                x: exitLabel,
                y: trade.exit_price,
                xref: 'x', yref: 'y',
                text: 'EXIT',
                showarrow: true, arrowhead: 2, ax: 0, ay: -35,
                bgcolor: '#f85149', bordercolor: '#f85149',
                font: { color: 'white', size: 10 }
            });
        }
    }

    const layout = {
        dragmode: 'zoom',
        margin: { r: 10, t: 10, b: 80, l: 60 },
        showlegend: true,
        legend: { font: { color: '#adbac7', size: 10 }, bgcolor: 'rgba(0,0,0,0)' },
        xaxis: {
            autorange: true,
            title: '',
            type: 'category',
            gridcolor: '#1c2128',
            tickcolor: '#adbac7',
            font: { color: '#adbac7', size: 10 },
            rangeslider: { visible: false },
            tickangle: -45,
            nticks: 20
        },
        yaxis: {
            autorange: true,
            title: 'Price',
            type: 'linear',
            gridcolor: '#1c2128',
            tickcolor: '#adbac7',
            font: { color: '#adbac7' }
        },
        paper_bgcolor: '#0b0e14',
        plot_bgcolor: '#0b0e14',
        annotations: annotations,
        shapes: shapes
    };

    const config = {
        responsive: true,
        displayModeBar: false
    };

    Plotly.newPlot(container, traces, layout, config);
}

function closeModal() {
    document.getElementById('trade-chart').innerHTML = '';
    document.getElementById('position-details-container').classList.add('hidden');
    document.getElementById('position-details-container').innerHTML = '';
    document.getElementById('trade-modal').classList.add('hidden');
    _currentTrade = null;
    chart = null;
}

function togglePositionDetails() {
    const container = document.getElementById('position-details-container');
    if (!container.classList.contains('hidden')) {
        container.classList.add('hidden');
        return;
    }
    container.classList.remove('hidden');

    const trade = _currentTrade;
    if (!trade || !trade.bar_log || trade.bar_log.length === 0) {
        container.innerHTML = '<div style="padding:15px; color:#adbac7;">No bar log data. Re-run the backtest to generate position details.</div>';
        return;
    }

    const ep = trade.entry_price;
    const isl = trade.initial_sl;
    const itp = trade.initial_tp;
    const tsTrig = trade.ts_trigger_price;

    let html = '<table style="width:100%; border-collapse:collapse; font-size:0.8rem; font-family:monospace;">';
    html += '<thead><tr style="background:var(--bg-deep); position:sticky; top:0;">';
    html += '<th style="padding:6px 8px; text-align:left; border-bottom:1px solid var(--border);">Time</th>';
    html += '<th style="padding:6px 8px; text-align:right; border-bottom:1px solid var(--border);">Open</th>';
    html += '<th style="padding:6px 8px; text-align:right; border-bottom:1px solid var(--border);">High</th>';
    html += '<th style="padding:6px 8px; text-align:right; border-bottom:1px solid var(--border);">Low</th>';
    html += '<th style="padding:6px 8px; text-align:right; border-bottom:1px solid var(--border);">Close</th>';
    html += '<th style="padding:6px 8px; text-align:right; border-bottom:1px solid var(--border); color:#58a6ff;">Entry</th>';
    html += '<th style="padding:6px 8px; text-align:right; border-bottom:1px solid var(--border); color:#3fb950;">TP</th>';
    html += '<th style="padding:6px 8px; text-align:right; border-bottom:1px solid var(--border); color:#f85149;">Initial SL</th>';
    html += '<th style="padding:6px 8px; text-align:right; border-bottom:1px solid var(--border); color:#d29922;">TS Trigger</th>';
    html += '<th style="padding:6px 8px; text-align:right; border-bottom:1px solid var(--border); color:#f47067;">Current SL</th>';
    html += '</tr></thead><tbody>';

    trade.bar_log.forEach((bar, i) => {
        const slChanged = i > 0 && bar.current_sl !== trade.bar_log[i - 1].current_sl;
        const isExit = i === trade.bar_log.length - 1 && trade.exit_reason;
        const rowBg = isExit ? 'rgba(248,81,73,0.1)' : (i % 2 === 0 ? 'transparent' : 'rgba(255,255,255,0.02)');
        const slStyle = slChanged ? 'color:#f47067; font-weight:bold;' : 'color:#f47067;';

        const timeStr = bar.time.substring(0, 19);
        html += `<tr style="background:${rowBg};">`;
        html += `<td style="padding:4px 8px; border-bottom:1px solid var(--border);">${timeStr}</td>`;
        html += `<td style="padding:4px 8px; text-align:right; border-bottom:1px solid var(--border);">${bar.open.toFixed(2)}</td>`;
        html += `<td style="padding:4px 8px; text-align:right; border-bottom:1px solid var(--border);">${bar.high.toFixed(2)}</td>`;
        html += `<td style="padding:4px 8px; text-align:right; border-bottom:1px solid var(--border);">${bar.low.toFixed(2)}</td>`;
        html += `<td style="padding:4px 8px; text-align:right; border-bottom:1px solid var(--border);">${bar.close.toFixed(2)}</td>`;
        html += `<td style="padding:4px 8px; text-align:right; border-bottom:1px solid var(--border); color:#58a6ff;">${ep.toFixed(2)}</td>`;
        html += `<td style="padding:4px 8px; text-align:right; border-bottom:1px solid var(--border); color:#3fb950;">${itp != null ? itp.toFixed(2) : 'N/A'}</td>`;
        html += `<td style="padding:4px 8px; text-align:right; border-bottom:1px solid var(--border); color:#f85149;">${isl.toFixed(2)}</td>`;
        html += `<td style="padding:4px 8px; text-align:right; border-bottom:1px solid var(--border); color:#d29922;">${tsTrig != null ? tsTrig.toFixed(2) : 'N/A'}</td>`;
        html += `<td style="padding:4px 8px; text-align:right; border-bottom:1px solid var(--border); ${slStyle}">${bar.current_sl.toFixed(2)}</td>`;
        html += '</tr>';
    });

    html += '</tbody></table>';
    container.innerHTML = html;
}

function resetChartZoom() {
    const container = document.getElementById('trade-chart');
    if (typeof Plotly !== 'undefined') {
        Plotly.relayout(container, {
            'xaxis.autorange': true,
            'yaxis.autorange': true
        });
    }
}

// Tasks
async function runTask(task) {
    setStatus(`Running ${task}...`, 'info');

    // Clear old results immediately so stale data is never shown
    if (task === 'backtest') {
        document.getElementById('results-summary-container').innerHTML = '<p style="color:var(--accent);">Running backtest...</p>';
        document.getElementById('equity-chart').innerHTML = '';
        document.getElementById('long-metrics-table').innerHTML = '';
        document.getElementById('short-metrics-table').innerHTML = '';
        const tbody = document.querySelector('#log-table tbody');
        if (tbody) tbody.innerHTML = '<tr><td colspan="8" style="text-align:center; color:var(--accent);">Running...</td></tr>';
    }

    const res = await postData(`/run/${task}`, {});

    if (res.status === 'success') {
        if (task === 'backtest') {
            const ranOn = (res.stdout || '').split('\n').find(line => line.startsWith('Running backtest on:'));
            if (ranOn) {
                setStatus(`BACKTEST Completed (${ranOn.replace('Running backtest on: ', '')})`, 'success');
            } else {
                setStatus(`${task.toUpperCase()} Completed`, 'success');
            }
        } else {
            setStatus(`${task.toUpperCase()} Completed`, 'success');
        }
        if (task === 'backtest') {
            if (res.latest_results) {
                _currentResultsDir = res.latest_results.dir;
            }
            await loadResultsPage();
            await loadTrades();
        } else if (task === 'optuna_optimize' && res.latest_results) {
            await loadOptunaRunHistory(res.latest_results.dir, false);
            await loadOptunaResults(res.latest_results.dir);
        } else {
            loadLatestResults(res.latest_results);
        }
    } else {
        setStatus(`Error: ${res.stderr || 'Unknown error'}`, 'error');
        console.error(res.stderr);
    }
}

function setStatus(msg, type) {
    const display = document.getElementById('status-display');
    display.innerText = msg;
    display.style.color = type === 'error' ? '#f85149' : (type === 'success' ? '#3fb950' : '#58a6ff');
}

// --- Optuna Results ---

async function loadOptunaResults(resultDir) {
    const container = document.getElementById('optuna-results-container');
    container.classList.remove('hidden');
    container.innerHTML = '<div class="card"><p>Loading optimization results...</p></div>';

    try {
        const data = await fetchData(`/optuna_results?dir=${encodeURIComponent(resultDir)}`);
        if (data.error) {
            container.innerHTML = `<div class="card" style="border-left:4px solid var(--error)"><p style="color:var(--error)">${data.error}</p></div>`;
            return;
        }

        let html = '';

        // Best Config Summary
        const cfg = data.best_config;
        const strat = cfg?.strategy || {};
        const fmtVal = (v, dec=3) => v != null ? Number(v).toFixed(dec) : '-';

        // Build indicator details HTML
        let indicatorSummary = 'None';
        let indicatorDetailsHtml = '';
        const filters = strat.indicator_filters || [];
        if (filters.length > 0) {
            indicatorSummary = filters.map(f => f.name).join(', ');
            indicatorDetailsHtml = filters.map((f, i) => {
                const paramRows = Object.entries(f.params || {}).map(([k, v]) =>
                    `<tr><td style="padding:3px 10px; color:var(--text-primary);">${k}</td><td style="padding:3px 10px;">${typeof v === 'number' ? Number(v).toFixed(v % 1 === 0 ? 0 : 2) : v}</td></tr>`
                ).join('');
                const threshRow = f.threshold != null
                    ? `<tr><td style="padding:3px 10px; color:var(--text-primary);">threshold</td><td style="padding:3px 10px;">${Number(f.threshold).toFixed(2)}</td></tr>`
                    : '';
                return `<div style="background:var(--bg-deep); border-radius:6px; padding:12px; ${i > 0 ? 'margin-top:8px;' : ''}">
                    <div style="font-weight:600; margin-bottom:6px;">${f.name} <span style="color:var(--text-primary); font-weight:400;">&mdash; ${(f.condition || '').replace(/_/g, ' ')}</span></div>
                    <table style="font-size:0.85rem;">${paramRows}${threshRow}</table>
                </div>`;
            }).join('');
        }

        html += `<div class="card" style="border-left:4px solid var(--accent)">
            <h3><i class="fas fa-trophy" style="color:#d29922"></i> Best Configuration</h3>
            <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(180px,1fr)); gap:12px; margin-top:12px; font-size:0.9rem;">
                <div><strong>Pattern:</strong> ${strat.pattern_name || '-'}</div>
                <div><strong>Entry Mode:</strong> ${cfg?.entry_mode || '-'}</div>
                <div><strong>ATR Length:</strong> ${strat.atr_length || '-'} bars</div>
                <div><strong>Indicators:</strong> ${indicatorSummary}</div>
            </div>
            <div style="display:flex; gap:12px; margin-top:16px; flex-wrap:wrap;">
                <button class="btn btn-primary" onclick="applyBestConfig('${resultDir}')">
                    <i class="fas fa-check"></i> Apply Best Config
                </button>
                <button class="btn btn-secondary" onclick="applyAndRunBacktest('${resultDir}')">
                    <i class="fas fa-play"></i> Apply & Run Backtest
                </button>
                <button class="btn btn-secondary" onclick="toggleBestConfigDetails()">
                    <i class="fas fa-search-plus"></i> View Details
                </button>
            </div>
            <div id="best-config-details" class="hidden" style="margin-top:16px; border-top:1px solid var(--border); padding-top:16px;">
                <div style="display:grid; grid-template-columns:1fr 1fr; gap:16px;">
                    <div>
                        <h4 style="margin-bottom:10px; font-size:0.9rem; color:var(--text-primary);">Stop Loss & Trailing</h4>
                        <table style="font-size:0.85rem; width:100%;">
                            <tr><td style="padding:3px 10px; color:var(--text-primary);">SL Type</td><td style="padding:3px 10px;">${strat.sl_type || '-'}</td></tr>
                            <tr><td style="padding:3px 10px; color:var(--text-primary);">SL Value</td><td style="padding:3px 10px;">${fmtVal(strat.sl_value)} ATR</td></tr>
                            <tr><td style="padding:3px 10px; color:var(--text-primary);">TP Type</td><td style="padding:3px 10px;">${strat.tp_type || '-'}</td></tr>
                            <tr><td style="padding:3px 10px; color:var(--text-primary);">TP Value</td><td style="padding:3px 10px;">${fmtVal(strat.tp_value)}</td></tr>
                            <tr><td style="padding:3px 10px; color:var(--text-primary);">Trailing Stop Type</td><td style="padding:3px 10px;">${strat.trailing_stop_type || '-'}</td></tr>
                            <tr><td style="padding:3px 10px; color:var(--text-primary);">Trailing Stop Value</td><td style="padding:3px 10px;">${fmtVal(strat.trailing_stop_value)} ATR</td></tr>
                            <tr><td style="padding:3px 10px; color:var(--text-primary);">TS Trigger Type</td><td style="padding:3px 10px;">${strat.ts_trigger_type || '-'}</td></tr>
                            <tr><td style="padding:3px 10px; color:var(--text-primary);">TS Trigger Value</td><td style="padding:3px 10px;">${fmtVal(strat.ts_trigger_value)} ATR</td></tr>
                            <tr><td style="padding:3px 10px; color:var(--text-primary);">Time Stop</td><td style="padding:3px 10px;">${strat.time_stop_bars || 0} bars</td></tr>
                        </table>
                    </div>
                    <div>
                        <h4 style="margin-bottom:10px; font-size:0.9rem; color:var(--text-primary);">General</h4>
                        <table style="font-size:0.85rem; width:100%;">
                            <tr><td style="padding:3px 10px; color:var(--text-primary);">Risk per Trade</td><td style="padding:3px 10px;">${strat.risk_percent ?? 1.0}%</td></tr>
                            <tr><td style="padding:3px 10px; color:var(--text-primary);">Integer Shares</td><td style="padding:3px 10px;">${strat.integer_shares ? 'Yes' : 'No'}</td></tr>
                            <tr><td style="padding:3px 10px; color:var(--text-primary);">Trigger Rule</td><td style="padding:3px 10px;">${strat.trigger_rule || '-'}</td></tr>
                            <tr><td style="padding:3px 10px; color:var(--text-primary);">SL/TP Ambiguity</td><td style="padding:3px 10px;">${cfg?.sl_tp_ambiguity || '-'}</td></tr>
                            <tr><td style="padding:3px 10px; color:var(--text-primary);">Spread</td><td style="padding:3px 10px;">${cfg?.costs?.spread ?? '-'}</td></tr>
                            <tr><td style="padding:3px 10px; color:var(--text-primary);">Slippage</td><td style="padding:3px 10px;">${cfg?.costs?.slippage ?? '-'}</td></tr>
                            <tr><td style="padding:3px 10px; color:var(--text-primary);">Commission</td><td style="padding:3px 10px;">${cfg?.costs?.commission_per_side ?? '-'}</td></tr>
                        </table>
                    </div>
                </div>
                ${filters.length > 0 ? `
                <div style="margin-top:16px;">
                    <h4 style="margin-bottom:10px; font-size:0.9rem; color:var(--text-primary);">Indicator Filters (${filters.length})</h4>
                    ${indicatorDetailsHtml}
                </div>` : ''}
            </div>
        </div>`;

        // Eval Metrics
        const ev = data.eval_summary;
        if (ev) {
            const fmt = (v, dec=2) => v != null ? Number(v).toFixed(dec) : '-';
            const pctFmt = (v) => v != null ? (Number(v) * 100).toFixed(2) + '%' : '-';
            const profitColor = (ev.net_profit || 0) >= 0 ? 'var(--success)' : 'var(--error)';

            html += `<div class="card">
                <h3><i class="fas fa-chart-bar"></i> Holdout Evaluation</h3>
                <div class="dashboard-grid" style="grid-template-columns:repeat(auto-fit, minmax(160px,1fr)); margin-top:12px;">
                    <div class="metric-card">
                        <div class="metric-label">Net Profit</div>
                        <div class="metric-value" style="color:${profitColor}">${fmt(ev.net_profit)}</div>
                    </div>
                    <div class="metric-card">
                        <div class="metric-label">Trades</div>
                        <div class="metric-value">${ev.num_trades ?? '-'}</div>
                    </div>
                    <div class="metric-card">
                        <div class="metric-label">Win Rate</div>
                        <div class="metric-value">${pctFmt(ev.win_rate)}</div>
                    </div>
                    <div class="metric-card">
                        <div class="metric-label">Max Drawdown</div>
                        <div class="metric-value" style="color:var(--error)">${fmt(ev.max_drawdown_pct)}%</div>
                    </div>
                    <div class="metric-card">
                        <div class="metric-label">Profit Factor</div>
                        <div class="metric-value">${fmt(ev.profit_factor)}</div>
                    </div>
                    <div class="metric-card">
                        <div class="metric-label">Expectancy</div>
                        <div class="metric-value">${fmt(ev.expectancy)}</div>
                    </div>
                    <div class="metric-card">
                        <div class="metric-label">Long / Short</div>
                        <div class="metric-value">${ev.long_trades ?? 0} / ${ev.short_trades ?? 0}</div>
                    </div>
                    <div class="metric-card">
                        <div class="metric-label">Trades / Day</div>
                        <div class="metric-value">${fmt(ev.trades_per_trading_day)}</div>
                    </div>
                </div>
            </div>`;
        }

        // Trial Log (collapsible)
        const trials = data.trial_log;
        _optunaTrials = Array.isArray(trials) ? trials : [];
        _trialSort = { key: 'trial', dir: 'desc' };
        if (trials && trials.length > 0) {
            html += `<div class="card">
                <div style="display:flex; justify-content:space-between; align-items:center; cursor:pointer;" onclick="toggleTrialLog()">
                    <h3><i class="fas fa-list-ol"></i> Trial Log (${trials.length} trials)</h3>
                    <i class="fas fa-chevron-down" id="trial-log-chevron"></i>
                </div>
                <div id="trial-log-body" class="hidden" style="margin-top:12px; max-height:400px; overflow-y:auto;">
                    <table id="trial-log-table" style="width:100%; border-collapse:collapse; font-size:0.8rem;">
                        <thead><tr style="background:var(--bg-deep); position:sticky; top:0;">
                            <th data-sort-key="stage" onclick="sortTrialLogBy('stage')" style="padding:6px 8px; text-align:left; cursor:pointer;">Stage</th>
                            <th data-sort-key="trial" onclick="sortTrialLogBy('trial')" style="padding:6px 8px; text-align:right; cursor:pointer;">#</th>
                            <th data-sort-key="pattern" onclick="sortTrialLogBy('pattern')" style="padding:6px 8px; text-align:left; cursor:pointer;">Pattern</th>
                            <th data-sort-key="net_profit" onclick="sortTrialLogBy('net_profit')" style="padding:6px 8px; text-align:right; cursor:pointer;">Net Profit</th>
                            <th data-sort-key="num_trades" onclick="sortTrialLogBy('num_trades')" style="padding:6px 8px; text-align:right; cursor:pointer;">Trades</th>
                            <th data-sort-key="win_rate" onclick="sortTrialLogBy('win_rate')" style="padding:6px 8px; text-align:right; cursor:pointer;">Win Rate</th>
                            <th data-sort-key="constraint_pass" onclick="sortTrialLogBy('constraint_pass')" style="padding:6px 8px; text-align:center; cursor:pointer;">Pass</th>
                        </tr></thead>
                        <tbody id="trial-log-tbody"></tbody>
                    </table>
                </div>
            </div>`;
        }

        container.innerHTML = html;
        renderTrialLogRows();
        showSection('optimization');
    } catch (err) {
        console.error('Failed to load Optuna results:', err);
        container.innerHTML = `<div class="card" style="border-left:4px solid var(--error)"><p style="color:var(--error)">Failed to load results: ${err.message}</p></div>`;
    }
}

function toggleTrialLog() {
    const body = document.getElementById('trial-log-body');
    const chevron = document.getElementById('trial-log-chevron');
    body.classList.toggle('hidden');
    chevron.classList.toggle('fa-chevron-down');
    chevron.classList.toggle('fa-chevron-up');
}

function _getTrialSortValue(trial, key) {
    if (!trial) return null;
    if (key === 'stage') return (trial.stage || '').toLowerCase();
    if (key === 'trial') return trial.trial ?? null;
    if (key === 'pattern') return (trial.params?.pattern_name || '').toLowerCase();
    if (key === 'net_profit') return trial.net_profit ?? null;
    if (key === 'num_trades') return trial.num_trades ?? null;
    if (key === 'win_rate') return trial.win_rate ?? null;
    if (key === 'constraint_pass') return trial.constraint_pass ? 1 : 0;
    return null;
}

function _compareNullable(a, b) {
    const aNull = a === null || a === undefined || (typeof a === 'number' && Number.isNaN(a));
    const bNull = b === null || b === undefined || (typeof b === 'number' && Number.isNaN(b));
    if (aNull && bNull) return 0;
    if (aNull) return 1;
    if (bNull) return -1;
    if (typeof a === 'string' || typeof b === 'string') {
        return String(a).localeCompare(String(b));
    }
    return a < b ? -1 : (a > b ? 1 : 0);
}

function _sortedIndexedTrials() {
    const rows = _optunaTrials.map((t, originalIndex) => ({ trial: t, originalIndex }));
    const key = _trialSort?.key;
    const dir = _trialSort?.dir === 'asc' ? 1 : -1;
    if (!key) return rows;

    rows.sort((a, b) => {
        const av = _getTrialSortValue(a.trial, key);
        const bv = _getTrialSortValue(b.trial, key);
        return _compareNullable(av, bv) * dir;
    });
    return rows;
}

function _updateTrialSortHeaderIndicators() {
    const labels = {
        stage: 'Stage',
        trial: '#',
        pattern: 'Pattern',
        net_profit: 'Net Profit',
        num_trades: 'Trades',
        win_rate: 'Win Rate',
        constraint_pass: 'Pass'
    };
    const headers = document.querySelectorAll('#trial-log-table thead th[data-sort-key]');
    headers.forEach(th => {
        const key = th.dataset.sortKey;
        const label = labels[key] || key;
        const isActive = _trialSort && _trialSort.key === key;
        const arrow = isActive ? (_trialSort.dir === 'asc' ? ' ▲' : ' ▼') : '';
        th.textContent = label + arrow;
    });
}

function renderTrialLogRows() {
    const tbody = document.getElementById('trial-log-tbody');
    if (!tbody) return;

    const rows = _sortedIndexedTrials();
    tbody.innerHTML = rows.map(({ trial: t, originalIndex }) => {
        const pat = t.params?.pattern_name || '-';
        const np = t.net_profit != null ? Number(t.net_profit).toFixed(2) : (t.error ? 'ERR' : '-');
        const npColor = t.net_profit > 0 ? 'var(--success)' : (t.net_profit < 0 ? 'var(--error)' : '');
        const wr = t.win_rate != null ? (Number(t.win_rate) * 100).toFixed(1) + '%' : '-';
        const passIcon = t.constraint_pass ? '<i class="fas fa-check" style="color:var(--success)"></i>' : '<i class="fas fa-times" style="color:var(--error)"></i>';
        return `<tr style="border-bottom:1px solid var(--border); cursor:pointer;" onclick="openTrialDetailsModal(${originalIndex})" title="View trial settings">
            <td style="padding:4px 8px;">${t.stage || '-'}</td>
            <td style="padding:4px 8px; text-align:right;">${t.trial ?? '-'}</td>
            <td style="padding:4px 8px;">${pat}</td>
            <td style="padding:4px 8px; text-align:right; color:${npColor}">${np}</td>
            <td style="padding:4px 8px; text-align:right;">${t.num_trades ?? '-'}</td>
            <td style="padding:4px 8px; text-align:right;">${wr}</td>
            <td style="padding:4px 8px; text-align:center;">${passIcon}</td>
        </tr>`;
    }).join('');

    _updateTrialSortHeaderIndicators();
}

function sortTrialLogBy(key) {
    if (_trialSort.key === key) {
        _trialSort.dir = _trialSort.dir === 'asc' ? 'desc' : 'asc';
    } else {
        _trialSort.key = key;
        _trialSort.dir = (key === 'stage' || key === 'pattern') ? 'asc' : 'desc';
    }
    renderTrialLogRows();
}

function toggleBestConfigDetails() {
    const details = document.getElementById('best-config-details');
    if (!details) return;
    details.classList.toggle('hidden');
}

function formatTrialParamsForDisplay(params) {
    if (!params || typeof params !== 'object') return '<p style="color:var(--error);">No parameters found for this trial.</p>';

    const rows = [];
    Object.entries(params).forEach(([k, v]) => {
        let prettyVal = '-';
        if (v == null) {
            prettyVal = 'null';
        } else if (typeof v === 'object') {
            prettyVal = `<pre style="margin:0; white-space:pre-wrap; color:var(--text-bright);">${JSON.stringify(v, null, 2)}</pre>`;
        } else {
            prettyVal = String(v);
        }
        rows.push(`
            <tr>
                <td style="padding:8px; border-bottom:1px solid var(--border); width:220px; color:var(--text-primary);">${k}</td>
                <td style="padding:8px; border-bottom:1px solid var(--border); color:var(--text-bright);">${prettyVal}</td>
            </tr>
        `);
    });

    return `
        <table style="width:100%; border-collapse:collapse; font-size:0.85rem;">
            <thead>
                <tr style="background:var(--bg-deep);">
                    <th style="padding:8px; text-align:left;">Parameter</th>
                    <th style="padding:8px; text-align:left;">Value</th>
                </tr>
            </thead>
            <tbody>${rows.join('')}</tbody>
        </table>
    `;
}

function openTrialDetailsModal(trialIndex) {
    const trial = _optunaTrials[trialIndex];
    if (!trial) return;

    closeTrialDetailsModal();

    const passText = trial.constraint_pass ? 'PASS' : 'FAIL';
    const passColor = trial.constraint_pass ? 'var(--success)' : 'var(--error)';
    const trialTitle = `Trial #${trial.trial ?? '-'} (${trial.stage || '-'})`;

    const modal = document.createElement('div');
    modal.id = 'trial-details-modal';
    modal.className = 'modal';
    modal.innerHTML = `
        <div class="modal-content" style="max-width:900px;">
            <div class="modal-header">
                <div>
                    <h3 style="margin:0;">${trialTitle}</h3>
                    <div style="font-size:0.85rem; color:var(--text-primary); margin-top:4px;">
                        Pattern: ${trial.params?.pattern_name || '-'} |
                        Net Profit: ${trial.net_profit != null ? Number(trial.net_profit).toFixed(2) : '-'} |
                        Pass: <span style="color:${passColor}; font-weight:700;">${passText}</span>
                    </div>
                </div>
                <span class="close-modal" onclick="closeTrialDetailsModal()">&times;</span>
            </div>
            <div class="modal-body">
                <h4 style="margin-bottom:10px;">Settings and Hyperparameters</h4>
                <div style="max-height:420px; overflow-y:auto;">
                    ${formatTrialParamsForDisplay(trial.params)}
                </div>
                <div style="display:flex; gap:10px; margin-top:16px;">
                    <button class="btn btn-primary" onclick="applyTrialSettingsAndBacktest(${trialIndex})">
                        <i class="fas fa-play"></i> Apply settings and Backtest
                    </button>
                    <button class="btn btn-secondary" onclick="closeTrialDetailsModal()">
                        Close
                    </button>
                </div>
            </div>
        </div>
    `;

    modal.onclick = (e) => {
        if (e.target === modal) closeTrialDetailsModal();
    };
    document.body.appendChild(modal);
}

function closeTrialDetailsModal() {
    const modal = document.getElementById('trial-details-modal');
    if (modal) modal.remove();
}

function buildConfigFromTrial(baseConfig, trial) {
    const cfg = JSON.parse(JSON.stringify(baseConfig || {}));
    const params = trial?.params || {};
    cfg.strategy = cfg.strategy || {};
    cfg.costs = cfg.costs || {};

    cfg.entry_mode = params.entry_mode ?? cfg.entry_mode ?? 'next_open';
    cfg.gap_through_fill = params.gap_through_fill ?? cfg.gap_through_fill;
    cfg.commission_mode = params.commission_mode ?? cfg.commission_mode ?? 'per_unit';

    cfg.strategy.pattern_name = params.pattern_name ?? cfg.strategy.pattern_name;
    cfg.strategy.trigger_rule = params.trigger_rule ?? 'positive';
    cfg.strategy.sl_type = params.sl_type ?? 'atr';
    if (params.sl_value != null) cfg.strategy.sl_value = params.sl_value;
    cfg.strategy.tp_type = params.tp_type ?? cfg.strategy.tp_type ?? 'none';
    if (params.tp_value != null) {
        cfg.strategy.tp_value = params.tp_value;
    } else if (cfg.strategy.tp_type === 'none') {
        cfg.strategy.tp_value = null;
    }
    cfg.strategy.trailing_stop_type = params.trailing_stop_type ?? 'atr';
    if (params.trailing_stop_value != null) cfg.strategy.trailing_stop_value = params.trailing_stop_value;
    cfg.strategy.ts_trigger_type = params.ts_trigger_type ?? 'atr';
    if (params.ts_trigger_value != null) cfg.strategy.ts_trigger_value = params.ts_trigger_value;
    if (params.atr_length != null) cfg.strategy.atr_length = params.atr_length;
    cfg.strategy.risk_percent = params.risk_percent ?? 1.0;
    cfg.strategy.integer_shares = params.integer_shares ?? true;
    cfg.strategy.indicator_filters = params.indicator_filters ?? [];

    return cfg;
}

async function applyTrialSettingsAndBacktest(trialIndex) {
    const trial = _optunaTrials[trialIndex];
    if (!trial || !trial.params) {
        setStatus('This trial has no parameters to apply.', 'error');
        return;
    }

    try {
        setStatus('Applying trial settings...', 'info');
        const baseConfig = await fetchData('/config');
        const trialConfig = buildConfigFromTrial(baseConfig, trial);
        const saveRes = await postData('/config', trialConfig);
        if (saveRes.status !== 'success') {
            setStatus('Failed to save trial settings.', 'error');
            return;
        }

        closeTrialDetailsModal();
        await loadConfig();
        document.getElementById('optuna-results-container').classList.add('hidden');
        setStatus('Trial settings applied. Running backtest...', 'info');
        await runTask('backtest');
    } catch (err) {
        setStatus('Failed to apply trial settings: ' + err.message, 'error');
    }
}

async function applyBestConfig(resultDir) {
    setStatus('Applying best config...', 'info');
    try {
        const res = await postData('/apply_config', { source_dir: resultDir });
        if (res.status === 'success') {
            setStatus('Best config applied!', 'success');
            await loadConfig();
            showSection('optimization');
            openGeneralSetupModal();
        } else {
            setStatus('Failed to apply config: ' + (res.error || 'Unknown error'), 'error');
        }
    } catch (err) {
        setStatus('Failed to apply config: ' + err.message, 'error');
    }
}

async function applyAndRunBacktest(resultDir) {
    setStatus('Applying best config...', 'info');
    try {
        const res = await postData('/apply_config', { source_dir: resultDir });
        if (res.status === 'success') {
            await loadConfig();
            setStatus('Config applied. Running backtest...', 'info');
            document.getElementById('optuna-results-container').classList.add('hidden');
            await runTask('backtest');
        } else {
            setStatus('Failed to apply config: ' + (res.error || 'Unknown error'), 'error');
        }
    } catch (err) {
        setStatus('Failed: ' + err.message, 'error');
    }
}

function loadLatestResults(results) {
    if (!results) return;
    const container = document.getElementById('results-container');
    if (!container) return;
    container.innerHTML = `<h3>Latest Run: ${results.dir}</h3>`;
    
    const list = document.createElement('ul');
    results.files.forEach(f => {
        const li = document.createElement('li');
        li.style.margin = '10px 0';
        li.innerHTML = `<a href="${API_BASE}/results/${results.dir}/${f}" target="_blank" style="color: var(--accent); text-decoration: none;">
            <i class="fas fa-download"></i> ${f}
        </a>`;
        list.appendChild(li);
    });
    container.appendChild(list);
    showSection('backtest');
}

async function loadResultsPage() {
    try {
        const endpoint = await _buildTradesEndpoint();
        const trades = await fetchData(endpoint);
        if (trades && trades.error) {
            setStatus(trades.error, 'error');
            return;
        }
        const config = await fetchData('/config');
        
        if (trades.length === 0) {
            document.getElementById('results-summary-container').innerHTML = '<p>No trades found to analyze.</p>';
            document.getElementById('long-metrics-table').innerHTML = '';
            document.getElementById('short-metrics-table').innerHTML = '';
            document.getElementById('equity-chart').innerHTML = '';
            return;
        }

        const initialCapital = config.initial_capital || 100000;
        
        // 1. Calculate Summary Metrics
        const longTrades = trades.filter(t => t.side === 'long' || !t.side); // Fallback to long
        const shortTrades = trades.filter(t => t.side === 'short');
        
        const netProfit = trades.reduce((sum, t) => sum + (t.net_pnl || 0), 0);
        
        // Equity Curve Calculation
        let currentEquity = initialCapital;
        const equityData = [{
            time: trades[0].entry_time,
            equity: initialCapital
        }];
        
        let maxEquity = initialCapital;
        let maxDD = 0;
        
        trades.forEach(t => {
            currentEquity += (t.net_pnl || 0);
            maxEquity = Math.max(maxEquity, currentEquity);
            const dd = (maxEquity - currentEquity) / maxEquity;
            maxDD = Math.max(maxDD, dd);
            
            equityData.push({
                time: t.exit_time || t.entry_time,
                equity: currentEquity
            });
        });

        // 2. Render General Summary
        document.getElementById('results-summary-container').innerHTML = `
            <div class="metric-card">
                <div class="metric-label">Initial Deposit</div>
                <div class="metric-value">${initialCapital.toLocaleString()}</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Net Profit</div>
                <div class="metric-value" style="color: ${netProfit >= 0 ? 'var(--success)' : 'var(--error)'}">${Math.round(netProfit).toLocaleString()}</div>
                <div style="font-size: 0.85rem; color: var(--text-primary); margin-top: 4px;">
                    ${(() => {
                        const pctReturn = (netProfit / initialCapital) * 100;
                        const firstEntry = new Date(trades[0].entry_time);
                        const lastExit = new Date(trades[trades.length - 1].exit_time || trades[trades.length - 1].entry_time);
                        const tradingDaysMs = lastExit - firstEntry;
                        const tradingDays = Math.max(1, tradingDaysMs / (1000 * 60 * 60 * 24));
                        const annualizedPct = (Math.pow(1 + netProfit / initialCapital, 365 / tradingDays) - 1) * 100;
                        return `${pctReturn >= 0 ? '+' : ''}${pctReturn.toFixed(2)}% | Ann. ${annualizedPct >= 0 ? '+' : ''}${annualizedPct.toFixed(1)}%`;
                    })()}
                </div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Total number of trades</div>
                <div class="metric-value">${trades.length}</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Max Drawdown</div>
                <div class="metric-value" style="color: var(--error)">${(maxDD * 100).toFixed(2)}%</div>
            </div>
        `;

        // 3. Render Side-specific Metrics
        renderSideMetrics('long', longTrades, 'long-metrics-table', trades.length);
        renderSideMetrics('short', shortTrades, 'short-metrics-table', trades.length);

        // 4. Render Equity Chart
        renderEquityChart(equityData);

    } catch (err) {
        console.error('Failed to load results:', err);
        setStatus('Failed to load results', 'error');
    }
}

function renderSideMetrics(side, sideTrades, tableId, totalTrades) {
    const table = document.getElementById(tableId);
    if (!sideTrades.length) {
        table.innerHTML = '<tr><td colspan="2" style="text-align: center; padding: 20px;">Inga positioner hittades.</td></tr>';
        return;
    }

    const wins = sideTrades.filter(t => t.net_pnl > 0);
    const winRate = (wins.length / sideTrades.length) * 100;
    const avgProfitPercent = sideTrades.reduce((sum, t) => sum + (t.pnl_percent || 0), 0) / sideTrades.length;
    const largestWin = Math.max(...sideTrades.map(t => t.net_pnl));
    const largestLoss = Math.min(...sideTrades.map(t => t.net_pnl));

    table.innerHTML = `
        <tr><td class="label">${side.charAt(0).toUpperCase() + side.slice(1)} positions</td><td>${sideTrades.length} (${((sideTrades.length/totalTrades)*100).toFixed(1)}%)</td></tr>
        <tr><td class="label">${side.charAt(0).toUpperCase() + side.slice(1)} positions won</td><td>${wins.length} (${winRate.toFixed(1)}%)</td></tr>
        <tr><td class="label">Average profit (%)</td><td>${avgProfitPercent.toFixed(4)}%</td></tr>
        <tr><td class="label">Largest win</td><td style="color: var(--success)">${largestWin.toFixed(2)}</td></tr>
        <tr><td class="label">Largest loss</td><td style="color: var(--error)">${largestLoss.toFixed(2)}</td></tr>
    `;
}

function renderEquityChart(data) {
    const container = document.getElementById('equity-chart');
    container.innerHTML = '';
    
    const equities = data.map(d => d.equity);
    const minEq = Math.min(...equities);
    const maxEq = Math.max(...equities);
    const range = maxEq - minEq;
    const pad = range > 0 ? range * 0.1 : 1000;
    
    const trace = {
        x: data.map(d => d.time),
        y: equities,
        type: 'scatter',
        mode: 'lines',
        name: 'Equity',
        line: {
            color: '#58a6ff',
            width: 3,
            shape: 'hv' // Stepped line looks better for equity
        },
        fill: 'tonexty',
        fillcolor: 'rgba(88, 166, 255, 0.05)'
    };

    const layout = {
        margin: { r: 10, t: 10, b: 40, l: 80 },
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        xaxis: {
            gridcolor: '#30363d',
            tickcolor: '#adbac7',
            font: { color: '#adbac7', size: 10 },
            showgrid: true
        },
        yaxis: {
            gridcolor: '#30363d',
            tickcolor: '#adbac7',
            font: { color: '#adbac7', size: 10 },
            title: 'Capital',
            range: [minEq - pad, maxEq + pad],
            autorange: false,
            tickformat: ',.0f'
        },
        showlegend: false
    };

    const config = {
        responsive: true,
        displayModeBar: false
    };

    Plotly.newPlot(container, [trace], layout, config);
}

// Init
window.onload = () => {
    showSection('optimization');
    loadConfig();
    loadOptunaConfig();
    loadFiles();
    loadOptunaRunHistory(null, true);

    ['data-setup-modal', 'general-setup-modal', 'optuna-setup-modal'].forEach(id => {
        const modal = document.getElementById(id);
        if (!modal) return;
        modal.addEventListener('click', (e) => {
            if (e.target === modal) modal.classList.add('hidden');
        });
    });
};
