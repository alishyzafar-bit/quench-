import streamlit as st
import numpy as np
import pandas as pd
import plotly.graph_objects as go

from thermal_solver_1d import solve_1d_thermal_engine, recommended_sim_time
from metallurgy_solver_1d import (
    calculate_pags,
    calculate_critical_temps,
    simulate_phase_transformations,
    predict_radial_hardness,
)
from jominy_calibration import calculate_ideal_diameter_DI, predict_jominy_curve, validation_summary
from industrial_features import (
    AISI_TOLERANCE_BANDS,
    calculate_tempered_hardness,
    assess_quench_crack_risk,
    compute_chemistry_hardenability_band,
    generate_compliance_report,
)

st.set_page_config(
    page_title="QuenchIQ Quench Simulator",
    page_icon="🔥",
    layout="wide"
)

# Custom Industrial Steel Theme Styling
st.markdown("""
    <style>
    .main { background-color: #0f172a; color: #f8fafc; }
    div[data-testid="stMetricValue"] { font-size: 1.6rem; font-weight: 700; color: #38bdf8; }
    div[data-testid="stMetricLabel"] { font-size: 0.9rem; color: #94a3b8; }
    .stTabs [data-baseweb="tab-list"] { gap: 8px; }
    .stTabs [data-baseweb="tab"] {
        background-color: #1e293b;
        border-radius: 6px 6px 0px 0px;
        padding: 8px 16px;
        color: #cbd5e1;
    }
    .stTabs [aria-selected="true"] {
        background-color: #0284c7;
        color: white;
        font-weight: bold;
    }
    </style>
""", unsafe_allow_html=True)

st.title("QuenchIQ — Quench & Temper Simulator")
st.caption("1D radial finite-difference solver • JMAK/Scheil + Koistinen-Marburger kinetics • ASTM A255-style Jominy • Educational screening tool")
_val = validation_summary()
st.info(
    f"Screening model, not a certified design tool. Jominy fit error vs. {_val['n_grades']} benchmark grades: "
    f"RMSE {_val['overall_rmse']:.1f} HRC (max {_val['max_abs_error']:.1f} HRC). "
    "Confirm with measured hardness before any production decision."
)

# =====================================================================
# SIDEBAR INPUTS
# =====================================================================
st.sidebar.header("1. Material & Chemistry")
grade = st.sidebar.selectbox("Select Alloy Grade", list(AISI_TOLERANCE_BANDS.keys()), index=0)
chem_mode = st.sidebar.radio("Chemistry Specification", ["Nominal", "Custom Composition"])

default_comp = AISI_TOLERANCE_BANDS[grade]["nom"]
if chem_mode == "Custom Composition":
    c_val = st.sidebar.slider("Carbon (C %)", 0.15, 0.80, float(default_comp["C"]), 0.01)
    mn_val = st.sidebar.slider("Manganese (Mn %)", 0.30, 1.80, float(default_comp["Mn"]), 0.05)
    si_val = st.sidebar.slider("Silicon (Si %)", 0.10, 1.00, float(default_comp["Si"]), 0.05)
    cr_val = st.sidebar.slider("Chromium (Cr %)", 0.00, 2.50, float(default_comp["Cr"]), 0.05)
    ni_val = st.sidebar.slider("Nickel (Ni %)", 0.00, 3.50, float(default_comp["Ni"]), 0.05)
    mo_val = st.sidebar.slider("Molybdenum (Mo %)", 0.00, 1.00, float(default_comp["Mo"]), 0.02)
    comp = {'C': c_val, 'Mn': mn_val, 'Si': si_val, 'Cr': cr_val, 'Ni': ni_val, 'Mo': mo_val}
else:
    comp = default_comp.copy()

st.sidebar.header("2. Geometry & Austenitizing")
dia_mm = st.sidebar.slider("Bar Diameter (mm)", 10.0, 150.0, 50.0, 5.0)
T_aust = st.sidebar.slider("Austenitizing Temp (°C)", 780.0, 950.0, 850.0, 5.0)
soak_min = st.sidebar.slider("Soak Time (minutes)", 10.0, 120.0, 30.0, 5.0)

st.sidebar.header("3. Quenching Parameters")
medium = st.sidebar.selectbox("Quench Medium", ["oil", "polymer", "water"], index=0)
agitation = st.sidebar.slider("Agitation Intensity", 0.5, 2.0, 1.0, 0.1)
T_fluid = st.sidebar.slider("Bath Temperature (°C)", 20.0, 80.0, 30.0, 5.0)

st.sidebar.header("4. Tempering Cycle")
apply_temper = st.sidebar.checkbox("Enable Post-Quench Tempering", value=True)
T_temper = st.sidebar.slider("Tempering Temp (°C)", 150.0, 680.0, 520.0, 10.0, disabled=not apply_temper)
t_temper = st.sidebar.slider("Tempering Time (hours)", 0.5, 8.0, 2.0, 0.5, disabled=not apply_temper)

# =====================================================================
# RUN 4-PHASE SIMULATION ENGINE
# =====================================================================
radius_m = (dia_mm / 2.0) / 1000.0
sim_time = recommended_sim_time(dia_mm, medium, agitation)   # long enough for the core to cool fully
dt_sim = max(0.05, sim_time / 6000.0)


@st.cache_data(show_spinner="Running quench simulation...")
def run_simulation(comp_items, dia_mm, T_aust, soak_min, medium, agitation, T_fluid,
                   apply_temper, T_temper, t_temper, sim_time, dt_sim):
    comp = dict(comp_items)
    radius_m = (dia_mm / 2.0) / 1000.0
    d_gamma, astm_G = calculate_pags(T_aust, soak_min)
    crit = calculate_critical_temps(comp, d_gamma)
    DI_inch, DI_mm = calculate_ideal_diameter_DI(comp, astm_G)
    t_arr, r_arr, T_hist = solve_1d_thermal_engine(
        radius_m=radius_m, T_initial=T_aust, T_fluid=T_fluid, medium=medium, agitation=agitation,
        Ms=crit["Ms"], total_time=sim_time, dt=dt_sim, n_nodes=31,
    )
    phases = simulate_phase_transformations(t_arr, T_hist, comp, T_aust_C=T_aust, soak_time_min=soak_min)
    hrc_aq = predict_radial_hardness(t_arr, T_hist, phases, comp)
    if apply_temper:
        hrc_final, hjp = calculate_tempered_hardness(hrc_aq, phases, comp, T_temper_C=T_temper, time_hours=t_temper)
    else:
        hrc_final, hjp = hrc_aq.copy(), 0.0
    risk = assess_quench_crack_risk(t_arr, T_hist, phases, comp, medium=medium, agitation=agitation)
    jominy = predict_jominy_curve(comp, T_aust_C=T_aust, soak_time_min=soak_min)
    return d_gamma, astm_G, crit, DI_inch, DI_mm, t_arr, r_arr, T_hist, phases, hrc_aq, hrc_final, hjp, risk, jominy


(d_gamma, astm_G, crit, DI_inch, DI_mm, t_arr, r_arr, T_hist, phases,
 hrc_aq, hrc_final, hjp, risk_data, jominy_data) = run_simulation(
    tuple(sorted(comp.items())), dia_mm, T_aust, soak_min, medium, agitation, T_fluid,
    apply_temper, T_temper, t_temper, sim_time, dt_sim,
)
r_mm = r_arr * 1000.0

if T_hist[-1, 0] > 200.0:
    st.warning(f"Core is still {T_hist[-1, 0]:.0f} °C at the end of the simulated window; results for large sections are incomplete.")

# =====================================================================
# TOP KPI METRICS
# =====================================================================
col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Surface Hardness", f"{hrc_final[-1]:.1f} HRC", f"AQ: {hrc_aq[-1]:.1f} HRC")
col2.metric("Core Hardness", f"{hrc_final[0]:.1f} HRC", f"AQ: {hrc_aq[0]:.1f} HRC")
col3.metric("Ideal Diameter (DI)", f"{DI_inch:.2f} in", f"{DI_mm:.1f} mm")
col4.metric("Ms / PAGS", f"{crit['Ms']:.0f} °C", f"{d_gamma:.1f} µm (G={astm_G:.1f})")
col5.metric("Crack Risk Index", f"{risk_data['crack_risk_score']:.0f} / 100", f"ΔTmax: {risk_data['max_delta_T_C']:.0f}°C")

if risk_data["crack_risk_score"] >= 65:
    st.error(f"Warning: {risk_data['risk_level']}")
elif risk_data["crack_risk_score"] >= 35:
    st.warning(f"Note: {risk_data['risk_level']}")
else:
    st.success(f"Status: {risk_data['risk_level']}")

# =====================================================================
# INTERACTIVE CHARTS (6 TABS)
# =====================================================================
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "📉 1D Cooling Curves",
    "🎯 Radial Hardness (U-Curve)",
    "🔬 Microstructure Profile",
    "📏 ASTM A255 Jominy Curve",
    "📋 Run Summary",
    "📚 Learn & Limits"
])

with tab1:
    fig_cool = go.Figure()
    fig_cool.add_trace(go.Scatter(x=t_arr, y=T_hist[:, -1], mode="lines", name="Surface (r = R)", line=dict(color="#ef4444", width=2.5)))
    fig_cool.add_trace(go.Scatter(x=t_arr, y=T_hist[:, len(r_arr)//2], mode="lines", name="Mid-Radius (r = 0.5R)", line=dict(color="#f59e0b", width=2)))
    fig_cool.add_trace(go.Scatter(x=t_arr, y=T_hist[:, 0], mode="lines", name="Core (r = 0)", line=dict(color="#38bdf8", width=2.5)))
    fig_cool.add_hline(y=crit["Ms"], line_dash="dash", line_color="#c084fc", annotation_text=f"Ms ({crit['Ms']:.0f}°C)")
    fig_cool.update_layout(
        title="Surface-to-Core Temperature History (1D Radial Crank-Nicolson)",
        xaxis_title="Time (seconds)",
        yaxis_title="Temperature (°C)",
        template="plotly_dark",
        height=450
    )
    st.plotly_chart(fig_cool, use_container_width=True)

with tab2:
    fig_hrc = go.Figure()
    fig_hrc.add_trace(go.Scatter(x=r_mm, y=hrc_aq, mode="lines+markers", name="As-Quenched HRC", line=dict(color="#f87171", dash="dot")))
    if apply_temper:
        fig_hrc.add_trace(go.Scatter(x=r_mm, y=hrc_final, mode="lines+markers", name=f"Tempered HRC ({T_temper:.0f}°C)", line=dict(color="#4ade80", width=3)))

    if chem_mode == "Nominal":
        with st.spinner("Computing AISI Min/Max Chemistry Hardenability Band..."):
            band = compute_chemistry_hardenability_band(grade, radius_m=radius_m, medium=medium, T_aust_C=T_aust, soak_min=soak_min, agitation=agitation, T_fluid=T_fluid)
            fig_hrc.add_trace(go.Scatter(x=band["max"]["r_mm"], y=band["max"]["HRC"], mode="lines", name="AISI Max Chemistry (AQ)", line=dict(color="rgba(148,163,184,0.5)")))
            fig_hrc.add_trace(go.Scatter(
                x=band["min"]["r_mm"], y=band["min"]["HRC"], mode="lines", name="AISI Min Chemistry (AQ)",
                fill="tonexty", fillcolor="rgba(148,163,184,0.18)", line=dict(color="rgba(148,163,184,0.5)")
            ))

    fig_hrc.update_layout(
        title="Radial Hardness Profile (0 mm = Core  --->  Surface)",
        xaxis_title="Radial Distance from Center (mm)",
        yaxis_title="Hardness (HRC)",
        yaxis=dict(range=[20, 68]),
        template="plotly_dark",
        height=450
    )
    st.plotly_chart(fig_hrc, use_container_width=True)

with tab3:
    fig_phase = go.Figure()
    fig_phase.add_trace(go.Scatter(x=r_mm, y=phases["X_martensite"]*100, stackgroup="one", name="Martensite (%)", line=dict(color="#3b82f6")))
    fig_phase.add_trace(go.Scatter(x=r_mm, y=phases["X_bainite"]*100, stackgroup="one", name="Bainite (%)", line=dict(color="#f59e0b")))
    fig_phase.add_trace(go.Scatter(x=r_mm, y=phases["X_fp"]*100, stackgroup="one", name="Ferrite + Pearlite (%)", line=dict(color="#10b981")))
    fig_phase.add_trace(go.Scatter(x=r_mm, y=phases["X_retained"]*100, stackgroup="one", name="Retained Austenite (%)", line=dict(color="#a855f7")))
    fig_phase.update_layout(
        title="Radial Microstructure Distribution (Core to Surface)",
        xaxis_title="Radial Distance from Center (mm)",
        yaxis_title="Phase Fraction (%)",
        yaxis=dict(range=[0, 100]),
        template="plotly_dark",
        height=450
    )
    st.plotly_chart(fig_phase, use_container_width=True)

with tab4:
    fig_jom = go.Figure()
    fig_jom.add_trace(go.Scatter(
        x=jominy_data["j_sixteenths"], y=jominy_data["HRC"], mode="lines+markers",
        name=f"{grade} Jominy Curve (DI={DI_inch:.2f}\")", line=dict(color="#38bdf8", width=3)
    ))
    fig_jom.update_layout(
        title="ASTM A255 Jominy End-Quench Hardenability Curve",
        xaxis_title="Distance from Quenched End (1/16 inch)",
        yaxis_title="Hardness (HRC)",
        yaxis=dict(range=[15, 68]),
        template="plotly_dark",
        height=450
    )
    st.plotly_chart(fig_jom, use_container_width=True)

with tab5:
    report_str = generate_compliance_report(
        grade, dia_mm, medium, T_aust, soak_min,
        T_temper if apply_temper else 25.0,
        t_temper if apply_temper else 0.0,
        hrc_aq, hrc_final, risk_data, DI_inch
    )
    st.text_area("Run summary (educational estimate)", report_str, height=360)
    st.download_button(
        label="📥 Download Run Summary (.txt)",
        data=report_str,
        file_name=f"QuenchIQ_Run_{grade.replace(' ', '_')}.txt",
        mime="text/plain"
    )

with tab6:
    st.subheader("Physics, scope and limits")
    st.markdown(
        r"""
* **1D radial solver.** Crank-Nicolson finite differences with temperature-dependent k(T), cp(T) and h(T). The numerical core temperature is checked against the analytic cylinder solution in the test-suite.
* **Boiling regimes.** The h(T) tables approximate vapor-blanket, nucleate-boiling and convective stages. They are generic curves, not measured data for a specific quenchant.
* **Kinetics.** Ferrite/pearlite and bainite use JMAK + Scheil additivity; martensite uses Koistinen-Marburger. Hardness uses Maynier-type phase-hardness equations with ASTM E140 HV-to-HRC conversion.
* **Jominy / DI.** DI follows ASTM A255 multiplying factors. The curve shape is fitted to three benchmark grades (1045, 4140, 4340); the live error is shown at the top of the page.
* **Known limits.** Plain-carbon and low-alloy steels only. No carburizing, no residual-stress or distortion solver, no measured CCT data. The crack-risk index is a heuristic, not a stress analysis. Complex shapes need 3D FEA and measured data.
        """
    )
