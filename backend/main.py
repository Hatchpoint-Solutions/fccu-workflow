"""
FCCU Startup Workflow – FastAPI application
Serves the REST API, WebSocket alarm stream, and static frontend files.
"""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import get_db, init_db
from backend.models import (
    Alarm, AlarmSeverity, AlarmStatus, EscalationConfig, EscalationStatus,
    Step, StepStatus, Workflow, WorkflowStatus,
)
from backend.workflow_engine import WorkflowEngine
from backend.rule_engine import RuleEngine
from backend.seed_data import seed

# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed()
    yield

app = FastAPI(title="FCCU Startup Workflow", lifespan=lifespan)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

# ---------------------------------------------------------------------------
# WebSocket connection manager
# ---------------------------------------------------------------------------

class ConnectionManager:
    def __init__(self):
        self.active: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket):
        self.active.remove(ws)

    async def broadcast(self, message: dict):
        data = json.dumps(message)
        for ws in list(self.active):
            try:
                await ws.send_text(data)
            except Exception:
                self.active.remove(ws)

ws_manager = ConnectionManager()

# ---------------------------------------------------------------------------
# Request / response schemas
# ---------------------------------------------------------------------------

class ReportIssueRequest(BaseModel):
    title: str
    message: str
    severity: str = "high"
    affected_teams: str = ""
    remediation_action: str = ""
    remediation_system: str = ""

class TriggerRuleRequest(BaseModel):
    issue_key: str

class ResolveRequest(BaseModel):
    alarm_id: Optional[int] = None

class BenchmarkRequest(BaseModel):
    benchmark_margin: float

class EscalationConfigUpdate(BaseModel):
    severity: str
    escalation_seconds: int
    enabled: bool = True

class SupervisorActionRequest(BaseModel):
    action: str          # "approved" or "rejected"
    note: str = ""

# ---------------------------------------------------------------------------
# REST API – Workflow
# ---------------------------------------------------------------------------

@app.get("/api/workflow")
def get_workflow(db: Session = Depends(get_db)):
    wf = db.query(Workflow).first()
    if not wf:
        raise HTTPException(404, "No workflow found")
    engine = WorkflowEngine(db)
    state = engine.get_workflow_state(wf.id)
    return state

@app.post("/api/workflow/start")
def start_workflow(db: Session = Depends(get_db)):
    wf = db.query(Workflow).first()
    if not wf:
        raise HTTPException(404, "No workflow found")
    engine = WorkflowEngine(db)
    result = engine.start_workflow(wf.id)
    if not result["ok"]:
        raise HTTPException(400, result["error"])
    return result

@app.post("/api/workflow/step/{step_id}/advance")
async def advance_step(step_id: int, db: Session = Depends(get_db)):
    wf = db.query(Workflow).first()
    if not wf:
        raise HTTPException(404, "No workflow found")
    engine = WorkflowEngine(db)
    result = engine.advance_step(wf.id, step_id)
    if not result["ok"]:
        raise HTTPException(400, result["error"])
    await ws_manager.broadcast({"type": "step_advanced", "data": result})
    return result

@app.post("/api/workflow/step/{step_id}/report-issue")
async def report_issue(step_id: int, body: ReportIssueRequest, db: Session = Depends(get_db)):
    wf = db.query(Workflow).first()
    if not wf:
        raise HTTPException(404, "No workflow found")
    try:
        severity = AlarmSeverity(body.severity.lower())
    except ValueError:
        severity = AlarmSeverity.HIGH
    engine = WorkflowEngine(db)
    result = engine.report_issue(
        wf.id, step_id,
        title=body.title,
        message=body.message,
        severity=severity,
        affected_teams=body.affected_teams,
        remediation_action=body.remediation_action,
        remediation_system=body.remediation_system,
    )
    if not result["ok"]:
        raise HTTPException(400, result["error"])
    await ws_manager.broadcast({"type": "alarm_raised", "data": result})
    return result

@app.post("/api/workflow/step/{step_id}/trigger-rule")
async def trigger_rule(step_id: int, body: TriggerRuleRequest, db: Session = Depends(get_db)):
    wf = db.query(Workflow).first()
    if not wf:
        raise HTTPException(404, "No workflow found")
    re = RuleEngine(db)
    result = re.trigger_rule(body.issue_key, wf.id, step_id)
    if not result["ok"]:
        raise HTTPException(400, result["error"])
    await ws_manager.broadcast({"type": "alarm_raised", "data": result})
    return result

@app.post("/api/workflow/step/{step_id}/resolve")
async def resolve_issue(step_id: int, body: ResolveRequest, db: Session = Depends(get_db)):
    wf = db.query(Workflow).first()
    if not wf:
        raise HTTPException(404, "No workflow found")
    engine = WorkflowEngine(db)
    result = engine.resolve_issue(wf.id, step_id, alarm_id=body.alarm_id)
    if not result["ok"]:
        raise HTTPException(400, result["error"])
    await ws_manager.broadcast({"type": "alarm_resolved", "data": result})
    return result

# ---------------------------------------------------------------------------
# REST API – Contribution Margin
# ---------------------------------------------------------------------------

@app.post("/api/margin/benchmark")
async def set_benchmark(body: BenchmarkRequest, db: Session = Depends(get_db)):
    wf = db.query(Workflow).first()
    if not wf:
        raise HTTPException(404, "No workflow found")
    wf.benchmark_margin = body.benchmark_margin
    db.commit()
    await ws_manager.broadcast({"type": "margin_updated"})
    return {"ok": True, "benchmark_margin": wf.benchmark_margin}


@app.post("/api/margin/simulate-upset")
async def simulate_upset(db: Session = Depends(get_db)):
    """Simulate an FCCU upset that creates alarms with margin impacts."""
    wf = db.query(Workflow).first()
    if not wf:
        raise HTTPException(404, "No workflow found")
    if not wf.benchmark_margin or wf.benchmark_margin <= 0:
        raise HTTPException(400, "Set a benchmark margin first")
    if wf.status != WorkflowStatus.IN_PROGRESS:
        raise HTTPException(400, "Start the workflow before simulating an upset")

    active_steps = (
        db.query(Step)
        .filter(Step.workflow_id == wf.id, Step.status == StepStatus.ACTIVE)
        .order_by(Step.order)
        .all()
    )
    if not active_steps:
        raise HTTPException(400, "No active steps to apply the upset to")

    target_step = active_steps[0]

    upset_alarms = [
        {
            "title": "Reactor Temperature Excursion",
            "message": "Riser outlet temperature has exceeded safe operating limit (>1,050°F). "
                       "Catalyst-to-oil ratio may be too high or feed preheat temperature is abnormal. "
                       "Immediate investigation required.",
            "severity": AlarmSeverity.CRITICAL,
            "margin_impact": 3.50,
            "affected_teams": "Operations, Process Engineering",
            "remediation_action": "Check riser outlet temperature indication. Reduce catalyst circulation "
                                  "rate via slide valve. Verify feed preheat temperature. If uncontrollable, "
                                  "reduce feed rate per emergency SOP.",
            "remediation_system": "DCS / Emergency SOP System",
        },
        {
            "title": "Feed Rate Reduction Required",
            "message": "Due to reactor temperature excursion, feed rate must be reduced to 60% of design "
                       "to regain thermal control. Throughput and product revenue will be impacted.",
            "severity": AlarmSeverity.HIGH,
            "margin_impact": 2.00,
            "affected_teams": "Operations, Planning & Scheduling",
            "remediation_action": "Reduce feed rate to 60% via FIC controller. Monitor reactor temperature "
                                  "response. Coordinate with planning for revised production targets.",
            "remediation_system": "DCS / Production Planning System",
        },
        {
            "title": "Off-Spec Product Quality",
            "message": "Main fractionator product streams are off-spec due to upset conditions. "
                       "Gasoline octane and diesel cetane numbers outside acceptable range. "
                       "Product being routed to slop tanks.",
            "severity": AlarmSeverity.MEDIUM,
            "margin_impact": 1.00,
            "affected_teams": "Operations, Quality Lab, Blending",
            "remediation_action": "Monitor product quality at fractionator draws. Route off-spec product "
                                  "to slop. Adjust fractionator cut points once reactor stabilizes. "
                                  "Coordinate with lab for expedited testing.",
            "remediation_system": "LIMS / Quality Management System",
        },
    ]

    target_step.status = StepStatus.BLOCKED
    created_ids = []
    for item in upset_alarms:
        esc_config = db.query(EscalationConfig).filter(
            EscalationConfig.severity == item["severity"],
            EscalationConfig.enabled == True,  # noqa: E712
        ).first()
        esc_seconds = esc_config.escalation_seconds if esc_config else None
        esc_status = EscalationStatus.PENDING if esc_seconds else EscalationStatus.NONE

        alarm = Alarm(
            workflow_id=wf.id,
            step_id=target_step.id,
            severity=item["severity"],
            title=item["title"],
            message=item["message"],
            affected_teams=item["affected_teams"],
            remediation_action=item["remediation_action"],
            remediation_system=item["remediation_system"],
            margin_impact=item["margin_impact"],
            escalation_seconds=esc_seconds,
            escalation_status=esc_status,
        )
        db.add(alarm)
        db.flush()
        created_ids.append(alarm.id)

    db.commit()
    await ws_manager.broadcast({"type": "upset_simulated", "data": {"alarm_ids": created_ids}})
    return {
        "ok": True,
        "step_id": target_step.id,
        "alarms_created": len(created_ids),
        "total_margin_impact": sum(a["margin_impact"] for a in upset_alarms),
    }

# ---------------------------------------------------------------------------
# REST API – Alarms
# ---------------------------------------------------------------------------

@app.get("/api/alarms")
def get_alarms(
    status: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    wf = db.query(Workflow).first()
    if not wf:
        return []
    query = db.query(Alarm).filter(Alarm.workflow_id == wf.id)
    if status:
        try:
            query = query.filter(Alarm.status == AlarmStatus(status))
        except ValueError:
            pass
    alarms = query.order_by(Alarm.created_at.desc()).all()
    from backend.workflow_engine import _alarm_dict
    return [_alarm_dict(a) for a in alarms]

# ---------------------------------------------------------------------------
# REST API – Escalation
# ---------------------------------------------------------------------------

@app.get("/api/escalation/config")
def get_escalation_config(db: Session = Depends(get_db)):
    configs = db.query(EscalationConfig).all()
    return [
        {
            "id": c.id,
            "severity": c.severity.value,
            "escalation_seconds": c.escalation_seconds,
            "enabled": c.enabled,
            "description": c.description,
        }
        for c in configs
    ]


@app.put("/api/escalation/config")
async def update_escalation_config(body: EscalationConfigUpdate, db: Session = Depends(get_db)):
    try:
        severity = AlarmSeverity(body.severity.lower())
    except ValueError:
        raise HTTPException(400, f"Invalid severity: {body.severity}")

    config = db.query(EscalationConfig).filter(EscalationConfig.severity == severity).first()
    if not config:
        raise HTTPException(404, f"No escalation config for severity: {body.severity}")

    config.escalation_seconds = body.escalation_seconds
    config.enabled = body.enabled
    db.commit()
    await ws_manager.broadcast({"type": "escalation_config_updated"})
    return {"ok": True, "severity": severity.value, "escalation_seconds": config.escalation_seconds, "enabled": config.enabled}


@app.post("/api/alarm/{alarm_id}/escalate")
async def escalate_alarm(alarm_id: int, db: Session = Depends(get_db)):
    alarm = db.query(Alarm).filter(Alarm.id == alarm_id).first()
    if not alarm:
        raise HTTPException(404, "Alarm not found")
    if alarm.status == AlarmStatus.RESOLVED:
        raise HTTPException(400, "Cannot escalate a resolved alarm")
    if alarm.escalation_status == EscalationStatus.ESCALATED:
        return {"ok": True, "already_escalated": True}

    now = datetime.now(timezone.utc)
    alarm.escalation_status = EscalationStatus.ESCALATED
    alarm.escalated_at = now
    db.commit()
    await ws_manager.broadcast({
        "type": "alarm_escalated",
        "data": {"alarm_id": alarm_id, "step_id": alarm.step_id, "severity": alarm.severity.value},
    })
    return {"ok": True, "alarm_id": alarm_id, "escalated_at": now.isoformat()}


@app.post("/api/alarm/{alarm_id}/supervisor-action")
async def supervisor_action(alarm_id: int, body: SupervisorActionRequest, db: Session = Depends(get_db)):
    alarm = db.query(Alarm).filter(Alarm.id == alarm_id).first()
    if not alarm:
        raise HTTPException(404, "Alarm not found")
    if alarm.escalation_status not in (EscalationStatus.ESCALATED, EscalationStatus.PENDING):
        raise HTTPException(400, "Alarm has not been escalated")

    try:
        action_status = EscalationStatus(body.action.lower())
        if action_status not in (EscalationStatus.APPROVED, EscalationStatus.REJECTED):
            raise ValueError()
    except ValueError:
        raise HTTPException(400, "Action must be 'approved' or 'rejected'")

    now = datetime.now(timezone.utc)
    alarm.escalation_status = action_status
    alarm.supervisor_note = body.note
    alarm.supervisor_action_at = now

    if action_status == EscalationStatus.APPROVED:
        alarm.status = AlarmStatus.RESOLVED
        alarm.resolved_at = now
        step = db.query(Step).filter(Step.id == alarm.step_id).first()
        if step:
            remaining = (
                db.query(Alarm)
                .filter(
                    Alarm.step_id == step.id,
                    Alarm.id != alarm.id,
                    Alarm.status.in_([AlarmStatus.ACTIVE, AlarmStatus.ACKNOWLEDGED]),
                )
                .count()
            )
            if remaining == 0 and step.status == StepStatus.BLOCKED:
                step.status = StepStatus.ACTIVE

    db.commit()
    await ws_manager.broadcast({
        "type": "supervisor_action",
        "data": {
            "alarm_id": alarm_id,
            "action": action_status.value,
            "step_id": alarm.step_id,
            "note": body.note,
        },
    })
    return {"ok": True, "alarm_id": alarm_id, "action": action_status.value}


# ---------------------------------------------------------------------------
# REST API – Rules (for the frontend dropdown)
# ---------------------------------------------------------------------------

@app.get("/api/rules")
def get_rules(
    step_id: Optional[int] = Query(None),
    phase_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    re = RuleEngine(db)
    return re.get_applicable_rules(step_id=step_id, phase_id=phase_id)

# ---------------------------------------------------------------------------
# REST API – Reset (for demo purposes)
# ---------------------------------------------------------------------------

@app.post("/api/workflow/reset")
async def reset_workflow(db: Session = Depends(get_db)):
    """Delete everything and re-seed for a fresh demo."""
    from backend.models import Base
    from backend.database import engine as db_engine
    Base.metadata.drop_all(bind=db_engine)
    Base.metadata.create_all(bind=db_engine)
    seed(db)
    await ws_manager.broadcast({"type": "workflow_reset"})
    return {"ok": True, "message": "Workflow reset to initial state"}

# ---------------------------------------------------------------------------
# WebSocket – alarm stream
# ---------------------------------------------------------------------------

@app.websocket("/ws/alarms")
async def alarm_ws(ws: WebSocket):
    await ws_manager.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)

# ---------------------------------------------------------------------------
# Static files & SPA fallback
# ---------------------------------------------------------------------------

app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
app.mount("/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")

@app.get("/")
def index():
    return FileResponse(str(FRONTEND_DIR / "index.html"))
