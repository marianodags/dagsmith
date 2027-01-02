# What still needs to be fixed

> Historical baseline at commit `717b3c1`. Newer working-tree changes and checks are recorded in [system-capability-audit.md](../architecture/system-capability-audit.md).

State: 2 January 2027, branch `software-lifecycle-readiness`, HEAD `717b3c1` plus working-tree personal-use cleanup. **No P0, P1 or P2 finding is open.** This file lists what remains open or accepted for single-operator local personal use.

The 2026-12-31 version of this file described commit `40fcae2` and said none of its fixes were made. That is out of date. The fixes from PR #3 and later commits are present on this branch (including SEC-10, SEC-15, SEC-17, SEC-19, hidden-character checks, REL-09, interrupted apply/release recovery, stable-channel prerelease rejection, RR-06a backup bundles, documentation/install notes, test-link UI, JUnit download and file picker). See [08_DEFECT_REGISTER.md](08_DEFECT_REGISTER.md) for item-level state.

## Remaining open items

| Item | Level | State for local personal use | What remains |
|---|---|---|---|
| SEC-12 | P3 | Open; accepted for local use | Python packages in `backend/requirements.txt` are pinned, but transitive packages are unpinned and unhashed. Pin and hash before a shared or public release. |
| SEC-16 | Info | Accepted for local use | Pillow 13.0.0 is the latest release as of 2027-01-02 and is affected by GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940 (`PIL.ImageMath` integer division/modulo). No patched release exists. Dagsmith does not call `PIL.ImageMath`. Recheck the advisory before any wider release. |
| DR-02 | P3 | Open; low risk | The restore-Git-history test can fail when the temporary folder path is very long. Use a short temp path if it appears. |
| DR-03 | P3 | Open; low risk | Two test packages warn about an old API. Tests still count; a later package version may break them. |
| RR-06b | P3 | Open by design | Restore does not import untrusted Git configuration from backup repository copies. This is intentionally separate from RR-06a, which is fixed. |
| SEC-20 | Info | Documented limit | A board layout can be made from a circuit that has not been approved, and a provider address may point inside the local network. Both are user-entered/local actions and are documented. |
| PERF-01 to PERF-03 | P4 | Deferred | Tools page takes about one second, large results lists are heavy, and start takes about 6-8 seconds. Acceptable for one person. |
| DR-04 | P3 | Deferred | Main frontend script is large; lifecycle workspace is now lazy-loaded, but the build warning remains. |

## Capability gaps (not defects)

- Lifecycle gates exist for INCEPTION, PLANNING, DEVELOPMENT, QA and BUILD_RELEASE. CI/CD, deployment, operations, maintenance and feedback stages are records only and cannot pass a gate.
- Repository sandbox tests run only Python `unittest` in Docker. Docker Desktop 29.8.2 and the pinned sandbox image are ready on this PC; tests in other languages are reported but not run. A blocked, inconclusive or skipped run is not a pass.
- A release is a local folder and manifest with SHA-256 checksums. Dagsmith does not push, publish, deploy or orchestrate CI.
- No physical hardware, board, camera or real-machine validation has been done. Generated designs, simulations and firmware are computer evidence only.
- No clean-PC install has been performed and no external security review exists. No license is selected, so others may not reuse or redistribute the code.
- Branch `software-lifecycle-readiness` is not merged into `origin/main`. Its content includes the PR #2 security fixes in newer form, but history diverges by 84 commits ahead and 7 behind. Do not force-push or rewrite history without an owner decision.

## Fixed in the personal-use cleanup (2 January 2027)

- Active docs no longer claim only the inception stage has a gate or that CI/check steps are covered by `check.cmd` when they were not.
- `check.cmd` now runs every automatic check step used by CI after dependencies are installed: `pip check`, compile check, temporary-home migration smoke check, non-live backend tests, frontend dependency audit, typecheck, tests and build.
- Removed the unreferenced duplicate `backend_copy/`, the stale orphaned `dependencies.txt` freeze and the leftover `validation-notes.md`.
- Refreshed the readiness report, scorecard and defect references so old commits, old test counts and fixed items are not presented as current.
- Verified Docker Desktop 29.8.2 and the pinned sandbox image: the real Docker sandbox and repository tests passed 81/81 with no skips.
