# Tool Integration Architecture

**Status:** Proposed architecture. Nothing in this document is implemented unless it is listed under "Built today". This document describes an extension of the current adapter code; it does not claim that a unified adapter registry, MCP client, CI/CD subsystem, or software SDLC exists.

**Scope:** Dagsmith's local Windows 11 application, its engineering and software toolchains, and future external integrations.

**Sources:** Repository code and documents consulted on 2026-12-30: `backend/dagsmith/capabilities.py`, `toolcheck.py`, `eda_registry.py`, `safety.py`, `sandbox.py`, `projects.py`, `code_lab.py`, `docs/TOOL_INTEGRATIONS.md`, `docs/electronics/EDA_TOOL_REGISTRY.md`, `docs/SAFETY_AND_SECURITY.md`, and `docs/ARCHITECTURE.md`. External claims link to primary sources or are marked "not verified".

---

## 1. Built today

| Area | What exists | Evidence | Limitation |
|---|---|---|---|
| Tool discovery | `capabilities.py` searches PATH and known install folders for 16 tools; reads versions with `run_tool` | `TOOL_INTEGRATIONS.md` | Metadata is Python objects, not manifests. No uniform schemas or permission objects |
| Tool self-tests | `toolcheck.py` runs fixed jobs and stores rows in `tool_checks`; results also enter the safety log | `TOOL_INTEGRATIONS.md`, `db.py` | Some tools have no self-test; self-test proves the tool starts, not that a design is correct |
| EDA registry | `eda_registry.py` stores researched facts, states, licences and example runs for 18 electronics tools | `docs/electronics/EDA_TOOL_REGISTRY.md` | Research catalogue, not an execution API. Several adapters are untested with real files |
| Program runner | `safety.run_tool` takes argv as a list, no shell, clean environment, Windows Job Object limits, timeout, 200 KB output cap, redaction | `safety.py` | No filesystem or network confinement. Trusted programs only (`L5`) |
| Generated-code sandbox | `sandbox.py` runs Python in Docker with no network, read-only root, 512 MB, 1 CPU, 64 processes, 60 s, non-root user, dropped capabilities | `sandbox.py`, `SAFETY_AND_SECURITY.md` | Container shares the host/Docker VM kernel; only Python standard library; manual run with file-hash confirmation |
| Project Git | `projects.py` commits only inside the project folder, rejects unusual Git settings and links/junctions, disables hooks and fsmonitor | `projects.py`, `SAFETY_AND_SECURITY.md` | No diff review, branch/PR workflow, CI, release, or deployment commands |
| Safety classes | `SafetyClass` covers read, research, execution, modification, build, simulation, hardware inspection, physical actuation, power control, high-risk | `safety.py` | Not a full permission model. No project-scoped or level-based authorization |

The current adapters work because each one is reviewed Python code that constructs its own argument list. The proposal keeps that property and adds metadata, contracts and a registry around it.

---

## 2. Design goals and non-goals

**Goals**

1. One adapter contract for CLI tools, Python packages, REST APIs, local services, containers, MCP servers and, only if unavoidable, desktop applications.
2. Every call is attributable: tool ID, version, input hashes, limits, permission decision, outcome and output hash are recorded.
3. Model output never becomes an argv, URL path, query, shell fragment or MCP tool choice without passing a reviewed adapter and schema.
4. Tools are never installed automatically. Dagsmith may detect, explain and test an installed tool; installation stays a human action.
5. The system stays usable on the target laptop: Ryzen 7 5700U, 16 GB RAM, RTX 3050 Ti Laptop with 4 GB VRAM. Adapters are lazy-loaded; heavyweight services are optional.
6. Existing safety boundaries remain authoritative. A new registry does not weaken `run_tool`, `approvals.py`, `sandbox.py` or the board-touch guard.

**Non-goals for the first release**

- A plugin marketplace or arbitrary third-party adapter loading.
- General desktop GUI automation.
- Automatic tool installation or package-manager execution on behalf of a model.
- Remote MCP servers or hosted tool execution.
- Full CI/CD deployment. CI comes first; production deployment is a later, approval-gated phase.

---

## 3. Capability taxonomy

Every integration declares one primary category. Categories describe the job, not the process type.

| Category | Job | Typical tools | Default risk | Default decision |
|---|---|---|---|---|
| Research | Read sources, search local knowledge, verify quotes | Knowledge base, fixed-allowlist HTTP fetchers, package registry metadata | Medium (untrusted text, egress) | Integrate only with fixed hosts and prompt-injection labelling |
| Development | Edit and inspect source, manage repositories | Git, Python, Node/npm, formatters, linters, code search | Medium to High | Integrate with project-scoped paths and reviewed argv |
| Simulation | Execute models or test doubles | ngspice, CalculiX, Gazebo, Wokwi CLI | Medium | Integrate with isolated inputs, time and resource caps |
| CAD/EDA | Produce and check engineering design files | KiCad, FreeCAD, Blender (visual/asset use) | Medium | Integrate file-in/file-out modes; no GUI scripting by default |
| Testing | Run unit, integration, property, hardware-in-the-loop, bench checks | pytest, Vitest, test runners, sandbox, board test fixtures | Medium to High | Integrate; generated tests run only in sandbox or reviewed runner |
| Build | Compile, link, package, generate artifacts | PlatformIO, Zig, Arduino CLI, ESP-IDF, Node build tools, Docker build | High | Integrate with pinned toolchains, no network or explicit allowlist, provenance |
| Deployment | Publish releases and operate environments | Release/manifest adapters, deployment providers, OIDC-based CI | Very High | Defer until permission levels 8-10 and approval model exist |
| Monitoring | Observe health, metrics, logs and drift | Local process health, HTTP health checks, log readers, remote observability APIs | High (data egress, credentials) | Defer external write control; read-only health first |
| Documentation | Generate and verify docs, diagrams, reports | Markdown/HTML generators, Mermaid rendering, doc builders | Low to Medium | Reuse existing artifact/document pipeline |

A capability can have secondary tags, for example `testing` and `build`. Classification controls defaults; the adapter manifest still declares exact permissions.

---

## 4. Decision vocabulary: BUILD / INTEGRATE / REUSE / REFERENCE / DEFER

| Decision | Meaning | Rule |
|---|---|---|
| **BUILD** | Dagsmith writes and maintains the component | Only for Dagsmith-specific orchestration, policy, registries, traceability or UX that no mature tool supplies |
| **INTEGRATE** | Wrap an existing installed tool or service through an adapter | Use when the tool solves a real project need and can run with fixed argv, schemas and limits |
| **REUSE** | Use an existing library, format or standard directly | Prefer over building a custom equivalent; check licence and supply-chain risk |
| **REFERENCE** | Keep as a benchmark, comparison or research entry; do not execute | Used for products that are commercial, unverifiable, cloud-only, GUI-heavy or low value now |
| **DEFER** | Intentionally postpone | State the trigger that reopens the decision |

No decision is permanent. `REFERENCE` and `DEFER` entries stay in the registry so users see why a capability is absent.

---

## 5. Proposed architecture

```mermaid
flowchart LR
  UI[React pages] --> API[FastAPI routes]
  Core[Dagsmith Core orchestrator] --> Registry[Tool Registry]
  Agents[Agents] --> Registry
  API --> Registry
  Registry --> Policy[Permission and policy check]
  Policy --> Adapters[Reviewed adapter code]
  Adapters --> A1[CLI adapter]
  Adapters --> A2[Python package adapter]
  Adapters --> A3[REST client adapter]
  Adapters --> A4[Local service adapter]
  Adapters --> A5[Docker adapter]
  Adapters --> A6[MCP client adapter - deferred]
  Adapters --> A7[Desktop automation - deferred]
  A1 --> Runner[safety.run_tool]
  A2 --> Runner
  A3 --> Runner
  A4 --> Runner
  A5 --> Sandbox[Docker limits and sandbox policy]
  A6 --> MCPGW[MCP trust gateway - deferred]
  A7 --> GUARD[Separate desktop automation guard - deferred]
  Runner --> Audit[(audit_logs + tool_runs proposed)]
  A5 --> Audit
  Registry --> Checks[tool_checks]
  Registry --> Catalog[Adapter metadata and health]
```

### 5.1 Layers

1. **Manifest and registry.** Declarative metadata, version pins, schemas and policies.
2. **Policy layer.** Maps required `PermissionLevel` and `SafetyClass` to allow/deny and decides whether explicit approval is required.
3. **Adapter layer.** Reviewed Python classes/functions for each transport. Models choose an operation ID and typed inputs, never executable paths or raw arguments.
4. **Execution layer.** Existing `run_tool`, Docker sandbox, or a reviewed transport-specific runner. All calls still produce audit rows.
5. **Observation layer.** Health checks, self-tests, logs and dashboard read models.

### 5.2 Proposed `ToolAdapter` interface

Illustrative Python interface, not current code:

```python
class ToolAdapter(Protocol):
    manifest: ToolManifest

    def health_check(self, ctx: AdapterContext) -> HealthResult: ...
    def validate(self, operation: str, payload: BaseModel) -> BaseModel: ...
    def plan(self, operation: str, payload: BaseModel, ctx: AdapterContext) -> ExecutionPlan: ...
    def execute(self, plan: ExecutionPlan, ctx: AdapterContext) -> ToolOutcome: ...
    def parse_result(self, raw: RawResult) -> BaseModel: ...
```

Rules:

- `plan()` constructs argv, files, URL, container arguments or MCP arguments from a closed operation table. It must never accept raw argv, raw shell, arbitrary URL paths, raw SQL or arbitrary Docker flags from a model.
- `execute()` calls only the reviewed runner selected by the manifest. It cannot spawn subprocesses directly.
- `parse_result()` treats output as untrusted data. Schema validation failure is an error, not a warning.
- `ToolOutcome` is typed: `status` (`ok`, `failed`, `timed_out`, `refused`, `unhealthy`, `unsupported`), typed `output`, `log_excerpt`, `artifacts`, `metrics`, `warnings`, `retryable`.
- Adapters are idempotent where the operation allows it, or declare `side_effect: true`. Side-effecting operations cannot be auto-retried.
- Adapter code is shipped with Dagsmith and reviewed. Third-party adapter loading is out of scope.

### 5.3 Manifest schema

Proposed fields. Stored as reviewed code or signed/checked JSON under version control, not as a user-editable database row (consistent with `DATABASE_DESIGN.md` on permissions living in code).

| Field | Required | Meaning |
|---|---|---|
| `id`, `display_name`, `description` | yes | Stable identifier and UI text |
| `category` | yes | One of the taxonomy categories |
| `transport` | yes | `cli`, `python_package`, `rest`, `local_service`, `docker`, `mcp`, `desktop` |
| `version_pin` / `version_range` | yes | Exact tested version preferred; range only with compatibility tests |
| `license` | yes | SPDX expression or `unknown`; `license_url`; distribution notes |
| `source_url` | yes | Primary project or vendor page |
| `operations` | yes | Closed list of operation IDs |
| `input_schema`, `output_schema` | yes | JSON Schema or Pydantic model reference per operation |
| `permissions` | yes | Minimum proposed permission level, `SafetyClass`, project scope, approval requirement |
| `filesystem` | yes | Read/write roots; default no access beyond temp input/output folder |
| `network` | yes | `none`, `localhost:<port>`, or explicit allowlisted hosts; reason required for non-none |
| `secrets` | yes | Named secret references only, never values; injection method; never inherited by children |
| `limits` | yes | Timeout, output cap, memory, process count, concurrency, optional disk cap |
| `health_check` | yes | Fixed version/readiness probe or `unsupported` with reason |
| `self_test` | yes | Fixed known-answer test or explicit `none` |
| `install_hint` | no | Human instruction only; never executed by Dagsmith |
| `data_classification` | yes | Whether data may leave the machine; egress destinations |
| `audit` | yes | Events recorded and whether inputs/outputs are hashed, truncated or redacted |
| `enabled_by_default` | yes | High-risk and unknown-licence tools default false |
| `maturity` | yes | `built`, `tested`, `adapter_untested`, `research`, `deferred` |

Example skeleton:

```yaml
id: ngspice
category: simulation
transport: cli
version_pin: "47"
license: "BSD-3-Clause"
source_url: "https://ngspice.sourceforge.io/"
operations: [operating_point, transient, ac, dc]
permissions:
  min_level: 6          # proposed permission level 6: simulations and tests
  safety_class: SIMULATION
  scope: project
  approval: none
filesystem:
  read: [temp_input]
  write: [temp_output]
network: none
secrets: none
limits:
  timeout_s: 120
  output_bytes: 200000
  memory_mb: 1024
  processes: 64
  concurrency: 1
health_check: version_probe
self_test: rc_charge_known_answer
data_classification: local_only
audit: [request, input_digest, tool_version, outcome, output_digest]
enabled_by_default: true
maturity: tested
```

The version, licence and limits above are examples to be confirmed in the manifest review; the local registry records ngspice as bundled with KiCad and tested for simple circuits. Do not copy values without checking the installed build and licence.

### 5.4 Transport rules

| Transport | Appropriate use | Required controls | Avoid when |
|---|---|---|---|
| **CLI** | Compilers, linters, formatters, Git, KiCad CLI, ngspice | Fixed argv builder, `run_tool`, clean env, timeout, cwd confinement, output cap, no shell | A stable API exists and CLI output is brittle |
| **Python package** | Pure parsing, validation, calculations | Pin version, import in-process only if trusted; prefer a subprocess for unsafe parsers. Never `eval`/`pickle` untrusted data | Package is not maintained, native code unconstrained, or licence conflicts |
| **REST API** | Optional external services, model providers, issue trackers | HTTPS, host allowlist, timeout, response schema, size cap, credential isolation, rate limits, retries with jitter, audit | Service needs broad account privileges or sends source code to unknown hosts |
| **Local service** | Ollama, KokoroTTS, future simulators with daemon APIs | Bind loopback only, token or local auth, health check, version check, no unauthenticated proxy, explicit port allowlist | Port is shared with unrelated apps or service can execute arbitrary jobs |
| **Docker** | Generated code, untrusted tests, reproducible builds | Image digest pin, `--pull=never` by default, no network unless declared, non-root, read-only root, capability drop, resource limits, output capture, cleanup verification | Docker Desktop is absent, image provenance is unknown, or a full VM is required |
| **MCP server** | Deferred. Optional standardized access to external tool servers | See section 8; trust registry, pinned server, tool allowlist, schema validation, no raw shell, per-call confirmation for writes, sandbox/egress control | First release; any untrusted or remote server; any server that exposes a generic shell |
| **Desktop automation** | Last resort for tools with no CLI/API | See section 9; dedicated non-interactive desktop session or VM, fixed window/control allowlist, no global keyboard macro, human-visible mode | Any CLI/API exists; unattended operation; access to user's main desktop |

---

## 6. Execution contract

### 6.1 Request lifecycle

```text
request (actor, project_id, tool_id, operation, typed input)
  -> schema validate request
  -> authorize PermissionLevel + project scope
  -> adapter validates domain input and builds ExecutionPlan
  -> policy checks SafetyClass, approval binding, egress, secrets, quota
  -> execute in reviewed runner with limits
  -> cap/redact output, parse typed result
  -> store artifact/result and audit record
  -> emit health/metrics and return typed outcome
```

### 6.2 Required records per call

| Record | Proposed content |
|---|---|
| Request | Request ID, actor (`user`, agent ID, system job), project ID, operation, input SHA-256, policy version |
| Decision | Permission level required/granted, `SafetyClass`, approval ID if any, allow/deny reason |
| Execution | Tool ID/version, executable path or service endpoint, argv hash, cwd scope, container image digest if used, network policy, limits, start/end time |
| Output | Exit status, timeout/OOM flag, stdout/stderr hashes and capped excerpts, parsed result digest, produced artifact IDs |
| Side effects | Files changed (if allowed), Git commit, approval consumed, external request ID, deployment/release ID if applicable |
| Audit | Append row in `audit_logs` plus proposed `tool_runs` detail table; redaction applied before persistence |

`audit_logs` currently stores action, safety class, outcome, detail and project ID. Proposed extension: add a `tool_runs` table and/or `correlation_id` so the dashboard can join a task, adapter call, approval and artifact version without parsing free-text `detail`. This is a proposal, not an existing table.

### 6.3 Error taxonomy

| Code | Meaning | Retry? | User-visible behaviour |
|---|---|---|---|
| `TOOL_NOT_INSTALLED` | Not found or path invalid | No | Show install hint; do not install |
| `TOOL_UNHEALTHY` | Found but version/health failed | No, until recheck | Disable operations; link to Settings health check |
| `UNSUPPORTED_VERSION` | Outside pinned range | No | Explain tested range; refuse silently downgrading checks |
| `VALIDATION_ERROR` | Input/output failed schema | No | Show field-level error; never pass malformed input to tool |
| `POLICY_DENIED` | Permission, scope, egress or approval absent | No | State required level and next allowed action |
| `APPROVAL_REQUIRED` | Explicit approval gate | After approval | Open approval detail with digest and expiry |
| `TIMEOUT`, `MEMORY_LIMIT`, `PROCESS_LIMIT` | Resource limit reached | Conditional | Keep partial logs labelled as truncated; mark failed |
| `TOOL_FAILED` | Non-zero exit with parsed error | Conditional | Preserve stderr excerpt and exit code |
| `OUTPUT_TOO_LARGE`, `OUTPUT_SCHEMA_ERROR` | Result unusable | No | Mark run failed; do not feed partial untrusted output to planner |
| `SERVICE_UNAVAILABLE` | Local service down, restart pending | Yes, bounded | Show service status and port |
| `CANCELLED` | User stopped | No | Mark cancelled; note surviving external side effects |

Retries: at most two for transient startup/network errors on read-only operations; never retry side-effecting operations unless the adapter declares an idempotency key. Waiting for rate limits follows existing provider rules and must not hide status.

### 6.4 Health checks

Health is layered, not one boolean:

1. **Discovered**: executable/module/endpoint exists.
2. **Version-verified**: version matches pinned range.
3. **Self-test-passed**: fixed known-answer job succeeded on the current version.
4. **Integration-configured**: project/tool configuration exists.
5. **Workflow-verified**: a real project example passed, recorded with tool version and input hashes.
6. **Stale/untested after upgrade**: prior proof is not carried across versions.

This mirrors the existing `eda_registry.py` state ladder. Local service checks must run on loopback only, without consuming user credentials. `docker` readiness requires daemon reachable and the pinned sandbox image present; it must not pull automatically. `ollama` readiness requires service reachable; it must not download a model.

### 6.5 Resource and concurrency policy for target laptop

- Default adapter concurrency: 1 per heavyweight tool (PlatformIO, Docker build, FreeCAD, Gazebo); 2-3 for light linters and read-only checks.
- Overall active project tasks: keep existing orchestrator limit (three ready tasks); do not add background polling storms.
- Lazy-load heavy adapters only when invoked; keep health results cached with a short TTL and explicit refresh.
- GPU: no adapter assumes exclusive GPU. Blender/Gazebo/ROS 2 visual stacks are deferred; headless CPU modes are preferred where supported and verified.
- Disk: record tool caches and cap temp directories per run; clean stale temp folders under Dagsmith-owned paths only.

---

## 7. Classification of researched capabilities

The table below is the initial decision register. "Has similar" means Dagsmith already has a related mechanism, not that it is equivalent.

| Capability | Decision | Why needed / problem solved | Has similar | Complexity / maintenance | Licence and security notes | Hardware | Expected benefit |
|---|---|---|---|---|---|---|---|
| Unified adapter registry + manifest | **BUILD** | Replace ad hoc metadata with consistent health, policy, schema, audit | `capabilities.py`, `eda_registry.py`, `toolcheck.py` partially | Medium / Medium | Internal code. Security value depends on review of manifests | None | One place to reason about every tool; UI and agents get typed operations |
| Structured tool-run audit (`tool_runs`, correlation IDs) | **BUILD** | Join task, adapter call, approval, artifact; make audit queryable | `audit_logs` exists but is free-text detail | Low-Medium / Low | Internal. Redaction must run before storage | None | Traceability and incident reconstruction |
| Git adapter | **INTEGRATE** | Diff review, status, branch/commit controls, change traceability | `projects.py` safe commit already built | Medium / Medium | Git GPL-2.0 as separate program, consistent with D6. Hooks disabled; reject links and unusual config | Low | Project change history visible and reviewable |
| Python dev tools (pytest, ruff, mypy, pip-audit, etc.) | **INTEGRATE** | Lint, typecheck, test, dependency audit for software projects | Sandbox runs Python only; no project test runner | Medium / Medium | Each tool has its own licence; verify before bundling. Run project code only in sandbox or explicitly approved environment | Low | Real software verification and security checks |
| Node.js + package manager + test/build tools | **INTEGRATE** | Build and test web frontend/backend projects | Node used for Dagsmith frontend; no project workflow | Medium-High / High | Node ecosystem has large dependency surface. Scripts can execute arbitrary code; run install/build in sandbox with lockfiles and no secrets | Low-Medium | Support real software projects beyond Dagsmith itself |
| Docker / container adapter | **INTEGRATE** | Reproducible builds, tests, isolated execution | Sandbox uses Docker already | Medium / Medium | Docker Engine/Desktop terms differ; verify edition. Daemon is privileged; never expose raw Docker socket or flags to model | 4-8 GB RAM per build | Reproducible environments and safer execution |
| CI config generator (GitHub Actions, GitLab CI, generic YAML) | **BUILD** (small) | Produce reviewable CI configuration as artifact | None | Low-Medium / Medium | Generated config is inert until user commits it. Must pin actions/images, least-privilege tokens, no secrets in plaintext | None | Repeatable checks without granting Dagsmith deployment power |
| Local CI/verification runner | **INTEGRATE** | Run lint/test/build/audit jobs locally and record evidence | Orchestrator runs tasks; `run_tool` limits calls | Medium / Medium | Fixed job graph; sandbox untrusted code; no production credentials | Medium | Evidence for stage gates before hosted CI exists |
| Deployment manifests / health-check definitions | **INTEGRATE** | Generate and validate container/compose/service definitions | None | Medium / Medium | Manifest generation is level 3-4. Applying it is level 9-10 and needs separate approval | Low to generate | Reviewable delivery artifacts; no deployment by itself |
| Deployment/cloud adapters | **DEFER** | Actual staging/production deployment | None | High / High | Credentials, irreversible changes, provider-specific auth. Requires permission levels 9-11, approvals, rollback | Low locally; remote cost | Only after gates, audit and approval exist |
| KiCad CLI | **INTEGRATE** (extend existing) | Schematic/PCB checks and exports | Existing ERC use | Medium / Medium | GPL-3.0-or-later; external process per D6. Libraries CC-BY-SA-4.0 with design exception per local registry | Low-Medium | Board rule checks and exports; not proof of correctness |
| ngspice | **INTEGRATE** (extend existing) | Analog/mixed simulation | Existing pump and lab runs | Medium / Medium | Modified BSD per local registry. Strict netlist parser already limits dangerous directives | Low | More validated circuit simulation |
| FreeCAD | **INTEGRATE** (defer agent use) | Parametric CAD, STEP generation, geometry checks | Self-test only | Medium / Medium | LGPL family; verify installed build. External process; no GUI scripting | Medium | Mechanical artifacts beyond fixed bar; still not manufacturing proof |
| CalculiX | **INTEGRATE** (extend existing) | FEA beyond fixed-fee formula cases | One bar case | Medium-High / High | GPL family; verify build. External process | Medium | More structural checks with documented limits |
| PlatformIO | **INTEGRATE** (existing) | ESP32/AVR firmware builds | Built for one ESP32 design | Low / Medium | Apache-2.0 (verify). First build downloads libraries; needs explicit network policy and cache | Low-Medium | Broader board support after templates and checks exist |
| Zig C++ | **INTEGRATE** (existing) | Local C++ compile for logic tests | Built | Low / Low | MIT (verify). External process | Low | Fast host-side logic tests |
| Arduino CLI | **INTEGRATE** (later) | Build/upload for Arduino ecosystems | Self-test only; no cores | Medium / Medium | GPL-3.0 (verify). Upload is physical: must go through physical approval; board-touch guard applies | Low | Wider MCU support; uploads remain gated |
| ESP-IDF | **DEFER** | Native ESP32 builds, advanced features | PlatformIO path exists | High / High | Apache-2.0 (verify). Large toolchain, environment setup, downloads | Medium disk/RAM | Needed only when a project needs ESP-IDF-only features |
| ROS 2 | **DEFER** | Robot software framework | None | High / High | Apache-2.0 (verify). Windows support exists but setup is nontrivial; do not assume target laptop works | Medium-High | Robotics projects after a concrete demand and test plan |
| Gazebo | **DEFER** | Robot/physics simulation | Microfactory twin exists (domain-specific) | High / High | Apache-2.0 (verify). Graphics/GPU and install size | High | Later robotics simulation; not on 4 GB VRAM default path |
| OpenCV | **DEFER** | Vision processing package | Existing vision rules / camera gated | Medium / Medium | Apache-2.0 (verify). Native wheels; pin version; never load untrusted models automatically | Low CPU, optional GPU | Useful after real camera workflow; current vision rules are limited |
| Wokwi CLI / Wokwi cloud | **REFERENCE** | Online MCU + circuit simulation | EDA registry entry | Medium / External | Service terms and token not verified; cloud data leaves machine; requires network and account | Low local | Reference only until licence/terms, data handling and ESP32 co-simulation are verified |
| Blender (headless) | **DEFER** | 3D visualisation, mesh/GLB checks, renders | Three.js viewer for symbols | Medium / Medium | GPL-3.0-or-later; external process. GPU not required for headless CPU, but slow on laptop | Medium; GPU optional | Visual docs/enclosures later, not core engineering proof |
| LTspice / QSPICE | **REFERENCE** | Vendor SPICE simulation | ngspice built | Medium adapters are untested per local registry; licences differ | LTspice is proprietary free of charge; QSPICE licence text not verified per local registry. Do not assume commercial-use rights | Windows only | Only if a specific vendor model requires them and user accepts licence |
| Commercial EDA/simulation (Altium, Proteus, Simetrix, etc.) | **REFERENCE** | Comparison and user-owned tools | EDA registry only | High | Paid/commercial; no adapter without a licensed test environment. No GUI automation | High | Informational; no build commitment |
| MCP client / server trust gateway | **DEFER** | Standardized optional integration with external tool servers | None; no MCP code exists | High / High | Protocol and security requirements evolving; see section 8. Never expose Dagsmith as an unauthenticated MCP server | Low local | Optional extensibility after adapter, policy and audit foundations are proven |
| Desktop GUI automation | **DEFER** (avoid) | Last-resort control of GUI-only tools | EDA registry explicitly does not drive windows | Very High / Very High | Fragile, high privilege, difficult audit; secrets and prompt injection exposed to screen content. See section 9 | Desktop session / VM | Avoid by choosing CLI/API tools |
| Auto-installation of tools | **DEFER** (reject) | Convenience | Install hints exist | Medium but unsafe | Package install runs arbitrary vendor code and mutates host. Contradicts current rule that Dagsmith never changes the computer itself | N/A | Preserve user control and reproducibility |

### 7.1 Already-built vs proposed matrix

| Area | Built | Proposed | Not planned now |
|---|---|---|---|
| Discovery | Path/module lookup, version parsing | Manifest fields, capability flags | Store/plugin marketplace |
| Health | Ad-hoc `toolcheck.py`, EDA state ladder | Common health/self-test contract and freshness rules | Autonomous repair/install |
| Safety | `SafetyClass`, `run_tool`, sandbox, physical approval | Permission-level policy, structured tool audit, egress policy | Unrestricted shell tool |
| Software chain | Git commit helper, Node build for Dagsmith | Git review adapter, test/lint/build adapters, CI generator | Auto-deploy, auto-merge |
| Engineering chain | PlatformIO, Zig, KiCad ERC, ngspice, CalculiX | Broader CAD/FEA/EDA behind schemas and tests | GUI automation of EDA tools |
| External models | Provider layer, Ollama, optional cloud | Model-role routing budgets, data-egress labels | Autonomous model installation |

---

## 8. MCP security architecture (deferred, design required before adoption)

MCP is not implemented in Dagsmith. The specification describes tools as model-discoverable and model-invocable, with human-in-the-loop confirmation recommended for trust and safety; its security guidance covers risks such as token passthrough, confused deputy, local server compromise and unsafe installation flows ([MCP Specification](https://modelcontextprotocol.io/specification/latest), [MCP Security Best Practices](https://modelcontextprotocol.io/specification/2025-11-25/basic/security_best_practices)). Any future MCP client must satisfy all rules below.

1. **Server trust registry.** Servers are installed and enabled by the user from reviewed entries. Each entry records publisher/source, version or immutable digest, command/URL, transport, maintainer, licence, data-egress destinations and last review date. Unknown servers are refused, not "prompted through".
2. **No automatic installation or config execution.** A pasted MCP configuration cannot run a command. The user sees the exact command and working directory and installs it outside Dagsmith. MCP's local-install security work also emphasizes explicit consent and command transparency ([SEP-1024](https://modelcontextprotocol.io/seps/1024-mcp-client-security-requirements-for-local-server-.md)).
3. **Pinned launch and least privilege.** Launch with fixed argv, known cwd, clean environment, only named secrets if unavoidable, and OS/container limits. Remote HTTP servers require HTTPS plus audience-bound tokens; token passthrough is forbidden. Prefer loopback-only services or stdio.
4. **Tool allowlist and schema validation.** Only explicitly enabled tool names are exposed. Validate arguments and results against JSON Schema. Reject extra fields, oversized payloads, invalid types and unknown content types. Server-provided tool annotations are untrusted unless the server itself is trusted.
5. **No arbitrary shell.** A server exposing a generic shell, terminal, file download-and-execute, browser automation or unrestricted SQL is refused or wrapped in a much narrower local adapter. Allowlisted tools still map to Dagsmith operations with their own permission checks.
6. **Dagsmith policy wins.** MCP tool metadata cannot raise permissions. A server's "readOnlyHint" or "destructiveHint" is advisory only; Dagsmith determines `PermissionLevel` and `SafetyClass` locally. Write operations require the same approval as native adapters.
7. **Prompt-injection handling.** Tool descriptions, tool results and resource contents are untrusted data. They are wrapped and labelled as external content, never concatenated as instructions. They cannot trigger approvals, change limits, alter allowlists or cause automatic chains of tool calls. Human confirmation must show the concrete action, not just the server's description.
8. **Secrets isolation.** MCP servers do not receive Dagsmith's provider keys, bearer token or unrelated environment variables. Prefer per-server OAuth tokens with minimal scopes and short lifetimes. A compromised server must not be able to read Dagsmith's database or keychain through inherited environment variables.
9. **Network restrictions.** Remote MCP servers are an explicit per-server egress policy. Local servers run with network disabled unless they need a named destination. SSRF protections reject metadata endpoints, arbitrary redirects and private-network targets unless explicitly configured.
10. **Output and side-effect audit.** Log tool name, server identity/version, argument digest, result digest, truncated/redacted excerpts, confirmation ID and latency. Rate-limit calls and cap concurrent sessions.
11. **Isolation.** Prefer running local MCP servers in a container/VM with a mounted work directory. If stdio, isolate process tree and filesystem access. Do not run MCP servers with the operator's full privileges.
12. **Kill switch.** Disabling a server immediately blocks new calls and cancels pending auto-approved reads where safe; in-flight external side effects may survive and must be shown as such.

Open questions before any MCP work: which concrete project need is blocked without MCP; which server passes a security review; how tool results enter FTS5/knowledge storage without polluting verified quotes; whether protocol version and SDK chosen are maintained. If those cannot be answered, keep MCP deferred.

---

## 9. Desktop automation: why it is deferred

The existing EDA registry states that Dagsmith does not drive tool windows. This proposal keeps that boundary.

Risks:

- **Privilege:** synthetic keyboard/mouse events act with the logged-in user's rights across all applications.
- **Prompt injection and secrets:** screen contents and clipboard may contain secrets; OCR or accessibility trees can leak them to a model.
- **Fragility:** coordinates, themes, display scaling, popups and updates break scripts; a failed click can confirm the wrong dialog.
- **Audit weakness:** "clicked at (x,y)" is a poor audit record; intent cannot be verified reliably.
- **Background interference:** the user shares the same desktop; automation can fight real input or run while the user is away.

If a tool has no CLI/API and is still essential, the only acceptable design is a separate, dedicated non-interactive Windows session or VM with:

- no personal files, no keychain, no primary browser profile, no Dagsmith database mount;
- a fixed, pinned application build and display configuration;
- accessibility-control allowlist (named controls), never raw coordinate clicks for consequential actions;
- screenshot redaction and no automatic upload of screen contents;
- human-visible supervised mode, never unattended;
- a circuit breaker that stops on unexpected window/state and never presses Enter/Save/Delete on unknown dialogs;
- the same permission and approval model, plus explicit "desktop-control session" consent per launch.

Until a concrete tool justifies that cost, the correct outcome is **REFERENCE/DEFER** and a clear UI message that the GUI tool is not automated.

---

## 10. Local service and Docker health

### 10.1 Localhost services

Current examples: Ollama, KokoroTTS on `127.0.0.1:7860`. Rules for any new service:

- Bind to loopback only. Reject non-loopback configuration unless the user explicitly enables a documented remote mode.
- Check readiness with a fixed unauthenticated health/version endpoint or protocol ping; never send user data as a health probe.
- Verify version and compatibility; do not assume latest.
- Enforce request timeout and response size; cap concurrent requests.
- Do not expose a generic proxy endpoint from Dagsmith to the service. Dagsmith calls fixed service operations only.
- Treat a service as untrusted for prompt-injection purposes if it processes external text. Label outputs.
- Never let service startup trigger installs, model downloads, container pulls or credential prompts without an explicit user action and visible command.

### 10.2 Docker

Current sandbox protections are strong for generated Python, but not a complete VM boundary (`L52`). Proposed container adapter rules:

- Pin images by digest and record image ID/digest in each run. `--pull=never` by default.
- No Docker socket mount. No `--privileged`. No host PID/IPC/network namespace. Drop all capabilities, `no-new-privileges`, non-root user.
- Read-only root filesystem; bounded writable temp mount only when needed; `network=none` unless manifest declares an allowlisted egress purpose.
- Resource limits: memory, CPU, PIDs, wall-clock, output bytes and optional disk quota. Existing sandbox limits: 512 MB, 1 CPU, 64 processes, 60 s.
- Record and verify cleanup. Never reuse containers for unrelated runs.
- For builds that need dependency downloads, prefer a two-phase approach: fetch dependencies in a controlled, logged step with lockfile and allowlisted registry; build with network disabled. Untrusted build scripts remain inside the container with no host secrets.
- Distinguish trust: Docker isolation is Class C; host CLI adapters are Class B and should not run untrusted project code.

---

## 11. Software toolchain adapters

### 11.1 Git

- Build on the existing safe commit path in `projects.py`: own repository, link/junction rejection, unusual Git config rejection, hooks and fsmonitor disabled.
- Add only typed read operations (`status`, `diff`, `log`, `show`, blame) and gated write operations (`stage`, `commit`, branch create/switch, later push/PR). No force push, rebase, filter-branch, submodule update or arbitrary `-c` config in early versions.
- Diffs are artifacts or referenced snapshots with base/head commit and file hashes. Binary and large diffs are shown as metadata, not blindly loaded.
- Remote fetch/push requires explicit remote allowlist and permission level 7. Credentials must come from a secret broker and never appear in argv or logs; prefer HTTPS credential helper or SSH agent, not command-line tokens.
- Dagsmith's existing `commit.gpgsign=false` and hooks-off settings remain. A software project that wants its own hooks must not run them automatically through Dagsmith.

### 11.2 Python

- Project dependencies live in project-local environments or containers, not Dagsmith's server environment. Do not install project packages into the backend interpreter.
- Prefer lockfiles with hashes. Install steps require network approval and run in sandbox; tests run after install with network off unless an integration test is explicitly allowed.
- Standard adapters: `pytest`, `coverage`, `ruff`, `mypy`/`pyright`, `pip-audit` (or equivalent) and `python -m build`. Licences differ per tool; verify each added dependency and pin it.
- Generated Python executes only through the sandbox path with SHA-256 confirmation. Project code written by the user is still untrusted with respect to Dagsmith's host files and keys; run it in the sandbox by default.
- Record Python version, package lock hash, test command ID, exit code, JUnit/JSON result digest.

### 11.3 Node.js and build/test tools

- Use project-local `node_modules`, lockfile and pinned Node LTS/current supported version. Dagsmith currently targets Node 26 locally; do not assume a project supports it without checking `engines`.
- npm/pnpm/yarn package scripts are arbitrary code. Run install/build/test in the sandbox with network policy, no Dagsmith secrets, and bounded CPU/memory/time.
- Static checks: TypeScript compiler (`tsc --noEmit`), ESLint (if configured), unit tests (Vitest/Jest if configured). Do not add a new framework to a project without explicit user choice; detect existing scripts and map them to operation IDs.
- Build outputs are artifacts with hashes. Never auto-publish, auto-tag or auto-deploy.
- Supply-chain checks: lockfile presence, `npm audit`/equivalent output is advisory, not a guarantee; consider lockfile-lint or provenance checks only after verification.

### 11.4 Test runners and QA

- Normalize results to an internal schema: suite, case ID, status (`passed`, `failed`, `skipped`, `error`), duration, failure excerpt, source hash, environment hash, flaky marker if known.
- A test pass is evidence for the exact code/test environment hashes. Changing source invalidates it. Do not let a model declare tests passed; parse the runner's exit code and report file.
- Coverage is reported only when produced by a real coverage tool; no estimated coverage.
- Property/fuzz tests run in the sandbox with strict time/memory. Fuzzing that needs long runs is a scheduled job with explicit limits.
- Bench tests remain human-reported records, separate from automated tests. Keep that distinction in data and UI.
- Dependency and secret scanning: exact scanner set is a candidate decision, not built. Output is untrusted and may include snippets of secrets; redact before storage.

### 11.5 Build and CI

- Builds run with pinned tool versions, clean environment, cache paths inside Dagsmith-managed directories, and no secrets unless a specific build step needs a named, short-lived secret.
- Build provenance should record source commit, dependency lock hashes, tool versions, build command ID, environment/image digest, output hashes and timestamps. Align this with SLSA provenance concepts where practical ([SLSA v1.1](https://slsa.dev/spec/v1.1/)); full SLSA compliance is not claimed.
- CI configuration generation is a template plus validated parameters. Generated files are proposed artifacts and must be reviewed before commit. Pin actions/images, set least-privilege `permissions`, avoid `pull_request_target` pitfalls, never interpolate untrusted input into shell scripts. NIST SSDF provides a useful practice baseline for secure development and verification ([NIST SP 800-218](https://csrc.nist.gov/pubs/sp/800/218/final)).
- CI pipeline order: secret scan -> dependency audit -> lint/typecheck -> unit/integration tests -> build -> SBOM/provenance -> artifact signing (optional later). Failures stop the gate.

### 11.6 Deployment manifests and health checks

- Generate Dockerfile, Compose, systemd/service, or platform manifests only after a target platform is explicitly selected. Validate syntax and policy; do not apply.
- Health checks must be non-destructive GET/readiness probes with short timeouts and no secrets in URLs.
- A deployment adapter is deferred until permission levels 9-10, a change approval record, rollback plan, credential broker and audit exist. No "deploy" button may appear before the backend enforces those gates.
- Staging may use automated prechecks but still requires explicit approval. Production requires a separate, stronger approval. Voice and text chat can never approve deployment.

---

## 12. Engineering toolchain adapters

### 12.1 Existing tools

| Tool | Current state | Proposed next step | Caveats |
|---|---|---|---|
| KiCad CLI | ERC in use; PCB workflow limited | Add validated operations for ERC/DRC, netlist/BOM/PDF/STEP exports on explicit files | Generated schematics/boards still need human review (`L8`, `L54`). Do not drive GUI |
| ngspice | Pump switch and lab circuits work; strict netlist parser | Add more known-answer self-tests and typed corners; keep strict parser first | Generic models differ from real parts (`L27`); digital A-parts refused |
| PlatformIO | ESP32 builds in private folder; no upload | Add per-board build profiles after firmware templates exist | First build downloads libraries; uploads must stay blocked unless physical approval consumes exact hashes |
| Zig C++ | Logic test compiles on host | Keep as fast deterministic host compile path | Host compile is not hardware execution |
| Arduino CLI | Self-test only, no cores | Integrate build only when a board core and template are supported; upload via physical approval | First start may download tools; self-test blocks network; do not auto-install cores |
| FreeCAD | Self-test only | Headless `freecadcmd` operations for parametric checks and STEP export, with explicit geometry schema | No GUI automation; verify licence/build; CPU/RAM cost |
| CalculiX | One bar case | Add validated problem templates with meshes and boundary conditions; keep formula cross-check | Mesh convergence and real-world loads need expert review (`L48`) |
| Docker | Sandbox and self-test | Same daemon, separate build adapter policy; pin images | Do not confuse sandbox container and build container permissions |
| Ollama | Provider discovery and use | Model role routing and budget policy, not a tool adapter | VRAM limits; no automatic model pull |

### 12.2 Deferred or reference-only tools

| Tool | Decision | Trigger to revisit | Caveats |
|---|---|---|---|
| ESP-IDF | DEFER | Concrete ESP-IDF-only requirement and a tested install | Large setup, downloads, conflicts with PlatformIO environment |
| ROS 2 | DEFER | Robotics project with reproducible Windows/Linux container target | Windows setup and DDS/network complexity; not assumed on target laptop |
| Gazebo | DEFER | Same robotics project, headless simulation validated | GPU/CPU cost; physics results still not real-world proof |
| OpenCV | DEFER | Real camera/vision workflow with verified models | Native package pinning; camera remains gated; no silent video capture |
| Wokwi CLI | REFERENCE | Terms, token handling, network egress and ESP32 co-simulation verified | Cloud dependency; online service; local EDA registry marks it not integrated |
| Blender | DEFER | Visual documentation/enclosure concept needed | GPL external process; CPU render cost; not a CAD/engineering proof |
| LTspice/QSPICE | REFERENCE | User has licence and a specific vendor model unavailable elsewhere | Proprietary terms; adapters untested with real runs per `L44` |
| Commercial EDA | REFERENCE | User owns licence and needs import/export only | No GUI automation; licence and cost |
| Desktop automation | DEFER/avoid | No CLI/API exists and dedicated VM/session is justified | High risk, see section 9 |

Licence notes in this document are engineering cautions, not legal advice. Confirm exact versions with the installed package and vendor terms before redistribution. D6 remains the rule: GPL/LGPL tools run as separate programs, not linked into Dagsmith's code.

---

## 13. Implementation phases

| Phase | Scope | Exit criteria |
|---|---|---|
| 0. Inventory and contracts | Manifest schema, adapter interface, error taxonomy, correlation IDs, read-only metadata endpoint | Unit tests for schema validation; existing 16 capabilities and EDA registry mapped; no behaviour change |
| 1. Read-only Git and project inspection | Status, log, diff, file tree; no remote; project-scoped path checks | Tests for traversal, junction/symlink, oversized diffs, unusual Git config |
| 2. Local verification jobs | Python/Node adapters in sandbox; typed test results; local pipeline record | Generated code cannot run outside sandbox; secrets absent; limits tested |
| 3. Engineering adapters on contract | Wrap existing KiCad, ngspice, PlatformIO, Zig, CalculiX; FreeCAD headless behind tests | Every existing tool has manifest, health check, known-answer test, audit correlation |
| 4. CI config generation | Templates for selected CI systems as artifacts; validation | Generated config has pinned versions, least privilege and no secrets; never auto-commits |
| 5. Tool catalog UI | Health, capabilities, permission levels, data egress labels, operation history | UI states complete; tool checks visible; no fake "ready" |
| 6. Approval-gated release/staging | Only after ADR-019/020 controls | Staging approval consumes exact artifact digest; production still deferred |
| 7. MCP pilot (optional) | One reviewed local server behind full gateway rules | Threat-model tests pass; otherwise keep deferred |

### 13.1 Acceptance tests

- **Manifest:** missing required field, unknown permission, unpinned executable or unknown licence fails registry load/review.
- **Schema:** extra fields, wrong types, huge output, malformed JSON, non-UTF-8 bytes and truncated output are rejected or preserved as failed without planner ingestion.
- **No shell:** model-supplied strings containing `;`, `&&`, backticks, `$()` or quotes are passed as literal argv items or rejected, never interpreted.
- **Path scope:** traversal, symlink/junction escape, UNC path, drive-relative path and temp-folder swap fail.
- **Limits:** timeout, output flood, memory bomb, process bomb and cancellation leave no surviving child processes.
- **Secrets:** API keys and Dagsmith token absent from child env, argv, logs and artifacts.
- **Network:** sandboxed generated code has no network; an undeclared egress attempt fails and is audited.
- **Approval:** a changed artifact hash, tool version or target invalidates approval; replay fails; expiry enforced.
- **Audit:** every executed operation has a correlation ID linking request, policy decision, tool version, output digest and task.
- **Health:** tool missing, upgraded to unsupported version, service down, port conflict and image mismatch produce distinct states.

---

## 14. Open questions and not-verified items

- Exact licence and redistribution terms for every installed tool version, especially Docker Desktop, FreeCAD build, Arduino CLI cores, ESP-IDF and vendor SPICE tools. Verify before bundling or advertising.
- Whether MCP adds value for a concrete Dagsmith workflow. No MCP code exists today.
- Which CI provider, if any, users actually use. Start with local verification and inert config generation.
- Whether the target laptop can run ROS 2/Gazebo headlessly at acceptable speed. Not verified.
- Whether a rootless or VM-backed sandbox is available and practical on Windows 11 Home/Pro on this laptop. Not verified.
- Whether FastAPI/backend Python can load any candidate parser safely in-process. Default to subprocess for untrusted formats.
- Exact health/readiness endpoints of local services (Ollama, KokoroTTS, future tools) must be verified against installed versions.
- External links and specifications change. Re-check primary sources before implementing a new transport.

---

## 15. Primary sources

- MCP Specification: https://modelcontextprotocol.io/specification/latest
- MCP Security Best Practices: https://modelcontextprotocol.io/specification/2025-11-25/basic/security_best_practices
- MCP SEP-1024, local server installation security: https://modelcontextprotocol.io/seps/1024-mcp-client-security-requirements-for-local-server-.md
- SLSA specification v1.1: https://slsa.dev/spec/v1.1/
- NIST SP 800-218, Secure Software Development Framework: https://csrc.nist.gov/pubs/sp/800/218/final
- SPDX licence list: https://spdx.org/licenses/
- KiCad licences: https://www.kicad.org/about/licenses/
- FreeCAD source/licence: https://github.com/FreeCAD/FreeCAD
- PlatformIO: https://platformio.org/
- Zig: https://ziglang.org/
- Arduino CLI: https://github.com/arduino/arduino-cli
- ESP-IDF: https://github.com/espressif/esp-idf
- ROS 2 documentation: https://docs.ros.org/
- Gazebo documentation: https://gazebosim.org/docs
- Blender licence: https://www.blender.org/about/license/
- OpenCV licence: https://opencv.org/license/
- Wokwi CLI documentation: https://docs.wokwi.com/
- Docker Desktop licence terms: https://docs.docker.com/subscription/desktop-license/
- Git licence: https://git-scm.com/about/free-and-open-source
- Python licence: https://www.python.org/psf/license/
- Node.js licence: https://github.com/nodejs/node/blob/main/LICENSE
