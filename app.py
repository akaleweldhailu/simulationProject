"""Interactive Streamlit dashboard for Group 3: Semiconductor Wafer Fab Simulation.

Run from anywhere with:  streamlit run app.py
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from src.dispatching import VALID_RULES, run_fab_simulation
from src.fab_config import build_minifab_config, build_scaled_fab_config

ROOT = Path(__file__).resolve().parent
OUTPUTS_DIR = ROOT / "outputs"
PLOTS_DIR = OUTPUTS_DIR / "plots"
REQUIRED_REPS = 30

st.set_page_config(
    page_title="Group 3: Semiconductor Wafer Fab DES",
    page_icon="🔬",
    layout="wide",
)


# --------------------------------------------------------------------------- helpers
def _stretch(fn, *args, **kwargs):
    """Call a Streamlit widget full-width on both old and new Streamlit versions."""
    try:
        return fn(*args, width="stretch", **kwargs)
    except Exception:  # older Streamlit: width only accepts ints
        return fn(*args, use_container_width=True, **kwargs)


def _table(df: pd.DataFrame, column_config: dict | None = None) -> None:
    _stretch(st.dataframe, df, hide_index=True, column_config=column_config or {})


SCENARIO_LABELS = {
    "scenario": "Scenario",
    "n_reps": "Reps",
    "ct_mean_h": "Cycle time (h)",
    "ct_ci95_hw_h": "CT ±95% CI (h)",
    "wip_mean": "WIP (lots)",
    "wip_ci95_hw": "WIP ±95% CI",
    "otd_mean_pct": "On-time (%)",
    "otd_ci95_hw_pct": "OTD ±95% CI (pts)",
    "bn_util_pct": "Litho util. (%)",
    "throughput_lots_day": "Throughput (lots/day)",
    "ct_delta_vs_base_pct": "CT vs FIFO (%)",
    "otd_delta_vs_base_pts": "OTD vs FIFO (pts)",
}


def _scenario_config(df: pd.DataFrame) -> dict:
    cfg: dict = {}
    for col in df.columns:
        label = SCENARIO_LABELS.get(col, col)
        if col == "scenario":
            cfg[col] = st.column_config.TextColumn(label, width="medium")
        elif col == "n_reps":
            cfg[col] = st.column_config.NumberColumn(label, format="%d")
        else:
            cfg[col] = st.column_config.NumberColumn(label, format="%.2f")
    return cfg


def _line_with_warmup(df: pd.DataFrame, y: str, y_title: str, warmup_day: float) -> alt.Chart:
    base = alt.Chart(df).mark_line().encode(
        x=alt.X("day:Q", title="Simulated day"),
        y=alt.Y(f"{y}:Q", title=y_title),
        tooltip=["day", y],
    )
    rule_df = pd.DataFrame({"day": [warmup_day], "label": ["end of warm-up"]})
    rule = alt.Chart(rule_df).mark_rule(strokeDash=[5, 4], color="#e45756").encode(x="day:Q")
    text = (
        alt.Chart(rule_df)
        .mark_text(align="left", dx=4, dy=12, color="#e45756", baseline="top")
        .encode(x="day:Q", y=alt.value(0), text="label:N")
    )
    return (base + rule + text).properties(height=260)


# --------------------------------------------------------------------------- header
st.title("Semiconductor Wafer Fab — Discrete-Event Simulation")
st.caption(
    "Group 3 | Parameterized Event Graph (Ch. 5.5) | Parameters from the NIST Mini-Fab, "
    "SEMATECH, CoJoSim & SMT2020 benchmarks (observation data is synthetic, fitted to published values)"
)

tab_results, tab_live, tab_peg = st.tabs(
    ["📊 Study Results & Plots", "⚡ Live What-If Simulator", "🧩 PEG Model & Data"]
)

# --------------------------------------------------------------------------- results
with tab_results:
    summary_path = OUTPUTS_DIR / "scenario_comparison.csv"
    if not summary_path.exists():
        st.info(
            "Pre-computed outputs not found in `outputs/`. Run `python run_all.py --mode quick` "
            "(or `python run_all.py` for the full 30 replications) in your terminal."
        )
    else:
        summary_df = pd.read_csv(summary_path)
        n_reps = int(summary_df["n_reps"].min()) if "n_reps" in summary_df else 0
        if n_reps < REQUIRED_REPS:
            st.warning(
                f"These tables come from **{n_reps} replications** (quick mode). "
                f"Run `python run_all.py` to regenerate the full {REQUIRED_REPS}-replication study "
                "before using these numbers in the report."
            )
        else:
            st.success(f"Full study: {n_reps} replications per scenario, 95% confidence intervals.")

        st.subheader("Scenario comparison (mean and 95% CI half-width)")
        _table(summary_df, _scenario_config(summary_df))
        st.caption(
            "CI half-widths on percentages can extend past 100% when the number of replications "
            "is small; they shrink as replications increase."
        )

        col1, col2 = st.columns(2)
        with col1:
            ttest_path = OUTPUTS_DIR / "paired_ttests_vs_fifo.csv"
            if ttest_path.exists():
                st.subheader("CRN paired t-tests vs. FIFO")
                tt = pd.read_csv(ttest_path)
                metric = st.selectbox("Metric", sorted(tt["metric"].unique()), key="tt_metric")
                tt = tt[tt["metric"] == metric].drop(columns=["metric", "baseline"])
                tt = tt.round(4)
                _table(tt)
                st.caption("`significant = True` means p < 0.05 for the paired difference against FIFO.")
        with col2:
            val_path = OUTPUTS_DIR / "validation_summary.json"
            if val_path.exists():
                st.subheader("Mini-Fab benchmark validation")
                v = json.loads(val_path.read_text(encoding="utf-8"))
                lo, hi = v["published_ct_range_hours"]
                ci_lo, ci_hi = v["simulated_ct_95ci_hours"]
                a, b = st.columns(2)
                a.metric(
                    "Simulated cycle time",
                    f"{v['simulated_ct_mean_hours']:.2f} h",
                    help=f"95% CI [{ci_lo:.2f}, {ci_hi:.2f}] h over {v['n_replications']} replications",
                )
                b.metric("Published range", f"{lo:.0f}–{hi:.0f} h")
                ulo, uhi = v["published_bn_util_range"]
                c, d = st.columns(2)
                c.metric(f"{v['simulated_bn_mode']} utilization", f"{v['simulated_litho_util_mean'] * 100:.1f}%")
                d.metric("Published range", f"{ulo * 100:.0f}–{uhi * 100:.0f}%")
                st.write(
                    ("✅" if v["ct_within_published_range"] else "❌")
                    + " cycle time within published range  \n"
                    + ("✅" if v["util_within_published_range"] else "❌")
                    + " bottleneck utilization within published range  \n"
                    + ("✅" if v["simulated_bn_mode"] == v["published_bn"] else "❌")
                    + f" bottleneck is {v['published_bn']}  \n"
                    + f"ℹ️ Welch warm-up recommendation: {v['welch_recommended_warmup_days']} days  \n"
                    + f"ℹ️ t-test vs. range midpoint: t = {v['ttest_vs_midpoint_stat']}, "
                    + f"p = {v['ttest_vs_midpoint_pvalue']} (a small p means the mean differs from the midpoint)"
                )
                with st.expander("Raw validation JSON"):
                    st.json(v)

        st.subheader("Generated figures")
        plot_files = sorted(PLOTS_DIR.glob("*.png"))
        for i in range(0, len(plot_files), 2):
            cols = st.columns(2)
            for col, img_path in zip(cols, plot_files[i : i + 2]):
                _stretch(col.image, str(img_path), caption=img_path.name)

        fit_path = OUTPUTS_DIR / "fitted_distributions.csv"
        if fit_path.exists():
            with st.expander("Ch. 3 input-distribution fitting and goodness-of-fit diagnostics"):
                _table(pd.read_csv(fit_path))

# --------------------------------------------------------------------------- live
with tab_live:
    st.subheader("Interactive single-replication what-if explorer")
    c1, c2, c3 = st.columns(3)
    with c1:
        model_choice = st.selectbox("Fab Model", ["120-Step Scaled Fab", "6-Step Mini-Fab"])
        rule_choice = st.selectbox("Dispatching Rule", VALID_RULES, index=0)
    with c2:
        release_choice = st.selectbox("Lot Release Policy", ["open", "conwip"])
        conwip_cap = st.slider(
            "CONWIP WIP Cap (lots)",
            min_value=10,
            max_value=160,
            value=95,
            step=5,
            disabled=release_choice != "conwip",
            help="Only used when the release policy is 'conwip'.",
        )
    with c3:
        bd_scale = st.slider(
            "Breakdown Frequency Scale",
            min_value=0.0,
            max_value=2.5,
            value=1.0,
            step=0.25,
            help="0 = no breakdowns; 2 = breakdowns twice as frequent.",
        )
        horizon_days = st.slider("Simulated Horizon (days)", min_value=30, max_value=180, value=60, step=15)
        seed = int(st.number_input("Random Seed", min_value=1, max_value=99999, value=5000))

    if st.button("Run Live Simulation", type="primary"):
        warmup = min(10.0, horizon_days * 0.15)
        try:
            with st.spinner("Running Parameterized Event Graph simulation..."):
                if model_choice == "6-Step Mini-Fab":
                    cfg = build_minifab_config(
                        stochastic=True,
                        horizon_days=float(horizon_days),
                        warmup_days=warmup,
                        enable_breakdowns=bd_scale > 0.0,
                    )
                    if bd_scale > 0.0:
                        cfg = dataclasses.replace(cfg, breakdown_rate_scale=bd_scale)
                else:
                    cfg = build_scaled_fab_config(
                        stochastic=True,
                        horizon_days=float(horizon_days),
                        warmup_days=warmup,
                        enable_breakdowns=bd_scale > 0.0,
                        breakdown_rate_scale=max(bd_scale, 1e-6),
                    )
                res = run_fab_simulation(
                    cfg,
                    seed=seed,
                    dispatch_rule=rule_choice,
                    lot_release_policy=release_choice,
                    conwip_cap=conwip_cap if release_choice == "conwip" else None,
                )
            st.session_state["live"] = {
                "res": res,
                "warmup": warmup,
                "label": (
                    f"{model_choice} · {rule_choice} · {release_choice}"
                    + (f" (cap {conwip_cap})" if release_choice == "conwip" else "")
                    + f" · breakdown ×{bd_scale:g} · {horizon_days} days · seed {seed}"
                ),
            }
        except Exception as exc:  # show the error instead of a stack trace
            st.session_state.pop("live", None)
            st.error(f"Simulation failed: {exc}")

    live = st.session_state.get("live")
    if live:
        res, warmup = live["res"], live["warmup"]
        st.caption(f"Last run: {live['label']}. KPIs exclude the first {warmup:.1f} warm-up days.")

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Mean Cycle Time", f"{res.mean_cycle_time_hours:.2f} h")
        m2.metric("Mean WIP", f"{res.mean_wip:.1f} lots")
        m3.metric("On-Time Delivery", f"{res.on_time_delivery_rate * 100:.1f}%")
        m4.metric(f"Bottleneck ({res.bottleneck_workstation})", f"{res.bottleneck_utilization * 100:.1f}%")

        m5, m6, m7, m8 = st.columns(4)
        m5.metric("P95 Cycle Time", f"{res.p95_cycle_time_hours:.2f} h")
        m6.metric("Throughput", f"{res.throughput_lots_per_day:.1f} lots/day")
        m7.metric("Lots completed (post warm-up)", f"{res.post_warmup_completed}")
        m8.metric("Lots arrived", f"{res.total_arrivals}")

        daily_df = pd.DataFrame(res.daily_series)
        if daily_df.empty:
            st.info("Horizon too short to record daily samples.")
        else:
            g1, g2 = st.columns(2)
            with g1:
                st.markdown("**Work in process over time**")
                _stretch(st.altair_chart, _line_with_warmup(daily_df, "wip", "WIP (lots)", warmup))
            with g2:
                st.markdown("**Lots completed per day**")
                _stretch(
                    st.altair_chart,
                    _line_with_warmup(daily_df, "completed_today", "Completed lots / day", warmup),
                )

        util_df = pd.DataFrame(
            {
                "Tool group": list(res.workstation_utilization.keys()),
                "Utilization (%)": [v * 100 for v in res.workstation_utilization.values()],
            }
        ).set_index("Tool group")
        st.markdown("**Utilization by tool group**")
        st.bar_chart(util_df)
        st.caption("Single replication: one random sample, no confidence interval. See the Study tab for 30-replication results.")
    else:
        st.info("Choose settings and press **Run Live Simulation**.")

# --------------------------------------------------------------------------- PEG
with tab_peg:
    st.subheader("Parameterized Event Graph (PEG) formalism and sources")
    peg_md = ROOT / "docs" / "peg_diagram.md"
    if peg_md.exists():
        st.caption("Tip: use the fullscreen icon on the diagram to read the edge labels.")
        st.markdown(peg_md.read_text(encoding="utf-8"))
        st.caption(
            "Implementation note: START_SERVICE is executed inline by the dispatcher inside the "
            "ENTER_QUEUE, FINISH_SERVICE, REPAIR_DONE, PM_END and BATCH_TIMEOUT handlers "
            "(a zero-delay edge in the event graph)."
        )
    data_md = ROOT / "data" / "README.md"
    if data_md.exists():
        with st.expander("Data sources, licenses and quality notes"):
            st.markdown(data_md.read_text(encoding="utf-8"))
