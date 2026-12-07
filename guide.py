import streamlit as st
from engine import run_validation_benchmark


def render_guide():
    st.markdown("### Experimental Benchmark Validation (ASM Handbook Reference)")
    st.caption(
        "Live comparison between QuenchIQ 2.5 predictions (Andrews/Barbier Ms + cylindrical lumped-capacitance cooling + Maynier phase hardness) and published ASM Handbook Vol. 4 reference data."
    )
    benchmark_rows = run_validation_benchmark()
    st.dataframe(benchmark_rows, width="stretch", hide_index=True)
    st.info(
        "Note on residuals: Minor differences (±5–15 °C in Ms or ±1–3 HRC in hardness) reflect normal variation between representative nominal compositions, simplified 0D lumped cooling, and experimental heat-to-heat scatter."
    )

    st.markdown("### Phase, grade & heat-treatment guide")
    st.caption("A compact learning layer: what the terms mean, what QuenchIQ calculates, and where it deliberately stops.")
    items = [
        ("Austenite (γ)", "The high-temperature FCC phase from which cooling transformation is screened. QuenchIQ checks austenitizing temperature against alloy-adjusted Ac3/Acm thresholds, though grain growth and carbide dissolution kinetics are not yet simulated."),
        ("Steel grade library", "QuenchIQ includes representative screening chemistries for AISI 1045, 1080, 4140, 4340, 52100 and 8620 plus a custom chemistry option. These are representative values, not certified mill test reports."),
        ("Alloying elements & hardenability", "Mn, Ni, Cr and Mo shift Ms, adjust Ac3, retard pearlite/bainite nucleation (shifting the schematic CCT nose right), and contribute to solid-solution hardness."),
        ("Section geometry & cooling physics", "QuenchIQ estimates cylindrical bar cooling rates (°C/s) using a lumped-capacitance heat-transfer model driven by bar diameter (mm), quenchant heat-transfer coefficient h (W/m²·K), and bath temperature."),
        ("Martensite & Koistinen–Marburger", "A diffusionless product formed below Ms. QuenchIQ computes Ms via Andrews and Barbier empirical models and estimates temperature-dependent transformation fraction via the Koistinen–Marburger equation."),
        ("Ms models (Andrews vs. Barbier)", "Andrews (1965) is a linear model calibrated on low-to-medium alloy steels, while Barbier includes nonlinear alloy interactions. Showing both exposes empirical model spread rather than claiming a single exact value."),
        ("Maynier phase hardness & ASTM E140", "Composite hardness is calculated using Maynier et al. (1978) composition- and cooling-rate-dependent Vickers hardness equations for Martensite, Bainite, and Ferrite/Pearlite, combined via Rule of Mixtures and converted to HRC via ASTM E140."),
        ("Ferrite / Pearlite / Bainite", "Diffusional and intermediate products allocated by a hardenability-shifted screening model. Exact volume fractions and morphologies require grade-specific experimental CCT/TTT curves."),
        ("Tempering", "Tempering reduces brittleness and hardness of as-quenched martensite. QuenchIQ applies an alloy-sensitive softening trend (accounting for Mo/Cr temper resistance), without modeling specific carbide precipitation stages."),
    ]
    for title, body in items:
        with st.expander(title):
            st.write(body)

    st.markdown("### What QuenchIQ 2.5 can do")
    st.markdown("""- Select standard AISI steel grades or customize 13 alloying elements (wt%).
- Calculate cylindrical cooling rates from bar diameter (5–150 mm), quenchant medium, and bath temperature.
- Compare alloy-sensitive Ms estimates (Andrews vs. Barbier) and alloy-adjusted Ac3/Acm critical temperatures.
- Predict composite hardness (HRC) using peer-reviewed Maynier phase-hardness equations and ASTM E140 conversion.
- Validate model predictions live against published ASM Handbook benchmark cases.
- Save runs, compare cooling paths side-by-side, explore Jominy hardenability trends, and export engineering reports.""")

    st.markdown("### Model boundaries")
    st.markdown("""<div class="limit-card"><b>QuenchIQ 2.5 is a physics-informed educational screening tool — not a certified industrial FEA/thermokinetic solver.</b><br><br><b>Now modeled:</b><br>• Representative AISI steel grade library & custom chemistry<br>• Alloy-sensitive Ms/Mf (Andrews & Barbier) and Ac3/Acm boundaries<br>• Cylindrical lumped-capacitance heat transfer (diameter, quenchant h, bath temp)<br>• Alloy-shifted CCT nose & hardenability trends<br>• Maynier et al. (1978) phase-fraction Vickers hardness & ASTM E140 HRC conversion<br><br><b>Still outside model scope:</b><br>• Digitized experimental grade-specific TTT/CCT datasets (e.g., Atlas of Isothermal/CCT Diagrams)<br>• 1D/3D spatial thermal gradients (surface vs. core cooling in thick sections, Biot number > 0.1)<br>• Prior-austenite grain size (ASTM grain number) & soaking time kinetics<br>• Boiling-curve vapor-blanket / nucleate-boiling transitions during quenching<br>• Detailed tempering carbide precipitation & secondary hardening peaks</div>""", unsafe_allow_html=True)

    st.markdown("### References & model basis")
    st.markdown("""**Andrews, K. W. (1965):** Empirical formulae for the calculation of some transformation temperatures, *J. Iron Steel Inst.*, 203, 721–727.

**Barbier, D. (2014):** Extension of the martensite transformation temperature relation to larger alloying elements and contents, *Adv. Eng. Mater.*, 16(1), 122–127.

**Koistinen, D. P. & Marburger, R. E. (1959):** A general equation prescribing the extent of the austenite-martensite transformation in pure iron-carbon alloys and plain carbon steels, *Acta Metall.*, 7(1), 59–60.

**Maynier, P., Dollet, J., & Bastien, P. (1978):** Prediction of microstructure via empirical formulas based on CCT diagrams, *Hardenability Concepts with Applications to Steel*, AIME, 163–176.

**ASM Handbook, Vol. 4 (1991):** *Heat Treating*, ASM International (benchmark reference values for AISI 1045, 4140, 4340, and 8620).""")
