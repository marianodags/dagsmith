# Changelog

## 0.5.0, not released yet

- Electronics lab: simulate a netlist with KiCad's ngspice, compare runs, change part values, tolerances and Monte Carlo, and save files for other programs. Known circuits show the simulated value beside the formula.
- A registry of 18 electronics tools with an honest state from 1 to 8, and a page that suggests a tool. Two work here, the other 16 are not installed.
- The pump switch is simulated for real: about 5.5 V at switch-off with the diode, about 496 V without it. KiCad checks the schematic.
- CalculiX computes the Mechanical Engineer's bar beside the formula, with two meshes. A bend that only the bricks show counts against the limit.
- Bench results take a measured value and a unit, and count in the audit and the documents as reported by you. A failed one is a problem.
- Each result says which versions of other results and which programs made it.
- "Do it again" for one finished task, with your reason.
- Self-tests for engineering tools, with date and version.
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
