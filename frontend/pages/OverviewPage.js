/* Page 1: Operations Overview (Stage 1 Live) */
window.GridSathiOverviewPage = (function () {
  const React = window.React;
  const html = window.htm.bind(React.createElement);
  const Icons = window.GridSathiIcons;

  function KpiCard({ title, value, sub, tone }) {
    const toneClass = tone === 'warn'
      ? 'border-amber-500/35 text-amber-300'
      : tone === 'good'
      ? 'border-emerald-500/30 text-emerald-300'
      : tone === 'danger'
      ? 'border-red-500/35 text-red-300'
      : 'border-cyan-500/20 text-cyan-300';

    return html`
      <div className=${'glass-card rounded-2xl p-4 border ' + toneClass}>
        <div className="text-[11px] uppercase tracking-wider text-slate-400 font-medium">${title}</div>
        <div className="mt-1.5 text-2xl font-bold font-mono text-white">${value}</div>
        <div className="mt-1 text-xs text-slate-400">${sub}</div>
      </div>
    `;
  }

  function ForecastTooltip({ active, payload, label }) {
    if (!active || !payload || !payload.length) return null;
    const row = payload[0].payload;
    return html`
      <div className="glass-card rounded-xl p-3 border border-cyan-500/30 text-xs space-y-1 shadow-xl">
        <div className="font-mono font-semibold text-cyan-200">${row.timestamp} (${label})</div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">Predicted Load:</span>
          <span className="font-mono text-white font-semibold">${row.predicted_kw} kW</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">95% Conformal Band:</span>
          <span className="font-mono text-cyan-300">[${row.lower_kw}, ${row.upper_kw}] kW</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">Temperature:</span>
          <span className="font-mono text-slate-200">${row.temperature_c} °C</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">ToD Tariff:</span>
          <span className="font-mono text-amber-300">₹${row.tariff_inr}/kWh (${row.tariff_tier})</span>
        </div>
        ${row.high_uncertainty && html`
          <div className="pt-1 border-t border-amber-500/30 text-[11px] text-amber-300">
            ⚠ High Uncertainty: ${row.uncertainty_reasons.join('; ')}
          </div>
        `}
      </div>
    `;
  }

  return function OverviewPage({ overview, onNavigate, onSaveTariff, busy }) {
    const Recharts = window.Recharts;
    const [editingTariff, setEditingTariff] = React.useState(false);
    const [draftTiers, setDraftTiers] = React.useState([]);
    const [tariffErr, setTariffErr] = React.useState('');

    React.useEffect(() => {
      if (overview && overview.meta && overview.meta.tariff_tiers) {
        setDraftTiers(overview.meta.tariff_tiers.map((t) => Object.assign({}, t)));
      }
    }, [overview]);

    if (!overview) {
      return html`<div className="glass-card rounded-2xl p-8 text-center text-sm text-slate-400">Loading Operations Overview...</div>`;
    }

    const { meta, kpis, next_24h_forecast: fc, synopsis_reference: syn } = overview;
    const chartData = (fc.points || []).map((p) => Object.assign({}, p, {
      band_width: Number(Math.max(0, p.upper_kw - p.lower_kw).toFixed(3)),
    }));

    async function handleTariffSave(e) {
      e.preventDefault();
      setTariffErr('');
      try {
        await onSaveTariff(draftTiers);
        setEditingTariff(false);
      } catch (err) {
        setTariffErr(err.message);
      }
    }

    return html`
      <div className="space-y-5">
        <!-- Scenario & Uncertainty Banner -->
        <div className=${'glass-card rounded-2xl p-4 border flex flex-wrap items-center justify-between gap-3 ' + (
          kpis.high_uncertainty_any
            ? 'border-amber-500/40 bg-amber-950/20'
            : 'border-emerald-500/30 bg-emerald-950/15'
        )}>
          <div className="flex items-start gap-3">
            <div className=${'mt-0.5 ' + (kpis.high_uncertainty_any ? 'text-amber-300' : 'text-emerald-300')}>
              <${kpis.high_uncertainty_any ? Icons.AlertTriangle : Icons.CheckCircle} className="w-5 h-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-semibold text-white">Scenario: ${meta.scenario}</span>
                <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-800 text-cyan-300 border border-slate-700">
                  ${meta.data_source_label}
                </span>
              </div>
              <p className="text-xs text-slate-300 mt-0.5">${meta.scenario_details.description}</p>
              ${kpis.high_uncertainty_any
                ? html`<p className="text-xs text-amber-300 mt-1">
                    High Uncertainty Flagged on ${kpis.high_uncertainty_count}/24 hours — Trust Gate requires explicit approval & caps moves to ≤ 2h.
                  </p>`
                : html`<p className="text-xs text-emerald-300/90 mt-1">
                    All 24 forecast hours within ${meta.uncertainty_pct_threshold}% conformal width threshold and training temperature bounds [${meta.train_temp_range_c[0]}°C, ${meta.train_temp_range_c[1]}°C].
                  </p>`
              }
            </div>
          </div>

          <button
            onClick=${() => onNavigate('forecast')}
            className="px-3.5 py-2 rounded-xl bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-400/35 text-xs font-semibold text-cyan-200 transition"
          >
            Inspect Forecast & Upload CSV →
          </button>
        </div>

        <!-- KPI Grid -->
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
          <${KpiCard}
            title="Next-24h Peak Feeder Demand"
            value=${kpis.next_24h_peak_kw.toFixed(2) + ' kW'}
            sub=${'Peak at ' + kpis.next_24h_peak_hour + ' · Temp ' + kpis.temp_min_c + '–' + kpis.temp_max_c + '°C'}
            tone=${kpis.high_uncertainty_any ? 'warn' : 'cyan'}
          />
          <${KpiCard}
            title="Next-24h Mean Load & Feeder PAR"
            value=${kpis.next_24h_avg_kw.toFixed(2) + ' kW · PAR ' + kpis.next_24h_feeder_par}
            sub=${'24h Energy: ' + kpis.next_24h_energy_kwh + ' kWh · Est. Feeder Cost: ₹' + kpis.next_24h_feeder_cost_inr}
            tone="cyan"
          />
          <${KpiCard}
            title="Measured XGBoost Accuracy (Test Split)"
            value=${'R² ' + kpis.measured_r2.toFixed(4) + ' · MAPE ' + (kpis.measured_mape_valid === false ? 'N/A' : kpis.measured_mape + '%')}
            sub=${'95% Conformal Coverage: ' + kpis.measured_coverage_pct + '% (measured)'}
            tone="good"
          />
          <${KpiCard}
            title="Uncertainty Guard Status"
            value=${kpis.high_uncertainty_any ? (kpis.high_uncertainty_count + ' / 24h Flagged') : 'Nominal (0 / 24h)'}
            sub=${'Threshold: >' + meta.uncertainty_pct_threshold + '% half-width or outside [' + meta.train_temp_range_c[0] + ', ' + meta.train_temp_range_c[1] + ']°C'}
            tone=${kpis.high_uncertainty_any ? 'warn' : 'good'}
          />
          <${KpiCard}
            title="Active Time-of-Day Tariff"
            value=${'₹' + meta.active_tariff_inr.toFixed(0) + ' / kWh'}
            sub=${meta.active_tariff_tier + ' tier at ' + String(meta.simulated_hour).padStart(2, '0') + ':00 (Illustrative demo)'}
            tone="cyan"
          />
          <${KpiCard}
            title="Dataset Telemetry"
            value=${meta.row_count.toLocaleString() + ' hrs'}
            sub=${meta.date_range.start + ' → ' + meta.date_range.end + ' (' + kpis.injected_anomalies_count + ' injected anomalies)'}
            tone="cyan"
          />
        </div>

        <!-- Main Chart + Tariff Card -->
        <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
          <div className="xl:col-span-2 glass-card rounded-2xl p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
              <div>
                <h2 className="text-base font-semibold text-white">Next 24-Hour Community Load Forecast & 95% Conformal Bounds</h2>
                <p className="text-xs text-slate-400">
                  XGBoost regression (${meta.data_source_label}) with per-hour finite-sample split conformal intervals.
                </p>
              </div>
              <span className="text-[11px] font-mono px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-700 text-cyan-300">
                Peak: ${fc.peak_kw} kW @ ${fc.peak_hour}
              </span>
            </div>

            <div className="h-[320px] w-full">
              <${Recharts.ResponsiveContainer} width="100%" height="100%">
                <${Recharts.ComposedChart} data=${chartData} margin=${{ top: 10, right: 16, left: -8, bottom: 0 }}>
                  <${Recharts.CartesianGrid} strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <${Recharts.XAxis} dataKey="hour_label" stroke="#94a3b8" tick=${{ fontSize: 11 }} />
                  <${Recharts.YAxis} stroke="#94a3b8" tick=${{ fontSize: 11 }} unit=" kW" />
                  <${Recharts.Tooltip} content=${html`<${ForecastTooltip} />`} />
                  <${Recharts.Area}
                    type="monotone"
                    dataKey="lower_kw"
                    stackId="conformal"
                    stroke="none"
                    fill="transparent"
                    isAnimationActive=${false}
                  />
                  <${Recharts.Area}
                    type="monotone"
                    dataKey="band_width"
                    stackId="conformal"
                    stroke="none"
                    fill="rgba(34,211,238,0.16)"
                    name="95% Conformal Band"
                    isAnimationActive=${false}
                  />
                  <${Recharts.Line}
                    type="monotone"
                    dataKey="upper_kw"
                    stroke="rgba(34,211,238,0.45)"
                    strokeDasharray="4 4"
                    dot=${false}
                    name="Upper 95%"
                    isAnimationActive=${false}
                  />
                  <${Recharts.Line}
                    type="monotone"
                    dataKey="lower_kw"
                    stroke="rgba(34,211,238,0.45)"
                    strokeDasharray="4 4"
                    dot=${false}
                    name="Lower 95%"
                    isAnimationActive=${false}
                  />
                  <${Recharts.Line}
                    type="monotone"
                    dataKey="predicted_kw"
                    stroke="#22d3ee"
                    strokeWidth={2.5}
                    dot=${{ r: 2.5, fill: '#22d3ee' }}
                    activeDot=${{ r: 5 }}
                    name="Predicted kW"
                    isAnimationActive=${false}
                  />
                </${Recharts.ComposedChart}>
              </${Recharts.ResponsiveContainer}>
            </div>
          </div>

          <!-- Editable Illustrative ToD Tariff Card -->
          <div className="glass-card rounded-2xl p-5 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between gap-2 mb-2">
                <h2 className="text-base font-semibold text-white">Time-of-Day Tariff</h2>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30">
                  Illustrative Demo
                </span>
              </div>
              <p className="text-xs text-slate-400 mb-4">
                Editable local ToD tariff schedule applied consistently across forecast, scheduler, rebound guard, and budget layers.
              </p>

              ${!editingTariff ? html`
                <div className="space-y-2.5">
                  ${meta.tariff_tiers.map((t) => html`
                    <div key=${t.id} className="glass-card-subtle rounded-xl p-3 flex items-center justify-between">
                      <div>
                        <div className="text-xs font-semibold text-slate-100">${t.label}</div>
                        <div className="text-[11px] font-mono text-slate-400">
                          ${String(t.start_hour).padStart(2, '0')}:00 – ${String(t.end_hour).padStart(2, '0')}:00
                        </div>
                      </div>
                      <div className="text-sm font-mono font-bold text-cyan-300">₹${Number(t.rate_inr).toFixed(2)}/kWh</div>
                    </div>
                  `)}
                </div>
              ` : html`
                <form onSubmit=${handleTariffSave} className="space-y-2.5">
                  ${draftTiers.map((t, idx) => html`
                    <div key=${t.id} className="glass-card-subtle rounded-xl p-2.5 space-y-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-semibold text-slate-200">${t.label}</span>
                        <span className="font-mono text-slate-400">
                          ${String(t.start_hour).padStart(2, '0')}:00–${String(t.end_hour).padStart(2, '0')}:00
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <label className="text-[11px] text-slate-400">Rate (₹/kWh):</label>
                        <input
                          type="number"
                          step="0.5"
                          min="0.5"
                          max="50"
                          value=${t.rate_inr}
                          onChange=${(e) => {
                            const next = draftTiers.slice();
                            next[idx] = Object.assign({}, next[idx], { rate_inr: e.target.value });
                            setDraftTiers(next);
                          }}
                          className="w-24 bg-slate-900 border border-slate-700 rounded-lg px-2 py-1 text-xs font-mono text-cyan-200"
                        />
                      </div>
                    </div>
                  `)}
                  ${tariffErr && html`<div className="text-xs text-red-400">${tariffErr}</div>`}
                  <div className="flex gap-2 pt-1">
                    <button
                      type="submit"
                      disabled=${busy}
                      className="flex-1 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs transition"
                    >
                      Save Tariff
                    </button>
                    <button
                      type="button"
                      onClick=${() => {
                        setEditingTariff(false);
                        setTariffErr('');
                      }}
                      className="px-3 py-2 rounded-lg bg-slate-800 text-slate-300 text-xs"
                    >
                      Cancel
                    </button>
                  </div>
                </form>
              `}
            </div>

            ${!editingTariff && html`
              <button
                onClick=${() => setEditingTariff(true)}
                className="mt-4 w-full py-2 rounded-xl bg-slate-800/90 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200 transition"
              >
                Edit Demo Tariff Rates
              </button>
            `}
          </div>
        </div>

        <!-- Synopsis Reference Values (Explicitly Separated from Measured Values) -->
        <div className="glass-card-subtle rounded-2xl p-5 border border-slate-700/70">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-200">${syn.label}</h3>
              <p className="text-[11px] text-slate-400">
                Literature benchmarks from the project synopsis — displayed strictly separately from GridSathi's measured results above.
              </p>
            </div>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-400 border border-slate-700">
              Literature Reference Only
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            ${syn.items.map((item) => html`
              <div key=${item.metric} className="rounded-xl bg-slate-900/75 border border-slate-800 p-3">
                <div className="text-[11px] text-slate-400">${item.metric}</div>
                <div className="text-sm font-mono font-bold text-slate-200 mt-1">${item.value}</div>
                <div className="text-[10px] text-slate-500 mt-0.5">${item.note}</div>
              </div>
            `)}
          </div>
        </div>
      </div>
    `;
  };
})();
