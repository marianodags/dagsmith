# Database design

SQLite now, through SQLAlchemy, with no SQLite-only column types so PostgreSQL stays possible. PostgreSQL has not been tested.

Dagsmith runs Alembic migrations at every start. To add tables: edit `db.py`, then run `alembic revision --autogenerate -m "name"` in `backend`, read the result, and test it. A test fails if models and migrations differ. Back up `data/dagsmith.db` before upgrading.

## Built

0001: `projects`, `ai_providers`, `model_configurations`, `ai_calls`, `audit_logs`, `settings`

0002: `engineering_tasks`, `task_dependencies`, `artifacts`, and `ai_calls.task_id`

0003: `decisions`, your yes or no to one exact artifact version. It cannot be changed afterwards.

0004: `conversations`, `messages`, `knowledge_documents`, `knowledge_chunks` with a full-text index, `physical_approvals`, `bench_results`

0005: `tool_checks`, one row for each self-test of an engineering tool. Rows are only added.

0006: `electronics_runs`, one row for each circuit simulation with its netlist, hash, settings, simulator version, measured values, curves and log. A refused or failed run is kept with its reason and no value.

0007: `artifacts.made_with` (versions of the inputs and tools), `bench_results.value` and `unit`.

0008: `code_programs`, the text of each written program with its author and hash, where a change is a new row with a parent, and `sandbox_runs`, one row for each run with file hashes, image, limits, time, status and output. Boards are files in `data/boards`, not rows.

0009: `microfactory_runs`, one row for each run of the Microfactory's digital twin, with its events, log and pictures, or for one round of all fault scenarios. Library quotes need no table: they stand in `made_with` of the result that used them.

0010: `ai_models`, what each provider says about a model and how it did when it was asked. `ai_providers.auto_pick`, whether Dagsmith may pick another model there. `engineering_tasks.failure`, why a task failed or waits. `component_reviews`, your word on one component record with the hash of that record. The records themselves ship as a file, and their newest checks are in `data/component_checks.json`.

`audit_logs` also serves as the system event feed. Large files stay in the project folder.

0011: project lifecycle classification, stage visits, transitions and gate results, product briefs, requirements and versions, acceptance criteria, stories and versions, risks, ADRs, milestones and trace links.

0012: repositories, change proposals, test runs, test trace links, inspections, risk decisions and local release records.

0013: `academic_papers`, `academic_chapters` and `academic_references` for papers linked to projects, ordered chapter text and references linked to knowledge documents or project artifacts. Library references keep a checked quote and page.

0014: `studio_designs` stores project-linked embedded reference snapshots with unique project version numbers. See [Embedded studio](electronics/EMBEDDED_STUDIO.md).

0015: `research_notes` stores project-linked claims, source details, excerpts and user-assessed confidence. A local text match establishes only that the excerpt occurs in the stored passage.

The migration files describe the available schema history. Check the target database separately to determine which revisions have been applied.

## Original plans

| Phase | Tables |
|---|---|
| Later | `engineering_decisions`, `risk_assessments`. Simulations and tests live in their artifacts |
| SDLC Phase S1 (original proposal) | Lifecycle columns and core records are implemented in 0011 and 0012. See [SHARED_CORE_ARCHITECTURE.md](research/competitive-analysis/SHARED_CORE_ARCHITECTURE.md) for the original design |
| SDLC Phases S2–S6 (original proposal) | Some requirements, test runs, releases and trace links are implemented. CI orchestration, deployment and operations remain planned |

The plan above predates migrations `0011` and `0012`. Existing projects default to `lifecycle_type='engineering'`. Full CI, deployment and operations integration remains planned.

Differences from the original plan: `artifacts` holds one row per version, so it replaces `artifact_versions`. `ai_calls` plus the attempt count on each task replace `agent_runs`. Engineering plan requirements remain in artifacts. Software lifecycle requirements have their own versioned records. `agents`, `agent_capabilities`, `tools` and `tool_permissions` live in code. `users` and `project_members` remain deferred.
