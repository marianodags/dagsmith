# Architecture

## Assessment at the start (28 December 2026)

- The folder was empty: no code, no tests, no Git repository, nothing to preserve.
- Found on the computer: Python 3.11 to 3.14, Node 26, Git, uv, Ollama with four models.
- Not found: PlatformIO, Arduino CLI, KiCad, ngspice, Wokwi CLI, FreeCAD, Docker, a C++ compiler.
- Hardware: 15 GB RAM and a 4 GB RTX 3050 Ti. A 7B local model fits only partly on the GPU.
- So every component was missing. PlatformIO and Zig C++ were then added in a project-local environment.

## Shape

One modular program (a modular monolith). Solid boxes exist; dashed boxes are planned.

```mermaid
flowchart TB
  UI[React dashboard] --> API[FastAPI, this computer only]
  Voice[Voice, phase 8]:::plan -.-> Core
  API --> Projects[Projects and Git folders]
  API --> Prov[AI provider layer]
  API --> Caps[Tool discovery]
  API --> Core[Dagsmith Core: orchestrator]
  Core --> CoreAgents[Intent engine and planner]
  CoreAgents --> Prov
  Core --> DB
  Core --> Projects
  Core -.-> Agents[Specialist agents, phases 3 and 7]:::plan
  Agents -.-> Prov
  Agents -.-> Tools[Tool adapters, phase 5]:::plan
  Tools -.-> Safe
  Caps --> Safe[Safety runner and audit]
  Projects --> Safe
  Projects --> DB[(SQLite)]
  Prov --> DB
  Safe --> OS[Installed programs]
  classDef plan stroke-dasharray: 5 5
```

## Folders

```
backend/dagsmith/
  main.py          HTTP API
  db.py            tables and migration start
  core.py          orchestrator: tasks, retry, cancel, restart
  agents.py        agent registry, intent engine, planner, safety topics
  projects.py      project records and folders
  providers.py     AI providers, keys, retries, fallback, usage
  capabilities.py  installed tool discovery
  safety.py        operation classes, audit, the only program runner
  migrations/      Alembic
backend/tests/     frontend/src/     docs/     data/     projects/
```

Planned additions: `agents/` split into one file per specialist when they arrive, `tools/` one file per adapter, `knowledge.py`, `voice.py`.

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
| D7 | No vector database at first | SQLite plus NumPy is enough for one person's library | Planned, phase 4 |
