# What still needs to be fixed

State: 31 December 2026, branch `software-lifecycle-readiness`, commit `40fcae2`. This report comes from reading the code. **None of these fixes is made yet.** No P0, P1 or P2 is open.

Levels: P3 is small, P4 could be better. "New" means it has no number in the [defect register](08_DEFECT_REGISTER.md) yet.

## Phase 1: Security

### SEC-10: a maker's site can send Dagsmith into your network (P3)
- **Problem:** The Research agent downloads datasheets. If the site redirects, Dagsmith follows. It only checks that the last address uses `https`, and only after it was opened.
- **Risk:** A hacked maker's site could point Dagsmith at a device inside your network. No key is sent, and the first addresses are fixed in the code.
- **Fix:** The parts page already checks every step and refuses private addresses. Use that same download for both.
- **Done when:** A test shows that a redirect to an inside address is never opened.

### SEC-11: the start link stays in browser history (P3)
- **Problem:** The start link holds your access token. The page removes it from the address bar, but the browser may keep it in its history.
- **Risk:** Low. The token only works on this PC, and anyone in your Windows account can already read it from `data/api_token`.
- **Fix:** Advice: accept this and write down why. A one-time code would need a new address that works without a token, for little gain.
- **Done when:** The register says "accepted" with this reason.

### SEC-15: a wrong start link replaces the good token (P4)
- **Problem:** The page saves any token from a start link without testing it.
- **Risk:** An old link locks you out until you open the right one.
- **Fix:** Try the new token first. If the server refuses it, put the old one back.
- **Done when:** A test shows that the old token survives a bad link.

### SEC-17: some kinds of keys are not recognised (Info)
- **Problem:** Dagsmith does not know Slack, npm and GitLab keys, web tokens (JWT), private key blocks, Basic logins, or passwords inside an address.
- **Risk:** Such a key could be stored in the database or shown in a log or diff.
- **Fix:** Add these patterns to the shared key check. Keep them narrow, so normal words are not hidden.
- **Done when:** Each kind has a test, and the tests with normal text still pass.

### SEC-19: a test host name is accepted in real use (Info)
- **Problem:** The server accepts the name `testserver`, which only the tests need.
- **Risk:** Very low, because the token is still needed.
- **Fix:** Remove the name. Let the tests use `127.0.0.1`.
- **Done when:** A request with that name is refused.

### Hidden characters in proposed code (New)
- **Problem:** Some invisible characters are refused, but not the zero-width space, the word joiner and the invisible "tag" characters.
- **Risk:** Text can hold something you do not see when you read a diff and approve it.
- **Fix:** Add them to the shared check for proposed files and sandbox code. Keep the joiners that emoji and some languages need.
- **Done when:** A test refuses each one.

## Phase 2: Reliability

### REL-09: two first requests at the same moment (P4)
- **Problem:** The first look at a lifecycle, a new setting and a new model role are written without taking the database lock first.
- **Risk:** One click can be refused. Nothing is lost.
- **Fix:** Take the lock first. For the lifecycle, use the stages that the other request just made.
- **Done when:** A test with two requests at once passes for all three.

### Half-done apply (New)
- **Problem:** Apply first makes the branch in your repository, then saves the record. After a crash between the two, the branch exists but the change still says "approved".
- **Risk:** Apply is refused from then on, because the branch already exists.
- **Fix:** If the branch is there at exactly the approved commit, finish the record. A branch with any other commit is still refused.
- **Done when:** A test finishes such a change and leaves a foreign branch alone.

### Half-done release (New)
- **Problem:** The release folder is moved into place before its record is saved. After a crash, the folder has no record.
- **Risk:** That version number is blocked, and the message wrongly says the version already exists.
- **Fix:** Say that a folder without a record is in the way, and where it is. You move it yourself. Dagsmith deletes nothing.
- **Done when:** A test shows the right message.

### Prerelease in "stable" (New)
- **Problem:** The "stable" channel accepts a version such as `1.0.0-rc.1`.
- **Risk:** A trial version looks finished.
- **Fix:** Refuse such versions in "stable", in the server and on the screen.
- **Done when:** A test refuses it, and normal stable versions still work.

### RR-06: open changes are missing from a backup (P3)
- **Problem:** A change that was proposed or approved, but not applied, is not in the backup. This was on purpose: Dagsmith's own copy holds Git settings, and a stranger's backup could use them to start a program.
- **Risk:** After a restore you must propose the change again.
- **Fix:** Save each change as a Git bundle. A bundle holds commits but no settings. After a restore, the commit must match the record exactly.
- **Done when:** A test restores a backup, then tests and applies the change. Your repository must still have the commit it started from.

## Phase 3: Missing buttons and slow spots

| Item | Today | Fix |
|---|---|---|
| Download test results | The server can make `junit.xml`, but there is no button | Add a button to the test run |
| Take back a test link | The server can retire a link, but there is no button | Add a button that asks for a reason |
| Remove a repository | Not possible at all | Allow it only when it has no changes or test runs. Your folder is never touched |
| Load files for a proposal | You must paste the whole new text | Add a file picker |
| DR-04, large page file | The main script is about 578 kB | Load the lifecycle pages only when opened |
| PERF-01, tools page | About 1 second, because it asks each program for its version every time | Ask them side by side, if a measurement shows it helps |
| PERF-02, results list | 806 kB for a large project, answered in about 61 ms | Leave it until projects are much larger |
| PERF-03, start | About 6 to 8 seconds, mostly loading libraries | Leave it. The change is risky for little gain |

## Phase 4: Documents

The full list is in [07_DOCUMENTATION_AUDIT.md](07_DOCUMENTATION_AUDIT.md). Each line must be checked against today's code first. Some counts in it are old too.

1. **README, install:** Put install before start. Add how to get Git, Node, uv and the project. Use `npm ci`. Add optional programs, first use, update, removal and all settings.
2. **Test strategy:** Correct the old test counts, or remove them.
3. **Tool integrations:** Board layout exists, Docker is in use, OpenCV is not needed, and ffmpeg is missing from the list.
4. **Other documents:** Correct old statements in the workflow, workstation, electronics and Microfactory documents.
5. **Research folder:** Put one line at the top of each: "Design of 2026-12-30", with a link to what really exists. Repair the broken link and the wrong license notes.
6. **New documents:** `SECURITY.md`, a user guide and a troubleshooting page.

## Phase 5: Whole suite and reports

1. Run all backend and frontend tests, the type check and the build.
2. Run the tests with real local programs, and the sandbox tests in Docker.
3. Walk one software project from idea to release again, including backup and restore.
4. Try the new buttons in a browser.
5. Update the test results, defect register, fixes, scorecard and final report. Remove the old words "not committed".

A failing test is never weakened or removed. The cause gets fixed.

## What needs the owner

| Item | Why |
|---|---|
| SEC-12, hashes for Python packages | Needs information from the internet, so it needs a yes |
| DR-03, warnings about old test packages | One needs a new package, so it needs a yes |
| License | Only the owner can choose |
| Backup, then first start on the real data | The real database is still half updated |
| Install on a clean PC | Needs a second or virtual PC |
| CI on GitHub | Needs a push or a login |
| One project with a real AI model | Can cost money |

**No fix needed or possible now:**
- **SEC-16:** Pillow had no fixed release when last checked, and Dagsmith does not use the affected part.
- **SEC-20:** Both points are known and written down where they happen.
- **DR-02:** Seen once, with a very long temporary path. Use a short folder for tests.

## Result

Phases 1 to 5 would clear most of the open list. They would **not** change the verdict from INTERNAL TESTING READY. For LIMITED BETA READY, the owner's items above matter more: real data, clean PC, GitHub, license and one run with a real model.
