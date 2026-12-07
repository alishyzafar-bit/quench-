import numpy as np
from thermal_solver_1d import solve_1d_thermal_engine

# =====================================================================
# 1. PRIOR AUSTENITE GRAIN SIZE (PAGS) MODEL (Sellars / Beck Equation)
# =====================================================================

def calculate_pags(T_aust_C, soak_time_min, d0_um=15.0):
    """
    Austenitizing temperature (°C) aur soak time (minutes) se
    Prior Austenite Grain Size (micrometers mein) aur ASTM grain size number (G) nikalta hai.
    """
    T_K = T_aust_C + 273.15
    t_sec = soak_time_min * 60.0
    R = 8.314  # J/(mol.K)

    # Low-alloy steel (e.g., 4140/4340) ke liye grain growth constants
    m = 2.5
    A = 1.5e14
    Q_act = 285000.0  # Activation energy (J/mol)

    d_gamma = (d0_um**m + A * t_sec * np.exp(-Q_act / (R * T_K))) ** (1.0 / m)
    
    # ASTM Grain Size Number (G): d_mm = 0.3535 * 2^(-G/2)
    d_mm = d_gamma / 1000.0
    astm_G = -2.0 * np.log2(d_mm / 0.3535)
    
    return float(d_gamma), float(astm_G)


# =====================================================================
# 2. MODERN MARTENSITE START (Ms) & CRITICAL TEMPERATURES
# =====================================================================

def calculate_critical_temps(comp, d_gamma_um=20.0):
    """
    Chemical composition (wt%) aur PAGS se Ae3, Ae1, Bs, aur Ms calculate karta hai.
    comp = {'C': 0.40, 'Mn': 0.85, 'Si': 0.25, 'Cr': 1.0, 'Ni': 0.15, 'Mo': 0.20}
    """
    C = comp.get('C', 0.40)
    Mn = comp.get('Mn', 0.80)
    Si = comp.get('Si', 0.25)
    Cr = comp.get('Cr', 0.0)
    Ni = comp.get('Ni', 0.0)
    Mo = comp.get('Mo', 0.0)

    # Ae3 & Ae1 (Grange / Andrews updated empirical fits)
    Ae3 = 910.0 - 203.0 * np.sqrt(C) - 15.2 * Ni + 44.7 * Si + 104.0 * 0.0 + 31.5 * Mo - 30.0 * Mn - 11.0 * Cr
    Ae1 = 723.0 - 10.7 * Mn - 16.9 * Ni + 29.1 * Si + 16.9 * Cr

    # Bainite Start (Bs - Steven & Haynes / Kirkaldy)
    Bs = 830.0 - 270.0 * C - 90.0 * Mn - 37.0 * Ni - 70.0 * Cr - 83.0 * Mo

    # Modern Ms Formula (Barbier 2014 + PAGS Hall-Petch effect)
    # Bara grain size (d_gamma) Ms ko thora upar le jata hai
    grain_effect = 12.0 * (1.0 - np.exp(-0.04 * (d_gamma_um - 15.0)))
    Ms = (
        545.0
        - 423.0 * C
        - 30.4 * Mn
        - 7.5 * Si
        - 12.1 * Cr
        - 17.7 * Ni
        - 7.5 * Mo
        + grain_effect
    )

    return {"Ae3": Ae3, "Ae1": Ae1, "Bs": Bs, "Ms": Ms}


# =====================================================================
# 3. JMAK + SCHEIL'S ADDITIVITY & KOISTINEN-MARBURGER SOLVER
# =====================================================================

def jmak_incubation_and_rate(T, phase, comp, d_gamma_um, temps):
    """
    Har temperature par TTT nose ke mutabiq incubation time (tau_inc) aur
    JMAK kinetic parameter b(T) aur n(T) return karta hai.
    """
    C = comp.get('C', 0.40)
    Mn = comp.get('Mn', 0.80)
    Cr = comp.get('Cr', 0.0)
    Ni = comp.get('Ni', 0.0)
    Mo = comp.get('Mo', 0.0)

    # Hardenability retardation factor (Alloying aur bara grain size diffusion ko slow karte hain)
    alloy_factor = np.exp(1.8 * C + 0.9 * Mn + 1.1 * Cr + 0.4 * Ni + 1.6 * Mo)
    grain_factor = (d_gamma_um / 20.0) ** 0.35
    retardation = alloy_factor * grain_factor

    if phase == "ferrite_pearlite":
        Ae3 = temps["Ae3"]
        Bs = temps["Bs"]
        if T >= Ae3 or T <= Bs:
            return np.inf, 0.0, 1.5
        
        # Nose temperature ~ 620°C ke qareeb hota hai
        T_nose = 620.0
        undercooling = max(Ae3 - T, 1.0)
        # C-curve shape for incubation time (seconds)
        tau_inc = 0.08 * retardation * np.exp(((T - T_nose) ** 2) / (2.0 * (55.0 ** 2))) * (150.0 / undercooling)
        n = 1.5
        # 50% transformation time ~ 3.5x incubation time
        t_50 = 3.5 * tau_inc
        b = np.log(2.0) / (t_50 ** n)
        return tau_inc, b, n

    elif phase == "bainite":
        Bs = temps["Bs"]
        Ms = temps["Ms"]
        if T >= Bs or T <= Ms:
            return np.inf, 0.0, 2.0

        T_nose = 0.5 * (Bs + Ms) + 20.0
        undercooling = max(Bs - T, 1.0)
        tau_inc = 0.12 * retardation * np.exp(((T - T_nose) ** 2) / (2.0 * (45.0 ** 2))) * (100.0 / undercooling)
        n = 2.0
        t_50 = 3.0 * tau_inc
        b = np.log(2.0) / (t_50 ** n)
        return tau_inc, b, n

    return np.inf, 0.0, 1.0


def simulate_phase_transformations(time_arr, T_history, comp, T_aust_C=850.0, soak_time_min=30.0):
    """
    Poore 1D radial grid ke har node par cooling curve ko track karke
    Ferrite/Pearlite, Bainite, Martensite, aur Retained Austenite fractions nikalta hai.
    """
    n_steps, n_nodes = T_history.shape
    dt = time_arr[1] - time_arr[0]

    # Step 1: Calculate PAGS & Critical Temperatures
    d_gamma, astm_G = calculate_pags(T_aust_C, soak_time_min)
    temps = calculate_critical_temps(comp, d_gamma)
    Ms = temps["Ms"]

    # Output phase arrays for every radial node
    X_fp = np.zeros(n_nodes)         # Ferrite + Pearlite
    X_bainite = np.zeros(n_nodes)    # Bainite
    X_martensite = np.zeros(n_nodes) # Martensite
    X_retained = np.zeros(n_nodes)   # Retained Austenite

    # Koistinen-Marburger coefficient (alpha_m)
    alpha_m = 0.011

    for node in range(n_nodes):
        T_curve = T_history[:, node]
        
        scheil_fp = 0.0
        scheil_b = 0.0
        x_fp = 0.0
        x_b = 0.0
        x_m = 0.0
        T_min_reached = T_aust_C

        for step in range(1, n_steps):
            T_curr = T_curve[step]
            T_prev = T_curve[step - 1]
            T_avg = 0.5 * (T_curr + T_prev)
            
            # Sirf cooling ke waqt transformation track karein
            if T_curr < T_min_reached:
                T_min_reached = T_curr

            x_aust_rem = max(0.0, 1.0 - (x_fp + x_b + x_m))
            if x_aust_rem <= 1e-5:
                break

            # A. Diffusional: Ferrite + Pearlite (JMAK + Scheil)
            if temps["Bs"] < T_avg < temps["Ae3"]:
                tau_inc, b, n = jmak_incubation_and_rate(T_avg, "ferrite_pearlite", comp, d_gamma, temps)
                if scheil_fp < 1.0:
                    scheil_fp += dt / tau_inc
                else:
                    # Fictitious time t_star for Scheil additivity
                    x_norm = min(x_fp / max(x_fp + x_aust_rem, 1e-6), 0.999)
                    t_star = (-np.log(1.0 - x_norm) / b) ** (1.0 / n) if x_norm > 0 else 0.0
                    x_new_norm = 1.0 - np.exp(-b * ((t_star + dt) ** n))
                    dx = max(0.0, (x_new_norm - x_norm) * (x_fp + x_aust_rem))
                    x_fp += min(dx, x_aust_rem)

            # B. Diffusional/Shear: Bainite (JMAK + Scheil)
            x_aust_rem = max(0.0, 1.0 - (x_fp + x_b + x_m))
            if Ms < T_avg <= temps["Bs"] and x_aust_rem > 1e-5:
                tau_inc, b, n = jmak_incubation_and_rate(T_avg, "bainite", comp, d_gamma, temps)
                if scheil_b < 1.0:
                    scheil_b += dt / tau_inc
                else:
                    x_norm = min(x_b / max(x_b + x_aust_rem, 1e-6), 0.999)
                    t_star = (-np.log(1.0 - x_norm) / b) ** (1.0 / n) if x_norm > 0 else 0.0
                    x_new_norm = 1.0 - np.exp(-b * ((t_star + dt) ** n))
                    dx = max(0.0, (x_new_norm - x_norm) * (x_b + x_aust_rem))
                    x_b += min(dx, x_aust_rem)

            # C. Displacive: Martensite (Koistinen-Marburger)
            x_aust_before_m = max(0.0, 1.0 - (x_fp + x_b))
            if T_curr < Ms and x_aust_before_m > 1e-5:
                km_fraction = 1.0 - np.exp(-alpha_m * (Ms - T_min_reached))
                x_m = x_aust_before_m * km_fraction

        X_fp[node] = x_fp
        X_bainite[node] = x_b
        X_martensite[node] = x_m
        X_retained[node] = max(0.0, 1.0 - (x_fp + x_b + x_m))

    return {
        "PAGS_um": d_gamma,
        "ASTM_G": astm_G,
        "critical_temps": temps,
        "X_fp": X_fp,
        "X_bainite": X_bainite,
        "X_martensite": X_martensite,
        "X_retained": X_retained
    }


# =====================================================================
# 4. HARDNESS PREDICTION (Maynier Equations + Rule of Mixtures)
# =====================================================================

def predict_radial_hardness(time_arr, T_history, phase_results, comp):
    """
    Maynier empirical equations use karke har node par Vickers (HV) aur
    Rockwell C (HRC) hardness profile (Surface-to-Core U-curve) banata hai.
    """
    C = comp.get('C', 0.40)
    Mn = comp.get('Mn', 0.80)
    Si = comp.get('Si', 0.25)
    Cr = comp.get('Cr', 0.0)
    Ni = comp.get('Ni', 0.0)
    Mo = comp.get('Mo', 0.0)

    n_nodes = T_history.shape[1]
    HRC_profile = np.zeros(n_nodes)

    for node in range(n_nodes):
        # 700°C par cooling rate Vr (°C/hour) calculate karein
        T_col = T_history[:, node]
        idx_700 = np.argmin(np.abs(T_col - 700.0))
        if 0 < idx_700 < len(time_arr) - 1:
            dT = T_col[idx_700 - 1] - T_col[idx_700 + 1]
            dt = time_arr[idx_700 + 1] - time_arr[idx_700 - 1]
            Vr = max((dT / dt) * 3600.0, 1.0)  # °C/hour
        else:
            Vr = 3600.0

        log_Vr = np.log10(Vr)

        # Individual phase hardness (HV) via Maynier formulas
        HV_m = 127 + 949*C + 27*Si + 11*Mn + 8*Ni + 16*Cr + 21*log_Vr
        HV_b = -323 + 185*C + 330*Si + 153*Mn + 65*Ni + 144*Cr + 191*Mo + log_Vr*(89 + 53*C - 55*Si - 22*Mn - 10*Ni - 20*Cr - 33*Mo)
        HV_fp = 42 + 223*C + 53*Si + 30*Mn + 12.6*Ni + 7*Cr + 19*Mo + log_Vr*(10 - 19*Si + 4*Ni + 8*Cr + 130*0.0)

        # Retained austenite soft hota hai (~250 HV)
        HV_ra = 250.0

        # Rule of mixtures
        HV_total = (
            phase_results["X_martensite"][node] * HV_m
            + phase_results["X_bainite"][node] * HV_b
            + phase_results["X_fp"][node] * HV_fp
            + phase_results["X_retained"][node] * HV_ra
        )
# =====================================================================
# END-TO-END PHASE 1 + PHASE 2 TEST RUN (AISI 4140)
# =====================================================================

if __name__ == "__main__":
    # Example: AISI 4140 Steel, 50mm Diameter Bar (25mm radius), Oil Quenched
    aisi_4140 = {'C': 0.40, 'Mn': 0.85, 'Si': 0.25, 'Cr': 1.00, 'Ni': 0.15, 'Mo': 0.20}
    
    # 1. Calculate Critical Temps first to pass Ms to Thermal Engine
    d_g, g_num = calculate_pags(T_aust_C=850.0, soak_time_min=30.0)
    crit = calculate_critical_temps(aisi_4140, d_g)

    # 2. Run Phase 1 Thermal Solver
    t_arr, r_arr, T_hist = solve_1d_thermal_engine(
        radius_m=0.025,
        T_initial=850.0,
        medium="oil",
        Ms=crit["Ms"],
        total_time=45.0,
        dt=0.05,
        n_nodes=21
    )

    # 3. Run Phase 2 Metallurgical Solver
    phases = simulate_phase_transformations(t_arr, T_hist, aisi_4140, T_aust_C=850.0, soak_time_min=30.0)
    hrc_curve = predict_radial_hardness(t_arr, T_hist, phases, aisi_4140)

    print(f"=== AISI 4140 (50mm Dia, Oil Quench) ===")
    print(f"PAGS: {phases['PAGS_um']:.1f} µm (ASTM G = {phases['ASTM_G']:.1f}) | Ms = {crit['Ms']:.1f}°C")
    print("Radius (mm) | Martensite (%) | Bainite (%) | Ferrite/Pearlite (%) | Hardness (HRC)")
    print("-" * 80)
    
    # Core (0), 1/4-Radius (5), Mid-Radius (10), 3/4-Radius (15), Surface (20)
    for idx in:
        r_mm = r_arr[idx] * 1000.0
        m_pct = phases["X_martensite"][idx] * 100
        b_pct = phases["X_bainite"][idx] * 100
        fp_pct = phases["X_fp"][idx] * 100
        print(f"{r_mm:11.1f} | {m_pct:14.1f} | {b_pct:11.1f} | {fp_pct:20.1f} | {hrc_curve[idx]:14.1f}")

