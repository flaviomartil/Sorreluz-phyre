"""Automated physical sanity checks: geometry fit, loaded airflow, power headroom, battery packs, and landed cost."""

from __future__ import annotations

import re
from typing import Any

from .engineering import run_universal_engineering_checks
from .models import BuildGoal, PhysicalProject, normalize_build_goal

# Patterns to extract dimensional, electrical, and hydraulic claims from specifications.
_DIM_3D_RE = re.compile(r"(\d{2,4})\s*[xX×]\s*(\d{2,4})\s*[xX×]\s*(\d{2,4})\s*mm")
_FAN_ARRAY_RE = re.compile(r"(?<![\dxX×])\b(\d{1,2})\s*[xX×]\s*(\d{2,3})\s*mm\b")
_PASSTHROUGH_OR_PASSIVE_HINTS = (
    "hub", "switch board", "driver board", "power driver", "distribution",
    "mosfet", "relay", "buck", "step-down", "regulator", "guard", "grill",
    "grille", "bracket", "mount",
)
_WATT_RE = re.compile(r"\((\d{1,4}(?:\.\d+)?)\s*W\)|\b(\d{1,4}(?:\.\d+)?)\s*W\b")
_CFM_RE = re.compile(r"(?:>=|≥)?\s*(\d{2,4})\s*CFM", re.IGNORECASE)
_LITER_RE = re.compile(r"(\d+(?:\.\d+)?)\s*L\b")
_GPD_RE = re.compile(r"(\d{2,4})\s*GPD\b", re.IGNORECASE)
_MIN_FILL_RE = re.compile(r"(?:<=|≤|<)\s*(\d+(?:\.\d+)?)\s*min", re.IGNORECASE)
_SEARCH_URL_RE = re.compile(
    r"(google\.com/search|/s\?k=|/result\?keywords=|/products/filter/|/search\?q=|/c/\?q=)",
    re.IGNORECASE,
)
_VOLT_RANGE_RE = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s*[-–to]+\s*(\d{1,3}(?:\.\d+)?)\s*V(?:DC|AC)?\b", re.IGNORECASE)
_VOLT_SINGLE_RE = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s*V(AC|DC)?\b", re.IGNORECASE)
_AC_HINT_RE = re.compile(r"\b\d{1,3}\s*v\s*ac\b|24vac|120vac|230vac|110vac", re.IGNORECASE)
_FRAC_PORT_RE = re.compile(
    r"\b(1/8|1/4|3/8|1/2|5/16)\s*(?:-?\s*in(?:ch)?|\"|”)?\s*(?:od|id|qc|quick[- ]?connect|push[- ]?fit|port|ports|barb|npt|fpt|mpt|tubing|tube|fitting)",
    re.IGNORECASE,
)
_MM_PORT_RE = re.compile(
    r"\b(4|6|8|10|12)\s*mm\s*(?:od|id|push[- ]?fit|port|ports|barb|tubing|tube|hose|fitting)",
    re.IGNORECASE,
)
_PART_CODE_RE = re.compile(r"^([PC]\d{1,3})\b", re.IGNORECASE)
_FASTENER_CALLOUT_RE = re.compile(
    r"\b(M[2-8]\s*(?:screw|bolt|nut|standoff|bolt|hex|socket|machine)?|screws?|bolts?|standoffs?|grommets?|zip\s*ties?|cable\s*ties?)\b",
    re.IGNORECASE,
)
_SHAFT_DIA_RE = re.compile(
    r"(?:\b(\d{1,2}(?:\.\d+)?)\s*mm\s*(?:dia(?:meter)?\s*)?(?:d-?)?shaft\b|\bshaft\s*(?:dia(?:meter)?[:\s]*)?(\d{1,2}(?:\.\d+)?)\s*mm\b)",
    re.IGNORECASE,
)
_BORE_DIA_RE = re.compile(
    r"(?:\b(\d{1,2}(?:\.\d+)?)\s*mm\s*(?:inner\s*)?(?:bore|id)\b|\b(?:bore|id)\s*[:\s]*(\d{1,2}(?:\.\d+)?)\s*mm\b)",
    re.IGNORECASE,
)
_ISO_BEARING_RE = re.compile(r"\b(6[02389])(\d{2})\b|\b(60[6789]|62[56789])\b")


def is_direct_product_url(url: str) -> bool:
    """Return True only if url points to a specific product page rather than a generic search or bare homepage."""
    cleaned = (url or "").strip()
    if not cleaned.startswith(("http://", "https://")):
        return False
    if _SEARCH_URL_RE.search(cleaned):
        return False
    # Reject bare domain homepages like https://jlcpcb.com/ with no product path
    without_scheme = cleaned.split("://", 1)[1]
    parts = without_scheme.split("/", 1)
    if len(parts) < 2 or not parts[1].strip("/"):
        return False
    return True


def check_geometry_fit(project: PhysicalProject) -> list[dict[str, Any]]:
    """Verify major specified sub-components fit inside the declared enclosure envelope."""
    enc = project.enclosure
    inner_w = enc.width_mm - 2.0 * enc.wall_mm
    inner_d = enc.depth_mm - 2.0 * enc.wall_mm
    inner_h = enc.height_mm - 2.0 * enc.wall_mm
    inner_sorted = sorted([inner_w, inner_d, inner_h])

    issues: list[dict[str, Any]] = []

    for item in project.bom:
        text = f"{item.item} {item.specification}"

        # 1. Check explicit 3D component boxes (e.g., 305x406x50mm filter panels)
        for m in _DIM_3D_RE.finditer(text):
            dims = sorted([float(m.group(1)), float(m.group(2)), float(m.group(3))])
            # Each sorted dimension of a single internal part must fit inside the sorted inner enclosure
            if any(part_d > enc_d for part_d, enc_d in zip(dims, inner_sorted)):
                issues.append(
                    {
                        "check": "geometry_fit",
                        "severity": "ERROR",
                        "component": item.item,
                        "message": (
                            f"Component dimensions ({m.group(1)} x {m.group(2)} x {m.group(3)} mm) "
                            f"exceed internal enclosure envelope ({inner_w:.1f} x {inner_d:.1f} x {inner_h:.1f} mm)."
                        ),
                    }
                )
            elif "motor" in text.lower() and any(
                k in " ".join(f"{b.subsystem} {b.item}" for b in project.bom).lower()
                for k in ("burr", "grind chamber", "spindle", "carrier")
            ):
                horiz_span = max(inner_w, inner_d)
                if dims[2] > horiz_span * 0.65:
                    issues.append(
                        {
                            "check": "axial_stackup_clearance",
                            "severity": "WARNING",
                            "component": item.item,
                            "message": (
                                f"Motor body length ({dims[2]:.0f} mm) occupies {dims[2] / horiz_span * 100:.0f}% of "
                                f"internal horizontal depth ({horiz_span:.1f} mm); verify total coaxial stackup "
                                "(motor body + shaft/coupling + bearings + burr chamber) fits without extending the frame."
                            ),
                        }
                    )
            elif item.proto_qty >= 2 and any(k in text.lower() for k in ("panel", "filter")):
                # Dual opposing side panels require the panel's width (middle dimension) to fit the side depth
                side_span = min(inner_w, inner_d)
                if dims[1] > side_span:
                    issues.append(
                        {
                            "check": "geometry_fit",
                            "severity": "ERROR",
                            "component": item.item,
                            "message": (
                                f"Opposing pair of panels ({dims[1]:.0f} mm wide) exceeds the enclosure's "
                                f"shorter side span ({side_span:.1f} mm)."
                            ),
                        }
                    )

        # 2. Check parallel fan arrays (e.g., 6x 140mm fans -> 2x3 = 280x420mm footprint)
        # Strip 3D LxWxH mm boxes first so "140x140x27mm" or "380x394x44mm" never parses as 140 or 380 fans.
        fan_search_text = _DIM_3D_RE.sub(" ", text)
        for m in _FAN_ARRAY_RE.finditer(fan_search_text):
            count = int(m.group(1))
            dia = float(m.group(2))
            if "fan" in text.lower() and 2 <= count <= 24 and 40.0 <= dia <= 300.0:
                # Best rectangular grid for count fans (e.g., 6 -> 2x3, 4 -> 2x2, 2 -> 1x2)
                rows = 1
                for r in range(1, int(count**0.5) + 1):
                    if count % r == 0:
                        rows = r
                cols = count // rows
                req_short = rows * dia
                req_long = cols * dia
                top_short, top_long = sorted([inner_w, inner_d])
                if req_short > top_short or req_long > top_long:
                    issues.append(
                        {
                            "check": "fan_array_fit",
                            "severity": "ERROR",
                            "component": item.item,
                            "message": (
                                f"{count} fans at {dia:.0f} mm ({rows}x{cols} grid needs "
                                f"{req_short:.0f} x {req_long:.0f} mm) do not fit inside top footprint "
                                f"({top_short:.1f} x {top_long:.1f} mm)."
                            ),
                        }
                    )

    return issues


def check_airflow_and_power(project: PhysicalProject) -> list[dict[str, Any]]:
    """Sanity-check loaded fan airflow derating, total power budget, volume packing, and hydraulic flow."""
    issues: list[dict[str, Any]] = []

    total_open_air_cfm = 0.0
    psu_watts = 0.0
    active_load_watts = 0.0
    has_electronics = False
    vessel_liters = 0.0
    clean_batch_liters = 0.0
    min_gpd = 0.0

    for item in project.bom:
        text = f"{item.item} {item.specification}"
        lower = text.lower()
        sub = item.subsystem.lower()

        if sub in ("electronics", "air mover", "hydraulics", "fluidics", "sensors", "ui"):
            has_electronics = True

        if "fan" in lower:
            cfm_match = _CFM_RE.search(text)
            if cfm_match:
                per_fan = float(cfm_match.group(1))
                total_open_air_cfm += per_fan * max(item.proto_qty, 1)

        if any(k in lower for k in ("power supply", "adapter", "psu", "power brick", "desktop supply")):
            for wm in _WATT_RE.finditer(text):
                val = float(wm.group(1) or wm.group(2))
                psu_watts = max(psu_watts, val)
        else:
            # Sum declared load wattage of active powered components (skip pass-through hubs/drivers/guards)
            name_low = item.item.lower()
            is_passthrough = any(k in name_low for k in _PASSTHROUGH_OR_PASSIVE_HINTS)
            if not is_passthrough and any(k in lower for k in ("pump", "solenoid", "valve", "fan", "heater", "motor", "uv")):
                watts = [float(wm.group(1) or wm.group(2)) for wm in _WATT_RE.finditer(text)]
                if watts:
                    active_load_watts += max(watts) * max(item.proto_qty, 1)

        # Track water vessel volumes & hydraulic flow ratings
        if sub in ("vessel", "tank") or any(k in lower for k in ("carafe", "tank", "reservoir", "cassette")):
            l_matches = [float(m.group(1)) for m in _LITER_RE.finditer(item.item)] or [
                float(m.group(1)) for m in _LITER_RE.finditer(text)
            ]
            if l_matches:
                vol = sum(l_matches) * max(item.proto_qty, 1) if len(l_matches) <= 2 else max(l_matches) * max(item.proto_qty, 1)
                vessel_liters += vol
                if "carafe" in lower or "clean" in lower:
                    carafe_m = re.search(r"(\d+(?:\.\d+)?)\s*L\b[^,;]*?(?:carafe|pitcher|clean)", text, re.IGNORECASE)
                    clean_batch_liters = max(clean_batch_liters, float(carafe_m.group(1)) if carafe_m else min(l_matches))

        gpd_matches = [float(m.group(1)) for m in _GPD_RE.finditer(text)]
        if gpd_matches:
            g = min(gpd_matches)
            min_gpd = g if min_gpd == 0 else min(min_gpd, g)

    # 1. Under dense particulate filter resistance, axial fans deliver ~50-65% of open-air CFM
    if total_open_air_cfm > 0:
        realistic_loaded_max_cfm = round(total_open_air_cfm * 0.65, 1)
        target_blob = " ".join(
            [t.pass_criteria for t in project.validation_tests]
            + [f.clean_room_fix for f in project.failure_modes]
        )
        claimed = [float(m.group(1)) for m in _CFM_RE.finditer(target_blob)]
        if claimed:
            max_claimed = max(claimed)
            if max_claimed > realistic_loaded_max_cfm:
                issues.append(
                    {
                        "check": "airflow_derating",
                        "severity": "WARNING",
                        "component": "Air Mover",
                        "message": (
                            f"Target airflow ({max_claimed:.0f} cubic feet per minute) exceeds realistic "
                            f"loaded axial capacity (~{realistic_loaded_max_cfm:.0f} cubic feet per minute, "
                            f"65% of {total_open_air_cfm:.0f} open-air rating under dense filter resistance). "
                            "Lower the target rating, add fans, or switch to higher-pressure blowers."
                        ),
                    }
                )

    # 2. Power supply presence and total electrical load headroom check
    if project.bom and psu_watts == 0 and has_electronics:
        issues.append(
            {
                "check": "power_supply",
                "severity": "WARNING",
                "component": "Power Supply",
                "message": "No power supply wattage detected in the parts list; specify rated watts to verify headroom.",
            }
        )
    elif psu_watts > 0 and active_load_watts > 0:
        total_with_logic = round(active_load_watts + 5.0, 1)
        if total_with_logic > psu_watts:
            issues.append(
                {
                    "check": "power_budget",
                    "severity": "ERROR",
                    "component": "Power Supply",
                    "message": (
                        f"Estimated peak load ({total_with_logic:.0f} W including 5 W controller allowance) "
                        f"exceeds declared power supply rating ({psu_watts:.0f} W)."
                    ),
                }
            )
        elif total_with_logic > psu_watts * 0.85:
            issues.append(
                {
                    "check": "power_budget",
                    "severity": "WARNING",
                    "component": "Power Supply",
                    "message": (
                        f"Power supply headroom is tight ({total_with_logic:.0f} W load on {psu_watts:.0f} W supply); "
                        "keep >= 15% safety margin for motor startup surge."
                    ),
                }
            )

    # 3. Internal vessel volume packing check (catches impossible multi-liter tanks in tiny boxes)
    if vessel_liters > 0:
        enc = project.enclosure
        inner_l = (
            max(enc.width_mm - 2.0 * enc.wall_mm, 1.0)
            * max(enc.depth_mm - 2.0 * enc.wall_mm, 1.0)
            * max(enc.height_mm - 2.0 * enc.wall_mm, 1.0)
        ) / 1_000_000.0
        fill_ratio = vessel_liters / inner_l
        if fill_ratio > 0.72:
            issues.append(
                {
                    "check": "volume_packing",
                    "severity": "ERROR",
                    "component": "Vessel Packing",
                    "message": (
                        f"Declared water vessels ({vessel_liters:.1f} L) occupy {fill_ratio * 100:.0f}% of total "
                        f"internal enclosure volume ({inner_l:.1f} L), leaving insufficient room for pump, filters, and electronics."
                    ),
                }
            )
        elif fill_ratio > 0.55:
            issues.append(
                {
                    "check": "volume_packing",
                    "severity": "WARNING",
                    "component": "Vessel Packing",
                    "message": (
                        f"Declared water vessels ({vessel_liters:.1f} L) consume {fill_ratio * 100:.0f}% of "
                        f"internal volume ({inner_l:.1f} L); verify clearance for cartridges and plumbing bends."
                    ),
                }
            )

    # 4. Hydraulic batch fill-time physics check (gallons-per-day membrane flux vs claimed batch fill time)
    if min_gpd > 0 and clean_batch_liters > 0:
        liters_per_min = (min_gpd * 3.78541) / 1440.0
        min_physical_minutes = clean_batch_liters / liters_per_min
        test_blob = " ".join(t.pass_criteria for t in project.validation_tests)
        claimed_mins = [float(m.group(1)) for m in _MIN_FILL_RE.finditer(test_blob)]
        if claimed_mins and min(claimed_mins) < min_physical_minutes * 0.92:
            issues.append(
                {
                    "check": "hydraulic_fill_time",
                    "severity": "WARNING",
                    "component": "Hydraulics",
                    "message": (
                        f"Claimed fill time (<= {min(claimed_mins):.1f} min for {clean_batch_liters:.1f} L) is faster "
                        f"than nominal {min_gpd:.0f} GPD membrane flux (~{min_physical_minutes:.1f} min physical minimum)."
                    ),
                }
            )

    return issues


def estimate_landed_factory_cost(mass_1k_parts_usd: float) -> dict[str, float]:
    """Estimate realistic landed unit cost beyond bare parts (assembly, freight, duties, warranty buffer)."""
    assembly_and_test = round(max(6.0, mass_1k_parts_usd * 0.12), 2)
    freight_and_duty = round(max(8.0, mass_1k_parts_usd * 0.14), 2)
    warranty_reserve = round(mass_1k_parts_usd * 0.05, 2)
    landed_total = round(mass_1k_parts_usd + assembly_and_test + freight_and_duty + warranty_reserve, 2)
    return {
        "parts_only_1k_usd": round(mass_1k_parts_usd, 2),
        "assembly_and_test_usd": assembly_and_test,
        "freight_and_duty_usd": freight_and_duty,
        "warranty_reserve_usd": warranty_reserve,
        "estimated_landed_1k_usd": landed_total,
    }


def _extract_voltages(text: str) -> tuple[list[float], list[tuple[float, float]], bool]:
    """Return (point_voltages, voltage_ranges, is_explicit_ac) from a part description."""
    is_ac = bool(_AC_HINT_RE.search(text))
    ranges: list[tuple[float, float]] = []
    # Strip AC mains input strings like "100-240VAC" or "90-264V AC" when reading DC supply specs
    cleaned = re.sub(r"\b(?:85|90|100|110|115|120)\s*[-–/]\s*(?:220|230|240|264)\s*V(?:\s*AC)?\b", "", text, flags=re.IGNORECASE)
    for m in _VOLT_RANGE_RE.finditer(cleaned):
        lo, hi = float(m.group(1)), float(m.group(2))
        if 1.0 <= lo <= hi <= 100.0:
            ranges.append((lo, hi))
    points: list[float] = []
    for m in _VOLT_SINGLE_RE.finditer(cleaned):
        val = float(m.group(1))
        kind = (m.group(2) or "").upper()
        if kind == "AC" and val <= 60.0:
            is_ac = True
        if 1.0 <= val <= 100.0:
            points.append(val)
    return points, ranges, is_ac


def _extract_shaft_diameters_mm(text: str) -> set[float]:
    """Extract declared motor/spindle shaft diameters in mm."""
    out: set[float] = set()
    for m in _SHAFT_DIA_RE.finditer(text):
        val = float(m.group(1) or m.group(2))
        if 2.0 <= val <= 60.0:
            out.add(round(val, 2))
    return out


def _extract_bearing_bores_mm(text: str) -> set[float]:
    """Extract bearing inner bore diameters in mm from explicit text or ISO 6xxx bearing numbers."""
    out: set[float] = set()
    for m in _BORE_DIA_RE.finditer(text):
        val = float(m.group(1) or m.group(2))
        if 2.0 <= val <= 80.0:
            out.add(round(val, 2))
    for m in _ISO_BEARING_RE.finditer(text):
        if m.group(3):
            out.add(float(m.group(3)[-1]))
        elif m.group(2):
            code = int(m.group(2))
            if code == 0:
                out.add(10.0)
            elif code == 1:
                out.add(12.0)
            elif code == 2:
                out.add(15.0)
            elif code == 3:
                out.add(17.0)
            elif 4 <= code <= 20:
                out.add(float(code * 5))
    return out


def _detect_psu_connector(text: str) -> str | None:
    """Identify output power connector family from part number and datasheet specification."""
    low = text.lower()
    if any(k in low for k in ("-c6p", "molex", "mini-fit", "minifit", "6-pin")):
        return "6-pin rectangular Molex Mini-Fit"
    if any(k in low for k in ("-r7b", "4-pin din", "power din", "kycon")):
        return "4-pin Power DIN"
    if any(k in low for k in ("xt60", "xt-60")):
        return "XT60"
    if any(k in low for k in ("-p1j", "-p1m", "2.1x5.5", "5.5x2.1", "5.5x2.5", "barrel")):
        return "DC barrel plug"
    if any(k in low for k in ("screw terminal", "terminal block", "open frame")):
        return "screw terminal"
    if any(k in low for k in ("usb-c", "usb type-c", "pd ")):
        return "USB-C"
    return None


def _extract_fluid_ports(text: str) -> set[str]:
    """Extract normalized fluid tubing/port diameter tokens (e.g. '1/4-in', '3/8-in', '8mm')."""
    ports: set[str] = set()
    for m in _FRAC_PORT_RE.finditer(text):
        ports.add(f"{m.group(1)}-in")
    for m in _MM_PORT_RE.finditer(text):
        ports.add(f"{m.group(1)}mm")
    return ports


def check_interface_mating(project: PhysicalProject) -> list[dict[str, Any]]:
    """Verify electrical voltage compatibility, fluid port matching, module part cross-refs, and fasteners."""
    issues: list[dict[str, Any]] = []
    if not project.bom:
        return issues

    # 1. Voltage interface matching (DC vs AC, and power-rail compatibility across loads)
    psu_voltages: set[float] = set()
    psu_is_ac_only = False
    regulated_rails: set[float] = set()
    has_logic_regulator = False

    for item in project.bom:
        text = f"{item.item} {item.specification}"
        low = text.lower()
        pts, rngs, _ = _extract_voltages(text)
        if any(k in low for k in ("power supply", "adapter", "psu", "power brick", "desktop supply", "battery pack")):
            for v in pts:
                if v not in (110.0, 115.0, 120.0, 220.0, 230.0, 240.0):
                    psu_voltages.add(v)
            if "vac" in low and "vdc" not in low and "dc" not in low:
                psu_is_ac_only = True
        if any(k in low for k in ("buck", "step-down", "step down", "regulator", "dc-dc", "converter", "driver board", "carrier board", "esp32", "controller", "mcu")):
            has_logic_regulator = True
            regulated_rails.update({3.3, 5.0})
            for v in pts:
                if v in (3.3, 5.0, 12.0, 24.0):
                    regulated_rails.add(v)
            for lo, hi in rngs:
                for std in (3.3, 5.0, 12.0, 24.0):
                    if lo <= std <= hi:
                        regulated_rails.add(std)

    if psu_voltages:
        available_dc = set(psu_voltages) | (regulated_rails if has_logic_regulator else set())
        for item in project.bom:
            text = f"{item.item} {item.specification}"
            url_text = item.order_url or ""
            low = text.lower()
            if any(k in low for k in ("power supply", "adapter", "psu", "power brick", "desktop supply", "controller", "esp32", "mcu", "driver board", "carrier board")):
                continue
            if not any(k in low for k in ("pump", "solenoid", "valve", "fan", "motor", "heater", "uv", "esc", "driver", "actuator")):
                continue
            pts, rngs, is_ac_spec = _extract_voltages(text)
            is_ac_url = bool(_AC_HINT_RE.search(url_text))
            if (is_ac_spec or is_ac_url) and not psu_is_ac_only:
                where = "specification" if is_ac_spec else "linked supplier product page URL"
                issues.append(
                    {
                        "check": "voltage_interface_match",
                        "severity": "ERROR",
                        "component": item.item,
                        "message": (
                            f"AC-rated load detected in {where} while the power supply delivers DC "
                            f"({', '.join(f'{v:g}V' for v in sorted(psu_voltages))}). "
                            "Replace with a matching DC-rated component."
                        ),
                    }
                )
                continue

            # Switching/driver breakouts (MOSFETs, relays) specify a MAXIMUM voltage rating (V_rated >= V_bus passes!)
            is_switch_driver = any(k in low for k in ("mosfet", "relay", "transistor", "driver breakout", "power controller", "switch module"))
            if is_switch_driver and pts:
                max_rated_v = max(pts)
                if max_rated_v < max(psu_voltages):
                    issues.append(
                        {
                            "check": "voltage_interface_match",
                            "severity": "ERROR",
                            "component": item.item,
                            "message": (
                                f"Switching driver maximum voltage rating ({max_rated_v:g}V) is below "
                                f"bus voltage ({max(psu_voltages):g}V); use a higher-voltage MOSFET or relay."
                            ),
                        }
                    )
                continue

            # Check if declared operating voltage fits any available DC rail or range
            if pts or rngs:
                compatible = False
                for lo, hi in rngs:
                    if any(lo <= avail <= hi for avail in available_dc):
                        compatible = True
                for v in pts:
                    if any(abs(v - avail) <= 1.0 for avail in available_dc):
                        compatible = True
                if not compatible:
                    declared = ", ".join(
                        [f"{v:g}V" for v in sorted(set(pts))]
                        + [f"{lo:g}-{hi:g}V" for lo, hi in rngs]
                    )
                    avail_str = ", ".join(f"{v:g}V" for v in sorted(available_dc))
                    issues.append(
                        {
                            "check": "voltage_interface_match",
                            "severity": "ERROR",
                            "component": item.item,
                            "message": (
                                f"Load voltage ({declared}) does not match declared DC power rails "
                                f"({avail_str}). Add a matching voltage regulator or align component ratings."
                            ),
                        }
                    )

    # 2. Fluid / plumbing port compatibility check
    all_text_low = " ".join(f"{b.subsystem} {b.item} {b.specification}" for b in project.bom).lower()
    has_adapter = any(
        any(k in f"{b.item} {b.specification}".lower() for k in ("reducer", "bushing", "fitting adapter", "port adapter", "thread adapter", "hose adapter", "barb adapter", "union reducer"))
        or (
            b.subsystem.lower() in ("fluidics", "hydraulics", "plumbing")
            and "adapter" in f"{b.item} {b.specification}".lower()
        )
        for b in project.bom
    )
    fluid_ports_by_item: list[tuple[str, set[str]]] = []
    for item in project.bom:
        sub = item.subsystem.lower()
        text = f"{item.item} {item.specification}"
        low = text.lower()
        is_fluid_part = sub in ("fluidics", "hydraulics", "plumbing") or any(
            k in low for k in ("tubing", "hose", "push-fit", "quick-connect", "diaphragm pump", "solenoid valve", "membrane", "calcite", "remineralizer")
        )
        if not is_fluid_part:
            continue
        ports = _extract_fluid_ports(text)
        if ports:
            fluid_ports_by_item.append((item.item, ports))

    if len(fluid_ports_by_item) >= 2 and not has_adapter:
        all_ports = {p for _, ps in fluid_ports_by_item for p in ps}
        if len(all_ports) > 1:
            summary = "; ".join(f"{name}: {', '.join(sorted(ps))}" for name, ps in fluid_ports_by_item)
            issues.append(
                {
                    "check": "fluid_port_interface_match",
                    "severity": "ERROR",
                    "component": "Fluid Interfaces",
                    "message": (
                        f"Mismatched fluid port/tubing sizes detected ({', '.join(sorted(all_ports))}) "
                        f"with no reducer/adapter in the parts list ({summary})."
                    ),
                }
            )

    # 3. Mechanical shaft-to-bearing bore mating & datasheet completeness
    motor_items: list[tuple[str, set[float], str]] = []
    bearing_items: list[tuple[str, set[float]]] = []
    has_shaft_adapter = any(
        any(
            k in f"{b.item} {b.specification}".lower()
            for k in (
                "coupling",
                "coupler",
                "spindle shaft",
                "shaft extension",
                "shaft sleeve",
                "adapter sleeve",
                "bushing",
                "pulley",
                "timing belt",
                "gearbox",
            )
        )
        for b in project.bom
    )
    for item in project.bom:
        text = f"{item.item} {item.specification} {item.part_number}"
        low = text.lower()
        if "bearing" in low:
            bores = _extract_bearing_bores_mm(text)
            if bores:
                bearing_items.append((item.item, bores))
        elif "motor" in low and "fan" not in low and "pump" not in low:
            shafts = _extract_shaft_diameters_mm(text)
            motor_items.append((item.item, shafts, text))

    if bearing_items and motor_items:
        all_bores = {b for _, bs in bearing_items for b in bs}
        all_shafts = {s for _, ss, _ in motor_items for s in ss}
        if all_shafts and not has_shaft_adapter:
            if not any(abs(s - b) <= 0.2 for s in all_shafts for b in all_bores):
                issues.append(
                    {
                        "check": "shaft_bearing_interface_match",
                        "severity": "ERROR",
                        "component": "Drivetrain Shaft & Bearings",
                        "message": (
                            f"Motor shaft diameter ({', '.join(f'{s:g} mm' for s in sorted(all_shafts))}) "
                            f"does not match bearing inner bore ({', '.join(f'{b:g} mm' for b in sorted(all_bores))}) "
                            "with no shaft coupling, spindle shaft, or sleeve in the parts list."
                        ),
                    }
                )
        elif not all_shafts and not has_shaft_adapter:
            issues.append(
                {
                    "check": "datasheet_interface_completeness",
                    "severity": "WARNING",
                    "component": motor_items[0][0],
                    "message": (
                        f"Motor specification omits datasheet shaft diameter/length while bearings "
                        f"({', '.join(f'{b:g} mm' for b in sorted(all_bores))} bore) are in the parts list. "
                        "Verify exact shaft dimensions from the manufacturer datasheet and confirm direct fit or coupling."
                    ),
                }
            )

    # 4. External power supply connector mating check (catches e.g. 6-pin Molex brick with no mating receptacle)
    def _is_psu_item(b_item: str) -> bool:
        bl = b_item.lower()
        return any(k in bl for k in ("power supply", "adapter", "psu", "power brick", "desktop supply"))

    non_psu_blob = " ".join(
        f"{b.item} {b.specification} {b.part_number}"
        for b in project.bom
        if not _is_psu_item(b.item)
    ).lower()
    module_steps_blob = " ".join(
        f"{st.title} {st.action} {st.zoom_detail}"
        for mod in project.assembly_modules
        for st in mod.steps
    ).lower()
    for item in project.bom:
        if not _is_psu_item(item.item):
            continue
        text = f"{item.item} {item.specification} {item.part_number}"
        conn = _detect_psu_connector(text)
        if conn is None:
            issues.append(
                {
                    "check": "datasheet_interface_completeness",
                    "severity": "WARNING",
                    "component": item.item,
                    "message": (
                        "Power supply specification omits output connector type (e.g., 5.5x2.1mm barrel, "
                        "6-pin Molex Mini-Fit, 4-pin DIN, or screw terminal); record the exact plug from the datasheet."
                    ),
                }
            )
        elif conn in ("6-pin rectangular Molex Mini-Fit", "4-pin Power DIN", "XT60"):
            match_keys = {
                "6-pin rectangular Molex Mini-Fit": ("molex", "mini-fit", "minifit", "6-pin", "c6p"),
                "4-pin Power DIN": ("4-pin din", "power din", "kycon", "r7b"),
                "XT60": ("xt60", "xt-60"),
            }[conn]
            has_mate = any(k in non_psu_blob for k in match_keys)
            wrong_barrel = "barrel" in module_steps_blob or "dc jack" in module_steps_blob
            if not has_mate:
                extra = " Assembly steps also refer to a generic barrel/DC jack." if wrong_barrel else ""
                issues.append(
                    {
                        "check": "power_connector_interface_match",
                        "severity": "ERROR",
                        "component": item.item,
                        "message": (
                            f"Power supply uses a {conn} output plug, but no matching mating receptacle "
                            f"is specified on the carrier board or parts list.{extra}"
                        ),
                    }
                )

    # 5. Assembly module part-code cross-reference & completeness
    if project.assembly_modules:
        known_codes: set[str] = set()
        ots_idx = 0
        cust_idx = 0
        for item in project.bom:
            raw_code = (item.part_code or "").strip().upper()
            if raw_code:
                known_codes.add(raw_code)
            else:
                if (item.acquisition_type or "off_the_shelf") == "custom_fabricated":
                    cust_idx += 1
                    known_codes.add(f"C{cust_idx:02d}")
                else:
                    ots_idx += 1
                    known_codes.add(f"P{ots_idx:02d}")

        known_modules = {m.module_id.strip().upper() for m in project.assembly_modules if m.module_id.strip()}
        referenced_codes: set[str] = set()

        for mod in project.assembly_modules:
            for im in mod.input_modules:
                im_key = im.strip().upper()
                if im_key and im_key not in known_modules:
                    issues.append(
                        {
                            "check": "module_part_reference_integrity",
                            "severity": "ERROR",
                            "component": f"Module {mod.module_id}",
                            "message": f"Module '{mod.module_id}' references unknown input module '{im}'.",
                        }
                    )

            tokens = list(mod.parts_used) + [tok for st in mod.steps for tok in st.parts_used]
            for tok in tokens:
                m = _PART_CODE_RE.match(tok.strip())
                if not m:
                    continue
                code = m.group(1).upper()
                referenced_codes.add(code)
                if code not in known_codes:
                    issues.append(
                        {
                            "check": "module_part_reference_integrity",
                            "severity": "ERROR",
                            "component": f"Module {mod.module_id}",
                            "message": (
                                f"Assembly module '{mod.module_id}' references part code '{code}' "
                                "which does not exist in the parts list."
                            ),
                        }
                    )

        unreferenced = sorted(known_codes - referenced_codes)
        if unreferenced:
            issues.append(
                {
                    "check": "module_part_reference_integrity",
                    "severity": "WARNING",
                    "component": "Assembly Modules",
                    "message": (
                        f"Parts list item(s) not referenced in any assembly module: {', '.join(unreferenced)}."
                    ),
                }
            )

        # 4. Fastener completeness check
        step_blob = " ".join(
            f"{st.title} {st.action} {st.zoom_detail}"
            for mod in project.assembly_modules
            for st in mod.steps
        )
        fasteners_in_steps = sorted({m.group(1).lower() for m in _FASTENER_CALLOUT_RE.finditer(step_blob)})
        has_fasteners_in_bom = any(
            k in all_text_low
            for k in (
                "fastener",
                "screw",
                "bolt",
                "nut",
                "standoff",
                "grommet",
                "hardware kit",
                "mounting kit",
                "mounting feet",
                "silicone feet",
                "rubber feet",
                "m3 ",
                "m4 ",
                "m5 ",
            )
        )
        if fasteners_in_steps and not has_fasteners_in_bom:
            issues.append(
                {
                    "check": "fastener_completeness",
                    "severity": "WARNING",
                    "component": "Hardware & Fasteners",
                    "message": (
                        f"Assembly instructions call for fasteners ({', '.join(fasteners_in_steps[:5])}) "
                        "but no screws, standoffs, grommets, or fastener kit appear in the parts list."
                    ),
                }
            )

    return issues


_MOLD_WALL_MIN_MM = 1.2
_MOLD_WALL_MAX_MM = 4.5


def check_injection_molding_dfm(project: PhysicalProject) -> list[dict[str, Any]]:
    """Audit enclosure molding wall thickness, draft angle, and tooling amortization for mass production."""
    if normalize_build_goal(project.build_goal) != BuildGoal.MASS_PRODUCTION.value:
        return []

    issues: list[dict[str, Any]] = []
    wall_mm = project.enclosure.wall_mm

    if wall_mm < _MOLD_WALL_MIN_MM:
        issues.append(
            {
                "check": "injection_molding_wall_thickness",
                "severity": "WARNING",
                "component": "Enclosure",
                "message": (
                    f"Molded enclosure wall thickness ({wall_mm:.2f} mm) is below the typical "
                    f"{_MOLD_WALL_MIN_MM:.1f} mm minimum for ABS/PC/PP; thin walls risk short shots "
                    "and require higher injection pressure. Increase wall thickness or add ribs."
                ),
            }
        )
    elif wall_mm > _MOLD_WALL_MAX_MM:
        issues.append(
            {
                "check": "injection_molding_wall_thickness",
                "severity": "WARNING",
                "component": "Enclosure",
                "message": (
                    f"Molded enclosure wall thickness ({wall_mm:.2f} mm) exceeds the typical "
                    f"{_MOLD_WALL_MAX_MM:.1f} mm maximum for ABS/PC/PP; thick walls risk sink marks "
                    "and long cycle times. Core out the wall or add ribs for stiffness."
                ),
            }
        )

    notes = (project.enclosure.notes or "").lower()
    if not any(k in notes for k in ("draft", "demold", "de-mold", "release angle")):
        issues.append(
            {
                "check": "injection_molding_draft_angle",
                "severity": "WARNING",
                "component": "Enclosure",
                "message": (
                    "Mass-production enclosure omits a draft-angle note; specify a minimum "
                    "1-2 degree draft on vertical molded walls for clean part release."
                ),
            }
        )
    if not any(k in notes for k in ("tooling", "amortiz", "amortis", "mold cost", "mould cost", "tool cost")):
        issues.append(
            {
                "check": "injection_molding_tooling_amortization",
                "severity": "WARNING",
                "component": "Enclosure",
                "message": (
                    "Mass-production enclosure omits a tooling-amortization note; record the mold "
                    "cost and expected unit volume so tooling cost per part is tracked."
                ),
            }
        )

    return issues


# --- Li-ion / LiFePO4 battery pack sanity check --------------------------------
# Pack-level ceilings: realistic lithium packs stay below 250 Wh/kg and 600 Wh/L.
# Claims above those values (stated explicitly or computed from Wh, mass, and
# volume in the BOM specification) are not physically achievable at pack level.
BATTERY_PACK_MAX_WH_PER_KG = 250.0
BATTERY_PACK_MAX_WH_PER_L = 600.0
_BATTERY_DENSITY_WARNING_FRACTION = 0.9

_BATTERY_WH_PER_KG_RE = re.compile(r"(\d+(?:\.\d+)?)\s*Wh\s*/\s*kg\b", re.IGNORECASE)
_BATTERY_WH_PER_L_RE = re.compile(r"(\d+(?:\.\d+)?)\s*Wh\s*/\s*(?:L|liters?|litres?)\b", re.IGNORECASE)
_BATTERY_KWH_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*kWh\b", re.IGNORECASE)
_BATTERY_WH_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*Wh\b", re.IGNORECASE)
_BATTERY_MAH_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*mAh\b", re.IGNORECASE)
_BATTERY_AH_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*Ah\b", re.IGNORECASE)
_BATTERY_KG_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*kg\b", re.IGNORECASE)
_BATTERY_G_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:g|grams?)\b", re.IGNORECASE)
_BATTERY_ML_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*ml\b", re.IGNORECASE)
_BATTERY_CM3_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:cm3|cm³|cc)\b", re.IGNORECASE)
_BATTERY_SERIES_RE = re.compile(r"\b(\d{1,2})\s*S(?:\d{1,2}P)?\b", re.IGNORECASE)
_BATTERY_C_RATE_RES = (
    re.compile(r"continuous(?:\s+discharge|\s+current)?[^.;,]{0,25}?(\d+(?:\.\d+)?)\s*C\b", re.IGNORECASE),
    re.compile(r"\b(\d+(?:\.\d+)?)\s*C\s*(?:continuous|discharge|drain|max(?:imum)?|rated|rating)\b", re.IGNORECASE),
    re.compile(r"(?:discharge|drain)(?:\s+rate)?[^.;,]{0,25}?(\d+(?:\.\d+)?)\s*C\b", re.IGNORECASE),
    re.compile(r"(?:rated|rating|capable\s+of)\s*(?:at\s*)?(\d+(?:\.\d+)?)\s*C\b", re.IGNORECASE),
)
_BATTERY_DISCHARGE_A_RES = (
    re.compile(r"continuous\s+(?:discharge\s+)?(?:current\s*)?[:=]?\s*(\d+(?:\.\d+)?)\s*A\b", re.IGNORECASE),
    re.compile(r"(?:max(?:imum)?|peak)\s+(?:discharge\s+)?(?:current\s*)?[:=]?\s*(\d+(?:\.\d+)?)\s*A\b", re.IGNORECASE),
    re.compile(r"\b(\d+(?:\.\d+)?)\s*A\s*(?:continuous\s+)?discharge\b", re.IGNORECASE),
    re.compile(r"discharge\s+(?:current|rate)\s*[:=]?\s*(\d+(?:\.\d+)?)\s*A\b", re.IGNORECASE),
)
_BATTERY_LITHIUM_HINTS = (
    "li-ion", "li ion", "lithium-ion", "lithium ion", "lifepo4", "li-fe-po4",
    "lithium iron phosphate", "lithium phosphate", "iron phosphate",
    "lipo", "li-po", "lithium polymer", "lithium-polymer",
)
_BATTERY_CELL_HINTS = ("18650", "21700", "26650", "32700", "14500", "18350", "18500", "10440")
_BATTERY_NON_LITHIUM_HINTS = (
    "lead-acid", "lead acid", "sealed acid", "agm battery", "nicd", "ni-cd",
    "ni-mh", "nimh", "nickel-metal", "nickel metal", "nickel-cadmium", "alkaline",
    "zinc-carbon", "zinc carbon",
)
_BATTERY_MANAGEMENT_HINTS = (
    "battery management", "bms board", "bms module", "bms pcb",
    "protection board", "pcm board",
)
# Accessories / primary cells that mention a battery but are not a rechargeable
# lithium pack: chargers, holders, cables, coin/button cells, and alkaline cells.
# Core hints apply anywhere in the BOM line; the accessory phrases below are
# checked against the item name only, so a pack whose spec merely mentions
# e.g. a connector is not misclassified.
_BATTERY_NON_PACK_HINTS = (
    "charger", "charging", "recharger", "holder", "cable", "coin cell", "coin-cell", "coin battery",
    "coin lithium", "lithium coin", "button cell", "button-cell", "button battery", "alkaline",
    "cr2032", "cr2016", "cr2025", "cr2450", "cr2012", "cr1620", "cr1632", "cr1220", "cr1216",
    "cr123", "br2032", "lr44", "lr1130", "sr44", "sr626", "er14505", "er34615",
    "non-rechargeable", "non rechargeable", "primary lithium", "lithium primary",
    "primary cell", "primary battery", "lithium thionyl", "thionyl chloride",
)
_BATTERY_NON_PACK_ITEM_HINTS = (
    "battery case", "battery tray", "battery cover", "battery lid", "battery adapter",
    "battery connector", "battery terminal", "battery strap", "battery sleeve",
    "battery compartment", "battery socket", "battery clip", "battery cap", "battery dock",
    "battery cradle", "charging dock", "charging cradle", "battery mount", "battery bracket",
    "battery sled", "battery carrier", "battery spacer", "battery insulator",
    "battery lead", "battery wire", "battery box", "battery storage", "battery bag",
    "battery tester", "battery analyzer", "battery analyser",
    "battery meter", "battery checker", "battery discharger", "battery jig",
    "battery fixture", "battery balancer", "battery equalizer", "battery equaliser",
    "battery welder", "battery welding", "battery spot", "spot welder", "battery contact", "battery spring",
    "battery door", "battery shrink", "battery wrap", "battery tube",
    "battery retainer", "battery stand", "battery rack", "battery organizer",
    "battery organiser", "battery bin", "battery housing", "battery enclosure",
    "battery eliminator", "dummy battery", "battery shield", "battery band",
    # "battery pouch" is deliberately absent: a "battery pouch cell" is a
    # real cell, while a storage pouch is caught by the trailing-noun rule.
    "spacer for", "carrying case", "dummy", "battery disconnect", "battery isolator",
)
_BATTERY_PRIMARY_CODE_RE = re.compile(r"\b(?:cr|br)\d{3,4}[a-z]?\b|\ber\d{4,5}\b|\b(?:lr|sr)\d{1,4}\b")
# Accessory head nouns: an item whose final word is one of these and which
# mentions a battery/cell earlier is an accessory, not the pack itself
# ("Li-ion Battery Pack Strap", "Battery Warning Label").
_BATTERY_ACCESSORY_TRAILING_NOUNS = frozenset({
    "strap", "label", "sticker", "datasheet", "manual", "sleeve", "wrap",
    "shrink", "tube", "band", "clip", "clips", "ring", "holder", "case",
    "tray", "box", "stand", "rack", "dock", "cradle", "adapter", "connector",
    "terminal", "terminals", "contact", "contacts", "socket", "spacer",
    "insulator", "retainer", "bracket", "mount", "carrier", "sled", "pouch",
    "bag", "bin", "lid", "cover", "door", "housing", "enclosure",
    "compartment", "jig", "fixture", "tester", "analyzer", "analyser",
    "meter", "checker", "discharger", "balancer", "equalizer", "equaliser",
    "welder", "eliminator", "shield", "frame", "plate", "switch", "isolator",
    "shunt", "clamp", "clamps", "sensor", "monitor", "gauge", "relay", "fuse",
    "wire", "wires", "fan", "lamp", "lantern", "heater", "pump",
})
_BATTERY_PROTECTION_TOKENS = (
    "bms", "battery management", "protection circuit", "protection board",
    "protection pcb", "pcm board", "protected cell", "overcharge protection",
    "over-charge protection", "overdischarge protection", "over-discharge protection",
    "thermal cutoff", "thermal cut-off", "temperature cutoff",
    "overtemperature protection", "over-temperature protection",
    "ntc thermistor", "thermal fuse",
)


def _battery_chemistry(text_low: str, item_low: str | None = None) -> str | None:
    """Classify a BOM line as a lifepo4 pack, a li_ion pack, or not a lithium battery."""
    item_scope = item_low if item_low is not None else text_low
    if any(h in item_scope for h in _BATTERY_NON_PACK_HINTS):
        return None
    # Core hints found only in the specification describe this item when the
    # item name does not itself identify a pack/cell: a pack whose spec merely
    # mentions an external charger, a cable, or a replaced alkaline pack is
    # still a lithium pack, while a generic item defined in its spec as a
    # charger/holder/coin/alkaline item is not.
    _accessory_core = ("charger", "charging", "recharger", "holder", "cable")
    item_has_lithium_hint = any(
        h in item_scope for h in (*_BATTERY_LITHIUM_HINTS, *_BATTERY_CELL_HINTS)
    )
    item_has_pack_or_cell_head = "pack" in item_scope or "cell" in item_scope
    for hint in _BATTERY_NON_PACK_HINTS:
        if hint not in text_low:
            continue
        if hint in _accessory_core:
            if not item_has_pack_or_cell_head:
                return None
        elif not item_has_lithium_hint:
            return None
    # Primary-cell sizes (AA/AAA/C/D/9V/A23) with no lithium hint anywhere are
    # not rechargeable lithium packs, however the cell is named.
    if re.search(r"\b(?:aa|aaa|a23|9v|c|d)\s*(?:cell|battery)\b", item_scope) and not any(
        h in text_low for h in (*_BATTERY_LITHIUM_HINTS, *_BATTERY_CELL_HINTS)
    ):
        return None
    if any(h in item_scope for h in _BATTERY_NON_PACK_ITEM_HINTS):
        return None
    if _BATTERY_PRIMARY_CODE_RE.search(item_scope):
        return None
    item_words = re.findall(r"[a-z]+", item_scope)
    item_tokens = re.findall(r"[a-z0-9]+", item_scope)
    if (
        len(item_words) >= 2
        and item_words[-1] in _BATTERY_ACCESSORY_TRAILING_NOUNS
        and any("batter" in w or "cell" in w or w in _BATTERY_CELL_HINTS for w in item_tokens[:-1])
    ):
        return None
    # Accessory-first names ("Strap for Li-ion Battery Pack", "Heat Shrink for
    # Battery Pack"): the head noun before "for" is the accessory itself.
    if " for " in item_scope:
        head_for, rest_for = item_scope.split(" for ", 1)
        head_words = re.findall(r"[a-z]+", head_for)
        rest_tokens = re.findall(r"[a-z0-9]+", rest_for)
        if (
            head_words
            and any(w in _BATTERY_ACCESSORY_TRAILING_NOUNS for w in head_words)
            and any(
                "batter" in w or "cell" in w or w in _BATTERY_CELL_HINTS for w in rest_tokens
            )
        ):
            return None
    has_lithium = any(h in text_low for h in _BATTERY_LITHIUM_HINTS) or any(
        h in text_low for h in _BATTERY_CELL_HINTS
    )
    if not has_lithium and any(h in text_low for h in _BATTERY_NON_LITHIUM_HINTS):
        return None
    if any(h in text_low for h in ("lifepo4", "li-fe-po4", "lithium iron phosphate", "iron phosphate", "lithium phosphate")):
        return "lifepo4"
    if has_lithium:
        return "li_ion"
    if "battery" in text_low:
        return "li_ion"
    return None


_BATTERY_NEGATION_BEFORE_RE = re.compile(
    r"\b(?:no|not|without|missing|lack|lacks|lacking|absent|absence|none|omitted|omit|omits|exclude|excludes|excluded|excluding|never|non|unfitted|uninstalled|removed|deleted|isn't|isnt|doesn't|doesnt|don't|dont)\b(?:[\s\-]+\w+){0,8}[\s\-]*$",
    re.IGNORECASE,
)
# Negation after a protection token, allowing intervening descriptor nouns
# ("BMS board not fitted", "battery management system: none") and auxiliaries
# ("BMS has not been fitted", "BMS will not be fitted"). Positive words such
# as "fitted" are deliberately absent from the intervening-word list, so
# "BMS fitted, no fan" is not negated (the anchored match cannot skip "fitted").
_BATTERY_NEGATION_AFTER_RE = re.compile(
    r"[\s\-(\[\"')\]]*"
    r"(?:(?::|=)[\s\-]*)?"
    r"(?:(?:board|module|system|pcb|circuit|unit|pack|protection|management|thermal|bms|"
    r"cutoff|cut-off|required|needed|optional|but|is|was|are|were|has|have|had|will|would|"
    r"can|could|shall|does|do|did|planned|be|been|being|for|to|the|a|an|this|that|monitoring)\b[\s\-:,()\[\]]*){0,5}"
    r"(?:(?:not|never|isn't|isnt|aren't|arent|hasn't|hasnt|haven't|havent|won't|wont|doesn't|doesnt)\b"
    r"(?:\s+(?:yet|currently|presently|still|even)\b)?(?:\s+(?:be|been)\b)?"
    r"(?:\s+(?:yet|currently|presently|still)\b)?\s*"
    r"(?:fitted|installed|included|present|provided|attached|mounted|supplied|equipped|"
    r"required|available|there|on(?:\s+board)?|onboard)\b"
    r"|(?:not|never)\b(?=[\s\-]*[,.;]|[\s\-]*$)"
    r"|(?:to\s+be\s+(?:fitted|installed|provided|supplied)\b(?:\s+later\b)?"
    r"|pending(?:\s+(?:installation|fitting)\b)?)"
    r"|(?:none|missing|absent|omitted|excluded|free|less|lacking|lacks|without|unfitted|uninstalled|unavailable|removed|deleted)\b)",
    re.IGNORECASE,
)


def _battery_protection_token_negated(blob: str, start: int, end: int) -> bool:
    """Return True when a protection-token match is negated in its clause (e.g. 'no BMS fitted')."""
    clause_start = max(blob.rfind(d, 0, start) for d in ".;,\n") + 1
    # After-text may cross a comma ("BMS required, not fitted"); the anchored
    # regex above cannot skip a positive verb such as "fitted", so crossing
    # the comma is safe. Stop at sentence/clause terminators only.
    ends = [i for i in (blob.find(d, end) for d in ".;\n") if i != -1]
    clause_end = min(ends) if ends else len(blob)
    before = blob[max(clause_start, start - 80) : start]
    after = blob[end : min(clause_end, end + 60)]
    if _BATTERY_NEGATION_BEFORE_RE.search(before):
        # "no-load BMS" describes operating mode, not absence of a BMS.
        if not re.search(r"\bno[-\s]load[\s\-]*$", before, re.IGNORECASE):
            return True
    # Object-aware forms the anchored pattern cannot express without
    # condemning distractors ("BMS fitted, does not include a charger"):
    # the object of include/provide/no must be the protection itself.
    if re.search(
        r"\b(?:does|do|did|is|was|are|were)?\s*not\s+(?:include|includes|provide|provides|offer|offers)\b"
        r"[^.;,]{0,30}\b(?:protection|bms|battery management|circuitry|cut[- ]off|monitoring)\b",
        after,
        re.IGNORECASE,
    ):
        return True
    if re.search(
        r"\b(?:has|have|had|provides?|offers?|includes?)\s+no\s+(?:\w+\s+){0,2}?"
        r"(?:protection|bms|circuit|cut[- ]off|monitoring)\b",
        after,
        re.IGNORECASE,
    ):
        return True
    return bool(_BATTERY_NEGATION_AFTER_RE.match(after))


def _battery_protection_present(project: PhysicalProject) -> bool:
    """Return True when a BMS, protection circuit, or thermal cutoff is documented anywhere
    in the BOM, interface contracts, FMEA items, firmware states, or validation tests."""
    bom_blob = " ".join(
        f"{b.subsystem} {b.item} {b.specification} {b.part_number} {b.notes}" for b in project.bom
    ).lower()
    contract_blob = " ".join(
        f"{c.interface_id} {c.domain} {c.source_part} {c.target_part} "
        f"{c.source_spec} {c.target_spec} {c.notes}"
        for c in project.interface_contracts
    ).lower()
    fmea_blob = " ".join(
        f"{f.failure_mode} {f.effect} {f.cause} {f.hardware_safeguard} {f.verification_test}"
        for f in project.fmea_items
    ).lower()
    firmware_blob = " ".join(project.firmware_state_machine).lower()
    test_blob = " ".join(
        f"{t.name} {t.target_unknown} {t.test_method} {t.pass_criteria}" for t in project.validation_tests
    ).lower()
    blob = "\n".join([bom_blob, contract_blob, fmea_blob, firmware_blob, test_blob])
    blob = (
        blob.replace("\u2019", "'").replace("\u2018", "'")
        .replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-")
    )
    for token in _BATTERY_PROTECTION_TOKENS:
        for match in re.finditer(rf"(?<!\w){re.escape(token)}(?!\w)", blob):
            if not _battery_protection_token_negated(blob, match.start(), match.end()):
                return True
    return False


def _battery_energy_wh(text: str) -> float | None:
    """Extract pack energy in Wh, ignoring Wh/kg and Wh/L density claims."""
    kwh_m = _BATTERY_KWH_RE.search(text)
    if kwh_m:
        return round(float(kwh_m.group(1)) * 1000.0, 2)
    cleaned = _BATTERY_WH_PER_KG_RE.sub(" ", text)
    cleaned = _BATTERY_WH_PER_L_RE.sub(" ", cleaned)
    wh_m = _BATTERY_WH_RE.search(cleaned)
    return round(float(wh_m.group(1)), 2) if wh_m else None


def _battery_capacity_ah(text: str, energy_wh: float | None, voltage_v: float | None) -> float | None:
    """Extract cell/pack capacity in Ah from mAh/Ah text, falling back to Wh / V."""
    mah_m = _BATTERY_MAH_RE.search(text)
    if mah_m:
        return round(float(mah_m.group(1)) / 1000.0, 3)
    ah_m = _BATTERY_AH_RE.search(_BATTERY_MAH_RE.sub(" ", text))
    if ah_m:
        return round(float(ah_m.group(1)), 3)
    if energy_wh and voltage_v:
        return round(energy_wh / voltage_v, 3)
    return None


def _battery_mass_kg(text: str) -> float | None:
    """Extract pack mass in kg (largest stated value is the pack-level mass)."""
    kg_vals = [float(m.group(1)) for m in _BATTERY_KG_RE.finditer(text)]
    if kg_vals:
        return round(max(kg_vals), 3)
    g_vals = [float(m.group(1)) / 1000.0 for m in _BATTERY_G_RE.finditer(text) if float(m.group(1)) >= 5.0]
    return round(max(g_vals), 3) if g_vals else None


def _battery_volume_l(text: str) -> float | None:
    """Extract pack volume in liters from stated dimensions or an explicit volume."""
    dim_m = _DIM_3D_RE.search(text)
    if dim_m:
        vol_mm3 = float(dim_m.group(1)) * float(dim_m.group(2)) * float(dim_m.group(3))
        return round(vol_mm3 / 1_000_000.0, 4)
    cleaned = _BATTERY_WH_PER_L_RE.sub(" ", text)
    liter_m = _LITER_RE.search(cleaned)
    if liter_m:
        return round(float(liter_m.group(1)), 4)
    ml_m = _BATTERY_ML_RE.search(text)
    if ml_m:
        return round(float(ml_m.group(1)) / 1000.0, 4)
    cm3_m = _BATTERY_CM3_RE.search(text)
    if cm3_m:
        return round(float(cm3_m.group(1)) / 1000.0, 4)
    return None


_BATTERY_TEMP_CUES = (
    "temperature", "temp", "ambient", "storage", "celsius", "centigrade", "degrees", "fahrenheit",
)
_BATTERY_TEMP_AFTER_RE = re.compile(
    r"\s*(?:deg(?:rees?)?\b|celsius\b|centigrade\b|"
    r"(?:(?:continuous|discharge|drain|current|max(?:imum)?|at)\s+){0,2}"
    r"(?:temperature|temp|ambient|storage)\b)",
    re.IGNORECASE,
)


def _battery_c_candidate_is_temperature(text: str, m: re.Match[str]) -> bool:
    """Return True when a C-rate candidate number is a temperature in degrees C.

    The check is tied to *this* number: cues belonging to a neighbouring
    quantity (the 25C in '2C at 25C ambient', the 60C in '(60C max temp) 2C')
    must not condemn a genuine rating, and a temperature must not slip
    through merely because it is <= 30 ('tested at 25C continuous discharge').
    """
    num_start, _num_end = m.start(1), m.end(1)
    # Degree symbol / unit word directly after the 'C' ("60°C", "25C ambient").
    if text[m.end() : m.end() + 1] == "°":
        return True
    after = text[m.end() : m.end() + 40]
    cut = min(
        [i for i in (after.find(d) for d in ".;,\n()[]") if i != -1]
        + [i for i, ch in enumerate(after) if ch.isdigit()]
        + [len(after)]
    )
    if _BATTERY_TEMP_AFTER_RE.match(after[:cut]):
        return True
    # A negative value is a temperature-range bound, not a discharge rate.
    if num_start > 0 and text[num_start - 1] == "-":
        return True
    # Upper bound of a temperature range ("-20C to 60C").
    if re.search(
        r"\d+(?:\.\d+)?\s*(?:°\s*)?c\s*(?:to|through|-|--|–|—)\s*$",
        text[max(0, num_start - 40) : num_start],
        re.IGNORECASE,
    ):
        return True
    # Temperature cue inside the matched phrase itself ("discharge temperature 25C").
    # "temperature compensated" modifies the rating, not this number.
    match_before = re.sub(
        r"\b(?:temperature|temp)[-\s]+compensated\b",
        "",
        text[m.start() : num_start].lower(),
    )
    if any(cue in match_before for cue in _BATTERY_TEMP_CUES):
        return True
    # Temperature cue immediately before this number in its local clause
    # (bounded by punctuation/parentheses and by any preceding number).
    seg_start = max(text.rfind(d, 0, num_start) for d in ".;,\n()[]") + 1
    before_seg = text[seg_start:num_start].lower()
    digit_positions = [i for i, ch in enumerate(before_seg) if ch.isdigit()]
    if digit_positions:
        before_seg = before_seg[digit_positions[-1] + 1 :]
        # Words after a colon following that earlier number belong to this
        # candidate ("... at 25C ambient: 2C"), not to the earlier quantity.
        if ":" in before_seg:
            before_seg = before_seg.split(":")[-1]
    before_seg = re.sub(r"\b(?:temperature|temp)[-\s]+compensated\b", "", before_seg)
    if "°" in before_seg:
        return True
    words = re.findall(r"[a-z]+", before_seg)
    if any(w in _BATTERY_TEMP_CUES or w.startswith("temp") for w in words[-3:]):
        return True
    # Ambient/test-condition phrasing tied to this number, e.g.
    # "continuous discharge at 25C" or "continuous discharge max 25C": a
    # >=20C value in that slot reads as the test temperature, not a rating
    # (genuine low ratings such as "rated at 5C" are unaffected).
    try:
        candidate_value = float(m.group(1))
    except (TypeError, ValueError):
        candidate_value = 0.0
    if candidate_value >= 20.0 and re.search(
        r"\b(?:discharge|drain|continuous)\b[^.;,]{0,20}\b(?:at|max(?:imum)?)\s*$", before_seg
    ):
        return True
    if re.search(r"\b(?:tested|test|measured|characteri[sz]ed)\s+at\s*$", before_seg):
        return True
    return False


def _battery_declared_c_rate(text: str) -> float | None:
    """Extract a stated continuous discharge C-rate, preferring 'continuous' phrasing.

    Temperature mentions such as 'continuous discharge max 60C' are not C-rates:
    implausibly large values and values sitting in a temperature context are skipped,
    without letting a neighbouring temperature value mask a genuine rating.
    """
    for pattern in _BATTERY_C_RATE_RES:
        for m in pattern.finditer(text):
            value = float(m.group(1))
            if value > 30.0:
                continue
            if _battery_c_candidate_is_temperature(text, m):
                continue
            return round(value, 2)
    # Fallback for a genuine rating separated from its keyword by a rejected
    # temperature mention ("continuous discharge (25C ambient) 2C"): accept a
    # bare '<n>C' candidate in discharge context that is not itself a temp.
    for m in re.finditer(r"\b(\d+(?:\.\d+)?)\s*C\b", text):
        value = float(m.group(1))
        if value > 30.0:
            continue
        if _battery_c_candidate_is_temperature(text, m):
            continue
        window_before = text[max(0, m.start() - 48) : m.start()].lower()
        window_after = text[m.end() : m.end() + 24].lower()
        if re.search(r"\b(?:discharge|drain|continuous|rated|rating)\b", window_before) or re.match(
            r"\s*(?:continuous|discharge|drain|rated|rating)\b", window_after
        ):
            return round(value, 2)
    return None


def _battery_discharge_current_a(text: str) -> float | None:
    """Extract a stated continuous/maximum discharge current in amps."""
    for pattern in _BATTERY_DISCHARGE_A_RES:
        m = pattern.search(text)
        if m:
            return round(float(m.group(1)), 2)
    return None


def _battery_contract_currents(project: PhysicalProject, item: Any) -> tuple[float, float]:
    """Return (operating A, rating A) from interface contracts tied to this battery item."""
    item_low = item.item.lower()
    code = (item.part_code or "").strip().lower()
    required_a = 0.0
    rating_a = 0.0
    for contract in project.interface_contracts:
        unit_low = contract.unit.strip().lower()
        if unit_low in ("a", "amp", "amps", "ampere", "amperes"):
            unit_factor = 1.0
        elif unit_low in (
            "ma", "milliamp", "milliamps", "milliampere", "milliamperes",
            "milli-amp", "milli-amps", "milli-ampere", "milli-amperes",
        ):
            unit_factor = 0.001
        else:
            continue
        blob = (
            f"{contract.source_part} {contract.target_part} "
            f"{contract.source_spec} {contract.target_spec} {contract.notes}"
        ).lower()
        matched = (
            (bool(code) and code in blob)
            or item_low in blob
            or any(h in blob for h in ("batter", "bms", "lipo", "li-ion", "lifepo4", "pack", *_BATTERY_CELL_HINTS))
        )
        if not matched:
            continue
        required_a = max(required_a, float(contract.operating_value or 0.0) * unit_factor)
        rating_a = max(rating_a, float(contract.max_rating or 0.0) * unit_factor)
    return required_a, rating_a


_BATTERY_QTY_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
}


def _battery_name_qty(item_low: str) -> int:
    """Cell count stated in the item name itself ('4x 18650 ...', 'pack of 4', 'four cells')."""
    # Attached form without a following space ("4x18650 ...").
    m = re.search(
        r"\b(\d{1,2})\s*(?:x|×)\s*(?:18650|21700|26650|32700|14500|18350|18500|10440)\b",
        item_low,
    )
    if m and int(m.group(1)) <= 32:
        return int(m.group(1))
    m = re.match(r"\s*(\d+)\s*(?:x|×)\b", item_low)
    if m:
        return int(m.group(1))
    m = re.search(r"\bpack\s+of\s+(\d+)\b", item_low)
    if m:
        return int(m.group(1))
    m = re.match(r"\s*(\d+)\s+(?:18650|21700|26650|32700|14500|18350|18500|10440)\b", item_low)
    if m:
        return int(m.group(1))
    m = re.match(r"\s*(one|two|three|four|five|six|seven|eight)\b", item_low)
    if m and any(h in item_low for h in (*_BATTERY_CELL_HINTS, "cell", "li-ion", "lithium")):
        return _BATTERY_QTY_WORDS[m.group(1)]
    m = re.search(r"\b(?:qty|quantity)\s*[:=]?\s*(\d+)\b", item_low)
    if m:
        return int(m.group(1))
    m = re.search(r"\bpack\s+of\s+(one|two|three|four|five|six|seven|eight)\b", item_low)
    if m:
        return _BATTERY_QTY_WORDS[m.group(1)]
    m = re.match(r"\s*(\d+)\s*-\s*(?:pack|cell)\b", item_low)
    if m:
        return int(m.group(1))
    # Suffix forms anywhere in the name ("18650 Cells - 4 pack", "4-pack cells").
    m = re.search(r"-\s*(\d{1,2})\s+(?:pack|cells?)\b", item_low)
    if m and any(h in item_low for h in (*_BATTERY_CELL_HINTS, "cell", "batter")):
        return int(m.group(1))
    m = re.search(r"\b(\d{1,2})\s*-\s*(?:pack|cells?)\b", item_low)
    if m and any(h in item_low for h in (*_BATTERY_CELL_HINTS, "cell", "batter")):
        return int(m.group(1))
    m = re.search(r"\b(\d+)\s*cells?\s*(?:x|×)\s*(\d+)\b", item_low)
    if m and int(m.group(1)) <= 32 and int(m.group(2)) <= 32:
        return int(m.group(2))
    m = re.search(r"\bx\s*(\d+)\b", item_low)
    if m and int(m.group(1)) <= 32 and any(h in item_low for h in (*_BATTERY_CELL_HINTS, "cell")):
        return int(m.group(1))
    # Topology / bare-count / parallel-count forms on a cells row
    # ("18650 Cells 1S4P", "18650 Cells 4P", "18650 Cells (4)",
    # "18650 Cells, 4 in parallel").
    if "cell" in item_low:
        m = re.search(r"\b(\d{1,2})s(\d{1,2})p\b", item_low)
        if m:
            return int(m.group(1)) * int(m.group(2))
        m = re.search(r"(?:^|[\s(\[])(\d{1,2})p\b", item_low)
        if m:
            return int(m.group(1))
        m = re.search(r"\(\s*(\d{1,2})\s*\)\s*$", item_low)
        if m:
            return int(m.group(1))
        m = re.search(r"\b(\d{1,2})\s+in\s+parallel\b", item_low)
        if m:
            return int(m.group(1))
    return 1


def _battery_spec_qty(text_low: str) -> int:
    """Cell count stated in the specification itself (e.g. '2600mAh each, 4 cells').

    Only explicit quantity phrasing counts, and a bare '<n> cells' phrase is
    only trusted when the spec also marks the capacity as per-cell
    ('each' / 'per cell'), so incidental mentions do not scale a pack total.
    """
    m = re.search(r"\b(?:qty|quantity)\s*[:=]?\s*(\d{1,2})\b", text_low)
    if m:
        return int(m.group(1))
    # Labelled counts and explicit parallel counts
    # ("cells: 4 in parallel", "4x parallel cells", "4 in parallel",
    # "four 18650 cells in parallel").
    m = re.search(r"\b(?:cells?|batteries)\s*(?:quantity|qty|count)?\s*[:=]\s*(\d{1,2})\b", text_low)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(\d{1,2})\s*(?:x|×)\s*(?:parallel\s+)?cells?\b", text_low)
    if m:
        return int(m.group(1))
    if "cell" in text_low:
        m = re.search(r"\b(\d{1,2})\s+in\s+parallel\b", text_low)
        if m:
            return int(m.group(1))
    if re.search(r"\beach\b|per[- ]cell|/cell\b|parallel", text_low):
        m = re.search(
            r"\b(one|two|three|four|five|six|seven|eight)\b(?:\s+[a-z0-9]+){0,3}?\s+cells?\b",
            text_low,
        )
        if m:
            return _BATTERY_QTY_WORDS[m.group(1)]
        m = re.search(
            r"\b(one|two|three|four|five|six|seven|eight)\b[^\.;,]{0,20}?\bin\s+parallel\b",
            text_low,
        )
        if m:
            return _BATTERY_QTY_WORDS[m.group(1)]
    if re.search(r"\beach\b|per[- ]cell|/cell\b", text_low):
        m = re.search(r"\b(\d{1,2})s(\d{1,2})p\b", text_low)
        if m:
            return int(m.group(1)) * int(m.group(2))
        m = re.search(r"\b(\d{1,2})\s+cells?\b", text_low)
        if m:
            return int(m.group(1))
        m = re.search(r"\b(one|two|three|four|five|six|seven|eight)\s+cells?\b", text_low)
        if m:
            return _BATTERY_QTY_WORDS[m.group(1)]
    return 1


def _battery_pack_scaling(
    text: str,
    item: Any,
    chemistry: str,
    voltage_v: float | None,
    spec_capacity_ah: float | None,
    stated_energy_wh: float | None,
) -> tuple[int, float, float]:
    """Return (effective cell qty, capacity factor, energy factor) for a BOM row.

    A row for individual cells with ``proto_qty > 1`` describes per-cell
    numbers: parallel cells multiply Ah (and Wh), series cells keep the
    per-cell Ah at the pack voltage while Wh is the string total. Rows whose
    spec already states pack totals ('10400mAh pack', 'pack capacity ...')
    are not scaled. A stated discharge current in amps is a per-cell (spec
    basis) value, so callers divide it by the *unscaled* capacity.
    """
    text_low = text.lower()
    item_low = item.item.lower()
    qty = max(int(item.proto_qty or 1), _battery_name_qty(item_low), _battery_spec_qty(text_low))
    nominal_v = 3.2 if chemistry == "lifepo4" else 3.7
    item_is_cells_early = "cell" in item_low
    topology_present = bool(
        spec_capacity_ah
        and re.search(r"\b(\d{1,2})s(\d{1,2})p\b", text_low)
        and (
            item_is_cells_early
            or re.search(r"\beach\b|per[- ]cell|/cell\b", text_low)
        )
    )
    if (qty <= 1 or not spec_capacity_ah) and not topology_present:
        return qty, 1.0, 1.0
    pack_total_cue = bool(
        re.search(
            r"(?:pack|total|combined)\s+(?:capacity|energy)\b"
            r"|\b(?:capacity|energy)\b[^.;,]{0,20}\b(?:pack|total)\b"
            r"|\d+(?:\.\d+)?\s*(?:mah|ah|wh)\s*(?:pack|total)\b",
            text_low,
        )
    )
    # A stated capacity far beyond any single cell of the named cylindrical
    # format must already be an aggregate ("18650 Pack" at 10400mAh from four
    # cells), even when no "pack total" wording is present. Generous limits
    # (generous multiples of the largest real cell of each format) keep
    # genuine single cells — including large LiFePO4 formats — unscaled.
    _size_cell_ah_limits = {
        "10440": 0.5, "14500": 1.2, "18350": 2.2, "18500": 2.2,
        "18650": 3.6, "21700": 5.0, "26650": 6.0, "32700": 7.0,
    }
    mentioned_limits = [
        limit for token, limit in _size_cell_ah_limits.items() if token in text_low
    ]
    if mentioned_limits and spec_capacity_ah > max(mentioned_limits) * 1.6:
        pack_total_cue = True
    if pack_total_cue:
        return qty, 1.0, 1.0
    # Series topology is only inferred from explicit wording; an S-config or
    # a series voltage alone may equally describe qty identical pack units in
    # parallel, whose capacities do add at the stated voltage.
    series_explicit = bool(
        re.search(r"\bin\s+series\b|series\s+(?:string|connected|connection)\b", text_low)
    )
    item_is_cells = "cell" in item_low
    item_is_pack_component = "pack" in item_low and not item_is_cells
    # Explicit SxP topology on a cells row (or with a per-cell capacity cue)
    # fixes both factors directly: P parallel strings multiply Ah, all
    # S*P cells multiply Wh relative to one cell.
    topo_m = re.search(r"\b(\d{1,2})s(\d{1,2})p\b", text_low)
    if topo_m and (
        item_is_cells or re.search(r"\beach\b|per[- ]cell|/cell\b", text_low)
    ):
        s_count, p_count = int(topo_m.group(1)), int(topo_m.group(2))
        total_cells = s_count * p_count
        if stated_energy_wh:
            per_cell_expected = nominal_v * spec_capacity_ah
            string_expected = (voltage_v or s_count * nominal_v) * spec_capacity_ah
            pack_expected = string_expected * p_count
            candidates = [
                (per_cell_expected, float(total_cells)),
                (string_expected, float(p_count)),
                (pack_expected, 1.0),
            ]
            best_expected, energy_factor = min(
                candidates,
                key=lambda factor_pair: abs(stated_energy_wh - factor_pair[0])
                / max(factor_pair[0], 1e-9),
            )
            if abs(stated_energy_wh - best_expected) / max(best_expected, 1e-9) >= 0.15:
                energy_factor = 1.0
        else:
            energy_factor = float(p_count)
        return total_cells, float(p_count), energy_factor
    # Series string inferred from the numbers: a cells row at a pack voltage
    # that is an integer multiple of the cell nominal voltage, with a cell
    # count matching that multiple (or an nS config), is a series string
    # even without the word "series" (e.g. "18650 Cells (4S pack)" at 14.8V).
    # The row need not use the word "cell": "18650 Batteries" at 14.8V with
    # qty 4 is the same series string (pack-named rows are excluded below).
    item_is_cell_like = (
        item_is_cells
        or "batter" in item_low
        or any(h in item_low for h in _BATTERY_CELL_HINTS)
    ) and not item_is_pack_component
    series_inferred = False
    if item_is_cell_like and voltage_v and (
        _BATTERY_MAH_RE.search(text_low) or _BATTERY_AH_RE.search(text_low)
    ):
        ratio = voltage_v / nominal_v
        n_series = round(ratio)
        series_m = re.search(r"\b(\d{1,2})\s*s\b", text_low)
        count_matches = n_series == qty or (series_m and int(series_m.group(1)) == qty)
        if n_series >= 2 and count_matches and abs(ratio - n_series) / n_series < 0.12:
            if stated_energy_wh:
                per_cell_expected = nominal_v * spec_capacity_ah
                pack_expected = voltage_v * spec_capacity_ah
                series_inferred = min(
                    abs(stated_energy_wh - per_cell_expected) / max(per_cell_expected, 1e-9),
                    abs(stated_energy_wh - pack_expected) / max(pack_expected, 1e-9),
                ) < 0.15
            else:
                series_inferred = True
    is_series = (series_explicit or series_inferred) and not item_is_pack_component
    if is_series:
        energy_factor = 1.0
        if stated_energy_wh and voltage_v:
            per_cell_expected = nominal_v * spec_capacity_ah
            pack_expected = voltage_v * spec_capacity_ah
            if (
                abs(stated_energy_wh - per_cell_expected) / max(per_cell_expected, 1e-9) < 0.1
                and abs(stated_energy_wh - pack_expected) / max(pack_expected, 1e-9) > 0.1
            ):
                energy_factor = float(qty)
        return qty, 1.0, energy_factor
    energy_factor = float(qty)
    if stated_energy_wh and voltage_v:
        per_unit_expected = voltage_v * spec_capacity_ah
        pack_expected = per_unit_expected * qty
        if (
            abs(stated_energy_wh - pack_expected) / max(pack_expected, 1e-9) < 0.1
            and abs(stated_energy_wh - per_unit_expected) / max(per_unit_expected, 1e-9) > 0.1
        ):
            energy_factor = 1.0
    return qty, float(qty), energy_factor


def _evaluate_battery_packs(project: PhysicalProject) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Check each detected Li-ion/LiFePO4 BOM line for pack energy density, C-rate, and protection."""
    issues: list[dict[str, Any]] = []
    packs: list[dict[str, Any]] = []

    pack_items: list[tuple[Any, str]] = []
    for item in project.bom:
        text_low = f"{item.subsystem} {item.item} {item.specification} {item.notes}".lower()
        chemistry = _battery_chemistry(text_low, item.item.lower())
        if chemistry is None:
            continue
        has_capacity_hint = bool(
            _BATTERY_MAH_RE.search(text_low)
            or _BATTERY_AH_RE.search(text_low)
            or _BATTERY_WH_RE.search(text_low)
            or any(h in text_low for h in _BATTERY_CELL_HINTS)
        )
        # A standalone BMS/protection board is protection evidence, not a cell pack.
        if any(h in text_low for h in _BATTERY_MANAGEMENT_HINTS) and not has_capacity_hint:
            continue
        pack_items.append((item, chemistry))

    if not pack_items:
        return issues, packs

    pack_ids = {id(item) for item, _ in pack_items}
    active_load_watts = 0.0
    for item in project.bom:
        if id(item) in pack_ids:
            continue
        low = f"{item.item} {item.specification}".lower()
        if any(k in low for k in ("power supply", "adapter", "psu", "power brick", "desktop supply", "charger")):
            continue
        if any(k in low for k in ("pump", "solenoid", "valve", "fan", "heater", "motor", "uv", "actuator", "esc", "driver")):
            watts = [float(m.group(1) or m.group(2)) for m in _WATT_RE.finditer(f"{item.item} {item.specification}")]
            if watts:
                active_load_watts += max(watts) * max(item.proto_qty, 1)
    if active_load_watts > 0:
        active_load_watts += 5.0

    protection_present = _battery_protection_present(project)
    warn_wh_per_kg = BATTERY_PACK_MAX_WH_PER_KG * _BATTERY_DENSITY_WARNING_FRACTION
    warn_wh_per_l = BATTERY_PACK_MAX_WH_PER_L * _BATTERY_DENSITY_WARNING_FRACTION

    for item, chemistry in pack_items:
        text = f"{item.item} {item.specification} {item.notes}"
        points, ranges, _is_ac = _extract_voltages(text)
        voltage_v: float | None = round(points[0], 2) if points else None
        if voltage_v is None and ranges:
            voltage_v = round((ranges[0][0] + ranges[0][1]) / 2.0, 2)
        if voltage_v is None:
            series_m = _BATTERY_SERIES_RE.search(text)
            if series_m:
                voltage_v = round(int(series_m.group(1)) * (3.2 if chemistry == "lifepo4" else 3.7), 2)

        stated_energy_wh = _battery_energy_wh(text)
        energy_wh = stated_energy_wh
        if energy_wh is None and voltage_v:
            mah_m = _BATTERY_MAH_RE.search(text)
            ah_m = _BATTERY_AH_RE.search(_BATTERY_MAH_RE.sub(" ", text))
            if mah_m:
                energy_wh = round(voltage_v * float(mah_m.group(1)) / 1000.0, 2)
            elif ah_m:
                energy_wh = round(voltage_v * float(ah_m.group(1)), 2)
        spec_capacity_ah = _battery_capacity_ah(text, energy_wh, voltage_v)
        # A row listing several cells (e.g. four 18650s) forms a pack: scale the
        # per-cell(spec-basis) capacity/energy to pack totals for the required
        # C-rate, keeping a stated discharge current in amps on the spec basis
        # below (per-cell amps / per-cell Ah is topology-invariant).
        cell_qty, capacity_factor, energy_factor = _battery_pack_scaling(
            text, item, chemistry, voltage_v, spec_capacity_ah, stated_energy_wh
        )
        capacity_ah = (
            round(spec_capacity_ah * capacity_factor, 3) if spec_capacity_ah else None
        )
        if energy_wh and energy_factor != 1.0:
            energy_wh = round(energy_wh * energy_factor, 2)
        mass_kg = _battery_mass_kg(text)
        volume_l = _battery_volume_l(text)
        per_cell_cue = bool(re.search(r"per[- ]cell|each cell|/cell\b", text.lower()))
        extensive_factor = float(cell_qty) if per_cell_cue else energy_factor
        if mass_kg and extensive_factor != 1.0:
            mass_kg = round(mass_kg * extensive_factor, 3)
        if volume_l and extensive_factor != 1.0:
            volume_l = round(volume_l * extensive_factor, 4)

        explicit_wh_per_kg = [float(m.group(1)) for m in _BATTERY_WH_PER_KG_RE.finditer(text)]
        explicit_wh_per_l = [float(m.group(1)) for m in _BATTERY_WH_PER_L_RE.finditer(text)]
        computed_wh_per_kg = round(energy_wh / mass_kg, 1) if energy_wh and mass_kg else None
        computed_wh_per_l = round(energy_wh / volume_l, 1) if energy_wh and volume_l else None
        wh_per_kg_candidates = explicit_wh_per_kg + ([computed_wh_per_kg] if computed_wh_per_kg else [])
        wh_per_l_candidates = explicit_wh_per_l + ([computed_wh_per_l] if computed_wh_per_l else [])
        wh_per_kg = round(max(wh_per_kg_candidates), 1) if wh_per_kg_candidates else None
        wh_per_l = round(max(wh_per_l_candidates), 1) if wh_per_l_candidates else None

        # 1. Pack-level energy density ceiling (explicit claim or computed from Wh/mass/volume)
        exceeded: list[str] = []
        near_ceiling: list[str] = []
        if wh_per_kg is not None:
            if wh_per_kg > BATTERY_PACK_MAX_WH_PER_KG:
                exceeded.append(f"{wh_per_kg:.0f} Wh/kg")
            elif wh_per_kg > warn_wh_per_kg:
                near_ceiling.append(f"{wh_per_kg:.0f} Wh/kg")
        if wh_per_l is not None:
            if wh_per_l > BATTERY_PACK_MAX_WH_PER_L:
                exceeded.append(f"{wh_per_l:.0f} Wh/L")
            elif wh_per_l > warn_wh_per_l:
                near_ceiling.append(f"{wh_per_l:.0f} Wh/L")
        if exceeded:
            issues.append(
                {
                    "check": "battery_energy_density_exceeded",
                    "severity": "ERROR",
                    "component": item.item,
                    "message": (
                        f"Battery pack energy density ({', '.join(exceeded)}) exceeds realistic pack-level "
                        f"ceilings ({BATTERY_PACK_MAX_WH_PER_KG:.0f} Wh/kg, {BATTERY_PACK_MAX_WH_PER_L:.0f} Wh/L) "
                        "for Li-ion/LiFePO4 packs; correct the stated Wh, mass, or volume."
                    ),
                }
            )
        elif near_ceiling:
            issues.append(
                {
                    "check": "battery_energy_density_exceeded",
                    "severity": "WARNING",
                    "component": item.item,
                    "message": (
                        f"Battery pack energy density ({', '.join(near_ceiling)}) is approaching realistic "
                        f"pack-level ceilings ({BATTERY_PACK_MAX_WH_PER_KG:.0f} Wh/kg, {BATTERY_PACK_MAX_WH_PER_L:.0f} Wh/L); "
                        "verify the claim against a cell datasheet including housing and BMS mass/volume."
                    ),
                }
            )

        # 2. Continuous discharge C-rate: load demand and contract demand vs. the stated cell rating
        if chemistry == "lifepo4":
            default_hard_c, default_soft_c, declared_ceiling_c = 3.0, 2.0, 5.0
        else:
            default_hard_c, default_soft_c, declared_ceiling_c = 5.0, 3.0, 10.0

        declared_c = _battery_declared_c_rate(text)
        discharge_a = _battery_discharge_current_a(text)
        # Amps stated in the spec are on the spec (per-cell) basis, so divide by
        # the unscaled capacity; contract amps are pack-level, so the pack
        # capacity (capacity_ah) is used for that conversion below.
        if declared_c is None and discharge_a and spec_capacity_ah:
            declared_c = round(discharge_a / spec_capacity_ah, 2)

        contract_operating_a, contract_rating_a = _battery_contract_currents(project, item)
        if declared_c is None and contract_rating_a and capacity_ah:
            declared_c = round(contract_rating_a / capacity_ah, 2)

        required_c: float | None = None
        load_c: float | None = None
        if active_load_watts > 0 and voltage_v and capacity_ah:
            load_c = round((active_load_watts / voltage_v) / capacity_ah, 2)
            required_c = load_c
        contract_c: float | None = None
        if contract_operating_a and capacity_ah:
            contract_c = round(contract_operating_a / capacity_ah, 2)
            required_c = max(required_c, contract_c) if required_c is not None else contract_c

        if contract_c is not None and (load_c is None or contract_c > load_c):
            load_source = f"from interface contract current ({contract_operating_a:g} A)"
        elif active_load_watts > 0:
            watts_text = f"{active_load_watts:.0f}" if active_load_watts >= 0.5 else f"{active_load_watts:g}"
            load_source = f"from {watts_text} W load"
        elif contract_operating_a:
            load_source = f"from interface contract current ({contract_operating_a:g} A)"
        else:
            load_source = "from load current"

        c_rate_flagged = False
        if required_c is not None:
            if declared_c is not None:
                if required_c > declared_c:
                    issues.append(
                        {
                            "check": "battery_c_rate_exceeded",
                            "severity": "ERROR",
                            "component": item.item,
                            "message": (
                                f"Required continuous discharge ({required_c:.2f}C {load_source}) "
                                f"exceeds the stated cell rating "
                                f"({declared_c:g}C continuous); use higher-rate cells, more parallel "
                                "cells, or reduce peak load."
                            ),
                        }
                    )
                    c_rate_flagged = True
                elif required_c > declared_c * 0.8:
                    issues.append(
                        {
                            "check": "battery_c_rate_exceeded",
                            "severity": "WARNING",
                            "component": item.item,
                            "message": (
                                f"Required continuous discharge ({required_c:.2f}C {load_source}) is above 80% of the "
                                f"stated cell rating ({declared_c:g}C continuous); leave headroom for "
                                "aging, low temperature, and load transients."
                            ),
                        }
                    )
                    c_rate_flagged = True
            elif required_c > default_hard_c:
                issues.append(
                    {
                        "check": "battery_c_rate_exceeded",
                        "severity": "ERROR",
                        "component": item.item,
                        "message": (
                            f"Required continuous discharge ({required_c:.2f}C {load_source}) "
                            f"exceeds the conservative safe continuous rating ({default_hard_c:g}C) for this "
                            "chemistry with no higher cell rating stated; specify rated cells and verify the datasheet."
                        ),
                    }
                )
                c_rate_flagged = True
            elif required_c > default_soft_c:
                issues.append(
                    {
                        "check": "battery_c_rate_exceeded",
                        "severity": "WARNING",
                        "component": item.item,
                        "message": (
                            f"Required continuous discharge ({required_c:.2f}C {load_source}) "
                            f"exceeds the conservative continuous guidance ({default_soft_c:g}C) for this chemistry "
                            "and no cell rating is stated; confirm the cell datasheet supports continuous discharge at this rate."
                        ),
                    }
                )
                c_rate_flagged = True
        if not c_rate_flagged and declared_c is not None and declared_c > declared_ceiling_c:
            issues.append(
                {
                    "check": "battery_c_rate_exceeded",
                    "severity": "WARNING",
                    "component": item.item,
                    "message": (
                        f"Stated continuous discharge rating ({declared_c:g}C) exceeds typical continuous guidance "
                        f"({declared_ceiling_c:g}C) for this chemistry; verify it is a continuous rating, not a peak/burst rating."
                    ),
                }
            )

        # 3. BMS / thermal cutoff protection must be documented (BOM, contracts, or FMEA)
        if not protection_present:
            issues.append(
                {
                    "check": "battery_protection_missing",
                    "severity": "ERROR",
                    "component": item.item,
                    "message": (
                        "Lithium battery pack has no documented BMS, protection circuit, or thermal cutoff "
                        "in the parts list, interface contracts, or FMEA safeguards; add a BMS/protection "
                        "board with overcharge, over-discharge, and thermal cutoff protection."
                    ),
                }
            )

        packs.append(
            {
                "component": item.item,
                "chemistry": chemistry,
                "voltage_v": voltage_v,
                "capacity_ah": capacity_ah,
                "energy_wh": energy_wh,
                "mass_kg": mass_kg,
                "volume_l": volume_l,
                "wh_per_kg": wh_per_kg,
                "wh_per_l": wh_per_l,
                "declared_continuous_c": declared_c,
                "required_continuous_c": required_c,
                "protection_present": protection_present,
            }
        )

    return issues, packs


def check_battery_pack(project: PhysicalProject) -> list[dict[str, Any]]:
    """Standalone Li-ion/LiFePO4 pack check: energy-density ceilings, continuous C-rate, and BMS protection."""
    issues, _packs = _evaluate_battery_packs(project)
    return issues


def run_physical_sanity_checks(project: PhysicalProject) -> dict[str, Any]:
    """Run all automated physical reality, interface-mating, and universal engineering-law checks."""
    universal = run_universal_engineering_checks(project)
    battery_issues, battery_packs = _evaluate_battery_packs(project)
    issues = (
        check_geometry_fit(project)
        + check_airflow_and_power(project)
        + battery_issues
        + check_interface_mating(project)
        + check_injection_molding_dfm(project)
        + universal["issues"]
    )
    errors = [i for i in issues if i["severity"] == "ERROR"]
    warnings = [i for i in issues if i["severity"] == "WARNING"]

    parts_1k = round(sum(b.mass_prod_1k_usd for b in project.bom), 2)
    landed = estimate_landed_factory_cost(parts_1k) if parts_1k > 0 else None
    off_the_shelf = [b for b in project.bom if (b.acquisition_type or "off_the_shelf") != "custom_fabricated"]
    custom_fab = [b for b in project.bom if (b.acquisition_type or "off_the_shelf") == "custom_fabricated"]
    verified_pns = sum(1 for b in off_the_shelf if b.part_number.strip())
    direct_urls = sum(1 for b in off_the_shelf if is_direct_product_url(b.order_url))
    search_or_missing_urls = [b.item for b in off_the_shelf if not is_direct_product_url(b.order_url)]
    ots_total = len(off_the_shelf)

    return {
        "passed": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "issues": issues,
        "universal_engineering": {
            k: v for k, v in universal.items() if k != "issues"
        },
        "battery_pack": battery_packs,
        "landed_cost_1k": landed,
        "sourcing_readiness": {
            "total_parts": len(project.bom),
            "off_the_shelf_parts": ots_total,
            "custom_fabricated_parts": len(custom_fab),
            "verified_part_numbers": verified_pns,
            "direct_order_links": direct_urls,
            "unverified_url_items": search_or_missing_urls,
            "ready_pct": round((direct_urls / ots_total) * 100.0, 1) if ots_total else 100.0,
        },
    }
