# Remediation results

> Historical snapshot from 2026-12-31 plus later PR #3 commits. Several "in part" rows below (SEC-10, SEC-15, REL-09) are fixed on the current branch; see [08_DEFECT_REGISTER.md](08_DEFECT_REGISTER.md) for item-level state and [13_FINAL_READINESS_REPORT.md](13_FINAL_READINESS_REPORT.md) for current status.

State on 2026-12-31, on top of commit `4cf8639`. The faults are listed in [08_DEFECT_REGISTER.md](08_DEFECT_REGISTER.md). The numbers of that historical run are in [03_TEST_RESULTS.md](03_TEST_RESULTS.md).

"Test" names the regression test that guards the fix. "Read" means the fix was seen in the code and has no test of its own.

## Fixed

| ID | What was changed | Guarded by |
|---|---|---|
| REL-F1, REL-07 | The rebuild of `projects` keeps its rows and first removes a table left by a stopped update | `test_sdlc.py`: `test_migration_0011_upgrades_existing_data_without_loss` |
| DR-06 | The screen sends the digest of the proof you saw | `sdlc.test.tsx`, and a browser run |
| DR-07 | The screen asks for the reason | `sdlc.test.tsx`, and a browser run |
| RR-01 | `*_test.py` counts as not run, so the result is "blocked" and the QA gate refuses it | `test_repositories.py`: `test_what_the_box_cannot_run_is_said` |
| RR-02 | A folder that cannot be loaded is an error of its own. The others still run | `test_sandbox.py`: `test_live_one_folder_that_cannot_be_loaded_does_not_hide_the_others`, in real Docker |
| RR-03 | The name of an inspector is checked for keys | `test_repositories.py`: `test_a_key_is_not_kept_as_an_inspector` |
| RR-04, RR-05 | Tabs "Code changes", "Test runs" and "Inspections and releases" | `repositories.test.tsx`, and a browser run with real Git and Docker |
| RR-07 | The rule for watering knows the short sentence. With "never", "not", "only" or anything added it still says NOT TESTED | `test_verdicts.py`: `test_the_short_watering_sentence_is_read_and_nothing_is_added_to_it`, `test_specialists.py`: `test_logic_tests_really_run_then_the_audit_agrees` |
| SEC-01, ARCH-1, 3, 4 | Stages open in order, one at a time, after a passed and current gate | `test_sdlc.py`: `test_stages_open_in_order_and_one_at_a_time` |
| SEC-02, ARCH-2 | An approval belongs to the proof it was given for, and goes stale when that changes | `test_sdlc.py`: `test_a_passed_gate_is_stale_when_anything_it_rests_on_changes`, `test_an_approval_is_for_what_the_person_saw` |
| SEC-03 (headers) | Each answer carries a content policy and the usual headers | `test_safety.py`: `test_every_answer_has_the_browser_rules` |
| SEC-04, DR-09 | Texts with a known kind of key are refused | `test_safety.py`: `test_a_key_is_not_kept_in_a_project`, `test_sdlc.py`: `test_a_key_is_not_kept_in_lifecycle_texts` |
| SEC-05, 06 | A key that cannot be sent is refused when you save it | `test_providers.py`: `test_a_key_that_cannot_go_into_a_header_is_refused` |
| SEC-07 | A key stays with the address it was saved for | `test_providers.py`: `test_a_key_stays_with_the_address_it_was_saved_for` |
| SEC-08 | A high risk needs a reason to close | `test_sdlc.py`: `test_a_high_risk_is_accepted_closed_or_lowered_only_with_a_reason` |
| SEC-09 | An archived project takes no lifecycle changes | `test_sdlc.py`: `test_an_archived_project_takes_no_lifecycle_changes` |
| SEC-13 | The 1 MB limit holds for all but uploads | `test_safety.py`: `test_only_uploads_may_be_large` |
| SEC-14 | The unpacked size is compared with the free space | `test_backup.py`: `test_a_backup_that_does_not_fit_is_not_unpacked` |
| SEC-18 | The path says `<you>` | Read |
| REL-F2 | Lifecycle writes take the write lock first | `test_sdlc.py`: `test_requests_at_the_same_time_get_their_own_keys` |
| REL-01 | The page gives up on a request after a time and says so | `app.test.tsx` |
| REL-02 | Nothing is written over your files while Git is locked | `test_projects.py`: `test_your_changes_are_not_written_over_while_git_is_locked` |
| REL-03 | The check runs before the update is stored | `test_sdlc.py`: `test_an_update_that_would_break_a_reference_changes_nothing` |
| REL-04 | The folder is removed, also files Git made read only | `test_projects.py`: `test_a_project_that_could_not_be_made_leaves_no_folder` |
| REL-05 | A missing folder is skipped | `test_projects.py`: `test_missing_folders_are_no_error_in_the_file_list` |
| REL-06 | One handler says when the disk is full | Read |
| REL-08 | Both say `Double` | `test_platform.py`: `test_migrations_match_models_and_run_twice` |
| REL-10 | A damaged backup is refused in plain words and leaves nothing | `test_backup.py`: `test_a_damaged_backup_leaves_nothing_behind` |
| REL-11 | New wording | Read |
| REL-12 | The task is read again under the lock | Read |
| ARCH-5 | Plan is refused for a software project | `test_core.py`: `test_a_software_project_does_not_get_an_engineering_plan` |
| ARCH-6, 7 | New texts | Read |
| ARCH-8 | The button shows only where the server accepts it | Read |
| DR-01, 05, 08 | Tests check where they write, check the status first, and count only their own containers | [DR](../audits/DEFECT_REGISTER.md) |
| PERF-04 | CI runs the backend tests in three jobs | `ci.yml`. Not seen on GitHub yet |

## Fixed in part

| ID | Done | Left |
|---|---|---|
| SEC-10 | Fixed in PR #3: research fetches use the checked public-document fetcher and revalidate every redirect | — |
| SEC-12 | The checkout keeps no login | Hashes for Python packages |
| SEC-15 | Fixed in PR #3: a candidate start token is checked before replacing the saved token | — |
| REL-09 | Fixed in PR #3: lifecycle initialization, settings and model-role writes are serialized with locks | — |

## Left on purpose

SEC-03 (token in browser storage), SEC-16, SEC-20, RR-06 and PERF-01 to 03. The register gives the reasons. SEC-11, SEC-17, SEC-19, DR-02, DR-03 and DR-04 are small and wait.
