import numpy as np

def tdma_solver(a, b, c, d):
    """
    Thomas Algorithm (Tridiagonal Matrix Algorithm) for fast 1D implicit solving.
    """
    n = len(d)
    c_prime = np.zeros(n - 1)
    d_prime = np.zeros(n)
    x = np.zeros(n)

    c_prime[0] = c[0] / b[0]
    d_prime[0] = d[0] / b[0]

    for i in range(1, n - 1):
        denom = b[i] - a[i - 1] * c_prime[i - 1]
        c_prime[i] = c[i] / denom
        d_prime[i] = (d[i] - a[i - 1] * d_prime[i - 1]) / denom

    d_prime[n - 1] = (d[n - 1] - a[n - 2] * d_prime[n - 2]) / (b[n - 1] - a[n - 2] * c_prime[n - 2])

    x[n - 1] = d_prime[n - 1]
    for i in range(n - 2, -1, -1):
        x[i] = d_prime[i] - c_prime[i] * x[i + 1]

    return x


# =====================================================================
# MILESTONE 1B: Temperature-Dependent Material & Quenchant Properties
# =====================================================================

def get_steel_k(T):
    """
    Temperature-dependent thermal conductivity k(T) [W/(m.K)] for low-alloy steel.
    """
    T_arr = np.array([20, 200, 400, 600, 750, 800, 900])
    k_arr = np.array([42.6, 42.2, 37.7, 33.1, 28.5, 26.0, 27.2])
    return np.interp(T, T_arr, k_arr)


def get_steel_cp(T):
    """
    Base specific heat capacity cp(T) [J/(kg.K)] including Curie point peak (~750°C).
    """
    T_arr = np.array([20, 200, 400, 600, 700, 750, 800, 900])
    cp_arr = np.array([473, 519, 586, 712, 850, 1150, 620, 640])
    return np.interp(T, T_arr, cp_arr)


def get_quenchant_h(T_surf, medium="oil", agitation=1.0):
    """
    Dynamic heat transfer coefficient h(T) [W/(m^2.K)] modeling:
    1. Vapor blanket (Film boiling)
    2. Nucleate boiling peak (Leidenfrost collapse)
    3. Liquid convection
    """
    if medium.lower() == "water":
        T_points = np.array([20, 100, 250, 450, 650, 750, 850])
        h_points = np.array([1500, 4000, 9500, 12000, 7000, 2500, 1000])
    elif medium.lower() == "polymer":
        T_points = np.array([20, 100, 250, 400, 580, 700, 850])
        h_points = np.array([900, 2200, 5500, 6500, 4500, 1500, 700])
    else:  # Standard Quench Oil (default)
        T_points = np.array([20, 150, 300, 480, 600, 700, 850])
        h_points = np.array([400, 1000, 2400, 3000, 2600, 1200, 600])

    h_val = np.interp(T_surf, T_points, h_points) * agitation
    return float(h_val)


# =====================================================================
# MILESTONE 1C: Latent Heat Source & Effective Cp Coupling
# =====================================================================

def get_latent_heat_cp_boost(T, cooling_rate, Ms=350.0, Mf=150.0, Ar3=760.0, Ar1=650.0):
    """
    Phase transformation ke dauran kharij hone wali latent heat ko
    Effective Specific Heat (cp_eff = cp + dH/dT) mein shamil karta hai.
    - Diffusional (Ferrite/Pearlite): ~75,000 J/kg (slow cooling mein Ar3 se Ar1 ke darmiyan)
    - Displacive (Martensite): ~80,000 J/kg (fast cooling mein Ms se Mf ke darmiyan)
    """
    cp_latent = np.zeros_like(T, dtype=float)
    
    # Latent heat values [J/kg]
    dH_diffusional = 75000.0
    dH_martensite = 80000.0

    for i in range(len(T)):
        # Agar cooling rate slow/moderate hai (< 25 °C/s), toh diffusional transformation hogi
        if Ar1 <= T[i] <= Ar3:
            dT_range = max(Ar3 - Ar1, 1.0)
            cp_latent[i] = dH_diffusional / dT_range

        # Agar temperature Ms aur Mf ke darmiyan hai, toh martensitic latent heat release hogi
        elif Mf <= T[i] <= Ms:
            dT_range = max(Ms - Mf, 1.0)
            cp_latent[i] = dH_martensite / dT_range

    return cp_latent


# =====================================================================
# Complete Phase 1: 1D Radial Nonlinear Thermal Solver (with Latent Heat)
# =====================================================================

def recommended_sim_time(dia_mm, medium="oil", agitation=1.0):
    """Time (s) long enough for the core to cool below ~100 C (diffusion scaling d^2)."""
    k = {"water": 0.05, "polymer": 0.09, "oil": 0.13}.get(str(medium).lower(), 0.13)
    return float(min(1800.0, max(60.0, k * dia_mm ** 2 / max(agitation, 0.5) ** 0.3)))


def solve_1d_thermal_engine(
    radius_m=0.025,       # 25 mm radius (50 mm diameter bar)
    T_initial=850.0,      # Austenitizing temperature (°C)
    T_fluid=30.0,         # Bath temperature (°C)
    medium="oil",         # "water", "oil", or "polymer"
    agitation=1.0,        # Agitation multiplier
    rho=7850.0,           # Density (kg/m^3)
    Ms=350.0,             # Martensite start temp (°C)
    Mf=150.0,             # Martensite finish temp (°C)
    total_time=40.0,      # Total time (s)
    dt=0.05,              # Time step (s)
    n_nodes=51            # Radial nodes
):
    dr = radius_m / (n_nodes - 1)
    r = np.linspace(0, radius_m, n_nodes)

    n_steps = int(total_time / dt)
    time_array = np.linspace(0, total_time, n_steps + 1)

    T_history = np.zeros((n_steps + 1, n_nodes))
    T = np.full(n_nodes, T_initial, dtype=float)
    T_prev = T.copy()
    T_history[0, :] = T

    for step in range(1, n_steps + 1):
        # Har node ka cooling rate (°C/s) calculate karein
        cooling_rate = (T - T_prev) / dt

        # Base properties k(T) aur cp(T)
        k_nodes = get_steel_k(T)
        cp_base = get_steel_cp(T)
        
        # Latent heat ka izafa (Effective Cp)
        cp_latent = get_latent_heat_cp_boost(T, cooling_rate, Ms=Ms, Mf=Mf)
        cp_eff = cp_base + cp_latent

        alpha_nodes = k_nodes / (rho * cp_eff)
        h_surf = get_quenchant_h(T[-1], medium=medium, agitation=agitation)

        a = np.zeros(n_nodes - 1)
        b = np.zeros(n_nodes)
        c = np.zeros(n_nodes - 1)
        d = np.zeros(n_nodes)

        # 1. Center Node (i = 0)
        Fo_0 = (alpha_nodes[0] * dt) / (dr ** 2)
        b[0] = 1.0 + 2.0 * Fo_0
        c[0] = -2.0 * Fo_0
        d[0] = (1.0 - 2.0 * Fo_0) * T[0] + 2.0 * Fo_0 * T[1]

        # 2. Interior Nodes (i = 1 to n_nodes - 2)
        for i in range(1, n_nodes - 1):
            r_i = r[i]
            k_minus = 0.5 * (k_nodes[i - 1] + k_nodes[i])
            k_plus = 0.5 * (k_nodes[i] + k_nodes[i + 1])

            cap = rho * cp_eff[i] * (dr ** 2) / dt
            coeff_minus = 0.5 * (k_minus / cap) * (1.0 - dr / (2.0 * r_i))
            coeff_plus = 0.5 * (k_plus / cap) * (1.0 + dr / (2.0 * r_i))

            a[i - 1] = -coeff_minus
            b[i] = 1.0 + coeff_minus + coeff_plus
            c[i] = -coeff_plus

            d[i] = (
                coeff_minus * T[i - 1]
                + (1.0 - coeff_minus - coeff_plus) * T[i]
                + coeff_plus * T[i + 1]
            )

        # 3. Surface Node (i = n_nodes - 1)
        k_surf = k_nodes[-1]
        Fo_surf = (alpha_nodes[-1] * dt) / (dr ** 2)
        Biot_grid = (h_surf * dr) / k_surf
        factor_surf = 1.0 + dr / (2.0 * radius_m)

        a[n_nodes - 2] = -Fo_surf
        b[n_nodes - 1] = 1.0 + Fo_surf * (1.0 + Biot_grid * factor_surf)

        d[n_nodes - 1] = (
            Fo_surf * T[n_nodes - 2]
            + (1.0 - Fo_surf * (1.0 + Biot_grid * factor_surf)) * T[n_nodes - 1]
            + 2.0 * Fo_surf * Biot_grid * factor_surf * T_fluid
        )

        # Update temperatures
        T_prev = T.copy()
        T = tdma_solver(a, b, c, d)
        T_history[step, :] = T

    return time_array, r, T_history


# --- Phase 1 Verification Run ---
if __name__ == "__main__":
    t_arr, r_arr, T_hist = solve_1d_thermal_engine(medium="oil", total_time=30.0)
    print("=== Phase 1 Complete: Oil Quench (50mm Dia Bar with Latent Heat) ===")
    print("Time (s) | Core (°C) | 1/4-Radius (°C) | Surface (°C)")
    print("-" * 60)
    for t_check in [0.0, 2.0, 5.0, 10.0, 15.0, 25.0, 30.0]:
        idx = int(t_check / 0.05)
        # Node 0 = Core, Node 37 = 3/4 from center (1/4 depth from surface), Node 50 = Surface
        print(f"{t_check:8.1f} | {T_hist[idx, 0]:9.2f} | {T_hist[idx, 37]:15.2f} | {T_hist[idx, -1]:12.2f}")
