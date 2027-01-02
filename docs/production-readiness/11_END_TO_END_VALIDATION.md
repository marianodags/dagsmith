# End to end validation

> Historical snapshot from 2026-12-31. The later personal-use model call check is recorded in [13_FINAL_READINESS_REPORT.md](13_FINAL_READINESS_REPORT.md).

Done on 2026-12-31 on this PC with throwaway folders. The real `data/` was not used. No board, no real AI provider.

## Software project, real Git and real Docker

A new, empty Dagsmith home, a small Git repository with a Python program and a script that uses only the web interface of a running Dagsmith. It took 19 seconds. [Log](results/software-project-docker.txt).

| Step | Seen |
|---|---|
| Project, requirement with acceptance, decisions, gates INCEPTION and PLANNING | Passed |
| Repository added | Tests found |
| A change with a fault in it | Docker run: 2 of 4 tests **failed**, with the names and the messages |
| Approve the faulty change | **Refused** |
| Reject it, propose a good one | Docker run: 4 of 4 passed |
| Apply before approval | **Refused** |
| Approve, then apply | A new branch. HEAD, branch and files of the user are unchanged |
| QA gate without a proof for the requirement | **Failed**, and names REQ-001 |
| Release before the QA gate | **Refused** |
| Link the test, QA gate | Passed |
| Release 0.1.0 | Zip with checksums, found intact |
| Take the change back | Branches as before. The gates that rested on it are marked stale |

The same way was walked by hand in a browser with the new pages, on another throwaway home: add, propose, test, approve, apply, link, gates, inspection, early release refused, release. The browser console showed nothing but the refused release. Nobody else has tried the pages yet.

## The 17 points

| # | Point | Result | Shown by |
|---|---|---|---|
| 1 | Clean start | PASS on this PC. **NOT RUN on a clean PC** | Empty home, tables made by the start. `test_start.py` |
| 2 | Dashboard | PASS | Browser, `command.test.tsx` |
| 3 | Create a project | PASS | Script, browser |
| 4 | Requirements | PASS | Script, `test_sdlc.py` |
| 5 | Tasks are planned | PASS with a **scripted** model | `test_core.py` |
| 6 | Orchestrator plans the order | PASS with a scripted model | `test_core.py` |
| 7 | Agents do the work | PASS with a scripted model | `test_specialists.py`, `test_disciplines.py`, `test_design_office.py` |
| 8 | Dependencies are kept | PASS | `test_core.py` |
| 9 | Tools stay inside their permission | PASS | `test_safety.py`, `test_approvals.py`, `test_sandbox.py` |
| 10 | Results are saved | PASS | `test_core.py`, `test_projects.py` |
| 11 | Tests are really run | PASS | The Docker runs above, and compiled firmware logic |
| 12 | Failures are reported | PASS | The faulty change above |
| 13 | Retry and recovery | PASS | `test_core.py`, and hard kills in [05](05_RELIABILITY_AUDIT.md) |
| 14 | Approval is needed | PASS | The refusals above, `test_approvals.py` |
| 15 | History is kept | PASS | The rejected change and the failed run are still there after a restart |
| 16 | Open the project again | PASS | [Restart](results/restart-backup-restore.txt), all compared records the same |
| 17 | Backup and restore | PASS | Same log: a backup restored into an empty folder, started there, all compared records the same |

## Engineering project

| What | Result | Shown by |
|---|---|---|
| From the idea to the audit, watering | PASS with a scripted model. The firmware logic is really compiled and run | `test_core.py`, `test_specialists.py` |
| Microfactory: PC program and firmware logic talk to each other | PASS. The machine around them is made up | `test_microfactory_together.py` |
| Circuits in the real ngspice, boards in the real KiCad | PASS | [Tools](results/live-electronics-tools.txt), [boards](results/live-boards-sandbox.txt) |
| The real Microfactory project of the owner | **BLOCKED**. T6 and T12 failed on 30 December, T8, T9 and T10 wait for them | Read only. The code was repaired later, and the tasks were not run again |
| Anything on a real board | **NOT RUN** | Nothing here is physically verified |

## Not done

- **Install on a clean PC.** No second PC was used, and nothing was installed. The start used an empty data folder, but the programs were there already.
- A whole project with a real AI model.
- The update of the real database. It worked on temporary copies.
- CI on GitHub was not seen.
