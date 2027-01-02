# Phase 16F — Embedded engineering workflow validation

**Repository:** `main` at `a98d6dee18ea1149fd7a3e514fcf3e1b8784a210` (the expected `b593113b3c3d50ad4826f0044efd814dd3726ac7` is an ancestor).  
**Scope:** Source and test inspection of the embedded, Electronics, Studio, PCB, enclosure, firmware, and hardware workflow. No project was created, no existing user data was opened or modified, and no physical or live tool action was run.

## Result

The repository contains several implemented embedded paths, but not a general ESP32 environmental-monitoring workflow. Studio supports two curated digital reference profiles. Generated wiring and firmware handoff are explicitly not physical validation. General watering firmware is a tested base for the watering circuit; other circuit families are refused unless they have a supported generator. Firmware compilation requires PlatformIO and was not verified on this workstation in this phase. Loading firmware and listening to a board are separate hardware operations gated by an approval record; neither was executed.

## Workflow stage assessment

| Stage | Status | Evidence and limits |
|---|---|---|
| Create project and store records | Implemented; not exercised end-to-end here | Project/workflow routes and persistence exist. A real project was not created because the test must not touch user data. |
| Requirements and AI planning | Implemented; AI-dependent path not verified | Planning is a model-backed workflow. Local Ollama did not start in workstation discovery, so no AI requirements or plan were generated for this audit. |
| Choose an embedded board | Implemented for curated profiles | `studio.py` exposes `esp32dev` (ESP32 Dev Module/classic ESP32 profile) and `nanoatmega328` (classic Nano). The module itself warns that board variants may differ. It does not establish support for every ESP32 SKU or carrier board. |
| Configure LED/button pins | Deterministic, partial | Studio accepts pins from each curated profile and calls `validate_reference`. GPIO output and pull-up flags are profile data, not queried from a physical board. Rules and explicit unverified items are in `engineering_validation.py`. |
| Generate wiring/BOM/source | Implemented for the Studio reference | A passing preview returns wiring CSV, BOM, PlatformIO config, and a small Arduino example. Its evidence is labeled `digital rules only`; the generated README says compilation and physical behavior have not been verified and no upload is performed (`studio.py:58-105`). |
| Select arbitrary components and assemble an environmental monitor | Partial/unsupported as a complete workflow | Circuit examples and component records exist, but the audited Studio reference is only a button/LED pair. No tested integrated ESP32 + temperature/humidity sensor + OLED + logger workflow was established. Do not infer sensor specifications, pin compatibility, or a complete BOM from the Studio reference. |
| Save versioned project artifact | Implemented | Passing Studio designs are saved as versioned `studio_designs` records and exported as a ZIP with `design.json` (`studio.py:128-164`). This is stored digital reference output, not a validated hardware package. |
| Simulate the saved Studio design | Implemented as a limited DC estimate | The Studio simulation uses nominal board voltage and a fixed 1.8 V LED drop. It omits button, GPIO impedance, temperature, and tolerances and states that it does not establish physical behavior (`studio.py:168-205`). No physical comparison was run. |
| Generate firmware | Implemented for narrow workflows | `firmware.py:103-129` writes the tested watering firmware base only when the circuit includes the required soil sensor and pump. It selects `esp32dev`; the model supplies bounded watering limits, not new firmware code. Other unknown circuit families are refused. Microfactory has its own simulated firmware path. This is not general firmware generation for arbitrary environmental-monitor projects. |
| Compile firmware | Implemented but workstation-unverified | `compile_firmware` saves project files, removes stale output, compiles a private copy with PlatformIO, and records actual compiler output and binary hash (`firmware.py:66-100`). PlatformIO availability and a real compile were not verified here. No claim of successful compilation is made. |
| Generate PCB | Implemented; tool/live evidence unverified | PCB layout and DRC result handling are present (`pcb.py:487-573`). The implementation carries `NOT_COVERED` limits including no human review, no EMC/thermal/impedance assessment, and no physical board build. KiCad may be an external dependency; no live KiCad operation was run here. |
| Generate enclosure handoff | Implemented as parametric source/record | `enclosure.plan` checks supplied dimensions and mounting-post geometry, then emits OpenSCAD source. Its returned limitations say no lid/cutouts/cable clearance and no interference, material, strength, thermal, or physical-fit validation. It does not run a CAD solver or prove fit. |
| Hardware port scan, firmware upload, or monitor | Implemented behind separate approval workflow; not executed | `hardware.py` says listing ports opens nothing; upload/listen touch the board and require approval. The unit tests replace the real tool runner and simulate approval (`tests/test_hardware.py`), so they are not physical evidence. No hardware was connected or activated in this audit. |
| Document and retain artifacts | Partially implemented | Studio packs, PCB files, versioned design records, and project artifacts are supported. Exact artifact survival in the existing user projects was not tested; that is reserved for the isolated data-integrity phase. |

## Automated evidence

- `backend/tests/test_engineering_validation.py`: **4 passed** when run against pytest’s isolated test home by the Phase 16G validation worker. These tests cover the Studio digital rule checks; they are not a full project workflow or hardware test.
- Relevant suites present but not separately executed by this Phase 16F inspection: `test_studio.py`, `test_studio_journey.py`, `test_studio_simulation.py`, `test_pcb.py`, `test_enclosure.py`, `test_hardware.py`, and `test_microfactory_firmware.py`. Root is running the broader non-live backend suite separately; its final result must be recorded there before acceptance.
- No PlatformIO build, KiCad run, ngspice run against a physical circuit, firmware flash, board monitor, or bench measurement was performed here.

## Representative ESP32 monitor conclusion

The supplied example (ESP32 environmental monitor with OLED, temperature/humidity sensor, and local logging) is **not verified as a supported end-to-end workflow** by the inspected Studio code. The available Studio digital reference does not generate that sensor/logger architecture. Firmware support found in `firmware.py` is for a watering circuit with soil sensor and pump, not this requested monitor. The UI may expose broader circuit, board, files, and research workflows, but labels alone do not demonstrate a tested integrated implementation.

**Acceptance impact:** The existing curated digital Studio, limited watering firmware, and generated PCB/enclosure handoffs are implemented. General ESP32 environmental-monitor support, local tool compatibility, physical validation, and the full idea-to-stored-artifact journey remain unverified or unsupported. No electrical safety, universal board compatibility, successful live tool integration, or physical success is claimed.
