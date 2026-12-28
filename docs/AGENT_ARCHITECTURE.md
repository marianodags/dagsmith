# Agent architecture

**Built:** the registry, orchestrator, intent engine, planner, versioned artifacts and five specialists. **Not built:** 15 specialists, the context manager's memory scopes and the decision engine.

## An agent is a definition, not a running process

Each agent is one entry in `agents.py`: id, name, discipline, role, output type, file and a run function. A specialist also declares which artifacts it needs (`inputs`), which it waits for when they exist (`uses`), and whether you must approve its result (`gate`). The orchestrator works out the order from that, and adds a specialist the plan forgot. A new discipline is a new file and one registry entry.

The model role maps to `model_configurations.role`. An unset or failing role uses `default`. The Settings page sets only `default` for now.

## Dagsmith Core

| Part | Job |
|---|---|
| Intent engine (built) | Text to a validated `InventionBrief`: goal, kind, disciplines, limits, assumptions, questions, and safety topics found by rule |
| Planner (built) | `EngineeringPlan`: requirements, one task per specialist, acceptance checks, risks, and work nobody covers. Unknown agents are refused |
| Orchestrator (built) | Runs up to three ready tasks at once. State is in the database. A wrong answer goes back to the model with the reason, twice at most |
| Context manager | Gives each agent only the artifacts and memory scopes it needs |
| Decision engine | Stores options, criteria, choice, evidence, uncertainty |
| Safety engine | Classifies and approves operations, outside any prompt |

Rules: agents exchange Pydantic artifacts, never free text. An artifact is never overwritten; a change makes a new version. A failed validation is a task failure, not a warning. Only transient errors are retried.

## Artifact states

`proposed` → `generated` → `static_checked` → `compiled` → `simulated` → `bench_tested` → `physically_tested` → `independently_verified`

States in use now: `proposed`, `sources_checked`, `partly_confirmed`, `static_checked`, `compiled`, `logic_tested`, `audited_on_paper`, `problems_found`. Code sets the state after its own check. Text from a model can never move an artifact forward.

## Specialists that work today

| Agent | The model decides | Code decides |
|---|---|---|
| Research Scientist (`research.py`) | Which known blocks fit, what is missing | Part list, and whether each number's line is in the maker's document |
| Electronics Engineer (`circuit.py`) | Nothing | Wiring, parts list and design rules |
| Embedded Engineer (`firmware.py`) | Watering limits, inside hard bounds | Pins from the approved circuit, tested firmware base, real compile |
| Test Engineer (`quality.py`) | Nothing | Runs Dagsmith's own logic tests; refuses changed code |
| Independent Auditor (`quality.py`) | An opinion per requirement | Its own rechecks of wiring, pins, sums and file hashes |

## All specialists

| Phase 3 | Phase 7 |
|---|---|
| Invention Architect, Scientific Research, Systems, Electronics and PCB, Embedded, Software, Simulation, Test and Validation, Independent Auditor, Documentation | Electrical, Mechanical, Robotics, AI and Vision, Civil and Structural, Chemical and Materials, Aerospace and Automotive, Energy and Power, Procurement, Debugging |

A specialist ships only when it has checks of its own (calculation, tool or rule), not just a persona. The auditor recomputes from the stored files and never reads the author's conclusions first. What it cannot check it marks `unverified`.
