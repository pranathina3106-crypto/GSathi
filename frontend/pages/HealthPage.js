/* Page 6: Mid-Month Budget Sentinel, Isolation Forest Anomaly Audit & Energy Health Score */
window.GridSathiHealthPage = (function () {
  const React = window.React;
  const html = window.htm.bind(React.createElement);
  const Icons = window.GridSathiIcons;

  return function HealthPage({ healthData, onUpdateBudget, busy }) {
    const [budgetInput, setBudgetInput] = React.useState('7200');

    React.useEffect(() => {
      if (healthData && healthData.health && healthData.health.budget) {
        setBudgetInput(String(healthData.health.budget.monthly_budget_inr));
      }
    }, [healthData]);

    if (!healthData || !healthData.health) {
      return html`<div className="glass-card rounded-2xl p-8 text-center text-sm text-slate-400">Loading Budget Sentinel & Energy Health...</div>`;
    }

    const { meta, health } = healthData;
    const bud = health.budget;
    const anom = health.anomalies;
    const hs = health.health_score;

    const gradeColor = hs.grade === 'A+' || hs.grade === 'A'
      ? 'text-emerald-300 border-emerald-500/40 bg-emerald-500/15'
      : hs.grade === 'B'
      ? 'text-cyan-300 border-cyan-500/40 bg-cyan-500/15'
      : 'text-amber-300 border-amber-500/40 bg-amber-500/15';

    return html`
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold text-white">Layer 5: Budget Sentinel, Anomaly Audit & Energy Health</h1>
            <p className="text-xs text-slate-400">
              15-day spend projection + greedy fractional-knapsack trimmer + Pure-NumPy Isolation Forest · Scenario: <span className="text-cyan-300">${meta.scenario}</span>
            </p>
          </div>
        </div>

        <!-- Energy Health Score Card -->
        <div className="glass-card rounded-2xl p-5 space-y-4 border border-cyan-500/25">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1">
              <div className="text-xs uppercase tracking-wider text-slate-400 font-semibold">Energy Health Score (0–100)</div>
              <div className="text-sm text-slate-300 font-mono">${hs.formula}</div>
              <div className="text-[11px] text-slate-400">${hs.grade_scale}</div>
            </div>
            <div className=${'px-5 py-3 rounded-2xl border text-center ' + gradeColor}>
              <div className="text-3xl font-bold font-mono">${hs.total_score}</div>
              <div className="text-xs font-semibold tracking-wider">Grade ${hs.grade}</div>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            ${hs.components.map((c) => {
              const pct = Math.min(100, (c.score / c.weight) * 100);
              return html`
                <div key=${c.id} className="glass-card-subtle rounded-xl p-3.5 space-y-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-slate-100">${c.label}</span>
                    <span className="font-mono text-cyan-300 font-bold">${c.score} / ${c.weight}</span>
                  </div>
                  <div className="w-full h-2 bg-slate-900 rounded-full overflow-hidden border border-slate-800">
                    <div className="h-full bg-gradient-to-r from-cyan-500 to-emerald-400 rounded-full" style=${{ width: pct + '%' }} />
                  </div>
                  <div className="text-[11px] text-slate-400">${c.metric}</div>
                </div>
              `;
            })}
          </div>
        </div>

        <!-- Mid-Month Budget Sentinel + Knapsack Trimmer -->
        <div className="glass-card rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-white">Mid-Month Budget Sentinel (15-Day → 30-Day Projection)</h2>
              <p className="text-xs text-slate-400">
                Greedy fractional-knapsack trimmer ranks flexible appliances by ₹ saved per unit of comfort lost. Critical & locked appliances are never trimmed.
              </p>
            </div>
            <form
              onSubmit=${(e) => {
                e.preventDefault();
                onUpdateBudget(Number(budgetInput));
              }}
              className="flex items-center gap-2 bg-slate-900/85 border border-slate-700 rounded-xl px-3 py-1.5 text-xs"
            >
              <label className="text-slate-300">Monthly Budget (₹):</label>
              <input
                type="number"
                min="500"
                max="200000"
                step="100"
                value=${budgetInput}
                onChange=${(e) => setBudgetInput(e.target.value)}
                className="w-24 bg-slate-950 border border-slate-700 rounded-lg px-2 py-1 font-mono text-cyan-200"
              />
              <button type="submit" disabled=${busy} className="px-3 py-1 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold transition">
                Update
              </button>
            </form>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
            <div className="glass-card-subtle rounded-xl p-3">
              <div className="text-slate-400">First 15 Days Actual</div>
              <div className="text-lg font-mono font-bold text-white mt-0.5">₹${bud.first_15_days_spend_inr.toLocaleString()}</div>
            </div>
            <div className="glass-card-subtle rounded-xl p-3">
              <div className="text-slate-400">Projected 30-Day Spend</div>
              <div className=${'text-lg font-mono font-bold mt-0.5 ' + (bud.over_budget ? 'text-amber-300' : 'text-emerald-300')}>
                ₹${bud.projected_30_day_spend_inr.toLocaleString()}
              </div>
            </div>
            <div className="glass-card-subtle rounded-xl p-3">
              <div className="text-slate-400">Projected Overrun vs ₹${bud.monthly_budget_inr.toLocaleString()}</div>
              <div className=${'text-lg font-mono font-bold mt-0.5 ' + (bud.over_budget ? 'text-red-300' : 'text-emerald-300')}>
                ${bud.over_budget ? '+₹' + bud.overrun_inr.toLocaleString() : 'Within Budget'}
              </div>
            </div>
            <div className="glass-card-subtle rounded-xl p-3">
              <div className="text-slate-400">Post-Trim 30-Day Estimate</div>
              <div className="text-lg font-mono font-bold text-cyan-300 mt-0.5">₹${bud.post_trim_projected_30_day_inr.toLocaleString()}</div>
            </div>
          </div>

          ${bud.over_budget ? html`
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400">
                    <th className="py-2 pr-3 font-medium">Flexible Appliance</th>
                    <th className="py-2 px-2 font-medium">Type</th>
                    <th className="py-2 px-2 font-medium">Cut / Day</th>
                    <th className="py-2 px-2 font-medium">₹/min Saved</th>
                    <th className="py-2 px-2 font-medium">Efficiency Ratio</th>
                    <th className="py-2 pl-2 font-medium">15-Day Saving</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  ${bud.trim_plan.map((t) => html`
                    <tr key=${t.appliance_id}>
                      <td className="py-2 pr-3 font-semibold text-slate-100">${t.name}</td>
                      <td className="py-2 px-2 text-slate-400">${t.type}</td>
                      <td className="py-2 px-2 font-mono text-amber-300 font-semibold">${t.cut_minutes_per_day} min / ${t.original_duration_min} min</td>
                      <td className="py-2 px-2 font-mono text-slate-300">₹${t.saving_per_min_inr.toFixed(3)}</td>
                      <td className="py-2 px-2 font-mono text-cyan-300">${t.saving_per_comfort_ratio.toFixed(3)}</td>
                      <td className="py-2 pl-2 font-mono text-emerald-300 font-semibold">₹${t.fifteen_day_saving_inr.toFixed(2)}</td>
                    </tr>
                  `)}
                </tbody>
              </table>
            </div>
          ` : html`
            <div className="rounded-xl bg-emerald-950/20 border border-emerald-500/30 px-4 py-2.5 text-xs text-emerald-300 flex items-center gap-2">
              <${Icons.CheckCircle} className="w-4 h-4 shrink-0" />
              <span>Projected 30-day bill is within your ₹${bud.monthly_budget_inr.toLocaleString()} monthly budget — no runtime trimming required.</span>
            </div>
          `}
        </div>

        <!-- Isolation Forest Aggregate Anomaly Audit -->
        <div className="glass-card rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-white">Aggregate Load Anomaly Audit ("Possible Anomaly" Flagging)</h2>
              <p className="text-xs text-slate-400">${anom.engine}</p>
            </div>
            <div className="flex flex-wrap gap-2 text-xs font-mono">
              <span className="px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-700 text-cyan-300">
                Flagged: ${anom.possible_anomalies_count} (${anom.total_excess_kwh} kWh · ₹${anom.total_estimated_cost_inr})
              </span>
              ${anom.injected_total > 0 && html`
                <span className="px-2.5 py-1 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-emerald-300">
                  Injected Found: ${anom.injected_found}/${anom.injected_total} (${anom.recall_pct}% recall) · False Alarms: ${anom.false_alarms}
                </span>
              `}
            </div>
          </div>

          <div className="overflow-x-auto max-h-72 overflow-y-auto">
            <table className="w-full text-xs text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-3 font-medium">Timestamp</th>
                  <th className="py-2 px-2 font-medium">Audit Label</th>
                  <th className="py-2 px-2 font-medium">Observed</th>
                  <th className="py-2 px-2 font-medium">Expected</th>
                  <th className="py-2 px-2 font-medium">Excess kWh</th>
                  <th className="py-2 px-2 font-medium">Est. Cost (₹)</th>
                  <th className="py-2 pl-2 font-medium">Score</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                ${anom.anomalies.length === 0 ? html`
                  <tr>
                    <td colSpan="7" className="py-6 text-center text-xs text-slate-400">
                      No aggregate load anomalies exceeded the Isolation Forest threshold on the active dataset.
                    </td>
                  </tr>
                ` : anom.anomalies.map((a) => html`
                  <tr key=${a.index} className="hover:bg-slate-900/50">
                    <td className="py-2 pr-3 font-mono text-slate-300">${a.timestamp}</td>
                    <td className="py-2 px-2">
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30">
                        ${a.label}
                      </span>
                    </td>
                    <td className="py-2 px-2 font-mono text-white">${a.observed_kw} kW</td>
                    <td className="py-2 px-2 font-mono text-slate-400">${a.expected_kw} kW</td>
                    <td className="py-2 px-2 font-mono text-amber-300">+${a.excess_kwh} kWh</td>
                    <td className="py-2 px-2 font-mono text-cyan-300">₹${a.estimated_cost_inr}</td>
                    <td className="py-2 pl-2 font-mono text-slate-300">${a.anomaly_score}</td>
                  </tr>
                `)}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
  };
})();
