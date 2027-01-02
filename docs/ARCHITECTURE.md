# Architecture

## Assessment at the start (28 December 2026)

- The folder was empty: no code, no tests, no Git repository, nothing to preserve.
- Found on the computer: Python 3.11 to 3.14, Node 26, Git, uv, Ollama with four models.
- Not found: PlatformIO, Arduino CLI, KiCad, ngspice, Wokwi CLI, FreeCAD, Docker, a C++ compiler.
- Hardware: 15 GB RAM and a 4 GB RTX 3050 Ti. A 7B local model fits only partly on the GPU.
- So every component was missing. PlatformIO and Zig C++ were then added in a project-local environment.

## Shape

One modular program (a modular monolith).

```mermaid
flowchart TB
  UI[React command center] --> API[FastAPI, this computer only]
  API --> Talk[Assistant and voice]
  API --> Lib[Knowledge library]
  API --> Core[Dagsmith Core: orchestrator]
  API --> HW[Hardware and approvals]
  Talk --> Core
  Talk --> Prov[AI provider layer]
  Talk --> Speech[KokoroTTS, faster-whisper]
  Core --> Agents[22 agents]
  Agents --> Prov
  Agents --> Safe[Safety runner and audit]
  HW --> Safe
  Core --> Projects[Projects and Git folders]
  Core --> DB[(SQLite)]
  Lib --> DB
  Safe --> OS[PlatformIO, Zig, Git, esptool]
```

## Folders

```
backend/dagsmith/
  main.py          HTTP API
  db.py            shared tables and migration start
  core.py          orchestrator: tasks, decisions, retry, cancel, restart
  agents.py        agent registry, intent engine, planner, safety topics
  base.py          what an agent gets and gives back
  research, circuit, firmware, quality, architects, software, simulation, eda,
  documentation, disciplines, calculators, troubleshooting    the specialists
  assistant.py     conversation, a closed list of intents
  voice.py         speech to text, reading aloud
  knowledge.py     documents, search, quoted answers
  academic.py      papers, ordered chapters, references, controlled citations, local exports
  approvals.py     one-time approvals for physical work
  hardware.py      boards, loading firmware, listening, bench results
  providers.py     AI providers, keys, retries, waiting, fallback, usage
  projects.py      project records, folders, files
  capabilities.py  installed tool discovery
  backup.py        backup and restore
  safety.py        operation classes, audit, the only program runner
  migrations/      Alembic
backend/tests/     frontend/src/     docs/     data/     projects/     backups/
```

The screens are described in [Frontend](FRONTEND.md).

## Decision log

| ID | Decision | Why | Status |
|---|---|---|---|
| D1 | The embedded assistant from the first prompt becomes Dagsmith's electronics, embedded, simulation, PCB and debugging specialists | Two systems would duplicate projects, tools and safety | Accepted by default, tell me if wrong |
| D2 | Custom database-backed orchestrator, not LangGraph | The lifecycle is a fixed graph with approvals already stored in our database. Revisit if workflows need dynamic branching | Built. About 200 lines, no framework needed so far |
| D3 | Keys in the Windows keychain, with environment variables as an option | They never touch the database, logs or UI | Built |
| D4 | One HTTP provider module instead of vendor SDKs | Four kinds share two wire formats | Built |
| D5 | PlatformIO in `.venv-tools` | Its pinned web libraries can conflict with the server's | Built |
| D6 | GPL and LGPL tools run only as separate programs | Keeps their licences away from our code | Rule |
| D8 | Safety topics come from fixed rules, not from the model | A model can forget one | Built |
| D9 | After a restart, interrupted work waits for you | Resuming by itself could spend money unseen | Built |
| D7 | No vector database | SQLite full-text search is enough for one person's library | Built |
| D10 | One read-only route, `/work`, for everything that is going on | The screens would otherwise ask twice per project every few seconds | Built |
| D11 | Your own KokoroTTS for reading aloud, with no other voice | You chose it | Built |

## Project evidence and Studio

The FastAPI application exposes Studio previews and saves passing reference designs as versioned `studio_designs` snapshots. A saved snapshot supplies the handoff ZIP and simplified DC simulation plan. Simulation results use the existing electronics run records and retain the source design reference.

Research notes use project-linked records introduced in migration `0015`. The copilot can include relevant notes in its project context. Portfolio and study views summarize stored evidence. They do not establish new test results. The project workspace searches the artifact versions it has loaded.

The shared `/work` response contains active projects, latest-round tasks and artifact summaries. The backend batches its reads across projects. The frontend polls this response while visible and refreshes model settings when they change or the connection returns.

See [Embedded Studio](electronics/EMBEDDED_STUDIO.md), [Database design](DATABASE_DESIGN.md) and [Frontend](FRONTEND.md) for details.

## SDLC extension

The checkout includes an SDLC foundation and repository workflows through migrations 0011 and 0012. The original design table below describes the earlier proposal. Current code includes project classification, stage visits and gates, requirements, stories, risks, ADRs, milestones, trace links, repository change proposals, test runs, inspections and local release records. The frontend includes SDLC screens. Full CI orchestration, deployment and operations remain outside the implemented scope. See `sdlc.py`, `repositories.py`, `sdlc_domain.py` and `frontend/src/pages/Sdlc.tsx` for current behavior.

The existing Engineering Project Lifecycle and Dagsmith Core stay as they are. A coordinated Software Development Lifecycle (SDLC) and a Hybrid lifecycle are designed as additions around Core, not a replacement for it. Full design and phased plan are in [docs/research/competitive-analysis/](research/competitive-analysis/); start with `SOFTWARE_DEVELOPMENT_LIFECYCLE_DESIGN.md` and `SHARED_CORE_ARCHITECTURE.md`.

| Area | At design time | Original proposal |
|---|---|---|
| Project model | `projects` has status, disciplines and description; no lifecycle or software type | Add `lifecycle_type` (`engineering` default, `software`, `hybrid`) and `project_type` (13 SDLC types plus engineering) by additive migration |
| Lifecycle stages | Engineering flow is task/artifact driven; no enforced stage records | Separate lifecycle stage records for the 10 engineering stages and 10 SDLC stages; keep `Project.status` backward compatible |
| Requirements and traceability | Requirements live inside the versioned `EngineeringPlan` | Requirements, user stories, acceptance criteria, risks, ADRs and trace links as queryable records linked to versioned artifacts |
| QA | Fixed firmware logic tests and manually entered bench results | Generic test plans, cases and runs with six states: `not_executed`, `passed`, `failed`, `skipped`, `blocked`, `inconclusive`; compilation never counts as verification |
| Delivery | Local project Git auto-commit only; no CI, build, release, deployment or operations subsystem | Git branches/changes/review, CI adapter (CI first), builds/releases with channels, staging and approval-gated production deployment, operations records |
| Agents | 22 agent definitions (2 Core + 20 specialists) | Keep current 22; add SDLC roles as registry definitions with explicit inputs, outputs, permissions and review boundaries; no 20 new processes |
| Tools | `capabilities.py`, `eda_registry.py`, `toolcheck.py`, single `safety.run_tool` | Unified adapter manifest and permission levels 1–11 mapped onto existing `SafetyClass` and approvals; MCP and desktop automation deferred |
| Voice | KokoroTTS `am_liam`, optional local faster-whisper STT; assistant cannot approve | Same Core and same authorization rules; voice can query and propose, never approve physical, production, destructive or other high-impact actions |

Design decisions D12–D25 in [ARCHITECTURE_DECISION_RECORDS.md](research/competitive-analysis/ARCHITECTURE_DECISION_RECORDS.md) extend D1–D11. The [SDLC roadmap](research/competitive-analysis/IMPLEMENTATION_ROADMAP.md) records the proposed phases. Use the implementation and migrations to determine which parts have shipped.

## Academic extension

The working tree includes an academic-paper module. `academic.py` and migration `0013_academic_papers.py` add papers, ordered chapters and references linked to projects, artifacts and the knowledge library. Models draft outlines and chapters with the `academic_writer` role; code strips model-supplied citation markers and adds numbers only for references already in the paper. Library reference quotes are checked word-for-word against stored document chunks on the selected page. Local exports are Markdown, HTML, DOCX and PDF. The frontend page is `frontend/src/pages/Academic.tsx`. Online citation lookup, plagiarism checks, institution templates and submission are out of scope. Migration `0013` is uncommitted and the real local database remains at `0012` until owner approval.
