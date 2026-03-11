"""
FCCU Startup Workflow Engine
State-machine that governs step progression, precondition checks,
and status transitions for the FCCU startup process.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from backend.models import (
    Workflow, Step, Phase, Alarm, EscalationConfig,
    WorkflowStatus, StepStatus, AlarmSeverity, AlarmStatus, EscalationStatus,
)


class WorkflowEngine:
    """Manages the lifecycle of a single FCCU startup workflow."""

    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------------
    # Workflow lifecycle
    # ------------------------------------------------------------------

    def start_workflow(self, workflow_id: int) -> dict:
        wf = self.db.query(Workflow).filter(Workflow.id == workflow_id).first()
        if not wf:
            return {"ok": False, "error": "Workflow not found"}

        if wf.status != WorkflowStatus.NOT_STARTED:
            return {"ok": False, "error": f"Workflow already {wf.status.value}"}

        all_steps = (
            self.db.query(Step)
            .filter(Step.workflow_id == workflow_id)
            .order_by(Step.order)
            .all()
        )
        if not all_steps:
            return {"ok": False, "error": "No steps defined for workflow"}

        now = datetime.now(timezone.utc)
        wf.status = WorkflowStatus.IN_PROGRESS
        wf.started_at = now

        activated = []
        for step in all_steps:
            pre_ok, _ = self._check_preconditions(step)
            if pre_ok:
                step.status = StepStatus.ACTIVE
                step.started_at = now
                activated.append(step)

        first = activated[0] if activated else all_steps[0]
        wf.current_step_id = first.id
        wf.current_phase = first.phase_id

        self.db.commit()
        return {"ok": True, "workflow_id": wf.id, "current_step_id": first.id,
                "activated_count": len(activated)}

    # ------------------------------------------------------------------
    # Step advancement
    # ------------------------------------------------------------------

    def advance_step(self, workflow_id: int, step_id: int) -> dict:
        wf = self.db.query(Workflow).filter(Workflow.id == workflow_id).first()
        if not wf or wf.status != WorkflowStatus.IN_PROGRESS:
            return {"ok": False, "error": "Workflow not active"}

        current = self.db.query(Step).filter(Step.id == step_id).first()
        if not current or current.workflow_id != workflow_id:
            return {"ok": False, "error": "Step not found in this workflow"}

        if current.status == StepStatus.BLOCKED:
            return {"ok": False, "error": "Step is blocked by an active alarm. Resolve the issue first."}

        if current.status != StepStatus.ACTIVE:
            return {"ok": False, "error": f"Step is not active (status: {current.status.value})"}

        pre_ok, pre_msg = self._check_preconditions(current)
        if not pre_ok:
            return {"ok": False, "error": f"Precondition not met: {pre_msg}"}

        active_alarms = (
            self.db.query(Alarm)
            .filter(Alarm.step_id == step_id, Alarm.status == AlarmStatus.ACTIVE)
            .count()
        )
        if active_alarms > 0:
            return {"ok": False, "error": "There are unresolved alarms on this step."}

        now = datetime.now(timezone.utc)
        current.status = StepStatus.COMPLETED
        current.completed_at = now
        self.db.flush()

        pending_steps = (
            self.db.query(Step)
            .filter(Step.workflow_id == workflow_id, Step.status == StepStatus.PENDING)
            .order_by(Step.order)
            .all()
        )
        newly_activated = []
        for step in pending_steps:
            pre_ok, _ = self._check_preconditions(step)
            if pre_ok:
                step.status = StepStatus.ACTIVE
                step.started_at = now
                newly_activated.append(step)

        if newly_activated:
            self.db.flush()

        remaining = (
            self.db.query(Step)
            .filter(
                Step.workflow_id == workflow_id,
                Step.status.in_([StepStatus.PENDING, StepStatus.ACTIVE, StepStatus.BLOCKED]),
            )
            .count()
        )

        if remaining == 0:
            wf.status = WorkflowStatus.COMPLETED
            wf.completed_at = now
            wf.current_step_id = None
            self.db.commit()
            return {
                "ok": True,
                "completed_step_id": current.id,
                "next_step_id": None,
                "activated_count": 0,
                "workflow_completed": True,
            }

        first_active = (
            self.db.query(Step)
            .filter(
                Step.workflow_id == workflow_id,
                Step.status.in_([StepStatus.ACTIVE, StepStatus.BLOCKED]),
            )
            .order_by(Step.order)
            .first()
        )
        if first_active:
            wf.current_step_id = first_active.id
            wf.current_phase = first_active.phase_id

        self.db.commit()
        return {
            "ok": True,
            "completed_step_id": current.id,
            "next_step_id": first_active.id if first_active else None,
            "activated_count": len(newly_activated),
            "phase_id": first_active.phase_id if first_active else None,
        }

    # ------------------------------------------------------------------
    # Issue reporting
    # ------------------------------------------------------------------

    def report_issue(
        self,
        workflow_id: int,
        step_id: int,
        title: str,
        message: str,
        severity: AlarmSeverity,
        affected_teams: str = "",
        remediation_action: str = "",
        remediation_system: str = "",
    ) -> dict:
        step = self.db.query(Step).filter(
            Step.id == step_id, Step.workflow_id == workflow_id
        ).first()
        if not step:
            return {"ok": False, "error": "Step not found"}

        step.status = StepStatus.BLOCKED

        esc_config = self.db.query(EscalationConfig).filter(
            EscalationConfig.severity == severity,
            EscalationConfig.enabled == True,  # noqa: E712
        ).first()

        esc_seconds = esc_config.escalation_seconds if esc_config else None
        esc_status = EscalationStatus.PENDING if esc_seconds else EscalationStatus.NONE

        alarm = Alarm(
            workflow_id=workflow_id,
            step_id=step_id,
            severity=severity,
            title=title,
            message=message,
            affected_teams=affected_teams,
            remediation_action=remediation_action,
            remediation_system=remediation_system,
            escalation_seconds=esc_seconds,
            escalation_status=esc_status,
        )
        self.db.add(alarm)
        self.db.commit()
        self.db.refresh(alarm)

        return {
            "ok": True,
            "alarm_id": alarm.id,
            "step_blocked": True,
            "severity": severity.value,
            "escalation_seconds": esc_seconds,
        }

    def resolve_issue(self, workflow_id: int, step_id: int, alarm_id: Optional[int] = None) -> dict:
        query = self.db.query(Alarm).filter(
            Alarm.workflow_id == workflow_id,
            Alarm.step_id == step_id,
            Alarm.status.in_([AlarmStatus.ACTIVE, AlarmStatus.ACKNOWLEDGED]),
        )
        if alarm_id:
            query = query.filter(Alarm.id == alarm_id)

        alarms = query.all()
        if not alarms:
            return {"ok": False, "error": "No active alarms found"}

        now = datetime.now(timezone.utc)
        for a in alarms:
            a.status = AlarmStatus.RESOLVED
            a.resolved_at = now

        self.db.flush()

        remaining = (
            self.db.query(Alarm)
            .filter(
                Alarm.step_id == step_id,
                Alarm.status.in_([AlarmStatus.ACTIVE, AlarmStatus.ACKNOWLEDGED]),
            )
            .count()
        )

        step = self.db.query(Step).filter(Step.id == step_id).first()
        if step and remaining == 0 and step.status == StepStatus.BLOCKED:
            step.status = StepStatus.ACTIVE

        self.db.commit()
        return {"ok": True, "resolved_count": len(alarms), "step_unblocked": remaining == 0}

    # ------------------------------------------------------------------
    # Workflow state
    # ------------------------------------------------------------------

    def get_workflow_state(self, workflow_id: int) -> Optional[dict]:
        wf = self.db.query(Workflow).filter(Workflow.id == workflow_id).first()
        if not wf:
            return None

        phases = self.db.query(Phase).order_by(Phase.order).all()
        steps = (
            self.db.query(Step)
            .filter(Step.workflow_id == workflow_id)
            .order_by(Step.order)
            .all()
        )
        alarms = (
            self.db.query(Alarm)
            .filter(Alarm.workflow_id == workflow_id)
            .order_by(Alarm.created_at.desc())
            .all()
        )

        return {
            "workflow": _workflow_dict(wf),
            "phases": [_phase_dict(p, steps) for p in phases],
            "steps": [_step_dict(s) for s in steps],
            "alarms": [_alarm_dict(a) for a in alarms],
            "margin": self._get_margin_data(wf, alarms),
        }

    def _get_margin_data(self, wf: Workflow, alarms: list[Alarm]) -> dict:
        benchmark = wf.benchmark_margin or 0
        active_impacts = [
            a for a in alarms
            if a.status in (AlarmStatus.ACTIVE, AlarmStatus.ACKNOWLEDGED)
            and a.margin_impact > 0
        ]
        total_impact = sum(a.margin_impact for a in active_impacts)
        current = max(0, benchmark - total_impact)
        health_pct = (current / benchmark * 100) if benchmark > 0 else 100

        return {
            "benchmark": benchmark,
            "current": round(current, 2),
            "loss": round(total_impact, 2),
            "health_pct": round(health_pct, 1),
            "impacts": [
                {"alarm_id": a.id, "title": a.title, "impact": a.margin_impact}
                for a in active_impacts
            ],
        }

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _check_preconditions(self, step: Step) -> tuple[bool, str]:
        if not step.preconditions:
            return True, ""
        try:
            conditions = json.loads(step.preconditions)
        except json.JSONDecodeError:
            return True, ""

        for cond in conditions:
            cond_type = cond.get("type")
            if cond_type == "step_completed":
                ref_id = cond.get("step_id")
                ref = self.db.query(Step).filter(Step.id == ref_id).first()
                if not ref or ref.status != StepStatus.COMPLETED:
                    return False, cond.get("label", f"Step {ref_id} must be completed first")
        return True, ""


# ---------------------------------------------------------------------------
# Serialisation helpers
# ---------------------------------------------------------------------------

def _workflow_dict(wf: Workflow) -> dict:
    return {
        "id": wf.id,
        "name": wf.name,
        "status": wf.status.value,
        "current_phase": wf.current_phase,
        "current_step_id": wf.current_step_id,
        "benchmark_margin": wf.benchmark_margin,
        "started_at": wf.started_at.isoformat() if wf.started_at else None,
        "completed_at": wf.completed_at.isoformat() if wf.completed_at else None,
    }


def _phase_dict(phase: Phase, steps: list[Step]) -> dict:
    phase_steps = [s for s in steps if s.phase_id == phase.id]
    total = len(phase_steps)
    completed = sum(1 for s in phase_steps if s.status == StepStatus.COMPLETED)
    has_active = any(s.status in (StepStatus.ACTIVE, StepStatus.BLOCKED) for s in phase_steps)

    if completed == total and total > 0:
        status = "completed"
    elif has_active or completed > 0:
        status = "active"
    else:
        status = "pending"

    return {
        "id": phase.id,
        "order": phase.order,
        "name": phase.name,
        "description": phase.description,
        "status": status,
        "steps_total": total,
        "steps_completed": completed,
    }


def _step_dict(s: Step) -> dict:
    preconditions = []
    if s.preconditions:
        try:
            preconditions = json.loads(s.preconditions)
        except json.JSONDecodeError:
            pass

    return {
        "id": s.id,
        "phase_id": s.phase_id,
        "order": s.order,
        "name": s.name,
        "description": s.description,
        "status": s.status.value,
        "preconditions": preconditions,
        "started_at": s.started_at.isoformat() if s.started_at else None,
        "completed_at": s.completed_at.isoformat() if s.completed_at else None,
    }


def _alarm_dict(a: Alarm) -> dict:
    return {
        "id": a.id,
        "step_id": a.step_id,
        "severity": a.severity.value,
        "status": a.status.value,
        "title": a.title,
        "message": a.message,
        "affected_teams": a.affected_teams,
        "remediation_action": a.remediation_action,
        "remediation_system": a.remediation_system,
        "margin_impact": a.margin_impact or 0.0,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
        "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
        "escalation_status": a.escalation_status.value if a.escalation_status else "none",
        "escalation_seconds": a.escalation_seconds,
        "escalated_at": a.escalated_at.isoformat() if a.escalated_at else None,
        "supervisor_note": a.supervisor_note,
        "supervisor_action_at": a.supervisor_action_at.isoformat() if a.supervisor_action_at else None,
    }
