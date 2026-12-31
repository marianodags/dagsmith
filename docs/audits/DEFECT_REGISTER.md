# Defect register

| ID | Priority | Finding | Evidence | Disposition |
|---|---|---|---|---|
| DR-00 | P1 | Repository workflow could not be checked in the restricted environment | [Individual results](REPOSITORY_WORKFLOW_AUDIT.md) show Git shell error 0xC0000022 in all three cases there. On the same PC outside that sandbox all three pass | Closed on 2026-12-31 as an environment limitation. No application defect. [Host logs](results/host-test_from_requirement_to_release.txt) |
| DR-06 | P1 | The screen could not approve a gate: it did not send the evidence digest, so the server answered 422 | `Sdlc.tsx`, reproduced with the screen's own request | Fixed. Regression test in `sdlc.test.tsx`. Also passed by hand in a browser against a throwaway backend, 2026-12-31 |
| DR-07 | P2 | The screen could not accept, close or lower a high risk: no field for the reason, so 422 | `Sdlc.tsx`, reproduced the same way | Fixed. The form asks why and sends only what changed. Regression test in `sdlc.test.tsx`. Also passed by hand in a browser, as DR-06 |
| DR-08 | P3 | Six sandbox tests failed when a container of another Dagsmith home was left over from a killed test run | The runs themselves gave the right results. The test counted containers of every home, while Dagsmith removes only its own | Fixed in `test_sandbox.py`: it counts by label. [10 passed](results/host-real-sandbox.txt) with the old container still present |
| DR-09 | P3 | Known keys typed into lifecycle texts were kept in the database | `sdlc.py`. The risk owner and the test name of a link had no check either | Fixed. Regression test in `test_sdlc.py` |
| DR-05 | P3 | Repository tests masked HTTP errors with KeyError | [Follow-up output](results/workflow-after-test_a_change_is_tested_approved_applied_and_taken_back.txt) now shows HTTP 409 | Added status assertion and regression test. Diagnostic test passed |
| DR-01 | P2 | Test fixture lacked explicit project-path regression assertions | `conftest.py` checked the database path only | Added `test_test_environment.py`; three isolation tests passed with disposable overrides |
| DR-02 | P3 | Long temporary path broke Git history restore test | Previous baseline showed `Filename too long` | Short-path rerun passed. Environment issue remains possible |
| DR-03 | P3 | Starlette test client deprecation and jsdom canvas warnings | [Backend](results/backend-engineering.txt), [frontend](results/frontend-functional.txt) | Unresolved warnings |
| DR-04 | P3 | Vite large-chunk warning | [Build](results/frontend-build.txt) | Unresolved. Runtime impact unmeasured |

Later findings, RR-01 to RR-07, and the state of all findings of every audit are in [08_DEFECT_REGISTER.md](../production-readiness/08_DEFECT_REGISTER.md).

The previous session corrected stale SDLC descriptions in README, architecture and database docs. No application defect was established from the Git environment failure. Security and approval-boundary severity remain unassessed.
