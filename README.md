# FCCU Startup Workflow Automation Tool

A workflow automation tool for managing Fluid Catalytic Cracking Unit (FCCU) startup procedures. Provides step-by-step workflow governance, real-time alarm notifications, and remediation routing for operators and engineers.

## Quick Start

### Prerequisites
- Python 3.11+

### Installation

```bash
cd fccu-workflow
pip install -r requirements.txt
```

### Run the Application

```bash
python -m uvicorn backend.main:app --reload --port 8000
```

Open your browser to **http://localhost:8000** to access the dashboard.

### Run with Docker

```bash
docker compose up --build
```

Or using plain Docker:

```bash
docker build -t fccu-workflow .
docker run -p 8000:8000 fccu-workflow
```

Open your browser to **http://localhost:8000**.

## Features

- **Workflow Engine** - State-machine-based engine governing 5 phases of FCCU startup with enforced step ordering and precondition checks
- **Alarm System** - Real-time WebSocket-based alarm panel with severity levels (Critical / High / Medium / Low)
- **Remediation Routing** - Automatic suggestions directing teams to the appropriate remediation system when issues occur
- **Dashboard** - Single-page UI with workflow progress visualization, current step detail, and live alarm feed

## FCCU Startup Phases

1. **Pre-Startup Review** - PSSR, utility verification, equipment checks, catalyst inventory
2. **Initial Startup** - Nitrogen purge, air blower startup, regenerator heat-up
3. **Catalyst Circulation** - Slide valve operation, catalyst flow, level verification
4. **Feed Introduction** - Feed preheat, hydrocarbon feed to riser, cracking operation
5. **Downstream Stabilization** - Main fractionator, gas plant, steady-state handoff
