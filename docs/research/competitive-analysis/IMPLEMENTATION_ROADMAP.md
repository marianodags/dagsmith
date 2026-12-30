# Dagsmith Implementation Roadmap — Engineering + SDLC Laboratory

**Date:** 2026-12-30  
**Status:** Phase 0 (audit and design baseline) completed in this work. **Phases 1–9 are proposed and not yet implemented.** No source code was changed by this research deliverable except documentation under `docs/research/competitive-analysis/` and updates to existing architecture/roadmap docs.  
**Guiding rules:** preserve existing Core/orchestrator; additive Alembic migrations only; keep backward compatibility; never weaken approvals; no production deployment or physical operation without explicit human approval; no claim of verification without executed evidence; one small reviewable slice at a time.

Existing baseline (executed 2026-12-30): see `REPOSITORY_AUDIT.md` §10 and `TESTING_AND_VALIDATION_PLAN.md` §1. Frontend: 27 files / 187 tests passed; `npm run build` passed. Backend: 1961 passed, 1 failed (`test_the_real_tool[arduino-cli]`: local first-time setup not done; no code change), 2 skipped, 20 min 20 s. All work must keep the suite at or above this baseline and explain the existing failure until the local tool is configured.

---

## 0. Architectural guardrails for every phase

1. **Dagsmith Core stays**: FastAPI + SQLAlchemy/SQLite + Alembic + React dashboard + existing `core.py` orchestrator and `base.py` Context/tool model.
2. **Additive schema**: every migration adds nullable columns/tables with safe defaults; existing rows get `lifecycle_type='engineering'`, no enum value removal, no destructive migration.
3. **Structured artifacts first**: agents exchange typed Pydantic artifacts; code sets verification state; model text never advances a state or approves.
4. **Code owns authority**: permission checks, approvals, timeouts, limits, redaction and audit live in code (`safety.py`, `approvals.py`, new policy module), never in prompts.
5. **Honest statuses**: QA result statuses exactly distinguish `not_executed`, `passed`, `failed`, `skipped`, `blocked`, `inconclusive`; compiling never equals verified.
6. **No automatic high-impact action**: production deployment, destructive operations, physical operations, credential use and purchases always require explicit clicked approval bound to exact artifact/hash/plan; voice never bypasses.
7. **Local-first for 4 GB VRAM / 16 GB RAM**: no mandatory heavy model/service; lazy load; background task caps; CPU fallback; cloud providers optional and explicit.
8. **Testing rule**: each phase adds unit + API tests; frontend tests for UI; migration test; regression run of full existing suite before and after.
9. **Documentation alongside code**: update `docs/DATABASE_DESIGN.md`, `docs/ARCHITECTURE.md`, `docs/AGENT_ARCHITECTURE.md`, `docs/TEST_STRATEGY.md`, `docs/SAFETY_AND_SECURITY.md`, `docs/LIMITATIONS_REGISTER.md`, `docs/CHANGELOG.md` when a phase lands.

---

## Phase 0 — Repository Audit and Baseline (COMPLETED in this deliverable)

**Objectives:** inspect entire repo; establish executable baseline; document current architecture and gaps; validate existing tests; produce research/design documents; preserve all user changes.

**Completed:**

- Read core backend/platform/security/storage/agents/tools/frontend/docs/tests; no source changes.
- Documented request flow, capabilities, weaknesses, technical debt and security risks in `REPOSITORY_AUDIT.md`.
- Engineering lifecycle gap analysis in `ENGINEERING_LIFECYCLE_GAP_ANALYSIS.md`.
- Competitive product/open-source research, comparison matrix, SDLC/shared-core/agent/tool/security/UX/ADR designs in companion files.
- Baseline tests executed (frontend 187 passed and build passed; backend 1961 passed, 1 environment failure, 2 skipped; no real hardware or STT run).

**Deliverables:** `REPOSITORY_AUDIT.md`, `COMPETITIVE_PRODUCT_ANALYSIS.md`, `OPEN_SOURCE_REPOSITORY_ANALYSIS.md`, `FEATURE_COMPARISON_MATRIX.md`, `ENGINEERING_LIFECYCLE_GAP_ANALYSIS.md`, `SOFTWARE_DEVELOPMENT_LIFECYCLE_DESIGN.md`, `SHARED_CORE_ARCHITECTURE.md`, `AGENT_ARCHITECTURE.md`, `TOOL_INTEGRATION_ARCHITECTURE.md`, `SECURITY_AND_SAFETY_ASSESSMENT.md`, `DASHBOARD_UX_PROPOSAL.md`, `IMPLEMENTATION_ROADMAP.md`, `TESTING_AND_VALIDATION_PLAN.md`, `ARCHITECTURE_DECISION_RECORDS.md`; updates to existing architecture/roadmap docs.

**Phase 0 acceptance:** docs exist, citations/facts are honest, existing tests unchanged and passing, no source edits.

---

## Phase 1 — Architecture and Data Model (PROPOSED)

**Objectives:** define and create shared lifecycle model, additive schema, migrations and permission foundation so both lifecycles and hybrid projects share Core without disturbing current behaviour.

**Required changes:**

- Add `projects.lifecycle_type` (`engineering` default, `software`, `hybrid`) and `projects.project_type` (engineering discipline/value or 13 SDLC types). Backfill existing rows to `engineering`/`general` (or existing discipline default).
- Add tables: `lifecycle_stages` (project lifecycle stage records), `requirements`, `requirement_links`, `risks`, `decisions`/ADRs (separate from artifact `decisions` or clearly named `engineering_decisions`/`architecture_decisions`), `review_records`, `design_changes`, `milestones`.
- Define canonical stage catalogs and transition rules in code (`lifecycle.py` or similar) for Engineering 10 stages, SDLC 10 stages and hybrid coordination.
- Define permission levels 1–11 as code constants mapped to existing `SafetyClass` and approval types; add project-scoped policy check helper (read-only/research/generate/modify/tools/simulate/git/release/staging/production/physical). Keep existing `SafetyClass` and physical approvals intact.
- Add event/audit action names and trace link relations.
- Migration `0011_lifecycle_foundation.py`, model updates in `db.py`, migration/model parity test update.
- API: `GET/PATCH /api/projects/{id}/lifecycle` (read/update lifecycle type with guard rules), read endpoints for requirements/risks/stages (CRUD in next phase if not minimal).
- Update `docs/DATABASE_DESIGN.md`, `ARCHITECTURE.md`, `LIMITATIONS_REGISTER.md`.

**Affected modules:** `backend/dagsmith/db.py`, new `lifecycle.py`/`permissions.py`, `main.py`, `migrations/versions/`, `backend/tests/`, `frontend/src/api.ts` types (optional read-only), docs.

**Dependencies:** Phase 0; existing migrations 0001–0010; no dependency on external tools.

**Risks:** schema drift between `db.py` and Alembic; touching `Project` response breaks frontend/tests; over-constraining stage state before workflow semantics proven. Mitigate with nullable/default columns, additive output fields, parity test, feature flag/read-only initially.

**Acceptance criteria:**

- All existing tests pass unchanged.
- New migration upgrades fresh and existing DB (temp test DB copied/migrated) and matches SQLAlchemy metadata.
- Existing projects remain `engineering` and continue to plan/run exactly as before.
- API returns lifecycle/project type/stage list; software/hybrid projects can be created and recorded without starting unsupported tasks.
- Permission constants cover 1–11 and unit tests assert high-impact actions denied without explicit human approval.

**Tests:** migration up/down in temp DB; model/migration parity; project creation/backfill; lifecycle validation; permission matrix unit tests; API tests; regression subset + full suite.

**Deliverables:** migration, code, tests, docs updates, API contract notes.

---

## Phase 2 — SDLC Foundation (PROPOSED)

**Objectives:** first-class SDLC project workflow with structured requirements, user stories, acceptance criteria, architecture artifacts, milestone tracking. No deployment yet; no arbitrary coding agent yet.

**Required changes:**

- Stage engine for SDLC stages 1–2 (Inception/Requirements, Planning/Architecture) and records for stages 3–10 (planned status) so a software project can be created and tracked end-to-end at metadata level.
- PRD artifact/schema, scope, user stories, requirements specification, acceptance criteria, risk register, architecture document, diagram (Mermaid source), database schema, API spec, technical design, implementation plan, security design (agents or structured endpoints).
- Requirements/story CRUD or generated-then-editable model with version history; trace links to artifacts; requirement IDs stable across edits; coverage metrics.
- Milestones/tasks linked to stages; project overview API (`GET /api/projects/{id}/sdlc` or extend existing endpoints) returning stage status, completion, requirements coverage, open gaps.
- New SDLC specialist role definitions in existing registry pattern (Phase 2 may implement only planning/requirements/architecture roles; downstream roles land in later phases) with explicit inputs/outputs/permissions/review steps; no fake code generation.
- Frontend: minimal lifecycle/project type selection in `NewProjectForm`, SDLC project overview/tabs (requirements, stories, architecture, milestones) using existing `Page`, `Panel`, `Tabs`, `Proof` patterns.
- Docs: SDLC design cross-links, limitations.

**Dependencies:** Phase 1 schema/API; existing agents/Context; model provider.

**Risks:** model-generated PRD/architecture may be generic or hallucinated; scope creep into coding; UI complexity. Mitigate with structured schemas, explicit open questions/assumptions, no claims beyond generated state, and reviewer sign-off record.

**Acceptance criteria:**

- Create software project with type (13) and generate/version PRD, requirements, user stories, acceptance criteria, risk register, architecture artifacts through Core; all stored and linked.
- Requirements coverage and open questions visible from API/UI.
- Engineering project workflow unaffected (regression tests).
- All generated content marked `proposed` until reviewed/approved; user edits create new versions.
- Tests: unit schemas, orchestrator integration with scripted model, API CRUD/trace, frontend rendering/states, migration/regression.

**Deliverables:** SDLC stage engine slice, artifact schemas/agents, endpoints, UI, tests, docs.

---

## Phase 3 — Software Development Workflow (PROPOSED)

**Objectives:** repository-aware coding, Git branch management, file-level change tracking, commit/PR prep, code review, conflict detection, rollback support with user-change preservation.

**Required changes:**

- Extend existing safe Git plumbing (`projects.py`) with branch create/switch, status/diff, conflict detection, patch application, commit generation, rollback as new revert commit (never hard reset/destroy), PR preparation (title/description/diff/summary) without automatically pushing or merging. All Git calls stay fixed-argv/no-shell/no hook execution; symlink/odd-config guards retained.
- Repository-aware code agent role(s): read allowed project files, produce diffs/changes under explicit path permission, never overwrite user-modified files without an explicit user decision or detect conflict/block. File-level change records and content hashes; protected paths for config/secrets.
- Code review workflow/artifact: independent review role comments per file/line or hunk; resolution status; user approval gate before merge/acceptance. Reuse `independent_auditor` pattern (code-derived checks first; AI opinion labeled).
- Coding execution only in safe isolated environment: reuse Docker sandbox pattern with pinned image, resource/network limits, explicit click/approval; for local repo builds/tests use fixed adapters (node/npm/pytest etc.) with timeouts and audit. No arbitrary model-command execution.
- Branch/change/PR UI in project code tab; preserve existing `CodeLab` page; add project-scoped Git/code views.
- Rollback support: restore prior file state as new commit/version after approval; never delete history.

**Affected modules:** `projects.py` or new `git_ops.py`, new `code_review.py`/SDLC developer agents, `code_lab.py`/`sandbox.py` profiles, `core.py` integration (SDLC tasks), `main.py` routes, frontend project workspace/new code page, tests.

**Dependencies:** Phase 2 requirements/architecture and artifact links; Docker optional (clear gap if unavailable); existing sandbox.

**Risks:** security of Git operations/path traversal/symlinks; generated code running locally; user work overwritten; merge conflicts; license of dependencies. Mitigate with allowlists, hash-based conflict detection, sandbox-only execution, no auto-push, review gate, explicit rollback approval.

**Acceptance criteria:**

- A software project can branch, generate file changes (mock model in tests), show diff, track change records, detect conflicts, commit locally, prepare PR text, run code review, and roll back via revert commit.
- User-modified files are detected and never silently overwritten; tests simulate conflict.
- No push/merge/production actions exist without explicit authorization.
- Generated code cannot execute outside approved sandbox/adapter path; security tests prove traversal/hook/symlink refusals.
- Full old test suite green; new unit/API/frontend/security tests.

**Deliverables:** Git workflow module, code agents/roles, review artifacts, UI, tests, docs.

---

## Phase 4 — QA and Testing (PROPOSED)

**Objectives:** automated QA subsystem covering test plans/reports, unit/integration/E2E/API/UI/regression/database/static/type/lint/dependency/security/performance/accessibility where applicable; traceability requirements→tests→results; six clear result states.

**Required changes:**

- Generic QA schema: `test_plans`, `test_cases`, `test_runs` (or versioned artifacts where suitable) with status enum exactly: `not_executed`, `passed`, `failed`, `skipped`, `blocked`, `inconclusive`, plus evidence/log refs/hashes, environment, tool versions, duration.
- Test execution adapters via fixed `Context.tool`/runner: pytest/unittest, Node Vitest/Jest or detected scripts, Playwright (optional/install approval), npm/pip audit or equivalent dependency scanners, Ruff/ESLint/tsc/mypy-style tools detected, secrets/static scanners. Missing tools yield `blocked`/`not_executed`, never pass.
- Requirement-to-test trace links; coverage summary by requirement and stage gate; never claim verified from compilation.
- QA role definitions (`qa_engineer`, `test_automation_engineer`, `security_engineer`, `performance_engineer`) as registry entries with permission boundaries; agents propose plans/fixes, test execution is code-driven and logged.
- Generated test plans/reports artifacts; frontend QA page per software project showing statuses, evidence, traceability, open failures.
- Security scanning baseline on project dependencies; handle false positives honestly; no automatic package installs or network without permission.

**Dependencies:** Phase 2 requirements, Phase 3 repo changes; Docker/tool availability for sandboxed execution; existing toolcheck/capabilities pattern.

**Risks:** tool installation/network/supply-chain exposure; flaky tests; fake pass from untrusted output; Windows tool differences. Mitigate with pinned images, explicit install approval, results tied to hashes/logs, distinguishing code-judged exit codes vs self-reported test counts, environment records.

**Acceptance criteria:**

- Test plans and cases created/linked to requirements; execution produces six-state results with evidence; missing tools marked `blocked`/`not_executed`; changed files invalidate stale results; compilation alone never yields verified.
- Reports show requirement coverage and failures; sample projects with generated tests run in sandbox; existing engineering tests remain separate and unaffected.
- Tests: unit status mapping, adapter mocks/live markers, hash invalidation, API, frontend status table, security scanner integration mock, regression.

**Deliverables:** QA schema/module, adapters, roles, API/UI, tests, docs.

---

## Phase 5 — CI and Release Management (PROPOSED)

**Objectives:** CI integration plus reproducible build, versioning, release candidates, build artifacts, manifests, checksums, changelog, release notes, build verification, release channels.

**Required changes:**

- CI adapter abstraction and initial integration (prefer GitHub Actions for GitHub repos, GitLab CI if remote is GitLab; Jenkins/Woodpecker evaluated but deferred unless user uses them). Support generating workflow config, triggering CI with explicit user approval/credentials (never store raw tokens in project files; keychain/env only), reading run status/log IDs, mapping CI jobs to QA results.
- Start with **CI only** (build/test/lint/security/artifact); no automated production deployment.
- Build/release tables or artifacts: `builds`, `releases`, `release_channels` (`development`, `alpha`, `beta`, `rc`, `stable`), version scheme (SemVer default), commit SHA, tool versions, lockfile/dependency manifest hashes, artifact checksums (SHA-256), build logs, verification result.
- Release notes/changelog generation from stored changes/artifacts, immutable release records, approval gate to mark stable/prepare release.
- Frontend build/release views per software project: status, channels, history, artifacts/checksums, CI runs, changelog.
- Local CI-like runner for Windows/no-remote case (e.g., `check.cmd`-style project commands) using fixed adapters and sandbox where needed; must clearly distinguish local verification from remote CI.

**Dependencies:** Phase 4 QA, Phase 3 Git; optional GitHub/GitLab remote; user-provided CI credentials/approval.

**Risks:** secret leakage into generated workflow/logs; unpinned dependencies; non-reproducible Windows builds; remote CI supply-chain risk; license constraints of CI tools. Mitigate with secret refs only, masked logs, explicit credential use, checksums, pinned lockfiles, no auto-push initially.

**Acceptance criteria:**

- Generate CI config for supported provider, show health/run status, link CI results to QA; without provider/credentials clearly mark not configured/not run.
- Build/release records include version/channel/commit/tool/dependency manifest/checksums; changelog/release notes generated from real records; release candidate creation approval-gated.
- No path automatically deploys to production.
- Tests: adapters mocked, checksum determinism, channel validation, API/UI, security of secret handling, regression.

**Deliverables:** CI adapters, build/release schemas & workflow, UI, tests, docs.

---

## Phase 6 — Deployment and Operations (PROPOSED)

**Objectives:** deployment planning/controlled execution with staging and approval-gated production; operations foundation (health, logs, metrics, incidents, reports); rollback planning.

**Required changes:**

- `environments`, `deployment_plans`, `deployments`, `health_checks`, `rollback_plans` records. Deployment manifests/config generation, secrets references (never raw secrets in DB/logs), staging/production separation.
- Safety: new permission/safety classes for `DEPLOY_STAGING` and `DEPLOY_PRODUCTION`; production deployment requires a real explicit user approval object bound to exact release artifact checksum/commit/environment/command/plan; short-lived/single-use like physical approvals; no unattended agent path; rolling back also explicit approval; production data deletion/DB migration destructive actions separately approval-gated or refused.
- Staging execution only via user-approved adapter action; start with local/VPS/Docker deployment adapters if configured; cloud targets deferred until credentials/target selected. No auto-install infra.
- Deployment verification/health checks (HTTP 200/health endpoint, container status), deployment history; failed health -> rollback recommendation, never automatic destructive rollback.
- Operations: service status, health checks, log ingestion/view references, basic error/incident tracking, dependency health, operational reports; agents may investigate and propose fixes but changes require Phase 3/4/6 approval flow.
- Frontend deployment/operations/approval inbox views.
- Voice: production deployment approval is **never** possible via voice; status queries/summaries allowed.

**Dependencies:** Phase 5 release artifacts/checksums; CI; target credentials/approval; notifications optional.

**Risks:** catastrophic production changes/data loss, secret exposure, network access, monitoring data privacy/cost, false health confidence. Mitigate with approval binding, no automatic deploy, dry-run/plan first, read-only monitoring default, audit every attempt, rollback plan required before approval.

**Acceptance criteria:**

- Staging deploy can be planned/recorded behind permission; production deploy blocked with no approval object or with mismatched release/env, and succeeds only with explicit valid approval in tests; voice cannot approve; destructive actions blocked.
- Deployment history/health/rollback plan/audit records complete; failed health visible.
- Operations endpoints show status/incidents/reports; no auto-remediation of production.
- Tests: approval binding/expiry/single-use, voice refusal, mock deployment adapters, health failure/rollback plan, API/UI, security, regression.

**Deliverables:** deployment/ops modules, permission classes, approval flow, adapters, UI, tests, docs.

---

## Phase 7 — Hybrid Lifecycle Coordination (PROPOSED)

**Objectives:** coordinate engineering + software projects: link hardware/firmware/app/tests, track cross-domain dependencies, shared milestones/risks/decisions, interface contracts.

**Required changes:**

- Hybrid project representation: parent `lifecycle_type='hybrid'` with child projects or domain workstreams linked (`project_links` table), or shared project with domain-scoped stages. Preserve independent project records and artifacts; avoid duplicating data.
- Cross-domain dependency links: e.g., hardware `CircuitDesign`/`FirmwarePackage` ↔ software API/protocol/requirements/tests; tests that need both sides; firmware/software interface contract versions; build/deploy artifacts referencing firmware hashes.
- Coordination views/API: cross-domain dependency graph, blocked-by-other-domain status, combined milestone/risk/decision rollups, change impact propagation (design change in one domain flags dependent work in other, does not silently break).
- Hybrid stage mapping: engineering stage and SDLC stage both visible; no mixing statuses into one ambiguous state.
- Optional shared requirements/stories across domains; trace links supported.
- Validation tests include a hybrid reference (e.g., ESP32 device + PC/mobile app + cloud API) with mock/real adapters as available.

**Dependencies:** Phases 1–6 foundational models; at least one engineering workflow and one software workflow working.

**Risks:** over-coupling child project lifecycles; circular dependencies; UI overload; artifact version mismatch across domains. Mitigate with explicit links and hashes, DAG validation, separate statuses, no automatic cross-domain execution without gates.

**Acceptance criteria:**

- Hybrid project can link at least one engineering and one software child/workstream; cross-domain dependencies visible; changing linked artifact version marks dependent links stale/needs review.
- Both workflows continue independently when unblocked; combined rollup doesn't claim more verification than evidence supports.
- Tests: link integrity, DAG/circular detection, stale invalidation, API/UI, regression.

**Deliverables:** hybrid model/API/service, dependency graph, UI, tests, docs.

---

## Phase 8 — Dashboard and Voice Improvements (PROPOSED)

**Objectives:** make lifecycles visible in existing dashboard, unified overview, approval inbox, agent activity, tool integrations, audit history; voice interaction using same Core and authorization rules.

**Required changes:**

- Extend existing `App.tsx` navigation/project views without disconnected app: add/rename areas for Engineering projects, Software projects, Hybrid projects, Approval inbox, Tool integrations, Audit history; reuse CommandCenter, Projects, ProjectWorkspace, Workspace, AgentCenter, SafetyCenter, Settings; split project workspace by lifecycle.
- Software project views: current SDLC stage, completion, requirements coverage, development progress, open issues, test results, build status, release history, deployment status, pending approvals.
- Preserve engineering-specific views (Electronics, Microfactory, Components, Simulation/tests, PCB, etc.).
- Unified project overview with type/status badges and separated workflow states; information-dense, accessible, keyboard/focus, existing design tokens, no HTML injection, responsive 1920/1440/768+.
- Approval inbox consolidates artifact decisions, physical approvals, release/staging/production approvals with exact evidence and click-only confirmation.
- Voice: keep KokoroTTS `http://127.0.0.1:7860/tts/docs` service and `am_liam` voice; architecture: PTT/VAD→STT→Core→response→TTS; support status/task initiation/research/progress/approval notification/spoken summaries; same authorization rules as dashboard; voice confirmation never bypasses physical/production/destructive approval; no wake word required initially; microphone recording in-memory only.
- Optional local VAD (e.g., simple energy/webRTC VAD or faster-whisper VAD) only if needed and tested; do not add heavy dependency without approval.
- Settings/tool integration status page showing adapters, versions, health, permissions, missing tools.

**Dependencies:** Phases 1–7 API/records; voice STT install decision; frontend build.

**Risks:** UI overload/stale polling; accessibility regressions; voice misrecognition causing accidental proposals (mitigate click-confirm for create/plan; rule-based refusal for sensitive intents); STT model download/network; TTS availability. Do not replace Kokoro without explicit approval.

**Acceptance criteria:**

- Every dashboard area backed by real API data; no fabricated progress; loading/empty/error states; accessible names; frontend tests for key views.
- Voice status/task summary queries use same auth token and same backend authorization; voice cannot approve/deploy/delete/hardware; production/physical approval only via click in approval inbox.
- Existing pages/tests preserved; no broken navigation.

**Deliverables:** frontend pages/components/tests, voice updates, settings tool page, API endpoints, docs (`DASHBOARD_UX_PROPOSAL.md`, `VOICE_ARCHITECTURE.md`).

---

## Phase 9 — Hardening and Optimization (PROPOSED)

**Objectives:** security review, performance optimization, documentation, regression testing, release readiness.

**Required changes:**

- Threat-model review of new SDLC adapters/CI/deploy/MCP/permissions; dependency/license audit; secret scanning; origin/CSRF/CSP hardening review; Windows ACL guidance for project folders; backup/restore coverage for new tables.
- Resource optimization for 16 GB RAM / 4 GB VRAM: cap background tasks/models, lazy load tools/models, cache capability discovery, limit concurrent sandboxes, avoid heavy frontend bundles, DB index/query review, log/output truncation, data cleanup policy for old runs (with retention approval).
- Documentation synchronization: cross-links, limitations register additions, runbooks, operator guide, migration notes, ADR index, release notes.
- Full validation per `TESTING_AND_VALIDATION_PLAN.md`; regression suite before/after; live tool tests where available; manual browser/accessibility checks; verify no auto-deploy/no model command execution.
- Release readiness checklist and signed-off limitations; no claim of physical or production verification without evidence.

**Dependencies:** all prior phases; stable feature set.

**Risks:** performance regressions, hidden security regressions, doc drift. Mitigate with profiler/metrics, code review, tests, docs checklist.

**Acceptance criteria:**

- Full backend/frontend/build test suite green; security tests pass; optional live tests reported with actual results; docs match implementation; release notes and limitations updated; no unresolved high-risk finding without documented acceptance.

**Deliverables:** hardening patches, tests, updated docs/limitations/changelog/release checklist.

---

## Recommended execution order and sequencing constraints

1. **Phase 1** first, small migration + policy module, no user-visible breakage.
2. **Phase 2** narrow slice: requirements/architecture only for one SDLC project type (e.g., REST API/web app) before expanding all 13 types; then expand via schemas/roles.
3. **Phase 3** Git branch/change tracking before any coding agent gets write path; enforce conflicts/hashes first.
4. **Phase 4** QA adapters and six-state model before Phase 5 CI consumes them.
5. **Phase 5** CI before Phase 6 deployment; no deployment adapter until release checksums/approval exist.
6. **Phase 6** staging first; production gate tested red→green with mocks before any real target.
7. **Phase 7** after both lifecycles usable.
8. **Phase 8** can start incremental read-only UI as soon as Phase 1/2 APIs exist, but voice parity must follow approval model completion.
9. **Phase 9** after features, then repeat regression.

## Cross-phase test and documentation gates

- No phase merges unless full existing backend and frontend suites pass plus new tests, migrations upgrade a copied existing DB, and docs are updated in the same change.
- Any phase introducing a new external tool must add `capabilities.py`/adapter metadata + a tool self-test that reports honest missing/available status; never auto-install.
- Any phase adding high-impact action must add backend tests proving refusal without explicit valid approval and proving voice/text cannot satisfy the gate.
- Any claim of pass/verified in docs must cite actual executed tests; otherwise label as "planned/not executed".

## Deliverables summary

| Phase | Primary deliverables |
|---|---|
| 0 | 14 research/design docs + updated existing architecture/roadmap docs (completed) |
| 1 | Migration 0011, lifecycle/permission modules, APIs, tests, docs |
| 2 | SDLC stage/requirements/architecture slice, artifact schemas, UI, tests |
| 3 | Branch/change/Git/review workflow, coding roles, rollback, UI, tests |
| 4 | QA schema/adapters/roles/reports/traceability, UI, tests |
| 5 | CI adapter + build/release records/channels/changelog, UI, tests |
| 6 | Deployment/ops schema, staging + production approval gate, health/incidents, UI, tests |
| 7 | Hybrid project links/dependencies/rollup, UI, tests |
| 8 | Dashboard lifecycle views, approval inbox, tool status, voice parity, tests |
| 9 | Hardening, optimization, full validation, docs/release checklist |
