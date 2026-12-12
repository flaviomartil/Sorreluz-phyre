"""Unit tests for Idiot Index, Patent FTO, constraint audits, BOM rollups, and generators."""

from __future__ import annotations

import ast
import csv
import io
import tempfile
import unittest
from pathlib import Path

from fixtures import make_synthetic_complete_project, write_synthetic_project
from phyre.analysis import (
    analyze_bom_economics,
    calculate_idiot_index,
    run_full_analysis,
)
from phyre.generators import (
    compile_project_artifacts,
    generate_build123d_script,
    render_bom_csv,
    render_cad_starter_script,
    render_dossier_markdown,
)
from phyre.models import BOMItem, RawMaterialItem, SolidPrimitive
from phyre.web_ui import discover_projects, render_library_index_html


class TestAnalysisAndGenerators(unittest.TestCase):
    def test_idiot_index_calculation(self) -> None:
        materials = [
            RawMaterialItem(material="ABS", mass_kg=2.0, unit_cost_usd_per_kg=2.5),
            RawMaterialItem(material="Copper/Steel", mass_kg=1.0, unit_cost_usd_per_kg=10.0),
        ]
        res = calculate_idiot_index(
            market_retail_usd=300.0,
            raw_materials=materials,
            annual_consumable_retail_usd=160.0,
            annual_consumable_raw_usd=4.0,
        )
        self.assertEqual(res["hardware_raw_material_floor_usd"], 15.0)
        self.assertEqual(res["hardware_idiot_index"], 20.0)
        self.assertEqual(res["consumable_idiot_index"], 40.0)
        self.assertIn("40.0x", res["consumable_note"])

    def test_bom_economics_rollup(self) -> None:
        bom = [
            BOMItem("Hydraulics", "Pump", "24V BLDC", proto_qty=1, proto_unit_usd=50.0, mass_prod_1k_usd=15.0, mass_prod_10k_usd=11.0),
            BOMItem("Sensors", "Probe", "316L AC", proto_qty=3, proto_unit_usd=8.0, mass_prod_1k_usd=3.6, mass_prod_10k_usd=2.7),
        ]
        econ = analyze_bom_economics(bom, target_retail_usd=120.0)
        self.assertEqual(econ["prototype_1_unit_usd"], 74.0)
        self.assertEqual(econ["mass_prod_1k_unit_usd"], 18.6)
        self.assertEqual(econ["mass_prod_10k_unit_usd"], 13.7)
        self.assertGreater(econ["gross_margin_1k_pct"], 80.0)

    def test_full_analysis_compilation_and_multi_project_index(self) -> None:
        proj = make_synthetic_complete_project()
        report = run_full_analysis(proj)
        self.assertGreater(report["idiot_index"]["hardware_idiot_index"], 15.0)
        self.assertEqual(report["idiot_index"]["consumable_idiot_index"], 40.0)
        self.assertEqual(report["patent_fto"]["blockers"], [])
        self.assertIn("US0000001B2", report["patent_fto"]["litigated_patents"])
        self.assertTrue(report["chestertons_fence_red_team"]["gate_passed"])
        self.assertEqual(report["chestertons_fence_red_team"]["verdict_breakdown"]["REJECT"], 1)

        md = render_dossier_markdown(proj)
        self.assertIn("Stage 4: Chesterton's Fence / Red-Team Audit", md)
        self.assertIn("US0000001B2", md)
        self.assertIn("```mermaid", md)

        csv_text = render_bom_csv(proj)
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        self.assertEqual(rows[-1]["Subsystem"], "TOTAL")
        self.assertEqual(float(rows[-1]["Proto_Total_USD"]), 175.0)
        self.assertEqual(float(rows[-1]["MassProd_1k_USD"]), 35.0)

        cad_src = render_cad_starter_script(proj)
        ast.parse(cad_src)

        with tempfile.TemporaryDirectory() as tmp:
            p1 = Path(tmp) / "proj-a"
            p2 = Path(tmp) / "proj-b"
            write_synthetic_project(p1, name="unit-a")
            write_synthetic_project(p2, name="unit-b")

            artifacts = compile_project_artifacts(proj, p1)
            for path_str in artifacts.values():
                self.assertTrue(Path(path_str).exists())

            discovered = discover_projects(tmp)
            self.assertEqual(len(discovered), 2)
            idx_html = render_library_index_html(discovered)
            self.assertIn("UNIT-A", idx_html)
            self.assertIn("UNIT-B", idx_html)

    def test_build123d_script_from_geometry_primitives(self) -> None:
        proj = make_synthetic_complete_project()
        proj.geometry_primitives = [
            SolidPrimitive(
                label="Synthetic Base Box",
                shape="box",
                x_mm=10.0,
                y_mm=-20.0,
                z_mm=5.0,
                sx_mm=120.0,
                sy_mm=30.0,
                sz_mm=80.0,
                tilt_x_deg=0.0,
                module_id="M1",
            ),
            SolidPrimitive(
                label="Synthetic Drive Cylinder",
                shape="cylinder",
                x_mm=-40.0,
                y_mm=20.0,
                z_mm=0.0,
                sx_mm=64.0,
                sy_mm=110.0,
                axis="z",
                tilt_x_deg=15.0,
                module_id="M2",
            ),
            SolidPrimitive(
                label="Synthetic Side Cylinder",
                shape="cylinder",
                x_mm=40.0,
                y_mm=0.0,
                z_mm=-10.0,
                sx_mm=40.0,
                sy_mm=90.0,
                axis="x",
                tilt_x_deg=0.0,
                module_id="M3",
            ),
        ]

        src = generate_build123d_script(proj)

        # Parses without build123d installed in the core test environment.
        ast.parse(src)
        self.assertIn("from build123d import", src)
        self.assertIn("primitive_assembly", src)
        # Every primitive is emitted with label, axis, tilt, and module comments.
        self.assertIn("Synthetic Base Box", src)
        self.assertIn("shape=box axis=y tilt_x_deg=0.00 module_id=M1", src)
        self.assertIn("Synthetic Drive Cylinder", src)
        self.assertIn("shape=cylinder axis=z tilt_x_deg=15.00 module_id=M2", src)
        self.assertIn("Synthetic Side Cylinder", src)
        self.assertIn("shape=cylinder axis=x tilt_x_deg=0.00 module_id=M3", src)
        # Box dimensions use the (sx, sz, sy) CadQuery-compatible mapping.
        self.assertIn("Box(120.00, 80.00, 30.00)", src)
        self.assertIn("Pos(10.00, 5.00, -20.00 + e.height_mm / 2.0)", src)
        # Cylinder radius is sx / 2 and height is sy; tilt and axis rotations are explicit.
        self.assertIn("Cylinder(radius=32.00, height=110.00)", src)
        self.assertIn("Rot(X=15.00)", src)
        self.assertIn("Rot(X=90.0)", src)
        self.assertIn("Cylinder(radius=20.00, height=90.00)", src)
        self.assertIn("Rot(Y=90.0)", src)

    def test_build123d_script_fallback_enclosure_shell(self) -> None:
        proj = make_synthetic_complete_project()
        self.assertEqual(proj.geometry_primitives, [])

        src = generate_build123d_script(proj)

        ast.parse(src)
        self.assertIn("from build123d import", src)
        self.assertIn("fallback enclosure shell", src)
        self.assertIn("Box(", src)
        # Fallback shell is driven by the enclosure dimensions (200 x 350 x 360, wall 3.2).
        self.assertIn("width_mm: float = 200.0", src)
        self.assertIn("depth_mm: float = 350.0", src)
        self.assertIn("height_mm: float = 360.0", src)
        self.assertIn("wall_mm: float = 3.2", src)
        self.assertIn("outer - cavity", src)


if __name__ == "__main__":
    unittest.main()
