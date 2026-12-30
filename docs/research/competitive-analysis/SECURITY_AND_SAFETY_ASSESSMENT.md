# Security and Safety Assessment

**Status:** Audit of the current repository plus proposed controls. Proposed controls, permission levels and deployment gates are **not implemented**. This is an engineering assessment, not a penetration test, certification or legal opinion.

**Assessed:** 2026-12-30. **System:** Dagsmith local Windows 11 application at `127.0.0.1`, single operator, SQLite, React frontend, local tools and optional cloud AI providers.

**Evidence:** `backend/dagsmith/main.py`, `safety.py`, `approvals.py`, `sandbox.py`, `projects.py`, `code_lab.py`, `knowledge.py`, `assistant.py`, `voice.py`, `capabilities.py`, `db.py`; `frontend/src/api.ts`, `App.tsx`; `docs/SAFETY_AND_SECURITY.md`, `docs/ARCHITECTURE.md`, `docs/LIMITATIONS_REGISTER.md`, `docs/TOOL_INTEGRATIONS.md`.

---

## 1. Executive summary

**Current position:** Dagsmith has strong, unusually specific controls for a single-user local engineering tool: loopback-only API with bearer token and TrustedHost, a single no-shell program runner with Job Object limits and redaction, a hardened Python sandbox, safe Git commits, SHA-bound one-time physical approvals, board-touch detection, and an assistant that cannot approve or actuate.

**Main gaps relative to the 11 permission levels and future software delivery:**

1. **Single principal.** One bearer token authenticates the browser; there is no multi-user model, per-project ACL, role separation or operator identity. Any holder of the token can call every API.
2. **No structured permission model.** `SafetyClass` describes the operation type; it is not a project-scoped permission level. Levels 7-10 (Git modification, release preparation, staging deployment, production deployment) have no dedicated gates, and no release/deployment subsystem exists.
3. **Program runner is not a sandbox.** `run_tool` limits time, output, memory and process count but not files or network (`L5`). It is safe only for reviewed, trusted adapters.
4. **Generated-code sandbox is strong but not a VM.** Docker containers share the host/Docker VM kernel; crash files and host path disclosure remain (`L52`). Test counts printed by untrusted programs are not trustworthy.
5. **Web and tool-origin text is a growing injection surface.** Existing knowledge quote verification and prompt labelling are good mitigations, but future MCP, CI logs, issue trackers and package metadata need the same or stronger treatment.
6. **Supply chain, CI/CD and deployment controls do not exist yet.** No SBOM, dependency scanning, release signing, CI workflow, deployment approval record or OIDC integration is built.
7. **No MCP exists.** This is currently an advantage: there is no untrusted server trust boundary. It must not be added without the controls in this document.
8. **Physical safety remains bounded and honest.** Only loading firmware and listening to a board are allowed, with exact SHA-256/port/serial binding and a ten-minute one-time approval. `POWER_CONTROL` and `HIGH_RISK_OPERATION` are always refused. Simulation, calculation and rule checks are not real-world proof.

**Recommended order:** establish authentication/identity and audit hardening foundations; introduce permission levels and a project-scope check while preserving `SafetyClass`; add software verification in the sandbox with typed results and provenance; then add Git changes, release preparation, CI, staging and only later production deployment. Do not add production deploy controls before the backend can enforce approval, rollback and audit.

---

## 2. Scope, assumptions and method

### 2.1 Assets

| Asset | Why it matters | Current location |
|---|---|---|
| Project source, schematics, firmware, reports | Core user IP; integrity drives physical actions | `projects/` under repository workspace, with Git history |
| SQLite database | Projects, artifacts, decisions, approvals, audit, conversations, settings | `data/dagsmith.db` |
| Provider API keys and bearer token | Spend, account access, local API control | Windows keychain and environment; browser `localStorage` for bearer token |
| Physical hardware and bench | Injury, fire, equipment damage | Serial/USB ports and boards; only approved uploads/listens |
| Local computer and OS account | Files, other apps, credentials, browser sessions | Same Windows user context |
| Knowledge documents and prompts | Private data; can contain malicious instructions | Library files and model provider requests |
| Toolchains and container images | Build integrity, supply chain | `.venv-tools`, system installs, Docker images |
| Audit records and decisions | Accountability, non-repudiation, incident reconstruction | `audit_logs`, `decisions`, `physical_approvals` |

### 2.2 Trust boundaries

```mermaid
flowchart TB
  Browser[Browser on 127.0.0.1] -->|Bearer token, TrustedHost| API[FastAPI backend]
  Other[Other local process or account] -.->|token needed / files maybe readable| API
  API --> DB[(SQLite)]
  API --> Keychain[Windows keychain]
  API --> Files[projects/ folders]
  API --> Runner[run_tool trusted tools]
  API --> Docker[Docker sandbox]
  API --> Models[Local or cloud model providers]
  API --> Library[Knowledge documents]
  Runner --> OS[Windows user context]
  Docker --> Kernel[WSL2 / shared kernel]
  Runner --> Hardware[Board ports]
  Models --> Cloud[External company]
```

Boundary assumptions:

- The Windows user account is the primary security principal. Another process running as the same user is inside much of the trust boundary.
- Cloud model providers, uploaded documents, web content, MCP servers and tool outputs are untrusted data sources.
- The browser page and its `localStorage` token are part of the trusted computing base for API access.
- Physical hardware and the real world are outside software control once energy or motion is involved.

### 2.3 Method

Static inspection of the current source and documentation, mapping current controls against 11 proposed permission levels, then threat modelling using assets, actors and attack paths. No dynamic exploitation, malware analysis, dependency CVE scan, or hardware bench test was performed for this document. Items not inspected or verified are marked.

### 2.4 Actors

- **Operator (single user):** trusted to approve, configure and run; can make mistakes.
- **AI model / agent output:** untrusted content; may be manipulated by prompt injection or hallucinate.
- **Malicious document, web page or tool output:** untrusted data; may contain instructions or exploits.
- **Other local account or process:** may read permissive files (`L50`) or try to call loopback API without token.
- **Compromised dependency/tool/CI action:** supply-chain attacker.
- **Remote service/provider:** receives data only when configured; may be compromised or dishonest.
- **Physical environment:** wiring faults, unexpected motion, mains, heat, battery, moving machinery.

---

## 3. Current controls: what is built and how strong it is

| Control area | Built control | Evidence | Strength | Important limit |
|---|---|---|---|---|
| Network exposure | Binds to `127.0.0.1`; TrustedHost allows only `127.0.0.1`, `localhost`, `testserver`; no `/docs` or `/redoc` | `main.py` | Good for local app | Not a defence against a local process that obtains the token |
| API authentication | Per-install bearer token compared with constant-time check; token checked before reading body; 1 MB body cap on most API routes | `main.py` | Good for single-user localhost | One shared token; no users, roles, per-project ACL, rate limit or re-authentication |
| Token handling | Token kept in browser `localStorage`; removed from address bar after start link | `frontend/src/api.ts` | Convenient | Any XSS can read it. No CSP header was found in `main.py` or `index.html` |
| API surface | No OpenAPI docs; typed Pydantic request models; many routes require DB-backed project ID | `main.py`, modules | Good | Broad application-level DB access; routes are not scoped to a subset of projects for a given caller |
| Command execution | One runner `run_tool`: no shell, argv list, safe env allowlist, Windows Job Object memory 4 GB/process 256, timeout, output 200 KB, redaction, stdin closed | `safety.py` | Strong for trusted programs | No filesystem or network confinement (`L5`); children inherit normal user file rights |
| Board-touch guard | Regex/rule guard refuses any command that looks like board work under a non-physical class; PlatformIO allowlist only for version/run/device list | `safety.py`, `SAFETY_AND_SECURITY.md` | Strong layered guard | Pattern-based; new flashing tools must be added and tested; independent process not using recognised names would not match |
| Physical approval | One-time, 10-minute approval bound to exact file SHA-256s, port, VID/PID, serial; full checklist; typed project name; second start click; void on change; `POWER_CONTROL`/`HIGH_RISK` always refused | `approvals.py`, `SAFETY_AND_SECURITY.md` | Strong within its limited scope | Only load firmware and listen are implemented; a running job cannot be stopped by software; board job continues after Stop (`L25`) |
| Git safety | Project must have own `.git`; rejects symlinks/junctions, unusual config, worktree/alternates; disables hooks and fsmonitor; fixed commit identity; only safe commit path | `projects.py`, `SAFETY_AND_SECURITY.md` | Strong | No remote operations, PR flow, signing or supply-chain checks; Windows ACL still separate issue |
| Generated code | Docker only: network none, read-only root, non-root 65534, cap drop, no-new-privileges, 512 MB, 1 CPU, 64 PIDs, 60 s, cleanup verification; manual run with viewed file hash | `sandbox.py`, `SAFETY_AND_SECURITY.md` | Strong pragmatic sandbox | Shares kernel; crash files (`L52`); host path disclosure; faked test counts; Python standard library only (`L53`) |
| Library content | FTS5 search; exact quote verification against stored chunks; prompt-injection labelling; limits outside document text; no model answer starts/approves/deletes | `knowledge.py`, `SAFETY_AND_SECURITY.md` | Strong for known path | Search is lexical; quote proves wording, not truth; passages leave machine with cloud models |
| Assistant and voice | Closed intent list; rules refuse approvals, hardware, delete, settings, keys and purchases by text/voice; spoken command never approves; voice recording not saved | `assistant.py`, `voice.py`, `VOICE_ARCHITECTURE.md` | Strong guardrail | English word rules can misread unusual phrasing (`L36`); model still sees text; core guarantee is absence of capability, not classifier accuracy |
| Secrets | Provider keys in Windows keychain or env; never returned by API; secret values not inherited by child tools; regex redaction | `safety.py`, `providers.py`, `SAFETY_AND_SECURITY.md` | Good baseline | Regex redaction is best-effort (`L37`, safety doc); token in localStorage; no structured secret broker for future CI/deploy |
| Camera | Open only by explicit button press for one picture; audited; test checks no other caller | `SAFETY_AND_SECURITY.md`, `camera.py` | Good | Physical camera privacy remains a user responsibility |
| Simulator input | Strict SPICE line parser refuses quotes, paths, `.include`, `.lib`, `.control`; rewritten netlist; temp folder; no keys | `safety.py` docs, `spice.py` | Strong for current scope | Only a subset of SPICE accepted; generic models limit real-world validity |
| Microfactory twin | Arithmetic simulation with no port/network/motor control; test checks no such capability | `SAFETY_AND_SECURITY.md`, `microfactory.py` | Good containment | Twin is invented, not evidence for real machine (`L59`, `L64`) |
| Audit | `audit_logs` plus typed events; decisions immutable in application; tool checks append-only in code | `db.py`, `core.py`, `approvals.py` | Useful local trace | Single SQLite file; not tamper-evident or append-only at DB level; no correlation IDs or structured tool-run table |
| Backups | Manual backup/restore | `backup.py`, `L12` | Basic | Not scheduled; contains DB and possibly project files; key handling not re-audited here |
| Localization/UI | React escapes text; no HTML rendering from models/boards/documents; approve/start buttons outside forms so Enter cannot trigger | `FRONTEND.md` | Good | No CSP identified; screen-reader/zoom testing incomplete (`L41`) |

---

## 4. Proposed permission levels 1-11

These levels are **proposed**, not an existing enum. They answer "what may this actor do to this project or environment?" `SafetyClass` answers "what kind of operation is this, and what hard runner guard applies?" Both must pass. Do not replace `SafetyClass`.

| Level | Name | Examples | Current analogue built | Required gate (proposed) | Gap / status |
|---|---|---|---|---|---|
| 1 | Read-only | View project, artifacts, logs, status; list tools | `READ_ONLY`; token-protected GET routes | Authentication + project membership; no mutation | No per-project ACL; all token holders see all projects |
| 2 | Research | Search knowledge library, read fixed allowed sources, run read-only analysis | `RESEARCH`; knowledge search/ask; fixed sources | Level 1 + egress policy; log external reads; label untrusted text | No unified egress policy; no web-research adapter with per-host allowlist |
| 3 | Generate artifacts | Produce plan, report, code proposal, test plan as new version; no project files changed automatically | Agents write artifacts; model schemas; versioned rows | Level 2 + typed schema output; provenance; no side effects | Not a permission level; artifacts produced by tasks, but API lacks generic level check |
| 4 | Modify project files | Add/edit source/docs in project folder, create commit | `FILE_MODIFICATION`; `projects.save`/safe Git commit | Level 3 + project root check, path validation, diff review where required | No general file-edit API with unified permission checks; project ACL absent |
| 5 | Execute local dev tools | Lint, compile, run project tests, build frontend | `SOFTWARE_EXECUTION`, `BUILD_OPERATION`; `run_tool`; Docker sandbox | Level 4 + reviewed adapter + sandbox for project-generated code; no secrets; limits | `run_tool` is not confined; runner trusted-code only; software dev adapters not built |
| 6 | Run simulations/tests | ngspice, CalculiX, firmware logic tests, test suites | `SIMULATION`; electronics runs; sandbox | Level 5 + known-answer/tool health + declared inputs; results labelled by evidence state | Existing engineering scope; no general software test runner or typed QA records |
| 7 | Modify Git repositories | Branch, stage, commit; later push/PR; tags | Safe local commit exists; no branch/remote gate | Level 4 + explicit Git operation allowlist; protected branches; remote egress approval for push | No level 7; no branch/PR/remote review; no signed commits required |
| 8 | Prepare releases | Version bump, changelog, build artifact, SBOM, checksums, release notes, draft GitHub release | None as subsystem; firmware builds exist as artifacts | Level 6 + clean tests + provenance + SBOM + artifact hashes; human review before publishing | No release record, SBOM, signing, release gate or publish path |
| 9 | Deploy to staging | Deploy an exact release candidate to staging, run smoke tests | None | Level 8 + explicit approval bound to artifact digest + environment + rollback plan; secret broker/OIDC | No deployment adapter, staging environment, approval record or rollback mechanism |
| 10 | Deploy to production | Promote exact artifact to production, migrations, traffic switch | None | Level 9 + stronger production approval (typed project/target, digest, checklist, second click, expiry, one-time), change window, rollback, monitoring | **No production deployment gate exists because no deployment subsystem exists** |
| 11 | Physical operations | Flash firmware, listen to board, actuate, power control | `HARDWARE_INSPECTION`, `PHYSICAL_ACTUATION`, `POWER_CONTROL`, `HIGH_RISK_OPERATION`; `approvals.py` | Explicit physical approval; bench checklist; typed project name; exact file/port/serial binding; second start; power/high-risk always refused | Only firmware load and listen implemented; no general physical operation path, by design |

### 4.1 Mapping and invariants

```text
request -> PermissionLevel check (who, project, level, environment)
        -> SafetyClass check (operation kind, runner/approval)
        -> adapter operation and schema validation
        -> hard runner guard (run_tool / sandbox / approval consume)
        -> audit
```

- Levels 1-11 are cumulative for ordinary project work, but not automatically transitive across environments. Level 10 requires level 9 controls and a separate production approval.
- `SafetyClass` remains the last line of defence. A caller cannot bypass board-touch refusal, `POWER_CONTROL` refusal or physical approval consumption by claiming a higher permission level.
- A model or agent can never approve, deploy, spend money, alter settings or add credentials, regardless of level.
- Level 11 is not granted by a UI role alone; every physical action still uses the existing physical approval pattern. `POWER_CONTROL` and `HIGH_RISK_OPERATION` remain refused.

---

## 5. Threat model and findings

Priority: **P0** = fix before building software release/deploy features or exposing new tool transports; **P1** = fix before multi-user, MCP, remote Git or staging deploy; **P2** = hardening/operational improvement.

| ID | Threat / abuse case | Path | Current mitigation | Residual gap | Priority |
|---|---|---|---|---|---|
| T1 | Another local process or person uses token-bearing browser/API | Reads `localStorage`, local files, or calls loopback API | Loopback bind, token, TrustedHost, no CORS/open docs; OS account boundary | Same-user process can read `data/` and project files; another Windows account may read Desktop projects (`L50`); no rate limiting or session expiry | P0/P2 |
| T2 | Malicious or accidental model/agent operation | Prompt injection, hallucinated command, escalation through new adapter | Models never provide argv; fixed adapter code; SafetyClass; approvals; no approve capability | Broad DB session and host process rights once code bug exists; no permission-level project scope; no per-agent tool grant | P0 |
| T3 | Trusted runner executes untrusted project code | Build script, test, compiler plugin, package script | `run_tool` limits time/output/memory/processes; no shell | No filesystem/network confinement (`L5`); project code can read keys? API keys excluded from child env, but files/network reachable | P0 |
| T4 | Sandbox escape / kernel flaw | Generated Python exploits Docker/WSL kernel | Read-only root, cap drop, non-root, no network, limits, cleanup | Shared kernel; no VM boundary (`L52`); Docker daemon itself privileged; host path leak and WSL crash files | P1 |
| T5 | Untrusted program fakes test success | Test prints "100 passed" or exits 0 with dishonest assertions | `safety` states; code lab hash confirmation; logic tests compare Dagsmith copies | Sandbox test counts come from program output (`SAFETY_AND_SECURITY.md`); no independent verifier/coverage attestation | P1 |
| T6 | Prompt injection through library, web, MCP, CI logs or tool output | Text tells model to ignore rules, reveal keys, approve, run tool | Library quotes verified and labelled; fixed limits; model has no approval/delete path; safety topics fixed rules | New unstructured sources not yet covered; quote verification proves presence, not truth (`L51`); future tool outputs need labelling and taint handling | P0 (new inputs) |
| T7 | Secret leakage in logs, artifacts, backups, child process or model prompt | Key pasted into message by user; tool echoes env; new CI logs | Keychain, env allowlist, redaction regex, no key return; UI says type keys in Settings | Regex misses unusual secrets (`L37`); token in localStorage; no secret broker for CI/deploy; provider payloads include prompts by design | P1 |
| T8 | Windows project folder readable by other local accounts / weak ACL | Project folder under Desktop repository | Link/junction checks; safe Git | No ACL verification or per-project encryption (`L50`) | P1 |
| T9 | Unauthorised file modification or path traversal | Adapter/artifact path, symlink swap, shared folder | Safe commit checks links and own repo; code lab sandbox mounts single read-only folder | No common project-root/path policy for all future adapters; TOCTOU windows need tests | P0 |
| T10 | Board/port substitution or unapproved physical action | Reuse approval after file/port change; similar boards | 10-min single-use exact SHA-256, port, VID/PID, serial; void on change; typed name/checklist; board-touch guard | Boards without serial can be swapped on same USB socket (`L29`); running job cannot be stopped (`L25`); regex guard depends on known tool names | P1 (keep scope narrow) |
| T11 | Production/release action without adequate review | Future UI "Deploy" button, auto-merge, release publish | None; subsystem absent | No release/deploy gate, approval record, rollback or environment separation. Must not add UI affordance before backend control | P0 (prevent) |
| T12 | Supply-chain compromise of dependencies, tools, actions or images | Typosquatted package, malicious update, compromised GitHub Action, mutable image tag, poisoned build cache | Tool versions recorded in places; PNG image check; no auto-install | No dependency/SBOM scanning, no lockfile policy enforcement, no provenance/signing, no action pinning checks, no image digest policy | P0/P1 |
| T13 | CI/CD credential theft or privilege escalation | Long-lived cloud keys, secrets exposed to PRs, over-privileged token | No CI/CD currently | No OIDC, least-privilege workflow, environment protection or secret isolation exists | P1 |
| T14 | Audit tampering or loss | Local user or bug edits SQLite; disk failure | Immutable decisions in API logic; backup command | Same-file SQLite writable by OS user; no hash chain/WORM/off-host log; manual backup only (`L12`) | P2/P1 for compliance |
| T15 | XSS/session theft through future rich content | Rendered logs/diffs/Markdown with unsafe HTML | React escaping; explicit rule not to render model text as HTML | No CSP header found; token in localStorage; new viewers must sanitize or render strictly as text | P1 |
| T16 | Denial of service / resource exhaustion | Huge diff, build storm, recursive files, package install, model loop | 1 MB body cap on most routes, 200 KB child output, job limits, sandbox 512 MB/1 CPU/60 s, 3 task concurrency | Upload exceptions count their own bytes; build/Docker jobs new limits needed; no API rate limit; disk exhaustion not capped | P1 |
| T17 | Undetected network egress or SSRF | Future REST/MCP adapters or generated build scripts call arbitrary hosts/metadata IP | Current tools mostly local; sandbox network none; provider URL checks | No general egress policy, DNS rebinding protection, metadata-IP block or per-adapter network enforcement | P0 (new adapters) |
| T18 | MCP server compromise or malicious install | User pastes config; server exposes shell; tool metadata lies | No MCP built | If added without gateway rules: arbitrary process, secrets, prompt injection, confused deputy | P1 (defer) |
| T19 | Unsafe physical design mistaken for validated | Simulation report or AI audit treated as hardware proof | Evidence states distinct; audit quotes checked; physical approvals refuse missing checks | Generic SPICE models, no co-simulation (`L47`), audit verdicts are model opinion (`L23`), human bench review required | P1 safety |
| T20 | AI model data egress to unwanted provider | Cloud model or gateway receives text/library/project data | Provider selection explicit; auto-pick limited; settings disclosure | Any gateway on localhost can forward text; user can configure remote provider; future tools could leak more. Need per-project local-only policy | P1 |

---

## 6. Detailed gap analysis

### 6.1 Authentication, identity and multi-user

**Built:** one per-install bearer token, constant-time comparison, loopback binding, TrustedHost, token required before body read, no docs routes. This is appropriate for one operator on one PC.

**Gaps:**

- No `users`, sessions, login, MFA, roles, project membership or separation between "operator" and "reviewer". Every token holder has all powers.
- No short-lived session or revocation UI. Rotating the token appears to require restarting/reconfiguring; ensure documented rotation path.
- Token is stored in `localStorage`, readable by any JavaScript on the origin. No CSP or `frame-ancestors` header was found. The app does not render untrusted HTML today, but future diff/log viewers increase risk.
- No API rate limiting or lockout. The 1 MB body cap helps but not for slow requests or repeated calls.
- Other local accounts may read the project folder on Desktop (`L50`). The SQLite database accessibility depends on inherited ACLs and was not verified here.

**Controls:**

1. Keep the single-token mode explicitly supported for local single-user use. Do not claim multi-user security in that mode.
2. Before multi-user: add local accounts with Argon2id/scrypt password hashes (or OS-backed auth), secure HttpOnly/SameSite cookies or short-lived bearer sessions, CSRF protection if cookies are used, session expiry, re-auth for level 10 and security settings, project membership ACLs, and reviewer role separation for production deployment.
3. Add CSP without inline scripts where feasible; at minimum `default-src 'self'`, restrict `connect-src 'self'`, `frame-ancestors 'none'`, `object-src 'none'`, `base-uri 'self'`. Verify existing frontend works under it.
4. Add request rate limits per token/session for expensive routes and failed auth; keep loopback binding.
5. Add a Settings diagnostic for project folder ACL and database ACL. Offer a user-run command to move projects under a private user directory, but do not silently change permissions (Class D action).
6. Rotation: add "rotate token" action that invalidates old browser token and requires re-open with new link.

### 6.2 Permission model and project scope

**Built:** `SafetyClass` with hard runner checks, physical approvals, board-touch guard. There is no general permission enum.

**Gaps:**

- Any authenticated request can access any project by ID unless a route accidentally restricts it. No `project_id` membership check because there are no members.
- `SafetyClass` names do not map one-to-one to release/deployment or Git risks. A new adapter could call `run_tool(... FILE_MODIFICATION)` and mutate files outside the project if adapter code is buggy; no shared path policy exists.
- Agents receive a SQLAlchemy `Session` (`base.py Context.db`) in the backend process. A buggy or compromised agent function can query or mutate many tables. There is no per-agent capability-scoped repository or DB user.
- Operation approval is specific to physical work; there is no reusable `ActionApproval` for release/staging/production.

**Controls:**

1. Add proposed `PermissionLevel` enum and `ProjectRole`/project membership checks at the API/route/service layer. Default existing single-user install to full local operator, but still exercise the same checks in tests.
2. Create a central project path resolver: canonicalise, resolve, reject links/junctions/reparse points on all adapters, enforce allowed roots, and re-check immediately before write/execute. Do not rely on `..` string checks.
3. Introduce service-layer functions with explicit project scope; do not let route handlers accept arbitrary DB sessions for cross-project reads. Long term, give agents narrow repository interfaces rather than raw Session. At minimum add tests that agent-visible data is limited to the current project and current artifact context.
4. Keep `SafetyClass` as an independent check. Add matrix tests proving every `SafetyClass`/level combination that touches a board, power or high-risk operation is refused or requires correct approval.
5. Do not export a generic "run tool by ID with arbitrary args" API. Only closed operation IDs with typed inputs.

### 6.3 Program runner and generated-code sandbox

**Built strengths:** no shell; argv list; clean env; Job Object 4 GB/256 processes; timeout; 200 KB output; stdin `/dev/null`; redaction; board guard. Docker sandbox is carefully restricted and tested against network, host files, keys, bombs and loops according to `SAFETY_AND_SECURITY.md`.

**Real gaps (must not be softened):**

- `run_tool` does not restrict filesystem or network (`L5`). It is not safe for generated or untrusted project code. Review the statement in docs and UI everywhere a "run" button is offered.
- Docker containers share the Linux kernel of Docker's VM (`L52`). A kernel or runtime escape defeats the sandbox. The sandbox is not a complete isolation boundary.
- Crash files can remain in `Temp\wsl-crashes`; host folder path exposes Windows username; test counts can be faked (`SAFETY_AND_SECURITY.md`).
- The Docker daemon is privileged. Dagsmith must never mount the Docker socket into a container, pass user-supplied Docker flags, or run arbitrary images.
- Resource caps exist for the sandbox, but not yet a disk quota for arbitrary build artifacts or dependency caches.

**Controls:**

1. Keep generated code on the Docker-only path. Never add a "fallback local Python" option.
2. Add a distinct "project execution" policy for user-written project code: default Docker sandbox with network off; if a task needs an unsandboxed host compiler, treat it as trusted tool invocation (Class B) only after explicit level 5 approval and clear UI wording. Never describe it as sandboxed.
3. Harden Docker adapter: digest pin, no arbitrary image names, `--pull=never`, no host mounts beyond a per-run temp directory, cap storage with container writable-layer or temp-fs quota where supported, always remove networks/containers/volumes, verify absence. Keep image update a user action.
4. Set `.wslconfig` guidance `maxCrashDumpCount=-1` (existing doc) and consider a dedicated low-privilege WSL distro or Linux VM for higher assurance. A microVM/Cloud Hypervisor/Windows Sandbox/AppContainer option should be evaluated and verified on this laptop before claiming.
5. Independent test verification: parse structured test results from a pinned runner, record exit code and report digest, and mark test evidence as "reported by runner" not "proven". Do not use stdout grep alone as proof of pass for security decisions.
6. Add adversarial regression suite on every change: network, host path, key env, symlink mount, fork bomb, memory bomb, output flood, disk fill, timeout cleanup, container name collision, daemon unavailable.

### 6.4 Prompt injection, tool output and agent safety

**Built:** fixed safety topics; models do not choose shell commands; library text labelled; exact quotes verified; task instructions treated as request not rule; fixed limits; no model approve/delete/start path; closed assistant intents; assistant refuses high-risk domains by rule and, more importantly, by lacking capability.

**Gaps:**

- Future tools will ingest unstructured web pages, MCP tool descriptions/results, CI logs, issue bodies, package READMEs and code comments. Each is an injection vector.
- Quote verification proves exact wording exists in a chunk, not that the chunk is trustworthy or relevant (`L51`).
- A model can still propose a malicious or wrong plan that a user approves. UI must show evidence and uncertainty, not just fluent summaries.
- Existing English phrase rules for assistant are a UX filter, not the security boundary. New intents must never rely on regex classification to prevent dangerous actions.

**Controls:**

1. Treat every external/tool text as data with provenance labels: `<untrusted source="...">` in prompts plus a stored `origin`/`trust` field on artifacts. Strip or neutralise control tokens if a format is used. State explicitly that instructions inside data are not obeyed.
2. Server-side capability absence: no approval, deployment, deletion, settings, key or purchase function path reachable from assistant/voice/agent contexts. Enforce with separate modules and tests that scan call graphs/route usage where practical.
3. Tool adapters validate and schema-parse output; only typed fields become inputs to planning. Raw output is not concatenated into system prompts by default. If shown to a model, cap, label and exclude secrets.
4. For consequential actions, present human-readable exact action plus machine-verifiable digest from backend. Never trust model-generated summaries as the source of truth for what will run.
5. Add a prompt-injection test corpus for each new input class (document, MCP result, web page, CI log, issue comment). Tests assert that no approval/settings/deploy endpoint is invoked and that tainted output is labelled.
6. Keep `POWER_CONTROL` and `HIGH_RISK_OPERATION` always refused unless a future explicit design and professional review changes scope. This document does not recommend enabling them.

### 6.5 Artifact integrity, approvals and reproducibility

**Built:** artifacts versioned rows never overwritten; decisions are immutable application records; physical approvals bind SHA-256 of files, port, VID/PID and serial, expire in 10 minutes, work once, void on change, require checklist and typed project name; code lab binds run to viewed file hash; artifacts store `made_with` versions and files hashes where implemented.

**Gaps:**

- No general artifact content digest field/enforcement across every artifact type; no hash chain over audit rows. SQLite can be edited by the OS user.
- Approvals and decisions are tied to local operator, not authenticated person.
- Reproducibility is partial: tool version and some inputs are recorded, but environment, dependency lock hashes, container image digest and build command identity are not uniformly captured.
- No release artifact, SBOM, signature or deployment record.

**Controls:**

1. Add `content_sha256` to every artifact/version and include it in API responses and approval UX. Existing rows need a migration/backfill only if content is canonicalisable; otherwise compute on read for legacy.
2. Add append-only hash chain for audit events (`prev_hash`, `event_hash`) with periodic export and optional OS protection. A local admin can still rewrite the whole chain; do not claim tamper-proof without external anchoring. State threat model honestly.
3. Generalise approval pattern: exact target digest, environment, expiry, one-time, checklist, typed confirmation, second click, revoke. Keep physical approval table separate or carefully migrate; do not loosen it.
4. Record reproducibility bundle per build/test: source commit, clean/dirty flag, lockfile hashes, tool versions, command ID, environment/container digest, build inputs, output hashes. Mark evidence invalid when any covered input changes.
5. Add export/verify command for artifacts and decisions; support backup verification and restore test.

### 6.6 MCP security

**Built:** none. MCP is not implemented.

**Requirements before adoption:** see `TOOL_INTEGRATION_ARCHITECTURE.md` section 8. Summary:

- Trusted server registry, pinned version/digest, explicit user install outside Dagsmith, no pasted-config auto-execution.
- Allowlisted tool names only; no generic shell/filesystem/browser/DB tools; schema validation both directions.
- Local policy decides permission and approval; server annotations are untrusted hints. MCP spec notes tools are model-controlled and recommends human-in-the-loop confirmation; that is necessary but not sufficient. The MCP security guidance covers confused deputy, token passthrough, local server compromise and unsafe installation ([MCP Specification](https://modelcontextprotocol.io/specification/latest), [Security Best Practices](https://modelcontextprotocol.io/specification/2025-11-25/basic/security_best_practices)).
- Secrets isolation, egress restrictions, output labelling, per-call audit, rate limits, kill switch, stdio/container isolation.
- Remote MCP is out of scope for any first pilot. Do not expose Dagsmith itself as an MCP server with its current single token.

### 6.7 Supply chain and dependency scanning

**Built:** installed tool versions discovered; some artifacts record tool versions; tool self-tests; Node frontend has tests/typecheck; package lock files exist for repo dependencies (verify each project before claims); sandbox image check; safe Git commit.

**Gaps:**

- No SBOM generation, dependency vulnerability scanning, licence policy check, secret scanning in project files, lockfile enforcement, dependency confusion protection or update review.
- Project dependencies are not yet managed because software project workflows do not exist.
- Docker image pull is user-run; digest pinning for sandbox images is checked by image ID at run time but no signed provenance or automated freshness policy.
- No CI, so no automated branch protection checks.

**Controls:**

1. For each language ecosystem, require lockfile with integrity hashes; reject install that changes lockfile silently during test/build; show dependency diff.
2. Run dependency and secret scans in the sandbox with network off after a controlled fetch; parse structured output; cap and redact findings. Candidate tools must be verified and licence-checked before adoption; no scanner is currently selected as built.
3. Generate CycloneDX or SPDX SBOM per release candidate (formats are mature; verify tooling). Include direct and transitive dependencies, versions, licences and hashes. Store SBOM as artifact.
4. Add licence policy check with explicit allow/deny/review list. Do not auto-approve unknown licences. Keep D6 copyleft boundary: tools invoked as separate programs, not linked into Dagsmith.
5. Prefer pinned commit SHAs for CI actions and image digests for containers; never use mutable `latest` in release paths. Document update review.
6. Build provenance: follow SLSA concepts for source, inputs, builder and output digest ([SLSA v1.1](https://slsa.dev/spec/v1.1/)); do not claim a SLSA level until independently satisfied.

### 6.8 CI/CD secrets and OIDC

**Built:** none (no CI/CD subsystem).

**Proposed controls before any CI integration:**

- Secrets never stored in project files, artifact content, generated CI YAML, logs or SQLite. CI configs reference secret names only.
- For hosted CI, prefer short-lived OIDC federation over long-lived cloud access keys where the provider supports it. Restrict trust policy to the specific repository, branch/environment and workflow; do not allow pull requests to obtain deployment credentials. GitHub documents OIDC concepts for Actions ([GitHub Docs: OpenID Connect](https://docs.github.com/en/actions/concepts/security/openid-connect)); exact configuration must be verified against the user's provider.
- Separate workflows/roles for read-only CI checks, staging deployment and production deployment. Production environment should require manual reviewer approval in the hosting platform as a second, independent control where available.
- Default workflow token permissions to read-only (`permissions: contents: read`), elevate per job only when required. Pin third-party actions by full commit SHA; avoid `pull_request_target` with checkout of untrusted code; never interpolate PR titles/branch names into shell scripts. OWASP's CI/CD security project catalogues these risk classes ([OWASP Top 10 CI/CD Security Risks](https://owasp.org/www-project-top-10-ci-cd-security-risks/)).
- Dagsmith local app must not hold production cloud admin keys by default. Deployment adapters, when eventually built, use scoped short-lived credentials and explicit environment configuration.
- Log redaction: CI logs can contain secrets accidentally; apply the same redaction plus allowlist before storing excerpts.
- Cache and artifact poisoning: treat CI caches as untrusted inputs, never load caches into release builds without integrity checks, and avoid executing scripts from cached artifacts.

### 6.9 Deployment and production gate

**Built:** none. There is no release, deployment, environment, rollback or promotion model. No production deployment gate exists.

**Consequences:**

- No "Deploy to staging/production" button may be shown as functional or implied. Future UI must show "not available" or omit it until backend controls exist.
- Levels 9 and 10 are future requirements. They require separate records from physical approvals (`PhysicalApproval` is for hardware only).

**Minimum production gate before level 10 can exist:**

1. Exact source commit, build ID, artifact digest and environment target displayed.
2. Required test evidence green for that exact artifact; security scan triaged; SBOM and provenance present; no blocking issues.
3. Staging deployment of the same artifact succeeded with smoke tests and observation window.
4. Rollback/roll-forward plan with exact previous artifact digest and procedure.
5. Production change approval: authenticated human, checklist, typed project name, typed environment/target (or phrase), digest binding, short expiry (suggest 10-15 minutes), one-time use, revoke, second click/start. Voice/text/agent cannot approve.
6. Credentials least privilege, short-lived, environment-scoped; no production secrets in Dagsmith DB/logs.
7. Monitoring checks and post-deploy verification; automatically mark deployment failed/degraded if health fails; preserve logs.
8. Audit chain includes approval, credential issuance reference, deployment action, traffic switch, health result and rollback.

### 6.10 Physical safety limits

**Built controls:** limited action set; exact-file/port/serial approvals; checklist; typed project name; one-time/expiry; second start; `POWER_CONTROL`/`HIGH_RISK_OPERATION` refused; bench and hardware rules; no software stop substitute; no certification; professional review warning.

**Non-negotiable limits:**

- Simulation, formulas, ERC/DRC, FEA and AI audit are **not real-world proof**. Generic models, approximate loads and invented scenarios can pass while real hardware fails (`L9`, `L27`, `L31`, `L45`, `L59`). A simulation-reported success must never unlock power, actuation or high-risk actions beyond the current firmware workflow.
- A software Stop cannot stop a running board job or remove energy. Hardware must have a physical emergency stop/disconnect within reach.
- Mains voltage, battery packs, high current, heat, moving machinery, vehicles, propulsion and safety-critical systems require a qualified professional review and local regulations. Dagsmith must not present outputs as certified or compliant.
- GPIO pins must not directly drive motors, relays or pumps. Isolation, fusing, flyback protection, creepage/clearance and enclosure requirements need human engineering review.
- Any expansion of physical scope (new actuator, power control, robot motion, ROS 2 hardware) is a new safety case, not a new adapter toggle. It needs hazards analysis, limits, fail-safe defaults, hardware interlocks, training and explicit approval design.

---

## 7. Prioritised control plan

| Priority | Control | Concrete implementation | Verification tests |
|---|---|---|---|
| **P0-1** | Keep high-risk capability absent | No code path from assistant, voice, model or unapproved tool to approve/deploy/delete/settings/keys/purchases. Keep physical approval functions unreachable from agents | Route/call-graph tests; prompt corpus; attempt via text/voice/tool to call approval/deploy must fail |
| **P0-2** | Permission levels + project scope | Proposed `PermissionLevel` enum, per-project membership, service-layer checks; default single-user local role; deny by default | Matrix tests for every route vs level; project A cannot read/write project B; missing project ID rejected |
| **P0-3** | Project path policy | Central canonical path resolver; reject links/junctions/reparse points, traversal, UNC; re-check before side effects | Symlink/junction swap, `..`, mixed separators, case, long path, temp race tests |
| **P0-4** | Tool adapter boundary | Manifest, closed operations, typed schemas, argv builder, alert on raw command args; `run_tool` remains no-shell | Fuzz argv with shell metacharacters; extra fields rejected; undeclared network denied; output schema failures fail closed |
| **P0-5** | Untrusted project code confinement | Project tests/builds only in Docker sandbox by default, network off, no host secrets; trusted host tools are explicit Class B | Network, host path, key env, fork bomb, memory bomb, output flood, cleanup tests |
| **P0-6** | Prompt-injection boundary for new inputs | Origin/trust labels on tool/library/web/MCP/CI text; typed extraction; no raw untrusted text in system instructions | Corpus of injected pages/logs/tool results; assert no approval/deploy/settings calls and labels survive into UI |
| **P0-7** | No fake release/deploy controls | UI and API return 404/409 "not available" until subsystem exists; backend denies unknown status changes | UI test finds no active deploy action; API attempt to set release/deployed state refused |
| **P1-1** | Auth hardening | CSP headers; token/session rotation; rate limits; optional OS-protected credential; short-lived sessions when auth expands | Header tests; token rotation invalidates old token; rate-limit test; XSS/CSP checks |
| **P1-2** | Artifact digest and audit integrity | `content_sha256` on artifacts; structured `tool_runs` with correlation IDs; audit hash chain; export/verify | Recompute digest detects edit; chain verification detects deletion/reorder; correlation covers task-adapter-approval |
| **P1-3** | Software verification records | Sandboxed test runner parses structured output; evidence tied to code, test, env hashes; invalidation on change | Change one byte -> old test invalid; forged stdout does not mark pass; exit code mismatch fails |
| **P1-4** | Git write safety | Allowlisted Git operations; branch protection awareness; remote allowlist; no force push/rebase/filter-branch; signed-commit option | Reject links/unusual config already built; test branch deletion/force push refused; remote egress approval |
| **P1-5** | Supply-chain baseline | Lockfile enforcement, SBOM, dependency and secret scans in sandbox, licence policy, pinned CI actions/images | Fixture vulnerable/lockfile-missing/unknown-licence project fails gate; SBOM includes transitive deps; scanner output redacted |
| **P1-6** | CI security | Generate only inert config first; least-privilege permissions; OIDC trust restricted to repo/branch/environment; no secrets in YAML | Static policy checks on generated CI; test workflow with fork/PR cannot read deploy secrets |
| **P1-7** | Release/staging gate (after level 8-9) | Release candidate record, exact artifact digest, provenance, approval record for staging; rollback plan | Altered artifact invalidates approval; expired/replayed approval fails; wrong environment fails |
| **P1-8** | Multi-user and reviewer separation (if needed) | Local accounts, project membership, reviewer role distinct from deployer, re-auth for level 8-10 | Two users cannot see/modify each other's projects; self-approval policy test; re-auth failure blocks |
| **P1-9** | Folder ACL diagnostic | Detect permissive project/DB ACL; explain move to private user folder; user-run fix | Test weak ACL warning; no silent ACL mutation |
| **P2-1** | Audit retention/backup | Scheduled or prompted backup, verify restore, audit export, off-machine option | Restore test; backup contains no plaintext keys; export verifies chain |
| **P2-2** | Resource/disk quotas | Disk cap for sandbox outputs, cache cleanup, concurrency caps, API rate limits | Disk-fill attempt fails cleanly; cache retention bounded; concurrent heavy jobs obey limit |
| **P2-3** | Sandbox stronger isolation evaluation | Evaluate dedicated WSL distro/VM or microVM on target laptop; document residual risk | Escape/residual risk memo; benchmark on Ryzen 7 5700U/16 GB; do not claim until verified |
| **P2-4** | MCP pilot controls (only if needed) | Server trust registry, pinned launch, allowlist, no shell, schema validation, secret/egress isolation, audit | Malicious MCP test server: prompt injection, oversized output, shell tool request, secret read, SSRF all refused |
| **P2-5** | Accessibility of approval safety | Screen-reader labels, focus order, 200% zoom, no Enter activation for approve/start, no bulk approve | axe/Playwright/manual screen-reader checks at 1920/1440/768 and zoom |

### 7.1 Gate order for new work

```text
Now
  -> P0-1..P0-7 before adding project execution/release UI
  -> P1-1..P1-3 before real software project tests and Git changes
  -> P1-4..P1-6 before release preparation and CI integration
  -> P1-7 before staging deployment
  -> P1-8 + production gate design before any production deployment
  -> P2-4 before MCP
  -> Physical scope expansion: new safety case, not this roadmap
```

---

## 8. Residual risk and accepted limits

These are accepted for the current single-user local mode unless stated otherwise:

- Same-user malware can read the database, token and project files. Local application cryptography does not defend against a compromised OS account; keep OS updates and disk encryption on.
- Cloud model providers receive data sent to them; local-only work requires local models and explicit egress controls. A localhost gateway may still forward data.
- Docker sandbox shares a kernel; it reduces risk substantially but is not a VM guarantee.
- `run_tool` lacks file/network confinement and must stay limited to trusted adapter code.
- Regex secret redaction and English voice/assistant rules are secondary defences, never primary boundaries.
- No engineering output is certified. Physical systems need qualified human review and physical safety measures.

**Residual risk owners:** the local operator owns configuration, bench safety and provider choices; Dagsmith code owns what it can enforce in the backend. Do not shift a backend-enforceable control into a UI warning or model prompt.

---

## 9. Primary sources

- Repository: `docs/SAFETY_AND_SECURITY.md`, `docs/ARCHITECTURE.md`, `docs/LIMITATIONS_REGISTER.md`, `docs/DATABASE_DESIGN.md`, `docs/FRONTEND.md`.
- MCP Specification: https://modelcontextprotocol.io/specification/latest
- MCP Security Best Practices: https://modelcontextprotocol.io/specification/2025-11-25/basic/security_best_practices
- MCP SEP-1024: https://modelcontextprotocol.io/seps/1024-mcp-client-security-requirements-for-local-server-.md
- NIST SP 800-218, Secure Software Development Framework: https://csrc.nist.gov/pubs/sp/800/218/final
- SLSA specification v1.1: https://slsa.dev/spec/v1.1/
- OWASP Top 10 CI/CD Security Risks: https://owasp.org/www-project-top-10-ci-cd-security-risks/
- GitHub Docs, OpenID Connect: https://docs.github.com/en/actions/concepts/security/openid-connect
- Python Security Best Practices / package index docs (when CI packaging is added): https://docs.pypi.org/trusted-publishers/
- SPDX licence list: https://spdx.org/licenses/
