# Scorecard

> Historical scoring snapshot from 2026-12-31. Test counts and some documentation/gate notes below are older than the current branch. Current status and counts: [13_FINAL_READINESS_REPORT.md](13_FINAL_READINESS_REPORT.md).

State on 2026-12-31. 0 nothing, 1 prototype, 2 there but not reliable, 3 works with known limits, 4 tested and stable, 5 ready for production with proof that can be repeated. What was not tested never gets a 5. No part got a 5.

| # | Part | Score | Why | What is missing for more |
|---|---|---|---|---|
| 1 | Architecture integrity | 4 | One program, one queue, one database. Eight defects found, all fixed ([01](01_ARCHITECTURE_AUDIT.md)) | Two scales for "how far is it" side by side |
| 2 | Backend reliability | 4 | 2,031 automatic tests pass, faults were injected ([05](05_RELIABILITY_AUDIT.md)) | Use over days |
| 3 | Frontend reliability | 3 | 210 tests, walked by hand | Tests against the real server. Two faults came through for lack of them |
| 4 | Database integrity | 3 | Updates are tested on copies with a safety copy first | **The real database is still half updated** |
| 5 | AI provider reliability | 3 | Limits, changes and outages are tested with stand-ins | A run with real providers |
| 6 | Agent orchestration | 3 | Order, stop, retry and restart are tested | All with a scripted model |
| 7 | Engineering workflows | 3 | Real simulation, real compile, real board checks | The Microfactory project is blocked. No hardware was ever tried |
| 8 | Software development workflows | 3 | From idea to release with real Git and Docker | Only Python with `unittest`. No deployment. New today |
| 9 | Security | 3 | No P0, P1 or P2 is open. 3 at P3 are | A look by somebody from outside. Hashes for packages |
| 10 | Approval enforcement | 4 | An approval is for exactly what you saw, works once and goes stale | Use with a real board |
| 11 | Sandbox isolation | 4 | 12 tests in real Docker: no network, no host files, limits, stop | Tested code can still fake its own test result |
| 12 | Failure recovery | 3 | Kills, full disk, locked files, damaged backups | Changes not applied yet are not in a backup. Restore on another PC was not tried |
| 13 | Observability | 3 | Event history, reasons for each failure, health of models. Had no audit of its own | The program's own log is only in its window and is gone when you close it |
| 14 | Performance | 3 | Measured, quick enough for one person ([06](06_PERFORMANCE_AUDIT.md)) | Large and old projects |
| 15 | Installation and configuration | 2 | Works here, steps are written down | Nobody has installed it on a clean PC |
| 16 | Documentation | 2 | Much of it, in plain words | Most corrections of [07](07_DOCUMENTATION_AUDIT.md) are not made. No license |
| 17 | Automated testing and CI | 3 | 2,241 automatic tests, CI is written | CI was not seen on GitHub. One failure stood in the last commit unseen |

Average 3.1. The average says little: the lowest scores decide what can go wrong for a new user.

These scores were given by the same assistant that made the last fixes. Take them as a worked opinion with links, not as an independent judgement.
