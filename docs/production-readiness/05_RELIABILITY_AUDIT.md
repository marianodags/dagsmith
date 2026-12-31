# Reliability audit

**Later on the same day most of these findings were fixed.** This page keeps what was seen at the time. The state of each finding is in [08_DEFECT_REGISTER.md](08_DEFECT_REGISTER.md), the fixes are in [10_REMEDIATION_RESULTS.md](10_REMEDIATION_RESULTS.md).

Date: 2026-12-31. Audit only: no product code was changed for it. Failures were injected into throwaway copies on this PC, each with its own data folder, its own port, an empty stand-in for the Windows keychain and a fake AI server on 127.0.0.1.

**The code changed while this audit ran.** The first pass read the tree of 00:39 to 00:55. Others repaired the database update and the lifecycle writes in that time, and added migration 0012. The second pass used a frozen copy of the tree of 01:05. Results below are from the second pass, and "before" shows the first one where it was different. Line numbers are from 01:24.

## Result

- **The worst fault is repaired in the code: an update to schema 0011 failed on a database with real work in it, and after that Dagsmith did not start any more.** The owner's own database is in that state. On a temporary copy of it, the repaired code updates it and starts, and all compared rows stay the same.
- **The owner's real database was not changed by this audit.** Its file is the same as before the audit, from 2026-12-30 23:24: marked 0009, with the changes of 0010 in it. The next real start will update it, and keeps a copy first.
- Work in progress survives hard kills, a slow or lost AI provider and a locked database. No duplicate and no half result was found.
- Open: 4 at P2, 3 at P3, 5 at P4. The most important one is REL-02: after a crash, your own edits can be overwritten without a trace.

## Matrix

PASS: it really ran and did what is expected. FAIL: it ran and did not. "Script" is a file in `%TEMP%\dagsmith-swarm\findings\`. That is a temporary folder.

| # | Scenario | How injected | Expected | Actual | Result | Evidence |
|---|---|---|---|---|---|---|
| 1a | AI provider down, one question | Address where nobody listens | A clear error | 502 "Cannot reach Down". It took 11 to 12 s | PASS | `rel_provider.py` |
| 1b | AI provider down, in a task | The same | The task waits for its own next try, with the reason | Pending, reason shown, next try planned | PASS | `rel_provider.py`; `test_a_busy_provider_is_tried_again_without_you`. The wait of 60 s itself was not sat out |
| 1c | Provider answers 500 | Fake server | A few tries, then the reason | 3 requests, then 502 with the reason | PASS | `rel_provider.py` |
| 2 | Slow provider | Answer after 9 s, limit 5 s | One request, then the reason | Exactly that, after 5.7 s | PASS | `rel_provider.py` |
| 3a | Too many requests (429) | `Retry-After: 600`, and 3 s in a task | The wait is respected | "Free again in about 10 minutes". The task asked once in 5 s | PASS | `rel_provider.py`; `test_background_work_waits_as_long_as_the_provider_asks` |
| 3b | Quota used up | 429 with "insufficient_quota" | Not asked again and again, clear next step | Asked once, reason shown. The advice is wrong, see REL-11 | PASS | `rel_provider.py` |
| 4a | Answer is a web page, or has the wrong shape | Fake server | A clear error | 502 in plain words | PASS | `rel_provider.py` |
| 4b | Connection breaks in the middle of the answer | 18 of 5000 bytes sent | A clear error | 3 tries, then 502 | PASS | `rel_provider.py` |
| 4c | Cut, empty or useless text, in a task | Fake server | No result is made from it | Failed after 3 questions, next task blocked, no result | PASS | `rel_provider.py` |
| 5 | No model set | New data folder | Refused before work starts | 409 "Choose a default model in Settings first", no task made | PASS | `rel_provider.py`; `test_planning_needs_a_model` |
| 6a | Killed while a model works | Real process killed hard, started again | The task says so, nothing is asked by itself, a retry works once | "Dagsmith closed while this was running", one result after the retry | PASS | `rel_crash.py` |
| 6b | Killed at 7 random moments, and 4 times while a result was saved | Same | No duplicate, no lost result, database sound | All true. One kill left a Git lock file, see 12c | PASS | `rel_crash.py`, `rel_crash_save.py` |
| 7 | Three starts at once, same folder and port | Three real processes | One lives, the others stop politely | Exactly that | PASS | `rel_crash.py`; `test_a_second_start_stops_before_it_touches_the_first_ones_work` |
| 8a | ngspice, KiCad, PlatformIO, Docker, Git, FreeCAD missing | The search finds nothing | "Missing" with the way to install, never a pass | Exactly that. A self-test answers 409 | PASS | `rel_more.py` |
| 8b | Simulation without ngspice | Same | No result, and the reason | The run is stored as refused: "ngspice is not installed" | PASS | `rel_more.py` |
| 8c | Git missing | Same | The project is made, and it is said | Made. Only the event log says "no revision saved" | PASS | `rel_more.py` |
| 9a | A tool hangs and has started a child | Real program, limit 3 s | Both are ended | Ended after 3.0 s, the child too | PASS | `rel_more.py` |
| 9b | A tool crashes | Real crash | Not a pass | Not a pass | PASS | `rel_more.py`; `test_a_tool_that_fails_is_never_a_pass` |
| 10a | Another program holds the database, on a click | Write lock | A clear "busy", reading works, nothing left over | 503 after 7 s, reading works. A folder of the project that was not made stays | **FAIL** | `rel_storage.py`, REL-04 |
| 10b | Locked for 12 s just when a result is stored | Same | No task hangs | Failed and blocked with a reason, a retry finishes. The model has to be asked again | PASS | `rel_storage.py` |
| 11a | Disk full while a result is written | The write raises "No space left" | The result is not lost, and it is said | Safe in the database, the task says the file was not saved | PASS | `rel_storage.py` |
| 11b | Disk full on a new project or a changed name | Same | Clear words, nothing half done | Nothing half done, but only "Internal Server Error" | **FAIL** | `rel_storage.py`, REL-06 |
| 11c | Database cannot grow, or its file is read only | SQLite page limit; read-only file | A clear refusal | 503 in plain words, works again after | PASS | `rel_storage.py`, `rel_more.py` |
| 12a | Damaged result file or `project.json` | Overwritten with garbage | Results come from the database | Exactly that. `project.json` is written anew at the next change | PASS | `rel_storage.py` |
| 12b | Project folder gone, or one empty folder in it deleted | Renamed, removed | A clear message | Plan and changes answer 409. The file list answers 500 | **FAIL** | `rel_storage.py`, `rel_more.py`, REL-05 |
| 12c | Git lock file left over by a crash | `.git/index.lock` placed. A real kill also left one, 1 of 7 in the second pass | Your own edit is kept, or you are told | The edit is overwritten and is not in the history. The task shows no word of it | **FAIL** | `rel_storage.py`, `rel_crash.py`, REL-02 |
| 13a | Update of an old database from 0009 and 0010, with projects, tasks, links, results, decisions | Temporary databases | It works, rows the same, no broken reference | All true. **Before: FAIL**, both stopped with "FOREIGN KEY constraint failed" | PASS | `rel_migrate.py`, `--old` runs the earlier code |
| 13b | Second start after that failure | Same | It recovers | From 0009: repaired. From 0010: still "table _alembic_tmp_projects already exists". **Before: FAIL for both** | **FAIL** | `rel_migrate_edge.py`, REL-07 |
| 13c | A temporary copy of the real database | Read only copy, deleted after | Update and start work, rows the same | True, for 9 tables. **Before: FAIL**, exit code 3 at every start | PASS | `rel_migrate_real.py` |
| 13d | A copy is kept before the update | Same | A copy with the old schema | Kept once, not again at the next start. **Before: FAIL**, no copy | PASS | `rel_migrate_real.py` |
| 13e | The update stops half way | Error in the middle of 0011 | All of it is taken back | True, and the next start finishes it | PASS | `rel_migrate_edge.py`; `test_an_update_that_fails_changes_nothing_and_keeps_a_copy` |
| 13f | A row that points to nothing | Placed in an old database | Refused, nothing changed | Refused, but the update was already stored. The next start goes on without a word | **FAIL** | `rel_migrate_edge.py`, REL-03 |
| 13g | Old rows that break a new rule | Rows with odd names and text | They stay | They stay. By reading: the rules of 0011 on old tables are only for its new columns, which get a fixed value | PASS | `rel_migrate.py` |
| 13h | Tables and models agree after 0012 | Existing tests | No difference | One: `test_runs.seconds` | **FAIL** | `test_migrations_match_models_and_run_twice`, REL-08 |
| 14a | Backup and restore | Real files | Rows and project files the same | Number of rows in every table and all project files byte for byte the same | PASS | `rel_storage.py`; `test_the_git_history_works_after_a_restore` |
| 14b | Damaged backup | Cut in half; one byte changed | Refused | Refused. The command line shows a Python error, and the changed one leaves files behind, see REL-10 | PASS | `rel_storage.py` |
| 14c | Backup from schema 0010, with one project and one task | Restored, then a real start | It works | It works | PASS | `rel_more.py` |
| 14d | Database file is garbage | Overwritten | No start, nothing overwritten | Exit code 3, file untouched. Only a Python error is shown | PASS | `rel_more.py` |
| 15a | Plan, stop, approve and reject, 8 times at once | 8 requests at the same moment | One counts | One counts, the others 409 | PASS | `rel_parallel.py` |
| 15b | Retry and redo at once | 8 and 4 requests | The work is done once | Done once. But 7 or 8 retries are accepted, see REL-12 | PASS | `rel_retry.py` |
| 15c | Lifecycle records at once (requirements, stories, risks, decisions, briefs, edits) | 6 to 8 requests | All kept, no double key | All kept, `REQ-001` to `REQ-008`. **Before: FAIL**, 4 to 7 of 8 got "Internal Server Error". No double key was ever stored | PASS | `rel_parallel.py` |
| 15d | One stage gate, stage start, step forward or decision, 6 times at once | 6 requests | One counts | One counts. **Before: FAIL**: 6 "passed" records, 6 stages active at once, one decision both accepted and rejected | PASS | `rel_parallel.py` |
| 15e | First look at the lifecycle page, settings, model role, backup, at once | 3 to 6 requests | No error | "Internal Server Error" or "No backup was made" for some. No data lost | **FAIL** | `rel_parallel.py`, REL-09 |
| 16a | Stop during a running answer | Answer after 3 s | Stopped at once, late answer dropped, retry works | Exactly that | PASS | `rel_provider.py`; `test_cancel_throws_away_the_late_answer` |
| 16b | Stop while it waits for a limit | 429 | Nothing more is sent | Nothing more in 5 s | PASS | `rel_provider.py` |
| 17a | Dagsmith is closed while the page is open | Real browser, process killed | It is shown, typed text is kept | "Not connected", "Dagsmith is not running", form text kept | PASS | `rel_ui.py`, by hand in the browser |
| 17b | It comes back | Started again | The page goes on | The status bar goes on by itself. A page that had failed needs "Try again" | PASS | Same |
| 17c | It takes the connection but never answers | A port that never answers | It is shown | The bar still said "Working, 1 running task" after 50 s | **FAIL** | Same, REL-01 |

## Defects

### Repaired during the audit, and tested again

**REL-F1, P1. Update 0011 stopped every start on a database with work in it.** Step 0011 rebuilds the table `projects`. SQLite refuses to drop the old one while rows point to it. The update also was not one transaction, so the changes of 0010 stayed while the mark went back to 0009, and each later start failed with "duplicate column name: auto_pick". No row was lost. The test for 0011 missed it, because it used a connection without the foreign key check that Dagsmith itself uses.

**REL-F2, P3. Lifecycle writes at the same moment** failed with a plain error, or counted several times (15c, 15d). They now take the write lock first.

### Open

**REL-01, P3. A hung Dagsmith looks alive.** `frontend/src/api.ts`, `call`: no time limit. `work.tsx` asks again only after an answer, so it never asks again. Fix: a time limit for the reads that repeat, such as `/work`. Not for model questions, which may take minutes. No test exists for this, nor for "Not connected".

**REL-02, P2. A left over Git lock turns off the history without a word, and your own edits are lost.** `projects.py:105`: before Dagsmith writes over files, it commits "Your changes", but it does not look whether that worked. Then every save fails the same way, and only the event log says so. Reproduce: `rel_storage.py`, "12 left over Git lock". Fix: when that commit fails for another reason than "nothing to commit", raise an `OSError` before writing. The result then stays safe in the database, and the task says its file was not saved. That way exists already (11a).

**REL-03, P2. "Nothing was changed" is not true when the update finds a broken reference.** `db.py:620`: Alembic stores its work by itself at the end, before the check in line 621. Fix, tried in the script and it works: call `conn.begin()` before `BEGIN IMMEDIATE`, and use `conn.commit()` and `conn.rollback()`. The real database has no broken reference, so it does not meet this.

**REL-04, P2. A project that could not be made leaves its folder.** `projects.py:151`: Git makes its files read only, Windows then refuses to delete them, and `ignore_errors=True` hides it. Fix: take the read-only mark away and delete again (`onerror`). The test `test_failed_create_leaves_nothing_behind` did not catch it.

**REL-05, P3. The file list fails when a project folder or one of its standard folders is gone.** `projects.py:37` asks about a path that is not there. Fix: skip a folder that does not exist.

**REL-06, P4. A full disk is only "Internal Server Error"** on a new project and on a changed one. Fix: one handler for `OSError` in `main.py`, like the one for the database.

**REL-07, P3. A database at 0010 that failed in the old code stays stuck** on the left over table `_alembic_tmp_projects`. The real one is not in this state. Fix: drop that table inside the update before it starts.

**REL-08, P2. Migration 0012 and the model do not agree** on `test_runs.seconds` (`Float` and `Double`). Three existing tests fail at 01:24. This is work in progress. Fix: `sa.Double()` in 0012.

**REL-09, P4. Small collisions at the same moment.** The first look at a lifecycle writes the stages without the lock (`sdlc.py:886`), new settings and model roles collide (`main.py:619`, `658`), and two backups can get the same name (`backup.py:50`). A click is refused, nothing is lost.

**REL-10, P4. A damaged backup is refused with a Python error**, and unpacked files can stay in the new folder, so a second try there is refused too. `backup.py:94`.

**REL-11, P4. Wrong advice when a quota is used up.** `recovery.py:11` says "Dagsmith waits ... then tries again", but the task has failed and is not tried again.

**REL-12, P4. Several retries at once are all accepted.** `core.py:76` looks at a task that was read before the lock. The work was done once, but the event log gets a line for each.

Also seen: "Test model" shows an empty answer in green as "(empty answer)" (P4). "Create project" sent 6 times makes 6 projects. The page switches its button off while it saves.

## Not checked

- NOT RUN: the real database itself. Only a copy was updated.
- NOT RUN: a real AI provider, a really full disk, a power cut, a damaged disk.
- NOT RUN: real KiCad, PlatformIO, Docker and FreeCAD under failure. Stand-ins and existing tests cover them. The tests marked "live" were not started.
- NOT RUN: Dagsmith's own second try after 60 and 300 s, and very large databases.
- NOT RUN: failure tests for migration 0012 and the new repository part, which appeared during the audit. Only the update through 0012 was run.
- NOT RUN: whole test suite. `test_start.py`, `test_backup.py` and `test_toolcheck.py`: 76 passed, 2 failed (REL-08), 12 live ones left out. A run that also held the provider, model health and sandbox tests was cut off by its time limit, so it is no evidence.
- The kill tests hit the first tasks of a plan. A kill during a KiCad, PlatformIO or simulation step was not tried.
