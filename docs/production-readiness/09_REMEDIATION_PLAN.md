# Remediation plan

State on 2026-12-31. The order of the work: P1, then P2, then P3 when it is small. P4 waits. What was done is in [10_REMEDIATION_RESULTS.md](10_REMEDIATION_RESULTS.md).

## Rules that were kept

- See the fault happen, find its cause, write a test that fails, make the smallest fix, run the tests again.
- No test was weakened, skipped or deleted to get a pass.
- No approval, sandbox or other guard was made looser.
- Real data in `data/`, `projects/` and `backups/` was not written.

## Next, in this order

| # | Work | Who | Why now |
|---|---|---|---|
| 1 | Make a backup, then start Dagsmith once on the real data | **Owner** | The real database is still at schema 0009, half updated by an earlier fault. The repaired update worked on copies only |
| 2 | Look at the CI run on GitHub | **Owner**, or with a login | It has not been seen to pass there |
| 3 | Choose a license | **Owner** | The repository is public without one |
| 4 | Make the corrections in [07](07_DOCUMENTATION_AUDIT.md), after checking each line again | Dagsmith work | Several documents still say that the lifecycle does not exist |
| 5 | Run T6, T8, T9, T10 and T12 of the Microfactory project again | **Owner** starts it | The code can do it now. The tasks were never run again |
| 6 | Install on a clean Windows PC and note each step that is missing | Needs a second PC or a virtual one | Nobody has done it |
| 7 | One small project with a real model from idea to release | **Owner** agrees to the cost | All tests use a scripted model |
| 8 | SEC-12: lock file with hashes for Python | Dagsmith work | Small |
| 9 | SEC-10 and SEC-11 | Dagsmith work | Small |

Not planned: RR-06, PERF-01 to 03. The reasons are in the [register](08_DEFECT_REGISTER.md).

## Decisions that only the owner can make

- May a local gateway change to another model without asking? Today an empty setting means yes on this computer.
- The license.
- Whether anybody else may use Dagsmith before a clean install was tried.
