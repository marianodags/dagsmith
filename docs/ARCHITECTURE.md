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
