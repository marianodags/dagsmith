# Test results

> Historical snapshot from 2026-12-31, before PR #3 and later fixes. Current run and status: [13_FINAL_READINESS_REPORT.md](13_FINAL_READINESS_REPORT.md).

Run on 2026-12-31 on the tree with all fixes of [10](10_REMEDIATION_RESULTS.md). Windows 11, Python 3.11.9, Node 26, Docker Desktop. What each file checks is in [02_TEST_INVENTORY.md](02_TEST_INVENTORY.md).

## Sum

| | Tests | Passed | Failed | Skipped | Not run |
|---|---|---|---|---|---|
| Backend, automatic | 2031 | 2031 | 0 | 0 | 0 |
| Backend, real programs | 58 | 56 | 0 | 1 | 1 |
| Frontend | 210 | 210 | 0 | 0 | 0 |
| **All** | **2299** | **2297** | **0** | **1** | **1** |

Skipped: the self-test of Ollama, because its server was off. Not run: the test that asks a model in Ollama. It is a live provider call, and those need a yes of the owner.

**The first run had one failure.** `test_logic_tests_really_run_then_the_audit_agrees` failed each time: the audit did not read the short requirement "Water when dry". It has failed since commit `4cf8639`, so it was not caused by the last work. The rule was made complete (RR-07 in the [register](08_DEFECT_REGISTER.md)), and every file that uses the audit rules was run again. [First run](results/backend-first-run.txt), [the failure](results/backend-failure-specialists.txt), [run again](results/backend-run-again.txt).

## How to read the tables

- Before each file: nothing is needed but the installed packages. Each file ran in its own process with its own temporary folder and a pretended keychain.
- Expected: exit 0 and every collected test passed. Seen: the column "Seen".
- Command: `python -m pytest -q -m "not live" tests/<file>` in `backend`. Slow files were cut into parts, so several times stand there.

## Backend

| ID | File | Seen | Time | Result | Note |
|---|---|---|---|---|---|
| B01 | `test_approvals.py` | 85 passed | 67 s | PASS |  |
| B02 | `test_assistant.py` | 57 passed | 35 s | PASS |  |
| B03 | `test_backup.py` | 17 passed | 27 s | PASS |  |
| B04 | `test_calculators.py` | 77 passed | 8 s | PASS |  |
| B05 | `test_camera.py` | 21 passed | 27 s | PASS |  |
| B06 | `test_components.py` | 63 passed | 12 s | PASS |  |
| B07 | `test_core.py` | 59 passed | 89 + 92 + 94 + 62 + 74 s | PASS | Run again after the last fix |
| B08 | `test_design_office.py` | 25 passed | 24 s | PASS | Run again after the last fix |
| B09 | `test_disciplines.py` | 158 passed | 32 s | PASS |  |
| B10 | `test_eda.py` | 18 passed | 15 s | PASS |  |
| B11 | `test_eda_registry.py` | 27 passed | 25 s | PASS |  |
| B12 | `test_electronics.py` | 125 passed | 18 s | PASS |  |
| B13 | `test_hardware.py` | 68 passed | 77 s | PASS | Run again after the last fix |
| B14 | `test_knowledge.py` | 57 passed | 49 s | PASS |  |
| B15 | `test_maturity.py` | 4 passed | 9 s | PASS |  |
| B16 | `test_microfactory.py` | 65 passed | 54 s | PASS |  |
| B17 | `test_microfactory_board.py` | 6 passed | 8 s | PASS |  |
| B18 | `test_microfactory_electronics.py` | 11 passed | 11 s | PASS |  |
| B19 | `test_microfactory_firmware.py` | 57 passed | 59 + 58 + 154 s | PASS | Run again after the last fix |
| B20 | `test_microfactory_host.py` | 3 passed | 14 s | PASS |  |
| B21 | `test_microfactory_rules.py` | 103 passed | 8 s | PASS |  |
| B22 | `test_microfactory_spice.py` | 55 passed | 93 s | PASS |  |
| B23 | `test_microfactory_together.py` | 2 passed | 16 s | PASS |  |
| B24 | `test_model_health.py` | 70 passed | 41 s | PASS |  |
| B25 | `test_own_folder.py` | 1 passed | 9 s | PASS |  |
| B26 | `test_parts.py` | 4 passed | 9 s | PASS |  |
| B27 | `test_pcb.py` | 59 passed | 11 s | PASS |  |
| B28 | `test_platform.py` | 27 passed | 46 s | PASS |  |
| B29 | `test_power_supply.py` | 33 passed | 40 s | PASS |  |
| B30 | `test_projects.py` | 22 passed | 49 s | PASS |  |
| B31 | `test_providers.py` | 31 passed | 35 s | PASS |  |
| B32 | `test_registry.py` | 5 passed | 7 s | PASS |  |
| B33 | `test_repositories.py` | 28 passed | 191 s | PASS |  |
| B34 | `test_safety.py` | 185 passed | 33 s | PASS |  |
| B35 | `test_sandbox.py` | 42 passed | 92 s | PASS |  |
| B36 | `test_sdlc.py` | 37 passed | 85 s | PASS |  |
| B37 | `test_simulation.py` | 38 passed | 97 s | PASS | Run again after the last fix |
| B38 | `test_specialists.py` | 82 passed | 24 s | PASS | Run again after the last fix |
| B39 | `test_start.py` | 1 passed | 22 s | PASS |  |
| B40 | `test_test_environment.py` | 2 passed | 8 s | PASS |  |
| B41 | `test_toolcheck.py` | 62 passed | 11 s | PASS |  |
| B42 | `test_troubleshooting.py` | 33 passed | 9 s | PASS |  |
| B43 | `test_verdicts.py` | 63 passed | 86 s | PASS | Run again after the last fix |
| B44 | `test_vision.py` | 37 passed | 62 s | PASS | Run again after the last fix |
| B45 | `test_voice.py` | 6 passed | 8 s | PASS |  |

## Real programs

| ID | What | Command | Seen | Result |
|---|---|---|---|---|
| L1 | ngspice, compilers, KiCad libraries, FreeCAD and the self-tests of the tools | `pytest -m live` on electronics, simulation, toolcheck, parts, platform | [47 passed, 1 skipped](results/live-electronics-tools.txt) | PASS, 1 BLOCKED (Ollama off) |
| L2 | KiCad makes and checks boards, and the sandbox runs a commit | `pytest -m live` on eda, pcb, microfactory_board, microfactory_electronics, repositories | [9 passed](results/live-boards-sandbox.txt) | PASS |
| L3 | A model in Ollama answers | `pytest -m live tests/test_providers.py` | | NOT RUN |

## Frontend, types and build

| ID | What | Command | Seen | Result |
|---|---|---|---|---|
| F1 | 210 tests in 30 files | `npx vitest run`, in two parts | [210 passed](results/frontend.txt) | PASS |
| F2 | Types | `npm run typecheck` | exit 0 | PASS |
| F3 | Build | `npm run build` | Built in 1.2 s. One warning about a large file (DR-04) | PASS |
| F4 | Python compiles | `python -m compileall -q dagsmith tests` | exit 0 | PASS |

## Whole ways

| ID | What | Seen | Result |
|---|---|---|---|
| E1 | Software project from idea to release in real Docker | [Log](results/software-project-docker.txt) | PASS |
| E2 | Restart, backup, restore, compare | [Log](results/restart-backup-restore.txt) | PASS |
| E3 | The same way by hand in a browser | [11](11_END_TO_END_VALIDATION.md) | PASS |
| E4 | Install on a clean PC | | NOT RUN |
| E5 | CI on GitHub | Not visible from here | BLOCKED |

Older runs of single parts by another tool: [TEST_EXECUTION_MATRIX.md](../audits/TEST_EXECUTION_MATRIX.md).
