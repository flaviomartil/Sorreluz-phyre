# Changelog

All notable changes to PhyRE are documented in this file.

## [0.5.0] - 2026-12-12
### Added
- Automatic 3D pairwise rigid-body collision detection (`evaluate_primitive_collisions`) across `geometry_primitives` (including tilted boxes/cylinders, radial clearance for parallel cylinders, and boolean same-part custom union awareness).
- Expanded universal engineering and science kernel (`engineering.py`) covering **19 domain-independent laws**: electrical/thermal equilibrium, rotational mechanics, 3D packing & RSS tolerances, 3D rigid-body collisions, static tipping stability, plate bending & shaft torsional shear, fluid pressure/velocity/burst margins, electrical transients & battery C-rate, vibration resonance isolation, assembly bend radius & wall thickness, galvanic corrosion & polymer heat ceilings, ICD contracts, FMEA/DFMA, acoustics & speed-derating noise, ergonomics & ISO 13732-1 burn/lift/pinch safety, microbiology/biofilm & potable chemistry, Arrhenius thermal-aging reliability, control fail-safe states & heater thermal-runaway protection, and electrical mains isolation / EMC sensor decoupling.
- Two-part Page 1 **"How these machines work & our approach"** explainer in the visual Build Manual (`web_ui.py`), introducing an optional `category_primer` field (plus automatic fallback synthesis), numbered anatomy chain, commercial weak spots, plain-English overview, power & operating-stage cards, and clickable building-block cards.
- Automatic free-port fallback (`_bind_dashboard_server`) and immediate stdout flushing in `phyre ui`, plus live in-app browser handoff instructions in `phyre_compile_dossier` and `SKILL.md`.
- Native Antigravity plugin bundle (`plugins/phyre/`) and project-level OpenAI Codex / ChatGPT Desktop configuration (`.codex/config.toml`).
- Multi-agent auto-setup in `phyre setup --apply` covering Antigravity, OpenAI ChatGPT / Codex (`~/.codex/config.toml` + `--client chatgpt` alias), Claude Code, Cursor, and Windsurf — writing configs with `.bak` backups, installing global `SKILL.md`, and linking `~/.local/bin/phyre`.
- Zero-restart terminal fallback in `SKILL.md` so any coding agent can immediately invoke the real PhyRE Python engine right after install without waiting for an app restart or MCP refresh.

## [0.4.2] - 2026-12-12
### Fixed
- Preserved the active virtual environment `bin/` directory (`Path(sys.executable).parent`) when `phyre setup --apply` symlinks `phyre` and `phyre-hw` into `~/.local/bin/`, so installs inside Python virtual environments work reliably on `$PATH`.
- Documented `uv tool install phyre-hw` / `pipx install phyre-hw` and the Antigravity MCP refresh step in `README.md`.

## [0.4.1] - 2026-12-12
### Added
- IKEA-style **booklet page-turner** in `phyre ui` (`web_ui.py`) with a top progress bar, numbered page pills, Previous/Next buttons, keyboard arrow navigation, and a one-click `View all pages` / print toggle.
- Universal two-layer **"How this machine works & connects"** visual flow diagrams (material/fluid/airflow + power/control), dedicated part-to-part connection guide (`FROM -> HOW -> TO`), live 3D curved tubes/wires inside the interactive viewer (`Lines: ON` toggle), and domain-aware labels across fluid, airflow, and mechanical builds.
- Automated retrospective audit guards (`retrospective.py`) catching missing Stage 5 flow diagrams or unlinked 3D part codes (`P01`, `P02`, ...).
- Bundled global Antigravity skill (`src/phyre/data/SKILL.md`), Antigravity 2.0 `~/.gemini/config/mcp_config.json` auto-detection, and automatic `~/.local/bin/phyre` / `phyre-hw` symlinking inside `phyre setup --apply`.

### Fixed
- Integrated controller boards with on-board MOSFET/power-switch drivers now classify as the central microcontroller board rather than standalone switch breakouts (`generators.py`).
- Added an engine pre-flight check to `SKILL.md` so agents remind users to refresh MCP servers instead of improvising without PhyRE's deterministic engine.

## [0.4.0] - 2026-12-11
### Added
- `phyre demo` subcommand (`src/phyre/demo.py`) with a built-in synthetic, brand-free 7-stage hardware project (`HYDROFLOW-1`), supporting live serving, `--out-dir` compilation, and `--export-html` static export.
- PyPI distribution packaging under `phyre-hw` (exposing both `phyre` and `phyre-hw` console scripts for `uvx phyre-hw demo`), plus GitHub Actions workflows for automated GitHub Pages 3D Build Manual deployment and PyPI Trusted Publishing.
- Universal engineering kernel (`engineering.py`, `geometry.py`, `verification.py`) and 26-tool MCP server coverage (`phyre_set_geometry_primitives`, `phyre_record_interface_contract`, `phyre_record_engineering_analysis`, `phyre_record_assembly_module`, `phyre_run_retrospective`).
- `build_goal` modes (`personal`, `small_batch`, `mass_production`) and optional `design_language` across models, CLI (`--goal`, `--design`), MCP tools, quantitative analysis, and the web build manual.
- Solid directional-lit interactive 3D industrial-design viewer (`Studio 3D`, `Exploded 3D`, `X-Ray`, and `Illustrated`) in `web_ui.py` with zero third-party dependencies.
- Automatic discovery and display of agent-generated studio concept and exploded renders (`renders/concept_render.*`, `renders/exploded_render.*`) and STL meshes inside local workspaces.

### Changed
- Redesigned `phyre ui` as a visual, IKEA-style **Build Manual** for the human (visual part icons, tools strip, shaded 3D + four-column pictorial cut sheet, mechanical placement illustration, visual wiring diagram, three-panel power-on storyboard, and interactive desk check cards), moving audit tables and scale economics into a clean secondary **Engineering Proof** tab.
- Moved end-to-end autonomous build preparation into the installed Agent Skill (`.agents/skills/phyre/SKILL.md`), keeping the human web manual free of workflow trigger buttons and agent prompt text.

## [0.3.0] - 2026-12-11
### Added
- Automated physical sanity checker (`src/phyre/physics.py`) verifying component geometry fit inside enclosures, parallel fan-array footprint fit, realistic loaded airflow derating, power-supply presence, and estimated landed 1,000-unit manufacturing cost.
- Commodity raw-material reference table (`src/phyre/materials.py` and `phyre materials` CLI command).
- Prototype build artifacts generated by `phyre compile`: `wiring_guide.csv` and starter embedded C++ control code (`firmware_starter.cpp`).
- Complete 21-tool MCP server coverage (`phyre_lookup_materials`, `phyre_set_materials_and_physics`, `phyre_set_enclosure_and_firmware`).

### Changed
- Removed abbreviations from the technical brief web interface (`web_ui.py`) and surfaced live physical sanity and landed-cost cards.
- `phyre check` now fails automatically when physical geometry errors are detected.

## [0.2.1] - 2026-12-11
### Added
- Native Agent Skill (`.agents/skills/phyre/SKILL.md`), `AGENTS.md`, `mcp.json`, `.claude-plugin/plugin.json`, and `.cursor-plugin/plugin.json`.
- Root legal and security documentation (`DISCLAIMER.md`, `SECURITY.md`, `CHANGELOG.md`).
- Safe auto-detecting `phyre setup` command (`src/phyre/setup_agent.py`) supporting `--dry-run`, `--apply`, automatic `.bak` backups, and custom `--target-file`.

## [0.2.0] - 2026-12-11
### Added
- Domain-aware OSINT planner (`water`, `air`, `thermal`, `electronics`, `general`) in `osint.py`.
- Full 18-tool MCP server coverage across Stages 1–7 plus clean-room compliance.
- Multi-project workspace library view in `phyre ui`.
- `--strict` stage-completion mode in `phyre check` and synthetic brand-free test fixtures.

### Changed
- Converted repository to pure open-source engine (removed commercial product examples).
- Fixed non-existent workspace directory resolution in `pipeline.py`.

## [0.1.0] - 2026-12-11
### Added
- Initial 7-stage Physical Reverse Engineering CLI, stdio JSON-RPC 2.0 MCP server, minimalist HTML technical brief, and clean-room compliance scanner.
