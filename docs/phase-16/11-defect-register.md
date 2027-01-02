# Phase 16K — Defect register

## Confirmed defects

| ID | Severity | Description / reproduction | Expected | Actual evidence | Affected file | Recommended fix | Blocks acceptance |
|---|---|---|---|---|---|---|---|
| D16-P2-01 | P2 | Run `check.cmd` when `%TEMP%\dagsmith-migration-check` already contains files. This exact target exists on the workstation; its contents were not inspected. The script's cleanup branch uses recursive quiet deletion. | A test check should only remove a test directory it created and can identify as its own. | `check.cmd` lines 8–10 set the fixed path and execute `rmdir /s /q` when it exists. The script was not run against that existing target. | `check.cmd` | Use a unique per-run directory and only remove it after a successful ownership marker check; otherwise leave it and report the path conflict. | Blocks running the current `check.cmd` safely on this workstation; does not block normal app use. |

## Verification blockers and unconfirmed risks

These observations are not counted as confirmed application defects because the available evidence does not distinguish an application fault from workstation or audit-environment limitations.

| ID | Severity | Observation | Evidence and limit | Affected area | Acceptance impact |
|---|---|---|---|---|---|
| V16-P1-01 | P1 blocker | Configured local AI runtime/model workflow was not verified. | `ollama list` failed with Windows `Access is denied` while starting Ollama and timed out. No model inventory or paid/remote substitute was used. | Windows Ollama installation and AI-provider integration | Blocks acceptance of the configured local AI workflow; not evidence of an application-code defect. |
| V16-P2-02 | P2 blocker | Backend HTTP/API and frontend/backend connectivity could not be verified from the execution environment. | Isolated backend startup logged application startup complete, but requests to `/api/health` and `/` timed out. Root cause is unresolved. | Windows process/network environment and application startup | Prevents a full local integration acceptance decision. |
| V16-P3-03 | P3 | Rendered responsive/browser review is incomplete. | Browser automation timed out connecting to the local Vite preview. Automated tests and source review passed, but no rendered narrow viewport/console sign-off exists. | Frontend responsive and accessibility acceptance | Blocks visual/responsive sign-off only. |
| V16-P3-04 | P3 | Production JavaScript chunks exceed Vite's 500 kB warning threshold. | Production builds pass, with `index` and `stage` chunks above the warning limit. | Frontend build performance | Non-blocking performance follow-up. |
| V16-P1-07 | P1 blocker | The backend non-live pytest suite could not reach final summaries in the three CI partitions. | Core stopped at 39%, REST at 54%, and firmware stalled at the C++ parity test beyond its expected subprocess timeout. The runs were stopped after no further observable progress. | Backend CI matrix / long-running tests | Blocks a complete backend verification decision. This is a verification blocker, not a confirmed application defect; exact failing tests are not established. |
| R16-P2-05 | P2 risk | Effective Windows ACLs for the plaintext local API token were not verified. | Static security review found `data/api_token` storage but no source-level ACL verification. Token contents were not read. | `backend/dagsmith/config.py`, Windows data-directory ACLs | Workstation-specific security check remains; not a confirmed exploit. |
| R16-P2-06 | P2 risk | Provider selection can send prompts and selected project context to a configured external provider. | Static provider-path review found no separate per-prompt confirmation. No prompt or private data was sent during this audit. | `backend/dagsmith/providers.py` and provider UI | Confirm operator-facing disclosure before external-provider use; not a confirmed unauthorized transmission in this audit. |

## Backend suite status

The first combined non-live pytest run was interrupted after stalling near 47%, with three failures observed but no final failure summary. Those observations are provisional. Reruns of the three disjoint groups from `.github/workflows/ci.yml` also failed to complete: core reached 39%, REST 54%, and firmware stalled at the C++ parity test beyond its expected subprocess timeout. No run emitted a final pytest summary. Do not treat these observations as a completed pass or a confirmed failure count.

## Severity totals

Confirmed defects: **P0 0, P1 0, P2 1, P3 0**. P1–P3 items above the confirmed-defect table are blockers/risks and are not included in these counts. Backend tests did not complete, so there is no confirmed backend failure count.
