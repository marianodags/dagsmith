# Defect register

State on 2026-12-31, after the review of the repository part; item-level statuses reconciled with PR #3 and later fixes. See [13_FINAL_READINESS_REPORT.md](13_FINAL_READINESS_REPORT.md) for the current personal-use status. One line per finding. The full story of each is in the audit that found it. How each fix was checked is in [10_REMEDIATION_RESULTS.md](10_REMEDIATION_RESULTS.md).

`DR` numbers come from a second audit by another tool and are kept in [docs/audits/DEFECT_REGISTER.md](../audits/DEFECT_REGISTER.md). They are not repeated in full here.

P0: security breach, lost data or a way around an approval. P1: a main workflow fails. P2: medium. P3: small. P4: could be better.

## Count

The original aggregate table is kept for history only; it was never recalculated after PR #3 and the later fixes. Use the item-level states below.

| Level | Found | Historical fixed | Historical open | Historical accepted | Historical not a defect |
|---|---|---|---|---|---|
| P0 | 0 | 0 | 0 | 0 | |
| P1 | 4 | 3 | 0 | 0 | 1 |
| P2 | 13 | 13 | 0 | 0 | |
| P3 | 29 | 22 | 6 | 1 | |
| P4 | 12 | 7 | 5 | 0 | |
| Info | 5 | 1 | 4 | 0 | |
| **All** | **63** | **46** | **15** | **1** | **1** |

Current open item groups: SEC-12, SEC-16, DR-02, DR-03, RR-06b, SEC-20, PERF-01 to PERF-03 and DR-04. SEC-11 is accepted. The rest of the listed findings are fixed. A finding fixed only in part counts as open. SEC-04 and DR-09 are the same fault, found by two audits.

## Open

| ID | Level | Part | Finding | What it means for you |
|---|---|---|---|---|
| SEC-12 | P3 | CI | Python packages are installed without hashes, and what they bring along has no fixed version | Low risk for a single-operator local install; pin and hash before publishing or shared release |
| SEC-16 | Info | Packages | Pillow 13.0.0 (latest release) is affected by GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940 (`ImageMath` integer division/modulo), with no patched release as of 2027-01-02 | Accepted for single-operator local personal use: Dagsmith does not call `PIL.ImageMath`. Recheck advisory status before any wider release |
| DR-02 | P3 | Tests | A test that restores Git history fails when the temporary folder has a very long path. Seen once, passes with a short one | Use a short folder for tests until reproduced and resolved |
| DR-03 | P3 | Tests | Two packages warn that a way of use is old | Tests still count. A later version may break them; owner approval is still required |
| RR-06b | P3 | Backup restore | Untrusted Git configuration in restored repository copies | Restore does not import Git configuration; retain this safety finding as open |
| SEC-20 | Info | Boards, providers | A board layout can be made from a circuit you have not approved, and a provider address may be inside your network | Both are written down where they happen. A layout is only a file, and you type the address yourself |
| PERF-01 to 03 | P4 | Speed | Slow tool page, long results list, start in 8 s | Left on purpose, see [06](06_PERFORMANCE_AUDIT.md) |
| DR-04 | P3 | Build | One script file is large | It comes from your own computer |

## Accepted risks

| ID | Level | Part | Finding | Reason for acceptance |
|---|---|---|---|---|
| SEC-11 | P3 | Start | The start link token may remain in browser history | Accepted for this single-user localhost installation. The token is restricted to this PC, and anyone with the same Windows account can already read `data/api_token`. A one-time exchange would require an unauthenticated endpoint and additional protocol changes for little practical security gain. |

The documentation has its own list: [07_DOCUMENTATION_AUDIT.md](07_DOCUMENTATION_AUDIT.md). PR #3 has corrected some README and CI references and added user-facing installation and troubleshooting guides. The wider architecture, database, frontend, roadmap, limitations, test-strategy and tool-integration audit remains incomplete.

## All findings

"Where" says which document holds the description, the way to repeat it, the cause and the proof.

| ID | Level | Finding | State | Where |
|---|---|---|---|---|
| REL-F1 | **P1** | Update 0011 stopped every start on a database with work in it | Fixed | [05](05_RELIABILITY_AUDIT.md) |
| DR-06 | **P1** | The screen could not approve a gate | Fixed | [DR](../audits/DEFECT_REGISTER.md) |
| RR-01 | **P1** | A failing test file could hide behind a pass | Fixed | Below |
| DR-00 | P1 | Repository tests failed in a restricted environment | No defect of Dagsmith | DR |
| SEC-01 | P2 | A lifecycle stage could start although no gate was passed | Fixed | [04](04_SECURITY_AND_SAFETY_AUDIT.md) |
| SEC-02 | P2 | A stale or incomplete approval still opened the way | Fixed | 04 |
| REL-02 | P2 | A left over Git lock turned off the history, and own edits were lost | Fixed | 05 |
| REL-03 | P2 | "Nothing was changed" was not true for a failed update | Fixed | 05 |
| REL-04 | P2 | A project that could not be made left its folder | Fixed | 05 |
| REL-08 | P2 | Migration 0012 and the model did not agree | Fixed | 05 |
| ARCH-1 to 4 | P2 | Four ways around the order of the lifecycle gates | Fixed | [01](01_ARCHITECTURE_AUDIT.md) |
| ARCH-5 | P2 | Plan on a software project started the engineering agents | Fixed | 01 |
| DR-01 | P2 | Tests did not prove that they stay away from real data | Fixed | DR |
| DR-07 | P2 | The screen could not close or accept a high risk | Fixed | DR |
| SEC-03 | P3 | No protective headers, and the token lies in browser storage | Headers fixed. The storage is accepted: only this computer can open the page | 04 |
| SEC-04, DR-09 | P3 | A key typed into a text was kept | Fixed | 04, DR |
| SEC-05, 06 | P3 | An odd key was printed in an error, or gave a bare error 500 | Fixed | 04 |
| SEC-07 | P3 | A key went along when a provider's address changed | Fixed | 04 |
| SEC-08 | P3 | A high risk could be closed without a reason | Fixed | 04 |
| SEC-09 | P3 | An archived project could still pass a gate | Fixed | 04 |
| SEC-10 | P3 | Research redirect validation | Fixed in PR #3: each redirect destination is revalidated by the public-document fetcher; regression tests cover the redirect behavior | 04 |
| SEC-12 | P3 | Unpinned, unhashed CI dependencies | Open; low risk for local personal use; pin and hash before shared or public release | 04 |
| SEC-11 | P3 | Start-link token may remain in browser history | Accepted for this single-user localhost installation; see Accepted risks | 04 |
| REL-F2 | P3 | Lifecycle writes at the same moment failed or counted twice | Fixed | 05 |
| REL-01 | P3 | A hung Dagsmith looked alive | Fixed | 05 |
| REL-05 | P3 | The file list failed when a folder was gone | Fixed | 05 |
| REL-07 | P3 | A half updated database at 0010 stayed stuck | Fixed | 05 |
| ARCH-6 | P3 | The Agents page understated what exists | Fixed | 01 |
| ARCH-8 | P3 | "Start stage" showed where the server refuses it | Fixed | 01 |
| DR-05, 08 | P3 | Two faults in tests | Fixed | DR |
| DR-02, 03, 04 | P3 | See "Open" | Open | DR |
| RR-02 to 05, 07 | P3 | See below | Fixed | Below |
| RR-06a | P3 | Proposed/approved change commits missing from backup | Fixed in PR #3: backup includes one validated Git bundle per recorded change and restore imports only the expected branch/ref; backup/restore regression test added | Below |
| RR-06b | P3 | Restoring untrusted Git configuration could run programs | Open on purpose: restore does not import Git configuration; keep this distinct from RR-06a, which was a separate backup-completeness finding | Below |
| PERF-04 | P3 | The backend tests are slow | Split in three on CI | [06](06_PERFORMANCE_AUDIT.md) |
| SEC-13 | P4 | The 1 MB limit had holes | Fixed | 04 |
| SEC-14 | P4 | A small backup could fill the disk | Fixed | 04 |
| REL-06 | P4 | A full disk was only "Internal Server Error" | Fixed | 05 |
| REL-10 | P4 | A damaged backup left files behind | Fixed | 05 |
| REL-11 | P4 | Wrong advice when a quota is used up | Fixed | 05 |
| REL-12 | P4 | Several retries at once were all accepted | Fixed | 05 |
| ARCH-7 | P4 | An old hint about OpenCV | Fixed | 01 |
| SEC-15 | P4 | Start-link token replaces the saved token before validation | Fixed in PR #3: candidate token is checked against /api/overview before replacing the saved token; refusal preserves the old token and network failure preserves the retry link | 04 |
| REL-09 | P4 | Settings, lifecycle | Fixed in PR #3: lifecycle initialization and settings/model-role access are serialized with locks; regression coverage added | 05 |
| PERF-01 to 03 | P4 | Speed | Open; intentionally deferred | 06 |
| SEC-18 | Info | A Windows user name in a document | Fixed | 04 |
| SEC-16, SEC-20 | Info | See "Open" | SEC-16 accepted for local personal use (ImageMath not used); SEC-20 documented limit | 04 |
| SEC-17 | Info | Secret redaction misses several provider and token formats | Fixed in PR #3: Slack, npm, GitLab, web-token and PEM private-key patterns added to redaction; tests added | 04 |
| SEC-19 | Info | The host name testserver is accepted outside tests | Fixed in PR #3: allowlist is limited to localhost and 127.0.0.1 | 04 |

ARCH numbers are the numbers of the defect table in 01.

## Found in the review of the repository part

Review of `repositories.py`, migration 0012, `sandbox.run_tree` and the gates for planning, development, QA and release. Its author had not finished a review of it. The reviewer did not write it.

| ID | Level | Finding | Proof | State |
|---|---|---|---|---|
| RR-01 | **P1** | A commit with a failing `b_test.py` got the state "passed, all 1 tests passed". The runner only looks at `test*.py`, and nothing said that a file was left out. The QA gate accepts that state | A probe with a test that must fail | Fixed. Such a file makes the run "blocked" |
| RR-02 | P3 | Two folders with a test file of the same name ended the whole run without a result | Probe in real Docker: `ImportError: module incorrectly imported` | Fixed. The other folders are still run, and the folder is reported as an error |
| RR-03 | P3 | The name of an inspector could hold a key and was kept | Probe: status 201 | Fixed. 422 |
| RR-04 | P3 | The lifecycle page said "test runs are not linked yet" next to a number that comes from linked tests | Read | Fixed |
| RR-05 | P3 | No screen used the repository, change, test, inspection and release routes | Search in `frontend/src` | Fixed. Three tabs |
| RR-06b | P3 | Untrusted Git configuration in restored repository copies | Read in `backup.py` | Open on purpose. Restore does not import Git configuration; retain this distinct safety finding separately from RR-06a backup completeness |

Found by the full test run on the same day:

| ID | Level | Finding | Proof | State |
|---|---|---|---|---|
| RR-07 | P3 | The audit answered NOT TESTED to the short requirement "Water when dry" although the proof was there. The stricter rules of commit `4cf8639` knew only "waters when soil is dry". The test for it had failed since then | [Log](results/backend-failure-specialists.txt), the same three times | Fixed. The error was on the safe side: too strict, never too kind |

Looked at and found sound: the lock before each decision, the exact commit in each decision, hooks and settings of a foreign repository, names of files, links, the order apply, gate and release, a release that cannot be written, a gate that goes stale, and the tables of 0012 against the models.
Known limits, not defects: tested code runs in the same process as the test runner and could forge a pass. Each result says so. Only `unittest` tests can run, because the box holds nothing but Python. Tests in other languages are counted in a note and not run.