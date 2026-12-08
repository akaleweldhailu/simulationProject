# Conceptual Model: Parameterized Event Graph (PEG)

Based on Choi & Kang (*Modeling and Simulation of Discrete-Event Systems*, Ch. 5.5), the wafer fab is modeled as a **Parameterized Event Graph (PEG)** where edges carry entity/resource parameters `(lot_id, ws_name, step_idx, machine_id, token)`.

## 1. System Boundaries, Entities, and Resources

- **Entities:** Wafer lots (`Lot`) belonging to 3 product families (`Logic_A` 45%, `Memory_B` 35%, `Analog_C` 20%), each traversing a **120-step re-entrant route** (20 mask layers × 6 core fab operations).
- **Resources (Tool Groups):**
  - `Diffusion` (44 batch furnaces, batch size 2–3 lots, load/unload times, scheduled PM)
  - `Ion_Implant` (18 discrete tools, subject to unscheduled breakdowns MTBF/MTTR + PM)
  - `Lithography` (13 discrete bottleneck steppers, sequence-dependent setup times, breakdowns + PM)
- **Performance Measures (KPIs):** Mean & P95 Cycle Time (hours), Mean WIP (lots), Bottleneck & Tool-Group Utilization (%), On-Time Delivery Rate (%), and Throughput (lots/day).

## 2. Parameterized Event Graph Diagram

```mermaid
flowchart LR
    INIT(["RUN / INIT"]) -->|"t = t_arr"| ARR(["ARRIVAL()"])
    INIT -->|"t = TTF_m"| BD(["BREAKDOWN(m)"])
    INIT -->|"t = stagger_m"| PMS(["PM_START(m)"])

    ARR -->|"open or WIP < cap"| EQ(["ENTER_QUEUE(lot, ws, k)"])
    ARR -->|"t + IA"| ARR

    EQ -->|"idle m & batch ready"| SS(["START_SERVICE(m, lots, k)"])
    EQ -->|"batch wait & !armed"| BT(["BATCH_TIMEOUT(ws, b_seq)"])
    BT -->|"force partial batch"| SS

    SS -->|"t_setup + t_proc"| FS(["FINISH_SERVICE(m, lots, k, tok)"])

    FS -->|"k + 1 < 120"| EQ
    FS -->|"k + 1 == 120 & CONWIP backlog"| EQ
    FS -->|"queue non-empty & !pm_pending"| SS
    FS -->|"pm_pending"| PMS

    BD -->|"TTR_m"| RD(["REPAIR_DONE(m)"])
    RD -->|"preempted job"| FS
    RD -->|"idle & queue non-empty"| SS
    RD -->|"TTF_m"| BD

    PMS -->|"idle"| PME(["PM_END(m)"])
    PME -->|"queue non-empty"| SS
    PME -->|"pm_interval"| PMS
```

## 3. State Variables

- `now`: Continuous simulation clock (minutes).
- `queues[ws]`: Ordered waiting list of `Lot` entities at workstation `ws`, ranked dynamically by dispatching rule (`FIFO`, `SPT`, `EDD`, or `CR`).
- `machines[m]`: Machine state flags (`busy`, `down`, `in_pm`), `last_product`, `last_operation`, and `active_tokens[m]` (cancels stale pre-breakdown `FINISH_SERVICE` events).
- `active_wip`, `release_backlog`: Current fab WIP and CONWIP release gate queue.
