"""Command-line interface for PhyRE (PHYsical Reverse Engineering & Synthesis Engine)."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Sequence

from . import __version__
from .analysis import run_full_analysis
from .compliance import run_compliance_check
from .demo import make_demo_project, materialize_demo_workspace
from .generators import compile_project_artifacts
from .materials import lookup_material
from .mcp_server import run_stdio_server
from .osint import build_osint_plan, lookup_fcc_id, lookup_patents_live
from .pipeline import evaluate_stage_gates, init_workspace, load_project, resolve_project_file
from .prompts import STAGE_PROMPTS, get_prompt_text
from .retrospective import run_retrospective
from .setup_agent import (
    apply_mcp_config_to_file,
    apply_mcp_config_to_toml_file,
    build_mcp_server_entry,
    detect_agent_configs,
    install_agent_skills,
    link_cli_binaries,
)
from .web_ui import export_dashboard_html, serve_dashboard


def _print_json(data: object) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _cmd_init(args: argparse.Namespace) -> int:
    pf, project = init_workspace(
        category=args.category,
        directory=args.dir,
        anchor_product=args.anchor or "",
        target_product_name=args.name or "",
        target_retail_usd=args.target_retail,
        build_goal=args.goal,
        design_language=args.design or "",
        hardware_revision=args.rev,
    )
    print(f"Initialized PhyRE 7-stage workspace: {pf}")
    print(f"  Category:       {project.category}")
    print(f"  Revision stage: {project.hardware_revision}")
    print(f"  Build goal:     {project.build_goal}")
    print(f"  Anchor product: {project.anchor_product or '(category-wide)'}")
    print(f"  Target spec:    {project.target_product_name}")
    if project.design_language:
        print(f"  Design style:   {project.design_language}")
    print(f"\nNext: run `phyre plan \"{project.category}\" --anchor \"{project.anchor_product}\"` or connect via `phyre mcp`.")
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    project = load_project(args.project_path)
    gates = evaluate_stage_gates(project)
    if args.json:
        _print_json(gates)
        return 0

    print(f"PhyRE Project: {gates['target_product']} ({gates['category']})")
    print(f"Progress: {gates['stages_completed']}/{gates['stages_total']} stages complete\n")
    for s in gates["stages"]:
        mark = "[OK]  " if s["complete"] else "[TODO]"
        print(f"  {mark} Stage {s['stage']}: {s['name']} — {s['summary']}")

    ev = gates["evidence"]
    print(
        f"\nEvidence: {ev['verified_claims']} VERIFIED | {ev['inferred_claims']} INFERRED | "
        f"{ev['explicit_physical_unknowns']} explicit physical unknowns logged"
    )
    if gates["warnings"]:
        print("\nGate Warnings:")
        for w in gates["warnings"]:
            print(f"  ! {w}")
    return 0


def _cmd_plan(args: argparse.Namespace) -> int:
    plan = build_osint_plan(args.category, args.anchor or "", args.brand or "", args.domain or "")
    if args.json:
        _print_json(plan)
        return 0

    print(f"Zero-Hardware OSINT Investigation Plan: {plan['category']} (domain: {plan['domain']})")
    if plan["anchor_product"]:
        print(f"Anchor Product: {plan['anchor_product']}")
    print()
    for t in plan["tracks"]:
        print(f"== {t['track']} ==")
        print(f"  Goal: {t['goal']}")
        for q in t["queries"]:
            print(f"  Query: {q}")
        for u in t["urls"]:
            print(f"  URL:   {u}")
        print()
    return 0


def _cmd_osint(args: argparse.Namespace) -> int:
    if args.osint_cmd == "patents":
        _print_json(lookup_patents_live(args.query, limit=args.limit))
        return 0
    if args.osint_cmd == "fcc":
        _print_json(lookup_fcc_id(fcc_id=args.id or "", search_term=args.query or ""))
        return 0
    return 1


def _cmd_analyze(args: argparse.Namespace) -> int:
    project = load_project(args.project_path)
    report = run_full_analysis(project)
    if args.json:
        _print_json(report)
        return 0

    ii = report["idiot_index"]
    fto = report["patent_fto"]
    rt = report["chestertons_fence_red_team"]
    bom = report["bom_economics"]

    print(f"=== PhyRE Engineering Analysis: {report['target_product']} ===\n")
    print("[1] First-Principles Idiot Index")
    print(f"    Hardware Raw Floor: ${ii['hardware_raw_material_floor_usd']:.2f} vs Retail ${ii['hardware_market_retail_usd']:.2f} -> {ii['hardware_idiot_index']}x")
    print(f"    {ii['hardware_interpretation']}")
    if ii["consumable_idiot_index"] is not None:
        print(f"    Consumable Floor:   ${ii['consumable_raw_material_floor_usd']:.2f} vs ${ii['consumable_annual_retail_usd']:.2f}/yr -> {ii['consumable_idiot_index']}x")
        print(f"    {ii['consumable_note']}")

    print("\n[2] Patent FTO All-Elements Fence Check")
    print(f"    Patents logged: {fto['total_patents']} | Actively litigated: {fto['litigated_patents'] or 'None'} | Blockers: {fto['blockers'] or 'None'}")

    print("\n[3] Chesterton's Fence / Red-Team Gate")
    gate_label = "PASSED" if rt["gate_passed"] else "INCOMPLETE"
    print(f"    Gate: {gate_label} ({rt['audits_completed']}/{rt['proposals_total']} first-principles proposals audited)")
    print(f"    Verdicts: {rt['verdict_breakdown']}")
    print(f"    Buckets:  {rt['bucket_breakdown']}")

    print("\n[4] Parts Cost, Landed Estimate & Distribution Margins")
    print(f"    1-Unit Prototype: ${bom['prototype_1_unit_usd']:.2f} | 1k Parts: ${bom['mass_prod_1k_unit_usd']:.2f} | 10k Parts: ${bom['mass_prod_10k_unit_usd']:.2f}")
    ps = report.get("physical_sanity") or {}
    if ps.get("landed_cost_1k"):
        lc = ps["landed_cost_1k"]
        print(f"    Estimated Landed Cost @1k (parts + assembly + freight + warranty): ${lc['estimated_landed_1k_usd']:.2f}")
    print(f"    Target Retail: ${bom['target_retail_usd']:.2f} | Parts Margin @1k: {bom['gross_margin_1k_pct']}% | Parts Margin @10k: {bom['gross_margin_10k_pct']}%")
    print(f"    Verdict: {bom['channel_verdict']}")

    print("\n[5] Automated Physical & Universal Engineering Verification")
    status_label = "PASSED" if ps.get("passed", True) else "FAILED"
    print(f"    Physical & Mating: {status_label} ({ps.get('error_count', 0)} errors, {ps.get('warning_count', 0)} warnings)")
    for issue in ps.get("issues", []):
        print(f"    [{issue['severity']}] {issue['component']}: {issue['message']}")
    ue = ps.get("universal_engineering") or {}
    if ue:
        et = ue.get("electrical_and_thermal") or {}
        pt = ue.get("packing_and_tolerances") or {}
        rot = ue.get("rotational_mechanics") or []
        if et.get("estimated_load_watts", 0) > 0:
            print(
                f"    Ohm & Thermal Law: {et.get('estimated_bus_current_a', 0):.2f} A @ {et.get('bus_voltage_v', 0):g} V "
                f"(min wire: {et.get('recommended_min_wire_gauge', 'N/A')}) | "
                f"Est. dT: +{et.get('estimated_temp_rise_c', 0):.1f} C ({et.get('cooling_regime', 'natural')})"
            )
        if rot:
            for r in rot:
                print(
                    f"    Rotational Power:  {r['component']} -> {r['mechanical_watts']} W shaft "
                    f"({r['torque_nm']} N-m @ {r['rpm']:.0f} RPM) / {r['electrical_watts']:.0f} W elec ({r['shaft_to_electrical_pct']}%)"
                )
        if pt:
            print(
                f"    Volume & Stack-Up: {pt.get('internal_volume_liters', 0):.2f} L internal | "
                f"Tolerance chains: {len(pt.get('tolerance_chains', []))} | "
                f"Interface contracts: {len(ue.get('interface_contracts', []))}"
            )
    cv = report.get("code_verification") or {}
    if cv:
        cad_ok = "PASSED" if cv.get("cad_script", {}).get("passed") else "FAILED"
        fw_ok = "PASSED" if cv.get("firmware_cpp", {}).get("passed") else "FAILED"
        fw_comp = cv.get("firmware_cpp", {}).get("compiler") or "structural"
        print(f"    Enclosure Script:  {cad_ok} ({cv.get('cad_script', {}).get('mode', 'ast')}, archetype={cv.get('cad_script', {}).get('archetype', 'unknown')})")
        print(f"    Firmware C++:      {fw_ok} ({cv.get('firmware_cpp', {}).get('mode', 'structural')}, compiler={fw_comp})")
    return 0


def _cmd_materials(args: argparse.Namespace) -> int:
    rows = lookup_material(args.query or "")
    if args.json:
        _print_json(rows)
        return 0
    print("Commodity Raw-Material Cost Reference (USD / kg):")
    for r in rows:
        lo, hi = r["range_usd_per_kg"]
        print(f"  - {r['key']:30s} ${r['usd_per_kg']:5.2f}/kg  (range ${lo:.2f}-${hi:.2f})  {r['label']}")
    return 0


def _cmd_compile(args: argparse.Namespace) -> int:
    project = load_project(args.project_path)
    p = Path(args.project_path)
    out_dir = args.out or str(p if p.is_dir() else p.parent)
    files = compile_project_artifacts(project, out_dir)
    print("Compiled PhyRE Hardware-as-Code artifacts:")
    for k, v in files.items():
        print(f"  {k}: {v}")
    return 0


def _cmd_prompt(args: argparse.Namespace) -> int:
    if args.name == "list":
        for k, v in STAGE_PROMPTS.items():
            print(f"{k}: {v['description']}")
        return 0
    text = get_prompt_text(
        args.name,
        {
            "category": args.category or "physical product",
            "anchor_product": args.anchor or "N/A",
            "proposal": args.proposal or "N/A",
        },
    )
    print(text)
    return 0


def _cmd_setup_agent(args: argparse.Namespace) -> int:
    config = {"mcpServers": {"phyre": build_mcp_server_entry()}}
    print(f"# Add this MCP server entry to your {args.client} MCP configuration:\n")
    _print_json(config)
    return 0


def _cmd_setup(args: argparse.Namespace) -> int:
    if args.target_file:
        is_toml = str(args.target_file).lower().endswith(".toml")
        result = (
            apply_mcp_config_to_toml_file(args.target_file, apply=args.apply)
            if is_toml
            else apply_mcp_config_to_file(args.target_file, apply=args.apply)
        )
        if args.json:
            _print_json(result)
            return 0
        print(f"Target: {result['path']} ({result['mode']})")
        if result["backup_path"]:
            print(f"Backup: {result['backup_path']}")
        if result["mode"] == "dry_run":
            print("Dry-run only. Re-run with --apply to write changes with automatic .bak backup.\n")
            _print_json(result["entry"])
        return 0

    client_filter = "codex" if args.client == "chatgpt" else args.client
    detected = detect_agent_configs()
    targets = [
        d for d in detected if (client_filter == "all" or d["client"] == client_filter)
    ]
    applicable = [d for d in targets if d["exists"] or d["parent_exists"]]
    results = [
        (
            apply_mcp_config_to_toml_file(d["path"], apply=args.apply)
            if d.get("format") == "toml"
            else apply_mcp_config_to_file(d["path"], apply=args.apply)
        )
        for d in applicable
    ]

    skill_actions = install_agent_skills(apply=args.apply, client_filter=client_filter)
    cli_links = link_cli_binaries(apply=args.apply)

    payload = {
        "detected": detected,
        "actions": results,
        "skill_actions": skill_actions,
        "cli_links": cli_links,
        "fallback_entry": {"mcpServers": {"phyre": build_mcp_server_entry()}},
    }
    if args.json:
        _print_json(payload)
        return 0

    print("PhyRE Agent Setup:")
    for d in detected:
        state = "found" if d["exists"] else ("dir present" if d["parent_exists"] else "not installed")
        print(f"  - {d['client']:12s} {state:13s} ({d['path']})")

    if not results and not skill_actions:
        print("\nNo installed agent config directories detected. Manual MCP entry:\n")
        _print_json(payload["fallback_entry"])
        return 0

    print()
    for r in results:
        print(f"  [{r['mode']}] {r['path']}")
        if r["backup_path"]:
            print(f"           backup: {r['backup_path']}")
    for sk in skill_actions:
        print(f"  [{sk['mode']}] {sk['path']} ({sk['client']} skill)")
    for lnk in cli_links:
        print(f"  [{lnk['mode']}] {lnk['path']} -> {lnk['target']}")
    if not args.apply:
        print("\nDry-run only. Pass --apply to write MCP configs, install skills, and link CLI (creates .bak backups).")
    else:
        print("\nReady immediately via the `phyre` command (zero restart needed). Native MCP tools also load automatically on next agent restart or MCP refresh.")
    return 0


def _cmd_ui(args: argparse.Namespace) -> int:
    if args.export_html:
        project = load_project(args.project_path)
        out = export_dashboard_html(project, args.export_html)
        print(f"Exported self-contained PhyRE Web Studio dashboard: {out}")
        return 0
    serve_dashboard(
        project_path=args.project_path,
        host=args.host,
        port=args.port,
        open_browser=not args.no_browser,
    )
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    if args.export_html:
        proj = make_demo_project()
        out = export_dashboard_html(proj, args.export_html)
        print(f"Exported synthetic PhyRE 3D Build Manual demo: {out}")
        return 0

    if args.out_dir:
        pf, artifacts = materialize_demo_workspace(args.out_dir)
        print(f"Compiled synthetic PhyRE demo workspace: {pf.parent}")
        for label, path in artifacts.items():
            print(f"  - {label}: {path}")
        if args.no_serve:
            return 0
        serve_dashboard(
            project_path=pf.parent,
            host=args.host,
            port=args.port,
            open_browser=not args.no_browser,
        )
        return 0

    with tempfile.TemporaryDirectory(prefix="phyre-demo-") as tmp:
        pf, _ = materialize_demo_workspace(tmp)
        print("Loaded built-in synthetic demo project: HYDROFLOW-1 (7/7 stages, brand-free)")
        serve_dashboard(
            project_path=pf.parent,
            host=args.host,
            port=args.port,
            open_browser=not args.no_browser,
        )
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    report = run_compliance_check(args.target, strict=args.strict)
    if args.json:
        _print_json(report)
        return 0 if report["passed"] else 1

    status = "PASSED" if report["passed"] else "FAILED"
    print(f"PhyRE Clean-Room Compliance Check: {status}")
    print(f"  Target:           {report['target']}")
    print(f"  Forbidden files:  {len(report['forbidden_files'])}")
    for f in report["forbidden_files"]:
        print(f"    [FAIL] Forbidden file extension: {f}")
    print(f"  Projects checked: {report['projects_checked']}")
    for p in report["project_results"]:
        mark = "[OK]  " if p["passed"] else "[FAIL]"
        print(f"    {mark} {p['project']} ({p['stages_completed']}/{p['stages_total']} stages)")
        for err in p["errors"]:
            print(f"           ! {err}")
    return 0 if report["passed"] else 1


def _cmd_retro(args: argparse.Namespace) -> int:
    pf = resolve_project_file(args.project_path)
    project = load_project(pf)
    report = run_retrospective(
        project,
        workspace=pf.parent,
        learnings_path=args.learnings_file or None,
        persist_learning=not args.no_save,
    )
    if args.json:
        _print_json(report)
        return 0
    print(f"PhyRE Self-Improvement Audit: {project.target_product_name} (domain: {report['domain']})")
    print(f"  Engine gaps found:   {report['engine_gap_count']}")
    print(f"  Runs learned from:   {report['runs_completed_total']}")
    if report["report_md"]:
        print(f"  Improvement report:  {report['report_md']}")
    if report["learnings_path"]:
        print(f"  Local learnings:     {report['learnings_path']}")
    for g in report["gaps"]:
        print(f"  [{g['severity']}] {g['id']} ({g['area']}): {g['summary']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="phyre",
        description="PhyRE: Open-Source 7-Stage OSINT Physical Reverse Engineering & Synthesis Engine",
    )
    parser.add_argument("--version", action="version", version=f"phyre {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize a new 7-stage Physical RE project workspace")
    p_init.add_argument("category", help="Product category (e.g., 'countertop RO water purifier')")
    p_init.add_argument("--dir", required=True, help="Output workspace directory")
    p_init.add_argument("--anchor", default="", help="Optional anchor product name")
    p_init.add_argument("--name", default="", help="Clean-room target product name")
    p_init.add_argument("--target-retail", type=float, default=0.0, help="Target retail price (USD)")
    p_init.add_argument(
        "--goal",
        default="small_batch",
        choices=["personal", "small_batch", "mass_production"],
        help="Target manufacturing objective (personal, small_batch, or mass_production)",
    )
    p_init.add_argument(
        "--rev",
        default="rev1_bench_rig",
        choices=["rev1_bench_rig", "rev2_integrated", "rev3_production"],
        help="Hardware evolution stage (default: rev1_bench_rig)",
    )
    p_init.add_argument("--design", default="", help="Optional industrial design & material direction")
    p_init.set_defaults(func=_cmd_init)

    p_status = sub.add_parser("status", help="Inspect 7-stage progress and mandatory FTO / Red-Team gates")
    p_status.add_argument("project_path", help="Path to project directory or project.json")
    p_status.add_argument("--json", action="store_true", help="Emit JSON output")
    p_status.set_defaults(func=_cmd_status)

    p_plan = sub.add_parser("plan", help="Generate zero-hardware OSINT search queries and public URLs")
    p_plan.add_argument("category", help="Product category")
    p_plan.add_argument("--anchor", default="", help="Anchor product")
    p_plan.add_argument("--brand", default="", help="Brand/assignee hint")
    p_plan.add_argument("--domain", default="", choices=["", "water", "air", "thermal", "electronics", "general"], help="Optional domain query profile")
    p_plan.add_argument("--json", action="store_true")
    p_plan.set_defaults(func=_cmd_plan)

    p_osint = sub.add_parser("osint", help="Run live public OSINT lookups (patents, FCC ID)")
    osint_sub = p_osint.add_subparsers(dest="osint_cmd", required=True)
    p_pat = osint_sub.add_parser("patents", help="Lookup public patents")
    p_pat.add_argument("query", help="Patent search query")
    p_pat.add_argument("--limit", type=int, default=10)
    p_pat.set_defaults(func=_cmd_osint)
    p_fcc = osint_sub.add_parser("fcc", help="Lookup FCC ID internal PCB photos")
    p_fcc.add_argument("--id", default="", help="Known FCC ID")
    p_fcc.add_argument("--query", default="", help="Product name search")
    p_fcc.set_defaults(func=_cmd_osint)

    p_an = sub.add_parser("analyze", help="Run raw-material ratio, patent clearance, constraint audit, cost, and physical sanity checks")
    p_an.add_argument("project_path", help="Path to project directory or project.json")
    p_an.add_argument("--json", action="store_true")
    p_an.set_defaults(func=_cmd_analyze)

    p_mat = sub.add_parser("materials", help="List built-in commodity raw-material reference costs (USD/kg)")
    p_mat.add_argument("query", nargs="?", default="", help="Optional filter (e.g., aluminum, carbon, polymer)")
    p_mat.add_argument("--all", action="store_true", help="List all built-in commodity materials")
    p_mat.add_argument("--json", action="store_true")
    p_mat.set_defaults(func=_cmd_materials)

    p_comp = sub.add_parser("compile", help="Compile project.json into DOSSIER.md, BOM CSV, and CadQuery CAD starter")
    p_comp.add_argument("project_path", help="Path to project directory or project.json")
    p_comp.add_argument("--out", default="", help="Optional output directory")
    p_comp.set_defaults(func=_cmd_compile)

    p_pr = sub.add_parser("prompt", help="Print a structured stage prompt (use 'list' to see all)")
    p_pr.add_argument("name", help="Prompt name or 'list'")
    p_pr.add_argument("--category", default="")
    p_pr.add_argument("--anchor", default="")
    p_pr.add_argument("--proposal", default="")
    p_pr.set_defaults(func=_cmd_prompt)

    p_setup_new = sub.add_parser("setup", help="Auto-detect and configure PhyRE MCP in installed coding agents (dry-run by default)")
    p_setup_new.add_argument("--client", default="all", choices=["all", "antigravity", "claude-code", "codex", "chatgpt", "cursor", "windsurf"], help="Target agent client (chatgpt aliases codex)")
    p_setup_new.add_argument("--target-file", default="", help="Explicit JSON config file path")
    p_setup_new.add_argument("--apply", action="store_true", help="Write changes (creates timestamped .bak backup)")
    p_setup_new.add_argument("--json", action="store_true")
    p_setup_new.set_defaults(func=_cmd_setup)

    p_setup = sub.add_parser("setup-agent", help="Print raw MCP config JSON for manual setup")
    p_setup.add_argument("--client", default="Antigravity / Claude Code / Cursor", help="Target AI coding client")
    p_setup.set_defaults(func=_cmd_setup_agent)

    p_ui = sub.add_parser("ui", help="Launch local Visual Web Studio or export a self-contained HTML dashboard")
    p_ui.add_argument("project_path", help="Path to project directory or project.json")
    p_ui.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    p_ui.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    p_ui.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    p_ui.add_argument("--export-html", default="", help="Export standalone static HTML file instead of serving")
    p_ui.set_defaults(func=_cmd_ui)

    p_demo = sub.add_parser("demo", help="Launch or export the built-in synthetic 7-stage 3D Build Manual demo")
    p_demo.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    p_demo.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    p_demo.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    p_demo.add_argument("--export-html", default="", help="Export standalone static HTML demo without starting a server")
    p_demo.add_argument("--out-dir", default="", help="Persist full compiled demo workspace to this directory")
    p_demo.add_argument("--no-serve", action="store_true", help="Exit after writing --out-dir without starting the server")
    p_demo.set_defaults(func=_cmd_demo)

    p_chk = sub.add_parser("check", help="Run automated clean-room, provenance, FTO, and Red-Team compliance checks")
    p_chk.add_argument("target", nargs="?", default=".", help="Repository or project directory (default: .)")
    p_chk.add_argument("--strict", action="store_true", help="Fail if any discovered project.json has incomplete stages")
    p_chk.add_argument("--json", action="store_true", help="Emit JSON output")
    p_chk.set_defaults(func=_cmd_check)

    p_retro = sub.add_parser("retro", help="Run end-of-project self-improvement audit and update anonymized local learnings")
    p_retro.add_argument("project_path", help="Path to project directory or project.json")
    p_retro.add_argument("--learnings-file", default="", help="Optional custom path for learnings JSON")
    p_retro.add_argument("--no-save", action="store_true", help="Audit without updating local learnings store")
    p_retro.add_argument("--json", action="store_true", help="Emit JSON output")
    p_retro.set_defaults(func=_cmd_retro)

    p_mcp = sub.add_parser("mcp", help="Start the stdio JSON-RPC 2.0 MCP server")
    p_mcp.set_defaults(func=lambda _args: run_stdio_server())

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
