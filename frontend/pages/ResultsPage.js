/* Page 7: Results & Validation — Measured Metrics, Charts, Exports & Literature Benchmarks */
window.GridSathiResultsPage = (function () {
  const React = window.React;
  const html = window.htm.bind(React.createElement);
  const Icons = window.GridSathiIcons;

  return function ResultsPage({ resultsData, onExportReport }) {
    const Recharts = window.Recharts;
    const [exportingFmt, setExportingFmt] = React.useState('');

    if (!resultsData || !resultsData.measured) {
      return html`<div className="glass-card rounded-2xl p-8 text-center text-sm text-slate-400">Loading Results & Validation...</div>`;
    }

    const { meta, measured: m, synopsis_reference: syn, observations } = resultsData;
    const fc = m.forecast.metrics;
    const sc = m.scheduler;
    const rb = m.rebound_guard;
    const sd = m.scada;
    const gr = m.grid;
    const bh = m.budget_health;

    async function triggerExport(fmt) {
      if (!onExportReport || exportingFmt) return;
      setExportingFmt(fmt);
      try {
        await onExportReport(fmt);
      } finally {
        setExportingFmt('');
      }
    }

    const strategyChartData = [
      { name: 'Baseline', cost_inr: sc.baseline.cost_inr, par: sc.baseline.par },
      { name: 'Benchmark', cost_inr: sc.benchmark.cost_inr, par: sc.benchmark.par },
      { name: 'MO-DQN', cost_inr: sc.mo_dqn.cost_inr, par: sc.mo_dqn.par },
    ];
    if (sc.puma_tuning && sc.puma_tuning.tuned) {
      strategyChartData.push({
        name: 'Puma + DQN',
        cost_inr: sc.puma_tuning.cost_inr,
        par: sc.puma_tuning.par,
      });
    }

    const reboundChartData = [
      { name: 'Unoptimized', peak_kw: rb.unoptimized.community_peak_kw, par: rb.unoptimized.community_par },
      { name: 'Selfish Only', peak_kw: rb.selfish.community_peak_kw, par: rb.selfish.community_par },
      { name: 'Rebound Guard', peak_kw: rb.rebound_guard.community_peak_kw, par: rb.rebound_guard.community_par },
    ];

    return html`
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold text-white">Results &amp; Validation Summary (All Layers Live)</h1>
            <p className="text-xs text-slate-400">
              All values below are dynamically measured on <span className="text-cyan-300">${meta.data_source_label}</span> under <span className="text-cyan-300">${meta.scenario}</span>. Literature numbers are shown strictly separately at the bottom.
            </p>
          </div>
          <span className="text-xs font-mono px-3 py-1 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
            Health Score: ${bh.health_score}/100 (Grade ${bh.health_grade})
          </span>
        </div>

        <!-- Export Validation Report Toolbar -->
        <div className="glass-card rounded-2xl p-4 border border-cyan-500/25 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-cyan-500/15 border border-cyan-400/30 flex items-center justify-center text-cyan-300 shrink-0">
              <${Icons.FileText} className="w-4 h-4" />
            </div>
            <div>
              <div className="text-sm font-semibold text-white">Export Mini-Project Validation Report</div>
              <div className="text-xs text-slate-400">
                Downloads live measured metrics, forecast accuracy, optimization gaps, Rebound Guard, SCADA ANOVA, EV/PV &amp; conclusions.
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            ${[
              { fmt: 'pdf', label: 'Export PDF', cls: 'bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold' },
              { fmt: 'csv', label: 'Export CSV', cls: 'bg-slate-800 hover:bg-slate-700 text-emerald-300 border border-emerald-500/30 font-medium' },
              { fmt: 'json', label: 'Export JSON', cls: 'bg-slate-800 hover:bg-slate-700 text-cyan-200 border border-slate-700 font-medium' },
              { fmt: 'md', label: 'Export Markdown', cls: 'bg-slate-800 hover:bg-slate-700 text-violet-300 border border-violet-500/30 font-medium' },
            ].map((btn) => html`
              <button
                key=${btn.fmt}
                type="button"
                disabled=${Boolean(exportingFmt)}
                onClick=${() => triggerExport(btn.fmt)}
                className=${'inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs transition disabled:opacity-50 ' + btn.cls}
              >
                <${Icons.Download} className="w-3.5 h-3.5" />
                <span>${exportingFmt === btn.fmt ? 'Generating...' : btn.label}</span>
              </button>
            `)}
          </div>
        </div>

        <!-- Layer 1 & Layer 3 Measured Cards -->
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="glass-card rounded-2xl p-5 space-y-3">
            <h2 className="text-base font-semibold text-white">Layer 1: Measured XGBoost + 95% Conformal Forecast</h2>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
              <div className="glass-card-subtle rounded-xl p-3"><div className="text-slate-400">R² (Test)</div><div className="text-base font-mono font-bold text-cyan-300">${fc.r2}</div></div>
              <div className="glass-card-subtle rounded-xl p-3"><div className="text-slate-400">MAE</div><div className="text-base font-mono font-bold text-white">${fc.mae} kW</div></div>
              <div className="glass-card-subtle rounded-xl p-3"><div className="text-slate-400">RMSE</div><div className="text-base font-mono font-bold text-white">${fc.rmse} kW</div></div>
              <div className="glass-card-subtle rounded-xl p-3"><div className="text-slate-400">MAPE</div><div className="text-base font-mono font-bold text-emerald-300">${fc.mape_valid === false ? 'N/A' : fc.mape + '%'}</div></div>
              <div className="glass-card-subtle rounded-xl p-3"><div className="text-slate-400">95% Coverage</div><div className="text-base font-mono font-bold text-emerald-300">${fc.coverage_pct}%</div></div>
              <div className="glass-card-subtle rounded-xl p-3"><div className="text-slate-400">Flagged Hours</div><div className="text-base font-mono font-bold text-amber-300">${m.forecast.high_uncertainty_count} / 24</div></div>
            </div>
          </div>

          <div className="glass-card rounded-2xl p-5 space-y-3">
            <h2 className="text-base font-semibold text-white">Layer 3: MO-DQN vs Exhaustive Benchmark (${sc.preset})</h2>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
              <div className="glass-card-subtle rounded-xl p-3"><div className="text-slate-400">Baseline Cost</div><div className="text-base font-mono font-bold text-amber-300">₹${sc.baseline.cost_inr}</div></div>
              <div className="glass-card-subtle rounded-xl p-3"><div className="text-slate-400">Benchmark Cost</div><div className="text-base font-mono font-bold text-emerald-300">₹${sc.benchmark.cost_inr}</div></div>
              <div className="glass-card-subtle rounded-xl p-3"><div className="text-slate-400">MO-DQN Cost</div><div className="text-base font-mono font-bold text-cyan-300">₹${sc.mo_dqn.cost_inr}</div></div>
              <div className="glass-card-subtle rounded-xl p-3"><div className="text-slate-400">PAR (Base → DQN)</div><div className="text-base font-mono font-bold text-white">${sc.baseline.par} → ${sc.mo_dqn.par}</div></div>
              <div className="glass-card-subtle rounded-xl p-3"><div className="text-slate-400">DQN Objective Gap</div><div className="text-base font-mono font-bold text-cyan-300">${sc.comparison_gap.objective_gap_pct}%</div></div>
              <div className="glass-card-subtle rounded-xl p-3"><div className="text-slate-400">Decisions Logged</div><div className="text-base font-mono font-bold text-slate-200">${sc.decisions_logged}</div></div>
            </div>
            <div className="rounded-xl bg-slate-900/70 border border-slate-800 px-3 py-2 text-xs flex flex-wrap items-center justify-between gap-2">
              <span className="text-slate-400">Puma Optimizer Tuning:</span>
              ${sc.puma_tuning && sc.puma_tuning.tuned ? html`
                <span className="font-mono text-violet-300">
                  ₹${sc.puma_tuning.cost_inr}/day · PAR ${sc.puma_tuning.par} · Gap ${sc.puma_tuning.objective_gap_vs_benchmark_pct}% · w=(${sc.puma_tuning.tuned_weights.w_cost}, ${sc.puma_tuning.tuned_weights.w_par}, ${sc.puma_tuning.tuned_weights.w_disc})
                </span>
              ` : html`
                <span className="font-mono text-slate-500">Not run yet (trigger from Smart Scheduler)</span>
              `}
            </div>
          </div>
        </div>

        <!-- Visual Validation Graphs -->
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="glass-card rounded-2xl p-5 space-y-2">
            <h3 className="text-sm font-semibold text-white">Household Strategy Comparison (Daily Bill ₹)</h3>
            <p className="text-xs text-slate-400">Measured daily household expenditure across scheduling methods under ${meta.scenario}.</p>
            <div className="h-[220px] w-full">
              <${Recharts.ResponsiveContainer} width="100%" height="100%">
                <${Recharts.BarChart} data=${strategyChartData} margin=${{ top: 10, right: 14, left: -8, bottom: 0 }}>
                  <${Recharts.CartesianGrid} strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <${Recharts.XAxis} dataKey="name" stroke="#94a3b8" tick=${{ fontSize: 11 }} />
                  <${Recharts.YAxis} stroke="#94a3b8" tick=${{ fontSize: 11 }} unit=" ₹" />
                  <${Recharts.Tooltip} />
                  <${Recharts.Bar} dataKey="cost_inr" fill="#22d3ee" radius=${[6, 6, 0, 0]} name="Daily Cost (₹)" isAnimationActive=${false} />
                </${Recharts.BarChart}>
              </${Recharts.ResponsiveContainer}>
            </div>
          </div>

          <div className="glass-card rounded-2xl p-5 space-y-2">
            <h3 className="text-sm font-semibold text-white">50-Home Community Peak Comparison (kW)</h3>
            <p className="text-xs text-slate-400">Transformer limit ${rb.transformer_capacity_kw} kW vs Unoptimized, Selfish, and Rebound Guard.</p>
            <div className="h-[220px] w-full">
              <${Recharts.ResponsiveContainer} width="100%" height="100%">
                <${Recharts.BarChart} data=${reboundChartData} margin=${{ top: 10, right: 14, left: -8, bottom: 0 }}>
                  <${Recharts.CartesianGrid} strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <${Recharts.XAxis} dataKey="name" stroke="#94a3b8" tick=${{ fontSize: 11 }} />
                  <${Recharts.YAxis} stroke="#94a3b8" tick=${{ fontSize: 11 }} unit=" kW" />
                  <${Recharts.Tooltip} />
                  <${Recharts.ReferenceLine} y=${rb.transformer_capacity_kw} stroke="#ef4444" strokeDasharray="5 4" />
                  <${Recharts.Bar} dataKey="peak_kw" fill="#10b981" radius=${[6, 6, 0, 0]} name="Community Peak (kW)" isAnimationActive=${false} />
                </${Recharts.BarChart}>
              </${Recharts.ResponsiveContainer}>
            </div>
          </div>
        </div>

        <!-- Stage 3 Rebound + Stage 4 SCADA/Grid/Budget Summary -->
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="glass-card rounded-2xl p-5 space-y-2 text-xs">
            <h3 className="text-sm font-semibold text-white">50-Home Community Rebound Guard</h3>
            <div className="space-y-1.5 text-slate-300">
              <div className="flex justify-between"><span>Assumed Tx Capacity:</span><span className="font-mono text-cyan-300">${rb.transformer_capacity_kw} kW</span></div>
              <div className="flex justify-between"><span>Unoptimized Peak / PAR:</span><span className="font-mono">${rb.unoptimized.community_peak_kw} kW / ${rb.unoptimized.community_par}</span></div>
              <div className="flex justify-between"><span>Selfish Peak / PAR:</span><span className="font-mono text-red-300">${rb.selfish.community_peak_kw} kW / ${rb.selfish.community_par}</span></div>
              <div className="flex justify-between"><span>Rebound Guard Peak / PAR:</span><span className="font-mono text-emerald-300 font-bold">${rb.rebound_guard.community_peak_kw} kW / ${rb.rebound_guard.community_par}</span></div>
              <div className="flex justify-between"><span>Extra Cost vs Selfish:</span><span className="font-mono">₹${rb.comparison.extra_cost_vs_selfish_inr}/home</span></div>
              <div className="flex justify-between"><span>Lock / Window Violations:</span><span className="font-mono text-emerald-300">${rb.rebound_guard.locks_violated + rb.rebound_guard.windows_violated}</span></div>
            </div>
          </div>

          <div className="glass-card rounded-2xl p-5 space-y-2 text-xs">
            <h3 className="text-sm font-semibold text-white">SCADA 2×2 ANOVA &amp; EV/PV Grid</h3>
            <div className="space-y-1.5 text-slate-300">
              <div className="flex justify-between"><span>Chiller F (vs F_crit ${sd.f_crit}):</span><span className="font-mono text-cyan-300">${sd.chiller_f_stat} (${sd.chiller_p_display})</span></div>
              <div className="flex justify-between"><span>AC F / Interaction F:</span><span className="font-mono">${sd.ac_f_stat} / ${sd.interaction_f_stat}</span></div>
              <div className="flex justify-between"><span>EV ΔV% (${gr.num_evs} EVs Uncoord → Coord):</span><span className="font-mono text-emerald-300">${gr.uncoordinated.max_voltage_drop_pct}% → ${gr.coordinated.max_voltage_drop_pct}%</span></div>
              <div className="flex justify-between"><span>PV Self-Consumption:</span><span className="font-mono text-emerald-300">${gr.pv_summary.self_consumption_pct}%</span></div>
              <div className="flex justify-between"><span>Min Battery SoC Seen:</span><span className="font-mono text-cyan-300">${gr.min_soc_seen_pct}% (≥ ${gr.reserve_floor_pct}%)</span></div>
              <div className="flex justify-between"><span>Est. BESS Degradation:</span><span className="font-mono">₹${gr.degradation_cost_inr_per_kwh}/kWh</span></div>
            </div>
          </div>

          <div className="glass-card rounded-2xl p-5 space-y-2 text-xs">
            <h3 className="text-sm font-semibold text-white">Budget Sentinel, Anomalies &amp; Health</h3>
            <div className="space-y-1.5 text-slate-300">
              <div className="flex justify-between"><span>Monthly Budget:</span><span className="font-mono">₹${bh.monthly_budget_inr.toLocaleString()}</span></div>
              <div className="flex justify-between"><span>30-Day Projection:</span><span className=${'font-mono ' + (bh.over_budget ? 'text-amber-300' : 'text-emerald-300')}>₹${bh.projected_30_day_spend_inr.toLocaleString()}</span></div>
              <div className="flex justify-between"><span>Post-Trim Projection:</span><span className="font-mono text-cyan-300">₹${bh.post_trim_projected_30_day_inr.toLocaleString()}</span></div>
              <div className="flex justify-between"><span>Possible Anomalies Flagged:</span><span className="font-mono text-amber-300">${bh.possible_anomalies_count}</span></div>
              <div className="flex justify-between"><span>Injected Found / False Alarms:</span><span className="font-mono text-emerald-300">${bh.injected_found}/${bh.injected_total} · ${bh.false_alarms} FA</span></div>
              <div className="flex justify-between"><span>Energy Health Score:</span><span className="font-mono text-emerald-300 font-bold">${bh.health_score}/100 (${bh.health_grade})</span></div>
            </div>
          </div>
        </div>

        <!-- Final Observations & Conclusions -->
        ${observations && observations.length > 0 && html`
          <div className="glass-card rounded-2xl p-5 space-y-2.5">
            <h3 className="text-sm font-semibold text-white">Measured Observations &amp; Conclusions</h3>
            <ul className="space-y-1.5 text-xs text-slate-300 leading-relaxed">
              ${observations.map((obs, idx) => html`
                <li key=${idx} className="flex items-start gap-2">
                  <span className="font-mono text-cyan-300 shrink-0">${idx + 1}.</span>
                  <span>${obs}</span>
                </li>
              `)}
            </ul>
          </div>
        `}

        <!-- Synopsis Reference Values (Strictly Separated) -->
        <div className="glass-card-subtle rounded-2xl p-5 border border-slate-700/70">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-200">${syn.label}</h3>
              <p className="text-[11px] text-slate-400">
                Literature benchmarks quoted from the project synopsis — displayed strictly separately from GridSathi's measured results above.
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
