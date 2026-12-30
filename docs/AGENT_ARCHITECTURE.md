# Agent architecture

**Built:** the registry, orchestrator, intent engine, planner, versioned artifacts and all 20 specialists. With the planner and the intent engine there are 22 agents. **Not built:** memory scopes and a decision engine.

## An agent is a definition, not a running process

Each agent is one entry in `agents.py`: id, name, discipline, role, output type, file and a run function. A specialist also declares which artifacts it needs (`inputs`), which it waits for when they exist (`uses`), and whether you must approve its result (`gate`). The orchestrator works out the order from that, and adds a specialist the plan forgot. A new discipline is a new file and one registry entry.

The model role maps to `model_configurations.role`. An unset or failing role uses `default`. Settings can set both.

## Dagsmith Core

| Part | Job |
|---|---|
| Intent engine (built) | Text to a validated `InventionBrief`: goal, kind, disciplines, limits, assumptions, questions, and safety topics found by rule |
| Planner (built) | `EngineeringPlan`: requirements, one task per specialist, acceptance checks, risks, and work nobody covers. Unknown agents are refused |
| Orchestrator (built) | Runs up to three ready tasks at once. State is in the database. A wrong answer goes back to the model with the reason, twice at most |
| Context (built) | Gives each agent the current round's results, the text of its own task and your reason for doing it again |
| Decision engine | Not built. Your decisions are stored, but no list of options with their criteria |
| Safety engine | Classifies and approves operations, outside any prompt |

Rules: agents exchange Pydantic artifacts, never free text. An artifact is never overwritten; a change makes a new version. A failed validation is a task failure, not a warning. Only transient errors are retried.

## Artifact states

States in use: `proposed`, `sources_checked`, `partly_confirmed`, `static_checked`, `compiled`, `logic_tested`, `logic_simulated`, `simulated`, `calculated`, `traced_on_paper`, `assembled`, `diagnosed`, `audited_on_paper`, `problems_found`. Code sets the state after its own check. Text from a model can never move an artifact forward. No state means physically verified. What you report from the bench is stored apart, and counts in the audit and the documents as "reported by the user".

Each result also stores the versions of the results it was made from, and the programs that ran, with their version when Dagsmith knows it (`artifacts.made_with`).

## Specialists that work today

| Agent | The model decides | Code decides |
|---|---|---|
| Research Scientist (`research.py`) | Which known blocks fit, what is missing | Part list, and whether each number's line is in the maker's document |
| Electronics Engineer (`circuit.py`) | Nothing | Wiring, parts list and design rules |
| Embedded Engineer (`firmware.py`) | Watering limits, inside hard bounds. Nothing for the Microfactory | Pins from the approved circuit, a tested program for each of the two machines, real compile |
| Test Engineer (`quality.py`) | Nothing | Runs Dagsmith's own logic tests; refuses changed code |
| Independent Auditor (`quality.py`) | An opinion per requirement, with a quote | Its own rechecks of wiring, pins, sums and file hashes, and that each quote is in the real files or results |
| Invention Architect, Systems Engineer (`architects.py`) | Concepts and scores, links between requirements and design | Weighted sums, power budget, which links really exist |
| Software Engineer (`software.py`) | Nothing it runs | A tested PC program that logs readings |
| Simulation Engineer (`simulation.py`, `eda.py`) | Nothing | Runs the real pump logic against invented soil, writes ngspice and KiCad files and runs both programs |
| Documentation Engineer (`documentation.py`) | Short texts | Facts, numbers and warnings taken from the results |
| Eight calculators (`disciplines.py`, `calculators.py`) | Which fixed formula fits, and which numbers in your text are its inputs | The formula, the units, and whether a number really is in your text. A bar fixed at one end is also computed by CalculiX |
| Procurement, Debugging (`troubleshooting.py`) | An opinion, labelled | Quantities and spares, causes found by rule in a serial log |

## All specialists

| Phase 3 | Phase 7 |
|---|---|
| Invention Architect, Scientific Research, Systems, Electronics and PCB, Embedded, Software, Simulation, Test and Validation, Independent Auditor, Documentation | Electrical, Mechanical, Robotics, AI and Vision, Civil and Structural, Chemical and Materials, Aerospace and Automotive, Energy and Power, Procurement, Debugging |

A specialist ships only when it has checks of its own (calculation, tool or rule), not just a persona. The auditor recomputes from the stored files. Its verdicts need no AI model. What it cannot check it marks as NOT TESTED or BLOCKED. `registry.py` lists what each agent can do, and the queue refuses work that no entry covers.

## SDLC specialist roles (proposed, not built)

The 22 agent definitions above remain unchanged. The proposed SDLC and Hybrid design adds 20 role definitions (Product Manager, Business Analyst, Requirements Engineer, Software Architect, UI/UX Designer, Frontend/Backend/Full-Stack Developer, Database Engineer, API Integration Engineer, QA Engineer, Test Automation Engineer, Security Engineer, Performance Engineer, DevOps Engineer, CI/CD Engineer, Release Manager, Site Reliability Engineer, Maintenance Engineer, Independent Code Auditor) inside the same registry pattern, not as separate processes. Each role has explicit inputs, structured outputs, tool permissions and review boundaries; roles reuse existing agents and checks where possible. Full role matrix, review chains, permissions and mapping to current agents are in [research/competitive-analysis/AGENT_ARCHITECTURE.md](research/competitive-analysis/AGENT_ARCHITECTURE.md).
