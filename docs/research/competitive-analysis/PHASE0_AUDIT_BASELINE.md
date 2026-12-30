# Phase 0 Repository Audit and Baseline

**Date:** 2026-12-30
**Repository:** `https://github.com/marianodags/dagsmith`
**Branch / baseline HEAD:** `main` at `62e3e5e` (`Add release 0.5.0 lab features and SDLC research docs`)
**Working tree at baseline:** clean; remote `origin/main` synced.
**Method:** inspect actual source, routes, migrations, tests, dependency files and CI state before changing behaviour. Claims below are evidence-based; unimplemented design remains labelled proposed.

---

## 1. Repository baseline

| Item | Observed baseline |
|---|---|
| Git | `62e3e5e` on `main`; prior 329-file commit included release 0.5.0 and SDLC research docs. Earlier audit at `c832e60` was dirty; that work is now committed and pushed. |
| Runtime | Python 3.11.9 in `.venv`; local Node `v26.15.0`, npm `12.2.0`; `.venv-tools` exists for PlatformIO/Zig. README requires Python 3.11+, Node 24+, Git, uv. |
| Repository shape | `backend/` FastAPI modular monolith + SQLAlchemy/SQLite/Alembic; `frontend/` React 19 + TypeScript + Vite 8 + Tailwind 4; `docs/`; `data/`; `projects/`; `backups/`; `graphify-out/`; `marketing/`. |
| CI before this work | No `.github/` directory, no workflow, no pre-commit config, no dependency automation. |
| License | No root `LICENSE` file. Owner has not chosen one; no license added. |
| Backend baseline (full suite, executed before changes) | `1964 collected`; `1961 passed, 1 failed, 2 skipped, 1 warning in 1220.36s`. Failure: `tests/test_toolcheck.py::test_the_real_tool[arduino-cli]` because local Arduino CLI first-time setup is not done (`arduino-cli core update-index`). Environment condition, not a code regression. |
| Backend non-live scope | `1907 collected` with `-m "not live"`; `57` live tests deselected. |
| Frontend baseline (before changes) | `27 test files passed, 187 tests passed`; `npm run build` passed (Vite chunk-size warning only). |
| Dependency checks | `npm audit --omit=dev --audit-level=high` reported `0 vulnerabilities`. Local `.venv` has no `pip` module, so local `pip check` was not available; CI installs with pip and runs `pip check`. |
| Real-world verification | No real board flashed, powered or measured; no real STT run; paid cloud providers not called in baseline; `live` tests excluded from automatic baseline. |

## 2. Architecture

- **Shape:** one modular monolith. FastAPI on `127.0.0.1` serves the built React frontend and `/api/*`. Browser and backend are one product, one process, one local token.
- **Core:** custom database-backed orchestrator in `backend/dagsmith/core.py` with DAG tasks/dependencies in SQLite, bounded 3-thread project execution, retries/redo/cancel/recovery, versioned JSON artifacts, provenance (`made_with`), human decision gates, audit logs. No LangGraph/CrewAI/AutoGen/OpenHands replacement is justified or made.
- **Agents:** 22 definitions = 2 Core agents + 20 engineering specialists, registered in `agents.py`/`registry.py`/`base.py`/`maturity.py`; structured Pydantic outputs; gap checks before model/tool spend.
- **Safety authority:** code owns authority, not prompts. `safety.py` runs fixed argv with no shell, clean environment, Job Object limits, timeout, output cap, secret redaction and audit. `approvals.py` holds one-time physical approvals bound to file hashes, port, board and checklist. `sandbox.py` runs manual SHA-confirmed Python in hardened Docker.
- **Storage:** SQLite schema and Alembic migrations `0001`–`0010`; tables cover projects, providers/models, tasks, dependencies, artifacts, decisions, audit, conversations, knowledge, physical approvals, bench results, tool checks, electronics runs, code programs/sandbox runs, microfactory runs, model health and component reviews. Existing `projects` rows have status/disciplines only; no SDLC lifecycle/type fields.
- **Research/design state:** SDLC, hybrid, permission levels 1–11, repo-aware coding, QA model, releases, CI/CD, deployment and operations exist only in `docs/research/competitive-analysis/` as proposed designs. They are not implemented.

## 3. Current functionality (implemented and tested)

- Local token-protected FastAPI + React dashboard; trusted-host check; request size guard; no public OpenAPI/docs routes.
- Engineering project lifecycle from idea to plan, artifacts, approval gate for circuits, firmware/electronics workflows for supported reference projects, calculation suite, knowledge library with exact-quote checks, assistant with closed intents, KokoroTTS `am_liam` speech, optional faster-whisper STT hook.
- Project folders under `projects/` with safe local Git initialization/commit on save; backup/restore; audit trail of actions; tool self-checks.
- Electronics lab: ngspice runs, netlist parsing, compare, tolerance/sweep, schematic/wave views; EDA/PCB adapters; Microfactory twin and reference power-supply/watering projects.
- Code Lab: model drafts or user pastes small Python files; user runs by explicit SHA confirmation inside Docker sandbox; Code Lab does not edit an arbitrary project repository.
- Providers: Anthropic, OpenAI, Ollama, OpenAI-compatible; keyring/env keys; model roles, health/fallback and auto-pick policy.
- Physical safety: exact-hash, one-time, expiring approvals for firmware upload and board listen; `POWER_CONTROL` and `HIGH_RISK_OPERATION` always refused; voice/text cannot approve.

## 4. Missing or partial capabilities

| Area | Status | Evidence / gap |
|---|---|---|
| SDLC subsystem | Missing | No lifecycle type, project type, stage records, requirements tables, trace links, QA plan/run model, builds, releases, CI history, deployments, environments, incidents or maintenance records. |
| Hybrid engineering + software lifecycle | Missing | No cross-domain coordination beyond existing artifact inputs inside one engineering plan. |
| Repository-aware coding agents | Partial | `software_engineer` and Code Lab produce small fixed/Python programs. No agent edits an arbitrary project repo under change control. |
| Branch/diff/review/PR workflow | Missing | `projects.py` auto-commits safely, but no branch, diff UI, review comments, conflict detection, PR preparation or rollback flow. |
| Generic QA | Partial | Fixed firmware logic tests and manual bench results exist; no generic test plan/case/run records with six honest result states. |
| Release/build/deploy/operations | Missing | No build/release records, channels, SBOM/checksums, staging, production approval gate, rollback, monitoring or incident records. |
| Unified permissions | Partial | `SafetyClass` plus physical approvals exist; proposed levels 1–11 and per-agent/project/tool policy are not implemented. |
| Tool adapters | Partial | 19 capabilities and 18 EDA registry entries exist; no unified adapter manifest, generic schema/limits/health, or MCP support. |
| SDLC UI | Missing | No software project pages, lifecycle stage view, requirement coverage view, QA/release/deploy/ops views, or unified approval inbox. |
| Voice real STT | Partial | TTS tested with local Kokoro; STT code path exists but faster-whisper/model is not installed, so real speech input is unverified. |
| Multi-user identity | Missing by design | One bearer token, single local operator; no RBAC, per-project ACL or CSRF/session model. |
| CI/CD and dependency automation | Missing before Phase 1; now initial CI workflow added | No `LICENSE`, no pre-commit, no Dependabot, no published release pipeline. |

## 5. Documentation vs code discrepancies

- `docs/TEST_STRATEGY.md` states older counts (`1,554` backend, `165` frontend); actual baseline was `1964` collected backend and `187` frontend tests before Phase 1 UI changes.
- `README.md` says "all planned software phases are built and tested"; accurate for existing engineering phases, not for proposed SDLC phases. It also says "Twenty specialist agents" while the registry has 22 total (2 Core + 20 specialists).
- `docs/IMPLEMENTATION_ROADMAP.md` and `docs/ARCHITECTURE.md` list SDLC work as proposed; `docs/IMPLEMENTATION_ROADMAP.md` still uses older phase numbering than the research roadmap's S0–S9 design.
- `docs/FRONTEND.md` previously said `ember` was the main-button accent; the Phase 2 exploratory theme update now uses `accent` for `.btn-main` and `ember` as the warm agent-core accent. Document updated in this work.
- No root license file; README/docs do not claim a license.

## 6. Tests and CI status

### Executed baseline before changes

- Backend full: `1961 passed, 1 failed, 2 skipped` in `1220.36s`; the single failure is `test_the_real_tool[arduino-cli]`, a local tool setup issue.
- Backend collection: `1964` total, `1907` non-live, `57` live.
- Frontend: `27` files, `187` tests passed; `npm run build` passed.
- Frontend dependency audit: `0 vulnerabilities`.
- Not executed: real hardware, real STT, live paid providers, live engineering tools in baseline (live marker excludes them from automatic CI).

### After this work

- **New CI workflow:** `.github/workflows/ci.yml` with two jobs on `windows-latest`, pinned action commit SHAs, `contents: read`, concurrency cancellation, pip/npm caching, non-live backend pytest with JUnit artifact, compileall, migration smoke check, frontend `npm ci`, npm audit, typecheck, tests, build.
- **Local equivalent:** `check.cmd` updated to run backend pytest with `-m "not live"` (matching CI), then frontend tests and build. Documented in `docs/CI.md`.
- **Change so far:** frontend tests now `27` files / `188` tests passed after adding a command-palette test; `npm run build` must be re-run after final edits. Backend non-live verification and workflow execution on GitHub Actions are pending until committed/pushed; no commit or push made for this phase.
- **Known dependency advisory:** OSV query found `Pillow==13.0.0` affected by `GHSA-rr9w-vmjp-9cg9` (ImageMath divide/modulo crash), with no fixed PyPI release published at query time. This is documented in `docs/CI.md`; CI uses `pip check` for consistency and does not silently ignore the advisory in a red gate.

## 7. Security, safety and governance

**Present controls (verified in code):**
- Loopback bind, constant-time bearer token check, trusted host middleware, 1 MB body cap, token before body read, no public docs/OpenAPI.
- `run_tool` fixed argv/no shell, clean env, Job Object memory/process limits, timeout, output cap, redaction, audit; board-touch guard; physical approval bound to hashes/device/checklist/time; `POWER_CONTROL`/`HIGH_RISK` always refused.
- Safe local Git: own `.git`, no hooks/fsmonitor/odd config/symlinks/junctions; fixed commit identity.
- Docker sandbox: no network, read-only root, non-root, dropped caps, resource/PID/time limits, manual SHA-confirmed run.
- Knowledge exact-quote verification; prompt injection labelling; assistant/voice closed intents; no approvals or destructive actions by model or voice; keyring/env keys redacted and not returned; camera explicit press; Simulator input strict parser; Microfactory twin has no port/network/motor control.

**Gaps / risks to preserve and address:**
- Single token gives every API caller full access; no per-project ACL or multi-user separation.
- General `run_tool` lacks filesystem/network confinement; safe only for reviewed trusted adapters (`L5`).
- No deployment subsystem exists yet, so production approval/rollback/audit is policy only until built with real gates.
- No MCP support; adding it later must inherit adapter policy and trust boundaries.
- No CSP header identified; token lives in `localStorage`; XSS remains a local risk.
- Project folders on Desktop may be readable by other local accounts (`L50`); Windows ACL hardening is an owner decision.
- Audit log is useful local trace, not tamper-evident append-only storage.
- No root `LICENSE`; do not add one without owner decision.

## 8. Frontend architecture

- React 19 + TypeScript strict mode + Vite 8 + Tailwind 4; no router/state/component library. Hash-based routing in `App.tsx`; one shared `WorkProvider` polls `/api/work` and `/api/hardware/approvals` every 3 s busy / 20 s idle, paused when hidden; `useLoad` fetches other data; `api.ts` holds types and bearer-token call; `ui.tsx` holds primitive components and helpers.
- `frontend/src/navigation.ts` now holds the 13 top-level menu entries; `App.tsx` uses it for the sidebar and command palette.
- `CommandPalette.tsx` added: Ctrl+K / header button opens a native `<dialog>`; searches read-only navigation, projects and active/failed task links; never lists approvals or high-impact actions; keyboard handling includes Escape, arrows, Enter; fake-dialog fallback for jsdom tests.
- Existing lazy loading: `Electronics` page and Three.js hologram modules load on demand; `ProjectWorkspace` subviews are separated into `Plan`, `DesignViews`, `DisciplineViews`, `AuditViews`, `Results`, etc.
- Existing tests use Vitest + Testing Library + jsdom with mocked fetch; canvas warnings are expected environment noise.

## 9. UI/UX assessment

**Strengths:**
- Clear dark industrial command-center aesthetic with tokenized palette, Chakra Petch display headings, Inter body, JetBrains Mono identifiers/code.
- Evidence-first presentation: `Proof.tsx` states map only to real backend states; no "physically verified" state; loading/empty/problem states exist; semantic tables/scroll boxes; button-only approvals outside forms; text is escaped, never rendered as HTML.
- Shared status bar, project work poll, keyboard-accessible skip link, responsive menu collapse and resizable workspace panes.
- New command palette gives fast navigation without inventing actions or bypassing approval flows.

**Weaknesses / opportunities next:**
- Navigation is engineering-centric; no software/hybrid lifecycle area, SDLC stages, requirement coverage, QA runs, releases, deployments, operations or unified approval inbox.
- Several pages are dense and specialized (Electronics, Microfactory, Workspace); first-run onboarding and clear next-action hierarchy could improve.
- Command palette is navigation-only by design; an AI workspace drawer is not yet implemented.
- Visual refresh is partial: token palette and main button were adjusted; the broader shell/command-center needs a deliberate visual pass with tests/screenshots/accessibility checks, not a rewrite.
- Manual browser click-through at 1920/1440/768 px is still manual; not automated.

## 10. Routes and navigation

**Top-level hash routes (`frontend/src/navigation.ts`, 13 entries in order):**

| Address | Label | Page |
|---|---|---|
| `#/` | Command center | `CommandCenter.tsx` |
| `#/projects` | Projects | `Projects.tsx` |
| `#/workspace` | Workspace | `Workspace.tsx` |
| `#/electronics` | Electronics | `Electronics.tsx` |
| `#/code` | Code lab | `CodeLab.tsx` |
| `#/microfactory` | Microfactory | `Microfactory.tsx` |
| `#/components` | Components | `Components.tsx` |
| `#/testing` | Simulation and tests | `Testing.tsx` |
| `#/agents` | Agents | `AgentCenter.tsx` |
| `#/knowledge` | Knowledge | `Knowledge.tsx` |
| `#/assistant` (alias `#/talk`) | Talk | `Talk.tsx` |
| `#/safety` | Safety | `SafetyCenter.tsx` |
| `#/settings` | Settings | `Settings.tsx` |

**Project subroutes:** `#/projects/<id>/<tab>` for overview, plan, research, design, build, simulation, testing, audit, documents, files, history; `#/workspace/<project>/<result>`; `#/electronics/<tab>`. Command palette opens pages and project plan links.

**Backend API surface (`backend/dagsmith/main.py` and mounted routers):** health, overview, events, capabilities, agents, disciplines, registry, projects CRUD/files/artifacts/tasks/plan/cancel/retry/redo/decision, `/work`, providers/models/settings/backups, plus mounted routers for hardware/approvals, knowledge, assistant/voice, electronics, components, code lab, microfactory, tool checks. All `/api/*` except `/api/health` require the bearer token.

## 11. Component inventory

- **Shared primitives:** `ui.tsx` (Page, Panel, Tabs, Badge, Confirm, Problem, Loading, Empty, messages/words/when/ago/typeName), `components/Icon.tsx`, `StatusBar.tsx`, `PageArt.tsx`, `Prose.tsx`, `Table.tsx`, `Progress.tsx`, `Proof.tsx`, `WorkflowGraph.tsx`, `WorkflowPanel.tsx`, `ProjectFacts.tsx`, `FileViewer.tsx`, `NewProjectForm.tsx`, `ModelHealth.tsx`, `Abilities.tsx`, `Family.tsx`, `CommandPalette.tsx`.
- **Domain components:** `CircuitDiagram.tsx`; `components/electronics/` (Board, Parts, Reference, RunView, Schematic, Simulate, Symbol, Tools, History, Waves, forms, units, types); `components/hologram/` (CoreHologram, CircuitHologram, SimulationHologram, stage, parts, core); `components/microfactory/VisionLab.tsx`; `voice.ts`.
- **Page inventory:** 20 non-test TSX files under `pages/`: CommandCenter, Projects, ProjectWorkspace, Plan, Workspace, Electronics, CodeLab, Microfactory, Components, Testing, AgentCenter, Knowledge, Talk, SafetyCenter, Settings, plus view/helper groups DesignViews, DisciplineViews, SimulationViews, AuditViews, Results.
- **Tests:** 27 test files across `src/` (pages, components, electronics, holograms, microfactory vision, API hook, app shell).

## 12. Design system

- **Tokens in `frontend/src/index.css` `@theme`:** `ink`, `side`, `panel`, `raised`, `line`, `text`, `dim`, `accent` (`#20c8e8` after Phase 2 exploratory update), `violet` (`#8b7cff`), `ember` (`#f5b84b`), `teal`, `good`, `warn`, `bad`; Inter Variable, JetBrains Mono Variable, Chakra Petch display font, all bundled via `@fontsource`.
- **Page hue system:** `html[data-page]` selects `--hue-*` per top-level page; links/highlights follow the current page accent; status colors (`good/warn/bad`) never change with page.
- **Shared classes:** `btn`, `btn-main`, `btn-quiet`, `panel`, `link`, `label`, `code`; panel gradient/edge treatment; blueprint grid background with subtle radial accents.
- **Proof vocabulary:** generated → checked by rules/sources → compiled → simulated → tested on this computer → audited on paper → physically verified; only backend `state` advances it.
- **Motion:** respects system reduced-motion until user changes it via `motion.ts`; 3D holograms draw only on change/interaction and have text/control equivalents.
- **Constraints:** no component library, no icon library (hand-drawn SVG in `Icon.tsx`), no external network assets; components must use token names.

## 13. API integrations

- Frontend uses one `call()` helper with bearer token from start link; token kept in browser storage and removed from URL; proxy in Vite dev mode forwards `/api` to `http://127.0.0.1:8765` unless `DAGSMITH_API` is set.
- Pages map to `/api` endpoints as documented in `docs/FRONTEND.md`: `/work`, `/hardware/approvals`, `/models`, `/providers` on every page; `/overview`, `/events`, `/projects` on command center/projects; project routes for tasks/artifacts/files/decisions; assistant/voice; knowledge; hardware/approvals/bench; electronics; agents/registry/capabilities; components; settings/backups/tool checks.
- Backend contracts are Pydantic models and typed route responses; keys are never returned; errors are handled as JSON `detail` with status codes; 401/400/409/413/422/502/503 paths are tested in backend suite.
- No new API endpoints were added for SDLC yet; command palette uses existing work/project navigation data only.

## 14. Implementation sequence

**Completed / in progress in this turn:**
1. **Phase 0:** baseline evidence, audit report and 16-point assessment (this document plus prior audit/design docs).
2. **Phase 1 CI foundation:** `.github/workflows/ci.yml`, `docs/CI.md`, `check.cmd` local alignment, pinned actions, read-only permissions, caching, artifacts, tests/typecheck/build/compileall/migration check, npm audit.
3. **Phase 2 exploratory shell work (partial):** token palette adjustment, main button accent, page hue cleanup, `navigation.ts`, command palette Ctrl+K with test. Not a completed design-system pass.

**Proposed next increments (do not claim done until code + tests + migrations exist):**
1. Finish Phase 2 design system/shell review: spacing/typography/state components, keyboard/focus/accessibility audit, visual regression or screenshot checks if approved.
2. Phase 3 Command Center refresh using real `/overview` + `/work` data.
3. Phase 4 Project Workspace information architecture, reusing existing tabs/panels.
4. Phase 5 Agent Operations Center: agent roles/health, tasks, approvals, audit, permission boundaries.
5. Phase 6 AI workspace/command palette expansion beyond read-only navigation (explicit approval for mutations; never approve/high-impact).
6. Phase 7+ SDLC foundation: additive migration 0011 (`lifecycle_type`, `project_type`, stages/requirements trace), then repository-aware coding/branches/review, generic QA, build/release, CI adapters, deployment approval gate, operations, hybrid coordination, voice parity.
7. Throughout: preserve existing 22-agent Core and engineering tests; add migration/API/frontend tests every slice; update docs and limitations.

## 15. Likely files for next phases

- **CI/docs:** `.github/workflows/ci.yml`, `docs/CI.md`, `check.cmd`, `README.md`; future `docs/TEST_STRATEGY.md` count sync.
- **Backend schema/core:** `backend/dagsmith/db.py`, new `migrations/versions/0011_*.py`, new `lifecycle.py`/`permissions.py`, `main.py`, `projects.py`, `safety.py`, `approvals.py`, `core.py`, `registry.py`/`agents.py`; tests under `backend/tests/test_*.py`.
- **Backend SDLC modules (future):** requirements/trace, git changes/review, test plans/runs, builds/releases, CI adapters, deployment/env operations, hybrid coordination, each with tests.
- **Frontend:** `frontend/src/App.tsx`, `navigation.ts`, `api.ts`, `work.tsx`, `ui.tsx`, `index.css`, `components/CommandPalette.tsx`, `components/StatusBar.tsx`, `pages/*`; new tests alongside pages/components.
- **Docs:** `docs/ARCHITECTURE.md`, `docs/DATABASE_DESIGN.md`, `docs/AGENT_ARCHITECTURE.md`, `docs/FRONTEND.md`, `docs/SAFETY_AND_SECURITY.md`, `docs/IMPLEMENTATION_ROADMAP.md`, `docs/LIMITATIONS_REGISTER.md`, `docs/CHANGELOG.md`, research docs.

## 16. Risks and decisions needed

| Risk / decision | Current position |
|---|---|
| License | No root `LICENSE`. Do not choose/add one without owner approval. |
| Commit/push permission | Phase 0/1 changes are uncommitted in the working tree. Do not commit, push, merge or publish without explicit new authorization. |
| Approval integrity | Existing physical/artifact approvals are real gates; any new SDLC mutation/deploy path must bind approval to exact artifact/hash/plan and invalidate on change. Voice/agents never approve. |
| Unknown code execution | Keep Docker sandbox/approval gates; do not execute generated code on host. |
| SDLC scope | Large; implement incremental slices with additive migration 0011, preserving existing `projects`/`status` compatibility and tests. |
| Local resource limits | 4 GB VRAM / ~16 GB RAM; do not add heavy mandatory services/models; keep lazy UI loading and optional local models. |
| Dependency advisory | `Pillow==13.0.0` OSV advisory `GHSA-rr9w-vmjp-9cg9`; no fixed PyPI release at query time. Track/upgrade when available; avoid untrusted image inputs where possible. |
| Runner differences | CI uses `windows-latest` with Python 3.11/Node 24; local has Node 26 and engineering tools. Live tools are not installed on GitHub runner; mocked/non-live suite must stay green, live checks stay manual/workstation. |
| Test time | Backend non-live suite is slow (~20 min full baseline with local tools); CI timeout 45 min. Optimize later only with evidence, not by skipping tests. |
| Real-world proof | No hardware or real STT run; all claims remain labelled simulated/generated/reviewed, never physically verified. |
| Linter / frontend static tooling | No ESLint/Prettier configured; current static checks are `tsc --noEmit` + Vite build + Python compileall. Add tooling only as a tested increment. |
