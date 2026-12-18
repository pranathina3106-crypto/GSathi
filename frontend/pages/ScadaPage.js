/* Page 4: SCADA 2x2 Digital Twin — Commercial Building Chiller & AC Factorial DoE + Relay Interlocks */
window.GridSathiScadaPage = (function () {
  const React = window.React;
  const html = window.htm.bind(React.createElement);
  const Icons = window.GridSathiIcons;

  return function ScadaPage({ scadaData, onCommandRelay, onSetSpeedup, onRefreshScada, busy }) {
    const Recharts = window.Recharts;
    const [lastCmdMsg, setLastCmdMsg] = React.useState(null);

    if (!scadaData || !scadaData.anova) {
      return html`<div className="glass-card rounded-2xl p-8 text-center text-sm text-slate-400">Loading SCADA Digital Twin...</div>`;
    }

    const { anova, relay_status: rs } = scadaData;

    async function handleRelay(relayId, targetState) {
      const res = await onCommandRelay(relayId, targetState);
      if (res && res.last_command) {
        setLastCmdMsg(res.last_command);
      }
    }

    return html`
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold text-white">Layer 2: SCADA 2×2 Digital Twin & PLC Relay Interlocks</h1>
            <p className="text-xs text-slate-400">
              ${anova.framing} · ${anova.total_observations} observations (4 cells × ${anova.replicates_per_cell} replicates) · Scenario: <span className="text-cyan-300">${anova.scenario}</span>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-1 bg-slate-900/90 p-1 rounded-xl border border-slate-800 text-xs">
              <span className="px-2 text-slate-400">Demo Speed-up:</span>
              ${[1, 10, 60].map((sp) => html`
                <button
                  key=${sp}
                  disabled=${busy}
                  onClick=${() => onSetSpeedup(sp)}
                  className=${'px-2.5 py-1 rounded-lg font-mono transition ' + (
                    Number(rs.demo_speedup) === sp
                      ? 'bg-cyan-500 text-slate-950 font-semibold'
                      : 'text-slate-300 hover:text-white hover:bg-slate-800'
                  )}
                >
                  ${sp}x ${sp === 1 ? '(300s)' : sp === 10 ? '(30s)' : '(5s)'}
                </button>
              `)}
            </div>
            <button
              onClick=${onRefreshScada}
              disabled=${busy}
              className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs text-slate-200 transition"
            >
              Refresh Timers
            </button>
          </div>
        </div>

        <!-- Virtual PLC Relays & Dwell-Time Protection -->
        <div className="glass-card rounded-2xl p-5 space-y-4 border border-cyan-500/25">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-white">Virtual PLC Relays (5-Min Dwell & Max ${rs.max_switches_per_hour} Switches/Hour)</h2>
              <p className="text-xs text-slate-400">
                Rapid toggling is rejected to protect compressor contactors. Scheduler AC shifting also passes this same relay interlock.
              </p>
            </div>
          </div>

          ${lastCmdMsg && html`
            <div className=${'rounded-xl px-4 py-2.5 text-xs border flex items-center gap-2 ' + (
              lastCmdMsg.accepted
                ? 'bg-emerald-950/30 border-emerald-500/35 text-emerald-200'
                : 'bg-red-950/40 border-red-500/45 text-red-200'
            )}>
              <${lastCmdMsg.accepted ? Icons.CheckCircle : Icons.AlertTriangle} className="w-4 h-4 shrink-0" />
              <span>${lastCmdMsg.reason}</span>
            </div>
          `}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            ${rs.relays.map((r) => {
              const isOn = r.state === 'ON';
              return html`
                <div key=${r.id} className="glass-card-subtle rounded-xl p-4 flex flex-col justify-between gap-3">
                  <div className="flex items-center justify-between">
                    <div>
                      <div className="text-sm font-semibold text-white">${r.name}</div>
                      <div className="text-[11px] text-slate-400 font-mono">
                        Switches (1h): ${r.switches_last_hour} / ${r.max_switches_per_hour} · Total: ${r.total_switches}
                      </div>
                    </div>
                    <span className=${'px-3 py-1 rounded-full text-xs font-mono font-bold border ' + (
                      isOn
                        ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35'
                        : 'bg-slate-800 text-slate-300 border-slate-600'
                    )}>
                      ${r.state}
                    </span>
                  </div>

                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-400">
                      ${r.dwell_remaining_sim_s > 0
                        ? 'Dwell active: ' + r.dwell_remaining_sim_s + 's sim (' + r.dwell_remaining_wall_s + 's real)'
                        : 'Dwell satisfied — ready for actuation'}
                    </span>
                  </div>

                  <div className="flex gap-2">
                    <button
                      disabled=${busy}
                      onClick=${() => handleRelay(r.id, 'ON')}
                      className=${'flex-1 py-2 rounded-lg text-xs font-semibold transition border ' + (
                        isOn
                          ? 'bg-emerald-500/25 border-emerald-400/50 text-emerald-200'
                          : 'bg-slate-800 hover:bg-emerald-500/20 border-slate-700 text-slate-200'
                      )}
                    >
                      Command ON
                    </button>
                    <button
                      disabled=${busy}
                      onClick=${() => handleRelay(r.id, 'OFF')}
                      className=${'flex-1 py-2 rounded-lg text-xs font-semibold transition border ' + (
                        !isOn
                          ? 'bg-amber-500/25 border-amber-400/50 text-amber-200'
                          : 'bg-slate-800 hover:bg-amber-500/20 border-slate-700 text-slate-200'
                      )}
                    >
                      Command OFF
                    </button>
                  </div>
                </div>
              `;
            })}
          </div>
        </div>

        <!-- 2x2 Factorial Matrix + Chart + ANOVA Table -->
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
          <div className="glass-card rounded-2xl p-5 space-y-4">
            <div>
              <h2 className="text-base font-semibold text-white">2×2 Factorial Cell Means & Main Effects</h2>
              <p className="text-xs text-slate-400">
                Main Effect Chiller: <strong className="text-cyan-300">+${anova.effects.chiller_main_effect_kw} kW</strong> · Main Effect AC: <strong className="text-emerald-300">+${anova.effects.ac_main_effect_kw} kW</strong> · Interaction: <strong className="text-amber-300">+${anova.effects.interaction_effect_kw} kW</strong>
              </p>
            </div>

            <div className="h-[240px] w-full">
              <${Recharts.ResponsiveContainer} width="100%" height="100%">
                <${Recharts.BarChart} data=${anova.cells} margin=${{ top: 10, right: 16, left: -8, bottom: 0 }}>
                  <${Recharts.CartesianGrid} strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <${Recharts.XAxis} dataKey="label" stroke="#94a3b8" tick=${{ fontSize: 10 }} />
                  <${Recharts.YAxis} stroke="#94a3b8" tick=${{ fontSize: 10 }} unit=" kW" />
                  <${Recharts.Tooltip} />
                  <${Recharts.Bar} dataKey="mean_kw" fill="#22d3ee" radius=${[6, 6, 0, 0]} name="Cell Mean Load (kW)" isAnimationActive=${false} />
                </${Recharts.BarChart}>
              </${Recharts.ResponsiveContainer}>
            </div>

            <div className="grid grid-cols-2 gap-2.5 text-xs">
              ${anova.cells.map((c) => html`
                <div key=${c.label} className="glass-card-subtle rounded-xl p-3">
                  <div className="font-semibold text-slate-200">${c.label}</div>
                  <div className="font-mono text-base font-bold text-cyan-300 mt-0.5">${c.mean_kw} ± ${c.std_kw} kW</div>
                  <div className="text-[10px] font-mono text-slate-400 mt-1">Reps: ${c.replicates_kw.join(', ')}</div>
                </div>
              `)}
            </div>
          </div>

          <div className="glass-card rounded-2xl p-5 space-y-4">
            <div>
              <h2 className="text-base font-semibold text-white">Two-Way ANOVA (SciPy Dynamic Computation)</h2>
              <p className="text-xs text-slate-400">${anova.method_note}</p>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400">
                    <th className="py-2 pr-2 font-medium">Source</th>
                    <th className="py-2 px-2 font-medium">SS</th>
                    <th className="py-2 px-2 font-medium">df</th>
                    <th className="py-2 px-2 font-medium">F</th>
                    <th className="py-2 px-2 font-medium">F_crit</th>
                    <th className="py-2 px-2 font-medium">p-value</th>
                    <th className="py-2 pl-2 font-medium">Var %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  ${anova.anova_table.map((row) => html`
                    <tr key=${row.source}>
                      <td className="py-2 pr-2 font-medium text-slate-100">${row.source}</td>
                      <td className="py-2 px-2 font-mono text-slate-300">${row.ss}</td>
                      <td className="py-2 px-2 font-mono text-slate-300">${row.df}</td>
                      <td className=${'py-2 px-2 font-mono ' + (row.significant ? 'text-cyan-300 font-bold' : 'text-slate-400')}>
                        ${row.f_stat !== null ? row.f_stat : '—'}
                      </td>
                      <td className="py-2 px-2 font-mono text-slate-400">${row.f_crit !== null ? row.f_crit : '—'}</td>
                      <td className=${'py-2 px-2 font-mono ' + (row.significant ? 'text-emerald-300' : 'text-slate-400')}>
                        ${row.p_display}
                      </td>
                      <td className="py-2 pl-2 font-mono text-slate-200">${row.variance_share_pct}%</td>
                    </tr>
                  `)}
                </tbody>
              </table>
            </div>

            <div className="space-y-2 pt-2 border-t border-slate-800">
              <div className="text-xs font-semibold text-slate-200">PLC Relay Command Audit Log</div>
              ${rs.history.length === 0 ? html`
                <div className="text-xs text-slate-400 bg-slate-900/60 border border-slate-800 rounded-xl p-3">
                  No relay commands executed yet. Toggle Chiller or AC above twice rapidly to verify the 5-minute dwell rejection.
                </div>
              ` : html`
                <div className="space-y-1.5 max-h-52 overflow-y-auto">
                  ${rs.history.map((ev, idx) => html`
                    <div key=${idx} className=${'rounded-lg px-3 py-2 text-[11px] border ' + (
                      ev.accepted
                        ? 'bg-emerald-950/20 border-emerald-500/25 text-emerald-200'
                        : 'bg-red-950/30 border-red-500/35 text-red-200'
                    )}>
                      <span className="font-mono text-slate-400">[${ev.timestamp}] </span>
                      <span>${ev.reason}</span>
                    </div>
                  `)}
                </div>
              `}
            </div>
          </div>
        </div>
      </div>
    `;
  };
})();
