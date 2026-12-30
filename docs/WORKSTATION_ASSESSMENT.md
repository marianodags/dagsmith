# Workstation 1.0: assessment and plan

Written on 2026-12-29 from four read-only audits of the code (core, screens, security, engineering). The faults marked "read" were checked again in the source by a second reader. "Tried" means the auditor made the fault happen in a temporary copy.

## 1. Architecture

```
Browser (React, hash routes, one shared poll of /api/work)
   |  bearer token, 127.0.0.1 only
FastAPI (main.py + assistant, voice, knowledge, hardware routers)
   |
Orchestrator (core.py): SQLite tasks, dependencies, gates, attempts
   |-- agents (agents.py): 22 definitions, each one run function
   |      |-- Context.ask  -> providers.py -> AI model, answer checked against a schema
   |      `-- Context.tool -> safety.run_tool -> PlatformIO, Zig, KiCad, Python
   |-- projects.py: folder and Git history for each project
   `-- approvals.py: the only way to a physical action (hardware.py)
```

## 2. What exists and works

Projects with Git history, planning with a schema, 22 agents, a circuit gate that needs a person, ESP32 firmware that compiles, 32 logic tests, a soil simulation, documents, a library with exact quotes, reading aloud, backups, approvals for physical actions, 3D views. 640 backend tests and 90 screen tests at the start of this work.

## 3. Screens

Eight pages, all with real data. Missing: a page for simulations and tests, an audit that found problems in "Needs your attention", what each agent needs and delivers, a work area that shows results, proof and inspector together. Faults found: a stale project status, a missed failure message, safety events that vanish behind 200 others, a chat draft that is lost, an empty number field that blocks a request.

## 4. Backend

The database holds all state and survives a restart. Faults found, all fixed and tested on 2026-12-29:

| ID | Fault | Checked |
|---|---|---|
| B1 | Starting Dagsmith twice stops the first one's work | read, tried |
| B2 | A task can stay blocked forever after a restart | read, tried |
| B3 | Approved or retried work waits for an unrelated running task | read, tried |
| B4 | Stop does not stop file writes and compiles | read, tried |
| B5 | A slow Git save locks the database for everybody | read, tried |
| B6 | A backup of a missing or empty database "succeeds" | read, tried |
| B7 | Git history in a restored backup can be unreadable | tried |
| B8 | A specialist never sees its own task description | read |

## 5. Agents

See `backend/dagsmith/maturity.py`, which the app shows. Nothing is above level 4, and level 4 is firmware logic for watering only.

## 6. Integrations

| State | Tools |
|---|---|
| Used in real runs | Git, PlatformIO, Zig, Python |
| Code ready, never tested live in the app | KiCad 10.0.9 |
| Present, reported as missing | ngspice (KiCad brings `ngspice.dll`), Docker (installed for one user, not on PATH) |
| Present, not used | FreeCAD (with the CalculiX solver), Arduino CLI, Ollama's server |
| Absent | ESP-IDF, ROS 2, Gazebo, OpenCV, Wokwi CLI, faster-whisper |

## 7. Security risks

| ID | Risk | Level | Checked |
|---|---|---|---|
| C1 | Git saves into a parent repository when a project has no history of its own | High | fixed on 2026-12-29, tested |
| C2 | A crafted Git setting in a project or restored backup runs a program | High | fixed on 2026-12-29, tested |
| C3 | Programs started by a tool can outlive its time limit. No memory or processor limit | Medium | fixed on 2026-12-29, tested |
| C4 | A caller without the token could fill the memory | Medium | fixed on 2026-12-29, tested |
| C5 | `/docs` was open and loaded scripts from another website | Medium | fixed on 2026-12-29, tested |
| C6 | The safety class of a program is only what the caller says | Medium | fixed on 2026-12-29, tested |
| C7 | Other accounts on this computer may read the project folder | Medium | for you to decide |

No text written by an AI model is run as a program today. Approval of physical actions works once, for ten minutes, for one exact file and board. No path from voice or chat to an approval was found.

## 8. Tests at the start

639 backend tests passed and 1 was skipped. 90 screen tests passed. The firmware compiled. Nothing ever ran on a board.

## 9. Plan

The parts above describe the start. This table says how far it is now.

Each line is one slice: change, test, document, next.

| Order | Phase | Slice | State |
|---|---|---|---|
| 1 | 2, 3 | C1 to C6 and B1 to B8 | Done |
| 2 | 1 | Screen faults, audit warning, agent details, tests page, engineering workspace | Done |
| 3 | 4 | Self-test for each tool with date and version. Circuit simulation with KiCad's ngspice | Done |
| 4 | 5 | Your bench results count in the report and audit, with measured values. Which input versions and tool versions made a result | Done |
| 5 | 6 | A beam in CalculiX beside the formula, with a mesh check | Done |
| 6 | 5 | Agents may quote your library | Done on 2026-12-30 |
| 7 | 7 | Speech to text with faster-whisper. Needs your yes to install | Waits for you |
| 8 | 8 | Security review, separate audit, release report | In work |

Not planned, because nothing here needs them yet: ROS 2, Gazebo, ESP-IDF beside PlatformIO, Wokwi, automatic board layout, a workflow framework.

## 10. Complete laboratory: gaps and ranked plan

Written on 2026-12-30 against the order for a complete invention and engineering laboratory. The state column is changed only when the proof exists.

| Order | Gap | Why this place | State |
|---|---|---|---|
| 1 | No sandbox, so no code from a model can run | Security comes before every feature that needs code | Done. A person starts each run |
| 2 | No footprints, board, board rule check or Gerber files | The largest hole in the electronics workflow | Done for the watering circuit |
| 3 | One circuit family only. No second reference project | Proves that the workflow is not built around watering | Done on paper: a programmable power supply, calculated, simulated, compiled and laid out. Never built |
| 4 | Too few known circuits, weak waveform tools, no part browser | Daily use of the electronics lab | Done: 19 known circuits, cursors, part browser |
| 5 | Specialists cannot quote your library | Better sources for every discipline | Done. Each quote is checked word for word |
| 6 | Materials and aerospace have no engineering behind them | Honest labels exist, so this can wait | Planned |
| 7 | No speech to text | Needs a download and your yes | Waits for you |
| 8 | LTspice and QSPICE are not installed | Their licences are yours to accept | Waits for you |
| 9 | Final separate audit and release report | Only useful after the rest | Planned |

The irrigation project is the first reference project. It stops at its circuit until a person approves it.
