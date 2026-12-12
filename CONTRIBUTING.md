# Contributing to PhyRE

Core modules in `src/phyre/` use the Python 3.10+ standard library without required third-party dependencies. Optional tools (such as `cadquery`, `build123d`, `OpenSCAD`, or `SKiDL`) are kept outside core runtime requirements.

This repository stores the PhyRE engine only—do not commit commercial product teardowns, copyrighted manuals, proprietary three-dimensional exports, or firmware binaries.

## Where Community Contributions Help Most

We especially welcome contributions rooted in real-world hardware building, domain expertise, and hands-on testing in external engineering tools—areas where practical engineering experience improves the engine far more than boilerplate code:

### 1. Real-World Workbench Validation & Calibration
- Build a physical prototype from a PhyRE manual and report where assumptions, wiring pinouts, tolerances, thermal estimates, or assembly steps broke on an actual workbench.
- Submit calibrated improvements backed by real measurements (without committing proprietary third-party manuals or branded teardowns).

### 2. Specialist Engineering Domain Reviews
- Audit and strengthen physics, materials, and manufacturing rules in `src/phyre/engineering.py`, `src/phyre/physics.py`, and `src/phyre/materials.py` across specialized domains:
  - Thermal management, acoustics, and vibration isolation
  - Battery safety, charging protection, and power electronics
  - Injection-molding, sheet-metal, and machining manufacturability rules
  - Regulatory and safety-certification failure modes

### 3. End-to-End Verification in Real Desktop Engineering Tools
- Open generated outputs (`cad_starter.py`, `build123d` scripts, `OpenSCAD` scripts, and `KiCad` / `SKiDL` netlists) inside the actual desktop applications (`CadQuery`, `build123d`, `OpenSCAD`, `FreeCAD`, `KiCad`).
- Fix real geometry orientation bugs, solid boolean failures, footprint/library issues, or manufacturability defects that plain text syntax checks cannot catch.

### 4. New Hardware Categories & Edge Cases
- Test PhyRE on hardware categories beyond countertop appliances (such as robotics, optics, audio gear, portable power tools, or lab instruments) and submit targeted fixes where current classifiers or generators make overly narrow assumptions.

## Quality Expectations

- Prefer focused, thoroughly verified pull requests over large batches of untested changes.
- When changing a geometry or electronics exporter, verify the generated output in the real target tool whenever possible (or via the optional exporter integration workflow).
- Keep all repository code and unit tests synthetic and brand-free (`tests/fixtures.py`).

## Local Setup & Verification

```bash
git clone https://github.com/Sorreluz/phyre.git
cd phyre
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m phyre check . --strict
```

## Pull Request Checklist

1. Keep core `src/phyre/` free of required third-party packages.
2. Add synthetic, brand-free unit tests in `tests/` covering both passing and failing edge cases.
3. Verify both local checks pass:
   ```bash
   PYTHONPATH=src python3 -m unittest discover -s tests -v
   PYTHONPATH=src python3 -m phyre check . --strict
   ```
4. Sign off every commit with the Developer Certificate of Origin (`git commit -s`), confirming you authored the work or have the right to contribute it under the MIT license. Automated checks verify sign-offs on every pull request.
