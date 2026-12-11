# Group 3: Semiconductor Wafer Fab Simulation

Discrete-Event Simulation (DES) of a re-entrant semiconductor wafer fabrication facility implemented in Python using a **Parameterized Event Graph (PEG)** (Choi & Kang, *Modeling and Simulation of Discrete-Event Systems*, Ch. 5.5).

## Project Highlights

- **Real-World Benchmark Basis:** Parameterized and validated using the Intel/NIST 6-step Mini-Fab benchmark, SEMATECH dataset study (WSC 2002), CoJoSim (Applied Sciences 2023), and SMT2020 scaling topology (with synthetic observations fitted to published values; see [data/README.md](data/README.md) and [docs/validation_notes.md](docs/validation_notes.md)).
- **Scale:** **120 processing steps per lot** (20 mask layers × 6 core operations), 3 product families (`Logic_A`, `Memory_B`, `Analog_C`), 75 machines across 3 tool groups (`Diffusion` batch furnaces, `Ion_Implant` with breakdowns, `Lithography` bottleneck with sequence-dependent setups), **180 simulated days (6 months)**, **30 replications** with Welch warm-up removal.
- **Single Source of Truth (`data/minifab_parameters.json`):** Mini-Fab uses `due_date_allowance_factor = 2.2` and `batch_wait_timeout_min = 150.0`; the 120-step scaled fab uses `due_date_allowance_factor = 1.35` (calibrated via `scripts/calibrate_due_date.py` for ~82% FIFO baseline OTD) and `batch_wait_timeout_min = 45.0`.
- **Decisions Evaluated:** Dispatching rules (`FIFO`, `SPT`, `EDD`, `CR`), CONWIP lot-release control, and unplanned breakdown stress tests.

## Quick Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## One-Command Reproduction

Rebuilds all fitted input diagnostics, Mini-Fab validation metrics, 30-replication × 6-scenario experiments, 95% CIs, CRN paired *t*-tests, 30-replication CONWIP & breakdown sweeps, quadratic OLS response surfaces (`outputs/response_surface.csv`), and all 7 PNG plots in `outputs/`:

```powershell
python run_all.py
```

For a rapid smoke run (3 replications, 45 simulated days):

```powershell
python run_all.py --mode quick
```

To re-run the standalone due-date allowance calibration sweep under FIFO (`outputs/due_date_calibration.csv`):

```powershell
python scripts/calibrate_due_date.py
```

## Interactive Dashboard & Tests

```powershell
# Run all automated verification, pipeline, and Streamlit AppTest checks
pytest -q

# Launch interactive Streamlit dashboard (live simulator + study plots)
streamlit run app.py
```

## Repository Structure

```text
simulationProject/
├── data/
│   ├── LICENSES.md                # License terms for all cited benchmarks & data
│   ├── README.md                  # Citations, data-quality notes & assumptions
│   ├── minifab_parameters.json    # Single source of truth for model parameters
│   ├── fab_observations.csv       # Synthetic empirical-calibrated stream samples
│   └── processed/                 # Saved Ch. 3 fitted distribution diagnostics
├── docs/
│   ├── peg_diagram.md             # Ch. 5.5 Parameterized Event Graph diagram
│   ├── report_outline.md          # 15-20 page report & 12-min slide outline
│   ├── results_summary.md         # Key 30-replication findings & t-test summary
│   └── validation_notes.md        # Honest validation scope, assumptions & caveats
├── scripts/
│   └── calibrate_due_date.py      # Standalone FIFO due-date allowance calibration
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
├── tests/                         # Automated verification, UI & unit tests
├── app.py                         # Streamlit interactive dashboard
├── run_all.py                     # Single-command reproduction pipeline
├── LICENSE                        # MIT License
└── requirements.txt
```

## Contributors

Recorded from `git shortlog -sne --all`:

- **Anwar** (`anwardawud178@gmail.com`)
- **Akalewld Hailu** (`akaleweldhailu0707@gmail.com`)
- **Biniyam / Bute12** (`bute6661@gmail.com`)
- **muhammed** (`muhammed77kedir@gmail.com`)
- **Addisu** (`addisuargiso@gmail.com`)
- **anudave** (`150389012+anudave@users.noreply.github.com`)

## References

1. Spier, J., & Kempf, K. G. (1995); NIST Standard Modular Simulation (Mini-Fab), WSC 2005 Paper 271.
2. Qi, C., Tang, T. K., & Sivakumar, A. I. (2002). *Simulation based cause and effect analysis of cycle time and WIP in semiconductor wafer fabrication*, WSC 2002 Paper 193.
3. Bauer, D. et al. (2023). *CoJoSim*, *Applied Sciences*, 13(6), 3615.
4. Choi, B. K., & Kang, D. (2013). *Modeling and Simulation of Discrete-Event Systems*, Wiley.
