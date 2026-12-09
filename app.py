import streamlit as st
import numpy as np
import pandas as pd
import plotly.graph_objects as go

from thermal_solver_1d import recommended_sim_time
from metallurgy_solver_1d import (
    calculate_pags,
    calculate_critical_temps,
    run_coupled_quench_simulation,
    predict_radial_hardness,
)
from jominy_calibration import (
    calculate_ideal_diameter_DI,
    predict_jominy_curve,
    validate_and_calibrate_grade,
    validation_summary,
)
from industrial_features import (
    AISI_TOLERANCE_BANDS,
    calculate_tempered_hardness,
    assess_quench_cracking_flag,
    compute_chemistry_hardenability_band,
    generate_compliance_report,
)

st.set_page_config(
    page_title="QuenchIQ — Quench & Temper Simulator",
    layout="wide"
)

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
st.caption("Coupled 1D radial finite-difference solver | JMAK/Scheil + Koistinen-Marburger kinetics | ASTM A255 & E140")
_val = validation_summary()
st.info(
    f"Screening model, not a certified design tool. Jominy fit error vs. {_val['n_grades']} ASM benchmark grades: "
    f"RMSE {_val['overall_rmse']:.1f} HRC (max {_val['max_abs_error']:.1f} HRC). "
    "Verify with measured hardness (ASTM E18) before any production decision."
)

# =====================================================================
# SIDEBAR INPUTS
# =====================================================================
st.sidebar.header("1. Material & Chemistry")
grade = st.sidebar.selectbox("Select Alloy Grade", list(AISI_TOLERANCE_BANDS.keys()))
chem_mode = st.sidebar.radio("Chemistry Specification", ["Nominal", "Custom Composition"])

default_comp = AISI_TOLERANCE_BANDS[grade]["nom"]
if chem_mode == "Custom Composition":
    c_val = st.sidebar.slider("Carbon (C %)", 0.15, 0.80, float(default_comp["C"]), 0.01)
    mn_val = st.sidebar.slider("Manganese (Mn %)", 0.30, 1.80, float(default_comp["Mn"]), 0.05)
    si_val = st.sidebar.slider("Silicon (Si %)", 0.10, 1.00, float(default_comp["Si"]), 0.05)
    cr_val = st.sidebar.slider("Chromium (Cr %)", 0.00, 2.50, float(default_comp["Cr"]), 0.05)
    ni_val = st.sidebar.slider("Nickel (Ni %)", 0.00, 3.50, float(default_comp["Ni"]), 0.05)
    mo_val = st.sidebar.slider("Molybdenum (Mo %)", 0.00, 1.00, float(default_comp["Mo"]), 0.05)
    comp = {'C': c_val, 'Mn': mn_val, 'Si': si_val, 'Cr': cr_val, 'Ni': ni_val, 'Mo': mo_val}
else:
    comp = default_comp.copy()

st.sidebar.header("2. Geometry & Austenitizing")
dia_mm = st.sidebar.slider("Bar Diameter (mm)", 10.0, 150.0, 50.0, 5.0)
T_aust = st.sidebar.slider("Austenitizing Temp (°C)", 760.0, 950.0, 850.0, 5.0)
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
# AUSTENITIZATION GUARD (Tier 1.2)
# =====================================================================
d_gamma_pre, _ = calculate_pags(T_aust, soak_min)
crit_pre = calculate_critical_temps(comp, d_gamma_pre)
min_aust_temp = crit_pre["Ae3"] + 20.0

if T_aust < min_aust_temp:
    st.error(
        f"Incomplete austenitization: selected temperature ({T_aust:.0f} °C) is below Ae3 + 20 °C "
        f"({min_aust_temp:.0f} °C, where Ae3 = {crit_pre['Ae3']:.0f} °C). "
        "Increase the austenitizing temperature in the sidebar to run the quench model."
    )
    st.stop()

# =====================================================================
# RUN COUPLED SIMULATION ENGINE
# =====================================================================
radius_m = (dia_mm / 2.0) / 1000.0
sim_time = recommended_sim_time(dia_mm, medium, agitation)
dt_sim = max(0.05, sim_time / 6000.0)

@st.cache_data(show_spinner="Running coupled quench simulation...")
def run_simulation(comp_items, dia_mm, T_aust, soak_min, medium, agitation, T_fluid,
                   apply_temper, T_temper, t_temper, sim_time, dt_sim):
    comp = dict(comp_items)
    radius_m = (dia_mm / 2.0) / 1000.0
    d_gamma, astm_G, crit, t_arr, r_arr, T_hist, phases = run_coupled_quench_simulation(
        radius_m=radius_m, T_aust_C=T_aust, soak_time_min=soak_min,
        T_fluid=T_fluid, medium=medium, agitation=agitation,
        comp=comp, total_time=sim_time, dt=dt_sim, n_nodes=31
    )
    DI_inch, DI_mm = calculate_ideal_diameter_DI(comp, astm_G)
    hrc_aq = predict_radial_hardness(t_arr, T_hist, phases, comp)
    if apply_temper:
        hrc_final, hjp = calculate_tempered_hardness(hrc_aq, phases, comp, T_temper_C=T_temper, time_hours=t_temper)
    else:
        hrc_final, hjp = hrc_aq.copy(), 0.0
    flag_data = assess_quench_cracking_flag(t_arr, T_hist, phases, comp, dia_mm, medium=medium, agitation=agitation)
    jominy = predict_jominy_curve(comp, T_aust_C=T_aust, soak_time_min=soak_min)
    return d_gamma, astm_G, crit, DI_inch, DI_mm, t_arr, r_arr, T_hist, phases, hrc_aq, hrc_final, hjp, flag_data, jominy

(d_gamma, astm_G, crit, DI_inch, DI_mm, t_arr, r_arr, T_hist, phases,
 hrc_aq, hrc_final, hjp, flag_data, jominy_data) = run_simulation(
    tuple(sorted(comp.items())), dia_mm, T_aust, soak_min, medium, agitation, T_fluid,
    apply_temper, T_temper, t_temper, sim_time, dt_sim,
)
r_mm = r_arr * 1000.0

if T_hist[-1, 0] > 200.0:
    st.warning(f"Core is still {T_hist[-1, 0]:.0f} °C at the end of the simulated window; increase simulation time for full transformation.")

# =====================================================================
# TOP KPI CARDS (Tier 0: clean values without fake metric deltas)
# =====================================================================
col1, col2, col3, col4, col5 = st.columns(5)
with col1:
    st.metric("Surface Hardness", f"{hrc_final[-1]:.1f} HRC")
    st.caption(f"As-quenched: {hrc_aq[-1]:.1f} HRC")
with col2:
    st.metric("Core Hardness", f"{hrc_final[0]:.1f} HRC")
    st.caption(f"As-quenched: {hrc_aq[0]:.1f} HRC")
with col3:
    st.metric("Ideal Diameter (DI)", f"{DI_inch:.2f} in")
    st.caption(f"{DI_mm:.1f} mm (ASTM A255)")
with col4:
    st.metric("Ms Temperature", f"{crit['Ms']:.0f} °C")
    st.caption(f"PAGS: {d_gamma:.1f} µm (G={astm_G:.1f})")
with col5:
    st.metric("Max Thermal Gradient", f"{flag_data['max_delta_T_C']:.0f} °C")
    st.caption(f"Peak at t = {flag_data['time_max_dT_s']:.1f} s")

if flag_data["is_flagged"]:
    st.warning(flag_data["message"])
else:
    st.info(flag_data["message"])

# =====================================================================
# INTERACTIVE CHARTS (4 CLEAN TABS)
# =====================================================================
tab1, tab2, tab3, tab4 = st.tabs([
    "Cooling",
    "Hardness profile",
    "Microstructure",
    "Report"
])

with tab1:
    fig_cool = go.Figure()
    fig_cool.add_trace(go.Scatter(x=t_arr, y=T_hist[:, -1], mode="lines", name="Surface (R)", line=dict(color="#38bdf8", width=2.5)))
    fig_cool.add_trace(go.Scatter(x=t_arr, y=T_hist[:, len(r_arr)//2], mode="lines", name="Mid-Radius (R/2)", line=dict(color="#fbbf24", width=2)))
    fig_cool.add_trace(go.Scatter(x=t_arr, y=T_hist[:, 0], mode="lines", name="Core (r=0)", line=dict(color="#f87171", width=2.5)))
    fig_cool.add_hline(y=crit["Ms"], line_dash="dash", line_color="#c084fc", annotation_text=f"Ms = {crit['Ms']:.0f}°C")
    fig_cool.update_layout(
        title="Surface-to-Core Temperature History (1D Radial Crank-Nicolson)",
        xaxis_title="Time (seconds)",
        yaxis_title="Temperature (°C)",
        template="plotly_dark",
        height=450
    )
    st.plotly_chart(fig_cool, use_container_width=True)
with tab2:
    view_mode = st.radio(
        "Display View",
        ["1D Radial Profile (U-Curve)", "2D Circular Cross-Section"],
        horizontal=True
    )

    if apply_temper:
        state_options = ["Final (After Tempering)", "As-Quenched (Before Tempering)"]
    else:
        state_options = ["As-Quenched"]

    selected_state = st.radio("Hardness State", state_options, horizontal=True)
    active_hrc = hrc_final if selected_state.startswith("Final") else hrc_aq

    if view_mode == "1D Radial Profile (U-Curve)":
        fig_hrc = go.Figure()
        fig_hrc.add_trace(go.Scatter(x=r_mm, y=hrc_aq, mode="lines+markers", name="As-Quenched (HRC)", line=dict(color="#f87171", width=2.5)))
        if apply_temper:
            fig_hrc.add_trace(go.Scatter(x=r_mm, y=hrc_final, mode="lines+markers", name=f"Tempered ({T_temper:.0f}°C)", line=dict(color="#34d399", width=3)))

        if chem_mode == "Nominal":
            with st.spinner("Computing AISI Min/Max Chemistry Hardenability Band..."):
                band = compute_chemistry_hardenability_band(grade, radius_m=radius_m, medium=medium, T_aust_C=T_aust, soak_min=soak_min, agitation=agitation, T_fluid=T_fluid)
                fig_hrc.add_trace(go.Scatter(x=band["max"]["r_mm"], y=band["max"]["HRC"], mode="lines", name="AISI Max Limit", line=dict(color="rgba(148,163,184,0.4)", dash="dot")))
                fig_hrc.add_trace(go.Scatter(
                    x=band["min"]["r_mm"], y=band["min"]["HRC"], mode="lines", name="AISI Min Band",
                    fill="tonexty", fillcolor="rgba(148,163,184,0.18)", line=dict(color="rgba(148,163,184,0.4)", dash="dot")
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
    else:
        R_max = dia_mm / 2.0
        grid_res = 220
        x_lin = np.linspace(-R_max, R_max, grid_res)
        y_lin = np.linspace(-R_max, R_max, grid_res)
        X_grid, Y_grid = np.meshgrid(x_lin, y_lin)
        R_grid = np.sqrt(X_grid**2 + Y_grid**2)

        H_grid = np.interp(R_grid, r_mm, active_hrc)
        H_grid[R_grid > R_max] = np.nan

        fig_2d = go.Figure(data=go.Heatmap(
            x=x_lin,
            y=y_lin,
            z=H_grid,
            colorscale="Turbo",
            zmin=20,
            zmax=65,
            colorbar=dict(title="Hardness<br>(HRC)", ticksuffix=" HRC"),
            hovertemplate="X: %{x:.1f} mm<br>Y: %{y:.1f} mm<br>Hardness: %{z:.1f} HRC<extra></extra>"
        ))

        theta_c = np.linspace(0, 2 * np.pi, 200)
        fig_2d.add_trace(go.Scatter(
            x=R_max * np.cos(theta_c),
            y=R_max * np.sin(theta_c),
            mode="lines",
            line=dict(color="#f8fafc", width=2.5),
            showlegend=False,
            hoverinfo="skip"
        ))

        fig_2d.update_layout(
            title=f"{grade} ({dia_mm:.0f} mm Dia) — Cross-Section Hardness ({selected_state})",
            xaxis=dict(title="Width (mm)", range=[-R_max * 1.05, R_max * 1.05], showgrid=False, zeroline=False),
            yaxis=dict(title="Height (mm)", range=[-R_max * 1.05, R_max * 1.05], showgrid=False, zeroline=False),
            template="plotly_dark",
            width=520,
            height=520
        )
        _, col_sq, _ = st.columns([1, 2, 1])
        with col_sq:
            st.plotly_chart(fig_2d, use_container_width=False)

    # Through-hardened verdict using profile minimum (Tier 1.2)
    drop_from_surface = active_hrc[-1] - float(active_hrc.min())
    if drop_from_surface <= 5.0:
        st.success(
            f"Through-hardened profile: minimum section hardness ({active_hrc.min():.1f} HRC) is within "
            f"{drop_from_surface:.1f} HRC of the surface ({active_hrc[-1]:.1f} HRC)."
        )
    else:
        st.info(
            f"Gradient-hardened profile: hardness drops by {drop_from_surface:.1f} HRC from surface "
            f"({active_hrc[-1]:.1f} HRC) to minimum section point ({active_hrc.min():.1f} HRC)."
        )

with tab3:
    fig_phase = go.Figure()
    fig_phase.add_trace(go.Scatter(x=r_mm, y=phases["X_martensite"]*100, stackgroup="one", name="Martensite (%)", line=dict(color="#38bdf8")))
    fig_phase.add_trace(go.Scatter(x=r_mm, y=phases["X_bainite"]*100, stackgroup="one", name="Bainite (%)", line=dict(color="#fbbf24")))
    fig_phase.add_trace(go.Scatter(x=r_mm, y=phases["X_fp"]*100, stackgroup="one", name="Ferrite + Pearlite (%)", line=dict(color="#f87171")))
    fig_phase.add_trace(go.Scatter(x=r_mm, y=phases["X_retained"]*100, stackgroup="one", name="Retained Austenite (%)", line=dict(color="#a78bfa")))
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
    st.subheader("ASTM A255 Jominy Hardenability & Benchmark Comparison")
    fig_jom = go.Figure()
    fig_jom.add_trace(go.Scatter(
        x=jominy_data["j_sixteenths"], y=jominy_data["HRC"], mode="lines+markers",
        name=f"Model Prediction ({grade}, DI={DI_inch:.2f}\")", line=dict(color="#38bdf8", width=3)
    ))

    # Overlay measured ASM benchmark points when using Nominal chemistry (Tier 1.5)
    if chem_mode == "Nominal" and grade in ["AISI 4140", "AISI 4340", "AISI 1045"]:
        bench = validate_and_calibrate_grade(grade)
        hover_txt = [
            f"J{int(j)}: Measured {exp:.1f} HRC | Model {pred:.1f} HRC (Error: {err:+.1f} HRC)"
            for j, exp, pred, err in zip(bench["j_pos"], bench["exp_HRC"], bench["pred_HRC"], bench["residuals"])
        ]
        fig_jom.add_trace(go.Scatter(
            x=bench["j_pos"], y=bench["exp_HRC"], mode="markers",
            name=f"ASM Published Benchmark ({grade}, RMSE={bench['RMSE_HRC']:.1f} HRC)",
            marker=dict(color="#fbbf24", size=10, symbol="diamond"),
            text=hover_txt,
            hoverinfo="text"
        ))

    fig_jom.update_layout(
        title="ASTM A255 Jominy End-Quench Hardenability Curve",
        xaxis_title="Distance from Quenched End (1/16 inch)",
        yaxis_title="Hardness (HRC)",
        yaxis=dict(range=[15, 68]),
        template="plotly_dark",
        height=420
    )
    st.plotly_chart(fig_jom, use_container_width=True)

    st.subheader("Simulation Summary Report")
    report_str = generate_compliance_report(
        grade, dia_mm, medium, T_aust, soak_min,
        T_temper if apply_temper else 25.0,
        t_temper if apply_temper else 0.0,
        hrc_aq, hrc_final, flag_data, DI_inch
    )
    st.text_area("Run summary (educational screening estimate)", report_str, height=340)
    st.download_button(
        label="Download Run Summary (.txt)",
        data=report_str,
        file_name=f"QuenchIQ_Run_{grade.replace(' ', '_')}.txt",
        mime="text/plain"
    )

    st.subheader("Physics, Scope & Known Limitations")
    st.markdown(
        r"""
* **Coupled 1D radial solver.** Crank-Nicolson finite differences with temperature-dependent $k(T)$, $c_p(T)$, and step-coupled transformation latent heat feedback.
* **Boiling regimes.** The $h(T)$ tables approximate vapor-blanket, nucleate-boiling, and liquid-convection cooling stages.
* **Kinetics.** Ferrite/pearlite and bainite use JMAK + Scheil additivity; martensite uses Koistinen-Marburger kinetics.
* **Jominy / DI.** DI follows ASTM A255 multiplying factors with a carbon base-diameter curve peaking near 0.80 wt% C.
* **Known limits.** Plain-carbon and low-alloy steels only. No carburizing, no residual stress/distortion FEM. Not validated for CQI-9 or AMS 2759.
        """
    )
