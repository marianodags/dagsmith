# System Capability Audit

**Date:** 2027-01-02
**Scope:** Phase 0 read-only audit of Dagsmith as an AI engineering laboratory.
**Repository baseline:** branch `main` at `1edefd7b6cd1a4c8cff3f9ff65241c41c72e0c71` (`Merge origin/main preserving current software lifecycle content`), tracking `origin/main` with `0 0` ahead/behind.
**Working tree:** dirty because academic-paper work and M1 hardening/documentation updates are uncommitted: 20 modified tracked files and 7 untracked files. No production data was changed during this audit.
**Method:** source inspection, Git state, read-only SQLite inspection, existing documentation, and the automated checks run in temporary test homes. This document records observed evidence and distinguishes implemented behaviour, simulated results, generated output and physical verification.

## 1. Executive verdict

Dagsmith is a capable single-operator local engineering and software workbench. It has a real database-backed orchestrator, structured agents, versioned artifacts, safety controls, local tool adapters, a software lifecycle with repository changes and sandbox tests, and an electronics/Microfactory laboratory with two deeply supported reference machines.

It is not yet a general-purpose one-line embedded product builder of the EdgeTechLab type. Most embedded design and firmware work is bounded to the plant-watering circuit and the Microfactory sorting machine. Generic board selection, generic wiring, generic firmware generation, browser simulation and enclosure/STL delivery are missing or narrow.

The strongest current properties are:

- Code-owned safety and approval boundaries rather than prompt-only rules.
- Versioned records and local audit history.
- Additive software/hybrid lifecycle separate from the existing engineering workflow.
- Repository changes isolated in Dagsmith's own Git copy, with sandbox tests and explicit apply.
- Honest evidence language in most engineering workflows; no automatic "physically verified" state.

The largest current gaps are:

- Generic embedded design breadth beyond the two reference machines.
- No real hardware, board, camera or physical bench verification.
- No deployment, publishing, push or CI orchestration.
- No browser simulator or firmware-plus-circuit co-simulation.
- Uncommitted academic work outside the committed `main` baseline.
- Local-only security and operational limits that block shared or public use.

## 2. Baseline evidence

| Item | Observed evidence | Status |
|---|---|---|
| Git HEAD | `1edefd7` on `main`; `origin/main` matches | Confirmed |
| Working tree | 20 modified tracked files; 7 untracked files for academic papers and M1 documentation | Dirty by prior work and M1 changes |
| Real database | `data/dagsmith.db`, 3,067,904 bytes, read-only inspection | Present, not modified |
| Real DB schema | Alembic version `0012`; 49 tables | Current committed schema is one migration behind the uncommitted academic migration `0013` |
| Real DB records | 3 projects (all `lifecycle_type='engineering'`), 130 tasks, 103 artifacts | Observed, not changed |
| Real providers | Ollama at `http://127.0.0.1:11434/v1`, FreeLLMAPI and an OpenAI-compatible entry at `http://127.0.0.1:31415/v1` | Configured; secret values not read or printed |
| Real model roles | `default` = `gpt-oss-120b`; `planner` = `glm-5.3-flash`; `independent_auditor` = `glm-5.3-flash` | Observed |
| Latest backup | `backups/dagsmith-20270102-134855-485074.zip`; earlier verification recorded DB integrity `ok`, Alembic `0012`, 2 projects | Present; predates the current 3-project database state |
| Project folders | Three folders under `projects/`: `microfactory-933ec7`, `smart-irrigation-72dd65`, `usb-temperature-logger-375716` | Present |
| Committed migrations | `0001` through `0012`; uncommitted `0013_academic_papers.py` | Committed and pending work clearly separated |
| Backend modules | 79 Python files in `backend/dagsmith/`; 47 test files in `backend/tests/` | Observed |
| Frontend | React 19 + TypeScript + Vite; 14 navigation entries; 33 test files | Observed |
| Automated baseline | `check.cmd` was started in temporary test homes against the current working tree; historical baseline at `717b3c1` was 2,059 backend passed, 11 skipped, 58 live deselected; 32 frontend files / 227 tests; 81 Docker sandbox/repository tests passed | Historical counts are not treated as current proof; see section 12 for the current run status |
| External docs | EdgeTechLab landing page inspected for workflow comparison | External feature reference only |

### Historical versus current evidence

The repository already contains substantial audit material created at older commits:

- `docs/research/competitive-analysis/PHASE0_AUDIT_BASELINE.md` describes commit `62e3e5e` and a clean tree. Its claim that SDLC is absent is now stale.
- `docs/production-readiness/13_FINAL_READINESS_REPORT.md` describes branch `software-lifecycle-readiness` at `717b3c1` plus cleanup. Its test counts and 2-project database observation predate the current `1edefd7` baseline and the uncommitted academic work.
- `docs/ARCHITECTURE.md`, `docs/FRONTEND.md` and `docs/LIMITATIONS_REGISTER.md` contain current-state notes mixed with history.

This audit reuses those documents as background and reports the current working tree as the baseline.

## 3. Architecture as implemented

### Shape

Dagsmith is a modular monolith:

- **Backend:** FastAPI, SQLAlchemy, SQLite and Alembic under `backend/dagsmith/`.
- **Frontend:** React, TypeScript, Vite and Tailwind under `frontend/src/`; built assets are served by the backend.
- **Boundary:** localhost only, bearer token for `/api/*` except health, trusted-host middleware, request body guard and security headers including CSP.
- **Orchestrator:** custom database-backed task DAG in `core.py`; project work uses a bounded three-thread pool.
- **Agents:** 22 definitions: 2 Core agents (`intent_engine`, `planner`) and 20 engineering specialists. A registry records operations, inputs, outputs, tests, maturity and limits.
- **Artifacts:** immutable versioned rows, project files and local project Git commits.
- **Providers:** one HTTP provider layer for Anthropic, OpenAI, Ollama and OpenAI-compatible gateways, with keychain/environment keys, model roles, health, fallback and retry policy.
- **Safety authority:** `safety.py` owns program execution, operation classes, limits, redaction and audit. `approvals.py` owns one-time physical approvals bound to hashes, port, device and checklist.
- **Sandbox:** `sandbox.py` uses Docker with a pinned Python image, no network, read-only root, non-root user and resource limits. There is no host fallback.
- **Software lifecycle:** `sdlc.py`, `sdlc_domain.py` and migrations `0011`/`0012` add project lifecycle types, stage visits, gates, requirements, stories, risks, ADRs, milestones, trace links, repositories, changes, test runs, inspections and releases.
- **Academic extension:** uncommitted `academic.py` and `0013_academic_papers.py` add papers, ordered chapters and references linked to projects, artifacts and knowledge documents.

### Frontend shape

Hash routing in `App.tsx` with navigation in `navigation.ts`. Pages use a shared `WorkProvider` poll and a small set of shared UI primitives. No component library or router library is used. The current navigation has 14 entries:

`Command center`, `Projects`, `Workspace`, `Electronics`, `Code lab`, `Microfactory`, `Components`, `Simulation and tests`, `Agents`, `Knowledge`, `Academic` (uncommitted), `Talk`, `Safety`, `Settings`.

The frontend is generally evidence-first: loading, empty and error states exist; proofs map to real backend states; model text is not injected as HTML; approval or start buttons are kept outside forms. Some pages are dense. The uncommitted Academic page has automated page tests, and the full frontend suite passes; manual browser review at desktop and narrow widths is still pending.

## 4. Capability inventory

### 4.1 Engineering and reference workflows

| Capability | Current state | Evidence and limits |
|---|---|---|
| Project creation and planning | Implemented | Projects store name, description, disciplines, lifecycle type and project type; `intent_engine` and `planner` produce structured briefs and plans |
| Task orchestration | Implemented | DAG tasks, dependencies, retry, redo, cancel, recovery and audit; maximum three project workers |
| Reference circuit design | Implemented for two machines | Plant waterer and Microfactory sorter; rule checks and human approval gate |
| Firmware | Implemented for two machines | Fixed templates compiled with PlatformIO for ESP32; no arbitrary firmware generation; never run on real hardware |
| PC companion programs | Narrow implementation | Fixed watering logger and Microfactory host program |
| Engineering calculations | Implemented for fixed formulas | Electrical, mechanical, robotics, vision, civil, chemical, vehicle and energy calculations; no general solver or CAD |
| Mechanical analysis | Partial | CalculiX straight cantilever bar only; FreeCAD self-test exists but no general CAD workflow |
| Documentation | Fixed-content implementation | Manual, assembly guide, safety sheet and project report generated from stored results |
| Component catalog | Implemented for bundled catalog | Verified records with quotes, review state and shortlist checks; no live distributor pricing or stock |
| Physical verification | Not implemented | Bench results are user-reported; no physical "verified" state |

### 4.2 Electronics, simulation and PCB

| Capability | Current state | Evidence and limits |
|---|---|---|
| ngspice simulation | Implemented | Strict netlist parser; analog/transient examples, compare and tolerance workflows; generic device models |
| KiCad schematic and ERC | Implemented with local KiCad | Separate-process CLI use; project output under `electronics/kicad/` |
| PCB generation and DRC | Implemented for fixed circuits | Two-layer boards from checked circuits; simple internal router; no factory fabrication proof |
| EDA registry | Informational catalog | 18 tools registered with source links, licence notes and recommendation rules; only KiCad and ngspice are started for real work; LTspice/QSPICE adapters are experimental |
| Browser simulation | Missing | No in-browser circuit or firmware simulator |
| Firmware-plus-circuit co-simulation | Missing | Circuit and firmware are validated separately |
| Wokwi adapter | Not verified | Declared as a capability requiring a token; not part of a verified workflow |
| 3D mechanical/enclosure output | Missing | No general CAD or STL generation |

### 4.3 Microfactory

The Microfactory is a deeply supported reference machine, not a generic robotics product:

- Fixed circuit, firmware, host program, digital twin, vision rules and fault scenarios.
- Simulated sensors, motors, camera and timing; no real machine validation.
- Physical loading is refused because no safety checklist exists for that machine.
- The twin is computer evidence only.

### 4.4 Software and hybrid lifecycle

| Capability | Current state | Evidence and limits |
|---|---|---|
| Lifecycle type and project type | Implemented | `engineering`, `software`, `hybrid`; 13 software project types |
| Product brief, requirements, acceptance criteria | Implemented | Versioned requirement records, stable keys, criteria, trace links |
| User stories, risks, ADRs, milestones | Implemented | Structured records with history and status |
| Stage visits and gates | Implemented for five stages | Gates exist for `INCEPTION`, `PLANNING`, `DEVELOPMENT`, `QA`, `BUILD_RELEASE`; `CICD`, `DEPLOYMENT`, `OPERATIONS`, `MAINTENANCE`, `FEEDBACK` are records only and cannot pass a gate |
| Traceability and coverage | Implemented | Trace links to requirements, tests and artifacts; QA gate checks linked test evidence |
| Repository workflow | Implemented | Links local Git repos; proposes changes in Dagsmith's own bare copy; diffs, decisions, apply as new branch, revert; never checks out or merges into user's working branch |
| Sandbox test execution | Partial | Python `unittest` in Docker only; other languages are noted but not run; tested code can forge results |
| Inspections and releases | Implemented | Inspections and local release records with manifests/checksums; no push, publish or deploy |
| CI orchestration | Missing | No remote CI trigger or result ingestion |
| Deployment and operations | Missing | No staging/production deployment, monitoring, incidents or rollback execution |
| Multi-user access | Missing by design | One local token and one operator |

### 4.5 Research, knowledge, documentation and academic work

| Capability | Current state | Evidence and limits |
|---|---|---|
| Knowledge library | Implemented | Document upload, text extraction, SQLite full-text search, exact-quote verification and cited answers |
| Research | Narrow | Bundled datasheets and fixed catalog; no live web research, distributor lookup or OCR |
| Engineering documentation | Fixed output | Generated from stored engineering results |
| Academic papers | Implemented in working tree; uncommitted | Paper/thesis types, ordered chapters, references, project evidence linking, library search, citation-controlled drafting and local Markdown/HTML/DOCX/PDF exports. M1 targeted backend tests: 11 passed with a fake provider; migration `0013` temp-database upgrade/downgrade passed |
| Academic integration | Uncommitted | New route, navigation entry, icons, styling, backend migration and `Academic` page tests (4 passed); full frontend suite 33 files / 231 tests passes; real DB remains at `0012` until owner approval |

### 4.6 Assistant, voice, vision and camera

| Capability | Current state | Evidence and limits |
|---|---|---|
| Text assistant | Implemented with closed intents | Can propose supported actions; cannot approve physical or high-risk actions |
| Text-to-speech | Optional external local service | KokoroTTS at localhost; unavailable if service is not running |
| Speech-to-text | Optional, unverified in baseline | faster-whisper model is not installed in baseline; code refuses clearly when missing |
| Camera and vision | Fixed-rule image analysis | Opens camera only on explicit click; no image retained; not validated on real lighting/lenses/objects |

### 4.7 Actions, safety and recovery

| Capability | Current state | Evidence and limits |
|---|---|---|
| Fixed-argv tool runner | Implemented | No shell, clean environment, timeout, output cap, Windows Job Object memory/process limits, redaction and audit |
| Physical approvals | Implemented | One use, expires in 10 minutes, bound to firmware hashes, port, device identity and checklist; only API decision approves; text/voice cannot approve |
| High-risk operations | Refused by design | `POWER_CONTROL` and `HIGH_RISK_OPERATION` require approval and are not implemented as general actions |
| Docker sandbox | Implemented | Hardened container, no network, read-only root, non-root, limits; requires Docker installed and image present |
| Backup and restore | Implemented | Consistent SQLite backup plus projects, library, board/reference data and change Git bundles; no overwrite restore; no automatic schedule |
| Recovery | Implemented | Interrupted work waits for a person after restart; no silent resume of potentially billable model calls |

## 5. Integration inventory

| Integration group | Items | Current status |
|---|---|---|
| AI providers | Anthropic, OpenAI, Ollama, OpenAI-compatible | Abstraction implemented; real paid providers not verified in this baseline; local model health/fallback exists |
| Capability discovery | 16 tools: git, node, docker, platformio, zig, arduino-cli, esp-idf, kicad, ngspice, wokwi, freecad, calculix, ros2, gazebo, opencv, ollama | Version/discovery implemented; 11 have self-tests; only tested tools count as working |
| EDA registry | 18 electronics tools | Catalog and recommendation rules; only KiCad and ngspice have working execution paths |
| Sandbox | Docker Desktop plus pinned Python image | Real Docker tests previously passed; absent Docker disables execution, never falls back to host |
| Voice | KokoroTTS, optional faster-whisper | Local HTTP TTS; STT requires optional package and local model |
| Camera | ffmpeg | Optional local dependency |
| Git | System Git plus Dagsmith-owned bare copies | Used for project history, repository changes and restore bundles |
| Knowledge | SQLite FTS5 | Local only; no vector database |
| CI | GitHub Actions workflow | Workflow exists for Windows jobs; actual GitHub Actions pass not verified in this audit |
| External build tools | PlatformIO/ESP32 toolchain, Zig, FreeCAD/CalculiX, KiCad/ngspice | Optional and discovered at runtime; live checks are separate from automatic non-live suite |

## 6. Workflows as they run today

### Engineering project

1. Create project with description and discipline.
2. Brief and plan are generated as structured artifacts.
3. Tasks run in dependency order through specialists.
4. Supported reference designs proceed to circuit approval, firmware compile, tests, simulation, audit and documents.
5. Unsupported machines stop at explicit missing-ability or not-covered results.
6. Artifacts and files are versioned and committed locally.
7. Physical actions require separate, exact, expiring approval; no physical verification is recorded automatically.

### Software/hybrid project

1. Create project with lifecycle type and software project type.
2. Record brief, requirements, criteria, stories, risks, ADRs and milestones.
3. Start stage visits and evaluate gates with explicit evidence digest and human approval.
4. Link a local Git repository.
5. Propose a change in Dagsmith's own Git copy, inspect diff, run sandbox tests, record decision and apply as a new branch.
6. Create inspections and local release records with checksums.
7. Stages from CI/CD onward remain non-executable records.

### Academic paper (uncommitted)

1. Create a paper linked to a project or standalone.
2. Generate or edit outline and chapters.
3. Draft chapters with the `academic_writer` role, using project artifacts and library passages as untrusted evidence.
4. Manage references; model selects reference IDs and Dagsmith renders citation numbers.
5. Export local formats.

## 7. Missing capabilities and structural gaps

| Area | Missing or partial capability | Impact |
|---|---|---|
| Generic embedded design | Board profiles beyond ESP32 target, generic circuit synthesis, generic pin-to-pin wiring | New ideas cannot become a complete build without new code |
| Parts and procurement | Live stock/price/buy links, alternates, distributor APIs | BOM cannot be purchased directly |
| Firmware breadth | Generic peripheral blocks, board variants, bootloader/partition handling, non-ESP32 targets | Firmware remains limited to two known machines |
| Simulation | Browser simulator, coupled firmware/circuit simulation, thermal/EMC/3D mechanical simulation | Confidence ends at separate digital checks |
| Physical validation | Real board flashing/monitoring test, camera/vision calibration, bench capture | All hardware claims remain unverified |
| Enclosure/mechanical | Parametric CAD, STL/STEP generation for project packs | Project output lacks case/enclosure artifacts |
| Software QA | Generic test adapters beyond Python unittest; coverage/static/security tooling; tamper-resistant evidence | Repository verification is narrow and self-reported tests can lie |
| Delivery | CI ingestion, deployment, operations, monitoring, rollback | Lifecycle is metadata-only after build/release |
| Hybrid coordination | Shared cross-domain evidence is still mostly record-based | Hardware/software links are visible but not deeply validated |
| Multi-user/public use | Identity, ACL, per-project roles, audit tamper evidence | Single operator on localhost only |
| Academic work | Uncommitted, not in real DB; targeted backend and frontend checks pass, but owner commit, migration and manual browser review remain | Integration is reviewable, but not yet on the committed baseline or real database |
| Observability/performance | Durable structured logs, metrics, slow tool/page/start timings | Harder to diagnose long-running or degraded behaviour |

## 8. EdgeTechLab feature-gap matrix

EdgeTechLab features below are based on its public landing page. "Dagsmith" status reflects this repository only.

| EdgeTechLab feature | EdgeTechLab observation | Dagsmith current state | Gap and recommended direction |
|---|---|---|---|
| One-line idea to full build | Describes a gadget in one line and returns parts, wiring, code, checks and outputs | Engineering planner accepts an idea but most execution is limited to two reference machines | Build a guided embedded-build flow on the existing project/plan/artifact model; do not replace Core |
| Board selection | ESP32, ESP32-C3, ESP32-S3, Arduino Nano, Pi Pico choices | Firmware is compiled only for `esp32dev`; approval is bound to `esp32dev` | Add versioned board profiles and board-aware compiler/approval metadata |
| Parts with buy links | Parts list with shop links | Bundled verified component catalog and simple procurement list; no buy links or stock | Add optional supplier link fields first; add APIs only with owner approval and credentials policy |
| Pin-to-pin wiring | Visual wiring with movable wires | Fixed circuit families with rule-checked wiring and KiCad export | Add generic wiring graph schema and deterministic pin/peripheral rules |
| Firmware code | Generated project-specific code | Fixed templates for watering and sorter; PlatformIO compile | Add reusable firmware blocks and template registry; verify compilation per board |
| Fry check | Rule checks for destructive mistakes | Strong safety/rule checks for supported circuits | Generalize deterministic rule engine and show findings before compile/run |
| Browser simulator | 3D browser simulation before buying | Digital twin exists for Microfactory and 3D views for generated circuits; no general browser simulator | Add a browser-friendly logic/view simulator first; consider optional co-simulation later |
| Flashing | Flashing from the app | Physical approval path exists only for watering esp32dev, never live-tested; other firmware refused | Generalize approval checklists and board detection; keep click-only, hash-bound, single-use gate |
| PCB Gerbers | PCB output | KiCad PCB flow for three supported designs; Gerbers/drill output where KiCad is installed | Extend design templates and validation; do not claim fabricated until ordered/tested |
| STL/case | Enclosure output | No general CAD or STL workflow | Add parametric enclosure stage on FreeCAD or approved CAD adapter |
| Project pack | Downloadable complete project | Projects have folders, artifacts, documentation and local releases | Add deterministic project-pack export with manifest and checksums |
| Ready example builds | Several ready-made projects | Plant waterer and Microfactory are deep reference workflows | Keep them as examples; add more reference machines incrementally instead of broad fake support |

## 9. Security, safety and governance

### Present controls

- Localhost binding, trusted host allowlist, constant-time bearer-token check.
- CSP, `nosniff`, no-referrer, frame denial and no public OpenAPI/docs.
- 1 MB JSON body limit with streaming upload limits for special routes.
- Fixed-argv tool execution with no shell, clean environment, time/output/memory/process limits, redaction and audit.
- Physical approvals bound to exact artifact hashes, device identity, expiry and one-time use.
- Repository Git operations hardened against hooks, unusual config, symlinks and unexpected paths.
- Docker sandbox isolated from host files, network and root.
- Model output constrained by Pydantic schemas; project artifacts and library text are treated as untrusted content; quote verification exists.
- Voice and assistant cannot approve physical or high-risk operations.

### Residual risks

| Risk | Current state | Recommended treatment |
|---|---|---|
| Single-token full API authority | One operator has full access; no per-project ACL | Accept for local single-user; add auth/ACL before shared or remote use |
| Token in browser `localStorage` and start-link history | Accepted local risk | Keep CSP; consider one-time token exchange only if deployment scope changes |
| Dependencies unpinned transitively, no hash lock | Top-level Python packages pinned; transitive packages unpinned | Add hash-locked install for shared/public release |
| Pillow advisory | `pillow==13.0.0` affected through `PIL.ImageMath`; no patched release as of last check | Recheck advisories; avoid untrusted image paths; upgrade when fixed |
| General runner lacks filesystem/network confinement | Safe only for reviewed adapters; arbitrary generated code goes to Docker | Keep adapter code reviewed; do not run generated code in `run_tool` |
| Docker shares kernel and daemon attack surface | Strong default, not a full VM boundary | Keep image pinned and limits strict; treat untrusted code carefully |
| Sandbox test forgery | Tested code shares process with runner and can fake output | Keep disclosure; consider stronger evidence separation or coverage/independent checks |
| Local project folder permissions | Other local accounts may read projects | Owner decision on Windows ACLs or folder location |
| Audit log is local mutable DB | Useful trace, not tamper-evident | Add external/append-only log only if stronger provenance is required |
| Generated/design errors | Models can hallucinate values; rules and quotes reduce risk but do not prove hardware | Keep rule checks and require human bench review |
| No root licence | Sharing/redistribution rights unclear | Owner must choose a licence before wider distribution |
| Unverified external providers | Free/local gateways may rate-limit or fail | Keep health/fallback, configured roles and local model option |
| Academic migration and untracked work | Not yet on committed baseline; temp-database migration tests pass | Owner should review, back up and choose whether to commit `0013` before real DB migration |

## 10. Performance and reliability concerns

- Historical backend non-live suite took roughly 32 minutes; test performance is a developer-experience issue, not a functional failure.
- Startup has been observed at roughly 6-8 seconds historically; tool discovery and large project data can slow some pages.
- Tool discovery is cached for 10 minutes and runs version checks concurrently; version checks and self-tests may still take time.
- SQLite is single-writer; long writes or concurrent writes can surface busy/deadlock responses, mapped to JSON errors.
- Project orchestration is bounded to three workers, but provider traffic is further bounded per provider; rate limits can look like slow work until failure details appear.
- Large result lists and the main frontend bundle have known performance warnings; lifecycle workspace is lazy-loaded, but build warning remains.
- Logs are primarily audit database rows and process output; there is no full metrics/tracing stack.
- Backups are manual; a backup exists, but a new backup should be made before migrating to the uncommitted `0013` schema or significant upgrades.
- Best-effort recovery waits for human action after restart; this is intentional to avoid unapproved spending or actions, but it requires operator follow-up.

## 11. Dependencies and environment

| Dependency | Required or optional | Notes |
|---|---|---|
| Windows 11 | Required target | Job Objects, keychain, paths and tool discovery are Windows-specific |
| Python 3.11 | Required | Existing `.venv`; top-level dependencies pinned in `backend/requirements.txt` |
| Node.js 24+ and npm | Required for frontend build/test | Local Node 26 was observed in earlier baselines |
| Git | Required for project history and repository workflows | Git history and change bundles also use it |
| Docker Desktop | Optional but required for Code Lab/repository tests | No host fallback |
| PlatformIO / ESP32 platform | Optional for firmware builds | Toolchain/library downloads need network during setup |
| KiCad and ngspice | Optional for electronics workflows | Separate local programs |
| FreeCAD / CalculiX | Optional for CAD/FEM limited workflows | CalculiX used for one bar shape |
| Ollama or external AI provider | Required for model-driven planning/agents | Local models keep private ideas local; external providers receive prompts |
| KokoroTTS / faster-whisper | Optional voice features | STT model not installed in baseline |
| ffmpeg | Optional camera/media feature | Used by camera/vision flow |
| GitHub Actions | CI configuration | Workflow exists; running result on GitHub not confirmed here |

## 12. Verification evidence status

| Evidence class | Current status |
|---|---|
| Code and schema inspection | Completed read-only for this audit |
| Real database read-only inspection | Completed; no writes, no migration |
| Backup/restore | Existing backup present; real restore not run against user data |
| Automated current working-tree suite | `check.cmd` was started in background against temporary homes; see final note below |
| Historical automated baseline | 2,059 backend passed / 11 skipped / 58 live deselected; 81 Docker sandbox/repository passed; 32 frontend files / 227 tests; typecheck/build passed, from readiness report at `717b3c1` |
| Academic targeted backend test | Earlier run: 7 passed with fake provider |
| Simulation/generated output | Present in electronics, Microfactory twin, firmware compile and generated documents; not physical proof |
| Physical verification | None observed |
| Live provider/physical hardware checks | Not confirmed in this audit |

**Current check note:** if `check.cmd` has not completed when this audit is reviewed, treat the historical counts above as historical only and rerun `check.cmd` before release. The real database remains at `0012` and the working tree remains dirty by design until the owner decides how to handle the academic work.

## 13. Reused existing documentation

This audit intentionally does not duplicate these sources:

- `docs/ARCHITECTURE.md` and `docs/FRONTEND.md` for system shape and UI contracts.
- `docs/research/competitive-analysis/PHASE0_AUDIT_BASELINE.md` for the earlier `62e3e5e` baseline.
- `docs/research/competitive-analysis/FEATURE_COMPARISON_MATRIX.md` and `ENGINEERING_LIFECYCLE_GAP_ANALYSIS.md` for build/integrate/reuse analysis.
- `docs/production-readiness/13_FINAL_READINESS_REPORT.md`, `14_OPEN_FIXES.md` and `08_DEFECT_REGISTER.md` for detailed defect history and local-use acceptance.
- `docs/LIMITATIONS_REGISTER.md` for the detailed evidence limitations L1-L72.
- `docs/microfactory/CAPABILITY_MATRIX.md` and `docs/electronics/EDA_TOOL_REGISTRY.md` for exact workflow and tool scope.

## 14. Phase 0 conclusion

Dagsmith already has the durable foundation of an AI engineering laboratory: orchestration, artifacts, safety, approvals, repository changes, sandbox testing, engineering tools and honest evidence states. The next phase should not rebuild those parts. It should close the highest-value capability gaps in a gated sequence:

1. Preserve and resolve the uncommitted academic work; verify current full checks and real-DB migration readiness.
2. Build a generic embedded-build MVP using board profiles, parts, wiring rules, firmware templates and project-pack export.
3. Extend simulation, physical bench validation and evidence capture.
4. Broaden QA adapters and close remaining lifecycle/delivery gaps without automatic deployment.
5. Harden release quality, observability, dependencies and documentation.

The detailed proposed sequence is in `docs/roadmap/system-upgrade-roadmap.md`. No implementation beyond these Phase 0 documents should start until the owner reviews and approves the roadmap.
