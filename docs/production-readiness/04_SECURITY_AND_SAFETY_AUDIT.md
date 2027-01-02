# Security and safety audit

> Historical snapshot from 2026-12-31. Later fixes are recorded in [08_DEFECT_REGISTER.md](08_DEFECT_REGISTER.md) and summarized in [13_FINAL_READINESS_REPORT.md](13_FINAL_READINESS_REPORT.md).

**Later on the same day most of these findings were fixed.** This page keeps what was seen at the time. The state of each finding is in [08_DEFECT_REGISTER.md](08_DEFECT_REGISTER.md), the fixes are in [10_REMEDIATION_RESULTS.md](10_REMEDIATION_RESULTS.md).

Date: 2026-12-31. Scope: `backend/dagsmith`, `frontend/src`, `.github/workflows/ci.yml` and the Git history, as they are in the working tree, with the uncommitted lifecycle work. Audit only: no product code was changed.

**The code changed while this audit ran.** The first pass read the tree of about 00:40 to 00:50, and line numbers are from then unless a line says "now". Then stage gates and the repository part (`repositories.py`) were added. `sec_api.py`, `sec_sdlc.py` and the new `sec_repo.py` ran again on the tree of 01:08 to 01:15. The other scripts were not repeated.

Every script used a new temporary data folder and a stand-in for the Windows keychain. No board, serial port, camera or running program was touched.

## Result

- **Found: Critical 0, High 0, Medium 4, Low 11, Info 5.**
- **Fixed by others during the audit and tested again: SEC-01 (Medium) and SEC-09 (Low). SEC-02 is mostly fixed.** Still open: Medium 3, Low 10, Info 5.
- No way was found to load firmware, open a port, open the camera or run generated code without the person's click.
- No way was found to reach the API without the token.
- The weakest part was the new software lifecycle (`sdlc.py`). The steps around its gate could be walked past. That is closed now. A high risk can still be closed without a reason (SEC-08).

"P" is the level from the audit rules. The threat is small by design: one person, one computer, 127.0.0.1 only.

## Findings

### Medium

**SEC-01, P2, FIXED during the audit. A lifecycle stage could start although no gate was passed.** Proven on the first tree, `sec_sdlc.py` cases 5, 6 and 9. On the new tree the same cases are refused with 422 and 409.
- `start_visit` (`sdlc.py:1149`) only checks that no other stage is active. In a new project, Deployment starts at once and is shown as active. The page has a "Start stage" button for this (`Sdlc.tsx:150`).
- `_visit_transition` (`sdlc.py:557`) accepts any target for "forward". From a passed Inception it went straight to Deployment, and a second call also opened Operations.
- Effect: the page shows a stage that was never earned. Nothing is deployed, because Dagsmith has no deployment (L71).
- Fix: "forward" may only go to the next stage. "Start" needs the stage before it to be passed, except for the first one.

**SEC-02, P2, MOSTLY FIXED during the audit. A stale or incomplete approval still opened the way.** Proven on the first tree, cases 7 and 8. On the new tree the stale gate is refused with 409, and a new brief or risk marks it stale. **Still open:** the third point below.
- After the gate passed, a requirement was changed. The page said "stale", and "forward" still worked.
- After the gate passed, a new product brief and a high risk without an owner were added. The gate was not marked stale. `_gate_stale` (`sdlc.py:432`) compares requirements only, although the gate also stores the brief and the risks.
- Open, by reading, not run: the approval request (`GateIn`, now `sdlc.py:873`) does not say which versions the person saw, so a change in another window is approved too. The code lab already solves this with a hash.
- Fix for the open point: send the versions seen with the approval, and refuse it when they differ.

**SEC-03, P3. The page is sent without protective headers, and the token lies in browser storage.** Headers proven with `sec_api.py`. An attack was not shown.
- `/` answers without Content-Security-Policy, X-Frame-Options, X-Content-Type-Options and Referrer-Policy (`main.py:681`).
- The token is in `localStorage` (`api.ts:53`), so any script that ever runs in this page has full use of the API. The token never changes or expires.
- What lowers the risk: no `dangerouslySetInnerHTML`, `innerHTML` or `eval` was found in `frontend/src`. File text is shown as React text.
- Fix: one small middleware that adds `default-src 'self'` with the few exceptions the page needs, `frame-ancestors 'none'` and `nosniff`.

**SEC-04, P3. A key typed into a project is kept, although Dagsmith can recognise it.** Proven with a made-up key in `sec_api.py` and `sec_sdlc.py` case 12.
- Chat and code lab requests are cleaned with `redact`. Project descriptions and lifecycle texts are not.
- The made-up key was found in the database answer, in `project.json` and in the project's Git commit (`projects.py:110`). Git keeps it after you delete it. By reading: it also goes to the model as part of the idea (`base.py`, `brief`) and into each backup.
- L37 covers keys with an unknown shape only. This one had a known shape.
- Fix: refuse a known key shape when a project or lifecycle text is saved, and say why.

### Low

| ID | Level | Finding | Evidence | Smallest fix |
|---|---|---|---|---|
| SEC-05 | P3 | A stored key with a line break inside is printed in the error and kept in `ai_calls.error`, for a provider of kind `anthropic` and a key without a known shape. The error of httpx quotes the header (`providers.py:155`) | Proven: `sec_more.py`, `sec_key_db.py`, one row held the made-up key | Refuse a key with spaces, control characters or letters outside ASCII in `store_key` (`main.py:485`) |
| SEC-06 | P3 | A key with a letter outside ASCII is accepted. Each later call then ends in a bare error 500 | Proven: `sec_api.py`, "ODD KEY" | Same as SEC-05 |
| SEC-07 | P3 | A key belongs to a provider's id, not to its address. If someone changes the address in a backup and you restore it on the same computer, your key goes to that address | Proven with a local stand-in: `sec_more.py` | Store the host next to the key and compare it in `get_key` (`providers.py:100`) |
| SEC-08 | P3 | A high risk that is set to "closed" no longer blocks the gate, also without owner, measure or reason (now `sdlc.py:617`, `sdlc.py:1163`) | Proven on both trees: `sec_sdlc.py` 8c | Ask for a reason when a high risk is closed or accepted, and list it at the gate |
| SEC-09 | P3, FIXED during the audit | On the first tree an archived project could still pass a gate and change requirements. The rest of Dagsmith refuses this. "Reopen" of an open stage makes a second active visit of the same stage | Proven: `sec_sdlc.py` 11, 11b, 14 | Done. The new tree answers 409 in all three cases |
| SEC-10 | P3 | `research.fetch` follows redirects without a look at the target (`research.py:98`). `components.fetch` checks each step. A maker's site could send Dagsmith to an address inside your network. The start addresses are fixed in code and no key is sent | By reading, not run | Use the checked version from `components.py` |
| SEC-11 | P3 | The start link with the token is handed to the browser as a command and may stay in its history. The address is cleaned only after the page has loaded (`__main__.py:46`, `api.ts:54`) | By reading, not run | A start code that works once, or a new token at each start |
| SEC-12 | P3 | CI installs Python packages without hashes, and packages that others pull in have no fixed version. pip itself is upgraded to whatever is newest. `checkout` leaves its read-only token on the runner | By reading | A lock file with hashes, and `persist-credentials: false` |
| SEC-13 | P4 | The 1 MB limit does not hold for JSON requests below `/api/knowledge`, `/api/voice` and `/api/vision` (`main.py:53`). 5 MB were read in full. Only someone with the token can do it | Proven: `sec_api.py`, "5 MB BODY" | Exempt the three upload routes only |
| SEC-14 | P4 | Restore has no size limit. A 0.2 MB archive became 200 MB | Proven: `sec_more.py`, "ZIP" | Add up the sizes and compare them with the free space |
| SEC-15 | P4 | A start link with a wrong token replaces the good one in the browser, and `#token=%` makes the page fail to start (`api.ts:53`). An empty `data/api_token` file locks everybody out, but lets nobody in | Token file proven: `sec_more.py`. Link by reading | Keep the old token if the new one is refused. Write the file in one step |

### Info

| ID | Finding |
|---|---|
| SEC-16 | `Pillow 13.0.0` has the advisory GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940), rated moderate, without a fixed release. It needs `ImageMath`, which Dagsmith never uses, and a TIFF file, which `vision.py:19` does not accept. Not reachable today. `docs/CI.md` names it already |
| SEC-17 | `redact` does not know Slack, npm and GitLab keys, web tokens (JWT), private key blocks, Basic logins or a password in an address. This is limit L37 |
| SEC-18 | One tracked research document shows a Windows user name in a path: `docs/research/competitive-analysis/TESTING_AND_VALIDATION_PLAN.md:272` |
| SEC-19 | The host name `testserver` is accepted outside tests too (`main.py:78`). The token is still needed |
| SEC-20 | A board layout can be made from a circuit that you have not approved. The record and the log say so (`pcb.py`, `make_board`), and it is only a file. A provider address may be any `https` address, also one inside your network. You type it yourself, and plain `http` works for this computer only |

## Controls that were run

| Control | What was done | Result |
|---|---|---|
| Token on every route | All routes from `app.routes`, on the new tree 146 routes and 584 calls: no token, a wrong one, one without "Bearer", an empty one | 401 each time. Only `/api/health` is open, as intended |
| Second token check | The 125 routes of the first tree with `Guard` switched off | 401 each time, except health. Not repeated for the new routes |
| Path tricks | Double slash, capitals, encoded letters, `..` after `/api/health` | 401 or 404 |
| Real connection | uvicorn on a free port | Good token 200, none 401, wrong host 400 |
| Listening address | The real `own_port()` with another port | 127.0.0.1 only |
| Host name | Foreign names, a name that begins with 127.0.0.1, a cloud metadata address | 400 |
| Other websites | A preflight request from a foreign page | 401, and no CORS permission |
| Body size | 5 MB, also in pieces, on normal routes | 413. Without token 401. See SEC-13 |
| Project files | `..`, absolute paths, `.git/config`, backslash, `::$DATA`, a symlink and a junction to a folder outside | 404, and links are not listed |
| Vision folder, board files, static files | The same kind of tricks | 422 or 404 |
| Library upload | A name with `..\`, an exe, a PDF named txt | Stored under its hash only. The wrong types: 422 |
| Search text | Quotes, search operators, an SQL line | No error, no effect |
| Restore | `..`, backslashes, a drive letter, an absolute path, a planted token, a file stream, a device name | Refused, or kept inside the new folder. Nothing escaped |
| Backup | Search in the whole archive | No access token, no provider key |
| Provider key | Never in an answer, not in the database file, removed when the address changes, hidden when the provider sends it back, not sent on after a redirect | Holds, except SEC-05 and SEC-07 |
| Provider address | `http` to other hosts, metadata address, `file:`, a login in the address | 422. A password without a user name is accepted |
| Lifecycle gate | No evidence, no approval, before the start, again after a pass | Does not pass, on both trees. Only the Inception gate was tried. The new gates of the later stages were only read |
| Two projects | A link from one project to a record of another, in both directions, and evidence that does not exist | 422 |
| Hostile repository settings | Seven Git settings that can start a program or point elsewhere, a borrowed object folder, a junction: `sec_repo.py` | 422 each time, before Git starts |
| Repository place | A network path, a relative path, a folder without Git, Dagsmith's own data and project folders | 422 |
| Names in a change | `..`, drive letter, `.git` in three spellings, a device name, a file stream, a backslash, five hostile base names | 422 |
| Your repository | One change made, approved and applied, with four planted Git hooks | No hook ran. The checked out file stayed as it was. After the proposal, status, branches and index were the same as before |
| Change and release order | Apply before approval, approve another commit, approve untested without a reason, apply twice, release an untested change | 409 each time |
| Key in a change | A made-up key in the text of a file | Hidden in the shown diff. It is still in the Git commit, as you typed it |
| Action pins | `git ls-remote` for the four actions | Each SHA is the tag in its comment: checkout v6, setup-python v6, setup-node v6, upload-artifact v5 |
| npm | `npm audit`, all 174 packages | 0 advisories |
| Python | OSV, the 13 packages of `requirements.txt` | One, see SEC-16 |
| Secrets | 12 patterns over 445 files and all 766 file versions in 7 commits | None. The scan did find two planted test secrets in another repository |

### Dagsmith's own tests, run for this audit

All with `-m "not live"`.

| Files | Result | What they cover |
|---|---|---|
| `test_approvals` | 85 passed | Approvals: bound to the content, used once, taken back |
| `test_hardware` | 68 passed | Upload, port and firmware checks |
| `test_safety` | 176 passed | Program runner, limits, paths, hiding of keys |
| `test_backup`, `test_sdlc` | 48 passed | Restore, lifecycle gate |
| `test_sandbox`, `test_assistant`, `test_camera` | 117 passed | Docker flags with a stand-in, chat, camera request |
| `test_knowledge`, `test_projects`, `test_start` | 77 passed | Library, project files, start |
| `test_providers` | 27 passed, 1 live test left out | Provider addresses and keys |
| `test_core`, only gate and approval tests | 9 passed, 50 not selected | Circuit gate. Run in a copy of 01:03 without the repository part. The first run on the changing tree gave 4 passed and 5 errors, because `main.py` imported a file that did not exist yet |
| `test_repositories` | NOT A PASS. Full run while the file changed: 19 passed, 5 failed. The 5 again at 01:19 on the version of 01:17: 4 passed, 1 failed. `test_a_release_that_cannot_be_kept_leaves_nothing` still fails: its stand-in replaces the whole `Release` class, so `Release.id` in `repositories.py:949` breaks before the full-disk case is reached. This looks like a fault of the test, not of the product | Repositories, changes, releases |

Except for the last two rows, these ran on the first tree. Run the whole suite again on the finished tree.

## Controls that were only read

- **Programs.** `run_tool` in `safety.py` is the one way to start a program: arguments as a list, no shell, a short list of environment names, limits on time, output, memory and processes. The only other `Popen` is in `microfactory_twin_run.py:36`, which itself runs inside `run_tool`. All `ctx.tool` calls have fixed programs and options. No model text was found in a command.
- **No way for a model to approve.** Outside `hardware.py`, only `assistant.py` uses the approval functions, and only `void_all`, which takes approvals back. The model picks from a closed list of intents. A spoken request to create or plan waits for a click.
- **Documents.** Library text goes to a model as JSON data with a warning, answers must fit a schema, and quotes are compared with the text. A document can still mislead a model's wording (L7, L51). It has no path to a tool, an approval or a deletion.
- **SQL.** Queries use SQLAlchemy or bound values. The raw lines in the migrations and in `knowledge.py` are fixed text.
- **CI.** It uses `pull_request`, not `pull_request_target`. The rights are `contents: read`, and no secret is used.
- **Camera.** The device name comes from Windows' own list, the request needs an exact confirmation, and no picture is kept.
- **Private projects.** Any program under your Windows account can read `data/api_token` and then act as you, also for approvals. Other accounts may read it too, see L6 and L50.

## Not checked

- NOT RUN: the sandbox attacks against real Docker (`live` tests). The flags were tested with a stand-in only.
- NOT RUN: a real board, a real camera, real provider keys, the real keychain.
- NOT RUN: framing or script attacks in a real browser, and what the browser history keeps.
- NOT CHECKED: advisories for Python packages that are not in `requirements.txt`, such as Starlette 1.11.2, and for `requirements-tools.txt`. Only the first list was allowed to leave the computer.
- NOT RUN: tests of a change in the real sandbox (`sandbox.run_tree`), pull request and release checks from start to end, revert, and two repository requests at the same moment.
- NOT CHECKED: two lifecycle requests at the same moment, crafted PDF files, and the contents of the real `data`, `projects` and `backups` folders.

## Scripts

In `%TEMP%\dagsmith-swarm\findings\`: `sec_api.py`, `sec_more.py`, `sec_sdlc.py`, `sec_repo.py`, `sec_key_db.py` (argument: the `backend` folder), `sec_secrets.py` (argument: the repository) and `sec_osv.py` (argument: `requirements.txt`).
