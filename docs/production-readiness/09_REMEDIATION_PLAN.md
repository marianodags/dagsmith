# Remediation plan

> Updated 2 January 2027 for single-operator local personal use. Fixed items from the original list are marked below; current remaining items are in [14_OPEN_FIXES.md](14_OPEN_FIXES.md).

Original state on 2026-12-31. The order of the work: P1, then P2, then P3 when it is small. P4 waits. What was done is in [10_REMEDIATION_RESULTS.md](10_REMEDIATION_RESULTS.md).

## Rules that were kept

- See the fault happen, find its cause, write a test that fails, make the smallest fix, run the tests again.
- No test was weakened, skipped or deleted to get a pass.
- No approval, sandbox or other guard was made looser.
- Real data in `data/`, `projects/` and `backups/` was not written.

## Next, in this order

| # | Work | Who | Why now |
|---|---|---|---|
| 1 | Make a backup, then start Dagsmith once on the real data and open both projects | **Owner** | A read-only check shows `data/dagsmith.db` is already at migration `0012`; an actual start and project open still needs a backup and confirmation |
| 2 | Look at the CI run on GitHub | **Owner**, or with a login | It has not been seen to pass there |
| 3 | Choose a license | **Owner** | The repository is public without one |
| 4 | Finish checking remaining historical docs against current code | Dagsmith work | Main docs and readiness reports are updated; older design/research docs still contain historical proposals |
| 5 | Run T6, T8, T9, T10 and T12 of the Microfactory project again | **Owner** starts it | The code can do it now. The tasks were never run again |
| 6 | Install on a clean Windows PC and note each step that is missing | Needs a second PC or a virtual one | Nobody has done it |
| 7 | One small project with a real model from idea to release | **Owner** agrees to cost/provider | All automated tests use a scripted model; a tiny real-model check is recorded in [13](13_FINAL_READINESS_REPORT.md) |
| 8 | SEC-12: lock file with hashes for Python | Dagsmith work | Optional for local personal use; required before shared/public release |
| 9 | SEC-11 accepted on purpose | Owner decision recorded | Documented accepted risk for single-user localhost |
| 10 | Keep Docker Desktop running with the pinned sandbox image for repository tests | **Done 2 Jan 2027** | Docker Desktop 29.8.2 is running; pinned image present; real sandbox/repository tests passed 81/81 |

Done since the original plan: SEC-10, SEC-15, SEC-17, SEC-19, hidden-character checks, REL-09, interrupted apply/release recovery, stable-channel prerelease rejection, RR-06a backup bundles, documentation/install updates, lifecycle gates for PLANNING/DEVELOPMENT/QA/BUILD_RELEASE, Docker real-sandbox verification (81/81 passed), and the personal-use cleanup listed in [14](14_OPEN_FIXES.md).

Not planned now: RR-06b (restore deliberately does not import Git config), PERF-01 to 03, DR-04. The reasons are in the [register](08_DEFECT_REGISTER.md).

## Decisions that only the owner can make

- May a local gateway change to another model without asking? Today an empty setting means yes on this computer.
- The license.
- Whether anybody else may use Dagsmith before a clean install was tried.
