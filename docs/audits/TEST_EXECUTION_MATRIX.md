# Test execution matrix

All backend pytest runs used Python 3.11.9 in the checkout's `.venv`. Each process used a new temporary root, `TEMP` and `TMP` pointing to it, and `DAGSMITH_HOME` under it. Except for the isolation probe, inherited database and provider-key overrides were removed. `DAGSMITH_API_TOKEN` was a test value. `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` and `PYTHONUTF8=1` were set. Inherited `PYTEST_ADDOPTS`, `PYTEST_PLUGINS` and `PYTHONPATH` were removed.

Commands below run from `backend` unless noted. Each `$base` denotes a unique, nonexistent directory under the new temporary root. Pytest may delete an existing `--basetemp` directory, so never reuse one containing data.

## Backend

| Check | Exit | Result |
|---|---:|---|
| `python -m compileall -q dagsmith tests` | 0 | Passed |
| `uv --offline pip check --python .\.venv\Scripts\python.exe` from root | 0 | 45 packages compatible |
| `python -c "from dagsmith import db; db.migrate(); print('migrations applied')"` | 0 | [Fresh migration](results/migrations.txt) |
| Core, calculators and SDLC | 0 | 171 passed, 1 deselected, 487.22 s |
| Disciplines, rules, vision and model health | 0 | 366 passed, 2 deselected, 114.56 s |
| Backup and provider | 0 | 10 passed, 11.81 s |
| Mains calculation | 0 | 1 passed |
| Test home | 0 | 3 passed, 1.77 s |
| Twin and maturity | 0 | 67 passed, 2 deselected, 56.58 s |
| Electronics | 0 | 10 passed, 2 deselected |
| Components | 0 | 50 passed, 13 deselected |
| Backup recovery | 0 | 4 passed, 5.43 s |
| Repository and knowledge | 1 | 7 passed, 2 failed, 1 error |
| Repository diagnostic | 1 | 1 failed |
| The three repository workflow cases on the host, 2026-12-31 | 0 | 3 passed, [logs](REPOSITORY_WORKFLOW_AUDIT.md) |
| Repository tests, not live, in two parts, 2026-12-31 | 0 | 27 passed |
| SDLC, in two parts, 2026-12-31 | 0 | 37 passed |
| Sandbox against real Docker, 2026-12-31 | 0 | [10 passed](results/host-real-sandbox.txt). 6 of them failed before DR-08 was fixed |
| A commit in the real sandbox, 2026-12-31 | 0 | [1 passed](results/host-real-sandbox-repositories.txt) |

The earlier backup/provider command contained eight node IDs. The final node has three parameter values. Ten cases were collected. The earlier nine passes and one failure were consistent. [Current output](results/backup-provider.txt) shows ten passes.

The mains test uses a fake context and checks a calculation refusal. It ran separately from the core group. No hardware or live provider was involved.

The repository workflow failures occurred when Git's shell reported `NtCreateDirectoryObject ... 0xC0000022`. The API returned an error response, and tests then looked up success fields. [Original output](results/repository-knowledge.txt) and [full diagnostic](results/repository-diagnostic-full.txt) preserve the failure. The host run above settled it: no application defect.

### Selections

All commands use the local Python executable. `$base` is fresh for each invocation.

```powershell
..\.venv\Scripts\python.exe -m pytest -q -m "not live" --basetemp $base tests/test_calculators.py tests/test_core.py tests/test_sdlc.py --deselect=tests/test_calculators.py::test_a_plan_for_mains_is_refused
..\.venv\Scripts\python.exe -m pytest -q -m "not live" --basetemp $base tests/test_disciplines.py tests/test_microfactory_rules.py tests/test_vision.py tests/test_model_health.py -k "not a_refused_key and not nobody_else_is_asked"
..\.venv\Scripts\python.exe -m pytest -q -m "not live" --basetemp $base tests/test_backup.py::test_a_backup_can_really_be_restored tests/test_backup.py::test_a_failed_backup_leaves_no_half_file tests/test_backup.py::test_the_git_history_works_after_a_restore tests/test_backup.py::test_backup_over_the_api tests/test_providers.py::test_anthropic_format tests/test_providers.py::test_openai_format_and_cost tests/test_providers.py::test_retry_then_success tests/test_providers.py::test_nonsense_answers_become_clear_errors
..\.venv\Scripts\python.exe -m pytest -q -m "not live" --basetemp $base tests/test_calculators.py::test_a_plan_for_mains_is_refused
..\.venv\Scripts\python.exe -m pytest -q -m "not live" --basetemp $base tests/test_own_folder.py tests/test_test_environment.py
..\.venv\Scripts\python.exe -m pytest -q -m "not live" --basetemp $base tests/test_microfactory.py tests/test_maturity.py -k "not twin_cannot_reach_the_outside and not host_has_no_word_for_a_motor"
..\.venv\Scripts\python.exe -m pytest -q -m "not live" --basetemp $base tests/test_backup.py::test_a_missing_or_empty_database_gives_no_backup tests/test_backup.py::test_no_project_is_saved_while_its_files_are_copied tests/test_backup.py::test_a_backup_that_does_not_fit_is_not_unpacked tests/test_backup.py::test_a_damaged_backup_leaves_nothing_behind
..\.venv\Scripts\python.exe -m pytest -q -m "not live" --basetemp $base tests/test_microfactory_electronics.py -k "every_quoted_line or sorting_machine_gets or electronics_engineer_hands_over or broken_rule_stops or auditor_finds"
..\.venv\Scripts\python.exe -m pytest -q -m "not live" --basetemp $base tests/test_components.py -k "every_shipped_record or status_is_computed or every_kind or numbers_and_units or quote_that_is_not or altered_number or edge_digit or undersized_parts or missing_number or order_is_plain or routes_list"
..\.venv\Scripts\python.exe -m pytest -q -m "not live" --basetemp $base tests/test_repositories.py::test_a_change_is_tested_approved_applied_and_taken_back tests/test_repositories.py::test_from_requirement_to_release tests/test_repositories.py::test_a_run_of_a_revision_is_kept_as_it_was tests/test_repositories.py::test_migration_0012_adds_tables_and_keeps_rows tests/test_knowledge.py::test_index_follows_an_update tests/test_knowledge.py::test_text_encodings tests/test_knowledge.py::test_chunks_cover_the_text_and_keep_pages tests/test_knowledge.py::test_answer_keeps_only_statements_with_a_real_quote tests/test_knowledge.py::test_no_surviving_quote_means_not_found tests/test_knowledge.py::test_schema_comparison_ignores_only_the_index
```

The diagnostic reran the first repository case with `-vv --showlocals -o truncation_limit_chars=0 -o truncation_limit_lines=0`. The isolation probe supplied a disposable `DAGSMITH_DATABASE_URL` and placeholder provider keys. Its target file was absent after the run.

## Frontend

From `frontend`, `npm run typecheck` and `npm run build` returned 0. [Build output](results/frontend-build.txt) contains the large-chunk warning.

```powershell
$files = @(git ls-files 'src/*.test.ts' 'src/*.test.tsx' | Where-Object { $_ -notmatch '(safety|audit|app\.test|code\.test)' })
.\node_modules\.bin\vitest.cmd run --maxWorkers=2 @files
.\node_modules\.bin\vitest.cmd run --maxWorkers=2 src/app.test.tsx src/pages/code.test.tsx -t 'server errors reach|creating a project|a hybrid project|missing tools|a plan shows|saving sends|Ollama does not|a late answer|a broken address|the menu reaches|Escape closes|Ctrl\+K|closing the palette|a model writes|a finished program|a run that the server|a change is saved'
```

The first selection returned 0 with 25 files and 163 tests passed in 94.16 s. The second returned 0 with 17 passed and 8 skipped by the name filter. See [functional output](results/frontend-functional.txt) and [additional output](results/frontend-additional.txt). On 2026-12-31 the whole frontend suite ran in two shards: 29 files, 202 tests passed. No log was kept. jsdom reported missing canvas support.

## Coverage limits

The focused [repository workflow audit](REPOSITORY_WORKFLOW_AUDIT.md) reran all three failures individually. Each returned exit 1 with the same Git shell error. After improving test diagnostics, all three remained blocked. The read-only metadata and migration cases passed, along with three new diagnostic, Unicode-path and missing-Git tests.

The full backend suite was not run. Live tests were excluded, except the two Docker rows above. Security-focused tests and dependency vulnerability checks were not performed. No hosted CI result or physical validation is available.
