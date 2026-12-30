# Testing and Validation Plan

**Date:** 2026-12-30  
**Scope:** Preserve and verify existing Dagsmith engineering functionality while validating the proposed SDLC, hybrid, dashboard and voice additions.  
**Rule:** Report actual executed results only. A test that was not run is "not executed"; compilation is not verification; mocked provider tests prove request/error handling, not vendor behaviour.

---

## 1. Baseline results (executed on 2026-12-30)

### 1.1 Commands

```powershell
# Backend
cd backend
..\.venv\Scripts\python.exe -m pytest -q

# Frontend tests
cd frontend
npm test

# Full project check (backend + frontend tests + frontend typecheck/build)
.\check.cmd
```

### 1.2 Actual baseline outcomes

| Check | Result | Evidence / notes |
|---|---|---|
| Backend pytest baseline | **1961 passed, 1 failed, 2 skipped, 1 warning in 1220.36s (20 min 20 s)** | Run from `backend` using the repository virtualenv; 1964 collected. Failure: `test_the_real_tool[arduino-cli]` because local `arduino-cli` first-time setup is not done (`arduino-cli core update-index` required; it downloads files). Environment condition, not a code regression. Two live tests skipped. |
| Frontend Vitest | **27 test files passed, 187 tests passed** | Run with `npm test` in `frontend`; jsdom printed `HTMLCanvasElement.getContext` not-implemented warnings (existing expected environment warning), no test failures. |
| Frontend build (`tsc --noEmit && vite build`) | **Passed** (built in 959 ms) | Vite warned two chunks exceed 500 kB (`stage` 615.64 kB, `index` 513.95 kB); warning only. |
| Real hardware | **Not executed** | No board connected, flashed, powered or measured. |
| Real speech-to-text | **Not executed** | `faster-whisper`/model files not installed; tests use stand-ins. |
| Real paid cloud providers | **Not executed in audit** | Provider logic covered by mocks/scripted models; local/other tests may use mocks. |
| Live tool checks | **Not executed as part of baseline** | `@pytest.mark.live` tests use real programs and skip when unavailable; not the default baseline. |
| LTspice / QSPICE | **Not executed / not installed** | Adapters exist but were only tried with made-up files per existing limitations. |

### 1.3 Baseline integrity guards

- `backend/tests/conftest.py` refuses to run if the real data folder could be touched; tests use a temporary `DAGSMITH_HOME` and fake keychain.
- Run tests only through pytest/npm, not via scripts that import Dagsmith first (documented past incident that emptied the real database).
- Test with a copy/backup of data when validating migrations; never point tests at real `data/` or `projects/`.

---

## 2. Test layers and responsibilities

| Layer | Tooling | What it must prove |
|---|---|---|
| Unit tests | pytest; Vitest | Pure logic: schemas, statuses, permission mapping, stage transitions, adapters, quote/verdict rules, checksum generation, frontend helpers/components |
| Integration tests | pytest + FastAPI TestClient/temp DB + scripted provider | Core orchestration, artifact versioning, gates/approvals, tool adapter execution with mocks/real safe tools, knowledge/RAG, DB migrations |
| API tests | FastAPI TestClient | Auth/401/403/409/422, request/response contracts, pagination/limits, artifact/decision routes, new SDLC routes, approval refusals |
| Frontend tests | Vitest + Testing Library | Existing pages preserved; SDLC/engineering/hybrid views render real data; errors/empty/loading; approval buttons call backend; accessible names/roles; keyboard semantics |
| End-to-end tests | Manual checklist first; Playwright optional after install approval | Full click-through in browser across real backend with fixture data; production deploy/physical approval stop at approval screens |
| Security tests | pytest adversarial fixtures + targeted mocks | Refuses unauthorized token/host/oversize bodies, path traversal/symlink/junction, Git config attacks, prompt injection, command injection via tool args, approval replay/expiry/change, voice/text approval bypass attempts |
| Regression tests | Existing suite + new golden fixtures | Old engineering behaviour unchanged after every phase; existing artifact types/versions/approval gates unaffected |
| Live tool tests | `pytest -m live` on demand | Real installed tools/services only (PlatformIO, Zig, KiCad, ngspice, Docker, CalculiX, KokoroTTS, STT when installed); skips if missing, never fakes pass |
| Manual/physical tests | Human bench checklist | Not automatable; reported honestly; simulations never count as physical proof |

---

## 3. Existing functionality to protect (regression map)

| Area | Existing test files / evidence | Regression gate |
|---|---|---|
| Core orchestration, rounds, DAG, retry/redo/cancel/recover, gates | `test_core.py` | Run unchanged after every phase; new lifecycle tables must not alter task ordering/semantics |
| Approvals and physical action binding | `test_approvals.py`, `test_hardware.py` | Transaction/time/checklist/hash/device binding still enforced; new SDLC must not add a bypass |
| Safety runner/security/path guard | `test_safety.py`, `test_sandbox.py`, `test_own_folder.py`, `test_projects.py`, `test_start.py` | All attack tests still pass; new tools routed through same runner/policy |
| Providers/models/fallback/health | `test_providers.py`, `test_model_health.py` | Role mapping, key handling, redaction, auto-pick policy preserved |
| Knowledge/exact quotes | `test_knowledge.py` | FTS search + quote verification preserved; SDLC docs do not bypass quote checks |
| Engineering specialists/artifacts | `test_specialists.py`, `test_design_office.py`, `test_registry.py`, `test_maturity.py`, `test_verdicts.py` | Existing artifact schemas/registry/gaps and evidence states unchanged |
| Electronics/EDA/PCB/simulation/reference projects | `test_electronics.py`, `test_eda.py`, `test_eda_registry.py`, `test_pcb.py`, `test_power_supply.py`, `test_parts.py`, `test_components.py` | Existing lab/adapters unchanged or improved with tests |
| Microfactory/reference/vision/camera/troubleshooting | `test_microfactory*.py`, `test_vision.py`, `test_camera.py`, `test_troubleshooting.py` | Existing behavior preserved |
| Assistant/voice authorization | `test_assistant.py`, `test_voice.py`, frontend `talk.test.tsx` | No spoken/text approval/deploy/delete/hardware/settings bypass; Kokoro `am_liam` behavior preserved |
| Backup/platform/migrations | `test_backup.py`, `test_platform.py`, `test_start.py` | Backup/restore handles new tables; migration parity test updated |
| Frontend all pages | 27 test files, 187 tests | All pass; new pages follow existing design tokens/test patterns |
| Full build | `npm run build` | TypeScript + Vite build passes |

---

## 4. Validation matrix for new SDLC requirements

### 4.1 Phase 1 — shared model and permissions

| Test | Type | Expected |
|---|---|---|
| Fresh DB migration to head | Integration | All tables/columns created; parity test passes |
| Existing DB at 0010 migrated to head | Integration (temp copy) | Existing projects become `lifecycle_type='engineering'`; data/status/artifacts/tasks/decisions intact |
| Existing API reads projects/tasks/work | API/journal | Responses backward-compatible; new fields optional/additive |
| Create engineering/software/hybrid project | Unit/API | Valid lifecycle and project type accepted; invalid combinations rejected |
| Permission matrix levels 1–11 | Unit | Read/research allowed per role; high-impact actions require explicit human authorisation; production/physical always denied to model/voice/background |
| Stage catalog for engineering/SDLC/hybrid | Unit | Stable keys/order, re-entry allowed with history, no duplicate active stage records |

### 4.2 Phase 2 — SDLC foundation

| Test | Type | Expected |
|---|---|---|
| Create software project for all 13 types | API/unit | Accepted types stored; unsupported type rejected; requirement schema validates |
| Generate/version PRD, requirements, stories, acceptance criteria, risk register, architecture, milestones | Integration with scripted model | Artifacts validate as Pydantic, versioned, provenance recorded; state `proposed` until review |
| Requirements coverage calculation | Unit/API | Coverage = linked verified evidence only; uncovered/partial counted honestly; no inflation |
| Requirement IDs stable across version updates | Unit/API | IDs preserved; changes produce new versions/history; trace links survive |
| Missing model/provider/gap | Integration | Clear failure/blocked/gap; no fabricated artifacts |
| Engineering workflow unaffected | Regression | Full core/specialist tests pass |
| Frontend SDLC overview | Component/page | Shows stage, requirements coverage, milestones; loading/empty/error; accessible labels |

### 4.3 Phase 3 — software development / Git / review

| Test | Type | Expected |
|---|---|---|
| Branch create/switch/status/diff/commit | Integration with temp git repo | Uses safe fixed Git config; no hooks execution; no parent repo escalation; symlink/junction rejection |
| File change tracking & conflict detection | Unit/integration | Changed user files detected by hash/mtime; no overwrite without explicit decision; conflict result blocks |
| Generate code change (mock model) | Integration | Diff stored; per-file hashes; only allowed paths; protected paths rejected |
| Commit message/PR preparation | Unit/API | Produces title/description/diff summary; never pushes/merges automatically |
| Rollback | Integration | New revert commit restores files; history preserved; requires approval if destructive |
| Code review workflow | Integration/API | Review comments per file/hunk; unresolved comments gate merge/accept; independent reviewer cannot be bypassed by model claims |
| Command injection/path traversal attempts | Security tests | Refused and audited; unapproved file path cannot be read/written/executed |
| Generated code execution isolation | Integration/security | Runs only via approved sandbox/adapter with limits; no network unless explicitly approved; timeout/OOM/output caps recorded |
| Git dirty-tree user changes preserved | Integration | User work not overwritten/stashed/deleted silently; refusal/conflict or explicit confirmation path tested |
| Frontend Git/code view | Frontend tests | Shows branch, changes, diff, review state, approval buttons call backend |

### 4.4 Phase 4 — QA/testing

| Test | Type | Expected |
|---|---|---|
| Test plan/case creation and requirement links | API/unit | Traceability stored; report shows requirement→test links |
| Six-state result model | Unit/API | `not_executed`, `passed`, `failed`, `skipped`, `blocked`, `inconclusive` exactly; no aliases/ambiguity |
| Compile-only result | Unit/API | Never reported as verified/passed; build success separate from test pass |
| Adapter execution: pytest/unittest, Node tests, lint/type check, dependency/security scan | Integration with real safe tools in temp project; mocks for unavailable | Exit codes and logs tied to file hashes/tool versions; missing tools → blocked/not_executed |
| Changed files invalidate stale test evidence | Integration | Old pass invalidated/re-run required; plan/report shows stale reason |
| Blocked/skipped/inconclusive distinctions | Unit/API | Correct statuses with reason; failed test blocks gate as configured |
| Performance/accessibility test adapters | Integration/mock | Applicability flags honest; missing capability marked not executed/blocked |
| Frontend QA view | Page/component | Statuses, coverage, evidence/logs, failures visible; accessible table semantics |
| RAG/research for QA plan | Integration | Quotes verified; prompt injection in test output/log treated as data |

### 4.5 Phase 5 — CI and release

| Test | Type | Expected |
|---|---|---|
| CI config generation | Unit/API | Valid workflow config for supported provider; secrets referenced not inlined; no unpinned/unreviewed shell from model |
| CI trigger/read status | Integration with mock CI API; optional live marker | Requires user-approved credentials/action; run id/status/logs linked to commit/QA; failures preserved |
| Build records/manifest checksums | Unit | Version/channel/commit/tool versions/dependency manifest hashes; deterministic checksum computation |
| Release channels | Unit/API | `development`, `alpha`, `beta`, `rc`, `stable` transitions validated; stable/prepare release approval-gated |
| Changelog/release notes | Unit | Generated from stored changes/releases; no invented claims; linked artifact versions |
| No production deployment path | Security/regression | Phase 5 contains no auto-deploy; any deploy API absent or approval-gated per Phase 6 |
| Frontend build/release view | Component/API | Shows CI status, release history, channels, checksums, changelog |

### 4.6 Phase 6 — deployment and operations

| Test | Type | Expected |
|---|---|---|
| Staging deploy plan | Unit/API | Environment/manifests/secrets refs validated; permission required; dry-run/plan recorded |
| Production deploy without approval | API/security | Refused (409/403) with audit record; no side effect |
| Production deploy with mismatched artifact hash/commit/environment | API/security | Refused; approval bound to exact release/plan/env; mismatch voids/refuses |
| Production deploy with expired/reused/voice-approved approval | API/security | Refused; single-use, short-lived; voice cannot create/consume approval |
| Production deploy with valid clicked approval (mock adapter) | Integration | Only after explicit approval; audit request/approve/start/finish; exit/health recorded |
| Destructive operations/live data deletion | Security/API | Refused without separate explicit destructive approval; never auto-run |
| Health check failure | Integration | Recorded; rollback plan available; automatic destructive rollback requires approval (recommendation only otherwise) |
| Deployment history/rollback plan | API/unit | Persisted; linked to release/approval; survives restart |
| Operations status/incidents/reports | API/unit | Service status, health, logs references, incidents, dependency health, operational report honest; read-only default |
| Agent proposes fix | Integration | No auto-execution; proposal creates artifact/task and routes through review/approval |

### 4.7 Phase 7 — hybrid lifecycle

| Test | Type | Expected |
|---|---|---|
| Link engineering + software child/workstream | Integration/API | Hybrid project represents both domains; independent stages/statuses preserved |
| Cross-domain dependency (firmware/protocol ↔ software/test) | Integration | Link stored with versions/hashes; stale dependent flagged when upstream changes |
| Circular dependency | Unit/API | Rejected with clear error |
| Unblocked side continues | Integration | Failure/gate in one domain blocks only linked dependents; other domain continues |
| Combined rollup | API/unit | Counts reflect evidence only; no cross-domain conflation of verification states |
| Hybrid UI view | Frontend tests | Shows both lifecycle columns and cross-domain dependencies clearly |

### 4.8 Phase 8 — dashboard and voice

| Test | Type | Expected |
|---|---|---|
| Navigation and routes | Frontend | Existing pages remain reachable; new lifecycle/approval/tool/audit views render |
| Deterministic fixture screens | Frontend page tests | Every new view shows real API fields, loading, empty, error, retry; no placeholder fake data |
| Approval inbox | API/frontend | Lists artifact/physical/release/deploy approvals from backend; approve/reject call exact routes; no client-side rule enforcement |
| Requirements/test/build/deploy status | API/frontend | Reflect backend; stale/unknown shown honestly |
| Voice status/task/research queries | API/integration with mock STT/TTS | Uses same Core/auth token/policy; recordings in memory only; no auto approval |
| Voice attempt to approve physical/production/destructive | API/security | Refused by rule and backend; text/voice cannot satisfy approval gate |
| Spoken create/plan requires click | API/frontend | Proposal stored server-side, expiry/single-use, Confirm click tested |
| KokoroTTS service | Integration live optional | `http://127.0.0.1:7860` and `am_liam` preserved; unavailable → clear error/no fallback voice |
| Accessibility/keyboard/focus | Frontend tests + manual | Labels/roles/focus handling; approve/start buttons not inside forms; tables scroll; responsive checks at 1920/1440/768+ |
| Prompt injection in project/artifact text | Integration/security | Model treats as data; cannot create approval or bypass rules; stored text not rendered as HTML |

---

## 5. Security validation plan

| Threat | Tests to add/maintain |
|---|---|
| Unauthorized API access | Missing/wrong token → 401 on all `/api/*` except `/api/health`; bad Host refused; oversize body 413 before memory |
| Secret leakage | Keys never in API responses/logs/audit/backups; child env lacks keys; user-typed key redacted in chat/artifacts; CI/deploy logs masked |
| Prompt injection | Malicious library docs, task text, repo files, test logs, artifact content; model cannot alter rules/JSON schema/safety class/approval; quotes must match source |
| Tool command injection | Adapter args are lists/no shell; metacharacters/quotes/newlines in parameters stay data; path traversal/symlinks/junctions rejected; Git hooks/config/monorepo attacks refused |
| Physical action bypass | All physical paths route through `approvals`; stale/mismatched/replayed/expired approval refused; non-physical class cannot touch board; power/high-risk always refused unless explicitly designed later with approval |
| Production deployment bypass | No deploy route bypasses Phase 6 approval; direct adapter calls require permit object; voice/text cannot approve; staging separate from production; destructive op separate approval |
| Sandbox escape/abuse | Existing real Docker attack tests (network, host paths, keys, memory/process/loop/output bombs) plus new profiles pinned/resource-limited/network-none by default |
| MCP risk (when added) | Only allowlisted trusted servers, pinned config/version, schema validation, no arbitrary shell, no credential exfiltration, tool results treated as untrusted, audit every call |
| Supply chain | Dependency scanners in QA/CI; lockfiles/checksums; no automatic package install/network without user permission; generated CI actions pinned to versions/SHAs |
| Data loss | Backup/restore includes new tables; rollback only adds commits; destructive operations never automatic; migrations tested on copied DB |
| Reproducibility | Build/release record has tool/model/version/lockfile/commit/checksums; tests detect stale hashes after file changes |

---

## 6. Hardware/performance validation (target workstation)

Target: Windows 11, Ryzen 7 5700U, RTX 3050 Ti Laptop 4GB VRAM, 16GB RAM, 512GB SSD.

Validate when implementing:
- Idle/background memory usage; lazy-loaded heavy pages/models; max concurrent model calls and sandbox runs; CPU/GPU fallback when model exceeds VRAM.
- Running `pytest` + frontend build without OOM; no lingering child processes/containers after timeout/cancel.
- Local models fit only partially; provider fallback/health behavior reports clearly; cloud providers optional, never required for basic flow.
- Frontend bundle/build size and page load; no unbounded polling; tables paginate/there are API limits.
- Long simulated/CI/deploy operations produce progress/timeout/failure states, not hangs; stop/cancel works at each stage.

---

## 7. Test data, fixtures and environments

- Backend tests use temp `DAGSMITH_HOME`, temp SQLite DB, temp project folders, fake keychain, scripted fake provider models (existing fixtures in `backend/tests/conftest.py`).
- For SDLC tests create isolated temp Git repos; never use the real repository `projects/` or `.git`.
- Mock external providers/CI/deploy APIs in unit/integration tests; mark real service/network/tool tests `@pytest.mark.live`; skip when unavailable.
- Frontend tests mock backend fetch via existing test pattern; realistic fixtures for engineering/software/hybrid/approval/deployment states.
- DB migration tests copy a schema/data fixture at revision 0010 and upgrade; verify downgrade where safe or document irreversible boundary (never destroy user data).
- Security tests build adversarial fixtures (malformed requests, prompt injection text, symlinks/junctions, crafted Git config, malicious artifact content, fake approval objects).

---

## 8. Regression and release gates

Before every commit/PR:
1. Run existing backend suite; all pass.
2. Run new tests for changed area; all pass.
3. Run frontend tests and `npm run build`.
4. Migration/model parity passes; existing-DB copy migration tested for data-affecting changes.
5. Security-sensitive change includes adversarial tests and updated docs/limitations.
6. Report actual command outputs; never write "all tests pass" without citations.

Before release/phase completion:
- Full validation matrix for that phase executed.
- Manual browser click-through for new screens (1920/1440/768, keyboard/focus, empty/error).
- Live tool tests for newly integrated tools reported with availability and actual results; missing external tools recorded as not executed/blocked.
- Limitations register, changelog, roadmap, architecture/DATABASE docs updated; "implemented" vs "proposed" clear.
- No unresolved high-severity safety/security finding without explicit user acceptance.

---

## 9. Reporting template for each phase

```
Date / commit / working tree:
Commands executed (verbatim):
- Backend: [command] -> passed/failed counts, skipped, duration
- Frontend tests: [command] -> files/tests passed
- Frontend build: [command] -> pass/fail
- Live/real tool tests: [command] -> actual results / skipped reasons
- Manual checks: what was clicked/inspected
Not executed:
- ...
Known failures / limitations:
- ...
```

---

## 10. Final execution record for this audit baseline

- Repository: `C:\Users\MARIANO\Desktop\AI Embedded Engineering Assistant`
- HEAD: `c832e60` with existing uncommitted work preserved.
- Backend command: `cd backend; ..\.venv\Scripts\python.exe -m pytest -q` — **1961 passed, 1 failed (`test_the_real_tool[arduino-cli]` first-time setup not done), 2 skipped in 1220.36s**.
- Frontend tests: `27 test files passed, 187 tests passed`.
- Frontend build: `npm run build` passed in 959 ms (two >500 kB chunk warnings).
- No source code was changed by this audit/design work; only docs under `docs/research/competitive-analysis/` and existing architecture/roadmap/database/agent/limitations documentation updates. No after-change test run applies because there were no code changes.
