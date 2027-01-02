# Architecture audit

> Historical snapshot from 2026-12-31. Some statements are superseded by later commits, including gates for PLANNING, DEVELOPMENT, QA and BUILD_RELEASE and committed CI. See [13_FINAL_READINESS_REPORT.md](13_FINAL_READINESS_REPORT.md) for current status.

**Later on the same day most of these findings were fixed.** This page keeps what was seen at the time. The state of each finding is in [08_DEFECT_REGISTER.md](08_DEFECT_REGISTER.md), the fixes are in [10_REMEDIATION_RESULTS.md](10_REMEDIATION_RESULTS.md).

Checked 2026-12-31 on the working tree over `62e3e5e`, with the uncommitted software lifecycle, CI and command palette.

**The tree changed during this check.** Other workers fixed `sdlc.py`, `db.py`, `providers.py`, `verdicts.py` and `main.py`. Line numbers of those files are from 00:55. Defects 1 to 4 below were real at the first run and are gone at the second.

How it was checked: reading the code, small scripts that list routes, tables, agents and unused names, and one script that starts Dagsmith in a temporary folder and drives the software lifecycle. The test suite was collected (1,996 backend tests at first, 2,021 after the other fixes) but **not run** for this document. "Its tests prove" says what the tests are written to check. Whether they pass is in the test results document. Defects marked "run" were reproduced. The others are marked "by reading, not run".

## Ratings

No subsystem is rated Production-ready. Nothing has been installed on a second PC, CI has never run on GitHub, and no board was ever connected (L28).

L numbers point to [the limitations register](../LIMITATIONS_REGISTER.md).

### Core

| Subsystem | Rating | Code | Its tests prove | They do not prove |
|---|---|---|---|---|
| Orchestrator | Implemented needs hardening | `backend/dagsmith/core.py:44` start, `:187` recover, `:239` why a task waits, `:267` claim, `:333` run. Three workers per project, state in SQLite | Order, gates, stop, retry, redo and restart with a scripted model | How good a real model's plan is. Planning ignores the kind of project (defect 5) |
| Agents | Implemented needs hardening | `agents.py`, 22 definitions, all with a run function | Fixed designs and rules, bad model answers, missing abilities | Work outside two machines: a plant waterer and a sorting machine (L1, L26, L61) |
| Ability registry | Implemented needs hardening | `registry.py:7`, `:10`; `maturity.py:21` | Every agent has an entry, and work without one is blocked | That the texts are current. The maturity table is out of date (defect 6) |
| Providers and model health | Implemented needs hardening | `providers.py:146`, `model_health.py:40`, `:68` | Request format, waiting, fallback, local-first choice, with false servers | That Anthropic or OpenAI accept the requests (L3). Model choice goes by names (L68) |
| Tool runner | Implemented needs hardening | `safety.py:158`, rights at `:92`, process limits at `:116` | Time, memory, output and process limits, hidden secrets, no board command without approval | Limits on files or network. There are none (L5) |
| Sandbox | Implemented needs hardening | `sandbox.py:117`, `:170`. Fixed image digest, no network | Refused files, limits, and live runs when Docker is there | Safety against a fault in Docker or its kernel (L52) |
| Approvals | Implemented needs hardening | `approvals.py:61`, `:90`, `:155` | One use, ten minutes, exact files, port and device | A real board (L28) |
| Hardware | Partial | `hardware.py:68` ports, `:140` load and listen | The full path with stand-ins | Any real upload or listening (L28). The Microfactory is refused on purpose (L69) |
| Projects, results, Git | Implemented needs hardening | `projects.py:33`, `:76`, `:98`, `:119` | Folder limits, links refused, a revision per save | Branches, comparison or going back. Lifecycle records are not in the project folder at all |
| Database and migrations | Implemented needs hardening | `db.py`, `migrations/versions/0001` to `0011`, 36 tables | Models match migrations; 0011 keeps existing rows | The owner's own data, which was still at 0009 in [the baseline](00_BASELINE.md) |
| Backup | Implemented needs hardening | `backup.py:47`, `:77` | Make, check, restore only into an empty folder | Regular backups. They are made only by hand (L12) |

### Engineering

| Subsystem | Rating | Code | Its tests prove | They do not prove |
|---|---|---|---|---|
| Electronics lab | Implemented needs hardening | `spice.py:284`, `ngspice_run.py`, `electronics.py`, 19 known circuits | Real ngspice against formulas when it is installed (tests marked `live`) | Real parts. Models are generic |
| LTspice and QSPICE links | Prototype | `spice.py:660` | Reading of made-up result files | One real run of either program (L44) |
| Electronics tool list | Implemented needs hardening | `eda_registry.py:251`, 18 tools | States follow evidence | That vendor facts are still current |
| Circuit boards | Partial | `pcb.py:95`, `:134`, `:199` | Placement and routing, KiCad's rule check, a board broken on purpose | A person's review, a factory's limits or a built board (L54). Own circuits only |
| Power supply design | Partial | `power_supply.py`, `reference.py:58` | Calculations, wiring rules, simulation, firmware tests | Anything built |
| Calculators | Implemented needs hardening | `calculators.py`, 47 formulas; choice by a model in `disciplines.py:538` | Known answers and units | That the model chose the right formula and inputs for an open question |
| Components | Implemented needs hardening | `components.py`, `component_library.json`, 40 parts | Quotes, choice by rule, missing numbers named | That a part suits you, or that a maker's page is unchanged (L67) |
| Auditor and verdicts | Implemented needs hardening | `verdicts.py:242`, `quality.py` | A model can doubt but never award a pass | Free wording. It often gives NOT TESTED (L66) |

### Microfactory

| Subsystem | Rating | Code | Its tests prove | They do not prove |
|---|---|---|---|---|
| Digital twin | Prototype | `twin.py:373`, `microfactory.py`, 18 fault cases | The controller's answer to each invented fault | Real times, sensors or motor (L59, L65) |
| Firmware | Partial | `microfactory_firmware.py:123`, `:147`, `:171` | It compiles for the ESP32. Its logic runs on the PC against the twin | Any run on an ESP32 (L59) |
| PC program | Partial | `microfactory_host/`, `microfactory_protocol.py:80` | Messages, damaged messages, records | A real serial line or camera |
| Vision | Prototype | `vision.py:239` | Colour and shape on pictures drawn by the same project | Photographs (L64) |
| Camera | Partial | `camera.py:124` | Bad devices and files, one picture per click, with stand-ins | A real camera. None was touched in this audit |

### Help, code and delivery

| Subsystem | Rating | Code | Its tests prove | They do not prove |
|---|---|---|---|---|
| Knowledge | Implemented needs hardening | `knowledge.py:182`, `:238`, `:342` | Quotes stand word for word in the document | That the quote is true or fits (L51). Scanned pages (L35) |
| Assistant | Implemented needs hardening | `assistant.py:61`, `:128` | A closed list of requests, and never an approval | Understanding by each real model |
| Reading aloud | Partial | `voice.py:123` | Requests go only to the owner's own server | Use without that server (L34) |
| Speech to text | Partial | `voice.py:73`, `:90` | Checks and errors with a stand-in | Any real recording. The engine is not installed (L33) |
| Code lab | Implemented needs hardening | `code_lab.py:124` | Exact file hashes and a click before a run | Other languages, packages or saved files (L53) |
| Software lifecycle | Partial | `sdlc.py`, `sdlc_domain.py`, migration `0011` | Records, versions, one gate (INCEPTION) and a human sign-off | The other nine stages. They have no gate and can never pass (`sdlc.py:510`) |
| Test plans, builds, releases, deployment, operations of your software | Not implemented | No table and no route | | |
| CI | Partial | `.github/workflows/ci.yml` | | It is not committed, so it has never run on GitHub |

### Screens (`frontend/src`)

| Area | Rating | Code | Note |
|---|---|---|---|
| Frame, menu, command palette | Implemented needs hardening | `App.tsx`, `navigation.ts`, `components/CommandPalette.tsx` | The palette only jumps. It starts nothing |
| Command center | Implemented needs hardening | `pages/CommandCenter.tsx` | |
| Projects and project page | Implemented needs hardening | `pages/Projects.tsx`, `pages/ProjectWorkspace.tsx:205` | A software project also shows all engineering tabs and Plan (defect 5) |
| Software lifecycle tab | Partial | `pages/Sdlc.tsx:130` | Only the first stage has a gate |
| Results workspace | Implemented needs hardening | `pages/Workspace.tsx` | |
| Agents | Implemented needs hardening | `pages/AgentCenter.tsx` | Shows the old maturity texts (defect 6) |
| Electronics, components, tests, knowledge, assistant, code lab | Implemented needs hardening | `pages/Electronics.tsx`, `Components.tsx`, `Testing.tsx`, `Knowledge.tsx`, `Talk.tsx`, `CodeLab.tsx` | Real API data |
| Microfactory and vision | Prototype | `pages/Microfactory.tsx`, `components/microfactory/VisionLab.tsx` | Labelled as simulated and as drawn pictures |
| Safety Center | Partial | `pages/SafetyCenter.tsx` | Never used with a board |
| Settings | Implemented needs hardening | `pages/Settings.tsx` | |

Screen tests use an invented backend. They prove what a page does with an answer, not that the real server gives that answer. The full click-through is by hand (`docs/TEST_STRATEGY.md:8`).

## Is the data on the screen real?

Yes, as far as reading shows. Pages load from `/api`. A search for sample, mock, demo, placeholder and random values in `frontend/src` found no invented data shown as live. It found:

- hints inside empty form fields;
- decoration: random dust around the agent core (`components/hologram/core.ts:94`);
- drawn pictures in the vision section, labelled "Made by code. These are not photographs".

Two things on screen can still mislead:

- The Agents page gets its texts from a table written by hand in `maturity.py`, and parts of it are old (defect 6).
- At the first run a lifecycle gate stayed "passed" after its basis changed (defect 2, fixed since).

The lifecycle summary always gives 0 verified requirements. That is honest: no test result can be linked yet.

This was a search and reading. Each screen was not compared with the database.

## Which agents run tools?

| Agent | What does the work |
|---|---|
| Embedded | Real compile with PlatformIO (`firmware.py:83`). A model chooses only the watering limits (`:115`). For the Microfactory no model is asked |
| Test | Compiles with Zig and runs the logic (`quality.py:47`, `:51`) |
| Simulation | Zig, ngspice and KiCad (`simulation.py:37`, `eda.py`) |
| Software | Checks and tests one fixed Python program (`software.py:36`, `:39`) |
| Mechanical | Formulas. CalculiX for one bar fixed at one end (`calculix.py`) |
| Electronics, documentation, procurement | Fixed code. No model and no outside engineering program |
| Research | A model picks from a fixed list. Code checks the quotes (`research.py:163`) |
| Electrical, robotics, vision, civil, chemical, vehicle, energy | A model picks formula and inputs, code calculates (`disciplines.py:538`) |
| Systems | A model proposes, code calculates (`architects.py:175`) |
| Independent auditor | Code gives the verdicts. A model may only add doubts (`quality.py:231`) |
| Debugging | Rules first, then a model's opinion (`troubleshooting.py:183`) |
| Intent engine, planner, invention architect | Model text only. Code checks its form and adds the scores (`agents.py:135`, `:141`, `architects.py:65`) |

The vision engineer calculates with formulas and never looks at a picture. The Vision section is separate code. No agent works on the software lifecycle. It is records that a person fills in.

## Defects

Defects 1 to 5 were run in a temporary folder without a real model: first with `%TEMP%\dagsmith-swarm\findings\arch_sdlc_repro.py ROOT`, then again with `arch_sdlc_repro2.py ROOT` after the fixes.

| # | Severity | State | Defect | Cause | Smallest fix |
|---|---|---|---|---|---|
| 1 | P2 | Fixed, run again: 409 | A new software project could start DEPLOYMENT with nothing recorded | `start_visit` checked only that no other stage was active | Done, `sdlc.py:1149` |
| 2 | P2 | Fixed, run again: stale | The INCEPTION gate stayed current after a new product brief or a new high risk without owner | `_gate_stale` compared only requirements | Done, `sdlc.py:416` |
| 3 | P2 | Fixed, run again: 409 | A stale gate still let the project move forward | The transition checked only the word `passed` | Done, `sdlc.py:557` |
| 4 | P2 | Fixed, run again: 422 | Forward could jump from INCEPTION to OPERATIONS | The order was never compared | Done, `sdlc.py:557` |
| 5 | P2 | **Open**, run again: 202 | Plan on a software project starts the engineering agents (intent engine and planner) | `core.py:44` does not look at `lifecycle_type` | Refuse with a clear message for software projects, and hide the button |
| 6 | P3 | **Open** | The Agents page understates what exists. By reading, not run: "one circuit family only" and "Watering only", while the registry has two machines | `maturity.py:24`, `:25`, `:27` against `registry.py:10` | Correct the three texts |
| 7 | P4 | **Open** | The OpenCV hint says "Added with the vision agent in a later phase". By reading, not run | `capabilities.py:75`. Vision came without OpenCV | Say it is not needed |
| 8 | P3 | Fixed in the tree at the last look, by reading | "Start stage" showed on every planned stage when none was open, but the server accepts only the first stage | `Sdlc.tsx:130` followed fix 1 a little later | Done. Not looked at in a browser |

Defects 1 to 4 touched records only. No program, file or board follows from a gate today.

## Coupling and duplication worth acting on

1. `sdlc.py` has about 1,290 lines: tables, rules, answers and routes together. Split it before the second gate is written, not after.
2. The rules of the INCEPTION gate exist twice, in `stage_gaps` (`sdlc.py:347`) and `evaluate_gate` (`:441`). They already differ: only the gate asks for success measures. Use one function.
3. `GET /projects/{id}/sdlc` writes stage rows if they are missing. Reading should not write. `projects.py:146` already creates them.
4. Kinds of project and stages are written in `sdlc_domain.py`, again as plain words in `projects.py:121`, and again in `frontend/src/lifecycle.ts`. A new stage needs three edits.
5. There are two scales for how far something is: `LEVELS` (`maturity.py:4`) and `MATURITY` (`registry.py:7`). That is how defect 6 came about.
6. The Microfactory's control logic exists in Python (`twin.py:136`) and in C++ (`microfactory_firmware_base/`). This is on purpose, and tests compare both. Every change must go into both.
7. `iso()` is the same in `main.py:122` and `sdlc.py:35`.

Names nothing uses, not even a test: `sdlc_domain.py:176` `LIFECYCLES`, `microfactory_protocol.py:28` `REASONS`. `sdlc_domain.py:175` `SOFTWARE_PROJECT_TYPES` and `spice.py:997` `known_answers` are used only by tests. Found by `findings\arch_dead.py`, which looks for names in text and can miss indirect use.

## Not checked

- No test suite, no real model, no Docker run, no screen in a browser.
- Speed and behaviour with a large database.
- Security in depth. That is a separate task.
- The unused-name search looks at top-level names only, not at methods, routes or styles.
