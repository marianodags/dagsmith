# Phase 16B — CI and automated verification

**Rechecked:** 2027-01-02, current checkout `a98d6dee18ea1149fd7a3e514fcf3e1b8784a210`.

## GitHub Actions reference run

**Status: NOT VERIFIED.** The requested run is [53283038837](https://github.com/marianodags/dagsmith/actions/runs/53283038837), associated with the Phase 1–15 reference commit `b593113b3c3d50ad4826f0044efd814dd3726ac7`. The current local `main` is one commit later at `a98d6de`; local history contains the reference commit as an ancestor. No fetch or pull was performed.

The GitHub Actions page and REST API were inaccessible through the available web tool. `gh run view` also could not proceed because GitHub CLI is not authenticated. Therefore the referenced run's conclusion and job results are unknown. They are not inferred from local test results.

## Workflow configuration inspected

`.github/workflows/ci.yml` defines four Windows jobs:

- **Frontend checks and build:** Node 24, `npm ci`, production dependency audit, TypeScript check, Vitest, production build.
- **Backend core, firmware, and rest:** Python 3.11, requirements install and `pip check`, compile check, temporary-home migration smoke check, and `pytest -q -m "not live"` split across three jobs.

`docs/CI.md` documents `check.cmd` as the local wrapper. `check.cmd` itself was not run during this verification; the isolated commands and their temporary-data behavior must be checked before using it.

## Local verification

| Area | Result | Evidence and limits |
|---|---|---|
| Frontend tests | **PASS** | Full Vitest suite: 38 files, 250 tests passed on the post-UI-10 source tree before commit `a98d6de`. |
| TypeScript | **PASS** | `npm --prefix frontend run typecheck` passed on the same frontend source tree. |
| Production build | **PASS** | `npm --prefix frontend run build` passed on the current frontend source. Vite reported the existing `index` and `stage` chunks above 500 kB. Build output was generated under ignored `frontend/dist`. |
| Backend tests | **INCOMPLETE / BLOCKED** | The three exact non-live CI partitions were started against this checkout with isolated temporary homes. Core stopped at 39%, REST at 54%, and firmware stopped at the C++ parity test beyond its expected subprocess timeout. No partition emitted a final pytest summary. The runs were stopped after progress ceased. Earlier combined-run failure counts remain provisional and are not treated as confirmed results. |
| Migration smoke check | **PASS** | Ran Alembic migration in a unique temporary `DAGSMITH_HOME` outside repository data. Migration completed and `PRAGMA foreign_key_check` returned zero violations. |
| Dependency audit | **NOT RUN in this recheck** | No new audit result is claimed. |
| Live tests | **NOT RUN** | Tests using actual local programs/services require an explicit, safe workflow-specific run. |
| GitHub CI | **NOT VERIFIED** | Run page/API inaccessible and GitHub CLI unauthenticated, as described above. |

Frontend tests emitted jsdom warnings for unsupported canvas context and document navigation. The tests still passed. The local Node version observed in Phase 16A is 26.15.0, while CI pins Node 24, so the local pass is not an exact CI environment reproduction. The backend partition results are blocked by non-progress, not a recorded test pass or a complete test failure summary.

## Next checks

Backend `pip check`, compile check, and isolated migration smoke check passed. The non-live pytest partitions need diagnosis of the long-running tests before a complete local result can be claimed. Do not treat local success as evidence that GitHub CI passed.
