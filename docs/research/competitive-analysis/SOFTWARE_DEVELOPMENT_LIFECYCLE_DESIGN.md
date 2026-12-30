# Software development lifecycle design

**Status:** proposed design. No software-lifecycle code, tables, routes, roles, or stages exist yet unless an item is marked **Built**. The existing engineering workflow is unchanged.

**Scope:** add software and hybrid project lifecycles to Dagsmith without replacing Dagsmith Core. The orchestrator, artifact store, approvals, safety runner, audit log, knowledge library, and UI remain shared. See [SHARED_CORE_ARCHITECTURE.md](SHARED_CORE_ARCHITECTURE.md) for the core design and schema, and [AGENT_ARCHITECTURE.md](AGENT_ARCHITECTURE.md) for roles and agent specifications.

**Legend**

| Label | Meaning |
|---|---|
| **Built** | Exists in the repository today. |
| **Proposed** | Design in this document. Not implemented. |
| **Deferred** | Deliberately outside the first implementation. |
| **Never** | Forbidden by design. |

---

## 1. Baseline and gap

### 1.1 What exists today (Built)

- **Projects:** `projects` rows and one slug folder under `projects/`. Each folder has `requirements/`, `research/`, `architecture/`, `electronics/`, `mechanical/`, `firmware/`, `software/`, `simulation/`, `tests/`, `documentation/`, `logs/`, and `exports/`. `projects.py` writes a local Git commit per save, disables Git hooks, and rejects linked or unusual repositories.
- **Core:** `core.py` runs rounds of `EngineeringTask` rows. Dependencies live in `task_dependencies`. Scheduling uses `graphlib.TopologicalSorter`. At most three tasks run at once per project. Tasks have retry, redo, cancel, and restart recovery.
- **Artifacts:** versioned rows in `artifacts`, unique by `(project_id, type, version)`. Content is JSON. Types are fixed by the agent registry. `made_with` records input versions and tools. `decisions` records a one-time yes or no on one exact artifact version.
- **Agents:** 22 registry entries: 2 core entries (`intent_engine`, `planner`) and 20 specialists. An agent is a definition, not a process. `Context.ask` validates Pydantic output; `Context.tool` runs code-chosen programs through `safety.run_tool`. Free text from a model is never a verdict.
- **Safety:** `SafetyClass` covers read, research, software execution, file modification, build, simulation, hardware inspection, physical actuation, power control, and high-risk operations. Physical approvals are one-time, last ten minutes, and bind to file hashes, port, device identity, and checklist. `POWER_CONTROL` and `HIGH_RISK_OPERATION` are always refused. `approvals.py` cannot be imported by agents or models.
- **Execution:** generated Python runs only in a locked Docker sandbox with no network. Code Lab programs run manually. `projects.py` saves text files in project folders. No other language build or test toolchain is wired for software projects.
- **Knowledge and voice:** SQLite FTS5 with exact-quote checking. The assistant has a closed intent list and cannot approve anything. Voice uses KokoroTTS `am_liam` and `faster-whisper`.
- **UI:** React 19, Vite, Tailwind, hash routing in `frontend/src/App.tsx`. Existing pages: Command Center, Projects, Project Workspace, Workspace, Electronics, Code Lab, Microfactory, Components, Testing, Agent Center, Knowledge, Talk, Safety Center, and Settings.

### 1.2 What the current workflow actually covers

The engineering documents describe idea, research, feasibility, architecture, design, implementation, iteration, testing and review, physical preparation, and closeout. The implemented workflow covers:

- Fixed circuit families: the plant waterer and the Microfactory sorter.
- Discipline calculators and formula blocks.
- Generic plans, documents, audits, and a fixed set of software packages for those machines.

It does not cover general software projects, arbitrary repositories, dependency-aware application builds, multi-environment delivery, CI provider pipelines, release channels, operations, or user feedback loops. Existing docs that say "22 agents" and list the existing lifecycle remain accurate for the engineering path. This design adds to them; it does not rewrite them.

### 1.3 Gap this design closes

| Gap | Proposed addition |
|---|---|
| One project kind | `lifecycle_type` = `engineering`, `software`, or `hybrid`; `project_type` for the 13 SDLC project types |
| One stage sequence | 10 SDLC stages with visits, gates, and append-only transitions; engineering keeps its existing phases |
| Artifacts without normalized requirements, tests, releases | First-class lifecycle records linked to immutable artifacts |
| Binary "looks done" | Six-state test results and server-derived evidence states; compilation never counts as verification |
| No release path | Immutable builds, immutable releases, channel promotions: `dev`, `alpha`, `beta`, `rc`, `stable` |
| No delivery safety model | CI-first scope, staging policy, explicit production approval, no automatic live infrastructure or data deletion |
| No operations record | Environments, deployment records, health observations, incidents, runbooks as artifacts |
| No end-to-end trace | Append-only links from feedback and issues through requirements, changes, tests, releases, and deployments |
| No software roles | 20 role definitions mapped to existing and a small set of new agent definitions |

### 1.4 Design rules

1. **No second orchestrator.** Software work uses the existing rounds, task DAG, retries, redo, gates, and recovery. Stage management wraps that engine; it does not replace it.
2. **Models propose; code decides.** The model may draft plans, code, tests, architecture, and summaries. Server code validates schema, runs tools, counts results, evaluates gates, and advances states.
3. **A model never approves.** No model, agent, automation, or voice command can approve a gate waiver, production deployment, destructive operation, secret use, or physical action.
4. **Evidence is pinned.** Verification applies to exact artifact versions, commit SHA, build, environment, and configuration. Newer inputs make old evidence stale.
5. **History is append-only.** Reopening a stage, rolling back, changing a requirement, or promoting a release adds rows. Nothing is rewritten to look as if the first attempt succeeded.
6. **No silent capability claims.** A missing tool, runtime, pipeline adapter, or deployment executor yields `blocked` with a named gap, not a simulated success.
7. **Local-first, modest hardware.** Design assumes one Windows workstation: Ryzen 7 5700U, RTX 3050 Ti with 4 GB VRAM, 16 GB RAM. Parallel heavy builds and parallel local-model calls are not assumed. See Section 12.
8. **Backward compatible.** Existing rows default to engineering. Existing API fields and tables stay valid.

---

## 2. Lifecycle model

### 2.1 Project classification

`projects` gains two columns (proposed migration 0011):

| Column | Type | Values | Rules |
|---|---|---|---|
| `lifecycle_type` | `VARCHAR(16)` | `engineering`, `software`, `hybrid` | Not null, server default `engineering`. Immutable after first non-draft task begins; changing it requires a new project. |
| `project_type` | `VARCHAR(32)` | 13 SDLC types in Table 2.1, or null | Null only for `engineering`. Required for `software` and `hybrid`. |

Existing projects are backfilled as `lifecycle_type = 'engineering'`, `project_type = null`. Engineering projects keep using `Project.status` and the existing phases. No engineering gate changes retroactively.

### 2.2 The 13 SDLC project types

| Code | Name | Typical primary artifacts | Typical verification emphasis |
|---|---|---|---|
| `web_app` | Web app | Routes, UI flows, browser assets | Browser E2E, accessibility, compatibility |
| `mobile_app` | Mobile app | App screens, platform permissions, store package | Device/emulator tests, permission and lifecycle tests |
| `desktop_app` | Desktop app | Installer/package, window flows, local storage | OS integration, packaging, upgrade tests |
| `backend` | Backend service | Service modules, jobs, APIs, schemas | Integration, contract, data integrity, load |
| `rest_api` | REST API | OpenAPI contract, handlers, auth policy | Contract tests, status codes, schema validation |
| `graphql_api` | GraphQL API | Schema, resolvers, query limits | Schema validation, query cost, authorization |
| `saas` | SaaS | Tenancy model, billing, admin, onboarding | Tenant isolation, billing, E2E, backup/restore |
| `enterprise` | Enterprise system | Integrations, roles, audit, compliance evidence | Security, access control, migration, audit |
| `developer_tools` | Developer tools | CLI/SDK/plugin, docs, examples | Install matrix, compatibility, CLI contract tests |
| `ai_apps` | AI applications | Prompts/evals, model settings, guardrails, cost model | Eval sets, safety cases, regression, cost/latency |
| `automation` | Automation | Triggers, jobs, credentials, retry policy | Dry runs, idempotency, failure recovery |
| `full_stack` | Full-stack | UI, API, data, deployment bundle | Cross-layer E2E, integration, deployment verification |
| `open_source` | Open source | License, contributing guide, docs, CI matrix, releases | Clean-environment install, public CI, compatibility matrix |

`project_type` changes task templates, required artifacts, and gate criteria. It never grants extra tool permissions. A `mobile_app` on a workstation with no mobile toolchain reaches a `blocked` gate with a named gap.

### 2.3 Lifecycle selection

```mermaid
flowchart TD
    A[Create or edit draft project] --> B{lifecycle_type}
    B -->|engineering| C[Existing engineering phases and agents]
    B -->|software| D[SDLC stages and role tasks]
    B -->|hybrid| E[SDLC stages plus engineering workstream]
    D --> F[Shared core: rounds, tasks, artifacts, approvals, audit]
    E --> F
    C --> F
    F --> G[Project workspace, Safety Center, Command Center]
```

- The user selects the type. The intent engine may recommend a type in its brief, but only a human API action sets it.
- For existing projects, type stays `engineering`. No automatic conversion.
- `hybrid` requires a software-facing `project_type` and at least one engineering discipline in `projects.disciplines`.

---

## 3. The 10 stages

Stages are reusable gate units, not a forced waterfall. A project may revisit any stage. Stages 8, 9, and 10 may stay active in parallel after first deployment. One `stage_visit` represents one entry into a stage for one workstream. Every entry gets a new visit number; earlier visits stay as history.

**Workstreams:** `software`, `engineering`, `shared`. A software project uses `software` and `shared`. An engineering project does not create visits by default. A hybrid project uses all three.

### 3.1 Stage summary

| # | Stage code | Purpose | Primary roles | Gate owner | Common return targets |
|---|---|---|---|---|---|
| 1 | `INCEPTION` | Define problem, scope, requirements, success measures | Product Manager, Business Analyst, Requirements Engineer | Human product owner | None on first pass; Feedback can reopen |
| 2 | `PLANNING` | Architecture, ADRs, plan, test and delivery strategy | Software Architect, UX Designer, QA Engineer, DevOps Engineer, Release Manager | Human technical owner | Inception |
| 3 | `DEVELOPMENT` | Implement changes and unit-level evidence | Frontend, Backend, Full-Stack, Database, API Integration Engineers | Code review + automated checks | Planning |
| 4 | `QA` | Independent system, integration, security, performance, acceptance testing | QA Engineer, Test Automation Engineer, Security Engineer, Performance Engineer | QA Engineer + human acceptance for UAT | Development, Planning |
| 5 | `BUILD_RELEASE` | Reproducible builds, versioning, release notes, channel promotion | Release Manager, CI/CD Engineer, DevOps Engineer | Release gate; human for `stable` | Development, QA |
| 6 | `CICD` | Pipeline design, secure CI, build/test automation | CI/CD Engineer, DevOps Engineer, Security Engineer | CI policy gate | Development, Planning |
| 7 | `DEPLOYMENT` | Staging and production deployment records, verification, rollback | DevOps Engineer, Release Manager, SRE | Staging policy or explicit human approval | Build & Release, QA, Development |
| 8 | `OPERATIONS` | Monitoring, health checks, runbooks, incident response | SRE, DevOps Engineer, Maintenance Engineer | Operational readiness review | Deployment, Build & Release |
| 9 | `MAINTENANCE` | Triage, patches, dependency and security updates, refactoring | Maintenance Engineer, Security Engineer, Developers, QA | Change gate; re-enters QA as needed | Development, QA, Planning |
| 10 | `FEEDBACK` | Collect and classify feedback, measure outcomes, update backlog | Product Manager, Business Analyst, Requirements Engineer | Feedback review / roadmap gate | Inception, Planning, Development |

### 3.2 Stage record fields

Each stage visit stores:

- `stage_code`, `workstream`, `visit_no`, `status`.
- `entered_at`, `exited_at`, `entered_via_transition_id`.
- Gate results in `stage_gate_results`, one row per evaluation or human decision.
- Entry criteria snapshot taken at entry. Exit criteria and gate criteria come from code templates keyed by `(project_type, stage_code, workstream)`, not from a model.
- `status` values: `planned`, `active`, `gate_pending`, `passed`, `returned`, `blocked`, `cancelled`.

A visit does not become `passed` because an agent says it is done. The server evaluates the gate. If all required criteria pass, the gate can pass. Human-only criteria need a recorded human sign-off. A gate can pass while a non-required recommendation stays open only if the gate template marks it non-blocking, and the open item stays visible.

---

## 4. Stage definitions

Each section lists responsibilities, required artifacts, gate, exit criteria, evidence, and return paths. Artifact names are proposed registry types or existing types where stated. Domain records are stored in normalized tables; agent-produced snapshots stay immutable in `artifacts`. See the shared core document for the materialization rule.

### 4.1 Stage 1: Inception and Requirements (`INCEPTION`)

**Responsibilities**

- Product Manager states the problem, users, outcomes, scope, non-goals, success measures, and release intent.
- Business Analyst maps the domain: actors, processes, business rules, constraints, assumptions, and open questions.
- Requirements Engineer converts goals into uniquely identified requirements with measurable acceptance criteria and verification methods.
- QA Engineer checks that acceptance criteria are testable.
- Security Engineer records initial regulatory, privacy, and abuse constraints when the project handles accounts, payments, personal data, or external input.
- All roles mark unknowns. Models may not invent stakeholders, budgets, deadlines, compliance obligations, or traffic numbers.

**Required artifacts**

| Artifact / record | Produced by | Minimum content |
|---|---|---|
| `ProductBrief` | Product Manager role | Problem, target users, outcomes, scope, non-goals, assumptions, open questions, success measures, recommended `project_type` |
| `RequirementsSpec` | Requirements Engineer role | Versioned requirements with IDs, kinds, priorities, fit criteria, source |
| `UserStorySet` | Business Analyst / Requirements Engineer role | Versioned stories with persona, action, benefit, priority, linked requirements |
| `AcceptanceCriteria` | Requirements Engineer role, reviewed by QA | Given/When/Then or explicit statement, verification method, linked requirement version |
| Initial `RiskRegister` | Product Manager + technical reviewer | Likelihood, impact, mitigation, owner role, status |
| Initial `TestStrategy` | QA Engineer role | Test levels, environments, data needs, manual versus automated, what cannot be tested locally |
| `ComplianceQuestions` | Security Engineer role, when applicable | Unknown jurisdiction, data categories, retention, consent, licensing questions. No legal advice claimed |

**Gate: Requirements Baseline**

| Criterion | Required evidence | Blocking |
|---|---|---|
| At least one outcome and one measurable acceptance criterion per must-have requirement | Requirement versions linked to criteria; QA review recorded | Yes |
| Every requirement has a kind, priority, and verification method | Schema validation and server check | Yes |
| Scope and non-goals stated | Approved `ProductBrief` version | Yes |
| Open questions that change scope are either answered or explicitly accepted as assumptions | Human sign-off on the baseline, with assumptions visible | Yes for scope-changing questions |
| High risks have an owner and mitigation or explicit acceptance | Risk records | Yes |
| Baseline approved by a human product owner | Human gate decision on exact requirement versions | Yes |

**Exit criteria**

- Gate passes on a pinned baseline: requirement version IDs, story versions, criterion IDs, and risk row IDs are recorded in `stage_gate_results.criteria`.
- The baseline is visible in the UI and traceable. Later changes create new requirement versions; they do not edit history.

**Evidence and verification states**

- Requirements start as `proposed`. They become `approved` only through the human gate. No test result applies yet.
- A model may draft acceptance criteria. QA review and human baseline approval are recorded separately from the model output.
- An assumption is labelled as an assumption; it is never shown as a confirmed fact.

**Return paths**

- From later stages: a rejected gate, new feedback, a discovered architectural constraint, or a failed acceptance test can open a new `INCEPTION` visit. The transition names the source visit and reason.
- Existing approved baseline stays readable. A new baseline is created after revised requirements pass the same gate.

---

### 4.2 Stage 2: Planning and Architecture (`PLANNING`)

**Responsibilities**

- Software Architect defines components, boundaries, data flow, deployment topology, technology choices, failure modes, and ADRs.
- Database Engineer, acting through the developer role, defines logical data model, constraints, migration strategy, and backup/restore needs. Final schema approval belongs to the architecture gate.
- API Integration Engineer defines external contracts, authentication flows, timeout and retry behavior, and contract-test needs.
- UI/UX Designer defines user flows, screen states, empty/loading/error states, accessibility requirements, and design tokens or assets.
- QA Engineer defines the test plan, environments, test data, entry and exit criteria, and coverage mapping to requirements.
- DevOps Engineer and CI/CD Engineer define build strategy, environment inventory, configuration, secrets handling, and CI-first scope.
- Release Manager defines versioning, release channels, promotion criteria, rollback concept, and release notes inputs.
- Security Engineer records a lightweight threat model: assets, trust boundaries, entry points, abuse cases, and required security checks.
- Performance Engineer defines realistic load assumptions and budgets when performance is a requirement.

**Required artifacts**

| Artifact / record | Producer | Minimum content |
|---|---|---|
| `SoftwareArchitecture` | Software Architect role | Components, responsibilities, interfaces, data stores, external dependencies, deployment view, failure handling, explicit non-goals |
| `ArchitectureDecisionRecord` set | Software Architect role | Context, options considered, decision, consequences, status; accepted only by human gate or delegated reviewer |
| `DataModel` and migration plan | Database Engineer role | Entities, keys, constraints, indexes, retention, migration and rollback approach; destructive migrations flagged |
| `InterfaceContract` set | API Integration Engineer / Systems Engineer | Versioned API, event, or hardware-software interfaces with schemas and error behavior |
| `UXSpec` | UI/UX Designer role | Flows, states, accessibility notes, content rules, platform constraints |
| `DeliveryPlan` | Product Manager + Software Architect + Release Manager | Milestones without invented dates, work breakdown, dependencies, risks, assumptions |
| `TestPlan` | QA Engineer role | Scope, levels, environments, data, entry/exit criteria, requirement coverage, manual tests |
| `ThreatModel` / security plan | Security Engineer role | Assets, trust boundaries, threats, mitigations, verification steps |
| `CIPipelineSpec` and environment draft | CI/CD Engineer + DevOps Engineer | CI checks, secret strategy, branch rules, initial environments; deployment stages marked disabled until policy exists |
| `OperationsConcept` | SRE role | Health signals, logging needs, alert ownership, backup and runbook needs |

**Gate: Architecture and Plan Readiness**

| Criterion | Required evidence | Blocking |
|---|---|---|
| Every in-scope requirement is allocated to a component or interface | Trace links from requirement versions to architecture artifact versions | Yes |
| Interfaces are versioned and have error behavior | `InterfaceContract` versions | Yes |
| High-impact ADRs accepted | ADR status accepted with named human or delegated reviewer | Yes |
| Test plan covers every must-have requirement and every required non-functional category | Requirement-to-test-plan links; coverage query | Yes |
| CI-first plan exists and production deployment is disabled or gated | `CIPipelineSpec` review; environment policy state | Yes |
| Data migrations are classified as additive, modifying, or destructive | Migration plan with risk classification; destructive requires separate approval later | Yes |
| Risks are updated with architecture-specific risks | Risk register rows linked to design | Yes for high risks without mitigation or acceptance |
| Human technical owner approves the plan and architecture baseline | Human gate decision pinning artifact versions | Yes |

**Exit criteria**

- Architecture, test plan, and delivery plan versions are pinned in the gate result.
- Unsupported platform or toolchain needs are listed as gaps. A plan that depends on a missing runtime cannot pass this gate unless scope is reduced by a human.

**Evidence and verification states**

- Architecture starts `proposed`; design checks such as schema validation, link checks, and static model checks produce `static_checked`. This does not mean built or tested.
- ADRs are `proposed` until accepted. Acceptance is a recorded human or delegated decision, not model text.

**Return paths**

- Return to `INCEPTION` when requirements conflict with feasibility, budget, or platform constraints.
- From QA/Development, return to `PLANNING` when failures expose design defects. A new architecture or ADR version is created; dependent tasks are marked stale and re-queued through the normal redo path.

---

### 4.3 Stage 3: Development (`DEVELOPMENT`)

**Responsibilities**

- Frontend, Backend, Full-Stack, Database, and API Integration Engineer roles produce scoped change proposals and tests.
- Developers work only in a sandboxed worktree or isolated workspace. They do not merge, push to protected branches, deploy, change CI protection, or read production secrets.
- Database changes are expressed as migrations with forward and rollback plans. Destructive statements are refused in proposals unless separately approved; the proposal can include a migration plan for human execution.
- Developers update tests and documentation in the same change.
- A different agent instance or human reviews code. Authors do not approve their own change.

**Required artifacts**

| Artifact / record | Producer | Minimum content |
|---|---|---|
| `CodeChangeSet` | Developer role | Base commit, changed files or patch digest, rationale, requirement/change links, migration notes, risk notes, test additions |
| `ChangeRequestBranch` / change proposal | Developer role | Branch/worktree reference, commit list, open questions; no direct merge permission |
| `UnitTestSet` / updated tests | Developer role | Tests traceable to requirements or defect IDs |
| `MigrationScript` and rollback notes | Database Engineer role | Forward, backward, data-safety classification, test evidence in staging/local |
| `CodeReviewReport` | Different developer role, reviewer | Findings by severity, files/lines, resolution status; no self-review |
| `StaticAnalysisResult` | CI runner via tools | Exit status, tool version, ruleset, findings, log digest |
| `ImplementationNotes` | Developer role | Deviations from design, new dependencies, unresolved issues |

**Gate: Change Ready for QA**

This gate is evaluated per change set or per integration batch, not once for the whole project.

| Criterion | Required evidence | Blocking |
|---|---|---|
| Change links to an approved requirement version or approved change request | Trace link from change set to requirement/change | Yes |
| Build succeeds from pinned source | Build record with commit SHA and toolchain | Yes |
| Required static checks pass | Static analysis result on exact commit | Yes |
| Unit tests pass on exact commit | Test run with case results; at least one passed test per new/changed behavior or documented reason | Yes |
| At least one independent code review is recorded | Review by agent or human whose ID differs from author | Yes |
| No unresolved critical or high review findings | Findings statuses | Yes |
| New dependencies are recorded with version, license, and source | Dependency inventory in change set; unresolved license questions flagged | Yes for unknown or prohibited license |
| Destructive data changes have a separate approval and migration plan | Operation approval row for any destructive migration execution; the code change itself may only contain the plan | Yes for execution, not for drafting the plan |
| Changed behavior has documentation updates where user-facing | Docs diff or explicit not-applicable note | No, unless release gate requires it |

**Exit criteria**

- The exact commit has a build record, static result, unit test run, and independent review.
- The change is merged only by a human or by a later policy-enabled pipeline. In the first release, a human merges or applies the patch after inspecting the evidence.
- Merging does not pass QA. It moves the commit into the QA queue.

**Evidence and verification states**

- Code change proposal: `proposed`.
- Static analysis: `static_checked`.
- Successful build: `compiled`.
- Unit tests passed: `unit_tested`.
- None of these states means integration, security, performance, or acceptance verified. The UI shows each state separately from test results.

**Return paths**

- Failed build, static check, unit test, or review returns to the same `DEVELOPMENT` visit as a new attempt or to `PLANNING` for design defects.
- A design change creates a new branch or change set. The rejected or failed attempt stays on record.
- QA failures can return to `DEVELOPMENT` with failing case IDs linked.

---

### 4.4 Stage 4: QA and Testing (`QA`)

**Responsibilities**

- QA Engineer owns the test plan execution, defect triage, risk-based prioritization, and exit report.
- Test Automation Engineer builds and runs automated suites in a clean environment. Automation code is reviewed like product code.
- Security Engineer runs or reviews static application security testing, dependency checks, secret scanning, authorization tests, and threat-model verification. Security checks do not replace a penetration test by a qualified human.
- Performance Engineer runs load, stress, or profiling tests only in an isolated environment with explicit limits and no production side effects.
- Independent Code Auditor reviews critical code and evidence independently of implementers, including safety-critical paths.
- Users or product owner perform UAT where required. Manual test results are labelled as reported by a human, like existing `bench_results`.

**Required artifacts**

| Artifact / record | Producer | Minimum content |
|---|---|---|
| `TestPlan` (approved version) | QA Engineer role | Scope, levels, environments, data, entry/exit criteria, coverage, exclusions |
| `TestRun` and per-case results in `test_runs` / `test_results` | Runner or human recorder | Exact commit, build, environment, case, expected, actual, status, log reference |
| `TestAutomationSuite` | Test Automation Engineer role | Test code, fixtures, runner config; run only in sandbox/CI |
| `DefectReport` / `issues` | QA Engineer role | Reproduction, severity, environment, linked failing test, affected requirement version |
| `SecurityAssessment` | Security Engineer role, with human review for high-risk findings | Scope, tools/rulesets, findings, severity, false-positive notes, residual risk |
| `PerformanceReport` | Performance Engineer role | Load profile, environment, metrics, thresholds, pass/fail/inconclusive, limitations |
| `AccessibilityReport` | QA or Frontend role | Automated and manual checks, assistive-technology notes, untested items |
| `QAExitReport` | QA Engineer role | Evidence summary by requirement, open defects, coverage gaps, exclusions, recommendation. Recommendation is not approval. |
| `UATSignOff` | Human user/product owner | Scope tested, result, date, notes |

**Gate: QA Exit**

| Criterion | Required evidence | Blocking |
|---|---|---|
| Every must-have requirement has linked passing test evidence at the required level | Trace query from requirement version to passed test results on the target commit/build | Yes |
| Required automated suites were executed and no required test is `failed`, `blocked`, `inconclusive`, or `not_executed` | Latest results for exact commit; stale results excluded | Yes |
| Zero open blocker or critical defects attributable to this release scope | Issue rows linked to release/build | Yes |
| High defects have human-accepted risk or are fixed and retested | Issue records and approval | Yes |
| Security checks required by project type are complete | Security assessment and tool evidence; required scans on exact commit/build | Yes |
| Performance thresholds pass where performance is a requirement | Performance report with environment and thresholds | Yes |
| UAT sign-off exists when required | Human sign-off record | Yes when the test plan marks UAT required |
| Known limitations and skipped manual tests are listed in the QA exit report | QAExitReport linked to test plan | Yes for disclosure; skips must be accepted by release authority if they affect must-have scope |

**Exit criteria**

- The gate pins the commit SHA, build ID, test run IDs, and evidence rows it used.
- Passing QA does not pass Build & Release or Deployment. Those are separate gates.
- Any subsequent code change makes this gate stale for the new commit. A release must use the exact verified commit or re-run required QA.

**Evidence and verification states**

- Tests use the six statuses in Section 5.1.
- Integration, E2E, security, and performance states advance only from actual tool or human evidence. See Section 5.2.
- A skipped or blocked mandatory test is not a pass. A QA exit with only non-blocking gaps is allowed only if the gate template says those cases are non-blocking and a human explicitly accepts them.

**Return paths**

- Test failure returns to `DEVELOPMENT` with failing case links. A design-caused failure returns to `PLANNING`. A requirement defect returns to `INCEPTION`.
- After a fix, a new test run is recorded. Old failed results remain.
- If the security review discovers a threat-model gap, the project returns to `PLANNING` before development continues.

---

### 4.5 Stage 5: Build and Release Management (`BUILD_RELEASE`)

**Responsibilities**

- CI/CD Engineer or runner produces reproducible builds from pinned commits in a clean environment.
- Release Manager assembles version, release notes, known issues, upgrade notes, checksums, and rollback notes.
- Release Manager requests channel promotion. The server evaluates channel policy; a human approves when policy requires.
- Build artifacts are content-addressed. A release references one build. Rebuilding creates a new build and release record, not a silent replacement.
- No agent signs or publishes to a public registry in the first scope. Publishing is a later external-write adapter with explicit approval.

**Required artifacts**

| Artifact / record | Producer | Minimum content |
|---|---|---|
| `BuildRecord` | Build runner | Build number, commit SHA, toolchain versions, command digest, start/end, status, artifact names and SHA-256, log reference |
| `ReleaseCandidate` / `ReleaseRecord` | Release Manager role + server | SemVer version, build ID, initial channel `dev`, status, created by |
| `ReleaseNotes` | Release Manager role | User-visible changes, fixes, known issues, breaking changes, upgrade notes, linked change requests and issues |
| `ReleaseChecklist` | Release Manager role + server gate | Required test/security/build evidence, compatibility notes, rollback notes, support notes |
| `ReleasePromotion` | Server, with human decision where required | From/to channel, exact release ID, gate result snapshot, approver, timestamp |
| `SBOM` / dependency inventory | Build tool or Release Manager role | Components, versions, licenses, source; unknown entries marked unknown |
| `BackupPlan` where data exists | DevOps Engineer role | Backup target, retention, restore test evidence, owner; no secrets |

**Channel model**

| Channel | Audience | Minimum evidence to promote | Human approval |
|---|---|---|---|
| `dev` | Builders, local environment | Successful build from recorded commit; unit/smoke evidence where present | No; still not deployable to production |
| `alpha` | Internal testers, isolated test environment | Build + QA plan draft; required static/unit tests pass; known limitations listed | Policy-defined; default human acknowledgement for external testers |
| `beta` | Limited external users, staging or pilot with policy | QA exit for scoped features; no open blocker/critical in scope; rollback notes; monitoring owner | Yes unless an explicit beta policy allows automated promotion inside staging only |
| `rc` | Release candidate for production consideration | Full required QA, security and performance evidence; release notes; rollback and migration plan; independent audit for safety-critical scope | Release Manager role sign-off plus human technical owner |
| `stable` | Production-intended release | RC observation or waivers; every blocking criterion passed or explicitly human-accepted where waiver is allowed; production deployment remains separately approved | Human release authority; exact release ID and build SHA |

Rules:

- Channels are ordered `dev < alpha < beta < rc < stable`. Promotion skips are refused unless a documented policy explicitly allows the skip and a human approves it.
- A promotion cannot downgrade silently. Demotion or revocation is a new event with reason, not a deleted row. A revoked release cannot be redeployed without a new approval.
- `stable` means the release artifact is approved for production consideration. It is not proof of deployment. `deployments` records what actually reached an environment.
- Promotion never changes the build. If code changes, a new commit, build, and release version are required.
- Release notes generated by a model are drafts. Factual entries such as commit list, test summary, and issue IDs come from server data. A human approves notes before `rc` and `stable`.

**Gate: Release Readiness**

| Criterion | Required evidence | Blocking |
|---|---|---|
| Build succeeded from the pinned commit and matches recorded artifact hashes | Build record and checksums | Yes |
| QA exit exists for the exact build/commit and covers the release scope | QA gate result and test evidence | Yes |
| Required security and performance checks pass for the scope | Security/performance reports linked to build | Yes |
| No open blocker/critical issues in release scope | Issue query linked to release | Yes |
| Release notes, upgrade notes, known issues, and rollback notes exist | Approved release documentation artifact | Yes for `beta` and above |
| Migration plan is classified, backed up, and separately approved if destructive | Migration plan and operation approval where required | Yes |
| Support and monitoring ownership is named for `beta` and above | Operations plan/runbook with owner role | Yes |
| Required independent audit is complete for safety-critical or high-risk scope | Existing `AuditReport` or code audit report, no unresolved problems | Yes |
| Human release authority approves the exact release ID and channel | Recorded promotion decision | Yes for `stable`; policy-dependent for `beta`/`rc` |

**Exit criteria**

- A `release_promotions` row exists for the channel with a gate snapshot and approver where required.
- `stable` release still needs deployment approval per production environment.

**Return paths**

- Build failure returns to `DEVELOPMENT` or `CICD`.
- QA evidence missing or stale returns to `QA`.
- Release notes or scope mismatch returns to `QA` or `DEVELOPMENT`.
- Revocation after promotion creates a new transition to `BUILD_RELEASE`, marks the release revoked, and opens an incident if it was deployed.

---

### 4.6 Stage 6: CI/CD Integration (`CICD`)

**Responsibilities**

- CI/CD Engineer defines pipeline configuration, triggers, required checks, caching rules, artifact retention, and branch protection recommendations.
- DevOps Engineer prepares isolated build/test environments and configuration templates without secrets in files.
- Security Engineer reviews pipeline trust boundaries: untrusted pull requests, forks, workflow injection, secret exposure, over-broad tokens, unpinned third-party actions/plugins, and script injection through issue or commit text.
- The first implementation evaluates and runs CI locally or in a sandbox. Remote CI execution and automated deployment come later, as described in Section 7.

**Required artifacts**

| Artifact / record | Producer | Minimum content |
|---|---|---|
| `CIPipelineSpec` | CI/CD Engineer role | Provider, workflow path, triggers, jobs, required checks, runner requirements, secret references (names only), trust assumptions |
| `PipelineAssessment` | Security Engineer / CI/CD Engineer role | Provider-specific findings, risky constructs, untrusted trigger behavior, token permissions, pinned versions, verdict |
| `CIRun` | Local runner or imported CI metadata | Provider, config hash, commit, event, trust level, execution mode, status, per-job summary, log reference |
| `BranchProtectionPlan` | DevOps Engineer role | Required checks, review count, force-push/deletion policy, admin bypass policy; human applies it in the provider |
| `EnvironmentBootstrapPlan` | DevOps Engineer role | Isolated staging resources, data policy, DNS/network limits, secrets, teardown; no production credentials |

**Gate: CI Policy Ready**

| Criterion | Required evidence | Blocking |
|---|---|---|
| Pipeline runs a clean build from a fresh checkout | Local sandbox or CI run log with config hash and commit | Yes |
| Untrusted pull request or fork code cannot read repository secrets | Pipeline assessment and config inspection | Yes |
| Workflow/plugin/action versions are pinned to immutable revisions where the provider supports it | Config inspection | Yes |
| CI jobs use least-privilege tokens and no long-lived credentials in repository files | Secret scan and config review | Yes |
| Required checks are defined for merge | Branch protection plan | Yes |
| Deployment stages are disabled, manual, or policy-gated at first | `CIPipelineSpec` inspection | Yes |
| Pipeline assessment has no unresolved critical findings | Security review | Yes |
| Remote execution, if any, has explicit policy and credentials scope | Environment/credential policy and human approval | Yes for any remote write |

**Exit criteria**

- CI produces trustworthy evidence for a commit and writes `ci_runs` / `builds` / `test_results`.
- CI does not approve its own deployment and does not hold production credentials in the first scope.

**Return paths**

- Pipeline cannot build the project on available hardware: return to `DEVELOPMENT`/`PLANNING` with a gap; do not mark CI passed.
- Untrusted workflow findings return to `CICD` until fixed. Production credentials in CI return to `DEVELOPMENT` and trigger secret rotation by a human.

---

### 4.7 Stage 7: Deployment Management (`DEPLOYMENT`)

**Responsibilities**

- DevOps Engineer and Release Manager plan target environment, release version, configuration, migration order, verification, and rollback.
- SRE defines post-deploy health checks and rollback triggers.
- Staging deployment may proceed automatically only under an explicit, human-created, non-default environment policy. Without a policy, staging also needs human approval.
- Production deployment always needs explicit human approval bound to the exact release, build, environment, and migration plan. Every production deployment, including retries and rollbacks, gets a new approval.
- In the first scope, Dagsmith records deployments and evaluates gates. A deployment executor adapter is deferred. Manual deployment evidence is recorded as reported by a human, not observed by Dagsmith.

**Required artifacts**

| Artifact / record | Producer | Minimum content |
|---|---|---|
| `EnvironmentInventory` record | DevOps Engineer role + human confirmation | Environment key, kind (`local`, `ci`, `staging`, `production`), owner, URL/host reference, data classification, allowed channels |
| `EnvironmentPolicy` record | Human administrator | Automatic staging allowed or denied; allowed channels; CI pass required; data restrictions; daily cap; credential scope; expiry |
| `DeploymentPlan` | DevOps Engineer / Release Manager role | Target env, release/build, steps, migrations, backup, verification checks, rollback plan, communication, stop conditions |
| `OperationApproval` | Human via API | Operation kind, target hash, environment, release, expiry, one-time state; production or destructive classes |
| `DeploymentRecord` | Server + executor or human recorder | Environment, release/build, previous deployment, status, timestamps, approval ID or policy ID, version before/after, log reference |
| `DeploymentVerification` | SRE/runner | Health checks, smoke tests, observed version, result status, timestamp |
| `RollbackRecord` | Server | Trigger, target deployment/release, approval ID if production, result, data impact notes |

**Gate: Production Deployment Approval**

| Criterion | Required evidence | Blocking |
|---|---|---|
| Release is at `rc` or `stable` according to local policy; channel is allowed for this environment | Release channel and promotion history | Yes |
| Target is unambiguously identified as production by server-side environment kind, not user text | `environments.kind = 'production'` | Yes |
| Environment policy allows the release channel and no policy exception is needed | Policy row or absence blocks automation | Yes |
| QA, security, build evidence match the exact release/build | Gate snapshot and trace links | Yes |
| Deployment plan includes verification and rollback | Approved plan artifact | Yes |
| Migration is planned; backup and restore path exist when data changes | Migration plan, backup evidence if applicable | Yes |
| Separate human approval exists for destructive migrations or data deletion | `operation_approvals` row with `operation_kind = 'destructive_operation'` or `data_mutation` | Yes |
| Explicit production approval exists for this exact deployment | One-time `operation_approvals` row bound to release, build hash, environment ID, plan hash, expiry | Yes |
| Human confirms target and project name through typed confirmation | Approval decision details | Yes |

**Exit criteria**

- Staging: deployment reaches `deployed`, verification result recorded, rollback path tested or explicitly unverified.
- Production: deployment reaches `deployed` only with recorded observation or clearly labelled human-reported confirmation. Post-deploy checks record pass, fail, blocked, or inconclusive. Failed checks trigger incident/rollback flow; they are not hidden by a successful deploy command.
- A deployed version is traceable to release, build, commit, change requests, tests, requirements, and issues.

**Return paths**

- Deployment failure returns to `BUILD_RELEASE` or `DEVELOPMENT` depending on cause; rollback creates a new deployment to the previous release with its own approval if production.
- Health check failure opens an incident and returns to `OPERATIONS`; fix work returns to `DEVELOPMENT`/`MAINTENANCE`.
- A requirement mismatch found in production returns to `INCEPTION` or `FEEDBACK`.

---

### 4.8 Stage 8: Operations and Monitoring (`OPERATIONS`)

**Responsibilities**

- SRE defines service level indicators and objectives where meaningful, health checks, alert thresholds, on-call ownership (role, not invented person), dashboards, and log retention.
- DevOps Engineer provides environment and deployment references. No secret values are stored in artifacts, descriptions, or telemetry.
- Maintenance Engineer and Debugging Engineer use runbooks and observations to diagnose.
- Incident response records timeline, impact, mitigation, and follow-up issues. The agent may draft; humans own decisions in a live incident.

**Required artifacts**

| Artifact / record | Producer | Minimum content |
|---|---|---|
| `OperationsPlan` | SRE role | Service ownership role, critical user journeys, health signals, SLOs or explicit "not defined", alert routes, maintenance windows, data retention |
| `Runbook` | SRE role | Symptom, checks, safe mitigation, stop conditions, escalation role, rollback link, known dangerous actions |
| `MonitoringSpec` | SRE/DevOps role | Checks, thresholds, log/metric/trace references, data sensitivity, what is not monitored |
| `OperationalCheck` rows | Runner or human | Environment, deployment, check key, status, observed time, source, summary, metrics, log reference |
| `IncidentRecord` | SRE + human owner | Severity, impact, timeline, detection, mitigation, root cause, linked issue and postmortem artifact |
| `Postmortem` | SRE role, human reviewed | What happened, contributing factors, what went well/poorly, corrective actions with owners and due dates only if supplied by humans |

**Gate: Operational Readiness**

| Criterion | Required evidence | Blocking |
|---|---|---|
| Monitoring checks exist for the deployed critical paths, or gaps are explicitly listed | Monitoring spec and observation rows | Yes for `beta` and above; explicit gap acceptance required |
| Runbook exists with rollback and stop conditions for high-risk operations | Runbook artifact linked to release/deployment | Yes before production |
| Alert ownership is a named role, not an unowned channel | Operations plan | Yes |
| No secrets in logs, metrics, artifacts, or descriptions | Secret scan; data sensitivity review | Yes |
| Backup/restore check is recorded where data exists | Restore test evidence or explicit untested status | Yes for data-bearing production services |
| Incident process exists | Incident template/runbook | Yes |

**Exit criteria**

- A deployment has at least one recorded verification observation; absence is `not_executed`, not success.
- Operations remains active. It closes only when the service is retired or moved to another owner by a recorded human decision.

**Return paths**

- SLO breach or incident opens a new `MAINTENANCE` or `DEVELOPMENT` visit and, for design causes, `PLANNING`.
- Missing observability returns to `OPERATIONS` or `DEPLOYMENT`, not to a silent pass.

---

### 4.9 Stage 9: Maintenance and Continuous Improvement (`MAINTENANCE`)

**Responsibilities**

- Maintenance Engineer triages defects, dependency updates, security patches, refactoring, documentation drift, and technical debt.
- Security Engineer assesses vulnerability reports and patch urgency. No silent auto-upgrade of dependencies.
- Developers implement changes; QA retests according to risk.
- Maintenance work uses the same change, test, build, and release gates. Small non-risky changes may use an abbreviated gate template approved by a human. Emergency fixes may use an expedited but audited path; production approval is still required.

**Required artifacts**

| Artifact / record | Producer | Minimum content |
|---|---|---|
| `MaintenancePlan` | Maintenance Engineer role | Scope, cadence only if human supplied, dependency/update policy, ownership, known debt, risk ranking |
| `IssueRecord` | Triage role or human | Kind, severity, status, affected version, reproduction, linked requirement/change |
| `ChangeRequest` | Product/Business/Requirements role or human | Rationale, scope, risk, target release, linked issue/feedback |
| `PatchRelease` / updated `ReleaseRecord` | Release Manager | New version referencing new build; never overwrites stable history |
| `VulnerabilityAssessment` | Security Engineer role | CVE/dependency reference, applicability, exploitability note, fix/mitigation, verification |
| `AuditRefresh` | Independent Code Auditor | Re-audit scope, evidence versions, findings, limits |

**Gate: Maintenance Change Accepted**

- Same risk-proportional gates as new work. At minimum: linked issue/change request, approved change, build, unit tests, independent review for non-trivial code, regression result, release notes.
- Security patches never skip verification because of urgency. An expedited path may run a reduced required suite only with a recorded human risk acceptance and follow-up.
- Dependency updates require license and compatibility check, lockfile update, and test evidence on supported runtimes.

**Exit criteria**

- Issue closes only when linked change is in a build and required verification passed, or is closed as duplicate, won't fix, or not reproducible with reason. `fixed` without verification is not `closed`.
- Maintenance remains available for every released project.

**Return paths**

- Fix work enters `DEVELOPMENT`; failing regression returns there. Scope changes re-enter `INCEPTION` or `PLANNING`.
- If an issue turns out to be a production incident, open `OPERATIONS` and prioritize through incident process.

---

### 4.10 Stage 10: Feedback and Iteration (`FEEDBACK`)

**Responsibilities**

- Product Manager and Business Analyst collect feedback from users, support, monitoring, incidents, reviews, and surveys. The first scope supports manual entry and CSV import; connectors are deferred.
- Triage classifies feedback, removes unnecessary personal data, merges duplicates, and links it to existing requirements or issues.
- Feedback that changes scope becomes a requirement version via `INCEPTION`, or a change request via `MAINTENANCE`/`PLANNING`.
- Product Manager updates roadmap and milestones. No dates are invented. A model may summarize feedback; counts and classifications come from stored rows.

**Required artifacts**

| Artifact / record | Producer | Minimum content |
|---|---|---|
| `FeedbackRecord` | Human entry or approved importer | Source category, summary, related release/deployment, classification, priority, status, no secrets |
| `FeedbackAnalysis` | Product Manager/Business Analyst role | Clusters with counts, themes, contradictions, evidence links, uncertainty |
| `RoadmapUpdate` | Product Manager role | Proposed changes to milestones/scope, linked feedback and requirements |
| `ChangeRequest` | Requirements/Business role | Scope change proposal with rationale, risk, target release |
| Updated requirement versions | Requirements Engineer role | New versions linked to feedback/change request |
| `FeedbackReviewDecision` | Human product owner | Accepted/deferred/rejected items with reason |

**Gate: Feedback Review**

| Criterion | Required evidence | Blocking |
|---|---|---|
| Every feedback row in review is triaged: linked, deferred, rejected, or marked duplicate | Feedback statuses and trace links | Yes |
| High-severity incident or safety feedback has linked issue and owner | Trace link feedback -> issue | Yes |
| Proposed requirement changes go through the requirements baseline gate | New requirement versions and stage visit | Yes |
| No personal or secret data is copied into agent prompts, artifacts, or summaries without need | Data review; redaction rule | Yes |
| Human product owner accepts the next iteration scope | Recorded decision | Yes |

**Exit criteria**

- Feedback is linked into the trace graph. Accepted scope changes create new requirement versions or change requests. Previous requirements stay readable.
- The next iteration enters `INCEPTION`, `PLANNING`, or `DEVELOPMENT` as appropriate. No stage is skipped by a model's recommendation.

**Return paths**

- Feedback can reopen `INCEPTION` (problem/scope), `PLANNING` (solution/design), or `MAINTENANCE` (fix/update). Stage transition records the link.

---

## 5. Gates, test states, and evidence

### 5.1 Test result states

Every test case in a run has exactly one of six statuses:

| Status | Meaning | Counts as passed? | Typical source |
|---|---|---|---|
| `not_executed` | Case is in the plan/run but the runner never started it | No | Materialized row at run creation; aborted run |
| `passed` | Runner or named human observer recorded a successful required check against the exact target | Yes, for that check only | Test runner exit and case report; manual sign-off with attribution |
| `failed` | Check ran and the expected result did not hold | No | Runner assertion failure, non-zero test result |
| `skipped` | Deliberately not run under a stated condition or selection rule | No | Runner skip marker with reason; policy skip |
| `blocked` | Could not run because a prerequisite, environment, dependency, or approval was missing | No | Runner/setup error classified by code; human recorder |
| `inconclusive` | Ran, but evidence does not decide pass or fail (flaky, environment anomaly, ambiguous oracle, insufficient samples) | No | Runner/human with reason; cannot be silently converted to skipped |

Rules:

1. The six statuses are stored in `test_results.status` with a database check constraint. No seventh "error" status. Runner crashes map to `blocked` with reason; aborted runs leave unstarted cases `not_executed`.
2. A run summary shows counts by status. A total like "12 tests, 8 passed" is never shown as a pass if any required case is failing, blocked, inconclusive, or not executed.
3. **Compilation is not a test.** A successful build (`compiled`) leaves every test case `not_executed` until a test runner records results. Build success never satisfies a QA criterion by itself.
4. **Skipped is not passed.** A conditional skip can be non-blocking only if the gate template defines that case as optional and a human accepts the gap. Mandatory tests cannot be skipped into a pass.
5. **Blocked is not skipped.** Missing tools, runtime, Docker, credentials, or environment are blockers with named gaps. They do not get converted to "not applicable" automatically.
6. **Inconclusive is not passed.** Flaky or failed evidence needs rerun or explicit human risk acceptance. Rerun results append a new run; old results remain.
7. **Manual results are attributed.** Like `bench_results`, a human-reported pass stores who recorded it and is shown as "reported by the user". It does not become machine-observed evidence.
8. **Only the runner or human API writes results.** Models may draft test code or expected results. They cannot write test result rows, flip statuses, or mark tests passed.
9. **Pinned target.** A result is valid for a commit/build/environment combination. If any changes, the result is stale for the new target and must be rerun for required checks.

### 5.2 Artifact verification states

Existing artifact states stay unchanged: `proposed`, `sources_checked`, `partly_confirmed`, `static_checked`, `compiled`, `logic_tested`, `logic_simulated`, `simulated`, `calculated`, `traced_on_paper`, `assembled`, `diagnosed`, `audited_on_paper`, `problems_found`.

New software evidence adds states without redefining old ones:

| New state | Meaning | Minimum producer evidence |
|---|---|---|
| `unit_tested` | Required unit tests passed on exact artifact/commit | Test run with passed results for mapped tests |
| `integration_tested` | Integration tests passed against the stated environment | Test run, environment, dependencies pinned |
| `e2e_tested` | End-to-end user path passed in stated environment | E2E runner evidence |
| `security_checked` | Required security checks completed; may still have findings | Security tool/human report with scope and ruleset |
| `performance_tested` | Stated performance thresholds met or missed with recorded result | Performance run evidence with load profile |
| `staged_deployed` | Verified present in a staging environment | Deployment record + verification observation |
| `production_deployed` | Verified present in production | Deployment + post-deploy observation; human-reported if not observed |
| `observed` | Runtime observations recorded for the operating artifact | Operational check rows over a stated window |
| `revoked` | A previously valid release/artifact was withdrawn; does not erase earlier states | Human/policy action with reason |

State rules:

- States are monotonic per artifact version for positive evidence, except `revoked`, which is a separate status on the release. A later failing run does not erase an earlier pass on the same commit; it adds a failed result and the current verification view shows the latest required evidence by target. Gates read the latest complete evidence set, not a single historical state.
- A state is advanced only by server code after checking the evidence row. A model answer cannot set `unit_tested`, `security_checked`, `staged_deployed`, or any state. A text claim such as "all tests pass" changes nothing.
- States describe different things. `compiled` + `unit_tested` does not imply `integration_tested` or `e2e_tested`. `security_checked` can coexist with open findings. `staged_deployed` says nothing about production.
- `audited_on_paper` still means exactly what the existing docs say. It does not mean code review passed or runtime verified.
- Existing `TestReport.state = logic_tested` for firmware remains valid. Software test reports use the new states only after the named evidence exists.

### 5.3 Server-side gate evaluation

```mermaid
flowchart LR
    A[Visitor requests gate evaluation] --> B[Load gate template by project type, stage, workstream]
    B --> C[Pin current records and artifact versions]
    C --> D{Each required criterion}
    D -->|evidence missing or stale| E[not_met]
    D -->|tool/human evidence passes| F[met]
    D -->|required evidence fails| G[failed]
    D -->|cannot determine, e.g. blocked/inconclusive| H[blocked/inconclusive]
    E --> I[Gate outcome: failed, blocked, or inconclusive]
    F --> J{All required met and human sign-offs present?}
    G --> I
    H --> I
    J -->|yes| K[passed, write stage_gate_results]
    J -->|no, human-only criterion pending| L[gate_pending]
    J -->|non-blocking gaps only, human accepts| K
```

Algorithm:

1. A code-defined gate template lists criteria, evidence requirements, and which criteria are blocking or require human sign-off. Templates are versioned in code and named in the gate result (`evaluator_version`).
2. The evaluator pins exact inputs: artifact IDs/versions, requirement versions, commit SHA, build ID, test run IDs, approval IDs, environment policy version.
3. For each criterion, it runs a deterministic query or check. Missing evidence is `not_met`, not assumed. Stale evidence (built from an older commit or requirement version) does not count.
4. Test criteria interpret the six-state results. Any required case with `failed`, `blocked`, `inconclusive`, or `not_executed` fails/blocks the gate. `skipped` fails unless the template marks the case optional and an allowed human acceptance exists.
5. Model-written text is never evidence. A QA summary can be displayed as an assessment, but the gate reads stored test results, build records, reports with tool provenance, and human decisions.
6. The evaluator appends a `stage_gate_results` row. It never edits prior rows. Only the latest row per visit and gate code is current.
7. A human can sign off human-only criteria or a permitted waiver. A waiver records what was waived, why, who, and the residual risk. Production deployment approval and destructive data approval cannot be waived. Mandatory safety-critical verification cannot be waived.
8. An approval or sign-off applies to the pinned versions. If a requirement, commit, build, environment policy, or release changes, the gate is stale and must be reevaluated.

---

## 6. Returns, rollbacks, and history

### 6.1 Stage visits and transitions

- Entering a stage creates a `stage_visits` row with the next `visit_no` for that `(project, stage_code, workstream)`.
- Advancing, returning, rolling back, or reopening creates an append-only `stage_transitions` row and, where needed, a new visit in the target stage.
- `kind` values:
  - `forward`: normal progression after a passing gate.
  - `return`: an earlier stage is reopened because evidence failed, design changed, or feedback arrived.
  - `rollback`: an operational action returns a deployment or release to an earlier verified version. It is also recorded as a deployment record; stage transition records the project-level effect.
  - `reopen`: re-enter a stage that had been passed, without claiming the prior pass failed (for example, new feedback).
- A transition stores `from_visit_id`, `to_visit_id`, `trigger_type` (`gate`, `qa_failure`, `incident`, `feedback`, `security`, `human`, `ops`), `trigger_ref_type`, `trigger_ref_id`, `reason`, and creator. A model may draft a reason; a human or server policy action creates a return that overrides a gate.
- A `returned` visit stays readable with its failed gate results, tests, and artifacts. The new visit has its own gate history. Nothing is deleted.

### 6.2 Staleness and invalidation

- `stage_gate_results` stores `criteria` with artifact/commit/test/approval references. A query computes whether a gate still matches current inputs. The stored row is not rewritten; the UI labels it `stale` when its pinned inputs are no longer current for the target.
- Redo uses existing `core.redo` behavior for task DAG propagation. New software dependencies are also task dependencies, so redoing a requirement/architecture task re-queues dependent task rows. Old artifacts and round results stay in the database and Git history.
- New requirement version with an approved baseline: dependent test plans, designs, and change sets become stale through trace links. They are not auto-deleted. The next gate evaluation shows missing current coverage and returns the project to the proper stage.
- Rollback of a deployment creates a new deployment row (`rollback_of_deployment_id`) to the previous verified release. It needs its own approval in production. Rolling back code does not undo data changes. Live data rollback requires a separate human approval and verified backup.

### 6.3 What rollback never does

- It never rewrites history, deletes failed test results, or edits earlier gate results.
- It never automatically deletes production infrastructure, databases, buckets, volumes, user data, backups, or logs.
- It never runs a destructive migration down automatically in production.
- It never restores a "known good" release without identifying its exact release ID and build hash and checking it is allowed in that environment.
- It never converts a failed deployment into a successful one. A rollback is a separate deployment outcome.

---

## 7. CI/CD approach

### 7.1 Start with CI, not automated production deployment

Implementation order is deliberate:

1. **CI analysis and local execution.** Parse pipeline definitions, assess security and reproducibility, and run supported build/test steps in a sandbox or isolated workspace. Record evidence. No remote writes.
2. **CI evidence import.** Later, read pipeline runs and artifacts from a provider with read-only credentials. Imported results are labelled `remote_read_only` and linked to commits.
3. **Automated staging deployment.** Only after CI evidence is trusted and a human creates an environment policy for a specific isolated staging environment. No production credentials, no production data, no public side effects.
4. **Production deployment execution.** Last. Requires an executor adapter, exact one-time human approval per deployment, least-privilege credentials held outside agent context, and a kill switch. Until built, Dagsmith only records and verifies human-executed deployments.

The first release does not include any automated production deployment. This is a scope decision, not a missing feature to hand-wave.

### 7.2 Provider evaluation

The provider adapters are evaluated, not assumed equal. All four are in scope for analysis; runtime support depends on what can be executed safely on this workstation.

| Provider | Config to parse | Useful first capability | Main risks | Initial support decision |
|---|---|---|---|---|
| GitHub Actions | `.github/workflows/*.yml` | Workflow assessment, local job translation for supported steps | `pull_request_target`, script injection via `${{ github.event.* }}`, over-broad `GITHUB_TOKEN`, unpinned actions, secrets in forks, cache poisoning | Assess + local supported steps first; remote read-only later |
| GitLab CI | `.gitlab-ci.yml`, included templates | Pipeline assessment, local supported jobs | Includes from remote/untrusted projects, protected variables exposure, runner tags, `rules`/`only` trust mistakes, shell injection | Assess + local supported jobs first; remote read-only later |
| Jenkins | `Jenkinsfile` (declarative and scripted) | Static assessment and sandbox analysis only initially | Groovy sandbox escapes, shared-library trust, credentials binding, agent labels, arbitrary pipeline code | Assess only until a safe runner adapter exists; executing arbitrary Jenkinsfile code locally is refused |
| Woodpecker CI | `.woodpecker.yml` / `.woodpecker/*.yml` | Assessment, local supported steps | Pipeline execution on untrusted PRs, secrets exposure, plugin image trust, privileged mode | Assess + local supported steps first; remote read-only later |

Adapter rules:

- Normalize only a strict allow-list of pipeline constructs. Unknown steps, plugins, scripts, or include sources are reported as unsupported, not executed.
- Running pipeline steps locally uses fixed command builders in a sandbox/clean workspace. No agent-supplied shell command lines. No host Docker socket mount.
- Pipeline files and CI logs are untrusted input. They can contain instructions aimed at the model. They are parsed and treated as data; see the agent document's prompt-injection rules.
- A pipeline that requires cloud runners, macOS, mobile SDKs, GPUs, or paid services is not "passing" locally. It is `blocked` with the missing runner/toolchain named.
- CI configuration generation may be offered as a draft. A human commits workflow files. Templates are pinned to known action/plugin/image versions. The agent cannot enable workflows, change branch protection, or add secrets.
- Remote CI status is not accepted from a model or pasted text. Imported run metadata must name provider, repository, run ID, commit SHA, workflow/config hash, and be fetched with a read-only adapter or recorded as human-reported.
- Builds and test results run from a clean checkout. Caches are content-keyed and not trusted across trust boundaries.
- First-scope CI does not store provider tokens in project files, artifacts, logs, or prompts. Tokens stay in the Windows keychain or external runner environment, managed by existing provider secret storage patterns. Provider credentials for CI are a separate adapter and not part of the initial build.

### 7.3 Evidence produced by CI

A CI run can produce `ci_runs`, `builds`, `test_runs`, and `test_results` only through server-side adapter code after process exit. The agent may read the results and propose next steps. The server records exit codes, artifact hashes, tool versions, and sanitized logs. Untrusted logs are truncated, redacted with the existing redaction rules, and never treated as instructions.

---

## 8. Deployment, staging policy, and production approval

### 8.1 Environment kinds and server-side classification

`environments.kind` is one of `local`, `ci`, `staging`, `production`. Kind is set by a human when creating the environment and is immutable; create a new environment row to change purpose. An agent cannot relabel staging to production or reverse. Policy and approval checks read `kind` from the database, not names or descriptions.

- No row means no policy: automatic staging is denied by default.
- Production environment always requires production approval regardless of any other policy flag.
- A staging environment with production data, production credentials, or public customer traffic is misclassified. Policy creation must assert it is isolated; this is a human assertion recorded with the policy, not machine-verified. The design does not claim Dagsmith can detect a mislabelled environment.

### 8.2 Staging policy (allowed with policy)

A human administrator creates a versioned `environment_policies` row. Automatic staging deployment may be allowed only when all are true:

- Environment `kind = staging`.
- Policy `allow_automatic_deploy = true`, explicit channel allow-list includes the release channel, and policy is not expired.
- Exact release/build passed CI and required tests; no blocker/critical issue in scope.
- Policy requires CI pass, forbids production data and production credentials, limits allowed deployment steps to a code-list, and caps deployments per day.
- Adapter is configured as staging-only; credentials are scoped to that environment and cannot reach production.
- Deployment plan is from the approved template; no destructive migration or infrastructure deletion. Those always require separate approval.
- Logs and audit rows are written before and after execution.

A staging policy change is a new policy version created by a human. It is never edited by an agent or inferred from project text. Revoking a policy stops future automated staging deployments immediately; running deployments follow the adapter's stop behavior and are recorded.

### 8.3 Production deployment approval (always explicit)

Production deployment requires an `operation_approvals` row:

- `operation_kind = 'production_deploy'`, `status = 'pending'` created by the API from a completed deployment plan.
- Bound to project ID, release ID, build ID, artifact hashes, environment ID, deployment plan hash, migration plan hash (if any), and optional rollback deployment ID.
- Short-lived: default 30 minutes, configurable down to 5, never more than 2 hours. One-time use. Any target change voids it.
- Approved only by a human through the Safety Center/API using the local authenticated session, with typed confirmation of project name and target environment key. No agent, tool, CI job, model, or voice command can call the decision endpoint. The approval decision is not exposed as an agent tool.
- Starting deployment is a separate action after approval, like the existing physical approval model. Starting consumes the approval atomically and rechecks target hashes.
- A retry, a second environment, a changed release, a changed migration, or a rollback is a new approval. Approvals cannot be reused.
- Production deployment of `rc` vs `stable` follows local policy. Default requires `stable`; an explicit policy may allow `rc` for canary/pilot, still with approval.
- Deploying to production a release whose required evidence is stale is refused before an approval is offered.

### 8.4 Destructive operations

`destructive_operation` and `data_mutation` are separate operation kinds requiring their own explicit human approval, even when they are part of a deployment plan, rollback, or cleanup:

- Dropping or truncating tables, deleting rows in bulk, destructive schema migrations, deleting buckets/volumes/snapshots/backups, revoking credentials, replacing production data.
- Approval binds to the exact generated operation digest, target environment, backup/restore evidence, and expiry. It is one-time.
- **Never automatic on live infrastructure or data.** Not in CI, not in staging automation, not in rollback, not on a schedule, not by an agent. If an executor is not built, Dagsmith records the operation and requires a human to perform it.
- A rollback that only redeploys the previous release is a normal production deployment with approval. A rollback that changes or restores data is a destructive/data-mutation operation with separate approval.
- There is no automated "wipe environment" step in CI or deployment cleanup.

### 8.5 Deployment evidence

In first scope, Dagsmith does not execute deployments. A human records a deployment and its observed result. Those rows are labelled `recorded_by_human` and cannot make a release "verified" in the machine-observed sense. Later adapter runs record actor, executor version, target, start/end, exit status, and post-deploy check results. A deployment row with status `deployed` but failing health checks shows `deployed` plus `verification: failed`; it does not show overall success.

---

## 9. Operations and monitoring foundation

The first operations release is a record-and-evaluate foundation, not a full observability platform.

| Capability | First scope | Deferred |
|---|---|---|
| Environment inventory | Human-defined local/ci/staging/production rows with owner role and data classification | Auto-discovery from cloud accounts |
| Health checks | Manual records and CI/local script results; named check keys; timestamps; pass/fail/inconclusive/not_executed/blocked | Direct Prometheus/Datadog/Sentry integrations |
| Runbooks | Versioned artifacts linked to releases and incidents | Automated remediation execution |
| Incidents | Record severity, timeline, links, mitigation, status | Pager integration, on-call scheduling |
| Logs/metrics/traces | References and sanitized summaries with retention notes; no full secret-bearing logs in artifacts | Telemetry store, long-term retention engine |
| SLOs | Human-entered indicators/objectives or explicit "not defined" | SLO computation and alerting service |
| Postmortems | Drafted with human review; corrective actions become issues/change requests | Blameless review workflow tooling |

Safety rules: monitoring data is untrusted input; log text may contain prompt injection or secrets. It is redacted and parsed by code. Agents cannot acknowledge or resolve a production incident on their own; humans change incident status. Automated remediation is out of scope and would require its own approval model.

---

## 10. Traceability

### 10.1 Required chain

```mermaid
flowchart LR
    FB[Feedback] -->|creates or influences| I[Issue / Change request]
    I -->|derives or changes| R[Requirement version]
    R -->|specified by| AC[Acceptance criterion]
    AC -->|verified by| T[Test case / Test result]
    CR[Change request / Change set] -->|implements| R
    T -->|verifies| CR
    CR -->|included in| REL[Release / Build]
    REL -->|deployed by| D[Deployment]
    D -->|observed by| O[Operational check / Incident]
    O -->|creates| I
```

The minimum trace for a released feature is:

`feedback or issue -> requirement version -> change request and change set -> acceptance criterion / test case -> passing test result on exact commit/build -> release promotion -> deployment -> operational check (optional)`.

The acceptance criterion is linked to the requirement version; the test verifies the change request/change set that implements it. An issue may link directly to a requirement when no separate change request is needed, but the implementing change set must still be recorded before tests and release evidence apply.

### 10.2 Link types and rules

- Links are stored in `trace_links`, append-only, with `from_type`, `from_id`, optional `from_version`, `to_type`, `to_id`, optional `to_version`, `link_type`, creator, timestamp, optional `evidence_artifact_id`, and optional `retired_at`.
- Link types are a fixed code-defined enum: `derives_from`, `satisfies`, `verifies`, `implements`, `includes`, `deploys`, `observes`, `resolves`, `duplicates`, `affects`, `supersedes`.
- Versioned records (requirements, user stories, acceptance criteria, test plans/cases, architecture decisions) must include the exact version when the link supports verification or change impact. A link to "the current requirement" is not evidence.
- Server validation rejects nonsensical or dangling targets: for example, `verifies` must connect a test case/result to a requirement/criterion or change; `includes` must connect change set to build/release; `deploys` connects release/deployment to environment.
- Links are never deleted to hide history. Removing a mistaken link sets `retired_at` with reason. Gate queries use active links only and still show retired ones.
- Models may propose links. Server validates target existence, types, and evidence. A model claim "this test covers that requirement" is only a proposal until the test case mapping is recorded and the test result exists on the target commit.
- Coverage views: requirements without tests; tests without current passing results; change sets without review/test; releases without deployment; deployed versions without monitoring. Missing coverage is shown as missing, not inferred.

### 10.3 Impact analysis

When a requirement version changes, a query walks `trace_links` to find:

- Affected ADRs, architecture artifacts, interface contracts, and data model records.
- Change requests and change sets implementing the old version.
- Test plans/cases and test results verifying it.
- Releases/builds that included changes linked to the old version.
- Deployments and operational checks for those releases.
- Open issues/feedback linked to the old version.

The result is a staleness/impact report. It does not auto-edit anything. A human or role task decides which work to redo. Existing `core.redo` handles task re-queuing when the plan uses those dependencies.

---

## 11. Hybrid lifecycle

Hybrid projects combine software delivery with engineering work. They are one project with one DAG and one product record, not two projects glued by links.

### 11.1 Coordination model

- `lifecycle_type = 'hybrid'`. `project_type` picks the software shape. `disciplines` keeps hardware domains (electronics, mechanical, firmware, and so on).
- Stages run per workstream. The software workstream follows the 10 stages. The engineering workstream keeps the existing engineering phases/agents and its artifact rules. `shared` visits cover cross-domain gates such as system requirements, interface contracts, integrated QA, and release readiness.
- Shared artifacts: `SystemArchitecture`, `InterfaceContract` versions, `SystemRequirementsSpec` (derived from both product requirements and engineering constraints), `IntegrationTestPlan`, `ReleaseRecord` referencing software build and firmware package.
- Cross-domain dependencies are task dependencies plus explicit links. Examples:
  - App telemetry schema depends on firmware telemetry contract version.
  - Firmware pin map and hardware design depend on approved circuit version.
  - Mobile app pairing flow depends on communication protocol and provisioning artifact.
  - Hardware test fixture and bench test plan depend on firmware and software test interfaces.
- Add `task_dependencies.kind` (`technical`, `interface`, `verification`, `release`) nullable with default `technical`; existing dependencies remain technical. Task titles/descriptions still carry detail. The DAG scheduler stays `core.py`.

### 11.2 Hybrid gates

| Shared gate | Required cross-domain evidence |
|---|---|
| Shared Requirements Baseline | System requirements linked to software requirements and hardware/firmware requirements; acceptance method for each; human approval |
| Interface Baseline | Versioned `InterfaceContract` accepted by software and engineering roles; no unresolved incompatible field widths, units, timing, or error behavior; trace links to both sides |
| Integrated QA | Software tests against the recorded interface contract; firmware logic tests/simulations where applicable; hardware bench results labelled by source; unresolved hardware verification not replaced by simulation |
| Release Readiness | Software release gate and engineering audit/approval gates both pass for their exact artifacts; known limitations and compatibility matrix included; any physical firmware loading has its own physical approval |
| Production Deployment | Applies to software deployment to production; firmware/hardware field deployment uses the physical approval/high-risk path. A single approval does not cover both software and physical actions. |

- A software-only stage can pass while a dependent engineering artifact is unverified only if the software scope does not use it. If the app claims compatibility with firmware v3, firmware v3's required evidence must exist or the release gate blocks.
- `stable` software release for a hybrid product does not imply the hardware is verified. Release notes and UI show verification per domain.
- Firmware loading remains governed by existing `physical_approvals` with checklist, file hashes, port, serial, and expiry. No new deployment approval weakens it.

### 11.3 Cross-domain change propagation

Changing an `InterfaceContract` creates a new version. Trace links from both domains mark dependent designs, code, tests, and release checks stale. Existing `made_with.inputs` already records input versions for engineering artifacts; software change sets record contract versions in their links/metadata. Redo propagation follows the DAG; old versions and bench evidence remain readable.

---

## 12. Constraints and non-functional design

- **Hardware:** One workstation with Ryzen 7 5700U, RTX 3050 Ti 4 GB VRAM, 16 GB RAM. Local-model calls must be serialized per installed local provider or throttled. At most three orchestrator tasks may exist, but heavy builds/tests are queued with lower concurrency (default one build or test process at a time; configurable). A 7B local model may use much of RAM; do not run it concurrently with a full-stack build.
- **No always-on servers:** Default is local-first. Staging/production environments are external targets referenced by policy. No assumption of cloud credentials, GPUs, or paid CI.
- **Docker dependency:** Generated code already runs only in the Docker sandbox. New test/build adapters follow that rule or run trusted fixed-argument tools with limits. If Docker or the required image is missing, software runs are `blocked`, never executed unsandboxed.
- **Toolchains:** Node/Vite for frontend examples, Python for backend examples, and other stacks require pinned, human-installed runtimes or images. Detect and report versions; do not download toolchains silently.
- **Windows paths and links:** Reuse existing link checks and project workspace confinement. Reject path traversal and symlink/junction escapes.
- **Data volume:** CI logs, test output, and monitoring snapshots can grow. Store large logs under project `logs/` with hashes and size caps; DB stores references and summaries. Add retention policy later; no automatic deletion in first scope.
- **Single user:** Current token model is single-user. Role assignments are agent definitions, not human user accounts. Human approvals are recorded as local session decisions. Multi-user, RBAC, and separation of human duties are deferred; do not claim they exist.
- **Accessibility and clarity:** New UI follows existing accessibility rules, shows state labels in text, not color alone. Existing limitation L41 (not tested with screen reader or 200% zoom) applies to new screens until tested.

---

## 13. Rollout plan

Each phase ships only with server-side validation, tests, and UI states. Nothing in a later phase is claimed by an earlier one.

| Phase | Scope | Exit proof |
|---|---|---|
| 0. Design freeze | This document set reviewed; names/status enums agreed | No code |
| 1. Lifecycle schema and read model | Migrations 0011-0013, enums, backfill, Pydantic validation, GET lifecycle/requirements/tests/releases/deployments endpoints, read-only UI tabs | Migration tests from 0010 with existing data; old tests pass; API compatibility tests |
| 2. Stage engine and requirements baseline | Stage visits/transitions/gates, requirements/stories/AC/risks/ADRs/milestones, trace links, artifact links, human gate decisions | Stage transition and gate tests, stale evidence tests, gate cannot pass on model text |
| 3. Software roles and artifacts | Role definitions, new agents, materials for requirements/architecture/UX/test plan; existing DAG unchanged | Registry tests: outputs, permissions, inputs, gap behavior; no model writes status |
| 4. Development/CI evidence | Sandbox/workspace adapter, build/test evidence, `test_results`, CI assessment for four providers, local supported execution | Six-state tests, compile-not-tested test, sandbox escape checks, pipeline risky-construct fixtures |
| 5. Build, release, channels | Build records, immutable releases, promotions, channel gate policy | Promotion tests for every channel; skip/downgrade refusal; build hash mismatch refusal |
| 6. Environments, deployment records, approvals | Environments/policies, deployment records, staging policy, production operation approvals, destructive approval separation, manual record UI | Production denied without approval; approval one-time/expiry/hash bound; staging denied without policy; no destructive auto path |
| 7. Operations/feedback/trace | Operational checks, incidents, feedback triage, full trace UI and coverage reports | End-to-end trace test issue -> requirement -> change -> test -> release -> deployment; incident -> issue loop |
| 8. Hybrid | Shared stages, system requirements, interface contracts, cross-domain gate templates, `task_dependencies.kind` | Hybrid fixture with firmware + app; stale interface propagation; physical approval unchanged |
| 9. Later adapters | Remote CI read-only, automated staging executor, production executor, monitoring connectors | Separate design review and security review before any production executor |

---

## 14. Acceptance checks for this design

A future implementation must prove at least:

1. Existing engineering project rows load after migration with `lifecycle_type = 'engineering'`, `project_type = null`, unchanged status, tasks, artifacts, and decisions.
2. A `software` project cannot be created without a valid 13-type `project_type`; an `engineering` project cannot carry an SDLC `project_type`.
3. A successful compile with no test run leaves all planned test cases `not_executed`; QA gate does not pass.
4. Each test status is accepted and displayed; `skipped`, `blocked`, `inconclusive`, and `not_executed` never count as passed.
5. A model output claiming tests passed or gate passed cannot change a `test_results` row, `stage_gate_results`, release channel, or deployment status.
6. Reopening a stage creates a new visit; old visits, gates, artifacts, and test results remain readable.
7. Changing a requirement or commit makes prior gate evidence stale; promotion/deployment refuses stale evidence.
8. Release promotion is append-only; downgrade or revoke requires a new event; stable release does not equal deployed.
9. Staging auto-deploy is refused without an explicit, unexpired policy; production deploy is refused without a one-time human approval bound to exact target hashes.
10. No code path automatically deletes live infrastructure or data. Destructive operation requires separate human approval and cannot be triggered by CI, agent, schedule, or rollback automation.
11. CI supports assessment for GitHub Actions, GitLab CI, Jenkins, and Woodpecker CI; unsupported pipeline constructs are reported, not executed. No remote write or production deployment occurs in first scope.
12. Trace query returns issue/feedback -> requirement version -> change -> test result -> release -> deployment for a fixture project, and identifies missing links explicitly.
13. A hybrid project blocks an integrated release when the app depends on an interface contract version whose opposite-domain required verification is missing.
14. Registry gap checks return `blocked` with a named missing ability for unsupported project/tool/role combinations; no dynamic agent or permission creation.

---

## 15. Out of scope and open decisions

**Out of scope for first release**

- Automated production deployment execution.
- Cloud resource provisioning or infrastructure mutation.
- Automatic destructive migrations or live data deletion.
- Multi-user accounts, human RBAC, organization tenancy.
- Kubernetes/mobile app store publishing and signing automation.
- Full observability platform, paging, auto-remediation.
- Legal or compliance certification. Dagsmith records questions and evidence; it does not certify.

**Open decisions for review**

1. SemVer default for `open_source` and `desktop_app` packages vs date-based versions for continuously deployed web apps. Store version as string with project-type policy; do not force SemVer everywhere.
2. Default approval TTL for production (proposed 30 minutes) and whether a `rc` pilot policy may target production canaries. This design defaults that off.
3. Whether `hybrid` supports multiple engineering workstreams or only one. Proposed: one engineering workstream plus software/shared for the first version.
4. Whether imported CI logs are retained in full or only summaries plus hashes. Proposed: summaries and short redacted excerpts in DB; full logs in project `logs/` with size cap.
5. Which runtimes are officially supported for software builds on this workstation. Proposed: start with Python and Node, then add others only with pinned sandbox images and tests.
