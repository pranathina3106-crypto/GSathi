/* GridSathi Root Application */
(function () {
  const React = window.React;
  const ReactDOM = window.ReactDOM;
  const html = window.htm.bind(React.createElement);

  const API = window.GridSathiAPI;
  const Shell = window.GridSathiShell;
  const OverviewPage = window.GridSathiOverviewPage;
  const ForecastPage = window.GridSathiForecastPage;
  const SchedulerPage = window.GridSathiSchedulerPage;
  const ScadaPage = window.GridSathiScadaPage;
  const GridPage = window.GridSathiGridPage;
  const HealthPage = window.GridSathiHealthPage;
  const ResultsPage = window.GridSathiResultsPage;
  const PlaceholderPage = window.GridSathiPlaceholderPage;

  function App() {
    const [activePage, setActivePage] = React.useState('overview');
    const [backendOnline, setBackendOnline] = React.useState(true);
    const [overview, setOverview] = React.useState(null);
    const [forecast, setForecast] = React.useState(null);
    const [schedulerData, setSchedulerData] = React.useState(null);
    const [reboundData, setReboundData] = React.useState(null);
    const [scadaData, setScadaData] = React.useState(null);
    const [gridData, setGridData] = React.useState(null);
    const [healthData, setHealthData] = React.useState(null);
    const [resultsData, setResultsData] = React.useState(null);
    const [testWindowHours, setTestWindowHours] = React.useState(168);
    const [busy, setBusy] = React.useState(false);
    const [errorBanner, setErrorBanner] = React.useState('');
    const [toastMsg, setToastMsg] = React.useState('');
    const [copilotOpen, setCopilotOpen] = React.useState(false);

    function showToast(msg) {
      if (!msg) return;
      setToastMsg(msg);
      setTimeout(() => {
        setToastMsg((cur) => (cur === msg ? '' : cur));
      }, 4500);
    }

    const refreshAll = React.useCallback(async (winHours) => {
      const w = winHours || testWindowHours;
      try {
        const [ov, fc, sc, rb, sd, gr, hl, rs] = await Promise.all([
          API.getOverview(),
          API.getForecast(w),
          API.getScheduler(),
          API.getRebound(),
          API.getScada(),
          API.getGrid(),
          API.getBudgetHealth(),
          API.getResults(),
        ]);
        setOverview(ov);
        setForecast(fc);
        setSchedulerData(sc);
        setReboundData(rb);
        setScadaData(sd);
        setGridData(gr);
        setHealthData(hl);
        setResultsData(rs);
        setBackendOnline(true);
        setErrorBanner('');
      } catch (err) {
        setBackendOnline(false);
        setErrorBanner(err.message || 'Unable to reach GridSathi backend.');
      }
    }, [testWindowHours]);

    React.useEffect(() => {
      refreshAll(168);
      const timer = setInterval(async () => {
        try {
          await API.getHealth();
          setBackendOnline(true);
        } catch (_err) {
          setBackendOnline(false);
        }
      }, 15000);
      return () => clearInterval(timer);
    }, [refreshAll]);

    async function runAction(fn, successMsg) {
      setBusy(true);
      setErrorBanner('');
      try {
        await fn();
        await refreshAll(testWindowHours);
        if (successMsg) showToast(successMsg);
      } catch (err) {
        setErrorBanner(err.message);
        throw err;
      } finally {
        setBusy(false);
      }
    }

    const meta = (overview && overview.meta) || (forecast && forecast.meta) || null;

    let pageEl = null;
    if (activePage === 'overview') {
      pageEl = html`
        <${OverviewPage}
          overview=${overview}
          onNavigate=${setActivePage}
          onSaveTariff=${(tiers) => runAction(() => API.updateTariff(tiers), 'Time-of-Day tariff updated across all layers.')}
          busy=${busy}
        />
      `;
    } else if (activePage === 'forecast') {
      pageEl = html`
        <${ForecastPage}
          forecast=${forecast}
          testWindowHours=${testWindowHours}
          onChangeTestWindow=${async (hrs) => {
            setTestWindowHours(hrs);
            const fc = await API.getForecast(hrs);
            setForecast(fc);
          }}
          onUpdateThreshold=${(pct) => runAction(() => API.setUncertaintyThreshold(pct), 'Forecast uncertainty threshold updated.')}
          onUploadCsv=${(name, text) => runAction(() => API.uploadCsv(name, text), 'Uploaded CSV & retrained XGBoost forecaster.')}
          onLoadKaggleDataset=${(fname) => runAction(() => API.loadKaggleDataset(fname), 'Loaded Indian Kaggle dataset & retrained forecaster.')}
          onResetData=${() => runAction(() => API.reset(true), 'Restored default synthetic 1-year dataset.')}
          busy=${busy}
        />
      `;
    } else if (activePage === 'scheduler') {
      pageEl = html`
        <${SchedulerPage}
          schedulerData=${schedulerData}
          reboundData=${reboundData}
          onRunPreset=${(preset, seed) => runAction(() => API.runScheduler(preset, seed), 'MO-DQN & Benchmark updated for ' + preset + '.')}
          onRunPumaTune=${(preset, popSize, maxIter, seed) =>
            runAction(() => API.runPumaTune(preset, popSize, maxIter, seed), 'Puma Optimizer tuning complete.')}
          onSaveAppliances=${(appliances) => runAction(() => API.updateAppliances(appliances), 'Appliance configuration & locks saved.')}
          onSubmitDecision=${(choice, source, editedStarts, note) =>
            runAction(() => API.submitDecision(choice, source, editedStarts, note), 'Decision recorded in Trust Gate history.')}
          onRunRebound=${(penaltyW, capKw, resetCap) =>
            runAction(() => API.runRebound(penaltyW, capKw, resetCap), '50-home Rebound Guard simulation updated.')}
          busy=${busy}
        />
      `;
    } else if (activePage === 'scada') {
      pageEl = html`
        <${ScadaPage}
          scadaData=${scadaData}
          onCommandRelay=${async (id, st) => {
            setBusy(true);
            try {
              const res = await API.commandRelay(id, st);
              setScadaData(res);
              return res;
            } catch (err) {
              setErrorBanner(err.message);
              throw err;
            } finally {
              setBusy(false);
            }
          }}
          onSetSpeedup=${(sp) => runAction(() => API.setScadaSpeedup(sp))}
          onRefreshScada=${async () => setScadaData(await API.getScada())}
          busy=${busy}
        />
      `;
    } else if (activePage === 'grid') {
      pageEl = html`
        <${GridPage}
          gridData=${gridData}
          onUpdateGridConfig=${(cfg) => runAction(() => API.updateGridConfig(cfg), 'EV fleet & PV-BESS simulation updated.')}
          busy=${busy}
        />
      `;
    } else if (activePage === 'health') {
      pageEl = html`
        <${HealthPage}
          healthData=${healthData}
          onUpdateBudget=${(b) => runAction(() => API.updateBudgetConfig(b), 'Monthly budget sentinel recalculated.')}
          busy=${busy}
        />
      `;
    } else if (activePage === 'results') {
      pageEl = html`
        <${ResultsPage}
          resultsData=${resultsData}
          onExportReport=${async (fmt) => {
            setErrorBanner('');
            try {
              const fname = await API.downloadExport(fmt);
              showToast('Downloaded ' + fname);
            } catch (err) {
              setErrorBanner(err.message);
              throw err;
            }
          }}
        />
      `;
    } else {
      pageEl = html`
        <${PlaceholderPage}
          pageId=${activePage}
          meta=${meta}
          onNavigate=${setActivePage}
        />
      `;
    }

    return html`
      <${Shell}
        activePage=${activePage}
        onNavigate=${setActivePage}
        meta=${meta}
        backendOnline=${backendOnline}
        scenarioBusy=${busy}
        onSelectScenario=${(sc) => runAction(() => API.setScenario(sc), 'Switched active scenario to ' + sc + '.')}
        onReset=${(resetData) => runAction(() => API.reset(resetData), 'Reset scenario, tariff, and configuration to defaults.')}
        copilotOpen=${copilotOpen}
        onToggleCopilot=${() => setCopilotOpen((v) => !v)}
      >
        ${toastMsg && html`
          <div className="rounded-xl bg-emerald-950/55 border border-emerald-500/40 px-4 py-2.5 text-xs text-emerald-200 flex items-center justify-between">
            <span>${toastMsg}</span>
            <button onClick=${() => setToastMsg('')} className="text-emerald-300 hover:text-white underline ml-4">Close</button>
          </div>
        `}
        ${errorBanner && html`
          <div className="rounded-xl bg-red-950/50 border border-red-500/40 px-4 py-2.5 text-xs text-red-200 flex items-center justify-between">
            <span>${errorBanner}</span>
            <button onClick=${() => setErrorBanner('')} className="text-red-300 hover:text-white underline ml-4">Dismiss</button>
          </div>
        `}
        ${pageEl}
      </${Shell}>
    `;
  }

  const root = ReactDOM.createRoot(document.getElementById('root'));
  root.render(html`<${App} />`);
})();
