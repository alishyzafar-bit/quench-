import numpy as np

def tdma_solver(a, b, c, d):
    """
    Thomas Algorithm (Tridiagonal Matrix Algorithm)
    Ax = d ko bohat tezi se solve karne ke liye.
    a: lower diagonal, b: main diagonal, c: upper diagonal, d: right-hand side
    """
    n = len(d)
    c_prime = np.zeros(n - 1)
    d_prime = np.zeros(n)
    x = np.zeros(n)

    # Forward elimination
    c_prime[0] = c[0] / b[0]
    d_prime[0] = d[0] / b[0]

    for i in range(1, n - 1):
        denom = b[i] - a[i - 1] * c_prime[i - 1]
        c_prime[i] = c[i] / denom
        d_prime[i] = (d[i] - a[i - 1] * d_prime[i - 1]) / denom

    d_prime[n - 1] = (d[n - 1] - a[n - 2] * d_prime[n - 2]) / (b[n - 1] - a[n - 2] * c_prime[n - 2])

    # Back substitution
    x[n - 1] = d_prime[n - 1]
    for i in range(n - 2, -1, -1):
        x[i] = d_prime[i] - c_prime[i] * x[i + 1]

    return x


def solve_1d_radial_quench(
    radius_m=0.025,       # Bar ka radius (meters mein, e.g., 25 mm = 0.025 m)
    T_initial=850.0,      # Shuruati austenitizing temperature (°C)
    T_fluid=25.0,         # Quenching fluid ka temperature (°C)
    h=2500.0,             # Heat transfer coefficient (W/m^2.K)
    k=35.0,               # Thermal conductivity (W/m.K)
    rho=7850.0,           # Density (kg/m^3)
    cp=500.0,             # Specific heat capacity (J/kg.K)
    total_time=30.0,      # Total simulation time (seconds)
    dt=0.05,              # Time step (seconds)
    n_nodes=51            # Center se surface tak nodes ki tadad
):
    """
    1D Cylindrical Transient Heat Conduction Solver (Crank-Nicolson Method)
    """
    # 1. Spatial Grid (Radius ko chotay hisson mein baantna)
    dr = radius_m / (n_nodes - 1)
    r = np.linspace(0, radius_m, n_nodes)
    
    # Thermal diffusivity (alpha) aur Fourier number (Fo)
    alpha = k / (rho * cp)
    Fo = (alpha * dt) / (dr ** 2)
    Biot_grid = (h * dr) / k

    # Time steps ki tadad
    n_steps = int(total_time / dt)
    time_array = np.linspace(0, total_time, n_steps + 1)

    # Temperature history store karne ke liye array (Rows = time, Columns = nodes)
    T_history = np.zeros((n_steps + 1, n_nodes))
    T = np.full(n_nodes, T_initial, dtype=float)
    T_history[0, :] = T

    # 2. Crank-Nicolson Matrix Coefficients banana (A * T_new = B * T_old + boundary)
    a = np.zeros(n_nodes - 1)  # Lower diagonal
    b = np.zeros(n_nodes)      # Main diagonal
    c = np.zeros(n_nodes - 1)  # Upper diagonal

    # Node 0: Center (r = 0) -> Symmetry boundary condition (dT/dr = 0)
    # Cylindrical coordinates mein r -> 0 par limit lagane se factor 2 aata hai
    b[0] = 1.0 + 2.0 * Fo
    c[0] = -2.0 * Fo

    # Interior Nodes (i = 1 se n_nodes - 2 tak)
    for i in range(1, n_nodes - 1):
        r_i = r[i]
        a[i - 1] = -0.5 * Fo * (1.0 - dr / (2.0 * r_i))
        b[i] = 1.0 + Fo
        c[i] = -0.5 * Fo * (1.0 + dr / (2.0 * r_i))

    # Node N-1: Surface (r = R) -> Convection boundary condition
    factor_surf = 1.0 + dr / (2.0 * radius_m)
    a[n_nodes - 2] = -Fo
    b[n_nodes - 1] = 1.0 + Fo * (1.0 + Biot_grid * factor_surf)

    # 3. Time-Stepping Loop (Har lamhay ka temperature calculate karna)
    for step in range(1, n_steps + 1):
        d = np.zeros(n_nodes)

        # Right-hand side (d) for Center Node (i = 0)
        d[0] = (1.0 - 2.0 * Fo) * T[0] + 2.0 * Fo * T[1]

        # Right-hand side (d) for Interior Nodes
        for i in range(1, n_nodes - 1):
            r_i = r[i]
            coeff_minus = 0.5 * Fo * (1.0 - dr / (2.0 * r_i))
            coeff_plus = 0.5 * Fo * (1.0 + dr / (2.0 * r_i))
            d[i] = coeff_minus * T[i - 1] + (1.0 - Fo) * T[i] + coeff_plus * T[i + 1]

        # Right-hand side (d) for Surface Node (i = n_nodes - 1)
        d[n_nodes - 1] = (
            Fo * T[n_nodes - 2]
            + (1.0 - Fo * (1.0 + Biot_grid * factor_surf)) * T[n_nodes - 1]
            + 2.0 * Fo * Biot_grid * factor_surf * T_fluid
        )

        # Agla time step solve karna
        T = tdma_solver(a, b, c, d)
        T_history[step, :] = T

    return time_array, r, T_history


# --- Testing the Code ---
if __name__ == "__main__":
    time_arr, r_arr, T_hist = solve_1d_radial_quench()

    # Kuch mukhtalif waqt par Core (Node 0), Mid-radius (Node 25), aur Surface (Node 50) ka temp check karein
    print("Time (s) | Core Temp (°C) | Mid-Radius (°C) | Surface Temp (°C)")
    print("-" * 65)
    for t_check in [0.0, 1.0, 5.0, 10.0, 20.0, 30.0]:
        idx = int(t_check / 0.05)
        core_T = T_hist[idx, 0]
        mid_T = T_hist[idx, 25]
        surf_T = T_hist[idx, -1]
        print(f"{t_check:8.1f} | {core_T:14.2f} | {mid_T:15.2f} | {surf_T:17.2f}")
