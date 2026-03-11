"""
Seed the database with FCCU startup phases, steps, a default workflow,
and the issue-rule catalogue.
"""

from __future__ import annotations

import json

from sqlalchemy.orm import Session

from backend.database import engine, SessionLocal, init_db
from backend.models import (
    EscalationConfig, Phase, Step, Workflow, IssueRule,
    WorkflowStatus, StepStatus, AlarmSeverity,
)
from backend.rule_engine import FCCU_ISSUE_CATALOGUE


# ---------------------------------------------------------------------------
# Phase & step definitions
# ---------------------------------------------------------------------------

PHASES = [
    {"order": 1, "name": "Pre-Startup Review",
     "description": "Complete all safety reviews, verify utilities, and confirm equipment readiness."},
    {"order": 2, "name": "Initial Startup",
     "description": "Purge, start air blower, light torch oil, and heat up reactor-regenerator."},
    {"order": 3, "name": "Catalyst Circulation",
     "description": "Establish and stabilise catalyst circulation between reactor and regenerator."},
    {"order": 4, "name": "Feed Introduction",
     "description": "Preheat feed, introduce hydrocarbons to the riser, and establish cracking."},
    {"order": 5, "name": "Downstream Stabilization",
     "description": "Start fractionator and gas plant, achieve steady state, hand off to DCS."},
]

STEPS = [
    # Phase 1 – Pre-Startup Review
    {"phase_order": 1, "order": 1, "name": "Complete Pre-Startup Safety Review (PSSR)",
     "description": "Ensure all PSSR checklists are complete and signed off by operations and safety.",
     "preconditions": [], "postconditions": ["PSSR signed"]},
    {"phase_order": 1, "order": 2, "name": "Verify Utility Systems",
     "description": "Confirm steam (≥150 psig), cooling water, instrument air (≥80 psig), nitrogen, and fuel gas are available and at spec.",
     "preconditions": [{"type": "step_completed", "step_order": 1, "label": "PSSR must be complete"}],
     "postconditions": ["All utilities at spec"]},
    {"phase_order": 1, "order": 3, "name": "Confirm Equipment Integrity & Instrument Calibration",
     "description": "Walk-down all major equipment. Verify instruments calibrated and control valves stroked.",
     "preconditions": [{"type": "step_completed", "step_order": 1, "label": "PSSR must be complete"}],
     "postconditions": ["Equipment ready"]},
    {"phase_order": 1, "order": 4, "name": "Verify Catalyst Inventory",
     "description": "Confirm catalyst loading in reactor and regenerator meets minimum startup requirements.",
     "preconditions": [{"type": "step_completed", "step_order": 1, "label": "PSSR must be complete"}],
     "postconditions": ["Catalyst OK"]},

    # Phase 2 – Initial Startup
    {"phase_order": 2, "order": 5, "name": "Establish Nitrogen Purge of Reactor/Regenerator",
     "description": "Purge reactor and regenerator with nitrogen until O2 < 0.5 vol%.",
     "preconditions": [
         {"type": "step_completed", "step_order": 2, "label": "Utility systems must be verified"},
         {"type": "step_completed", "step_order": 3, "label": "Equipment integrity must be confirmed"},
         {"type": "step_completed", "step_order": 4, "label": "Catalyst inventory must be verified"},
     ],
     "postconditions": ["O2 < 0.5%"]},
    {"phase_order": 2, "order": 6, "name": "Start Main Air Blower",
     "description": "Start main air blower and establish air flow to regenerator. Monitor vibration and lube oil.",
     "preconditions": [{"type": "step_completed", "step_order": 5, "label": "Nitrogen purge must be complete"}],
     "postconditions": ["Air blower running stable"]},
    {"phase_order": 2, "order": 7, "name": "Light Regenerator Torch Oil Burners",
     "description": "Ignite torch oil in regenerator to begin heat-up. Verify flame scanner and temperature rise.",
     "preconditions": [{"type": "step_completed", "step_order": 6, "label": "Air blower must be running"}],
     "postconditions": ["Torch oil lit"]},
    {"phase_order": 2, "order": 8, "name": "Heat Up Reactor-Regenerator System",
     "description": "Gradually raise regenerator dense bed temperature to target (~1,200°F). Monitor afterburn.",
     "preconditions": [{"type": "step_completed", "step_order": 7, "label": "Torch oil must be lit"}],
     "postconditions": ["Target temp reached"]},

    # Phase 3 – Catalyst Circulation
    {"phase_order": 3, "order": 9, "name": "Open Regenerated Catalyst Slide Valve",
     "description": "Slowly open the regenerated catalyst slide valve to initiate catalyst flow to reactor.",
     "preconditions": [{"type": "step_completed", "step_order": 8, "label": "Reactor-regen heat-up must be complete"}],
     "postconditions": ["Slide valve open"]},
    {"phase_order": 3, "order": 10, "name": "Initiate Catalyst Circulation",
     "description": "Establish steady catalyst circulation. Monitor standpipe DP and aeration.",
     "preconditions": [{"type": "step_completed", "step_order": 9, "label": "Slide valve must be open"}],
     "postconditions": ["Circulation established"]},
    {"phase_order": 3, "order": 11, "name": "Verify Catalyst Levels",
     "description": "Confirm catalyst levels in reactor and regenerator are within acceptable range.",
     "preconditions": [{"type": "step_completed", "step_order": 10, "label": "Catalyst must be circulating"}],
     "postconditions": ["Levels OK"]},
    {"phase_order": 3, "order": 12, "name": "Stabilize Catalyst Circulation Rates",
     "description": "Fine-tune slide valve positions to achieve stable circulation rate and proper heat balance.",
     "preconditions": [{"type": "step_completed", "step_order": 11, "label": "Catalyst levels must be verified"}],
     "postconditions": ["Circulation stable"]},

    # Phase 4 – Feed Introduction
    {"phase_order": 4, "order": 13, "name": "Start Feed Preheat System",
     "description": "Fire up the feed preheat furnace/exchangers. Bring feed temperature to minimum specification.",
     "preconditions": [{"type": "step_completed", "step_order": 12, "label": "Catalyst circulation must be stable"}],
     "postconditions": ["Feed preheated"]},
    {"phase_order": 4, "order": 14, "name": "Introduce Hydrocarbon Feed to Riser",
     "description": "Open feed nozzles and begin injecting preheated feed into the riser at a controlled rate.",
     "preconditions": [{"type": "step_completed", "step_order": 13, "label": "Feed must be preheated"}],
     "postconditions": ["Feed flowing"]},
    {"phase_order": 4, "order": 15, "name": "Monitor Reactor Temperature & Pressure",
     "description": "Closely monitor riser outlet temperature, reactor pressure, and regenerator response.",
     "preconditions": [{"type": "step_completed", "step_order": 14, "label": "Feed must be introduced"}],
     "postconditions": ["Temps and pressures stable"]},
    {"phase_order": 4, "order": 16, "name": "Establish Cracking Operation",
     "description": "Increase feed rate to normal. Verify conversion, product yields, and heat balance.",
     "preconditions": [{"type": "step_completed", "step_order": 15, "label": "Reactor conditions must be stable"}],
     "postconditions": ["Cracking established"]},

    # Phase 5 – Downstream Stabilization
    {"phase_order": 5, "order": 17, "name": "Start Main Fractionator Operations",
     "description": "Establish main fractionator reflux, pump-arounds, and product draw-offs.",
     "preconditions": [{"type": "step_completed", "step_order": 16, "label": "Cracking operation must be established"}],
     "postconditions": ["Fractionator running"]},
    {"phase_order": 5, "order": 18, "name": "Start Gas Concentration Unit",
     "description": "Bring absorber, stripper, and debutanizer on-line. Verify wet gas compressor operation.",
     "preconditions": [{"type": "step_completed", "step_order": 17, "label": "Fractionator must be running"}],
     "postconditions": ["Gas plant on-line"]},
    {"phase_order": 5, "order": 19, "name": "Achieve Steady-State Conditions",
     "description": "All operating parameters within target range. Products on-spec.",
     "preconditions": [{"type": "step_completed", "step_order": 18, "label": "Gas plant must be on-line"}],
     "postconditions": ["Steady state"]},
    {"phase_order": 5, "order": 20, "name": "Hand Off to Optimization / DCS",
     "description": "Transfer control to advanced process control (APC). Startup workflow complete.",
     "preconditions": [{"type": "step_completed", "step_order": 19, "label": "Steady-state must be achieved"}],
     "postconditions": ["Handoff complete"]},
]


def seed(db: Session | None = None):
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        # Phases
        existing_phases = db.query(Phase).count()
        if existing_phases == 0:
            phase_map: dict[int, Phase] = {}
            for p in PHASES:
                phase = Phase(order=p["order"], name=p["name"], description=p["description"])
                db.add(phase)
                db.flush()
                phase_map[p["order"]] = phase

            wf = Workflow(name="FCCU Startup", status=WorkflowStatus.NOT_STARTED, benchmark_margin=10.50)
            db.add(wf)
            db.flush()

            # Steps – resolve phase_id from phase_order and build precondition JSON
            step_id_map: dict[int, int] = {}  # step_order -> db id
            for s in STEPS:
                phase = phase_map[s["phase_order"]]
                step = Step(
                    workflow_id=wf.id,
                    phase_id=phase.id,
                    order=s["order"],
                    name=s["name"],
                    description=s["description"],
                    status=StepStatus.PENDING,
                    preconditions=json.dumps(s.get("preconditions", [])),
                    postconditions=json.dumps(s.get("postconditions", [])),
                )
                db.add(step)
                db.flush()
                step_id_map[s["order"]] = step.id

            # Fix precondition step_id references (replace step_order with actual ids)
            for s in STEPS:
                db_step = db.query(Step).filter(
                    Step.workflow_id == wf.id, Step.order == s["order"]
                ).first()
                if db_step and s.get("preconditions"):
                    resolved = []
                    for cond in s["preconditions"]:
                        if cond.get("type") == "step_completed" and "step_order" in cond:
                            resolved.append({
                                "type": "step_completed",
                                "step_id": step_id_map[cond["step_order"]],
                                "label": cond.get("label", ""),
                            })
                        else:
                            resolved.append(cond)
                    db_step.preconditions = json.dumps(resolved)

            db.flush()

        # Escalation configs
        existing_esc = db.query(EscalationConfig).count()
        if existing_esc == 0:
            esc_defaults = [
                {"severity": AlarmSeverity.CRITICAL, "seconds": 120,
                 "description": "Critical alarms escalate to supervisor after 2 minutes"},
                {"severity": AlarmSeverity.HIGH, "seconds": 300,
                 "description": "High-severity alarms escalate to supervisor after 5 minutes"},
                {"severity": AlarmSeverity.MEDIUM, "seconds": 600,
                 "description": "Medium alarms escalate to supervisor after 10 minutes"},
                {"severity": AlarmSeverity.LOW, "seconds": 0, "enabled": False,
                 "description": "Low-severity alarms do not auto-escalate"},
            ]
            for ed in esc_defaults:
                db.add(EscalationConfig(
                    severity=ed["severity"],
                    escalation_seconds=ed["seconds"],
                    enabled=ed.get("enabled", True),
                    description=ed["description"],
                ))
            db.flush()

        # Issue rules
        existing_rules = db.query(IssueRule).count()
        if existing_rules == 0:
            for tmpl in FCCU_ISSUE_CATALOGUE:
                rule = IssueRule(
                    issue_key=tmpl.issue_key,
                    title=tmpl.title,
                    description=tmpl.description,
                    severity=tmpl.severity,
                    affected_teams=tmpl.affected_teams,
                    remediation_action=tmpl.remediation_action,
                    remediation_system=tmpl.remediation_system,
                    phase_id=tmpl.phase_id,
                    step_id=tmpl.step_id,
                )
                db.add(rule)

        db.commit()
        print("Database seeded successfully.")
    except Exception:
        db.rollback()
        raise
    finally:
        if close_after:
            db.close()


if __name__ == "__main__":
    init_db()
    seed()
