"""Hardware-as-Code generators: 7-stage Markdown Dossier, BOM CSV, and starter CadQuery/build123d CAD."""

from __future__ import annotations

import csv
import io
import keyword
import re
from pathlib import Path

from .analysis import run_full_analysis
from .engineering import evaluate_interface_contracts
from .models import PhysicalProject
from .pipeline import evaluate_stage_gates
from .retrospective import load_learned_wiring_hints, run_retrospective


def render_dossier_markdown(project: PhysicalProject) -> str:
    """Compile a structured PhysicalProject into a complete 7-stage Markdown engineering dossier."""
    gates = evaluate_stage_gates(project)
    analysis = run_full_analysis(project)
    ii = analysis["idiot_index"]
    bom_econ = analysis["bom_economics"]

    lines: list[str] = [
        f"# {project.target_product_name} — 7-Stage Physical Reverse Engineering & Synthesis Dossier",
        "",
        f"> **Category:** {project.category}  ",
        f"> **Anchor Product:** {project.anchor_product or 'Category-Wide'}  ",
        f"> **Pipeline Readiness:** {gates['stages_completed']}/{gates['stages_total']} stages complete | "
        f"Verified Claims: {gates['evidence']['verified_claims']} | "
        f"Inferred: {gates['evidence']['inferred_claims']} | "
        f"Logged Physical Unknowns: {gates['evidence']['explicit_physical_unknowns']}",
        "",
    ]

    if gates["warnings"]:
        lines.append("> **Gate Warnings:**")
        for w in gates["warnings"]:
            lines.append(f"> - {w}")
        lines.append("")

    # Stage 1: OSINT Deconstruction
    lines.extend(["---", "", "## Stage 1: OSINT Deconstruction (Benchmark Products)", ""])
    if project.products:
        lines.append("| Product | Brand | Retail (USD) | Annual Consumables | OEM / Factory Clues | Certifications |")
        lines.append("| :--- | :--- | ---: | ---: | :--- | :--- |")
        for p in project.products:
            tag = " *(Anchor)*" if p.is_anchor else ""
            oems = ", ".join(p.oem_manufacturers) if p.oem_manufacturers else "—"
            certs = ", ".join(p.certifications) if p.certifications else "—"
            lines.append(
                f"| **{p.name}**{tag} | {p.brand} | \\${p.retail_price_usd:.0f} | "
                f"\\${p.annual_consumable_usd:.0f}/yr | {oems} | {certs} |"
            )
        lines.append("")

        for p in project.products:
            if p.specs or p.unknowns:
                lines.append(f"### {p.name} Evidence Breakdown")
                for s in p.specs:
                    src = f" *(src: {s.source})*" if s.source else ""
                    lines.append(f"- **[{s.confidence}]** **{s.attribute}:** {s.value}{src}")
                if p.unknowns:
                    lines.append("- **Explicit Physical Unknowns (OSINT Gap):**")
                    for u in p.unknowns:
                        lines.append(f"  - `[UNKNOWN]` {u}")
                lines.append("")

    if project.failure_modes:
        lines.extend(["### Mined Field Failure Modes", ""])
        lines.append("| Failure Mode | Severity | Affected Products | Root Cause | Clean-Room Fix |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for f in project.failure_modes:
            lines.append(
                f"| **{f.title}** | `{f.severity}` | {', '.join(f.affected_products)} | "
                f"{f.root_cause} | {f.clean_room_fix} |"
            )
        lines.append("")

    # Stage 2: Subsystem Matrix & Patent FTO
    lines.extend(["---", "", "## Stage 2: Subsystem Matrix & Patent FTO Fence Map", ""])
    if project.subsystems:
        lines.append("| Subsystem | Incumbent Winner | Synthesized Clean-Room Approach |")
        lines.append("| :--- | :--- | :--- |")
        for sub in project.subsystems:
            lines.append(
                f"| **{sub.subsystem}** | {sub.winner_product} | {sub.synthesized_approach} |"
            )
        lines.append("")

    if project.patents:
        lines.extend(["### Patent Freedom-to-Operate (FTO) Fence Map", ""])
        lines.append("| Patent | Assignee | Risk | Litigated? | Eliminated Claim Element(s) | Clean-Room Design-Around |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for pt in project.patents:
            lit = "YES" if pt.actively_litigated else "No"
            elim = "; ".join(pt.eliminated_elements) if pt.eliminated_elements else "*(none yet)*"
            lines.append(
                f"| `{pt.patent_number}` | {pt.assignee} | `{pt.fto_risk}` | {lit} | {elim} | {pt.design_around} |"
            )
        lines.append("")

    # Stage 3: First-Principles & Idiot Index
    lines.extend(["---", "", "## Stage 3: First-Principles & Idiot-Index Audit", ""])
    if project.physics_limits:
        lines.append("### Fundamental Physics & Chemistry Limits")
        for lim in project.physics_limits:
            lines.append(f"- {lim}")
        lines.append("")

    if project.raw_materials:
        lines.append("### Raw-Atom Floor & Idiot Index")
        lines.append(
            f"- **Hardware Raw Material Floor:** \\${ii['hardware_raw_material_floor_usd']:.2f} "
            f"vs. Market Retail \\${ii['hardware_market_retail_usd']:.2f} → "
            f"**Idiot Index = {ii['hardware_idiot_index']}x**"
        )
        lines.append(f"- **Assessment:** {ii['hardware_interpretation']}")
        if ii["consumable_idiot_index"] is not None:
            lines.append(
                f"- **Consumable Idiot Index:** \\${ii['consumable_annual_retail_usd']:.2f}/yr ÷ "
                f"\\${ii['consumable_raw_material_floor_usd']:.2f} raw = "
                f"**{ii['consumable_idiot_index']}x** — {ii['consumable_note']}"
            )
        lines.append("")

    if project.first_principles_proposals:
        lines.append("### Assumption-Breaking First-Principles Proposals")
        for fp in project.first_principles_proposals:
            lines.append(f"- **`{fp.id}` — {fp.title}:**")
            lines.append(f"  - *Incumbent Assumption:* {fp.incumbent_assumption}")
            lines.append(f"  - *First-Principles Truth:* {fp.fundamental_physics}")
            lines.append(f"  - *Proposed Breakthrough:* {fp.proposed_solution}")
        lines.append("")

    # Stage 4: Chesterton's Fence / Red-Team Audit
    lines.extend(["---", "", "## Stage 4: Chesterton's Fence / Red-Team Audit (Why Didn't Funded Incumbents Build This?)", ""])
    if project.red_team_audits:
        lines.append("| ID | Proposal | Why Incumbents Didn't Build It | Bucket | Verdict | Mitigation / Action |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for rt in project.red_team_audits:
            lines.append(
                f"| `{rt.proposal_id}` | **{rt.proposal_title}** | {rt.why_incumbents_did_not_build_it} | "
                f"`{rt.bucket}` | **`{rt.verdict}`** | {rt.mitigation_or_action} |"
            )
        lines.append("")

    # Stage 5: Clean-Room Synthesis
    lines.extend(["---", "", "## Stage 5: Clean-Room Architecture & Trade-off Resolution", ""])
    if project.tradeoffs:
        for t in project.tradeoffs:
            lines.append(f"- **Conflict:** {t.conflict}")
            lines.append(f"  - **Resolution:** {t.resolution} — *{t.rationale}*")
        lines.append("")

    if project.hydraulic_or_mechanical_mermaid:
        lines.extend([
            "### Mechanical / Hydraulic Architecture",
            "",
            "```mermaid",
            project.hydraulic_or_mechanical_mermaid.strip(),
            "```",
            "",
        ])

    if project.electrical_mermaid:
        lines.extend([
            "### Electrical & Control Architecture",
            "",
            "```mermaid",
            project.electrical_mermaid.strip(),
            "```",
            "",
        ])

    if project.firmware_state_machine:
        lines.append("### Control / Firmware State Machine")
        for idx, step in enumerate(project.firmware_state_machine, start=1):
            lines.append(f"{idx}. {step}")
        lines.append("")

    # Stage 6: Hardware-as-Code BOM
    lines.extend(["---", "", "## Stage 6: Should-Cost BOM & Hardware Economics", ""])
    lines.append(
        f"- **1-Unit Bench Prototype BOM:** \\${bom_econ['prototype_1_unit_usd']:.2f}"
    )
    lines.append(
        f"- **1,000-Unit Mass Production BOM:** \\${bom_econ['mass_prod_1k_unit_usd']:.2f} "
        f"(Gross Margin @ \\${project.target_retail_usd:.0f}: {bom_econ['gross_margin_1k_pct']}%)"
    )
    lines.append(
        f"- **10,000-Unit Volume BOM:** \\${bom_econ['mass_prod_10k_unit_usd']:.2f} "
        f"(Gross Margin @ \\${project.target_retail_usd:.0f}: {bom_econ['gross_margin_10k_pct']}%)"
    )
    lines.append(f"- **Channel Verdict:** {bom_econ['channel_verdict']}")
    lines.append("")

    if project.bom:
        lines.append("| Subsystem | Item | Spec | Proto (USD) | 1k Mass (USD) | Sourcing |")
        lines.append("| :--- | :--- | :--- | ---: | ---: | :--- |")
        for b in project.bom:
            lines.append(
                f"| {b.subsystem} | **{b.item}** | {b.specification} | "
                f"\\${b.proto_total_usd:.2f} | \\${b.mass_prod_1k_usd:.2f} | {b.sourcing_channel} |"
            )
        lines.append("")

    # Stage 7: Physical Validation Plan
    lines.extend(["---", "", "## Stage 7: Physical Validation Plan (Closing the Final ~20% Gap)", ""])
    if project.validation_tests:
        lines.append("| Test | Target Unknown | Method | Pass Criteria | Est. Cost |")
        lines.append("| :--- | :--- | :--- | :--- | ---: |")
        for vt in project.validation_tests:
            lines.append(
                f"| **{vt.name}** | {vt.target_unknown} | {vt.test_method} | "
                f"{vt.pass_criteria} | \\${vt.estimated_cost_usd:.0f} |"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_bom_csv(project: PhysicalProject) -> str:
    """Serialize project BOM to clean CSV with computed total row."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Subsystem",
            "Item",
            "Specification",
            "Proto_Qty",
            "Proto_Unit_USD",
            "Proto_Total_USD",
            "MassProd_1k_USD",
            "MassProd_10k_USD",
            "Sourcing_Channel",
            "Notes",
            "Part_Number",
            "Order_URL",
        ]
    )
    proto_sum = 0.0
    m1k_sum = 0.0
    m10k_sum = 0.0
    for b in project.bom:
        p_tot = b.proto_total_usd
        m10k = b.mass_prod_10k_usd if b.mass_prod_10k_usd > 0 else round(b.mass_prod_1k_usd * 0.78, 2)
        proto_sum += p_tot
        m1k_sum += b.mass_prod_1k_usd
        m10k_sum += m10k
        writer.writerow(
            [
                b.subsystem,
                b.item,
                b.specification,
                b.proto_qty,
                f"{b.proto_unit_usd:.2f}",
                f"{p_tot:.2f}",
                f"{b.mass_prod_1k_usd:.2f}",
                f"{m10k:.2f}",
                b.sourcing_channel,
                b.notes,
                b.part_number,
                b.order_url,
            ]
        )
    writer.writerow(
        [
            "TOTAL",
            "ESTIMATED HARDWARE BOM TOTAL",
            f"Target Retail: ${project.target_retail_usd:.2f}",
            "-",
            f"{proto_sum:.2f}",
            f"{proto_sum:.2f}",
            f"{m1k_sum:.2f}",
            f"{m10k_sum:.2f}",
            "Excludes NRE / Tooling / Certifications",
            "",
            "",
            "",
        ]
    )
    return buf.getvalue()


def _detect_cad_features(project: PhysicalProject) -> dict[str, object]:
    """Infer concrete enclosure geometry features from category and parts list."""
    blob = f"{project.category} " + " ".join(
        f"{b.subsystem} {b.item} {b.specification}" for b in project.bom
    )
    low = blob.lower()
    fan_count = 0
    fan_dia = 0.0
    for b in project.bom:
        text = f"{b.item} {b.specification}"
        if "fan" in text.lower():
            m = re.search(r"(\d+)\s*[xX×]\s*(\d{2,3})\s*mm\b", text)
            if m:
                fan_count = int(m.group(1))
                fan_dia = float(m.group(2))
                break
    has_side_filters = fan_count >= 2 and any(
        b.proto_qty >= 2 and any(k in f"{b.item} {b.specification}".lower() for k in ("filter", "panel"))
        for b in project.bom
    )
    is_rotary_dry = any(k in low for k in ("burr", "grinder", "spindle", "lathe", "mill"))
    is_water = (
        fan_count == 0
        and not is_rotary_dry
        and any(k in low for k in ("osmosis", "water", "carafe", "pump", "espresso", "fluid", "reservoir"))
    )
    if project.geometry_primitives:
        return {
            "archetype": "primitive_assembly",
            "fan_count": fan_count,
            "fan_dia": fan_dia,
            "has_side_filters": has_side_filters,
        }
    if fan_count >= 2:
        archetype = "air_fan_enclosure"
    elif is_rotary_dry:
        archetype = "rotary_grinder_enclosure"
    elif is_water:
        archetype = "water_dispenser_enclosure"
    else:
        archetype = "generic_shell"
    return {
        "archetype": archetype,
        "fan_count": fan_count,
        "fan_dia": fan_dia,
        "has_side_filters": has_side_filters,
    }


def render_cad_starter_script(project: PhysicalProject) -> str:
    """Generate a feature-driven parametric CadQuery script matching project geometry and parts."""
    enc = project.enclosure
    safe_name = project.project_name.replace("-", "_")
    feat = _detect_cad_features(project)
    archetype = str(feat["archetype"])
    fan_count = int(feat["fan_count"])  # type: ignore[arg-type]
    fan_dia = float(feat["fan_dia"])  # type: ignore[arg-type]
    has_side_filters = bool(feat["has_side_filters"])

    if archetype == "primitive_assembly":
        prim_lines = ["    # Archetype: primitive_assembly (universal product-agnostic 3D solid primitives)"]
        prim_lines.append("    parts = []")
        for idx, p in enumerate(project.geometry_primitives):
            if (p.shape or "box").lower() == "cylinder":
                plane = {"y": "XZ", "z": "XY", "x": "YZ"}.get((p.axis or "y").lower(), "XZ")
                prim_lines.append(
                    f"    p_{idx} = cq.Workplane({plane!r}).circle({max(1.0, p.sx_mm / 2.0):.2f}).extrude({max(1.0, p.sy_mm):.2f}, both=True)"
                )
            else:
                prim_lines.append(
                    f"    p_{idx} = cq.Workplane('XY').box({max(1.0, p.sx_mm):.2f}, {max(1.0, p.sz_mm):.2f}, {max(1.0, p.sy_mm):.2f})"
                )
            if abs(p.tilt_x_deg) > 1e-3:
                prim_lines.append(f"    p_{idx} = p_{idx}.rotate((0, 0, 0), (1, 0, 0), {p.tilt_x_deg:.2f})")
            prim_lines.append(
                f"    p_{idx} = p_{idx}.translate(({p.x_mm:.2f}, {p.z_mm:.2f}, {p.y_mm + enc.height_mm / 2.0:.2f}))  # {p.label}"
            )
            prim_lines.append(f"    parts.append(p_{idx})")
        prim_lines.append("    shell = parts[0]")
        prim_lines.append("    for part in parts[1:]:")
        prim_lines.append("        shell = shell.union(part)")
        feature_code = "\n".join(prim_lines)
    elif archetype == "air_fan_enclosure":
        rows = 1
        for r in range(1, int(fan_count**0.5) + 1):
            if fan_count % r == 0:
                rows = r
        cols = max(1, fan_count // rows)
        feature_code = f'''    # Archetype: air_fan_enclosure ({fan_count}x {fan_dia:.0f} mm fans, opposing side intake bays)
    # 1. Top fan-array mounting plate with {fan_count} circular openings ({rows}x{cols} grid)
    top_plate = cq.Workplane("XY").workplane(offset=e.height_mm - e.wall_mm).box(
        e.width_mm, e.depth_mm, e.wall_mm, centered=(True, True, False)
    )
    fan_pts = []
    for r in range({rows}):
        for c in range({cols}):
            fx = -({cols} - 1) * {fan_dia:.1f} / 2.0 + c * {fan_dia:.1f}
            fy = -({rows} - 1) * {fan_dia:.1f} / 2.0 + r * {fan_dia:.1f}
            fan_pts.append((fx, fy))
    top_plate = (
        top_plate.faces(">Z")
        .workplane()
        .pushPoints(fan_pts)
        .hole({max(fan_dia * 0.92, 40.0):.1f})
    )
    shell = shell.union(top_plate)

    # 2. Opposing left and right filter intake cutouts with perimeter gasket flanges
    if {has_side_filters!r}:
        bay_d = max(40.0, e.depth_mm - 64.0)
        bay_h = max(60.0, e.height_mm - 72.0)
        intake_cut = (
            cq.Workplane("YZ")
            .workplane(offset=-e.width_mm / 2.0 - 2.0)
            .center(0.0, e.height_mm / 2.0)
            .rect(bay_d, bay_h)
            .extrude(e.width_mm + 4.0)
        )
        shell = shell.cut(intake_cut)

    # 3. Control bezel cutout along top-front lip
    bezel_cut = (
        cq.Workplane("XY")
        .workplane(offset=e.height_mm - e.wall_mm - 1.0)
        .center(0.0, -e.depth_mm / 2.0 + 22.0)
        .rect(min(110.0, e.width_mm * 0.35), 22.0)
        .extrude(e.wall_mm + 3.0)
    )
    shell = shell.cut(bezel_cut)'''
    elif archetype == "water_dispenser_enclosure":
        feature_code = '''    # Archetype: water_dispenser_enclosure (front carafe alcove, rear tank bay, side filter door)
    alcove_d = e.depth_mm * 0.34
    alcove_h = e.height_mm * 0.72
    rear_tank_d = e.depth_mm * 0.27
    base_deck_h = 28.0

    # 1. Carve front open dispense alcove for free-standing borosilicate carafe and drip tray
    alcove_cut = (
        cq.Workplane("XY")
        .workplane(offset=base_deck_h)
        .center(0.0, -e.depth_mm / 2.0 + alcove_d / 2.0)
        .box(e.width_mm - 2.0 * e.wall_mm, alcove_d + 2.0, alcove_h, centered=(True, True, False))
    )
    shell = shell.cut(alcove_cut)

    # 2. Carve rear removable dual-chamber water cassette bay
    rear_bay_cut = (
        cq.Workplane("XY")
        .workplane(offset=base_deck_h)
        .center(0.0, e.depth_mm / 2.0 - rear_tank_d / 2.0)
        .box(e.width_mm - 12.0, rear_tank_d + 2.0, e.height_mm - base_deck_h + 2.0, centered=(True, True, False))
    )
    shell = shell.cut(rear_bay_cut)

    # 3. Side magnetic service door opening for vertical 1812 membrane and inline cartridges
    tower_d = max(60.0, e.depth_mm - alcove_d - rear_tank_d - 16.0)
    tower_y = -e.depth_mm / 2.0 + alcove_d + tower_d / 2.0
    service_cut = (
        cq.Workplane("YZ")
        .workplane(offset=e.width_mm / 2.0 - e.wall_mm - 2.0)
        .center(tower_y, base_deck_h + (e.height_mm - base_deck_h - 48.0) / 2.0)
        .rect(tower_d, max(80.0, e.height_mm - base_deck_h - 68.0))
        .extrude(e.wall_mm + 4.0)
    )
    shell = shell.cut(service_cut)

    # 4. Overhead stainless spout hole and front-top display / rotary dial cutouts
    spout_hole = (
        cq.Workplane("XZ")
        .workplane(offset=-e.depth_mm / 2.0 + alcove_d - 2.0)
        .center(0.0, base_deck_h + alcove_h - 18.0)
        .circle(9.0)
        .extrude(e.wall_mm + 8.0)
    )
    dial_hole = (
        cq.Workplane("XZ")
        .workplane(offset=-e.depth_mm / 2.0 - 2.0)
        .center(e.width_mm / 2.0 - 34.0, e.height_mm - 38.0)
        .circle(13.0)
        .extrude(e.wall_mm + 6.0)
    )
    shell = shell.cut(spout_hole).cut(dial_hole)'''
    elif archetype == "rotary_grinder_enclosure":
        feature_code = '''    # Archetype: rotary_grinder_enclosure (weighted base pedestal, 15-deg tilted cylindrical barrel, burr bore, spout, cup ring)
    base_h = max(36.0, min(48.0, e.height_mm * 0.145))
    barrel_r = min(e.width_mm * 0.43, 52.0)
    barrel_len = e.depth_mm * 0.66
    barrel_z = base_h + (e.height_mm - base_h) * 0.56

    # 1. Weighted low-profile pedestal base with internal electronics cavity
    base = (
        cq.Workplane("XY")
        .box(e.width_mm, e.depth_mm, base_h, centered=(True, True, False))
        .edges("|Z")
        .fillet(min(8.0, e.width_mm * 0.06))
    )
    base_cavity = (
        cq.Workplane("XY")
        .workplane(offset=e.wall_mm)
        .box(e.width_mm - 2.0 * e.wall_mm, e.depth_mm - 2.0 * e.wall_mm, base_h - e.wall_mm - 6.0, centered=(True, True, False))
    )
    base = base.cut(base_cavity)

    # 2. Concentric machined 15-degree forward-tilted cylindrical barrel & single-setup bearing/burr bore
    barrel = (
        cq.Workplane("XZ")
        .workplane(offset=-barrel_len * 0.5)
        .center(0.0, barrel_z)
        .circle(barrel_r)
        .extrude(barrel_len)
        .rotate((0.0, 0.0, barrel_z), (1.0, 0.0, barrel_z), -15.0)
    )
    coaxial_bore = (
        cq.Workplane("XZ")
        .workplane(offset=-barrel_len * 0.55)
        .center(0.0, barrel_z)
        .circle(max(18.0, barrel_r * 0.64))
        .extrude(barrel_len + 12.0)
        .rotate((0.0, 0.0, barrel_z), (1.0, 0.0, barrel_z), -15.0)
    )
    neck = (
        cq.Workplane("XY")
        .workplane(offset=base_h - 4.0)
        .center(0.0, e.depth_mm * 0.06)
        .box(e.width_mm * 0.54, e.depth_mm * 0.22, barrel_z - base_h + 12.0, centered=(True, True, False))
    )
    # 3. Top cylindrical single-dose hopper feed throat and front base dial / display cutouts
    hopper_bore = (
        cq.Workplane("XY")
        .workplane(offset=barrel_z)
        .center(0.0, -barrel_len * 0.14)
        .circle(min(28.0, barrel_r * 0.58))
        .extrude(barrel_r + 36.0)
    )
    dial_cut = (
        cq.Workplane("XZ")
        .workplane(offset=-e.depth_mm / 2.0 - 2.0)
        .center(e.width_mm * 0.22, base_h * 0.5)
        .circle(10.5)
        .extrude(e.wall_mm + 6.0)
    )
    shell = base.union(neck).union(barrel).cut(coaxial_bore).cut(hopper_bore).cut(dial_cut)'''
    else:
        feature_code = '''    # Archetype: generic_shell (top control bezel opening and rear power entry slot)
    bezel_cut = (
        cq.Workplane("XY")
        .workplane(offset=e.height_mm - e.wall_mm - 1.0)
        .center(0.0, -e.depth_mm / 2.0 + 30.0)
        .rect(min(100.0, e.width_mm * 0.4), 24.0)
        .extrude(e.wall_mm + 3.0)
    )
    power_slot = (
        cq.Workplane("XZ")
        .workplane(offset=e.depth_mm / 2.0 - e.wall_mm - 2.0)
        .center(0.0, 26.0)
        .circle(7.5)
        .extrude(e.wall_mm + 6.0)
    )
    shell = shell.cut(bezel_cut).cut(power_slot)'''

    return f'''"""
{project.target_product_name} — Parametric CadQuery Enclosure ({archetype})
Generated automatically by PhyRE (PHYsical Reverse Engineering Engine).

Envelope: {enc.width_mm:.1f} mm (W) x {enc.depth_mm:.1f} mm (D) x {enc.height_mm:.1f} mm (H)
Wall thickness: {enc.wall_mm:.1f} mm
Build goal: {project.build_goal}
Notes: {enc.notes or "Clean-room parametric envelope."}

Usage:
    pip install cadquery
    python cad_starter.py
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Envelope:
    width_mm: float = {enc.width_mm:.1f}
    depth_mm: float = {enc.depth_mm:.1f}
    height_mm: float = {enc.height_mm:.1f}
    wall_mm: float = {enc.wall_mm:.1f}


def build_chassis(e: Envelope = Envelope()):
    import cadquery as cq

    outer = (
        cq.Workplane("XY")
        .box(e.width_mm, e.depth_mm, e.height_mm, centered=(True, True, False))
        .edges("|Z")
        .fillet(min(10.0, e.width_mm * 0.04))
    )
    shell = outer.faces(">Z").shell(-e.wall_mm)

{feature_code}

    # Internal acoustic / controller mounting bosses (4 corners)
    boss_dx = max(12.0, e.width_mm / 2.0 - 22.0)
    boss_dy = max(12.0, e.depth_mm / 2.0 - 22.0)
    bosses = (
        cq.Workplane("XY")
        .workplane(offset=e.wall_mm)
        .rect(boss_dx * 2.0, boss_dy * 2.0, forConstruction=True)
        .vertices()
        .circle(6.0)
        .extrude(10.0)
    )
    return shell.union(bosses)


if __name__ == "__main__":
    model = build_chassis()
    import cadquery as cq

    cq.exporters.export(model, "{safe_name}_enclosure.step")
    cq.exporters.export(model, "{safe_name}_enclosure.stl")
    print("Exported {safe_name}_enclosure.step and {safe_name}_enclosure.stl")
'''


def _sanitize_scad_ident(raw: str, prefix: str = "MODULE") -> str:
    """Convert an arbitrary label into a valid OpenSCAD identifier."""
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", raw).strip("_")
    if not cleaned:
        cleaned = prefix
    if cleaned[0].isdigit():
        cleaned = f"{prefix}_{cleaned}"
    return cleaned


def generate_openscad_script(project: PhysicalProject) -> str:
    """Generate a standalone parametric OpenSCAD enclosure script.

    Exposes width_mm, depth_mm, height_mm, and wall_mm as top-level parameters and
    groups every geometry primitive into an OpenSCAD module block keyed by module_id.
    The script uses only plain OpenSCAD, so it opens without any Python CAD kernel.
    """
    enc = project.enclosure
    w, d, h, wall = (
        float(enc.width_mm),
        float(enc.depth_mm),
        float(enc.height_mm),
        float(enc.wall_mm),
    )
    # Clamp wall so the inner cavity never has negative dimensions
    wall = max(0.0, min(wall, (w - 1.0) / 2.0, (d - 1.0) / 2.0))
    safe_name = _sanitize_scad_ident(project.project_name, "project")
    notes = " ".join((enc.notes or "Clean-room parametric envelope.").splitlines())
    h2 = h / 2.0

    grouped: dict[str, list[str]] = {}
    module_names: dict[str, str] = {}
    used_names: set[str] = set()
    used_names.update({"enclosure_shell", "assembly"})
    for p in project.geometry_primitives:
        module_id = (p.module_id or "M1").strip() or "M1"
        if module_id not in module_names:
            base = _sanitize_scad_ident(module_id, "MODULE")
            name = base
            suffix = 2
            while name in used_names:
                name = f"{base}_{suffix}"
                suffix += 1
            used_names.add(name)
            module_names[module_id] = name
            grouped[module_id] = []

        label = " ".join(p.label.splitlines()).replace("*/", "* /")
        x = float(p.x_mm)
        z = -float(p.z_mm)
        y = float(p.y_mm) + h2
        sx = max(1.0, float(p.sx_mm))
        sy = max(1.0, float(p.sy_mm))
        sz = max(1.0, float(p.sz_mm))
        tilt = -float(p.tilt_x_deg)
        lines = [f"    // {label}"]
        if (p.shape or "box").lower() == "cylinder":
            axis = (p.axis or "y").lower()
            axis_rot = {"x": "rotate([0, 90, 0])", "z": "rotate([90, 0, 0])"}.get(axis, "")
            lines.append(f"    translate([{x:.3f}, {z:.3f}, {y:.3f}])")
            if abs(tilt) > 1e-9:
                lines.append(f"        rotate([{tilt:.3f}, 0, 0])")
            if axis_rot:
                lines.append(f"        {axis_rot}")
            lines.append(
                f"        cylinder(h = {sy:.3f}, d = {sx:.3f}, center = true);"
            )
        else:
            lines.append(f"    translate([{x:.3f}, {z:.3f}, {y:.3f}])")
            if abs(tilt) > 1e-9:
                lines.append(f"        rotate([{tilt:.3f}, 0, 0])")
            lines.append(f"        cube([{sx:.3f}, {sz:.3f}, {sy:.3f}], center = true);")
        grouped[module_id].append("\n".join(lines))

    module_blocks: list[str] = []
    for module_id, body in grouped.items():
        module_blocks.append(
            f"module {module_names[module_id]}() {{\n" + "\n".join(body) + "\n}\n"
        )
    modules_source = "\n".join(module_blocks)
    module_calls = "\n".join(
        f"    {module_names[module_id]}();" for module_id in grouped
    )

    assembly_body = module_calls if project.geometry_primitives else "    enclosure_shell();"

    return f"""// {project.target_product_name} - Parametric OpenSCAD Enclosure ({safe_name})
// Generated automatically by PhyRE (PHYsical Reverse Engineering Engine).
//
// Envelope: {w:.1f} mm (W) x {d:.1f} mm (D) x {h:.1f} mm (H)
// Wall thickness: {wall:.1f} mm
// Build goal: {project.build_goal}
// Notes: {notes}
//
// Open this file in OpenSCAD and edit the parameters below. No Python CAD
// kernel or additional library is required.

width_mm = {w:.3f};
depth_mm = {d:.3f};
height_mm = {h:.3f};
wall_mm = {wall:.3f};

$fn = 48;

module enclosure_shell() {{
    difference() {{
        translate([-width_mm / 2.0, -depth_mm / 2.0, 0.0])
            cube([width_mm, depth_mm, height_mm], center = false);
        translate([-width_mm / 2.0 + wall_mm, -depth_mm / 2.0 + wall_mm, wall_mm])
            cube([max(0.1, width_mm - 2.0 * wall_mm), max(0.1, depth_mm - 2.0 * wall_mm), height_mm], center = false);
    }}
}}

{modules_source}module assembly() {{
{assembly_body}
}}

assembly();
"""


def generate_build123d_script(project: PhysicalProject) -> str:
    """Generate a parametric build123d script from the project's geometry primitives or enclosure.

    Uses the same single source of truth as the CadQuery starter: when
    ``project.geometry_primitives`` is populated every ``box`` and
    ``cylinder`` primitive is emitted (with its ``axis``, ``tilt_x_deg``,
    and ``module_id`` recorded in a comment); otherwise a hollow fallback
    enclosure shell is emitted from ``project.enclosure``. Primitive
    coordinates use a +Y-up / +Z-front frame and are mapped to build123d's
    +Z-up frame exactly as in :func:`render_cad_starter_script`:
    center ``(x_mm, z_mm, y_mm + height_mm / 2)`` and box size
    ``(sx_mm, sz_mm, sy_mm)``. The returned string is plain Python text;
    build123d is only required to run it, not to generate it.
    """
    enc = project.enclosure
    safe_name = re.sub(r"[^A-Za-z0-9_]+", "_", project.project_name).strip("_") or "project"
    safe_title = " ".join(str(project.target_product_name).split()).replace('"""', '"') or safe_name
    safe_notes = " ".join(str(enc.notes or "Clean-room parametric envelope.").split()).replace('"""', '"')
    primitives = list(project.geometry_primitives or [])

    needs_align = False
    needs_cylinder = False
    needs_rot = False

    if primitives:
        archetype = "primitive_assembly"
        body_lines = [
            "    # Archetype: primitive_assembly (universal product-agnostic 3D solid primitives)",
            "    parts = []",
        ]
        for idx, p in enumerate(primitives):
            shape = " ".join(str(p.shape or "box").split()).lower() or "box"
            axis = " ".join(str(p.axis or "y").split()).lower() or "y"
            module_id = " ".join(str(p.module_id or "M1").split()) or "M1"
            label = " ".join(str(p.label).split())
            body_lines.append(
                f"    # p_{idx}: {label} | shape={shape} axis={axis} "
                f"tilt_x_deg={p.tilt_x_deg:.2f} module_id={module_id}"
            )
            factors = [
                f"Pos({p.x_mm:.2f}, {p.z_mm:.2f}, {p.y_mm:.2f} + e.height_mm / 2.0)"
            ]
            if shape == "cylinder":
                needs_cylinder = True
                if abs(p.tilt_x_deg) > 1e-3:
                    factors.append(f"Rot(X={p.tilt_x_deg:.2f})")
                    needs_rot = True
                # build123d Cylinder is Z-aligned by default; primitive axis
                # y is up (maps to CAD Z), z is front (maps to CAD Y), x is CAD X.
                if axis == "z":
                    factors.append("Rot(X=90.0)")
                    needs_rot = True
                elif axis == "x":
                    factors.append("Rot(Y=90.0)")
                    needs_rot = True
                factors.append(
                    f"Cylinder(radius={max(1.0, p.sx_mm / 2.0):.2f}, "
                    f"height={max(1.0, p.sy_mm):.2f})"
                )
            else:
                if abs(p.tilt_x_deg) > 1e-3:
                    factors.append(f"Rot(X={p.tilt_x_deg:.2f})")
                    needs_rot = True
                factors.append(
                    f"Box({max(1.0, p.sx_mm):.2f}, {max(1.0, p.sz_mm):.2f}, "
                    f"{max(1.0, p.sy_mm):.2f})"
                )
            body_lines.append(f"    p_{idx} = {' * '.join(factors)}")
            body_lines.append(f"    parts.append(p_{idx})")
        body_lines.append("    assembly = parts[0]")
        body_lines.append("    for part in parts[1:]:")
        body_lines.append("        assembly = assembly + part  # union")
        body_code = "\n".join(body_lines)
    else:
        archetype = "generic_shell"
        needs_align = True
        body_code = """    # Archetype: generic_shell (fallback enclosure shell from enclosure dimensions)
    outer = Box(
        e.width_mm, e.depth_mm, e.height_mm,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    cavity = (
        Pos(0.0, 0.0, e.wall_mm)
        * Box(
            max(1.0, e.width_mm - 2.0 * e.wall_mm),
            max(1.0, e.depth_mm - 2.0 * e.wall_mm),
            e.height_mm,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        )
    )
    assembly = outer - cavity  # hollow enclosure shell, open at the top"""

    import_names: list[str] = []
    if needs_align:
        import_names.append("Align")
    import_names.append("Box")
    if needs_cylinder:
        import_names.append("Cylinder")
    import_names.append("Pos")
    if needs_rot:
        import_names.append("Rot")
    import_names.extend(["export_step", "export_stl"])
    import_line = ", ".join(import_names)

    return f'''"""
{safe_title} - Parametric build123d Enclosure ({archetype})
Generated automatically by PhyRE (PHYsical Reverse Engineering Engine).

Envelope: {enc.width_mm:.1f} mm (W) x {enc.depth_mm:.1f} mm (D) x {enc.height_mm:.1f} mm (H)
Wall thickness: {enc.wall_mm:.1f} mm
Build goal: {project.build_goal}
Notes: {safe_notes}

Primitive coordinate mapping (+Y up, +Z front -> build123d +Z up):
    center = (x_mm, z_mm, y_mm + height_mm / 2)
    box size = (sx_mm, sz_mm, sy_mm)
    cylinder radius = sx_mm / 2, height = sy_mm
    cylinder axis y -> Z, z -> Y, x -> X (applied before tilt_x_deg rotation)

Usage:
    pip install build123d
    python build123d_starter.py
"""

from dataclasses import dataclass

from build123d import {import_line}


@dataclass(frozen=True)
class Envelope:
    width_mm: float = {enc.width_mm:.1f}
    depth_mm: float = {enc.depth_mm:.1f}
    height_mm: float = {enc.height_mm:.1f}
    wall_mm: float = {enc.wall_mm:.1f}


def build_chassis(e: Envelope = Envelope()):
{body_code}

    return assembly


if __name__ == "__main__":
    model = build_chassis()
    export_step(model, "{safe_name}_build123d.step")
    export_stl(model, "{safe_name}_build123d.stl")
    print("Exported {safe_name}_build123d.step and {safe_name}_build123d.stl")
'''


def _has_word(text: str, *words: str) -> bool:
    """Case-insensitive word-boundary match so e.g. 'led' never matches 'sealed'."""
    for w in words:
        if re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", text, re.IGNORECASE):
            return True
    return False


def detect_mcu_profile(project: PhysicalProject) -> dict[str, object]:
    """Select silicon-safe GPIO pin pools for the project's declared microcontroller family."""
    blob = " ".join(f"{b.item} {b.specification} {b.part_number}" for b in project.bom).lower()
    if "esp32-s3" in blob or "esp32s3" in blob:
        # Avoids Flash/Octal-PSRAM (26-37), USB (19-20), and boot strapping pins (0, 3, 45, 46).
        return {
            "family": "esp32_s3",
            "actuator_pins": [4, 5, 6, 7, 15, 16],
            "sensor_pins": [1, 2, 10, 11, 12, 13],
            "i2c_sda": 8,
            "i2c_scl": 9,
            "dial_btn": 14,
            "ui_pin_label": "GPIO 8/9 (I2C) + GPIO 14/17/18",
        }
    # Classic ESP32 / generic 3.3V MCU: avoids SPI flash (6-11), boot strapping (12), and pull-up-less inputs (34-39).
    return {
        "family": "esp32" if "esp32" in blob else "generic",
        "actuator_pins": [16, 17, 18, 19, 25, 26],
        "sensor_pins": [27, 32, 33, 13, 14, 23],
        "i2c_sda": 21,
        "i2c_scl": 22,
        "dial_btn": 4,
        "ui_pin_label": "GPIO 21/22 (I2C) + GPIO 4/5/15",
    }


def build_wiring_rows(project: PhysicalProject) -> list[dict[str, str]]:
    """Build deterministic pin-mapped bench-prototype wiring rows from BOM parts."""
    rows: list[dict[str, str]] = []
    learned_hints = load_learned_wiring_hints()
    mcu = detect_mcu_profile(project)
    actuator_pins: list[int] = list(mcu["actuator_pins"])  # type: ignore[arg-type]
    sensor_pins: list[int] = list(mcu["sensor_pins"])  # type: ignore[arg-type]
    ui_pin_label = str(mcu["ui_pin_label"])
    act_idx = 0
    sen_idx = 0

    for b in project.bom:
        sub = b.subsystem.lower()
        name_low = b.item.lower()
        text = f"{b.item} {b.specification}".lower()

        # Skip passive mechanical, fastener, filtration, vessel, and grind-chamber hardware
        # unless the component's own name indicates an electrical/electronic device.
        is_electrical_name = _has_word(
            name_low,
            "sensor",
            "probe",
            "switch",
            "microswitch",
            "interlock",
            "led",
            "uv",
            "motor",
            "fan",
            "pump",
            "valve",
            "solenoid",
            "heater",
            "controller",
            "esp32",
            "mcu",
            "board",
            "pcba",
            "power",
            "adapter",
            "psu",
            "brick",
            "regulator",
            "buck",
            "oled",
            "display",
            "screen",
            "encoder",
            "ionizer",
            "hub",
        )
        is_passive_hardware = _has_word(
            name_low,
            "bearing",
            "bearings",
            "coupling",
            "coupler",
            "spindle",
            "pulley",
            "belt",
            "burr",
            "burrs",
            "screw",
            "screws",
            "fastener",
            "fasteners",
            "hardware kit",
            "standoff",
            "gasket",
            "tubing",
            "carafe",
            "tank",
            "chassis",
            "barrel",
            "frame",
            "enclosure",
            "carrier",
            "chute",
            "cup",
            "membrane",
            "housing",
            "pre-filter",
            "mineralizer",
            "guard",
            "guards",
            "finger guard",
            "grill",
            "grille",
            "grilles",
            "mesh",
            "weatherstrip",
            "weatherseal",
            "foam",
            "tape",
            "baffle",
            "extrusion",
            "rail",
            "bracket",
            "brackets",
            "feet",
            "foot",
            "bumper",
        )
        if is_passive_hardware and not is_electrical_name:
            continue
        if sub in ("mechanical", "packaging", "vessel", "filtration", "fluidics", "plumbing", "grind chamber") and not is_electrical_name:
            continue

        # Order matters:
        # 1. Power supplies & DC-DC voltage regulators
        # 2. Central controller / carrier PCB
        # 3. Safety switches, interlocks & sensors (before actuators so "switch cuts motor" stays sensor)
        # 4. Active power actuators (motors, pumps, fans, solenoids, heaters)
        # 5. User interface (OLED, rotary encoder, buttons)
        if _has_word(name_low, "adapter", "power supply", "psu", "power brick", "desktop supply", "receptacle", "header", "molex", "xt60", "connector"):
            rail = "Main Direct-Current Input"
            pin = "VIN / GND"
            sig = "Power Input / Mating Receptacle to Main Bus (VIN / GND)"
            role = "power"
        elif _has_word(name_low, "step-down", "step down", "buck", "voltage regulator", "dc-dc"):
            rail = "5-Volt / 3.3-Volt Regulated Output"
            pin = "24V IN -> 5V OUT"
            sig = "Regulated Logic Power Rail for Controller and Sensors"
            role = "power"
        elif _has_word(name_low, "esp32", "stm32", "rp2040", "mcu", "controller", "microcontroller", "pcba", "main board", "driver board", "carrier board", "mosfet", "relay", "power driver", "switch board", "distribution hub", "fan hub", "pwm hub"):
            is_central_mcu = _has_word(name_low, "esp32", "stm32", "rp2040", "mcu", "microcontroller", "main control")
            is_standalone_switch = _has_word(name_low, "mosfet", "relay", "power driver", "switch board", "distribution hub", "fan hub", "pwm hub") and not is_central_mcu
            rail = "Main Direct-Current Bus + 3.3V Logic Gate" if is_standalone_switch else "3.3-Volt Regulated"
            pin = "MCU Gate -> 24V Load" if is_standalone_switch else "MCU Core"
            sig = "Off-the-Shelf Power Switch / MOSFET Driver Stage" if is_standalone_switch else "Central Microcontroller Board (3.3V / 5V / GND)"
            role = "switch" if is_standalone_switch else "controller"
        elif _has_word(name_low, "microswitch", "interlock", "limit switch", "safety switch", "sensor", "probe", "tds", "pm2.5", "voc", "optical", "float", "load cell", "flow meter", "flow sensor", "pressure sensor", "pressure transducer", "pressure switch", "thermistor", "thermocouple", "temp sensor") or _has_word(text, "microswitch", "interlock", "limit switch"):
            gpio = sensor_pins[sen_idx % len(sensor_pins)]
            sen_idx += 1
            rail = "3.3-Volt or 5-Volt Regulated"
            pin = f"GPIO {gpio}"
            sig = f"{pin} Sensor / Safety Interlock Input (Pull-Up / Analog)"
            role = "sensor"
        elif _has_word(name_low, "fan", "fans", "pump", "solenoid", "valve", "uv", "heater", "motor", "blower", "ionizer"):
            gpio = actuator_pins[act_idx % len(actuator_pins)]
            act_idx += 1
            rail = "Main Direct-Current Bus (12V/24V)"
            pin = f"GPIO {gpio}"
            sig = f"{pin} MOSFET / Speed Control Gate + Return Ground"
            role = "actuator"
        elif _has_word(name_low, "oled", "display", "screen", "rotary", "encoder", "dial", "button"):
            rail = "3.3-Volt Logic Rail"
            pin = ui_pin_label
            sig = f"Display {pin} (Two-Wire Bus + Dial Push Switch)"
            role = "ui"
        else:
            matched_hint = next((hint for kw, hint in learned_hints.items() if _has_word(text, kw)), None)
            if matched_hint:
                gpio = sensor_pins[sen_idx % len(sensor_pins)]
                sen_idx += 1
                rail = matched_hint.get("power_rail", "3.3-Volt Regulated")
                pin = f"GPIO {gpio}"
                sig = f"{pin} {matched_hint.get('signal_interface', 'Learned Peripheral Pin')}"
                role = matched_hint.get("role", "sensor")
            else:
                rail = "Check Part Sheet"
                pin = "TBD"
                sig = "Verify Pinout on Component Sheet"
                role = "other"

        rows.append(
            {
                "component": b.item,
                "subsystem": b.subsystem,
                "power_rail": rail,
                "pin": pin,
                "signal_interface": sig,
                "role": role,
                "notes": b.specification,
            }
        )
    return rows


def render_wiring_guide_csv(project: PhysicalProject) -> str:
    """Generate a pin-mapped starter bench-prototype wiring table."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["Component", "Subsystem", "Power_Rail", "Pin", "Signal_Interface", "Prototype_Notes"]
    )
    for r in build_wiring_rows(project):
        writer.writerow(
            [r["component"], r["subsystem"], r["power_rail"], r["pin"], r["signal_interface"], r["notes"]]
        )
    return buf.getvalue()


def _sanitize_py_ident(raw: str, prefix: str = "PART") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", raw).strip("_")
    if not cleaned:
        cleaned = prefix
    if cleaned[0].isdigit() or keyword.iskeyword(cleaned):
        cleaned = f"{prefix}_{cleaned}"
    return cleaned[:40]


def _one_line(raw: object) -> str:
    """Collapse arbitrary text into a single line safe for comments and docstrings."""
    return " ".join(str(raw).split())


def generate_skidl_script(project: PhysicalProject) -> str:
    """Compile the BOM and electrical interface contracts into a starter SKiDL netlist script.

    The returned Python source is syntax-valid without importing the optional ``skidl``
    package, so it can be AST-checked in core CI. It maps validated power rails, MCU
    control lines, and load drivers from the Stage 6 wiring model.
    """
    wiring = build_wiring_rows(project)
    bom_by_item = {b.item: b for b in project.bom}
    _, ic_summaries = evaluate_interface_contracts(project)
    status_by_id = {s["interface_id"]: s for s in ic_summaries}

    net_lines: list[str] = [
        'NET_GND = Net("GND")',
        'NET_VIN = Net("VIN")',
        'NET_PWR_IN = Net("PWR_IN")',
        'NET_5V = Net("5V")',
        'NET_3V3 = Net("3V3")',
        'NET_I2C_SDA = Net("I2C_SDA")',
        'NET_I2C_SCL = Net("I2C_SCL")',
    ]
    used_net_names = {
        "GND", "VIN", "PWR_IN", "5V", "3V3", "I2C_SDA", "I2C_SCL",
        "NET_GND", "NET_VIN", "NET_PWR_IN", "NET_5V", "NET_3V3", "NET_I2C_SDA", "NET_I2C_SCL",
    }
    reserved = set(used_net_names)

    def register_net(base_label: str) -> tuple[str, str]:
        """Return a unique (net name, Python variable) pair, avoiding reserved names."""
        label = base_label
        suffix = 2
        while label in used_net_names or f"NET_{label}" in used_net_names:
            label = f"{base_label}_{suffix}"
            suffix += 1
        used_net_names.add(label)
        used_net_names.add(f"NET_{label}")
        return label, f"NET_{label}"

    part_lines: list[str] = []
    alias_to_var: dict[str, str] = {}
    part_var_by_item: dict[str, str] = {}

    def register_part(aliases: list[str], preferred: str, name: str, spec: str, note: str) -> str:
        for alias in aliases:
            if alias and alias in alias_to_var:
                return alias_to_var[alias]
        base = _sanitize_py_ident(preferred or name, "PART")
        var = base
        suffix = 2
        while var in reserved:
            var = f"{base}_{suffix}"
            suffix += 1
        reserved.add(var)
        value = _one_line(spec)
        part_lines.append(
            f'{var} = Part(tool=SKIDL, name={_sanitize_py_ident(name, "PART")!r}, '
            f"value={value!r}, footprint=\"\")  # {_one_line(note)}"
        )
        for alias in aliases:
            if alias:
                alias_to_var[alias] = var
        return var

    control_rows: list[tuple[dict[str, str], str, str]] = []
    for row in wiring:
        bom = bom_by_item.get(row["component"])
        aliases = [row["component"]]
        preferred = row["component"]
        if bom is not None:
            aliases.append(bom.part_code)
            if bom.part_code:
                preferred = bom.part_code
        var = register_part(aliases, preferred, row["component"], row.get("notes", ""), row["component"])
        part_var_by_item[row["component"]] = var
        if row["role"] in ("actuator", "sensor", "switch"):
            control_rows.append((row, var, row["pin"]))

    control_net_lines: list[str] = []
    control_net_by_label: dict[str, str] = {}
    control_var_by_item: dict[str, str] = {}
    for row, var, pin_text in control_rows:
        gpio_match = re.search(r"GPIO\s+(\d+)", pin_text)
        if gpio_match:
            label = f"GPIO_{gpio_match.group(1)}"
        else:
            label = f"CTRL_{_sanitize_py_ident(row['component'], 'SIGNAL')}"
        if label not in control_net_by_label:
            net_label, net_var = register_net(label)
            control_net_by_label[label] = net_var
            control_net_lines.append(f'{net_var} = Net({net_label!r})')
        control_var_by_item[row["component"]] = control_net_by_label[label]

    has_other = any(row["role"] == "other" for row in wiring)
    tbd_net = ""
    if has_other:
        tbd_label, tbd_net = register_net("TBD")
        control_net_lines.append(f'{tbd_net} = Net({tbd_label!r})')

    connection_lines: list[str] = []
    driver_lines: list[str] = []
    seen_connections: set[str] = set()
    pins_by_var: dict[str, list[str]] = {}

    def connect(var: str, pin: str, net_var: str, comment: str = "") -> None:
        """Append one unique pin-to-net connection and record the pin for creation."""
        line = f'{var}["{pin}"] += {net_var}{comment}'
        if line in seen_connections:
            return
        seen_connections.add(line)
        pins = pins_by_var.setdefault(var, [])
        if pin not in pins:
            pins.append(pin)
        connection_lines.append(line)

    has_ui = any(row["role"] == "ui" for row in wiring)
    for row in wiring:
        var = part_var_by_item[row["component"]]
        role = row["role"]
        rail_text = f"{row.get('power_rail', '')} {row.get('pin', '')}".lower()
        if role == "power":
            connect(var, "GND", "NET_GND")
            if any(k in rail_text for k in ("step-down", "step down", "buck", "regulator", "5v out", "5-volt")):
                connect(var, "VIN", "NET_VIN")
                connect(var, "VOUT", "NET_5V")
            else:
                connect(var, "VIN", "NET_PWR_IN")
                connect(var, "VOUT", "NET_VIN")
        elif role == "controller":
            connect(var, "VCC", "NET_3V3")
            connect(var, "GND", "NET_GND")
            if has_ui:
                connect(var, "SDA", "NET_I2C_SDA")
                connect(var, "SCL", "NET_I2C_SCL")
            for label, net_var in control_net_by_label.items():
                connect(var, label, net_var)
        elif role == "switch":
            control_net = control_var_by_item[row["component"]]
            connect(var, "VIN", "NET_VIN")
            connect(var, "GND", "NET_GND")
            connect(var, "CTRL", control_net)
            driver_lines.append(
                f"# Power switch: {control_net} drives the {_one_line(row['component'])} gate."
            )
        elif role == "actuator":
            control_net = control_var_by_item[row["component"]]
            connect(var, "VIN", "NET_VIN")
            connect(var, "GND", "NET_GND")
            connect(var, "CTRL", control_net)
            driver_lines.append(
                f"# Load driver: {control_net} drives {_one_line(row['component'])} through a MOSFET/relay stage."
            )
        elif role == "sensor":
            control_net = control_var_by_item[row["component"]]
            connect(var, "VCC", "NET_3V3")
            connect(var, "GND", "NET_GND")
            connect(var, "SIG", control_net)
        elif role == "ui":
            connect(var, "VCC", "NET_3V3")
            connect(var, "GND", "NET_GND")
            connect(var, "SDA", "NET_I2C_SDA")
            connect(var, "SCL", "NET_I2C_SCL")
        else:
            connect(var, "PIN", tbd_net, "  # TODO: classify this component")

    contract_notes: list[str] = []
    signal_net_lines: list[str] = []

    def contract_part(ref: str) -> str:
        if ref in alias_to_var:
            return alias_to_var[ref]
        bom = next((b for b in project.bom if b.part_code == ref or b.item == ref), None)
        name = bom.item if bom else ref
        spec = bom.specification if bom else ""
        aliases = [ref, name]
        if bom is not None and bom.part_code:
            aliases.append(bom.part_code)
        return register_part(aliases, bom.part_code if bom else ref, name, spec, name)

    for ic in project.interface_contracts:
        if ic.domain not in ("electrical_power", "electrical_signal"):
            continue
        summary = status_by_id.get(ic.interface_id, {})
        status = str(summary.get("status", "UNCHECKED"))
        sf = summary.get("safety_factor")
        sf_text = f"{sf:.2f}x" if isinstance(sf, (int, float)) else "n/a"
        contract_notes.append(
            f"# {_one_line(ic.interface_id)} [{status}] {ic.domain}: "
            f"{_one_line(ic.source_part)} -> {_one_line(ic.target_part)} | "
            f"{ic.operating_value:g} {ic.unit} operating / {ic.max_rating:g} {ic.unit} rated "
            f"(SF {sf_text}, min {ic.safety_factor_min:g}x)"
        )
        if status == "FAIL":
            contract_notes.append(
                f"# SKIPPED {_one_line(ic.interface_id)}: resolve interface validation errors before fabrication."
            )
            continue
        src_var = contract_part(ic.source_part)
        tgt_var = contract_part(ic.target_part)
        if ic.domain == "electrical_power":
            power_text = f"{ic.source_spec} {ic.target_spec}".lower()
            if re.search(r"\b3\.3\s*v\b", power_text):
                power_net = "NET_3V3"
            elif re.search(r"\b5\s*v\b", power_text):
                power_net = "NET_5V"
            else:
                power_net = "NET_VIN"
            connect(src_var, "VOUT", power_net)
            connect(tgt_var, "VIN", power_net)
        else:
            base_label = _sanitize_py_ident(ic.interface_id, "IF")
            net_label, net_var = register_net(base_label)
            signal_net_lines.append(f'{net_var} = Net({net_label!r})')
            connect(src_var, "OUT", net_var)
            connect(tgt_var, "IN", net_var)

    pin_lines: list[str] = []
    for var, pins in pins_by_var.items():
        for pin in pins:
            pin_lines.append(f"{var}.create_pins({pin!r}, None)")

    safe_name = _sanitize_py_ident(project.project_name, "PROJECT").lower()
    safe_title = _one_line(project.target_product_name).replace('"""', '"') or safe_name
    all_net_lines = net_lines + control_net_lines + signal_net_lines
    net_block = "\n".join(all_net_lines)
    part_block = "\n".join(part_lines) if part_lines else "# No electrical BOM items were classified."
    pin_block = "\n".join(pin_lines) if pin_lines else "# No component pins were inferred."
    connection_block = "\n".join(connection_lines) if connection_lines else "# No electrical connections inferred."
    driver_block = "\n".join(driver_lines) if driver_lines else "# No load drivers inferred."
    contract_block = "\n".join(contract_notes)
    if not contract_block:
        contract_block = "# No electrical interface contracts were declared."

    return f'''"""
{safe_title} - Starter SKiDL Netlist (bench prototype)
Generated automatically by PhyRE from the Stage 6 BOM, wiring map, and electrical ICDs.

This is a starter netlist. SKiDL is an optional dependency:
    pip install skidl
    python skidl_starter.py

Part names, pin names, and footprints are intentionally generic placeholders.
Replace Part(tool=SKIDL, name=..., value=..., footprint=...) with real library parts
and verify every connection against the component datasheets before fabrication.
"""

from skidl import Part, Net, SKIDL, generate_netlist

# Power, shared signal, and MCU control nets
{net_block}

# Components
{part_block}

# Generic placeholder pins for each component
{pin_block}

# Electrical Interface Control Documents (verified margins)
{contract_block}

# BOM-derived power rails, MCU control lines, and load drivers
{connection_block}

# Load driver map
{driver_block}

if __name__ == "__main__":
    generate_netlist(file_="{safe_name}.net")
'''


def _sanitize_cpp_ident(raw: str, prefix: str = "PIN") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", raw.upper()).strip("_")
    if not cleaned:
        cleaned = "ITEM"
    if cleaned[0].isdigit():
        cleaned = f"{prefix}_{cleaned}"
    return cleaned[:28]


def render_firmware_starter_cpp(project: PhysicalProject) -> str:
    """Generate a pin-mapped C++ / Arduino control sketch matching Stage 5 states and BOM actuators."""
    wiring = build_wiring_rows(project)
    raw_states = project.firmware_state_machine or [
        "IDLE: All actuators disabled; poll safety sensors continuously.",
        "ACTIVE: Run closed-loop control while monitoring fault thresholds.",
        "FAULT_LOCKOUT: Cut actuator power rail immediately on anomaly.",
    ]

    # Parse actual state enum identifiers from the project's declared firmware state machine
    state_entries: list[tuple[str, str]] = []
    seen_states: set[str] = set()
    for line in raw_states:
        head = line.split(":", 1)[0].strip()
        ident = _sanitize_cpp_ident(head, prefix="STATE")
        if ident not in seen_states:
            seen_states.add(ident)
            state_entries.append((ident, line.strip()))
    if "IDLE" not in seen_states:
        state_entries.insert(0, ("IDLE", "IDLE: All actuators off; await start input."))
        seen_states.add("IDLE")
    if not any("FAULT" in s or "LOCKOUT" in s for s in seen_states):
        state_entries.append(("FAULT_LOCKOUT", "FAULT_LOCKOUT: Cut all actuators immediately on safety trigger."))

    fault_state = next((s for s, _ in state_entries if "FAULT" in s or "LOCKOUT" in s), "FAULT_LOCKOUT")
    run_state = next((s for s, _ in state_entries if s not in ("IDLE", fault_state)), "IDLE")
    flush_state = next((s for s, _ in state_entries if "FLUSH" in s), None)

    # Build deterministic pin constants directly from the project's wiring map
    pin_lines: list[str] = []
    actuator_consts: list[tuple[str, str]] = []
    sensor_consts: list[tuple[str, str]] = []
    used_names: set[str] = set()

    for r in wiring:
        pin_match = re.search(r"GPIO\s+(\d+)", r.get("pin", ""))
        if r["role"] == "actuator" and pin_match:
            base = f"PIN_{_sanitize_cpp_ident(r['component'].split('(')[0], 'ACT')}"
            name = base if base not in used_names else f"{base}_{pin_match.group(1)}"
            used_names.add(name)
            pin_lines.append(f"constexpr int {name} = {pin_match.group(1)};  // {r['component']}")
            actuator_consts.append((name, r["component"].lower()))
        elif r["role"] == "sensor" and pin_match:
            base = f"PIN_{_sanitize_cpp_ident(r['component'].split('(')[0], 'SEN')}"
            name = base if base not in used_names else f"{base}_{pin_match.group(1)}"
            used_names.add(name)
            pin_lines.append(f"constexpr int {name} = {pin_match.group(1)};  // {r['component']}")
            sensor_consts.append((name, r["component"].lower()))

    mcu = detect_mcu_profile(project)
    default_act_pin = int(mcu["actuator_pins"][0])  # type: ignore[index]
    default_sen_pin = int(mcu["sensor_pins"][0])  # type: ignore[index]
    dial_btn_pin = int(mcu["dial_btn"])  # type: ignore[arg-type]
    i2c_sda_pin = int(mcu["i2c_sda"])  # type: ignore[arg-type]
    i2c_scl_pin = int(mcu["i2c_scl"])  # type: ignore[arg-type]

    if not actuator_consts:
        pin_lines.append(f"constexpr int PIN_PRIMARY_ACTUATOR = {default_act_pin};  // Main motor / actuator MOSFET gate")
        actuator_consts.append(("PIN_PRIMARY_ACTUATOR", "actuator"))
    if not sensor_consts:
        pin_lines.append(f"constexpr int PIN_SAFETY_SENSOR = {default_sen_pin};  // Safety / fault interlock input")
        sensor_consts.append(("PIN_SAFETY_SENSOR", "safety"))

    pin_lines.append(f"constexpr int PIN_USER_DIAL_BTN = {dial_btn_pin};   // Start / mode push button on rotary dial")
    pin_lines.append(f"[[maybe_unused]] constexpr int PIN_I2C_SDA = {i2c_sda_pin};  // Display / sensor two-wire data")
    pin_lines.append(f"[[maybe_unused]] constexpr int PIN_I2C_SCL = {i2c_scl_pin};  // Display / sensor two-wire clock")

    state_comments = "\n".join(f" * {i + 1}. {desc}" for i, (_, desc) in enumerate(state_entries))
    enum_body = ",\n".join(f"  {ident}" for ident, _ in state_entries)
    pin_block = "\n".join(pin_lines)
    disable_body = "\n".join(f"  analogWrite({name}, 0);\n  digitalWrite({name}, LOW);" for name, _ in actuator_consts)
    setup_pins = "\n".join(
        [f"  pinMode({name}, OUTPUT);" for name, _ in actuator_consts]
        + [f"  pinMode({name}, INPUT_PULLUP);" for name, _ in sensor_consts]
        + ["  pinMode(PIN_USER_DIAL_BTN, INPUT_PULLUP);"]
    )
    safety_expr = " || ".join(f"(digitalRead({name}) == LOW)" for name, _ in sensor_consts[:2])

    primary_act = next((n for n, lbl in actuator_consts if "flush" not in lbl and "solenoid" not in lbl), actuator_consts[0][0])
    flush_act = next((n for n, lbl in actuator_consts if "flush" in lbl or "solenoid" in lbl or "valve" in lbl), None)

    case_blocks: list[str] = []
    for ident, desc in state_entries:
        if ident == "IDLE":
            case_blocks.append(
                f"    case SystemState::IDLE:\n"
                f"      // {desc}\n"
                f"      disableAllActuators();\n"
                f"      if (digitalRead(PIN_USER_DIAL_BTN) == LOW) {{\n"
                f"        stateEnteredMs = millis();\n"
                f"        currentState = SystemState::{run_state};\n"
                f"        delay(200);\n"
                f"      }}\n"
                f"      break;"
            )
        elif ident == fault_state:
            case_blocks.append(
                f"    case SystemState::{ident}:\n"
                f"      // {desc}\n"
                f"      disableAllActuators();\n"
                f"      Serial.println(\"{ident}: Check sensors/vessel and power-cycle to reset.\");\n"
                f"      delay(1000);\n"
                f"      break;"
            )
        elif flush_state and ident == flush_state:
            valve_line = f"      digitalWrite({flush_act}, HIGH);\n" if flush_act else ""
            case_blocks.append(
                f"    case SystemState::{ident}:\n"
                f"      // {desc}\n"
                f"      analogWrite({primary_act}, 140);\n"
                f"{valve_line}"
                f"      if (millis() - stateEnteredMs >= 15000UL) {{\n"
                f"        disableAllActuators();\n"
                f"        currentState = SystemState::IDLE;\n"
                f"      }}\n"
                f"      break;"
            )
        else:
            next_after_run = flush_state or "IDLE"
            case_blocks.append(
                f"    case SystemState::{ident}:\n"
                f"      // {desc}\n"
                f"      analogWrite({primary_act}, 180);\n"
                f"      if (digitalRead(PIN_USER_DIAL_BTN) == LOW) {{\n"
                f"        stateEnteredMs = millis();\n"
                f"        currentState = SystemState::{next_after_run};\n"
                f"        delay(200);\n"
                f"      }}\n"
                f"      break;"
            )

    cases_cpp = "\n\n".join(case_blocks)
    return f"""/*
 * {project.target_product_name} — Pin-Mapped Embedded Control Sketch (C++ / Arduino)
 * Generated automatically by PhyRE from Stage 5 states and Stage 6 wiring map.
 *
 * Control State Sequence:
{state_comments}
 *
 * IMPORTANT: Verify pin assignments, voltage levels, and hardware safety cutoffs
 * before energizing motors, pumps, heaters, or valves.
 */

#include <Arduino.h>

enum class SystemState {{
{enum_body}
}};

{pin_block}

SystemState currentState = SystemState::IDLE;
unsigned long stateEnteredMs = 0;

void disableAllActuators() {{
{disable_body}
}}

bool safetyFaultDetected() {{
  // Replace with calibrated sensor threshold checks before bench energization
  return {safety_expr};
}}

void setup() {{
  Serial.begin(115200);
{setup_pins}
  disableAllActuators();
  Serial.println("{project.target_product_name} controller initialized.");
}}

void loop() {{
  if (safetyFaultDetected()) {{
    disableAllActuators();
    currentState = SystemState::{fault_state};
  }}

  switch (currentState) {{
{cases_cpp}
  }}
}}
"""


def compile_project_artifacts(
    project: PhysicalProject,
    output_dir: str | Path,
) -> dict[str, str]:
    """Write compiled Dossier Markdown, BOM CSV, CadQuery/OpenSCAD starters, wiring guide, firmware starter, SKiDL netlist, HTML manual, and self-improvement audit."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    dossier_path = out / "DOSSIER.md"
    bom_path = out / "bom_should_cost.csv"
    cad_path = out / "cad_starter.py"
    scad_path = out / "enclosure_starter.scad"
    wiring_path = out / "wiring_guide.csv"
    firmware_path = out / "firmware_starter.cpp"
    skidl_path = out / "skidl_starter.py"
    dashboard_path = out / "dashboard.html"

    from .web_ui import export_dashboard_html

    dossier_path.write_text(render_dossier_markdown(project), encoding="utf-8")
    bom_path.write_text(render_bom_csv(project), encoding="utf-8")
    cad_path.write_text(render_cad_starter_script(project), encoding="utf-8")
    scad_path.write_text(generate_openscad_script(project), encoding="utf-8")
    wiring_path.write_text(render_wiring_guide_csv(project), encoding="utf-8")
    firmware_path.write_text(render_firmware_starter_cpp(project), encoding="utf-8")
    skidl_path.write_text(generate_skidl_script(project), encoding="utf-8")
    export_dashboard_html(project, dashboard_path)
    retro = run_retrospective(project, workspace=out, persist_learning=False)

    return {
        "dossier_md": str(dossier_path),
        "bom_csv": str(bom_path),
        "cad_starter_py": str(cad_path),
        "enclosure_scad": str(scad_path),
        "wiring_guide_csv": str(wiring_path),
        "firmware_starter_cpp": str(firmware_path),
        "skidl_starter_py": str(skidl_path),
        "dashboard_html": str(dashboard_path),
        "engine_improvements_md": str(retro["report_md"]),
    }
