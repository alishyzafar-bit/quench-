"""Grade-aware educational heat-treatment screening model for QuenchIQ 2.5."""
from dataclasses import dataclass
from math import exp, sqrt, log10
from typing import Dict, Optional
from grade_library import GRADES, get_grade, andrews_ms, barbier_ms

A1_C = 727.0
EUTECTOID_CARBON = 0.76
ACM_SLOPE_C_PER_WT_C = (1147.0 - A1_C) / (2.14 - EUTECTOID_CARBON)
ROOM_TEMPERATURE_C = 25.0
KOISTINEN_MARBURGER_ALPHA = 0.011

MEDIUM_INFO = {
    "Brine": {"factor": 1.55, "h_wm2k": 4500.0, "note": "Very severe quench (agitated brine); high distortion/cracking risk on complex shapes."},
    "Water": {"factor": 1.25, "h_wm2k": 2500.0, "note": "Severe quench; vapor blanket breakdown causes rapid heat extraction."},
    "Oil": {"factor": 0.75, "h_wm2k": 900.0, "note": "Moderate quench; ideal for alloy steels (4140, 4340) to minimize distortion."},
    "Air": {"factor": 0.28, "h_wm2k": 80.0, "note": "Gentle cooling (normalizing); only air-hardening grades form martensite."},
    "Furnace": {"factor": 0.10, "h_wm2k": 15.0, "note": "Very slow cooling (full annealing); produces coarse ferrite/pearlite."},
}
MEDIUMS = tuple(MEDIUM_INFO)


@dataclass(frozen=True)
class SimulationInputs:
    carbon: float
    aust_temp: int
    medium: str
    cooling_rate: float
    temper: bool = False
    temper_temp: int = 350
    grade: str = "Custom plain-carbon"
    composition: Optional[Dict[str, float]] = None

    def validate(self):
        if not 0.10 <= self.carbon <= 1.40:
            raise ValueError("Carbon content must be between 0.10 and 1.40 wt%.")
        if not 750 <= self.aust_temp <= 1100:
            raise ValueError("Austenitizing temperature must be between 750 and 1100 °C.")
        if self.medium not in MEDIUMS:
            raise ValueError(f"Unknown cooling medium: {self.medium}.")
        if not 0.05 <= self.cooling_rate <= 500.0:
            raise ValueError("Cooling rate must be between 0.05 and 500 °C/s.")
        if not 150 <= self.temper_temp <= 650:
            raise ValueError("Tempering temperature must be between 150 and 650 °C.")


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _normalize(values):
    cleaned = {k: max(0.0, float(v)) for k, v in values.items()}
    total = sum(cleaned.values())
    return {k: v * 100.0 / total for k, v in cleaned.items()} if total else {k: 0.0 for k in cleaned}


def eutectoid_class(c):
    if c < EUTECTOID_CARBON:
        return "Hypoeutectoid"
    elif c > EUTECTOID_CARBON:
        return "Hypereutectoid"
    return "Eutectoid"


def estimate_ac3(c, comp=None):
    comp = comp or {}
    ni = comp.get("Ni", 0.0)
    si = comp.get("Si", 0.0)
    mo = comp.get("Mo", 0.0)
    return 910.0 - 203.0 * sqrt(max(c, 0.0)) - 15.2 * ni + 44.7 * si + 31.5 * mo


def estimate_acm(c):
    return A1_C + ACM_SLOPE_C_PER_WT_C * (c - EUTECTOID_CARBON)


def critical_temperature(c, comp=None):
    cls = eutectoid_class(c)
    if cls == "Hypoeutectoid":
        return estimate_ac3(c, comp)
    elif cls == "Hypereutectoid":
        return estimate_acm(c)
    return A1_C


def critical_boundary_label(c):
    cls = eutectoid_class(c)
    if cls == "Hypoeutectoid":
        return "Ac3"
    elif cls == "Hypereutectoid":
        return "Acm"
    return "A1"


def koistinen_marburger_martensite(ms, final_temperature=ROOM_TEMPERATURE_C):
    if final_temperature >= ms:
        return 0.0
    return _clamp((1.0 - exp(-KOISTINEN_MARBURGER_ALPHA * (ms - final_temperature))) * 100.0, 0.0, 100.0)


def effective_cooling_rate(medium, base_rate):
    return base_rate * MEDIUM_INFO[medium]["factor"]


def physics_cooling_rate(medium: str, aust_temp: float, diameter_mm: float = 25.0, quenchant_temp: float = 25.0) -> float:
    h = MEDIUM_INFO[medium]["h_wm2k"]
    rho_cp = 3.8e6
    d_m = max(diameter_mm, 2.0) / 1000.0
    delta_t = max(aust_temp - quenchant_temp, 100.0) * 0.65
    rate = (4.0 * h * delta_t) / (rho_cp * d_m)
    return round(rate, 2)


def screening_nose(carbon, aust_temp, medium="Water", comp=None):
    comp = comp or {}
    mn = comp.get("Mn", 0.0)
    cr = comp.get("Cr", 0.0)
    mo = comp.get("Mo", 0.0)
    ni = comp.get("Ni", 0.0)

    hardenability_factor = 1.0 + (1.8 * mn) + (2.2 * cr) + (3.0 * mo) + (0.8 * ni)
    nose_temp = 650.0 - 80.0 * carbon - 15.0 * cr
    nose_time = (8.0 + 6.0 * carbon) * hardenability_factor
    critical_rate = max(0.05, (aust_temp - nose_temp) / nose_time)
    return nose_temp, nose_time, critical_rate


def _screening_phase_fractions(inputs, ms, rate):
    c = inputs.carbon
    nose_temp, nose_time, critical_rate = screening_nose(c, inputs.aust_temp, inputs.medium, inputs.composition)
    ratio = rate / critical_rate
    slow = _clamp(1.0 - 0.55 * ratio, 0.0, 1.0)
    bypass = 1.0 / (1.0 + exp(-3.0 * (ratio - 1.0)))

    km = koistinen_marburger_martensite(ms)
    mart = km * bypass
    high_c = _clamp((c - 0.65) / 0.75, 0.0, 1.0)
    ra = max(0.0, 100.0 - km) * bypass * high_c * 0.55
    bain = max(0.0, 100.0 - mart - ra) * 0.35 * exp(-((rate - 0.65 * critical_rate) / max(0.35 * critical_rate, 0.5)) ** 2)
    remaining = max(0.0, 100.0 - mart - ra - bain)

    if c < EUTECTOID_CARBON:
        ferrite = remaining * _clamp((EUTECTOID_CARBON - c) / (EUTECTOID_CARBON - 0.10), 0.0, 1.0) * slow
        pearlite = remaining - ferrite
        cementite = 0.0
    else:
        cementite = remaining * _clamp((c - EUTECTOID_CARBON) / (1.40 - EUTECTOID_CARBON), 0.0, 1.0) * slow
        pearlite = remaining - cementite
        ferrite = 0.0

    return _normalize({
        "Martensite": mart,
        "Bainite": bain,
        "Pearlite": pearlite,
        "Ferrite": ferrite,
        "Cementite": cementite,
        "Retained austenite": ra,
    })


def _hv_to_hrc(hv: float) -> float:
    if hv <= 210.0:
        return 15.0
    hrc = 115.6 - (19500.0 / hv) - (3.5e5 / (hv ** 2))
    return _clamp(hrc, 15.0, 68.0)


def _hardness_estimate(c, phases, temper, temper_temp, comp=None, cooling_rate_cs=25.0):
    comp = comp or {}
    si = comp.get("Si", 0.25)
    mn = comp.get("Mn", 0.70)
    ni = comp.get("Ni", 0.0)
    cr = comp.get("Cr", 0.0)
    mo = comp.get("Mo", 0.0)

    vr_hr = max(cooling_rate_cs * 3600.0, 1.0)
    log_vr = log10(vr_hr)

    hv_m = 127.0 + 949.0 * c + 27.0 * si + 11.0 * mn + 8.0 * ni + 16.0 * cr + 21.0 * log_vr
    hv_b = (
        -323.0 + 185.0 * c + 330.0 * si + 153.0 * mn + 65.0 * ni + 144.0 * cr + 191.0 * mo
        + log_vr * (89.0 + 53.0 * c - 55.0 * si - 22.0 * mn - 10.0 * ni - 20.0 * cr - 33.0 * mo)
    )
    hv_fp = (
        42.0 + 223.0 * c + 53.0 * si + 30.0 * mn + 12.6 * ni + 7.0 * cr + 19.0 * mo
        + log_vr * (10.0 - 19.0 * si + 4.0 * ni + 8.0 * cr)
    )

    f_m = phases["Martensite"] / 100.0
    f_b = phases["Bainite"] / 100.0
    f_fp = (phases["Ferrite"] + phases["Pearlite"] + phases["Cementite"]) / 100.0
    f_ra = phases["Retained austenite"] / 100.0

    hv_total = (f_m * max(hv_m, 250.0)) + (f_b * max(hv_b, 180.0)) + (f_fp * max(hv_fp, 120.0)) + (f_ra * 220.0)
    h = _hv_to_hrc(hv_total)

    if temper:
        temper_resistance = max(0.55, 0.80 - 0.12 * mo - 0.04 * cr)
        h -= temper_resistance * (max(0.0, temper_temp - 150.0) / 500.0) * max(0.0, h - 18.0)

    return _clamp(h, 15.0, 68.0)


def simulate(
    carbon,
    aust_temp,
    medium,
    cooling_rate=None,
    temper=False,
    temper_temp=350,
    grade="Custom plain-carbon",
    composition=None,
    diameter_mm=25.0,
    quenchant_temp=25.0,
):
    comp = (composition or get_grade(grade)).copy()
    comp["C"] = carbon

    if cooling_rate is None:
        effective = physics_cooling_rate(medium, aust_temp, diameter_mm, quenchant_temp)
    else:
        effective = effective_cooling_rate(medium, cooling_rate)

    inputs = SimulationInputs(carbon, aust_temp, medium, effective, temper, temper_temp, grade, comp)
    inputs.validate()

    ms_a = andrews_ms(comp)
    ms_b = barbier_ms(comp)
    ms = 0.5 * (ms_a + ms_b)
    mf = ms - 215.0

    phases = _screening_phase_fractions(inputs, ms, effective)
    hardness = _hardness_estimate(carbon, phases, temper, temper_temp, comp, effective)

    tensile = max(300.0, 420.0 + 19.0 * hardness + 120.0 * carbon)
    if temper:
        tensile = max(300.0, tensile - 0.45 * max(0.0, temper_temp - 150.0))
    ys = 0.82 * tensile

    primary = max(phases, key=phases.get)
    classification = eutectoid_class(carbon)
    critical = critical_temperature(carbon, comp)
    boundary = critical_boundary_label(carbon)
    target = critical + 20.0
    display = "Tempered martensite" if temper and primary == "Martensite" else primary

    explanations = {
        "Martensite": "The selected cooling condition and section size strongly favor martensitic transformation after bypassing the diffusional nose.",
        "Bainite": "The cooling path passes through an intermediate transformation window; exact bainite fractions require grade-specific CCT data.",
        "Ferrite": "For this hypoeutectoid composition and slower cooling rate, proeutectoid ferrite is predicted alongside pearlite.",
        "Cementite": "For this hypereutectoid composition and slower cooling rate, proeutectoid cementite is predicted alongside pearlite.",
        "Retained austenite": "High carbon and alloy additions depress Mf below room temperature, leaving untransformed austenite.",
        "Pearlite": "The cooling rate is slow enough for full diffusional decomposition into pearlite.",
    }

           return {
        "inputs": inputs,
        "phases": phases,
        "Ms": ms,
        "Mf": mf,
        "Ms_andrews": ms_a,
        "Ms_barbier": ms_b,
        "hardness": hardness,
        "tensile": tensile,
        "yield_strength": ys,
        "primary_phase": display,
        "phase_primary_key": primary,
        "classification": classification,
        "critical_temperature": critical,
        "critical_boundary": boundary,
        "aust_target": target,
        "aust_temp_ok": aust_temp >= target,
        "explanation": explanations[primary],
        "medium_note": MEDIUM_INFO[medium]["note"],
        "medium_factor": MEDIUM_INFO[medium]["factor"],
        "effective_cooling_rate": effective,
        "km_martensite_room_temp": koistinen_marburger_martensite(ms),
        "composition": comp,
        "grade": grade,
        "model_scope": "QuenchIQ 2.5 physics-informed screening: cylindrical lumped-capacitance heat transfer, alloy-shifted CCT nose, Andrews/Barbier Ms, and Maynier phase-hardness models.",
    }


ASM_BENCHMARKS = [
    {"grade": "AISI 1045", "C": 0.45, "medium": "Water", "dia_mm": 12.0, "exp_ms": 345.0, "exp_hrc": 58.0, "source": "ASM Vol. 4 (Water quench, Ø 12.5 mm)"},
    {"grade": "AISI 4140", "C": 0.40, "medium": "Oil", "dia_mm": 25.0, "exp_ms": 340.0, "exp_hrc": 55.0, "source": "ASM Vol. 4 (Oil quench, Ø 25 mm)"},
    {"grade": "AISI 4340", "C": 0.40, "medium": "Oil", "dia_mm": 50.0, "exp_ms": 310.0, "exp_hrc": 56.0, "source": "ASM Vol. 4 (Oil quench, Ø 50 mm)"},
    {"grade": "AISI 8620", "C": 0.20, "medium": "Water", "dia_mm": 15.0, "exp_ms": 415.0, "exp_hrc": 44.0, "source": "ASM Vol. 4 (Water quench, Ø 15 mm)"},
]


def run_validation_benchmark():
    rows = []
    for b in ASM_BENCHMARKS:
        grade_key = next((k for k in GRADES if b["grade"] in k), None)
        comp = get_grade(grade_key) if grade_key else {"C": b["C"]}
        res = simulate(
            b["C"], 850, b["medium"], cooling_rate=None,
            grade=grade_key or b["grade"], composition=comp, diameter_mm=b["dia_mm"]
        )
        ms_err = res["Ms"] - b["exp_ms"]
        hrc_err = res["hardness"] - b["exp_hrc"]
        rows.append({
            "Grade & Condition": b["source"],
            "Exp. Ms (°C)": b["exp_ms"],
            "Pred. Ms (°C)": round(res["Ms"], 1),
            "Ms Diff (°C)": f"{ms_err:+.1f}",
            "Exp. Hardness (HRC)": b["exp_hrc"],
            "Pred. Hardness (HRC)": round(res["hardness"], 1),
            "HRC Diff": f"{hrc_err:+.1f}",
        })
    return rows
