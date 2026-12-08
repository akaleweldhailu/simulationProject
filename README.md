# Group 3: Semiconductor Wafer Fab Simulation

Discrete-Event Simulation (DES) of a re-entrant semiconductor wafer fabrication facility using a **Parameterized Event Graph (PEG)** in Python (based on Choi & Kang, *Modeling and Simulation of Discrete-Event Systems*, Ch. 5.5).

## Project Overview

- **System:** Re-entrant semiconductor wafer fab (calibrated on NIST/Intel Mini-Fab, SEMATECH WSC 2002, CoJoSim 2023, and SMT2020 scaling parameters).
- **Scale:** 120 processing steps per lot (20 mask layers × 6 operations), 3 product families, 6 simulated months (180 days), 30 replications with warm-up removal.
- **Decisions Evaluated:** Dispatching rules (`FIFO`, `SPT`, `EDD`, `CR`), CONWIP lot-release control, and machine breakdown sensitivity.
- **KPIs:** Mean Cycle Time, Work-in-Process (WIP), Bottleneck & Tool-Group Utilization, and On-Time Delivery (OTD).

## Repository Structure

```text
simulationProject/
├── data/                       # Benchmark parameter tables, observations, & licenses
├── docs/                       # PEG conceptual diagram & report outline
├── outputs/                    # Reproducible KPI tables & 6+ plots (generated)
├── src/                        # Modular Python simulation & analysis package
├── tests/                      # Unit & verification tests
├── app.py                      # Interactive Streamlit dashboard
├── requirements.txt
└── run_all.py                  # Single-command full reproduction pipeline
```

## Setup

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Quick Verification

```bash
pytest
```

## Reproducing All Results

*(Will be enabled via `python run_all.py` once all 5 team modules are integrated.)*
