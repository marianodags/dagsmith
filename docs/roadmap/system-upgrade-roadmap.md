# System Upgrade Roadmap

**Date:** 2027-01-02
**Status:** Proposed. Phase 0 audit only. No implementation is approved or started by this document.
**Baseline:** `main` at `1edefd7`, with uncommitted academic-paper work in the working tree. See `docs/architecture/system-capability-audit.md` for evidence and gaps.
**Guiding constraint:** preserve Dagsmith Core, existing workflows, existing projects and existing safety gates. Add thin, tested capabilities instead of replacing the architecture or weakening evidence claims.

## 1. Goals

Turn Dagsmith into a reliable AI engineering laboratory that can take an engineering idea from research and requirements through electronics, embedded firmware, simulation, validation, software work and documentation without overstating proof.

The main gap against a guided experience like EdgeTechLab is not the absence of a web UI. It is the lack of a general embedded-build pipeline:

- choose a supported board;
- select parts;
- build pin-to-pin wiring;
- generate or select firmware;
- run deterministic danger checks;
- simulate or compile;
- validate at the bench;
- export a complete project pack.

Dagsmith already has strong pieces for this flow. The roadmap reuses them.

## 2. Non-negotiable guardrails

1. **Keep the modular monolith.** FastAPI + SQLAlchemy/SQLite + Alembic + React; no framework rewrite and no second orchestration system.
2. **Additive migrations only.** Existing rows, project folders, artifacts, backups and approvals must survive. Test migrations on temporary copies and back up before touching real data.
3. **Code owns safety and state.** Models may propose and draft. Code computes verdicts, checks hashes, enforces limits and requires explicit human approval for physical, deployment or destructive actions.
4. **Never weaken approvals.** Keep expiry, single-use, exact-artifact binding and click-only approval. Voice and generated text cannot approve.
5. **Honest evidence classes.** Separate generated output, rule-checked output, compiled output, simulated output, host-tested output, user-reported bench results and physical verification. No automatic "physically verified" state.
6. **No automatic deployment, push, purchase or physical actuation.** Any future integration needs an explicit owner decision and gated implementation.
7. **Single-operator local first.** Do not add mandatory cloud services or heavy models. External tools remain optional and discovered locally.
8. **Tests with every slice.** Add backend unit/API tests, migration tests and frontend tests where UI changes. Keep historical regression coverage; do not delete tests to save time.
9. **Preserve user work.** No reset, clean, history rewrite, destructive merge or overwrite of uncommitted academic work.

## 3. Milestone sequence

### M0. Approval, preservation and baseline confirmation

**Type:** Governance and verification only.
**Priority:** Immediate.

**Purpose:** establish a clean starting point without discarding current work.

**Actions:**

- Owner reviews the Phase 0 audit and roadmap.
- Decide the future of uncommitted academic work: finish and commit on a branch, keep uncommitted, or fold into a later documentation milestone.
- Confirm automated baseline result from `check.cmd` on a temporary home; record exact counts and any local environment failures.
- Confirm latest backup, create a fresh backup before any migration or real-data startup.
- Decide whether the real database should remain at `0012` until the academic migration is approved.
- Keep real `data/`, `projects/` and `backups/` untouched except for an approved backup operation.

**Exit criteria:**

- Owner approves the next milestone.
- Current automated checks are recorded with evidence.
- Real database and backup state are documented.
- No uncommitted work is lost.

**Dependencies:** none.

---

### M1. Academic stabilization and documentation integration

**Type:** Finish existing work; documentation and lifecycle hygiene.
**Priority:** High.

**Purpose:** bring the uncommitted academic feature to a reviewable state and align active documentation with the current codebase.

**Reuse:**

- `academic.py`, `0013_academic_papers.py`, `test_academic.py`, `Academic.tsx`.
- Existing project/artifact/knowledge citation controls and export patterns.
- Existing UI primitives and navigation.

**Scope:**

- Verify backend academic tests, migration upgrade/downgrade on temporary databases, API validation and export formats.
- Verify frontend typecheck, full tests and build with the Academic page.
- Review export safety: filename sanitization, content escaping, no secret leakage, deterministic output where practical.
- Confirm project/artifact scope rules and citation validation against deleted or changed references.
- Add missing tests found by review.
- Update active docs that still show stale counts or stale status.
- Commit only after owner approval.

**Explicitly out of scope:** online citations, plagiarism detection, thesis templates beyond local exports, or auto-submitting to institutions.

**Exit criteria:**

- Full automated checks pass on the academic branch or approved working tree.
- Migration tested on a copy of the real database if owner approves applying `0013`.
- Frontend page exercised in a browser at desktop and narrow widths.
- No secrets or unrelated data in exports.
- Owner decides commit/merge path.

**Dependencies:** M0.

---

### M2. Guided embedded-build foundation (EdgeTechLab parity core)

**Type:** New thin capability using existing Core and artifact model.
**Priority:** Highest product value.

**Purpose:** make Dagsmith able to accept a broader embedded idea and produce a coherent, rule-checked build package. This is not a claim that arbitrary circuits or firmware will be correct.

**Reuse:**

- Projects, planning, artifacts, versioning, approvals and audit.
- Fixed-circuit rules in `circuit.py`, component verification in `components.py`/`parts.py`, firmware compile in `firmware.py`, project-pack ideas in `projects.py`/releases.
- Existing `capabilities.py` tool registry and `toolcheck.py` self-test pattern.
- Safety runner and frontend `Electronics`/`Projects` patterns.

**Scope:**

1. **Board profiles.** Add versioned board definitions with metadata, pin capabilities, voltage limits, supported toolchain and approval binding. Start with ESP32, ESP32-C3, ESP32-S3, Arduino Nano and Pi Pico only as supported increments; do not advertise a board until compile and rule tests exist.
2. **Generic parts and wiring graph.** Define a structured parts/wiring model for the guided flow, reusing verified component records and deterministic rule checks. Preserve the two existing reference circuits.
3. **Pin-to-pin wiring rules.** Check voltage mismatch, shared nets, missing ground, input/output conflicts, pin capability mismatches, duplicate pin use and basic current limits. Show every finding with rule ID and evidence.
4. **Firmware block registry.** Replace one-off template assumptions with versioned, tested firmware blocks and board/build metadata. Keep fixed reference builds working.
5. **Guided build UI.** Add a project-stage flow for board, parts, wiring, checks, firmware and output. Use existing pages and UI primitives; no separate application.
6. **Project-pack export.** Export a deterministic folder or archive with manifest, hashes, source files, firmware output, wiring, checks and limitations. No hidden state.

**EdgeTechLab gaps addressed:** one-line/guided idea flow, board selection, parts list, pin-to-pin wiring, firmware code, fry-check rules, project pack. Buy links can start as optional metadata only.

**Out of scope for M2:** browser 3D simulator, STL/enclosure, live procurement, automatic flashing and arbitrary circuit synthesis.

**Exit criteria:**

- At least two supported boards and one new non-watering reference design complete the guided flow with scripted models and real local compiler where installed.
- Every rule has known-good and intentionally-bad tests.
- Firmware build metadata identifies board, toolchain versions, hashes and source files.
- Unsupported boards or parts produce clear gaps, never fabricated output.
- Existing engineering and Microfactory workflows pass regression tests.
- No physical action occurs without explicit approval.

**Dependencies:** M0; M1 should be resolved or explicitly deferred by owner because it touches migrations and migration head.

---

### M3. Simulation, co-simulation and safer pre-build confidence

**Type:** Capability extension.
**Priority:** High after M2.

**Purpose:** reduce the gap between "compiled and rule-checked" and "likely to work", while keeping simulation claims honest.

**Reuse:**

- Existing ngspice/KiCad adapters, Microfactory twin, 3D viewer components and rule engine.
- `capabilities.py` optional-tool pattern; no mandatory heavy dependency.

**Scope:**

- Lightweight browser-friendly circuit/logic simulation view for the guided build; keep it clearly labelled simulated.
- Evaluate one optional co-simulation adapter where licence and local automation are verified. Prefer a local or user-supplied option; do not add cloud upload by default.
- Add simulation evidence links to artifacts and project packs.
- Add known-answer checks for each new simulation path.
- Add thermal/electrical limit checks only where equations and limits are sourced.

**Out of scope:** claiming exact physical behaviour, RF/EMC certification, general multiphysics or real-time HIL.

**Exit criteria:**

- Simulated runs have tool/version, inputs, output and limits recorded.
- Missing tool yields "blocked/not executed", never a pass.
- Compare-view and failure states remain distinguishable from measured bench results.
- Tests cover parser rejection, resource limits and malformed tool output.

**Dependencies:** M2 board/wiring model; tool availability on the local machine.

---

### M4. Physical validation and bench evidence

**Type:** Safety-critical validation extension.
**Priority:** High, after M2/M3 and only with owner bench access.

**Purpose:** turn computer evidence into traceable bench evidence without automating dangerous actions.

**Reuse:**

- `approvals.py`, `hardware.py`, `safety.py`, board detection and existing bench-test records.
- One-time approval, device binding and audit.

**Scope:**

- Generalize approval binding from `esp32dev` to supported board profiles and exact firmware/project artifacts.
- Define per-design safety checklists; keep refusal when no checklist exists.
- Capture bench observations with operator, timestamp, conditions, measured values and evidence attachment or note.
- Separate user-reported measurements from machine-observed values.
- Add a first real board validation procedure with pump/motor disconnected.
- Improve serial/log capture limits and redaction.

**Out of scope:** automatic motor/power actuation, unattended testing, high-voltage testing, autonomous fault recovery.

**Exit criteria:**

- At least one controlled bench session is recorded by the owner and labelled user-reported.
- Invalid/stale approval, changed firmware, wrong board/serial and expired approval are refused in tests.
- No path promotes bench result to "physically verified" without a real recorded procedure and owner decision on state naming.
- Physical safety remains code-enforced.

**Dependencies:** M2 firmware/board metadata; M3 optional; real hardware available; owner approval for each bench action.

---

### M5. Software QA, CI and release-depth completion

**Type:** Extend existing SDLC foundation.
**Priority:** Medium-high.

**Purpose:** make software verification useful beyond Python `unittest` while preserving the local-first and no-auto-deploy rule.

**Reuse:**

- `sdlc.py`, `repositories.py`, `sandbox.py`, `sdlc_domain.py` six test states, release records and trace links.
- Existing Git change/diff/approval workflow.

**Scope:**

- Add optional test adapters for Node/TypeScript test runners and common project scripts, with strict path/config validation and sandbox limits.
- Better evidence capture from real exit codes, logs, JUnit and version/hash metadata.
- Add dependency/static/security scanning adapters where tools exist locally; missing tools are blocked.
- Add read-only CI status ingestion for GitHub repositories after owner supplies/approves credentials in keychain; no automatic push or workflow mutation by default.
- Expand release manifests and project-pack checksums.
- Keep CI/CD, deployment, operations, maintenance and feedback stages clearly marked as records until real gated implementations exist.
- If deployment work is later approved, design separate staging/production approval objects bound to release hash, environment and rollback plan; never use voice or automatic approval.

**Out of scope for this milestone unless separately approved:** automatic PR creation, push, merging, deployment, infrastructure provisioning and production operations.

**Exit criteria:**

- At least one non-Python test workflow runs in Docker with honest pass/fail/blocked states.
- Tamper and result-forgery limitations remain stated; evidence is tied to files/commits.
- CI status read does not store raw tokens in project files.
- Release output is reproducible and checksum-verified.
- Regression suite and safety tests pass.

**Dependencies:** M0; existing Git/Docker environment; owner decision on remote CI credentials.

---

### M6. Mechanical/enclosure and complete project deliverables

**Type:** Design-output extension.
**Priority:** Medium.

**Purpose:** close the project-pack gap for physical builds without building a general CAD system.

**Reuse:**

- FreeCAD/CalculiX adapter path, calculations, project files, manifest/export.

**Scope:**

- Add a parameterized enclosure/enclosure-plate workflow for supported board/parts dimensions using verified dimensions; generate STEP/STL only through an installed CAD adapter.
- Add known-dimension tests and clear "not tested for fit/printability" limits.
- Expand mechanical checks beyond the straight bar only when a formula or FEM case has a known-answer test.
- Include generated CAD files, source scripts and hashes in the project pack.

**Exit criteria:**

- A supported project exports an enclosure or mounting artifact with dimensions traceable to verified sources.
- Missing FreeCAD yields a clear blocked result, never a fake file.
- Checksums and regeneration instructions are recorded.
- No claim of physical fit until the owner prints/builds and checks it.

**Dependencies:** M2 verified dimensions; optional FreeCAD/CalculiX.

---

### M7. Research, academic and workspace experience

**Type:** Productivity and UX integration.
**Priority:** Medium.

**Purpose:** improve research and documentation without adding unsafe network autonomy.

**Reuse:**

- Knowledge library, cited answers, academic module, existing UI shell and command palette.
- Existing artifact/evidence views.

**Scope:**

- Integrate Academic into project overview and documentation flows.
- Improve document ingestion, OCR option if owner approves local dependency, and research citation UX.
- Add optional supplier/stock link metadata only after explicit policy decision; no scraping or purchases.
- Improve onboarding for new projects, clearer next actions and responsive layout checks.
- Keep command palette navigation-only unless a separately approved mutation design preserves approval gates.

**Exit criteria:**

- Academic module is fully tested and documented; no empty or broken navigation states.
- Citations remain reference-controlled and quote-verified.
- Accessibility/zoom checks are recorded; no HTML injection.
- Supplier integrations remain optional and policy-compliant.

**Dependencies:** M1; optional knowledge improvements.

---

### M8. Hardening, observability and release readiness

**Type:** Cross-cutting hardening.
**Priority:** Continuous; final gate before wider sharing.

**Purpose:** make the lab reliable enough for sustained use and eventually wider distribution.

**Reuse:**

- Existing CI, safety tests, backup system, audit log, diagnostics.

**Scope:**

- Pin and hash Python transitive dependencies; resolve or consciously accept the Pillow advisory when a patched release exists.
- Confirm GitHub Actions pass on the actual repository; keep local `check.cmd` aligned.
- Add structured rolling logs and simple timing metrics for startup, tool discovery, long tasks and large result lists.
- Address known performance issues only after measurement: tool page latency, large lists, startup time and frontend chunk warning.
- Add clean-PC install verification.
- Decide repository licence.
- Obtain an independent security review before shared, multi-user or public release.
- Document backup schedule or keep manual reminder clear.
- Reconcile stale docs and old test counts.

**Exit criteria:**

- Current full checks, CI and clean-install evidence recorded.
- No open high-severity security finding.
- Dependency lock/hash strategy approved.
- Licence and release scope chosen by owner.
- Performance measurements documented.

**Dependencies:** all prior milestones; owner release decision.

## 4. Priority and dependency summary

| Order | Milestone | Product value | Risk | Dependency |
|---|---|---|---|---|
| 0 | M0 Approval and baseline preservation | Essential | Low | None |
| 1 | M1 Academic stabilization | Medium | Low-medium | M0 |
| 2 | M2 Guided embedded-build foundation | Very high | Medium-high | M0, M1 or deferred head decision |
| 3 | M3 Simulation and co-simulation | High | Medium | M2 |
| 4 | M4 Physical bench validation | High | High safety sensitivity | M2, hardware, owner |
| 5 | M5 Software QA/CI/release depth | Medium-high | Medium | M0 |
| 6 | M6 Enclosure and deliverables | Medium | Medium | M2 |
| 7 | M7 Research/academic/UX | Medium | Low-medium | M1 |
| 8 | M8 Hardening and release | Essential for sharing | Medium | All |

M3 and M5 can run in parallel with M4 only if they touch disjoint modules and migrations are coordinated. One migration owner per slice avoids Alembic head conflicts.

## 5. Test and evidence strategy

Every implementation slice must include:

- **Unit tests:** pure rules, parsers, schemas and known-answer calculations.
- **API tests:** validation, refusals, stale evidence, auth and error paths.
- **Migration tests:** fresh database and copy of previous schema with data preserved.
- **Frontend tests:** loading, empty, error, interactive and approval states.
- **Safety tests:** negative cases are mandatory; proving a safe input works is not enough.
- **Regression runs:** existing backend, sandbox/repository and frontend checks must stay green.
- **Evidence labels:** each artifact must keep its real state and must not inherit a stronger state from a later task.

Do not count skipped, blocked or missing-tool checks as passes. Do not claim live tool or provider verification from mocks.

## 6. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Scope explosion from trying to match every EdgeTechLab feature at once | Ship M2 as a narrow guided MVP with two boards and one new reference build; expand only with tests |
| Rule engine gives false confidence | Show rule scope, source of limits and explicit limitations; require bench validation |
| Firmware generation for arbitrary boards is unreliable | Board profiles and firmware blocks must pass real compilation and rule tests before being offered |
| Migrations conflict with uncommitted academic `0013` | Resolve M1 head first or assign a single migration owner and sequence migrations |
| Real user data damage | Temporary homes for all checks; backup before real migration; read-only inspection otherwise |
| Approval bypass | Keep code-owned approvals, exact hashes, expiry and single use; never move approval logic into prompts |
| Generated code executes on host | Keep Docker sandbox; `run_tool` only for reviewed adapters |
| Test forgery in sandbox | Keep disclosure, review diffs and add independent evidence/coverage where practical |
| Secret leakage | Keychain/env only, redaction, no secrets in exports/logs/tests |
| Heavy tools slow the PC | Optional tools, concurrency limits, lazy loading, no mandatory heavy model/service |
| CI or dependency drift | Hash-locked dependencies, observed CI run, regular check execution |

## 7. Explicit non-goals

- Replacing the orchestrator with LangGraph, CrewAI or another framework.
- Moving the product to cloud-only or multi-tenant architecture by default.
- Automatic purchasing, flashing, motor actuation, deployment or production operations.
- Claiming physical verification from compilation, simulation or generated documents.
- Broad web scraping or supplier integration without policy and credential handling.
- Allowing voice or model output to approve gates or high-impact actions.
- Deleting or rewriting existing history, tests or user data to simplify implementation.

## 8. Approval gate

Phase 0 stops here. The owner should review this roadmap and answer:

1. Should the uncommitted academic work be finished and committed before starting new milestones, or kept separate?
2. Which next milestone is approved: M1 stabilization, M2 guided embedded-build foundation, or another priority?
3. When may the real database be backed up and migrated from `0012` to `0013`?
4. Which boards and one new reference build should be first in M2?
5. Is CI/dependency hardening (M8 items) approved early, or deferred until after feature work?

No code changes, migrations on real data, commits, pushes, hardware actions or configuration changes should occur until the owner approves.
