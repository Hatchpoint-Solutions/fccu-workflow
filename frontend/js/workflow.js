/**
 * workflow.js – Phase bar rendering and step list rendering.
 */

// ---------------------------------------------------------------------------
// Phase bar
// ---------------------------------------------------------------------------

function renderPhaseBar() {
  const container = document.getElementById('phaseBar');
  container.innerHTML = '';

  STATE.phases.forEach((phase, idx) => {
    if (idx > 0) {
      const conn = document.createElement('div');
      conn.className = 'phase-connector' + (STATE.phases[idx - 1].status === 'completed' ? ' done' : '');
      container.appendChild(conn);
    }

    const pill = document.createElement('div');
    pill.className = 'phase-pill ' + phase.status;
    pill.innerHTML = `
      <div class="phase-icon">${phase.status === 'completed' ? '<i class="bi bi-check-lg"></i>' : phase.order}</div>
      <div class="phase-label">${phase.name}<br>
        <span class="text-muted" style="font-size:.7rem">${phase.steps_completed}/${phase.steps_total}</span>
      </div>`;
    container.appendChild(pill);
  });
}

// ---------------------------------------------------------------------------
// Steps panel
// ---------------------------------------------------------------------------

function renderSteps() {
  const panel = document.getElementById('stepsPanel');
  const titleEl = document.getElementById('currentPhaseTitle');
  panel.innerHTML = '';

  if (!STATE.steps.length) {
    panel.innerHTML = '<p class="text-muted">No steps available.</p>';
    return;
  }

  const activeStep = STATE.steps.find(s => s.status === 'active' || s.status === 'blocked');
  const activePhaseId = activeStep ? activeStep.phase_id : STATE.phases[0]?.id;
  const activePhase = STATE.phases.find(p => p.id === activePhaseId);
  titleEl.textContent = activePhase ? `Phase ${activePhase.order}: ${activePhase.name}` : 'Steps';

  STATE.steps.forEach(step => {
    const div = document.createElement('div');
    div.className = 'step-item d-flex align-items-start gap-2 ' + step.status;
    if (step.id === STATE.selectedStepId) div.classList.add('border-primary');

    const iconClass = {
      pending: 'pending',
      active: 'active',
      completed: 'completed',
      blocked: 'blocked',
      skipped: 'skipped',
    }[step.status] || 'pending';

    const iconContent = {
      pending: '',
      active: '<i class="bi bi-play-fill"></i>',
      completed: '<i class="bi bi-check"></i>',
      blocked: '<i class="bi bi-exclamation"></i>',
      skipped: '<i class="bi bi-dash"></i>',
    }[step.status] || '';

    const phaseMeta = STATE.phases.find(p => p.id === step.phase_id);
    const phaseLabel = phaseMeta ? `P${phaseMeta.order}` : '';

    div.innerHTML = `
      <span class="step-status-icon ${iconClass}">${iconContent}</span>
      <div class="flex-grow-1">
        <div class="fw-semibold" style="font-size:.88rem">${step.name}</div>
        <div class="text-muted" style="font-size:.72rem">${phaseLabel} &middot; Step ${step.order} &middot; ${step.status}</div>
      </div>`;

    div.addEventListener('click', () => {
      STATE.selectedStepId = step.id;
      renderSteps();
      renderStepDetail();
    });

    panel.appendChild(div);
  });

  // Auto-select active step if none selected
  if (!STATE.selectedStepId && activeStep) {
    STATE.selectedStepId = activeStep.id;
    renderStepDetail();
  }
}

// ---------------------------------------------------------------------------
// Step detail
// ---------------------------------------------------------------------------

function renderStepDetail() {
  const panel = document.getElementById('stepDetail');
  const step = STATE.steps.find(s => s.id === STATE.selectedStepId);

  if (!step) {
    panel.innerHTML = '<p class="text-muted">Select a step from the list to view details.</p>';
    return;
  }

  const phase = STATE.phases.find(p => p.id === step.phase_id);
  const stepAlarms = STATE.alarms.filter(a => a.step_id === step.id && a.status !== 'resolved');

  let precondHtml = '';
  if (step.preconditions && step.preconditions.length) {
    precondHtml = '<h6 class="mt-3 mb-2">Pre-conditions</h6>';
    step.preconditions.forEach(pc => {
      const refStep = STATE.steps.find(s => s.id === pc.step_id);
      const met = refStep && refStep.status === 'completed';
      const icon = met ? '<i class="bi bi-check-circle-fill text-success"></i>' : '<i class="bi bi-circle text-secondary"></i>';
      precondHtml += `<div class="precondition-item">${icon} ${pc.label || 'Condition'}</div>`;
    });
  }

  let alarmsHtml = '';
  if (stepAlarms.length) {
    alarmsHtml = '<h6 class="mt-3 mb-2 text-danger">Active Alarms on This Step</h6>';
    stepAlarms.forEach(a => {
      const escHtml = typeof getEscalationBadgeHtml === 'function' ? getEscalationBadgeHtml(a) : '';
      alarmsHtml += `
        <div class="alarm-card ${a.severity} mb-2">
          <div class="d-flex justify-content-between align-items-center mb-1">
            <span class="severity-badge ${a.severity}">${a.severity}</span>
            <button class="btn btn-sm btn-outline-success py-0 px-2" onclick="resolveAlarm(${step.id}, ${a.id})">
              <i class="bi bi-check-lg"></i> Resolve
            </button>
          </div>
          <strong>${a.title}</strong>
          <div class="small mt-1">${a.message}</div>
          ${a.affected_teams ? `<div class="small mt-1"><i class="bi bi-people-fill"></i> ${a.affected_teams}</div>` : ''}
          ${a.remediation_action ? `<div class="small mt-1 text-primary"><i class="bi bi-arrow-right-circle"></i> ${a.remediation_action}</div>` : ''}
          ${a.remediation_system ? `<div class="small mt-1 fw-semibold"><i class="bi bi-box-arrow-up-right"></i> Go to: ${a.remediation_system}</div>` : ''}
          ${a.margin_impact > 0 ? `<div class="small mt-1 fw-bold text-danger"><i class="bi bi-graph-down-arrow"></i> Margin impact: -$${a.margin_impact.toFixed(2)}/bbl</div>` : ''}
          ${escHtml}
        </div>`;
    });
  }

  const canAdvance = step.status === 'active';
  const canReport = step.status === 'active' || step.status === 'blocked';

  panel.innerHTML = `
    <div class="mb-2">
      <span class="badge bg-secondary">${phase ? `Phase ${phase.order}` : ''}</span>
      <span class="badge bg-${step.status === 'active' ? 'primary' : step.status === 'blocked' ? 'warning' : step.status === 'completed' ? 'success' : 'secondary'}">${step.status}</span>
    </div>
    <h5>${step.name}</h5>
    <p class="text-muted small">${step.description || ''}</p>
    ${precondHtml}
    ${alarmsHtml}
    <div class="mt-3 d-flex gap-2">
      ${canAdvance ? `<button class="btn btn-primary btn-sm" onclick="advanceStep(${step.id})"><i class="bi bi-arrow-right-circle"></i> Advance Step</button>` : ''}
      ${canReport ? `<button class="btn btn-warning btn-sm" onclick="openIssueModal(${step.id})"><i class="bi bi-exclamation-triangle"></i> Report Issue</button>` : ''}
    </div>`;
}

// ---------------------------------------------------------------------------
// Issue modal
// ---------------------------------------------------------------------------

async function openIssueModal(stepId) {
  STATE.selectedStepId = stepId;
  const rules = await loadRulesForStep(stepId);
  const ruleList = document.getElementById('ruleList');

  if (rules.length === 0) {
    ruleList.innerHTML = '<p class="text-muted small p-2">No known issue rules for this step.</p>';
  } else {
    ruleList.innerHTML = rules.map(r => `
      <button class="list-group-item list-group-item-action rule-item" onclick="triggerRule(${stepId}, '${r.issue_key}')">
        <div class="d-flex justify-content-between align-items-center">
          <strong class="small">${r.title}</strong>
          <span class="severity-badge ${r.severity}">${r.severity}</span>
        </div>
        <div class="text-muted small">${r.description || ''}</div>
        <div class="small text-primary mt-1"><i class="bi bi-people-fill"></i> ${r.affected_teams}</div>
      </button>`).join('');
  }

  // Clear custom form
  document.getElementById('issueTitle').value = '';
  document.getElementById('issueMessage').value = '';
  document.getElementById('issueTeams').value = '';
  document.getElementById('issueRemediation').value = '';
  document.getElementById('issueSystem').value = '';

  new bootstrap.Modal(document.getElementById('issueModal')).show();
}
