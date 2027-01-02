# Final readiness report

> Historical snapshot at commit `717b3c1`. Test counts and real-data observations below predate the current `main` baseline and the academic-paper work in the working tree. For current verification see [system-capability-audit.md](../architecture/system-capability-audit.md).

2 January 2027. Branch `software-lifecycle-readiness`, HEAD `717b3c1`, plus the working-tree personal-use cleanup described in [14_OPEN_FIXES.md](14_OPEN_FIXES.md). Nothing in this cleanup is committed yet.

## Verdict: READY FOR SINGLE-OPERATOR LOCAL PERSONAL USE ON THIS PC

Dagsmith is usable for the owner's own project creation on this Windows PC with a local model. The automated checks pass, the local Ollama provider answered a real model request, and a project was created in an isolated temporary home.

This is **not** a production, multi-user or public-release verdict. The limits below still block that wider use.

## Checks run on 2 January 2027

| Check | Result |
|---|---|
| `pip check` | `No broken requirements found.` |
| `python -m compileall -q dagsmith tests` | Passed |
| Temporary-home migration (`DAGSMITH_HOME=%TEMP%\dagsmith-migration-check`) | `migrations applied`; real database not used |
| Backend automatic suite (`pytest -q -m "not live"`) | **2,059 passed, 11 skipped, 58 deselected**, 1 deprecation warning, 31 min 53 s |
| Docker sandbox and repository tests (`tests/test_sandbox.py tests/test_repositories.py`, Docker 29.8.2, pinned image ready) | **81 passed, 0 skipped**, 5 min 10 s |
| Frontend dependency audit (`npm audit --omit=dev --audit-level=high`) | `found 0 vulnerabilities` |
| Frontend type check (`npm run typecheck`) | Passed |
| Frontend tests (`npm test`) | **32 files passed, 227 tests passed**, 25 s |
| Frontend production build (`npm run build`) | Passed with the existing large-chunk warning (`index-*.js` 526 kB, `stage-*.js` 616 kB) |
| Real local model request | `POST /api/models/default/test` returned HTTP 200, model `qwen2.5-coder:7b`, text `READY`, 2 output tokens |
| Project creation in temporary home | `POST /api/projects` returned HTTP 201 and created its folder inside the temporary home |

The 11 backend skips in the earlier full-suite run were Docker sandbox tests while Docker was not detected. Docker Desktop 29.8.2 is now running and the pinned `python:3.13-slim@sha256:8ecf205d...` image is present. Rerunning the Docker sandbox and repository test files passed all 81 tests with no skips, including the real Docker test. A skipped test is not a pass; the 58 deselected tests are marked `live` and need real local tools or services.

`check.cmd` was running its old three-step form during the full backend/frontend run above. The new script now includes every check listed in the table and in CI: dependency consistency, compile check, temporary migration smoke, non-live tests with `-rs`, frontend audit, typecheck, tests and build. The added steps were run separately and passed; the backend tests, frontend tests and build were not changed.

## Real-data state

Read-only inspection of `data/dagsmith.db` showed schema version `0012`, 49 tables, 2 existing engineering projects, and configured providers including local Ollama (`127.0.0.1:11434/v1`) and FreeLLMAPI (`127.0.0.1:31415/v1`). Default role is `gpt-oss-120b` through FreeLLMAPI; planner and independent auditor use `glm-5.3-flash`.

The real database, `projects/` and `backups/` were not modified. The real application was not started again on the real data during this check. Back up first, then start once and open both existing projects before relying on them.

## Cleanup completed

- Updated README, user guide, limitations, CI guide, roadmap, test strategy, changelog and readiness documents to match the implemented gates and local checks.
- Recorded that gates exist only for `INCEPTION`, `PLANNING`, `DEVELOPMENT`, `QA` and `BUILD_RELEASE`. CI/CD, deployment, operations, maintenance and feedback stages are records only and cannot pass a gate.
- Expanded `check.cmd` to run the same automatic check steps as CI after dependencies are installed.
- Removed the unreferenced duplicate `backend_copy/` tree, the stale orphaned `dependencies.txt` freeze and the leftover `validation-notes.md`.
- Reconciled the defect register and historical audit pages so stale counts, old commits and fixed items are not shown as current.
- Documented the Pillow advisory as an accepted single-operator local risk: `pillow==13.0.0` is affected by `GHSA-rr9w-vmjp-9cg9` / `CVE-2026-137940` through `PIL.ImageMath`, which Dagsmith does not call. No patched release was available on 2 January 2027.

## Defects and accepted risks

No P0, open P1 or open P2 finding is known. Open items and accepted risks are listed in [14_OPEN_FIXES.md](14_OPEN_FIXES.md) and [08_DEFECT_REGISTER.md](08_DEFECT_REGISTER.md):

- `SEC-12`: Python dependencies are pinned only at the top level and are not hash-locked. Low risk for a single-operator local install; required before shared or public release.
- `SEC-16`: Pillow advisory accepted for local personal use; recheck before wider release.
- `SEC-11`: start-link token may remain in browser history; accepted for single-user localhost.
- `SEC-20`: local board layout from an unapproved circuit and local-network provider addresses are documented user actions.
- `DR-02`, `DR-03`, `RR-06b`, `DR-04`: small test or restore limitations; `DR-04` is deferred.
- `PERF-01` to `PERF-03`: deferred; acceptable for one person.

## Known limits for personal use

- One person, one Windows PC, API reachable only through localhost with the per-install token.
- Only the first five lifecycle stages have gates. Software releases are local folders with manifests and checksums; Dagsmith does not push, publish, deploy or run CI.
- Docker Desktop 29.8.2 and the pinned sandbox image are available for code-lab and repository sandbox tests. Repository sandbox tests run only Python `unittest` files.
- Automated tests use scripted models. The real model check above proves provider connectivity and a real response; it does not prove a whole project's generated engineering content is correct.
- No physical hardware, board, camera or real-machine validation has been done. Generated designs, simulations and firmware are computer evidence only.
- Tested code can fake its own test result. Review the diff and evidence before approving a change or gate.
- No clean-PC installation has been performed and GitHub CI has not been observed passing.
- No license is selected, so others may not reuse or redistribute the code.
- The branch is not merged into `origin/main`. Its content includes the earlier PR #2 security fixes in newer form. Do not force-push or rewrite history without an owner decision.

## Next steps for the owner

1. Make a backup, start Dagsmith on the real data once, and open both existing projects.
2. Use the local Ollama provider or configure the desired provider in Settings; verify the default model on the Settings page.
3. Choose a license and decide how to integrate branch `software-lifecycle-readiness` with `main` before sharing.
4. Before any public or multi-user release, address the open security items (hashed dependencies, external review), clean-PC install and GitHub CI proof.

Historical details: [baseline](../PRODUCTION_READINESS_BASELINE.md), [scorecard](12_PRODUCTION_READINESS_SCORECARD.md), [remediation plan](09_REMEDIATION_PLAN.md), and [older production audit](../audits/PRODUCTION_READINESS_AUDIT.md).
