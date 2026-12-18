/* Page 5: EV Fleet Governance (10–100 EVs) & PV-Battery Simulation (40% SoC Guard) */
window.GridSathiGridPage = (function () {
  const React = window.React;
  const html = window.htm.bind(React.createElement);
  const Icons = window.GridSathiIcons;

  return function GridPage({ gridData, onUpdateGridConfig, busy }) {
    const Recharts = window.Recharts;
    const [numEvs, setNumEvs] = React.useState('35');
    const [pvKwp, setPvKwp] = React.useState('4.8');
    const [batteryKwh, setBatteryKwh] = React.useState('10.2');
    const [eff, setEff] = React.useState('0.90');
    const [sysCost, setSysCost] = React.useState('320000');
    const [batCost, setBatCost] = React.useState('120000');

    React.useEffect(() => {
      if (!gridData || !gridData.grid) return;
      const { ev_fleet: ev, pv_battery: pv } = gridData.grid;
      setNumEvs(String(ev.num_evs));
      setPvKwp(String(pv.inputs.pv_kwp));
      setBatteryKwh(String(pv.inputs.battery_kwh));
      setEff(String(pv.inputs.round_trip_eff));
      setSysCost(String(pv.inputs.system_cost_inr));
      setBatCost(String(pv.inputs.battery_cost_inr));
    }, [gridData]);

    if (!gridData || !gridData.grid) {
      return html`<div className="glass-card rounded-2xl p-8 text-center text-sm text-slate-400">Loading EV, Solar PV & Battery Governance...</div>`;
    }

    const { meta, grid } = gridData;
    const ev = grid.ev_fleet;
    const pv = grid.pv_battery;
    const deg = pv.degradation_estimate;

    function handleApply(e) {
      e.preventDefault();
      onUpdateGridConfig({
        num_evs: Number(numEvs),
        pv_kwp: Number(pvKwp),
        battery_kwh: Number(batteryKwh),
        round_trip_eff: Number(eff),
        system_cost_inr: Number(sysCost),
        battery_cost_inr: Number(batCost),
      });
    }

    return html`
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold text-white">Layer 4: EV Fleet Governance, Rooftop PV & BESS</h1>
            <p className="text-xs text-slate-400">
              10–100 EVs feeder stability check (IEEE-519 limits) + hourly PV-Battery arbitrage with hard 40% SoC reserve floor · Scenario: <span className="text-cyan-300">${meta.scenario}</span>
            </p>
          </div>
        </div>

        <!-- Config Strip -->
        <form onSubmit=${handleApply} className="glass-card rounded-2xl p-4 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-7 gap-3 items-end text-xs">
          <div>
            <label className="block text-slate-400 mb-1">EV Fleet (10–100)</label>
            <input type="number" min="10" max="100" value=${numEvs} onChange=${(e) => setNumEvs(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono text-cyan-200" />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Solar PV (kWp)</label>
            <input type="number" step="0.2" min="0" max="25" value=${pvKwp} onChange=${(e) => setPvKwp(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono text-cyan-200" />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Battery (kWh)</label>
            <input type="number" step="0.5" min="1" max="50" value=${batteryKwh} onChange=${(e) => setBatteryKwh(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono text-cyan-200" />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Round-Trip Eff</label>
            <input type="number" step="0.01" min="0.60" max="0.99" value=${eff} onChange=${(e) => setEff(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono text-cyan-200" />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">PV+BESS Cost (₹)</label>
            <input type="number" step="5000" min="10000" value=${sysCost} onChange=${(e) => setSysCost(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono text-cyan-200" />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Battery Cost (₹)</label>
            <input type="number" step="5000" min="5000" value=${batCost} onChange=${(e) => setBatCost(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono text-cyan-200" />
          </div>
          <button type="submit" disabled=${busy} className="py-2 px-4 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold transition">
            Simulate Grid
          </button>
        </form>

        <!-- EV Fleet Charging & Feeder Stability -->
        <div className="glass-card rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-white">EV Fleet Charging Governance (${ev.num_evs} EVs · ${ev.priority_ev_count} Priority)</h2>
              <p className="text-xs text-slate-400">${ev.formula_note}</p>
              <p className="text-[11px] text-amber-300/90 mt-0.5">${ev.frequency_disclaimer}</p>
            </div>
            <div className="flex gap-2 text-[11px] font-mono">
              <span className="px-2 py-1 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">Project Target: ≤ 2.8% ΔV</span>
              <span className="px-2 py-1 rounded bg-red-500/15 text-red-300 border border-red-500/30">Outer Limit: 5.0% ΔV</span>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="h-[270px] w-full">
              <${Recharts.ResponsiveContainer} width="100%" height="100%">
                <${Recharts.ComposedChart} data=${ev.chart_24h} margin=${{ top: 10, right: 16, left: -8, bottom: 0 }}>
                  <${Recharts.CartesianGrid} strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <${Recharts.XAxis} dataKey="hour_label" stroke="#94a3b8" tick=${{ fontSize: 10 }} />
                  <${Recharts.YAxis} stroke="#94a3b8" tick=${{ fontSize: 10 }} unit=" kW" />
                  <${Recharts.Tooltip} />
                  <${Recharts.Legend} wrapperStyle=${{ fontSize: 11 }} formatter=${(v) => html`<span className="text-slate-300">${v}</span>`} />
                  <${Recharts.Line} type="monotone" dataKey="uncoordinated_kw" stroke="#f87171" strokeWidth={2.2} dot=${false} name="Uncoordinated (kW)" isAnimationActive=${false} />
                  <${Recharts.Line} type="monotone" dataKey="priority_kw" stroke="#f59e0b" strokeWidth={2.2} dot=${false} name="Priority (kW)" isAnimationActive=${false} />
                  <${Recharts.Line} type="monotone" dataKey="coordinated_kw" stroke="#10b981" strokeWidth={2.5} dot=${false} name="Coordinated (kW)" isAnimationActive=${false} />
                </${Recharts.ComposedChart}>
              </${Recharts.ResponsiveContainer}>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400">
                    <th className="py-2 pr-2 font-medium">Mode</th>
                    <th className="py-2 px-2 font-medium">Peak kW</th>
                    <th className="py-2 px-2 font-medium">Max ΔV%</th>
                    <th className="py-2 px-2 font-medium">Tx Load %</th>
                    <th className="py-2 pl-2 font-medium">Illustrative Δf</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  ${[
                    { label: 'Uncoordinated', m: ev.modes.uncoordinated },
                    { label: 'Priority', m: ev.modes.priority },
                    { label: 'Coordinated', m: ev.modes.coordinated },
                  ].map((row) => html`
                    <tr key=${row.label}>
                      <td className="py-2.5 pr-2 font-semibold text-slate-100">${row.label}</td>
                      <td className="py-2.5 px-2 font-mono text-cyan-300">${row.m.peak_kw} kW (${row.m.peak_hour})</td>
                      <td className=${'py-2.5 px-2 font-mono font-semibold ' + (
                        row.m.within_target_2_8_pct ? 'text-emerald-300' : row.m.within_outer_5_0_pct ? 'text-amber-300' : 'text-red-300'
                      )}>
                        ${row.m.max_voltage_drop_pct}%
                      </td>
                      <td className="py-2.5 px-2 font-mono text-slate-200">${row.m.max_transformer_loading_pct}%</td>
                      <td className=${'py-2.5 pl-2 font-mono ' + (row.m.within_freq_target ? 'text-emerald-300' : 'text-amber-300')}>
                        ${row.m.illustrative_freq_dev_hz} Hz
                      </td>
                    </tr>
                  `)}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <!-- Solar PV & Battery Storage (40% Reserve Guard + Degradation Check) -->
        <div className="glass-card rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-white">Rooftop Solar PV (${pv.inputs.pv_kwp} kWp) & BESS (${pv.inputs.battery_kwh} kWh)</h2>
              <p className="text-xs text-slate-300 mt-0.5">${deg.rule}</p>
              <p className="text-[11px] font-mono text-amber-300 mt-1">
                Estimated Degradation: ${deg.formula} · Discharge allowed hours: ${deg.discharge_allowed_hours.length > 0 ? deg.discharge_allowed_hours.join(', ') : 'None (cheaper to import than wear battery)'}
              </p>
            </div>
            <div className=${'px-3 py-1.5 rounded-xl border text-xs font-mono font-semibold ' + (
              pv.reserve_guard_respected
                ? 'bg-emerald-500/15 border-emerald-500/35 text-emerald-300'
                : 'bg-red-500/15 border-red-500/35 text-red-300'
            )}>
              Min SoC: ${pv.min_soc_seen_pct}% (Reserve Floor: ${pv.reserve_floor_pct}%)
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs">
            <div className="glass-card-subtle rounded-xl p-3">
              <div className="text-slate-400">PV Generation</div>
              <div className="text-base font-mono font-bold text-white mt-0.5">${pv.summary.total_pv_kwh} kWh</div>
            </div>
            <div className="glass-card-subtle rounded-xl p-3">
              <div className="text-slate-400">Self-Consumption</div>
              <div className="text-base font-mono font-bold text-emerald-300 mt-0.5">${pv.summary.self_consumption_pct}%</div>
            </div>
            <div className="glass-card-subtle rounded-xl p-3">
              <div className="text-slate-400">Grid Import</div>
              <div className="text-base font-mono font-bold text-cyan-300 mt-0.5">${pv.summary.grid_import_kwh} kWh</div>
            </div>
            <div className="glass-card-subtle rounded-xl p-3">
              <div className="text-slate-400">Grid Export</div>
              <div className="text-base font-mono font-bold text-amber-300 mt-0.5">${pv.summary.grid_export_kwh} kWh</div>
            </div>
            <div className="glass-card-subtle rounded-xl p-3">
              <div className="text-slate-400">Daily Bill Saving</div>
              <div className="text-base font-mono font-bold text-emerald-300 mt-0.5">₹${pv.summary.daily_saving_inr}</div>
            </div>
            <div className="glass-card-subtle rounded-xl p-3">
              <div className="text-slate-400">Simple Payback</div>
              <div className="text-base font-mono font-bold text-white mt-0.5">${pv.summary.simple_payback_years} yrs</div>
            </div>
          </div>

          <div className="h-[270px] w-full">
            <${Recharts.ResponsiveContainer} width="100%" height="100%">
              <${Recharts.ComposedChart} data=${pv.hourly} margin=${{ top: 10, right: 16, left: -8, bottom: 0 }}>
                <${Recharts.CartesianGrid} strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                <${Recharts.XAxis} dataKey="hour_label" stroke="#94a3b8" tick=${{ fontSize: 10 }} />
                <${Recharts.YAxis} yAxisId="kw" stroke="#94a3b8" tick=${{ fontSize: 10 }} unit=" kW" />
                <${Recharts.YAxis} yAxisId="soc" orientation="right" stroke="#22d3ee" domain=${[0, 100]} tick=${{ fontSize: 10 }} unit="%" />
                <${Recharts.Tooltip} />
                <${Recharts.Legend} wrapperStyle=${{ fontSize: 11 }} formatter=${(v) => html`<span className="text-slate-300">${v}</span>`} />
                <${Recharts.ReferenceLine} yAxisId="soc" y=${40} stroke="#ef4444" strokeDasharray="5 4" label=${{ value: '40% Reserve Floor', position: 'insideBottomRight', fill: '#fca5a5', fontSize: 10 }} />
                <${Recharts.Area} yAxisId="kw" type="monotone" dataKey="pv_kw" fill="rgba(245,158,11,0.22)" stroke="#f59e0b" strokeWidth={2} name="Solar PV (kW)" isAnimationActive=${false} />
                <${Recharts.Line} yAxisId="kw" type="monotone" dataKey="load_kw" stroke="#94a3b8" strokeWidth={2} dot=${false} name="Household Load (kW)" isAnimationActive=${false} />
                <${Recharts.Line} yAxisId="soc" type="monotone" dataKey="soc_pct" stroke="#22d3ee" strokeWidth={2.5} dot=${false} name="Battery SoC (%)" isAnimationActive=${false} />
              </${Recharts.ComposedChart}>
            </${Recharts.ResponsiveContainer}>
          </div>
        </div>
      </div>
    `;
  };
})();
