/* Page 2: Load Forecast — XGBoost, Per-Hour 95% Conformal Intervals, Uncertainty Flags, CSV Upload */
window.GridSathiForecastPage = (function () {
  const React = window.React;
  const html = window.htm.bind(React.createElement);
  const Icons = window.GridSathiIcons;

  function MetricPill({ label, value, sub }) {
    return html`
      <div className="glass-card rounded-xl p-3.5 border border-cyan-500/20">
        <div className="text-[10px] uppercase tracking-wider text-slate-400">${label}</div>
        <div className="text-lg font-bold font-mono text-white mt-0.5">${value}</div>
        ${sub && html`<div className="text-[11px] text-slate-400 mt-0.5">${sub}</div>`}
      </div>
    `;
  }

  function TestTooltip({ active, payload, label }) {
    if (!active || !payload || !payload.length) return null;
    const row = payload[0].payload;
    return html`
      <div className="glass-card rounded-xl p-3 border border-cyan-500/30 text-xs space-y-1 shadow-xl">
        <div className="font-mono font-semibold text-cyan-200">${label}</div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">Actual Load:</span>
          <span className="font-mono text-emerald-300 font-semibold">${row.actual_kw} kW</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">Predicted Load:</span>
          <span className="font-mono text-cyan-300 font-semibold">${row.predicted_kw} kW</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">95% Interval:</span>
          <span className="font-mono text-slate-200">[${row.lower_kw}, ${row.upper_kw}] kW</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">Temp:</span>
          <span className="font-mono text-slate-300">${row.temperature_c} °C</span>
        </div>
      </div>
    `;
  }

  return function ForecastPage({
    forecast,
    testWindowHours,
    onChangeTestWindow,
    onUpdateThreshold,
    onUploadCsv,
    onLoadKaggleDataset,
    onResetData,
    busy,
  }) {
    const Recharts = window.Recharts;
    const [thresholdInput, setThresholdInput] = React.useState('15');
    const [uploadStatus, setUploadStatus] = React.useState(null);
    const [uploading, setUploading] = React.useState(false);

    React.useEffect(() => {
      if (forecast && forecast.meta) {
        setThresholdInput(String(forecast.meta.uncertainty_pct_threshold));
      }
    }, [forecast]);

    if (!forecast) {
      return html`<div className="glass-card rounded-2xl p-8 text-center text-sm text-slate-400">Loading Load Forecast...</div>`;
    }

    const {
      meta,
      metrics,
      split_counts: splits,
      train_temp_range_c: tempRange,
      next_24h_forecast: fc,
      test_actual_vs_predicted: testSeries,
      hourly_conformal_table: hourlyTable,
      feature_importance: featImp,
      synopsis_reference: syn,
    } = forecast;

    const next24Chart = (fc.points || []).map((p) => Object.assign({}, p, {
      band_width: Number(Math.max(0, p.upper_kw - p.lower_kw).toFixed(3)),
    }));

    const testChart = (testSeries || []).map((p) => Object.assign({}, p, {
      band_width: Number(Math.max(0, p.upper_kw - p.lower_kw).toFixed(3)),
    }));

    async function handleFileSelect(e) {
      const file = e.target.files && e.target.files[0];
      if (!file) return;
      setUploadStatus(null);
      setUploading(true);
      try {
        const text = await file.text();
        await onUploadCsv(file.name, text);
        setUploadStatus({ ok: true, text: 'Uploaded & retrained XGBoost on "' + file.name + '" successfully.' });
      } catch (err) {
        setUploadStatus({ ok: false, text: err.message });
      } finally {
        setUploading(false);
        e.target.value = '';
      }
    }

    return html`
      <div className="space-y-5">
        <!-- Header & Measured Metrics Strip -->
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold text-white">Layer 1: Short-Term Load Forecast & Conformal Uncertainty</h1>
            <p className="text-xs text-slate-400">
              Chronological split — Train: ${splits.train} hrs (70%), Calibration: ${splits.calibration} hrs (15%), Test: ${splits.test} hrs (15%) · Zero-leakage ≥24h lags · Source: <span className="text-cyan-300">${meta.data_source_label}</span>
            </p>
          </div>
          <div className="text-[11px] font-mono px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-700 text-slate-300">
            Train Temp Range: [${tempRange[0]}°C, ${tempRange[1]}°C]
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          <${MetricPill} label="Measured R²" value=${metrics.r2.toFixed(4)} sub="Test split" />
          <${MetricPill} label="Measured MAE" value=${metrics.mae.toFixed(3) + ' kW'} sub="Mean abs error" />
          <${MetricPill} label="Measured RMSE" value=${metrics.rmse.toFixed(3) + ' kW'} sub="Root mean sq" />
          <${MetricPill} label="Measured MAPE" value=${metrics.mape_valid === false ? 'N/A' : metrics.mape.toFixed(2) + '%'} sub=${metrics.mape_excluded_zero_count > 0 ? metrics.mape_excluded_zero_count + ' zero-kW skipped' : 'Test split'} />
          <${MetricPill} label="95% Coverage" value=${metrics.coverage_pct.toFixed(2) + '%'} sub="Per-hour conformal" />
          <${MetricPill} label="Mean Band Width" value=${metrics.mean_interval_width_kw.toFixed(2) + ' kW'} sub="Avg 2×q_h" />
        </div>

        <!-- Next 24h Forecast + Uncertainty Controls -->
        <div className="glass-card rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-white">Next 24-Hour Forecast with Per-Hour 95% Split Conformal Intervals</h2>
              <p className="text-xs text-slate-400">
                Active Scenario: <strong className="text-cyan-300">${fc.scenario}</strong> · High uncertainty triggered if half-width > ${fc.uncertainty_pct_threshold}% of forecast or temperature exits training bounds.
              </p>
            </div>

            <form
              onSubmit=${(e) => {
                e.preventDefault();
                onUpdateThreshold(thresholdInput);
              }}
              className="flex items-center gap-2 bg-slate-900/80 border border-slate-700/80 rounded-xl px-3 py-1.5"
            >
              <label className="text-xs text-slate-300">Uncertainty Limit (%):</label>
              <input
                type="number"
                min="1"
                max="100"
                step="1"
                value=${thresholdInput}
                onChange=${(e) => setThresholdInput(e.target.value)}
                className="w-16 bg-slate-950 border border-slate-700 rounded-lg px-2 py-1 text-xs font-mono text-cyan-200"
              />
              <button
                type="submit"
                disabled=${busy}
                className="px-2.5 py-1 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs transition"
              >
                Apply
              </button>
            </form>
          </div>

          <div className="h-[300px] w-full">
            <${Recharts.ResponsiveContainer} width="100%" height="100%">
              <${Recharts.ComposedChart} data=${next24Chart} margin=${{ top: 10, right: 16, left: -8, bottom: 0 }}>
                <${Recharts.CartesianGrid} strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                <${Recharts.XAxis} dataKey="hour_label" stroke="#94a3b8" tick=${{ fontSize: 11 }} />
                <${Recharts.YAxis} stroke="#94a3b8" tick=${{ fontSize: 11 }} unit=" kW" />
                <${Recharts.Tooltip} />
                <${Recharts.Legend} wrapperStyle=${{ fontSize: 11, color: '#cbd5e1' }} formatter=${(val) => html`<span className="text-slate-300">${val}</span>`} />
                <${Recharts.Area} type="monotone" dataKey="lower_kw" stackId="fband" stroke="none" fill="transparent" legendType="none" isAnimationActive=${false} />
                <${Recharts.Area} type="monotone" dataKey="band_width" stackId="fband" stroke="none" fill="rgba(34,211,238,0.28)" name="95% Conformal Band" isAnimationActive=${false} />
                <${Recharts.Line} type="monotone" dataKey="upper_kw" stroke="#38bdf8" strokeDasharray="4 4" dot=${false} name="Upper 95% (kW)" isAnimationActive=${false} />
                <${Recharts.Line} type="monotone" dataKey="lower_kw" stroke="#38bdf8" strokeDasharray="4 4" dot=${false} name="Lower 95% (kW)" isAnimationActive=${false} />
                <${Recharts.Line} type="monotone" dataKey="predicted_kw" stroke="#22d3ee" strokeWidth={2.5} dot=${{ r: 3 }} name="Predicted Load (kW)" isAnimationActive=${false} />
              </${Recharts.ComposedChart}>
            </${Recharts.ResponsiveContainer}>
          </div>

          ${fc.high_uncertainty_any ? html`
            <div className="rounded-xl bg-amber-950/30 border border-amber-500/35 p-3.5 space-y-2">
              <div className="flex items-center gap-2 text-xs font-semibold text-amber-300">
                <${Icons.AlertTriangle} className="w-4 h-4" />
                <span>High Forecast Uncertainty Detected on ${fc.high_uncertainty_count} Hour(s)</span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2 max-h-40 overflow-y-auto">
                ${fc.flagged_hours.map((fh) => html`
                  <div key=${fh.hour_label} className="text-[11px] bg-slate-900/80 border border-amber-500/20 rounded-lg px-3 py-2 text-slate-300">
                    <span className="font-mono font-semibold text-amber-200">${fh.hour_label}</span>
                    <span className="text-slate-400"> (${fh.temperature_c}°C, ±${fh.half_width_pct}%): </span>
                    <span>${fh.reasons.join('; ')}</span>
                  </div>
                `)}
              </div>
            </div>
          ` : html`
            <div className="rounded-xl bg-emerald-950/20 border border-emerald-500/30 px-3.5 py-2.5 text-xs text-emerald-300 flex items-center gap-2">
              <${Icons.CheckCircle} className="w-4 h-4 shrink-0" />
              <span>No high-uncertainty flags across the next 24 hours under ${fc.scenario}.</span>
            </div>
          `}
        </div>

        <!-- Held-out Test Split: Actual vs Predicted -->
        <div className="glass-card rounded-2xl p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-white">Held-Out Test Split: Actual vs Predicted Load</h2>
              <p className="text-xs text-slate-400">
                Unseen chronological final 15% of dataset (${splits.test} hours). Showing last ${forecast.test_window_hours} hours.
              </p>
            </div>
            <div className="flex items-center gap-1 bg-slate-900 p-1 rounded-xl border border-slate-800 text-xs">
              ${[48, 168, 336].map((hrs) => html`
                <button
                  key=${hrs}
                  onClick=${() => onChangeTestWindow(hrs)}
                  className=${'px-2.5 py-1 rounded-lg font-mono transition ' + (
                    testWindowHours === hrs
                      ? 'bg-cyan-500 text-slate-950 font-semibold'
                      : 'text-slate-400 hover:text-white'
                  )}
                >
                  ${hrs}h
                </button>
              `)}
            </div>
          </div>

          <div className="h-[290px] w-full">
            <${Recharts.ResponsiveContainer} width="100%" height="100%">
              <${Recharts.ComposedChart} data=${testChart} margin=${{ top: 10, right: 16, left: -8, bottom: 0 }}>
                <${Recharts.CartesianGrid} strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                <${Recharts.XAxis} dataKey="timestamp" stroke="#94a3b8" tick=${{ fontSize: 10 }} minTickGap={28} />
                <${Recharts.YAxis} stroke="#94a3b8" tick=${{ fontSize: 11 }} unit=" kW" />
                <${Recharts.Tooltip} content=${html`<${TestTooltip} />`} />
                <${Recharts.Legend} wrapperStyle=${{ fontSize: 11, color: '#cbd5e1' }} formatter=${(val) => html`<span className="text-slate-300">${val}</span>`} />
                <${Recharts.Area} type="monotone" dataKey="lower_kw" stackId="tband" stroke="none" fill="transparent" legendType="none" isAnimationActive=${false} />
                <${Recharts.Area} type="monotone" dataKey="band_width" stackId="tband" stroke="none" fill="rgba(34,211,238,0.25)" name="95% Conformal Band" isAnimationActive=${false} />
                <${Recharts.Line} type="monotone" dataKey="actual_kw" stroke="#10b981" strokeWidth={2} dot=${false} name="Actual Load (kW)" isAnimationActive=${false} />
                <${Recharts.Line} type="monotone" dataKey="predicted_kw" stroke="#22d3ee" strokeWidth={2} dot=${false} name="XGBoost Predicted (kW)" isAnimationActive=${false} />
              </${Recharts.ComposedChart}>
            </${Recharts.ResponsiveContainer}>
          </div>
        </div>

        <!-- Per-Hour Conformal Widths + Feature Importance -->
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="glass-card rounded-2xl p-5">
            <h2 className="text-base font-semibold text-white mb-1">Per-Hour 95% Conformal Half-Width (q_h)</h2>
            <p className="text-xs text-slate-400 mb-4">
              Calibrated separately for each hour of day using the finite-sample conformal quantile.
            </p>
            <div className="h-[240px] w-full">
              <${Recharts.ResponsiveContainer} width="100%" height="100%">
                <${Recharts.BarChart} data=${hourlyTable} margin=${{ top: 5, right: 10, left: -12, bottom: 0 }}>
                  <${Recharts.CartesianGrid} strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <${Recharts.XAxis} dataKey="label" stroke="#94a3b8" tick=${{ fontSize: 10 }} interval={2} />
                  <${Recharts.YAxis} stroke="#94a3b8" tick=${{ fontSize: 10 }} unit=" kW" />
                  <${Recharts.Tooltip} />
                  <${Recharts.Bar} dataKey="half_width_kw" fill="#22d3ee" radius=${[4, 4, 0, 0]} name="Half-width q_h (kW)" isAnimationActive=${false} />
                </${Recharts.BarChart}>
              </${Recharts.ResponsiveContainer}>
            </div>
          </div>

          <div className="glass-card rounded-2xl p-5">
            <h2 className="text-base font-semibold text-white mb-1">XGBoost Feature Gain Importance (%)</h2>
            <p className="text-xs text-slate-400 mb-4">
              Strictly zero-leakage temporal, thermodynamic, and ≥24h lagged demand features.
            </p>
            <div className="space-y-2.5">
              ${featImp.map((f) => html`
                <div key=${f.feature} className="space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="text-slate-300">${f.label}</span>
                    <span className="font-mono text-cyan-300">${f.importance_pct}%</span>
                  </div>
                  <div className="w-full h-2 bg-slate-900 rounded-full overflow-hidden border border-slate-800">
                    <div
                      className="h-full bg-gradient-to-r from-cyan-500 to-emerald-400 rounded-full"
                      style=${{ width: Math.min(100, f.importance_pct) + '%' }}
                    />
                  </div>
                </div>
              `)}
            </div>
          </div>
        </div>

        <!-- CSV Upload & Validation -->
        <div className="glass-card rounded-2xl p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-white">Indian Dataset Source & Kaggle CSV Upload</h2>
              <p className="text-xs text-slate-400">
                Upload an Indian CSV with <code className="text-cyan-300 font-mono">timestamp, load_kw, temperature_c</code> or Kaggle Indian columns (<code className="text-cyan-300 font-mono">datetime, Power demand, temp</code> — 5-min data auto-resamples to hourly; min 500 hourly rows). All pricing is in Indian Rupees (₹).
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <a
                href=${window.GridSathiAPI.getSampleCsvUrl()}
                download="gridsathi_sample_600h.csv"
                className="px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs text-slate-200 transition"
              >
                Download Sample CSV (600h)
              </a>
              ${meta.data_source_type === 'uploaded' && html`
                <button
                  onClick=${() => {
                    setUploadStatus(null);
                    onResetData();
                  }}
                  disabled=${busy}
                  className="px-3 py-2 rounded-xl bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/35 text-xs text-amber-200 transition"
                >
                  Restore Synthetic 1-Year Data
                </button>
              `}
            </div>
          </div>

          <label className="flex flex-col sm:flex-row items-center justify-between gap-3 p-4 rounded-xl border border-dashed border-cyan-500/35 bg-slate-900/50 hover:bg-slate-900/80 cursor-pointer transition">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-lg bg-cyan-500/15 border border-cyan-400/30 flex items-center justify-center text-cyan-300">
                <${Icons.Upload} className="w-4 h-4" />
              </div>
              <div>
                <div className="text-xs font-semibold text-slate-200">
                  ${uploading ? 'Validating CSV and retraining XGBoost...' : 'Choose a CSV file to upload & validate'}
                </div>
                <div className="text-[11px] text-slate-400">
                  Active: ${meta.data_source_label} · ${meta.row_count.toLocaleString()} rows
                </div>
              </div>
            </div>
            <input type="file" accept=".csv,text/csv" onChange=${handleFileSelect} disabled=${uploading || busy} className="hidden" />
            <span className="px-3 py-1.5 rounded-lg bg-cyan-500 text-slate-950 font-semibold text-xs">Browse CSV</span>
          </label>

          ${uploadStatus && html`
            <div className=${'rounded-xl px-3.5 py-2.5 text-xs border ' + (
              uploadStatus.ok
                ? 'bg-emerald-950/30 border-emerald-500/35 text-emerald-300'
                : 'bg-red-950/35 border-red-500/40 text-red-300'
            )}>
              ${uploadStatus.text}
            </div>
          `}

          ${meta.preprocessing_report && Object.keys(meta.preprocessing_report).length > 0 && html`
            <div className="glass-card-subtle rounded-xl p-3.5 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-slate-200">Time-Series Validation &amp; Preprocessing Diagnostics</span>
                <span className="font-mono text-[11px] text-cyan-300">
                  ${meta.preprocessing_report.date_start || meta.date_range.start} → ${meta.preprocessing_report.date_end || meta.date_range.end}
                </span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 text-[11px]">
                <div className="rounded-lg bg-slate-900/80 border border-slate-800 px-2.5 py-1.5">
                  <div className="text-slate-400">Raw → Hourly Rows</div>
                  <div className="font-mono font-semibold text-white">${meta.preprocessing_report.raw_rows} → ${meta.preprocessing_report.final_hourly_rows}</div>
                </div>
                <div className="rounded-lg bg-slate-900/80 border border-slate-800 px-2.5 py-1.5">
                  <div className="text-slate-400">Input Interval</div>
                  <div className="font-mono font-semibold text-cyan-300">
                    ${meta.preprocessing_report.raw_interval_minutes}m ${meta.preprocessing_report.resampled_from_subhourly ? '(Resampled 1h)' : '(Hourly)'}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900/80 border border-slate-800 px-2.5 py-1.5">
                  <div className="text-slate-400">Imputed (Load/Temp)</div>
                  <div className="font-mono font-semibold text-slate-200">
                    ${meta.preprocessing_report.missing_load_imputed || 0} / ${meta.preprocessing_report.missing_temp_imputed || 0}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900/80 border border-slate-800 px-2.5 py-1.5">
                  <div className="text-slate-400">Duplicates Removed</div>
                  <div className="font-mono font-semibold text-slate-200">${meta.preprocessing_report.duplicates_removed || 0}</div>
                </div>
                <div className="rounded-lg bg-slate-900/80 border border-slate-800 px-2.5 py-1.5">
                  <div className="text-slate-400">Hourly Timestamp Gaps</div>
                  <div className=${'font-mono font-semibold ' + ((meta.preprocessing_report.hourly_gaps_count || 0) > 0 ? 'text-amber-300' : 'text-emerald-300')}>
                    ${meta.preprocessing_report.hourly_gaps_count || 0}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900/80 border border-slate-800 px-2.5 py-1.5">
                  <div className="text-slate-400">Kaggle Schema Map</div>
                  <div className="font-mono font-semibold text-slate-200">${meta.preprocessing_report.mapped_kaggle_aliases ? 'Auto-mapped' : 'Standard'}</div>
                </div>
              </div>
            </div>
          `}

          ${meta.kaggle_india && meta.kaggle_india.scan && html`
            <div className="glass-card-subtle rounded-xl p-3.5 text-xs space-y-2 border border-slate-800">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <${Icons.Database} className="w-4 h-4 text-cyan-300" />
                  <span className="font-semibold text-slate-200">Local <code className="font-mono text-cyan-300">data/kaggle_india/</code> Folder Status</span>
                </div>
                <span className=${'text-[10px] font-mono px-2 py-0.5 rounded-full border ' + (
                  meta.kaggle_india.scan.status === 'available'
                    ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                    : 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                )}>
                  ${meta.kaggle_india.scan.status.toUpperCase()}
                </span>
              </div>
              <p className="text-[11px] text-slate-400">${meta.kaggle_india.scan.note}</p>
              ${meta.kaggle_india.scan.available_files && meta.kaggle_india.scan.available_files.length > 0 && html`
                <div className="space-y-1.5 pt-1">
                  ${meta.kaggle_india.scan.available_files.map((f) => html`
                    <div key=${f.filename} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-900/80 border border-slate-800 px-3 py-2">
                      <div>
                        <span className="font-mono font-semibold text-slate-100">${f.filename}</span>
                        <span className="text-[11px] text-slate-400 ml-2">
                          ${f.valid ? f.rows + ' hourly rows validated' : 'Invalid: ' + f.error}
                        </span>
                      </div>
                      ${f.valid && onLoadKaggleDataset && html`
                        <button
                          type="button"
                          disabled=${busy}
                          onClick=${() => onLoadKaggleDataset(f.filename)}
                          className="px-2.5 py-1 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-[11px] transition"
                        >
                          Load &amp; Train
                        </button>
                      `}
                    </div>
                  `)}
                </div>
              `}
            </div>
          `}

          ${meta.kaggle_india && html`
            <div className="glass-card-subtle rounded-xl p-3.5 text-[11px] text-slate-300 space-y-1.5">
              <div className="font-semibold text-cyan-200">Recommended Indian Datasets on Kaggle (No API key stored — upload CSV above or drop into <code className="font-mono text-cyan-300">data/kaggle_india/</code>):</div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                ${meta.kaggle_india.recommended_datasets.map((ds) => html`
                  <div key=${ds.name} className="rounded-lg bg-slate-900/70 border border-slate-800 p-2.5">
                    <a href=${ds.url} target="_blank" rel="noreferrer" className="font-semibold text-cyan-300 hover:underline">${ds.name} ↗</a>
                    <div className="text-slate-400 mt-0.5">${ds.columns}</div>
                  </div>
                `)}
              </div>
            </div>
          `}
        </div>

        <!-- Synopsis Reference Values (Separated) -->
        <div className="glass-card-subtle rounded-2xl p-4 border border-slate-700/70 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div>
            <span className="font-semibold text-slate-200">${syn.label}: </span>
            <span className="text-slate-400">R² 0.9702, MAPE 3.42% (Chen et al., 2024 literature benchmark — not measured on this dataset).</span>
          </div>
          <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-slate-800 text-slate-400">
            Runtime: ${meta.ml_runtime.forecaster}
          </span>
        </div>
      </div>
    `;
  };
})();
