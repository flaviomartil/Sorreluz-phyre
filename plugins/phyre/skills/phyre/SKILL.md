---
name: phyre
description: Run structured 7-stage Physical Reverse Engineering, First-Principles analysis, Chesterton's Fence constraint audits, Patent FTO checks, BOM modeling, and starter CAD generation from public OSINT.
---

# PhyRE — Physical Reverse Engineering & Synthesis Skill

Use this skill when the user wants to analyze a physical product or product category from publicly available information, evaluate first-principles improvements, map patent freedom-to-operate boundaries, and compile a clean-room hardware specification.

## When NOT to Use
- Pure software reverse engineering (use source inspection or software RE tools).
- Tasks requiring reproduction of copyrighted manuals, proprietary CAD exports, or leaked schematics.

## Mandatory 7-Stage Procedure

Always initialize a workspace **outside** the PhyRE repository and persist structured data through the real PhyRE Python engine—never improvise a one-off custom script, custom `project.json` schema, or custom HTML dashboard.

### Engine Execution Priority (Zero-Restart Workflow for All Agents)
1. **MCP Tools (Preferred when connected):** If `phyre_*` MCP tools are available in this session, call them directly (`phyre_init_project`, `phyre_record_product`, `phyre_analyze_project`, `phyre_compile_dossier`, `phyre_check_compliance`, `phyre_run_retrospective`, etc.).
2. **Immediate Terminal Fallback (No Restart / No Refresh Needed):** If `phyre_*` tools are not connected yet (for example, right after installation in Antigravity, OpenAI ChatGPT / Codex, Claude Code, Cursor, or Windsurf), run the real `phyre` command directly in the terminal (`which phyre` or `python3 -m phyre`):
   - Initialize: `phyre init "<category>" --anchor "<product>" --name "<target>" --goal personal --dir <workspace>`
   - Research plan & public lookups: `phyre plan "<category>" --anchor "<product>"`, `phyre osint patents "<query>"`, `phyre osint fcc --query "<model>"`, `phyre materials <material>`
   - Populate `<workspace>/project.json` using PhyRE's canonical Python dataclasses (`from phyre.pipeline import load_project, save_project`; `from phyre.models import ...`) so every field matches PhyRE's schema exactly.
   - Verify & compile with the real engine: `phyre analyze <workspace>`, `phyre check <workspace> --strict`, `phyre compile <workspace>`, `phyre retro <workspace>`, and launch the official IKEA booklet manual with `phyre ui <workspace> --port 8765`.
3. **Auto-Install & Register Globally if Missing:** If `phyre` is not yet installed globally (`which phyre` fails), **install the published `phyre-hw` package and run `phyre setup --apply` first** (`uv tool install phyre-hw && phyre setup --apply`, or `pipx install phyre-hw && phyre setup --apply`, or inside a dedicated `~/.phyre/venv`: `python3 -m venv ~/.phyre/venv && ~/.phyre/venv/bin/pip install phyre-hw && ~/.phyre/venv/bin/phyre setup --apply`) rather than only cloning the repo and running from a temporary folder—that way `phyre`, its MCP server, and its global skill stay registered for every future session, and you can immediately proceed with Step 2 above without waiting for a restart.

### Hardware Evolution Stage & Build Goal (Start at Revision 1 First)
Follow iterative hardware evolution (**Raptor 1 → 2 → 3**): get a working open-frame rig on a desk as fast and cheaply as possible before spending time or money on cosmetic shells.
- **`rev1_bench_rig` (Default — Prove the Physics First):** Mount 100% off-the-shelf core components openly on a flat baseplate or standard aluminum rail. Zero cosmetic enclosures, zero custom molds, zero beauty studio renders—keep every joint, wire, and sensor exposed to measure real performance and close the ~20% unknown gap.
- **`rev2_integrated` (After Rev 1 bench data):** Delete unnecessary brackets/adapters based on real desk measurements, consolidate wiring onto a carrier circuit board, and wrap a clean serviceable shell around the proven layout.
- **`rev3_production` (Production scale):** Internalize routing, minimize part count, and move to sculpted factory tooling.

Also set `build_goal` (`personal`, `small_batch`, `mass_production`) for target cost modeling.

### Universal Data-Driven 3D Geometry (`phyre_set_geometry_primitives`)
For every product—regardless of category—define the physical layout once as parametric solid primitives (`box` and `cylinder` shapes with millimeter coordinates, tilt angles, colors, and `module_id` tags) via `phyre_set_geometry_primitives`. This single data list drives `Studio 3D`, `Exploded 3D`, `X-Ray`, the live triangulated `/api/mesh/<project>.stl` mesh, and `cad_starter.py` simultaneously.

### Stage 1: OSINT Collection
1. Call `phyre_generate_osint_plan` for the category (domain-aware: `water`, `air`, `thermal`, `electronics`, `general`).
2. Identify 5–8 reference systems representing distinct architectures.
3. Extract published specifications, certifications (UL, FCC, AHAM, CARB, NSF), OEM/customs records, and recurring field failure modes.
4. Record each product via `phyre_record_product` and each failure mode via `phyre_record_failure_mode`.
5. Label every claim `VERIFIED` (with explicit public `source`), `INFERRED`, or `UNKNOWN`. Always log the ~15–25% unmeasured physical parameters in `unknowns`.

### Stage 2: Subsystem Matrix & Patent FTO
1. Compare reference architectures by subsystem via `phyre_record_subsystem`.
2. Search public patent databases (`phyre_lookup_patents`) and litigation dockets.
3. For each relevant patent, list Claim 1 elements via `phyre_record_patent` and specify a clean-room `design_around` that eliminates at least one required element (`eliminated_elements`).

### Stage 3: First-Principles & Raw Material Floor
1. State governing physical, chemical, and thermodynamic limits.
2. Compute hardware and consumable price-to-raw-material ratios (`phyre_calculate_idiot_index`).
3. Log assumption-breaking proposals via `phyre_record_first_principles`.

### Stage 4: Constraint Audit (Mandatory Gate)
Every Stage 3 proposal MUST pass `phyre_red_team_audit` before entering the specification. Answer: *"Why have funded incumbents not built it this way?"*
- Classify into `BUSINESS_MODEL`, `PHYSICS_TRAP`, `BOM_ECONOMICS`, or `CERT_LIABILITY`.
- Assign verdict: `KEEP`, `KEEP_HARDENED`, `DEFER_V2`, or `REJECT`.

### Stage 5: Clean-Room Synthesis
1. Resolve subsystem conflicts via `phyre_record_tradeoff`.
2. Supply physically accurate mechanical/hydraulic and electrical Mermaid schematics with part codes (`P01`, `P02`, …) and labeled edge connectors: route high-current loads (motors, pumps, heaters, valves) strictly through power-switch/driver boards (`Power Brick --> Switch Board --> Actuator`), with microcontroller pins feeding only the switch control inputs (`Controller -->|Control Pin| Switch Board`).

### Stage 6: Hardware-as-Code & Universal Engineering Laws (Mandatory Physics & Math Gate)
1. Call `phyre_set_materials_and_physics` with governing physical limits, raw commodity material masses (use `phyre_lookup_material` for reference commodity prices), and a plain-English `category_primer` explaining how machines in this product category normally work in general (what core parts they are composed of, how those parts connect to each other, and what happens inside during operation).
2. Record every prototype and production component via `phyre_record_bom_item` (prototype, 1k, and 10k unit costs).
3. Set exact outer enclosure dimensions and controller operating states via `phyre_set_enclosure_and_firmware`.
4. **Apply All 19 Universal Engineering, Math, Physics & Cross-Disciplinary Scientific Laws (enforced automatically on every product category):**
   - **Electrical, Isolation & Electromagnetic Compatibility:** Conservation of Energy, Ohm's Law ($I = P/V$), connector ampacity ($\le 5\text{ A}$ on barrel plugs), copper wire gauge, two-way wire voltage drop ($\Delta V \le 3\text{–}8\%$), inductive flyback protection, peak stall/inrush headroom, battery runtime / discharge rate ($C$-rate), internal mains alternating-current isolation/fusing vs. certified external low-voltage brick, and regulated power decoupling for sensitive analog sensors.
   - **Thermal, Material Science & Reliability Aging:** Steady-state heat balance ($\Delta T = Q_{\text{waste}} / (h \cdot A)$), Arrhenius $10\,^\circ\text{C}$ thermal-aging life multiplier, polymer continuous heat-deflection ceilings, wet-metal galvanic corrosion potential, wet-to-dry splash separation, and sealed-bearing life under high-speed rotary loads.
   - **Static, Solid Mechanics & Acoustics:** 3D center-of-gravity tipping stability ($\theta_{\text{tip}} \ge 15^\circ$), baseplate bending stress & $L/200$ stiffness deflection, rotational power conservation ($P_{\text{mech}} = \tau \cdot \omega \le P_{\text{elec}}$), drive-shaft torsional shear ($\tau = 16T / \pi d^3$), vibration isolation ($f_{\text{drive}} / f_n > \sqrt{2}$), and logarithmic decibel sound addition with speed-derating noise savings.
   - **3D Geometry, Fluids & Tolerances:** Pairwise 3D rigid-body collision detection (`0` solid overlaps), 3D packing density ($\le 65\text{–}75\%$), 1D worst-case & RSS tolerance chains, fluid pressure-curve margin, velocity choking, pressure burst safety factor, and minimum tube bend radius / wall thickness.
   - **Human Safety, Hygiene & Fail-Safe Control:** Human skin contact burn thresholds (ISO 13732-1), removable reservoir lift ergonomics ($\le 4.5\text{ kg}$), moving pinch-point guarding, stagnant warm-water biofilm prevention, potable/food-contact material certification, heated-water mineral scaling control, explicit controller fail-safe/fault-lockout states, and closed-loop heater thermal-runaway sensing.
   - **Typed Interface Control Document (ICD) Graph & FMEA/DFMA:** Record every critical part-to-part boundary via `phyre_record_interface_contract` ($\text{rating} / \text{load} \ge 1.25$) and hazards via `phyre_record_engineering_analysis`.
5. Run `phyre_analyze_project` and confirm `physical_sanity.passed` and `code_verification.passed` are both true (zero geometry/packing errors, zero thermal/ampacity/mechanics violations, zero interface contract mismatches, and passing C++ compiler + silicon-safe microcontroller pin checks). Fix any contradiction before proceeding.

### Stage 7: Autonomous Prototype Execution & IKEA-Style Modular Build Manual
Drive every software, sourcing, and documentation step automatically without asking the human to copy prompts or press workflow buttons:
1. Record bench tests closing Stage 1 physical unknowns via `phyre_record_validation_test`.
2. **Verify atomic parts, live product pages & datasheet mating interfaces (zero bundled or unverified links):**
   - Put **one real physical item per row** in `phyre_record_bom_item`, assigning a unique IKEA part code (`P01`, `P02`… for `off_the_shelf` parts; `C01`, `C02`… for `custom_fabricated` items made from CAD/PCB files).
   - For every `off_the_shelf` item, verify a **real live distributor product page URL** (never `/search`, `/s?k=`, `/result?keywords=`, or bare homepages) and its **real current single-unit price**.
   - **Mandatory Datasheet Mating Gate (before writing assembly steps or generating illustrations):** Pull the official manufacturer datasheet for every power supply, motor, pump, valve, bearing, and microcontroller and explicitly record its mating specs in `specification`:
     - Power supplies: rated voltage (`DC` vs `AC`), wattage, and **exact output plug** (e.g., `5.5x2.1mm barrel`, `6-pin Molex Mini-Fit`, `4-pin DIN`, `screw terminal`) — and add the matching receptacle to the carrier board or parts list.
     - Motors & bearings: **exact shaft diameter & length**, **body length**, and **bearing inner bore** (if shaft diameter != bearing bore or shaft is shorter than the stacked bearings + carrier, add a shaft coupling + machined spindle shaft and verify total coaxial stackup fits inside the frame depth).
     - Fluid parts: **exact port diameter & thread/push-fit standard** (plus `DC` vs `AC` coil voltage on valves/pumps — reject `VAC` coils on `VDC` supplies).
     - Microcontrollers: exact silicon variant (e.g., `ESP32-S3-N8R8` octal memory) so PhyRE assigns only silicon-safe pins and passes the automated pin-safety gate.
3. **Author IKEA-style modular subassembly instructions (`phyre_record_assembly_module`):**
   - Split the build into standalone subassemblies (`M1`, `M2`, `M3`, …) that the human builds one module at a time on their desk, followed by a `FINAL` integration module (`is_final_integration=true`) showing how the completed modules (`[M1] + [M2] + [M3]`) join together.
   - Each step inside a module must contain **only 1–2 concrete actions**, list the exact part codes grabbed for that step (`["P01 x1", "P06 x4"]`), include a `zoom_detail` describing tight mechanical/wiring alignment, and include a `dont_do` warning (IKEA red-X mistake prevention) before the mistake can happen.
4. **Hard Verification Gate BEFORE generating visuals:** Run `phyre_analyze_project` and `phyre_check_compliance` (`strict=true`). Confirm **zero physical/mating errors, zero datasheet-interface warnings, and passing enclosure/firmware compiler + MCU pin-safety checks** before generating renders or IKEA module illustrations (so wrong plugs, mismatched shafts, or unsafe pins are never baked into visual drawings).
5. Run `phyre_compile_dossier` to emit `DOSSIER.md`, `bom_should_cost.csv`, `cad_starter.py`, `wiring_guide.csv`, `firmware_starter.cpp`, `ENGINE_IMPROVEMENTS.md`, and the visual human Build Manual (`dashboard.html`).
6. **System Flow Diagram & IKEA Module Illustrations (Always Required on Revision 1, 2, and 3):**
   - **Always populate both `hydraulic_or_mechanical_mermaid` and `electrical_mermaid`** cleanly with part codes (`P01`, `P02`, …) and labeled physical connections (e.g., `1/4-in tube`, `24V + / - twin wire`, `Control Pin 4 + GND`) so PhyRE automatically renders the two-layer **"How this machine works & connects"** visual map, the exact part-to-part connection checklist, AND live three-dimensional tubes, wires, and part labels inside the interactive viewer.
   - **Always generate IKEA-style black-and-white technical line-art illustrations** for every assembly module (`renders/module_M1.jpg`, `renders/module_M2.jpg`, `renders/module_FINAL.jpg`)—even on `rev1_bench_rig`! Revision 1 skips ONLY the cosmetic studio glamour photo (`concept_render`), never the IKEA assembly drawings or flow arrows.
   - On `rev2_integrated` and `rev3_production`, keep **one single geometric truth** across `geometry_primitives`, `/api/mesh/<project>.stl`, `Studio 3D`, `cad_starter.py`, and `renders/concept_render.jpg`.
7. **End-of-run self-improvement loop (Mandatory):** Run `phyre_run_retrospective` at the end of every product synthesis. This audits PhyRE's own generated CAD, wiring, firmware, physics rules, direct product-link verification, and modular manual coverage, persists anonymized cross-project learnings locally (`~/.phyre/learnings.json`), and emits `ENGINE_IMPROVEMENTS.md`. If engine blind spots are discovered and the PhyRE engine repository is available, patch the engine cleanly using synthetic brand-free tests (`unittest` + `phyre check . --strict`).
8. **Live In-App Browser Launch & Cohesive Final Delivery (Mandatory Final Step):**
   - **Never finish by dumping a disjointed list of raw files (`dashboard.html`, `project.json`, `bom_should_cost.csv`, `cad_starter.py`, etc.) and telling the human to open `dashboard.html` manually.** Opening a static HTML file from disk breaks live mesh streaming (`/api/mesh/...`) and makes the experience feel fragmented.
   - **Start the live Build Manual server in the background:** Run `phyre ui <workspace> --no-browser` as a background daemon (it automatically picks a free local port and prints `http://127.0.0.1:<port>/`).
   - **Immediately open the live Build Manual inside the AI app's built-in browser pane:** If your environment has a built-in browser tool or browser subagent (such as Antigravity's browser pane, Cursor/Windsurf preview, etc.), immediately navigate it to `http://127.0.0.1:<port>/` and verify Page 1 loads cleanly with zero errors—leaving the live interactive Build Manual open right in front of the user. (Only in pure terminal-only environments with no built-in browser should you run `phyre ui <workspace>` so the OS browser opens instead.)
   - **Present a cohesive "Understand First, Then Build" summary:** Serve both curious learners and hands-on builders:
     1. Lead with the live Build Manual URL (`http://127.0.0.1:<port>/`, noting it is already open in the browser pane on Page 1 — "How this machine works").
     2. Explain clearly in plain English (zero unnecessary acronyms): first **how machines in this category work in general** (what parts they are normally composed of and how those parts connect), and then **how our approach puts it together** (what powers it, what its main building blocks/modules are and what each one does, and what we improved over commercial models).
     3. Summarize prototype cost, the 19-law scientific verification status, and tell the user they can flip forward through the booklet pages whenever they want to actually build it. Mention the underlying workspace folder in one brief optional line at the end rather than listing 8–10 raw internal filenames.
9. **Revision 2 iteration:** Once the human reports measured bench results, record the verified measurements in `project.json`, re-run `phyre_analyze_project`, and recompile updated build files.

## Output Discipline
- Keep language concise, neutral, and plain (avoid unnecessary acronyms in human-facing summaries).
- Never claim public research replaces physical prototyping or formal patent counsel review.
