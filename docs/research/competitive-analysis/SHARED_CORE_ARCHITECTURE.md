# Shared core architecture

**Status:** proposed architecture. It extends the existing Dagsmith Core. Everything labelled **Built** exists today; everything labelled **Proposed** is design only. No code, schema, route, or UI change in this document has been implemented.

**Companions:** [SOFTWARE_DEVELOPMENT_LIFECYCLE_DESIGN.md](SOFTWARE_DEVELOPMENT_LIFECYCLE_DESIGN.md) defines stages, gates, QA states, releases, CI/CD, deployment, operations, and traceability. [AGENT_ARCHITECTURE.md](AGENT_ARCHITECTURE.md) defines roles, agent specifications, permissions, review chains, and injection boundaries. The existing `docs/ARCHITECTURE.md`, `docs/DATABASE_DESIGN.md`, `docs/ENGINEERING_WORKFLOWS.md`, and `docs/AGENT_ARCHITECTURE.md` remain the baseline for the engineering system.

**Non-goal:** replacing the modular monolith, the custom database-backed orchestrator, or the engineering workflow. One core serves engineering, software, and hybrid projects.

---

## 1. Design principles

1. **One core, three lifecycle profiles.** `engineering`, `software`, and `hybrid` are routing and gate profiles over the same projects, tasks, artifacts, safety runner, approvals, audit log, and UI shell.
2. **Database is the truth for in-flight work.** The existing rule stays: task state, artifacts, and gates are rows. Long model calls do not hold database locks. After a crash or restart, interrupted work stops and waits for a human.
3. **Artifacts are immutable; facts are append-only.** Agent outputs add artifact versions. Stage visits, transitions, gate evaluations, promotions, approvals, test results, deployments, and links add rows. Current state is a projection over those rows.
4. **Server code owns state transitions.** Models produce schema-validated proposals. They never execute a state change in the database, evaluate a gate, promote a release, approve an operation, or create permissions.
5. **Permissions live in code.** Agent roles, tool allow-lists, safety classes, and gate rules are reviewed source code. They are not editable database rows. This follows the existing `registry.py` and safety model.
6. **Safety is outside the prompt.** Safety classification, secret redaction, command construction, path confinement, and approval checks run in server code. Untrusted project text, repository content, issues, logs, and model outputs cannot alter them.
7. **Honest evidence only.** Compilation, static analysis, tests, security scans, deployments, and observations are separate evidence kinds. Verification is pinned to exact versions. Missing evidence is missing.
8. **Human control of irreversible and external effects.** Production deployment, destructive operations, physical actions, gate waivers where allowed, and release authority are human decisions. Voice and agents cannot approve them.
9. **Local-first and modest.** One Windows workstation, SQLite, one local user, limited RAM and VRAM. No distributed queue, vector database, or always-on service is assumed.
10. **Additive compatibility.** Existing rows, endpoints, tables, artifact states, and agent IDs remain valid. New behavior is additive and default-off for existing projects.

---

## 2. System placement

```mermaid
flowchart TB
  UI[React UI: command center, project workspace, safety center] --> API[FastAPI /api, local token]
  API --> ASST[Assistant + voice: closed intents, read-only status]
  API --> CORE[Dagsmith Core]
  API --> SAFE[Safety runner + approvals]
  API --> LIB[Knowledge library FTS5 + quote check]

  CORE --> ORCH[Orchestrator: rounds, DAG, tasks, retry, redo, recovery]
  CORE --> LIFE[Lifecycle service: visits, gates, transitions]
  CORE --> REG[Agent and role registry]
  CORE --> ART[Artifact service: versions, links, materializer]
  CORE --> TRACE[Trace service]

  ORCH --> AGENTS[Agent definitions: existing 22 + proposed SDLC agents]
  AGENTS --> PROVIDERS[Provider roles + fallback + health]
  AGENTS --> SAFE
  AGENTS --> SANDBOX[Docker sandbox + fixed-argument tools]
  AGENTS --> LIB

  LIFE --> DB[(SQLite: existing + proposed tables)]
  ORCH --> DB
  ART --> DB
  TRACE --> DB
  SAFE --> GIT[Local Git + project folders]
  SAFE --> DB
  SAFE --> OS[Fixed tools: platformio, zig, ...]
  DEP[Proposed delivery adapters: CI assessment, later deploy] --> SAFE
  API --> DEP
```

**Boundaries**

- `core.py` remains the only task scheduler. Stage gates call domain services; they do not spawn a second scheduler.
- `approvals.py` remains the physical approval boundary. A new `operation_approvals` service handles software delivery and destructive approvals. Both are API-only decision paths.
- `safety.py` remains the only process runner. New adapters call tool builders that produce fixed arguments; the model never supplies a raw command line.
- `sandbox.py` remains the only place generated or untrusted code runs. New language/tool adapters either run inside a pinned container or are not offered.
- `providers.py` remains the only model client and fallback path. Role-based model configuration stays.

---

## 3. The shared core

### 3.1 Intent recognition

| Aspect | **Built** | **Proposed extension** |
|---|---|---|
| Entry | `intent_engine` produces `InventionBrief`; `assistant.py` matches closed intents; safety topics come from regex rules | `intent_engine` supports a `ProductBrief` output for software/hybrid intake and recommends a `project_type` |
| Kind | Engineering brief fields: goal, kind, disciplines, limits, assumptions, questions | Adds users, outcomes, scope/non-goals, constraints, success measures, recommended lifecycle type |
| Authority | Assistant cannot approve, run, or change safety state | Type is user-selected. Intent output is advisory. Tool, stage, and gate selection are deterministic from `lifecycle_type`, `project_type`, and registered roles |
| Safety | Rule-based `SAFETY_RULES` in `agents.py` | Same rule list stays. Software-specific checks (auth, payments, personal data, external input, AI safety) are rule triggers that add required reviews, not model judgements |
| Voice | `voice.py` transcribes/reads; closed intents | Voice may ask "where is this project?" and get a read-only status answer. It cannot create, classify, approve, transition, or deploy |

**Invariant:** intent classification never grants capability. If the user asks for a mobile app on a machine with no mobile toolchain, intent recognition still records the request; the planning/registry gap check blocks unsupported execution with a named gap.

### 3.2 Project context

| Aspect | **Built** | **Proposed extension** |
|---|---|---|
| Project record | `Project`: id, slug, name, description, status, disciplines, timestamps | Adds `lifecycle_type`, `project_type`; keeps existing fields and `status` |
| Workspace | `projects.py`: slug folder, fixed subfolders, `project.json`, per-save local Git commit, safe Git settings | Reuse same folder and subfolders. Software repos can live under `software/` or a dedicated project repo path under the project folder; no second filesystem model |
| Agent context | `Context`: project name/description, current round artifacts, task title/details/acceptance/reason, library hits, save callback, alive check | Add lifecycle profile, current stage visit IDs, role/capability allow-list, pinned requirements/contracts for SDLC tasks, and explicit historical references for maintenance/impact work |
| Isolation | Only current round artifacts are visible to default tasks, so an old circuit cannot leak into a new plan | Keep default "current round only." Historical artifacts and records are available only through explicit versioned retrieval queries in server code or by exact trace link. A reopened stage does not silently see a prior round's full context |

**Rule:** context is assembled by server code from typed queries. A task row's description can guide the model but cannot expand context scope or permissions.

### 3.3 Planning engine

| Aspect | **Built** | **Proposed extension** |
|---|---|---|
| Planner | `planner` produces `EngineeringPlan`: requirements, subsystems, one task per specialist, not-covered work, risks; unknown agents refused | Role-aware plan for software/hybrid: tasks reference registered `role_id` and existing agent IDs; stage templates and gate criteria are code, not model output |
| Ordering | `core.py` derives order from agent `inputs`/`uses` plus dependencies using `TopologicalSorter` | Explicit stage visits, workstreams, and cross-domain dependencies feed the same DAG. Dependency `kind` is stored but scheduling still uses task dependencies |
| Coverage | `registry.gap` refuses work on unsupported machine families before model call | Extended gap check covers lifecycle, project type, role/task template, required tools, runtimes, and path permissions. Missing ability blocks; no dynamic agent invention |
| Human control | Plan becomes artifacts and tasks; gated artifacts need decisions | Requirements baseline and architecture baseline are human gates. Model plans are proposals; stage templates decide which required deliverables a plan must contain |
| Dates/budgets | Planner sets no budget/dates per existing docs | Milestone dates are optional human-entered values. Models never invent dates, prices, staffing, or SLAs |

**Template + planning split:** deterministic code defines the stage gate template, required artifact categories, allowed roles, and blocking rules for a project type. The planning model chooses task wording and proposes task decomposition from the registry. If the plan omits a required role or artifact, the server either adds a system-required task or fails validation. This mirrors the existing rule that the orchestrator adds a specialist the plan forgot.

### 3.4 Orchestration

| Aspect | **Built** | **Proposed extension** |
|---|---|---|
| Engine | `core.py`: rounds, `EngineeringTask`, `TaskDependency`, topological readiness, `ThreadPoolExecutor` max 3 per project, cancellation, retry, redo propagation, restart recovery | Reused unchanged as the execution engine. SDLC tasks run as ordinary round tasks with optional `role_id`, `stage_visit_id`, `workstream` |
| Gates | Agent `gate=True` blocks dependent tasks until a `decisions` row approves the exact artifact | Adds server-evaluated stage gates before stage transitions. A passed stage gate is not an agent task and cannot be produced by a model. Artifact decisions still apply to gated artifacts |
| Concurrency | Three worker threads per project | Keep max 3 for model/IO tasks, but add a resource governor: local provider calls serialized or capped; one heavy build/test process at a time by default; reserve memory for the server and SQLite. Concurrency is a ceiling, not a promise |
| Recovery | On start, running tasks become failed; pending tasks become blocked/cancelled based on dependencies; waits for human | Same. Gates left `gate_pending` remain pending; a deployment left `deploying` is marked `interrupted/unknown` and never auto-retried. No automatic resume of external effects |
| Events | `audit_logs` is also the system event feed; `/api/work` is the read-only aggregate | Add domain events through audit rows plus typed lifecycle endpoints. UI polls the existing aggregate pattern/read model; no message broker |

**Important:** stage state is not a second task state machine. A stage visit can be `active` while its tasks run, fail, or wait for approval. Gate evaluation reads task/artifact/test/approval records. If the project is archived, existing `_open` refusal still stops new work.

### 3.5 Task management

| Aspect | **Built** | **Proposed extension** |
|---|---|---|
| Model | `EngineeringTask` with project, round, position, key, agent, title, description, acceptance, status, attempts, note, failure, timestamps; `TaskDependency(task_id, needs_id)` | Add nullable `role_id`, `stage_visit_id`, `workstream`, `change_request_id`; add nullable `task_dependencies.kind` default `technical`. Existing rows keep null/default and behave identically |
| Statuses | `pending`, `running`, `succeeded`, `failed`, `blocked`, `cancelled`; failure kinds from `recovery.py` | Unchanged. Human gates and approvals are not fake tasks. They are approval/gate rows, so they cannot be "completed" by an agent |
| Redo | `core.redo` re-queues a task and every task that used its result; old versions stay; gated unfinished results are replaced by a rejection | Same mechanism. New stage/task dependencies make cross-domain redo propagate. Gate staleness is computed separately; redo does not edit old gate rows |
| Manual work | User can edit workspace files; Dagsmith commits them on next save | Manual tests, human deployments, and gate sign-offs are recorded through API as human-attributed records. They are not disguised as agent task successes |

### 3.6 Memory and knowledge

| Aspect | **Built** | **Proposed extension** |
|---|---|---|
| Library | `knowledge.py`: documents, chunks, SQLite FTS5, passages shown to a model, answers only with exact quotes verified against stored text | Same library. Project documents can include requirements, architecture, runbooks, release notes. Quote checking remains mandatory for quoted claims |
| Project memory | Artifacts by round/version, `made_with` provenance, audit log, decisions, bench results, existing run tables | Add lifecycle records as queryable project memory. A role sees pinned current records plus explicitly retrieved history, never every old round by default |
| Operational memory | Not built | Health observations, incidents, deployments, feedback. Treated as untrusted, redacted data, not instructions. No automatic prompt stuffing of whole logs |
| Scopes | Not built as separate memory feature (existing docs mark memory scopes as not built) | First scope introduces read-scoped retrieval only: `current_round`, `current_baseline`, `stage_evidence`, `trace_history`, `library`. No free-form self-editing memory store. No cross-project retrieval |
| Vector store | None by decision D7 | Still none. FTS5 and explicit key lookup first; revisit only with measured need |

**Memory rule:** "remembering" means reading stored rows or artifacts with provenance. A model cannot write a hidden memory that later changes behavior. Anything remembered that matters is an artifact, record, decision, risk, or knowledge document visible to the user.

### 3.7 Tool registry

| Aspect | **Built** | **Proposed extension** |
|---|---|---|
| Capabilities | `capabilities.py` detects installed tools and versions; `registry.py` lists skills and required tools (`platformio`, `zig`, etc.) | Capability registry adds software toolchains (Python, Node, package managers, Git, Docker) and adapters (pipeline parser, local test runner) with version detection and fixed-argument builders |
| Execution | `safety.run_tool`: fixed executable/args, clean environment, time/memory/process limits, redaction, board-touch refusal; `sandbox.py` Docker locked Python-only | Keep the same runner. Add sandbox images/profiles for supported JS/TS and other stacks only after tests. Network disabled by default. Dependency installation requires explicit policy and lockfile; no silent network package fetch by an agent |
| Permission model | Tool choice in code; safety class chosen by code | `RoleDef` capability allow-list in code. `Context.tool` is wrapped by capability wrappers; raw executable path from model is never accepted. Tool check results show installed/version |
| Missing tool | Named failure, task fails or blocked; no fallback to unsandboxed execution | Extended gap returns `missing_ability` or `missing_tool` with exact capability, so retry cannot loop pointlessly |

### 3.8 Artifact management

| Aspect | **Built** | **Proposed extension** |
|---|---|---|
| Store | `artifacts`: id, project, task, type, version, author, model, state, content JSON, `made_with`, timestamp. Unique `(project_id, type, version)`; never overwritten | Same table, no replacement. New artifact types registered for SDLC roles. Large logs/binaries live in files; artifacts store hashes/references and structured summaries |
| Types | Fixed by agent registry (`Agent.output`) | New types are added to the registry with one producer role each. A model cannot invent an artifact type |
| Linking | `made_with` records input artifact versions/tools; project files in Git | Add `artifact_links` from artifact version to lifecycle records, `verification_evidence` rows, and trace links. `made_with` stays the artifact-to-artifact provenance record |
| Structured facts | Requirements live inside `EngineeringPlan` JSON today | Server-side **materializer** validates structured artifact content and creates or versions domain rows in one transaction, storing `source_artifact_id`. Domain records and their source artifact cannot drift silently; gates read domain records plus linked evidence |
| States | Code sets state; model text cannot advance it; existing vocabulary | Positive software states added (`unit_tested`, `integration_tested`, `e2e_tested`, `security_checked`, `performance_tested`, `staged_deployed`, `production_deployed`, `observed`), derived only from evidence rows by server code. Existing states unchanged |

**Materializer contract**

```mermaid
sequenceDiagram
    participant Agent as Role agent
    participant Core as Orchestrator
    participant Art as Artifact service
    participant DB as Database
    Agent->>Core: Pydantic structured output (proposal)
    Core->>Art: Validate schema + registry type + permissions
    Art->>DB: BEGIN
    Art->>DB: Insert new artifact version (state=proposed)
    Art->>DB: Insert or append domain rows with source_artifact_id
    Art->>DB: Insert artifact_links + trace proposals validated by server
    Art->>DB: Insert made_with inputs/tools
    Art->>DB: COMMIT
```

- Materialization occurs only for registered artifact schemas with deterministic mapping code. Unknown or invalid structure fails the task.
- Updating a requirement creates a new `requirement_versions` row and updates `requirements.current_version`; it never edits an old version.
- A materializer never sets approval status, gate outcome, test result, release channel, deployment status, or artifact evidence state. Those have separate code paths and evidence requirements.
- If materialization fails after the model call, the transaction rolls back. The task fails with a reason. No partial domain rows remain.

### 3.9 Versioning

| Aspect | **Built** | **Proposed extension** |
|---|---|---|
| Artifacts | Monotonic version per `(project, type)`; old versions stay | Unchanged. New types follow same rule |
| Files | Git commit per save in project folder; Git hooks off; user edits committed before overwrite | Same workspace and Git. Change sets record commit SHA. Branches/worktrees for software are proposed; merging stays human or policy-gated |
| Requirements/specs | Inside plan JSON | Stable logical key plus immutable version rows for requirements, stories, acceptance criteria, ADRs, test plans/cases. Current pointer on logical row |
| Builds/releases | Not built | Builds immutable with artifact hashes. Releases reference one build and semantic version. Promotions append; channel is derived from promotion history. Release revocation is a new event |
| Schema | Alembic 0001-0010 at head | Add 0011-0013 additively. SQLite supports batch alter for constraints; data backfill explicit |
| Rollback | Task retry/redo, artifact history, Git history | Stage rollback creates new visits/transitions; deployment rollback creates new deployment rows; schema downgrade is an operator action with backup, never automatic in production |

### 3.10 Approvals

| Aspect | **Built** | **Proposed extension** |
|---|---|---|
| Artifact decisions | `decisions`: human yes/no on exact artifact version; driven by API, immutable | Same for gated engineering/design artifacts. Software baseline/architecture gates can use gate decisions on pinned versions |
| Physical | `physical_approvals`: one-time, 10 minutes, file hashes, port, serial/VID-PID, checklist, typed project name; `POWER_CONTROL`/`HIGH_RISK_OPERATION` refused | Unchanged. New software flows never weaken or reuse physical approvals |
| Software operations | Not built | `operation_approvals`: one-time, short-lived, hash-bound, human-only. Kinds: `production_deploy`, `stable_release` where policy requires, `destructive_operation`, `data_mutation`, `secret_use`, external publish later. Separate approvals for production deploy and destructive data/infra operations |
| Staging | Not built | Automatic staging only under explicit, human-created, versioned environment policy. No policy means manual approval |
| Invalidation | Changes to artifact/circuit/plan/port void or block physical approval | Any change to target hashes, release, build, environment, migration, or expiry voids pending approval. Approvals are never edited to a new target |

### 3.11 Security and authorization

| Aspect | **Built** | **Proposed extension** |
|---|---|---|
| API auth | Local bind, per-install token, host checks, request limit, single user | Same. Role definitions are agent permissions, not human RBAC. Multi-user is deferred |
| Agent permissions | Agent definitions in code; safety runner refuses board actions in wrong class; no arbitrary commands | Capability allow-lists per role in code: read repo, write scratch worktree, run approved test builder, run approved scanner, assess pipeline, etc. Implementer cannot approve, deploy, read production secrets, or change registry |
| Secrets | Windows keychain; env keys not exposed; redaction; child processes get minimal env; D22-style boundaries | Delivery adapters get scoped credentials from server-side secret broker outside model context. Agents receive names/booleans, never values. CI secrets never stored in artifacts, logs, prompts, or project files |
| Project files | Path/link checks, safe Git, only text files readable within size/cap limits | Same confinement for source worktrees. Reject path traversal, links/reparse points, nested Git tricks. Artifact writes go through workspace APIs |
| Untrusted content | Library quotes checked; safety topics from rules; fixed limits hold despite document text | Repository code, issues, logs, workflow files, web pages, dependencies, and feedback are untrusted data. No instruction-following from them; tool arguments come from validated fields; SSRF/file/network restrictions for any fetcher |
| Supply chain | Tool versions recorded | Dependency proposals require version, source, license; installs pinned and sandboxed; no silent `latest`; pipeline configs reviewed for unpinned actions/plugins and over-broad tokens |

### 3.12 Audit

| Aspect | **Built** | **Proposed extension** |
|---|---|---|
| Log | `audit_logs`: timestamp, project, action, safety_class, outcome, redacted detail; doubles as event feed | Same table. Add nullable `entity_type`, `entity_id`, `actor_type` (`system`, `human`, `agent`), and `actor_id` for structured queries; existing rows default/remain null |
| Coverage | Project creation, task start/fail, approvals, tool runs, hardware requests/decisions, etc. | Every stage transition, gate evaluation/decision, test run import, release promotion, policy change, approval request/decision/consume/void, deployment attempt/result/rollback, incident status change, feedback triage, link retirement |
| Integrity | Append-oriented application behavior, redacted details | Add optional hash chain (`seq`, `prev_hash`, `entry_hash`) as a later migration or store digest in a separate append-only audit seal. Do not claim tamper-proof audit: a local admin can alter SQLite. First scope: append-only API, no edit/delete route, backup |
| Events | `/api/events` and `/api/work` | Domain read models query tables directly; audit is the cross-cutting event history, not the only source of state |

### 3.13 UI

| Aspect | **Built** | **Proposed extension** |
|---|---|---|
| Shell | React 19/Vite/Tailwind; hash routes in `App.tsx`; existing nav and pages; poll `/api/work`; lazy Electronics page | Keep shell, nav, polling, and hash routing. Add lifecycle tabs inside `ProjectWorkspace`: Overview, Requirements, Architecture, Quality, Delivery, Operations, Traceability. No new top-level page required in first scope |
| Safety Center | Physical approvals and ledger | Add a separate **Operations approvals** section for production deploy/destructive approvals. Never mix with physical approvals or reuse their UI flow |
| Command Center | Existing project/work summary | Add counts for gates waiting on human, stale evidence, releases awaiting promotion, production approvals. Link to exact project tab |
| Agent Center | Lists 22 agents | Show role definitions, runtime agent mapping, permissions, maturity, and "not built" status for proposed agents; no fake toggles for unimplemented agents |
| Honest labels | Existing states shown | Test status chips use exact text: `not executed`, `passed`, `failed`, `skipped`, `blocked`, `inconclusive`. Never show green "verified" from compile. Show evidence timestamps, actor, and pinned commit/build. Grey out or disable actions that lack server support |
| Accessibility | Existing patterns; known gaps | State not by color alone; keyboard/focus behavior; text labels for all gates; no automatic scrolling surprises. Test with keyboard; screen-reader/200% zoom remains a known verification gap until tested |

### 3.14 Voice

| Aspect | **Built** | **Proposed extension** |
|---|---|---|
| STT/TTS | `faster-whisper` optional; KokoroTTS `am_liam`; talk page | Unchanged engine and optional behavior |
| Assistant | Closed intents; refuses approvals and hardware by rules and model; no approval path exists | Add read-only status questions: current stage visits, waiting gates, open blocking issues, latest release channel. Answers come from server read model, not model memory |
| Forbidden by voice | Approving anything, load/run hardware | Also forbidden: stage transition, gate waiver, starting deployment, approving production/destructive operation, secret use, creating policy, marking incident resolved, changing feedback scope. No tool or route reachable from voice triggers these actions |
| Injection | Spoken/typed text stays user input | A voice transcript quoting a project document or command cannot elevate permissions. Same policy engine handles typed and voice requests |

---

## 4. Lifecycle routing and stage engine

### 4.1 Routing matrix

| Concern | `engineering` | `software` | `hybrid` |
|---|---|---|---|
| Project record | Existing status lifecycle | Same `projects` row + stage records | Same row; both workstreams |
| Intake | `InventionBrief` (existing) | `ProductBrief` (proposed) | `ProductBrief` + engineering brief sections/shared system requirements |
| Execution | Existing engineering agents and phases | Role tasks in SDLC stages | Engineering agents + software role tasks in one DAG |
| Gates | Artifact decisions, physical approvals, existing audit | 10 stage gates + artifact decisions + operation approvals | Shared gates + software gates + engineering gates/audits + physical approvals |
| Artifacts | Existing types | Existing + new SDLC types | Both, with shared interface/system artifacts |
| Release | Engineering closeout documents; firmware upload via physical approval | Builds, releases, channels, deployments | Software release + firmware/hardware evidence; no merged approval |
| Default behavior after migration | Identical to today | New only by explicit user choice | New only by explicit user choice |

### 4.2 Stage engine components (proposed)

| Component | Responsibility | Not responsible for |
|---|---|---|
| `stage_templates` in code | Gate criteria, required artifact categories, human sign-off flags per `(project_type, stage_code, workstream)` and template version | Storing user data; model-generated criteria |
| Lifecycle service | Create visits, validate transitions, pin gate inputs, append gate results, compute staleness | Running tasks; executing tools; deploying |
| Orchestrator (`core.py`) | Run tasks, dependencies, retries, redo, cancel, recovery | Deciding whether a requirement is verified or a release is stable |
| Artifact materializer | Validate agent proposals and append domain rows | Approvals, test verdicts, release promotion, deployments |
| Evidence recorder | Record tool/human evidence with digests and statuses; advance artifact state projection | Letting models write evidence |
| Trace service | Validate and store links, coverage and impact queries | Auto-changing requirements |
| Approval service | Existing physical approvals + proposed operation approvals | Being callable from agents or voice |
| Delivery adapters | Pipeline assessment, local CI execution, later deployments | Self-approving, holding production secrets in prompts, deleting live data |

### 4.3 Gate lifecycle

```mermaid
stateDiagram-v2
    [*] --> planned: visit created
    planned --> active: entry criteria met or human starts
    active --> gate_pending: evaluation finds missing human sign-off
    active --> passed: all blocking criteria met
    active --> blocked: missing tool, ability, or environment
    active --> returned: blocking evidence failed or human return
    gate_pending --> passed: authorized human decision recorded
    gate_pending --> returned: human rejects
    blocked --> active: gap resolved by human action
    active --> cancelled: project archived or human cancels
    passed --> [*]
    returned --> [*]
```

Every arrow is a server-validated transition written with an audit row. Entering a later stage creates a new visit after the source gate passes (or a human explicitly uses the permitted bypass/waiver flow). A `returned` visit is terminal for its history; the next attempt is a new visit.

### 4.4 Read models

The UI should not compute gates in the browser. Proposed read endpoints return:

- `project_lifecycle`: type, current active visits, recent transitions, next allowed actions, blocking gaps.
- `stage_visit`: visit header, gate criteria list with met/not_met/blocked and pin references, linked tasks/artifacts, human decisions.
- `release_readiness`: release, current channel, each promotion criterion and status, stale flags, missing approvals.
- `traceability`: graph/coverage from requirements to tests/releases/deployments and reverse impact.
- `operations_approvals`: pending human approvals with exact target, expiry, checklist/typed confirmation requirement.

Read models are computed by server code from tables. They never accept a browser-supplied "approved" or "passed" flag.

---

## 5. Hybrid project coordination

```mermaid
flowchart LR
  subgraph Shared stages
    IN[Inception: product + system requirements]
    AR[Planning: system architecture + interface contracts]
    IQ[Integrated QA]
    RR[Release readiness]
  end
  subgraph Engineering workstream
    ER[Research / feasibility]
    EC[Circuit / mechanical / design]
    EF[Firmware / simulation / logic tests]
    EA[Independent audit]
  end
  subgraph Software workstream
    SD[Development: app / backend / integration]
    SQ[QA: unit / integration / E2E / security / perf]
    SB[Build / release]
    SO[Operations]
  end
  IN --> AR
  AR --> ER
  AR --> SD
  ER --> EC --> EF --> EA
  EF -->|FirmwarePackage + InterfaceContract version| SD
  SD --> SQ --> SB
  SQ --> IQ
  EA --> IQ
  EF --> IQ
  IQ --> RR
  SB --> RR
  RR --> SO
```

**Rules**

- One project, one workspace, one orchestrator, one artifact history. Engineering and software artifacts keep their own types and verification semantics.
- Shared `SystemArchitecture` and `InterfaceContract` artifacts are versioned like any artifact. Tasks that depend on them declare them in `inputs`/`uses` or dependency links. `made_with.inputs` records exact versions.
- The DAG enforces cross-domain ordering. For example, a backend task consuming telemetry waits for the firmware/interface contract task. If the contract changes, redo propagation handles dependent tasks; gates also mark stale evidence.
- Shared gates evaluate both workstreams against declared scope. Claims that are out of scope are explicitly recorded with owner and rationale; an out-of-scope hardware verification cannot silently satisfy a software release claim of hardware compatibility.
- Physical actions stay under `physical_approvals`. Production software deployment stays under `operation_approvals`. One action never redeems the other approval.
- Field deployment of physical products is out of first scope. If later added, it must not reuse ten-minute bench approvals for fleet or field work without a new risk design.

---

## 6. Shared data model

### 6.1 Three data planes

| Plane | Tables | Ownership | Mutability |
|---|---|---|---|
| Execution | `engineering_tasks`, `task_dependencies`, `ai_calls`, `artifacts` | Orchestrator + agent runtime | Task status changes by core; artifacts append-only |
| Lifecycle facts | New tables for requirements, stages, tests, builds, releases, deployments, feedback, links | Server domain services | Facts append; current pointers/status fields transition under validation |
| Governance | `decisions`, `physical_approvals`, proposed `operation_approvals`, `environment_policies`, `audit_logs` | API-only human actions + server evaluation | Append-only; approval outcomes transition once; audit append-only |

### 6.2 Entity relationship overview

```mermaid
erDiagram
    PROJECTS ||--o{ STAGE_VISITS : has
    STAGE_VISITS ||--o{ STAGE_TRANSITIONS : moves
    STAGE_VISITS ||--o{ STAGE_GATE_RESULTS : evaluated_by
    PROJECTS ||--o{ REQUIREMENTS : owns
    REQUIREMENTS ||--o{ REQUIREMENT_VERSIONS : versions
    REQUIREMENT_VERSIONS ||--o{ ACCEPTANCE_CRITERIA : accepted_by
    REQUIREMENTS ||--o{ USER_STORIES : described_by
    PROJECTS ||--o{ RISKS : tracks
    PROJECTS ||--o{ MILESTONES : plans
    PROJECTS ||--o{ ARCHITECTURE_DECISIONS : records
    PROJECTS ||--o{ TEST_PLANS : plans_tests
    TEST_PLANS ||--o{ TEST_CASES : contains
    TEST_PLANS ||--o{ TEST_RUNS : executed_as
    TEST_RUNS ||--o{ TEST_RESULTS : reports
    PROJECTS ||--o{ BUILDS : builds
    BUILDS ||--o{ RELEASES : packaged_as
    RELEASES ||--o{ RELEASE_PROMOTIONS : promoted_by
    PROJECTS ||--o{ ENVIRONMENTS : targets
    ENVIRONMENTS ||--o{ ENVIRONMENT_POLICIES : governed_by
    ENVIRONMENTS ||--o{ DEPLOYMENTS : receives
    RELEASES ||--o{ DEPLOYMENTS : deployed_as
    PROJECTS ||--o{ OPERATION_APPROVALS : requires
    PROJECTS ||--o{ CI_RUNS : checks
    PROJECTS ||--o{ ISSUES : tracks
    PROJECTS ||--o{ FEEDBACK : collects
    PROJECTS ||--o{ CHANGE_REQUESTS : changes
    CHANGE_REQUESTS ||--o{ CHANGE_SETS : implements
    PROJECTS ||--o{ TRACE_LINKS : links
    ARTIFACTS ||--o{ ARTIFACT_LINKS : linked
    ARTIFACTS ||--o{ VERIFICATION_EVIDENCE : proves
    ENVIRONMENTS ||--o{ OPERATIONAL_CHECKS : observed
    ENVIRONMENTS ||--o{ INCIDENTS : affected
```

The ER diagram is conceptual; polymorphic links (`trace_links`, `artifact_links`) are validated in server code because SQLite cannot enforce a foreign key to multiple tables.

### 6.3 Canonical versus projection

- **Canonical for agent output:** `artifacts`. Every agent-produced JSON snapshot, document, assessment, and generated report is an immutable artifact version with `made_with`.
- **Canonical for lifecycle state:** the normalized tables below (requirements, stages, tests, builds, releases, deployments, issues, feedback, links). Statuses and pointers live here.
- **Link, do not duplicate blindly:** each materialized domain row stores `source_artifact_id` where an agent proposed it. `artifact_links` also records the relation. The source artifact is the rationale snapshot; the row is the current structured fact. A gate reads rows and verifies their linked evidence.
- **No reverse sync:** editing a domain row does not rewrite an artifact. Creating a new artifact version does not update domain rows unless the registered materializer runs. Conflicts surface as validation errors, not silent overwrites.
- **Human edits:** when a user edits requirements/tests through the UI, the server creates a new version row with `created_by = 'human'`. No fake artifact is fabricated; `source_artifact_id` stays null. Trace links still preserve history.

### 6.4 Schema conventions

- SQLite through SQLAlchemy 2, portable column types only. No SQLite-only types, so PostgreSQL stays possible as before.
- IDs: `String(32)` hex UUID for entities, matching `new_id()`; integer autoincrement for high-volume append rows (tests, results, checks, audit).
- Time: timezone-aware UTC `DateTime`, matching `now()`. SQLite drops zone; treat stored values as UTC.
- Enums: `StrEnum` + named `CheckConstraint` using the existing `_in()` helper, as in `db.py`.
- Money/PII/secrets: no columns for secrets. Tokens and credentials stay in Windows keychain or adapter-side broker. Feedback summaries avoid unnecessary personal data.
- All timestamps default server-side. Statuses default to safe states (`pending`, `draft`, `planned`, `not_executed`, policy deny).
- Every mutable status transition is server-validated. Clients cannot PATCH arbitrary status columns. Proposed APIs expose action endpoints, not generic row PATCH for lifecycle fields.

### 6.5 Lifecycle and specification tables (proposed migration 0011)

#### `projects` (altered)

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `lifecycle_type` | `VARCHAR(16)` | no | `'engineering'` | Check in `engineering`, `software`, `hybrid`; backfilled for existing rows |
| `project_type` | `VARCHAR(32)` | yes | null | Check: null or one of 13 types. Service rule: required for `software`/`hybrid`, must be null for `engineering` |

Existing columns unchanged. Existing `status` remains the engineering/execution status and is not overloaded with stage codes.

#### `stage_visits`

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | `String(32)` PK | no | |
| `project_id` | FK `projects.id` | no | Indexed |
| `stage_code` | `VARCHAR(24)` | no | Check: 10 stage codes from lifecycle doc |
| `workstream` | `VARCHAR(16)` | no | Check: `engineering`, `software`, `shared`; default `software` |
| `visit_no` | Integer | no | Unique `(project_id, stage_code, workstream, visit_no)` |
| `status` | `VARCHAR(16)` | no | Check: `planned`, `active`, `gate_pending`, `passed`, `returned`, `blocked`, `cancelled` |
| `entered_via_transition_id` | `String(32)` | yes | Indexed transition ID, validated by code; no FK, to avoid a circular insert with `stage_transitions.to_visit_id` and SQLite batch problems |
| `entered_at` | DateTime(tz) | no | Default `now()` |
| `exited_at` | DateTime(tz) | yes | Set when terminal |
| `created_by` | `VARCHAR(40)` | no | `system`, `human:<session>`, or role id for server-created visits |

Indexes: `(project_id, status)`, `(project_id, stage_code)`.

#### `stage_transitions`

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | `String(32)` PK | no | |
| `project_id` | FK `projects.id` | no | Indexed |
| `from_visit_id` | FK `stage_visits.id` | yes | Null for initial entry |
| `to_visit_id` | FK `stage_visits.id` | yes | Null only for cancellation/closeout without a new visit |
| `kind` | `VARCHAR(16)` | no | Check: `forward`, `return`, `rollback`, `reopen` |
| `trigger_type` | `VARCHAR(20)` | no | Check: `gate`, `qa_failure`, `incident`, `feedback`, `security`, `human`, `ops`, `initial` |
| `trigger_ref_type` | `VARCHAR(32)` | yes | Logical ref type, validated by code |
| `trigger_ref_id` | `String(32)` | yes | Record ID, test run, incident, etc. |
| `reason` | Text | no | Plain reason; required for `return`, `rollback`, `reopen` |
| `created_by` | `VARCHAR(40)` | no | Actor |
| `created_at` | DateTime(tz) | no | Append-only |

#### `stage_gate_results`

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | `String(32)` PK | no | |
| `project_id` | FK `projects.id` | no | Denormalized for queries |
| `stage_visit_id` | FK `stage_visits.id` | no | Indexed |
| `gate_code` | `VARCHAR(40)` | no | Code-defined gate identifier |
| `template_version` | `VARCHAR(20)` | no | Evaluator/template version |
| `outcome` | `VARCHAR(16)` | no | Check: `passed`, `failed`, `blocked`, `inconclusive`, `waived`, `not_evaluated` |
| `criteria` | JSON | no | List of `{id, label, required, status: met/not_met/failed/blocked/inconclusive/waived, evidence: [...pins], note}` |
| `pins` | JSON | no | Pinned artifact IDs+versions, requirement versions, commit SHA, build ID, test run IDs, approval IDs, policy version |
| `decided_by_type` | `VARCHAR(12)` | no | Check: `system`, `human` |
| `decided_by` | `VARCHAR(80)` | no | `system` or local session identifier/role name for human |
| `decision_reason` | Text | no | Required for human waiver or override of non-blocking note |
| `created_at` | DateTime(tz) | no | Append-only |

Index `(stage_visit_id, gate_code, created_at)`.

#### `requirements` and `requirement_versions`

`requirements` (logical identity and current pointer):

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | `String(32)` PK | no | |
| `project_id` | FK `projects.id` | no | |
| `key` | `VARCHAR(24)` | no | Example `REQ-001`; unique `(project_id, key)` |
| `kind` | `VARCHAR(20)` | no | `functional`, `nonfunctional`, `constraint`, `interface`, `compliance`, `data`, `security`, `usability` |
| `parent_id` | FK `requirements.id` | yes | Hierarchy |
| `priority` | `VARCHAR(8)` | no | `must`, `should`, `could`, `wont` |
| `status` | `VARCHAR(16)` | no | `proposed`, `approved`, `changed`, `retired`; only gate/human actions set `approved` |
| `current_version` | Integer | no | Default 1; must exist in versions |
| `created_at`, `updated_at` | DateTime(tz) | no | |

`requirement_versions` (immutable):

| Column | Type | Null | Notes |
|---|---|---|---|
| `requirement_id` | FK `requirements.id` | no | PK part |
| `version` | Integer | no | PK part; monotonic |
| `text` | Text | no | Requirement statement |
| `rationale` | Text | no | Why it exists |
| `fit_criterion` | Text | no | Measurable completion statement |
| `source_artifact_id` | FK `artifacts.id` | yes | If proposed by an agent |
| `created_by` | `VARCHAR(80)` | no | Agent/human |
| `created_at` | DateTime(tz) | no | Append-only |

#### `user_stories`, `acceptance_criteria`

`user_stories` stores immutable versions with a stable key:

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | `String(32)` PK | no | |
| `project_id` | FK `projects.id` | no | |
| `key` | `VARCHAR(24)` | no | `US-001` |
| `version` | Integer | no | Unique `(project_id, key, version)` |
| `persona`, `action`, `benefit` | Text | no | Story parts |
| `priority` | `VARCHAR(8)` | no | Same scale as requirements |
| `status` | `VARCHAR(16)` | no | `proposed`, `accepted`, `implemented`, `verified`, `deferred`, `rejected` |
| `requirement_id` | FK `requirements.id` | yes | Primary requirement; more links allowed via trace |
| `source_artifact_id` | FK `artifacts.id` | yes | |
| `created_by`, `created_at` | | no | |

`acceptance_criteria`:

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | `String(32)` PK | no | |
| `project_id` | FK `projects.id` | no | |
| `key` | `VARCHAR(24)` | no | `AC-001` |
| `version` | Integer | no | Unique `(project_id, key, version)` |
| `requirement_id` | FK `requirements.id` | yes | At least one of requirement/story required by check in code |
| `requirement_version` | Integer | yes | Exact version |
| `story_id` | FK `user_stories.id` | yes | Exact story version row |
| `given_text`, `when_text`, `then_text` | Text | yes | Or `statement` Text for non-scenario form |
| `statement` | Text | no | Explicit pass/fail criterion |
| `verification_method` | `VARCHAR(16)` | no | `automated_test`, `manual_test`, `analysis`, `demonstration`, `inspection` |
| `status` | `VARCHAR(16)` | no | `proposed`, `approved`, `verified`, `failed`, `retired` |
| `source_artifact_id` | FK `artifacts.id` | yes | |
| `created_by`, `created_at` | | no | |

#### `milestones`, `risks`, `architecture_decisions`

`milestones`: `id`, `project_id`, `key`, `name`, `description`, `stage_code` nullable, `due_date` nullable Date (only human-supplied), `status` check `planned/active/met/missed/cancelled`, `exit_criteria` JSON, `source_artifact_id` nullable, `created_at`, `updated_at`. Unique `(project_id, key)`.

`risks`: `id`, `project_id`, `key`, `title`, `description`, `category`, `likelihood` 1-5, `impact` 1-5, `score` Integer server-computed (`likelihood * impact`), `status` check `open/mitigated/accepted/closed`, `mitigation`, `owner_role` nullable, `reviewed_at` nullable, `source_artifact_id` nullable, `created_at`, `updated_at`. Unique `(project_id, key)`. Acceptance is a human action with `accepted_by`, `accepted_at`, and rationale; add those two columns rather than letting a model set `accepted`.

`architecture_decisions`: `id`, `project_id`, `key`, `title`, `status` check `proposed/accepted/rejected/superseded/deprecated`, `supersedes_id` FK self nullable, `context`, `decision`, `consequences`, `version`, `decided_by` nullable (human/reviewer id; null while proposed), `decided_at` nullable, `source_artifact_id` nullable, `created_at`. Unique `(project_id, key, version)`. Existing `decisions` table is **not** reused or renamed: it is an approval record tied to one artifact version.

#### `artifact_links`, `trace_links`, `verification_evidence`

`artifact_links`: `id`, `project_id`, `artifact_id` FK `artifacts.id`, `entity_type` `VARCHAR(32)`, `entity_id` `String(32)`, `entity_version` Integer nullable, `role` check `spec/output/input/evidence/approval/supersedes/derived_from`, `created_at`. Unique `(artifact_id, entity_type, entity_id, entity_version, role)` with null-safe handling in code. Indexes on both sides.

`trace_links`:

| Column | Type | Null | Notes |
|---|---|---|---|
| `id` | `String(32)` PK | no | |
| `project_id` | FK `projects.id` | no | |
| `from_type`, `to_type` | `VARCHAR(32)` | no | Code-enumerated node types |
| `from_id`, `to_id` | `String(32)` | no | Logical or version-row IDs |
| `from_version`, `to_version` | Integer | yes | Required for versioned nodes in evidence links |
| `link_type` | `VARCHAR(20)` | no | Code enum: `derives_from`, `satisfies`, `verifies`, `implements`, `includes`, `deploys`, `observes`, `resolves`, `duplicates`, `affects`, `supersedes` |
| `evidence_artifact_id` | FK `artifacts.id` | yes | Optional supporting artifact |
| `created_by` | `VARCHAR(80)` | no | Human or server process; models propose via materializer |
| `created_at` | DateTime(tz) | no | |
| `retired_at`, `retired_reason` | DateTime(tz), Text | yes | Soft retirement; never hard-delete |

Indexes: `(project_id, from_type, from_id)`, `(project_id, to_type, to_id)`, `(link_type)`. Active-link uniqueness enforced in service code, because SQLite treats NULLs as distinct in unique indexes.

`verification_evidence`: `id` Integer PK, `project_id`, `artifact_id` nullable FK, `subject_type`/`subject_id`/`subject_version` nullable for evidence attached to records, `kind` check (`static_check`, `compile`, `unit_test`, `integration_test`, `e2e_test`, `security_check`, `performance_test`, `manual_check`, `deployment_check`, `health_observation`, `review`), `status` check six test/evidence states (`not_executed`, `passed`, `failed`, `skipped`, `blocked`, `inconclusive`), `tool`, `tool_version`, `environment`, `subject_digest` (commit/build/artifact hash), `command_digest`, `log_ref`, `result_ref`, `recorded_by`, `created_at`. Append-only. Artifact state projection reads evidence rows plus code results; it never mutates evidence.

### 6.6 Assurance and delivery tables (proposed migration 0012)

#### `test_plans`, `test_cases`, `test_runs`, `test_results`

`test_plans`: `id`, `project_id`, `key`, `version`, `scope`, `strategy`, `environment`, `entry_criteria` JSON, `exit_criteria` JSON, `status` check `draft/approved/active/closed`, `source_artifact_id` nullable, `created_by`, `created_at`. Unique `(project_id, key, version)`. Only a human/gate approval changes `draft` to `approved`.

`test_cases`: `id`, `project_id`, `plan_id` FK, `key`, `version`, `title`, `type` check (`unit`, `integration`, `e2e`, `regression`, `security`, `performance`, `accessibility`, `manual`, `uat`, `smoke`, `contract`), `priority`, `preconditions` Text, `steps` JSON, `expected` Text, `automation` check (`automated`, `manual`, `to_automate`), `status` check `active/retired`, `source_artifact_id` nullable, `created_by`, `created_at`. Unique `(project_id, key, version)`. Requirement coverage is via trace links to exact requirement versions.

`test_runs`: `id`, `project_id`, `plan_id` FK, `build_id` nullable FK `builds.id`, `commit_sha` nullable `VARCHAR(64)`, `environment` `VARCHAR(80)`, `trigger` (`local`, `ci_local`, `ci_remote_import`, `manual`, `scheduled`), `execution_mode` check (`local_sandbox`, `ci_local`, `ci_remote_read_only`, `manual`), `runner`, `tool_version`, `status` check (`not_executed`, `running`, `completed`, `aborted`), `started_at`, `finished_at`, `summary` JSON (counts derived), `log_ref`, `recorded_by`, `created_at`. Index `(project_id, commit_sha, created_at)`.

`test_results`: `id` Integer PK, `run_id` FK, `case_id` nullable FK `test_cases.id`, `case_key`, `case_version` nullable, `status` check exactly six states (`not_executed/passed/failed/skipped/blocked/inconclusive`), `expected`, `actual`, `duration_ms` nullable, `log_ref`, `evidence_id` nullable FK `verification_evidence.id`, `source` check `runner/manual/import`, `updated_at`, `created_at`. Unique `(run_id, case_key)`. At run creation, every planned case gets a `not_executed` row. Results are updated by runner code or manual entry; no agent tool exposes this update.

#### `builds`, `releases`, `release_promotions`

`builds`: `id`, `project_id`, `build_number` Integer, `commit_sha` `VARCHAR(64)`, `branch`, `source` check `local/ci_local/ci_remote_import`, `status` check `not_executed/running/passed/failed/cancelled`, `toolchain` JSON `{name: version}`, `artifacts` JSON list `{name, sha256, size_bytes}`, `ci_run_id` nullable FK, `started_at`, `finished_at`, `log_ref`, `created_by`, `created_by_task_id` nullable FK `engineering_tasks.id`, `created_at`. Unique `(project_id, build_number)`. A build `passed` means the build command succeeded, not tests.

`releases`: `id`, `project_id`, `version` `VARCHAR(40)`, `build_id` FK `builds.id`, `initial_channel` `VARCHAR(8)` default `dev` check five channels, `status` check `draft/active/revoked/superseded`, `release_notes_artifact_id` nullable FK `artifacts.id`, `created_by`, `created_at`. Unique `(project_id, version)`. Releases are immutable except status changes through promotion/revocation actions. Current channel is the latest granted promotion, else `initial_channel`.

`release_promotions`: `id`, `project_id`, `release_id` FK, `from_channel` nullable, `to_channel` check five channels, `outcome` check `granted/denied`, `gate_result` JSON (criteria snapshot, stale flags, pinned evidence), `approval_id` nullable FK `operation_approvals.id` (for `stable_release` where required), `decided_by_type` (`system/human`), `decided_by`, `reason`, `created_at`. Append-only. Promotion to lower/equal channel is refused; revocation is a separate revocation event/table or `releases.status` plus audit and transition; implement as `release_events` if revocation volume grows. Proposed minimum: `releases.status` transition plus audit and mandatory reason in action endpoint, no silent status PATCH.

#### `environments`, `environment_policies`, `deployments`, `operation_approvals`

`environments`: `id`, `project_id`, `key` slug, `name`, `kind` check `local/ci/staging/production` (immutable), `description`, `data_classification` nullable, `owner_role` nullable, `created_by`, `created_at`. Unique `(project_id, key)`. No secret values.

`environment_policies`: `id`, `environment_id` FK, `version` Integer, `policy` JSON `{allow_automatic_deploy, allowed_channels, max_auto_deploys_per_day, require_ci_pass, forbid_production_data, forbid_production_credentials, allowed_step_kinds, expires_at}`, `created_by` human, `created_at`. Unique `(environment_id, version)`. Append-only. Server default with no row is deny.

`operation_approvals`: `id`, `project_id`, `operation_kind` check `production_deploy/stable_release/destructive_operation/data_mutation/secret_use/external_publish`, `target_type`, `target_id`, `environment_id` nullable FK, `request_payload` JSON (non-secret target facts: release, build hash, deployment plan hash, migration digest, backup ref), `payload_hash` `VARCHAR(64)`, `constraints` JSON, `requested_by_type` (`human/system_role`), `requested_by`, `requested_at`, `expires_at`, `status` check `pending/approved/rejected/void/consumed/expired`, `decided_by_human` nullable `VARCHAR(80)`, `decided_at`, `consumed_at`, `reason`, `typed_confirmation` JSON (project name/target confirmed; no secrets). Only API human decision can set `approved`. Atomic update from `pending/approved` to `consumed` with expiry check, modeled after `physical_approvals._move`.

`deployments`: `id`, `project_id`, `environment_id` FK, `release_id` FK, `build_id` FK, `status` check `planned/awaiting_approval/approved/deploying/deployed/failed/rolled_back/cancelled/blocked/interrupted`, `strategy` nullable, `requested_by`, `policy_id` nullable FK `environment_policies.id` (only for automatic staging), `approval_id` nullable FK `operation_approvals.id` (required for production and for any destructive step), `previous_deployment_id` nullable self FK, `rollback_of_deployment_id` nullable self FK, `version_before`, `version_after`, `plan_artifact_id` nullable FK `artifacts.id`, `execution_mode` check `recorded_by_human/executor`, `started_at`, `finished_at`, `summary` JSON, `log_ref`, `created_at`. Index `(project_id, environment_id, created_at)`. Separate `deployment_steps` may be added when executors exist; first scope stores steps/summary in JSON and references the plan artifact.

#### `ci_runs`

`id`, `project_id`, `provider` check `github_actions/gitlab_ci/jenkins/woodpecker` (nullable for local-only run? Use `local` if running generated config; provider field nullable with check or add `local`), `pipeline_path`, `config_sha256`, `commit_sha`, `event`, `execution_mode` check `analysis/local_sandbox/remote_read_only/remote_execute` (remote_execute disabled in first scope), `trust_level` check `trusted/untrusted/fork/unknown`, `status` check `not_executed/queued/running/passed/failed/cancelled/blocked/inconclusive`, `jobs` JSON list summaries `{name, status, duration_ms}`, `build_id` nullable FK, `summary`, `log_ref`, `started_at`, `finished_at`, `created_at`. Index `(project_id, commit_sha)`.

### 6.7 Operations and feedback tables (proposed migration 0013)

#### `issues`

`id`, `project_id`, `key` (`ISS-001`), `title`, `description`, `kind` check `bug/feature/security/incident/docs/task/question`, `severity` check `blocker/critical/major/minor/trivial`, `priority` check `P0/P1/P2/P3`, `status` check `new/triaged/in_progress/fixed/verified/closed/wont_fix/duplicate`, `source_feedback_id` nullable FK, `requirement_id` nullable, `release_id` nullable (affected/found in), `found_stage_code` nullable, `commit_found` nullable, `fix_commit` nullable, `duplicate_of_id` nullable self FK, `created_by`, `created_at`, `updated_at`, `verified_at` nullable. Unique `(project_id, key)`. `verified`/`closed` require linked passing test or human verification with note; model cannot set.

#### `feedback`

`id`, `project_id`, `external_ref` nullable, `source` check `user/support/monitoring/review/survey/incident/internal`, `summary`, `details` Text (redacted, minimal personal data), `classification` nullable check `bug/feature_request/question/praise/complaint/compliance/security/other`, `priority` nullable, `status` check `new/triaged/linked/deferred/rejected/closed`, `related_release_id` nullable FK, `related_deployment_id` nullable FK, `received_at`, `triaged_at`, `triaged_by`, `created_at`. Index `(project_id, status)`.

#### `change_requests` and `change_sets`

`change_requests`: `id`, `project_id`, `key`, `title`, `description`, `rationale`, `kind` check `feature/bugfix/refactor/security/performance/docs/config/chore`, `risk_level` check `low/medium/high/critical`, `status` check `proposed/approved/in_progress/implemented/verified/rejected/withdrawn`, `source_type` nullable (`issue/feedback/requirement/review`), `source_id` nullable, `target_requirement_id` nullable, `target_release_id` nullable, `created_by`, `created_at`, `updated_at`. Unique `(project_id, key)`. `approved` is human/authorized gate action.

`change_sets`: `id`, `project_id`, `change_request_id` FK, `commit_sha`, `parent_sha` nullable, `branch`, `author`, `message`, `files_changed` JSON list of paths and change kinds, `stats` JSON, `created_at`. Unique `(project_id, commit_sha, change_request_id)`. Linked to requirements/tests by `trace_links` (e.g., test result verifies change request; change set implements change request).

#### `operational_checks` and `incidents`

`operational_checks`: `id` Integer PK, `project_id`, `environment_id` FK, `deployment_id` nullable FK, `check_key`, `status` check six states, `source` check `human/runner/ci/import`, `observed_at`, `summary`, `metrics` JSON, `log_ref`, `recorded_by`, `created_at`. Append-only. Index `(environment_id, check_key, observed_at)`.

`incidents`: `id`, `project_id`, `environment_id` nullable FK, `deployment_id` nullable FK, `key`, `title`, `severity` check `S1/S2/S3/S4`, `status` check `open/mitigated/resolved/closed`, `detected_at`, `detected_by`, `mitigated_at`, `resolved_at`, `summary`, `root_cause`, `corrective_issue_id` nullable FK `issues.id`, `postmortem_artifact_id` nullable FK `artifacts.id`, `created_at`, `updated_at`. Unique `(project_id, key)`. Human changes incident status; agents draft summaries/mitigations.

### 6.8 Additive columns on existing tables

| Table | New column | Type | Default | Purpose |
|---|---|---|---|---|
| `projects` | `lifecycle_type` | `VARCHAR(16)` | `'engineering'` | Lifecycle profile |
| `projects` | `project_type` | `VARCHAR(32)` | null | SDLC type |
| `engineering_tasks` | `role_id` | `VARCHAR(40)` | null | Role definition id; existing tasks null |
| `engineering_tasks` | `stage_visit_id` | FK `stage_visits.id` | null | Stage binding for SDLC tasks |
| `engineering_tasks` | `workstream` | `VARCHAR(16)` | null | `engineering/software/shared` when bound |
| `engineering_tasks` | `change_request_id` | FK `change_requests.id` | null | Change scope link |
| `task_dependencies` | `kind` | `VARCHAR(16)` | `'technical'` | `technical/interface/verification/release`; scheduler still uses edge |
| `audit_logs` | `entity_type`, `entity_id` | `VARCHAR(32)`, `String(32)` | null | Structured event links; existing rows null |
| `audit_logs` | `actor_type`, `actor_id` | `VARCHAR(12)`, `VARCHAR(80)` | null | `system/human/agent`; optional backfill |

No columns removed. No enum narrowed. Existing `decisions`, `physical_approvals`, `artifacts`, `bench_results`, `code_programs`, `sandbox_runs`, `knowledge_*`, `model_configurations`, `ai_calls`, and `audit_logs` keep their current behavior. `artifacts.state` stays `String(32)`; new states need no schema change because there is no check constraint on it.

### 6.9 Index and query notes

- Requirements by project/status; acceptance criteria by requirement/version; trace links both directions; active test results by run; latest test run per commit/build; release by project/version; deployment by environment/time; pending operation approvals by project/expiry; pending visits by project/status.
- SQLite writes are serialized. Keep transactions short: model calls and tool/build executions run outside DB transactions, matching existing `core.py`. Gate evaluation performs read queries in one snapshot transaction and appends a result in a short write transaction.
- JSON is used for structured criteria/summaries, not as the only place status lives. Statuses queried by gates are columns.
- No triggers for business logic. Server services validate transitions; migrations add constraints where SQLite supports them. Strict checks remain in code plus tests.
- Large logs/binaries: store under project `logs/` or build/export folder, with SHA-256 and path reference in DB. Apply size caps and text-file checks already used by `projects.py`; add explicit artifact/binary storage rules before handling large packages.

---

## 7. Migration and backward compatibility

### 7.1 Migration sequence

Current Alembic head is `0010`. Proposed migrations, none written yet:

| Revision | Down revision | Contents |
|---|---|---|
| `0011_sdlc_lifecycle` | `0010` | Add `projects.lifecycle_type`, `projects.project_type`; create `stage_visits`, `stage_transitions`, `stage_gate_results`, `requirements`, `requirement_versions`, `user_stories`, `acceptance_criteria`, `milestones`, `risks`, `architecture_decisions`, `artifact_links`, `trace_links`, `verification_evidence`; add nullable lifecycle task columns and `task_dependencies.kind`; add nullable audit entity/actor columns |
| `0012_sdlc_delivery` | `0011` | Create in dependency order: `environments`, `environment_policies`, `operation_approvals`, `test_plans`, `test_cases`, `ci_runs`, `builds`, `test_runs`, `test_results`, `releases`, `release_promotions`, `deployments`. Parents come before children (`ci_runs` before `builds.ci_run_id`; `builds` before `test_runs.build_id` and `releases`; approvals/policies before deployments) |
| `0013_sdlc_feedback` | `0012` | Create `feedback`, `issues`, `change_requests`, `change_sets`, `operational_checks`, `incidents`; `engineering_tasks.change_request_id` FK added with batch alter. `feedback` precedes `issues.source_feedback_id`; `issues` precedes `incidents.corrective_issue_id` |

If the team prefers fewer migrations, 0011-0013 can ship as three PRs but must stay ordered. Do not edit any migration 0001-0010.

### 7.2 SQLite-safe operations

- Adding nullable columns: `op.add_column` is simple; for non-null columns use `server_default` matching model defaults (`'engineering'`, `'technical'`).
- Adding check constraints or foreign keys to existing tables on SQLite requires `op.batch_alter_table(...)` (`with op.batch_alter_table('projects') as batch: ...`), which recreates the table. Test upgrade and downgrade on a copy of a 0010 database with real rows, including projects, tasks, artifacts, decisions, approvals, and logs.
- SQLite foreign keys are enabled per connection (`PRAGMA foreign_keys=ON` already in `db.py`). Batch table recreation must preserve all existing indexes and constraints. Verify with `PRAGMA foreign_key_check` and schema comparison.
- New tables with composite primary keys and self-FKs follow existing patterns. For `stage_visits.entered_via_transition_id`, omit the FK and keep an indexed string validated in code. This avoids a circular insert with `stage_transitions.to_visit_id` and avoids SQLite batch complications. Create the transition and visit in one transaction; fill the transition's `from_visit_id`/`to_visit_id` and the new visit's `entered_via_transition_id` before commit. State this before implementing.
- `ALTER TABLE ... ADD COLUMN` with a non-constant default is restricted in SQLite; all proposed defaults are constants or null.
- Do not rename existing tables or columns. Do not change `artifacts`, `decisions`, or `physical_approvals` semantics.

### 7.3 Backfill

1. Add `projects.lifecycle_type` with server default `'engineering'`, `project_type` null. Every existing row is valid.
2. Add `task_dependencies.kind` default `'technical'`. Existing edges unchanged.
3. Add nullable task/audit columns. Existing rows null.
4. Do not synthesize stage visits, requirements, tests, or releases for existing projects. They remain engineering projects using existing phases. A UI can show "engineering lifecycle: existing phases" from `Project.status`.
5. Existing artifact state strings remain valid. No artifact rows are rewritten. `verification_evidence` starts empty. A future backfill may derive evidence rows from existing run tables only where provenance is exact; not part of first migration.
6. Existing JSON plan requirements stay inside `EngineeringPlan` for old projects. Software projects use the new requirements tables. A read-only adapter may display old plan requirements in a new tab, but it must label them as plan content, not normalized requirements.
7. Run `alembic upgrade head` at startup as existing architecture does. Take the documented backup of `data/dagsmith.db` first; startup migration failure must leave the old database usable.

### 7.4 Downgrade behavior

- Downgrades drop new tables and additive columns, losing new lifecycle data by design. They must not modify existing project/artifact/task rows beyond dropping added columns/defaults.
- `0013 -> 0012 -> 0011 -> 0010` must work on an empty new schema and on a migrated fixture. Existing rows must survive rollback to 0010 as valid engineering data.
- No automatic downgrade in production or as part of rollback. Deployment rollback reverts application code, not database schema destructively. Destructive schema changes require human approval and backup, as described in lifecycle doc Section 8.4.

### 7.5 Compatibility rules

- Existing tables keep their names and existing columns keep types/nullability/semantics.
- Existing `ProjectOut`, `TaskOut`, `ArtifactOut`, and `/api/work` shapes remain. Adding optional fields is allowed only in a way older clients ignore; otherwise deliver new fields through new lifecycle endpoints.
- New `Project` creation payload fields (`lifecycle_type`, `project_type`) are optional. Omitted means `engineering` + null, identical to today.
- `PATCH /api/projects/{id}` may set lifecycle/type only while no lifecycle task has run. Existing patch behavior for name/description/status remains; lifecycle fields are validated separately and cannot be changed by model/tool.
- Existing `Agent` dataclass stays backward compatible: new `RoleDef` and optional agent metadata are additive; `Agent.output`, `inputs`, `uses`, `gate`, and `run` keep their current meanings.
- Existing `SafetyClass` values keep exact strings. New classes are additive; `NEEDS_APPROVAL` and `authorize` rules are extended in code with tests. Existing `physical_approvals` cannot authorize new software operation classes; separate redemption path.
- Existing state labels keep their meanings. New states are additional vocabulary, not reinterpretations of `compiled`, `static_checked`, or `audited_on_paper`.

### 7.6 Test plan for the migration and core

- `test_platform.py` style model/migration parity test must include all new tables/columns/constraints.
- Upgrade fixture from a 0010 database populated with project, tasks, dependencies, artifact versions, decision, physical approval, audit rows; assert row counts and key values unchanged.
- Constraint tests: invalid `lifecycle_type`, invalid `project_type`, software/hybrid missing type, duplicate requirement key, duplicate artifact/version, duplicate test case per run, invalid test status, invalid channel.
- API compatibility tests: old project create/get/patch/plan/cancel/retry/redo still pass unchanged.
- Safety tests: agent/model code paths cannot call operation approval decision; no agent exposes deploy/mark-verified tools; voice/assistant cannot mutate lifecycle state.
- Regression tests for existing engineering suite; new software lifecycle tests build on the same `TestClient` fixtures.

---

## 8. Proposed API surface

All routes sit under existing `/api` with the current local token dependency. Existing routes are unchanged. Proposed routes below are not implemented. Action endpoints return `409`/`422` for invalid transitions, gate failures, stale evidence, or missing policy, following existing `core.Conflict` -> `409` pattern. Asynchronous work returns `202` like existing plan/decision routes. Nothing in a request body can set a computed status directly.

### 8.1 Projects and lifecycle

| Method | Path | Purpose | Notes |
|---|---|---|---|
| POST | `/api/projects` | Create project | Optional `lifecycle_type`, `project_type`; omitted = engineering |
| PATCH | `/api/projects/{project_id}` | Edit draft/project fields | Lifecycle/type change only before first lifecycle task; validates 13 types |
| GET | `/api/projects/{project_id}/lifecycle` | Read lifecycle read model | Stage visits, active visits, next actions, waits, stale flags, linked releases |
| POST | `/api/projects/{project_id}/stage-visits` | Enter initial or new stage | Server creates visit/transition; validates allowed entry |
| POST | `/api/stage-visits/{visit_id}/transition` | Forward/return/rollback/reopen | Body: `kind`, target stage/visit, reason, trigger ref; server checks gate or human permission |
| POST | `/api/stage-visits/{visit_id}/evaluate` | Recompute gate | Deterministic evaluator; appends gate row; no body-controlled outcome |
| GET | `/api/stage-visits/{visit_id}/gates` | Gate history | Latest plus prior rows, stale indicators, pins |
| POST | `/api/stage-gates/{gate_result_id}/sign-off` | Human sign-off or allowed waiver | Human API only; body: decision, reason, typed confirmation where needed; forbidden kinds refused |

### 8.2 Requirements, architecture, planning

| Method | Path | Purpose |
|---|---|---|
| GET/POST | `/api/projects/{project_id}/requirements` | List/current baseline; create requirement with version 1 |
| GET | `/api/requirements/{requirement_id}/versions` | Version history |
| POST | `/api/requirements/{requirement_id}/versions` | Append new version, rationale required |
| GET/POST | `/api/projects/{project_id}/stories` | List/create user story versions |
| GET/POST | `/api/projects/{project_id}/acceptance-criteria` | List/create criteria linked to exact requirement/story version |
| GET/POST | `/api/projects/{project_id}/risks` | Risk register; create/update mitigation |
| POST | `/api/risks/{risk_id}/accept` | Human risk acceptance with rationale |
| GET/POST | `/api/projects/{project_id}/milestones` | Milestones; dates only human-supplied |
| GET/POST | `/api/projects/{project_id}/architecture-decisions` | Proposal of ADR only; acceptance via `/api/architecture-decisions/{id}/decide` by human or delegated reviewer |
| POST | `/api/architecture-decisions/{id}/decide` | Accept/reject/supersede decision; records decider |

Avoid reusing `/api/artifacts/{artifact_id}/decision` for ADR acceptance; that route is the existing human approval of an artifact version. ADR status is its own record.

### 8.3 Tests and evidence

| Method | Path | Purpose |
|---|---|---|
| GET/POST | `/api/projects/{project_id}/test-plans` | List/create plan drafts; approve via action or gate |
| POST | `/api/test-plans/{plan_id}/approve` | Human/gate approval of plan version |
| GET/POST | `/api/projects/{project_id}/test-cases` | List/create cases with exact req links |
| GET | `/api/projects/{project_id}/test-runs` | List runs and result counts |
| GET | `/api/test-runs/{run_id}` | Run + per-case six-state results + evidence refs |
| POST | `/api/projects/{project_id}/test-runs/manual` | Human records manual run/results; `source=manual`, attributed |
| POST | `/api/internal/test-runs` | Server-internal runner import/update; not exposed as an agent tool; still requires local token if HTTP is used |
| GET/POST | `/api/projects/{project_id}/evidence` | List evidence; write through runner or manual-check endpoint only |

Manual test results cannot claim `source=runner`. The API sets source based on endpoint and authenticated execution path; request cannot spoof it. Internal endpoints should ideally be service calls, not public HTTP routes; if HTTP, they are separated from agent tool registration and audited as system actions.

### 8.4 Builds, releases, CI

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/projects/{project_id}/builds` | Build history, hashes, commit, toolchain |
| GET | `/api/projects/{project_id}/releases` | Releases, current channel, promotions, revocation |
| POST | `/api/projects/{project_id}/releases` | Create draft from passing build; no channel jump |
| POST | `/api/releases/{release_id}/promote` | Request promotion to next allowed channel; body target channel + optional approval id; server gate evaluates; stable requires human/policy approval |
| POST | `/api/releases/{release_id}/revoke` | Human reason + confirmation; append event; no deletion |
| GET/POST | `/api/projects/{project_id}/ci/runs` | List/import CI runs; read-only import only |
| POST | `/api/projects/{project_id}/ci/assess` | Assess provider workflow files; analysis, no execution unless local adapter policy allows |
| GET | `/api/projects/{project_id}/builds/{build_id}/artifacts` | Artifact manifest/checksums; download through safe file route |

### 8.5 Environments, deployments, approvals

| Method | Path | Purpose |
|---|---|---|
| GET/POST | `/api/projects/{project_id}/environments` | Inventory; `kind` immutable after create |
| POST | `/api/environments/{environment_id}/policies` | Human creates new policy version; default deny if absent |
| POST | `/api/environments/{environment_id}/policies/{version}/revoke` | Human revokes future automatic staging |
| GET/POST | `/api/projects/{project_id}/deployments` | List/create deployment request for staging or production |
| POST | `/api/deployments/{deployment_id}/request-approval` | Creates pending operation approval bound to exact hashes/target; allowed only after gate precheck |
| POST | `/api/deployments/{deployment_id}/start` | Starts only if staging policy valid or consumed-eligible approval exists; first scope records manual start |
| POST | `/api/deployments/{deployment_id}/record-result` | Records human-observed result/evidence; cannot set verified without checks |
| POST | `/api/deployments/{deployment_id}/rollback-request` | New deployment/approval for previous verified release; never auto-deletes data |
| GET | `/api/operation-approvals?status=pending` | Human approval inbox; includes target facts, expiry, risks |
| GET | `/api/operation-approvals/{id}` | Approval detail with hash and constraints; no secrets |
| POST | `/api/operation-approvals/{id}/approve` | Human-only; typed confirmation; atomic; forbidden to agents/voice |
| POST | `/api/operation-approvals/{id}/reject` | Human-only |
| POST | `/api/operation-approvals/{id}/void` | Human/system invalidation on target change; never resurrected |

### 8.6 Operations, feedback, traceability

| Method | Path | Purpose |
|---|---|---|
| GET/POST | `/api/projects/{project_id}/operational-checks` | List/record health observations with source and time |
| GET/POST | `/api/projects/{project_id}/incidents` | List/create incident; status actions human-only |
| POST | `/api/incidents/{incident_id}/status` | Human updates status with reason; agent writes drafts as artifacts |
| GET/POST | `/api/projects/{project_id}/feedback` | List/create triaged feedback; bulk import endpoint later |
| POST | `/api/feedback/{feedback_id}/triage` | Classify/link; human or requirement role task action performing triage (status changes still server-validated) |
| GET/POST | `/api/projects/{project_id}/issues` | List/create issues |
| POST | `/api/issues/{issue_id}/status` | Validated transitions; `verified` needs evidence or human note |
| GET/POST | `/api/projects/{project_id}/change-requests` | List/create change proposals |
| POST | `/api/change-requests/{id}/decide` | Human scope approval/rejection |
| GET/POST | `/api/projects/{project_id}/trace-links` | Query/create validated links |
| POST | `/api/trace-links/{id}/retire` | Soft-retire with reason |
| GET | `/api/projects/{project_id}/traceability` | Coverage, missing links, impact view for artifact/requirement/release |

**Read-only aggregate:** add `GET /api/projects/{project_id}/delivery` if the UI needs one polled payload. Do not bloat `/api/work` with large lists. `/api/work` may gain optional summary counts while keeping existing keys.

---

## 9. UI integration

### 9.1 Project Workspace tabs (proposed)

| Hash route | Tab | First-scope content |
|---|---|---|
| `#/projects/<id>/lifecycle` | Lifecycle | Stage timeline with visits, guards, gate criteria, stale flags, next allowed actions; return/reopen dialog with reason |
| `#/projects/<id>/requirements` | Requirements | Requirement versions, stories, acceptance criteria, risks, milestones, ADRs, coverage badges, baseline sign-off |
| `#/projects/<id>/architecture` | Architecture | Architecture artifacts, ADR decisions, data model, interfaces, threat model |
| `#/projects/<id>/quality` | Quality | Test plans/cases/runs, six-state results, evidence links, defect list, security/performance reports, QA gate |
| `#/projects/<id>/delivery` | Delivery | Builds, releases, channel history, promotion gates, environments, deployments, CI runs, pending policies |
| `#/projects/<id>/operations` | Operations | Health checks, incidents, runbook links, operational readiness gate |
| `#/projects/<id>/traceability` | Traceability | Requirement coverage, stale evidence, end-to-end chain browser, impact report |

Existing ProjectWorkspace tabs remain. Tabs show an "Empty / not supported for this lifecycle" state for engineering or software as appropriate, never fake data.

### 9.2 Safety Center

Two separate sections:

1. **Physical approvals** (built): unchanged checklist, port/board binding, 10-minute expiry, typed project name.
2. **Software operations approvals** (proposed): production deployments, destructive operations, data mutations. Shows exact release, build hash, environment, plan digest, expiry, target confirmation input, and an explicit warning that data operations are not automatically reversible. No "approve all" button.

### 9.3 UI state contract

- Buttons are tied to server-allowed actions returned by the read model. Hidden/disabled when the server would refuse. Disabling in UI is not security; server enforces.
- Gate panel shows each criterion with state `met`, `not met`, `failed`, `blocked`, `inconclusive`, `waived`, or `pending human sign-off`. No aggregate "verified" label unless the gate definition says the stage passed and the exact pinned inputs are current.
- Evidence chips link to the artifact, commit, build, test run, approval, or audit row. Stale evidence is labelled with what changed.
- Human-only actions state who will be recorded and what becomes irreversible. Destructive approvals require typed confirmation including project name and environment key.
- Data tables paginate or filter server-side when large. First scope can show summary plus detail.

---

## 10. Security, safety, and failure behavior

### 10.1 New safety classes (proposed, additive code enum)

| Class | Used for | Approval rule |
|---|---|---|
| `EXTERNAL_READ` | Read-only fetch of repository/CI metadata, package metadata, docs | No approval; network allow-list, no credentials in prompts, content untrusted |
| `DEPLOYMENT_STAGING` | Staging deployment adapter | Allowed only with valid explicit staging policy; otherwise needs human operation approval |
| `DEPLOYMENT_PRODUCTION` | Production deployment adapter or production operation | Always explicit one-time human approval; no automatic path; refused if executor absent |
| `DATA_MUTATION` | Non-destructive but state-changing production data operation | Always explicit human approval |
| `DESTRUCTIVE_OPERATION` | Delete/drop/truncate/bulk-remove live infrastructure or data | Always explicit human approval, separate from deployment approval; never automatic |
| `SECRET_USE` | Adapter uses a stored credential to act externally | Human approval where action is external write; scoped broker, no value in model context |
| `EXTERNAL_WRITE` | Publish, push, open PR on remote, call external side-effecting API | Explicit human approval or a separately approved narrow policy; first scope no automatic remote writes |

Existing classes stay. `POWER_CONTROL` and `HIGH_RISK_OPERATION` remain refused. `authorize` in `safety.py` is extended in code with tests; existing command checks (`touches_board`, PlatformIO allow-list) stay. New adapters must not pass software operations through an existing non-approval class. Physical board-touch detection remains mandatory.

### 10.2 Secret boundary

- Agents and models never receive credential values. They see credential names/scopes and whether a capability is configured.
- CI/deployment adapter code fetches secrets at execution time from the OS keychain or external runner, injects them into the child process environment only for that step, and redacts output before storage using existing redaction rules plus adapter-specific patterns.
- No secrets in artifacts, project files, Git commits, test results, deployment records, approval payloads, prompts, or audit detail.
- A secret value pasted into chat/project text is treated as exposed. The UI should warn and let a human rotate; Dagsmith does not auto-rotate or auto-call external services.
- `secret_use` approval records the target and scope, not the value.

### 10.3 Failure and crash semantics

| Failure | Behavior |
|---|---|
| Server restarts during agent task | Existing `recover()` marks task failed/interrupted, waits for human; no auto-resume |
| Server restarts during build/test in sandbox | Container/process job is terminated by OS job object or Docker cleanup; run left `running` is reconciled to `blocked`/`interrupted` on startup; never assumed passed |
| Server restarts during staging deployment | Deployment left `deploying` becomes `interrupted`; no auto-retry. Human checks actual target state, then records result or starts new approved attempt |
| Server restarts during production deployment | Same. Approval was consumed at start and cannot be reused; new attempt needs new approval after state reconciliation |
| Gate evaluation crashes | No gate row or a `blocked` evaluation row; prior gate history unchanged; stage does not advance |
| Model provider unavailable | Existing retry/fallback/health behavior; task fails/waits; no fabricated evidence |
| Missing Docker/toolchain | `blocked` with missing tool/ability; no unsandboxed fallback |
| SQLite lock/timeout | Existing provider/DB error handling; short transactions; CLI user retries; no partial state transitions (one transaction per transition) |
| Project archived | No new tasks, visits, deployments. Existing read history stays. Archived project cannot be deployed |
| Clock/expiry | All approvals compare UTC; expiry checked on decision and consumption; expired cannot be revived |

### 10.4 Threat notes specific to software lifecycle

- **Prompt injection in repo content:** source comments, README files, issues, tests, logs, and workflow files may instruct the model to skip tests, reveal secrets, or approve. They are data. Tool selection and gate logic are server-side. See agent doc.
- **Malicious tests/build scripts:** running `npm test` or `pytest` can execute arbitrary repo code. Run only in sandbox/clean low-privilege workspace with network off or restricted, no host credentials, resource limits, and no shared caches across trust boundaries. Build scripts are not trusted because they are in the repo.
- **Dependency confusion / typosquatting / install scripts:** dependency installs are external writes/network reads and package execution. First scope forbids agent-triggered installs; a human prepares dependencies or approves a locked install in an isolated sandbox. Lockfile and registry/source are recorded.
- **CI workflow injection:** untrusted PR code must never receive secrets or write tokens. Assessed workflows flag `pull_request_target` with checkout of PR head, expression interpolation in `run`, unpinned third-party actions/plugins, and secrets in fork-reachable jobs.
- **Pipeline plugins:** Jenkinsfiles and arbitrary plugin steps are code. Assessment is allowed; execution is refused until a safe adapter exists.
- **Staging is not a sandbox:** staging may be externally reachable. Policy must assert isolation, no production data/credentials, and limited scope. Dagsmith cannot verify an environment's true data contents.
- **Model-generated code backdoors:** independent review and tests reduce risk; they do not prove absence. High-risk or safety-critical code requires human review plus independent audit. No "secure" badge from one scan.
- **Denial of service on workstation:** resource governor, output caps, timeouts, and one heavy job at a time. Cancellation stops future work; child processes are killed through existing containment; external side effects already started are not magically reversed.

---

## 11. Implementation phases and definition of done

| Phase | Deliverable | Done when |
|---|---|---|
| 1 | Schema + read APIs + read-only UI tabs | Migrations upgrade/downgrade tested; 0010 fixture preserved; `/lifecycle`, `/requirements`, `/tests`, `/releases`, `/deployments` return real empty states; old suite passes |
| 2 | Stage engine + requirements/architecture records + trace links | Visit/transition/gate tests; stale detection; human-only sign-off; trace coverage queries; no model-writable status |
| 3 | Role registry + SDLC agent specs | Registry tests for 20 roles, runtime mapping, capabilities, outputs; gap tests; no unknown agent or type accepted |
| 4 | Evidence recording + CI assessment + local supported CI | Six-state tests; compile-only gate failure; four provider assessment fixtures; unsafe constructs refused; sandbox tests |
| 5 | Builds/releases/promotions | Immutable build/release tests; channel gate tests; promotion skip/downgrade refusal; hash mismatch refusal |
| 6 | Environments/policies/deployments/approvals | Default-deny staging test; one-time expiry/hash-bound production approval test; destructive separate approval test; no auto-delete path test; agent/voice cannot decide |
| 7 | Operations + feedback + trace UI | Incident/feedback/check tests; end-to-end trace test; coverage report; read-only assistant status intent |
| 8 | Hybrid | Cross-domain dependency and shared gate tests; stale interface propagation; physical approvals unchanged |

Every phase keeps the existing engineering test suite green and adds tests named in `registry.py` skills where relevant. New claims in registry must cite tests that exist and pass. Proposed features never show as available in the UI before their phase ships.

---

## 12. Explicitly not built and not claimed

- No lifecycle schema, stage engine, gate evaluator, requirement/test/release/deployment records, CI adapter, or operation approval exists yet.
- No automatic production deployment or infrastructure mutation is designed for first implementation; only record-and-approve flow and later adapter boundary.
- No destructive data or infrastructure action may be automated at any phase described here.
- No multi-user RBAC, SSO, organization tenancy, or cryptographically tamper-proof audit.
- No vector memory, autonomous self-modifying prompts, or hidden agent memory.
- No claim that tests prove correctness, that a scan proves security, or that a model audit proves safety. Evidence shows what was checked, on which version, with which limits.
