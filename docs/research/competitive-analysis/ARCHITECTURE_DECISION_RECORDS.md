# Architecture Decision Records

**Status:** Extension of the existing decision log in `docs/ARCHITECTURE.md`. Records D12 onward are proposals except where explicitly marked "Built existing". Proposed records are **not implemented**.

**Rule:** Existing decisions D1-D11 are not renumbered, rewritten or contradicted. Each new record states what is built today, what is proposed and what is deferred. Dates: 2026-12-30.

**Related documents in this folder:**

- [Tool Integration Architecture](TOOL_INTEGRATION_ARCHITECTURE.md)
- [Security and Safety Assessment](SECURITY_AND_SAFETY_ASSESSMENT.md)
- [Dashboard UX Proposal](DASHBOARD_UX_PROPOSAL.md)

---

## 1. Existing decisions D1-D11 (unchanged)

From `docs/ARCHITECTURE.md`:

| ID | Decision | Status |
|---|---|---|
| D1 | The embedded assistant becomes Dagsmith's electronics, embedded, simulation, PCB and debugging specialists | Accepted; existing scope |
| D2 | Custom database-backed orchestrator, not LangGraph | Built; about 200 lines |
| D3 | Keys in Windows keychain, environment variables optional | Built |
| D4 | One HTTP provider module instead of vendor SDKs | Built |
| D5 | PlatformIO in `.venv-tools` | Built |
| D6 | GPL and LGPL tools run only as separate programs | Rule |
| D7 | No vector database; SQLite full-text search | Built |
| D8 | Safety topics from fixed rules, not from the model | Built |
| D9 | After restart, interrupted work waits for the user | Built |
| D10 | One read-only route, `/work`, for everything going on | Built |
| D11 | Own KokoroTTS for reading aloud, with no other voice | Built |

These decisions remain in force. New proposals extend them; none replaces D2 with a framework, D6 with linking, D7 with a vector store, or D10 with per-page polling.

---

## 2. Decision index and status legend

| Status | Meaning |
|---|---|
| **Built existing** | Implemented and covered by existing code/tests or documented repository behaviour |
| **Built existing; proposed extension** | Base exists; the listed extension is not implemented |
| **Proposed** | Design only; no implementation |
| **Deferred** | Deliberately not pursued now; trigger listed |

| ADR | Title | Status | Primary dependency |
|---|---|---|---|
| D12 | Shared core and two lifecycles | Proposed | D2, D10 |
| D13 | `lifecycle_type` / `project_type` data model and migration | Proposed | D12 |
| D14 | SDLC stage gates and artifact states | Proposed | D13, D17 |
| D15 | Reuse orchestrator; no LangGraph rewrite | Built existing (D2); proposed extension | D12, D16 |
| D16 | SDLC roles as registry definitions | Proposed | D15, D17 |
| D17 | Artifact and traceability model | Proposed | D13, D14 |
| D18 | Tool adapter framework and MCP security | Proposed; MCP Deferred | D19, D22 |
| D19 | Permission levels and approval model | Proposed; physical approvals Built existing | D12, D14, D18 |
| D20 | CI/CD: CI first, production deploy approval-gated | Proposed | D18, D19, D22 |
| D21 | Hybrid lifecycle coordination | Proposed | D12-D17 |
| D22 | Sandbox and runtime isolation | Built existing; proposed extension | D18, D20 |
| D23 | Local/cloud model routing for 4 GB VRAM | Built existing base; proposed policy | D3, D4, D7 |
| D24 | Voice authorization parity | Built existing guard; proposed parity for new surfaces | D8, D11, D19 |
| D25 | Deferred items | Deferred | All |

```mermaid
flowchart TD
  D12[D12 Shared core + two lifecycles] --> D13[D13 Data model + migration]
  D13 --> D14[D14 SDLC gates + artifact states]
  D13 --> D17[D17 Artifact traceability]
  D14 --> D17
  D12 --> D15[D15 Reuse orchestrator]
  D15 --> D16[D16 SDLC roles as registry definitions]
  D16 --> D17
  D18[D18 Tool adapters + MCP security] --> D19[D19 Permission levels + approvals]
  D14 --> D19
  D18 --> D20[D20 CI first, production gated]
  D19 --> D20
  D22[D22 Sandbox/runtime isolation] --> D18
  D22 --> D20
  D12 --> D21[D21 Hybrid coordination]
  D13 --> D21
  D14 --> D21
  D17 --> D21
  D23[D23 Model routing 4GB VRAM] --> D15
  D24[D24 Voice parity] --> D19
  D24 --> D21
```

---

## 3. Architecture Decision Records

### ADR-012: Shared core and two lifecycles

- **Status:** Proposed.
- **Context:** Dagsmith has one project lifecycle built around engineering: idea, research, plan, design, circuit approval, firmware, simulation, tests, audit, documents. `Project`, `EngineeringTask`, `Artifact`, `Decision`, `AuditLog`, the orchestrator (`core.py`), agent registry, artifact versions and safety layers already exist. Software development projects need requirements, code changes, tests, builds, releases and deployments. A second application would duplicate projects, tasks, artifacts, safety, approvals, providers, knowledge and audit. It would also split hybrid hardware/software work across two systems.
- **Decision:** Keep one modular monolith and one core domain for both lifecycles. Add `project_type` and `lifecycle_type` to `Project` and represent lifecycle definitions as reviewed code/configuration over shared Project, Task, Artifact, Decision, Approval, Tool and Audit primitives. Engineering projects keep the existing engineering lifecycle as the default. Software projects use an SDLC lifecycle. Hybrid projects use both tracks with explicit synchronisation gates. A lifecycle is a state machine with explicit gates; it does not execute tools or evaluate evidence itself. The orchestrator schedules tasks; gate evaluators are deterministic code.
- **What is built:** One `Project` model, one database, `EngineeringTask`/`TaskDependency`, versioned `Artifact`, `Decision`, `AuditLog`, custom orchestrator, 22 agents, engineering workflow.
- **What is proposed:** `project_type`, `lifecycle_type`, software/hybrid lifecycle definitions, track-aware stage/gate records, software-specific views and gates.
- **Alternatives:**
  - *Separate software app/service:* duplicates safety, auth, providers and audit; rejected.
  - *Force software through the engineering V-cycle unchanged:* stage names and evidence do not fit code/tests/releases; poor UX and misleading traceability; rejected.
  - *Use a workflow framework/LangGraph as the core:* D2 stays; see D15.
  - *Represent lifecycle only in UI:* loses validation, audit and gate enforcement; rejected.
- **Consequences:**
  - Positive: one approval inbox, one audit history, one artifact lineage and one knowledge base; hybrid work is first-class; users learn one mental model.
  - Negative: generic primitives need clear semantics so engineering "simulation" and software "test" evidence are not confused; more registry definitions and migration work.
- **Risks and mitigations:**
  - *Over-generalisation:* keep stage definitions explicit and small; do not build a general BPMN engine.
  - *Mixed evidence semantics:* keep separate lifecycle stage keys and artifact type/evidence state vocabularies; only a gate evaluator decides pass/fail.
  - *Legacy regression:* existing engineering defaults and routes unchanged; feature flag/capability flag until software lifecycle is tested.
- **Review triggers:** a second tenant/team; need for independent deployable services; lifecycle definitions differ per project in a way data alone cannot express; engineering and software workflows diverge on core invariants.

---

### ADR-013: `lifecycle_type` / `project_type` data model and migration

- **Status:** Proposed.
- **Context:** `Project` currently has `id`, `slug`, `name`, `description`, `disciplines`, `status` (with `ProjectStatus` check constraint), timestamps and archive/other fields; `projects.status` drives existing UI. SQLite is used through SQLAlchemy/Alembic; Alembic runs at every start and migrations are tested against models (`DATABASE_DESIGN.md`). Expanding `ProjectStatus` in SQLite changes a check constraint and risks breaking existing code. Existing projects must keep working with zero manual data edits.
- **Decision:**
  1. Add to `projects`:
     - `project_type`: check constraint in code, values `ENGINEERING`, `SOFTWARE`, `HYBRID`; server/default `ENGINEERING`.
     - `lifecycle_type`: values `ENGINEERING_V`, `SOFTWARE_SDLC`, `HYBRID_COORDINATED`; server/default `ENGINEERING_V`.
     - Index on `project_type`.
  2. Compatibility matrix for creation: `ENGINEERING` -> `ENGINEERING_V`; `SOFTWARE` -> `SOFTWARE_SDLC`; `HYBRID` -> `HYBRID_COORDINATED`. Server rejects mismatched pairs.
  3. Add `lifecycle_tracks` and `lifecycle_gates` (names provisional) rather than overloading `EngineeringTask`:
     - `lifecycle_tracks`: `id`, `project_id`, `track_type` (`ENGINEERING` or `SOFTWARE`), `stage_key`, `status`, `entered_at`, `exited_at`, `updated_at`, optimistic `version`.
     - `lifecycle_gates`: `id`, `project_id`, `track_id`, `stage_key`, `gate_key`, `state`, `criteria_version`, `evidence_snapshot` JSON, `decision_id` nullable, `created_at`, `decided_at`.
     - Gate evidence references exact artifact versions and hashes, not copied free text.
  4. Keep `projects.status` for now as legacy/display status. Do not drop or rewrite it in the first migration. New lifecycle-aware screens use lifecycle records; legacy engineering screens may keep reading `status`. Do not expand `ProjectStatus` in the first migration.
  5. Existing projects are backfilled to `ENGINEERING` / `ENGINEERING_V`. Lifecycle rows for legacy engineering projects are created lazily when the project next enters a lifecycle-aware workflow, not by guessing historic stage completion. Until then the overview shows the legacy status and "lifecycle not configured".
  6. Migration uses Alembic with SQLite batch mode for added constraints if needed, backup reminder before upgrade, and forward/backward compatibility tests. Downgrade drops new tables/columns only; it does not restore dropped user data.
- **Alternatives:**
  - *Overload `disciplines`:* cannot express project type or stage-gate semantics; rejected.
  - *One table per lifecycle:* duplicates project/task/artifact references and hurts hybrid; rejected.
  - *JSON blob on `projects`:* easy to add, weak constraints/reporting, harder migration; rejected.
  - *Replace `projects.status` immediately:* high regression risk; deferred to a later compatibility migration once all screens use lifecycle records.
- **Consequences:**
  - Positive: additive migration, existing rows valid, explicit type/lifecycle relation, queryable stage/gate data, hybrid tracks supported.
  - Negative: two status concepts coexist temporarily; UI must decide which to show; needs clear labels ("Legacy engineering status" only in compatibility contexts).
- **Risks and mitigations:**
  - *Status confusion:* lifecycle overview reads stage/gate records; legacy status is not shown as a gate result. Add contract tests for both.
  - *Migration failure on SQLite:* test upgrade from current HEAD on a copy with representative rows, inspect Alembic output, run migration/model parity test.
  - *Stale stage rows after task cancellation:* gates are only changed by explicit transition service with optimistic lock and audit.
- **Review triggers:** all engineering screens migrated off `projects.status`; second migration to drop legacy field; state machine needs per-project custom stages; SQLite capacity/performance issues.

---

### ADR-014: SDLC stage gates and artifact states

- **Status:** Proposed.
- **Context:** Engineering artifacts carry evidence states in a single `state` field (`proposed`, `sources_checked`, `compiled`, `simulated`, `audited_on_paper`, etc.), set by code after real checks (`AGENT_ARCHITECTURE.md`). The frontend `Proof` component maps states to proof levels and treats unknown states as generated (`FRONTEND.md`). Software work adds workflow position (requirements vs testing vs release) and approval state, which are not the same as evidence strength. A single merged state such as "done" or "deployed" would hide whether tests passed or evidence is stale.
- **Decision:**
  1. Defines an SDLC stage graph for software projects:
     - `REQUIREMENTS` -> `DESIGN` -> `IMPLEMENTATION` -> `VERIFICATION` -> `RELEASE` -> `STAGING` -> `PRODUCTION` -> `OPERATIONS`.
  2. Define gates with explicit deterministic criteria. Gates are pass/fail checks over linked artifacts, tool results and human decisions:
     - G0 Requirements baseline: scope, acceptance criteria, verifiable requirements.
     - G1 Design: architecture, interfaces, threat model, test strategy.
     - G2 Implementation ready for verification: change set complete, code review, no unresolved blocking defects.
     - G3 Verification: required lint/type/test/security checks pass for the exact commit; waivers recorded and bounded.
     - G4 Release candidate: exact artifact digest, SBOM, provenance, build from clean commit, release notes.
     - G5 Staging: exact release candidate deployed to staging, smoke tests and observation passed, rollback verified.
     - G6 Production: production approval requirements satisfied, exact same artifact digest as staging, monitoring ready, rollback plan. Start remains a separate action and approval.
     - Operations is continuous; no "done" gate, only health/incident records.
  3. Gate states are separate from artifact evidence states: gate `state` = `not_started`, `in_progress`, `blocked`, `ready_for_review`, `approved`, `rejected`, `stale`; artifact evidence retains/extents proof-state vocabulary.
  4. Add software artifact evidence states only through the `Proof` mapping and deterministic setter code. Proposed software-relevant states: `parsed`, `static_checked`, `unit_tested`, `integration_tested`, `built`, `artifact_hashed`, `reviewed`, `scanned`. Deployment is **not** an evidence state; it is an operational record (`DeploymentRecord`, proposed). A green build does not imply tests passed.
  5. State transitions are executed by backend services/adapter verifiers, never by model text or free-form API status updates. A model may draft artifacts and suggest criteria; code recomputes gate evidence.
  6. Any change to a covered input (source commit, requirement version, test, tool version, environment image) marks dependent evidence stale and invalidates `ready`/`approved` gates that depend on it. Gate approval is bound to the evidence snapshot and exact artifact hashes; re-approval is needed after change.
  7. Mandatory gates cannot be waived. A waiver for a non-mandatory criterion needs a human, reason, scope, approver and expiry, and is displayed as a waiver, never as a pass.
  8. Emergency production bypass is out of scope. If ever added, it needs its own incident process, post-review and cannot be a silent UI shortcut.
- **Alternatives:**
  - *One combined status enum:* hides workflow vs proof vs operational health; rejected.
  - *Auto-approve gate when tests are green:* removes human accountability and ignores security/requirements/release checks; rejected.
  - *Model judges gate completion:* prompt-injectable and non-reproducible; rejected (consistent with D8).
  - *Full BPMN/workflow engine:* unnecessary for three fixed lifecycles; rejected.
- **Consequences:**
  - Positive: honest state, reproducible gate evaluation, clear explanation of what is missing, no "deployed equals verified" confusion.
  - Negative: more records and UI states; some checks yield `blocked` or `stale` often, which is correct but needs clear UX.
- **Risks and mitigations:**
  - *Gate criteria drift:* version criteria; snapshot criteria and evidence with each evaluation; test each criterion against deterministic fixtures.
  - *Staleness explosion:* compute impact from explicit trace links and hashes; batch re-evaluation; show exact changed input.
  - *Approval fatigue:* only gate decisions that need judgment; automated checks are not human approvals.
- **Review triggers:** a gate cannot be expressed as deterministic checks; regulated compliance requires signed attestations; multiple environments beyond staging/production.

---

### ADR-015: Reuse orchestrator; no LangGraph rewrite

- **Status:** Built existing (D2); proposed extension. No framework rewrite is proposed.
- **Context:** `core.py` is a custom database-backed orchestrator. It runs up to three ready tasks, uses `EngineeringTask` status and `TaskDependency`, retries bad model answers up to twice, waits for the user after restart (D9), and stores decisions and artifacts in SQLite. Agents are registry definitions with `inputs`, `uses`, `gate`, `output`. Software SDLC adds new tasks/roles/dependencies but not a fundamentally different execution model.
- **Decision:** Keep Dagsmith Core and extend it rather than adopting LangGraph, Temporal, Celery/Redis or another workflow engine.
  - Register software roles as ordinary `Agent` definitions with phase/stage metadata.
  - Use existing `TaskDependency` for within-track and cross-track dependencies; add explicit gate-blocking references for tasks that cannot start until a gate is approved.
  - Extend `_needs`/`_blocker` logic and recovery only where tests show a gap.
  - Add lifecycle-aware read models and audit events around the orchestrator; do not put policy, tool execution or artifact validation inside graph nodes.
  - Keep the three-ready-task limit configurable but conservative on the 16 GB laptop.
- **Alternatives:**
  - *LangGraph or another graph framework:* offers dynamic graphs and ecosystem, but adds dependency, new persistence model, prompt/flow coupling and migration cost for a local single-user fixed workflow. Rejected now.
  - *Temporal/Celery/Redis:* distributed durability and multi-worker scale; unnecessary operational burden for a local SQLite app; rejected.
  - *Direct synchronous run from request:* loses restart safety, progress, cancellation and retries; rejected.
- **Consequences:**
  - Positive: no new runtime, existing tests/semantics remain, software lifecycle uses same cancellation/retry/decision/audit paths.
  - Negative: custom scheduler code remains our maintenance burden; complex fan-out or long-running dynamic workflows may strain it.
- **Risks and mitigations:**
  - *Concurrency/SQLite contention:* keep small worker limit, short transactions, no DB lock during model/tool calls (existing practice), add stress tests.
  - *Feature creep into `core.py`:* extract lifecycle/gate evaluation into separate modules; keep orchestrator responsible for scheduling/state only.
  - *Restart duplication:* preserve D9 wait-for-user and idempotent task claiming tests.
- **Review triggers:** workflows require dynamic branching not expressible as registered tasks + dependencies; multiple simultaneous users/workers; tasks need distributed execution or durable timers across machines; measured orchestrator defect rate suggests rewrite. At that point run a time-boxed spike and compare alternatives, not a wholesale rewrite by default.

---

### ADR-016: SDLC roles as registry definitions

- **Status:** Proposed.
- **Context:** Dagsmith has 22 agents (2 core + 20 specialists) in `agents.py` with discipline, role, output, inputs, gates and run function; `registry.py` lists skills, checks and maturity. The architectural rule is that a specialist ships only with its own checks (calculation, tool or rule), not just a persona (`AGENT_ARCHITECTURE.md`). Software work needs requirements, architecture, implementation, review, QA, security, release and operations duties.
- **Decision:** Define software roles as reviewed registry entries, not separate agent runtimes. Reuse existing agents where their checks fit (`Software Engineer`, `Test Engineer`, `Independent Auditor`, `Documentation Engineer`, `Systems Engineer`) and add only gap roles with deterministic checks:

| Proposed role | Main outputs | Deterministic checks/tools required | May approve? |
|---|---|---|---|
| Requirements Engineer | `RequirementSet`, acceptance criteria, trace draft | Schema, stable keys, verifiable wording checks, coverage query | No |
| Software Architect | `SoftwareDesign`, ADRs, interface/contract definitions | Schema, link validation, interface consistency checks, dependency/threat checklist | No |
| Software Engineer | `CodeChange`, tests, change notes | Patch schema, file scope, static checks, sandboxed test/build | No |
| Code Reviewer | `CodeReview` findings | Deterministic checks for linked issues/tests/diff hash; model findings labelled advisory unless tied to rule/tool evidence | No |
| QA/Test Engineer | `TestPlan`, `TestRun` evidence | Runs pinned test tools in sandbox; parses results; coverage only from tool | No |
| Security Engineer | `SecurityAssessment`, SBOM/scan findings | Dependency/secret/static scanner parsing, policy checks, CVE data source with timestamp; model narrative labelled | No |
| Release Engineer | `ReleaseCandidate`, notes, manifests, provenance | Hash/digest, SBOM, clean-tree check, test evidence current, version consistency | No |
| Operations/SRE Engineer | `Runbook`, health checks, incident notes | Config validation, health-probe execution (read-only), no deploy credentials | No |

- Role definitions include stage, output artifacts, required inputs, gate, checks, tool permissions and limits. A role gets only the tool operations and artifact context needed for its task.
- No role can approve its own gate or call approval/deploy functions. Gate approval is a human decision via D19. The Independent Auditor remains separate from authoring roles.
- Model role mapping uses existing `model_configurations.role` and `default` fallback (D23); adding a role does not add a provider SDK.
- A role without a deterministic check stays a skill/prompt within an existing role, not a new agent. Do not add persona-only specialists.
- **Alternatives:**
  - *Hardcode stage-specific prompts in routes:* bypasses registry, context and audit; rejected.
  - *One generalist software agent:* little independent verification, weak traceability; rejected.
  - *Separate multi-agent framework:* conflicts with D2 and adds runtime; rejected.
- **Consequences:**
  - Positive: visible responsibilities, per-role tools/models, consistent task/artifact plumbing, testable outputs.
  - Negative: more definitions and model-role configuration; role overlap risk.
- **Risks and mitigations:**
  - *Role sprawl:* require a unique check/output before adding a role; review registry additions.
  - *Self-review bias:* author and reviewer/auditor must be separate tasks; production review requires human or separate reviewer role.
  - *Weak "security" theatre:* scanner/check evidence only; model opinions labelled.
- **Review triggers:** a role has no deterministic check after two iterations; model/tool context requires capabilities not expressible in registry; audit scope expands to compliance frameworks.

---

### ADR-017: Artifact and traceability model

- **Status:** Proposed.
- **Context:** Artifacts are versioned rows (one row per version, never overwritten) with `state`, `made_with` and project files; `Decision` binds approval/rejection to one artifact ID. Requirements currently live inside the plan artifact and are not linked to tests (`DATABASE_DESIGN.md`). Software delivery needs requirements coverage, change-to-test-to-build-to-release traceability and impact analysis while remaining honest about staleness. No graph database (D7 is about vector search but same simplicity preference applies).
- **Decision:**
  1. Keep one `Artifact` row per immutable version. A change creates a new row and version, never edits an existing artifact. Store a canonical `content_sha256` for new artifacts (including project file hashes where files are the payload) and include it in API responses and approvals.
  2. Keep requirement items inside a versioned `RequirementSet` artifact with stable `req_key` values (for example `REQ-AUTH-001`) and per-item content hashes. A requirement change creates a new `RequirementSet` version; unchanged keys remain stable, changed keys get a new item hash.
  3. Add `artifact_links` (proposed):
     - `id`, `project_id`, `from_artifact_id`, `to_artifact_id`, `relation`, optional `from_item_key` and `to_item_key`, `origin` (`human`, `adapter`, `rule`, `model_suggested`), `state` (`suggested` or `verified`), `created_by`, `created_at`.
     - Relations: `satisfies` (design/code -> requirement), `verifies` (test/build/check evidence -> requirement or artifact), `derives_from`, `documents`, `part_of`, `blocks`, `releases`, `deploys`.
     - `model_suggested` links never count for coverage. An adapter/rule or human verifies the link only when referenced items/hashes resolve and required evidence exists.
  4. Coverage is computed from verified links to current evidence for the current requirement version. If the requirement, code, test, tool version or build input changes, dependent links/evidence become stale. Stale links are shown, not counted as covered.
  5. Approvals/decisions bind to exact artifact IDs and content hashes; a link alone is not evidence. Gate evidence snapshots list artifact IDs, item keys and hashes used for evaluation.
  6. Reverse trace supports impact analysis: "this code/build/test is linked to these requirements/releases". A new version never inherits approval automatically.
  7. No graph database. SQLite tables and recursive queries (if needed) over `artifact_links` are sufficient for local project scale; benchmark before considering another store.
- **Alternatives:**
  - *References embedded in JSON:* simple but hard to query/validate bidirectionally; rejected.
  - *Model-generated coverage percentages:* non-reproducible and prompt-injectable; rejected.
  - *External test management/ALM system:* heavy, network dependency, duplicates identity; rejected as default.
  - *Graph database:* overkill for local single-user projects; rejected.
- **Consequences:**
  - Positive: requirement coverage, impact analysis, release traceability and exact evidence for approvals.
  - Negative: link creation/verification work; UI complexity; stale propagation needs careful implementation.
- **Risks and mitigations:**
  - *False confidence from links:* require `verified` state and evidence checks; display "linked, not verified" separately; never call coverage "proof".
  - *Link explosion/perf:* bound query pages, index both artifact IDs and project, cache coverage read model with invalidation.
  - *Schema churn:* version link semantics; test migration.
- **Review triggers:** project scale makes SQLite recursive queries slow; external compliance requires signed trace matrices; requirement items need their own lifecycle/workflow beyond a set.

---

### ADR-018: Tool adapter framework and MCP security

- **Status:** Proposed. MCP is **Deferred** (see D25).
- **Context:** Current tools are discovered by `capabilities.py`, tested by `toolcheck.py`, researched in `eda_registry.py`, and started through reviewed Python code calling `safety.run_tool`. Tool metadata and schemas are ad hoc; no MCP exists; desktop automation is not used. Details are in `TOOL_INTEGRATION_ARCHITECTURE.md`.
- **Decision:**
  1. Introduce a reviewed adapter registry and manifest for tools (metadata, version, health, config, permission, schemas, timeout, resource limits, error handling, logging, audit, data egress, licence). Adapters remain reviewed Python code; no third-party plugin loading.
  2. Transports supported in order: CLI, Python package (trusted only in-process), local service, Docker, REST (later, allowlisted). Desktop automation and MCP are deferred.
  3. Models/agents choose closed operation IDs and typed inputs; adapter code constructs argv/URL/container args. No raw shell, raw Docker flags, arbitrary URLs or arbitrary MCP tool arguments from a model.
  4. Keep existing `SafetyClass` hard guards, `run_tool` limits, sandbox for untrusted code, physical approvals and board-touch guard. Adapter additions cannot weaken them.
  5. MCP may be added later only with: trusted/pinned server registry, explicit user install outside Dagsmith, tool allowlist, schema validation, no generic shell/filesystem/browser tools, local permission policy independent of server annotations, prompt-injection labelling, secret/egress isolation, rate limits, audit and kill switch. Remote MCP is out of scope for a first pilot. Dagsmith must not expose itself as an MCP server under the current single-token model. MCP security guidance and current spec are the reference ([MCP Specification](https://modelcontextprotocol.io/specification/latest), [Security Best Practices](https://modelcontextprotocol.io/specification/2025-11-25/basic/security_best_practices)).
  6. Tool installation is never automatic; "install" strings are copyable hints only.
- **Alternatives:**
  - *Keep ad hoc adapters:* works today but no unified policy, schema, health or audit; rejected as scale grows.
  - *Adopt MCP now:* adds new trust boundary without a concrete blocked workflow; rejected/deferred.
  - *Desktop GUI automation:* high privilege and fragility; see D25.
  - *Expose Dagsmith as MCP server:* would let external agents drive projects with current bearer-token model; rejected until auth/permission redesign.
- **Consequences:**
  - Positive: consistent tool behavior, better health/audit, safer extension path, no automatic host mutation.
  - Negative: manifest/registry work; adapter maintenance; longer lead time for new tools.
- **Risks and mitigations:** schema drift (contract tests), manifest values copied incorrectly (review + self-test), new adapter bypassing policy (central enforcement and tests), MCP over-trust (deferred, gateway controls).
- **Review triggers:** a concrete tool need cannot be met by reviewed local adapters; MCP ecosystem stabilizes with a clearly valuable vetted server; remote tool execution demanded; multi-user permissions exist.

---

### ADR-019: Permission levels and approval model

- **Status:** Proposed. Physical approval mechanism is **Built existing**; release/deployment approvals and levels 1-10 are proposed.
- **Context:** `SafetyClass` describes operation type and drives the runner/approval guard. Physical approvals are one-time, 10 minutes, bound to exact SHA-256 files, port, VID/PID and serial, with checklist, typed project name, second start click, void on change; `POWER_CONTROL` and `HIGH_RISK_OPERATION` are always refused. There is no general permission model, multi-user role, release/deploy approval or project ACL. The security assessment defines 11 permission levels.
- **Decision:**
  1. Adopt the 11-level permission model as proposed in `SECURITY_AND_SAFETY_ASSESSMENT.md`:
     1 Read-only, 2 Research, 3 Generate artifacts, 4 Modify project files, 5 Execute local dev tools, 6 Run simulations/tests, 7 Modify Git repositories, 8 Prepare releases, 9 Deploy to staging, 10 Deploy to production, 11 Physical operations.
  2. Keep `PermissionLevel` and `SafetyClass` as separate mandatory checks. A request must pass project-scoped permission/role, then safety/operation policy, then runner/approval guard. Higher permission never disables `SafetyClass` or board-touch refusal.
  3. Default single-user local mode grants the local operator all locally supported levels; checks still run and are tested so multi-user can be added without redesign. Multi-user roles/membership are deferred until needed (L6); when added, production deployment requires a reviewer distinct from the deployer.
  4. High-impact actions require explicit human approval bound to exact target(s), expiry, one-time use, checklist and second activation. Voice, text chat and models can never approve or start. Re-authentication is required for level 10 when authentication exists; in single-user local mode typed project name + target and second click are the minimum.
  5. Physical approvals stay on `PhysicalApproval` and `approvals.py`. Release, staging and production approvals use separate proposed records (for example `ReleaseApproval`/`DeploymentApproval`), never a reused physical approval. They may share a generic approval service pattern but not weaken domain checks.
  6. Add a unified approval inbox read model; decisions remain type-specific backend endpoints. No generic "approve anything" endpoint.
  7. Any target change (artifact digest, environment, port/serial, evidence, policy) voids approval. Start consumes approval atomically and revalidates immediately before action. Expired/used/void approvals are immutable audit history.
  8. New permission levels are denied by default for adapters/routes until explicitly mapped and tested.
- **Alternatives:**
  - *Use only `SafetyClass`:* cannot express project roles or release/staging environment scope; rejected.
  - *Use only RBAC/permission levels:* cannot distinguish physical/board actions or enforce runner limits; rejected.
  - *Let UI or model decide approval:* violates existing architecture; rejected.
  - *Reuse `PhysicalApproval`:* mixes hardware binding fields with release artifacts; rejected.
- **Consequences:**
  - Positive: clear least privilege, reusable approval pattern, environment separation, auditability.
  - Negative: more enums/checks; approval UX and tests grow; risk of approval fatigue if too many low-risk actions gated.
- **Risks and mitigations:** matrix gaps (exhaustive route/action tests), TOCTOU between approval and start (atomic consume + revalidation), self-approval in multi-user (role constraint), approval copy spoofing in UI (render backend target/digests). 
- **Review triggers:** first multi-user requirement; first external deployment target; any new physical action (new safety case, not just a level); compliance requirement for signatures/dual control.

---

### ADR-020: CI/CD approach (CI first, production deploy approval-gated)

- **Status:** Proposed. No CI or deployment subsystem exists.
- **Context:** No SDLC subsystem exists today. Software projects need repeatable verification, releases and eventually deployments. Dagsmith runs locally on a single laptop and should not become a secret store for cloud admin credentials. Hosted CI/CD can provide isolated builds, OIDC and environment protection, but introduces supply-chain and secret risks. Production deployment is high impact and not currently possible.
- **Decision:**
  1. **CI first, local first.** Build a local verification pipeline using fixed adapters and the Docker sandbox: secret scan, dependency/SBOM generation, lint/typecheck, unit/integration tests, build, artifact hash, provenance record. Do not add deployment controls before these artifacts and the permission/approval model exist.
  2. **Generated CI is inert.** Dagsmith may generate reviewable config for GitHub Actions/GitLab CI/other as an artifact. It never commits, enables, or triggers hosted workflows automatically. Generated config defaults to least privilege, pinned actions/images, no plaintext secrets, no PR-to-production credential path, and a job build/provenance step. Validate static policy before showing it.
  3. **Secrets/OIDC.** Do not store production cloud keys in Dagsmith's database. Prefer hosted CI OIDC federation to short-lived, scoped cloud credentials with trust restricted to repository, branch and protected environment; verify exact provider configuration before use. Default CI tokens read-only; elevate per job. Separate staging and production identities/workflows.
  4. **Release preparation (level 8)** produces a `ReleaseCandidate` record with exact source commit, build artifacts/digests, SBOM, provenance, test evidence, version, changelog and rollback notes. It does not publish or deploy. Publishing a package/release is a separate future action with explicit approval.
  5. **Staging (level 9)** deploy requires a human approval bound to exact release candidate digest and environment, plus rollback plan. It consumes an approval once and records deployment/health. No auto-deploy on green CI.
  6. **Production (level 10)** requires all of: same artifact digest verified in staging, green required evidence, complete production checklist, typed project name and target environment, short-lived one-time approval, second start action, revalidation, monitoring and rollback plan. Production approval is separate from staging approval. No bulk approval. Rollback is separate and explicit.
  7. **Deployment adapters remain deferred** until this ADR's preconditions and D19 permissions are implemented. UI must not show active deploy buttons before backend enforcement exists.
  8. Align evidence/provenance with SLSA concepts where practical without claiming a formal SLSA level; use SSDF as a practice checklist ([SLSA v1.1](https://slsa.dev/spec/v1.1/), [NIST SP 800-218](https://csrc.nist.gov/pubs/sp/800/218/final)).
- **Alternatives:**
  - *Deploy directly from Dagsmith desktop on day one:* high blast radius, needs long-lived credentials; rejected/deferred.
  - *Auto-deploy when CI is green:* removes production human gate; rejected.
  - *Hosted CI before local verification:* couples early design to a vendor and still needs local artifact evidence; rejected.
  - *GitOps auto-sync from main:* a merge would effectively approve production; would need gate commits and separate approval design; not chosen for first deployment path.
- **Consequences:**
  - Positive: safer incremental path, no fake deployment controls, evidence needed for release already exists before deployment, works offline.
  - Negative: slower delivery than auto-deploy; local CI duplicates some hosted CI work unless configured to run the same scripts; generated configs may drift from hosted reality.
- **Risks and mitigations:** config drift (share scripts and test generated config), secret leakage (redaction, no secrets in config, OIDC), poisoned caches/dependencies (lockfiles, SBOM, isolated builds, pinned actions), bypass (branch/environment protection plus Dagsmith gate; acknowledge user can always deploy outside Dagsmith). 
- **Review triggers:** first concrete deployment target/provider; first release users depend on; multi-user or team workflow; regulatory/compliance requirements.

---

### ADR-021: Hybrid lifecycle coordination

- **Status:** Proposed.
- **Context:** Hybrid projects combine hardware/firmware and software (for example an ESP32 device plus a web service/app). Existing Dagsmith handles engineering projects; SDLC proposal adds software tracks. Treating hybrid as two independent projects loses shared requirements, approvals and releases. Treating it as one linear stage list hides parallel hardware/software work.
- **Decision:**
  1. A hybrid project has `project_type = HYBRID`, `lifecycle_type = HYBRID_COORDINATED`, and two tracks under one `Project`: `ENGINEERING` and `SOFTWARE`.
  2. Each track keeps its own stage gates (engineering ADR/D14 equivalents and software G0-G6). Shared requirements baseline (`RequirementSet`) links to artifacts in both tracks via `artifact_links`.
  3. Add explicit **synchronisation gates** (proposed):
     - H0 Scope and constraints agreed across hardware/software.
     - H1 Interface freeze: pin/power map, communication protocol, message schemas, timing and version compatibility.
     - H2 Integration readiness: firmware and software builds both pass their own checks against the frozen interface.
     - H3 Joint verification: integration tests on target hardware (or approved simulation/twin where applicable) plus evidence separation between simulated and bench-tested.
     - H4 Joint release: release bundle links exact firmware digest + software artifact digest + compatibility matrix; no independent "latest" ambiguity.
     - H5 Deployment/commissioning: software deploy approvals apply; any physical flashing/actuation still requires existing physical approval and exact firmware/port/board binding.
  4. Tasks depend on cross-track artifacts/gates through existing `TaskDependency`/lifecycle gate references. A failed or stale H gate blocks the joint gate, not necessarily unrelated track work.
  5. Safety boundary is unchanged: software changes that require flashing or board interaction must go through physical approval. A software deployment can never imply physical authorisation. A simulation/twin result cannot satisfy a bench/real-world gate.
  6. Overview shows both tracks side by side/stacked with shared blockers; one project audit history; one approval inbox filtered by project.
- **Alternatives:**
  - *Two separate projects with manual links:* simpler schema, but duplicated requirements, approvals and audit; rejected.
  - *One linear list of engineering and software stages:* loses parallelism and ownership; rejected.
  - *Treat software as a subsystem only inside engineering plan:* weak software QA/CI/release support; rejected.
- **Consequences:**
  - Positive: parallel progress with explicit interfaces, joint release integrity, one project view.
  - Negative: more complex dependency graph; interface drift and deadlocks; more test scenarios.
- **Risks and mitigations:** interface mismatch (versioned interface artifacts + compatibility check), cross-track deadlock (gate dependency graph validation and cycle detection), duplicated fields (single source IDs), stale joint release (bind both digests and invalidate when either changes).
- **Review triggers:** more than two tracks (mechanical/cloud); deployment of coupled systems; interface changes frequent enough to require automated contract testing.

---

### ADR-022: Sandbox and runtime isolation

- **Status:** Built existing (Docker sandbox, `run_tool` limits); proposed extension. No stronger isolation is built.
- **Context:** `run_tool` is a single no-shell runner with Job Object time/memory/process/output limits and clean env; it restricts neither filesystem nor network (`L5`). Generated Python runs only in a Docker container with network none, read-only root, non-root user, capability drop, 512 MB/1 CPU/64 PIDs/60 s, per-run read-only input, cleanup, manual hash-confirmed start (`SAFETY_AND_SECURITY.md`). Docker shares the kernel of its VM; crash dumps and host path leakage exist (`L52`). Existing class table: A in-app reads, B trusted fixed programs, C generated code in container, D host changes by user, E physical through approval.
- **Decision:**
  1. Keep the class model and hard boundaries: generated/untrusted code only Class C (Docker or a stronger verified VM), never `run_tool` or host Python. Trusted reviewed adapters use `run_tool` as Class B. Installs stay Class D (user action). Physical stays Class E with approvals.
  2. Do not describe the Docker container as complete isolation or a VM. Document kernel-sharing and crash-dump limits in safety docs and UI.
  3. Proposed adapter hardening: digest-pinned images, `--pull=never`, no Docker socket mounts, no arbitrary flags/images, per-run temp mounts, bounded writable temp/disk, network disabled unless the manifest declares and user approves an egress step, atomic container cleanup verification.
  4. Project code (user-written tests/builds) defaults to Class C sandbox. A task that needs an unsandboxed host tool is explicit Class B, permission level 5+, fixed adapter, separate wording in UI; never silently falls back.
  5. Test results are runner-reported evidence, not security proof. Parse structured results, bind to commit/test/environment hashes, mark as stale on change; do not trust stdout alone for gate decisions where structured output exists.
  6. Evaluate a dedicated WSL distro, Windows Sandbox/AppContainer, or microVM on the target laptop as a future stronger Class C option; benchmark and threat-model before adoption. Do not claim it until verified.
  7. Keep the Windows crash-dump mitigation guidance (`maxCrashDumpCount=-1` in `.wslconfig`) and report host-path leakage as known residual risk.
- **Alternatives:**
  - *Run generated code directly on host with Job Object:* faster but no fs/network containment; rejected.
  - *Remove Docker and rely only on review:* loses sandbox; rejected.
  - *Move all builds to remote cloud sandboxes:* data egress, cost, connectivity; deferred/optional.
  - *Claim container escape is prevented:* false; rejected.
- **Consequences:**
  - Positive: hard separation remains clear; new project work inherits existing sandbox; no false assurance.
  - Negative: some builds/tests fail in sandbox due to no network/heavy dependencies; need controlled dependency-fetch design; Docker required.
- **Risks and mitigations:** kernel/runtime escape (keep Docker updated, least privilege, consider VM), image supply chain (digest/SBOM/signature), disk exhaustion (quotas/cleanup), fake test output (structured parser + trust label), user confusion (clear "trusted host tool" vs "sandboxed" labels).
- **Review triggers:** Docker/kernel vulnerability affecting local setup; new build tool requires host privileges; multi-user; need for stronger isolation before untrusted third-party code execution.

---

### ADR-023: Local/cloud model routing for 4 GB VRAM

- **Status:** Built existing base (provider layer, Ollama, model role configuration, provider fallback rules); proposed routing policy.
- **Context:** Target hardware is an Acer Aspire 7 A715-42G: Windows 11, Ryzen 7 5700U, 16 GB RAM, RTX 3050 Ti Laptop with 4 GB VRAM, 512 GB SSD. Existing docs note a 7B local model fits only partly on GPU and first load took about 2 minutes (`L2`, `ARCHITECTURE.md`); Ollama default context 4,096 tokens can truncate long inputs (`L14`). Providers module supports local Ollama and optional cloud providers with keys in Windows keychain; fallback may use local or explicitly enabled provider (`SAFETY_AND_SECURITY.md`). D4 keeps one HTTP provider module; D7 keeps no vector database.
- **Decision:**
  1. Local-first by default. Use small local models for classification, extraction, short summaries, embeddings not needed for now (FTS5 per D7), and tasks that must stay on-device. Heavy synthesis/review may use a cloud provider only when the user configured it and the project/data policy allows cloud egress.
  2. Do not require a large local model or GPU. Support CPU inference fallback with realistic timeouts/queueing; lazy-load models; allow only one GPU-heavy call at a time; avoid concurrent large local calls; show loading/waiting state instead of generic "Working" (`L40`).
  3. Model routing is role-based, using existing `model_configurations.role` plus per-project policy fields (proposed): `data_policy` = `local_only` or `allow_configured_cloud`; task class -> preferred/fallback models; budget caps; max context; output token limit. No hardcoded vendor model names in core logic; capabilities/cost/context come from provider/model metadata.
  4. Fallback rules stay strict: automatically fall back only to local providers or providers where auto-pick is explicitly enabled; never silently send local-only project text to cloud. Show provider/model that answered and whether fallback happened. A local gateway can still forward text; settings must disclose.
  5. Fit context to model: trim/chunk deterministically, pass relevant artifacts/quotes, never assume 4k+ context. Respect `num_ctx`/provider limits; fail with a clear "context too small" error rather than silent truncation.
  6. Cost/spend controls (proposed): per-project and global token/cost budgets, warning/refusal before calls that would exceed budget, no automatic paid retry loops. Keys remain keychain-only; child tools never inherit keys.
  7. Keep one provider module (D4), no vendor SDKs; adding a provider is an HTTP adapter with health, model metadata and explicit allowlist. No automatic model downloads/pulls.
- **Alternatives:**
  - *Cloud-only:* best quality perhaps, but privacy/offline/cost violations; rejected as default.
  - *Local-only large model:* slow and exceeds 4 GB VRAM; rejected as requirement.
  - *Hardcoded model names per role:* stale when models change; rejected.
  - *Vector DB/embeddings pipeline:* violates D7 simplicity for current scale; deferred until FTS5 demonstrably insufficient.
- **Consequences:**
  - Positive: usable on target laptop, privacy-respecting default, explicit egress, predictable cost/queueing.
  - Negative: local quality/latency may be worse; more routing state/UI; cloud parity requires testing.
- **Risks and mitigations:** OOM/slow GPU (single GPU slot, CPU fallback, small models, lazy load), data egress (local-only policy, egress labels, no silent fallback), model metadata stale (health checks, user-selectable model, record answering model), cost overrun (budget checks, no auto paid retries), context truncation (token accounting, clear error).
- **Review triggers:** target hardware changes; new local runtime/provider; model supports long context cheaply on device; user demand for hosted embeddings; cloud egress policy/compliance requirement.

---

### ADR-024: Voice authorization parity

- **Status:** Built existing guard (assistant closed intents, voice never approves, hold-to-talk, optional TTS); proposed parity extension for software/SDLC surfaces.
- **Context:** Voice is optional: faster-whisper not installed (`L33`), KokoroTTS local server optional (`L34`). Spoken text is placed in an editable box and never auto-sent. Assistant has closed intents and refuses approvals, hardware, delete, settings, keys and purchases by text/voice; spoken "stop" only ends work. The real guarantee is that assistant/voice has no capability to approve, even if language rules misread (`L36`). New software actions (start tests/build, approve gate, deploy, rollback) create pressure to add voice shortcuts.
- **Decision:**
  1. Voice/text assistant is a non-privileged client of the same backend. No separate voice agent, no internal admin token, no direct DB access, no privileged routes.
  2. Allowed voice capabilities: read-only status queries and navigation that produce a link; drafting requests into editable text. No approval, start, retry, deploy, rollback, stop-of-deployment, delete, settings, keys or purchases by voice.
  3. Spoken confirmation never counts. If the user says "approve", "deploy", "yes", or equivalent, assistant explains that a click on the specific approval/release page is required and offers the route (if appropriate). It does not execute or pre-fill a confirmation.
  4. Read-aloud answers come from redacted, access-scoped read models: stage, counts, failing tests count, pending approval count, release/deployment status. Never read secrets, raw logs that may contain secrets, full audit detail or untrusted HTML. Speaks the same data shown on screen, labelled as of a timestamp.
  5. New voice intents are added only as a closed allowlist with tests proving every intent maps to read-only endpoints or draft messages. No generic "run operation" or "ask database" intent.
  6. Microphone remains hold-to-talk, in-memory for one request, no wake word. Transcription stays editable before send. TTS remains optional local KokoroTTS; if unavailable, text only.
  7. Any future move toward voice approval requires a separate security ADR and strong authentication; not planned here.
- **Alternatives:**
  - *Voice confirmation for low-risk actions:* breaks the simple rule and creates misrecognition/social-engineering risk; rejected.
  - *Turn voice off entirely:* existing hands-free read-only use is useful; rejected.
  - *Separate voice service with credentials:* expands attack surface; rejected.
- **Consequences:**
  - Positive: one capability boundary, simple rule users can understand, safe accessibility path.
  - Negative: voice cannot speed up approvals/build starts; users must click; some spoken query types unsupported.
- **Risks and mitigations:** phrase misclassification (capability absence, not regex, is security boundary; tests assert no callable path), transcription errors (text box before send), sensitive readback (redaction/allowlisted fields), prompt injection via library/voice text (same untrusted input rules; no tool/approval capability).
- **Review triggers:** wake-word proposal; new voice output containing logs/artifacts; multi-user voice identity; accessibility requirement for voice activation of actions (would need separate design and explicit auth).

---

### ADR-025: Deferred items

- **Status:** Deferred. Each item has a trigger; none is silently planned.
- **Context:** The architecture must stay usable on the target laptop and honest about what is not built. Many attractive capabilities add trust boundaries, host mutation, cost or maintenance.
- **Decision:** Defer the following.

| Deferred item | Why deferred | Reopen trigger |
|---|---|---|
| MCP client / servers | New trust boundary, prompt-injection and secret exposure; no concrete blocked workflow yet | Concrete tool need, vetted local server, D18 gateway controls and tests implemented |
| Desktop GUI automation | High privilege, fragile, poor audit; CLI/API preferred | No CLI/API exists, dedicated VM/session design approved, narrow named-control allowlist |
| Production deployment adapters and controls | No release/deploy subsystem; levels 8-10 and approvals not built | D19/D20 controls, release records, staging evidence and rollback exist; first real target chosen |
| Multi-user accounts/RBAC | Single-user local mode is documented (`L6`); no users table | More than one operator, remote access, team review/separation required |
| Autonomous physical operations, power control, high-risk operations | Safety-critical; current rules always refuse `POWER_CONTROL`/`HIGH_RISK_OPERATION`; no safety case | New formal safety case, hardware interlocks, professional review, separate ADR and likely never for general use |
| Automatic tool installation / package installation on host | Mutates host as Class D; Dagsmith must not change the computer itself | No trigger for auto-install; only user-run explicit commands with preview |
| Wake word / always-on microphone | Privacy and unintended activation; hold-to-talk works | Strong privacy design, local-only processing, explicit opt-in, security review |
| Vector database / embedding pipeline | SQLite FTS5 is enough for current library (D7) | Measured retrieval failure on real projects that better chunking/FTS cannot solve |
| Heavy local models requiring more than 4 GB VRAM | Target hardware cannot run them well; cloud optional | Hardware upgrade or smaller models meeting quality/latency on target |
| Local runtime for ROS 2/Gazebo/ESP-IDF/OpenCV/Blender by default | Large setup, GPU/RAM cost, no current need; some are self-test/deferred in tool registry | A concrete project need, verified target-laptop performance, adapter security review |
| Commercial EDA tools integration | Paid licences, GUI-heavy, terms unverified | Licensed user has CLI/API and export-only need; no GUI automation |
| Expose Dagsmith as an MCP server | Current single bearer token cannot express per-client permissions | Multi-user auth, scoped tokens, tool policy gateway, D18 security review |
| Plugin/marketplace for third-party adapters | Arbitrary code execution and supply-chain risk | Signed reviewed adapter distribution, sandbox/VM isolation and policy model |
| Automatic model downloads/pulls | Host mutation and unexpected disk/network | Explicit user-run command with visible source/size/licence; no automatic trigger |
| Production database/cluster deployment (PostgreSQL etc.) | SQLite fits single-user local; PostgreSQL untested | Multi-user or scale requirement; migration plan and tested backup/restore |

- **Alternatives:** none needed; deferral is the decision.
- **Consequences:** some features unavailable; intentional simplicity and smaller attack surface.
- **Risks:** users mistake deferral for roadmap commitment; UI must label unavailable features clearly. Revisit list at each architecture review and when a trigger occurs.
- **Review triggers:** any listed trigger, new safety incident, major toolchain change, hardware change.

---

## 4. Built vs proposed summary

| Capability | Built now | Proposed | Deferred |
|---|---|---|---|
| Core/project data | `Project`, tasks, dependencies, versioned artifacts, decisions, audit, SQLite/Alembic | `project_type`, `lifecycle_type`, tracks, gates | Multi-user, PostgreSQL |
| Orchestrator | DB-backed custom orchestrator, retries, restart wait | Software role tasks, gate-blocked tasks, cross-track deps | LangGraph/Temporal/distributed queue |
| Agents | 22 agents (2 core + 20 specialists), registry/checks | SDLC role definitions with deterministic checks | Persona-only roles |
| Evidence/traceability | Artifact versions, `made_with`, immutable decisions, proof states | Content hashes, requirement items, `artifact_links`, SDLC states, staleness | External ALM/graph DB |
| Tools | Ad hoc adapters, discovery, checks, safe `run_tool`, Docker sandbox | Manifest/registry, typed operations, permission/audit correlation, more adapters | MCP, desktop automation, auto-install |
| Safety/approvals | `SafetyClass`, board guard, physical approvals, no-shell runner, sandbox, assistant/voice refusals | 11 permission levels, project scope, gate/release/deploy approvals, inbox | Production deploy, physical expansion |
| CI/CD | None | Local verification, inert CI config generation, release candidates, gated staging, approval-gated production design | Actual deploy adapters until gates exist |
| Model routing | Provider layer, keychain, Ollama, role config, auto-pick rules | Data policy, budgets, queueing, 4 GB VRAM policy | Vector DB, heavy local models |
| Voice | Optional STT/TTS, closed intents, no approval capability | Read-only SDLC status/draft parity, tests | Wake word, voice approval |

## 5. Cross-cutting review triggers

Review these ADRs together when any of the following occurs:

- A new high-impact action is proposed (deploy, purchase, delete, power, actuation).
- A new data-egress path or external service is added.
- A new tool transport or MCP is proposed.
- Multi-user access or remote access is requested.
- The target hardware changes materially (GPU/RAM/OS).
- A safety incident, near miss, sandbox escape advisory, or audit integrity concern occurs.
- Existing engineering workflows or D1-D11 would need to change.

## 6. Primary sources

- Repository: `docs/ARCHITECTURE.md` (D1-D11), `docs/SAFETY_AND_SECURITY.md`, `docs/LIMITATIONS_REGISTER.md`, `docs/DATABASE_DESIGN.md`, `docs/AGENT_ARCHITECTURE.md`, `docs/FRONTEND.md`.
- MCP Specification: https://modelcontextprotocol.io/specification/latest
- MCP Security Best Practices: https://modelcontextprotocol.io/specification/2025-11-25/basic/security_best_practices
- SLSA specification v1.1: https://slsa.dev/spec/v1.1/
- NIST SP 800-218, Secure Software Development Framework: https://csrc.nist.gov/pubs/sp/800/218/final
- OWASP Top 10 CI/CD Security Risks: https://owasp.org/www-project-top-10-ci-cd-security-risks/
- GitHub Docs, OpenID Connect: https://docs.github.com/en/actions/concepts/security/openid-connect
