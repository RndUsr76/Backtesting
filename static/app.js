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
    return res.json();
}

// Navigation
function showSection(sectionId) {
    document.querySelectorAll('section').forEach(s => s.classList.add('hidden'));
    document.getElementById(`${sectionId}-section`).classList.remove('hidden');
    
    document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
    const activeNav = document.querySelector(`.nav-item[data-section="${sectionId}"]`);
    if (activeNav) activeNav.classList.add('active');

    if (sectionId === 'log') {
        loadTrades();
    }
    if (sectionId === 'results') {
        loadResultsPage();
    }
}

// Config
async function loadConfig() {
    const config = await fetchData('/config');
    const editor = document.getElementById('config-editor');
    editor.innerHTML = '';
    
    // Flat mapping for simple editor
    renderConfigFields(config, editor);
}

function renderConfigFields(obj, container, prefix = '') {
    for (const [key, value] of Object.entries(obj)) {
        if (typeof value === 'object' && value !== null && !Array.isArray(value)) {
            const fieldset = document.createElement('div');
            fieldset.innerHTML = `<h4 style="margin: 15px 0 10px; color: var(--accent);">${key.toUpperCase()}</h4>`;
            container.appendChild(fieldset);
            renderConfigFields(value, container, `${prefix}${key}.`);
        } else {
            const group = document.createElement('div');
            group.className = 'form-group';
            group.innerHTML = `
                <label>${prefix}${key}</label>
                <input type="text" data-key="${prefix}${key}" value="${value}">
            `;
            container.appendChild(group);
        }
    }
}

async function saveConfig() {
    const inputs = document.querySelectorAll('#config-editor input');
    const config = {};
    
    inputs.forEach(input => {
        const keyPath = input.getAttribute('data-key').split('.');
        let current = config;
        for (let i = 0; i < keyPath.length; i++) {
            const key = keyPath[i];
            if (i === keyPath.length - 1) {
                // Try to parse numbers
                const val = input.value;
                current[key] = isNaN(val) || val === '' ? val : parseFloat(val);
            } else {
                current[key] = current[key] || {};
                current = current[key];
            }
        }
    });
    
    await postData('/config', config);
    setStatus('Configuration Saved!', 'success');
}

// Data
async function loadFiles() {
    const data = await fetchData('/data/files');
    const list = document.getElementById('file-list');
    list.innerHTML = '';
    
    data.files.forEach(f => {
        const item = document.createElement('div');
        item.className = 'nav-item';
        item.style.justifyContent = 'space-between';
        item.onclick = () => selectFile(f);
        item.innerHTML = `
            <span><i class="fas fa-file-csv"></i> ${f}</span>
            ${f === data.last_file ? '<span class="metric-label" style="color: var(--success)">Active</span>' : ''}
        `;
        list.appendChild(item);
    });
    
    if (data.last_file) {
        document.getElementById('active-file').innerText = `Active: ${data.last_file}`;
        analyzeFile(data.last_file);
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
}

async function selectFile(filename) {
    const config = await fetchData('/config');
    config.data_path = `data/${filename}`; // Update path to be relative to root
    await postData('/config', config);
    
    // Update local storage and UI
    document.getElementById('active-file').innerText = `Active: ${filename}`;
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
        const trades = await fetchData('/results/latest/trades');
        const tbody = document.querySelector('#log-table tbody');
        if (!tbody) return;
        tbody.innerHTML = '';
        
        if (trades.length === 0) {
            tbody.innerHTML = '<tr><td colspan="6" style="text-align: center;">No trades found in latest run.</td></tr>';
            return;
        }

        trades.forEach(t => {
            const tr = document.createElement('tr');
            tr.onclick = () => openTradeDetail(t);
            tr.style.cursor = 'pointer';
            
            const netPnl = typeof t.net_pnl === 'number' ? t.net_pnl : 0;
            const entryPrice = typeof t.entry_price === 'number' ? t.entry_price : 0;
            const exitPrice = typeof t.exit_price === 'number' ? t.exit_price : null;
            
            const pnlColor = netPnl > 0 ? 'var(--success)' : (netPnl < 0 ? 'var(--error)' : 'var(--text-primary)');
            
            tr.innerHTML = `
                <td>${t.entry_time}</td>
                <td>${entryPrice.toFixed(2)}</td>
                <td>${t.exit_time || '-'}</td>
                <td>${exitPrice !== null ? exitPrice.toFixed(2) : '-'}</td>
                <td>${t.exit_reason || 'Open'}</td>
                <td style="color: ${pnlColor}; font-weight: bold;">${netPnl.toFixed(2)}</td>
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

async function openTradeDetail(trade) {
    document.getElementById('trade-modal').classList.remove('hidden');
    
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
        for (let j = 0; j < times.length; j++) {
            const diff = Math.abs(new Date(times[j]).getTime() - targetTs);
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
                        width: 2,
                        dash: 'dot',
                        shape: 'hv' // Step line looks realistic for SL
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

    // Initial TP Line (since it doesn't move)
    if (trade.initial_tp) {
        shapes.push({
            type: 'line',
            x0: 0, x1: 1, xref: 'paper',
            y0: trade.initial_tp, y1: trade.initial_tp, yref: 'y',
            line: { color: '#3fb950', width: 1, dash: 'dot' }
        });
        annotations.push({
            x: 1, y: trade.initial_tp, xref: 'paper', yref: 'y',
            text: 'TP', showarrow: false, xanchor: 'right', yanchor: 'bottom',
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
    document.getElementById('trade-chart').innerHTML = ''; // Clear for next time
    document.getElementById('trade-modal').classList.add('hidden');
    chart = null;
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
    const res = await postData(`/run/${task}`, {});
    
    if (res.status === 'success') {
        setStatus(`${task.toUpperCase()} Completed`, 'success');
        if (task === 'backtest') {
            displaySummary(res.stdout);
            // Refresh current folder and load newest trades
            if (res.latest_results) {
                current_results_folder = res.latest_results.dir;
            }
            loadTrades();
        } else {
            // Optimization / WF results are in separate files
            loadLatestResults(res.latest_results);
        }
    } else {
        setStatus(`Error in ${task}`, 'error');
        console.error(res.stderr);
    }
}

function setStatus(msg, type) {
    const display = document.getElementById('status-display');
    display.innerText = msg;
    display.style.color = type === 'error' ? '#f85149' : (type === 'success' ? '#3fb950' : '#58a6ff');
}

function displaySummary(stdout) {
    const container = document.getElementById('latest-summary');
    container.innerHTML = '';
    
    const lines = stdout.split('\n');
    let inSummary = false;
    lines.forEach(line => {
        if (line.includes('--- Backtest Summary ---') || line.includes('--- Batch Aggregates ---')) {
            inSummary = true;
            return;
        }
        if (inSummary && line.includes(':') || (inSummary && line.match(/^\w+\s+[\d\.]+/))) {
            let label, value;
            if (line.includes(':')) {
                [label, value] = line.split(':').map(s => s.trim());
            } else {
                const parts = line.trim().split(/\s+/);
                label = parts[0];
                value = parts[1];
            }
            if (!label || isNaN(value)) return;

            const card = document.createElement('div');
            card.className = 'metric-card';
            card.innerHTML = `
                <div class="metric-label">${label.replace(/_/g, ' ')}</div>
                <div class="metric-value">${parseFloat(value).toFixed(4)}</div>
            `;
            container.appendChild(card);
        }
    });
}

function loadLatestResults(results) {
    if (!results) return;
    const container = document.getElementById('results-container');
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
    showSection('results');
}

async function loadResultsPage() {
    try {
        const trades = await fetchData('/results/latest/trades');
        const config = await fetchData('/config');
        
        if (trades.length === 0) {
            document.getElementById('results-summary-container').innerHTML = '<p>No trades found to analyze.</p>';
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
                <div class="metric-value" style="color: ${netProfit >= 0 ? 'var(--success)' : 'var(--error)'}">${netProfit.toFixed(2)}</div>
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
        <tr><td class="label">Average profit (%)</td><td>${avgProfitPercent.toFixed(2)}%</td></tr>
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
    loadConfig();
    loadFiles();
};
