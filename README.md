# Group 3: Semiconductor Wafer Fab Simulation

Discrete-Event Simulation (DES) of a re-entrant semiconductor wafer fabrication facility implemented in Python using a **Parameterized Event Graph (PEG)** (Choi & Kang, *Modeling and Simulation of Discrete-Event Systems*, Ch. 5.5).

## Project Highlights

- **Real-World Benchmark Basis:** Calibrated and validated against the Intel/NIST 6-step Mini-Fab benchmark, SEMATECH dataset study (WSC 2002), CoJoSim (Applied Sciences 2023), and SMT2020 scaling topology.
- **Scale:** **120 processing steps per lot** (20 mask layers × 6 core operations), 3 product families (`Logic_A`, `Memory_B`, `Analog_C`), 75 machines across 3 tool groups (`Diffusion` batch furnaces, `Ion_Implant` with breakdowns, `Lithography` bottleneck with sequence-dependent setups), **180 simulated days (6 months)**, **30 replications** with Welch warm-up removal.
- **Decisions Evaluated:** Dispatching rules (`FIFO`, `SPT`, `EDD`, `CR`), CONWIP lot-release control, and unplanned breakdown stress tests.

## Quick Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## One-Command Reproduction

Rebuilds all fitted input diagnostics, Mini-Fab validation metrics, 30-replication × 6-scenario experiments, 95% CIs, CRN paired *t*-tests, sensitivity sweeps, and all 7 PNG plots in `outputs/`:

```powershell
python run_all.py
```

For a rapid smoke run (3 replications, 45 simulated days):

```powershell
python run_all.py --mode quick
```

## Interactive Dashboard & Tests

```powershell
# Run all automated verification & unit tests
pytest -v

# Launch interactive Streamlit dashboard (live simulator + study plots)
streamlit run app.py
```

## Repository Structure

```text
simulationProject/
├── data/
│   ├── README.md                  # Citations, licenses & data-quality notes
│   ├── minifab_parameters.json    # Benchmark parameters (Mini-Fab & 120-step fab)
│   └── fab_observations.csv       # Empirical-calibrated stream samples
├── docs/
│   ├── peg_diagram.md             # Ch. 5.5 Parameterized Event Graph diagram
│   └── report_outline.md          # 15-20 page report & 12-min slide outline
├── src/
│   ├── input_modeling.py          # Ch. 3 distribution fitting & GoF (KS/Chi2/AD)
│   ├── entities.py                # Lot, StepSpec, WorkstationSpec, MachineState
│   ├── fab_config.py              # Mini-Fab & 120-step scaled fab builders
│   ├── peg_simulator.py           # Next-event PEG engine with CRN & breakdowns
│   ├── dispatching.py             # FIFO, SPT, EDD, CR & CONWIP lot release
│   ├── validation.py              # Welch warm-up detection & Mini-Fab validation
│   ├── experiments.py             # Parallel 30-rep CRN experiment runner
│   ├── scenario_comparison.py     # Summary tables, CONWIP & breakdown sweeps
│   ├── output_analysis.py         # Ch. 8 95% CIs, paired t-tests, OLS surface
│   └── plots.py                   # 7 publication-ready PNG figures
├── tests/                         # Automated verification & unit test suite
├── app.py                         # Streamlit interactive dashboard
├── run_all.py                     # Single-command reproduction pipeline
└── requirements.txt
```

## Team Module Ownership (5 Members, 12 Commits)

- **Person A (Commits 1–2):** Skeleton, benchmark data & licenses, Ch. 3 input modeling & GoF tests.
- **Person B (Commits 3–6):** Fab entities, 120-step routing, PEG engine, dispatching/CONWIP, validation.
- **Person C (Commits 7–8):** 30-rep CRN experiment runner, scenario comparison & sensitivity sweeps.
- **Person D (Commits 9–10):** Ch. 8 CIs, paired *t*-tests, OLS response surface, 7 publication plots.
- **Person E (Commits 11–12):** `run_all.py` one-command runner, Streamlit dashboard, PEG diagram & docs.

## References

1. Spier, J., & Kempf, K. G. (1995); NIST Standard Modular Simulation (Mini-Fab), WSC 2005 Paper 271.
2. Qi, C., Tang, T. K., & Sivakumar, A. I. (2002). *Simulation based cause and effect analysis of cycle time and WIP in semiconductor wafer fabrication*, WSC 2002 Paper 193.
3. Bauer, D. et al. (2023). *CoJoSim*, *Applied Sciences*, 13(6), 3615.
4. Choi, B. K., & Kang, D. (2013). *Modeling and Simulation of Discrete-Event Systems*, Wiley.
