# Changelog

## Academic stabilization (working tree), 2 January 2027

- Hardened academic validation: changing a reference page now re-verifies its existing quote, and chapter text rejects secrets and invisible characters like paper metadata.
- Cleaned invalid XML and PDF control characters during export and expanded escape/control-character tests.
- Added a temporary-database migration test for `0013` upgrade/downgrade with existing project data preserved.
- Added `Academic` page tests for paper creation, tabs, chapter drafting, library references, delete confirmation and error reload.
- Aligned active architecture, database, frontend, roadmap and limitations docs with the academic module. The real database stays at `0012` until owner approval.

## Personal-use readiness cleanup, 2 January 2027

- Updated the README, user guide, CI guide and roadmap to match the implemented lifecycle gates (INCEPTION, PLANNING, DEVELOPMENT, QA, BUILD_RELEASE) and the actual local check script.
- Extended `check.cmd` to run every check step from CI after dependencies are installed: `pip check`, Python compile check, temp-home migration smoke check, non-live backend tests, frontend dependency audit, typecheck, tests and build.
- Removed the duplicate tracked `backend_copy/` tree, the stale orphaned `dependencies.txt` freeze and the leftover `validation-notes.md` file.
- Recorded the Pillow advisory status: latest 13.0.0 is affected via `ImageMath` (not used by Dagsmith), with no patched release on 2 January 2027; accepted for single-operator local use.
- Refreshed production-readiness documents so they no longer describe older commits, old test counts or unfinished fixes as current.
- Verified Docker Desktop 29.8.2 with the pinned sandbox image: the real Docker sandbox and repository test files passed 81/81 tests with no skips.

## 0.5.0, not released yet

- Real photos of parts beside the circuit symbols: on the example cards, for the chosen part of a circuit, and for motors and controller boards under Components. All are free of rights, with a list of sources.
- Software lifecycle: a project can be software or hybrid. It has requirements with versions, stories, risks, decisions, milestones, and gates that you approve for exactly the proof you saw.
- Repositories: Dagsmith works on its own copy of your Git repository. A change is a commit that you read, test in the locked Docker container, approve and apply as a new branch. Your own files and branch stay as they are.
- Test runs, inspections and local releases with checksums, each with its own page in the project. A release needs an applied change and a passed QA gate. Nothing is deployed.
- Fixed: a failing `*_test.py` file was left out and the run still said "passed". Such a run is now "blocked".
- Fixed: the screen could not approve a gate or close a high risk.
- Fixed: the audit did not read the short requirement "Water when dry".
- Electronics lab: simulate a netlist with KiCad's ngspice, compare runs, change part values, tolerances and Monte Carlo, and save files for other programs. Known circuits show the simulated value beside the formula.
- A registry of 18 electronics tools with an honest state from 1 to 8, and a page that suggests a tool. Two work here, the other 16 are not installed.
- The pump switch is simulated for real: about 5.5 V at switch-off with the diode, about 496 V without it. KiCad checks the schematic.
- CalculiX computes the Mechanical Engineer's bar beside the formula, with two meshes. A bend that only the bricks show counts against the limit.
- Bench results take a measured value and a unit, and count in the audit and the documents as reported by you. A failed one is a problem.
- Each result says which versions of other results and which programs made it.
- "Do it again" for one finished task, with your reason.
- Self-tests for engineering tools, with date and version.
- Code lab: a model writes a small Python program with tests, or you paste one. You read it, press a button, and it runs in a locked Docker container without network. Nothing written by a model runs outside it.
- Boards: the watering circuit becomes a two-layer KiCad board with KiCad's rule check, Gerber and drill files and a parts list. Never reviewed or built.
- A second reference project, a programmable DC power supply: calculations, sources, simulation, firmware with tests, board and safety review. It is on the Electronics page and was never built.
- Watering: a second diode keeps USB power away from the pump, also with the hand switch on. The design rules, the audit and a bench test each check it. The board sends real CSV lines, and three bench tests are new: USB and pump, wet limit, saved log.
- Six more known circuits, two cursors, zoom, CSV and a second run in the waveform view, net highlighting in the schematic, and a browser for KiCad's 22,937 library parts.
- Library quotes: every specialist that asks a model sees fitting passages of your own documents and may quote them. Code checks each quote word for word, drops false ones and says how many. Shown under each result and in the project report.
- Microfactory: requirements, architecture and a digital twin of a small sorting machine, with 18 fault scenarios, its own page and kept runs. Simulated only.
- Microfactory electronics: real parts with sources, calculations, wiring rules, simulations beside formulas, KiCad schematic and board, risks and bench steps. Research and the Electronics Engineer can hand it over in a project, and you approve it there. Never built.
- A failed task stops only the tasks that need its result. The others go on, and are done again when a retry works. Your approval still stops everything behind it, also through a failed task in between.
- Fixed: the Electrical Engineer guessed a 7.5 A fuse beside a Microfactory circuit with 2 A, and it passed. In a new plan it now waits for your approval of the circuit and uses its numbers. For the Microfactory code fills them in and no model is asked. For other circuits the model sees the parts, and an answer with another fuse than the circuit has is refused. New: a calculation for switch and relay contacts.
- The Mechanical Engineer calculates belts on rollers and an arm or chute turned by a servo. For the Microfactory it uses the numbers of the design, not a guess and not the 25 mm roller of an older plan.
- AI providers: Dagsmith reads each provider's model list, remembers which model failed and why, and lets it rest. If a model is gone, busy or too small for the question, the next fitting one answers, and the hop is on record. It picks other models by itself only from a provider on this computer, or where you allow it. Settings shows the health of each provider and model.
- The audit gives each requirement a verdict from evidence that code found: PASS, FAIL, BLOCKED, NOT TESTED or NOT APPLICABLE. It needs no AI model. An AI model may add concerns, never a pass. The real stop button has its own line and stays NOT TESTED until you report a bench test.
- 47 fixed formulas, 32 before: conveyor flow, belt grip, shafts with bending, bearings, chutes, beams, motors and starting, fuse against starting current and wire, wire heat, connectors and power budget. Each names its assumptions and limits, and a test checks the units.
- Components: 40 real parts whose numbers code found on the makers' pages, a choice by rule with reasons and missing numbers, and your review for safety parts.
- Vision: colour and shape from picture files by fixed rules, measured on drawn pictures. One picture from a camera, only when you press the button.
- Microfactory firmware for the ESP32, with its own tests, a real compile, and all 18 fault scenarios against the compiled logic. A PC program for its pictures and records. Never on a board.
- A list of abilities: what each agent can do, how it is checked and where it ends. The planner uses it. Work that no entry covers is blocked before it starts.
- A failed task says what kind of trouble it is and what helps. Dagsmith tries a passing trouble again by itself, twice at most. It never repeats a missing ability.
- Firmware for a machine without its own safety checklist cannot be loaded onto a board.
- Boards come with their schematic, for KiCad and as a PDF.
- Fixed: KiCad's board report could name the wrong one of several equal parts, because Dagsmith gave copies the same ids.
- Fixed: a test run started from a script that had already loaded Dagsmith emptied the real database. Tests now refuse to start outside their own temporary folder.
- A livelier design: a 3D agent core, a color and a moving drawing for each page, a picture for each agent, dials for test results, circuit symbols on the examples, and the newest circuit first in the workspace. A page for all simulations and tests.

Fixed after four audits of the code:

- Starting Dagsmith twice stopped the first one's work. A task could stay blocked forever after a restart, or wait for one it did not need.
- "Stop" did not stop file writes and compiles, and a slow Git save locked the database.
- A backup of an empty database "succeeded", and Git history in a restored one could be unreadable.
- Specialists never saw their own task text.
- Git could save into another repository, or run a program from a crafted setting.
- Programs could outlive their time limit. They now end with it, and have a memory limit.
- A caller without the token could fill the memory, and an open page loaded scripts from another website.

## 0.4.0, 29 December 2026

- New name: Dagsmith. Keys saved under the old name still work.
- New screens: command center, project workspace, agent center, engineering workspace, assistant, knowledge, safety center, settings. See [Frontend](FRONTEND.md).
- All 20 specialists: concepts, systems, PC software, simulation, documents, eight calculators, procurement and debugging joined the first five.
- Knowledge: add documents, search them, and get answers with exact quotes.
- Conversation, typed or spoken. Answers can be read aloud by your own KokoroTTS server.
- Safety Center: a physical action needs your approval for exact files, port and board. It lasts ten minutes and works once.
- Backup and restore.
- A project's files can be read in the app.
- When a model provider says how long to wait, background work waits. Answers that were cut off get more room.
- The audit names every calculation that failed and counts the requirements that nothing covers.
- The board reports its seconds since start, and the PC program goes on after a pulled cable.
- Bench tests for the pump's current and for the emergency stop. A plan that calls the USB cable the stop gets a warning before you approve.
- 3D holograms: turn, zoom and click the circuit's parts, and replay every simulated situation.
- A model that thinks aloud before its answer is understood, and gets more room when it was cut off.
- The auditor reads the real firmware, PC program and documents. "Covered" needs an exact quote from them, checked by code. Without one it says "Not proven".
- The pump has a daily limit. After that much pumping in 24 hours it locks until a person sends RUN, so a leak cannot run on. The count survives restarts.

Fixed after two independent reviews:

- After any restart the pump could start at once and forget STOP and LOCKED. It now rests first, or stays off.
- A loose sensor wire could read as dry soil. A resistor now pulls it to zero, which counts as a fault.
- The 2 A fuse might not open on a short with this supply. It is 1 A now.
- Runs cut off by a sensor fault did not count as failed, and noise could pass for wetter soil.
- The bench test list was in the wrong order and mixed USB with the 5 V supply.
- Files placed in a project could run or be compiled during a build, and Git settings in a project could run a program.
- "Stop" ignored hardware work, could be lost in a race, and a new plan could silently drop a waiting decision.
- Firmware could be approved for a board without passed logic tests.
- More kinds of keys are removed from logs and messages.

Fixed after two more independent reviews, of the new screens and the code behind them:

- "Stop" did not reach a task that waited for a rate limit. It kept asking the model, and a new plan hung behind it.
- One question could wait for rate limits for over an hour. Now 15 minutes in all, whichever model answers.
- The audit said "all checks passed" next to a calculation that failed.
- A watering circuit without a soil sensor passed every rule and asked for your approval. It is refused now.
- An archived project could be planned, and work in it was invisible.
- Text for a program on this computer, such as KokoroTTS or Ollama, could go through a system proxy.
- The file view followed a linked top folder out of the project.
- Speech to text waited for KokoroTTS, which it does not need.
- The keyboard lost its place after a dialog or a change of page. Input borders and hints were too faint.

## 0.3.0, 29 December 2026

- Five specialists: Research Scientist, Electronics, Embedded, Test and Auditor.
- You approve or reject a circuit before firmware is written. One approval counts for one version only.
- ESP32 watering firmware, compiled by PlatformIO, with 17 logic tests run on this PC.
- Screens for parts, wiring, firmware, tests and audit.
- The planner now offers only specialists that exist, and lists work nobody covers.
- Files you changed by hand are committed before Dagsmith writes over them.
- Fixed after reading a live run: the pump had no fuse and no hand switch, and the auditor did not see the wiring.

## 0.2.1, 28 December 2026

- Settings no longer asks for a key for Ollama.
- First plans with real cloud models, through FreeLLMAPI.

## 0.2.0, 28 December 2026

- Phase 2: intent engine, planner, agent registry, orchestrator, versioned artifacts, safety topics by rule, plan and agent screens.
- Stop, retry, plan again, and recovery after a restart.
- Saving a project now sends only the fields you changed.

## 0.1.0, 28 December 2026

- Phase 0: audit, architecture, open-source research, risk register.
- Phase 1: projects with Git revisions, AI providers with keychain storage, retries and fallback, token counting, tool discovery, audit log, safety runner, dashboard.
- Fixed during testing: a slow local model was cut off at 120 s and then retried. The limit is now 300 s and slow answers are not retried.
