# Test inventory

> Historical snapshot from 2026-12-31. Counts change as tests are added. See [13_FINAL_READINESS_REPORT.md](13_FINAL_READINESS_REPORT.md) for the current run.

State on 2026-12-31. What the tests are for. What came out is in [03_TEST_RESULTS.md](03_TEST_RESULTS.md).

| Kind | Tests | Where |
|---|---|---|
| Backend, automatic | 2031 | 45 files in `backend/tests` |
| Backend, with real programs (`live`) | 58 | In 11 of these files |
| Frontend | 210 | 30 files in `frontend/src` |
| Types and build | | `tsc`, `vite build`, `compileall` |
| Whole ways through the program | 2 scripts, and by hand in a browser | [11](11_END_TO_END_VALIDATION.md) |

Each file has an ID. A test inside it is named by the file and its own name: `B34 test_a_key_is_not_kept_in_a_project`. To list all of them:

```powershell
cd backend; ..\.venv\Scripts\python.exe -m pytest --collect-only -q
```

## Backend

"Live" counts tests that need an installed program and are left out of the automatic run.

| ID | File | Part | What it checks | Tests | Live |
|---|---|---|---|---|---|
| B01 | `test_approvals.py` | Approval | Tries to break the approval engine: old, used, copied and doubled approvals | 85 |  |
| B02 | `test_assistant.py` | Assistant | Chat and voice orders, and that they never approve physical work | 57 |  |
| B03 | `test_backup.py` | Data | Backup, restore, damaged and too large files | 17 |  |
| B04 | `test_calculators.py` | Engineering | The formulas against physics, units and edges | 77 |  |
| B05 | `test_camera.py` | Vision | One picture per click, with a stand-in for the camera | 21 |  |
| B06 | `test_components.py` | Engineering | Real parts, with a stand-in for the makers' pages | 63 |  |
| B07 | `test_core.py` | Orchestrator | Plan, order, retry, stop, redo, restart, with a scripted model | 59 |  |
| B08 | `test_design_office.py` | Agents | Architects, software and documents | 25 |  |
| B09 | `test_disciplines.py` | Engineering | Eight calculating agents against numbers worked out by hand | 158 |  |
| B10 | `test_eda.py` | Electronics | KiCad files and reports, mostly faked | 18 | 1 |
| B11 | `test_eda_registry.py` | Electronics | The list of 18 tools tells the truth | 27 |  |
| B12 | `test_electronics.py` | Electronics | Circuit simulation, tolerances, exports | 125 | 27 |
| B13 | `test_hardware.py` | Approval | The bench interface with a pretended PC | 68 |  |
| B14 | `test_knowledge.py` | Knowledge | Documents, search, quotes that must be real | 57 |  |
| B15 | `test_maturity.py` | Agents | The table of skill levels fits the code | 4 |  |
| B16 | `test_microfactory.py` | Microfactory | Digital twin and its faults | 65 |  |
| B17 | `test_microfactory_board.py` | Microfactory | Board | 6 | 1 |
| B18 | `test_microfactory_electronics.py` | Microfactory | Circuit and parts | 11 | 1 |
| B19 | `test_microfactory_firmware.py` | Microfactory | Firmware logic, compiled and run on this PC | 57 |  |
| B20 | `test_microfactory_host.py` | Microfactory | The PC program, with its own 17 tests | 3 |  |
| B21 | `test_microfactory_rules.py` | Microfactory | Wiring rules and calculations | 103 |  |
| B22 | `test_microfactory_spice.py` | Microfactory | Simulated circuits | 55 |  |
| B23 | `test_microfactory_together.py` | Microfactory | PC program and firmware logic over one line | 2 |  |
| B24 | `test_model_health.py` | AI provider | A model that fails, is gone or is busy, and the next one | 70 |  |
| B25 | `test_own_folder.py` | Data | Tests cannot reach the real database | 1 |  |
| B26 | `test_parts.py` | Electronics | Part libraries | 4 | 1 |
| B27 | `test_pcb.py` | Electronics | Circuit boards and their rule check | 59 | 5 |
| B28 | `test_platform.py` | Data | Migrations, start, failed updates, settings | 27 | 1 |
| B29 | `test_power_supply.py` | Engineering | The second reference project | 33 |  |
| B30 | `test_projects.py` | Data | Project folders with the real Git | 22 |  |
| B31 | `test_providers.py` | AI provider | Requests, keys, limits and errors of providers, all mocked | 31 | 1 |
| B32 | `test_registry.py` | Agents | The list of abilities is true | 5 |  |
| B33 | `test_repositories.py` | Software lifecycle | Requirement to release, with real Git and a pretended Docker | 28 | 1 |
| B34 | `test_safety.py` | Safety | Paths, commands, keys, headers, sizes, access token | 185 |  |
| B35 | `test_sandbox.py` | Sandbox | The box for generated code. 11 of them run in real Docker | 42 |  |
| B36 | `test_sdlc.py` | Software lifecycle | Stages, gates, requirements, risks, links | 37 |  |
| B37 | `test_simulation.py` | Engineering | Soil and pump simulation | 38 | 7 |
| B38 | `test_specialists.py` | Agents | The five engineering agents | 82 |  |
| B39 | `test_start.py` | Install | Starts the real program in its own folder | 1 |  |
| B40 | `test_test_environment.py` | Data | Where tests write | 2 |  |
| B41 | `test_toolcheck.py` | Tools | Self-tests of engineering programs | 62 | 12 |
| B42 | `test_troubleshooting.py` | Assistant | Finding faults from symptoms | 33 |  |
| B43 | `test_verdicts.py` | Audit | Verdicts by rule, also against misleading sentences | 63 |  |
| B44 | `test_vision.py` | Vision | Colour and shape on drawn pictures | 37 |  |
| B45 | `test_voice.py` | Assistant | Sound in and out, with stand-ins | 6 |  |

## Frontend

F1: the 30 files `*.test.tsx` and `*.test.ts` in `frontend/src`. They draw the pages in a pretended browser (jsdom) with made-up answers of the server. They check what is shown, what is sent, and that nothing dangerous happens without a click.

## What no test covers

- A real AI provider. All answers of models are scripted. One `live` test asks Ollama and is run only by the owner's wish.
- A real board, sensor, motor, camera or microphone.
- An install on a clean PC.
- The pages in a real browser. That was done by hand.
- More than one person at a time, and use over days.
- What the screen sends against the real server. DR-06 and DR-07 came through because the frontend tests answer with made-up data.
