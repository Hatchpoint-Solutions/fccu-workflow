/**
 * gantt.js – Interactive Gantt chart for FCCU startup phases and steps.
 * Renders a horizontal bar chart grouped by phase, color-coded by status,
 * with elapsed-time tracking so operators can spot lagging steps.
 */

// ---------------------------------------------------------------------------
// Gantt rendering
// ---------------------------------------------------------------------------

function renderGantt() {
  const container = document.getElementById('ganttChart');
  if (!container) return;
  if (!STATE.phases.length || !STATE.steps.length) {
    container.innerHTML = '<p class="text-muted small px-2">No workflow data available.</p>';
    return;
  }

  const totalSteps = STATE.steps.length;
  const now = new Date();

  let html = '<div class="gantt-wrapper">';

  // Header row with step tick marks
  html += '<div class="gantt-header-row">';
  html += '<div class="gantt-label-col gantt-header-label">Phase / Step</div>';
  html += '<div class="gantt-bar-col">';
  html += '<div class="gantt-tick-strip">';
  for (let i = 1; i <= totalSteps; i++) {
    const pct = ((i - 0.5) / totalSteps) * 100;
    if (i % 2 === 1) {
      html += `<span class="gantt-tick" style="left:${pct}%">${i}</span>`;
    }
  }
  html += '</div></div></div>';

  STATE.phases.forEach(phase => {
    const phaseSteps = STATE.steps.filter(s => s.phase_id === phase.id);
    if (!phaseSteps.length) return;

    const firstOrder = phaseSteps[0].order;
    const lastOrder = phaseSteps[phaseSteps.length - 1].order;
    const leftPct = ((firstOrder - 1) / totalSteps) * 100;
    const widthPct = (phaseSteps.length / totalSteps) * 100;

    const completedCount = phaseSteps.filter(s => s.status === 'completed').length;
    const hasBlocked = phaseSteps.some(s => s.status === 'blocked');
    const hasActive = phaseSteps.some(s => s.status === 'active');

    let phaseStatus = 'pending';
    if (completedCount === phaseSteps.length) phaseStatus = 'completed';
    else if (hasBlocked) phaseStatus = 'blocked';
    else if (hasActive || completedCount > 0) phaseStatus = 'active';

    // Phase summary row
    html += '<div class="gantt-row gantt-phase-row">';
    html += `<div class="gantt-label-col gantt-phase-label">
      <span class="gantt-phase-status-dot ${phaseStatus}"></span>
      P${phase.order}: ${phase.name}
      <span class="gantt-phase-count">${completedCount}/${phaseSteps.length}</span>
    </div>`;
    html += '<div class="gantt-bar-col">';
    html += `<div class="gantt-phase-bar ${phaseStatus}" style="left:${leftPct}%;width:${widthPct}%">`;
    html += `<div class="gantt-phase-fill" style="width:${phaseSteps.length ? (completedCount / phaseSteps.length) * 100 : 0}%"></div>`;
    html += '</div></div></div>';

    // Individual step rows
    phaseSteps.forEach(step => {
      const sLeftPct = ((step.order - 1) / totalSteps) * 100;
      const sWidthPct = (1 / totalSteps) * 100;

      let elapsed = '';
      let lagging = false;
      if (step.status === 'active' && step.started_at) {
        const mins = Math.floor((now - new Date(step.started_at)) / 60000);
        elapsed = mins < 60 ? `${mins}m` : `${Math.floor(mins / 60)}h ${mins % 60}m`;
        if (mins > 30) lagging = true;
      } else if (step.status === 'blocked' && step.started_at) {
        const mins = Math.floor((now - new Date(step.started_at)) / 60000);
        elapsed = mins < 60 ? `${mins}m` : `${Math.floor(mins / 60)}h ${mins % 60}m`;
        lagging = true;
      } else if (step.status === 'completed' && step.started_at && step.completed_at) {
        const mins = Math.floor((new Date(step.completed_at) - new Date(step.started_at)) / 60000);
        elapsed = mins < 1 ? '<1m' : (mins < 60 ? `${mins}m` : `${Math.floor(mins / 60)}h ${mins % 60}m`);
      }

      html += `<div class="gantt-row gantt-step-row" data-step-id="${step.id}" onclick="ganttSelectStep(${step.id})">`;
      html += `<div class="gantt-label-col gantt-step-label" title="${step.name}">
        <span class="gantt-step-status-icon ${step.status}"></span>
        <span class="gantt-step-name">${step.name}</span>
        ${elapsed ? `<span class="gantt-elapsed ${lagging ? 'lagging' : ''}">${elapsed}</span>` : ''}
      </div>`;
      html += '<div class="gantt-bar-col">';
      html += `<div class="gantt-step-bar ${step.status} ${lagging ? 'lagging' : ''}" style="left:${sLeftPct}%;width:${sWidthPct}%">`;
      if (step.status === 'active') {
        html += '<div class="gantt-pulse"></div>';
      }
      if (step.status === 'blocked') {
        html += '<i class="bi bi-exclamation-triangle-fill gantt-block-icon"></i>';
      }
      html += '</div></div></div>';
    });
  });

  // Summary footer
  const done = STATE.steps.filter(s => s.status === 'completed').length;
  const active = STATE.steps.filter(s => s.status === 'active').length;
  const blocked = STATE.steps.filter(s => s.status === 'blocked').length;
  const pending = STATE.steps.filter(s => s.status === 'pending').length;
  const pctDone = Math.round((done / totalSteps) * 100);

  html += '<div class="gantt-footer">';
  html += `<span class="gantt-legend"><span class="gantt-legend-dot completed"></span> Completed: ${done}</span>`;
  html += `<span class="gantt-legend"><span class="gantt-legend-dot active"></span> Active: ${active}</span>`;
  html += `<span class="gantt-legend"><span class="gantt-legend-dot blocked"></span> Blocked: ${blocked}</span>`;
  html += `<span class="gantt-legend"><span class="gantt-legend-dot pending"></span> Pending: ${pending}</span>`;
  html += `<span class="gantt-progress-text">${pctDone}% complete</span>`;
  html += '</div>';

  html += '</div>';
  container.innerHTML = html;
}

function ganttSelectStep(stepId) {
  STATE.selectedStepId = stepId;
  renderSteps();
  renderStepDetail();
  renderGantt();
}
