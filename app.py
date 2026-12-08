"""Interactive Streamlit dashboard for Group 3: Semiconductor Wafer Fab Simulation."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from src.dispatching import VALID_RULES, run_fab_simulation
from src.fab_config import build_minifab_config, build_scaled_fab_config


OUTPUTS_DIR = Path("outputs")
PLOTS_DIR = OUTPUTS_DIR / "plots"

st.set_page_config(
    page_title="Group 3: Semiconductor Wafer Fab DES",
    page_icon="🔬",
    layout="wide",
)

st.title("Semiconductor Wafer Fab — Discrete-Event Simulation")
st.caption(
    "Group 3 | Parameterized Event Graph (Ch. 5.5) | Calibrated on NIST Mini-Fab, SEMATECH, CoJoSim & SMT2020"
)

tab_results, tab_live, tab_peg = st.tabs(
    ["📊 Study Results & Plots", "⚡ Live What-If Simulator", "🧩 PEG Model & Data"]
)

with tab_results:
    summary_path = OUTPUTS_DIR / "scenario_comparison.csv"
    if not summary_path.exists():
        st.info(
            "Pre-computed outputs not found in `outputs/`. Run `python run_all.py --mode quick` "
            "(or `python run_all.py` for full 30 replications) in your terminal to generate all tables and plots."
        )
    else:
        st.subheader("Scenario Comparison Table (Mean & 95% CI Half-Width)")
        summary_df = pd.read_csv(summary_path)
        st.dataframe(summary_df, use_container_width=True)

        col1, col2 = st.columns(2)
        with col1:
            ttest_path = OUTPUTS_DIR / "paired_ttests_vs_fifo.csv"
            if ttest_path.exists():
                st.subheader("CRN Paired t-Tests vs. FIFO Baseline")
                st.dataframe(pd.read_csv(ttest_path), use_container_width=True)
        with col2:
            val_path = OUTPUTS_DIR / "validation_summary.json"
            if val_path.exists():
                st.subheader("Mini-Fab Benchmark Validation")
                val_data = json.loads(val_path.read_text(encoding="utf-8"))
                st.json(val_data)

        st.subheader("Generated Figures (6+ Required Plots)")
        plot_files = sorted(PLOTS_DIR.glob("*.png"))
        for i in range(0, len(plot_files), 2):
            cols = st.columns(2)
            for col, img_path in zip(cols, plot_files[i : i + 2]):
                col.image(str(img_path), caption=img_path.name, use_container_width=True)

        fit_path = OUTPUTS_DIR / "fitted_distributions.csv"
        if fit_path.exists():
            with st.expander("Ch. 3 Input Distribution Fitting & Goodness-of-Fit Diagnostics"):
                st.dataframe(pd.read_csv(fit_path), use_container_width=True)

with tab_live:
    st.subheader("Interactive Single-Replication What-If Explorer")
    c1, c2, c3 = st.columns(3)
    with c1:
        model_choice = st.selectbox("Fab Model", ["120-Step Scaled Fab", "6-Step Mini-Fab"])
        rule_choice = st.selectbox("Dispatching Rule", VALID_RULES, index=2)
    with c2:
        release_choice = st.selectbox("Lot Release Policy", ["open", "conwip"])
        conwip_cap = st.slider("CONWIP WIP Cap (lots)", min_value=10, max_value=160, value=95, step=5)
    with c3:
        bd_scale = st.slider("Breakdown Frequency Scale", min_value=0.0, max_value=2.5, value=1.0, step=0.25)
        horizon_days = st.slider("Simulated Horizon (days)", min_value=30, max_value=180, value=60, step=15)
        seed = int(st.number_input("Random Seed", min_value=1, max_value=99999, value=5000))

    if st.button("Run Live Simulation", type="primary"):
        with st.spinner("Running Parameterized Event Graph simulation..."):
            warmup = min(10.0, horizon_days * 0.15)
            if model_choice == "6-Step Mini-Fab":
                cfg = build_minifab_config(
                    stochastic=True,
                    horizon_days=float(horizon_days),
                    warmup_days=warmup,
                    enable_breakdowns=bd_scale > 0.0,
                )
            else:
                cfg = build_scaled_fab_config(
                    stochastic=True,
                    horizon_days=float(horizon_days),
                    warmup_days=warmup,
                    enable_breakdowns=bd_scale > 0.0,
                    breakdown_rate_scale=bd_scale,
                )
            res = run_fab_simulation(
                cfg,
                seed=seed,
                dispatch_rule=rule_choice,
                lot_release_policy=release_choice,
                conwip_cap=conwip_cap if release_choice == "conwip" else None,
            )

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Mean Cycle Time", f"{res.mean_cycle_time_hours:.2f} h")
        m2.metric("Mean WIP", f"{res.mean_wip:.1f} lots")
        m3.metric("On-Time Delivery", f"{res.on_time_delivery_rate * 100:.1f}%")
        m4.metric(f"Bottleneck ({res.bottleneck_workstation})", f"{res.bottleneck_utilization * 100:.1f}%")

        daily_df = pd.DataFrame(res.daily_series)
        if not daily_df.empty:
            st.line_chart(daily_df.set_index("day")[["wip", "completed_today"]])

with tab_peg:
    st.subheader("Parameterized Event Graph (PEG) Formalism & Sources")
    peg_md = Path("docs/peg_diagram.md")
    if peg_md.exists():
        st.markdown(peg_md.read_text(encoding="utf-8"))
    data_md = Path("data/README.md")
    if data_md.exists():
        with st.expander("Data Sources, Licenses & Quality Notes"):
            st.markdown(data_md.read_text(encoding="utf-8"))
