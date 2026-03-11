"""
FCCU Rule Engine
Maps FCCU startup steps to known failure modes, severities, affected teams,
and remediation actions.  Used by the API to let operators report pre-defined
issues and by the alarm system to provide actionable guidance.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from sqlalchemy.orm import Session

from backend.models import (
    Alarm, EscalationConfig, IssueRule, Step,
    AlarmSeverity, AlarmStatus, EscalationStatus, StepStatus,
)


@dataclass
class IssueTemplate:
    issue_key: str
    title: str
    description: str
    severity: AlarmSeverity
    affected_teams: str
    remediation_action: str
    remediation_system: str
    phase_id: Optional[int] = None
    step_id: Optional[int] = None


# ---------------------------------------------------------------------------
# Pre-defined FCCU failure-mode catalogue
# ---------------------------------------------------------------------------

FCCU_ISSUE_CATALOGUE: list[IssueTemplate] = [
    # Phase 1 – Pre-Startup Review
    IssueTemplate(
        issue_key="pssr_incomplete",
        title="PSSR Incomplete",
        description="Pre-Startup Safety Review has open action items that must be closed before proceeding.",
        severity=AlarmSeverity.CRITICAL,
        affected_teams="Operations, Safety",
        remediation_action="Complete all PSSR action items in the safety management system and obtain sign-off.",
        remediation_system="Safety Management System (SMS)",
        phase_id=1,
    ),
    IssueTemplate(
        issue_key="utility_steam_failure",
        title="Steam Supply Failure",
        description="Steam header pressure below minimum required for FCCU startup.",
        severity=AlarmSeverity.CRITICAL,
        affected_teams="Utility Operations, Mechanical",
        remediation_action="Verify boiler operation and steam header isolation valves. Restore steam to minimum 150 psig header pressure.",
        remediation_system="Utility Control System",
        phase_id=1,
    ),
    IssueTemplate(
        issue_key="utility_cooling_water",
        title="Cooling Water Failure",
        description="Cooling water flow rate or pressure below minimum threshold.",
        severity=AlarmSeverity.CRITICAL,
        affected_teams="Utility Operations",
        remediation_action="Check cooling tower operation and CW pump status. Restore flow before proceeding.",
        remediation_system="Utility Control System",
        phase_id=1,
    ),
    IssueTemplate(
        issue_key="instrument_air_low",
        title="Instrument Air Pressure Low",
        description="Instrument air header pressure has dropped below 80 psig.",
        severity=AlarmSeverity.HIGH,
        affected_teams="Instrument, Utility Operations",
        remediation_action="Check air compressor status and dryer operation. Verify no major leaks in the header.",
        remediation_system="DCS / Utility Control System",
        phase_id=1,
    ),
    IssueTemplate(
        issue_key="catalyst_inventory_low",
        title="Catalyst Inventory Below Minimum",
        description="Catalyst inventory in the reactor-regenerator system is below the required startup level.",
        severity=AlarmSeverity.HIGH,
        affected_teams="Process Engineering, Operations",
        remediation_action="Arrange for additional catalyst loading. Verify catalyst hopper levels and loading system integrity.",
        remediation_system="Process Engineering System",
        phase_id=1,
    ),

    # Phase 2 – Initial Startup
    IssueTemplate(
        issue_key="nitrogen_purge_incomplete",
        title="Nitrogen Purge Incomplete",
        description="Oxygen analysis shows concentration above safe limit in reactor/regenerator system.",
        severity=AlarmSeverity.CRITICAL,
        affected_teams="Operations, Safety",
        remediation_action="Continue nitrogen purge until O2 < 0.5%. Verify nitrogen supply and all vent valves.",
        remediation_system="DCS / Gas Analysis System",
        phase_id=2,
    ),
    IssueTemplate(
        issue_key="air_blower_trip",
        title="Main Air Blower Trip",
        description="Main air blower has tripped during startup. Possible causes: lube oil pressure, vibration, or motor overload.",
        severity=AlarmSeverity.CRITICAL,
        affected_teams="Mechanical, Electrical, Operations",
        remediation_action="Check blower trip log for root cause. Verify lube oil system, vibration levels, and motor protection relays. Follow Emergency SOP for air blower restart.",
        remediation_system="Emergency SOP System / MES",
        phase_id=2,
    ),
    IssueTemplate(
        issue_key="torch_oil_ignition_failure",
        title="Torch Oil Ignition Failure",
        description="Regenerator torch oil burners failed to ignite. Temperature not rising as expected.",
        severity=AlarmSeverity.HIGH,
        affected_teams="Operations, Mechanical",
        remediation_action="Verify torch oil pressure and atomizing steam. Check igniter and flame scanner. Purge and re-attempt ignition per SOP.",
        remediation_system="DCS / Burner Management System",
        phase_id=2,
    ),
    IssueTemplate(
        issue_key="regen_temp_excursion_high",
        title="Regenerator Temperature Excursion (High)",
        description="Regenerator dense bed temperature exceeding safe operating limit during heat-up.",
        severity=AlarmSeverity.CRITICAL,
        affected_teams="Operations, Process Engineering",
        remediation_action="Reduce torch oil firing rate. Increase air rate if permissible. Monitor afterburn temperature. Engage DCS override if needed.",
        remediation_system="DCS Override Procedures",
        phase_id=2,
    ),

    # Phase 3 – Catalyst Circulation
    IssueTemplate(
        issue_key="catalyst_circulation_loss",
        title="Catalyst Circulation Loss",
        description="Differential pressure across standpipes indicates loss of catalyst circulation.",
        severity=AlarmSeverity.CRITICAL,
        affected_teams="Process Engineering, Operations",
        remediation_action="Check slide valve positions and differential pressures. Verify aeration flows on standpipes. Diagnose standpipe defluidisation.",
        remediation_system="DCS / Slide Valve Diagnostics",
        phase_id=3,
    ),
    IssueTemplate(
        issue_key="slide_valve_malfunction",
        title="Slide Valve Malfunction",
        description="Regenerated or spent catalyst slide valve not responding to control signal.",
        severity=AlarmSeverity.HIGH,
        affected_teams="Mechanical, Instrument",
        remediation_action="Check valve actuator hydraulic/pneumatic supply. Verify I/P transducer and positioner. Switch to manual override if available.",
        remediation_system="Instrument Maintenance System",
        phase_id=3,
    ),
    IssueTemplate(
        issue_key="catalyst_level_abnormal",
        title="Abnormal Catalyst Level",
        description="Catalyst level in reactor or regenerator outside acceptable operating range.",
        severity=AlarmSeverity.HIGH,
        affected_teams="Operations, Process Engineering",
        remediation_action="Adjust slide valve openings to rebalance catalyst inventory. Check level instrument calibration.",
        remediation_system="DCS",
        phase_id=3,
    ),

    # Phase 4 – Feed Introduction
    IssueTemplate(
        issue_key="feed_preheat_failure",
        title="Feed Preheat Temperature Low",
        description="Feed preheat temperature below minimum required for feed introduction.",
        severity=AlarmSeverity.HIGH,
        affected_teams="Operations, Process Engineering",
        remediation_action="Check fired heater operation and fuel supply. Verify heat exchanger performance. Do not introduce feed until minimum preheat temperature is achieved.",
        remediation_system="DCS / Fired Heater Controls",
        phase_id=4,
    ),
    IssueTemplate(
        issue_key="reactor_pressure_deviation",
        title="Reactor Pressure Deviation",
        description="Reactor pressure significantly above or below target during feed introduction.",
        severity=AlarmSeverity.HIGH,
        affected_teams="Operations, Process Engineering",
        remediation_action="Check wet gas compressor operation and main fractionator overhead system. Verify reactor pressure control valve position.",
        remediation_system="DCS / Pressure Relief System",
        phase_id=4,
    ),
    IssueTemplate(
        issue_key="reactor_temp_excursion",
        title="Reactor Temperature Excursion",
        description="Reactor/riser outlet temperature outside acceptable range after feed introduction.",
        severity=AlarmSeverity.CRITICAL,
        affected_teams="Operations, Process Engineering",
        remediation_action="Adjust feed rate and catalyst circulation. If uncontrollable, cut feed per emergency procedure.",
        remediation_system="DCS / Emergency SOP System",
        phase_id=4,
    ),

    # Phase 5 – Downstream Stabilization
    IssueTemplate(
        issue_key="fractionator_flood",
        title="Main Fractionator Flooding",
        description="Differential pressure across main fractionator trays indicates flooding condition.",
        severity=AlarmSeverity.HIGH,
        affected_teams="Operations, Process Engineering",
        remediation_action="Reduce feed rate. Check reflux rates and pump-around circuits. Verify overhead condenser performance.",
        remediation_system="DCS",
        phase_id=5,
    ),
    IssueTemplate(
        issue_key="wet_gas_compressor_trip",
        title="Wet Gas Compressor Trip",
        description="Wet gas compressor tripped causing loss of reactor pressure control.",
        severity=AlarmSeverity.CRITICAL,
        affected_teams="Mechanical, Operations, Process Engineering",
        remediation_action="Cut feed immediately. Flare wet gas. Diagnose compressor trip cause (vibration, surge, lube oil). Follow emergency depressuring SOP.",
        remediation_system="Emergency SOP System / MES",
        phase_id=5,
    ),
    IssueTemplate(
        issue_key="gas_plant_upset",
        title="Gas Concentration Unit Upset",
        description="Absorber/stripper column in gas plant experiencing instability (off-spec product or high pressure).",
        severity=AlarmSeverity.MEDIUM,
        affected_teams="Operations, Process Engineering",
        remediation_action="Check lean oil flow and temperature. Verify column pressure controllers. Adjust feed rate to gas plant if needed.",
        remediation_system="DCS",
        phase_id=5,
    ),

    # Generic (any phase)
    IssueTemplate(
        issue_key="instrument_malfunction",
        title="Instrument Malfunction",
        description="Critical instrument providing bad or frozen reading, affecting process control.",
        severity=AlarmSeverity.MEDIUM,
        affected_teams="Instrument, Electrical",
        remediation_action="Verify instrument in field. Check wiring, transmitter, and signal at DCS. Switch to backup instrument or manual reading if available.",
        remediation_system="Instrument Maintenance System",
    ),
    IssueTemplate(
        issue_key="power_failure_partial",
        title="Partial Electrical Power Failure",
        description="Loss of power to one or more MCC or switchgear affecting FCCU equipment.",
        severity=AlarmSeverity.CRITICAL,
        affected_teams="Electrical, Operations",
        remediation_action="Identify affected loads. Transfer to emergency power if available. Secure equipment per emergency SOP.",
        remediation_system="Electrical / Emergency SOP System",
    ),
]


class RuleEngine:
    """Provides issue lookup and alarm creation based on pre-defined rules."""

    def __init__(self, db: Session):
        self.db = db

    def get_applicable_rules(self, step_id: int | None = None, phase_id: int | None = None) -> list[dict]:
        """Return issue rules applicable to a given step or phase."""
        query = self.db.query(IssueRule).filter(IssueRule.is_active == True)  # noqa: E712
        if step_id:
            step = self.db.query(Step).filter(Step.id == step_id).first()
            phase_id_for_step = step.phase_id if step else None
            query = query.filter(
                (IssueRule.step_id == step_id)
                | (IssueRule.phase_id == phase_id_for_step)
                | (IssueRule.step_id.is_(None) & IssueRule.phase_id.is_(None))
            )
        elif phase_id:
            query = query.filter(
                (IssueRule.phase_id == phase_id)
                | (IssueRule.step_id.is_(None) & IssueRule.phase_id.is_(None))
            )

        rules = query.all()
        return [
            {
                "id": r.id,
                "issue_key": r.issue_key,
                "title": r.title,
                "description": r.description,
                "severity": r.severity.value,
                "affected_teams": r.affected_teams,
                "remediation_action": r.remediation_action,
                "remediation_system": r.remediation_system,
            }
            for r in rules
        ]

    def trigger_rule(self, issue_key: str, workflow_id: int, step_id: int) -> dict:
        """Create an alarm from a pre-defined rule."""
        rule = self.db.query(IssueRule).filter(IssueRule.issue_key == issue_key).first()
        if not rule:
            return {"ok": False, "error": f"Unknown issue key: {issue_key}"}

        step = self.db.query(Step).filter(Step.id == step_id).first()
        if step:
            step.status = StepStatus.BLOCKED

        esc_config = self.db.query(EscalationConfig).filter(
            EscalationConfig.severity == rule.severity,
            EscalationConfig.enabled == True,  # noqa: E712
        ).first()
        esc_seconds = esc_config.escalation_seconds if esc_config else None
        esc_status = EscalationStatus.PENDING if esc_seconds else EscalationStatus.NONE

        alarm = Alarm(
            workflow_id=workflow_id,
            step_id=step_id,
            severity=rule.severity,
            title=rule.title,
            message=rule.description,
            affected_teams=rule.affected_teams,
            remediation_action=rule.remediation_action,
            remediation_system=rule.remediation_system,
            escalation_seconds=esc_seconds,
            escalation_status=esc_status,
        )
        self.db.add(alarm)
        self.db.commit()
        self.db.refresh(alarm)

        return {
            "ok": True,
            "alarm_id": alarm.id,
            "severity": rule.severity.value,
            "title": rule.title,
            "affected_teams": rule.affected_teams,
            "remediation_action": rule.remediation_action,
            "remediation_system": rule.remediation_system,
            "escalation_seconds": esc_seconds,
        }
