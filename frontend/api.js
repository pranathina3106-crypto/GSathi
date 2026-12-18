/* GridSathi Backend REST Client */
window.GridSathiAPI = (function () {
  function getApiBase() {
    const cfg = window.GRIDSATHI_CONFIG || {};
    const raw = (cfg.API_BASE_URL || '').trim();
    return raw.replace(/\/+$/, '');
  }

  function apiUrl(path) {
    const base = getApiBase();
    if (!base) return path;
    return base + (path.startsWith('/') ? path : '/' + path);
  }

  async function request(path, options) {
    const res = await fetch(apiUrl(path), Object.assign({
      headers: { 'Content-Type': 'application/json' },
    }, options || {}));

    const contentType = res.headers.get('content-type') || '';
    const payload = contentType.includes('application/json')
      ? await res.json()
      : await res.text();

    if (!res.ok) {
      const msg = (payload && payload.detail) ? payload.detail : ('Request failed (' + res.status + ')');
      throw new Error(msg);
    }
    return payload;
  }

  return {
    getApiBase,
    getSampleCsvUrl: () => apiUrl('/api/data/sample-csv'),
    getHealth: () => request('/api/health'),
    getState: () => request('/api/state'),
    getOverview: () => request('/api/overview'),
    getForecast: (windowHours = 168) => request('/api/forecast?test_window_hours=' + encodeURIComponent(windowHours)),
    setScenario: (scenario) => request('/api/scenario', {
      method: 'POST',
      body: JSON.stringify({ scenario }),
    }),
    setUncertaintyThreshold: (pct) => request('/api/forecast/config', {
      method: 'POST',
      body: JSON.stringify({ uncertainty_pct_threshold: Number(pct) }),
    }),
    updateTariff: (tiers) => request('/api/tariff', {
      method: 'POST',
      body: JSON.stringify({ tiers }),
    }),
    uploadCsv: (filename, csvText) => request('/api/data/upload', {
      method: 'POST',
      body: JSON.stringify({ filename, csv_text: csvText }),
    }),
    getDatasets: () => request('/api/data/datasets'),
    loadKaggleDataset: (filename = null) => request('/api/data/load-kaggle', {
      method: 'POST',
      body: JSON.stringify({ filename: filename || null }),
    }),
    reset: (resetData = false) => request('/api/reset', {
      method: 'POST',
      body: JSON.stringify({ reset_data: Boolean(resetData) }),
    }),
    askCopilot: (question) => request('/api/copilot/ask', {
      method: 'POST',
      body: JSON.stringify({ question }),
    }),
    getScheduler: () => request('/api/scheduler'),
    runScheduler: (preset, dqnSeed) => request('/api/scheduler/run', {
      method: 'POST',
      body: JSON.stringify({
        preset: preset || null,
        dqn_seed: dqnSeed !== undefined && dqnSeed !== null ? Number(dqnSeed) : null,
      }),
    }),
    runPumaTune: (preset, popSize = 5, maxIter = 7, seed = null) => request('/api/scheduler/puma-tune', {
      method: 'POST',
      body: JSON.stringify({
        preset: preset || null,
        pop_size: Number(popSize),
        max_iter: Number(maxIter),
        seed: seed !== undefined && seed !== null ? Number(seed) : null,
      }),
    }),
    updateAppliances: (appliances) => request('/api/scheduler/appliances', {
      method: 'POST',
      body: JSON.stringify({ appliances }),
    }),
    submitDecision: (choice, source = 'dqn', editedStarts = null, note = '') => request('/api/scheduler/decision', {
      method: 'POST',
      body: JSON.stringify({
        choice,
        source,
        edited_starts: editedStarts,
        note: note || '',
      }),
    }),
    getHistory: () => request('/api/history'),
    getRebound: () => request('/api/rebound'),
    runRebound: (peakPenaltyWeight, transformerCapacityKw, resetCapacityDefault = false) => request('/api/rebound/run', {
      method: 'POST',
      body: JSON.stringify({
        peak_penalty_weight: peakPenaltyWeight !== undefined && peakPenaltyWeight !== null ? Number(peakPenaltyWeight) : null,
        transformer_capacity_kw: transformerCapacityKw !== undefined && transformerCapacityKw !== null ? Number(transformerCapacityKw) : null,
        reset_capacity_default: Boolean(resetCapacityDefault),
      }),
    }),
    getScada: () => request('/api/scada'),
    commandRelay: (relayId, targetState) => request('/api/scada/relay', {
      method: 'POST',
      body: JSON.stringify({ relay_id: relayId, target_state: targetState }),
    }),
    setScadaSpeedup: (speedup) => request('/api/scada/speedup', {
      method: 'POST',
      body: JSON.stringify({ speedup: Number(speedup) }),
    }),
    getGrid: () => request('/api/grid'),
    updateGridConfig: (cfg) => request('/api/grid/config', {
      method: 'POST',
      body: JSON.stringify(cfg),
    }),
    getBudgetHealth: () => request('/api/budget-health'),
    updateBudgetConfig: (monthlyBudgetInr) => request('/api/budget-health/config', {
      method: 'POST',
      body: JSON.stringify({ monthly_budget_inr: Number(monthlyBudgetInr) }),
    }),
    getResults: () => request('/api/results'),
    downloadExport: async (fmt) => {
      const res = await fetch(apiUrl('/api/results/export?fmt=' + encodeURIComponent(fmt)));
      if (!res.ok) {
        let msg = 'Export failed (' + res.status + ')';
        try {
          const errJson = await res.json();
          if (errJson && errJson.detail) msg = errJson.detail;
        } catch (_e) {}
        throw new Error(msg);
      }
      const blob = await res.blob();
      const disp = res.headers.get('content-disposition') || '';
      const match = disp.match(/filename="([^"]+)"/);
      const filename = match ? match[1] : ('gridsathi_validation_report.' + fmt);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      return filename;
    },
  };
})();
