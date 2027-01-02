# Phase 16I — Security and Approval Audit

**Review date:** 2027-01-02  
**Scope:** Static source review of local API security, file and path handling, subprocess/code execution, provider credentials/network calls, database mutation boundaries, and hardware approval routes. This is not a penetration test. No source, database, user project, external provider, or hardware was modified or exercised.

## Summary

The inspected application is designed as a single-operator local service. The server binds to loopback, applies bearer-token checks to API routes, restricts host headers, disables unauthenticated API documentation, limits request bodies, and applies browser security headers. Code execution is routed through an isolated Docker sandbox; ordinary subprocess commands use argument arrays and a constrained runner rather than a shell. Hardware execution is gated by a short-lived, single-use approval tied to a board and firmware evidence.

This pass found no source-level evidence of an unauthenticated remote API or a direct shell-injection path in the reviewed execution paths. Two residual risks need workstation-level confirmation: the local API token is stored as plaintext and relies on Windows directory/file permissions, and configured external AI providers receive prompts sent to them without a separate per-prompt approval step. These are not classified as confirmed exploitable defects by this static review.

## Verified controls

| Area | Evidence and observed behavior |
| --- | --- |
| Local service boundary | `backend/dagsmith/__main__.py:12,37,50` binds the server to `127.0.0.1` and defaults to port `8765`. `backend/dagsmith/main.py:93-96` disables OpenAPI/docs routes and allows only `127.0.0.1` and `localhost` host headers. No CORS middleware or `allow_origins` configuration was found in `backend/dagsmith`. |
| API authentication | `backend/dagsmith/main.py:31-43,92-96` applies `require_token` to the `/api` router; `/api/health` is intentionally outside that router. Token comparison uses `secrets.compare_digest` (`main.py:39-43`). The request guard authenticates before buffering request bodies and enforces a 1,000,000-byte general API limit (`main.py:32,67-80`); upload endpoints have separate limits. |
| Browser security | `backend/dagsmith/main.py:45-50` sets a restrictive CSP, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and related headers. The startup token is supplied in a URL fragment, validated against `/api/overview`, stored in localStorage only on success, then removed from the address bar (`frontend/src/api.ts:47-65`). API calls use the Authorization header (`api.ts:68-75`), and protected downloads also avoid putting tokens in URLs (`api.ts:86-90`). |
| File access and uploads | `backend/dagsmith/projects.py:35-48` lists only known project folders and filters hidden/symlink files; `projects.py:99-111` rejects symlink components before writing. `backend/dagsmith/knowledge.py:382-400` caps streamed uploads at 30 MB and accepts one file per form field. Voice and camera upload routes also apply byte limits (`voice.py:23`; `camera.py:151-158`). |
| Repository paths and Git | `backend/dagsmith/repositories.py:123-145,184-200` requires a local absolute directory, rejects UNC/network paths and symlinks/junctions, and rejects traversal segments, control characters, `.git`, and Windows device paths. Export logic rejects symlinks/submodules, duplicate case-folded names, excessive file counts, and excessive total bytes (`repositories.py:210-234`). Git operations are passed through the safe tool runner; review found no default push/merge/deploy action. Removing a repository link does not remove the user folder (`repositories.py:533-539`). |
| Process execution | `backend/dagsmith/safety.py:25-70,104-111,128-191` classifies actions, requires approval for high-risk actions, blocks hardware class execution through the generic tool runner, uses argv lists, a restricted environment, timeout/output limits, process-tree containment, and output redaction. No `shell=True`, `os.system`, or direct `eval`/`exec` was found in the reviewed backend search. |
| Generated code sandbox | `backend/dagsmith/sandbox.py:1-4,26,120-143,190+` documents Docker-only execution and refuses an unsafe fallback when Docker is unavailable. The container is configured with no network, read-only root, dropped capabilities, no-new-privileges, an unprivileged user, resource limits, and a read-only project-code mount. `backend/dagsmith/code_lab.py:165+` uses the sandbox for project runs. |
| Provider credentials and network | `backend/dagsmith/providers.py:74-82` validates provider URLs and disallows URL credentials, query, and fragment; plain HTTP to non-loopback destinations is rejected. `providers.py:94-123` stores provider keys in the OS credential vault/keyring and does not return the keys to the UI. Environment keys are limited to the official host for the matching provider kind. Local-provider proxy use is disabled (`providers.py:156-160`). |
| Database and destructive routes | API mutation routes inherit the authenticated `/api` router dependency (`main.py:96`). Delete endpoints were found for provider/model records, knowledge documents, academic records, and repository links; they are API operations and were not invoked. No database deletion or migration was run as part of this audit. |
| Backup restore | `backend/dagsmith/backup.py:115-145` requires a new/empty target directory, accepts only expected `data/` or `projects/` archive roots, rejects traversal and link entries, and checks archive size/type before extraction. Restore was not executed. |
| Hardware approval | `backend/dagsmith/approvals.py:13+` defines a ten-minute approval lifetime and a specific board family; approval is issued by the explicit decision path (`approvals.py:208+`) after evidence checks (`approvals.py:120-153`). `backend/dagsmith/hardware.py:140-180,269-304` ties execution to approved device/port and firmware image evidence and consumes a one-use permit. The route's result text does not claim that the board itself was tested. No approval or hardware route was exercised. |

## Residual risks and limits

### RSK-SEC-01 — Plaintext local API token depends on workstation ACLs

- **Severity:** P2 risk; exploitability and ACL state unverified.
- **Evidence:** `backend/dagsmith/config.py:14-23` reads `DAGSMITH_API_TOKEN` or creates/reads `data/api_token` as ordinary text. The source does not explicitly set or verify Windows ACLs for the token file or parent directory.
- **Expected:** The token should be readable only by the Windows user running Dagsmith.
- **Observed:** Application-level token authentication is present, but this source review cannot establish the effective filesystem ACL or whether local backup/sync software exposes the file.
- **Reproduction/evidence:** Static inspection only; no token contents were read or reported, and no ACL query was performed.
- **Affected module:** `backend/dagsmith/config.py`; default data directory also depends on `DAGSMITH_HOME` (`config.py:6-11`).
- **Acceptance impact:** Does not independently block personal local testing; confirm ACLs on the actual workstation before treating the token as private to the operator.
- **Recommended action:** Inspect effective ACLs for the data directory and token file on the target Windows account. If the permissions are broader than intended, propose a narrowly scoped permission fix separately.

### RSK-SEC-02 — External AI prompt disclosure follows configured provider selection

- **Severity:** P2 privacy/configuration risk; behavior is intentional but requires operator awareness.
- **Evidence:** `backend/dagsmith/providers.py:74-123,156-160` supports configured provider URLs and sends provider requests using the configured endpoint. Credential handling is protected by the OS keyring, but the provider request itself necessarily transmits prompt content to that provider.
- **Expected:** The operator understands that selecting an external provider sends the submitted prompt/context to that service.
- **Observed:** No per-prompt consent gate was identified in the inspected provider path; choosing/configuring a provider is the operative control. This review did not send any prompt externally.
- **Reproduction/evidence:** Static inspection only; no provider was called and no project data was transmitted.
- **Affected module:** `backend/dagsmith/providers.py` and provider selection/UI paths (not exhaustively exercised).
- **Acceptance impact:** No blocker for local Ollama use. External-provider privacy behavior should be communicated clearly and verified in UI review.
- **Recommended action:** Verify that provider configuration and AI UI clearly identify local versus external execution and explain prompt transmission before use.

## Not tested / requires separate verification

- No dynamic security scan, fuzzing, dependency vulnerability scan, or adversarial path/payload testing was run.
- Windows effective ACLs, antivirus exclusions, process access, and local backup/sync behavior were not inspected.
- No browser session or cross-site request test was run. Source review found no CORS middleware; the token remains in localStorage after successful startup-link validation, so same-origin script compromise remains relevant.
- External provider requests, proxy behavior, provider URL DNS/rebinding behavior, and timeout behavior were not exercised.
- No delete, restore, project write, repository write, or database mutation route was invoked.
- No code was run in Docker and no hardware, firmware flashing, serial port, or physical device action was performed.
- The full UI and all routes were not exhaustively mapped; findings above are limited to inspected modules and targeted searches.

## Audit conclusion

Static source review supports the presence of meaningful local authentication, path/file guards, constrained execution, and explicit hardware approval controls. The review did not establish the actual Windows ACL state or verify runtime enforcement. There are no confirmed P0 or P1 security defects from this pass; the two P2 residual risks above remain for workstation and UI verification. This conclusion is not a security certification and does not establish safety of generated engineering artifacts or physical hardware actions.
