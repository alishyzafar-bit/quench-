MEDIUM_INFO = {
    "Brine": {"factor": 1.55, "h_wm2k": 4500.0, "note": "Very severe quench (agitated brine); high distortion/cracking risk on complex shapes."},
    "Water": {"factor": 1.25, "h_wm2k": 2500.0, "note": "Severe quench; vapor blanket breakdown causes rapid heat extraction."},
    "Oil": {"factor": 0.75, "h_wm2k": 900.0, "note": "Moderate quench; ideal for alloy steels (4140, 4340) to minimize distortion."},
    "Air": {"factor": 0.28, "h_wm2k": 80.0, "note": "Gentle cooling (normalizing); only air-hardening grades form martensite."},
    "Furnace": {"factor": 0.10, "h_wm2k": 15.0, "note": "Very slow cooling (full annealing); produces coarse ferrite/pearlite."},
}

def physics_cooling_rate(medium: str, aust_temp: float, diameter_mm: float = 25.0, quenchant_temp: float = 25.0) -> float:
    """
    Calculates average cooling rate (°C/s) between austenitizing temp and 500°C nose
    using a cylindrical lumped-capacitance heat transfer approximation.
    """
    h = MEDIUM_INFO[medium]["h_wm2k"]
    rho_cp = 3.8e6  # J/(m^3·K) typical for steel
    d_m = max(diameter_mm, 2.0) / 1000.0
    # Characteristic temperature driving force around the pearlite nose (~550°C)
    delta_t = max(aust_temp - quenchant_temp, 100.0) * 0.65
    rate = (4.0 * h * delta_t) / (rho_cp * d_m)
    return round(rate, 2)

def simulate(carbon, aust_temp, medium, cooling_rate=None, temper=False, temper_temp=350, grade="Custom plain-carbon", composition=None, diameter_mm=25.0, quenchant_temp=25.0):
    comp = (composition or get_grade(grade)).copy()
    comp["C"] = carbon
    
    # If cooling_rate is not manually forced (like in Jominy), compute from geometry & quenchant
    if cooling_rate is None:
        effective = physics_cooling_rate(medium, aust_temp, diameter_mm, quenchant_temp)
        base_rate_for_validation = _clamp(effective, 0.5, 100.0)
    else:
        effective = effective_cooling_rate(medium, cooling_rate)
        base_rate_for_validation = cooling_rate

    inputs = SimulationInputs(carbon, aust_temp, medium, base_rate_for_validation, temper, temper_temp, grade, comp)
    inputs.validate()
    
    # ... baqi saara code same rahega, bas neeche effective_cooling_rate mein `effective` use hoga!

# steel_library.py (or top of engine.py)
# engine.py mein in functions ko update karein:

def estimate_ac3(c, comp=None):
    comp = comp or {}
    ni = comp.get("Ni", 0.0)
    si = comp.get("Si", 0.0)
    mo = comp.get("Mo", 0.0)
    return 910.0 - 203.0 * sqrt(max(c, 0.0)) - 15.2 * ni + 44.7 * si + 31.5 * mo

def critical_temperature(c, comp=None):
    cls = eutectoid_class(c)
    if cls == "Hypoeutectoid":
        return estimate_ac3(c, comp)
    elif cls == "Hypereutectoid":
        return estimate_acm(c)
    return A1_C

def screening_nose(carbon, aust_temp, medium="Water", comp=None):
    comp = comp or {}
    mn = comp.get("Mn", 0.0)
    cr = comp.get("Cr", 0.0)
    mo = comp.get("Mo", 0.0)
    ni = comp.get("Ni", 0.0)
    
    # Alloying elements retard pearlite/bainite nucleation (shift CCT nose right)
    hardenability_factor = 1.0 + (1.8 * mn) + (2.2 * cr) + (3.0 * mo) + (0.8 * ni)
    
    nose_temp = 650.0 - 80.0 * carbon - 15.0 * cr
    nose_time = (8.0 + 6.0 * carbon) * hardenability_factor
    critical_rate = max(0.05, (aust_temp - nose_temp) / nose_time)
    return nose_temp, nose_time, critical_rate

def _hardness_estimate(c, phases, temper, temper_temp, comp=None):
    comp = comp or {}
    mn = comp.get("Mn", 0.0)
    si = comp.get("Si", 0.0)
    cr = comp.get("Cr", 0.0)
    mo = comp.get("Mo", 0.0)
    
    # Solid solution strengthening contribution from alloying elements
    alloy_boost = (1.2 * mn) + (1.5 * si) + (1.1 * cr) + (1.8 * mo)
    
    h = _clamp(18.0 + 23.0 * c + 0.30 * phases["Martensite"] + 0.12 * phases["Bainite"] + alloy_boost, 15.0, 68.0)
    if temper:
        # Mo and Cr resist softening during tempering (secondary hardening effect)
        temper_resistance = max(0.55, 0.80 - 0.12 * mo - 0.04 * cr)
        h -= temper_resistance * (max(0.0, temper_temp - 150.0) / 500.0) * max(0.0, h - 18.0)
    return _clamp(h, 15.0, 68.0)

import math

STEEL_GRADES = {
    "AISI 1045 (Medium-Carbon)": {
        "family": "Medium-Carbon Steel",
        "spec": "ASTM A29 / SAE J403",
        "comp": {"C": 0.45, "Mn": 0.75, "Si": 0.25, "Cr": 0.0, "Ni": 0.0, "Mo": 0.0},
    },
    "AISI 4140 (Cr-Mo Alloy)": {
        "family": "Chromium-Molybdenum Steel",
        "spec": "ASTM A29 / SAE J404",
        "comp": {"C": 0.40, "Mn": 0.88, "Si": 0.25, "Cr": 0.95, "Ni": 0.0, "Mo": 0.20},
    },
    "AISI 4340 (Ni-Cr-Mo Alloy)": {
        "family": "Nickel-Chromium-Molybdenum Steel",
        "spec": "ASTM A29 / AMS 6414",
        "comp": {"C": 0.40, "Mn": 0.70, "Si": 0.25, "Cr": 0.80, "Ni": 1.83, "Mo": 0.25},
    },
    "AISI 8620 (Case Hardening)": {
        "family": "Nickel-Chromium-Molybdenum Steel",
        "spec": "ASTM A29 / SAE J404",
        "comp": {"C": 0.20, "Mn": 0.80, "Si": 0.25, "Cr": 0.50, "Ni": 0.55, "Mo": 0.20},
    },
    "AISI 52100 (Bearing Steel)": {
        "family": "High-Carbon Chromium Steel",
        "spec": "ASTM A295",
        "comp": {"C": 1.00, "Mn": 0.35, "Si": 0.25, "Cr": 1.45, "Ni": 0.0, "Mo": 0.0},
    },
    "AISI 304 (Austenitic Stainless)": {
        "family": "Austenitic Stainless Steel",
        "spec": "ASTM A240",
        "comp": {"C": 0.04, "Mn": 1.00, "Si": 0.50, "Cr": 18.5, "Ni": 9.25, "Mo": 0.0},
    },
}

def calculate_critical_temps(comp: dict) -> dict:
    """
    Calculates Ms, Mf, and Ac3 using Andrews' empirical linear equations.
    Returns temperatures in Celsius along with model validity warnings.
    """
    C = comp.get("C", 0.0)
    Mn = comp.get("Mn", 0.0)
    Si = comp.get("Si", 0.0)
    Cr = comp.get("Cr", 0.0)
    Ni = comp.get("Ni", 0.0)
    Mo = comp.get("Mo", 0.0)

    warnings = []
    if Cr > 5.0 or Ni > 5.0:
        warnings.append(
            "High alloy content (Cr or Ni > 5 wt%): Austenitic/stainless behavior dominates; "
            "Andrews' low-alloy Ms formula is outside its valid calibration range."
        )
    if C > 0.60:
        warnings.append(
            "Carbon > 0.60 wt%: Ms is depressed below linear predictions, and retained austenite "
            "becomes significant (Mf may fall below room temperature)."
        )

    # Andrews' Linear Ms Equation (°C)
    ms = 539.0 - (423.0 * C) - (30.4 * Mn) - (17.7 * Ni) - (12.1 * Cr) - (7.5 * Mo)
    mf = ms - 215.0

    # Andrews' Ac3 Equation (°C)
    ac3 = 910.0 - (203.0 * math.sqrt(max(C, 0.0))) - (15.2 * Ni) + (44.7 * Si) + (31.5 * Mo)

    return {
        "Ms_C": round(ms, 1),
        "Mf_C": round(mf, 1),
        "Ac3_C": round(ac3, 1),
        "model_source": "Andrews (1965) Empirical Linear Model",
        "warnings": warnings,
    }
"""Grade-aware educational heat-treatment screening model for QuenchIQ."""
from dataclasses import dataclass
from math import exp, sqrt
from typing import Dict, Optional
from grade_library import get_grade, andrews_ms, barbier_ms

A1_C=727.0; EUTECTOID_CARBON=0.76; ACM_SLOPE_C_PER_WT_C=(1147.0-A1_C)/(2.14-EUTECTOID_CARBON); ROOM_TEMPERATURE_C=25.0; KOISTINEN_MARBURGER_ALPHA=0.011
MEDIUM_INFO={"Brine":{"factor":1.55,"note":"Very severe screening condition; concentration, agitation and temperature can change the real cooling curve."},"Water":{"factor":1.25,"note":"Severe screening condition; agitation, temperature and geometry strongly affect the real rate."},"Oil":{"factor":0.75,"note":"Moderate screening condition; oil type, viscosity and temperature strongly affect the real rate."},"Air":{"factor":0.28,"note":"Gentle screening condition; section size and airflow dominate the real cooling rate."},"Furnace":{"factor":0.10,"note":"Very gentle screening condition; furnace schedule and part size determine the real curve."}}
MEDIUMS=tuple(MEDIUM_INFO)
@dataclass(frozen=True)
class SimulationInputs:
    carbon:float; aust_temp:int; medium:str; cooling_rate:float; temper:bool=False; temper_temp:int=350; grade:str="Custom plain-carbon"; composition:Optional[Dict[str,float]]=None
    def validate(self):
        if not .10<=self.carbon<=1.40: raise ValueError("Carbon content must be between 0.10 and 1.40 wt%.")
        if not 750<=self.aust_temp<=1100: raise ValueError("Austenitizing temperature must be between 750 and 1100 °C.")
        if self.medium not in MEDIUMS: raise ValueError(f"Unknown cooling medium: {self.medium}.")
        if not .5<=self.cooling_rate<=100: raise ValueError("Cooling rate must be between 0.5 and 100 °C/s.")
        if not 150<=self.temper_temp<=650: raise ValueError("Tempering temperature must be between 150 and 650 °C.")
def _clamp(v,lo,hi): return max(lo,min(hi,v))
def _normalize(values):
    cleaned={k:max(0.0,float(v)) for k,v in values.items()}; total=sum(cleaned.values()); return {k:v*100/total for k,v in cleaned.items()} if total else {k:0.0 for k in cleaned}
def eutectoid_class(c): return "Hypoeutectoid" if c<EUTECTOID_CARBON else ("Hypereutectoid" if c>EUTECTOID_CARBON else "Eutectoid")
def estimate_ac3(c): return 910.0-203.0*sqrt(max(c,0.0))-15.2*c
def estimate_acm(c): return A1_C+ACM_SLOPE_C_PER_WT_C*(c-EUTECTOID_CARBON)
def critical_temperature(c): return estimate_ac3(c) if eutectoid_class(c)=="Hypoeutectoid" else (estimate_acm(c) if eutectoid_class(c)=="Hypereutectoid" else A1_C)
def critical_boundary_label(c): return "Ac3" if eutectoid_class(c)=="Hypoeutectoid" else ("Acm" if eutectoid_class(c)=="Hypereutectoid" else "A1")
def estimate_ms(c): return 545.0-601.2*(1.0-exp(-0.868*c))
def estimate_mf(ms): return ms-215.0
def koistinen_marbürger_martensite(ms,final_temperature=ROOM_TEMPERATURE_C):
    if final_temperature>=ms:return 0.0
    return _clamp((1.0-exp(-KOISTINEN_MARBURGER_ALPHA*(ms-final_temperature)))*100,0,100)
def effective_cooling_rate(medium,base_rate): return base_rate*MEDIUM_INFO[medium]["factor"]
def screening_nose(carbon,aust_temp,medium="Water"):
    nose_temp=650.0-80.0*carbon; nose_time=8.0+6.0*carbon; critical_rate=max(.1,(aust_temp-nose_temp)/nose_time); return nose_temp,nose_time,critical_rate
def _screening_phase_fractions(inputs,ms):
    c=inputs.carbon; rate=effective_cooling_rate(inputs.medium,inputs.cooling_rate); nose_temp,nose_time,critical_rate=screening_nose(c,inputs.aust_temp,inputs.medium); ratio=rate/critical_rate; slow=_clamp(1-.55*ratio,0,1); bypass=1/(1+exp(-3*(ratio-1))); km=koistinen_marbürger_martensite(ms); mart=km*bypass; high_c=_clamp((c-.65)/.75,0,1); ra=max(0,100-km)*bypass*high_c*.55; bain=max(0,100-mart-ra)*.35*exp(-((rate-.65*critical_rate)/max(.35*critical_rate,.5))**2); remaining=max(0,100-mart-ra-bain)
    if c<EUTECTOID_CARBON: ferrite=remaining*_clamp((EUTECTOID_CARBON-c)/(EUTECTOID_CARBON-.10),0,1)*slow; pearlite=remaining-ferrite; cementite=0
    else: cementite=remaining*_clamp((c-EUTECTOID_CARBON)/(1.40-EUTECTOID_CARBON),0,1)*slow; pearlite=remaining-cementite; ferrite=0
    return _normalize({"Martensite":mart,"Bainite":bain,"Pearlite":pearlite,"Ferrite":ferrite,"Cementite":cementite,"Retained austenite":ra})
def _hardness_estimate(c,phases,temper,temper_temp):
    h=_clamp(18+23*c+.30*phases["Martensite"]+.12*phases["Bainite"],15,68)
    if temper:h-=.80*(max(0,temper_temp-150)/500)*max(0,h-18)
    return _clamp(h,15,68)
def simulate(carbon,aust_temp,medium,cooling_rate,temper=False,temper_temp=350,grade="Custom plain-carbon",composition=None):
    comp=(composition or get_grade(grade)).copy(); comp["C"]=carbon; inputs=SimulationInputs(carbon,aust_temp,medium,cooling_rate,temper,temper_temp,grade,comp); inputs.validate(); ms_a=andrews_ms(comp); ms_b=barbier_ms(comp); ms=.5*(ms_a+ms_b); mf=ms-215; phases=_screening_phase_fractions(inputs,ms); hardness=_hardness_estimate(carbon,phases,temper,temper_temp); tensile=max(300,420+19*hardness+120*carbon); tensile=max(300,tensile-.45*max(0,temper_temp-150)) if temper else tensile; ys=.82*tensile; primary=max(phases,key=phases.get); classification=eutectoid_class(carbon); critical=critical_temperature(carbon); boundary=critical_boundary_label(carbon); target=critical+20; effective=effective_cooling_rate(medium,cooling_rate); display="Tempered martensite" if temper and primary=="Martensite" else primary
    explanations={"Martensite":"The selected cooling condition strongly favors martensitic transformation after the diffusional-transformation window is bypassed.","Bainite":"The screening model places cooling in an intermediate transformation range; exact bainite behavior requires grade-specific CCT data.","Ferrite":"For this hypoeutectoid composition and relatively slow cooling, proeutectoid ferrite is predicted alongside pearlite.","Cementite":"For this hypereutectoid composition and relatively slow cooling, proeutectoid cementite is predicted alongside pearlite.","Retained austenite":"The screening model indicates that some austenite may remain untransformed at room temperature; this is sensitive to chemistry and cooling history.","Pearlite":"The screening model predicts pearlite as the dominant diffusional product."}
    return {"inputs":inputs,"phases":phases,"Ms":ms,"Mf":mf,"Ms_andrews":ms_a,"Ms_barbier":ms_b,"hardness":hardness,"tensile":tensile,"yield_strength":ys,"primary_phase":display,"phase_primary_key":primary,"classification":classification,"critical_temperature":critical,"critical_boundary":boundary,"aust_target":target,"aust_temp_ok":aust_temp>=target,"explanation":explanations[primary],"medium_note":MEDIUM_INFO[medium]["note"],"medium_factor":MEDIUM_INFO[medium]["factor"],"effective_cooling_rate":effective,"km_martensite_room_temp":koistinen_marbürger_martensite(ms),"composition":comp,"grade":grade,"model_scope":"Grade-aware educational screening: alloy-sensitive Ms estimates use Andrews and Barbier-style empirical relationships. Transformation kinetics, cooling curves and properties remain screening estimates; no grade-specific experimental CCT/TTT dataset is used yet."}
