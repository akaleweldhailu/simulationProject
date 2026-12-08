# Final Report (15–20 Pages) & 12-Minute Presentation Outline

## Report Structure (Covering All 9 Required Items)

1. **System Description & Boundaries** *(~2 pages)*
   - Semiconductor wafer fabrication physics: re-entrant flow across 20 mask layers (120 steps/lot), batching at Diffusion, sequence-dependent setups at Lithography, unplanned tool breakdowns at Ion-Implantation & Lithography, and preventive maintenance.
   - Entities, tool-group capacities, boundaries, and KPI definitions (Cycle Time, WIP, Utilization, OTD).
2. **Data Sources & Data-Quality Notes** *(~1.5 pages)*
   - Citations: Intel/NIST Mini-Fab (Spier & Kempf 1995; WSC 2005 Paper 271), SEMATECH (Qi et al. WSC 2002 Paper 193), CoJoSim (Bauer et al., *Applied Sciences* 2023), SMT2020 (Kopp et al. 2020).
   - Data-quality notes: proprietary MES logs unavailable; calibrated benchmark parameters + synthetic empirical observation streams (`data/fab_observations.csv`).
3. **Input Modeling (Ch. 3)** *(~2 pages)*
   - MLE fitting across Exponential, Erlang, Weibull, Lognormal, and Triangular families (`src/input_modeling.py`).
   - KS, Chi-square, and Anderson-Darling goodness-of-fit results (`outputs/fitted_distributions.csv`) + histogram/PDF overlay figure (`07_input_distribution_fit.png`).
4. **Conceptual Model: Parameterized Event Graph (Ch. 5.5)** *(~2 pages)*
   - PEG event nodes, parameter tuples, scheduling edges, breakdown preemption token logic, and diagram (`docs/peg_diagram.md`).
5. **Python Implementation** *(~2 pages)*
   - Modular package architecture (`src/entities.py`, `fab_config.py`, `peg_simulator.py`, `dispatching.py`, `experiments.py`, `output_analysis.py`, `plots.py`, `app.py`).
   - Common Random Numbers (CRN) via `np.random.SeedSequence` child streams; automated `pytest` verification suite.
6. **Verification & Validation Chapter** *(~3 pages)*
   - Deterministic 6-step RPT check (`825 min = 815 RPT + 10 setup`), 120-step route completion, Little's Law conservation, Welch moving-average warm-up justification (`01_wip_warmup_timeseries.png`).
   - Validation against published NIST Mini-Fab targets (`03_validation_real_vs_sim.png`) and bottleneck identification (`Lithography`).
7. **Scenario Experiments & Sensitivity Analysis** *(~2.5 pages)*
   - 30 replications × 180 simulated days across `FIFO_Baseline`, `SPT`, `EDD`, `CR`, `CONWIP_EDD`, and `High_Breakdown_Stress`.
   - CONWIP WIP cap trade-off sweep (`05_conwip_tradeoff_curve.png`) and breakdown frequency stress test (`06_breakdown_sensitivity.png`).
8. **Statistical Output Analysis (Ch. 8)** *(~2 pages)*
   - 95% confidence intervals, required replication sizing, CRN paired *t*-tests vs. `FIFO_Baseline` (`outputs/paired_ttests_vs_fifo.csv`), and quadratic OLS response surface (`04_dispatching_ct_otd_ci.png`).
9. **Decision Recommendation & Limitations** *(~1.5 pages)*
   - Recommended policy (`EDD` or `CONWIP_EDD` cap ~95 lots), expected OTD & Cycle Time gains, cost/risk trade-offs, and model limitations (e.g., no AMHS OHT transport delay or critical Q-time constraints modeled explicitly).

---

## 12-Minute Presentation Slide Order (Slide 19)

1. **Real System & Decision:** Re-entrant wafer fab bottleneck, dispatching & lot-release decisions.
2. **Data & Input Modeling:** Mini-Fab / SEMATECH / CoJoSim sources + Ch. 3 GoF results.
3. **Model Diagram:** Parameterized Event Graph (`docs/peg_diagram.md`).
4. **Implementation:** Modular Python PEG engine + CRN + `pytest` verification.
5. **Validation vs. Real Data:** Mini-Fab 95% CI vs. published target + Welch warm-up curve.
6. **Scenarios & Live Demo (~2 min):** `streamlit run app.py` showing live `FIFO` vs `EDD` vs `CONWIP`.
7. **Recommendation:** Adopt `EDD` + `CONWIP` cap for OTD stability and WIP control.
8. **Limits & Lessons:** Data assumptions, next-step AMHS/Q-time extensions, teamwork lessons.
