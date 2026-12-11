# Results Summary (30 Replications, 180 Simulated Days, 120 Steps/Lot)

All outputs were generated with `due_date_allowance_factor = 1.35` (calibrated via `scripts/calibrate_due_date.py` for ~82% FIFO baseline OTD) and `batch_wait_timeout_min = 45.0` for the 120-step scaled fab, with a 20-day warm-up truncation and Common Random Numbers (CRN, seeds `5000–5029`).

## 1. Main Scenario Comparison (`outputs/scenario_comparison.csv`)

| Scenario | $n$ | Mean CT (h) ± 95% CI | Mean WIP (lots) ± 95% CI | OTD (%) ± 95% CI | Litho Util. (%) | Throughput (lots/day) | CT vs. FIFO (%) | OTD vs. FIFO (pts) |
| --- | ---: | --- | --- | --- | ---: | ---: | ---: | ---: |
| `FIFO_Baseline` | 30 | `87.419 ± 0.662` | `93.57 ± 1.10` | `82.68 ± 3.20` | 87.04 | 25.669 | 0.00% | 0.00 |
| `SPT` | 30 | `87.047 ± 0.594` | `93.17 ± 1.04` | `82.87 ± 0.39` | 87.03 | 25.672 | -0.43% | +0.19 |
| `EDD` | 30 | **`83.448 ± 0.375`** | `89.31 ± 0.79` | **`93.38 ± 1.86`** | 87.02 | 25.676 | **-4.54%** | **+10.70** |
| `CR` | 30 | `85.409 ± 0.388` | `91.41 ± 0.82` | `78.84 ± 3.09` | 87.03 | 25.673 | -2.30% | -3.84 |
| `CONWIP_EDD` (`cap=95`) | 30 | `84.715 ± 0.635` | **`87.77 ± 0.50`** | `86.35 ± 3.24` | 87.02 | 25.674 | -3.09% | +3.67 |
| `High_Breakdown_Stress` (`2x`) | 30 | `94.325 ± 1.575` | `100.99 ± 2.12` | `57.16 ± 4.38` | 87.02 | 25.656 | +7.90% | -25.52 |

## 2. CRN Paired *t*-Tests vs. `FIFO_Baseline` (`n_pairs = 30`, $\alpha = 0.05$)

From `outputs/paired_ttests_vs_fifo.csv`:

- **Cycle Time (`mean_cycle_time_hours`):** **All 5 comparisons are statistically significant**:
  - `EDD`: `-3.9717 h` (`t = -26.8626, p = 0.0`)
  - `CONWIP_EDD`: `-2.7047 h` (`t = -24.3270, p = 0.0`)
  - `CR`: `-2.0101 h` (`t = -11.1773, p = 0.0`)
  - `SPT`: `-0.3728 h` (`t = -4.6571, p = 0.000066`)
  - `High_Breakdown_Stress`: `+6.9052 h` (`t = 13.8107, p = 0.0`)
- **Mean WIP (`mean_wip`):** **All 5 comparisons are statistically significant** (`EDD` `-4.26` lots, `CONWIP_EDD` `-5.80` lots, `CR` `-2.16` lots, `SPT` `-0.40` lots, `High_Breakdown_Stress` `+7.42` lots; all `p <= 0.000075`).
- **On-Time Delivery (`on_time_delivery_rate`):** **4 of 5 comparisons are statistically significant**:
  - `EDD`: **`+10.70 pts` (`t = 13.8269, p = 0.0`)** — significant improvement
  - `CONWIP_EDD`: **`+3.67 pts` (`t = 6.0628, p = 0.000001`)** — significant improvement
  - `CR`: `-3.84 pts` (`t = -9.9909, p = 0.0`) — significant degradation
  - `High_Breakdown_Stress`: `-25.52 pts` (`t = -20.8251, p = 0.0`) — significant degradation
  - `SPT`: `+0.19 pts` (`t = 0.1277, p = 0.899295`) — **not significant**
- **Throughput (`throughput_lots_per_day`):** **None are statistically significant** (`p >= 0.3019`), confirming all policies serve the same steady-state arrival stream (`~25.67 lots/day`) without starving the bottleneck.

## 3. 30-Replication Sensitivity Sweeps & OLS Response Surfaces

- **CONWIP WIP Cap Sweep (`outputs/conwip_sensitivity.csv`, 30 reps each):**
  - Tight caps (`75`, `85`) starve `Lithography` (`75.87%` / `85.16%` util) and cause backlog cycle time to spike (`378.64 h` / `143.41 h`; OTD `0.02%` / `11.23%`).
  - Caps at `105–120` match `Open_Release` throughput (`25.71 lots/day`) and CT (`83.72 h`) while capping WIP variance (`±0.83–1.02` vs `±1.13`).
- **Breakdown Sensitivity Sweep (`outputs/breakdown_sensitivity.csv`, 30 reps each):**
  - Moving from `0.0x` to `2.5x` breakdowns increases `FIFO` CT from `83.66 h` to `101.79 h` and drops OTD from `96.37%` to `39.80%`. Under `EDD`, CT rises from `80.34 h` to `93.06 h` and OTD stays at `59.20%` (`+19.40 pts` above `FIFO` at `2.5x`).
- **Quadratic OLS Response Surfaces (`outputs/response_surface.csv`):**
  - `ct_vs_conwip_cap`: $R^2 = 0.9319$ ($n = 5$)
  - `ct_vs_breakdown_scale_FIFO`: $R^2 = 0.9968$ ($n = 6$, quadratic term `2.4929`, $p = 0.0046$)
  - `ct_vs_breakdown_scale_EDD`: $R^2 = 0.9980$ ($n = 6$, quadratic term `1.3886`, $p = 0.0046$)
