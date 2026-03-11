/**
 * alarms.js – Alarm panel rendering and WebSocket real-time connection.
 */

// ---------------------------------------------------------------------------
// Alarm panel
// ---------------------------------------------------------------------------

function renderAlarms() {
  const panel = document.getElementById('alarmPanel');
  const countBadge = document.getElementById('alarmCount');

  const activeAlarms = STATE.alarms.filter(a => a.status !== 'resolved');
  const resolvedAlarms = STATE.alarms.filter(a => a.status === 'resolved');

  countBadge.textContent = activeAlarms.length;

  if (STATE.alarms.length === 0) {
    panel.innerHTML = '<p class="text-muted small px-2">No alarms.</p>';
    return;
  }

  let html = '';

  activeAlarms.forEach(a => {
    const stepInfo = STATE.steps.find(s => s.id === a.step_id);
    const stepLabel = stepInfo ? stepInfo.name : `Step ${a.step_id}`;
    html += buildAlarmCard(a, stepLabel, false);
  });

  if (resolvedAlarms.length > 0) {
    html += `<div class="text-muted small px-2 mt-2 mb-1 fw-semibold">Resolved (${resolvedAlarms.length})</div>`;
    resolvedAlarms.slice(0, 10).forEach(a => {
      const stepInfo = STATE.steps.find(s => s.id === a.step_id);
      const stepLabel = stepInfo ? stepInfo.name : `Step ${a.step_id}`;
      html += buildAlarmCard(a, stepLabel, true);
    });
  }

  panel.innerHTML = html;

  // Flash the alarm panel border if there are new active alarms
  if (activeAlarms.length > 0) {
    const card = panel.closest('.card');
    card.classList.remove('flash-alarm');
    void card.offsetWidth;  // reflow
    card.classList.add('flash-alarm');
  }
}

function buildAlarmCard(alarm, stepLabel, isResolved) {
  const marginTag = alarm.margin_impact > 0
    ? `<div style="font-size:.72rem" class="mt-1 fw-bold text-danger"><i class="bi bi-graph-down-arrow"></i> Margin impact: -$${alarm.margin_impact.toFixed(2)}/bbl</div>`
    : '';
  const escalationHtml = typeof getEscalationBadgeHtml === 'function'
    ? getEscalationBadgeHtml(alarm)
    : '';
  return `
    <div class="alarm-card ${alarm.severity} ${isResolved ? 'resolved' : ''}">
      <div class="d-flex justify-content-between align-items-center mb-1">
        <span class="severity-badge ${alarm.severity}">${alarm.severity}</span>
        ${!isResolved ? `<button class="btn btn-sm btn-outline-success py-0 px-2" onclick="resolveAlarm(${alarm.step_id}, ${alarm.id})" title="Resolve">
          <i class="bi bi-check-lg"></i>
        </button>` : '<span class="badge bg-secondary" style="font-size:.65rem">resolved</span>'}
      </div>
      <strong class="small">${alarm.title}</strong>
      <div class="text-muted" style="font-size:.75rem">${stepLabel}</div>
      ${alarm.affected_teams ? `<div style="font-size:.75rem"><i class="bi bi-people-fill"></i> ${alarm.affected_teams}</div>` : ''}
      ${alarm.remediation_system ? `<div style="font-size:.75rem" class="fw-semibold text-primary"><i class="bi bi-box-arrow-up-right"></i> ${alarm.remediation_system}</div>` : ''}
      ${marginTag}
      ${escalationHtml}
    </div>`;
}

// ---------------------------------------------------------------------------
// WebSocket for real-time alarm updates
// ---------------------------------------------------------------------------

function connectAlarmWs() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = new WebSocket(`${proto}://${location.host}/ws/alarms`);

  ws.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data);
      if (['alarm_raised', 'alarm_resolved', 'step_advanced', 'workflow_reset', 'margin_updated', 'upset_simulated', 'alarm_escalated', 'supervisor_action', 'escalation_config_updated'].includes(msg.type)) {
        loadWorkflow();
      }
    } catch { /* ignore */ }
  };

  ws.onclose = () => {
    setTimeout(connectAlarmWs, 3000);
  };

  ws.onerror = () => {
    ws.close();
  };
}

document.addEventListener('DOMContentLoaded', () => {
  connectAlarmWs();
});
