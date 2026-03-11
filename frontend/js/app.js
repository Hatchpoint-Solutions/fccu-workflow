/**
 * app.js – Core state management and API helpers for the FCCU dashboard.
 */

const API = '';

let STATE = {
  workflow: null,
  phases: [],
  steps: [],
  alarms: [],
  margin: null,
  selectedStepId: null,
};

// ---------------------------------------------------------------------------
// API helpers
// ---------------------------------------------------------------------------

async function api(path, opts = {}) {
  const res = await fetch(API + path, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || err.error || 'Request failed');
  }
  return res.json();
}

async function loadWorkflow() {
  try {
    const data = await api('/api/workflow');
    STATE.workflow = data.workflow;
    STATE.phases  = data.phases;
    STATE.steps   = data.steps;
    STATE.alarms  = data.alarms;
    STATE.margin  = data.margin || null;
    renderAll();
  } catch (e) {
    console.error('Failed to load workflow:', e);
  }
}

async function startWorkflow() {
  try {
    await api('/api/workflow/start', { method: 'POST' });
    await loadWorkflow();
  } catch (e) {
    alert('Error: ' + e.message);
  }
}

async function advanceStep(stepId) {
  try {
    await api(`/api/workflow/step/${stepId}/advance`, { method: 'POST' });
    await loadWorkflow();
  } catch (e) {
    alert('Cannot advance: ' + e.message);
  }
}

async function reportCustomIssue(stepId) {
  const body = {
    title: document.getElementById('issueTitle').value,
    message: document.getElementById('issueMessage').value,
    severity: document.getElementById('issueSeverity').value,
    affected_teams: document.getElementById('issueTeams').value,
    remediation_action: document.getElementById('issueRemediation').value,
    remediation_system: document.getElementById('issueSystem').value,
  };
  try {
    await api(`/api/workflow/step/${stepId}/report-issue`, {
      method: 'POST',
      body: JSON.stringify(body),
    });
    bootstrap.Modal.getInstance(document.getElementById('issueModal')).hide();
    await loadWorkflow();
  } catch (e) {
    alert('Error: ' + e.message);
  }
}

async function triggerRule(stepId, issueKey) {
  try {
    await api(`/api/workflow/step/${stepId}/trigger-rule`, {
      method: 'POST',
      body: JSON.stringify({ issue_key: issueKey }),
    });
    bootstrap.Modal.getInstance(document.getElementById('issueModal')).hide();
    await loadWorkflow();
  } catch (e) {
    alert('Error: ' + e.message);
  }
}

async function resolveAlarm(stepId, alarmId) {
  try {
    await api(`/api/workflow/step/${stepId}/resolve`, {
      method: 'POST',
      body: JSON.stringify({ alarm_id: alarmId }),
    });
    await loadWorkflow();
  } catch (e) {
    alert('Error: ' + e.message);
  }
}

async function resetWorkflow() {
  if (!confirm('Reset the entire workflow to initial state?')) return;
  try {
    await api('/api/workflow/reset', { method: 'POST' });
    STATE.selectedStepId = null;
    await loadWorkflow();
  } catch (e) {
    alert('Error: ' + e.message);
  }
}

async function loadRulesForStep(stepId) {
  try {
    return await api(`/api/rules?step_id=${stepId}`);
  } catch {
    return [];
  }
}

// ---------------------------------------------------------------------------
// Master render
// ---------------------------------------------------------------------------

function renderAll() {
  renderMarginBanner();
  renderGantt();
  renderPhaseBar();
  renderSteps();
  renderStepDetail();
  renderAlarms();
  renderWorkflowBadge();
}

function renderWorkflowBadge() {
  const badge = document.getElementById('workflowBadge');
  const btn = document.getElementById('btnStart');
  if (!STATE.workflow) return;

  const s = STATE.workflow.status;
  badge.textContent = s.replace('_', ' ').replace(/\b\w/g, c => c.toUpperCase());
  badge.className = 'badge ' + ({
    not_started: 'bg-secondary',
    in_progress: 'bg-primary',
    completed: 'bg-success',
    aborted: 'bg-danger',
  }[s] || 'bg-secondary');

  if (s === 'not_started') {
    btn.classList.remove('d-none');
  } else {
    btn.classList.add('d-none');
  }
}

// ---------------------------------------------------------------------------
// Boot
// ---------------------------------------------------------------------------

document.addEventListener('DOMContentLoaded', () => {
  loadWorkflow();
  document.getElementById('btnStart').addEventListener('click', startWorkflow);
  document.getElementById('btnReset').addEventListener('click', resetWorkflow);
  document.getElementById('btnSubmitCustomIssue').addEventListener('click', () => {
    if (STATE.selectedStepId) reportCustomIssue(STATE.selectedStepId);
  });
});
