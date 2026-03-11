/**
 * escalation.js – Escalation timer management, supervisor approval/rejection UI,
 * and escalation configuration panel.
 */

// Active countdown intervals keyed by alarm id
const _escalationTimers = {};

// ---------------------------------------------------------------------------
// Timer logic
// ---------------------------------------------------------------------------

function startEscalationTimers() {
  stopAllEscalationTimers();

  if (!STATE.alarms) return;

  STATE.alarms.forEach(alarm => {
    if (
      alarm.status === 'resolved' ||
      alarm.escalation_status === 'approved' ||
      alarm.escalation_status === 'rejected' ||
      alarm.escalation_status === 'escalated' ||
      alarm.escalation_status === 'none' ||
      !alarm.escalation_seconds ||
      alarm.escalation_seconds <= 0
    ) return;

    const createdAt = new Date(alarm.created_at + 'Z').getTime();
    const deadline = createdAt + alarm.escalation_seconds * 1000;

    _escalationTimers[alarm.id] = setInterval(() => {
      const now = Date.now();
      const remaining = Math.max(0, deadline - now);

      updateTimerDisplay(alarm.id, remaining);

      if (remaining <= 0) {
        clearInterval(_escalationTimers[alarm.id]);
        delete _escalationTimers[alarm.id];
        autoEscalateAlarm(alarm.id);
      }
    }, 1000);

    const remaining = Math.max(0, deadline - Date.now());
    updateTimerDisplay(alarm.id, remaining);
    if (remaining <= 0) {
      clearInterval(_escalationTimers[alarm.id]);
      delete _escalationTimers[alarm.id];
      autoEscalateAlarm(alarm.id);
    }
  });
}

function stopAllEscalationTimers() {
  Object.keys(_escalationTimers).forEach(id => {
    clearInterval(_escalationTimers[id]);
    delete _escalationTimers[id];
  });
}

function updateTimerDisplay(alarmId, remainingMs) {
  const el = document.getElementById(`esc-timer-${alarmId}`);
  if (!el) return;

  const secs = Math.ceil(remainingMs / 1000);
  const min = Math.floor(secs / 60);
  const sec = secs % 60;
  const display = `${min}:${sec.toString().padStart(2, '0')}`;

  el.textContent = display;

  if (secs <= 30) {
    el.classList.add('esc-timer-urgent');
  } else if (secs <= 60) {
    el.classList.add('esc-timer-warning');
  }
}

async function autoEscalateAlarm(alarmId) {
  try {
    await api(`/api/alarm/${alarmId}/escalate`, { method: 'POST' });
    await loadWorkflow();
  } catch (e) {
    console.error('Auto-escalation failed:', e);
  }
}

// ---------------------------------------------------------------------------
// Escalation badge / status rendering helpers
// ---------------------------------------------------------------------------

function getEscalationBadgeHtml(alarm) {
  if (!alarm.escalation_seconds && alarm.escalation_status === 'none') return '';

  const st = alarm.escalation_status;

  if (st === 'approved') {
    return `<div class="esc-badge esc-approved">
      <i class="bi bi-check-circle-fill"></i> Supervisor Approved
      ${alarm.supervisor_note ? `<span class="esc-note">"${alarm.supervisor_note}"</span>` : ''}
    </div>`;
  }
  if (st === 'rejected') {
    return `<div class="esc-badge esc-rejected">
      <i class="bi bi-x-circle-fill"></i> Supervisor Rejected
      ${alarm.supervisor_note ? `<span class="esc-note">"${alarm.supervisor_note}"</span>` : ''}
    </div>`;
  }
  if (st === 'escalated') {
    return `<div class="esc-badge esc-escalated">
      <i class="bi bi-arrow-up-circle-fill"></i> Escalated to Supervisor
      <div class="esc-action-btns">
        <button class="btn btn-sm btn-outline-success esc-btn" onclick="openSupervisorModal(${alarm.id}, 'approved')">
          <i class="bi bi-check-lg"></i> Approve
        </button>
        <button class="btn btn-sm btn-outline-danger esc-btn" onclick="openSupervisorModal(${alarm.id}, 'rejected')">
          <i class="bi bi-x-lg"></i> Reject
        </button>
      </div>
    </div>`;
  }
  if (st === 'pending' && alarm.escalation_seconds > 0) {
    return `<div class="esc-badge esc-pending">
      <i class="bi bi-clock-history"></i>
      Escalates in <span class="esc-timer" id="esc-timer-${alarm.id}">--:--</span>
      <button class="btn btn-sm btn-outline-warning esc-btn-manual" onclick="manualEscalate(${alarm.id})" title="Escalate now">
        <i class="bi bi-arrow-up-circle"></i>
      </button>
    </div>`;
  }

  return '';
}

async function manualEscalate(alarmId) {
  if (!confirm('Escalate this alarm to supervisor immediately?')) return;
  await autoEscalateAlarm(alarmId);
}

// ---------------------------------------------------------------------------
// Supervisor action modal
// ---------------------------------------------------------------------------

let _supervisorModalAlarmId = null;
let _supervisorModalAction = null;

function openSupervisorModal(alarmId, action) {
  _supervisorModalAlarmId = alarmId;
  _supervisorModalAction = action;

  const alarm = STATE.alarms.find(a => a.id === alarmId);
  const step = STATE.steps.find(s => s.id === alarm?.step_id);

  document.getElementById('supModalAlarmTitle').textContent = alarm ? alarm.title : `Alarm #${alarmId}`;
  document.getElementById('supModalStepName').textContent = step ? step.name : '';
  document.getElementById('supModalSeverity').textContent = alarm ? alarm.severity : '';
  document.getElementById('supModalSeverity').className = 'severity-badge ' + (alarm ? alarm.severity : '');

  const actionLabel = action === 'approved' ? 'Approve & Resolve' : 'Reject';
  const actionClass = action === 'approved' ? 'btn-success' : 'btn-danger';
  const btnEl = document.getElementById('btnSupervisorSubmit');
  btnEl.textContent = actionLabel;
  btnEl.className = `btn ${actionClass} w-100`;

  document.getElementById('supervisorNote').value = '';

  const headerEl = document.getElementById('supModalHeader');
  headerEl.className = action === 'approved'
    ? 'modal-header bg-success text-white'
    : 'modal-header bg-danger text-white';

  document.getElementById('supModalActionIcon').className = action === 'approved'
    ? 'bi bi-shield-check me-1'
    : 'bi bi-shield-x me-1';

  document.getElementById('supModalActionLabel').textContent = action === 'approved'
    ? 'Supervisor Approval'
    : 'Supervisor Rejection';

  new bootstrap.Modal(document.getElementById('supervisorModal')).show();
}

async function submitSupervisorAction() {
  if (!_supervisorModalAlarmId) return;
  const note = document.getElementById('supervisorNote').value.trim();
  try {
    await api(`/api/alarm/${_supervisorModalAlarmId}/supervisor-action`, {
      method: 'POST',
      body: JSON.stringify({ action: _supervisorModalAction, note }),
    });
    bootstrap.Modal.getInstance(document.getElementById('supervisorModal')).hide();
    await loadWorkflow();
  } catch (e) {
    alert('Error: ' + e.message);
  }
}

// ---------------------------------------------------------------------------
// Escalation config modal
// ---------------------------------------------------------------------------

async function openEscalationConfigModal() {
  try {
    const configs = await api('/api/escalation/config');
    const container = document.getElementById('escConfigList');
    container.innerHTML = configs.map(c => `
      <div class="esc-config-row">
        <div class="esc-config-severity">
          <span class="severity-badge ${c.severity}">${c.severity}</span>
        </div>
        <div class="esc-config-fields">
          <div class="input-group input-group-sm">
            <input type="number" class="form-control" id="escSeconds_${c.severity}"
                   value="${c.escalation_seconds}" min="0" step="30" style="max-width:100px">
            <span class="input-group-text">seconds</span>
          </div>
          <div class="esc-config-minutes text-muted">
            = <span id="escMinutes_${c.severity}">${formatEscTime(c.escalation_seconds)}</span>
          </div>
        </div>
        <div class="esc-config-toggle">
          <div class="form-check form-switch">
            <input class="form-check-input" type="checkbox" id="escEnabled_${c.severity}"
                   ${c.enabled ? 'checked' : ''}>
            <label class="form-check-label small" for="escEnabled_${c.severity}">Enabled</label>
          </div>
        </div>
      </div>`).join('');

    configs.forEach(c => {
      const input = document.getElementById(`escSeconds_${c.severity}`);
      input.addEventListener('input', () => {
        const mins = document.getElementById(`escMinutes_${c.severity}`);
        mins.textContent = formatEscTime(parseInt(input.value) || 0);
      });
    });

    new bootstrap.Modal(document.getElementById('escalationConfigModal')).show();
  } catch (e) {
    alert('Error loading escalation config: ' + e.message);
  }
}

function formatEscTime(seconds) {
  if (!seconds || seconds <= 0) return 'disabled';
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  if (m === 0) return `${s}s`;
  if (s === 0) return `${m}m`;
  return `${m}m ${s}s`;
}

async function saveEscalationConfig() {
  const severities = ['critical', 'high', 'medium', 'low'];
  try {
    for (const sev of severities) {
      const secsEl = document.getElementById(`escSeconds_${sev}`);
      const enabledEl = document.getElementById(`escEnabled_${sev}`);
      if (!secsEl) continue;
      await api('/api/escalation/config', {
        method: 'PUT',
        body: JSON.stringify({
          severity: sev,
          escalation_seconds: parseInt(secsEl.value) || 0,
          enabled: enabledEl.checked,
        }),
      });
    }
    bootstrap.Modal.getInstance(document.getElementById('escalationConfigModal')).hide();
    await loadWorkflow();
  } catch (e) {
    alert('Error: ' + e.message);
  }
}

// ---------------------------------------------------------------------------
// Hook into render cycle
// ---------------------------------------------------------------------------

const _origRenderAll = window.renderAll;
if (typeof _origRenderAll === 'function') {
  window.renderAll = function () {
    _origRenderAll();
    startEscalationTimers();
  };
}

document.addEventListener('DOMContentLoaded', () => {
  document.getElementById('btnSupervisorSubmit')
    ?.addEventListener('click', submitSupervisorAction);
  document.getElementById('btnSaveEscConfig')
    ?.addEventListener('click', saveEscalationConfig);
  document.getElementById('btnEscalationConfig')
    ?.addEventListener('click', openEscalationConfigModal);
});
