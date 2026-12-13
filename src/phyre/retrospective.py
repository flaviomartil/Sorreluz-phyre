"""Self-improving retrospective engine and anonymized local learnings store for PhyRE."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import PhysicalProject
from .physics import run_physical_sanity_checks
from .pipeline import evaluate_stage_gates
from .verification import verify_generated_artifacts

DEFAULT_LEARNINGS_PATH = Path.home() / ".phyre" / "learnings.json"


def resolve_learnings_path(custom_path: str | Path | None = None) -> Path:
    """Resolve the local learnings JSON path (outside any git repo)."""
    if custom_path:
        return Path(custom_path)
    env = os.environ.get("PHYRE_LEARNINGS_PATH", "").strip()
    if env:
        return Path(env)
    return DEFAULT_LEARNINGS_PATH


def load_learnings(path: str | Path | None = None) -> dict[str, Any]:
    """Load anonymized cross-project engine learnings from disk."""
    target = resolve_learnings_path(path)
    if not target.is_file():
        return {
            "schema_version": 1,
            "runs_completed": 0,
            "categories_seen": {},
            "learned_wiring_hints": {},
            "recurring_engine_gaps": {},
            "history": [],
        }
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {
        "schema_version": 1,
        "runs_completed": 0,
        "categories_seen": {},
        "learned_wiring_hints": {},
        "recurring_engine_gaps": {},
        "history": [],
    }


def load_learned_wiring_hints(path: str | Path | None = None) -> dict[str, dict[str, str]]:
    """Return learned keyword -> {power_rail, signal_interface, role} hints for future runs."""
    data = load_learnings(path)
    hints = data.get("learned_wiring_hints")
    return hints if isinstance(hints, dict) else {}


def _detect_domain_tag(project: PhysicalProject) -> str:
    blob = f"{project.category} " + " ".join(f"{b.subsystem} {b.item}" for b in project.bom)
    low = blob.lower()
    if any(k in low for k in ("burr", "grinder", "spindle", "lathe", "mill", "mixer", "gearbox")):
        return "rotary_mechanical"
    if any(k in low for k in ("osmosis", "water", "carafe", "pump", "espresso", "fluid", "reservoir")):
        return "water"
    if any(k in low for k in ("hepa", "air", "fan", "blower", "cfm", "purifier")):
        return "air"
    if any(k in low for k in ("heater", "thermal", "peltier", "compressor", "kettle", "oven")):
        return "thermal"
    if any(k in low for k in ("battery", "charger", "pcb", "speaker", "camera", "sensor")):
        return "electronics"
    return "general"


def audit_engine_gaps(project: PhysicalProject, workspace: Path | None = None) -> dict[str, Any]:
    """Audit PhyRE's own generated outputs on a completed project to surface concrete engine gaps."""
    from .generators import (
        build_wiring_rows,
        render_cad_starter_script,
        render_firmware_starter_cpp,
    )

    domain = _detect_domain_tag(project)
    gates = evaluate_stage_gates(project)
    sanity = run_physical_sanity_checks(project)
    code_verif = verify_generated_artifacts(project)
    wiring = build_wiring_rows(project)
    cad_src = render_cad_starter_script(project)
    fw_src = render_firmware_starter_cpp(project)

    gaps: list[dict[str, Any]] = []
    suggested_wiring_hints: dict[str, dict[str, str]] = {}

    # 0. Generated CAD & C++ firmware compile verification
    if not code_verif["cad_script"]["passed"]:
        gaps.append(
            {
                "id": "cad_script_compile_error",
                "area": "src/phyre/generators.py",
                "severity": "HIGH",
                "summary": "Generated parametric enclosure script failed syntax or runtime compilation.",
                "evidence": "; ".join(code_verif["cad_script"]["errors"]),
                "proposed_fix": "Fix invalid Python or CadQuery geometry emission in render_cad_starter_script().",
            }
        )
    if not code_verif["firmware_cpp"]["passed"]:
        gaps.append(
            {
                "id": "firmware_cpp_compile_error",
                "area": "src/phyre/generators.py",
                "severity": "HIGH",
                "summary": "Generated C++ microcontroller firmware failed syntax/compiler verification.",
                "evidence": "; ".join(code_verif["firmware_cpp"]["errors"][:4]),
                "proposed_fix": "Fix C++ symbol emission or state-machine code generation in render_firmware_starter_cpp().",
            }
        )
    for issue in sanity.get("issues", []):
        if issue.get("severity") == "ERROR":
            gaps.append(
                {
                    "id": f"physics_error_{issue['check']}",
                    "area": "workspace/project.json",
                    "severity": "HIGH",
                    "summary": f"Physical or interface-mating check failed ({issue['check']}).",
                    "evidence": f"{issue['component']}: {issue['message']}",
                    "proposed_fix": "Resolve the mismatched physical dimension, voltage, connector, shaft/bearing bore, port size, or part reference before ordering.",
                }
            )
        elif issue.get("check") in ("datasheet_interface_completeness", "axial_stackup_clearance"):
            gaps.append(
                {
                    "id": f"physics_warning_{issue['check']}",
                    "area": "workspace/project.json",
                    "severity": "MEDIUM",
                    "summary": f"Datasheet interface or axial clearance warning ({issue['check']}).",
                    "evidence": f"{issue['component']}: {issue['message']}",
                    "proposed_fix": "Verify exact manufacturer datasheet mating specs (shaft diameter/length, bearing bore, power plug, axial stackup) and record them in BOM specifications.",
                }
            )

    # 1. Wiring classification blind spots
    unclassified = [r for r in wiring if "check part sheet" in r["power_rail"].lower()]
    if unclassified:
        names = [r["component"] for r in unclassified]
        gaps.append(
            {
                "id": "wiring_unclassified_components",
                "area": "src/phyre/generators.py",
                "severity": "MEDIUM",
                "summary": f"{len(unclassified)} component(s) fell through to generic wiring ('Check Part Sheet').",
                "evidence": ", ".join(names),
                "proposed_fix": "Add explicit classifier keywords and GPIO pin templates in build_wiring_rows() for these component types.",
            }
        )
        for r in unclassified:
            tokens = re.findall(r"[a-z]{4,}", r["component"].lower())
            if tokens:
                suggested_wiring_hints[tokens[0]] = {
                    "power_rail": "3.3-Volt or 5-Volt Regulated",
                    "signal_interface": "Assigned Digital/Analog Pin",
                    "role": "sensor",
                }

    # 2. Controller board misclassified as actuator/load
    misclassified_ctrl = [
        r
        for r in wiring
        if any(k in r["component"].lower() for k in ("controller", "esp32", "mcu", "pcba", "main board"))
        and r["role"] not in ("controller", "switch")
        and "microcontroller" not in r["signal_interface"].lower()
    ]
    if misclassified_ctrl:
        gaps.append(
            {
                "id": "wiring_controller_misclassified",
                "area": "src/phyre/generators.py",
                "severity": "HIGH",
                "summary": "Central controller board was misclassified as an actuator or peripheral load.",
                "evidence": ", ".join(r["component"] for r in misclassified_ctrl),
                "proposed_fix": "Match controller/MCU keywords ahead of actuator keywords in build_wiring_rows().",
            }
        )

    # 3. Parametric CAD archetype coverage
    if "generic_shell" in cad_src and domain in ("air", "water", "thermal", "rotary_mechanical"):
        gaps.append(
            {
                "id": f"cad_generic_fallback_{domain}",
                "area": "src/phyre/generators.py",
                "severity": "MEDIUM",
                "summary": f"CAD generator fell back to a generic shell for a '{domain}' product.",
                "evidence": f"Category '{project.category}' produced generic envelope geometry.",
                "proposed_fix": f"Add a dedicated parametric CadQuery archetype for '{domain}' products with realistic cutouts and mounting mounts.",
            }
        )

    # 4. Firmware state coverage vs Stage 5 declared states
    declared_states = [
        re.sub(r"[^A-Z0-9_]", "_", s.split(":", 1)[0].strip().upper())
        for s in project.firmware_state_machine
        if s.strip()
    ]
    missing_states = [st for st in declared_states if st and st not in fw_src]
    if missing_states:
        gaps.append(
            {
                "id": "firmware_missing_declared_states",
                "area": "src/phyre/generators.py",
                "severity": "MEDIUM",
                "summary": "Generated firmware skipped one or more declared project control states.",
                "evidence": ", ".join(missing_states),
                "proposed_fix": "Ensure render_firmware_starter_cpp() emits an enum entry and switch branch for every declared state.",
            }
        )

    # 5. Strict off-the-shelf part-number & direct product URL verification (rejects search URLs)
    readiness = sanity.get("sourcing_readiness", {})
    ots_total = int(readiness.get("off_the_shelf_parts", 0))
    direct_urls = int(readiness.get("direct_order_links", 0))
    unverified_urls = readiness.get("unverified_url_items", [])
    if ots_total > 0 and direct_urls < ots_total:
        gaps.append(
            {
                "id": "parts_unverified_or_search_urls",
                "area": "workspace/project.json",
                "severity": "MEDIUM",
                "summary": f"{len(unverified_urls)} of {ots_total} off-the-shelf parts lack a verified direct product page URL (search URLs and bare homepages do not count).",
                "evidence": ", ".join(unverified_urls[:6]),
                "proposed_fix": "Verify exact in-stock distributor product page URLs and real prices for every off-the-shelf part, or mark custom parts as acquisition_type='custom_fabricated'.",
            }
        )

    # 6. Modular IKEA subassembly instructions completeness
    if not project.assembly_modules:
        gaps.append(
            {
                "id": "missing_modular_assembly_guide",
                "area": "workspace/project.json",
                "severity": "MEDIUM",
                "summary": "Project has no modular IKEA subassembly modules recorded (assembly_modules is empty).",
                "evidence": "Only high-level generic steps are available.",
                "proposed_fix": "Record standalone subassembly modules (M1, M2, M3) and a FINAL integration module via phyre_record_assembly_module referencing exact part codes, zoom details, and red-X warnings.",
            }
        )

    # 6. Domain physics rule coverage
    if domain == "thermal":
        gaps.append(
            {
                "id": "physics_missing_thermal_model",
                "area": "src/phyre/physics.py",
                "severity": "MEDIUM",
                "summary": "Thermal dissipation and heat-flux sanity checks are not yet modeled for thermal appliances.",
                "evidence": f"Category '{project.category}' classified as thermal domain.",
                "proposed_fix": "Add thermal wattage-to-temperature-rise and insulation clearance checks in src/phyre/physics.py.",
            }
        )

    # 6.5. Universal visual connection diagrams & 3D part-code anchor coverage
    has_mat_flow = bool((project.hydraulic_or_mechanical_mermaid or "").strip())
    has_elec_flow = bool((project.electrical_mermaid or "").strip())
    if not has_mat_flow or not has_elec_flow:
        missing_flows = []
        if not has_mat_flow:
            missing_flows.append("hydraulic_or_mechanical_mermaid")
        if not has_elec_flow:
            missing_flows.append("electrical_mermaid")
        gaps.append(
            {
                "id": "missing_system_flow_diagrams",
                "area": "workspace/project.json",
                "severity": "MEDIUM",
                "summary": "Missing Stage 5 material/mechanical or electrical flow diagram for the Build Manual.",
                "evidence": f"Empty field(s): {', '.join(missing_flows)}",
                "proposed_fix": "Populate both hydraulic_or_mechanical_mermaid and electrical_mermaid with part codes (P01, P02, ...) and connector labels so the Build Manual renders both flow diagrams and the part-to-part connection guide.",
            }
        )

    prims = getattr(project, "geometry_primitives", None) or []
    if len(prims) >= 2 and (has_mat_flow or has_elec_flow):
        prim_codes = {
            c.upper()
            for p in prims
            for c in re.findall(r"\b[PC]\d{2}\b", str(getattr(p, "label", "")), flags=re.IGNORECASE)
        }
        flow_codes = {
            c.upper()
            for c in re.findall(
                r"\b[PC]\d{2}\b",
                f"{project.hydraulic_or_mechanical_mermaid or ''}\n{project.electrical_mermaid or ''}",
                flags=re.IGNORECASE,
            )
        }
        if len(prim_codes & flow_codes) < 2:
            gaps.append(
                {
                    "id": "unlinked_3d_connection_codes",
                    "area": "workspace/project.json",
                    "severity": "MEDIUM",
                    "summary": "Three-dimensional geometry primitives do not share part codes (P01, P02, ...) with the Stage 5 flow diagrams.",
                    "evidence": f"Primitive codes: {sorted(prim_codes) or ['none']}; flow diagram codes: {sorted(flow_codes) or ['none']}.",
                    "proposed_fix": "Prefix geometry_primitives labels and Stage 5 Mermaid node labels with matching part codes (e.g., 'P01 Booster Pump') so live 3D connection lines and part badges snap onto every component automatically.",
                }
            )

    # 7. Visual studio renders presence (informational when workspace is provided)
    if workspace and workspace.exists():
        from .web_ui import discover_visual_assets

        assets = discover_visual_assets(workspace)
        if not assets.get("concept_render") and getattr(project, "hardware_revision", "rev1_bench_rig") != "rev1_bench_rig":
            gaps.append(
                {
                    "id": "missing_studio_concept_render",
                    "area": "workspace/renders",
                    "severity": "LOW",
                    "summary": "No studio concept render found in workspace/renders/.",
                    "evidence": "Expected renders/concept_render.png or .jpg",
                    "proposed_fix": "Generate a studio concept render and exploded assembly illustration matching the verified dimensions.",
                }
            )
        if project.assembly_modules:
            mod_imgs = assets.get("modules") or {}
            missing_mod_imgs = [
                m.module_id for m in project.assembly_modules if m.module_id.upper() not in mod_imgs
            ]
            if missing_mod_imgs:
                gaps.append(
                    {
                        "id": "missing_module_illustrations",
                        "area": "workspace/renders",
                        "severity": "MEDIUM",
                        "summary": f"{len(missing_mod_imgs)} assembly module(s) lack IKEA-style technical line-art illustrations.",
                        "evidence": ", ".join(f"renders/module_{mid}.jpg" for mid in missing_mod_imgs),
                        "proposed_fix": "Generate crisp black-and-white IKEA-style line-art illustrations (with motion arrows, zoom callouts, and red-X warnings) for every assembly module.",
                    }
                )

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "domain": domain,
        "build_goal": project.build_goal,
        "stages_completed": gates["stages_completed"],
        "stages_total": gates["stages_total"],
        "physical_sanity_passed": sanity["passed"],
        "code_verification": code_verif,
        "sourcing_readiness": readiness,
        "engine_gap_count": len(gaps),
        "gaps": gaps,
        "suggested_wiring_hints": suggested_wiring_hints,
    }


def record_retrospective_learning(
    report: dict[str, Any],
    learnings_path: str | Path | None = None,
) -> Path:
    """Persist anonymized engine learnings from a run into the local learnings store."""
    target = resolve_learnings_path(learnings_path)
    data = load_learnings(target)

    data["runs_completed"] = int(data.get("runs_completed", 0)) + 1
    domain = str(report.get("domain", "general"))
    cats = data.setdefault("categories_seen", {})
    cats[domain] = int(cats.get(domain, 0)) + 1

    # Merge newly suggested wiring hints without overwriting existing ones
    hints = data.setdefault("learned_wiring_hints", {})
    for kw, hint in (report.get("suggested_wiring_hints") or {}).items():
        if kw not in hints:
            hints[kw] = hint

    # Tally recurring engine gaps across runs so highest-impact engine upgrades rise to the top
    recurring = data.setdefault("recurring_engine_gaps", {})
    for g in report.get("gaps", []):
        gid = g["id"]
        entry = recurring.get(
            gid,
            {
                "count": 0,
                "area": g["area"],
                "severity": g["severity"],
                "summary": g["summary"],
                "proposed_fix": g["proposed_fix"],
            },
        )
        entry["count"] = int(entry.get("count", 0)) + 1
        entry["last_seen"] = report["timestamp"]
        recurring[gid] = entry

    history = data.setdefault("history", [])
    history.append(
        {
            "timestamp": report["timestamp"],
            "domain": domain,
            "build_goal": report.get("build_goal", "small_batch"),
            "engine_gap_count": report.get("engine_gap_count", 0),
            "gap_ids": [g["id"] for g in report.get("gaps", [])],
        }
    )
    data["history"] = history[-50:]

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def render_engine_improvements_markdown(
    project: PhysicalProject,
    report: dict[str, Any],
    learnings: dict[str, Any],
) -> str:
    """Render a clean, actionable ENGINE_IMPROVEMENTS.md report for self-improving PhyRE."""
    lines = [
        f"# PhyRE Self-Improvement Audit — {project.target_product_name}",
        "",
        f"- **Domain detected:** `{report['domain']}`",
        f"- **Build goal:** `{report['build_goal']}`",
        f"- **Stages complete:** {report['stages_completed']}/{report['stages_total']}",
        f"- **Physical sanity passed:** `{report['physical_sanity_passed']}`",
        f"- **Part-number sourcing readiness:** {report['sourcing_readiness'].get('verified_part_numbers', 0)}/{report['sourcing_readiness'].get('total_parts', 0)} ({report['sourcing_readiness'].get('ready_pct', 0.0)}%)",
        f"- **Total local runs learned from:** {learnings.get('runs_completed', 1)}",
        "",
        "## Engine Gaps Detected on This Run",
        "",
    ]

    gaps = report.get("gaps", [])
    if not gaps:
        lines.append("Zero engine blind spots detected on this run.")
        lines.append("")
    else:
        for g in gaps:
            lines.append(f"### [{g['severity']}] `{g['id']}` (`{g['area']}`)")
            lines.append(f"- **Finding:** {g['summary']}")
            lines.append(f"- **Evidence:** {g['evidence']}")
            lines.append(f"- **Proposed engine upgrade:** {g['proposed_fix']}")
            lines.append("")

    recurring = learnings.get("recurring_engine_gaps", {})
    if recurring:
        lines.extend(["## Top Recurring Engine Upgrades Across All Runs", ""])
        ranked = sorted(recurring.items(), key=lambda kv: (-int(kv[1].get("count", 0)), kv[0]))
        lines.append("| Gap ID | Runs Hit | Area | Proposed Fix |")
        lines.append("| :--- | ---: | :--- | :--- |")
        for gid, meta in ranked[:10]:
            lines.append(
                f"| `{gid}` | {meta['count']} | `{meta['area']}` | {meta['proposed_fix']} |"
            )
        lines.append("")

    return "\n".join(lines)


def run_retrospective(
    project: PhysicalProject,
    workspace: Path | None = None,
    learnings_path: str | Path | None = None,
    persist_learning: bool = True,
) -> dict[str, Any]:
    """Run the end-of-project self-improvement audit, update local learnings, and write ENGINE_IMPROVEMENTS.md."""
    report = audit_engine_gaps(project, workspace=workspace)
    saved_learnings_path: str | None = None
    effective_learnings_path: str | Path | None = learnings_path
    if persist_learning:
        try:
            saved_learnings_path = str(
                record_retrospective_learning(report, learnings_path=learnings_path)
            )
        except OSError:
            fallback = Path("/tmp/phyre-learnings.json")
            try:
                saved_learnings_path = str(
                    record_retrospective_learning(report, learnings_path=fallback)
                )
                effective_learnings_path = fallback
            except OSError:
                saved_learnings_path = None
    learnings = load_learnings(effective_learnings_path)

    report_md_path: str | None = None
    if workspace:
        ws = Path(workspace)
        ws.mkdir(parents=True, exist_ok=True)
        md_file = ws / "ENGINE_IMPROVEMENTS.md"
        md_file.write_text(
            render_engine_improvements_markdown(project, report, learnings),
            encoding="utf-8",
        )
        report_md_path = str(md_file)

    return {
        **report,
        "learnings_path": saved_learnings_path,
        "runs_completed_total": learnings.get("runs_completed", 0),
        "report_md": report_md_path,
    }
