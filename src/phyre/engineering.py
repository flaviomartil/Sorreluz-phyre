"""Universal Engineering, Math & Physics Kernel for PhyRE.

Applies domain-independent conservation laws and systems-engineering checks to any physical product:
 1. Conservation of Energy, Ohm's Law, Ampacity & Steady-State Thermal Equilibrium (Newton's Law of Cooling)
 2. Classical Rotational Mechanics (P = tau * omega conservation)
 3. Conservation of Space (3D packing density) & 1D Tolerance Stack-Up (Worst-Case and Root-Sum-Square)
 4. 3D Rigid-Body Non-Interpenetration (Pairwise Solid Collision Detection)
 5. Typed Interface Control Document (ICD) Graph Solver (mating & safety-factor margins)
 6. Failure Mode & Effects Analysis (FMEA Risk Priority Number) & Design for Manufacturing/Assembly (DFMA)
 7. Static Equilibrium, Center of Gravity & Tipping Stability (theta_tip >= 15 deg)
 8. Solid Mechanics: Plate Bending Stress, Deflection (delta <= L/200) & Shaft Torsional Shear (von Mises)
 9. Fluid & Airflow Mechanics: Pressure-Curve Margin, Hydrostatic Head, Velocity Choking & Hoop Burst Stress
10. Electrical Transients: Two-Way Wire Voltage Drop, Inductive Flyback, Stall/Inrush Current & Battery C-Rate
11. Dynamics & Vibration Isolation (f_drive / f_n > sqrt(2) resonance avoidance)
12. Assembly Geometry: Minimum Tube/Cable Bend Radius, Wall Thickness & Fastener Edge Margin
13. Material Science & Safety: Galvanic Corrosion, Polymer Heat Deflection & Wet-to-Dry Electrical Clearance
14. Acoustics & Psychoacoustics: Logarithmic Decibel Addition & Speed-Derating Noise Savings
15. Ergonomics & Human Safety Physiology: ISO 13732-1 Burn Thresholds, Tank Lift Mass & Pinch-Point Guarding
16. Microbiology, Hygiene & Water Chemistry: Biofilm Stagnation, Potable Material Spec & Mineral Scaling
17. Reliability Physics & Chemical Aging: Arrhenius 10 C Thermal-Aging Law & High-Speed Bearing Life
18. Control Theory & Fail-Safe Dynamics: Actuator Fault-Lockout States & Heater Thermal-Runaway Feedback
19. Electrical Isolation & EMC: Internal Mains AC Isolation/Fusing & Analog Sensor Supply Decoupling
"""

from __future__ import annotations

import math
import re
from typing import Any

from .models import PhysicalProject

_DIM_3D_RE = re.compile(r"(\d{2,4})\s*[xX×]\s*(\d{2,4})\s*[xX×]\s*(\d{2,4})\s*mm")
_WATT_RE = re.compile(r"\((\d{1,4}(?:\.\d+)?)\s*W\)|\b(\d{1,4}(?:\.\d+)?)\s*W\b")
_VOLT_RE = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s*V(?:DC|AC)?\b", re.IGNORECASE)
_AMP_RE = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s*A\b")
_RPM_RE = re.compile(r"\b(\d{2,5})\s*RPM\b", re.IGNORECASE)
_TORQUE_NM_RE = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s*N[\s·\-]*m\b", re.IGNORECASE)
_TORQUE_NCM_RE = re.compile(r"\b(\d{1,4}(?:\.\d+)?)\s*N[\s·\-]*cm\b", re.IGNORECASE)
_METRIC_FASTENER_RE = re.compile(r"\b(M[2-8])\b")
_MM_NUM_RE = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s*mm\b", re.IGNORECASE)
_FRAC_IN_RE = re.compile(r"\b(1/8|1/4|3/8|1/2|5/16)\s*(?:-?\s*in(?:ch)?|\")", re.IGNORECASE)
_PA_RE = re.compile(r"\b(\d{2,5}(?:,\d{3})*(?:\.\d+)?)\s*Pa\b", re.IGNORECASE)
_KPA_RE = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s*kPa\b", re.IGNORECASE)
_PSI_RE = re.compile(r"\b(\d{1,4}(?:\.\d+)?)\s*PSI\b", re.IGNORECASE)
_MAH_RE = re.compile(r"\b(\d{3,6})\s*mAh\b", re.IGNORECASE)
_WH_RE = re.compile(r"\b(\d{1,4}(?:\.\d+)?)\s*Wh\b", re.IGNORECASE)
_LPM_RE = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s*L/min\b", re.IGNORECASE)
_GPD_RE = re.compile(r"\b(\d{2,4})\s*GPD\b", re.IGNORECASE)
_AWG_RE = re.compile(r"\b(10|12|14|16|18|20|22|24|26)\s*AWG\b", re.IGNORECASE)
_STALL_AMP_RE = re.compile(r"(?:stall|inrush|peak)\s*(?:current)?\s*[:=]?\s*~?(\d{1,3}(?:\.\d+)?)\s*A\b", re.IGNORECASE)
_SHAFT_DIA_RE = re.compile(r"\b(\d{1,2}(?:\.\d+)?)\s*mm\s*(?:d-?shaft|shaft|spindle|od\s*shaft)\b", re.IGNORECASE)
_DB_RE = re.compile(r"\b(\d{2,3}(?:\.\d+)?)\s*dB(?:\(?A\)?)?\b", re.IGNORECASE)
_LITER_RE = re.compile(r"\b(\d{1,2}(?:\.\d+)?)\s*(?:L(?![A-Za-z/])|liters?|litres?)\b")
_ML_RE = re.compile(r"\b(\d{2,5})\s*mL\b", re.IGNORECASE)

# Copper wire gauge -> conductor cross-sectional area (mm^2)
_AWG_AREA_MM2: dict[int, float] = {
    10: 5.26,
    12: 3.31,
    14: 2.08,
    16: 1.31,
    18: 0.823,
    20: 0.518,
    22: 0.326,
    24: 0.205,
    26: 0.129,
}

# Universal reference engineering material properties:
# E_gpa (Young's modulus), yield_mpa, density_kg_m3, max_temp_c (continuous), galvanic_v (seawater SCE approx)
MATERIAL_MECHANICAL_PROPS: dict[str, dict[str, float]] = {
    "aluminum": {"E_gpa": 69.0, "yield_mpa": 145.0, "density_kg_m3": 2700.0, "max_temp_c": 150.0, "galvanic_v": -0.90},
    "stainless": {"E_gpa": 193.0, "yield_mpa": 205.0, "density_kg_m3": 8000.0, "max_temp_c": 400.0, "galvanic_v": -0.08},
    "steel": {"E_gpa": 200.0, "yield_mpa": 250.0, "density_kg_m3": 7850.0, "max_temp_c": 300.0, "galvanic_v": -0.65},
    "brass": {"E_gpa": 100.0, "yield_mpa": 140.0, "density_kg_m3": 8500.0, "max_temp_c": 200.0, "galvanic_v": -0.35},
    "copper": {"E_gpa": 117.0, "yield_mpa": 70.0, "density_kg_m3": 8960.0, "max_temp_c": 200.0, "galvanic_v": -0.32},
    "polycarbonate": {"E_gpa": 2.3, "yield_mpa": 60.0, "density_kg_m3": 1200.0, "max_temp_c": 115.0, "galvanic_v": 0.0},
    "polypropylene": {"E_gpa": 1.5, "yield_mpa": 32.0, "density_kg_m3": 910.0, "max_temp_c": 100.0, "galvanic_v": 0.0},
    "abs": {"E_gpa": 2.2, "yield_mpa": 40.0, "density_kg_m3": 1050.0, "max_temp_c": 85.0, "galvanic_v": 0.0},
    "hdpe": {"E_gpa": 1.0, "yield_mpa": 26.0, "density_kg_m3": 950.0, "max_temp_c": 80.0, "galvanic_v": 0.0},
    "acrylic": {"E_gpa": 3.1, "yield_mpa": 65.0, "density_kg_m3": 1180.0, "max_temp_c": 75.0, "galvanic_v": 0.0},
    "petg": {"E_gpa": 2.1, "yield_mpa": 50.0, "density_kg_m3": 1270.0, "max_temp_c": 70.0, "galvanic_v": 0.0},
    "pla": {"E_gpa": 3.2, "yield_mpa": 50.0, "density_kg_m3": 1240.0, "max_temp_c": 52.0, "galvanic_v": 0.0},
    "plywood": {"E_gpa": 8.5, "yield_mpa": 30.0, "density_kg_m3": 600.0, "max_temp_c": 85.0, "galvanic_v": 0.0},
}


def recommend_copper_wire_awg(current_amps: float) -> str:
    """Return conservative chassis-wiring copper gauge (with 1.25x continuous safety margin)."""
    design_a = current_amps * 1.25
    if design_a <= 2.0:
        return "22 AWG"
    if design_a <= 4.0:
        return "20 AWG"
    if design_a <= 7.0:
        return "18 AWG"
    if design_a <= 11.0:
        return "16 AWG"
    if design_a <= 17.0:
        return "14 AWG"
    if design_a <= 25.0:
        return "12 AWG"
    return "10 AWG"


def evaluate_electrical_and_thermal(project: PhysicalProject) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Apply Ohm's Law (I = P/V), connector ampacity limits, and steady-state thermal equilibrium (dT = Q / hA)."""
    issues: list[dict[str, Any]] = []

    psu_watts = 0.0
    psu_volts = 0.0
    psu_amps = 0.0
    psu_uses_barrel = False
    active_load_watts = 0.0
    has_active_cooling = False
    has_metal_chassis = False

    for item in project.bom:
        name_low = item.item.lower()
        text = f"{item.item} {item.specification}"
        low = text.lower()

        if any(k in low for k in ("fan", "blower", "heatsink", "heat sink", "louver", "cooling vent")):
            has_active_cooling = True
        if any(k in low for k in ("aluminum", "aluminium", "steel", "metal")):
            has_metal_chassis = True

        if any(k in name_low for k in ("power supply", "adapter", "psu", "power brick", "desktop supply")):
            watts = [float(m.group(1) or m.group(2)) for m in _WATT_RE.finditer(text)]
            if watts:
                psu_watts = max(psu_watts, max(watts))
            volts = [
                float(m.group(1))
                for m in _VOLT_RE.finditer(text)
                if float(m.group(1)) not in (110.0, 115.0, 120.0, 220.0, 230.0, 240.0)
            ]
            if volts:
                psu_volts = max(psu_volts, max(volts))
            amps = [float(m.group(1)) for m in _AMP_RE.finditer(text)]
            if amps:
                psu_amps = max(psu_amps, max(amps))
            if any(k in low for k in ("barrel", "2.1x5.5", "5.5x2.1", "5.5x2.5", "-p1j")):
                psu_uses_barrel = True
        elif any(k in name_low for k in ("pump", "solenoid", "valve", "fan", "fans", "heater", "motor", "uv")) and not any(
            k in name_low
            for k in ("hub", "switch board", "driver board", "power driver", "distribution", "mosfet", "relay", "buck", "step-down", "regulator", "guard", "grill", "grille", "bracket", "mount")
        ):
            watts = [float(m.group(1) or m.group(2)) for m in _WATT_RE.finditer(text)]
            if watts:
                active_load_watts += max(watts) * max(item.proto_qty, 1)

    total_elec_watts = round(active_load_watts + (5.0 if active_load_watts > 0 else 0.0), 1)
    bus_current_a = round(total_elec_watts / psu_volts, 2) if psu_volts > 0 and total_elec_watts > 0 else 0.0
    wire_gauge = recommend_copper_wire_awg(bus_current_a) if bus_current_a > 0 else "N/A"

    # Ohm's Law ampacity check: DC barrel plugs overheat above ~5 A continuous
    if psu_uses_barrel and bus_current_a > 5.5:
        issues.append(
            {
                "check": "connector_ampacity_exceeded",
                "severity": "ERROR",
                "component": "Main Power Connector",
                "message": (
                    f"Calculated continuous bus current ({bus_current_a:.1f} A at {psu_volts:g} V) "
                    "exceeds standard DC barrel jack ampacity (~5 A max). Upgrade to a multi-pin "
                    "Molex Mini-Fit, XT60, or screw-terminal power input."
                ),
            }
        )

    if psu_amps > 0 and bus_current_a > psu_amps:
        issues.append(
            {
                "check": "ohm_current_budget",
                "severity": "ERROR",
                "component": "Power Supply Current",
                "message": (
                    f"Estimated peak load current ({bus_current_a:.1f} A = {total_elec_watts:.0f} W / {psu_volts:g} V) "
                    f"exceeds declared power supply current rating ({psu_amps:g} A)."
                ),
            }
        )

    # Second Law / Newton's Law of Cooling: steady-state internal temperature rise dT = Q_waste / (h * A)
    enc = project.enclosure
    w_m = max(enc.width_mm, 10.0) / 1000.0
    d_m = max(enc.depth_mm, 10.0) / 1000.0
    h_m = max(enc.height_mm, 10.0) / 1000.0
    surface_area_m2 = round(2.0 * (w_m * d_m + w_m * h_m + d_m * h_m), 4)

    # Conservative internal waste heat fraction (~22% electromechanical loss + logic watts)
    waste_heat_w = round(active_load_watts * 0.22 + (4.0 if active_load_watts > 0 else 0.0), 1)
    h_conv = 22.0 if has_active_cooling else (12.0 if has_metal_chassis else 9.0)
    est_temp_rise_c = round(waste_heat_w / (h_conv * surface_area_m2), 1) if waste_heat_w > 0 else 0.0

    if est_temp_rise_c > 40.0:
        issues.append(
            {
                "check": "thermal_equilibrium_exceeded",
                "severity": "ERROR",
                "component": "Thermal Envelope",
                "message": (
                    f"Steady-state internal temperature rise (~+{est_temp_rise_c:.1f} C above ambient from "
                    f"~{waste_heat_w:.1f} W waste heat across {surface_area_m2:.3f} m^2 surface area) "
                    "exceeds safe passive cooling limits. Add active ventilation, heatsinking, or larger surface area."
                ),
            }
        )
    elif est_temp_rise_c > 28.0:
        issues.append(
            {
                "check": "thermal_equilibrium_tight",
                "severity": "WARNING",
                "component": "Thermal Envelope",
                "message": (
                    f"Estimated continuous internal temperature rise is ~+{est_temp_rise_c:.1f} C "
                    f"(~{waste_heat_w:.1f} W waste heat across {surface_area_m2:.3f} m^2); "
                    "verify duty cycle, vents, or thermal conduction path to the outer shell."
                ),
            }
        )

    metrics = {
        "bus_voltage_v": psu_volts,
        "estimated_load_watts": total_elec_watts,
        "estimated_bus_current_a": bus_current_a,
        "recommended_min_wire_gauge": wire_gauge,
        "enclosure_surface_area_m2": surface_area_m2,
        "estimated_waste_heat_w": waste_heat_w,
        "estimated_temp_rise_c": est_temp_rise_c,
        "cooling_regime": "forced_vented" if has_active_cooling else ("conductive_metal" if has_metal_chassis else "sealed_natural"),
    }
    return issues, metrics


def evaluate_rotational_mechanics(project: PhysicalProject) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Verify rotational power conservation P_mech = tau * omega <= P_elec on all rotary motors."""
    issues: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []

    for item in project.bom:
        text = f"{item.item} {item.specification}"
        if "motor" not in text.lower() and "spindle" not in text.lower():
            continue
        watts_list = [float(m.group(1) or m.group(2)) for m in _WATT_RE.finditer(text)]
        rpm_m = _RPM_RE.search(text)
        nm_m = _TORQUE_NM_RE.search(text)
        ncm_m = _TORQUE_NCM_RE.search(text)
        if not (watts_list and rpm_m and (nm_m or ncm_m)):
            continue

        p_elec = max(watts_list)
        rpm = float(rpm_m.group(1))
        torque_nm = float(nm_m.group(1)) if nm_m else float(ncm_m.group(1)) / 100.0  # type: ignore[union-attr]
        omega = (2.0 * math.pi * rpm) / 60.0
        p_mech = round(torque_nm * omega, 1)
        ratio_pct = round((p_mech / p_elec) * 100.0, 1) if p_elec > 0 else 0.0

        checks.append(
            {
                "component": item.item,
                "electrical_watts": p_elec,
                "torque_nm": round(torque_nm, 3),
                "rpm": rpm,
                "mechanical_watts": p_mech,
                "shaft_to_electrical_pct": ratio_pct,
                "physically_consistent": p_mech <= p_elec * 1.08,
            }
        )
        if p_mech > p_elec * 1.08:
            issues.append(
                {
                    "check": "rotational_power_conservation",
                    "severity": "ERROR",
                    "component": item.item,
                    "message": (
                        f"Declared torque ({torque_nm:.2f} N-m) at {rpm:.0f} RPM requires "
                        f"{p_mech:.1f} W mechanical shaft power (P = tau * omega), which exceeds "
                        f"the declared {p_elec:.0f} W electrical rating (violates conservation of energy)."
                    ),
                }
            )
    return issues, checks


def evaluate_packing_and_tolerances(project: PhysicalProject) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Apply 3D volume conservation across all dimensioned parts plus 1D worst-case & RSS tolerance math."""
    issues: list[dict[str, Any]] = []
    enc = project.enclosure
    inner_w = max(enc.width_mm - 2.0 * enc.wall_mm, 1.0)
    inner_d = max(enc.depth_mm - 2.0 * enc.wall_mm, 1.0)
    inner_h = max(enc.height_mm - 2.0 * enc.wall_mm, 1.0)
    inner_vol_mm3 = inner_w * inner_d * inner_h

    occupied_mm3 = 0.0
    dimensioned_parts = 0
    for item in project.bom:
        if (item.acquisition_type or "off_the_shelf") == "custom_fabricated" and any(
            k in item.item.lower() for k in ("chassis", "enclosure", "frame", "barrel", "housing")
        ):
            continue
        text = f"{item.item} {item.specification}"
        m = _DIM_3D_RE.search(text)
        if m:
            vol = float(m.group(1)) * float(m.group(2)) * float(m.group(3)) * max(item.proto_qty, 1)
            occupied_mm3 += vol
            dimensioned_parts += 1

    packing_pct = round((occupied_mm3 / inner_vol_mm3) * 100.0, 1) if inner_vol_mm3 > 0 else 0.0
    if dimensioned_parts >= 2 and packing_pct > 78.0:
        issues.append(
            {
                "check": "volume_packing_conservation",
                "severity": "ERROR",
                "component": "3D Volume Packing",
                "message": (
                    f"Sum of dimensioned internal components occupies {packing_pct:.1f}% of internal "
                    f"enclosure volume ({inner_vol_mm3 / 1e6:.2f} L), leaving insufficient space for wiring, "
                    "fasteners, bend radii, and assembly clearance (universal electromechanical ceiling ~75%)."
                ),
            }
        )
    elif dimensioned_parts >= 2 and packing_pct > 62.0:
        issues.append(
            {
                "check": "volume_packing_conservation",
                "severity": "WARNING",
                "component": "3D Volume Packing",
                "message": (
                    f"Dimensioned internal components occupy {packing_pct:.1f}% of internal enclosure volume; "
                    "verify wiring harness routing and tool access."
                ),
            }
        )

    tol_results: list[dict[str, Any]] = []
    for chain in project.tolerance_chains:
        tols = [abs(float(t)) for t in chain.feature_tolerances_mm]
        worst_case = round(sum(tols), 4)
        rss = round(math.sqrt(sum(t * t for t in tols)), 4) if tols else 0.0
        limit = float(chain.max_allowable_mm)
        status = "PASS"
        if rss > limit:
            status = "FAIL"
            issues.append(
                {
                    "check": "tolerance_stackup_exceeded",
                    "severity": "ERROR",
                    "component": chain.name,
                    "message": (
                        f"Statistical root-sum-square tolerance stack-up (+/-{rss:.4f} mm; "
                        f"worst-case +/-{worst_case:.4f} mm) exceeds functional limit (+/-{limit:.4f} mm). "
                        "Tighten machining tolerances or reduce stacked mating parts."
                    ),
                }
            )
        elif worst_case > limit:
            status = "TIGHT"
            issues.append(
                {
                    "check": "tolerance_stackup_worst_case",
                    "severity": "WARNING",
                    "component": chain.name,
                    "message": (
                        f"Worst-case tolerance stack-up (+/-{worst_case:.4f} mm) exceeds limit (+/-{limit:.4f} mm) "
                        f"although statistical root-sum-square passes (+/-{rss:.4f} mm); plan inspection or datum consolidation."
                    ),
                }
            )
        tol_results.append(
            {
                "name": chain.name,
                "feature_count": len(tols),
                "worst_case_mm": worst_case,
                "rss_mm": rss,
                "max_allowable_mm": limit,
                "status": status,
            }
        )

    return issues, {
        "internal_volume_liters": round(inner_vol_mm3 / 1_000_000.0, 2),
        "dimensioned_parts_counted": dimensioned_parts,
        "solid_packing_pct": packing_pct,
        "tolerance_chains": tol_results,
    }


def _extract_connector_tag(text: str) -> str | None:
    low = text.lower()
    if any(k in low for k in ("molex", "mini-fit", "minifit", "6-pin", "-c6p")):
        return "molex_6pin"
    if any(k in low for k in ("4-pin din", "power din", "kycon", "-r7b")):
        return "din_4pin"
    if any(k in low for k in ("xt60", "xt-60")):
        return "xt60"
    if any(k in low for k in ("barrel", "5.5x2.1", "2.1x5.5", "5.5x2.5", "-p1j")):
        return "barrel"
    if any(k in low for k in ("usb-c", "usb type-c")):
        return "usb_c"
    if any(k in low for k in ("screw terminal", "terminal block")):
        return "screw_terminal"
    return None


def evaluate_interface_contracts(project: PhysicalProject) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Verify every typed part-to-part Interface Control Document (ICD) contract for mating and safety margin."""
    issues: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []

    for ic in project.interface_contracts:
        sf = round(ic.max_rating / ic.operating_value, 2) if ic.max_rating > 0 and ic.operating_value > 0 else None
        contract_errors: list[str] = []
        contract_warnings: list[str] = []

        # 1. Safety-factor / rating margin law
        if sf is not None:
            if sf < 1.0:
                msg = (
                    f"Interface {ic.interface_id} ({ic.source_part} -> {ic.target_part}): "
                    f"operating load ({ic.operating_value:g} {ic.unit}) exceeds rating ({ic.max_rating:g} {ic.unit}; SF={sf:.2f})."
                )
                contract_errors.append(msg)
                issues.append({"check": "interface_contract_overload", "severity": "ERROR", "component": ic.interface_id, "message": msg})
            elif sf < ic.safety_factor_min:
                msg = (
                    f"Interface {ic.interface_id} ({ic.source_part} -> {ic.target_part}): "
                    f"safety factor {sf:.2f} is below required minimum {ic.safety_factor_min:.2f}."
                )
                contract_warnings.append(msg)
                issues.append({"check": "interface_contract_low_margin", "severity": "WARNING", "component": ic.interface_id, "message": msg})

        # 2. Electrical AC/DC and voltage parity
        if ic.domain in ("electrical_power", "electrical_signal"):
            src_low = ic.source_spec.lower()
            tgt_low = ic.target_spec.lower()
            src_ac = bool(re.search(r"\b\d+\s*v\s*ac\b|\bvac\b", src_low))
            tgt_ac = bool(re.search(r"\b\d+\s*v\s*ac\b|\bvac\b", tgt_low))
            src_dc = bool(re.search(r"\b\d+\s*v\s*dc\b|\bvdc\b", src_low))
            tgt_dc = bool(re.search(r"\b\d+\s*v\s*dc\b|\bvdc\b", tgt_low))
            if (src_ac and tgt_dc) or (src_dc and tgt_ac):
                msg = f"Interface {ic.interface_id}: AC/DC mismatch between '{ic.source_spec}' and '{ic.target_spec}'."
                contract_errors.append(msg)
                issues.append({"check": "interface_contract_mismatch", "severity": "ERROR", "component": ic.interface_id, "message": msg})
            s_v = {float(m.group(1)) for m in _VOLT_RE.finditer(ic.source_spec)}
            t_v = {float(m.group(1)) for m in _VOLT_RE.finditer(ic.target_spec)}
            if len(s_v) == 1 and len(t_v) == 1 and abs(next(iter(s_v)) - next(iter(t_v))) > 1.0:
                msg = f"Interface {ic.interface_id}: voltage mismatch ({next(iter(s_v)):g}V vs {next(iter(t_v)):g}V)."
                contract_errors.append(msg)
                issues.append({"check": "interface_contract_mismatch", "severity": "ERROR", "component": ic.interface_id, "message": msg})
            s_conn = _extract_connector_tag(ic.source_spec)
            t_conn = _extract_connector_tag(ic.target_spec)
            if s_conn and t_conn and s_conn != t_conn:
                msg = f"Interface {ic.interface_id}: connector plug mismatch ({s_conn} vs {t_conn})."
                contract_errors.append(msg)
                issues.append({"check": "interface_contract_mismatch", "severity": "ERROR", "component": ic.interface_id, "message": msg})

        # 3. Mechanical & fluid dimensional mating parity
        if ic.domain in ("mechanical_fit", "fluid_pneumatic"):
            s_mm = [float(m.group(1)) for m in _MM_NUM_RE.finditer(ic.source_spec)]
            t_mm = [float(m.group(1)) for m in _MM_NUM_RE.finditer(ic.target_spec)]
            if len(s_mm) == 1 and len(t_mm) == 1 and abs(s_mm[0] - t_mm[0]) > 0.2:
                msg = f"Interface {ic.interface_id}: mating size mismatch ({s_mm[0]:g} mm vs {t_mm[0]:g} mm)."
                contract_errors.append(msg)
                issues.append({"check": "interface_contract_mismatch", "severity": "ERROR", "component": ic.interface_id, "message": msg})
            s_in = {m.group(1) for m in _FRAC_IN_RE.finditer(ic.source_spec)}
            t_in = {m.group(1) for m in _FRAC_IN_RE.finditer(ic.target_spec)}
            if len(s_in) == 1 and len(t_in) == 1 and s_in != t_in:
                msg = f"Interface {ic.interface_id}: fractional port mismatch ({next(iter(s_in))}-in vs {next(iter(t_in))}-in)."
                contract_errors.append(msg)
                issues.append({"check": "interface_contract_mismatch", "severity": "ERROR", "component": ic.interface_id, "message": msg})

        summaries.append(
            {
                "interface_id": ic.interface_id,
                "domain": ic.domain,
                "pair": f"{ic.source_part} -> {ic.target_part}",
                "safety_factor": sf,
                "status": "FAIL" if contract_errors else ("WARNING" if contract_warnings else "PASS"),
            }
        )

    return issues, summaries


def evaluate_fmea_and_dfma(project: PhysicalProject) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Evaluate Failure Mode & Effects Analysis (FMEA RPN) and Design for Manufacturing/Assembly (DFMA)."""
    issues: list[dict[str, Any]] = []
    fmea_rows: list[dict[str, Any]] = []

    for item in project.fmea_items:
        rpn = item.risk_priority_number
        mitigated = bool(item.hardware_safeguard.strip() or item.verification_test.strip())
        if (item.severity >= 8 or rpn >= 120) and not mitigated:
            issues.append(
                {
                    "check": "fmea_unmitigated_hazard",
                    "severity": "ERROR",
                    "component": item.failure_mode,
                    "message": (
                        f"High-risk failure mode (Severity={item.severity}, RPN={rpn}) lacks both a "
                        "hardware safeguard and a linked bench verification test."
                    ),
                }
            )
        fmea_rows.append(
            {
                "failure_mode": item.failure_mode,
                "severity": item.severity,
                "occurrence": item.occurrence,
                "detection": item.detection,
                "rpn": rpn,
                "mitigated": mitigated,
            }
        )

    # Boothroyd-Dewhurst DFMA metrics: part count, off-the-shelf ratio, and fastener standardization
    bom_blob = " ".join(f"{b.item} {b.specification}" for b in project.bom)
    step_blob = " ".join(
        f"{st.title} {st.action}"
        for m in project.assembly_modules
        for st in m.steps
    )
    fastener_sizes = sorted(set(_METRIC_FASTENER_RE.findall(bom_blob + " " + step_blob)))
    if len(fastener_sizes) > 3:
        issues.append(
            {
                "check": "dfma_fastener_proliferation",
                "severity": "WARNING",
                "component": "Design for Assembly",
                "message": (
                    f"{len(fastener_sizes)} distinct metric fastener sizes detected ({', '.join(fastener_sizes)}); "
                    "consolidate to 1-2 standard sizes to cut assembly errors and tool swaps."
                ),
            }
        )

    ots_count = sum(1 for b in project.bom if (b.acquisition_type or "off_the_shelf") != "custom_fabricated")
    custom_count = len(project.bom) - ots_count

    # Revision 1 ("Raptor 1") anti-over-engineering gate: warn on expensive cosmetic shells before physics are proven
    if getattr(project, "hardware_revision", "rev1_bench_rig") == "rev1_bench_rig":
        heavy_custom_shells = [
            b.item
            for b in project.bom
            if (b.acquisition_type or "off_the_shelf") == "custom_fabricated"
            and b.proto_total_usd > 60.0
            and any(k in f"{b.item} {b.specification}".lower() for k in ("chassis", "enclosure", "shell", "housing", "unibody"))
        ]
        if heavy_custom_shells:
            issues.append(
                {
                    "check": "rev1_premature_custom_enclosure",
                    "severity": "WARNING",
                    "component": "Revision 1 Bench Rig",
                    "message": (
                        f"Revision 1 bench rig includes expensive custom enclosure(s) ({', '.join(heavy_custom_shells)}). "
                        "Prove the core physics first on an open flat baseplate or aluminum rail with off-the-shelf parts, "
                        "then move cosmetic enclosures to Revision 2."
                    ),
                }
            )

    return issues, {
        "fmea_count": len(fmea_rows),
        "max_rpn": max((r["rpn"] for r in fmea_rows), default=0),
        "fmea_rows": fmea_rows,
        "dfma": {
            "hardware_revision": getattr(project, "hardware_revision", "rev1_bench_rig"),
            "total_bom_lines": len(project.bom),
            "off_the_shelf_count": ots_count,
            "custom_fabricated_count": custom_count,
            "unique_metric_fastener_sizes": fastener_sizes,
        },
    }


_HOLLOW_SHELL_RE = re.compile(
    r"\b(outer shell|enclosure shell|cabinet|shroud|cover shell|acrylic cover|protective hood)\b",
    re.IGNORECASE,
)


def primitive_aabb(prim: Any) -> tuple[float, float, float, float, float, float]:
    """Return world-space axis-aligned bounding box (xmin, xmax, ymin, ymax, zmin, zmax) in mm."""
    shape = str(getattr(prim, "shape", "box") or "box").lower()
    cx = float(getattr(prim, "x_mm", 0.0) or 0.0)
    cy = float(getattr(prim, "y_mm", 0.0) or 0.0)
    cz = float(getattr(prim, "z_mm", 0.0) or 0.0)
    sx = max(0.0, float(getattr(prim, "sx_mm", 0.0) or 0.0))
    sy = max(0.0, float(getattr(prim, "sy_mm", 0.0) or 0.0))
    sz = max(0.0, float(getattr(prim, "sz_mm", 0.0) or 0.0))
    axis = str(getattr(prim, "axis", "y") or "y").lower()
    tilt_deg = float(getattr(prim, "tilt_x_deg", 0.0) or 0.0)

    if shape == "cylinder":
        r = sx / 2.0
        half_len = sy / 2.0
        if axis == "x":
            hx, hy, hz = half_len, r, r
        elif axis == "z":
            hx, hy, hz = r, r, half_len
        else:
            hx, hy, hz = r, half_len, r
    else:
        hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0

    if abs(tilt_deg) > 1e-6:
        rad = math.radians(tilt_deg)
        ct, st = math.cos(rad), math.sin(rad)
        ys: list[float] = []
        zs: list[float] = []
        for dy in (-hy, hy):
            for dz in (-hz, hz):
                ys.append(dy * ct + dz * st)
                zs.append(-dy * st + dz * ct)
        return (cx - hx, cx + hx, cy + min(ys), cy + max(ys), cz + min(zs), cz + max(zs))

    return (cx - hx, cx + hx, cy - hy, cy + hy, cz - hz, cz + hz)


def _parallel_cylinders_clear(a: Any, b: Any, tolerance_mm: float) -> bool:
    """Return True when two un-tilted parallel cylinders have radial clearance despite AABB corner overlap."""
    if str(getattr(a, "shape", "")).lower() != "cylinder" or str(getattr(b, "shape", "")).lower() != "cylinder":
        return False
    ax_a = str(getattr(a, "axis", "y") or "y").lower()
    ax_b = str(getattr(b, "axis", "y") or "y").lower()
    if ax_a != ax_b:
        return False
    if abs(float(getattr(a, "tilt_x_deg", 0.0) or 0.0)) > 1e-6 or abs(float(getattr(b, "tilt_x_deg", 0.0) or 0.0)) > 1e-6:
        return False
    ra = float(getattr(a, "sx_mm", 0.0) or 0.0) / 2.0
    rb = float(getattr(b, "sx_mm", 0.0) or 0.0) / 2.0
    dx = float(getattr(a, "x_mm", 0.0) or 0.0) - float(getattr(b, "x_mm", 0.0) or 0.0)
    dy = float(getattr(a, "y_mm", 0.0) or 0.0) - float(getattr(b, "y_mm", 0.0) or 0.0)
    dz = float(getattr(a, "z_mm", 0.0) or 0.0) - float(getattr(b, "z_mm", 0.0) or 0.0)
    if ax_a == "y":
        dist = math.hypot(dx, dz)
    elif ax_a == "x":
        dist = math.hypot(dy, dz)
    else:
        dist = math.hypot(dx, dy)
    return dist >= (ra + rb - tolerance_mm)


def evaluate_primitive_collisions(
    project: PhysicalProject,
    tolerance_mm: float = 1.5,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Enforce rigid-body non-interpenetration across all solid 3D geometry primitives."""
    prims = getattr(project, "geometry_primitives", None) or []
    issues: list[dict[str, Any]] = []
    collisions: list[dict[str, Any]] = []
    solid_prims = [
        p
        for p in prims
        if float(getattr(p, "alpha", 1.0) or 1.0) >= 0.75
        and not _HOLLOW_SHELL_RE.search(str(getattr(p, "label", "")))
    ]
    aabbs = [primitive_aabb(p) for p in solid_prims]

    for i in range(len(solid_prims)):
        ax0, ax1, ay0, ay1, az0, az1 = aabbs[i]
        la = str(getattr(solid_prims[i], "label", f"Primitive {i}"))
        codes_a = {c.upper() for c in re.findall(r"\b[PC]\d{2}\b", la, flags=re.IGNORECASE)}
        for j in range(i + 1, len(solid_prims)):
            bx0, bx1, by0, by1, bz0, bz1 = aabbs[j]
            ox = min(ax1, bx1) - max(ax0, bx0)
            oy = min(ay1, by1) - max(ay0, by0)
            oz = min(az1, bz1) - max(az0, bz0)
            if ox > tolerance_mm and oy > tolerance_mm and oz > tolerance_mm:
                if _parallel_cylinders_clear(solid_prims[i], solid_prims[j], tolerance_mm):
                    continue
                lb = str(getattr(solid_prims[j], "label", f"Primitive {j}"))
                codes_b = {c.upper() for c in re.findall(r"\b[PC]\d{2}\b", lb, flags=re.IGNORECASE)}
                # Multi-primitive boolean union of one single custom fabricated part (e.g., C02 + C02) is not a collision
                if len(codes_a) == 1 and codes_a == codes_b and next(iter(codes_a)).startswith("C"):
                    continue
                collisions.append(
                    {
                        "part_a": la,
                        "part_b": lb,
                        "overlap_mm": [round(ox, 1), round(oy, 1), round(oz, 1)],
                    }
                )
                issues.append(
                    {
                        "check": "primitive_3d_collision",
                        "severity": "ERROR",
                        "component": f"{la} <-> {lb}",
                        "message": (
                            f"3D solid collision between '{la}' and '{lb}' "
                            f"(overlap {ox:.1f} x {oy:.1f} x {oz:.1f} mm > {tolerance_mm:.1f} mm flush tolerance). "
                            "Reposition one part or adjust clearances before generating visuals or cutting hardware."
                        ),
                    }
                )

    return issues, {
        "primitives_checked": len(solid_prims),
        "collision_count": len(collisions),
        "tolerance_mm": tolerance_mm,
        "collisions": collisions,
    }


def _estimate_primitive_mass_kg(prim: Any) -> float:
    """Estimate realistic component mass (kg) from primitive volume and component type."""
    shape = str(getattr(prim, "shape", "box") or "box").lower()
    sx = max(1.0, float(getattr(prim, "sx_mm", 20.0) or 20.0))
    sy = max(1.0, float(getattr(prim, "sy_mm", 20.0) or 20.0))
    sz = max(1.0, float(getattr(prim, "sz_mm", 20.0) or 20.0))
    vol_m3 = (math.pi * ((sx / 2.0) ** 2) * sy if shape == "cylinder" else sx * sy * sz) / 1e9
    lbl = str(getattr(prim, "label", "")).lower()
    if any(k in lbl for k in ("motor", "pump", "spindle", "burr", "psu", "brick", "supply", "transformer")):
        eff_density = 2400.0
    elif any(k in lbl for k in ("pitcher", "carafe", "tank", "reservoir", "water", "filter", "membrane", "cartridge")):
        eff_density = 950.0
    elif any(k in lbl for k in ("aluminum", "steel", "metal", "rail", "plinth", "baseplate", "base")):
        eff_density = 1200.0
    elif any(k in lbl for k in ("esp32", "controller", "pcba", "buck", "mosfet", "driver", "switch", "board")):
        eff_density = 650.0
    else:
        eff_density = 550.0
    return max(0.02, vol_m3 * eff_density)


def evaluate_static_stability(project: PhysicalProject) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Law 7: Static Equilibrium, 3D Center of Gravity & Countertop Tipping Stability."""
    prims = getattr(project, "geometry_primitives", None) or []
    issues: list[dict[str, Any]] = []
    if len(prims) < 2:
        return issues, {"checked": False}

    aabbs = [primitive_aabb(p) for p in prims]
    floor_y = min(b[2] for b in aabbs)

    # Support polygon comes from base/plinth/feet primitives touching near the floor (or enclosure base)
    base_boxes = [b for b in aabbs if b[2] <= floor_y + 15.0]
    if base_boxes:
        sup_x0 = min(b[0] for b in base_boxes)
        sup_x1 = max(b[1] for b in base_boxes)
        sup_z0 = min(b[4] for b in base_boxes)
        sup_z1 = max(b[5] for b in base_boxes)
    else:
        enc = project.enclosure
        sup_x0, sup_x1 = -enc.width_mm / 2.0, enc.width_mm / 2.0
        sup_z0, sup_z1 = -enc.depth_mm / 2.0, enc.depth_mm / 2.0

    total_m = 0.0
    mx = my = mz = 0.0
    for p in prims:
        m = _estimate_primitive_mass_kg(p)
        total_m += m
        mx += m * float(getattr(p, "x_mm", 0.0) or 0.0)
        my += m * float(getattr(p, "y_mm", 0.0) or 0.0)
        mz += m * float(getattr(p, "z_mm", 0.0) or 0.0)

    cg_x = mx / total_m
    cg_y = my / total_m
    cg_z = mz / total_m
    cg_h = max(1.0, cg_y - floor_y)

    margin_x = min(cg_x - sup_x0, sup_x1 - cg_x)
    margin_z = min(cg_z - sup_z0, sup_z1 - cg_z)
    min_edge_mm = min(margin_x, margin_z)
    tip_angle_deg = math.degrees(math.atan2(min_edge_mm, cg_h))

    if min_edge_mm <= 0.0:
        issues.append(
            {
                "check": "static_tipping_instability",
                "severity": "ERROR",
                "component": "Center of Gravity",
                "message": (
                    f"Estimated center of gravity ({cg_x:.1f}, {cg_z:.1f} mm) falls outside the support footprint "
                    f"(margin {min_edge_mm:.1f} mm). The machine will tip over on its own; widen the base or relocate heavy parts."
                ),
            }
        )
    elif tip_angle_deg < 10.0:
        issues.append(
            {
                "check": "static_tipping_instability",
                "severity": "ERROR",
                "component": "Center of Gravity",
                "message": (
                    f"Minimum tipping angle is {tip_angle_deg:.1f} deg (center of gravity height {cg_h:.0f} mm, "
                    f"nearest edge margin {min_edge_mm:.1f} mm) — below 10 deg safety floor. Lower heavy parts or widen footprint."
                ),
            }
        )
    elif tip_angle_deg < 15.0:
        issues.append(
            {
                "check": "static_tipping_margin",
                "severity": "WARNING",
                "component": "Center of Gravity",
                "message": (
                    f"Minimum tipping angle is {tip_angle_deg:.1f} deg (below standard 15 deg countertop stability guideline). "
                    "Add base weight or move tall/filled components inward."
                ),
            }
        )

    return issues, {
        "checked": True,
        "estimated_mass_kg": round(total_m, 2),
        "cg_mm": [round(cg_x, 1), round(cg_y, 1), round(cg_z, 1)],
        "cg_height_above_floor_mm": round(cg_h, 1),
        "min_support_edge_margin_mm": round(min_edge_mm, 1),
        "min_tipping_angle_deg": round(tip_angle_deg, 1),
    }


def _detect_structural_material(project: PhysicalProject) -> tuple[str | None, dict[str, float]]:
    blob = f"{project.enclosure.notes} " + " ".join(
        f"{b.item} {b.specification}"
        for b in project.bom
        if any(k in f"{b.item} {b.subsystem}".lower() for k in ("chassis", "frame", "base", "plate", "enclosure", "housing", "hardware", "mechanical"))
    )
    low = blob.lower()
    for key in ("stainless", "aluminum", "steel", "plywood", "polycarbonate", "acrylic", "abs", "petg", "hdpe", "polypropylene", "pla"):
        if key in low:
            return key, MATERIAL_MECHANICAL_PROPS[key]
    return None, MATERIAL_MECHANICAL_PROPS["aluminum"]


def evaluate_structural_mechanics(project: PhysicalProject) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Law 8: Solid Mechanics — Plate Bending Stress, Mid-Span Deflection (L/200) & Shaft Torsional Shear."""
    issues: list[dict[str, Any]] = []
    enc = project.enclosure
    mat_name, props = _detect_structural_material(project)

    # Determine load-bearing baseplate thickness from base primitive (if present) or enclosure.wall_mm
    prims = getattr(project, "geometry_primitives", None) or []
    base_prim = next(
        (p for p in prims if any(k in str(getattr(p, "label", "")).lower() for k in ("baseplate", "base plinth", "base plate", "deck"))),
        None,
    )
    is_open_plank = base_prim is not None or getattr(project, "hardware_revision", "") == "rev1_bench_rig"
    plate_t_mm = float(getattr(base_prim, "sy_mm", 0.0) or 0.0) if base_prim else float(enc.wall_mm or 2.0)
    plate_t_mm = max(0.5, plate_t_mm)
    span_mm = max(50.0, min(float(enc.width_mm or 250.0), float(enc.depth_mm or 200.0)))
    width_mm = max(50.0, max(float(enc.width_mm or 250.0), float(enc.depth_mm or 200.0)))

    total_mass_kg = sum(max(0.0, m.mass_kg) for m in project.raw_materials)
    if total_mass_kg <= 0.0:
        total_mass_kg = sum(_estimate_primitive_mass_kg(p) for p in prims) or 2.5
    load_n = total_mass_kg * 9.81

    # Use Timoshenko 4-edge supported box-plate mechanics for enclosed housings,
    # and 2-edge simply-supported beam/plank mechanics for open flat Rev 1 baseplates.
    e_mpa = props["E_gpa"] * 1000.0
    yield_mpa = props["yield_mpa"]
    design_f = load_n * 2.0
    if is_open_plank:
        bending_stress_mpa = (3.0 * design_f * span_mm) / (2.0 * width_mm * (plate_t_mm**2))
        deflection_mm = (design_f * (span_mm**3)) / (4.0 * e_mpa * width_mm * (plate_t_mm**3))
    else:
        bending_stress_mpa = (0.75 * design_f) / (plate_t_mm**2)
        deflection_mm = (0.0116 * design_f * (span_mm**2)) / (e_mpa * (plate_t_mm**3))

    max_deflection_mm = span_mm / 200.0
    stress_sf = round(yield_mpa / bending_stress_mpa, 1) if bending_stress_mpa > 1e-6 else 999.0

    # Only raise plate yield/deflection flags when structural material or base primitive is explicitly defined
    if mat_name is not None or base_prim is not None:
        eff_mat = mat_name or "hdpe"
        if stress_sf < 2.0:
            issues.append(
                {
                    "check": "structural_plate_yield",
                    "severity": "ERROR",
                    "component": f"Load-Bearing Base ({eff_mat})",
                    "message": (
                        f"Baseplate ({plate_t_mm:.1f} mm {eff_mat}, span {span_mm:.0f} mm) bending stress "
                        f"{bending_stress_mpa:.1f} MPa leaves safety factor {stress_sf:.1f} (< 2.0) under {total_mass_kg:.1f} kg load. "
                        "Increase plate thickness, add stiffening ribs/rails, or switch to a stiffer material."
                    ),
                }
            )
        if deflection_mm > max_deflection_mm:
            issues.append(
                {
                    "check": "structural_plate_deflection",
                    "severity": "WARNING",
                    "component": f"Load-Bearing Base ({eff_mat})",
                    "message": (
                        f"Estimated baseplate mid-span sag ({deflection_mm:.2f} mm) exceeds L/200 stiffness limit "
                        f"({max_deflection_mm:.2f} mm) for {plate_t_mm:.1f} mm {eff_mat}. Add support feet or thicken baseplate."
                    ),
                }
            )

    # Shaft torsional shear check (tau = 16*T / (pi * d^3)) when motor torque and shaft diameter are present
    shaft_checks: list[dict[str, Any]] = []
    for item in project.bom:
        text = f"{item.item} {item.specification}"
        nm = _TORQUE_NM_RE.search(text)
        ncm = _TORQUE_NCM_RE.search(text)
        dia_m = _SHAFT_DIA_RE.search(text)
        if not (nm or ncm) or not dia_m:
            continue
        torque_nm = float(nm.group(1)) if nm else float(ncm.group(1)) / 100.0
        d_mm = float(dia_m.group(1))
        if d_mm <= 0.0:
            continue
        # Convert N*m -> N*mm (*1000) so stress is directly in MPa (N/mm^2)
        tau_mpa = (16.0 * (torque_nm * 1000.0)) / (math.pi * (d_mm**3))
        # Steel shaft allowable shear (von Mises 0.577 * 250 MPa = 144 MPa; SF >= 2.5 -> 57 MPa)
        allow_shear_mpa = 0.577 * 250.0
        sf_shaft = round(allow_shear_mpa / tau_mpa, 1) if tau_mpa > 1e-6 else 999.0
        shaft_checks.append(
            {
                "component": item.item,
                "shaft_diameter_mm": d_mm,
                "torque_nm": round(torque_nm, 3),
                "shear_stress_mpa": round(tau_mpa, 2),
                "safety_factor": sf_shaft,
            }
        )
        if sf_shaft < 2.0:
            issues.append(
                {
                    "check": "shaft_torsional_yield",
                    "severity": "ERROR",
                    "component": item.item,
                    "message": (
                        f"Drive shaft ({d_mm:g} mm) torsional shear stress {tau_mpa:.1f} MPa under {torque_nm:g} N-m "
                        f"leaves safety factor {sf_shaft:.1f} (< 2.0). Increase shaft diameter or use hardened alloy steel."
                    ),
                }
            )

    return issues, {
        "base_material": mat_name,
        "plate_thickness_mm": round(plate_t_mm, 1),
        "estimated_load_kg": round(total_mass_kg, 2),
        "bending_stress_mpa": round(bending_stress_mpa, 2),
        "bending_safety_factor": stress_sf,
        "deflection_mm": round(deflection_mm, 3),
        "deflection_limit_mm": round(max_deflection_mm, 2),
        "shaft_torsion_checks": shaft_checks,
    }


def evaluate_fluid_and_pressure(project: PhysicalProject) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Law 9: Fluid/Airflow Pressure-Curve Margin, Hydrostatic Head, Velocity Choking & Burst Safety."""
    issues: list[dict[str, Any]] = []
    enc = project.enclosure
    hydrostatic_head_kpa = round((1000.0 * 9.81 * (float(enc.height_mm or 0.0) / 1000.0)) / 1000.0, 2)

    # 1. Supply static pressure vs. required/target pressure (air blowers / vacuum / water pumps)
    supply_pa = 0.0
    supply_name = ""
    for item in project.bom:
        txt = f"{item.item} {item.specification}"
        if any(k in txt.lower() for k in ("blower", "fan", "vacuum", "impeller")):
            for m in _PA_RE.finditer(txt):
                val = float(m.group(1).replace(",", ""))
                if val > supply_pa:
                    supply_pa = val
                    supply_name = item.item
            for m in _KPA_RE.finditer(txt):
                val = float(m.group(1)) * 1000.0
                if val > supply_pa:
                    supply_pa = val
                    supply_name = item.item

    target_pa = 0.0
    for lim in project.physics_limits:
        if any(k in lim.lower() for k in ("target", "required", "minimum", "suction", "static pressure", "pressure drop")):
            for m in _PA_RE.finditer(lim):
                target_pa = max(target_pa, float(m.group(1).replace(",", "")))
            for m in _KPA_RE.finditer(lim):
                target_pa = max(target_pa, float(m.group(1)) * 1000.0)

    if supply_pa > 0.0 and target_pa > 0.0 and supply_pa < target_pa * 0.85:
        issues.append(
            {
                "check": "fluid_pressure_deficit",
                "severity": "WARNING",
                "component": supply_name or "Blower / Pump",
                "message": (
                    f"Selected air/fluid mover max static pressure ({supply_pa:.0f} Pa) is below system target "
                    f"({target_pa:.0f} Pa). Expect reduced flow under real filter or nozzle resistance."
                ),
            }
        )

    # 2. Tube fluid velocity choking check (Darcy-Weisbach sanity: keep liquid velocity <= 3.0 m/s)
    # Read operating flow rate from pumps/membranes (skip passive sensor upper-range specs like "0.3-6.0 L/min")
    flow_lpm = 0.0
    for item in project.bom:
        txt = f"{item.item} {item.specification}"
        low = txt.lower()
        if any(k in low for k in ("sensor", "meter", "probe", "switch")) and "pump" not in low:
            continue
        m_lpm = _LPM_RE.search(txt)
        if m_lpm:
            flow_lpm = max(flow_lpm, float(m_lpm.group(1)))
        m_gpd = _GPD_RE.search(txt)
        if m_gpd:
            flow_lpm = max(flow_lpm, (float(m_gpd.group(1)) * 3.785) / 1440.0)

    tube_id_mm = 0.0
    for item in project.bom:
        txt = f"{item.item} {item.specification}".lower()
        if any(k in txt for k in ("tubing", "tube", "hose")):
            if "1/4" in txt:
                tube_id_mm = 4.3  # Standard 1/4-in OD LLDPE tubing inner bore ~4.3 mm
            elif "3/8" in txt:
                tube_id_mm = 6.35
            elif "1/2" in txt:
                tube_id_mm = 9.5
            else:
                m_id = re.search(r"(\d{1,2}(?:\.\d+)?)\s*mm\s*id\b", txt)
                if m_id:
                    tube_id_mm = float(m_id.group(1))

    velocity_m_s = 0.0
    if flow_lpm > 0.0 and tube_id_mm > 0.0:
        q_m3_s = flow_lpm / 60_000.0
        area_m2 = math.pi * ((tube_id_mm / 2000.0) ** 2)
        velocity_m_s = round(q_m3_s / area_m2, 3)
        if velocity_m_s > 3.0:
            issues.append(
                {
                    "check": "fluid_tube_velocity_choking",
                    "severity": "WARNING",
                    "component": "Fluid Tubing",
                    "message": (
                        f"Computed liquid velocity ({velocity_m_s:.2f} m/s in {tube_id_mm:.1f} mm bore tube at "
                        f"{flow_lpm:.2f} L/min) exceeds 3.0 m/s threshold; upsize tubing to prevent pressure drop and water hammer."
                    ),
                }
            )

    # 3. Tubing / vessel burst margin check when operating PSI is specified
    op_psi = 0.0
    rated_psi = 0.0
    for item in project.bom:
        txt = f"{item.item} {item.specification}"
        low = txt.lower()
        for m in _PSI_RE.finditer(txt):
            val = float(m.group(1))
            if any(k in low for k in ("pump", "booster", "nominal", "operating")):
                op_psi = max(op_psi, val)
            if any(k in low for k in ("tubing", "tube", "rated", "max", "burst")):
                rated_psi = max(rated_psi, val)
    for ic in project.interface_contracts:
        if ic.domain == "fluid_pneumatic" and ic.unit.upper() == "PSI":
            op_psi = max(op_psi, ic.operating_value)
            rated_psi = max(rated_psi, ic.max_rating)

    burst_sf = round(rated_psi / op_psi, 2) if (op_psi > 0 and rated_psi > 0) else None
    if burst_sf is not None and burst_sf < 1.35:
        issues.append(
            {
                "check": "fluid_pressure_burst_margin",
                "severity": "ERROR" if burst_sf < 1.0 else "WARNING",
                "component": "Pressurized Tubing / Vessel",
                "message": (
                    f"Fluid pressure rating ({rated_psi:.0f} PSI) vs. operating pressure ({op_psi:.0f} PSI) "
                    f"gives margin {burst_sf:.2f} (< 1.35 minimum burst safety factor)."
                ),
            }
        )

    return issues, {
        "hydrostatic_head_kpa": hydrostatic_head_kpa,
        "supply_static_pressure_pa": supply_pa,
        "target_static_pressure_pa": target_pa,
        "tube_velocity_m_s": velocity_m_s,
        "pressure_burst_safety_factor": burst_sf,
    }


def evaluate_electrical_transients(
    project: PhysicalProject,
    elec_metrics: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Law 10: Two-Way Wire Voltage Drop, Inductive Flyback Protection, Peak Inrush & Battery Sizing."""
    issues: list[dict[str, Any]] = []
    bus_v = float(elec_metrics.get("bus_voltage_v") or 0.0)
    bus_a = float(elec_metrics.get("estimated_bus_current_a") or 0.0)
    psu_a = float(elec_metrics.get("psu_rated_amps") or 0.0)
    rec_awg_str = str(elec_metrics.get("recommended_wire_gauge") or "20 AWG")

    # 1. Two-way copper wire voltage drop: dV = 2 * L * I * rho / A (rho_Cu = 0.01724 ohm*mm^2/m)
    enc = project.enclosure
    harness_len_m = max(0.35, 1.5 * ((float(enc.width_mm or 250.0) + float(enc.depth_mm or 200.0)) / 1000.0))
    chosen_awg = int(re.search(r"\d+", rec_awg_str).group(0)) if re.search(r"\d+", rec_awg_str) else 20
    # Respect explicit wire gauge in BOM if specified (pick thinnest / highest AWG number)
    for item in project.bom:
        for m in _AWG_RE.finditer(f"{item.item} {item.specification}"):
            chosen_awg = max(chosen_awg, int(m.group(1)))
    area_mm2 = _AWG_AREA_MM2.get(chosen_awg, 0.518)
    v_drop = round((2.0 * harness_len_m * bus_a * 0.01724) / area_mm2, 3) if bus_a > 0 else 0.0
    v_drop_pct = round((v_drop / bus_v) * 100.0, 2) if bus_v > 0 else 0.0

    if bus_v > 0 and v_drop_pct > 8.0:
        issues.append(
            {
                "check": "wire_voltage_drop_excessive",
                "severity": "ERROR",
                "component": f"Main Power Harness ({chosen_awg} AWG)",
                "message": (
                    f"Two-way wire voltage drop ({v_drop:.2f} V = {v_drop_pct:.1f}% of {bus_v:g} V bus over "
                    f"{harness_len_m:.2f} m of {chosen_awg} AWG copper) exceeds 8% limit; upsize copper gauge."
                ),
            }
        )
    elif bus_v > 0 and v_drop_pct > 3.0:
        issues.append(
            {
                "check": "wire_voltage_drop_warning",
                "severity": "WARNING",
                "component": f"Main Power Harness ({chosen_awg} AWG)",
                "message": (
                    f"Two-way wire voltage drop ({v_drop:.2f} V = {v_drop_pct:.1f}% of {bus_v:g} V bus) "
                    "exceeds 3% design target; use thicker copper wire or shorter runs."
                ),
            }
        )

    # 2. Peak stall/inrush current check against supply rating
    peak_inrush_a = 0.0
    peak_part = ""
    for item in project.bom:
        m = _STALL_AMP_RE.search(f"{item.item} {item.specification}")
        if m:
            val = float(m.group(1))
            if val > peak_inrush_a:
                peak_inrush_a = val
                peak_part = item.item
    if peak_inrush_a > 0 and psu_a > 0 and peak_inrush_a > psu_a * 1.15:
        issues.append(
            {
                "check": "electrical_inrush_brownout",
                "severity": "ERROR",
                "component": peak_part,
                "message": (
                    f"Peak startup/stall current ({peak_inrush_a:.1f} A on '{peak_part}') exceeds power supply "
                    f"rating ({psu_a:.1f} A). Add soft-start current limiting, a higher-current supply, or bulk capacitance."
                ),
            }
        )

    # 3. Inductive flyback protection check (motors, solenoids, pumps, relays switched by electronics)
    all_bom_low = " ".join(f"{b.item} {b.specification}" for b in project.bom).lower()
    has_inductive = any(k in all_bom_low for k in ("solenoid", "diaphragm pump", "booster pump", "brushed", "gearmotor", "dc motor", "relay coil"))
    has_controller_or_switch = any(k in all_bom_low for k in ("esp32", "stm32", "rp2040", "mcu", "microcontroller", "arduino", "controller", "relay", "transistor"))
    has_flyback_or_driver = any(
        k in all_bom_low
        for k in ("flyback", "freewheel", "diode", "1n4007", "snubber", "mosfet", "h-bridge", "motor driver", "drv88", "tb9051", "g2 high-power", "driver board", "pcba")
    )
    if has_inductive and has_controller_or_switch and not has_flyback_or_driver:
        issues.append(
            {
                "check": "inductive_flyback_protection",
                "severity": "WARNING",
                "component": "Inductive Actuators",
                "message": (
                    "Inductive load (motor/pump/solenoid) detected without a flyback diode or protected motor driver stage; "
                    "switching off inductive coils without clamping generates destructive voltage spikes (V = L * dI/dt)."
                ),
            }
        )

    # 4. Battery energy storage, runtime & C-rate discharge check (for cordless builds)
    batt_wh = 0.0
    batt_ah = 0.0
    batt_name = ""
    for item in project.bom:
        txt = f"{item.item} {item.specification}"
        low = txt.lower()
        if not any(k in low for k in ("battery", "lipo", "li-ion", "lithium", "18650", "21700", "lifepo4", "pack")):
            continue
        m_wh = _WH_RE.search(txt)
        m_mah = _MAH_RE.search(txt)
        v_m = _VOLT_RE.search(txt)
        bv = float(v_m.group(1)) if v_m else (bus_v or 14.8)
        if m_mah:
            batt_ah = max(batt_ah, float(m_mah.group(1)) / 1000.0)
        if m_wh:
            batt_wh = max(batt_wh, float(m_wh.group(1)))
        elif batt_ah > 0:
            batt_wh = max(batt_wh, batt_ah * bv)
        batt_name = item.item

    runtime_min = None
    c_rate = None
    if batt_wh > 0 and elec_metrics.get("active_load_watts", 0) > 0:
        avg_w = float(elec_metrics["active_load_watts"])
        runtime_min = round((batt_wh * 0.85 / avg_w) * 60.0, 1)
    if batt_ah > 0 and bus_a > 0:
        c_rate = round(bus_a / batt_ah, 2)
        if c_rate > 10.0:
            issues.append(
                {
                    "check": "battery_discharge_crate",
                    "severity": "ERROR",
                    "component": batt_name or "Battery Pack",
                    "message": (
                        f"Continuous discharge rate ({c_rate:.1f}C = {bus_a:.1f} A / {batt_ah:.1f} Ah) exceeds safe "
                        "pack limit (>10C). Parallel additional cells or use high-discharge power cells."
                    ),
                }
            )
        elif c_rate > 3.0:
            issues.append(
                {
                    "check": "battery_discharge_crate",
                    "severity": "WARNING",
                    "component": batt_name or "Battery Pack",
                    "message": (
                        f"Continuous discharge rate ({c_rate:.1f}C) exceeds standard 3C lithium-ion guideline; "
                        "verify cell datasheet continuous discharge rating and thermal protection."
                    ),
                }
            )

    return issues, {
        "harness_length_m": round(harness_len_m, 2),
        "wire_gauge_awg": chosen_awg,
        "two_way_voltage_drop_v": v_drop,
        "voltage_drop_pct": v_drop_pct,
        "peak_inrush_a": peak_inrush_a,
        "flyback_protection_present": has_flyback_or_driver if has_inductive else True,
        "battery_wh": round(batt_wh, 1),
        "estimated_runtime_min": runtime_min,
        "battery_c_rate": c_rate,
    }


def evaluate_vibration_and_resonance(project: PhysicalProject) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Law 11: Vibration Isolation & Resonance Avoidance (f_drive / f_n > sqrt(2))."""
    issues: list[dict[str, Any]] = []
    all_low = " ".join(f"{b.item} {b.specification}" for b in project.bom).lower()
    has_vibration_source = any(k in all_low for k in ("diaphragm", "booster pump", "compressor", "motor", "blower", "grinder", "spindle"))
    has_reciprocating = any(k in all_low for k in ("diaphragm", "booster pump", "compressor", "piston", "vibration"))
    has_isolation = any(
        k in all_low or k in (project.enclosure.notes or "").lower()
        for k in ("rubber", "silicone", "grommet", "isolation", "damping", "damp", "shock mount", "foam", "feet")
    )

    max_rpm = 0.0
    for item in project.bom:
        for m in _RPM_RE.finditer(f"{item.item} {item.specification}"):
            max_rpm = max(max_rpm, float(m.group(1)))

    forcing_hz = round(max_rpm / 60.0, 1) if max_rpm > 0 else (50.0 if "diaphragm" in all_low else 0.0)
    # Typical silicone/rubber isolation mount static deflection ~1.5 mm -> f_n = (1/2pi)*sqrt(9.81 / 0.0015) ~ 12.9 Hz
    mount_fn_hz = 12.9
    isolation_ratio = round(forcing_hz / mount_fn_hz, 2) if (forcing_hz > 0 and has_isolation) else None

    if has_reciprocating and len(project.bom) >= 6 and not has_isolation:
        issues.append(
            {
                "check": "vibration_isolation_missing",
                "severity": "WARNING",
                "component": "Acoustic & Vibration Damping",
                "message": (
                    "Rotating or reciprocating actuator detected without rubber/silicone isolation mounts or feet; "
                    "rigid mounting couples motor/pump vibration directly into the baseplate and countertop."
                ),
            }
        )
    elif isolation_ratio is not None and 0.75 <= isolation_ratio <= 1.42:
        issues.append(
            {
                "check": "vibration_resonance_band",
                "severity": "WARNING",
                "component": "Vibration Isolation Mounts",
                "message": (
                    f"Actuator forcing frequency ({forcing_hz:.1f} Hz) sits inside mount resonance amplification band "
                    f"(f_drive / f_n = {isolation_ratio:.2f}; target > 1.42). Choose softer mounts or adjust operating speed."
                ),
            }
        )

    return issues, {
        "has_vibration_source": has_vibration_source,
        "has_isolation_mounts": has_isolation,
        "forcing_frequency_hz": forcing_hz,
        "estimated_mount_natural_hz": mount_fn_hz if has_isolation else None,
        "isolation_ratio": isolation_ratio,
    }


def evaluate_assembly_geometry(project: PhysicalProject) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Law 12: Assembly Geometry — Minimum Wall Thickness & Minimum Tube Bend Radius."""
    issues: list[dict[str, Any]] = []
    enc = project.enclosure
    mat_name, _ = _detect_structural_material(project)
    eff_mat = mat_name or "aluminum"
    is_metal = eff_mat in ("aluminum", "steel", "stainless", "brass", "copper")
    min_wall = 0.6 if is_metal else 1.2

    if mat_name is not None and enc.wall_mm > 0 and enc.wall_mm < min_wall:
        issues.append(
            {
                "check": "manufacturable_wall_thickness",
                "severity": "WARNING",
                "component": f"Enclosure / Plate Wall ({eff_mat})",
                "message": (
                    f"Wall thickness ({enc.wall_mm:.2f} mm) is thinner than standard minimum ({min_wall:.1f} mm) "
                    f"for {eff_mat}; risk of warping, poor thread engagement, or print failure."
                ),
            }
        )

    # Minimum tube bend radius check between connected fluid parts in 3D primitives
    all_bom_low = " ".join(f"{b.item} {b.specification}" for b in project.bom).lower()
    has_elbows = any(k in all_bom_low for k in ("elbow", "90-deg", "90 deg", "right-angle", "fitting"))
    tube_od_mm = 6.35 if "1/4" in all_bom_low else (9.52 if "3/8" in all_bom_low else 0.0)
    min_bend_r_mm = round(tube_od_mm * 5.0, 1) if tube_od_mm > 0 else 0.0
    tight_bends: list[str] = []

    prims = getattr(project, "geometry_primitives", None) or []
    mat_mermaid = (project.hydraulic_or_mechanical_mermaid or "").strip()
    if tube_od_mm > 0 and not has_elbows and prims and mat_mermaid:
        code_to_prim: dict[str, Any] = {}
        for p in prims:
            for c in re.findall(r"\b[PC]\d{2}\b", str(getattr(p, "label", "")), flags=re.IGNORECASE):
                code_to_prim[c.upper()] = p
        for line in mat_mermaid.splitlines():
            parts = line.split("-->")
            if len(parts) < 2:
                continue
            for idx in range(len(parts) - 1):
                c1s = re.findall(r"\b[PC]\d{2}\b", parts[idx], flags=re.IGNORECASE)
                c2s = re.findall(r"\b[PC]\d{2}\b", parts[idx + 1], flags=re.IGNORECASE)
                for c1 in c1s:
                    for c2 in c2s:
                        pa = code_to_prim.get(c1.upper())
                        pb = code_to_prim.get(c2.upper())
                        if pa and pb and pa is not pb:
                            dist = math.sqrt(
                                (pa.x_mm - pb.x_mm) ** 2
                                + (pa.y_mm - pb.y_mm) ** 2
                                + (pa.z_mm - pb.z_mm) ** 2
                            )
                            if dist < min_bend_r_mm * 0.8:
                                tight_bends.append(f"{c1.upper()}->{c2.upper()} ({dist:.0f} mm)")

    if tight_bends:
        issues.append(
            {
                "check": "minimum_tube_bend_radius",
                "severity": "WARNING",
                "component": "Fluid Routing Geometry",
                "message": (
                    f"Connected fluid parts ({', '.join(tight_bends[:4])}) sit closer than minimum tubing bend "
                    f"radius ({min_bend_r_mm:.0f} mm for {tube_od_mm:.1f} mm OD tubing) without 90-deg elbow fittings; "
                    "tubing may kink."
                ),
            }
        )

    return issues, {
        "wall_thickness_mm": round(float(enc.wall_mm or 0.0), 2),
        "min_recommended_wall_mm": min_wall,
        "tube_min_bend_radius_mm": min_bend_r_mm,
        "tight_bend_pairs": tight_bends,
    }


def evaluate_material_and_safety(
    project: PhysicalProject,
    elec_metrics: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Law 13: Galvanic Corrosion, Polymer Heat-Deflection Ceiling & Wet-to-Dry Electrical Clearance."""
    issues: list[dict[str, Any]] = []
    is_wet_domain = any(
        k in f"{project.category} " .lower() + " ".join(b.item.lower() for b in project.bom)
        for k in ("water", "osmosis", "espresso", "pump", "fluid", "liquid", "carafe", "tank", "mop")
    )

    # 1. Galvanic corrosion check on wetted metals (potential difference > 0.35 V in water)
    wetted_metals: dict[str, float] = {}
    if is_wet_domain:
        for item in project.bom:
            txt = f"{item.item} {item.specification}".lower()
            if not any(k in txt for k in ("water", "fluid", "spout", "valve", "pump", "tank", "fitting", "membrane", "filter", "manifold", "boiler")):
                continue
            for m_key in ("aluminum", "steel", "stainless", "brass", "copper"):
                if m_key == "steel" and "stainless" in txt:
                    continue
                if m_key in txt:
                    wetted_metals[m_key] = MATERIAL_MECHANICAL_PROPS[m_key]["galvanic_v"]
        if len(wetted_metals) >= 2:
            vals = list(wetted_metals.values())
            delta_v = round(max(vals) - min(vals), 2)
            if delta_v > 0.35:
                issues.append(
                    {
                        "check": "galvanic_corrosion_risk",
                        "severity": "WARNING",
                        "component": "Wetted Metals",
                        "message": (
                            f"Dissimilar metals in wet contact ({', '.join(sorted(wetted_metals))}; galvanic potential "
                            f"difference {delta_v:.2f} V > 0.35 V). Isolate with polymer fittings or standardize on 316L stainless."
                        ),
                    }
                )

    # 2. Polymer continuous temperature ceiling vs. steady-state internal operating temperature
    op_temp_c = float(elec_metrics.get("estimated_steady_temp_c") or 25.0)
    lowest_poly_name = None
    lowest_poly_c = 999.0
    all_text = f"{project.enclosure.notes} " + " ".join(f"{b.item} {b.specification}" for b in project.bom)
    all_low = all_text.lower()
    for poly in ("pla", "petg", "acrylic", "hdpe", "abs", "polypropylene", "polycarbonate"):
        if re.search(rf"\b{poly}\b", all_low):
            t_max = MATERIAL_MECHANICAL_PROPS[poly]["max_temp_c"]
            if t_max < lowest_poly_c:
                lowest_poly_c = t_max
                lowest_poly_name = poly.upper()

    if lowest_poly_name and op_temp_c >= lowest_poly_c - 5.0:
        issues.append(
            {
                "check": "polymer_thermal_deflection",
                "severity": "ERROR",
                "component": f"Structural Polymer ({lowest_poly_name})",
                "message": (
                    f"Steady-state internal temperature ({op_temp_c:.1f} C) reaches or exceeds {lowest_poly_name} "
                    f"continuous heat-deflection ceiling ({lowest_poly_c:.0f} C). Switch to PETG/ABS/polycarbonate or add cooling."
                ),
            }
        )
    elif lowest_poly_name and op_temp_c >= lowest_poly_c - 15.0:
        issues.append(
            {
                "check": "polymer_thermal_margin",
                "severity": "WARNING",
                "component": f"Structural Polymer ({lowest_poly_name})",
                "message": (
                    f"Internal temperature ({op_temp_c:.1f} C) is within 15 C of {lowest_poly_name} softening ceiling "
                    f"({lowest_poly_c:.0f} C); verify real thermal soak on bench."
                ),
            }
        )

    # 3. Wet-to-dry horizontal splash clearance between fluid components and bare logic boards
    min_wet_dry_mm = None
    prims = getattr(project, "geometry_primitives", None) or []
    if is_wet_domain and prims:
        wet_prims = [
            p for p in prims
            if any(k in str(getattr(p, "label", "")).lower() for k in ("pump", "valve", "solenoid", "filter", "membrane", "tank", "reservoir", "pitcher", "carafe"))
        ]
        dry_prims = [
            p for p in prims
            if any(k in str(getattr(p, "label", "")).lower() for k in ("esp32", "controller", "buck", "step-down", "mosfet", "switch board", "pcba", "driver"))
        ]
        for wp in wet_prims:
            wx0, wx1, wy0, wy1, wz0, wz1 = primitive_aabb(wp)
            for dp in dry_prims:
                dx0, dx1, dy0, dy1, dz0, dz1 = primitive_aabb(dp)
                # Only check horizontal separation when at overlapping elevation (above-deck dry bays are naturally elevated)
                if min(wy1, dy1) - max(wy0, dy0) < -5.0:
                    continue
                gx = max(0.0, max(wx0 - dx1, dx0 - wx1))
                gz = max(0.0, max(wz0 - dz1, dz0 - wz1))
                horiz_gap = math.hypot(gx, gz)
                if min_wet_dry_mm is None or horiz_gap < min_wet_dry_mm:
                    min_wet_dry_mm = round(horiz_gap, 1)

        if min_wet_dry_mm is not None and min_wet_dry_mm < 5.0:
            issues.append(
                {
                    "check": "wet_dry_splash_clearance",
                    "severity": "WARNING",
                    "component": "Wet/Dry Zone Separation",
                    "message": (
                        f"Exposed electronics sit only {min_wet_dry_mm:.1f} mm horizontally from a wetted fluid part at the same elevation; "
                        "add a drip baffle or increase dry-zone clearance (>= 20 mm recommended)."
                    ),
                }
            )

    return issues, {
        "is_wet_domain": is_wet_domain,
        "wetted_metals": sorted(wetted_metals.keys()),
        "lowest_polymer": lowest_poly_name,
        "lowest_polymer_max_temp_c": lowest_poly_c if lowest_poly_name else None,
        "min_wet_dry_horizontal_mm": min_wet_dry_mm,
    }


def evaluate_acoustics(project: PhysicalProject) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Law 14: Acoustics & Psychoacoustics — Logarithmic Decibel Addition & Speed-Derating Savings."""
    issues: list[dict[str, Any]] = []
    sources: list[tuple[str, float, int]] = []
    for item in project.bom:
        txt = f"{item.item} {item.specification}"
        matches = [float(m.group(1)) for m in _DB_RE.finditer(txt)]
        if not matches:
            continue
        lvl = max(matches)
        qty = max(1, int(item.proto_qty or 1))
        sources.append((item.item, lvl, qty))

    combined_dba = None
    dominant_source = None
    dominant_dba = None
    derated_80pct_dba = None
    if sources:
        linear_sum = sum(qty * (10.0 ** (lvl / 10.0)) for _, lvl, qty in sources)
        combined_dba = round(10.0 * math.log10(linear_sum), 1)
        dom_name, dom_lvl, _ = max(sources, key=lambda s: s[1] + 10.0 * math.log10(s[2]))
        dominant_source = dom_name
        dominant_dba = round(dom_lvl, 1)
        # Acoustic fan/rotary affinity law: reducing speed to 80% cuts aerodynamic sound by ~50*log10(0.8) = -4.8 dB
        derated_80pct_dba = round(combined_dba + 50.0 * math.log10(0.8), 1)

        if combined_dba > 75.0:
            issues.append(
                {
                    "check": "acoustic_noise_excessive",
                    "severity": "ERROR",
                    "component": dominant_source,
                    "message": (
                        f"Combined acoustic output ({combined_dba:.1f} dBA across {len(sources)} rated source(s); "
                        f"dominant: {dominant_source} at {dominant_dba:.1f} dBA) exceeds 75 dBA residential fatigue "
                        f"ceiling. Upsize impeller and run at 80% speed (~{derated_80pct_dba:.1f} dBA) or add acoustic enclosure."
                    ),
                }
            )
        elif combined_dba > 65.0:
            issues.append(
                {
                    "check": "acoustic_noise_high",
                    "severity": "WARNING",
                    "component": dominant_source,
                    "message": (
                        f"Combined acoustic output ({combined_dba:.1f} dBA; dominant: {dominant_source}) exceeds "
                        f"quiet indoor target (65 dBA). Running a larger actuator at 80% speed saves ~4.8 dB "
                        f"(~{derated_80pct_dba:.1f} dBA)."
                    ),
                }
            )

    return issues, {
        "sources_count": len(sources),
        "combined_dba": combined_dba,
        "dominant_source": dominant_source,
        "dominant_dba": dominant_dba,
        "derated_80pct_dba": derated_80pct_dba,
    }


def evaluate_ergonomics_and_human_safety(
    project: PhysicalProject,
    elec_metrics: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Law 15: Ergonomics & Human Safety Physiology — ISO 13732-1 Burn Thresholds, Tank Lift Mass & Pinch Guarding."""
    issues: list[dict[str, Any]] = []
    mat_name, _ = _detect_structural_material(project)
    eff_mat = mat_name or "aluminum"
    is_metal = eff_mat in ("aluminum", "steel", "stainless", "brass", "copper")
    warn_c = 55.0 if is_metal else 65.0
    err_c = 65.0 if is_metal else 75.0
    op_temp_c = float(elec_metrics.get("estimated_steady_temp_c") or 25.0)

    if op_temp_c > err_c:
        issues.append(
            {
                "check": "human_burn_hazard",
                "severity": "ERROR",
                "component": f"Outer Touch Surface ({eff_mat})",
                "message": (
                    f"Steady-state surface temperature ({op_temp_c:.1f} C) exceeds ISO 13732-1 human skin burn limit "
                    f"({err_c:.0f} C for {eff_mat}). Add thermal insulation, active cooling, or a protective outer guard."
                ),
            }
        )
    elif op_temp_c > warn_c:
        issues.append(
            {
                "check": "human_burn_margin",
                "severity": "WARNING",
                "component": f"Outer Touch Surface ({eff_mat})",
                "message": (
                    f"Steady-state temperature ({op_temp_c:.1f} C) exceeds comfortable sustained-touch threshold "
                    f"({warn_c:.0f} C for {eff_mat}); isolate touch surfaces or increase airflow."
                ),
            }
        )

    # Removable water tank / carafe / bin filled lift ergonomics (single-hand countertop guideline <= 4.5 kg)
    max_tank_l = 0.0
    max_tank_name = None
    for item in project.bom:
        txt = f"{item.item} {item.specification}"
        low = txt.lower()
        if not any(k in low for k in ("tank", "reservoir", "carafe", "pitcher", "bucket", "cassette", "bin")):
            continue
        if "fixed" in low and "removable" not in low:
            continue
        vol_l = 0.0
        for m in _LITER_RE.finditer(txt):
            vol_l = max(vol_l, float(m.group(1)))
        for m in _ML_RE.finditer(txt):
            vol_l = max(vol_l, float(m.group(1)) / 1000.0)
        if vol_l > max_tank_l:
            max_tank_l = vol_l
            max_tank_name = item.item

    max_lift_kg = round(max_tank_l * 1.0 + 0.45, 2) if max_tank_l > 0 else None
    if max_lift_kg is not None and max_lift_kg > 7.0:
        issues.append(
            {
                "check": "ergonomic_lift_overload",
                "severity": "ERROR",
                "component": max_tank_name or "Removable Reservoir",
                "message": (
                    f"Filled {max_tank_name} ({max_tank_l:.1f} L water + vessel ~ {max_lift_kg:.1f} kg) exceeds "
                    "safe single-hand countertop lift limit (> 7.0 kg). Split into smaller chambers or plumb direct feed."
                ),
            }
        )
    elif max_lift_kg is not None and max_lift_kg > 4.5:
        issues.append(
            {
                "check": "ergonomic_lift_heavy",
                "severity": "WARNING",
                "component": max_tank_name or "Removable Reservoir",
                "message": (
                    f"Filled {max_tank_name} (~{max_lift_kg:.1f} kg at {max_tank_l:.1f} L) exceeds comfortable "
                    "single-hand lift target (4.5 kg); verify sturdy two-handed grip or reduce reservoir volume."
                ),
            }
        )

    # Finger pinch-point guarding on exposed rotating/cutting assemblies
    bom_low = " ".join(f"{b.item} {b.specification}" for b in project.bom).lower()
    has_pinch_hazard = any(
        k in bom_low for k in ("blade", "burr", "spur gear", "chain drive", "belt drive", "auger", "crusher", "cutting")
    )
    all_safety_text = (
        f"{bom_low} {(project.enclosure.notes or '').lower()} "
        + " ".join(project.firmware_state_machine).lower()
        + " ".join(f"{f.failure_mode} {f.hardware_safeguard}" for f in project.fmea_items).lower()
    )
    guard_present = any(
        k in all_safety_text
        for k in ("guard", "grille", "mesh", "shroud", "cover", "interlock", "lid", "hopper", "chute", "housing", "baffle", "finger")
    )
    if has_pinch_hazard and len(project.bom) >= 5 and not guard_present:
        issues.append(
            {
                "check": "pinch_point_guard_missing",
                "severity": "WARNING",
                "component": "Moving Mechanism Guarding",
                "message": (
                    "Rotating or cutting mechanism (burr/blade/gear/belt) detected without a documented finger guard, "
                    "hopper baffle, shroud, or lid safety interlock."
                ),
            }
        )

    return issues, {
        "outer_touch_material": eff_mat,
        "touch_temp_c": round(op_temp_c, 1),
        "touch_burn_limit_c": warn_c,
        "max_removable_tank_liters": round(max_tank_l, 2) if max_tank_l > 0 else None,
        "max_removable_lift_kg": max_lift_kg,
        "moving_hazard_guarded": guard_present if has_pinch_hazard else True,
    }


def evaluate_hygiene_and_chemistry(
    project: PhysicalProject,
    elec_metrics: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Law 16: Microbiology, Hygiene & Water Chemistry — Biofilm Control, Potable Materials & Mineral Scaling."""
    issues: list[dict[str, Any]] = []
    cat_and_bom = (f"{project.category} " + " ".join(f"{b.item} {b.specification}" for b in project.bom)).lower()
    is_wet = any(
        k in cat_and_bom
        for k in ("water", "osmosis", "purifier", "espresso", "coffee", "beverage", "humidifier", "mop", "boiler", "kettle", "brewer", "carafe")
    )
    is_food_contact = any(
        k in cat_and_bom
        for k in ("water", "osmosis", "purifier", "espresso", "coffee", "beverage", "drinking", "potable", "food", "grinder", "mill", "carafe", "brewer")
    )
    all_ctx = (
        f"{cat_and_bom} {(project.enclosure.notes or '').lower()} "
        + " ".join(project.firmware_state_machine).lower()
        + " ".join(f"{t.resolution} {t.rationale}" for t in project.tradeoffs).lower()
        + " ".join(f"{v.name} {v.test_method}" for v in project.validation_tests).lower()
    )

    has_vessel = any(k in cat_and_bom for k in ("tank", "reservoir", "cassette", "basin", "sump", "carafe", "pitcher"))
    biofilm_ok = any(
        k in all_ctx
        for k in ("drain", "flush", "purge", "removable", "washable", "dishwasher", "uv", "sanitize", "dry", "empty", "rinse", "clean")
    )
    if is_wet and has_vessel and len(project.bom) >= 5 and not biofilm_ok:
        issues.append(
            {
                "check": "biofilm_stagnation_risk",
                "severity": "WARNING",
                "component": "Water Reservoir Hygiene",
                "message": (
                    "Water storage vessel detected without a drain, auto-flush cycle, removable washable tank, "
                    "or drying/sanitization plan; standing water develops bacterial biofilm within 48-72 hours."
                ),
            }
        )

    has_wetted_parts = any(
        k in cat_and_bom for k in ("tubing", "hose", "pump", "valve", "tank", "reservoir", "spout", "filter", "membrane")
    )
    food_spec_ok = any(
        k in cat_and_bom
        for k in (
            "food-grade", "food grade", "food-safe", "food safe", "nsf", "fda", "potable",
            "bpa-free", "bpa free", "borosilicate", "316l", "304", "platinum-cured",
            "epdm", "silicone", "ptfe", "lldpe", "polypropylene",
        )
    )
    if is_food_contact and has_wetted_parts and len(project.bom) >= 5 and not food_spec_ok:
        issues.append(
            {
                "check": "food_contact_certification_missing",
                "severity": "WARNING",
                "component": "Wetted / Food-Contact Path",
                "message": (
                    "Drinking-water or food-contact product does not specify food-safe wetted materials "
                    "(e.g., NSF/FDA silicone, LLDPE, EPDM, borosilicate glass, or 316L/304 stainless steel)."
                ),
            }
        )

    heated_water = is_wet and any(
        k in cat_and_bom for k in ("boiler", "thermoblock", "heating element", "immersion heater", "steam", "kettle", "water heater")
    )
    scale_ok = any(
        k in all_ctx
        for k in ("descale", "descaling", "citric", "softener", "resin", "reverse osmosis", "ro membrane", "filter", "flush", "purge")
    )
    if heated_water and len(project.bom) >= 5 and not scale_ok:
        issues.append(
            {
                "check": "mineral_scaling_risk",
                "severity": "WARNING",
                "component": "Heated Water Path",
                "message": (
                    "Heated water (> 60 C) precipitates calcium/magnesium scale inside boilers and valves; "
                    "specify inlet filtration/softening or a serviceable descaling procedure."
                ),
            }
        )

    return issues, {
        "is_wet_hygiene_domain": is_wet,
        "is_food_contact_domain": is_food_contact,
        "biofilm_mitigation_present": biofilm_ok if (is_wet and has_vessel) else True,
        "food_contact_materials_specified": food_spec_ok if (is_food_contact and has_wetted_parts) else True,
        "heated_water_present": heated_water,
        "scale_mitigation_present": scale_ok if heated_water else True,
    }


def evaluate_reliability_and_aging(
    project: PhysicalProject,
    elec_metrics: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Law 17: Reliability Physics & Chemical Aging — Arrhenius 10 C Rule & High-Speed Bearing Life."""
    issues: list[dict[str, Any]] = []
    op_temp_c = float(elec_metrics.get("estimated_steady_temp_c") or 25.0)
    # Arrhenius 10 C rule: every +10 C above 25 C baseline halves nominal electrolytic capacitor & elastomer seal life
    raw_factor = 2.0 ** -((op_temp_c - 25.0) / 10.0)
    life_multiplier = round(min(1.0, raw_factor), 3)

    if op_temp_c >= 75.0:
        issues.append(
            {
                "check": "arrhenius_thermal_aging_critical",
                "severity": "ERROR",
                "component": "Electronics & Elastomer Seals",
                "message": (
                    f"Internal operating temperature ({op_temp_c:.1f} C) cuts nominal capacitor and seal service life "
                    f"to {life_multiplier:.2f}x of 25 C baseline (Arrhenius 10 C halving law). Add forced cooling or derate load."
                ),
            }
        )
    elif op_temp_c >= 55.0:
        issues.append(
            {
                "check": "arrhenius_thermal_aging_high",
                "severity": "WARNING",
                "component": "Electronics & Elastomer Seals",
                "message": (
                    f"Internal operating temperature ({op_temp_c:.1f} C) reduces nominal component aging life to "
                    f"~{life_multiplier:.2f}x of 25 C baseline; specify 105 C capacitors, FKM/silicone seals, or improve ventilation."
                ),
            }
        )

    bom_low = " ".join(f"{b.item} {b.specification}" for b in project.bom).lower()
    max_rpm = 0.0
    for item in project.bom:
        for m in _RPM_RE.finditer(f"{item.item} {item.specification}"):
            max_rpm = max(max_rpm, float(m.group(1)))
    has_sleeve = any(k in bom_low for k in ("sleeve bearing", "plain bushing", "bronze bushing", "plastic bushing"))
    has_sealed_ball = any(
        k in bom_low for k in ("ball bearing", "608", "6202", "606", "2rs", "zz", "angular contact", "roller bearing")
    )
    if has_sleeve and max_rpm >= 1500.0 and not has_sealed_ball:
        issues.append(
            {
                "check": "bearing_wear_life_risk",
                "severity": "WARNING",
                "component": "Rotary Shaft Bearings",
                "message": (
                    f"High-speed rotary load ({max_rpm:.0f} RPM) specifies sleeve/plain bushings without sealed ball "
                    "bearings (e.g., 2RS sealed deep-groove bearings); accelerated wear and seizure risk."
                ),
            }
        )

    return issues, {
        "operating_temp_c": round(op_temp_c, 1),
        "arrhenius_life_multiplier": life_multiplier,
        "max_rpm_detected": round(max_rpm, 0) if max_rpm > 0 else None,
        "sealed_bearings_specified": has_sealed_ball,
    }


def evaluate_control_and_failsafes(project: PhysicalProject) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Law 18: Control Theory & Fail-Safe Dynamics — Fault-Lockout States & Heater Thermal-Runaway Feedback."""
    issues: list[dict[str, Any]] = []
    bom_low = " ".join(f"{b.item} {b.specification}" for b in project.bom).lower()
    has_controller = any(
        k in bom_low
        for k in ("esp32", "stm32", "mcu", "microcontroller", "arduino", "rp2040", "pico", "controller", "control pcba")
    )
    has_active_actuator = any(
        k in bom_low
        for k in ("pump", "heater", "boiler", "thermoblock", "motor", "solenoid", "valve", "blower", "compressor", "blade", "burner")
    )
    states = project.firmware_state_machine or []
    states_low = " ".join(states).lower()
    failsafe_present = any(
        k in states_low
        for k in (
            "fault", "lockout", "shutoff", "shut-off", "e-stop", "estop", "emergency",
            "cutoff", "cut-off", "watchdog", "abort", "error", "safe_off", "safe off",
            "overtemp", "overcurrent", "leak", "kill", "stop",
        )
    )
    if has_controller and has_active_actuator and len(states) >= 3 and not failsafe_present:
        issues.append(
            {
                "check": "control_failsafe_state_missing",
                "severity": "WARNING",
                "component": "Controller State Machine",
                "message": (
                    "Microcontroller drives active electromechanical/thermal actuators, but firmware_state_machine "
                    "contains no explicit FAULT/LOCKOUT/SHUTOFF fail-safe state to de-energize outputs on sensor or watchdog failure."
                ),
            }
        )

    # Active heater without temperature feedback or hardware thermal cutoff -> thermal runaway / fire hazard
    has_heater = any(
        k in bom_low for k in ("heating element", "boiler", "thermoblock", "immersion heater", "cartridge heater", "silicone heater", "ptc heater")
    )
    has_temp_feedback = any(
        k in bom_low + " " + states_low
        for k in ("ntc", "thermistor", "thermocouple", "pt100", "rtd", "temp sensor", "temperature", "thermal fuse", "thermostat", "ds18b20", "max31855")
    )
    if has_controller and has_heater and not has_temp_feedback:
        issues.append(
            {
                "check": "thermal_runaway_sensor_missing",
                "severity": "ERROR",
                "component": "Thermal Control Loop",
                "message": (
                    "Active heating element controlled by a microcontroller has no closed-loop temperature sensor "
                    "(NTC/thermocouple/RTD) or hardware thermal fuse; open-loop heating creates a thermal runaway fire hazard."
                ),
            }
        )

    return issues, {
        "has_controller": has_controller,
        "has_active_actuator": has_active_actuator,
        "state_count": len(states),
        "failsafe_state_present": failsafe_present if (has_controller and has_active_actuator and states) else True,
        "thermal_runaway_protected": has_temp_feedback if has_heater else True,
    }


def evaluate_isolation_and_emc(
    project: PhysicalProject,
    elec_metrics: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Law 19: Electrical Isolation & Electromagnetic Compatibility — Mains Safety & Analog Sensor Decoupling."""
    issues: list[dict[str, Any]] = []
    bom_low = " ".join(f"{b.item} {b.specification}" for b in project.bom).lower()
    all_ctx = (
        f"{bom_low} {(project.enclosure.notes or '').lower()} "
        + " ".join(f"{f.failure_mode} {f.hardware_safeguard}" for f in project.fmea_items).lower()
    )

    internal_mains_items: list[str] = []
    has_external_brick = False
    has_battery = False
    for item in project.bom:
        low = f"{item.item} {item.specification}".lower()
        if any(k in low for k in ("battery", "lipo", "li-ion", "lithium", "18650", "21700", "lifepo4")):
            has_battery = True
        is_ext_brick = any(
            k in low for k in ("external", "desktop", "brick", "wall adapter", "power adapter", "ul class ii", "class ii", "barrel jack", "usb-c pd")
        )
        if is_ext_brick:
            has_external_brick = True
            continue
        if any(k in low for k in ("110v", "120v", "220v", "230v", "240v", "vac", "ac mains", "mains ac", "lrs-", "iec c14", "ac inlet", "mains heater", "ac motor")):
            internal_mains_items.append(item.item)

    internal_mains = bool(internal_mains_items)
    has_fuse = any(k in all_ctx for k in ("fuse", "breaker", "polyfuse", "overcurrent", "gfci", "rcd"))
    has_ground_or_iso = any(
        k in all_ctx
        for k in ("earth", "protective earth", "pe ground", "grounding", "grounded", "double insulated", "class ii", "terminal cover", "creepage", "enclosed", "strain relief")
    )
    if internal_mains and not has_fuse:
        issues.append(
            {
                "check": "mains_overcurrent_protection_missing",
                "severity": "WARNING",
                "component": internal_mains_items[0],
                "message": (
                    f"Internal mains AC component ({internal_mains_items[0]}) detected without an explicit fuse, "
                    "circuit breaker, or GFCI overcurrent protection in the parts list."
                ),
            }
        )
    if internal_mains and not has_ground_or_iso:
        issues.append(
            {
                "check": "mains_isolation_grounding_missing",
                "severity": "WARNING",
                "component": internal_mains_items[0],
                "message": (
                    f"Internal mains AC wiring ({internal_mains_items[0]}) detected without documented protective earth "
                    "grounding, double insulation, terminal covers, or strain relief (or switch to a certified external Class II DC brick)."
                ),
            }
        )

    # Power-bus vs. sensitive analog sensor decoupling (EMC noise isolation)
    bus_a = float(elec_metrics.get("estimated_bus_current_a") or 0.0)
    has_inductive = any(k in bom_low for k in ("motor", "pump", "solenoid", "blower", "compressor", "grinder"))
    has_analog_sensor = any(
        k in bom_low for k in ("tds", "load cell", "hx711", "conductivity", "analog", "adc", "thermistor", "ntc", "pressure transducer", "strain gauge")
    )
    has_logic_reg = any(
        k in bom_low for k in ("buck", "step-down", "ldo", "5v", "3.3v", "isolated", "optocoupler", "regulator", "usb")
    )
    if has_inductive and has_analog_sensor and bus_a >= 2.0 and len(project.bom) >= 5 and not has_logic_reg:
        issues.append(
            {
                "check": "emc_sensor_supply_decoupling_missing",
                "severity": "WARNING",
                "component": "Analog Sensor Power Rail",
                "message": (
                    f"High-current inductive loads ({bus_a:.1f} A) share the build with sensitive analog sensors "
                    "without a separate regulated/isolated 5V or 3.3V logic supply; switching noise will corrupt readings."
                ),
            }
        )

    if internal_mains:
        mains_arch = "internal_mains_ac"
    elif has_external_brick:
        mains_arch = "external_low_voltage_brick"
    elif has_battery:
        mains_arch = "battery_powered"
    else:
        mains_arch = "low_voltage_dc"

    return issues, {
        "mains_architecture": mains_arch,
        "internal_mains_detected": internal_mains,
        "mains_protection_present": (has_fuse and has_ground_or_iso) if internal_mains else True,
        "analog_sensor_decoupled": has_logic_reg if (has_inductive and has_analog_sensor) else True,
    }


def run_universal_engineering_checks(project: PhysicalProject) -> dict[str, Any]:
    """Run all 19 domain-independent engineering, math, physics, and scientific laws on a project."""
    elec_issues, elec_metrics = evaluate_electrical_and_thermal(project)
    rot_issues, rot_checks = evaluate_rotational_mechanics(project)
    pack_issues, pack_metrics = evaluate_packing_and_tolerances(project)
    coll_issues, coll_metrics = evaluate_primitive_collisions(project)
    stab_issues, stab_metrics = evaluate_static_stability(project)
    struct_issues, struct_metrics = evaluate_structural_mechanics(project)
    fluid_issues, fluid_metrics = evaluate_fluid_and_pressure(project)
    trans_issues, trans_metrics = evaluate_electrical_transients(project, elec_metrics)
    vib_issues, vib_metrics = evaluate_vibration_and_resonance(project)
    geom_issues, geom_metrics = evaluate_assembly_geometry(project)
    mat_issues, mat_metrics = evaluate_material_and_safety(project, elec_metrics)
    ic_issues, ic_summaries = evaluate_interface_contracts(project)
    fmea_issues, fmea_metrics = evaluate_fmea_and_dfma(project)
    acoust_issues, acoust_metrics = evaluate_acoustics(project)
    ergo_issues, ergo_metrics = evaluate_ergonomics_and_human_safety(project, elec_metrics)
    hyg_issues, hyg_metrics = evaluate_hygiene_and_chemistry(project, elec_metrics)
    rel_issues, rel_metrics = evaluate_reliability_and_aging(project, elec_metrics)
    ctrl_issues, ctrl_metrics = evaluate_control_and_failsafes(project)
    iso_issues, iso_metrics = evaluate_isolation_and_emc(project, elec_metrics)

    all_issues = (
        elec_issues
        + rot_issues
        + pack_issues
        + coll_issues
        + stab_issues
        + struct_issues
        + fluid_issues
        + trans_issues
        + vib_issues
        + geom_issues
        + mat_issues
        + ic_issues
        + fmea_issues
        + acoust_issues
        + ergo_issues
        + hyg_issues
        + rel_issues
        + ctrl_issues
        + iso_issues
    )
    return {
        "passed": not any(i["severity"] == "ERROR" for i in all_issues),
        "laws_evaluated": 19,
        "issues": all_issues,
        "electrical_and_thermal": elec_metrics,
        "electrical_transients": trans_metrics,
        "rotational_mechanics": rot_checks,
        "packing_and_tolerances": pack_metrics,
        "primitive_collisions": coll_metrics,
        "static_stability": stab_metrics,
        "structural_mechanics": struct_metrics,
        "fluid_and_pressure": fluid_metrics,
        "vibration_and_resonance": vib_metrics,
        "assembly_geometry": geom_metrics,
        "material_and_safety": mat_metrics,
        "interface_contracts": ic_summaries,
        "fmea_and_dfma": fmea_metrics,
        "acoustics": acoust_metrics,
        "ergonomics_and_safety": ergo_metrics,
        "hygiene_and_chemistry": hyg_metrics,
        "reliability_and_aging": rel_metrics,
        "control_and_failsafes": ctrl_metrics,
        "isolation_and_emc": iso_metrics,
    }
