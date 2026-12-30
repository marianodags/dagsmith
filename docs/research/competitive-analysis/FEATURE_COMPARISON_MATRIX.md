# Feature Comparison Matrix

**Subject:** Dagsmith build/integrate/reuse decisions against competitive and open-source options
**Research date:** 2026-12-30
**Hardware baseline:** Windows 11, Ryzen 7 5700U (8 cores/16 threads), RTX 3050 Ti Laptop GPU with 4 GB VRAM, 16 GB RAM, 512 GB SSD, Docker 29.8.2 with WSL2 backend.
**Dagsmith baseline:** custom database-backed orchestrator (D2), SQLite FTS5 knowledge search (D7), versioned artifacts and immutable decisions, one program runner, Docker Python sandbox, no dedicated SDLC subsystem, no CI, no repository license, no installer.

## How to read this matrix

- **Recommendation classes:** `BUILD` = build thin capability inside Dagsmith; `INTEGRATE` = add as a dependency or called service; `REUSE` = use an existing tool or service as-is; `REFERENCE` = study patterns or documentation only; `DEFER` = do not adopt now (includes "avoid" and "not until conditions are met").
- **Integration complexity:** `Done` = already integrated or in use; `Low` = hours to a few days; `Medium` = days to weeks; `High` = weeks or ongoing operational burden; `n/a` = not applicable or not recommended.
- **Hardware fit:** `Yes` = runs comfortably on the stated machine; `Yes (estimate)` = engineering estimate, not benchmarked; `Tight` = usable but constrained by 4 GB VRAM or 16 GB RAM; `No` = not suitable; `n/a` = cloud-hosted, build-time only, or no runtime.
- **Local / cloud:** `Local` = runs on the workstation; `Cloud` = vendor-hosted; `Hybrid` = can run either way; `Hosted service` = CI/API service; `Self-host` = runs on own infrastructure.
- Licenses and dates are verified as described in `OPEN_SOURCE_REPOSITORY_ANALYSIS.md`. Unverified terms are marked **not verified**. Vendor claims from search-result summaries are marked **(search summary)**.

---

# 1. Category A: AI engineering platforms, EDA, simulation, CAD and robotics

## 1.1 Commercial AI engineering platforms

| Capability / product | Category | License | API / CLI / MCP | Local / cloud | Hardware fit (4 GB VRAM) | Integration complexity | Security notes | Recommendation | Rationale |
|---|---|---|---|---|---|---|---|---|---|
| AllSpice (DRCY review, diffs, releases) | AI hardware collaboration / design review | Commercial, proprietary; terms not verified | API/headless and self-host claimed by vendor (search summary) | Cloud or self-host (vendor claim) | n/a (cloud); self-host needs server | High | Schematic data leaves local machine in cloud mode; account and token handling | `REFERENCE` | Design-review findings that cite datasheet page are worth copying; no local free engine verified. |
| Flux | AI ECAD in browser | Commercial, proprietary | Browser UI; API not verified | Cloud | n/a | High | Design data in vendor cloud | `DEFER` | Closed format, no self-host outside partner programme verified. |
| CELUS | Requirements to schematic and BOM | Commercial; free tier + paid credits | Web UI; API not verified | Cloud | n/a | High | Design intent and BOM data leave local machine | `REFERENCE` | Workflow pattern only; no local simulation. |
| Circuit Mind (ACE, AVE) | AI schematic generation and review | Commercial; sales-led | API/export integrations reported (search summary) | Private cloud/on-prem/air-gapped | n/a | High | Enterprise data governance required | `DEFER` | Enterprise price and process; no local free tier verified. |
| JITX | Circuit-as-code generation | Commercial; free for open-source designs under stated license | CLI with agent skills; exports to KiCad (search summary) | Cloud | n/a | High | Closed source, vendor service | `REFERENCE` | "Design as code" model is interesting; KiCad-first workflow is already local. |
| Quilter / DeepPCB | AI placement and routing | Commercial; Quilter free tier claimed | API/cloud (search summary) | Cloud | n/a | High | Layout IP uploaded to cloud | `DEFER` | No local engine verified. |
| Zoo Text-to-CAD / Zoo CLI | AI CAD generation | Commercial; pricing/API terms not verified | API; CLI repository fetch returned 404 | Cloud | n/a | Medium | CAD prompt and model data leave local machine | `DEFER` | Terms not verified; not needed for 2D/3D lab. |
| SnapMagic / Traceformer (formerly SnapEDA) | Part data and AI assistance | Commercial; API terms not verified | API/plugin | Cloud | n/a | Medium | Part data and queries leave local machine | `DEFER` | Not verified for integration. |

## 1.2 Open-source design-as-code and review

| Capability / product | Category | License | API / CLI / MCP | Local / cloud | Hardware fit (4 GB VRAM) | Integration complexity | Security notes | Recommendation | Rationale |
|---|---|---|---|---|---|---|---|---|---|
| tscircuit | Critical-path review | MIT | SDK, CLI, React/TS preview | Local, Node | Yes | High | Adds second electronics stack; generated files are untrusted inputs to KiCad | `REFERENCE` | Active and permissive, but KiCad is the local source of truth. |
| atopile | Hardware description language to KiCad | MIT | CLI, editor extension | Local | Yes | Medium | Slowing activity; generates KiCad projects | `DEFER` | Last commit March 2026; not a safe dependency now. |
| SKiDL | Python circuit description to netlist | MIT | Python API | Local | Yes | Low | Generated netlist still needs strict parser and simulation | `REFERENCE` | Could inform deterministic netlist conventions; no adoption needed. |
| kicad-happy | Deterministic KiCad review | MIT | Python package; entry points not verified | Local | Yes | Low | Static findings only; no electrical simulation | `INTEGRATE` | Pure Python, permissive, independent second pair of eyes; run a spike first. |
| blwfish/kicad-mcp | KiCad MCP server | MIT | MCP | Local | Yes | Medium | MCP server runs with user privileges; untrusted tool descriptions | `REFERENCE` | Direct KiCad CLI under the runner is simpler and safer. |
| mixelpixx/KiCad-MCP-Server | KiCad MCP server | MIT | MCP | Local | Yes | Medium | Same MCP risk; tool surface large | `REFERENCE` | Not needed while MCP is absent. |
| lamaalrajih/kicad-mcp | KiCad MCP server | MIT | MCP | Local | Yes | Medium | Stale since October 2025 | `DEFER` | Dormant project. |
| neka-nat/freecad-mcp | FreeCAD MCP server | MIT | MCP | Local | Yes | Medium | Can execute CAD scripting; MCP trust boundary | `REFERENCE` | Prefer `freecadcmd` under the existing runner. |
| contextform/freecad-mcp | FreeCAD MCP server | **No license file** | MCP | Local | Yes | n/a | No legal reuse right; stale since August 2025 | `DEFER` | Do not copy or install. |
| mcp-for-blender (formerly blender-mcp) | Blender MCP server | GPL-3.0 | MCP | Local | Yes | Medium | GPL-3.0; executes Blender Python | `REFERENCE` | Separate program only; no embedding. |
| CadQuery / build123d | Parametric CAD libraries | Apache-2.0 (both) | Python API | Local | Yes (OCCT heavier) | High | CAD kernel parses files; run sandboxed | `REFERENCE` | FreeCAD covers installed CAD need. |
| OpenSCAD | Script solid CAD | GPL-2.0 with CGAL exception | CLI, GUI | Local | Yes | Low | GPL separate program only | `REFERENCE` | No current need. |

## 1.3 EDA and circuit simulation

| Capability / product | Category | License | API / CLI / MCP | Local / cloud | Hardware fit (4 GB VRAM) | Integration complexity | Security notes | Recommendation | Rationale |
|---|---|---|---|---|---|---|---|---|---|
| KiCad | Schematic, PCB and ERC | GPL-3.0-or-later | `kicad-cli`, Python `pcbnew`, GUI | Local | Yes | Done | GPL: separate process (D6); project files are untrusted text | `REUSE` | Already working for schematic and ERC. Do not link `pcbnew` into Dagsmith. |
| ngspice | SPICE simulation | Modified BSD | CLI batch, library | Local | Yes | Done | Strict netlist whitelist blocks include/control cards (L46) | `REUSE` | Already primary simulator through KiCad. |
| LTspice | Analog/mixed simulation | Proprietary freeware; exact EULA not verified | CLI `-b`, `-netlist`, GUI | Local, Windows | Yes | Medium | EULA restricts uses; do not redistribute installer | `INTEGRATE` | Existing adapter is experimental; validate known circuits after owner accepts license. |
| QSPICE | Analog/mixed simulation | Proprietary freeware; exact license not verified | Batch mode reported; exact CLI **not verified** | Local, Windows 10/11 | Yes (100 MB disk, 4 GB RAM min per search summary) | Medium | License must be read; closed binary | `INTEGRATE` | Best new simulator candidate on this Windows machine; current adapter only tested with stand-in files. |
| TINA-TI | Analog simulation | Proprietary free (TI); terms not verified | GUI; CLI not verified | Local, Windows | Yes | High | Unknown automation terms | `DEFER` | No verified headless path. |
| Qucs-S | GUI front end to ngspice/Xyce/etc. | GPL-2.0 | GUI; headless CLI not verified | Local | Yes | High | GPL; no automation surface | `REFERENCE` | Useful for humans, not for agent control. |
| Xyce | Large-scale SPICE | GPL-3.0 (search summary; not re-verified) | CLI | Local | Tight (large install) | High | GPL; heavy | `DEFER` | Circuits are small; no need. |
| Falstad / CircuitJS1 | Interactive browser simulator | GPL-2.0 | Browser; headless API not verified | Local browser | Yes | High | GPL | `REFERENCE` | Teaching and exploration only. |
| SimulIDE | Circuit/microcontroller simulator | GPL-3.0 on GitHub fork; registry lists AGPL-3 | GUI | Local | Yes | High | Stale fork; upstream ownership not verified | `DEFER` | Last commit 2021; no automation. |
| Proteus | Circuit + firmware co-simulation | Commercial | GUI; VSM; CLI not verified | Local | Yes | High | Commercial license cost; untrusted designs | `DEFER` | Not justified for current scope. |
| Altium Designer | Professional EDA | Commercial | GUI, scripting API | Local | Tight on 16 GB? (not benchmarked) | High | Commercial license; files from external parties | `DEFER` | No license assumed; KiCad is the local path. |
| CircuitLab | Browser simulation | Paid service; Pro/Enterprise tiers | Browser; API not verified | Cloud | n/a | High | Designs uploaded to cloud | `DEFER` | Cloud-only and paid. |
| EveryCircuit | Browser/mobile simulation | Proprietary; $5/month or $15 lifetime (vendor) | Browser/mobile; API not verified | Cloud | n/a | High | Designs and account in vendor cloud | `REFERENCE` | Learning only. |
| Tinkercad Circuits | Educational simulator | Proprietary (Autodesk); terms not read | Browser | Cloud | n/a | High | Designs in cloud; account required | `REFERENCE` | No local automation. |
| CRUMB | Circuit simulator | Proprietary (Steam) | GUI | Local | Yes | High | Closed binary; no automation | `REFERENCE` | Not a verification engine. |
| Micro-Cap 12 | Legacy SPICE | Freeware; closed source; unsupported | GUI | Local | Yes | High | Unsupported binary from closed vendor | `REFERENCE` | Legacy only. |
| Wokwi CLI | CI simulation of embedded firmware | CLI MIT; service proprietary | CLI, experimental `mcp`; token `WOKWI_CLI_TOKEN` | Cloud simulation | Yes (thin client) | Medium | Firmware uploaded to Wokwi cloud; not stored per docs; token in keychain; cloud availability risk | `DEFER` | Useful only when compiled logic tests are insufficient; requires explicit approval. |

## 1.4 Embedded, CAD/mechanical, robotics and vision

| Capability / product | Category | License | API / CLI / MCP | Local / cloud | Hardware fit (4 GB VRAM) | Integration complexity | Security notes | Recommendation | Rationale |
|---|---|---|---|---|---|---|---|---|---|
| PlatformIO | Embedded build, libs, upload | Apache-2.0 | `pio` CLI, Python API | Local | Yes | Done | Downloads toolchains and libraries; telemetry disabled in config | `REUSE` | Already installed and used for ESP32/AVR. |
| Arduino CLI | Arduino builds and uploads | GPL-3.0 | CLI | Local | Yes | Low | GPL: do not bundle in installer; upload needs approval | `REUSE` | Self-test only; useful fallback beside PlatformIO. |
| ESP-IDF | Espressif SDK | Apache-2.0 with other-licensed components (not verified) | `idf.py` | Local | Tight (large toolchain) | Medium | Downloads large toolchains | `DEFER` | Only when an ESP-IDF project requires it. |
| FreeCAD | 3D CAD with Python console | LGPL-2.1 | GUI, `freecadcmd`, macros | Local | Yes | Medium | Macro execution is code; LGPL allows separate use | `INTEGRATE` | Installed for self-test; headless scripts close geometry gap. |
| CalculiX | FEM solver | GPL (Dagsmith registry; COPYING fetch 404) | `ccx` CLI | Local | Yes | Done | Separate process only | `REUSE` | Works with FreeCAD for a bar case. |
| Blender | 3D modeling, rendering and scripting | GPL-3.0 | GUI, `blender --background --python` | Local | Yes for small scenes | Medium | GPL separate process only; Python scripts run arbitrary code | `DEFER` | Symbolic visuals are enough for now. |
| ROS 2 | Robotics middleware | Per-package; core Apache-2.0 (not re-verified) | `ros2` CLI, rclpy/rclcpp, DDS | Local, Windows support mixed | Tight/No (heavy; DDS network) | High | DDS discovery on LAN expands exposure | `DEFER` | No robot project yet. |
| Gazebo (`gz-sim`) | Robotics simulator | Apache-2.0 | GUI, CLI, transport | Local | No/Tight | High | Physics transport opens ports | `DEFER` | Existing research: one-command Windows start does not work. |
| MuJoCo | Physics engine | Apache-2.0 | Python/C API | Local | Yes | Low | Parses model files; sandbox untrusted models | `REFERENCE` | Lightweight option if dynamics work starts. |
| OpenFOAM | CFD | GPL-3.0-or-later | CLI | Linux/WSL | No (heavy compute) | High | GPL; WSL resource pressure | `DEFER` | Not a workstation task. |
| OpenCV | Computer vision | Apache-2.0 | Python/C++ API | Local | Yes | Low | Image decoding is an attack surface | `DEFER` | Adopt when camera work resumes. |

---

# 2. Category B: Multi-agent frameworks

| Capability / product | Category | License | API / CLI / MCP | Local / cloud | Hardware fit (4 GB VRAM) | Integration complexity | Security notes | Recommendation | Rationale |
|---|---|---|---|---|---|---|---|---|---|
| LangGraph | Graph orchestration, checkpointing, HITL interrupts | MIT | Python API, CLI, platform | Local (Python) | Yes | High | Durable state; platform/hosted features separate; large dependency tree | `REFERENCE` | Closest conceptual match, but replacing Core is out of scope. Borrow interrupt/checkpoint design. |
| CrewAI | Role-based agent crews and flows | MIT | Python API, CLI | Local | Yes | Medium | No enforcement boundary; prompt-driven roles | `REFERENCE` | Dagsmith already has fixed specialist agents. |
| AG2 | Community AutoGen continuation | Apache-2.0 | Python API | Local | Yes | Medium | Group-chat orchestration; no security boundary | `REFERENCE` | No gap it fills. |
| Microsoft AutoGen | Research multi-agent framework | LICENSE CC-BY-4.0; LICENSE-CODE MIT | Python API | Local | Yes | n/a | Archived | `DEFER` | Do not adopt archived project. |
| Microsoft Agent Framework | Successor to Semantic Kernel and AutoGen | MIT | Python/.NET API, Azure integrations | Local or Azure | Yes | Medium | Cloud-oriented; new API surface | `REFERENCE` | Watch only. |
| Semantic Kernel | Plugin/planner framework | MIT | Python/.NET API | Local or Azure | Yes | Medium | In transition to MAF | `DEFER` | No new adoption. |
| OpenAI Agents SDK | Agents, guardrails, handoffs, HITL approvals | MIT | Python API, MCP | Local | Yes | Medium | Tracing can export to OpenAI; guardrails are library-level | `REFERENCE` | Borrow approval and tracing schema ideas. |
| Google ADK | Agent Development Kit 2.0 | Apache-2.0 | Python API, CLI, web UI | Local or Google Cloud | Yes | Medium | Vendor ecosystem bias | `REFERENCE` | No unique benefit. |
| Pydantic AI | Typed agent loop, deferred tools | MIT | Python API, CLI | Local | Yes | Low | Typed validation helps; no OS sandbox | `REFERENCE` | Dagsmith already uses Pydantic; deferred-tool pattern maps to decisions. |
| LlamaIndex | RAG framework | MIT | Python/TS API, CLI | Local | Yes | High | Adds second knowledge stack and model downloads | `DEFER` | SQLite FTS5 suffices for one library. |
| smolagents | Minimal code-agent library | Apache-2.0 | Python API | Local | Yes | Low | Code execution needs sandbox; small surface is auditable | `REFERENCE` | Good design reference; Code Lab already exists. |
| MetaGPT | Role-based software company simulation | MIT | Python API | Local | Yes | n/a | Stale since January 2026 | `DEFER` | Do not adopt. |
| Mastra | TypeScript agent/workflow framework | Apache-2.0 core; `ee/` commercial | TypeScript API | Local Node | Yes | High | Mixed licensing; second runtime | `REFERENCE` | Wrong runtime for Dagsmith core. |
| Temporal | Durable execution with event history | MIT (Python SDK and server) | SDK, gRPC API, CLI | Local server or cloud | Tight (extra daemon + DB) | High | Requires auth/TLS if exposed; operational burden | `DEFER` | Only if long-running distributed workflows appear. |
| Prefect | Python workflow orchestration | Apache-2.0 | Python API, CLI, REST | Local server or cloud | Tight (server + DB) | High | Extra service; no safety boundary | `DEFER` | Duplicates task tracking. |
| Dagster | Asset-oriented orchestration | Apache-2.0 | Python API, UI, CLI | Local server or cloud | Tight (daemon + DB) | High | Heavy stack | `DEFER` | Wrong shape for engineering tasks. |
| Apache Airflow | DAG scheduler | Apache-2.0 | Python API, CLI, REST | Local server stack | No/Tight | High | Scheduler + web + DB; operators run with privileges | `DEFER` | Disproportionate for one user. |
| n8n | Visual workflow automation with AI | Sustainable Use License (fair-code); `ee/` enterprise | Web UI, webhook, CLI, REST | Self-host or cloud | Tight (Node + DB) | High | Not OSI; credential store is a target | `DEFER` | Fair-code plus second runtime. |
| Dify | LLM app / agent / RAG platform | Apache-2.0 | Web UI, HTTP API | Self-host or cloud | No (multi-container) | High | Large attack surface; duplicates knowledge store | `DEFER` | Too heavy; Dagsmith already owns workflow and knowledge. |
| Flowise | Visual LLM app builder | Mixed; root not verified; GitHub NOASSERTION | Web UI, REST | Self-host or cloud | Tight | High | Archived; license unclear | `DEFER` | Do not adopt. |

---

# 3. Category C: Software engineering agents

| Capability / product | Category | License | API / CLI / MCP | Local / cloud | Hardware fit (4 GB VRAM) | Integration complexity | Security notes | Recommendation | Rationale |
|---|---|---|---|---|---|---|---|---|---|
| OpenHands | Autonomous coding agent + SDK | MIT | Web UI, CLI, Python SDK, REST/WebSocket, MCP | Local Docker/remote workspace | Tight with Docker and served models; feasible | High | Docker socket access; confirmation policies and security analyzer; enterprise components commercial | `REFERENCE` | Blueprint for an optional SDLC worker; do not embed into Core. |
| OpenAI Codex CLI | Terminal coding agent | Apache-2.0 | CLI, IDE, MCP, headless | Local, model calls cloud | Yes as client | Low | Local OS sandboxing; Windows sandbox support not verified; alpha numbering | `REFERENCE` | Maintainer tool only; not embedded. |
| Claude Code | Terminal/IDE coding agent | Proprietary, all rights reserved | CLI, IDE, MCP | Local, cloud model | Yes as client | Medium | Closed source; permissions not auditable; subscription cost | `REFERENCE` | Feature comparison only. |
| Cline | VS Code extension + CLI | Apache-2.0 | VS Code, CLI headless, MCP | Local | Yes | Medium | Approval is UX control; repo context sent to model | `REFERENCE` | Possible developer tool, not product component. |
| goose | Rust CLI/desktop agent | Apache-2.0 | CLI, desktop, MCP, ACP in progress | Local | Yes | Medium | MCP extensions inherit server risk | `REFERENCE` | Candidate developer tool. |
| Gemini CLI | Terminal agent | Apache-2.0 | CLI, MCP | Local, cloud model | Yes | Medium | Sandbox on Windows not verified; Google account dependency | `REFERENCE` | No product role. |
| Qwen Code | Terminal agent | Apache-2.0 | CLI, MCP | Local, can use Ollama | Tight for 7B; works with smaller models | Medium | Local models reduce data exposure; model quality limits whole-repo edits | `REFERENCE` | Pairs with local models; quality limits. |
| opencode | Terminal coding agent | MIT | CLI, client/server, MCP | Local | Yes | Medium | Server mode must bind localhost and authenticate | `REFERENCE` | Developer tool option. |
| Kilo Code | VS Code/JetBrains/CLI agent | MIT | IDE, CLI | Local | Yes | Medium | `main` feature freeze; `v2` branch in progress | `REFERENCE` | Transition risk. |
| Aider | Terminal pair programmer | Apache-2.0 | CLI | Local | Yes | Low | No sandbox; sends repo context to model; stalled since May 2026 | `DEFER` | Inactive. |
| Roo Code | VS Code agent | Apache-2.0 | IDE, MCP | Local | Yes | Medium | Inactive since May 2026 | `DEFER` | Do not adopt. |
| Continue | IDE extension + CLI | Apache-2.0 | IDE, CLI | Local | Yes | Medium | Repository read-only since 2026 | `DEFER` | Unmaintained. |
| SWE-agent | Research coding harness | MIT | CLI | Local Docker | Tight | High | Superseded by mini-swe-agent | `DEFER` | Use mini-swe-agent if any. |
| mini-swe-agent | Minimal coding harness | MIT | CLI, Python API | Local | Yes with sandbox | Low | Small and auditable; still needs sandbox and approvals | `REFERENCE` | Safer starting point for a future worker. |
| SWE-bench | Coding benchmark | MIT | CLI, datasets | Local Docker | No/Tight | High | Executes untrusted repository code | `DEFER` | Evaluation, not product. |

---

# 4. Category D: SDLC, CI/CD, quality, packaging and supply chain

## 4.1 CI/CD systems

| Capability / product | Category | License | API / CLI / MCP | Local / cloud | Hardware fit (4 GB VRAM) | Integration complexity | Security notes | Recommendation | Rationale |
|---|---|---|---|---|---|---|---|---|---|
| GitHub Actions | Hosted CI/CD | Proprietary service; `actions/checkout` MIT | Workflow YAML, API, `gh` CLI | Hosted service | n/a (hosted) | Low | Default `GITHUB_TOKEN` permissions; pin third-party actions to SHA; avoid `pull_request_target` misuse; do not self-host runner on workstation | `REUSE` | Repo already on GitHub; standard hosted runners free for public repos (search summary). |
| `act` | Local GitHub Actions runner | MIT | CLI | Local Docker | Yes | Low | Runs untrusted workflow code locally in Docker; fidelity limits | `REFERENCE` | Optional local workflow testing. |
| GitLab CI | CI/CD with `.gitlab-ci.yml` | GitLab CE core MIT; `ee/` commercial; hosted gitlab.com paid for private projects | YAML, runners, API | Self-host or cloud | Self-host: tight | High | Migration from GitHub has no product benefit; runners execute code | `DEFER` | No reason to leave GitHub. |
| Jenkins | Self-hosted CI server | MIT (plugins separately licensed) | Web, CLI, REST, Jenkinsfile | Self-host | Tight (JVM service) | High | Plugin supply chain and patching; Groovy runs privileged | `DEFER` | Heavy for one developer. |
| Woodpecker CI | Lightweight container CI | Apache-2.0 | YAML, web UI, CLI | Self-host with Docker | Yes (light service) | Medium | Self-hosted runner executes repository code | `REFERENCE` | Reasonable only if forge moves to Gitea/Forgejo. |
| Gitea Actions | Self-hosted forge + CI | Gitea MIT | Web, Git, API, Actions-compatible | Self-host | Yes | Medium | Self-hosted forge is credential and availability target | `DEFER` | No forge migration planned. |
| Forgejo | Gitea fork + Actions | GPL-3.0 | Web, Git, API, Actions | Self-host | Yes | Medium | Copyleft; self-hosted service | `DEFER` | Not needed. |
| Dagger | Container pipeline engine | Apache-2.0 | CLI, SDKs | Local Docker or cloud | Yes (Docker) | Medium | New 1.0; Docker dependency; extra abstraction | `DEFER` | CI already covers build/test. |
| Tekton / Argo CD | Kubernetes CI/GitOps | Apache-2.0 (both) | CRDs, CLI | Kubernetes | No | High | Requires cluster and operational security | `DEFER` | No Kubernetes. |

## 4.2 Code quality, tests and release automation

| Capability / product | Category | License | API / CLI / MCP | Local / cloud | Hardware fit (4 GB VRAM) | Integration complexity | Security notes | Recommendation | Rationale |
|---|---|---|---|---|---|---|---|---|---|
| pre-commit | Git hook framework | MIT | CLI | Local | Yes | Low | Hooks run with user privileges; pin repo revisions | `INTEGRATE` | Fast local gate before CI. |
| Ruff | Python lint and format | MIT | CLI, LSP | Local | Yes | Low | Dev-only | `INTEGRATE` | Single fast binary replaces multiple linters. |
| mypy | Python type checker | MIT | CLI, LSP | Local | Yes | Low | Dev-only | `INTEGRATE` | Catches type errors in backend. |
| ESLint | JS/TS lint | MIT | CLI, editor | Local | Yes | Low | Dev-only | `REFERENCE` | TypeScript compiler already checks frontend; add only if rules needed. |
| coverage.py | Python coverage | Apache-2.0 | CLI, API | Local | Yes | Low | Coverage is evidence, not proof | `INTEGRATE` | Gate tests without overclaiming. |
| mutmut | Python mutation testing | BSD-style | CLI | Local | Yes | Low | CPU-heavy on full suite | `REFERENCE` | Run only on safety-critical modules. |
| Hypothesis | Property-based testing | MPL-2.0 | Python API, pytest plugin | Local | Yes | Low | Generated cases can touch filesystem; constrain | `INTEGRATE` | Strong fit for parsers and safety invariants. |
| pytest | Python tests | MIT | CLI, API | Local | Yes | Done | Already installed 9.2.0 | `REUSE` | Baseline. |
| Vitest | Frontend tests | MIT | CLI, API | Local | Yes | Done | Already installed 5.1.2 | `REUSE` | Baseline. |
| Playwright | Browser E2E tests | Apache-2.0 | CLI, Node/Python API | Local | Yes | Medium | Downloads browsers; test profile separation | `DEFER` | Vitest covers current frontend tests. |
| commitlint | Commit message lint | MIT | CLI | Local | Yes | Low | Format only | `REFERENCE` | Use only if Conventional Commits adopted. |
| commitizen | Commit prompt and changelog | MIT | CLI | Local | Yes | Low | Can bump versions; restrict to maintainer | `INTEGRATE` | Helps enforce changelog style. |
| semantic-release | Automated release | MIT | CLI, Node | Node CI | n/a | Medium | Needs write token; restrict job and branch | `DEFER` | Manual semver fine for one maintainer. |
| release-please | Release PR automation | Apache-2.0 | GitHub Action, CLI | Hosted CI | n/a | Medium | Needs write permissions | `DEFER` | Same reason. |
| Changesets | Monorepo versioning | MIT | CLI | Local | Yes | Medium | Not needed for single package | `DEFER` | Wrong tool. |
| git-cliff | Changelog generator | MIT OR Apache-2.0 | CLI | Local | Yes | Low | Reads git history only | `REFERENCE` | Hand-written changelog is adequate. |
| uv | Python project/package manager | Apache-2.0 | CLI | Local | Yes | Low | Lockfile and index are supply-chain inputs | `INTEGRATE` | Reproducible installs and faster CI. |
| Hatch | Python build/env manager | MIT | CLI | Local | Yes | Low | Overlaps with uv | `REFERENCE` | Do not adopt both. |
| CodeQL | Semantic code scanning | Proprietary service; terms not re-read | GitHub Action, CLI | Hosted/self-run on runner | n/a | Low | Free for public repos; private needs GitHub Code Security (paid) | `REUSE` | Free on this public repo; complements Ruff. |
| Semgrep OSS | Static analysis | LGPL-2.1 | CLI, CI | Local | Yes | Medium | LGPL engine; cloud upload optional; rule licenses vary | `REFERENCE` | Fallback if CodeQL becomes unavailable. |
| Bandit | Python security linter | Apache-2.0 | CLI | Local | Yes | Low | Rule-based; false positives | `REFERENCE` | Optional alongside Ruff security rules. |
| SonarQube Community Build | Code quality server | LGPL-3.0 (LICENSE.txt verified; edition terms not reviewed) | Server, scanners, CI | Self-host | Tight (JVM + DB) | High | Server and DB to operate; source uploaded | `DEFER` | Overkill for one repository. |

## 4.3 Secrets, dependencies, SBOM, provenance and packaging

| Capability / product | Category | License | API / CLI / MCP | Local / cloud | Hardware fit (4 GB VRAM) | Integration complexity | Security notes | Recommendation | Rationale |
|---|---|---|---|---|---|---|---|---|---|
| Dependabot | Dependency updates | Proprietary GitHub service | GitHub config, PRs | Hosted | n/a | Low | PRs are code changes; require review and CI | `REUSE` | Native to GitHub; covers pip, npm, actions, docker. |
| Renovate | Dependency updates | AGPL-3.0 | Config, bot PRs | Self-host or Mend cloud | Yes if self-host | Medium | AGPL; self-hosted bot needs repo tokens | `DEFER` | Dependabot covers need; license friction. |
| gitleaks | Secret scanning | MIT | CLI, pre-commit | Local/CI | Yes | Low | History scan finds already-leaked secrets; rotate on finding; only security patches now | `INTEGRATE` | Low effort, direct risk reduction. |
| detect-secrets | Secret scanning | Apache-2.0 | CLI | Local/CI | Yes | Low | Slow cadence (last release May 2024) | `REFERENCE` | gitleaks is preferred. |
| TruffleHog | Secret scanning with verification | AGPL-3.0 | CLI, Go library | Local/CI | Yes | Medium | AGPL; network verification may contact providers | `DEFER` | Avoid in-product integration. |
| pip-audit | Python vulnerability audit | Apache-2.0 | CLI | Local/CI | Yes | Low | Queries external vulnerability data; network needed in CI | `INTEGRATE` | Directly checks backend requirements. |
| OSV-Scanner | Multi-ecosystem vulnerability scan | Apache-2.0 | CLI | Local/CI | Yes | Low | Queries OSV; lockfile coverage varies | `INTEGRATE` | Optional cross-ecosystem check. |
| npm audit | Frontend dependency audit | npm CLI license (not verified) | CLI | Local/CI | Yes | Low | Sends package metadata to registry for advisories | `REUSE` | Built into npm; quick add. |
| Syft | SBOM generation | Apache-2.0 | CLI, Go library | Local/CI | Yes | Low | SBOM may expose internal paths; store as release artifact | `INTEGRATE` | Useful at first signed release. |
| CycloneDX Python | SBOM generation | Apache-2.0 | CLI, Python API | Local/CI | Yes | Low | Validate schema; pin version | `INTEGRATE` | Alternative to Syft for Python. |
| Trivy | Vulnerability/misconfiguration scanner | Apache-2.0 | CLI | Local/CI | Yes | Low | Needs vulnerability DB updates | `DEFER` | No images shipped; pip-audit and OSV cover code deps. |
| OpenSSF Scorecard | Repository posture checks | Apache-2.0 | CLI, GitHub Action | Hosted/CI | n/a | Low | Needs GitHub token | `REFERENCE` | Useful after CI and branch protection exist. |
| SLSA | Supply-chain levels specification | Community Specification License 1.0 | Spec | n/a | n/a | High | Process requirement, not a scanner | `REFERENCE` | Guide for release provenance later. |
| cosign / Sigstore | Artifact signing | Apache-2.0 | CLI, library | Local/CI | Yes | Medium | Keyless mode needs OIDC and transparency log | `DEFER` | Add after installer and release pipeline exist. |
| in-toto | Supply-chain attestations | Apache-2.0 | Python/Go tooling | Local/CI | Yes | High | Pre-1.0 tooling | `DEFER` | Too much for current stage. |
| zizmor | GitHub Actions security audit | MIT | CLI | Local/CI | Yes | Low | Audits workflows only | `INTEGRATE` | Enforces safe workflow patterns and pinned actions. |
| actionlint | GitHub Actions linter | MIT | CLI | Local/CI | Yes | Low | Static only | `INTEGRATE` | Catches workflow expression and syntax errors. |
| Velopack | Windows installer and delta updates | MIT | CLI, SDK | Local build | Yes | Medium | Update feed must be signed and authenticated; auto-update is code execution | `INTEGRATE` | Clean fit for Windows desktop packaging later. |
| Inno Setup | Windows installer compiler | Free source-available license, not OSI | Script compiler | Local Windows build | Yes | Low | Installer runs elevated; sign it; attribution conditions | `REFERENCE` | Simpler installer path if auto-update is not needed. |
| PyInstaller | Freeze Python to executable | GPL-2.0-or-later with bootloader exception | CLI | Local build | Yes | Medium | GPL license reading; antivirus false positives | `DEFER` | Not needed if backend stays a service. |
| Briefcase | Cross-platform packaging | BSD-3 | CLI | Local build | Yes | Medium | Downloads platform tools | `REFERENCE` | Extra tooling layer. |
| WiX Toolset | Windows Installer authoring | GitHub NOASSERTION; not verified | CLI, .NET | Local build | Yes | Medium | License unverified | `DEFER` | License needs checking. |

---

# 5. Category E: AI runtime, knowledge, documents and voice

| Capability / product | Category | License | API / CLI / MCP | Local / cloud | Hardware fit (4 GB VRAM) | Integration complexity | Security notes | Recommendation | Rationale |
|---|---|---|---|---|---|---|---|---|---|
| Ollama | Local LLM server | MIT | HTTP API, CLI | Local | Tight for 7B Q4; 3-4B fits better | Done | Model downloads are supply-chain events; pin digests; check bind address | `REUSE` | Already the local runtime. Add smaller models for routing and evals. |
| llama.cpp | LLM inference | MIT | CLI, server, library | Local | Tight for 7B; smaller models fit | Low | Untrusted GGUF parsing | `REFERENCE` | No direct integration needed. |
| vLLM | GPU inference server | Apache-2.0 | HTTP API, CLI | Local Linux/CUDA | No | High | Multi-user serving needs auth | `DEFER` | Wrong hardware and workload. |
| LiteLLM | Unified LLM proxy | MIT core; `enterprise/` commercial | HTTP API, Python SDK | Local or cloud | Yes | Medium | Proxy holds provider keys; mixed license | `REFERENCE` | Dagsmith's one provider module covers need. |
| Open WebUI | Chat UI | Custom Open WebUI License; not OSI | Web UI, HTTP API | Self-host | Tight | Medium | Custom license; user accounts | `REFERENCE` | Dagsmith has its own UI. |
| sqlite-vec | SQLite vector extension | Apache-2.0 | SQL, Python binding | Local | Yes | Low | Pre-1.0 alpha; native extension loads into process | `DEFER` | Only if semantic recall becomes necessary. |
| Qdrant | Vector database | Apache-2.0 | HTTP/gRPC, SDKs | Local server or cloud | Tight (extra service) | High | Separate service and data store | `DEFER` | D7 stands. |
| Chroma | Embedded/server vector DB | Apache-2.0 | Python/JS API | Local | Yes (embedded) | Medium | Extra dependency and data directory | `DEFER` | No need yet. |
| RAGFlow | RAG platform | Apache-2.0 | Web UI, API | Self-host | No | High | Complex stack; document upload | `DEFER` | Too heavy. |
| pgvector | Postgres vector extension | PostgreSQL License | SQL | Local Postgres | Yes if Postgres exists | High | Dagsmith uses SQLite | `REFERENCE` | Not applicable. |
| FAISS | Similarity search library | MIT | Python/C++ API | Local | Yes | Medium | Not needed for one library | `REFERENCE` | - |
| sentence-transformers | Embedding models | Apache-2.0 | Python API | Local | Yes (CPU small models) | Medium | Model downloads; pin hashes | `REFERENCE` | Only with a vector strategy. |
| Docling | PDF/office conversion with ML models | MIT | Python API, CLI | Local | No/Tight (Torch models, RAM) | High | Complex untrusted files; model downloads | `DEFER` | pypdf plus Tesseract covers current text/scan needs. |
| Marker | PDF/office conversion | Apache-2.0 | Python API, CLI | Local | No/Tight (ML models) | High | Model downloads; untrusted files | `DEFER` | Same. |
| MinerU | PDF/office parsing | Apache-2.0 plus additional terms | CLI, Python API | Local | No/Tight | High | Additional terms; heavy models | `DEFER` | Same. |
| Unstructured | Document partitioning | Apache-2.0 | Python API, CLI | Local | Yes for basic formats | Medium | Untrusted files; optional services | `REFERENCE` | MarkItDown or existing pypdf may suffice. |
| MarkItDown | Convert formats to Markdown | MIT | Python API, CLI | Local | Yes | Low | README warns it performs I/O with process privileges; sandbox untrusted files | `REFERENCE` | Light option for DOCX/XLSX later; sandbox only. |
| Tesseract | OCR | Apache-2.0 | CLI, library | Local | Yes (CPU) | Low | OCR text must be a separate evidence class from verbatim quotes | `INTEGRATE` | Closes OCR gap with minimal footprint. |
| PaddleOCR | Deep-learning OCR | Apache-2.0 | Python API, CLI | Local | Tight | High | Model downloads; heavier runtime | `DEFER` | Tesseract is enough first. |
| faster-whisper | Speech-to-text | MIT | Python API | Local | Yes (`base`/`small` int8; estimate) | Low | Pin model revision and SHA-256; audio stays local | `INTEGRATE` | Closes L33 STT gap. |
| whisper.cpp | C/C++ speech-to-text | MIT | CLI, library, server | Local | Yes (CPU) | Low | Model download; pin hash | `REFERENCE` | Fallback if CTranslate2 wheels misbehave. |
| Kokoro | 82M TTS model and reference code | Apache-2.0 | Python API | Local | Yes | Done | Model weights exposure and account security risk | `REUSE` | Already used; pin revision and hashes. |
| Kokoro-FastAPI | OpenAI-compatible TTS server | Apache-2.0 | HTTP API, Docker | Local | Yes | Done/Low | README documents Nov 2026 Hugging Face takeover demonstration; hard-coded hash checks; pin image digest | `REUSE` | Keep one TTS; adopt hash verification and digest pinning. |
| Silero VAD | Voice activity detection | MIT | Python API | Local | Yes | Low | Local audio only | `INTEGRATE` | Small component for push-to-talk/STT pipeline. |
| Piper (`piper1-gpl`) | Local neural TTS | GPL-3.0 | CLI, HTTP, Python | Local | Yes | Medium | GPL-3.0 separate process only | `REFERENCE` | Do not embed; no second TTS needed. |
| Coqui TTS | Research TTS | MPL-2.0 | Python API, CLI | Local | Tight | Medium | Inactive since February 2024 | `DEFER` | Unmaintained. |
| GPT Researcher | Automated web research | Apache-2.0 | Python API, CLI | Local + web | Yes | High | Web prompt injection; network egress; runner has no network policy (L5) | `DEFER` | Needs network controls first. |
| PaperQA2 | Scientific RAG with citations | Apache-2.0 | Python API, CLI | Local + model calls | Tight | High | Retrieved text untrusted; embedding/model downloads | `REFERENCE` | Citation discipline is good reference. |
| STORM | Article-generation research system | MIT | Python API | Local + web | Yes | High | Stale since 2025 | `DEFER` | Do not adopt. |
| Firecrawl | Web scraping API | AGPL-3.0 | REST API, SDK | Self-host or cloud | Self-host: tight | High | AGPL; cloud URL exposure; injected content | `DEFER` | License and network risk. |
| Crawl4AI | Headless-browser scraping | Apache-2.0 | Python API, CLI | Local | Tight (Chromium) | High | SSRF, network egress, prompt injection | `DEFER` | Not until a network policy exists. |
| Ultralytics YOLO | Vision detection/segmentation | AGPL-3.0 | Python API, CLI | Local | Yes (small models) | Medium | AGPL; model downloads | `DEFER` | Avoid embedding unless commercial license obtained. |
| GroundingDINO | Open-set detection | Apache-2.0 | Python API | Local | Tight | High | Stale since August 2024 | `DEFER` | Not maintained. |

---

# 6. Category F: Security, governance, sandboxing and reproducibility

| Capability / product | Category | License | API / CLI / MCP | Local / cloud | Hardware fit (4 GB VRAM) | Integration complexity | Security notes | Recommendation | Rationale |
|---|---|---|---|---|---|---|---|---|---|
| Dagsmith safety runner and code-defined permissions (current) | Tool execution and permissions | n/a (own code) | Internal API | Local | Yes | Done | One runner; no shell; job object limits; sandbox for code; permissions in code | `REUSE` | Strongest default for single-user local lab; keep. |
| OPA | Policy-as-code engine | Apache-2.0 | CLI, Go library, REST | Local | Yes | Medium | Policy files are code; second runtime | `DEFER` | Not needed until policies multiply or multiple users exist. |
| Cedar | Policy language and authorizer | Apache-2.0 | Libraries, CLI | Local | Yes | High | Formal policy model; integration work | `REFERENCE` | Good model; too much for now. |
| Casbin | Authorization library | Apache-2.0 | Library | Local | Yes | Medium | Built for multi-user RBAC/ABAC | `DEFER` | Dagsmith has no user table yet. |
| Microsoft Agent Governance Toolkit | Governance SDK | MIT | Python SDK, CLI | Local | Yes | Medium | Vendor claims; adds a trust layer beside code-defined safety | `REFERENCE` | Use OWASP Agentic Top 10 mapping as checklist. |
| Presidio | PII detection/redaction | MIT | Python API, Docker | Local | Yes | Low | spaCy models; local processing | `REFERENCE` | Useful if cloud calls require redaction. |
| Docker sandbox (current) | Code isolation | Docker Engine Apache-2.0 (not re-verified today) | CLI/API | Local | Yes | Done | Shares WSL2 Linux kernel (L52); no network, read-only, limits | `REUSE` | Already tested. Cap WSL2 memory in `.wslconfig`. |
| gVisor | User-space container sandbox | Apache-2.0 | `runsc` runtime | Linux only | n/a on Windows | High | Stronger isolation than runc; needs Linux VM | `DEFER` | Not deployable natively here. |
| Firecracker | MicroVM isolation | Apache-2.0 | API, CLI | Linux/KVM only | n/a | High | Strong isolation; needs Linux/KVM | `DEFER` | Not available on Windows. |
| E2B | Cloud/code sandboxes | Apache-2.0 | Python/JS SDK, API | Cloud or self-host Linux | n/a (cloud) | High | Code leaves machine in cloud mode; self-host on Firecracker/K8s | `DEFER` | Cloud exposure and heavy self-host. |
| Daytona | Dev sandbox manager | **No license file** | CLI, API | Local | n/a | n/a | Unmaintained since June 2026; no license | `DEFER` | Do not adopt. |
| OpenHands confirmation policies | Risk-tiered approvals | Part of OpenHands (MIT) | SDK/config | Local | Tight | Medium | Confirmation policy plus security analyzer | `REFERENCE` | Borrow risk-tier model for future side-effect tools. |
| Langfuse | LLM observability | MIT except `ee/` commercial | Web UI, SDKs, OTLP | Self-host | No/Tight (ClickHouse stack) | High | Traces contain sensitive prompts and results | `DEFER` | Existing audit and usage tables are enough. |
| promptfoo | Prompt evals and red-team | MIT-style permissive | CLI, Node API, CI | Local | Yes | Low | Adversarial probes; keep results private | `INTEGRATE` | Regression tests for injection resistance and tool policy. |
| garak | LLM vulnerability scanner | Apache-2.0 | CLI, Python API | Local | Yes | Medium | Generates adversarial prompts; run offline against local model | `REFERENCE` | Periodic red-team runs. |
| PyRIT | Risk identification toolkit | MIT | Python API | Local | Yes | Medium | Last commit March 2026; mirror status not verified | `REFERENCE` | Lower priority. |
| LLM Guard | Input/output scanners | MIT | Python API | Local | Yes | Medium | Archived | `DEFER` | Do not adopt. |
| PurpleLlama | Safety classifiers/benchmarks | Llama 3.2 Community License (not OSI) | Python API | Local | Tight for models | Medium | Acceptable-use and redistribution terms | `REFERENCE` | Do not bundle. |
| NeMo Guardrails | Runtime guardrail DSL | Apache-2.0 | Python API, CLI | Local | Yes | Medium | Another policy layer; may call models | `REFERENCE` | Dagsmith policy is code. |
| Guardrails AI | Output validation framework | Apache-2.0 | Python API, CLI | Local | Yes | Low | Validation only, not sandbox | `REFERENCE` | Existing Pydantic validation covers most. |
| Snyk Agent Scan (mcp-scan) | MCP/agent security scanner | Apache-2.0 | CLI; no npm package per README | Local | Yes | Low | Scans untrusted server definitions; review findings | `REFERENCE` | Required before any MCP server is admitted. |
| MCP specification and security guidance | Protocol standard | MIT through earlier releases; Apache-2.0 from 2026-07-28 | Spec | n/a | n/a | Low (read) | OAuth 2.1 for HTTP, audience-bound tokens, no token passthrough; tool descriptions and results untrusted | `REFERENCE` | Basis for a written Dagsmith MCP admission policy. |
| DVC | Data/model versioning | Apache-2.0 | CLI, Python API | Local | Yes | Medium | Remote storage credentials | `REFERENCE` | Artifacts and git already versioned. |
| Nix | Reproducible package builds | LGPL-2.1 | CLI, language | Linux/WSL | Tight | High | Windows support weak | `DEFER` | Not worth the setup cost. |
| uv lockfile / pinned requirements | Reproducibility | Apache-2.0 | CLI | Local | Yes | Low | Lockfile is supply-chain input; review updates | `INTEGRATE` | High value; needed for reproducible Python. |
| Model and container hash pinning | Model supply chain | n/a (practice) | Scripts, Docker digest | Local | Yes | Low | Prevents silent model swap; Nov 2026 Kokoro incident shows risk | `BUILD` | Small scripts and documented digests. |

---

# 7. BUILD candidates and in-product Dagsmith SDLC subsystem

The brief asks for a recommendation classification for each capability. These are capabilities Dagsmith should own rather than buy.

| Capability / product | Category | License | API / CLI / MCP | Local / cloud | Hardware fit (4 GB VRAM) | Integration complexity | Security notes | Recommendation | Rationale |
|---|---|---|---|---|---|---|---|---|---|
| Dagsmith SDLC subsystem: change requests, verification records, release records, rule-based gates | SDLC inside product | n/a (own code) | Internal API; no shell | Local | Yes | Medium | Reuses artifact/decision/audit models; merge remains a human decision; agent cannot approve | `BUILD` | Fills the structural gap: no change-request to verification to release flow exists today. Keep it thin and rule-based. |
| Requirement-to-test links and stable requirement keys | SDLC traceability | n/a | Internal | Local | Yes | Low | Fixes L66 word-matching weakness; no new security surface | `BUILD` | Gate rules need deterministic links, not semantic guesses. |
| Reproducible environment and provenance extension (`made_with` with commit SHA, tool versions, model IDs) | Reproducibility | n/a | Internal | Local | Yes | Low | Records evidence; do not store secrets | `BUILD` | Extends existing artifact provenance instead of adding a service. |
| MCP admission policy and tool consent | Governance | n/a (policy document) | n/a | Local | n/a | Low | Allowlist, pinned commands, per-server credentials, no token passthrough, tool-result text untrusted, consent per tool hash | `BUILD` | Prerequisite before using any MCP server. |
| Prompt-injection regression suite using promptfoo | AI security testing | n/a harness; promptfoo MIT-style | CLI/CI | Local/CI | Yes | Low | Tests existing controls; do not treat pass as proof | `INTEGRATE` | Cheap, repeatable evidence that untrusted text cannot approve or start hardware. |
| Repository license, `SECURITY.md`, `CONTRIBUTING.md` | Repository governance | n/a | GitHub files | Local | n/a | Low | Public repo currently has no license; default is all rights reserved | `BUILD` | Required before distributing builds or accepting contributions. |
| CI workflows and branch/tag policy | Repository gate | n/a (config) on GitHub Actions service | YAML | Hosted | n/a | Low | Pin actions, least-privilege `GITHUB_TOKEN`, no self-hosted runner | `BUILD` | Configuration work that activates reused services. |
| OCR evidence class and rate-limit policy | Knowledge integrity | n/a | Internal | Local | Yes | Low | OCR text must not be presented as verbatim PDF quote | `BUILD` | Preserves quote-checking guarantee after Tesseract is added. |
| Installer/update channel | Distribution | n/a; Velopack MIT / Inno free | Local build | Local | Yes | Medium | Sign artifacts; verify update signatures | `INTEGRATE` | Phase 10 gap; integrate packaging tool rather than write one. |

---

# 8. Decision summary

## 8.1 Recommended now (next two weeks)

| Action | Class | Why |
|---|---|---|
| Add repository license, SECURITY.md, CONTRIBUTING.md | `BUILD` | Public repo with no license is "all rights reserved"; blocks clean reuse and contribution. |
| GitHub Actions CI on Ubuntu and Windows | `REUSE` | Free for public repo (search summary); no new infrastructure; matches Windows-specific backend tests. |
| pre-commit, Ruff, mypy, gitleaks, pip-audit, zizmor, actionlint | `INTEGRATE` | Low effort, permissive licenses, measurable risk reduction. |
| Dependabot and CodeQL | `REUSE` | Native GitHub; permissive alternatives are AGPL (Renovate) or run as dev tool only (Semgrep LGPL). |
| uv lockfile and pinning | `INTEGRATE` | Reproducible installs for CI and releases. |
| Prompt-injection regression tests | `INTEGRATE` (promptfoo) + `BUILD` harness | Tests safety claims with adversarial documents and tool results. |
| License, CI, branch protection, tag v0.5.0 | `BUILD` | Establishes release baseline. |

## 8.2 Next (one to two months)

| Action | Class | Why |
|---|---|---|
| Thin SDLC subsystem (change request, verification, release, gate rules) | `BUILD` | Highest-value product gap. Use existing artifact, decision and audit tables; no new service. |
| Tesseract OCR with separate evidence class | `INTEGRATE` + `BUILD` | Closes scanned-datasheet gap (L10/L35) without ML runtime. |
| faster-whisper and Silero VAD | `INTEGRATE` | Closes STT gap (L33); fits 4 GB VRAM in `base`/`small` int8. |
| Pin Kokoro image digest and model hashes | `BUILD` | Concrete supply-chain risk exposed by Nov 2026 account-takeover demonstration. |
| Validate LTspice/QSPICE on known circuits | `INTEGRATE` | Existing adapters are experimental only; QSPICE is the smaller Windows install. |
| kicad-happy spike | `INTEGRATE` | Independent deterministic review, MIT and light. |
| Installer via Velopack or Inno Setup | `INTEGRATE` | Phase 10 gap; both permissive or free source-available. |

## 8.3 Do not adopt now

| Option | Reason |
|---|---|
| Replacing Core with LangGraph, CrewAI, AG2, MAF, OpenAI Agents SDK, Temporal | Dagsmith Core already covers durable tasks, approvals, retries and audit; replacement is out of scope and adds dependencies. |
| n8n, Dify, Flowise, Open WebUI, RAGFlow, Langfuse, Qdrant, Chroma, LlamaIndex | Duplicate knowledge/agent layers; heavy services; license or archived concerns. |
| Jenkins, GitLab CI, Gitea/Forgejo, Woodpecker, Dagger, Tekton/Argo CD | No forge migration and no infrastructure need; GitHub Actions fits the existing repo. |
| vLLM, Docling, Marker, MinerU, PaddleOCR, Blender, ROS 2, Gazebo, OpenFOAM | Heavy GPU/RAM or Windows friction; not needed by current projects. |
| QSPICE/LTspice until license read and real circuits validated | Adapters only saw stand-in files; licenses not verified from primary text. |
| Wokwi CLI default integration | Cloud firmware upload, token management, experimental MCP; opt-in only with approval. |
| Renovate, TruffleHog, Firecrawl, Ultralytics, Piper embedding | AGPL/GPL restrictions; permissive alternatives exist or need is absent. |
| AutoGen, Flowise, Continue, Roo Code, MetaGPT, LLM Guard, Coqui TTS, SimulIDE, atopile, `contextform/freecad-mcp`, Daytona | Archived, stale, superseded or unlicensed. |
| OPA, Cedar, Casbin, OPA-style policy engines, Agent Governance Toolkit | Editable policy layers are not needed for one user; code-reviewed safety is stronger now. |

## 8.4 Conditions before adopting higher-risk items

- **QSPICE, LTspice:** read license from vendor primary page; confirm automation and redistribution rights; run known circuits against formulas before raising registry state.
- **Wokwi CLI:** explicit per-run approval because firmware leaves the machine; key in Windows keychain; pin CLI version; treat MCP as experimental.
- **MCP servers (KiCad/FreeCAD/Blender or others):** written admission policy, pinned command/version, no shared tokens, no token passthrough, sandboxed stdio where possible, tool results treated as untrusted data, scan before use.
- **Autonomous coding worker (OpenHands or smaller agent):** only as an adapter behind a worktree/container, with explicit confirmation policy, hourly/cost caps, diff review and human-approved merge.
- **Any AGPL or GPL tool:** separate process or separate installed program; no bundling into Dagsmith installer; legal review before redistribution.

---

# 9. Sources checked (accessed 2026-12-30)

## 9.1 Dagsmith repository

- Local repository files read: `README.md`, `docs/ARCHITECTURE.md`, `docs/DATABASE_DESIGN.md`, `docs/SAFETY_AND_SECURITY.md`, `docs/LIMITATIONS_REGISTER.md`, `docs/IMPLEMENTATION_ROADMAP.md`, `docs/TOOL_INTEGRATIONS.md`, `docs/electronics/EDA_TOOL_REGISTRY.md`, `docs/CHANGELOG.md`, `backend/requirements.txt`, `backend/requirements-tools.txt`, `frontend/package.json`, `backend/dagsmith/knowledge.py`, repository tree.
- GitHub REST: `https://api.github.com/repos/marianodags/dagsmith` (public, license null, pushed 2026-12-30).

## 9.2 GitHub license and activity sources

License text: `https://raw.githubusercontent.com/<owner>/<repo>/HEAD/<license-file>`; activity: `https://github.com/<owner>/<repo>/releases.atom` and `https://github.com/<owner>/<repo>/commits.atom`; metadata: `https://api.github.com/repos/<owner>/<repo>`.

- Orchestration: `https://github.com/langchain-ai/langgraph`, `https://github.com/crewAIInc/crewAI`, `https://github.com/ag2ai/ag2`, `https://github.com/microsoft/autogen`, `https://github.com/microsoft/agent-framework`, `https://github.com/microsoft/semantic-kernel`, `https://github.com/openai/openai-agents-python`, `https://github.com/google/adk-python`, `https://github.com/pydantic/pydantic-ai`, `https://github.com/run-llama/llama_index`, `https://github.com/huggingface/smolagents`, `https://github.com/FoundationAgents/MetaGPT`, `https://github.com/mastra-ai/mastra`, `https://github.com/temporalio/sdk-python`, `https://github.com/PrefectHQ/prefect`, `https://github.com/dagster-io/dagster`, `https://github.com/apache/airflow`, `https://github.com/n8n-io/n8n`, `https://github.com/langgenius/dify`, `https://github.com/FlowiseAI/Flowise`.
- Coding agents: `https://github.com/OpenHands/OpenHands`, `https://github.com/openai/codex`, `https://github.com/anthropics/claude-code`, `https://github.com/cline/cline`, `https://github.com/block/goose`, `https://github.com/google-gemini/gemini-cli`, `https://github.com/QwenLM/qwen-code`, `https://github.com/sst/opencode`, `https://github.com/Kilo-Org/kilocode`, `https://github.com/Aider-AI/aider`, `https://github.com/RooCodeInc/Roo-Code`, `https://github.com/continuedev/continue`, `https://github.com/SWE-agent/SWE-agent`, `https://github.com/SWE-agent/mini-swe-agent`, `https://github.com/SWE-bench/SWE-bench`.
- CI/CD and quality: `https://github.com/actions/checkout`, `https://github.com/nektos/act`, `https://github.com/dagger/dagger`, `https://github.com/jenkinsci/jenkins`, `https://github.com/woodpecker-ci/woodpecker`, `https://github.com/go-gitea/gitea`, `https://codeberg.org/forgejo/forgejo`, `https://github.com/gitlabhq/gitlabhq`, `https://github.com/pre-commit/pre-commit`, `https://github.com/astral-sh/ruff`, `https://github.com/python/mypy`, `https://github.com/eslint/eslint`, `https://github.com/nedbat/coverage.py`, `https://github.com/boxed/mutmut`, `https://github.com/HypothesisWorks/hypothesis`, `https://github.com/microsoft/playwright`, `https://github.com/pytest-dev/pytest`, `https://github.com/vitest-dev/vitest`, `https://github.com/conventional-changelog/commitlint`, `https://github.com/commitizen-tools/commitizen`, `https://github.com/semantic-release/semantic-release`, `https://github.com/googleapis/release-please`, `https://github.com/changesets/changesets`, `https://github.com/orhun/git-cliff`, `https://github.com/astral-sh/uv`, `https://github.com/pypa/hatch`, `https://github.com/gitleaks/gitleaks`, `https://github.com/Yelp/detect-secrets`, `https://github.com/trufflesecurity/trufflehog`, `https://github.com/pypa/pip-audit`, `https://github.com/google/osv-scanner`, `https://github.com/anchore/syft`, `https://github.com/aquasecurity/trivy`, `https://github.com/CycloneDX/cyclonedx-python`, `https://github.com/ossf/scorecard`, `https://github.com/sigstore/cosign`, `https://github.com/in-toto/in-toto`, `https://github.com/zizmorcore/zizmor`, `https://github.com/rhysd/actionlint`, `https://github.com/renovatebot/renovate`, `https://github.com/semgrep/semgrep`, `https://github.com/PyCQA/bandit`, `https://github.com/SonarSource/sonarqube`, `https://github.com/velopack/velopack`, `https://github.com/pyinstaller/pyinstaller`, `https://github.com/beeware/briefcase`, `https://github.com/jrsoftware/issrc`, `https://github.com/wixtoolset/wix`. SLSA: `https://slsa.dev/spec/v1.2/`.
- Engineering tools: `https://github.com/KiCad/kicad-source-mirror`, `https://github.com/ra3xdh/qucs_s`, `https://github.com/pfalstad/circuitjs1`, `https://github.com/SimulIDE/SimulIDE`, `https://github.com/wokwi/wokwi-cli`, `https://github.com/tscircuit/tscircuit`, `https://github.com/atopile/atopile`, `https://github.com/devbisme/skidl`, `https://github.com/aklofas/kicad-happy`, `https://github.com/blwfish/kicad-mcp`, `https://github.com/mixelpixx/KiCad-MCP-Server`, `https://github.com/lamaalrajih/kicad-mcp`, `https://github.com/neka-nat/freecad-mcp`, `https://github.com/contextform/freecad-mcp`, `https://github.com/ahujasid/blender-mcp`, `https://github.com/CadQuery/cadquery`, `https://github.com/gumyr/build123d`, `https://github.com/openscad/openscad`, `https://github.com/FreeCAD/FreeCAD`, `https://github.com/blender/blender`, `https://github.com/ros2/ros2`, `https://github.com/gazebosim/gz-sim`, `https://github.com/google-deepmind/mujoco`, `https://github.com/OpenFOAM/OpenFOAM-dev`, `https://github.com/platformio/platformio-core`, `https://github.com/arduino/arduino-cli`, `https://github.com/opencv/opencv`.
- AI, knowledge and voice: `https://github.com/ollama/ollama`, `https://github.com/ggml-org/llama.cpp`, `https://github.com/vllm-project/vllm`, `https://github.com/BerriAI/litellm`, `https://github.com/open-webui/open-webui`, `https://github.com/asg017/sqlite-vec`, `https://github.com/qdrant/qdrant`, `https://github.com/chroma-core/chroma`, `https://github.com/infiniflow/ragflow`, `https://github.com/pgvector/pgvector`, `https://github.com/facebookresearch/faiss`, `https://github.com/UKPLab/sentence-transformers`, `https://github.com/docling-project/docling`, `https://github.com/datalab-to/marker`, `https://github.com/opendatalab/MinerU`, `https://github.com/Unstructured-IO/unstructured`, `https://github.com/microsoft/markitdown`, `https://github.com/tesseract-ocr/tesseract`, `https://github.com/PaddlePaddle/PaddleOCR`, `https://github.com/SYSTRAN/faster-whisper`, `https://github.com/ggml-org/whisper.cpp`, `https://github.com/hexgrad/kokoro`, `https://github.com/remsky/Kokoro-FastAPI`, `https://github.com/snakers4/silero-vad`, `https://github.com/OHF-Voice/piper1-gpl`, `https://github.com/rhasspy/piper`, `https://github.com/coqui-ai/TTS`, `https://github.com/assafelovic/gpt-researcher`, `https://github.com/Future-House/paper-qa`, `https://github.com/stanford-oval/storm`, `https://github.com/firecrawl/firecrawl`, `https://github.com/unclecode/crawl4ai`, `https://github.com/ultralytics/ultralytics`, `https://github.com/IDEA-Research/GroundingDINO`.
- Security and governance: `https://github.com/open-policy-agent/opa`, `https://github.com/cedar-policy/cedar`, `https://github.com/casbin/casbin`, `https://github.com/microsoft/agent-governance-toolkit`, `https://github.com/microsoft/presidio`, `https://github.com/google/gvisor`, `https://github.com/firecracker-microvm/firecracker`, `https://github.com/e2b-dev/E2B`, `https://github.com/daytonaio/daytona`, `https://github.com/langfuse/langfuse`, `https://github.com/promptfoo/promptfoo`, `https://github.com/NVIDIA/garak`, `https://github.com/Azure/PyRIT`, `https://github.com/protectai/llm-guard`, `https://github.com/meta-llama/PurpleLlama`, `https://github.com/NVIDIA/NeMo-Guardrails`, `https://github.com/guardrails-ai/guardrails`, `https://github.com/invariantlabs-ai/mcp-scan`, `https://github.com/modelcontextprotocol/modelcontextprotocol`, `https://github.com/iterative/dvc`, `https://github.com/NixOS/nix`.
- Process frameworks: `https://github.com/github/spec-kit`, `https://github.com/bmad-code-org/BMAD-METHOD`, `https://github.com/Fission-AI/OpenSpec`, `https://github.com/buildermethods/agent-os`.

## 9.3 Official documentation and vendor sources

- OpenHands security: `https://docs.openhands.dev/sdk/guides/security.md`
- LangGraph interrupts: `https://docs.langchain.com/oss/python/langgraph/interrupts`
- OpenAI Agents SDK HITL: `https://openai.github.io/openai-agents-python/human_in_the_loop/`
- Pydantic AI deferred tools: `https://ai.pydantic.dev/deferred-tools/`
- Microsoft Agent Framework: `https://learn.microsoft.com/en-us/agent-framework/overview/agent-framework-overview`
- MCP authorization: `https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization`
- MCP security considerations: `https://modelcontextprotocol.io/specification/draft/basic/authorization/security-considerations`
- OWASP MCP Security Cheat Sheet: `https://cheatsheetseries.owasp.org/cheatsheets/MCP_Security_Cheat_Sheet.html`
- GitHub CodeQL action: `https://github.com/github/codeql-action`
- Kokoro-FastAPI README (Nov 2026 model takeover note): `https://github.com/remsky/Kokoro-FastAPI`
- Wokwi CI CLI and getting started (search summary): `https://docs.wokwi.com/wokwi-ci/cli-usage`, `https://docs.wokwi.com/wokwi-ci/getting-started`
- Wokwi pricing and license (search summary): `https://wokwi.com/pricing`, `https://wokwi.com/license`
- Vendor pages for CircuitLab, EveryCircuit, QSPICE/LTspice, Proteus, TINA-TI, AllSpice, Circuit Mind, CELUS, Flux, JITX, Quilter, Zoo: read via search-result summaries only; primary pages not opened. Terms and pricing for those products are **not verified**.

## 9.4 Items not verified

- QSPICE and LTspice current license clauses; TINA-TI, Proteus, CRUMB, Tinkercad, EveryCircuit and CircuitLab terms; Altium license.
- Xyce license from a primary Sandia source; ROS 2 per-package licenses.
- Wokwi CLI version tag discrepancy (v0.29.1 release feed vs. v0.30.0 commit text).
- WiX license; Flowise remaining license terms; Buildkite; Zoo CLI repository path.
- Exact case-level "Windows support" for Codex CLI sandbox and Gemini CLI sandbox.
- Pricing for commercial AI engineering platforms.
