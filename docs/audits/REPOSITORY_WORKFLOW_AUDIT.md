# Repository workflow reliability

## Host run, 2026-12-31

All three cases pass on the same PC and commit outside the restricted sandbox. A first host run by another tool kept no log. The second run has logs:

| Test | Result |
|---|---|
| `test_a_change_is_tested_approved_applied_and_taken_back` | [1 passed, 10.05 s](results/host-test_a_change_is_tested_approved_applied_and_taken_back.txt) |
| `test_from_requirement_to_release` | [1 passed, 12.04 s](results/host-test_from_requirement_to_release.txt) |
| `test_a_run_of_a_revision_is_kept_as_it_was` | [1 passed, 7.69 s](results/host-test_a_run_of_a_revision_is_kept_as_it_was.txt) |

The earlier failure is an environment limitation: Git's `sh.exe` could not start there. These tests use a stand-in for Docker. One more test runs the tests of a commit in the real Docker sandbox: [1 passed, 26.79 s](results/host-real-sandbox-repositories.txt). It uses a small made-up repository, not a real software project. The text below is the earlier report from the restricted environment.

## Outcome

**BLOCKED** for end-to-end repository workflow verification. All three original cases reproduced the Git shell access denial in this environment. No application defect was established. The test diagnostics were improved. No production code or safety architecture changed.

## Checkout and environment

The root was `C:\Users\<you>\Desktop\AI Embedded Engineering Assistant`, on `main` at `4cf8639d68b752cf604ce80c892230c70ac7c0c7`, tracking `origin/main`. Existing documentation and audit changes were preserved.

Python's `shutil.which("git")` returned `C:\Program Files\Git\cmd\git.EXE`. `git --version` returned `git version 2.56.1.windows.2` with exit 0. Read-only checkout status succeeded. Running `C:\Program Files\Git\usr\bin\sh.exe --version` independently returned -1073741502 and reported `NtCreateDirectoryObject ... 0xC0000022`.

No system settings, permissions or Git configuration were changed. The source of the Windows access restriction was not investigated. The evidence shows a process-level dependency failure in this environment. Behavior on an ordinary Windows host remains unverified.

## Workflow map

In `backend/dagsmith/repositories.py`, `add_repository` registers an existing repository and reads its metadata through `_look`. The latter reads status, history, branches and tree entries. `_try` locates Git and delegates to the existing tool runner with a default 60-second timeout. `_git` reports unsuccessful commands as HTTP 409.

`propose` resolves the base commit, then `_hold` obtains it in Dagsmith's own copy. Its local fetch has a 600-second timeout. `_build` creates the proposed commit in that copy. Apply and revert change repository references. Test runs export a revision and use the existing test runner. Release records and files are local.

Migration 0011 adds lifecycle records. Migration 0012 adds repository, change, test and release records. The migration test passed. No literal repository endpoint references were found in `frontend/src`; no frontend files changed. Security-focused code and boundary testing were not performed.

## Individual reproductions

| Test in `backend/tests/test_repositories.py` | Before | After diagnostics change | Classification |
|---|---|---|---|
| `test_a_change_is_tested_approved_applied_and_taken_back` | Exit 1, missing `base_sha` | Exit 1, HTTP 409 with Git shell error | Environment limitation |
| `test_from_requirement_to_release` | Exit 1, fixture missing `requirements` | Exit 1, fixture reports HTTP 409 | Environment limitation |
| `test_a_run_of_a_revision_is_kept_as_it_was` | Exit 1, missing `state` | Exit 1, HTTP 409 with Git shell error | Environment limitation |

All three individual logs contain the same `0xC0000022` error. Original outputs use the `workflow-test_*.txt` filenames. Follow-up outputs use `workflow-after-test_*.txt`. The failing local fetch is not a successful end-to-end test.

## Test changes

The three cases previously decoded error responses as successful JSON and raised a misleading `KeyError`. The new `created_json` helper asserts HTTP 201 and includes the response in the failure message. Existing workflow assertions remain unchanged. The regression test for the helper passed.

Additional tests for Unicode and spaces in a disposable repository path and filename, and for missing Git discovery, passed. The read-only repository metadata test and migration 0012 test passed. See [regression output](results/workflow-regression.txt) and the individual `workflow-after-` logs.

## Reproduction

Use a fresh temporary root and a unique nonexistent `--basetemp` for each invocation. Set `TEMP`, `TMP` and `DAGSMITH_HOME` under that root. Remove inherited database and provider-key overrides. Set a test token and disable pytest plugin autoload. Pytest's client fixture creates a disposable database and the repository fixture creates a temporary Git repository.

From `backend`, substitute a test name for `$case` and a fresh path for `$base`.

```powershell
..\.venv\Scripts\python.exe -m pytest -vv --showlocals --tb=short -o truncation_limit_chars=0 -o truncation_limit_lines=0 -m "not live" --basetemp $base "tests/test_repositories.py::$case"
..\.venv\Scripts\python.exe -m pytest -q --tb=short -m "not live" --basetemp $base "tests/test_repositories.py::$case"
```

The first command captured the original errors. The second was used after the diagnostic change. Both require distinct temporary roots. Pytest can delete an existing basetemp directory.

## Remaining limits

Run the three end-to-end cases on an authorized Windows host where Git's shell is available. No workaround was attempted. File-locking behavior and long-path compatibility were not comprehensively tested. No physical hardware, live providers or remote workflows were used. Security-focused checks remain unassessed.
