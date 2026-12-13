"""Unit tests for automated physical sanity checks, material catalog, and prototype build artifacts."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fixtures import make_synthetic_complete_project
from phyre.compliance import run_compliance_check
from phyre.generators import compile_project_artifacts
from phyre.materials import lookup_material
from phyre.mcp_server import dispatch_tool
from phyre.models import BOMItem, EnclosureDimensions, ValidationTest
from phyre.physics import check_battery_pack, run_physical_sanity_checks
from phyre.pipeline import init_workspace, load_project, save_project
from phyre.web_ui import build_supplier_url, discover_visual_assets, render_dashboard_html


class TestPhysicsAndMaterials(unittest.TestCase):
    def test_geometry_checker_catches_oversized_fans_and_panels(self) -> None:
        proj = make_synthetic_complete_project()
        proj.enclosure = EnclosureDimensions(width_mm=340.0, depth_mm=290.0, height_mm=470.0, wall_mm=1.2)
        proj.bom.append(
            BOMItem(
                subsystem="Air Mover",
                item="6x 140mm Brushless Fans",
                specification="24V 68 CFM each",
                proto_qty=6,
                proto_unit_usd=9.0,
                mass_prod_1k_usd=24.0,
            )
        )
        proj.bom.append(
            BOMItem(
                subsystem="Filtration",
                item="2x High-Efficiency Filter Panels",
                specification="305x406x50mm panel",
                proto_qty=2,
                proto_unit_usd=18.0,
                mass_prod_1k_usd=14.0,
            )
        )
        proj.validation_tests.append(
            ValidationTest(
                name="Airflow Test",
                target_unknown="Loaded airflow",
                test_method="Chamber test",
                pass_criteria=">= 360 CFM clean airflow",
            )
        )

        res = run_physical_sanity_checks(proj)
        self.assertFalse(res["passed"])
        checks = {i["check"] for i in res["issues"]}
        self.assertIn("fan_array_fit", checks)
        self.assertIn("geometry_fit", checks)
        self.assertIn("airflow_derating", checks)

        # Compliance check must also block geometry errors
        with tempfile.TemporaryDirectory() as tmp:
            save_project(proj, tmp)
            comp = run_compliance_check(tmp)
            self.assertFalse(comp["passed"])
            self.assertGreaterEqual(comp["project_results"][0]["physical_errors"], 2)

        # Fixing dimensions and realistic airflow clears all checks
        proj.enclosure = EnclosureDimensions(width_mm=450.0, depth_mm=340.0, height_mm=460.0, wall_mm=1.2)
        proj.validation_tests[-1].pass_criteria = ">= 250 CFM loaded airflow"
        proj.bom.append(
            BOMItem("Electronics", "External Power Adapter", "24V 2.5A (60W), 5.5x2.1mm barrel plug", 1, 14.0, 3.4)
        )
        res_fixed = run_physical_sanity_checks(proj)
        self.assertTrue(res_fixed["passed"])
        self.assertEqual(res_fixed["warning_count"], 0)

    def test_material_catalog_and_new_mcp_tools_and_build_files(self) -> None:
        al = lookup_material("aluminum")
        self.assertEqual(len(al), 1)
        self.assertGreater(al[0]["usd_per_kg"], 0)
        self.assertGreaterEqual(len(lookup_material("")), 10)

        with tempfile.TemporaryDirectory() as tmp:
            init_workspace(category="air cleaner", directory=tmp, target_product_name="TestUnit")
            m_res = dispatch_tool(
                "phyre_set_materials_and_physics",
                {
                    "project_path": tmp,
                    "raw_materials": [{"material": "Aluminum sheet", "mass_kg": 3.0, "unit_cost_usd_per_kg": 3.4}],
                    "consumable_raw_cost_usd": 5.0,
                    "physics_limits": ["Power scales with cube of flow rate."],
                },
            )
            self.assertEqual(m_res["raw_materials_count"], 1)

            e_res = dispatch_tool(
                "phyre_set_enclosure_and_firmware",
                {
                    "project_path": tmp,
                    "width_mm": 450.0,
                    "depth_mm": 340.0,
                    "height_mm": 460.0,
                    "wall_mm": 1.2,
                    "firmware_state_machine": ["IDLE: Fans off.", "ACTIVE: Sensor-controlled speed."],
                },
            )
            self.assertTrue(e_res["physical_sanity"]["passed"])

            proj = make_synthetic_complete_project()
            artifacts = compile_project_artifacts(proj, tmp)
            self.assertTrue(Path(artifacts["wiring_guide_csv"]).is_file())
            self.assertTrue(Path(artifacts["firmware_starter_cpp"]).is_file())
            self.assertIn("enum class SystemState", Path(artifacts["firmware_starter_cpp"]).read_text(encoding="utf-8"))
            dash_html = Path(artifacts["dashboard_html"]).read_text(encoding="utf-8")
            self.assertIn("Build Manual", dash_html)
            self.assertIn("Engineering Proof", dash_html)
            self.assertIn("Parts &amp; tools before you start", dash_html)
            self.assertIn("Studio 3D", dash_html)
            self.assertIn("Exploded 3D", dash_html)
            self.assertIn("X-Ray", dash_html)
            self.assertIn("Measure on your desk", dash_html)
            self.assertNotIn("Copy prompt", dash_html)
            self.assertNotIn("Automated agent", dash_html)
            self.assertNotIn("Stage parts order", dash_html)
            self.assertNotIn("/api/action", dash_html)

            # Verify automatic discovery of agent-generated studio renders in workspace/renders/
            renders_dir = Path(tmp) / "renders"
            renders_dir.mkdir(exist_ok=True)
            (renders_dir / "concept_render.png").write_bytes(b"png-placeholder")
            (renders_dir / "exploded_render.jpg").write_bytes(b"jpg-placeholder")
            discovered = discover_visual_assets(Path(tmp), url_prefix="/assets/test/")
            self.assertEqual(discovered["concept_render"], "/assets/test/renders/concept_render.png")
            self.assertEqual(discovered["exploded_render"], "/assets/test/renders/exploded_render.jpg")
            rendered_with_assets = render_dashboard_html(proj, workspace=Path(tmp))
            self.assertIn("renders/concept_render.png", rendered_with_assets)
            self.assertIn("renders/exploded_render.jpg", rendered_with_assets)

            # Verify direct supplier URLs
            self.assertIn("digikey.com", build_supplier_url("Sensor", "3.3V", "DigiKey"))
            self.assertIn("mcmaster.com", build_supplier_url("Gasket", "EPDM", "McMaster-Carr"))
            self.assertIn("sendcutsend.com", build_supplier_url("Frame", "1mm", "SendCutSend"))

    def test_injection_molding_dfm_only_applies_to_mass_production(self) -> None:
        molding_checks = (
            "injection_molding_wall_thickness",
            "injection_molding_draft_angle",
            "injection_molding_tooling_amortization",
        )

        # Personal and small-batch builds are exempt even with out-of-window walls and no notes.
        for goal in ("personal", "small_batch"):
            proj = make_synthetic_complete_project()
            proj.build_goal = goal
            proj.enclosure = EnclosureDimensions(
                width_mm=200.0, depth_mm=350.0, height_mm=360.0, wall_mm=0.9, notes=""
            )
            checks = {i["check"] for i in run_physical_sanity_checks(proj)["issues"]}
            for name in molding_checks:
                self.assertNotIn(name, checks)

        # Mass production flags thin walls plus missing draft and tooling-amortization notes.
        proj = make_synthetic_complete_project()
        proj.build_goal = "mass_production"
        proj.enclosure = EnclosureDimensions(
            width_mm=200.0, depth_mm=350.0, height_mm=360.0, wall_mm=0.9, notes="Glossy cosmetic shell."
        )
        checks = {i["check"] for i in run_physical_sanity_checks(proj)["issues"]}
        for name in molding_checks:
            self.assertIn(name, checks)

        # Thick walls flag sink-mark/cycle-time risk while complete notes clear the note checks.
        proj.enclosure = EnclosureDimensions(
            width_mm=200.0,
            depth_mm=350.0,
            height_mm=360.0,
            wall_mm=5.0,
            notes="1.5 degree draft angles; tooling cost amortized over 25,000 units.",
        )
        molding = [
            i
            for i in run_physical_sanity_checks(proj)["issues"]
            if i["check"].startswith("injection_molding")
        ]
        self.assertEqual([i["check"] for i in molding], ["injection_molding_wall_thickness"])
        self.assertIn("sink", molding[0]["message"].lower())

        # Wall thickness inside the molding window with explicit notes passes cleanly.
        proj.enclosure = EnclosureDimensions(
            width_mm=200.0,
            depth_mm=350.0,
            height_mm=360.0,
            wall_mm=2.5,
            notes="1.5 degree draft angles; tooling cost amortized over 25,000 units.",
        )
        molding = [
            i
            for i in run_physical_sanity_checks(proj)["issues"]
            if i["check"].startswith("injection_molding")
        ]
        self.assertEqual(molding, [])

        # Missing/None notes should warn cleanly rather than raising AttributeError.
        proj.enclosure = EnclosureDimensions(
            width_mm=200.0, depth_mm=350.0, height_mm=360.0, wall_mm=2.5, notes=None  # type: ignore[arg-type]
        )
        molding = [
            i["check"]
            for i in run_physical_sanity_checks(proj)["issues"]
            if i["check"].startswith("injection_molding")
        ]
        self.assertEqual(
            molding,
            ["injection_molding_draft_angle", "injection_molding_tooling_amortization"],
        )

    def test_build_goal_modes_tailor_analysis_and_manual(self) -> None:
        from phyre.analysis import run_full_analysis

        with tempfile.TemporaryDirectory() as tmp:
            # Invalid build goal raises ValueError
            with self.assertRaises(ValueError):
                init_workspace(category="air cleaner", directory=tmp, build_goal="invalid_mode")

            # Verify personal, small_batch, and mass_production primary cost & labels
            for goal, expected_label, expected_cost_label in (
                ("personal", "Personal build (1 unit)", "Prototype parts"),
                ("small_batch", "Small batch (100–1,000 units)", "Estimated landed at 1,000"),
                ("mass_production", "Factory scale (10,000+ units)", "Factory parts at 10,000"),
            ):
                proj = make_synthetic_complete_project()
                proj.build_goal = goal
                proj.design_language = "Matte warm-stone folded aluminum with charcoal louvers"
                rep = run_full_analysis(proj)
                self.assertEqual(rep["build_goal"]["goal"], goal)
                self.assertEqual(rep["build_goal"]["label"], expected_label)
                self.assertEqual(rep["build_goal"]["primary_cost_label"], expected_cost_label)
                self.assertGreater(rep["build_goal"]["primary_cost_usd"], 0)
                html_out = render_dashboard_html(proj)
                self.assertIn(expected_label, html_out)
                self.assertIn("Matte warm-stone folded aluminum", html_out)

            # Verify MCP init + enclosure update round-trip for build_goal
            mcp_dir = Path(tmp) / "mcp_goal_test"
            init_res = dispatch_tool(
                "phyre_init_project",
                {
                    "category": "desk fan",
                    "directory": str(mcp_dir),
                    "build_goal": "personal",
                    "design_language": "Brushed aluminum desktop cube",
                },
            )
            self.assertEqual(init_res["build_goal"], "personal")
            upd_res = dispatch_tool(
                "phyre_set_enclosure_and_firmware",
                {
                    "project_path": str(mcp_dir),
                    "build_goal": "mass_production",
                    "design_language": "Sculpted matte ABS shell",
                },
            )
            self.assertEqual(upd_res["build_goal"], "mass_production")
            self.assertEqual(upd_res["design_language"], "Sculpted matte ABS shell")

    def test_water_physics_pin_mapped_firmware_cad_and_self_improvement_loop(self) -> None:
        import ast
        from phyre.generators import (
            build_wiring_rows,
            render_cad_starter_script,
            render_firmware_starter_cpp,
        )
        from phyre.retrospective import load_learnings, run_retrospective

        proj = make_synthetic_complete_project()
        proj.category = "countertop reverse osmosis water purifier"
        proj.enclosure = EnclosureDimensions(width_mm=210.0, depth_mm=360.0, height_mm=370.0, wall_mm=1.5)
        proj.firmware_state_machine = [
            "IDLE: Confirm vessel seated.",
            "FILTRATION_FILL: Run booster pump until full.",
            "AUTO_FLUSH: Open flush solenoid for 15 seconds.",
            "SAFETY_LOCKOUT: Cut all actuators on leak.",
        ]
        proj.bom = [
            BOMItem("Fluidics", "24V 75GPD Diaphragm Pump", "24V 1.5A (36W) 75 PSI", 1, 24.0, 12.0, 9.0, "OEM", part_number="SYNTH-PUMP-75", order_url="https://example.com/pump"),
            BOMItem("Fluidics", "24V Auto-Flush Solenoid Valve", "24V (6W) normally closed", 1, 12.0, 4.5, 3.2, "DigiKey", part_number="SYNTH-SOL-24", order_url="https://example.com/sol"),
            BOMItem("Fluidics", "Silicone Tubing & Fittings", "Food-grade 1/4-in tube", 1, 10.0, 3.0, 2.0, "McMaster-Carr", part_number="SYNTH-TUBE-04", order_url="https://example.com/tube"),
            BOMItem("Electronics", "Controller + 24V Pump/Solenoid Driver Board (ESP32)", "2-layer board", 1, 28.0, 8.0, 5.5, "JLCPCB", part_number="SYNTH-MCU-1", order_url="https://example.com/mcu"),
            BOMItem("Electronics", "External 24V 3A (72W) Power Adapter", "24V 72W UL Class II, 5.5x2.1mm barrel plug", 1, 16.0, 4.5, 3.5, "DigiKey", part_number="SYNTH-PSU-72", order_url="https://example.com/psu"),
            BOMItem("Sensors", "Optical Vessel & Conductivity Sensors", "3.3V digital + analog", 1, 18.0, 6.0, 4.0, "DigiKey", part_number="SYNTH-SEN-1", order_url="https://example.com/sen"),
            BOMItem("Vessel", "1.8 L Borosilicate Carafe", "1.8 L clean carafe", 1, 20.0, 7.0, 5.0, "OEM", part_number="SYNTH-CARAFE-18", order_url="https://example.com/carafe"),
            BOMItem("Vessel", "3.6 L Dual-Chamber Rear Tank", "3.6 L feed/reject tank", 1, 25.0, 8.0, 5.0, "OEM", part_number="SYNTH-TANK-36", order_url="https://example.com/tank"),
        ]
        proj.validation_tests = [
            ValidationTest("Fill Speed", "Permeate flux", "Time 1.8 L fill", "<= 10 minutes per 1.8 L"),
        ]

        # 1. Physics checks pass on valid power budget (47W <= 72W), volume packing (5.4L / 27L), and fill time (9.1 min <= 10 min)
        res_ok = run_physical_sanity_checks(proj)
        self.assertTrue(res_ok["passed"])
        self.assertEqual(res_ok["warning_count"], 0)
        self.assertEqual(res_ok["sourcing_readiness"]["ready_pct"], 100.0)

        # 2. Catch overloaded power supply, impossible fill time, and tank volume overflow
        proj_bad = make_synthetic_complete_project()
        proj_bad.category = "countertop water purifier"
        proj_bad.enclosure = EnclosureDimensions(width_mm=150.0, depth_mm=150.0, height_mm=250.0, wall_mm=2.0)
        proj_bad.bom = [
            BOMItem("Fluidics", "24V 75GPD Pump", "24V (50W)", 1, 24.0, 12.0),
            BOMItem("Electronics", "Small Power Adapter", "24V (30W)", 1, 10.0, 3.0),
            BOMItem("Vessel", "5.0 L Tank + 1.8 L Carafe", "5.0 L total", 1, 20.0, 7.0),
        ]
        proj_bad.validation_tests = [
            ValidationTest("Unrealistic Fill", "Flux", "Timer", "<= 2 minutes for 1.8 L"),
        ]
        res_bad = run_physical_sanity_checks(proj_bad)
        self.assertFalse(res_bad["passed"])
        bad_checks = {i["check"] for i in res_bad["issues"]}
        self.assertIn("power_budget", bad_checks)
        self.assertIn("volume_packing", bad_checks)
        self.assertIn("hydraulic_fill_time", bad_checks)

        # 3. Wiring classifies controller board properly, excludes passive tubing, and assigns real GPIO pins
        wiring = build_wiring_rows(proj)
        by_comp = {r["component"]: r for r in wiring}
        self.assertNotIn("Silicone Tubing & Fittings", by_comp)
        self.assertEqual(by_comp["Controller + 24V Pump/Solenoid Driver Board (ESP32)"]["role"], "controller")
        self.assertIn("GPIO", by_comp["24V 75GPD Diaphragm Pump"]["pin"])

        # 4. Firmware contains project-specific states & pins; CAD generates valid water dispenser archetype
        fw = render_firmware_starter_cpp(proj)
        self.assertIn("FILTRATION_FILL", fw)
        self.assertIn("AUTO_FLUSH", fw)
        self.assertIn("SAFETY_LOCKOUT", fw)
        self.assertIn("15000UL", fw)

        cad = render_cad_starter_script(proj)
        ast.parse(cad)
        self.assertIn("water_dispenser_enclosure", cad)
        self.assertIn("alcove_cut", cad)

        # 5. End-of-run retrospective audits engine gaps and persists anonymized cross-run learnings
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "water_ws"
            learnings_file = Path(tmp) / "learnings.json"
            save_project(proj, ws)
            # Add an unclassified mystery component to trigger learning hint capture
            proj.bom.append(BOMItem("Aux", "Quantum Flux Capacitor Module", "5V mystery bus", 1, 5.0, 2.0))
            save_project(proj, ws)

            retro = dispatch_tool(
                "phyre_run_retrospective",
                {"project_path": str(ws), "learnings_path": str(learnings_file)},
            )
            self.assertEqual(retro["domain"], "water")
            self.assertGreaterEqual(retro["engine_gap_count"], 1)
            self.assertTrue((ws / "ENGINE_IMPROVEMENTS.md").is_file())
            learned = load_learnings(learnings_file)
            self.assertEqual(learned["runs_completed"], 1)
            self.assertIn("quantum", learned["learned_wiring_hints"])

    def test_strict_direct_url_validation_and_ikea_modular_subassemblies(self) -> None:
        from phyre.physics import is_direct_product_url

        self.assertTrue(is_direct_product_url("https://www.digikey.com/en/products/detail/mean-well/GST60A24/7705193"))
        self.assertFalse(is_direct_product_url("https://www.google.com/search?tbm=shop&q=pump"))
        self.assertFalse(is_direct_product_url("https://www.amazon.com/s?k=carafe"))
        self.assertFalse(is_direct_product_url("https://www.digikey.com/en/products/result?keywords=sensor"))
        self.assertFalse(is_direct_product_url("https://jlcpcb.com/"))

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "mod_ws"
            proj = make_synthetic_complete_project()
            proj.bom = [
                BOMItem("Fluidics", "24V Booster Pump", "24V 36W", 1, 40.0, 14.0, part_code="P01", part_number="SYNTH-P1", order_url="https://example.com/products/pump-1", acquisition_type="off_the_shelf"),
                BOMItem("Mechanical", "Custom Aluminum Frame", "1.5 mm bent", 1, 80.0, 22.0, part_code="C01", acquisition_type="custom_fabricated"),
            ]
            save_project(proj, ws)
            mod_res = dispatch_tool(
                "phyre_record_assembly_module",
                {
                    "project_path": str(ws),
                    "module_id": "M1",
                    "title": "Base Pump Deck",
                    "outcome_label": "Completed Base Pump Deck",
                    "estimated_minutes": 15,
                    "parts_used": ["P01 x1", "C01 x1"],
                    "steps": [
                        {
                            "step_number": 1,
                            "title": "Bolt pump to base",
                            "action": "Fasten pump on four soft silicone mounts.",
                            "parts_used": ["P01 x1"],
                            "zoom_detail": "Compress silicone feet 1 mm only.",
                            "dont_do": "Do not over-tighten bolts rigid against metal.",
                            "check_before_next": "Pump flexes slightly under thumb pressure.",
                        }
                    ],
                },
            )
            self.assertEqual(mod_res["recorded_module"], "M1")
            reloaded = load_project(ws)
            self.assertEqual(len(reloaded.assembly_modules), 1)
            (ws / "renders").mkdir(exist_ok=True)
            (ws / "renders" / "module_M1.png").write_bytes(b"png-ikea-m1")
            html_out = render_dashboard_html(reloaded, workspace=ws)
            self.assertIn("Buy off-the-shelf", html_out)
            self.assertIn("Fabricate from project files", html_out)
            self.assertIn("Base Pump Deck", html_out)
            self.assertIn("renders/module_M1.png", html_out)
            self.assertIn("Do not over-tighten bolts rigid against metal.", html_out)

    def test_interface_mating_and_code_compilation_verification(self) -> None:
        from phyre.models import AssemblyModule, AssemblyStep
        from phyre.verification import (
            verify_cad_script,
            verify_firmware_cpp,
            verify_generated_artifacts,
        )

        # 1. Voltage mismatch (12V motor + 24VAC valve on 24V DC supply) and fluid port mismatch
        proj = make_synthetic_complete_project()
        proj.bom = [
            BOMItem("Electronics", "External Power Adapter", "24V 3A (72W) DC desktop supply", 1, 20.0, 6.0, part_code="P01"),
            BOMItem("Fluidics", "Booster Pump", "12V 24W diaphragm pump with 3/8-in ports", 1, 35.0, 12.0, part_code="P02"),
            BOMItem(
                "Fluidics",
                "Flush Solenoid Valve",
                "24V (6W) solenoid with 1/4-in quick-connect",
                1,
                18.0,
                5.0,
                part_code="P03",
                order_url="https://example.com/products/solenoid-valve-24vac",
            ),
            BOMItem("Fluidics", "Food-Grade Tubing", "1/4-in OD polyethylene tubing", 1, 8.0, 2.0, part_code="P04"),
        ]
        proj.assembly_modules = [
            AssemblyModule(
                module_id="M1",
                title="Base Deck",
                outcome_label="Base ready",
                parts_used=["P01 x1", "P02 x1", "P99 x1"],
                input_modules=["M9"],
                steps=[
                    AssemblyStep(
                        step_number=1,
                        title="Mount pump with M4 screws",
                        action="Bolt P02 using four M4 screws and standoffs.",
                        parts_used=["P02 x1"],
                    )
                ],
            )
        ]

        res = run_physical_sanity_checks(proj)
        self.assertFalse(res["passed"])
        checks = {i["check"] for i in res["issues"]}
        self.assertIn("voltage_interface_match", checks)
        self.assertIn("fluid_port_interface_match", checks)
        self.assertIn("module_part_reference_integrity", checks)
        self.assertIn("fastener_completeness", checks)

        # 2. Aligning voltages, ports, part references, and fasteners clears all mating issues
        proj.bom = [
            BOMItem("Electronics", "External Power Adapter", "24V 3A (72W) DC desktop supply, 5.5x2.1mm barrel plug", 1, 20.0, 6.0, part_code="P01"),
            BOMItem("Fluidics", "Booster Pump", "24V 24W DC diaphragm pump with 1/4-in ports", 1, 35.0, 12.0, part_code="P02"),
            BOMItem(
                "Fluidics",
                "Flush Solenoid Valve",
                "24V DC (6W) solenoid with 1/4-in quick-connect",
                1,
                18.0,
                5.0,
                part_code="P03",
                order_url="https://example.com/products/solenoid-valve-24vdc",
            ),
            BOMItem("Fluidics", "Food-Grade Tubing", "1/4-in OD polyethylene tubing", 1, 8.0, 2.0, part_code="P04"),
            BOMItem("Mechanical", "Stainless M4 Fastener & Standoff Kit", "M4 screws, nuts, and silicone grommets", 1, 6.0, 1.5, part_code="P05"),
        ]
        proj.assembly_modules = [
            AssemblyModule(
                module_id="M1",
                title="Base Deck",
                outcome_label="Base ready",
                parts_used=["P01 x1", "P02 x1", "P03 x1", "P04 x1", "P05 x1"],
                steps=[
                    AssemblyStep(
                        step_number=1,
                        title="Mount pump with M4 screws",
                        action="Bolt P02 using four M4 screws from P05.",
                        parts_used=["P02 x1", "P05 x1"],
                    )
                ],
            )
        ]
        res_ok = run_physical_sanity_checks(proj)
        self.assertTrue(res_ok["passed"], res_ok["issues"])
        self.assertEqual(res_ok["warning_count"], 0, res_ok["issues"])

        # 3. Generated CAD and C++ firmware compile verification (valid + invalid cases)
        verif = verify_generated_artifacts(proj)
        self.assertTrue(verif["passed"], verif)
        self.assertTrue(verif["cad_script"]["passed"])
        self.assertTrue(verif["firmware_cpp"]["passed"])

        bad_cad = verify_cad_script("def build_chassis(:\n    pass\n", run_cadquery=False)
        self.assertFalse(bad_cad["passed"])
        self.assertTrue(bad_cad["errors"])

        bad_fw = verify_firmware_cpp("#include <Arduino.h>\nvoid setup() { int x = ; }\nvoid loop() {}\n")
        self.assertFalse(bad_fw["passed"])
        self.assertTrue(bad_fw["errors"])

    def test_rotary_mechanical_domain_wiring_and_cad_archetype(self) -> None:
        from phyre.generators import build_wiring_rows, render_cad_starter_script
        from phyre.retrospective import audit_engine_gaps
        from phyre.verification import verify_generated_artifacts

        proj = make_synthetic_complete_project()
        proj.category = "single-dose 64mm flat-burr rotary mill"
        proj.target_product_name = "SynthMill-64"
        proj.enclosure = EnclosureDimensions(width_mm=120.0, depth_mm=240.0, height_mm=305.0, wall_mm=3.0)
        proj.bom = [
            BOMItem("Drivetrain", "24V 200W Brushless Motor", "24V DC (200W) 1500 RPM", 1, 120.0, 45.0, part_code="P01", part_number="SYN-MTR", order_url="https://example.com/products/motor-24v"),
            BOMItem("Grind Chamber", "64mm Hardened Steel Burrs", "64 mm flat burr pair", 1, 65.0, 18.0, part_code="P02", part_number="SYN-BURR", order_url="https://example.com/products/burrs-64"),
            BOMItem("Mechanical", "6202-2RS Sealed Ball Bearings", "15x35x11 mm sealed bearings", 2, 7.0, 2.0, part_code="P03", part_number="SYN-BRG", order_url="https://example.com/products/bearing-6202"),
            BOMItem("Mechanical", "Metric Screw & Standoff Kit", "M4 screws for motor and burr mounting", 1, 9.0, 1.5, part_code="P04", part_number="SYN-SCR", order_url="https://example.com/products/screws-m4"),
            BOMItem("Electronics", "24V 280W Desktop Power Brick", "24V DC 280W UL Class II supply", 1, 85.0, 22.0, part_code="P05", part_number="SYN-PSU", order_url="https://example.com/products/psu-280"),
            BOMItem("Electronics", "5V Step-Down Voltage Regulator", "24V to 5V 5A buck converter", 1, 20.0, 3.0, part_code="P06", part_number="SYN-REG", order_url="https://example.com/products/reg-5v"),
            BOMItem("Electronics", "ESP32-S3 Controller Board", "Dual-core 3.3V microcontroller", 1, 15.0, 3.5, part_code="P07", part_number="SYN-MCU", order_url="https://example.com/products/esp32"),
            BOMItem("Sensors", "Hopper Lid Safety Interlock Switch", "Snap-action microswitch cuts motor on lid open", 1, 3.0, 0.6, part_code="P08", part_number="SYN-SW", order_url="https://example.com/products/switch"),
            BOMItem("Grind Chamber", "Machined Burr Carrier & Brass Dial Collar", "CNC rotary carrier with micrometer dial collar", 1, 90.0, 22.0, part_code="C01", acquisition_type="custom_fabricated"),
        ]

        wiring = build_wiring_rows(proj)
        by_name = {r["component"]: r for r in wiring}
        # Passive mechanical parts must NOT leak into electrical wiring
        self.assertNotIn("64mm Hardened Steel Burrs", by_name)
        self.assertNotIn("6202-2RS Sealed Ball Bearings", by_name)
        self.assertNotIn("Metric Screw & Standoff Kit", by_name)
        self.assertNotIn("Machined Burr Carrier & Brass Dial Collar", by_name)
        # Active electrical parts must classify cleanly
        self.assertEqual(by_name["5V Step-Down Voltage Regulator"]["role"], "power")
        self.assertEqual(by_name["Hopper Lid Safety Interlock Switch"]["role"], "sensor")
        self.assertEqual(by_name["24V 200W Brushless Motor"]["role"], "actuator")

        cad_src = render_cad_starter_script(proj)
        self.assertIn("rotary_grinder_enclosure", cad_src)
        verif = verify_generated_artifacts(proj)
        self.assertTrue(verif["passed"], verif)
        self.assertEqual(verif["firmware_cpp"]["warnings"], [])

        audit = audit_engine_gaps(proj)
        self.assertEqual(audit["domain"], "rotary_mechanical")
        gap_ids = {g["id"] for g in audit["gaps"]}
        self.assertNotIn("wiring_unclassified_components", gap_ids)
        self.assertNotIn("cad_generic_fallback_rotary_mechanical", gap_ids)

    def test_root_cause_gates_shaft_bore_power_plug_stackup_and_mcu_pins(self) -> None:
        from phyre.generators import render_firmware_starter_cpp
        from phyre.verification import verify_firmware_cpp, verify_generated_artifacts

        # 1. Catch 14mm shaft vs 6202 (15mm bore), 6-pin Molex brick with no mate, and tight axial stackup
        proj = make_synthetic_complete_project()
        proj.category = "single-dose 64mm flat-burr rotary mill"
        proj.enclosure = EnclosureDimensions(width_mm=120.0, depth_mm=240.0, height_mm=305.0, wall_mm=3.0)
        proj.bom = [
            BOMItem(
                "Drivetrain",
                "24V 200W Integrated Brushless Motor",
                "86x86x168mm body, 14 mm shaft, 24V DC (200W)",
                1,
                125.0,
                48.0,
                part_code="P01",
            ),
            BOMItem(
                "Mechanical",
                "6202-2RS Deep-Groove Ball Bearings",
                "6202-2RS sealed bearings (pair)",
                2,
                7.5,
                2.5,
                part_code="P02",
            ),
            BOMItem("Grind Chamber", "64mm Flat Steel Burrs", "64 mm burr pair", 1, 65.0, 18.0, part_code="P03"),
            BOMItem(
                "Electronics",
                "24V 280W Desktop Power Brick",
                "UL Class II 24V DC 280W desktop supply",
                1,
                89.0,
                24.0,
                part_number="SYN-280A24-C6P",
                part_code="P04",
            ),
            BOMItem(
                "Electronics",
                "ESP32-S3 Microcontroller Board",
                "ESP32-S3-N8R8 octal memory controller",
                1,
                15.0,
                3.8,
                part_code="P05",
            ),
            BOMItem(
                "Sensors",
                "Lid Safety Interlock Microswitch",
                "Snap-action microswitch safety interlock",
                1,
                2.5,
                0.6,
                part_code="P06",
            ),
        ]

        res = run_physical_sanity_checks(proj)
        self.assertFalse(res["passed"])
        checks = {i["check"] for i in res["issues"]}
        self.assertIn("shaft_bearing_interface_match", checks)
        self.assertIn("power_connector_interface_match", checks)
        self.assertIn("axial_stackup_clearance", checks)

        # 2. Verify ESP32-S3 firmware generator assigns ONLY safe non-PSRAM pins and passes pin-safety gate
        fw = render_firmware_starter_cpp(proj)
        verif = verify_generated_artifacts(proj)
        self.assertTrue(verif["passed"], verif)
        self.assertEqual(verif["firmware_cpp"]["mcu_family"], "esp32_s3")
        self.assertNotIn("= 34;", fw)

        # 3. Verify pin-safety gate actively blocks unsafe ESP32-S3 PSRAM pins & ESP32 pull-up-less pins
        unsafe_s3 = verify_firmware_cpp(
            "#include <Arduino.h>\nenum class SystemState { IDLE };\n"
            "constexpr int PIN_SW = 34;\nvoid setup() { pinMode(PIN_SW, INPUT_PULLUP); }\nvoid loop() {}\n",
            run_compiler=False,
            mcu_family="esp32_s3",
        )
        self.assertFalse(unsafe_s3["passed"])
        self.assertTrue(any("GPIO 34" in e for e in unsafe_s3["errors"]))

        unsafe_esp32 = verify_firmware_cpp(
            "#include <Arduino.h>\nenum class SystemState { IDLE };\n"
            "constexpr int PIN_SW = 35;\nvoid setup() { pinMode(PIN_SW, INPUT_PULLUP); }\nvoid loop() {}\n",
            run_compiler=False,
            mcu_family="esp32",
        )
        self.assertFalse(unsafe_esp32["passed"])
        self.assertTrue(any("pull-up" in e.lower() for e in unsafe_esp32["errors"]))

        # 4. Adding coupling + 6-pin Molex receptacle + extending enclosure depth clears all mechanical/connector gates
        proj.enclosure = EnclosureDimensions(width_mm=120.0, depth_mm=280.0, height_mm=305.0, wall_mm=3.0)
        proj.bom.append(
            BOMItem("Drivetrain", "14mm-to-15mm Zero-Backlash Shaft Coupling & Spindle Shaft", "Flexible jaw coupler + 15 mm spindle", 1, 22.0, 6.0, part_code="P07")
        )
        proj.bom.append(
            BOMItem("Electronics", "Carrier Board with 6-Pin Molex Mini-Fit Receptacle", "Mates with C6P 6-pin Molex power brick + 5V buck", 1, 24.0, 5.0, part_code="C01", acquisition_type="custom_fabricated")
        )
        res_ok = run_physical_sanity_checks(proj)
        self.assertTrue(res_ok["passed"], res_ok["issues"])
        self.assertEqual(res_ok["warning_count"], 0, res_ok["issues"])

    def test_fan_array_3d_box_hub_power_wiring_classifiers_and_materials_all(self) -> None:
        from phyre.cli import main as cli_main
        from phyre.generators import build_wiring_rows

        proj = make_synthetic_complete_project()
        proj.category = "residential room air cleaner"
        proj.enclosure = EnclosureDimensions(width_mm=430.0, depth_mm=430.0, height_mm=440.0, wall_mm=3.0)
        proj.bom = [
            BOMItem("Power", "External 12V 60W Desktop Power Adapter", "12V DC, 5.0A (60W), UL Class II, 5.5x2.1mm barrel plug", 1, 20.0, 6.0, part_code="P01"),
            BOMItem("Power", "Barrel Jack to Screw Terminal Adapter", "5.5x2.1mm barrel jack receptacle, 12V DC 5.0A", 1, 2.0, 0.5, part_code="P02"),
            BOMItem("Power", "12V-to-5V Step-Down Buck Regulator", "5V DC 1.0A regulated logic output", 1, 10.0, 2.5, part_code="P03"),
            BOMItem("Electronics", "ESP32-S3-N8R8 Microcontroller Board", "ESP32-S3-N8R8 silicon, 5V input, 3.3V logic", 1, 15.0, 4.0, part_code="P04"),
            BOMItem("Electronics", "8-Channel 12V PWM Distribution Hub & Switch Board", "12V DC power bus up to 54W (4.5A) with polyfuse protection", 1, 25.0, 5.0, part_code="P05"),
            BOMItem("Air Mover", "140mm High-Static-Pressure PWM Axial Fan", "4x 140mm array (140x140x27mm each), 12V DC, 0.35A (4.2W), 95 CFM, 38 dBA", 4, 16.0, 6.0, part_code="P06"),
            BOMItem("Safety", "140mm Metal Wire Finger Guard", "140x140x6mm welded steel wire finger guard", 4, 8.0, 2.0, part_code="P07"),
            BOMItem("Filtration", "Pleated Filter Panel", "394x394x44mm filter panel (414x414x3mm frame bay)", 2, 17.0, 5.0, part_code="P08"),
        ]
        proj.firmware_state_machine = ["IDLE: fans off", "RUN: closed-loop PWM", "FAULT_LOCKOUT: kill fans"]

        # 1. 3D box strings (140x140x27mm, 414x414x3mm) must NOT trigger fake fan_array_fit counts,
        #    and the 54W pass-through distribution hub must NOT double-count as active load watts.
        res = run_physical_sanity_checks(proj)
        self.assertTrue(res["passed"], res["issues"])
        checks = {i["check"] for i in res["issues"]}
        self.assertNotIn("fan_array_fit", checks)
        self.assertNotIn("power_budget", checks)
        self.assertNotIn("ohm_current_budget", checks)
        self.assertNotIn("connector_ampacity_exceeded", checks)
        et = res["universal_engineering"]["electrical_and_thermal"]
        self.assertLess(et["estimated_load_watts"], 30.0)

        # 2. Wiring classifier: High-Static-Pressure Fan -> actuator (not sensor),
        #    Distribution Hub & Switch Board -> controller/switch stage (not Check Part Sheet),
        #    Metal Wire Finger Guard -> skipped as passive hardware.
        rows = build_wiring_rows(proj)
        by_name = {r["component"]: r for r in rows}
        self.assertEqual(by_name["140mm High-Static-Pressure PWM Axial Fan"]["role"], "actuator")
        self.assertEqual(by_name["8-Channel 12V PWM Distribution Hub & Switch Board"]["role"], "controller")
        self.assertNotEqual(by_name["8-Channel 12V PWM Distribution Hub & Switch Board"]["pin"], "TBD")
        self.assertNotIn("140mm Metal Wire Finger Guard", by_name)

        # 3. `phyre materials --all` CLI flag succeeds cleanly
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli_main(["materials", "--all"])
        self.assertEqual(rc, 0)
        self.assertIn("aluminum", buf.getvalue().lower())
    def test_battery_pack_energy_density_c_rate_and_protection(self) -> None:
        from phyre.models import FMEAItem, InterfaceContract

        def battery_project(pack_spec, motor_spec, pack_item="Li-ion Battery Pack 4S", contracts=None, fmea=None):
            proj = make_synthetic_complete_project()
            proj.category = "cordless power tool"
            proj.enclosure = EnclosureDimensions(width_mm=300.0, depth_mm=250.0, height_mm=250.0, wall_mm=2.0)
            proj.bom = [
                BOMItem("Power", pack_item, pack_spec, 1, 85.0, 32.0, part_code="P01", part_number="SYN-BAT-1", order_url="https://example.com/products/battery-pack-1"),
                BOMItem("Drivetrain", "Brushless Motor", motor_spec, 1, 60.0, 22.0, part_code="P02", part_number="SYN-MTR-1", order_url="https://example.com/products/motor-1"),
            ]
            proj.interface_contracts = contracts or []
            proj.fmea_items = fmea or []
            return proj

        def battery_issues(proj, check_name):
            return [i for i in check_battery_pack(proj) if i["check"] == check_name]

        # 1. Passing Li-ion pack: 197 Wh/kg, 423 Wh/L, required 0.71C vs 2C rating.
        # BMS/thermal cutoff evidence lives only in the interface contract and FMEA safeguard.
        passing = battery_project(
            "14.8V nominal, 10Ah, 148Wh, 0.75 kg, 100x70x50mm pack, continuous discharge 2C (20A)",
            "14.8V DC (100W) brushless motor",
            contracts=[
                InterfaceContract(
                    interface_id="IF-BAT-1",
                    domain="electrical_power",
                    source_part="P01",
                    target_part="P02",
                    source_spec="14.8V DC pack with BMS and thermal cutoff protection",
                    target_spec="14.8V DC motor input",
                    max_rating=20.0,
                    operating_value=6.8,
                    unit="A",
                    safety_factor_min=1.25,
                )
            ],
            fmea=[
                FMEAItem(
                    failure_mode="Battery thermal runaway",
                    effect="Pack overheating hazard",
                    cause="Short circuit or overcharge",
                    severity=9,
                    occurrence=2,
                    detection=3,
                    hardware_safeguard="BMS thermal cutoff, cell fuse, and NTC thermistor monitoring",
                    verification_test="Thermal cutoff bench test",
                )
            ],
        )
        res_ok = run_physical_sanity_checks(passing)
        self.assertTrue(res_ok["passed"], res_ok["issues"])
        self.assertEqual(res_ok["warning_count"], 0, res_ok["issues"])
        self.assertEqual(len(res_ok["battery_pack"]), 1)
        pack = res_ok["battery_pack"][0]
        self.assertEqual(pack["chemistry"], "li_ion")
        self.assertAlmostEqual(pack["wh_per_kg"], 197.3, places=1)
        self.assertAlmostEqual(pack["wh_per_l"], 422.9, places=1)
        self.assertEqual(pack["declared_continuous_c"], 2.0)
        self.assertAlmostEqual(pack["required_continuous_c"], 0.71, places=2)
        self.assertTrue(pack["protection_present"])

        # 2. Passing LiFePO4 pack with the discharge rating stated in amps (40A / 20Ah = 2C)
        lfp_passing = battery_project(
            "12.8V nominal, 20Ah, 256Wh, 1.9 kg, 150x100x80mm pack, continuous discharge current 40A, BMS protection board fitted",
            "12.8V DC (128W) brushless motor",
            pack_item="LiFePO4 Battery Pack",
        )
        res_lfp = run_physical_sanity_checks(lfp_passing)
        self.assertTrue(res_lfp["passed"], res_lfp["issues"])
        self.assertEqual(res_lfp["battery_pack"][0]["chemistry"], "lifepo4")
        self.assertEqual(res_lfp["battery_pack"][0]["declared_continuous_c"], 2.0)
        self.assertAlmostEqual(res_lfp["battery_pack"][0]["wh_per_kg"], 134.7, places=1)

        # 3. Failing energy density: computed 370 Wh/kg and 846 Wh/L exceed pack ceilings (ERROR)
        dense = battery_project(
            "14.8V, 20Ah, 296Wh, 0.8 kg, 100x70x50mm pack, continuous discharge 1C, BMS protection board fitted",
            "14.8V DC (50W) brushless motor",
        )
        density_issues = battery_issues(dense, "battery_energy_density_exceeded")
        self.assertEqual(len(density_issues), 1)
        self.assertEqual(density_issues[0]["severity"], "ERROR")
        self.assertIn("370 Wh/kg", density_issues[0]["message"])
        self.assertFalse(run_physical_sanity_checks(dense)["passed"])

        # Explicit density claim on a LiFePO4 pack is caught the same way
        lfp_dense = battery_project(
            "12.8V nominal, 10Ah, claimed 300 Wh/kg, continuous discharge 2C, BMS protection board fitted",
            "12.8V DC (50W) brushless motor",
            pack_item="LiFePO4 Battery Pack",
        )
        lfp_density = battery_issues(lfp_dense, "battery_energy_density_exceeded")
        self.assertEqual(len(lfp_density), 1)
        self.assertEqual(lfp_density[0]["severity"], "ERROR")

        # 4. Failing C-rate: 200W load needs 6.93C from a pack rated 1C continuous (ERROR)
        overrated_load = battery_project(
            "14.8V, 2Ah, 29.6Wh, 0.18 kg, 60x50x20mm pack, continuous discharge 1C, BMS protection board fitted",
            "14.8V DC (200W) brushless motor",
        )
        c_rate_issues = battery_issues(overrated_load, "battery_c_rate_exceeded")
        self.assertEqual(len(c_rate_issues), 1)
        self.assertEqual(c_rate_issues[0]["severity"], "ERROR")
        self.assertFalse(run_physical_sanity_checks(overrated_load)["passed"])

        # Same pack at 20W load needs 0.85C: above 80% of rating, so WARNING only
        tight_load = battery_project(
            "14.8V, 2Ah, 29.6Wh, 0.18 kg, 60x50x20mm pack, continuous discharge 1C, BMS protection board fitted",
            "14.8V DC (20W) brushless motor",
        )
        tight_issues = battery_issues(tight_load, "battery_c_rate_exceeded")
        self.assertEqual(len(tight_issues), 1)
        self.assertEqual(tight_issues[0]["severity"], "WARNING")

        # 5. Missing BMS/thermal cutoff evidence in BOM, contracts, and FMEA (ERROR)
        unprotected = battery_project(
            "14.8V nominal, 10Ah, 148Wh, 0.75 kg, 100x70x50mm pack, continuous discharge 2C (20A)",
            "14.8V DC (100W) brushless motor",
        )
        protection_issues = battery_issues(unprotected, "battery_protection_missing")
        self.assertEqual(len(protection_issues), 1)
        self.assertEqual(protection_issues[0]["severity"], "ERROR")
        self.assertFalse(run_physical_sanity_checks(unprotected)["passed"])

        # 6. Non-lithium batteries are out of scope and must not be flagged
        lead_acid = battery_project(
            "12V, 20Ah, 240Wh, 0.5 kg lead-acid battery pack",
            "12V DC (50W) brushless motor",
            pack_item="Lead-Acid Battery Pack",
        )
        self.assertEqual(check_battery_pack(lead_acid), [])

    def test_battery_pack_review_edge_cases(self) -> None:
        from phyre.models import InterfaceContract

        def edge_project(pack_item, pack_spec, motor_spec, qty=1, contracts=None):
            proj = make_synthetic_complete_project()
            proj.category = "cordless power tool"
            proj.enclosure = EnclosureDimensions(width_mm=300.0, depth_mm=250.0, height_mm=250.0, wall_mm=2.0)
            proj.bom = [
                BOMItem("Power", pack_item, pack_spec, qty, 85.0, 32.0, part_code="P01"),
                BOMItem("Drivetrain", "Brushless Motor", motor_spec, 1, 60.0, 22.0, part_code="P02"),
            ]
            proj.interface_contracts = contracts or []
            proj.fmea_items = []
            return proj

        # 1. Chargers, holders, cables, coin cells, and alkaline batteries are not packs.
        for name, spec in [
            ("Li-ion Battery Charger", "4.2V charger for 18650 cells, 2600mAh"),
            ("18650 Battery Holder", "Holder for two 18650 cells, 3.7V"),
            ("CR2032 Coin Cell Battery", "3V CR2032 coin cell"),
            ("AA Alkaline Battery Pack", "12V alkaline battery pack, 20Ah"),
            ("Li-ion Battery Cable", "Battery lead cable, 22AWG"),
        ]:
            proj = edge_project(name, spec, "12V DC (50W) brushless motor")
            self.assertEqual(check_battery_pack(proj), [], name)

        # 2. Negated protection wording must not count as BMS evidence.
        for spec in [
            "14.8V, 10Ah, 148Wh, 0.75 kg pack, continuous discharge 2C, no BMS fitted",
            "14.8V, 10Ah, 148Wh, 0.75 kg pack, continuous discharge 2C, BMS not fitted",
            "14.8V, 10Ah, 148Wh, 0.75 kg pack, continuous discharge 2C, shipped without a BMS",
        ]:
            proj = edge_project("Li-ion Battery Pack 4S", spec, "14.8V DC (100W) brushless motor")
            issues = [i for i in check_battery_pack(proj) if i["check"] == "battery_protection_missing"]
            self.assertEqual(len(issues), 1, spec)

        positive = edge_project(
            "Li-ion Battery Pack 4S",
            "14.8V, 10Ah, 148Wh, 0.75 kg pack, continuous discharge 2C, BMS board fitted",
            "14.8V DC (100W) brushless motor",
        )
        self.assertEqual(
            [i for i in check_battery_pack(positive) if i["check"] == "battery_protection_missing"], []
        )

        # 3. A temperature value must not be parsed as a discharge C-rate.
        temp_project = edge_project(
            "Li-ion Battery Pack 4S",
            "14.8V, 10Ah, 148Wh, 0.75 kg pack, continuous discharge max 60C, BMS protection board fitted",
            "14.8V DC (100W) brushless motor",
        )
        pack = run_physical_sanity_checks(temp_project)["battery_pack"][0]
        self.assertIsNone(pack["declared_continuous_c"])
        self.assertEqual(
            [i for i in check_battery_pack(temp_project) if i["check"] == "battery_c_rate_exceeded"], []
        )

        # 4. Four parallel cells share the load: required C-rate uses total capacity.
        multi = edge_project(
            "18650 Li-ion Cells",
            "3.7V, 2600mAh, 9.62Wh, continuous discharge 2C, BMS protection board fitted",
            "3.7V DC (20W) brushless motor",
            qty=4,
        )
        multi_pack = run_physical_sanity_checks(multi)["battery_pack"][0]
        self.assertAlmostEqual(multi_pack["capacity_ah"], 10.4, places=3)
        self.assertAlmostEqual(multi_pack["required_continuous_c"], 0.65, places=2)
        self.assertEqual(
            [i for i in check_battery_pack(multi) if i["check"] == "battery_c_rate_exceeded"], []
        )

        # 5. Contract-driven load current must not be reported as a 0 W load.
        contract_only = edge_project(
            "Li-ion Battery Pack 4S",
            "14.8V, 2Ah, 29.6Wh, 0.18 kg pack, continuous discharge 1C, BMS protection board fitted",
            "14.8V DC brushless motor",
            contracts=[
                InterfaceContract(
                    interface_id="IF-BAT-1",
                    domain="electrical_power",
                    source_part="P01",
                    target_part="P02",
                    source_spec="14.8V DC battery pack",
                    target_spec="14.8V DC motor input",
                    max_rating=20.0,
                    operating_value=10.0,
                    unit="A",
                    safety_factor_min=1.25,
                )
            ],
        )
        c_issues = [i for i in check_battery_pack(contract_only) if i["check"] == "battery_c_rate_exceeded"]
        self.assertEqual(len(c_issues), 1)
        self.assertNotIn("0 W load", c_issues[0]["message"])
        self.assertIn("interface contract", c_issues[0]["message"].lower())

    def test_battery_pack_review_variants_hardened(self) -> None:
        from phyre.models import InterfaceContract

        def edge_project(pack_item, pack_spec, motor_spec, qty=1, contracts=None):
            proj = make_synthetic_complete_project()
            proj.category = "cordless power tool"
            proj.enclosure = EnclosureDimensions(width_mm=300.0, depth_mm=250.0, height_mm=250.0, wall_mm=2.0)
            proj.bom = [
                BOMItem("Power", pack_item, pack_spec, qty, 85.0, 32.0, part_code="P01"),
                BOMItem("Drivetrain", "Brushless Motor", motor_spec, 1, 60.0, 22.0, part_code="P02"),
            ]
            proj.interface_contracts = contracts or []
            proj.fmea_items = []
            return proj

        def declared(pack_item, pack_spec, motor_spec="14.8V DC (100W) brushless motor", qty=1, contracts=None):
            proj = edge_project(pack_item, pack_spec, motor_spec, qty, contracts)
            return proj, run_physical_sanity_checks(proj)["battery_pack"][0]

        # 1. More non-pack accessories and primary cells; a real pack whose
        # spec mentions a connector stays a pack.
        for name, spec in [
            ("18650 Battery Case", "Plastic case for 18650 cells"),
            ("Battery Adapter for Li-ion Pack", "Adapter"),
            ("18650 Battery Tray", "Tray for two cells"),
            ("CR2032 Battery", "3V lithium coin cell"),
            ("LR44 Button Battery", "1.5V button cell"),
        ]:
            proj = edge_project(name, spec, "12V DC (50W) brushless motor")
            self.assertEqual(check_battery_pack(proj), [], name)
        proj, pack = declared(
            "Li-ion Battery Pack 4S",
            "14.8V, 10Ah, 148Wh, continuous discharge 2C, XT60 battery connector fitted, BMS fitted",
        )
        self.assertEqual(pack["chemistry"], "li_ion")

        # 2. Negated protection with intervening nouns/auxiliaries; positive
        # controls are not negated by an unrelated clause.
        for suffix in [
            "BMS board not fitted",
            "battery management system not fitted",
            "BMS: none",
            "BMS (none fitted)",
            "BMS has not been fitted",
            "BMS will not be fitted",
            "externally mounted BMS required but not fitted",
        ]:
            proj = edge_project(
                "Li-ion Battery Pack 4S",
                f"14.8V, 10Ah, 148Wh, continuous discharge 2C, {suffix}",
                "14.8V DC (100W) brushless motor",
            )
            issues = [i for i in check_battery_pack(proj) if i["check"] == "battery_protection_missing"]
            self.assertEqual(len(issues), 1, suffix)
        for suffix in ["BMS fitted; no fan fitted", "BMS board fitted (not sold separately)"]:
            proj = edge_project(
                "Li-ion Battery Pack 4S",
                f"14.8V, 10Ah, 148Wh, continuous discharge 2C, {suffix}",
                "14.8V DC (100W) brushless motor",
            )
            issues = [i for i in check_battery_pack(proj) if i["check"] == "battery_protection_missing"]
            self.assertEqual(issues, [], suffix)

        # 3. Temperatures must not become (or mask) a discharge rating.
        _, pack = declared(
            "Li-ion Battery Pack 4S",
            "14.8V, 10Ah, 148Wh, tested at 25C continuous discharge, BMS fitted",
        )
        self.assertIsNone(pack["declared_continuous_c"])
        for spec in [
            "14.8V, 10Ah, 148Wh, continuous discharge 2C at 25C ambient, BMS fitted",
            "14.8V, 10Ah, 148Wh, continuous discharge (60C max temp) 2C continuous, BMS fitted",
            "14.8V, 10Ah, 148Wh, continuous discharge max 60C, rated 2C, BMS fitted",
        ]:
            _, pack = declared("Li-ion Battery Pack 4S", spec)
            self.assertEqual(pack["declared_continuous_c"], 2.0, spec)

        # 4. Multi-cell rows: amps-basis rating, pack-total spec, item-name
        # quantity, and an explicitly series string.
        proj, pack = declared(
            "18650 Li-ion Cells",
            "3.7V, 2600mAh, 9.62Wh, continuous discharge current 5.2A, BMS fitted",
            "3.7V DC (20W) brushless motor",
            qty=4,
        )
        self.assertAlmostEqual(pack["capacity_ah"], 10.4, places=3)
        self.assertAlmostEqual(pack["energy_wh"], 38.48, places=2)
        self.assertEqual(pack["declared_continuous_c"], 2.0)
        self.assertEqual(
            [i for i in check_battery_pack(proj) if i["check"] == "battery_c_rate_exceeded"], []
        )

        _, pack = declared(
            "18650 Pack",
            "3.7V, 10400mAh, 38.48Wh pack, continuous discharge 2C, BMS fitted",
            "3.7V DC (20W) brushless motor",
            qty=4,
        )
        self.assertAlmostEqual(pack["capacity_ah"], 10.4, places=3)
        self.assertAlmostEqual(pack["required_continuous_c"], 0.65, places=2)

        _, pack = declared(
            "4x 18650 Li-ion Cells",
            "3.7V, 2600mAh, continuous discharge 2C, BMS fitted",
            "3.7V DC (20W) brushless motor",
        )
        self.assertAlmostEqual(pack["capacity_ah"], 10.4, places=3)

        _, pack = declared(
            "18650 Cells (series string)",
            "14.8V, 2600mAh, 9.62Wh per cell in series, continuous discharge 2C, BMS fitted",
            "14.8V DC (20W) brushless motor",
            qty=4,
        )
        self.assertAlmostEqual(pack["capacity_ah"], 2.6, places=3)
        self.assertAlmostEqual(pack["energy_wh"], 38.48, places=2)

        # 5. Contract-only wording also applies on the >80% warning path.
        contract_warn = edge_project(
            "Li-ion Battery Pack 4S",
            "14.8V, 2Ah, 29.6Wh, continuous discharge 1C, BMS fitted",
            "14.8V DC brushless motor",
            contracts=[
                InterfaceContract(
                    interface_id="IF-BAT-1",
                    domain="electrical_power",
                    source_part="P01",
                    target_part="P02",
                    source_spec="14.8V DC battery pack",
                    target_spec="14.8V DC motor input",
                    max_rating=20.0,
                    operating_value=1.7,
                    unit="A",
                    safety_factor_min=1.25,
                )
            ],
        )
        w_issues = [i for i in check_battery_pack(contract_warn) if i["check"] == "battery_c_rate_exceeded"]
        self.assertEqual(len(w_issues), 1)
        self.assertEqual(w_issues[0]["severity"], "WARNING")
        self.assertNotIn("0 W load", w_issues[0]["message"])
        self.assertIn("interface contract", w_issues[0]["message"].lower())

    def test_battery_pack_review_round2_variants(self) -> None:
        from phyre.models import InterfaceContract

        def edge_project(pack_item, pack_spec, motor_spec, qty=1, contracts=None):
            proj = make_synthetic_complete_project()
            proj.category = "cordless power tool"
            proj.enclosure = EnclosureDimensions(width_mm=300.0, depth_mm=250.0, height_mm=250.0, wall_mm=2.0)
            proj.bom = [
                BOMItem("Power", pack_item, pack_spec, qty, 85.0, 32.0, part_code="P01"),
                BOMItem("Drivetrain", "Brushless Motor", motor_spec, 1, 60.0, 22.0, part_code="P02"),
            ]
            proj.interface_contracts = contracts or []
            proj.fmea_items = []
            return proj

        def declared(pack_item, pack_spec, motor_spec="14.8V DC (100W) brushless motor", qty=1):
            proj = edge_project(pack_item, pack_spec, motor_spec, qty)
            return proj, run_physical_sanity_checks(proj)["battery_pack"][0]

        # 1. Further non-pack accessories / primary cells are not packs.
        for name, spec in [
            ("Battery Box", "Plastic box for 18650 cells"),
            ("Battery Tester", "Tests 18650 cells 2600mAh"),
            ("18650 Battery Spot Welder", ""),
            ("Battery Contacts", "Spring contacts"),
            ("Spacer for 18650 Battery", ""),
            ("CR123A Battery", "3V lithium primary cell"),
            ("ER14505 Battery", "3.6V lithium thionyl chloride primary cell"),
            ("Battery Stand", ""),
        ]:
            proj = edge_project(name, spec, "12V DC (50W) brushless motor")
            self.assertEqual(check_battery_pack(proj), [], name)

        # 2. Further negated protection wording.
        for suffix in [
            "BMS-less pack",
            "pack excludes a BMS board",
            "BMS not yet fitted",
            "BMS not currently fitted",
            "BMS isn't fitted",
            "absence of BMS fitted",
        ]:
            proj = edge_project(
                "Li-ion Battery Pack 4S",
                f"14.8V, 10Ah, 148Wh, continuous discharge 2C, {suffix}",
                "14.8V DC (100W) brushless motor",
            )
            issues = [i for i in check_battery_pack(proj) if i["check"] == "battery_protection_missing"]
            self.assertEqual(len(issues), 1, suffix)

        # 3. Ambient/test temperatures in discharge phrasing are not ratings,
        # while a genuine low rating in the same sentence still parses.
        for spec in [
            "14.8V, 10Ah, 148Wh, continuous discharge at 25C, BMS fitted",
            "14.8V, 10Ah, 148Wh, continuous discharge max 25C, BMS fitted",
            "14.8V, 10Ah, 148Wh, discharge at 25C continuous, BMS fitted",
        ]:
            _, pack = declared("Li-ion Battery Pack 4S", spec)
            self.assertIsNone(pack["declared_continuous_c"], spec)
        _, pack = declared(
            "Li-ion Battery Pack 4S",
            "14.8V, 10Ah, 148Wh, continuous discharge at 25C ambient, rated 2C, BMS fitted",
        )
        self.assertEqual(pack["declared_continuous_c"], 2.0)

        # 4. Series cells inferred from pack voltage x cell count, and
        # item-name quantities in "x4" suffix form.
        _, pack = declared(
            "18650 Cells (4S pack)",
            "14.8V, 2600mAh, 38.48Wh, continuous discharge 2C, BMS fitted",
            "14.8V DC (20W) brushless motor",
            qty=4,
        )
        self.assertAlmostEqual(pack["capacity_ah"], 2.6, places=3)
        self.assertAlmostEqual(pack["energy_wh"], 38.48, places=2)
        _, pack = declared(
            "18650 Cells x4",
            "3.7V, 2600mAh, continuous discharge 2C, BMS fitted",
            "3.7V DC (20W) brushless motor",
        )
        self.assertAlmostEqual(pack["capacity_ah"], 10.4, places=3)

        # 5. Contract tied to the pack by spec wording (not part code/item
        # name) still drives the contract-current message, never "0 W load".
        contract_proj = edge_project(
            "Li-ion Battery Pack 4S",
            "14.8V, 2Ah, 29.6Wh, continuous discharge 1C, BMS fitted",
            "14.8V DC brushless motor",
            contracts=[
                InterfaceContract(
                    interface_id="IF-BAT-1",
                    domain="electrical_power",
                    source_part="Power Source",
                    target_part="Motor",
                    source_spec="14.8V DC pack",
                    target_spec="14.8V DC motor input",
                    max_rating=20.0,
                    operating_value=10.0,
                    unit="A",
                    safety_factor_min=1.25,
                )
            ],
        )
        c_issues = [i for i in check_battery_pack(contract_proj) if i["check"] == "battery_c_rate_exceeded"]
        self.assertEqual(len(c_issues), 1)
        self.assertNotIn("0 W", c_issues[0]["message"])
        self.assertIn("interface contract", c_issues[0]["message"].lower())

    def test_battery_pack_review_round3_variants(self) -> None:
        def edge_project(pack_item, pack_spec, motor_spec, qty=1, contracts=None, extra_bom=None):
            proj = make_synthetic_complete_project()
            proj.category = "cordless power tool"
            proj.enclosure = EnclosureDimensions(width_mm=300.0, depth_mm=250.0, height_mm=250.0, wall_mm=2.0)
            bom = [
                BOMItem("Power", pack_item, pack_spec, qty, 85.0, 32.0, part_code="P01"),
                BOMItem("Drivetrain", "Brushless Motor", motor_spec, 1, 60.0, 22.0, part_code="P02"),
            ]
            if extra_bom:
                bom += extra_bom
            proj.bom = bom
            proj.interface_contracts = contracts or []
            proj.fmea_items = []
            return proj

        def declared(pack_item, pack_spec, motor_spec="14.8V DC (100W) brushless motor", qty=1):
            proj = edge_project(pack_item, pack_spec, motor_spec, qty)
            return proj, run_physical_sanity_checks(proj)["battery_pack"][0]

        # 1. Primary-cell codes, non-lithium chemistries, and accessory head
        # nouns are not lithium packs.
        for name, spec in [
            ("LR6 AA Battery", "1.5V AA battery"),
            ("Zinc Carbon Battery Pack", "12V zinc carbon battery pack"),
            ("Li-ion Battery Pack Strap", "hook-and-loop strap"),
            ("Battery Warning Label", "adhesive pack warning label"),
        ]:
            proj = edge_project(name, spec, "12V DC (50W) brushless motor")
            self.assertEqual(check_battery_pack(proj), [], name)

        # 2. Further negated protection wording, including a standalone
        # negated BMS board line.
        for suffix in ["BMS lacks protection", "BMS board for pack, not fitted"]:
            proj = edge_project(
                "Li-ion Battery Pack 4S",
                f"14.8V, 10Ah, 148Wh, continuous discharge 2C, {suffix}",
                "14.8V DC (100W) brushless motor",
            )
            issues = [i for i in check_battery_pack(proj) if i["check"] == "battery_protection_missing"]
            self.assertEqual(len(issues), 1, suffix)
        proj = edge_project(
            "Li-ion Battery Pack 4S",
            "14.8V, 10Ah, 148Wh, continuous discharge 2C",
            "14.8V DC (100W) brushless motor",
            extra_bom=[BOMItem("Power", "BMS board", "BMS board for pack, not fitted", 1, 10.0, 5.0, part_code="P03")],
        )
        issues = [i for i in check_battery_pack(proj) if i["check"] == "battery_protection_missing"]
        self.assertEqual(len(issues), 1)

        # 3. A genuine rating after a temperature mention still parses.
        for spec, expected in [
            ("14.8V, 10Ah, 148Wh, continuous discharge current at 25C ambient: 2C, BMS fitted", 2.0),
            ("14.8V, 10Ah, 148Wh, continuous discharge (25C ambient) 2C, BMS fitted", 2.0),
        ]:
            _, pack = declared("Li-ion Battery Pack 4S", spec)
            self.assertEqual(pack["declared_continuous_c"], expected, spec)

        # 4. Series inference for rows not named "cells", and cell counts
        # stated in the spec or as an item-name suffix.
        _, pack = declared(
            "18650 Li-ion Batteries",
            "14.8V, 2600mAh, 38.48Wh, continuous discharge 2C, BMS fitted",
            "14.8V DC (20W) brushless motor",
            qty=4,
        )
        self.assertAlmostEqual(pack["capacity_ah"], 2.6, places=3)
        self.assertAlmostEqual(pack["energy_wh"], 38.48, places=2)
        _, pack = declared(
            "18650 Li-ion Cells",
            "3.7V, 2600mAh each, 4 cells, continuous discharge 2C, BMS fitted",
            "3.7V DC (20W) brushless motor",
        )
        self.assertAlmostEqual(pack["capacity_ah"], 10.4, places=3)
        _, pack = declared(
            "18650 Li-ion Cells - 4 pack",
            "3.7V, 2600mAh, continuous discharge 2C, BMS fitted",
            "3.7V DC (20W) brushless motor",
        )
        self.assertAlmostEqual(pack["capacity_ah"], 10.4, places=3)

    def test_battery_pack_review_round4_variants(self) -> None:
        from phyre.models import InterfaceContract

        def edge_project(pack_item, pack_spec, motor_spec, qty=1, contracts=None):
            proj = make_synthetic_complete_project()
            proj.category = "cordless power tool"
            proj.enclosure = EnclosureDimensions(width_mm=300.0, depth_mm=250.0, height_mm=250.0, wall_mm=2.0)
            proj.bom = [
                BOMItem("Power", pack_item, pack_spec, qty, 85.0, 32.0, part_code="P01"),
                BOMItem("Drivetrain", "Brushless Motor", motor_spec, 1, 60.0, 22.0, part_code="P02"),
            ]
            proj.interface_contracts = contracts or []
            proj.fmea_items = []
            return proj

        def declared(pack_item, pack_spec, motor_spec="14.8V DC (100W) brushless motor", qty=1):
            proj = edge_project(pack_item, pack_spec, motor_spec, qty)
            return proj, run_physical_sanity_checks(proj)["battery_pack"][0]

        # 1. Primary sizes, electrical accessories, dummy cells, and
        # accessory-first ("Strap for ...") names are not packs; a real pack
        # whose specification merely mentions a charger/cable/alkaline
        # replacement, and a pouch cell, stay packs.
        for name, spec in [
            ("D Cell Battery", "1.5V D cell"),
            ("Battery Disconnect Switch", "250A disconnect"),
            ("Battery Isolator", "dual-battery isolator"),
            ("Battery Monitoring Shunt", "50A shunt"),
            ("Battery Pack Frame", "aluminium frame"),
            ("Dummy 18650 Battery", "dummy cell for spacing"),
            ("Strap for Li-ion Battery Pack", "hook-and-loop strap"),
            ("Label for Battery Pack", "adhesive label"),
            ("Heat Shrink for Battery Pack", "heat-shrink sleeve"),
            ("Battery Powered Fan", "12V fan"),
        ]:
            proj = edge_project(name, spec, "12V DC (50W) brushless motor")
            self.assertEqual(check_battery_pack(proj), [], name)
        for spec in [
            "14.8V, 10Ah, 148Wh, continuous discharge 2C, external charger sold separately, BMS fitted",
            "14.8V, 10Ah, 148Wh, continuous discharge 2C, charging cable not included, BMS fitted",
            "14.8V, 10Ah, 148Wh, continuous discharge 2C, replaces alkaline pack, BMS fitted",
        ]:
            _, pack = declared("Li-ion Battery Pack 4S", spec)
            self.assertEqual(pack["chemistry"], "li_ion", spec)
        _, pack = declared(
            "Li-ion Battery Pouch Cell",
            "3.7V, 2000mAh, BMS fitted",
            "3.7V DC (20W) brushless motor",
        )
        self.assertEqual(pack["chemistry"], "li_ion")

        # 2. Removed / future / planned / protection-less BMS wording is not
        # evidence; a negated distractor about another part is not either.
        for suffix in [
            "BMS removed",
            "BMS to be fitted later",
            "BMS pending installation",
            "BMS planned but not fitted",
            "BMS planned, not fitted",
            "BMS does not include protection",
            "BMS has no protection",
        ]:
            proj = edge_project(
                "Li-ion Battery Pack 4S",
                f"14.8V, 10Ah, 148Wh, continuous discharge 2C, {suffix}",
                "14.8V DC (100W) brushless motor",
            )
            issues = [i for i in check_battery_pack(proj) if i["check"] == "battery_protection_missing"]
            self.assertEqual(len(issues), 1, suffix)
        proj = edge_project(
            "Li-ion Battery Pack 4S",
            "14.8V, 10Ah, 148Wh, continuous discharge 2C, BMS fitted, does not include a charger",
            "14.8V DC (100W) brushless motor",
        )
        self.assertEqual(
            [i for i in check_battery_pack(proj) if i["check"] == "battery_protection_missing"], []
        )

        # 3. "temperature compensated" modifies a genuine rating; a plain
        # discharge temperature is still not a rating.
        _, pack = declared(
            "18650 Li-ion Cells",
            "3.7V, 2600mAh, 9.62Wh, continuous discharge temperature compensated 2C, BMS fitted",
            "3.7V DC (20W) brushless motor",
            qty=4,
        )
        self.assertEqual(pack["declared_continuous_c"], 2.0)
        _, pack = declared(
            "Li-ion Battery Pack 4S",
            "14.8V, 10Ah, 148Wh, continuous discharge temperature 25C, BMS fitted",
        )
        self.assertIsNone(pack["declared_continuous_c"])

        # 4. Attached/bare/parallel/topology cell counts, spec-stated counts,
        # pack totals beyond single-cell plausibility, and SxP scaling.
        for name, spec, qty in [
            ("4x18650 Li-ion Cells", "3.7V, 2600mAh, continuous discharge 2C, BMS fitted", 1),
            ("18650 Li-ion Cells (4)", "3.7V, 2600mAh, continuous discharge 2C, BMS fitted", 1),
            ("18650 Li-ion Cells 4P", "3.7V, 2600mAh, continuous discharge 2C, BMS fitted", 1),
            ("18650 Li-ion Cells", "four 18650 cells in parallel, 2600mAh each, continuous discharge 2C, BMS fitted", 1),
            ("18650 Li-ion Cells", "3.7V, 2600mAh, cells: 4 in parallel, continuous discharge 2C, BMS fitted", 1),
            ("18650 Li-ion Cells", "3.7V, 2600mAh, 9.62Wh, 1S4P, continuous discharge 2C, BMS fitted", 1),
        ]:
            _, pack = declared(name, spec, "3.7V DC (20W) brushless motor", qty=qty)
            self.assertAlmostEqual(pack["capacity_ah"], 10.4, (name, spec))
        _, pack = declared(
            "18650 Pack",
            "3.7V, 10400mAh, continuous discharge 2C, BMS fitted",
            "3.7V DC (20W) brushless motor",
            qty=4,
        )
        self.assertAlmostEqual(pack["capacity_ah"], 10.4, places=3)
        _, pack = declared(
            "18650 Li-ion Cells 2S2P",
            "7.4V, 2600mAh, continuous discharge 2C, BMS fitted",
            "7.4V DC (20W) brushless motor",
        )
        self.assertAlmostEqual(pack["capacity_ah"], 5.2, places=3)
        self.assertAlmostEqual(pack["energy_wh"], 38.48, places=2)

        # 5. Contract currents stated in milliamps convert to amps and use
        # interface-contract wording, never a "0 W load".
        contract_proj = edge_project(
            "Li-ion Battery Pack 4S",
            "14.8V, 2Ah, 29.6Wh, continuous discharge 1C, BMS fitted",
            "14.8V DC brushless motor",
            contracts=[
                InterfaceContract(
                    interface_id="IF-BAT-1",
                    domain="electrical_power",
                    source_part="P01",
                    target_part="P02",
                    source_spec="14.8V DC battery pack",
                    target_spec="14.8V DC motor input",
                    max_rating=20000.0,
                    operating_value=10000.0,
                    unit="mA",
                    safety_factor_min=1.25,
                )
            ],
        )
        c_issues = [i for i in check_battery_pack(contract_proj) if i["check"] == "battery_c_rate_exceeded"]
        self.assertEqual(len(c_issues), 1)
        self.assertNotIn("0 W", c_issues[0]["message"])
        self.assertIn("interface contract", c_issues[0]["message"].lower())


if __name__ == "__main__":
    unittest.main()
