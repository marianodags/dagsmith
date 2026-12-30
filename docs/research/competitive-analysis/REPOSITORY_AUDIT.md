# Dagsmith Repository Audit

**Audit date:** 2026-12-30  
**Repository:** `https://github.com/marianodags/dagsmith` (local checkout)  
**Commit audited:** `c832e60` (`Add an electronics lab, real circuit simulation, safer runs and a livelier look`)  
**Working tree:** dirty by design. At audit start Git reported 76 modified tracked files and a large set of untracked modules, tests, migrations, frontend files, docs and `marketing/`. All user work was inspected read-only and preserved.  
**Baseline tests (executed, not assumed):** see [Baseline verification](#baseline-verification).

> Scope rule followed: this audit inspects the repository before any feature work. No existing Dagsmith Core or orchestrator was replaced. Proposed changes are labelled as proposals in the design documents under this directory.

---

## 1. Repository shape

| Area | Location | What exists |
|---|---|---|
| Backend API | `backend/dagsmith/main.py` | FastAPI app, token guard, request size guard, trusted-host middleware, project/task/artifact/provider/model/settings/backup routes, mounts routers |
| Core orchestrator | `backend/dagsmith/core.py` | Database-backed rounds, DAG tasks, bounded parallel execution, retry/redo/cancel/recover, artifact versioning, approval gates |
| Agent registry | `backend/dagsmith/agents.py`, `registry.py`, `base.py`, `maturity.py` | 22 agent definitions (2 Core + 20 specialists), Pydantic artifacts, skill/gap registry, maturity metadata |
| Specialists | `research.py`, `circuit.py`, `electronics.py`, `firmware.py`, `software.py`, `simulation.py`, `quality.py`, `architects.py`, `disciplines.py`, `calculators.py`, `documentation.py`, `troubleshooting.py`, `eda.py`, `pcb.py`, `parts.py`, `components.py`, `microfactory*.py`, `camera.py`, `vision.py` | Fixed engineering workflows for two known machines plus textbook calculators, simulation helpers, EDA/PCB, component library, vision rules and Microfactory digital twin |
| Knowledge and memory | `knowledge.py` | SQLite FTS5 documents/chunks, search, exact-quote verification, per-task passages injected into model prompts |
| Conversation and voice | `assistant.py`, `voice.py`, `frontend/src/pages/Talk.tsx` | Closed-intent chat, rules that refuse approvals/delete/settings/hardware/keys/purchase, local faster-whisper STT hook, KokoroTTS `am_liam` speech |
| Safety and approvals | `safety.py`, `approvals.py`, `hardware.py`, `sandbox.py`, `code_lab.py` | Safety classes, single `run_tool` runner, Job Object limits, redaction, physical one-time approvals, Docker Python sandbox, manual code lab |
| Project storage and Git | `projects.py`, `backup.py`, `config.py` | Per-project folder under `projects/`, folder allow-list, safe local Git init/commit on save, backup/restore |
| Providers/models | `providers.py`, `model_health.py` | Anthropic, OpenAI, Ollama and OpenAI-compatible HTTP providers; keyring/env keys; model roles; fallback/rest health |
| Tools | `capabilities.py`, `toolcheck.py`, `eda_registry.py`, `electronics.py` | 19 listed desktop/tool capabilities, self-tests, electronics tool registry (18 tools), strict SPICE parsing and runners |
| Database | `db.py`, `migrations/versions/0001..0010` | SQLAlchemy models with Alembic; SQLite; runs migrations at startup |
| Frontend | `frontend/src/` | React 19, TypeScript, Vite, Tailwind 4, hash routing, 13 top-level pages plus project workspace tabs and lazy electronics page |
| Tests | `backend/tests/`, `frontend/src/**/*.test.*` | pytest backend suite; Vitest + Testing Library frontend suite; `check.cmd` runs both plus build |
| Docs | `docs/` | Architecture, agents, database, workflows, tools, voice, safety, roadmap, limitations, test strategy, electronics and Microfactory documents |

### 1.1 Backend module inventory at audit time

- **Core and platform:** `main.py`, `db.py`, `core.py`, `agents.py`, `base.py`, `registry.py`, `maturity.py`, `projects.py`, `backup.py`, `config.py`, `providers.py`, `model_health.py`, `safety.py`, `approvals.py`, `recovery.py`.
- **Engineering specialists:** `research.py`, `circuit.py`, `electronics.py`, `firmware.py`, `software.py`, `simulation.py`, `quality.py`, `verdicts.py`, `architects.py`, `disciplines.py`, `calculators.py`, `documentation.py`, `troubleshooting.py`.
- **EDA/PCB/parts:** `eda.py`, `eda_registry.py`, `ngspice_run.py`, `spice.py`, `spice_examples.py`, `pcb.py`, `parts.py`, `components.py`, `reference.py`, `component_library.json`.
- **Microfactory/reference projects:** `microfactory.py`, `microfactory_board.py`, `microfactory_circuit.py`, `microfactory_electronics.py`, `microfactory_firmware.py`, `microfactory_protocol.py`, `microfactory_rules.py`, `microfactory_spice.py`, `microfactory_twin_run.py`, `microfactory_firmware_base/`, `microfactory_host/`, `power_supply.py`, `power_supply_base/`, `pcb_base/`.
- **Code/sandbox/vision/camera:** `code_lab.py`, `sandbox.py`, `camera.py`, `vision.py`, `twin.py`.
- **Knowledge/assistant/voice/tools:** `knowledge.py`, `assistant.py`, `voice.py`, `capabilities.py`, `toolcheck.py`, `hardware.py`.

There is no `sdlc` module, no lifecycle engine, no requirements table, no test-plan/release/deployment/operations module, and no CI integration.

### 1.2 Database tables already built (migrations 0001–0010)

`projects`, `ai_providers`, `model_configurations`, `ai_calls`, `audit_logs`, `settings`, `engineering_tasks`, `task_dependencies`, `artifacts`, `decisions`, `conversations`, `messages`, `knowledge_documents`, `knowledge_chunks`, `physical_approvals`, `bench_results`, `tool_checks`, `electronics_runs`, `code_programs`, `sandbox_runs`, `microfactory_runs`, `ai_models`, `component_reviews`.

Key schema facts:

- `projects` has `id`, `slug`, `name`, `description`, `status`, `disciplines`, timestamps. **No `lifecycle_type`, `project_type`, stage state, milestones or links.**
- `engineering_tasks` are agent tasks grouped by `round`, with dependencies in `task_dependencies`. They are not SDLC stages or milestones.
- `artifacts` are versioned per `(project_id, type, version)`, JSON content, author, model, state, optional `made_with` provenance. They are immutable in practice (new versions only).
- `decisions` bind approval to one exact artifact id; `physical_approvals` bind one physical action to hashes, device and checklist.
- No tables for requirements, user stories, acceptance criteria, risks, ADRs, trace links, test plans/cases/results, builds, releases, CI runs, deployments, environments, incidents, issues or feedback.

---

## 2. Request flow map (as implemented today)

### 2.1 Engineering work request

```mermaid
flowchart TD
  U[User in React dashboard] -->|Bearer token on 127.0.0.1| API[FastAPI main.py]
  API -->|POST /api/projects| P[projects.create: slug folder + git init + initial commit]
  API -->|POST /api/projects/:id/plan| C[core.begin]
  C -->|round N+1| T1[EngineeringTask intent_engine]
  C --> T2[EngineeringTask planner depends on intent]
  T2 --> W[core._work thread + ThreadPoolExecutor max 3]
  W -->|_claim ready tasks| X[core._execute]
  X --> CTX[Context: project + current round artifacts + model role + folder + save + alive]
  X --> GAP[registry.gap checks missing ability before model/tool work]
  GAP -->|gap exists| BLOCK[Task BLOCKED with recovery record]
  GAP -->|ok| RUN[agent.run ctx]
  RUN -->|ctx.ask| PR[providers.complete with role -> model, health fallback, retry]
  PR --> VAL[Pydantic schema validation, max 3 attempts]
  RUN -->|ctx.tool| SAFE[safety.run_tool: authorize, clean env, timeout, Job Object limits, 200 KB output, redaction]
  SAFE --> AUD[audit_logs]
  VAL --> RES[Result: content JSON + files]
  RES --> SAVE[projects.save: write project folder files + Git commit]
  SAVE --> ART[Artifact row version + made_with inputs/tools/models]
  ART -->|agent.gate true| GATE[Decision needed: project AWAITING_APPROVAL, dependent tasks BLOCKED]
  GATE -->|POST /api/artifacts/:id/decision by human| C
  ART --> SETTLE[core._settle updates project status]
  SETTLE --> UI[GET /api/work poll every 3–20 s]
```

Important properties observed in code:

1. **All state is in SQLite** (`core.py` docstring). Recovery after restart marks interrupted tasks and waits for the user.
2. **The model cannot run commands.** Adapter code chooses programs; `Context.ask` returns validated Pydantic only; `Context.tool` accepts fixed exe + argument list and logs a record.
3. **Artifact inputs are enforced by code**: `_current_artifacts` exposes only the latest round's finished tasks; `made_with.inputs` records input versions; downstream gates check decisions.
4. **Approval gate is real for circuits**: `electronics_engineer` has `gate=True`; `_blocker` prevents downstream tasks until approved. Physical actions use separate `PhysicalApproval`.
5. **Failure isolation**: failed tasks block only dependents; independent branches continue. Retry/redo are explicit; automatic retry only for transient recovery kinds and capped.

### 2.2 Tool run flow

`Context.tool` → `safety.run_tool` → `safety.authorize` (checks `SafetyClass`; rejects any board-touching command unless it has a used physical approval; `POWER_CONTROL` and `HIGH_RISK_OPERATION` always need approval and currently cannot be redeemed by agents) → child process in clean environment → Windows Job Object kill-on-close + 4 GB memory + 256 process limit; time limit; output cap; secret redaction → `audit_logs` + `Context.ran` provenance.

### 2.3 Research/knowledge flow

`knowledge.search` over SQLite FTS5; passages sent to model as labelled data; model may return `library_quotes`; `knowledge.checked` keeps only quotes found word-for-word in retrieved passages; quotes stored separately under `made_with.library` so they cannot be treated as engineering evidence. No vector DB by design (Decision D7).

### 2.4 Voice and chat flow

`Talk.tsx` push-to-talk records 16 kHz mono 16-bit WAV → `POST /api/voice/transcribe` (in-memory, max 60 s, faster-whisper local) → transcript goes into the text box for user correction → `POST /api/assistant` → rules or model choose one closed intent → status/waiting/explain answers are read-only; typed `create_project` / `plan_project` call Core directly subject to rules; spoken `create_project` / `plan_project` produce a server-stored proposal that requires a **click** on Confirm; stop is rule-based and calls `core.cancel` plus `approvals.void_all`. Answers may be read by `POST /api/voice/speak` to KokoroTTS `http://127.0.0.1:7860` voice `am_liam`. No text or voice intent can approve, deploy, delete, change settings/keys, buy, or touch hardware.

### 2.5 Code lab flow

`POST /api/code/programs` → model drafts up to 12 small Python files (stdlib only, validated by AST and name rules) or user pastes files → hashes stored → user opens file and presses Run with `sha256` → Docker: pull never, network none, read-only root, non-root user, dropped caps, 512 MB, 1 CPU, 64 pids, 60 s, tmpfs `/tmp`, bind mount read-only → Docker state judged by exit code/OOM/timeout; result stored in `sandbox_runs`. The model never starts a run.

---

## 3. What is implemented, partial, planned, or missing

Legend: **Implemented** = code + tests; **Partial** = exists but narrow/limited; **Planned** = documented intent only; **Missing** = no implementation.

| Capability | State | Evidence / limit |
|---|---|---|
| Local token-protected FastAPI + React dashboard | Implemented | `main.py` Guard/require_token/TrustedHost; 13 frontend pages |
| SQLAgent-free modular monolith + SQLite + Alembic | Implemented | `db.py`, migrations 0001–0010; startup migration; model/migration match test |
| Database-backed orchestrator with DAG, 3 workers/project | Implemented | `core.py`: TopologicalSorter ordering in `_add_tasks`; ThreadPoolExecutor(3) in `_work` |
| Planning from idea via model | Implemented | `intent_engine` → `InventionBrief`; `planner` → `EngineeringPlan` with requirements, tasks, risks, `not_covered` |
| Engineering agents | Implemented (narrow domain for buildable designs) | 22 definitions; fixed known machines (watering, Microfactory) and fixed reference power supply; generic projects get plan/calculations/documents and gaps |
| Versioned artifacts and provenance | Implemented | `artifacts` unique `(project_id,type,version)`, `made_with` inputs/tools/models; no overwrite |
| Human approval gates for artifacts | Implemented | `Decision` per artifact; `gate=True` on circuit; core blockers; API decision route |
| Physical action approvals | Implemented, untested with real hardware | `approvals.py`: 10 min, one use, exact hashes/port/serial/checklist/typed name; `hardware.py`; Safety Center |
| Safety runner and audit log | Implemented | `safety.py` + tests; all key routes write `audit_logs` |
| Secret handling | Implemented (single-user) | keyring/env; keys never returned; clean child env; redaction |
| Knowledge library with exact quotes | Implemented | SQLite FTS5; quote verification; tests; no embeddings/OCR/scanned PDFs |
| Providers + model health/fallback | Implemented | Anthropic/OpenAI/Ollama/compatible; model list; health/rest; role mapping |
| Voice STT/TTS | Partial | TTS tried with real Kokoro; faster-whisper code built but not installed, so real STT untested; no wake word; VAD is faster-whisper `vad_filter=True` in STT, no separate VAD service |
| Sandbox code execution | Implemented (narrow) | Docker-only Python stdlib; manual SHA confirmation; no packages/other languages/result files; container shares Docker VM kernel |
| Engineering simulation | Partial | ngspice real via KiCad; KiCad CLI/PCB; CalculiX straight beam; Microfactory twin; no real firmware+circuit co-simulation |
| PCB/CAD | Partial | KiCad schematics/boards for fixed circuits; no FreeCAD enclosure; Blender absent; no Altium/Proteus/etc. |
| Engineering calculators | Implemented (formula scope) | 47 fixed formulas across 8 disciplines per changelog; tests; no general symbolic solving |
| Documentation generation | Implemented | Manual/assembly/safety sheet/report from stored results; no generic SDLC docs |
| Project Git history | Implemented (local only) | Auto-init, auto-commit on every save, hooks disabled, odd settings refused; no branches, merge, PR, diff review, rollback UI |
| Backup/restore | Implemented | Manual click/CLI; no schedule |
| **Dedicated SDLC subsystem** | **Missing** | No project type, stages, PRD, stories, architecture docs, code agents, branches, QA plans, builds, releases, CI, deployment, monitoring, maintenance |
| **SDLC project types** | **Missing** | `projects` has only `disciplines`; no software project type selection |
| **Hybrid lifecycle coordination** | **Missing** | No cross-domain dependency model beyond artifact inputs inside one engineering plan |
| **Requirements traceability** | **Partial** | Requirements embedded in `EngineeringPlan`; verdicts map requirement ids to evidence in `AuditReport`; no standalone requirements table or requirement↔code↔test↔release links |
| **Generic QA subsystem** | **Partial** | test_engineer runs only fixed firmware logic tests; bench tests manually reported; no generic plan/case/run model, no six-state result model, no unit/integration/E2E/API/UI/perf/a11y/dependency/security scanners |
| **Repository-aware coding agents** | **Partial** | `software_engineer` writes fixed tested PC programs; `code_lab` drafts small Python programs; neither edits an arbitrary project repository under change control |
| **Code review / PR preparation** | **Missing** | No diff review workflow, no branch/PR artifacts, independent auditor reviews engineering artifacts only |
| **Build/release management** | **Missing** | No version scheme, channels, changelog, checksums, release artifacts, release history |
| **CI/CD integration** | **Missing** | No GitHub Actions/GitLab/Jenkins/Woodpecker adapters, no CI run history, no secrets/OIDC model |
| **Deployment management** | **Missing** | No environments, manifests, staging/production, health checks, rollback plans, deployment history or production deployment approval (there is nothing to gate yet) |
| **Operations/monitoring** | **Missing** | No service health, error tracking, logs aggregation, metrics, incidents, operational reports |
| **Maintenance/feedback** | **Missing** | No issue/bug/feature/debt tracking, dependency updates, maintenance reports, feedback loop returning to earlier stages |
| **Unified tool adapter framework** | Partial | `capabilities.py` + `eda_registry.py` + `toolcheck.py` catalog tools; `safety.run_tool` executes; no generic manifest with input/output schemas, permission requirements, per-tool resource limits, health hooks beyond version check, MCP support |
| **MCP support** | Missing | No MCP client/server code, no server trust model |
| **Permission levels 1–11** | Partial | `SafetyClass` enum (10 classes) + physical approval + assistant refusal rules; no explicit numbered capability policy model per agent/project/tool, no staging permission class, no deploy permission class |
| **Voice parity with approval rules** | Implemented by refusal | Voice/text cannot approve; spoken create/plan require Confirm click; stop voids approvals; no production deployment yet to gate |
| **SDLC dashboard** | Missing | No software project pages, SDLC stage view, QA/build/release/deploy/ops/approval inbox consolidated view |
| **Local/cloud hybrid model routing** | Implemented basic | Provider roles, `auto_pick` policy (local provider may auto-pick; remote only if enabled), timeout, health rest; no hardware-aware automatic model routing by VRAM |
| **Documentation set** | Partial | Existing engineering docs are extensive; no competitive analysis/SDLC/shared-core/security assessment docs before this work; some older numbers stale |

---

## 4. Existing architecture strengths to preserve

1. **Simple, auditable core.** `core.py` is roughly 460 lines, database is the source of truth, and behavior is tested heavily. No framework rewrite is justified.
2. **Safety outside prompts.** `safety.py` owns execution; agents never get a shell or arbitrary argv; approval and board-touch checks are code. Prompt text explicitly labels task descriptions as requests that cannot change rules.
3. **Honest evidence states.** Artifacts carry states set by code after checks; UI `Proof.tsx` maps states; no state maps to physically verified. `audit_facts` rechecks files, hashes, wiring and rules instead of trusting claims.
4. **Versioned immutable artifacts with provenance.** `made_with` already records input artifact versions, tools and model attempts; this is a solid base for SDLC traceability.
5. **Explicit human gates.** Circuit approval blocks downstream work; physical approvals are one-time with hash/device binding; assistant cannot approve.
6. **Local-first privacy.** Token on localhost, keys in Windows keychain, local KokoroTTS, no telemetry, local-first model option.
7. **Separate but shared code lab/sandbox.** Generated code is data until a human runs it inside Docker; good pattern for SDLC development execution.
8. **Skill/gap registry.** `registry.py` records honest limits and tests; the queue refuses work lacking ability before spending model calls.

---

## 5. Architectural weaknesses and technical debt

| ID | Finding | Impact | Evidence | Suggested direction (not yet implemented) |
|---|---|---|---|---|
| A1 | Project model has no lifecycle type or project subtype | Software and hybrid work cannot be represented without mixing with engineering status | `db.py:63-73`; `main.py:156-167` | Add `lifecycle_type` and `project_type` via migration with defaults preserving existing projects |
| A2 | `ProjectStatus` is a single engineering-leaning enum | Cannot show SDLC stage, build/release/deployment state separately | `db.py:15-28`; `core._settle` sets engineering statuses | Keep legacy/status summary; add lifecycle stage tables/state separate from task status |
| A3 | Fixed specialist pipeline is narrow by design | Only two known machines reach compiled firmware; arbitrary engineering/software ideas hit gaps | `agents.py`, `registry.py`, `software.py`, `firmware.py` | Generalize via adapter/role architecture and explicit gap reporting; do not fake support |
| A4 | Requirements live only inside plan JSON | No requirement CRUD, IDs across rounds, ownership, acceptance trace to tests/code/releases | `agents.py:115-131`; `verdicts.py` word matching | Introduce requirements/stories/acceptance/trace tables while keeping plan artifact |
| A5 | No SDLC entities or workflow | Entire Part 4–9 of brief is absent | Route list; tables list | Design and phase as roadmap says |
| A6 | QA result model is engineering-specific | Only pass/fail logic tests + manual bench results; no six-state generic status or test plans | `quality.py:52-82`; `verdicts.py`; `bench_results` | Add generic TestPlan/TestCase/TestRun model; keep bench results as source |
| A7 | Git integration is auto-commit only | No branches, diffs, review, PR prep, conflict handling, rollback decision records | `projects.py:76-115` | Build on existing safe Git runner; add branch/change/review tables and explicit approval |
| A8 | Tool metadata is split and partial | `capabilities.TOOLS` (19) and `eda_registry` (18) differ; no unified adapter manifest/schema/health/timeout/permissions | `capabilities.py`, `eda_registry.py`, `toolcheck.py` | Unified ToolAdapter contract, registry, audit schema; reuse existing tools |
| A9 | No MCP client or server allowlist | Future MCP tools would bypass current safety model if bolted on | No MCP code | Add MCP only through same adapter policy, trust pinning, schema checks, no shell |
| A10 | Safety/permission model is class-based, not full capability policy | No per-agent/project/tool permission matrix; project-scoped file access is implicit (agents receive folder) | `safety.py:23-36`; `base.py:51-73`; `projects.py` | Add numbered permission levels/agent boundaries mapped to existing SafetyClass and approvals |
| A11 | General tool runner does not restrict filesystem/network | Trusted adapter programs could read network/files (L5) | `safety.py:158-179`; docs L5 | Keep trusted-only runner; route generated code through sandbox/isolated executors |
| A12 | Voice STT untested in real use; Wake word absent | Voice input depends on uninstalled faster-whisper and model files | `voice.py`; docs L33; roadmap | Keep optional; verify locally before claiming voice works end-to-end |
| A13 | Single bearer token, no multi-user/roles | One-user local assumption; any process with token has all API rights | `main.py:32-65` | Keep single-user baseline; document; add local session/CSRF/origin hardening later |
| A14 | Frontend navigation is engineering-only | No unified project overview for software/hybrid; no dedicated approval inbox/build/release/ops views | `App.tsx:23-37`; `FRONTEND.md` | Extend existing dashboard with lifecycle sections, reuse `/work` and panel patterns |
| A15 | Documentation drift | README says "all planned software phases are built" while roadmap lists next milestones; test counts differ across docs; README says twenty specialists vs 22 agents including core | `README.md:5-7`; `WORKSTATION_ASSESSMENT.md:22,73`; `TEST_STRATEGY.md:5-6`; `ARCHITECTURE.md:25` | Reconcile with dated baseline; distinguish implemented vs proposed |
| A16 | Large dirty working tree and untracked modules | New work could accidentally overwrite user changes; difficult review | `git status`: 76 modified, many untracked | Make small reviewable changes; no broad rewrites; tests in temp dirs |
| A17 | Pipeline assumes one task per specialist per round | No parallel feature development across milestones or stage re-entry without new plan | `core.py:_add_tasks`; `EngineeringPlan.tasks` | Keep round/tasks for engineering; add SDLC work items/stages as separate model coordinated by Core |
| A18 | Project closeout status `COMPLETED` is never set by `_settle` | Final documentation/closeout cannot be reached automatically; user sets status manually | `core.py:172-184`; `ENGINEERING_WORKFLOWS.md:4` states user sets others by hand | Keep honesty; add explicit closeout checklist and milestone state rather than auto-complete |
| A19 | Local runner leaks some info/limits | L5 filesystem/network; L50 Desktop folders readable by other accounts; L52 Docker kernel | `SAFETY_AND_SECURITY.md`; `LIMITATIONS_REGISTER.md` | Document risk acceptance and add permission levels/project scoped sandbox options |
| A20 | `COMPLETED` status is honest-gated but misleading naming | UI may show "completed" while physical proof absent; attack surface if SDLC uses same status | `core.py:172`; `Core` tests | Keep separation: engineering physical tests vs software verification states |

---

## 6. Security, safety and governance observations

**Existing controls verified in code**

- Localhost bind + per-install Bearer token + TrustedHost + body-size Guard; no `/docs` or OpenAPI route in production app; token from environment/config only.
- Project files are constrained to known folders for UI reads; symlink/junction checks on reads and writes; Git runs with fixed safe config, `core.hooksPath=/dev/null`, no fsmonitor/gpgsigning, only within project `.git`, rejects links/odd settings/subrepos.
- Generated code runs only in Docker sandbox after explicit clicked SHA confirmation; no network; drop caps; non-root; memory/pids/cpu/time limits; removed container; refused if Docker/image unavailable.
- Safety runner refuses board-touch patterns for non-physical classes; physical classes require a single-use unexpired approval bound to exact command; `POWER_CONTROL` and `HIGH_RISK_OPERATION` are always refused today.
- Prompts label user task and library text as untrusted data; model output validated against schemas; final artifact state set by code; auditor quote must exist in named evidence; no model text is executed.
- Physical approval lockout is 10 minutes, usable once, voided on stop, invalidated when files/device/circuit/firmware/audit change; typed project name + all checklist items required.

**Risks/gaps (see also `SECURITY_AND_SAFETY_ASSESSMENT.md`)**

- Single bearer token guards every API route; no per-agent permission tokens internally—any code path importing `core`/`projects` could act with full rights; trust boundary is process-wide.
- No formal permission levels 1–11 yet, no per-project tool allowlist/enforcement at `Context.tool` beyond `SafetyClass` and adapter correctness.
- General runner lacks filesystem/network isolation (trusted fixed adapters only); generated code sandbox is narrow Python stdlib and shares Docker VM kernel.
- No deployment/CI subsystem exists, so production deployment gate exists only as policy, not code. Any SDLC implementation must add a real `Approval` gate before deploy routes, not rely on prompt text.
- MCP, if added, is a major tool-trust boundary; must inherit the adapter/auth/audit/redaction model and never expose arbitrary shell or unvetted servers.
- Project folders on Desktop may be readable by other local accounts (L50); Windows ACL hardening is a user decision.
- Backup includes DB/keys? Keys are outside backup keychain; redaction catches common shapes only; secrets typed in chat may enter backups (L37).
- Real hardware never tested; simulations and paper audits are not proof.

---

## 7. Testing infrastructure observed

- `check.cmd`: backend pytest, frontend Vitest, frontend `tsc --noEmit && vite build`; stops at first failing group.
- Backend `conftest.py` enforces temporary `DAGSMITH_HOME` so tests never touch real data (regression guard); fake keyring; scripted provider fixtures.
- `@pytest.mark.live` tests use real local tools/services and skip when unavailable.
- Frontend Vitest/jsdom with 27 test files (page-level backend mocks, component tests, 3D/hologram pure logic tests, accessibility-specific role queries). Canvas getContext warnings printed by jsdom are expected in test output.
- Backend tests include core orchestration, approvals, sandbox real-attack tests, PCB, electronics, microfactory, providers/model health, backup, disciplines, voice, assistant, hardware, vision, start/own-folder guards.
- Gaps for SDLC: no tests for lifecycle types/stages/requirements/traceability/QA states/Git branch/review/CI/build/release/deploy approval/ops/hybrid coordination/dashboard SDLC/voice production-deployment refusal (because features do not exist yet).

---

## 8. Documentation consistency findings

| Document | Claim/issue | Finding |
|---|---|---|
| `README.md` | "all planned software phases are built and tested"; "Twenty specialist agents" | True only for prior engineering plan; not for SDLC. Number wording ambiguous: 22 agent definitions = 2 core + 20 specialists |
| `docs/ARCHITECTURE.md` | "22 agents"; D1–D11 decisions | Accurate for existing system; decision log stops at D11 and does not cover SDLC; diagram says 22 agents |
| `docs/AGENT_ARCHITECTURE.md` | 22 agents; "Not built: memory scopes and decision engine" | Accurate; automation/skill registry detail lives in `registry.py` |
| `docs/DATABASE_DESIGN.md` | Planned: `engineering_decisions`, `risk_assessments`; requirements live inside plan artifact | Consistent with audit; SDLC schema is not planned there yet |
| `docs/IMPLEMENTATION_ROADMAP.md` | Older engineering phases 0–10; next milestone hardware bench, LTspice/QSPICE, STT, Microfactory phases 4–6, more parts | Outdated relative to uncommitted 0.5.0 features; needs extension for SDLC roadmap |
| `docs/TEST_STRATEGY.md` | Says 1,554 backend and 165 frontend tests | Frontend baseline is now 187; backend baseline below is authoritative for this audit |
| `docs/WORKSTATION_ASSESSMENT.md` | Historical snapshot says 640 backend/90 frontend tests at its start, 22 agents | Historical doc; do not treat as current counts |
| `docs/ENGINEERING_WORKFLOWS.md` | 10-stage engineering workflow table with outputs | Outputs such as `DatasheetReference`, `SystemArchitecture` are largely conceptual/inside plan artifacts; only implemented artifacts are the agent output types |
| `docs/CHANGELOG.md` | 0.5.0 unreleased with large list | Matches current dirty working tree; treat as unreleased |
| `docs/LIMITATIONS_REGISTER.md` | L1–L69 detailed honest limits | Valuable; SDLC limitations must be added with new work |
| `docs/microfactory/`, `docs/electronics/` | Detailed design/validation docs | Engineering-only; no contradiction found with audit |

---

## 9. Integration opportunities (high level)

- Extend existing `SafetyClass`, `approvals`, `run_tool`, `projects.save`, `artifacts`, `audit_logs`, `decisions` rather than creating a parallel security or project system.
- Reuse `projects.py` Git plumbing (safe config, symlink rejection) for SDLC branches/commits/PR preparation; extend with explicit branch/change/diff records and approval before merge/push.
- Reuse `code_lab.py`/`sandbox.py` as first development execution adapter; generalize sandbox profiles (Node, Python packages, build tools) only behind explicit image pinning and resource limits.
- Extend `capabilities.py` tool catalog into unified `ToolAdapter` manifests; include existing 19 capabilities and new CI/deploy/test adapters as INTEGRATE, not vendored forks.
- Reuse `knowledge.py` exact-quote RAG for SDLC docs/research; add document understanding (pypdf already dependency) and optional OCR later.
- Keep KokoroTTS + faster-whisper; add VAD if local STT is installed; do not replace Kokoro without approval.
- Model routing already supports roles/health; add capability/cost/latency hints for 4 GB VRAM and optional cloud providers.

---

## 10. Baseline verification

Commands executed on 2026-12-30 from repository root; no source files changed before baseline.

### 10.1 Git baseline

- HEAD: `c832e60`
- 76 modified tracked files; large untracked set (new modules, tests, migrations 0008–0010, docs, frontend components/pages, `marketing/`).
- Existing user work preserved; no reset/checkout/stash performed.

### 10.2 Frontend tests (executed)

`cd frontend; npm test`

- Result: **27 test files passed, 187 tests passed** (Vitest, jsdom; canvas getContext warnings only).
- This supersedes stale "165 screen tests" in older docs.

### 10.3 Backend tests (executed)

`cd backend; ..\.venv\Scripts\python.exe -m pytest -q`

- Result: **1961 passed, 1 failed, 2 skipped, 1 warning in 1220.36s (20 min 20 s)**; 1964 collected.
- Only failure: `tests/test_toolcheck.py::test_the_real_tool[arduino-cli]`. Error detail: `"It starts, but its first-time setup is not done. That downloads files, so Dagsmith does not do it. Run: arduino-cli core update-index"`. This is an existing local tool setup condition, not a code failure and not caused by this audit (no source files were changed).
- Two live tests skipped when their service/program was unavailable; no pass is claimed for them.
- The suite is slow because firmware tests compile C++ with Zig/PlatformIO and run real local tools; on this workstation it needs roughly 20 minutes.

### 10.4 Frontend production build (executed)

`cd frontend; npm run build`

- Result: **passed** (`tsc --noEmit && vite build`; built in 959 ms). Vite warned that some chunks exceed 500 kB (`stage-DOXLDpv3.js` 615.64 kB, `index-zArERk8K.js` 513.95 kB); warning only, no build error.

### 10.5 Known untested/not executed here

- No real hardware was connected, flashed, powered or measured.
- No real board tests, no LTspice/QSPICE live runs, no real speech-to-text run (not installed), no live paid-provider keys tested in this audit.
- Full baseline suite has one environment-related live failure (`arduino-cli` first-time setup missing) and two skips; see §10.3. No source code was changed, so no after-change test run is needed for this documentation-only deliverable.

---

## 11. Audit conclusion

Dagsmith is a mature, safety-conscious **engineering design laboratory** with a solid Core: versioned artifacts, structured agents, a database-backed DAG orchestrator, approvals, audit logs, a locked sandbox, and honest verification states. It is **not yet a unified engineering + software laboratory**: SDLC requirements, roles, workflows, tool adapters, deployment gates, operations and dashboard areas are largely absent. The correct path is to add lifecycle systems around the existing Core and orchestrator, not to replace them. The detailed design and phased implementation plan are in the companion documents in this directory.
