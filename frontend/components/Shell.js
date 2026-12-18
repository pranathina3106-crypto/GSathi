/* App Shell: Left Sidebar (7 pages), Top Status/Scenario Bar, and Slide-Out Copilot Panel */
window.GridSathiShell = (function () {
  const React = window.React;
  const html = window.htm.bind(React.createElement);
  const Icons = window.GridSathiIcons;

  const NAV_ITEMS = [
    { id: 'overview', label: 'Operations Overview', icon: Icons.LayoutDashboard, stage: 'Stage 1', live: true },
    { id: 'forecast', label: 'Load Forecast', icon: Icons.TrendingUp, stage: 'Stage 1', live: true },
    { id: 'scheduler', label: 'Smart Scheduler', icon: Icons.CalendarClock, stage: 'Stage 2', live: true },
    { id: 'scada', label: 'SCADA Digital Twin', icon: Icons.Cpu, stage: 'Stage 4', live: true },
    { id: 'grid', label: 'EV, Solar & Battery', icon: Icons.BatteryCharging, stage: 'Stage 4', live: true },
    { id: 'health', label: 'Budget & Energy Health', icon: Icons.ShieldCheck, stage: 'Stage 4', live: true },
    { id: 'results', label: 'Results & Validation', icon: Icons.BarChart3, stage: 'Stage 4', live: true },
  ];

  const COPILOT_PROMPTS = [
    'Why was my washing machine moved?',
    'How did Puma Optimizer tune the weights?',
    'How does Community Rebound Guard help?',
    'What is my peak demand?',
    'How much can I save?',
    'Is my battery reserve enough?',
    'Why is there a warning?',
    'How accurate is the forecast?',
  ];

  function CopilotDrawer({ open, onClose, meta }) {
    const [messages, setMessages] = React.useState([
      {
        role: 'assistant',
        text: 'Hello! I am the GridSathi local rule-based Copilot. Ask a question or pick a quick prompt below to inspect live backend state.',
        meta: 'Rule-based local copilot (not a generative AI model)',
      },
    ]);
    const [input, setInput] = React.useState('');
    const [loading, setLoading] = React.useState(false);

    async function sendQuestion(qText) {
      const q = (qText || '').trim();
      if (!q || loading) return;
      setMessages((prev) => prev.concat([{ role: 'user', text: q }]));
      setInput('');
      setLoading(true);
      try {
        const res = await window.GridSathiAPI.askCopilot(q);
        setMessages((prev) =>
          prev.concat([{ role: 'assistant', text: res.answer, meta: res.disclaimer }])
        );
      } catch (err) {
        setMessages((prev) =>
          prev.concat([{ role: 'assistant', text: 'Error contacting Copilot API: ' + err.message }])
        );
      } finally {
        setLoading(false);
      }
    }

    if (!open) return null;

    return html`
      <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/55 backdrop-blur-sm">
        <div className="w-full max-w-md h-full glass-card border-l border-cyan-500/25 flex flex-col">
          <div className="p-4 border-b border-slate-800 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-lg bg-cyan-500/15 border border-cyan-400/30 flex items-center justify-center text-cyan-300">
                <${Icons.MessageSquare} className="w-4 h-4" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-slate-100">GridSathi XAI Copilot</h3>
                <p className="text-[11px] text-amber-300/90">Rule-based template engine · Not a generative model</p>
              </div>
            </div>
            <button
              onClick=${onClose}
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800/80 transition"
              title="Close Copilot"
            >
              <${Icons.X} className="w-4 h-4" />
            </button>
          </div>

          <div className="px-4 py-2.5 bg-slate-900/70 border-b border-slate-800/80 text-[11px] text-slate-400 flex flex-wrap gap-2">
            <span>Scenario: <strong className="text-cyan-300">${meta ? meta.scenario : '...'}</strong></span>
            <span>·</span>
            <span>Source: <strong className="text-slate-200">${meta ? meta.data_source_type : '...'}</strong></span>
          </div>

          <div className="flex-1 overflow-y-auto p-4 space-y-3">
            ${messages.map((m, idx) => html`
              <div key=${idx} className=${'flex flex-col ' + (m.role === 'user' ? 'items-end' : 'items-start')}>
                <div
                  className=${'max-w-[90%] rounded-xl px-3.5 py-2.5 text-xs leading-relaxed ' + (
                    m.role === 'user'
                      ? 'bg-cyan-500/20 border border-cyan-400/30 text-cyan-50'
                      : 'bg-slate-800/85 border border-slate-700/80 text-slate-200'
                  )}
                >
                  <p>${m.text}</p>
                  ${m.meta && html`<p className="mt-1.5 text-[10px] text-slate-400 border-t border-slate-700/60 pt-1">${m.meta}</p>`}
                </div>
              </div>
            `)}
          </div>

          <div className="p-3 border-t border-slate-800 space-y-2.5 bg-slate-950/60">
            <div className="flex flex-wrap gap-1.5">
              ${COPILOT_PROMPTS.map((p) => html`
                <button
                  key=${p}
                  onClick=${() => sendQuestion(p)}
                  disabled=${loading}
                  className="text-[11px] px-2.5 py-1 rounded-full bg-slate-800/90 hover:bg-cyan-500/15 border border-slate-700 hover:border-cyan-400/40 text-slate-300 hover:text-cyan-200 transition text-left"
                >
                  ${p}
                </button>
              `)}
            </div>

            <form
              onSubmit=${(e) => {
                e.preventDefault();
                sendQuestion(input);
              }}
              className="flex gap-2"
            >
              <input
                type="text"
                value=${input}
                onChange=${(e) => setInput(e.target.value)}
                placeholder="Ask about peak demand, warnings, tariff..."
                className="flex-1 bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-cyan-400"
              />
              <button
                type="submit"
                disabled=${loading || !input.trim()}
                className="px-3 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 disabled:opacity-40 text-slate-950 font-semibold text-xs flex items-center gap-1 transition"
              >
                <${Icons.Send} className="w-3.5 h-3.5" />
                Ask
              </button>
            </form>
          </div>
        </div>
      </div>
    `;
  }

  function Shell(props) {
    const {
      activePage,
      onNavigate,
      meta,
      backendOnline,
      scenarioBusy,
      onSelectScenario,
      onReset,
      copilotOpen,
      onToggleCopilot,
      children,
    } = props;

    const scenarios = (meta && meta.scenarios) || ['Normal Day', 'Heatwave', 'EV Charging Rush', 'Budget Overrun'];

    return html`
      <div className="min-h-screen flex flex-col lg:flex-row">
        <!-- Left Sidebar -->
        <aside className="w-full lg:w-64 shrink-0 bg-slate-950/85 border-b lg:border-b-0 lg:border-r border-slate-800/80 flex flex-col">
          <div className="p-4 border-b border-slate-800/80 flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-cyan-400 to-emerald-400 flex items-center justify-center text-slate-950 shadow-lg shadow-cyan-500/20">
              <${Icons.Zap} className="w-5 h-5" />
            </div>
            <div>
              <div className="font-bold text-base tracking-tight text-white">GridSathi</div>
              <div className="text-[11px] text-cyan-300/80 font-mono">AI Energy Cockpit · All Layers</div>
            </div>
          </div>

          <nav className="p-3 space-y-1 flex-1 overflow-x-auto lg:overflow-x-visible flex lg:flex-col gap-1 lg:gap-0">
            ${NAV_ITEMS.map((item) => {
              const active = activePage === item.id;
              return html`
                <button
                  key=${item.id}
                  onClick=${() => onNavigate(item.id)}
                  className=${'w-auto lg:w-full shrink-0 flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl text-xs font-medium transition ' + (
                    active
                      ? 'bg-cyan-500/15 text-cyan-200 border border-cyan-400/35 cyan-glow'
                      : 'text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 border border-transparent'
                  )}
                >
                  <span className="flex items-center gap-2.5">
                    <${item.icon} className=${'w-4 h-4 ' + (active ? 'text-cyan-300' : 'text-slate-500')} />
                    <span>${item.label}</span>
                  </span>
                  <span
                    className=${'text-[10px] px-1.5 py-0.5 rounded font-mono ' + (
                      item.live
                        ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                        : 'bg-slate-800 text-slate-400 border border-slate-700'
                    )}
                  >
                    ${item.live ? 'LIVE' : item.stage}
                  </span>
                </button>
              `;
            })}
          </nav>

          <div className="hidden lg:block p-4 border-t border-slate-800/80 text-[11px] text-slate-400 space-y-1.5">
            <div className="flex items-center justify-between">
              <span>Forecast Engine</span>
              <span className="text-cyan-300 font-mono">XGBoost + Conformal</span>
            </div>
            <div className="flex items-center justify-between">
              <span>Run Mode</span>
              <span className="text-emerald-300 font-mono">100% Local</span>
            </div>
            <p className="text-[10px] text-slate-500 leading-snug pt-1">
              All 5 layers live: Forecast, MO-DQN Scheduler, Rebound Guard, SCADA Twin, EV/PV/BESS & Health.
            </p>
          </div>
        </aside>

        <!-- Main Workspace -->
        <div className="flex-1 flex flex-col min-w-0">
          <!-- Top Bar -->
          <header className="sticky top-0 z-30 bg-[#060d1b]/90 backdrop-blur-md border-b border-slate-800/80 px-4 lg:px-6 py-3 flex flex-wrap items-center justify-between gap-3 relative overflow-hidden">
            ${scenarioBusy && html`
              <div className="absolute top-0 left-0 right-0 h-0.5 bg-slate-900 overflow-hidden">
                <div className="w-1/3 h-full bg-gradient-to-r from-cyan-400 via-emerald-400 to-violet-400 gs-loading-bar" />
              </div>
            `}
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <div className=${'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border ' + (
                backendOnline
                  ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                  : 'bg-red-500/10 border-red-500/30 text-red-300'
              )}>
                <span className=${'w-2 h-2 rounded-full ' + (backendOnline ? 'bg-emerald-400 animate-pulse' : 'bg-red-400')} />
                <span>${backendOnline ? 'Backend Online' : 'Backend Offline'}</span>
              </div>

              ${meta && html`
                <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-slate-900/90 border border-slate-700/80 text-slate-300 font-mono">
                  <span className="text-slate-500">Sim Time:</span>
                  <span className="text-cyan-200">${meta.simulated_time}</span>
                </div>
              `}

              ${meta && html`
                <div className=${'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] ' + (
                  meta.data_source_type === 'uploaded'
                    ? 'bg-amber-500/10 border-amber-500/30 text-amber-300'
                    : 'bg-cyan-500/10 border-cyan-500/25 text-cyan-200'
                )}>
                  <span>Source: ${meta.data_source_label}</span>
                </div>
              `}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="flex flex-wrap items-center gap-1 bg-slate-900/90 p-1 rounded-xl border border-slate-800">
                ${scenarios.map((sc) => {
                  const isActive = meta && meta.scenario === sc;
                  return html`
                    <button
                      key=${sc}
                      disabled=${scenarioBusy}
                      onClick=${() => onSelectScenario(sc)}
                      className=${'px-2.5 py-1 rounded-lg text-xs font-medium transition ' + (
                        isActive
                          ? 'bg-cyan-500 text-slate-950 font-semibold shadow-sm'
                          : 'text-slate-300 hover:text-white hover:bg-slate-800'
                      )}
                    >
                      ${sc}
                    </button>
                  `;
                })}
              </div>

              <button
                onClick=${() => onReset(false)}
                disabled=${scenarioBusy}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-800/90 hover:bg-slate-700 border border-slate-700 text-xs text-slate-200 transition"
                title="Reset scenario, tariff, and uncertainty threshold"
              >
                <${Icons.RotateCcw} className="w-3.5 h-3.5" />
                Reset
              </button>

              <button
                onClick=${onToggleCopilot}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-400/35 text-xs font-medium text-cyan-200 transition"
              >
                <${Icons.MessageSquare} className="w-3.5 h-3.5" />
                Copilot
              </button>
            </div>
          </header>

          <main className="flex-1 p-4 lg:p-6 max-w-[1440px] w-full mx-auto space-y-5">
            ${children}
          </main>
        </div>

        <${CopilotDrawer}
          open=${copilotOpen}
          onClose=${onToggleCopilot}
          meta=${meta}
        />
      </div>
    `;
  }

  return Shell;
})();
