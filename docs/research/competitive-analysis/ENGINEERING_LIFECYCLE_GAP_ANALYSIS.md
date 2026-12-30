# Engineering Lifecycle Gap Analysis

**Date:** 2026-12-30  
**Scope:** Existing Engineering Project Lifecycle versus the requested enhancement, and its relationship to the new Software Development Lifecycle (SDLC) and Hybrid lifecycle.  
**Method:** Read-only audit of `backend/dagsmith/`, `frontend/src/`, `docs/`, migrations and tests. Status is evidence-based; "implemented" means code plus tests exist for that scope, not that real hardware was tested.

---

## 1. Current engineering lifecycle as implemented

Dagsmith's existing lifecycle is a **model-planned, DAG-executed engineering workflow** for a single project. It is not a fixed stage state machine: the planner chooses specialist tasks, the orchestrator orders them from artifact dependencies, and project status is derived or set as work proceeds.

```text
Idea (Project.description)
  -> intent_engine (InventionBrief: goal, kind, disciplines, constraints, assumptions, questions + rule-based safety topics)
  -> planner (EngineeringPlan: requirements, tasks, subsystems, risks, not_covered)
  -> specialist tasks in dependency order (max 3 parallel per project)
       research -> circuit (human approval gate) -> firmware -> simulation/tests/audit/docs
       plus optional architecture, calculations, procurement, debugging
  -> versioned Artifact rows + files in project folder + local Git commit
  -> Decision on exact artifact version (gate)
  -> independent auditor verdicts from code evidence + optional AI opinion
  -> manual bench tests reported by user (separate from automated claims)
```

Evidence:

- `backend/dagsmith/core.py`: `begin`, `_add_tasks`, `_claim`, `_blocker`, `_settle`, `decide`, `_store`, `recover`.
- `backend/dagsmith/agents.py`: `InventionBrief`, `EngineeringPlan`, `Requirement`, `Risk`, 22 `Agent` definitions.
- `backend/dagsmith/registry.py`: `Skill` definitions with `validated_by`, `limits`, `machines`, `maturity`, `tests`; `gap()` blocks missing abilities before model/tool work.
- `backend/dagsmith/quality.py` + `verdicts.py`: requirement verdicts (`PASS`/`FAIL`/`BLOCKED`/`NOT TESTED`/`NOT APPLICABLE`), evidence rechecks, bench results.
- `backend/dagsmith/approvals.py` + `hardware.py`: physical approval for upload/monitor, ten minutes, one use, bound to hashes and device.
- `backend/dagsmith/projects.py`: folders, readable file whitelist, Git auto-commit.

Hard scope limits today (`docs/LIMITATIONS_REGISTER.md`):

- Only two known circuit families (ESP32 plant waterer and Microfactory sorting machine) reach compiled firmware, and the fixed reference power supply reaches design/simulation/PCB. Other ideas get a plan, calculations, concept/system/docs artifacts and explicit `not_covered`/gap messages.
- No generic schematic capture, enclosure CAD, generic mechanical design or general firmware generation.
- No automatic physical verification; all physical results are "on paper or on this PC".
- No standalone engineering requirements database; requirements live inside the plan artifact version.
- Project `COMPLETED` is not set automatically by `_settle`; closeout is manual/UI-level at best.
- Stages in `docs/ENGINEERING_WORKFLOWS.md` are descriptive, not enforced object states.

---

## 2. The requested 10-stage engineering lifecycle versus reality

Legend: **Implemented** = works within the current supported scope; **Partial** = exists but narrow or manual; **Missing** = no concrete implementation.

| # | Requested stage | Current state | Implemented pieces | Gaps |
|---|---|---|---|---|
| 1 | Idea intake | **Implemented** | Project create; `intent_engine` -> validated `InventionBrief`; disciplines, constraints, assumptions, open questions; safety topics by rule | Intake is model-driven and fixed schema; no structured intake form; no project lifecycle/type at intake |
| 2 | Research | **Partial** | `scientific_research` selects known parts and checks quoted datasheet lines in bundled sources; `knowledge.py` library passages with word-for-word quote verification; components library (40 parts per changelog) | Cannot look up arbitrary new parts by itself; only fixed local source set; no live literature/web research agent; no research plan or citation graph |
| 3 | Feasibility | **Partial** | `invention_architect` proposes 2–4 concepts and weighted comparison; planner lists risks/not_covered; calculations can fail checks; system report gaps | No formal feasibility report artifact/gate; no cost/lead-time/stock source; scoring is model judgement; no explicit "go/no-go" human decision record |
| 4 | Architecture | **Partial** | `systems_engineer` -> `SystemsReport` (requirement trace table, connections, power sums); planner `subsystems`; architecture files under `architecture/`; concept report | No enforceable architecture stage; diagrams mostly JSON/data views; no formal interface/architecture document for arbitrary projects; cannot edit design |
| 5 | Detailed design | **Partial** | Fixed circuit design with rule checks + gate; KiCad schematic/board generation; `Electrical/Mechanical/Robotics/Vision/Civil/Chemical/Vehicle/Energy` formula calculators; firmware package compile for two machines; PCB workflow | Limited to known circuit families; no generic CAD/mechanical geometry; no enclosure; no general electronic design automation; design change requires new plan/redo, not structured ECN |
| 6 | Implementation | **Partial** | Embedded firmware compile (PlatformIO), host PC programs (`software_base`, `microfactory_host`), fixed project files saved and committed; sandbox code lab | No arbitrary firmware/software implementation in engineering projects; no repository-aware changes; no branch/PR review; generated code only fixed templates |
| 7 | Iteration | **Partial** | `retry`, `redo` (with reason), automatic dependent redo, versioned artifacts keep old versions, recovery after crash; user can replan | No structured engineering change request/ECN; no diff view; no explicit decision record for why a design changed beyond task note; no rollback to previous artifact as current |
| 8 | Testing and review | **Partial** | Firmware logic tests compiled/run on PC; ngspice circuit simulation; CalculiX straight beam; Microfactory twin 17 faults; independent auditor rechecks files/hash/wiring/rules + optional AI opinion with quote verification; manual bench tests; `verdicts` statuses | Tests are fixed per machine; no generic test plan/case model; no physical test execution by Dagsmith (correct); simulation not co-simulated with real firmware; no formal engineering review sign-off record beyond `AuditReport` |
| 9 | Physical preparation | **Partial** | Assembly/bench test lists in `TestReport`; safety sheet and manual in docs; physical approval gate for firmware upload/monitor with checklist; approval invalidates on change | No physical kit readiness checklist artifact state; no enclosure/labels (listed as not covered); approval only for known watering family (Microfactory loading refused without checklist); never tested with real board |
| 10 | Closeout | **Partial / Missing** | `documentation_engineer` generates manual, assembly guide, safety sheet, project report; project can be archived; backup/restore | No enforced closeout stage; `_settle` never sets `COMPLETED`; no final release/package manifest, checksums, acceptance sign-off, lessons learned or handover checklist; not tied to physical results |

---

## 3. Requested enhancements — coverage matrix

| Enhancement | Status | Evidence | Gap / required work |
|---|---|---|---|
| Structured requirements | **Partial** | `EngineeringPlan.requirements: list[Requirement]` with `id/text/acceptance`; model produces them; duplicate ids rejected | Requirements are embedded in one artifact; no CRUD, lifecycle status, priority, owner, source, revision history or cross-round stable IDs |
| Technical feasibility reports | **Partial** | Concept comparison, risk list, `not_covered`, calculations, system gaps | No dedicated `FeasibilityReport` artifact/schema, no go/no-go gate, no cost/schedule/risk matrix |
| Risk assessments | **Partial** | Plan `risks` (risk/mitigation); safety topics by rule; audit safety list; limitations register | Risks not tracked over time; no severity/likelihood, owner, status, mitigation verification or residual-risk sign-off |
| System architecture diagrams | **Partial** | `SystemsReport` connections/power; frontend views; KiCad schematic; 3D holograms | No generic architecture diagram artifact (Mermaid/SVG) generated and versioned for arbitrary projects; no diagram review gate |
| Engineering calculations | **Implemented (formula scope)** | `disciplines.py`/`calculators.py` fixed formulas with unit checks; 47 formulas per changelog; agents compute from approved circuit/fixed design inputs | Not general symbolic/numerical solver; no user-editable calculation sheets; scope limits documented per formula |
| Component selection | **Partial** | `scientific_research` known blocks with datasheet quotes; `components.py` 40 real parts with verification and review; `registry.gap` | Fixed catalog; no live distributor search/stock/price; selection rationale not structured for arbitrary parts |
| Bill of materials | **Implemented (simple)** | `electronics_engineer` circuit components; `procurement` -> `ProcurementList` quantities/spares counted by code | No prices/stock; no multi-source BOM, alternates, lifecycle status, export formats beyond JSON/project files |
| CAD and EDA artifacts | **Partial** | KiCad schematic/PCB generation and rule checks for fixed boards (watering 12 nets, power supply 32 nets, Microfactory); Gerber/drill; KiCad library browser | Fixed templates; no FreeCAD mechanics/enclosures; no Blender; no editable schematic in Dagsmith; no generic PCB autorouting |
| Firmware and software artifacts | **Partial** | Compiled ESP32 firmware for watering + Microfactory; host PC programs with tests; hashes and `made_with` | Only fixed templates; no arbitrary firmware/software projects; no repository-aware coding; no flashing/loading except approved watering path (never live-tested) |
| Simulation results | **Partial** | ngspice real via KiCad for circuits; SPICE examples, compare, tolerances/Monte Carlo; CalculiX beam; Microfactory digital twin; watering pump-switch sim | No real board+circuit co-simulation; generic models; no thermal/EMC/3D mechanical simulation; no full-system simulation |
| Test reports | **Partial** | `TestReport` with `logic_tests` + `bench_tests`; `BenchResult` values; audit rules; frontend Testing page | Only fixed auto tests; manual bench entries; no generic test plan/case model or six-state status for all test types |
| Independent engineering review | **Partial** | `independent_auditor` rechecks facts by code, requirement verdicts, optional second AI opinion, quote verification; reviewer docs include a separate power supply review | Only for supported artifacts; AI opinion can be wrong but confined; no separate human reviewer sign-off, comments/resolution workflow, or professional review record |
| Version history | **Implemented** | Immutable `Artifact` rows with `(project_id,type,version)`; `made_with` input versions/tools/models; local Git commit per save; old rounds kept | UI history limited; no artifact diff view; no restore-as-new-version operation; no branch history in UI |
| Design change tracking | **Partial** | `redo` reason appended to task; dependent tasks re-run; old decision closes with replacement reason; audit logs; task attempts | No structured ECR/ECN table linking old/new artifact versions, reason categories, impact analysis, approvals; Git commits are automatic messages |
| Engineering decision records | **Missing** | Decisions only for artifact gate approvals; no ADR/engineering decision table | Add decision records linked to requirements/artifacts/risks with criteria, alternatives, status |
| Final technical documentation | **Implemented (fixed content)** | `documentation_engineer` writes manual, assembly guide, safety sheet, project report from stored results by code; quote/library appendix; limitations list | No closeout acceptance manifest/checksums/handover package; no doc for arbitrary software/SDLC/hybrid; content tied to supported families |

---

## 4. Structural gaps in the current engineering lifecycle

1. **No lifecycle ontology.** `Project.status` mixes idea/planning/implementation/testing/approval/revision/completed/blocked/archived. It is a convenient project summary, not an ordered stage model with entry/exit criteria. It cannot represent a deliberate return to an earlier stage while preserving history.
2. **No stage gates beyond two special ones.** Circuit approval (`electronics_engineer.gate`) and physical approval (`PhysicalApproval`) are strong, tested gates. Feasibility, architecture, detail design, test readiness, release and closeout have no explicit gate records.
3. **Requirements are plan-local.** If a new plan round is created, requirements can change without a diff or trace to the old requirement. Testing evidence is matched to requirement ids by rules in `verdicts.py`; changing wording can yield `NOT TESTED` (L66).
4. **No generic engineering review workflow.** `AuditReport` is a verification artifact, not a review record with reviewer comments/resolution/sign-off. The separate power-supply reviewer finding mentioned in roadmap/changelog appears to be an external/manual review, not a persistent review subsystem.
5. **Design changes lack a first-class record.** `redo` + appended reason + automatic dependent re-run is good orchestration, but impact analysis, change approval, rationale and traceability are not stored as structured engineering change objects.
6. **Closeout is manual.** Because no physical test can be claimed as verified and `_settle` never sets `COMPLETED`, this is honest. But there is no closeout checklist that separates "design package complete", "bench verification reported", "open risks accepted by user" and "archive".
7. **Multidisciplinary breadth is uneven.** Eight calculators + structural beam + fixed Microfactory/watering cover some disciplines; materials, aerospace, chemical reaction engineering, enclosure CAD, thermal, compliance and EMC are acknowledged gaps rather than implemented.
8. **Integration surface is engineering-only.** Tool adapters are mostly EDA/embedded; software project tooling (Node, Docker builds, test runners, package managers, browsers, CI) is cataloged partially in `capabilities.py` but not wired into a lifecycle workflow.

---

## 5. Improvements to make without replacing the current system

All items below are **proposed** unless stated otherwise. They build on the current Core.

### 5.1 Shared model (applies to engineering and SDLC)

- Add `Project.lifecycle_type` (`engineering` default for all existing rows, `software`, `hybrid`) and `Project.project_type` (engineering discipline or one of 13 SDLC types). Additive migration only.
- Introduce separate lifecycle state tables:
  - `lifecycle_stages` or project stage state: `project_id`, `lifecycle`, `stage_key`, `status`, `entered_at`, `exited_at`, `iteration`, `gate_outcome`, `evidence_artifact_id`.
  - Keep `Project.status` as a backward-compatible summary; never destroy it.
- Keep `Artifact` as the immutable document store. Add typed reference tables where querying matters:
  - `requirements` (project_id, stable key R#/US#, parent_story_id, text, acceptance, priority, status, source, version/artifact_id, created_at, updated_at)
  - `requirement_links` (requirement_id, target_type: artifact|test|code_change|release|deployment|risk|decision, target_id, relation)
  - `risks` (severity, likelihood, mitigation, owner, status, residual)
  - `engineering_decisions` / ADR table (decision id, title, context, options, decision, consequences, status, artifact links, author, date)
  - `design_changes` (change id, reason, old/new artifact versions, impact, approval decision)
  - `review_records` (artifact/task, reviewer, comments, open/resolved, sign-off outcome, independent flag)
- Add structured engineering artifacts (versioned JSON, optional Markdown export): `FeasibilityReport`, `EngineeringChangeRecord`, `CloseoutPackage`, `RiskRegister`, `BOM`, architecture diagram source (e.g., Mermaid JSON/markdown) without breaking existing agent artifact names.

### 5.2 Workflow improvements on existing orchestrator

- Keep planner/round model for engineering tasks. Add optional stage metadata to tasks/artifacts so the UI and queries can map work to the 10-stage view without rewriting the DAG.
- Add explicit **stage transition records** with entry/exit checklists rather than hardcoding sequential blocking. Existing gate logic remains the enforcement for circuit approval and physical actions.
- Add `red team` style independent review record: a second role/agent or human checklist re-checks artifacts; AI reviewer only advises, never changes verdicts (current design).
- Add closeout gate requiring: open risks acknowledged by user, final doc set generated, artifact version manifest with SHA-256 checksums, bench test results reported or explicitly marked not executed, and explicit archive action. Never set "physically verified" automatically.
- Add project-scoped change/branch workflow for engineering design iterations: record change request, generate new artifact versions via `redo`/new round, link old→new versions in `design_changes`, allow user decision to accept/reject.
- Add visual stage view in `ProjectWorkspace` reusing existing result views; preserve existing tabs.

### 5.3 Multidisciplinary support without fake claims

- Keep discipline calculators as fixed formulas with documented scope. Add new formula modules only with known-answer tests and explicit limits.
- Keep `registry.gap()` honesty for unsupported work. Expose `not_covered`/gaps prominently in UI and as an acceptance gate condition for closeout.
- Integrate FreeCAD/CalculiX/Blender/KiCad/ngspice through adapters as optional external tools, not installed automatically. Use template libraries to widen breadth gradually.
- Support user-supplied project files/datasheets safely via project-scoped import and the knowledge library, never by executing generated code outside sandbox.
- For safety-critical domains (mains, batteries, moving parts, vehicles, structures, chemicals, medical), keep safety topics + explicit professional review requirement; never certify.

---

## 6. Classification of specific gaps (BUILD / INTEGRATE / REUSE / REFERENCE / DEFER)

| Gap | Classification | Rationale | Priority |
|---|---|---|---|
| Project lifecycle_type + stage model + requirements/risk/decision/review tables | **BUILD** | Core Dagsmith domain model; must integrate with existing artifacts/orchestrator | Phase 1 high |
| Structured requirements CRUD + trace links | **BUILD** | Needed for both lifecycles and QA traceability | Phase 1 high |
| Stage gate records and closeout checklist | **BUILD** | Safety/honesty must be code-enforced, not prompt-based | Phase 1–2 high |
| Engineering change records/ECNs linked to artifact versions | **BUILD** | Extends existing redo/versions; no mature drop-in fits Dagsmith | Phase 2/7 medium |
| Review records with comments/resolution | **BUILD** | Small model; UI integration | Phase 2 medium |
| Architecture diagram export (Mermaid/SVG) | **REUSE / BUILD** | Generate source from existing SystemsReport/data; Mermaid renderer is existing open-source option; no need to build renderer | Phase 2 low |
| CAD/EDA tools (KiCad, ngspice, FreeCAD, CalculiX) | **INTEGRATE** | Existing real tools; keep adapters and checks | Existing / extend |
| Blender/ROS 2/Gazebo | **INTEGRATE / DEFER** | Not needed for current reference projects; hardware cost and complexity; add when project demands | Deferred |
| LTspice/QSPICE/TINA-TI/Proteus/SimulIDE/Falstad/Qucs/CircuitLab/Altium/Micro-Cap/CRUMB/Tinkercad/EveryCircuit | **REFERENCE / INTEGRATE selectively / DEFER** | Licence/CLI/API/OS constraints; evaluate primary sources in competitive docs; do not auto-install | Deferred until concrete need |
| Component lookup live (distributors) | **INTEGRATE / DEFER** | Needs API keys/terms; current quoted library is safe baseline | Later |
| OCR for scanned datasheets | **INTEGRATE** (optional local OCR) | pypdf only extracts text now; OCR adds dependency weight | Later |
| Local vector DB/embedding search | **REFERENCE / DEFER** | SQLite FTS5 sufficient per D7; evaluate only if retrieval quality fails | Deferred |
| Generic simulation/solver framework | **DEFER** | High complexity; use mature external tools via adapters | Deferred |
| Human professional review workflow | **BUILD** light record + **REFERENCE** external sign-off | Cannot replace licensed engineer | Phase 1 model |

---

## 7. Acceptance criteria for closing the engineering lifecycle gaps

1. Existing projects migrate with `lifecycle_type='engineering'`; all existing tests pass unchanged.
2. Every existing agent output still validates and every existing approval gate still blocks downstream work under tests.
3. A new engineering project shows the 10-stage lifecycle view with status derived from real records, separating implemented/partial/missing items honestly.
4. Requirements, risks, decisions, review records, and change records are queryable and linked to artifacts by stable IDs and versions.
5. Closeout cannot be marked complete without explicit checklist/risk acknowledgement and a versioned documentation manifest; no physical verification is claimed without user-reported bench evidence.
6. FreeCAD/Blender/ROS 2/Gazebo or other uninstalled tools remain optional adapters; missing tools produce clear gaps, never fabricated results.
7. Every new capability has backend tests, API tests and, where UI exists, frontend tests; no existing behaviour regresses.
