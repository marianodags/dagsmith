# Dashboard UX Proposal

**Status:** Proposed UX and API extension. Current pages are described as built; new routes, views, fields and endpoints are **not implemented** unless marked "existing". This is an extension of the existing React application, not a replacement dashboard.

**Baseline sources:** `frontend/src/App.tsx`, `frontend/src/pages/*`, `frontend/src/ui.tsx`, `docs/FRONTEND.md`, `docs/TEST_STRATEGY.md`, `docs/VOICE_ARCHITECTURE.md`, `docs/ENGINEERING_WORKFLOWS.md`. Existing manual viewport checks are 1920, 1440 and 768 pixels wide (`TEST_STRATEGY.md`).

---

## 1. UX principles

1. **One application, one shell.** Keep React 19, hash routes, sidebar, status bar, shared `work.tsx` poll, design tokens and existing pages. No second admin dashboard.
2. **Backend decides.** Screens render server state and send typed requests. They never pre-check approval rules or infer that an action is allowed.
3. **Three states stay separate.**
   - **Workflow state:** where work sits in a lifecycle (idea, requirements, build, staging, production).
   - **Evidence state:** how far a result was actually checked (`Proof` ladder: generated, rule/source checked, compiled, simulated, tested on this computer, audited on paper, physically verified where applicable).
   - **Operational state:** what is currently deployed/running/healthy.
   A deployed artifact is not a verified artifact. A simulated circuit is not a bench-tested board. A completed stage gate is not proof of correctness.
4. **No invented numbers.** Completion, coverage and progress come from explicit records. If criteria or measurements are absent, show `—` or "Not measured", not 0% or a guess.
5. **Real data only.** Missing subsystems show an honest unavailable/empty state, never a fake button, disabled-looking teaser that still routes somewhere, or placeholder chart.
6. **Dense but scannable.** Tables, compact badges, explicit counts, stable layout. Details expand in-page or in a side panel; no nested modal chains.
7. **Approval is never a speed bump.** High-impact actions need reading, deliberate physical input, exact target visibility and backend enforcement. No bulk approvals, no Enter shortcut, no voice approval.

---

## 2. Page preservation and navigation

### 2.1 Existing pages kept

| Existing route | Existing page | Proposed change |
|---|---|---|
| `#/` | Command center | Extend with cross-domain "Needs you", active work, delivery pulse; keep agent core/status |
| `#/projects` | Projects | Add type filters and lifecycle/evidence summary; keep cards/list and new-project flow |
| `#/projects/<id>/<tab>` | Project workspace | Keep address pattern; add unified overview and contextual software/hybrid tabs |
| `#/workspace` | Workspace / artifact explorer | Extend with artifact lineage, filters, hash/evidence badges; keep result viewer layout |
| `#/electronics/<tab>` | Electronics lab | Unchanged; linked from engineering and hybrid projects |
| `#/code` | Code lab | Unchanged; clearly labelled as standalone sandbox, not a project source view |
| `#/microfactory` | Microfactory | Unchanged; preserve engineering demo view |
| `#/components` | Components | Unchanged; deep-linkable from requirements/BOM where relevant |
| `#/testing` | Simulation and tests | Extend filters for automated software tests, stale evidence and failures; preserve engineering tests |
| `#/agents` | Agents and workflow | Add "Activity" view/tab; keep registry/workflow |
| `#/knowledge` | Knowledge base | Extend with scope/coverage/provenance labels; keep documents/search/ask |
| `#/assistant` (`#/talk` alias) | Talk | Keep; voice parity for read-only status and draft requests |
| `#/safety` | Safety center | Keep physical approvals, boards, bench tests, history; link to unified inbox |
| `#/settings` | Settings | Keep providers, models, voice, tools, backups, diagnostics; link to Tool catalog |

No existing page is removed or renumbered.

### 2.2 Proposed additions

| Proposed route | Working name | Purpose | Visibility |
|---|---|---|---|
| `#/approvals` | Approvals | Unified inbox across physical, release, staging and production approvals (read/triage; decisions remain typed per domain) | Always; badge count in nav |
| `#/approvals/<id>` | Approval detail | Exact target, evidence, checklist, typed confirmation, expiry and audit trail | Deep link from inbox and project |
| `#/delivery` | Delivery | Cross-project build, release, deployment and operations overview; tabs `/builds`, `/releases`, `/deployments`, `/operations` | Shown only when at least one backend capability is enabled; direct route shows "not enabled" state |
| `#/tools` | Tools | Integration catalog, health/self-test detail, permissions, data-egress labels, adapter manifests and run history | Proposed; read-only until adapters exist |
| `#/audit` | Audit history | Cross-project filterable audit/decision/tool-run timeline (read-only) | Proposed; existing project and Safety histories remain |
| `#/projects/type/engineering` | Engineering projects | Filtered project list | Proposed |
| `#/projects/type/software` | Software projects | Filtered project list | Proposed |
| `#/projects/type/hybrid` | Hybrid projects | Filtered project list | Proposed |
| `#/projects/<id>/tasks` | Tasks | Task execution and queue state for the project | Proposed; can initially live inside overview/plan |
| `#/projects/<id>/requirements` | Requirements | Baseline, coverage and trace links for software/hybrid | Proposed |
| `#/projects/<id>/code` | Code | Project source tree and file viewer for software/hybrid | Proposed |
| `#/projects/<id>/changes` | Changes | Git status, branches, commits, diffs and review state | Proposed |
| `#/projects/<id>/releases` | Releases | Release candidates, evidence, artifact digests and history | Proposed |
| `#/projects/<id>/deployments` | Deployments | Staging/production records, health, approvals and rollback | Proposed |
| `#/projects/<id>/operations` | Operations | Post-deploy health, incidents and monitoring checks | Proposed |
| `#/projects/<id>/integration` | Integration | Hybrid hardware/software interface matrix and joint gates | Proposed for hybrid only |

Route parsing note: reserve `type` as the second segment under `projects`; project IDs must never equal `type`. Existing `#/projects/<id>/<tab>` parsing stays compatible. Filters search/status can use the hash query, for example `#/projects/type/software?q=api&stage=verification`, parsed by the route helper. Unknown project IDs/tabs show a clear not-found panel, not a blank workspace.

### 2.3 Navigation groups

Keep the existing sidebar. At 1920/1440 the full menu shows the groups below; at narrow widths the current two-column/one-column mobile menu remains.

| Group | Items |
|---|---|
| Work | Command center, Projects, Workspace |
| Build | Electronics, Code lab, Microfactory, Components, Simulation and tests, Delivery |
| Assist | Agents, Knowledge, Talk |
| Control | Approvals, Safety, Tools, Audit, Settings |

`Approvals` shows a numeric badge from the shared `/api/work` response; `Projects` keeps its waiting-for-you badge. `Delivery` is hidden or marked unavailable if the backend reports no delivery capability (server-provided capability flag), so the UI does not promise deployment that does not exist.

```mermaid
flowchart TB
  Command[Command center #/] --> Projects[Projects #/projects]
  Command --> Approvals[Approvals #/approvals]
  Command --> Delivery[Delivery #/delivery]
  Projects --> Type[Type filters: engineering / software / hybrid]
  Projects --> Workspace[Project workspace #/projects/id/tab]
  Workspace --> Overview[Unified overview]
  Workspace --> Eng[Engineering tabs]
  Workspace --> Soft[Software tabs]
  Workspace --> Common[Documents, Files, Audit, History]
  Soft --> Requirements[Requirements] --> Code[Code] --> Changes[Changes] --> Testing[Testing] --> Build[Build] --> Releases[Releases] --> Deploy[Deployments] --> Ops[Operations]
  Delivery --> DeliveryTabs[Builds / Releases / Deployments / Operations]
  Tools[Tools #/tools] --> SettingsTools[Settings > Tools]
  Audit[Audit #/audit] --> ProjectAudit[Project audit]
```

---

## 3. Shared page structure

### 3.1 Command center (`#/`)

Keep the existing agent core/status identity. Reorganize around four top zones, responsive:

1. **Needs you.** Pending approvals sorted by risk then expiry, failed gates, blocked tasks. Each row: type, project, exact target short name, risk label, time left, one "Review" link. No approve button in the list.
2. **Active work.** Running tasks with honest progress ("7 of 12 tasks done"), waiting state (rate limit, approval, dependency), stop controls where existing behavior supports them. Link to project tasks.
3. **Delivery pulse.** Software/hybrid only: stage-gate blockers, latest test/build status, releases awaiting approval, deployment health alerts. Engineering-only users see current engineering status unchanged.
4. **System health.** Tools that are missing/unhealthy, provider/key status, local services (Ollama, KokoroTTS, Docker) without exposing secrets or full paths unnecessarily.

At 1920: 12-column grid, Needs You and Active Work larger than health. At 1440: 8-column, health collapses below. At 768: single column; Needs You first.

### 3.2 Project list (`#/projects` and type routes)

Preserve existing create-project flow. Add type tabs: All, Engineering, Software, Hybrid. Each project card/row shows:

- name, archived/active state, type badge, lifecycle stage and current gate state;
- latest evidence summary by exception ("2 failures", "1 stale test", "No build"), not a wall of green checks;
- pending approval count;
- for software: current branch, latest release, deployment environment status;
- for engineering/hybrid: simulation/test/physical approval state as applicable.

Default sort: needs attention, then recently updated. Do not compute "health score".

### 3.3 Unified project overview (`#/projects/<id>/overview`)

This is the default tab for every project and replaces no data source; it composes existing endpoints plus proposed lifecycle read model.

**Header**

- Project name, type and lifecycle badges; archived state; description.
- Primary facts: current stage/track, gate requiring action, last updated.
- Actions depend on backend state: "Plan again", "Stop", "Review approval" only when allowed. No "Deploy" until enabled.

**Three separated panels**

| Panel | Content | Rule |
|---|---|---|
| Workflow | Stage rail, gate criteria, owner/role for each next step, blocked reason | Uses lifecycle records; no inferred completion |
| Evidence | Latest artifacts with proof state, stale evidence warnings, acceptance checks, test/build evidence, audit findings | One artifact = one version + hash; stale badge if input hash/tool version changed |
| Operations | Environment status, latest deployment, release version, pending approvals, open incidents | Engineering projects show "Not applicable"; no fake operational panel |

**Software-centric summary cards** (shown for software/hybrid when data exists):

- **SDLC stage:** stage name, gate status, criteria met/total, links to unmet criteria.
- **Completion:** only "gates passed / gates total" and "required tasks done / total"; otherwise `—`.
- **Requirements coverage:** baselined requirements with current verifying evidence / total baselined. Separate buckets: covered, failing, uncovered, stale, waived (with reason and approver). Waived is never counted as covered.
- **Development progress:** open issues, tasks in progress, commits since base, changed files; no story-point guessing unless a real planning tool supplies points.
- **Tests:** last run, passed/failed/skipped/error, coverage if measured, stale state, failing test links.
- **Build:** latest build status, commit, artifact digest, duration, log link.
- **Releases:** latest release candidate/version, evidence status, artifact digest.
- **Deployment:** environment, deployed version/digest, health, approval ID, time; "Not deployed yet" if none.
- **Pending approvals:** count and links, never inline approve.

**Next actions rail** lists the smallest legitimate next step: resolve failing test, approve gate, review diff, provide missing credentials. No recommendation generated without a source; label AI suggestions clearly.

### 3.4 Hybrid projects

Show two compact tracks side by side at 1920/1440 and stacked at 768:

- **Engineering track:** existing engineering stages/evidence (requirements, design, simulation, tests, audit, physical approvals).
- **Software track:** requirements, design, code, changes, tests, build, releases, deployments.
- **Synchronisation gates:** hardware/software interface review, protocol/pin map freeze, integration test, joint release, staging/production readiness for combined firmware + software.

Shared tasks use existing `TaskDependency` and artifact versions. The overview shows cross-track blockers explicitly ("Software test waits for approved circuit v3"), not hidden inside one track.

---

## 4. Software project workspace tabs

Existing engineering tabs remain unchanged for engineering projects. Visibility depends on `project_type` and available data; a tab with no supported backend capability is hidden rather than filled with fake content.

| Tab | Route | Content | Empty / error behaviour |
|---|---|---|---|
| Overview | `/overview` | Three-state summary above | Missing lifecycle record: show legacy project status and "Lifecycle not configured" |
| Requirements | `/requirements` | Baseline list, stable IDs, priority, acceptance criteria, verification links, coverage matrix, change/waiver history | No baseline: Empty with "Create requirements" if allowed; coverage `—` |
| Design | `/design` | Architecture decisions, interfaces, data model, threat model, diagrams as artifacts | No design: Empty; not a blocker until gate says so |
| Code | `/code` | Repository tree, file viewer with text/code only, line references, file hash, generated/edited origin, never render untrusted HTML | No repo: empty with explanation; large/binary file metadata only |
| Changes | `/changes` | Branch, base/head, status, commit list, unified diff viewer, changed files, review state, stale checks | No Git: empty; diff failure shows Problem + retry, never partial mislabeled diff |
| Testing | `/testing` | Test runs, QA/defect list, pass/fail/skip/error, coverage if measured, stale evidence, logs, failed-test detail | Not run: Empty "No test evidence"; runner missing: Problem with setup link |
| Build | `/build` | Build queue/history, commit, status, duration, log excerpt, artifact digest, SBOM/provenance links when built | No build: Empty; failed build: error summary + log |
| Releases | `/releases` | Release candidates, version, artifact digest, evidence checklist, approval state, release history, publish controls only if backend exists | No subsystem: "Release records are not implemented"; no publish button |
| Deployments | `/deployments` | Environment cards (staging, production), deployed version, health, approval link, rollback plan, deployment history | No deployment subsystem: explicit unavailable state; no fake deploy button |
| Operations | `/operations` | Health checks, incidents, monitoring checks, last deploy, logs/metrics snippets (redacted), on-call notes | No monitoring: Empty; read-only until monitoring adapter exists |
| Integration | `/integration` | Hybrid interface matrix, firmware/software version compatibility, joint test evidence, cross-track gate | Hybrid only; empty state explains required links |
| Plan / Research / Simulation | existing routes | Preserve engineering workflow; Plan can show software delivery plan if present and mark it distinct from requirements | Existing behaviour preserved |
| Audit / Documents / Files / History | existing routes | Common records; add links/filter for new artifact types and origin labels | Existing behaviour preserved |

Tab grouping for navigation: **Define** (Overview, Requirements, Plan, Research, Design), **Build** (Code, Changes, Build, Integration), **Verify** (Simulation, Testing), **Deliver** (Releases, Deployments, Operations), **Records** (Audit, Documents, Files, History). On narrow screens use a scrollable tab row or native select with proper label; never hide the active tab.

### 4.1 Details that must stay honest

- **Requirements coverage:** computed by server from trace links. A requirement is covered only when linked to current evidence that passes the requirement's verification method. Evidence generated by a model alone is not verification. Stale, failed and waived counts are shown separately.
- **Completion:** stage-gate criteria are explicit records. Do not show an overall percentage that mixes requirements, tasks and tests. If a completion number is shown, label its denominator.
- **Open issues:** sourced from the project's issue/defect records; severity and status from the source. Model-generated suggestions are labelled as suggestions.
- **Test results:** include the command/adapter, version, environment hash, commit hash, timestamp and log. Failed tests show failure excerpt and link; a flaky test label appears only if recorded by the runner or a human.
- **Build status:** include artifact digest and whether it was built from the exact commit; dirty working tree is visible. A green build is not a test pass.
- **Release history:** immutable records; a superseded candidate stays visible as superseded.
- **Deployment status:** exact version/digest, environment, approval decision, time, health and current status. "Healthy" only from a real health check within its freshness window.

---

## 5. Cross-project areas

### 5.1 Agent activity (`#/agents/activity`)

- Table/timeline: time, agent, task, project, outcome (`running`, `waiting`, `failed`, `done`), retry attempt, model used if answered, tool calls count.
- Filters: project, agent, status, time range, failure reason.
- Link each row to task detail and produced artifact.
- Do not stream chain-of-thought or raw hidden prompts. Show task description, model/provider identity, inputs, tool calls, outputs and error. Redact secrets.
- Existing registry and workflow tabs remain.

### 5.2 Task execution (`#/projects/<id>/tasks`)

- Queue sections: running, waiting for approval, waiting for dependency, retrying, failed, done.
- Each task: title, agent, attempt count, progress from step records, started time, stop/retry/redo only if currently allowed.
- Dependency graph/list shows blocker. Rate-limit waiting states show "Waiting for provider, retry after HH:MM", not generic "Working" (`L40`).
- Detail drawer/page: inputs by artifact version, tool calls, errors, produced artifacts. Progress is never simulated.

### 5.3 Artifact explorer (`#/workspace`, project `/files`, `/documents`)

- Keep existing workspace layout: list left, viewer middle, facts/proof right.
- Add lineage strip: input artifact versions -> this artifact -> downstream artifacts/tests/builds/releases.
- Filters: project, type, state, origin (`user`, `model`, `tool`, `imported`), stale/fresh, linked requirement.
- Show content hash, created time, author/agent/model, `made_with`, gate state.
- Origin badge: "AI-generated", "tool output", "user-reported bench result", "imported document". Never style AI output as verified fact.

### 5.4 Build/release/deployment/operations (`#/delivery`)

Top-level tabs, project filter, environment filter:

- **Builds:** recent builds across projects, status, commit, toolchain, duration, artifact digest, failure link.
- **Releases:** candidates awaiting gate, approved, published, superseded; exact version and digest; missing evidence checklist.
- **Deployments:** staging and production cards/tables; approval state, deployed version, health, rollback state. If subsystem absent, the route shows "Delivery is not enabled in this build. No deployments can be performed." No active deployment control.
- **Operations:** health checks, incidents, stale monitors, recent deploy markers. Read-only initially.

### 5.5 Knowledge base (`#/knowledge`)

Keep upload, search, Q&A. Add:

- Scope chips: project-only vs library-wide; show when passages are sent to a cloud model.
- Document metadata: source, added date, hash, text-extracted vs scanned/no OCR (`L35`).
- Citation panel with exact page/chunk and "quoted text, not verification" wording.
- Coverage hint for project (which requirements cite a source); never infer credibility from citation count.

### 5.6 Audit history (`#/audit`)

- Read-only timeline/table: time, project, actor (`you`, agent, tool, system), action, target, `SafetyClass`/permission level, outcome, correlation ID, approval ID.
- Filters: project, actor, outcome, action, date, tool, approval.
- Row detail: policy decision, request/output digests, artifact links, redacted detail. Export JSON/CSV for the filtered view (proposed).
- No edit/delete controls. Existing project Audit tab and Safety history link to the same detail.
- Explain integrity limits: local audit can be modified by the OS user until a hash chain/external anchor exists.

### 5.7 Tool integrations (`#/tools`)

- Catalog cards/rows: name, category, transport, installed version, maturity/health state, licence, data egress, permission level, self-test date.
- Detail: operations, schemas, limits, health history, last runs, manifest provenance, install hint (copyable text only; never an install button).
- Filter by category/status/decision (`BUILD`, `INTEGRATE`, `REUSE`, `REFERENCE`, `DEFER`).
- Settings > Tools tests keep working; link to the new detail view. Unknown/unhealthy tools are explicitly labelled.

### 5.8 Approval inbox (`#/approvals`)

See section 7.

---

## 6. Proposed API needs

All endpoints below are **proposed** unless marked existing. Existing route shapes should remain; new fields are additive. The frontend never derives approvals, gates or coverage locally.

| UI area | Existing APIs reused | Proposed APIs / fields |
|---|---|---|
| Everything | `GET /api/work`, `GET /api/hardware/approvals` (polled by `WorkProvider`), `GET /api/models`, `GET /api/providers` | Extend `/api/work` with approval summary counts, active delivery counts, capability flags and `updated_at`; keep one poll |
| Command center | `/api/overview`, `/api/events`, `/api/projects` | Add `needs_attention`, `delivery_pulse`, `system_health` read models or compose from new endpoints |
| Projects | `/api/projects` | `project_type`, `lifecycle_type`, stage/gate summary, latest evidence exceptions, pending approval count |
| Project overview | `/api/projects/{id}`, `/api/artifacts`, `/api/events` | `GET /api/projects/{id}/overview` unified read model: workflow, evidence, operations, pending approvals |
| Requirements | — | `GET/POST /api/projects/{id}/requirements`, `POST .../requirements/{rid}/waiver`, `GET .../traceability` |
| Code / Changes | `/api/projects/{id}/files` existing for files | `GET /api/projects/{id}/code/tree`, `GET .../code/file`, `GET .../changes`, `GET .../changes/{sha}/diff`, review actions only if Git phase enabled |
| Tasks | `/api/projects/{id}/tasks`, `/api/projects/{id}/tasks/{tid}/retry\|redo` | Add task `progress`, `waiting_reason`, `depends_on`; `POST .../stop` only if new backend supports |
| Testing | `/api/projects/{id}/artifacts`, bench results | `GET /api/projects/{id}/tests`, `GET /api/tests/{run_id}`, `POST /api/projects/{id}/tests/run` (gated; sandbox only) |
| Builds | — | `GET /api/projects/{id}/builds`, `GET /api/builds/{id}`, `POST /api/projects/{id}/builds` (gated) |
| Releases | — | `GET /api/projects/{id}/releases`, `GET /api/releases/{id}`, `POST /api/projects/{id}/releases` (prepare only when implemented) |
| Deployments | — | `GET /api/projects/{id}/deployments`, `GET /api/deployments/{id}`, `POST /api/deploy-approvals`; deployment starts only via separate start endpoint after approved permit |
| Operations | — | `GET /api/projects/{id}/operations`, `GET /api/operations/health` |
| Delivery hub | — | `GET /api/delivery/summary?project_id=&environment=`, plus list endpoints above |
| Approval inbox | `GET /api/hardware/approvals`, hardware approve/reject/revoke routes | `GET /api/approvals?status=&kind=&project_id=`, `GET /api/approvals/{id}` unified read; **writes stay typed**: existing physical routes, proposed `/api/release-approvals/...`, `/api/deploy-approvals/...` |
| Tools | `/api/capabilities`, `/api/tool-checks`, `POST /api/tools/{id}/check` | `GET /api/tools`, `GET /api/tools/{id}`, `GET /api/tools/{id}/runs`; preserve existing check route |
| Audit | `/api/events` | `GET /api/audit?project_id=&actor=&outcome=&action=&cursor=&limit=`; `GET /api/audit/{id}` |
| Knowledge | existing `/api/knowledge/*` | Add origin/provenance metadata fields and egress-disclosure flags; no change to quote verification |
| Capabilities | — | `/api/work` or `/api/meta/capabilities`: feature flags for `delivery`, `software_sdlc`, `mcp`, `deployment`, so UI hides unavailable areas honestly |

API rules:

- List endpoints use cursor pagination and bounded `limit`; no unbounded audit or log payload.
- Read models include `generated_at` and the source record versions so stale UI is visible.
- Approval detail returns the current recomputed preconditions, exact target digests, expiry and whether it is still actionable; the inbox row never decides `can_approve`.
- All mutating endpoints validate project scope, permission level, `SafetyClass`, CSRF/auth as applicable and expected record version. UI sends the version it saw; backend rejects stale actions.
- New endpoints must respect the existing 1 MB body cap or use separately counted streaming limits for file upload, as `/api/knowledge` already does.

---

## 7. Approval UX and safety

### 7.1 Inbox model

Approvals appear in one inbox but retain distinct types and backend rules.

| Type | Source | Decision endpoint | Notes |
|---|---|---|---|
| Physical: load firmware / listen to board | Existing `PhysicalApproval` | Existing `/api/hardware/approvals/{id}/...` | Inbox links to existing Safety Center detail; do not reimplement its checks |
| Artifact / design gate | Proposed stage-gate record | Proposed gate decision endpoint | Approves an exact artifact version; not physical |
| Release candidate | Proposed release approval | Proposed release approval endpoint | Exact artifact digest and evidence |
| Staging deployment | Proposed deployment approval | Proposed deploy approval endpoint | Exact digest, environment, rollback plan |
| Production deployment | Proposed production approval | Separate endpoint and stricter UI | Typed confirmation, second click, short TTL, revalidation |

Inbox sections: **Waiting on you**, **Scheduled/expiring soon**, **Approved but not started**, **Used**, **Expired/void/rejected**, **History**. A single row shows: kind, project, exact target (version/digest/port), risk label, requested by and time, expires in. It has one "Review" link.

### 7.2 Detail page requirements

Every approval detail shows, from backend data:

1. **What will happen** in plain words and the exact operation/tool/target.
2. **Exact binding data:** artifact ID + SHA-256 (full, wrapped in monospace with readable spacing), environment/target, port/VID/PID/serial for physical, release version, commit for deployment.
3. **Evidence:** required checks and their status, with links to artifacts/logs. Missing, stale or failed checks block approval.
4. **Why it is risky:** consequences, irreversibility limits, rollback plan availability. For physical actions: "A job already running cannot be stopped by software. Use the physical switch or disconnect power."
5. **Checklist:** every item unticked by default where required; for physical approvals, the existing full checklist and typed project name. No "select all".
6. **Expiry and single-use:** countdown, "works once", "any change voids it".
7. **Actions:** Reject / Revoke always separate. Approve and Start are real buttons, never inside forms, no keyboard shortcut, no Enter activation. Start appears only after approval and revalidates.
8. **Audit trail:** request, decision, start, finish/void rows.

### 7.3 Production deployment confirmation (proposed, not built)

- Requires a clean tested artifact digest that matches the release record.
- Full-page confirmation, not a toast or modal stacked over a table.
- Checklist: exact environment/target verified, change/rollback plan reviewed, data migration impact reviewed, monitoring ready, no blocking incidents, authorised to deploy.
- Typed project name **and** target environment name (case-sensitive match enforced by backend); digest displayed and bound, never typed by copying a shortened hash.
- Press "Approve production deployment" outside a form; then a separate "Start deployment" button after revalidation. No bulk approve, no "remember for this session".
- Expiry suggested 10-15 minutes, one use, revoke available before start. If artifact, environment, test evidence, approval or policy changes, backend voids it and UI explains why.
- Error states: expired, already used, target mismatch, policy changed, missing permission, backend unavailable. The UI never retries an approval or start automatically.
- Stop/rollback: "Stop" cannot undo a deployment already sent. Rollback is a separate explicit action with its own target digest and approval; the UI says this before start.
- Voice and text chat cannot approve or start. A request in chat only produces a link or draft; the page requires pointer/keyboard activation.

### 7.4 Physical approval preservation

The Safety Center keeps the existing physical approval flow. The inbox only aggregates and links to it. Do not create a second, weaker approval page. If a unified detail route renders physical approvals, it must call the same backend validation and present the same checklist/typed-name/second-click rules; otherwise redirect to `#/safety`.

### 7.5 Approval microcopy examples

- Inbox empty: "Nothing is waiting for your approval." / If backend unavailable: Problem panel with retry.
- Expired: "This approval expired at 14:32. Request a new one; the old one cannot be reused."
- Stale: "The firmware changed after this approval was created. This approval is void."
- Production button: "Approve production deployment" — helper text: "This records approval only. Starting the deployment is a separate step and uses one-time approval."
- After start: "Deployment started. Dagsmith will show health checks after they report."

---

## 8. UI states

### 8.1 Global state rules

- **Loading:** shared `<Loading>` skeleton/text with what is loading. Do not show empty state while loading. `useLoad` handles route data; `useWork` shows the shared poll status; pages do not start duplicate polls.
- **Empty:** explain why there is no data and the allowed next action. Never display a fake zero chart.
- **Error:** `<Problem>` with concise cause and Retry. Permission errors say what level/role is needed; do not leak hidden project existence when multi-user ACLs arrive.
- **Stale:** if data timestamp is older than its freshness window or inputs changed, show a "Stale" badge and the reason. Do not silently show green.
- **Unavailable capability:** a page-level notice naming the missing subsystem and no primary action. Example: "Deployment is not enabled. Dagsmith has no deployment subsystem in this build."
- **Partial failure:** one failed panel must not blank the whole overview. Each panel has its own error state with Retry; shared facts stay visible.

### 8.2 State matrix

| Area | Empty | Loading | Error | Special |
|---|---|---|---|---|
| Command center Needs you | "Nothing waiting" | Loading skeleton for cards | Problem + retry; active work stays | Expiring soon highlighted with word + icon |
| Projects filtered | "No software projects yet" + create if allowed | List skeleton | Problem + retry | Archived toggle; type counts |
| Project overview | "Overview not available for this project type" | Three panels load independently | Per-panel Problem; no stale state shown as current | Unknown project -> NotFound page |
| Requirements | "No requirements baseline" | Table skeleton | Problem + retry | Coverage `—` when no baseline; stale/failed/waived buckets |
| Code / Changes | "No repository connected" | Tree/diff loading | Diff too large/binary shows metadata + explanation | Git failure never shown as clean working tree |
| Tests | "No tests run" | Run list loading | Missing runner -> setup hint, not generic error | Stale and failed badges; logs truncated notice |
| Builds | "No builds yet" | Build list loading | Build failed shows status and log link | Dirty tree badge; digest copy button |
| Releases | "Release records are not enabled" | — | Backend error | No publish button until backend exists |
| Deployments | "No deployment subsystem" / "Not deployed yet" (when enabled) | Cards loading | Problem; last known state labelled with time | Environment separation; approval id |
| Operations | "Monitoring is not connected" | Loading checks | Problem + retry | Stale health -> "Unknown", not "Healthy" |
| Approvals inbox | "Nothing waiting" | List loading | Problem + retry | Separate expired/void/used history |
| Approval detail | Not found / invalid ID | Detail loading with actions disabled | Problem + retry; action errors shown inline above actions | Expired/void banner; backend-generated exact target |
| Tools | "No adapters configured" | Cards loading | Tool unhealthy state with reason and check action | Never show missing tool as ready |
| Knowledge | Existing empty/search-no-result states | Existing | Existing | Cloud egress disclosure visible |
| Audit | "No matching events" | Table loading | Problem + retry | Load-more cursor; no estimate of total unless exact |
| Settings | Existing | Existing | Existing | Tools link; no secrets shown |

---

## 9. Accessibility, keyboard and responsiveness

Extend existing patterns, not replace them.

### 9.1 Existing patterns to keep

- Real `<button>` and `<a>` for actions; labels on every input; buttons outside forms so Enter cannot submit approve/start (`FRONTEND.md`).
- Route change moves focus to `<main>` when the pressed link disappears; skip link; `aria-current="page"`; `html data-page` accent tokens.
- Text from boards, documents and models never rendered as HTML.
- Status uses color and a word/icon; motion follows the user/system preference; WebGL is optional and text-equivalent content stays.
- Collapsible/resizable panels work by pointer and arrow keys and remember sizes.

### 9.2 Proposed additions

- **Viewports:** verify 1920, 1440 and 768 layout widths plus 200% browser zoom and at least 320 CSS px reflow for critical pages (overview, approvals, tests, changes). Tables live in their own horizontal scroll region with a visible caption/name; the page itself must not scroll horizontally.
- **Responsive layout:** 12-column desktop (1920), 8-column (1440), single column (768). Summary cards wrap 4/3/1 or 3/2/1. Approval detail stays single-column reading order at 768; actions follow evidence, not hidden off-screen. Sidebar mobile menu retains focus trap/return while open (verify).
- **Keyboard:** logical tab order; roving tabindex/arrow keys for tab bars; `Esc` closes non-destructive drawers and returns focus to opener. `Esc` must never cancel, approve, deploy or close a confirmation in a way that discards required checklist silently. No keyboard shortcut for approve/start/deploy.
- **Focus visibility:** 2px visible ring using existing tokens; never `outline: none` without replacement. Detail drawers restore focus to the originating row.
- **Screen readers:** announce async completion politely (`aria-live="polite"`); do not announce every poll tick. Approval card counts use accessible labels ("3 approvals waiting"). Stage rail has text for current/blocked/done, not color/icons alone. Tables have `<th scope>`, captions and sortable-button labels. Digest is readable in chunks; provide selectable full value and a copy button labelled "Copy SHA-256".
- **Touch/narrow:** targets at least 44×44 CSS px at narrow widths; no hover-only actions; tab rows scroll with visible gradient/scroll hint without hiding keyboard focus.
- **Motion:** no auto-animating counters, spinners that block interaction, or celebratory motion on approval/deploy. Respect reduced motion and the existing switch.
- **Testing:** automated accessibility checks (axe or equivalent, tool choice to verify), keyboard-only flows, screen-reader manual pass on Overview, Approvals and Tests, and visual checks at the three widths. Existing docs note screen reader and 200% zoom were not tested (`L41`); close that gap before claiming accessibility.

---

## 10. Voice parity

Voice remains optional; faster-whisper is not installed and KokoroTTS is optional (`L33`, `L34`). The Talk page and `#/talk` alias stay.

| Capability | Voice allowed (proposed) | Rule |
|---|---|---|
| Ask project stage / pending approval count / failing tests / latest release / deployment health | Yes, read-only | Closed intents; answer from backend read model; speak only redacted summary |
| Open a page | Yes | Emit navigation link; user clicks or UI navigates without side effect |
| Create a request / draft | Draft only | Heard text goes to editable text box; project creation needs explicit Confirm click (existing rule) |
| Approve, deploy, start, retry, stop? | **No** | Stop may end local work as today; it cannot start/approve/deploy or undo sent actions. No approval/deploy/start by voice ever |
| Delete, settings, keys, purchases | **No** | Existing closed intents and rules keep refusing; capability remains absent |
| Read log excerpts / diffs / knowledge passages | Conditional | Only redacted, access-scoped summaries; never read secrets, full audit details or untrusted HTML |

Implementation rules:

- Add new closed intents only for read-only status. Each intent maps to an existing read endpoint; no generic "ask the database" intent.
- Spoken confirmation never counts. If a user says "yes" or "approve", Dagsmith answers that a click on the approval page is required (existing behaviour).
- Voice output uses already-authorized project data and respects redaction; it does not bypass project scope when multi-user arrives.
- Microphone capture stays hold-to-talk, in-memory, one request; no wake word.
- Parity tests: every proposed voice intent has a test proving it cannot reach mutating approval/deploy/settings endpoints, and every spoken status answer matches the visible page data.

---

## 11. Component and design-system reuse

Keep `ui.tsx` primitives and tokens from `index.css`. New shared pieces only when used by two or more pages:

| Proposed component | Reuse location | Notes |
|---|---|---|
| `StageRail` / `GateBadge` | Project overview, Delivery, Projects | Workflow state only; text labels |
| `ProofBadge` / `OriginBadge` | Workspace, project files, releases, tools | Reuse `Proof` semantics; origin distinct from proof |
| `SummaryCard` | Overview, Command center, Delivery | Label, value, unit/denominator, freshness, link |
| `CoverageMatrix` | Requirements, Overview | Requirements × verification evidence; buckets visible |
| `EvidenceList` | Approval detail, Overview, Releases | Each item links to exact artifact version/hash; missing/stale shown |
| `ApprovalCard` | Command center, Approvals inbox | Read/triage only; no inline approval |
| `ApprovalChecklist` | Approval detail shared only if validation identical | No select-all; individual labelled checkboxes |
| `ChangeViewer` | Project Changes, perhaps Workspace | Strict text rendering; no raw HTML; large/binary metadata |
| `ResultTable` / `DataTable` | Tests, Builds, Deployments, Audit, Tools | Reuse existing table patterns; scroll container, caption, sort controls |

No new color system. Use existing `accent`, `teal`, `good`, `warn`, `bad`, `ember`, `text`, `dim`; badges pair color with text/icon. Do not use `ember` as state. Teal stays reserved for AI-written content.

---

## 12. Delivery phases

| Phase | Deliverable | Must not do |
|---|---|---|
| 0. Contracts | Route parser extension, capability flags, shared read-model types in `api.ts`, state fixtures, UX tests | Do not show new nav for disabled capabilities |
| 1. Overview and project filters | Unified overview for existing projects; type filters with engineering default; read-only workflow/evidence summaries from available data | Do not label missing lifecycle fields as stages passed |
| 2. Approvals inbox read model | Aggregate physical approvals plus proposed gate/release approvals; detail shell; links to existing physical flow | Do not add generic approval endpoint or bypass Safety Center |
| 3. Software workspace read-only | Requirements, Code, Changes, Testing, Build tabs backed by real adapters/records | Do not run untrusted code outside sandbox |
| 4. Delivery hub (gated) | Builds/releases lists only when records exist; explicit unavailable state otherwise | No deploy or publish button before backend gate/permit exists |
| 5. Production deployment UX | Full production approval detail, typed confirmation, second click, rollback; only after ADR-019/020 backend controls | No bulk approval, auto-retry, voice approval, or optimistic "Deployed" before confirmation |
| 6. Tools, Audit, Operations | Catalog, audit filters, health/monitoring read-only views | No editable audit, install buttons or metric fabrication |

### 12.1 Acceptance checks

- All existing pages still load at their old hash routes; `#/talk` still aliases Talk.
- Existing viewport checks pass at 1920/1440/768, plus 200% zoom and keyboard-only pass.
- No approve/start/deploy button inside a form or reachable by Enter alone.
- Inbox shows only backend-provided actionable approval; stale/expired/void states are explained.
- Every displayed percentage/count has a visible label and source; absent data shows `—`.
- Deployed ≠ verified is visibly true in overview, releases and deployment cards.
- Voice intents cannot call mutating approval/deploy/settings functions.
- Empty/loading/error states exist for every new route and panel; failure of one panel leaves the rest usable.

---

## 13. Open UX questions

- Should "Delivery" be a top-level nav item or a tab inside Projects when only a few software projects exist? This document proposes top-level only when the capability exists.
- What exact issue source will populate open issues: Dagsmith-native defects, imported GitHub/GitLab issues, or both? Not decided.
- Should staging deployment require a typed project name like production, or checklist + click? Proposed minimum: exact digest/environment/rollback checklist + click; production adds typed project and target.
- How should reviewer separation work in single-user mode? Proposed: single operator is allowed today, with a visible "self-approved" marker; multi-user mode should enforce a distinct reviewer for production.
- Which coverage metrics are meaningful per project? Only report coverage produced by a real tool; do not add story-point or "health score" guesses.
- Should the Command center keep the 3D agent core on software-only projects? Proposed yes, as identity/decoration, with data-equivalent text.
