# System capability audit

## Scope and baseline

Phase 0 covers repository discovery and a public product comparison. The source and documentation were inspected without starting the application, opening the user database, running tests, calling providers or operating hardware. Runtime behavior and current test results remain unverified in this pass.

| Item | Observation |
|---|---|
| Branch | `main`, tracking `origin/main` |
| HEAD | `ffb5f84ebb5e90e7a08d25834251660958a4f913` — academic update |
| Merge | Parent `1edefd7` is the merge of origin/main preserving software lifecycle content |
| Upstream | Local tracking reference ahead/behind 0/0; no fetch performed |
| Initial working tree | Clean, no modified or untracked files reported |
| Changes in this pass | These two Phase 0 documents only |

The previous versions of these documents described academic work as uncommitted. The academic module, UI and migration are now in HEAD. This does not establish the schema version of any user's database. Earlier real-data observations and test counts remain historical.

The previous detailed audit and roadmap remain available in Git at `ffb5f84` under these same paths. The historical readiness reports and limitations register remain unchanged.

## Architecture and workflows

The application is a local-first modular monolith. `backend/dagsmith/main.py` assembles FastAPI routers and the application lifespan. `db.py` and `migrations/versions/` provide SQLAlchemy/SQLite persistence and Alembic history through `0013`. Project files and versioned artifacts accompany database records. `core.py` coordinates tasks and dependencies, with retry, cancellation and recovery paths. `agents.py` and `registry.py` define specialist work and its declared limits.

`providers.py` supplies the model gateway for Anthropic and OpenAI-compatible interfaces, including local Ollama and compatible gateways. Model selection, usage and failure handling are represented in code. A compatible endpoint does not establish that a particular service or model works. No live requests were made.

`frontend/src/App.tsx`, `navigation.ts`, `api.ts`, `work.tsx` and `ui.tsx` implement hash navigation, API access, shared work refresh and UI primitives. The command center already displays project progress, attention items, activity, model selection, tool discovery and disk space from application state. Project workspace, electronics, Code Lab, Microfactory, components, testing, agents, knowledge, academic, Talk, Safety and Settings screens already exist. Source includes responsive layouts and keyboard interactions. Browser accessibility and usability were not verified here.

| Workflow | Existing implementation | Scope and evidence |
|---|---|---|
| Engineering intake and planning | `agents.py`, `core.py`, `registry.py` | Structured briefs, plans, task dependencies and versioned outputs. Planning is not proof of feasibility. |
| Components and research | `components.py`, `component_library.json`, `research.py`, `parts.py` | Bundled component records, source quotations, selection checks and KiCad library browsing. Catalog verification has a defined scope; no live stock or price feed is established. |
| Circuits and firmware | `circuit.py`, `firmware.py`, `microfactory_circuit.py`, `microfactory_firmware.py` | Fixed watering and Microfactory designs, with ESP32 PlatformIO build paths. Other devices need additional implementation. Compilation cannot establish board behavior. |
| Electronics | `eda.py`, `pcb.py`, `simulation.py`, `spice.py` | KiCad exports, rule-check paths, constrained PCB generation and ngspice models. Tool availability and model accuracy matter. Generated boards have no fabrication evidence here. |
| Microfactory | `microfactory.py`, `microfactory_twin_run.py`, `microfactory_rules.py` | Reference sorter, digital twin and fault scenarios. Simulated sensors and motion do not establish physical behavior. |
| Calculations and mechanics | `calculators.py`, `disciplines.py`, `calculix.py` | Fixed formulas and a narrow cantilever analysis. FreeCAD tool discovery and self-test are distinct from a project enclosure workflow. |
| Software and hybrid lifecycle | `sdlc.py`, `sdlc_domain.py`, `repositories.py`, `sandbox.py` | Requirements, stories, risks, ADRs, trace links, repository proposals, local test runs and release records. Gates cover inception, planning, development, QA and build/release. Later stages are records only. Repository tests currently target Python unittest in Docker. |
| Knowledge and academic work | `knowledge.py`, `academic.py`, migration `0013`, `Academic.tsx` | Local document search and quote matching, papers, chapters, references and Markdown/HTML/DOCX/PDF exports. Quote matching establishes text presence, not truth. PDF character support is limited. |
| Assistant and voice | `assistant.py`, `voice.py`, `camera.py` | Supported conversational intents, optional speech services and fixed-rule vision. No physical camera or speech validation in this pass. |
| Evidence and recovery | `projects.py`, `backup.py`, `recovery.py`, `approvals.py`, `safety.py` | Existing artifact history, backups, interrupted-work handling and human approval records. Physical action requires separate approval. These mechanisms were not independently validated in this pass. |

## Integration inventory

Statuses below describe source support. **Implemented** means a code path exists. **Partial** means a limited path or adapter exists. **External** means the user can use the separate software. **Planned** and **not supported** do not imply execution. No integration receives a new verified status from source inspection alone.

| Integration | Status | Boundary |
|---|---|---|
| PlatformIO / ESP32 | Partial | Fixed `esp32dev` build paths for the two reference machines |
| ESP32-C3, ESP32-S3, Arduino Uno/Nano, Pico | Planned | No general board profiles or supported project build paths found |
| Raspberry Pi / MicroPython | Not supported | No dedicated project workflow identified |
| Arduino CLI / ESP-IDF | Partial | Tool discovery exists in `capabilities.py`; discovery does not establish a complete build workflow |
| KiCad / ngspice | Implemented | Project export and simulation paths, dependent on local tools and supported designs |
| LTspice / QSPICE | Partial | Experimental adapters; real application validation remains unconfirmed in the limitations register |
| Wokwi | Partial | Discovery exists; end-to-end project co-simulation remains unverified |
| Qucs-S, SIMetrix/SIMPLIS, Falstad, SimulIDE, Tinkercad, CRUMB, EveryCircuit, Proteus, TINA-TI, CircuitLab | External / not supported | No operational project adapter established in this inspection |
| FreeCAD / CalculiX | Partial | Tool self-tests and narrow beam analysis; no general enclosure export |
| ROS 2 / Gazebo | Partial | Discovery only in the tool registry |
| Git / Docker | Implemented | Local repository workflow and Python sandbox tests; external tools required |
| GitHub | Partial | Local Git is supported; remote CI, push and deployment are outside the implemented workflow |
| Python / Node.js / TypeScript | Partial | Application uses all three; repository test execution covers Python unittest |
| VS Code | External | No dedicated integration identified |
| KokoroTTS / faster-whisper | Partial | Optional speech paths depend on local services or packages and models |
| AI providers | Implemented | Provider abstraction supports Anthropic, OpenAI, Ollama and compatible gateways; current connectivity untested |

## EdgeTechLab feature-gap matrix

The public [designer](https://edgetechlab.in/app) displayed the idea form, board choices and ready-build examples during this review. Its page describes parts with shop links, wiring, Arduino code, a fry check and a 3D preview. These are public product claims. No generation, simulation, purchases or account actions were run. The [landing page](https://edgetechlab.in/) and its sections are additional reference links.

| Capability | EdgeTechLab public presentation | Dagsmith source status | Opportunity |
|---|---|---|---|
| Idea to build | One-line idea form | Structured project planning, narrow reference execution | Reuse projects and tasks for a guided embedded flow |
| Board selection | ESP32, C3, S3, Nano and Pico shown; page also names Uno | ESP32 reference builds | Add sourced, tested profiles incrementally |
| Parts and shopping | Parts and shop links described | Bundled catalog and shortlists | Add sourced optional supplier metadata |
| Wiring | Page describes wiring and manual wire movement | Fixed wiring and KiCad output | Extend structured pin mapping and show connections |
| Firmware | Arduino code described | Fixed ESP32 templates and compilation | Introduce tested reusable blocks |
| Electrical checks | Fry check described | Deterministic checks for supported circuits | Extend rules with explicit scope and source evidence |
| Preview | 3D run described | Microfactory twin and circuit views | Evaluate a lightweight preview after the wiring model |
| Ready builds | Multiple examples shown | Two deep reference machines | Add a reference only when its evidence is available |
| Mechanical deliverables | Not established by the inspected designer page | No general enclosure workflow | Consider optional CAD export separately |
| Project traceability | Not established by the inspected designer page | Versioned artifacts and lifecycle records | Reuse these records in guided outputs |

## Limitations and evidence

- No physical board, circuit, camera or machine was validated. Simulation, compilation and generated documentation have distinct evidence levels.
- `docs/LIMITATIONS_REGISTER.md` remains the detailed register. In particular, live procurement, generic circuit synthesis, coupled firmware/circuit simulation, general CAD and broad software test adapters remain limited or absent.
- The prior readiness report records 2,059 backend passes, 11 skips and 58 live deselections, 81 Docker sandbox/repository passes and 227 frontend passes at an earlier baseline. These are historical results. No tests were executed for this audit.
- Existing approval, backup and sandbox mechanisms must be preserved. Independent security assessment and security validation were not performed in this pass.
- Performance observations in the earlier audit include slow tool discovery, large result lists and bundle size warnings. No fresh measurements were taken. Measure before optimizing.
- The current database, backup contents, deployed services and hardware availability were not inspected. Do not infer their state from the committed migration head.

## Recommended sequence

### Reuse before adding

| Proposed area | Reuse | Avoid duplicating |
|---|---|---|
| Command center | `CommandCenter.tsx`, shared work refresh and project routes | A second dashboard or synthetic status feed |
| Copilot | `assistant.py`, `knowledge.py`, `providers.py` | A second provider gateway or project store |
| Embedded studio | Existing circuit, component, firmware and artifact paths | A parallel project lifecycle or a replacement for reference designs |
| Validation and simulation | Existing circuit rules, ngspice and Microfactory twin | A second simulation engine or automatic physical verification |
| Software and education | SDLC records, repository workflow and Academic exports | Separate requirements, citation or release databases |

First establish an isolated current baseline and reconcile historical evidence. Then improve command-center navigation using existing data, extend project-aware guidance, and introduce a narrow board/parts/wiring foundation. Deterministic checks and build evidence should precede simulation and CAD expansion. Keep software and academic workflows intact. The proposed milestones and exit criteria are in [system-upgrade-roadmap.md](../roadmap/system-upgrade-roadmap.md).

Phase 0 ends here. Implementation requires owner approval.
