/* Page 3: Smart Appliance Scheduler — Exhaustive Benchmark, NumPy MO-DQN, Pareto & Trust Gate */
window.GridSathiSchedulerPage = (function () {
  const React = window.React;
  const html = window.htm.bind(React.createElement);
  const Icons = window.GridSathiIcons;

  function fmtHour(h) {
    return String(((Number(h) % 24) + 24) % 24).padStart(2, '0') + ':00';
  }

  function fmtWindow(app) {
    if (app.type === 'Critical' || app.window_mode === 'fixed') return 'Fixed 24h';
    const ws = fmtHour(app.window_start);
    const we = app.window_end === 24 ? '24:00' : fmtHour(app.window_end);
    if (app.window_mode === 'start_only') return 'Start ' + ws + '–' + fmtHour(Number(app.window_end) - 1);
    if (app.window_mode === 'contain_overnight' || Number(app.window_start) > Number(app.window_end)) {
      return ws + '–' + we + ' (+1d)';
    }
    return ws + '–' + we;
  }

  function KpiCard({ title, value, sub, tone }) {
    const toneClass = tone === 'warn'
      ? 'border-amber-500/35 text-amber-300'
      : tone === 'good'
      ? 'border-emerald-500/30 text-emerald-300'
      : 'border-cyan-500/20 text-cyan-300';
    return html`
      <div className=${'glass-card rounded-2xl p-4 border ' + toneClass}>
        <div className="text-[11px] uppercase tracking-wider text-slate-400 font-medium">${title}</div>
        <div className="mt-1.5 text-xl font-bold font-mono text-white">${value}</div>
        <div className="mt-1 text-xs text-slate-400">${sub}</div>
      </div>
    `;
  }

  function TimelineTooltip({ active, payload, label }) {
    if (!active || !payload || !payload.length) return null;
    const row = payload[0].payload;
    return html`
      <div className="glass-card rounded-xl p-3 border border-cyan-500/30 text-xs space-y-1 shadow-xl">
        <div className="font-mono font-semibold text-cyan-200">${label} · Tariff ₹${row.tariff_inr}/kWh</div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">Baseline (Usual):</span>
          <span className="font-mono text-amber-300 font-semibold">${row.baseline_kw} kW</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">MO-DQN (Gated):</span>
          <span className="font-mono text-cyan-300 font-semibold">${row.dqn_kw} kW</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">Exhaustive Benchmark:</span>
          <span className="font-mono text-emerald-300 font-semibold">${row.benchmark_kw} kW</span>
        </div>
        ${row.puma_kw !== undefined && html`
          <div className="flex justify-between gap-4">
            <span className="text-slate-400">Puma-Tuned MO-DQN:</span>
            <span className="font-mono text-violet-300 font-semibold">${row.puma_kw} kW</span>
          </div>
        `}
        <div className="flex justify-between gap-4 border-t border-slate-700/60 pt-1">
          <span className="text-slate-400">Community Forecast:</span>
          <span className="font-mono text-slate-200">${row.community_forecast_kw} kW</span>
        </div>
      </div>
    `;
  }

  function ParetoTooltip({ active, payload }) {
    if (!active || !payload || !payload.length) return null;
    const row = payload[0].payload;
    return html`
      <div className="glass-card rounded-xl p-3 border border-cyan-500/30 text-xs space-y-1 shadow-xl">
        <div className="font-mono font-semibold text-cyan-200">Pareto Point</div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">Daily Cost:</span>
          <span className="font-mono text-white font-semibold">₹${row.cost_inr}</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">Peak Load:</span>
          <span className="font-mono text-cyan-300">${row.peak_kw} kW (PAR ${row.par})</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">Discomfort Shift:</span>
          <span className="font-mono text-amber-300">${row.discomfort_hours}h</span>
        </div>
        ${row.weights && html`<div className="text-[10px] text-slate-400 pt-1">Weights (c,p,d): ${row.weights}</div>`}
      </div>
    `;
  }

  function RewardTooltip({ active, payload, label }) {
    if (!active || !payload || !payload.length) return null;
    const row = payload[0].payload;
    return html`
      <div className="glass-card rounded-xl p-2.5 border border-cyan-500/30 text-xs space-y-1 shadow-xl">
        <div className="font-mono font-semibold text-cyan-200">Episode ${label}</div>
        <div className="text-slate-300">Episode Reward: <span className="font-mono text-slate-100">${row.reward}</span></div>
        <div className="text-cyan-300">20-ep Moving Avg: <span className="font-mono font-semibold">${row.moving_avg}</span></div>
      </div>
    `;
  }

  function ReboundTooltip({ active, payload, label }) {
    if (!active || !payload || !payload.length) return null;
    const row = payload[0].payload;
    return html`
      <div className="glass-card rounded-xl p-3 border border-cyan-500/30 text-xs space-y-1 shadow-xl">
        <div className="font-mono font-semibold text-cyan-200">${label} · Tariff ₹${row.tariff_inr}/kWh</div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">No Optimization:</span>
          <span className="font-mono text-amber-300 font-semibold">${row.unoptimized_kw} kW</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">Selfish Bill-Only:</span>
          <span className="font-mono text-red-300 font-semibold">${row.selfish_kw} kW</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-slate-400">Rebound Guard:</span>
          <span className="font-mono text-emerald-300 font-semibold">${row.rebound_guard_kw} kW</span>
        </div>
        <div className="flex justify-between gap-4 border-t border-slate-700/60 pt-1">
          <span className="text-slate-400">Transformer Cap:</span>
          <span className="font-mono text-slate-200">${row.transformer_capacity_kw} kW</span>
        </div>
      </div>
    `;
  }

  function PumaConvergenceTooltip({ active, payload, label }) {
    if (!active || !payload || !payload.length) return null;
    const row = payload[0].payload;
    const w = row.tuned_weights || {};
    return html`
      <div className="glass-card rounded-xl p-3 border border-violet-500/35 text-xs space-y-1 shadow-xl">
        <div className="font-mono font-semibold text-violet-200">Iteration ${label} · ${row.phase}</div>
        <div className="text-slate-300">Best Objective Loss: <span className="font-mono text-cyan-300 font-semibold">${row.best_objective}</span></div>
        <div className="text-[11px] text-slate-400 font-mono">
          Weights: cost ${w.w_cost} · par ${w.w_par} · comfort ${w.w_disc}
        </div>
      </div>
    `;
  }

  return function SchedulerPage({
    schedulerData,
    reboundData,
    onRunPreset,
    onRunPumaTune,
    onSaveAppliances,
    onSubmitDecision,
    onRunRebound,
    busy,
  }) {
    const Recharts = window.Recharts;
    const [selectedSource, setSelectedSource] = React.useState('dqn');
    const [editingSchedule, setEditingSchedule] = React.useState(false);
    const [editedStarts, setEditedStarts] = React.useState({});
    const [decisionNote, setDecisionNote] = React.useState('');
    const [draftApps, setDraftApps] = React.useState([]);
    const [appErr, setAppErr] = React.useState('');
    const [decErr, setDecErr] = React.useState('');
    const [penaltyInput, setPenaltyInput] = React.useState('12');
    const [capInput, setCapInput] = React.useState('');
    const [pumaPop, setPumaPop] = React.useState('5');
    const [pumaIter, setPumaIter] = React.useState('7');
    const [pumaBusy, setPumaBusy] = React.useState(false);
    const [pumaErr, setPumaErr] = React.useState('');

    React.useEffect(() => {
      if (!schedulerData || !schedulerData.scheduler) return;
      const sc = schedulerData.scheduler;
      const puma = schedulerData.puma_tuning || null;
      if (selectedSource === 'puma' && !puma) {
        setSelectedSource('dqn');
        return;
      }
      setDraftApps((sc.appliances_config || []).map((a) => Object.assign({}, a)));
      const gate = selectedSource === 'puma' && puma
        ? puma.trust_gate_puma
        : selectedSource === 'dqn'
        ? sc.trust_gate_dqn
        : sc.trust_gate_benchmark;
      if (gate && gate.safe_schedule && gate.safe_schedule.starts) {
        setEditedStarts(Object.assign({}, gate.safe_schedule.starts));
      }
    }, [schedulerData, selectedSource]);

    React.useEffect(() => {
      if (reboundData && reboundData.rebound) {
        setPenaltyInput(String(reboundData.rebound.peak_penalty_weight));
        setCapInput(String(reboundData.rebound.transformer_capacity_kw));
      }
    }, [reboundData]);

    if (!schedulerData || !schedulerData.scheduler) {
      return html`<div className="glass-card rounded-2xl p-8 text-center text-sm text-slate-400">Loading Smart Scheduler & Trust Gate...</div>`;
    }

    const { meta, scheduler: sc, puma_tuning: puma, active_decision: activeDec, decision_history: history } = schedulerData;
    const rb = reboundData && reboundData.rebound ? reboundData.rebound : null;
    const baseline = sc.baseline;
    const activeGate = selectedSource === 'puma' && puma
      ? puma.trust_gate_puma
      : selectedSource === 'dqn'
      ? sc.trust_gate_dqn
      : sc.trust_gate_benchmark;
    const proposed = activeGate.safe_schedule;
    const displayAfter = activeDec ? activeDec.after : proposed;
    const gap = sc.comparison_gap;
    const timelineChartData = (sc.timeline_24h || []).map((row, idx) => {
      if (puma && puma.trust_gate_puma && puma.trust_gate_puma.safe_schedule) {
        return Object.assign({}, row, {
          puma_kw: puma.trust_gate_puma.safe_schedule.hourly_load_kw[idx],
        });
      }
      return row;
    });

    async function handleRunPuma(e) {
      e.preventDefault();
      if (!onRunPumaTune) return;
      setPumaErr('');
      setPumaBusy(true);
      try {
        await onRunPumaTune(sc.preset, Number(pumaPop), Number(pumaIter), null);
      } catch (err) {
        setPumaErr(err.message);
      } finally {
        setPumaBusy(false);
      }
    }

    const dailySavings = Number((baseline.cost_inr - displayAfter.cost_inr).toFixed(2));
    const savingsPct = ((dailySavings / Math.max(baseline.cost_inr, 1e-6)) * 100).toFixed(1);
    const parRedPct = (((baseline.par - displayAfter.par) / Math.max(baseline.par, 1e-6)) * 100).toFixed(1);

    async function handleDecision(choice) {
      setDecErr('');
      try {
        await onSubmitDecision(
          choice,
          selectedSource,
          choice === 'Edit' ? editedStarts : null,
          decisionNote
        );
        if (choice === 'Edit') setEditingSchedule(false);
        setDecisionNote('');
      } catch (err) {
        setDecErr(err.message);
      }
    }

    async function handleSaveAppliances(e) {
      e.preventDefault();
      setAppErr('');
      try {
        const cleaned = draftApps.map((a) => Object.assign({}, a, {
          power_kw: Number(a.power_kw),
          duration_h: Number(a.duration_h),
          usual_start: Number(a.usual_start),
          window_start: Number(a.window_start),
          window_end: Number(a.window_end),
          locked: Boolean(a.locked),
        }));
        await onSaveAppliances(cleaned);
      } catch (err) {
        setAppErr(err.message);
      }
    }

    return html`
      <div className="space-y-5">
        <!-- Header + Weight Presets -->
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold text-white">Layer 3: Smart Appliance Scheduler & Trust Gate</h1>
            <p className="text-xs text-slate-400">
              Household base (${sc.household_base_kw} kW) + ${sc.effective_appliances.length} appliances · Community forecast guides stressed hours without double-counting · Scenario: <span className="text-cyan-300">${sc.scenario}</span>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-1 bg-slate-900/90 p-1 rounded-xl border border-slate-800">
              ${Object.keys(sc.presets).map((pName) => {
                const active = sc.preset === pName;
                return html`
                  <button
                    key=${pName}
                    disabled=${busy}
                    onClick=${() => onRunPreset(pName, 42)}
                    className=${'px-3 py-1.5 rounded-lg text-xs font-medium transition ' + (
                      active
                        ? 'bg-cyan-500 text-slate-950 font-semibold'
                        : 'text-slate-300 hover:text-white hover:bg-slate-800'
                    )}
                  >
                    ${pName}
                  </button>
                `;
              })}
            </div>
            <button
              disabled=${busy}
              onClick=${() => onRunPreset(sc.preset, Math.floor(Math.random() * 900) + 10)}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-800/90 hover:bg-slate-700 border border-slate-700 text-xs text-slate-200 transition"
              title="Retrain NumPy MO-DQN with a fresh seed"
            >
              <${Icons.RotateCcw} className="w-3.5 h-3.5" />
              Re-train MO-DQN
            </button>
          </div>
        </div>

        <!-- Uncertainty / Approval Status Banner -->
        <div className=${'glass-card rounded-2xl p-4 border flex flex-wrap items-center justify-between gap-3 ' + (
          activeGate.high_uncertainty_active
            ? 'border-amber-500/40 bg-amber-950/20'
            : 'border-emerald-500/30 bg-emerald-950/15'
        )}>
          <div className="flex items-start gap-3">
            <div className=${'mt-0.5 ' + (activeGate.high_uncertainty_active ? 'text-amber-300' : 'text-emerald-300')}>
              <${activeGate.high_uncertainty_active ? Icons.AlertTriangle : Icons.ShieldCheck} className="w-5 h-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-semibold text-white">
                  ${activeGate.high_uncertainty_active
                    ? 'Trust Gate Warning: High Forecast Uncertainty — Approval Required (≤2h Shift Cap)'
                    : 'Trust Gate Nominal — All Safety Invariants Verified'}
                </span>
                ${activeDec && html`
                  <span className=${'text-[11px] font-mono px-2 py-0.5 rounded border ' + (
                    activeDec.choice === 'Rejected'
                      ? 'bg-slate-800 text-slate-300 border-slate-600'
                      : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                  )}>
                    ${activeDec.choice} (${activeDec.source_model}) @ ${activeDec.timestamp}
                  </span>
                `}
              </div>
              <p className="text-xs text-slate-300 mt-0.5">
                Weights (${sc.preset}): Cost ${sc.weights.w_cost} · PAR ${sc.weights.w_par} · Comfort ${sc.weights.w_disc}
                ${activeGate.high_uncertainty_active && activeGate.uncertainty_reasons.length > 0
                  ? ' · ' + activeGate.uncertainty_reasons[0]
                  : ''}
              </p>
              ${activeGate.capped_moves && activeGate.capped_moves.length > 0 && html`
                <p className="text-xs text-amber-300 mt-1">
                  Capped moves: ${activeGate.capped_moves.join(' | ')}
                </p>
              `}
            </div>
          </div>
          <div className="text-xs font-mono text-slate-400">
            Source: <span className="text-cyan-300">${meta.data_source_label}</span>
          </div>
        </div>

        <!-- Before vs After KPI Cards -->
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          <${KpiCard}
            title="Household Daily Cost (Before → After)"
            value=${'₹' + baseline.cost_inr.toFixed(2) + ' → ₹' + displayAfter.cost_inr.toFixed(2)}
            sub=${(dailySavings >= 0 ? 'Saves ₹' + dailySavings.toFixed(2) : 'Adds ₹' + Math.abs(dailySavings).toFixed(2)) + '/day (' + savingsPct + '%)'}
            tone=${dailySavings >= 0 ? 'good' : 'warn'}
          />
          <${KpiCard}
            title="Peak-to-Average Ratio (PAR)"
            value=${baseline.par.toFixed(2) + ' → ' + displayAfter.par.toFixed(2)}
            sub=${'PAR change: ' + parRedPct + '% · Peak ' + baseline.peak_kw + ' → ' + displayAfter.peak_kw + ' kW'}
            tone=${displayAfter.par <= baseline.par ? 'good' : 'warn'}
          />
          <${KpiCard}
            title="MO-DQN vs Exhaustive Benchmark"
            value=${'Gap ' + gap.objective_gap_pct.toFixed(2) + '%'}
            sub=${'Bench ₹' + gap.benchmark_cost_inr.toFixed(2) + ' (PAR ' + gap.benchmark_par + ') · DQN ₹' + gap.dqn_cost_inr.toFixed(2) + ' (PAR ' + gap.dqn_par + ')'}
            tone="cyan"
          />
          <${KpiCard}
            title="Comfort Shift & Search Space"
            value=${displayAfter.discomfort_hours + 'h total shift'}
            sub=${'Exhaustive checked ' + gap.evaluated_combinations.toLocaleString() + ' combos · ' + sc.dqn_training.episodes + ' DQN eps'}
            tone="cyan"
          />
        </div>

        <!-- 24h Schedule Timeline + Trust Gate Decision Panel -->
        <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
          <div className="xl:col-span-2 glass-card rounded-2xl p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-white">24-Hour Household Load: Baseline vs Exhaustive Benchmark vs MO-DQN</h2>
                <p className="text-xs text-slate-400">
                  Both optimizers run through the Trust Gate. Shifted loads avoid high-tariff ₹9/kWh evening hours (18:00–22:00) and community feeder peaks.
                </p>
              </div>
            </div>

            <div className="h-[310px] w-full">
              <${Recharts.ResponsiveContainer} width="100%" height="100%">
                <${Recharts.ComposedChart} data=${timelineChartData} margin=${{ top: 10, right: 16, left: -10, bottom: 0 }}>
                  <${Recharts.CartesianGrid} strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <${Recharts.XAxis} dataKey="hour_label" stroke="#94a3b8" tick=${{ fontSize: 11 }} />
                  <${Recharts.YAxis} stroke="#94a3b8" tick=${{ fontSize: 11 }} unit=" kW" />
                  <${Recharts.Tooltip} content=${html`<${TimelineTooltip} />`} />
                  <${Recharts.Legend} wrapperStyle=${{ fontSize: 11 }} formatter=${(v) => html`<span className="text-slate-300">${v}</span>`} />
                  <${Recharts.Line} type="stepAfter" dataKey="baseline_kw" stroke="#f59e0b" strokeDasharray="5 4" strokeWidth={2} dot=${false} name="Baseline (Usual)" isAnimationActive=${false} />
                  <${Recharts.Line} type="stepAfter" dataKey="benchmark_kw" stroke="#10b981" strokeWidth={2.2} dot=${false} name="Exhaustive Benchmark" isAnimationActive=${false} />
                  <${Recharts.Line} type="stepAfter" dataKey="dqn_kw" stroke="#22d3ee" strokeWidth={2.5} dot=${false} name="MO-DQN (Gated)" isAnimationActive=${false} />
                  ${puma && html`
                    <${Recharts.Line} type="stepAfter" dataKey="puma_kw" stroke="#a78bfa" strokeWidth={2.3} strokeDasharray="3 2" dot=${false} name="Puma-Tuned MO-DQN" isAnimationActive=${false} />
                  `}
                </${Recharts.ComposedChart}>
              </${Recharts.ResponsiveContainer}>
            </div>

            <!-- Appliance Schedule Comparison Table -->
            <div className="overflow-x-auto pt-2">
              <table className="w-full text-xs text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400">
                    <th className="py-2 pr-3 font-medium">Appliance</th>
                    <th className="py-2 px-2 font-medium">Type</th>
                    <th className="py-2 px-2 font-medium">Power</th>
                    <th className="py-2 px-2 font-medium">Usual</th>
                    <th className="py-2 px-2 font-medium">Benchmark</th>
                    <th className="py-2 px-2 font-medium">MO-DQN</th>
                    ${puma && html`<th className="py-2 px-2 font-medium text-violet-300">Puma</th>`}
                    <th className="py-2 pl-2 font-medium">Shift</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  ${proposed.items.map((item) => {
                    const benchItem = sc.trust_gate_benchmark.safe_schedule.items.find((b) => b.id === item.id);
                    const dqnItem = sc.trust_gate_dqn.safe_schedule.items.find((d) => d.id === item.id);
                    const pumaItem = puma && puma.trust_gate_puma
                      ? puma.trust_gate_puma.safe_schedule.items.find((p) => p.id === item.id)
                      : null;
                    const shift = item.shift_hours;
                    return html`
                      <tr key=${item.id} className="hover:bg-slate-900/50">
                        <td className="py-2 pr-3 font-medium text-slate-100 flex items-center gap-1.5">
                          ${item.locked && html`<${Icons.Lock} className="w-3.5 h-3.5 text-amber-300 shrink-0" />`}
                          <span>${item.name}</span>
                        </td>
                        <td className="py-2 px-2 text-slate-400">${item.type}</td>
                        <td className="py-2 px-2 font-mono text-slate-300">${item.power_kw} kW × ${item.duration_h}h</td>
                        <td className="py-2 px-2 font-mono text-slate-400">${fmtHour(item.usual_start)}</td>
                        <td className="py-2 px-2 font-mono text-emerald-300">${benchItem ? fmtHour(benchItem.scheduled_start) : '-'}</td>
                        <td className="py-2 px-2 font-mono text-cyan-300">${dqnItem ? fmtHour(dqnItem.scheduled_start) : '-'}</td>
                        ${puma && html`
                          <td className="py-2 px-2 font-mono text-violet-300">${pumaItem ? fmtHour(pumaItem.scheduled_start) : '-'}</td>
                        `}
                        <td className=${'py-2 pl-2 font-mono ' + (shift > 0 ? 'text-amber-300' : 'text-slate-500')}>
                          ${shift > 0 ? shift + 'h' : '0h'}
                        </td>
                      </tr>
                    `;
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <!-- Trust Gate Review & Decision Actions -->
          <div className="glass-card rounded-2xl p-5 flex flex-col justify-between space-y-4">
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-white">Trust Gate Review</h2>
                <div className="flex items-center gap-1 bg-slate-900 p-0.5 rounded-lg border border-slate-800 text-[11px]">
                  <button
                    onClick=${() => setSelectedSource('dqn')}
                    className=${'px-2 py-1 rounded-md font-medium transition ' + (selectedSource === 'dqn' ? 'bg-cyan-500 text-slate-950 font-semibold' : 'text-slate-400 hover:text-white')}
                  >
                    MO-DQN
                  </button>
                  <button
                    onClick=${() => setSelectedSource('benchmark')}
                    className=${'px-2 py-1 rounded-md font-medium transition ' + (selectedSource === 'benchmark' ? 'bg-emerald-500 text-slate-950 font-semibold' : 'text-slate-400 hover:text-white')}
                  >
                    Benchmark
                  </button>
                  ${puma && html`
                    <button
                      onClick=${() => setSelectedSource('puma')}
                      className=${'px-2 py-1 rounded-md font-medium transition ' + (selectedSource === 'puma' ? 'bg-violet-400 text-slate-950 font-semibold' : 'text-slate-400 hover:text-white')}
                    >
                      Puma
                    </button>
                  `}
                </div>
              </div>

              <!-- Safety Checks -->
              <div className="space-y-1.5">
                ${activeGate.safety_checks.map((chk) => html`
                  <div
                    key=${chk.id}
                    className=${'rounded-xl px-3 py-2 text-xs border flex items-start gap-2 ' + (
                      chk.warning
                        ? 'bg-amber-950/30 border-amber-500/35 text-amber-200'
                        : chk.passed
                        ? 'bg-emerald-950/20 border-emerald-500/25 text-emerald-200'
                        : 'bg-red-950/30 border-red-500/35 text-red-200'
                    )}
                  >
                    <${chk.warning ? Icons.AlertTriangle : Icons.CheckCircle} className="w-4 h-4 shrink-0 mt-0.5" />
                    <span>${chk.label}</span>
                  </div>
                `)}
              </div>

              <!-- Plain-language numeric reasons -->
              <div className="space-y-1.5 max-h-56 overflow-y-auto pr-1">
                <div className="text-[11px] uppercase tracking-wider text-slate-400 font-medium">Numeric Explanations</div>
                ${activeGate.explanations.map((ex) => html`
                  <div key=${ex.appliance_id} className="glass-card-subtle rounded-lg p-2.5 text-[11px] text-slate-300 leading-relaxed">
                    ${ex.reason}
                  </div>
                `)}
              </div>

              ${editingSchedule && html`
                <div className="rounded-xl bg-slate-900/90 border border-cyan-500/30 p-3 space-y-2">
                  <div className="text-xs font-semibold text-cyan-200">Edit Start Hours (validated by Trust Gate)</div>
                  <div className="space-y-1.5 max-h-44 overflow-y-auto">
                    ${sc.effective_appliances.filter((a) => a.type !== 'Critical' && !a.locked).map((app) => html`
                      <div key=${app.id} className="flex items-center justify-between gap-2 text-xs">
                        <span className="text-slate-300">${app.name}</span>
                        <input
                          type="number"
                          min="0"
                          max="23"
                          value=${editedStarts[app.id] !== undefined ? editedStarts[app.id] : app.usual_start}
                          onChange=${(e) => {
                            const val = Math.max(0, Math.min(23, Number(e.target.value) || 0));
                            setEditedStarts(Object.assign({}, editedStarts, { [app.id]: val }));
                          }}
                          className="w-16 bg-slate-950 border border-slate-700 rounded px-2 py-1 text-xs font-mono text-cyan-200"
                        />
                      </div>
                    `)}
                  </div>
                </div>
              `}
            </div>

            <div className="space-y-2 pt-2 border-t border-slate-800">
              <input
                type="text"
                value=${decisionNote}
                onChange=${(e) => setDecisionNote(e.target.value)}
                placeholder="Optional audit note for Decision History..."
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-400"
              />
              ${decErr && html`<div className="text-xs text-red-400">${decErr}</div>`}
              <div className="grid grid-cols-2 gap-2">
                <button
                  disabled=${busy}
                  onClick=${() => handleDecision('Accept')}
                  className="py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs transition"
                >
                  ${activeGate.requires_approval ? 'Approve & Accept' : 'Accept Schedule'}
                </button>
                <button
                  disabled=${busy}
                  onClick=${() => handleDecision('Reject')}
                  className="py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-xs font-medium transition"
                >
                  Reject (Keep Baseline)
                </button>
              </div>
              ${!editingSchedule ? html`
                <button
                  disabled=${busy}
                  onClick=${() => setEditingSchedule(true)}
                  className="w-full py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-xs text-cyan-300 transition"
                >
                  Edit Start Times Manually
                </button>
              ` : html`
                <div className="flex gap-2">
                  <button
                    disabled=${busy}
                    onClick=${() => handleDecision('Edit')}
                    className="flex-1 py-1.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-semibold text-xs transition"
                  >
                    Apply Edit via Trust Gate
                  </button>
                  <button
                    onClick=${() => setEditingSchedule(false)}
                    className="px-3 py-1.5 rounded-xl bg-slate-800 text-slate-300 text-xs"
                  >
                    Cancel
                  </button>
                </div>
              `}
            </div>
          </div>
        </div>

        <!-- MO-DQN Training Reward Curve + Pareto Frontier -->
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="glass-card rounded-2xl p-5 space-y-2">
            <div>
              <h2 className="text-base font-semibold text-white">MO-DQN Training Reward Curve (${sc.dqn_training.episodes} Episodes)</h2>
              <p className="text-xs text-slate-400">${sc.dqn_training.engine}</p>
            </div>
            <div className="h-[250px] w-full">
              <${Recharts.ResponsiveContainer} width="100%" height="100%">
                <${Recharts.LineChart} data=${sc.dqn_training.reward_curve} margin=${{ top: 10, right: 12, left: -12, bottom: 0 }}>
                  <${Recharts.CartesianGrid} strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <${Recharts.XAxis} dataKey="episode" stroke="#94a3b8" tick=${{ fontSize: 10 }} />
                  <${Recharts.YAxis} stroke="#94a3b8" tick=${{ fontSize: 10 }} />
                  <${Recharts.Tooltip} content=${html`<${RewardTooltip} />`} />
                  <${Recharts.Legend} wrapperStyle=${{ fontSize: 11 }} formatter=${(v) => html`<span className="text-slate-300">${v}</span>`} />
                  <${Recharts.Line} type="monotone" dataKey="reward" stroke="rgba(148,163,184,0.35)" dot=${false} name="Episode Reward" isAnimationActive=${false} />
                  <${Recharts.Line} type="monotone" dataKey="moving_avg" stroke="#22d3ee" strokeWidth={2.2} dot=${false} name="20-ep Moving Avg" isAnimationActive=${false} />
                </${Recharts.LineChart}>
              </${Recharts.ResponsiveContainer}>
            </div>
          </div>

          <div className="glass-card rounded-2xl p-5 space-y-2">
            <div>
              <h2 className="text-base font-semibold text-white">Multi-Objective Pareto Frontier (Cost vs Peak Load)</h2>
              <p className="text-xs text-slate-400">Non-dominated schedules across weight combinations (hover points for PAR & discomfort hours).</p>
            </div>
            <div className="h-[250px] w-full">
              <${Recharts.ResponsiveContainer} width="100%" height="100%">
                <${Recharts.ScatterChart} margin=${{ top: 10, right: 16, left: -8, bottom: 4 }}>
                  <${Recharts.CartesianGrid} strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <${Recharts.XAxis} type="number" dataKey="cost_inr" name="Cost" unit=" ₹" stroke="#94a3b8" tick=${{ fontSize: 10 }} domain=${['auto', 'auto']} />
                  <${Recharts.YAxis} type="number" dataKey="peak_kw" name="Peak" unit=" kW" stroke="#94a3b8" tick=${{ fontSize: 10 }} domain=${['auto', 'auto']} />
                  <${Recharts.Tooltip} content=${html`<${ParetoTooltip} />`} />
                  <${Recharts.Scatter} name="Pareto Frontier" data=${sc.pareto_frontier} fill="#10b981" isAnimationActive=${false} />
                </${Recharts.ScatterChart}>
              </${Recharts.ResponsiveContainer}>
            </div>
          </div>
        </div>

        <!-- Puma Optimizer (PO) MO-DQN Hyperparameter / Reward Weight Tuning -->
        <div className="glass-card rounded-2xl p-5 border border-violet-500/30 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex flex-wrap items-center gap-2 mb-1">
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-violet-500/15 text-violet-300 border border-violet-400/30">
                  Metaheuristic Tuning · Abdollahzadeh et al. (2024)
                </span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-cyan-500/10 text-cyan-300 border border-cyan-500/25">
                  Target Preset: ${sc.preset}
                </span>
              </div>
              <h2 className="text-lg font-bold text-white">Puma Optimizer (PO) — Automated MO-DQN Reward Weight Tuning</h2>
              <p className="text-xs text-slate-300 mt-0.5">
                Executes PO Inexperienced (dual Explore + Exploit) and Experienced (adaptive phase switching) phases to tune (w_cost, w_par, w_disc) and passes the resulting schedule through the Trust Gate.
              </p>
            </div>

            <form
              onSubmit=${handleRunPuma}
              className="flex flex-wrap items-center gap-2 bg-slate-900/85 border border-slate-800 rounded-xl p-2 text-xs"
            >
              <label className="text-slate-400">Pop:</label>
              <input
                type="number"
                min="3"
                max="12"
                value=${pumaPop}
                onChange=${(e) => setPumaPop(e.target.value)}
                className="w-14 bg-slate-950 border border-slate-700 rounded-lg px-2 py-1 font-mono text-violet-200"
              />
              <label className="text-slate-400">Iter:</label>
              <input
                type="number"
                min="4"
                max="15"
                value=${pumaIter}
                onChange=${(e) => setPumaIter(e.target.value)}
                className="w-14 bg-slate-950 border border-slate-700 rounded-lg px-2 py-1 font-mono text-violet-200"
              />
              <button
                type="submit"
                disabled=${busy || pumaBusy}
                className="px-3 py-1.5 rounded-lg bg-violet-500 hover:bg-violet-400 disabled:opacity-50 text-slate-950 font-semibold transition"
              >
                ${pumaBusy ? 'Tuning (~10s)...' : puma ? 'Re-tune with Puma' : 'Run Puma Optimizer'}
              </button>
            </form>
          </div>

          ${pumaErr && html`<div className="text-xs text-red-400">${pumaErr}</div>`}

          ${!puma ? html`
            <div className="rounded-xl bg-slate-900/60 border border-slate-800 p-4 text-xs text-slate-400">
              Puma Optimizer has not been run for the current scenario/preset yet. Click <strong className="text-violet-300">Run Puma Optimizer</strong> to tune MO-DQN weights against the <strong className="text-slate-200">${sc.preset}</strong> objective (runs ~10s locally in pure NumPy).
            </div>
          ` : html`
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
              <div className="glass-card-subtle rounded-xl p-3">
                <div className="text-[10px] uppercase tracking-wider text-slate-400">Tuned Weights (Cost / PAR / Comfort)</div>
                <div className="text-sm font-bold font-mono text-violet-300 mt-1">
                  ${puma.tuned_weights.w_cost} / ${puma.tuned_weights.w_par} / ${puma.tuned_weights.w_disc}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">
                  Preset: ${puma.target_weights.w_cost} / ${puma.target_weights.w_par} / ${puma.target_weights.w_disc}
                </div>
              </div>
              <div className="glass-card-subtle rounded-xl p-3">
                <div className="text-[10px] uppercase tracking-wider text-slate-400">Puma-Tuned Gated Cost</div>
                <div className="text-lg font-bold font-mono text-white mt-0.5">₹${puma.comparison.puma_cost_inr.toFixed(2)}/day</div>
                <div className="text-[11px] text-slate-400">
                  vs Default DQN: ${puma.comparison.cost_diff_vs_dqn_inr >= 0 ? '+₹' + puma.comparison.cost_diff_vs_dqn_inr.toFixed(2) : '-₹' + Math.abs(puma.comparison.cost_diff_vs_dqn_inr).toFixed(2)}
                </div>
              </div>
              <div className="glass-card-subtle rounded-xl p-3">
                <div className="text-[10px] uppercase tracking-wider text-slate-400">Puma PAR &amp; Benchmark Gap</div>
                <div className="text-lg font-bold font-mono text-cyan-300 mt-0.5">PAR ${puma.comparison.puma_par}</div>
                <div className="text-[11px] text-slate-400">
                  Gap vs Benchmark: ${puma.comparison.objective_gap_vs_benchmark_pct}% · ${puma.comparison.puma_discomfort_hours}h shift
                </div>
              </div>
              <div className="glass-card-subtle rounded-xl p-3">
                <div className="text-[10px] uppercase tracking-wider text-slate-400">PO Phase Scores (F1/F2/F3)</div>
                <div className="text-sm font-bold font-mono text-emerald-300 mt-1">
                  Exp: ${puma.final_score_explore} · Ext: ${puma.final_score_exploit}
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">
                  ${puma.pop_size} pumas × ${puma.max_iter} iters · Select "Puma" in Trust Gate above
                </div>
              </div>
            </div>

            <div className="h-[220px] w-full">
              <${Recharts.ResponsiveContainer} width="100%" height="100%">
                <${Recharts.LineChart} data=${puma.convergence} margin=${{ top: 10, right: 16, left: -10, bottom: 0 }}>
                  <${Recharts.CartesianGrid} strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <${Recharts.XAxis} dataKey="iteration" stroke="#94a3b8" tick=${{ fontSize: 10 }} />
                  <${Recharts.YAxis} stroke="#94a3b8" tick=${{ fontSize: 10 }} domain=${['auto', 'auto']} />
                  <${Recharts.Tooltip} content=${html`<${PumaConvergenceTooltip} />`} />
                  <${Recharts.Legend} wrapperStyle=${{ fontSize: 11 }} formatter=${(v) => html`<span className="text-slate-300">${v}</span>`} />
                  <${Recharts.Line} type="monotone" dataKey="best_objective" stroke="#a78bfa" strokeWidth={2.5} dot=${{ r: 3 }} name="Puma Best Target Objective Loss" isAnimationActive=${false} />
                </${Recharts.LineChart}>
              </${Recharts.ResponsiveContainer}>
            </div>
          `}
        </div>

        <!-- Headline Innovation: 50-Household Community Rebound Guard -->
        ${rb && html`
          <div className="glass-card rounded-2xl p-5 border border-cyan-500/30 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2 mb-1">
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-cyan-500/15 text-cyan-300 border border-cyan-400/30">
                    Headline Innovation · Stage 3
                  </span>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                    50 Heterogeneous Homes · Privacy-Preserving Aggregate Coordination
                  </span>
                </div>
                <h2 className="text-lg font-bold text-white">Community Rebound Guard (${rb.num_households} Households)</h2>
                <p className="text-xs text-slate-300 mt-0.5">${rb.privacy_model}</p>
                <p className="text-[11px] text-amber-300/90 mt-1">${rb.capacity_assumption_note}</p>
              </div>

              <form
                onSubmit=${(e) => {
                  e.preventDefault();
                  onRunRebound(penaltyInput, capInput, false);
                }}
                className="flex flex-wrap items-center gap-2 bg-slate-900/85 border border-slate-800 rounded-xl p-2 text-xs"
              >
                <label className="text-slate-400">Peak Penalty:</label>
                <input
                  type="number"
                  min="0"
                  max="100"
                  step="1"
                  value=${penaltyInput}
                  onChange=${(e) => setPenaltyInput(e.target.value)}
                  className="w-16 bg-slate-950 border border-slate-700 rounded-lg px-2 py-1 font-mono text-cyan-200"
                />
                <label className="text-slate-400">Tx Cap (kW):</label>
                <input
                  type="number"
                  min="50"
                  max="600"
                  step="1"
                  value=${capInput}
                  onChange=${(e) => setCapInput(e.target.value)}
                  className="w-20 bg-slate-950 border border-slate-700 rounded-lg px-2 py-1 font-mono text-cyan-200"
                />
                <button
                  type="submit"
                  disabled=${busy}
                  className="px-2.5 py-1 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold transition"
                >
                  Apply
                </button>
                <button
                  type="button"
                  disabled=${busy}
                  onClick=${() => onRunRebound(12, null, true)}
                  className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 transition"
                >
                  Auto Cap
                </button>
              </form>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <div className="glass-card-subtle rounded-xl p-3">
                <div className="text-[10px] uppercase tracking-wider text-slate-400">Community Peak (Selfish → Guard)</div>
                <div className="text-lg font-bold font-mono text-emerald-300 mt-0.5">
                  ${rb.cases.selfish.community_peak_kw} → ${rb.cases.rebound_guard.community_peak_kw} kW
                </div>
                <div className="text-[11px] text-slate-400">
                  ${rb.comparison.peak_reduction_vs_selfish_pct}% below selfish · ${rb.comparison.peak_reduction_vs_unoptimized_pct}% below unoptimized
                </div>
              </div>
              <div className="glass-card-subtle rounded-xl p-3">
                <div className="text-[10px] uppercase tracking-wider text-slate-400">Community PAR (Unopt / Selfish / Guard)</div>
                <div className="text-lg font-bold font-mono text-cyan-300 mt-0.5">
                  ${rb.cases.unoptimized.community_par} / ${rb.cases.selfish.community_par} / ${rb.cases.rebound_guard.community_par}
                </div>
                <div className="text-[11px] text-slate-400">Peak-to-Average Ratio across 50 homes</div>
              </div>
              <div className="glass-card-subtle rounded-xl p-3">
                <div className="text-[10px] uppercase tracking-wider text-slate-400">Extra Cost for Guard vs Selfish</div>
                <div className="text-lg font-bold font-mono text-white mt-0.5">
                  ${rb.comparison.extra_cost_vs_selfish_inr >= 0 ? '+₹' + rb.comparison.extra_cost_vs_selfish_inr.toFixed(2) : '-₹' + Math.abs(rb.comparison.extra_cost_vs_selfish_inr).toFixed(2)} / home
                </div>
                <div className="text-[11px] text-slate-400">
                  Still saves ₹${rb.comparison.savings_vs_unoptimized_inr.toFixed(2)}/home vs unoptimized
                </div>
              </div>
              <div className="glass-card-subtle rounded-xl p-3">
                <div className="text-[10px] uppercase tracking-wider text-slate-400">Per-Home Locks & Deadlines</div>
                <div className="text-lg font-bold font-mono text-emerald-300 mt-0.5">
                  ${rb.comparison.all_locks_and_deadlines_respected ? '100% Respected' : 'Violation'}
                </div>
                <div className="text-[11px] text-slate-400">
                  ${rb.cases.rebound_guard.locks_checked} locks · ${rb.cases.rebound_guard.windows_checked} windows checked (0 violations)
                </div>
              </div>
            </div>

            <div className="h-[300px] w-full">
              <${Recharts.ResponsiveContainer} width="100%" height="100%">
                <${Recharts.ComposedChart} data=${rb.chart_24h} margin=${{ top: 10, right: 20, left: -4, bottom: 0 }}>
                  <${Recharts.CartesianGrid} strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <${Recharts.XAxis} dataKey="hour_label" stroke="#94a3b8" tick=${{ fontSize: 11 }} />
                  <${Recharts.YAxis} stroke="#94a3b8" tick=${{ fontSize: 11 }} unit=" kW" />
                  <${Recharts.Tooltip} content=${html`<${ReboundTooltip} />`} />
                  <${Recharts.Legend} wrapperStyle=${{ fontSize: 11 }} formatter=${(v) => html`<span className="text-slate-300">${v}</span>`} />
                  <${Recharts.ReferenceLine}
                    y=${rb.transformer_capacity_kw}
                    stroke="#ef4444"
                    strokeDasharray="6 4"
                    strokeWidth={2}
                    label=${{ value: 'Transformer Cap (' + rb.transformer_capacity_kw + ' kW)', position: 'insideTopRight', fill: '#fca5a5', fontSize: 11 }}
                  />
                  <${Recharts.Line} type="monotone" dataKey="unoptimized_kw" stroke="#f59e0b" strokeDasharray="4 4" strokeWidth={2} dot=${false} name="a) No Optimization" isAnimationActive=${false} />
                  <${Recharts.Line} type="monotone" dataKey="selfish_kw" stroke="#f87171" strokeWidth={2.3} dot=${false} name="b) Selfish Bill-Only" isAnimationActive=${false} />
                  <${Recharts.Line} type="monotone" dataKey="rebound_guard_kw" stroke="#10b981" strokeWidth={2.8} dot=${false} name="c) Rebound Guard" isAnimationActive=${false} />
                </${Recharts.ComposedChart}>
              </${Recharts.ResponsiveContainer}>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400">
                    <th className="py-2 pr-3 font-medium">Coordination Case</th>
                    <th className="py-2 px-2 font-medium">Community Peak</th>
                    <th className="py-2 px-2 font-medium">Peak Hour</th>
                    <th className="py-2 px-2 font-medium">Community PAR</th>
                    <th className="py-2 px-2 font-medium">Hours &gt; ${rb.transformer_capacity_kw} kW Cap</th>
                    <th className="py-2 px-2 font-medium">Avg Bill / Home</th>
                    <th className="py-2 pl-2 font-medium">Lock / Window Violations</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  ${[rb.cases.unoptimized, rb.cases.selfish, rb.cases.rebound_guard].map((c) => html`
                    <tr key=${c.name} className="hover:bg-slate-900/50">
                      <td className="py-2 pr-3 font-semibold text-slate-100">${c.name}</td>
                      <td className="py-2 px-2 font-mono text-cyan-300">${c.community_peak_kw} kW</td>
                      <td className="py-2 px-2 font-mono text-slate-300">${c.peak_hour}</td>
                      <td className="py-2 px-2 font-mono text-slate-200">${c.community_par}</td>
                      <td className=${'py-2 px-2 font-mono ' + (c.hours_above_capacity > 0 ? 'text-red-300 font-semibold' : 'text-emerald-300')}>
                        ${c.hours_above_capacity} h
                      </td>
                      <td className="py-2 px-2 font-mono text-slate-100">₹${c.avg_bill_inr.toFixed(2)}</td>
                      <td className="py-2 pl-2 font-mono text-emerald-300">${c.locks_violated + c.windows_violated}</td>
                    </tr>
                  `)}
                </tbody>
              </table>
            </div>
          </div>
        `}

        <!-- Editable Appliances & Locks -->
        <div className="glass-card rounded-2xl p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-white">Appliances & Safety Locks (Editable)</h2>
              <p className="text-xs text-slate-400">
                Critical appliances are always fixed. Lock any flexible appliance to prevent the optimizer from moving it without approval.
              </p>
            </div>
          </div>

          <form onSubmit=${handleSaveAppliances} className="space-y-3">
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400">
                    <th className="py-2 pr-3 font-medium">Appliance</th>
                    <th className="py-2 px-2 font-medium">Type</th>
                    <th className="py-2 px-2 font-medium">Power (kW)</th>
                    <th className="py-2 px-2 font-medium">Duration (h)</th>
                    <th className="py-2 px-2 font-medium">Usual Start (h)</th>
                    <th className="py-2 px-2 font-medium">Allowed Window</th>
                    <th className="py-2 pl-2 font-medium text-center">Lock</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  ${draftApps.map((app, idx) => {
                    const isCritical = app.type === 'Critical';
                    return html`
                      <tr key=${app.id}>
                        <td className="py-2 pr-3 font-medium text-slate-100">${app.name}</td>
                        <td className="py-2 px-2">
                          <span className=${'text-[10px] font-mono px-2 py-0.5 rounded border ' + (
                            isCritical
                              ? 'bg-red-500/15 text-red-300 border-red-500/30'
                              : app.type === 'Shiftable'
                              ? 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30'
                              : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                          )}>
                            ${app.type}
                          </span>
                        </td>
                        <td className="py-2 px-2">
                          <input
                            type="number"
                            step="0.05"
                            min="0.05"
                            max="25"
                            value=${app.power_kw}
                            onChange=${(e) => {
                              const next = draftApps.slice();
                              next[idx] = Object.assign({}, next[idx], { power_kw: e.target.value });
                              setDraftApps(next);
                            }}
                            className="w-20 bg-slate-900 border border-slate-700 rounded px-2 py-1 font-mono text-slate-100"
                          />
                        </td>
                        <td className="py-2 px-2">
                          <input
                            type="number"
                            min="1"
                            max="24"
                            disabled=${isCritical}
                            value=${app.duration_h}
                            onChange=${(e) => {
                              const next = draftApps.slice();
                              next[idx] = Object.assign({}, next[idx], { duration_h: e.target.value });
                              setDraftApps(next);
                            }}
                            className="w-16 bg-slate-900 border border-slate-700 rounded px-2 py-1 font-mono text-slate-100 disabled:opacity-50"
                          />
                        </td>
                        <td className="py-2 px-2">
                          <input
                            type="number"
                            min="0"
                            max="23"
                            disabled=${isCritical}
                            value=${app.usual_start}
                            onChange=${(e) => {
                              const next = draftApps.slice();
                              next[idx] = Object.assign({}, next[idx], { usual_start: e.target.value });
                              setDraftApps(next);
                            }}
                            className="w-16 bg-slate-900 border border-slate-700 rounded px-2 py-1 font-mono text-slate-100 disabled:opacity-50"
                          />
                        </td>
                        <td className="py-2 px-2 font-mono text-slate-300">${fmtWindow(app)}</td>
                        <td className="py-2 pl-2 text-center">
                          <button
                            type="button"
                            disabled=${isCritical}
                            onClick=${() => {
                              const next = draftApps.slice();
                              next[idx] = Object.assign({}, next[idx], { locked: !next[idx].locked });
                              setDraftApps(next);
                            }}
                            className=${'inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border text-[11px] transition ' + (
                              app.locked
                                ? 'bg-amber-500/15 border-amber-500/35 text-amber-300'
                                : 'bg-slate-900 border-slate-700 text-slate-400 hover:text-white'
                            ) + (isCritical ? ' opacity-75 cursor-not-allowed' : '')}
                          >
                            <${app.locked ? Icons.Lock : Icons.Unlock} className="w-3 h-3" />
                            <span>${app.locked ? 'Locked' : 'Unlocked'}</span>
                          </button>
                        </td>
                      </tr>
                    `;
                  })}
                </tbody>
              </table>
            </div>

            ${appErr && html`<div className="text-xs text-red-400">${appErr}</div>`}
            <div className="flex justify-end">
              <button
                type="submit"
                disabled=${busy}
                className="px-4 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs transition"
              >
                Save Appliances & Re-optimize
              </button>
            </div>
          </form>
        </div>

        <!-- Decision History Log -->
        <div className="glass-card rounded-2xl p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-white">Decision History (Persisted to decision_history.json)</h2>
              <p className="text-xs text-slate-400">Audit trail of Accept, Reject, and Edit actions with scenario, uncertainty status, safety checks, and before/after outcomes.</p>
            </div>
            <span className="text-xs font-mono text-cyan-300">${history.length} record(s)</span>
          </div>

          ${history.length === 0 ? html`
            <div className="rounded-xl bg-slate-900/60 border border-slate-800 p-4 text-xs text-slate-400 text-center">
              No decisions logged yet. Use the Trust Gate panel above to Accept, Reject, or Edit a schedule.
            </div>
          ` : html`
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400">
                    <th className="py-2 pr-3 font-medium">Time</th>
                    <th className="py-2 px-2 font-medium">Scenario</th>
                    <th className="py-2 px-2 font-medium">Choice</th>
                    <th className="py-2 px-2 font-medium">Cost (Before → After)</th>
                    <th className="py-2 px-2 font-medium">PAR</th>
                    <th className="py-2 px-2 font-medium">Uncertainty</th>
                    <th className="py-2 pl-2 font-medium">Reason</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  ${history.map((h) => html`
                    <tr key=${h.id} className="hover:bg-slate-900/50">
                      <td className="py-2 pr-3 font-mono text-slate-400 whitespace-nowrap">${h.timestamp}</td>
                      <td className="py-2 px-2 text-slate-200 whitespace-nowrap">${h.scenario} (${h.preset})</td>
                      <td className="py-2 px-2 whitespace-nowrap">
                        <span className=${'text-[10px] font-mono px-2 py-0.5 rounded border ' + (
                          h.choice === 'Accepted'
                            ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                            : h.choice === 'Edited'
                            ? 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30'
                            : 'bg-slate-800 text-slate-300 border-slate-600'
                        )}>
                          ${h.choice} · ${h.source_model}
                        </span>
                      </td>
                      <td className="py-2 px-2 font-mono text-slate-200 whitespace-nowrap">
                        ₹${h.before.cost_inr} → ₹${h.after.cost_inr}
                      </td>
                      <td className="py-2 px-2 font-mono text-slate-300 whitespace-nowrap">
                        ${h.before.par} → ${h.after.par}
                      </td>
                      <td className="py-2 px-2 whitespace-nowrap">
                        <span className=${'text-[10px] font-mono px-1.5 py-0.5 rounded ' + (
                          h.high_uncertainty_active ? 'bg-amber-500/15 text-amber-300' : 'bg-emerald-500/10 text-emerald-300'
                        )}>
                          ${h.high_uncertainty_active ? 'HIGH UNC' : 'Nominal'}
                        </span>
                      </td>
                      <td className="py-2 pl-2 text-slate-300">${h.reason}</td>
                    </tr>
                  `)}
                </tbody>
              </table>
            </div>
          `}
        </div>
      </div>
    `;
  };
})();
