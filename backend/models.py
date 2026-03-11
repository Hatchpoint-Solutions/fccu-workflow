from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, Text, DateTime, ForeignKey, Boolean, Float, Enum as SAEnum
)
from sqlalchemy.orm import relationship
import enum

from backend.database import Base


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class WorkflowStatus(str, enum.Enum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ABORTED = "aborted"


class StepStatus(str, enum.Enum):
    PENDING = "pending"
    ACTIVE = "active"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    SKIPPED = "skipped"


class AlarmSeverity(str, enum.Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class AlarmStatus(str, enum.Enum):
    ACTIVE = "active"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"


class EscalationStatus(str, enum.Enum):
    NONE = "none"
    PENDING = "pending"
    ESCALATED = "escalated"
    APPROVED = "approved"
    REJECTED = "rejected"


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class Workflow(Base):
    __tablename__ = "workflows"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, default="FCCU Startup")
    status = Column(SAEnum(WorkflowStatus), default=WorkflowStatus.NOT_STARTED)
    current_phase = Column(Integer, default=1)
    current_step_id = Column(Integer, ForeignKey("steps.id"), nullable=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    benchmark_margin = Column(Float, nullable=True, default=None)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    steps = relationship("Step", back_populates="workflow", foreign_keys="Step.workflow_id")


class Phase(Base):
    __tablename__ = "phases"

    id = Column(Integer, primary_key=True, index=True)
    order = Column(Integer, nullable=False)
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)

    steps = relationship("Step", back_populates="phase")


class Step(Base):
    __tablename__ = "steps"

    id = Column(Integer, primary_key=True, index=True)
    workflow_id = Column(Integer, ForeignKey("workflows.id"), nullable=True)
    phase_id = Column(Integer, ForeignKey("phases.id"), nullable=False)
    order = Column(Integer, nullable=False)
    name = Column(String(300), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(SAEnum(StepStatus), default=StepStatus.PENDING)
    preconditions = Column(Text, nullable=True)
    postconditions = Column(Text, nullable=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    workflow = relationship("Workflow", back_populates="steps", foreign_keys=[workflow_id])
    phase = relationship("Phase", back_populates="steps")
    alarms = relationship("Alarm", back_populates="step")


class Alarm(Base):
    __tablename__ = "alarms"

    id = Column(Integer, primary_key=True, index=True)
    workflow_id = Column(Integer, ForeignKey("workflows.id"), nullable=False)
    step_id = Column(Integer, ForeignKey("steps.id"), nullable=True)
    severity = Column(SAEnum(AlarmSeverity), nullable=False)
    status = Column(SAEnum(AlarmStatus), default=AlarmStatus.ACTIVE)
    title = Column(String(300), nullable=False)
    message = Column(Text, nullable=False)
    affected_teams = Column(String(500), nullable=True)
    remediation_action = Column(Text, nullable=True)
    remediation_system = Column(String(300), nullable=True)
    margin_impact = Column(Float, default=0.0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    acknowledged_at = Column(DateTime, nullable=True)
    resolved_at = Column(DateTime, nullable=True)

    escalation_status = Column(SAEnum(EscalationStatus), default=EscalationStatus.NONE)
    escalation_seconds = Column(Integer, nullable=True)
    escalated_at = Column(DateTime, nullable=True)
    supervisor_note = Column(Text, nullable=True)
    supervisor_action_at = Column(DateTime, nullable=True)

    step = relationship("Step", back_populates="alarms")


class IssueRule(Base):
    """Pre-defined rules mapping steps to potential failure modes."""
    __tablename__ = "issue_rules"

    id = Column(Integer, primary_key=True, index=True)
    step_id = Column(Integer, ForeignKey("steps.id"), nullable=True)
    phase_id = Column(Integer, ForeignKey("phases.id"), nullable=True)
    issue_key = Column(String(100), nullable=False, unique=True)
    title = Column(String(300), nullable=False)
    description = Column(Text, nullable=True)
    severity = Column(SAEnum(AlarmSeverity), nullable=False)
    affected_teams = Column(String(500), nullable=False)
    remediation_action = Column(Text, nullable=False)
    remediation_system = Column(String(300), nullable=True)
    is_active = Column(Boolean, default=True)


class EscalationConfig(Base):
    """Configurable escalation timer durations per alarm severity."""
    __tablename__ = "escalation_configs"

    id = Column(Integer, primary_key=True, index=True)
    severity = Column(SAEnum(AlarmSeverity), nullable=False, unique=True)
    escalation_seconds = Column(Integer, nullable=False)
    enabled = Column(Boolean, default=True)
    description = Column(String(500), nullable=True)
