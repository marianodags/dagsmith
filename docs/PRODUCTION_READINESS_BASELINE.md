# Production readiness baseline

> Historical baseline from 2026-12-31 (commit `4cf8639`). Superseded by [production-readiness/13_FINAL_READINESS_REPORT.md](production-readiness/13_FINAL_READINESS_REPORT.md).

## Executive summary

Verdict — **NOT ASSESSED** for production release. Selected isolated functional checks passed after one environment-related backup test failure was rerun with a shorter path. This is a partial baseline. Full CI, physical validation, real providers and the requested security assessment remain unverified.

## Repository baseline

- Local branch `main`, commit `4cf8639d68b752cf604ce80c892230c70ac7c0c7`, tracking `origin/main`.
- Working tree was clean at handoff. No `AGENTS.md` was found in the checkout.
- FastAPI, SQLAlchemy, SQLite and Alembic form the modular backend. React, TypeScript and Vite form the frontend.
- Existing Graphify output was built at `c832e607`. It was used for navigation and checked against source.
- Local environments and project data directories were present. No real data directory was used for these checks.

## Architecture assessment

The database-backed orchestrator, agent registry, versioned artifacts and project folders remain in place. The backend exposes SDLC and repository routes. Migrations 0011 and 0012 add lifecycle records and repository workflows. Full deployment and operations orchestration remains deferred.

The architecture and database documents still described the SDLC foundation as unbuilt. Their historical plans are now labelled and current implementation is noted. The README status was updated to match.

## Test isolation and environment

Python 3.11.9, Node 26.15.0 and npm 12.2.0 were available. Commands ran on Windows in the local checkout. Each backend run set a fresh temporary `DAGSMITH_HOME`, removed `DAGSMITH_DATABASE_URL` and provider key environment overrides, and used a test token. Pytest's `conftest.py` selects its own temporary home before importing Dagsmith, substitutes the keychain in fixtures and checks the database location before the destructive client fixture.

This is application-level isolation. It does not constitute OS-level denial of access to other files or credentials. Only selected tests were run. No startup scripts, physical boards or live provider requests were used.

## Backend results

Commands below run from `backend` with `$python` set to the checkout's `.venv\Scripts\python.exe`. Exit codes are shown per command.

| Command | Result |
|---|---|
| `$python -m compileall -q dagsmith tests` | 0 |
| `$python -m pip check` | 1, pip absent |
| `uv --offline pip check --python .\.venv\Scripts\python.exe` | 0 from repository root, 45 packages compatible |
| `$python -c "from dagsmith import db; db.migrate(); print('migrations applied')"` | 0, fresh temporary home |
| `$python -m pytest -q -m "not live" tests/test_calculators.py tests/test_core.py tests/test_sdlc.py --deselect=tests/test_calculators.py::test_a_plan_for_mains_is_refused` | 0, 171 passed, 1 deselected, 431.92 s |
| `$python -m pytest -q -m "not live" tests/test_disciplines.py tests/test_microfactory_rules.py tests/test_vision.py tests/test_model_health.py -k "not a_refused_key and not nobody_else_is_asked"` | 0, 366 passed, 2 deselected, 100.03 s |

The selected backup/provider run used the following node IDs.

```powershell
$python -m pytest -q -m "not live" tests/test_backup.py::test_a_backup_can_really_be_restored tests/test_backup.py::test_a_failed_backup_leaves_no_half_file tests/test_backup.py::test_the_git_history_works_after_a_restore tests/test_backup.py::test_backup_over_the_api tests/test_providers.py::test_anthropic_format tests/test_providers.py::test_openai_format_and_cost tests/test_providers.py::test_retry_then_success tests/test_providers.py::test_nonsense_answers_become_clear_errors
```

Exit 1, 9 passed and 1 failed. Git reported `Filename too long` in the sandbox temporary directory during the restored-history test. Rerun with a shorter unique temporary directory and `--basetemp $base` returned 0, 1 passed. No source fix was needed for that environment failure.

## Frontend results

From `frontend`, `npm run typecheck` and `npm run build` both returned 0. Vite warned about chunks larger than 500 kB. Selected Vitest files returned 0, 25 files and 163 tests passed in 81.91 s. jsdom reported missing canvas support.

```powershell
$files = @(git ls-files 'src/*.test.ts' 'src/*.test.tsx' | Where-Object { $_ -notmatch '(safety|audit|app\.test|code\.test)' })
.\node_modules\.bin\vitest.cmd run --maxWorkers=2 @files
```

An earlier `npm test -- --maxWorkers=2 @files` attempt returned 1 because npm rejected the flag. Direct Vitest execution succeeded.

## CI results

The Windows workflow defines three backend shards and a frontend job. The rest shard includes files outside the explicitly listed shards. Jobs include migration smoke checks and JUnit artifact uploads. The workflow was inspected locally and was not run on GitHub Actions. Dependency vulnerability auditing was not performed.

## AI providers and agents

Mocked request formats, costs, retries, malformed responses and model health were covered by selected tests. Real provider compatibility, external outages and live token billing remain unverified. Core tests exercised scripted planning, task failure, cancellation and recovery. Agent output quality requires separate evidence from real projects.

## Engineering workflows

Selected calculator, discipline, vision and microfactory rule tests passed. These checks exercise software models and known examples. They establish no physical circuit, board or machine behavior. The limitations register remains in force.

## Security and safety controls

The requested cybersecurity review and adversarial testing were not performed. Security severity and dependency vulnerability status remain unassessed. Selected functional tests exercised some engineering approval and lifecycle behavior. Comprehensive approval-boundary validation remains unverified.

## Recovery and backup

Selected backup creation, restore, failed-backup cleanup, API and Git-history tests passed after the short-path rerun. Migration tests in the SDLC selection used temporary databases. Disk exhaustion, full interruption recovery and real-user restoration were not comprehensively validated.

## Performance observations

Selected backend runs took about 7 minutes and 100 seconds respectively. Frontend tests took about 82 seconds with two workers. These are local test timings. Runtime throughput and long-duration resource use remain unmeasured.

## Known limitations

No physical hardware validation, no live provider validation in this session, no real application checks for LTspice or QSPICE, and no full interactive browser walkthrough. See [limitations](LIMITATIONS_REGISTER.md) for the historical register. Full non-live suite totals were not independently collected.

## Findings and changes

| ID | Priority | Evidence and disposition |
|---|---|---|
| BASE-01 | High | Historical real-database loss makes isolation essential. Temporary-home checks and selected tests passed. OS-level isolation remains unverified. |
| BASE-02 | Medium | Architecture and database docs described existing SDLC work as unbuilt. Corrected current-state descriptions in README and those documents. |
| BASE-03 | Medium | Restored Git history test failed with a long sandbox path. Short-path rerun passed. Use a short temporary path when reproducing. |
| BASE-04 | Low | Frontend build reports large chunks. No performance regression measured. |
| BASE-05 | Low | Test output reports Starlette HTTPX deprecation and missing jsdom canvas support. No test failure from these warnings. |

## Remaining blockers and next milestone

Complete remaining permitted functional tests and interactive checks in an isolated environment. Obtain independent security assessment, validate real provider integrations with owner approval, and follow documented human bench procedures before making hardware claims. Run the actual CI workflow and review its artifacts. No release or deployment was performed.
