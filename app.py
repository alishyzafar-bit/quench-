import streamlit as st
import numpy as np
import pandas as pd
import plotly.graph_objects as go

from thermal_solver_1d import solve_1d_thermal_engine
from metallurgy_solver_1d import (
    calculate_pags,
    calculate_critical_temps,
    simulate_phase_transformations,
    predict_radial_hardness,
)
from jominy_calibration import calculate_ideal_diameter_DI, predict_jominy_curve
from industrial_features import (
    AISI_TOLERANCE_BANDS,
    calculate_tempered_hardness,
    assess_quench_crack_risk,
    compute_chemistry_hardenability_band,
    generate_compliance_report,
)

st.set_page_config(
    page_title="QuenchIQ Industrial TMM Simulator",
    page_icon="🔥",
    layout="wide"
)

st.title("🔥 QuenchIQ — Industrial Thermomechanical-Metallurgical (TMM) Simulator")
st.markdown("1D Radial Finite-Difference Thermal Solver • JMAK/Scheil & KM Kinetics • ASTM A255 Jominy • CQI-9 Compliance")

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
sim_time = max(30.0, dia_mm * 1.2)

d_gamma, astm_G = calculate_pags(T_aust, soak_min)
crit = calculate_critical_temps(comp, d_gamma)
DI_inch, DI_mm = calculate_ideal_diameter_DI(comp, astm_G)

t_arr, r_arr, T_hist = solve_1d_thermal_engine(
    radius_m=radius_m,
    T_initial=T_aust,
    T_fluid=T_fluid,
    medium=medium,
    agitation=agitation,
    Ms=crit["Ms"],
    total_time=sim_time,
    dt=0.05,
    n_nodes=31
)
r_mm = r_arr * 1000.0

phases = simulate_phase_transformations(t_arr, T_hist, comp, T_aust_C=T_aust, soak_time_min=soak_min)
hrc_aq = predict_radial_hardness(t_arr, T_hist, phases, comp)

if apply_temper:
    hrc_final, hjp = calculate_tempered_hardness(hrc_aq, phases, comp, T_temper_C=T_temper, time_hours=t_temper)
else:
    hrc_final, hjp = hrc_aq.copy(), 0.0

risk_data = assess_quench_crack_risk(t_arr, T_hist, phases, comp, medium=medium, agitation=agitation)
jominy_data = predict_jominy_curve(comp, T_aust_C=T_aust, soak_time_min=soak_min)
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
    st.error(f"⚠️ Audit Warning: {risk_data['risk_level']}")
elif risk_data["crack_risk_score"] >= 35:
    st.warning(f"⚡ Process Note: {risk_data['risk_level']}")
else:
    st.success(f"✅ Process Status: {risk_data['risk_level']}")

# =====================================================================
# INTERACTIVE CHARTS (5 TABS)
# =====================================================================
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📉 1D Cooling Curves",
    "🎯 Radial Hardness (U-Curve)",
    "🔬 Microstructure Profile",
    "📏 ASTM A255 Jominy Curve",
    "📋 CQI-9 Audit Report"
])

with tab1:
    fig_cool = go.Figure()
    fig_cool.add_trace(go.Scatter(x=t_arr, y=T_hist[:, -1], mode="lines", name="Surface (r = R)", line=dict(color="#ef4444", width=2.5)))
    fig_cool.add_trace(go.Scatter(x=t_arr, y=T_hist[:, len(r_arr)//2], mode="lines", name="Mid-Radius (r = 0.5R)", line=dict(color="#f59e0b", width=2)))
    fig_cool.add_trace(go.Scatter(x=t_arr, y=T_hist[:, 0], mode="lines", name="Core (r = 0)", line=dict(color="#3b82f6", width=2.5)))
    fig_cool.add_hline(y=crit["Ms"], line_dash="dash", line_color="purple", annotation_text=f"Ms ({crit['Ms']:.0f}°C)")
    fig_cool.update_layout(
        title="Surface-to-Core Temperature History (1D Radial Crank-Nicolson)",
        xaxis_title="Time (seconds)",
        yaxis_title="Temperature (°C)",
        template="plotly_white",
        height=450
    )
    st.plotly_chart(fig_cool, use_container_width=True)

with tab2:
    fig_hrc = go.Figure()
    fig_hrc.add_trace(go.Scatter(x=r_mm, y=hrc_aq, mode="lines+markers", name="As-Quenched HRC", line=dict(color="#dc2626", dash="dot")))
    if apply_temper:
        fig_hrc.add_trace(go.Scatter(x=r_mm, y=hrc_final, mode="lines+markers", name=f"Tempered HRC ({T_temper:.0f}°C)", line=dict(color="#16a34a", width=3)))

    if chem_mode == "Nominal":
        with st.spinner("Computing AISI Min/Max Chemistry Hardenability Band..."):
            band = compute_chemistry_hardenability_band(grade, radius_m=radius_m, medium=medium, T_aust_C=T_aust, soak_min=soak_min)
            fig_hrc.add_trace(go.Scatter(x=band["max"]["r_mm"], y=band["max"]["HRC"], mode="lines", name="AISI Max Chemistry (AQ)", line=dict(color="rgba(100,116,139,0.4)")))
            fig_hrc.add_trace(go.Scatter(
                x=band["min"]["r_mm"], y=band["min"]["HRC"], mode="lines", name="AISI Min Chemistry (AQ)",
                fill="tonexty", fillcolor="rgba(100,116,139,0.15)", line=dict(color="rgba(100,116,139,0.4)")
            ))

    fig_hrc.update_layout(
        title="Radial Hardness Profile (0 mm = Core  --->  Surface)",
        xaxis_title="Radial Distance from Center (mm)",
        yaxis_title="Hardness (HRC)",
        yaxis=dict(range=[20, 68]),
        template="plotly_white",
        height=450
    )
    st.plotly_chart(fig_hrc, use_container_width=True)

with tab3:
    fig_phase = go.Figure()
    fig_phase.add_trace(go.Scatter(x=r_mm, y=phases["X_martensite"]*100, stackgroup="one", name="Martensite (%)", line=dict(color="#2563eb")))
    fig_phase.add_trace(go.Scatter(x=r_mm, y=phases["X_bainite"]*100, stackgroup="one", name="Bainite (%)", line=dict(color="#f59e0b")))
    fig_phase.add_trace(go.Scatter(x=r_mm, y=phases["X_fp"]*100, stackgroup="one", name="Ferrite + Pearlite (%)", line=dict(color="#10b981")))
    fig_phase.add_trace(go.Scatter(x=r_mm, y=phases["X_retained"]*100, stackgroup="one", name="Retained Austenite (%)", line=dict(color="#8b5cf6")))
    fig_phase.update_layout(
        title="Radial Microstructure Distribution (Core to Surface)",
        xaxis_title="Radial Distance from Center (mm)",
        yaxis_title="Phase Fraction (%)",
        yaxis=dict(range=[0, 100]),
        template="plotly_white",
        height=450
    )
    st.plotly_chart(fig_phase, use_container_width=True)

with tab4:
    fig_jom = go.Figure()
    fig_jom.add_trace(go.Scatter(
        x=jominy_data["j_sixteenths"], y=jominy_data["HRC"], mode="lines+markers",
        name=f"{grade} Jominy Curve (DI={DI_inch:.2f}\")", line=dict(color="#0284c7", width=3)
    ))
    fig_jom.update_layout(
        title="ASTM A255 Jominy End-Quench Hardenability Curve",
        xaxis_title="Distance from Quenched End (1/16 inch)",
        yaxis_title="Hardness (HRC)",
        yaxis=dict(range=[15, 68]),
        template="plotly_white",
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
    st.text_area("Audit Package Preview", report_str, height=360)
    st.download_button(
        label="📥 Download Compliance Report (.txt)",
        data=report_str,
        file_name=f"QuenchIQ_Audit_{grade.replace(' ', '_')}.txt",
        mime="text/plain"
    )
