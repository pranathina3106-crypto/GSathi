/* Honest Stage 2-4 Placeholder Page for upcoming modules */
window.GridSathiPlaceholderPage = (function () {
  const html = window.htm.bind(window.React.createElement);
  const Icons = window.GridSathiIcons;

  const PAGE_SPECS = {
    scheduler: {
      title: 'Smart Scheduler & Trust Gate',
      stage: 'Stage 2 & Stage 3',
      summary: 'Exhaustive Benchmark Optimizer, MO-DQN (NumPy) appliance scheduling, Trust Gate safety approvals, Decision History JSON log, and 50-home Community Rebound Guard.',
      items: [
        '7 default appliances (Refrigerator, Medical device, Washing machine, Dishwasher, Water heater, AC, EV charger) over 0.4 kW household base',
        'Exhaustive benchmark vs NumPy MO-DQN with infeasible action masking and Pareto frontier',
        'Trust Gate enforcing critical/locked protection, deadlines, and <=2h move cap under high forecast uncertainty',
        '50-household Community Rebound Guard preventing secondary cheap-hour transformer peaks',
      ],
    },
    scada: {
      title: 'SCADA 2×2 Digital Twin',
      stage: 'Stage 4',
      summary: 'Commercial building chiller & AC 2×2 factorial experiment with SciPy two-way ANOVA and relay dwell-time / switch-limit interlocks.',
      items: [
        '2×2 factorial Design of Experiments (Chiller ON/OFF × AC ON/OFF, 5 noisy replicates)',
        'Real-time SciPy F-statistic, p-value, and critical F computation',
        'Virtual PLC relay buttons enforcing 5-minute dwell time and max switches/hour',
      ],
    },
    grid: {
      title: 'EV, Solar PV & Battery Governance',
      stage: 'Stage 4',
      summary: '10–100 EV fleet charging coordination, IEEE-519 feeder voltage drop check, illustrative frequency deviation index, and PV-BESS sizing with 40% reserve floor.',
      items: [
        'Uncoordinated, coordinated, and priority EV charging modes',
        'Feeder voltage drop ΔV% = (P·R + Q·X)/V² × 100 against 2.8% target and 5% limit',
        'PV-BESS hourly simulation with 40% SoC floor and tariff vs degradation check',
      ],
    },
    health: {
      title: 'Budget Sentinel, Anomalies & Energy Health',
      stage: 'Stage 4',
      summary: '15-day to 30-day budget projection, greedy fractional-knapsack trimmer, anomaly detection on aggregate load, and 0–100 Energy Health scorecard.',
      items: [
        'Mid-month budget projection and comfort-aware flexible appliance minute trimming',
        'Anomaly detection reporting excess kWh, cost, and injected anomaly recall',
        'Weighted 0–100 Energy Health score (Grades A+ through D)',
      ],
    },
    results: {
      title: 'Results & Validation Summary',
      stage: 'Stage 4',
      summary: 'Unified validation matrix comparing measured Stage 1–4 outputs side-by-side with Synopsis literature reference values.',
      items: [
        'Measured forecasting metrics (currently live on Load Forecast page)',
        'MO-DQN vs exhaustive benchmark gap, rebound comparison, SCADA ANOVA, EV & budget results',
        'Automated acceptance test summary',
      ],
    },
  };

  return function PlaceholderPage({ pageId, meta, onNavigate }) {
    const spec = PAGE_SPECS[pageId] || PAGE_SPECS.scheduler;

    return html`
      <div className="space-y-5">
        <div className="glass-card rounded-2xl p-6 border border-cyan-500/20">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <div>
              <span className="inline-block text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30 mb-2">
                Planned for ${spec.stage} — Not Yet Built
              </span>
              <h1 className="text-xl font-bold text-white">${spec.title}</h1>
            </div>
            <div className="text-xs font-mono text-slate-400">
              Active Scenario: <span className="text-cyan-300">${meta ? meta.scenario : '...'}</span>
            </div>
          </div>

          <p className="text-sm text-slate-300 leading-relaxed mb-5">
            ${spec.summary}
          </p>

          <div className="glass-card-subtle rounded-xl p-4 space-y-2 mb-5">
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Scope queued for ${spec.stage}
            </div>
            <ul className="space-y-2 text-xs text-slate-300">
              ${spec.items.map((it) => html`
                <li key=${it} className="flex items-start gap-2">
                  <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 mt-1.5 shrink-0" />
                  <span>${it}</span>
                </li>
              `)}
            </ul>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <button
              onClick=${() => onNavigate('overview')}
              className="px-3.5 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs transition"
            >
              Back to Operations Overview
            </button>
            <button
              onClick=${() => onNavigate('forecast')}
              className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-xs font-medium transition"
            >
              View Live Load Forecast (Stage 1)
            </button>
          </div>
        </div>
      </div>
    `;
  };
})();
