/**
 * margin.js – Contribution margin banner rendering, benchmark setup,
 * and FCCU upset simulation controls.
 */

// ---------------------------------------------------------------------------
// Margin banner rendering
// ---------------------------------------------------------------------------

function renderMarginBanner() {
  const margin = STATE.margin;
  if (!margin) return;

  const benchmark = margin.benchmark || 0;
  const current = margin.current || 0;
  const loss = margin.loss || 0;
  const healthPct = margin.health_pct || 0;

  const hasBenchmark = benchmark > 0;

  document.getElementById('metricBenchmark').textContent =
    hasBenchmark ? `$${benchmark.toFixed(2)}/bbl` : '$--/bbl';
  document.getElementById('metricCurrent').textContent =
    hasBenchmark ? `$${current.toFixed(2)}/bbl` : '$--/bbl';

  const lossEl = document.getElementById('metricLoss');
  if (loss > 0) {
    lossEl.textContent = `-$${loss.toFixed(2)}/bbl`;
    lossEl.className = 'margin-metric-value loss-active';
  } else {
    lossEl.textContent = '$0.00';
    lossEl.className = 'margin-metric-value';
  }

  const fill = document.getElementById('marginGaugeFill');
  const pctValue = hasBenchmark ? Math.max(0, Math.min(100, healthPct)) : 100;
  fill.style.width = pctValue + '%';

  let healthClass = 'healthy';
  let healthLabel = 'Healthy';
  if (!hasBenchmark) {
    healthClass = 'no-benchmark';
    healthLabel = 'Set Benchmark';
  } else if (healthPct < 60) {
    healthClass = 'critical';
    healthLabel = 'Critical';
  } else if (healthPct < 85) {
    healthClass = 'degraded';
    healthLabel = 'Degraded';
  }

  fill.className = 'margin-gauge-fill ' + healthClass;

  const banner = document.getElementById('marginBanner');
  banner.className = 'margin-banner ' + healthClass;

  document.getElementById('marginHealthPct').textContent =
    hasBenchmark ? healthPct.toFixed(0) + '%' : '--%';
  document.getElementById('marginHealthStatus').textContent = healthLabel;
}

// ---------------------------------------------------------------------------
// Benchmark modal
// ---------------------------------------------------------------------------

function openBenchmarkModal() {
  const currentBenchmark = STATE.margin?.benchmark || 10.50;
  document.getElementById('benchmarkInput').value = currentBenchmark;
  updateRefNetMargin(currentBenchmark);
  new bootstrap.Modal(document.getElementById('benchmarkModal')).show();
}

function setBenchmarkPreset(value) {
  document.getElementById('benchmarkInput').value = value;
  updateRefNetMargin(value);
}

function updateRefNetMargin(margin) {
  const el = document.getElementById('refNetMargin');
  if (el) el.textContent = '$' + parseFloat(margin).toFixed(2) + '/bbl';
}

async function saveBenchmark() {
  const value = parseFloat(document.getElementById('benchmarkInput').value);
  if (isNaN(value) || value <= 0) {
    alert('Enter a valid benchmark margin greater than zero.');
    return;
  }
  try {
    await api('/api/margin/benchmark', {
      method: 'POST',
      body: JSON.stringify({ benchmark_margin: value }),
    });
    bootstrap.Modal.getInstance(document.getElementById('benchmarkModal')).hide();
    await loadWorkflow();
  } catch (e) {
    alert('Error: ' + e.message);
  }
}

// ---------------------------------------------------------------------------
// Upset simulation
// ---------------------------------------------------------------------------

function openUpsetModal() {
  if (!STATE.workflow || STATE.workflow.status !== 'in_progress') {
    alert('Start the workflow first before simulating an upset.');
    return;
  }
  if (!STATE.margin?.benchmark || STATE.margin.benchmark <= 0) {
    alert('Set a benchmark margin first.');
    return;
  }
  new bootstrap.Modal(document.getElementById('upsetModal')).show();
}

async function runUpsetSimulation() {
  try {
    await api('/api/margin/simulate-upset', { method: 'POST' });
    bootstrap.Modal.getInstance(document.getElementById('upsetModal')).hide();
    await loadWorkflow();
  } catch (e) {
    alert('Error: ' + e.message);
  }
}

// ---------------------------------------------------------------------------
// Event listeners
// ---------------------------------------------------------------------------

document.addEventListener('DOMContentLoaded', () => {
  document.getElementById('btnSetBenchmark').addEventListener('click', openBenchmarkModal);
  document.getElementById('btnSimulateUpset').addEventListener('click', openUpsetModal);
  document.getElementById('btnSaveBenchmark').addEventListener('click', saveBenchmark);
  document.getElementById('btnRunSimulation').addEventListener('click', runUpsetSimulation);

  document.getElementById('benchmarkInput').addEventListener('input', (e) => {
    updateRefNetMargin(e.target.value);
  });
});
