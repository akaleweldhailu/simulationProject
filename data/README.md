# Data Sources, Licenses, and Data-Quality Notes

## 1. Published Benchmark & Empirical Sources

This project calibrates and validates the Group 3 **Semiconductor Wafer Fab** model against published open benchmark specifications and empirical wafer-fab studies (no private or proprietary MES logs are used):

1. **Intel / NIST Five-Machine Six-Step Mini-Fab Benchmark**
   - **Citation:** Spier, J., & Kempf, K. G. (1995); NIST SIMA / Standard Modular Simulation Testbed (WSC 2005, Paper 271: https://www.informs-sim.org/wsc05papers/271.pdf).
   - **Used for:** Core 3-workstation re-entrant topology (Diffusion batch furnaces A/B, Ion-Implantation tools C/D with breakdowns, Lithography bottleneck tool E with sequence-dependent setup times), operator load/unload durations, batch capacity (3 lots), and baseline verification/validation.

2. **CoJoSim Reference Model (Complex Job Shop Simulation)**
   - **Citation:** Bauer, D., Umgelter, D., Schlereth, A., Bauernhansl, T., & Sauer, A. (2023). *CoJoSim*, *Applied Sciences*, 13(6), 3615. https://doi.org/10.3390/app13063615 (Open Access, CC BY 4.0).
   - **Used for:** Dispatching rule comparison benchmarks (`FIFO`, `SPT`, `EDD`, `CR`), sequence-dependent setup sensitivity, and on-time delivery (OTD) improvement targets (~15 percentage point OTD gain under improved dispatching/setup policies).

3. **SEMATECH / MIMAC Wafer Fab Dataset Study**
   - **Citation:** Qi, C., Tang, T. K., & Sivakumar, A. I. (2002). *Simulation based cause and effect analysis of cycle time and WIP in semiconductor wafer fabrication*, Proceedings of the 2002 Winter Simulation Conference (WSC 2002, Paper 193: https://www.informs-sim.org/wsc02papers/193.pdf).
   - **Used for:** Realistic arrival variability, batch-size effects, equipment downtime (MTBF/MTTR), and lot-release control mechanisms.

4. **SMT2020 Scaling Structure**
   - **Citation:** Kopp, D., Hassoun, M., Kalir, A., & Mönch, L. (2020). *SMT2020—A Semiconductor Manufacturing Testbed*, *IEEE Transactions on Semiconductor Manufacturing*.
   - **Used for:** Scaling the re-entrant route from the 6-step Mini-Fab verification core to a **120-step per-product (20 mask layers)** wafer fab over a **6-month (4,320-hour)** horizon.

---

## 2. Data-Quality Notes (Missing Data & Assumptions)

- **Raw Proprietary MES Logs Unavailable:** Public raw wafer-by-wafer MES timestamps from commercial fabs are proprietary. Per project guidelines, this repository uses the published Mini-Fab parameter tables and generates/stores calibrated synthetic observation samples (`data/fab_observations.csv`) matched to published SEMATECH/Mini-Fab means, CVs, and reliability characteristics so `src/input_modeling.py` performs genuine distribution fitting and goodness-of-fit testing.
- **Scale Mapping (6 Steps -> 120 Steps):** The published Mini-Fab has 6 steps across 3 tool groups. To satisfy the 100+ steps/product requirement while preserving re-entrant physics, each product traverses **20 re-entrant mask layers × 6 operations = 120 steps**, with tool-group machine counts scaled proportionally to maintain realistic bottleneck utilization (~80–88% at Lithography under baseline load).
- **Due Dates & Batch Timeout:** Due dates are assigned upon lot release using a standard Total Work Content (TWK) allowance factor (`due_date = release_time + k * raw_processing_time`). Both `due_date_allowance_factor` and `batch_wait_timeout_min` are stored in `data/minifab_parameters.json` (Mini-Fab: `k = 2.2`, timeout `150.0` min; 120-step scaled fab: `k = 1.35` calibrated via `scripts/calibrate_due_date.py`, timeout `45.0` min).
- **License Notice:** All code in this repository is original; published benchmark parameters are cited for academic/educational simulation use.
