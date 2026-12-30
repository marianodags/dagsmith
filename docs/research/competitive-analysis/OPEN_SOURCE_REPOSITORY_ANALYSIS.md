# Open-Source Repository Analysis

**Subject:** open-source repositories relevant to Dagsmith, a local Windows 11 AI engineering laboratory
**Research date:** 2026-12-30
**Scope:** repositories and hosted services in categories A-F of the research brief, plus CI/CD and SDLC tooling.
**Method:** license text from each repository's default branch on `raw.githubusercontent.com`, repository metadata from the GitHub REST API where rate limits allowed, activity from `releases.atom` and `commits.atom`, and selected official documentation pages. Search-result summaries are marked **(search summary)**. Items not checked from a primary source say **not verified**.

License text is read, not interpreted as legal advice. "Latest release" means the newest release-feed entry on 2026-12-30. "Last commit" means the newest commit-feed entry on that date. A project can be active while a repository is archived; AutoGen and Flowise are examples (both archived, per GitHub API).

---

## 1. Summary

- **Permissive licenses dominate the usable set.** Most orchestration, coding-agent, knowledge, voice and CI tooling is MIT or Apache-2.0.
- **Strong copyleft is concentrated in specific places.** AGPL-3.0: Renovate, TruffleHog, Firecrawl, Ultralytics. GPL-3.0: Blender, Piper (current repository), Arduino CLI, KiCad, SimulIDE, Xyce (search summary), mcp-for-blender, OpenFOAM, Forgejo. GPL-2.0: Qucs-S, CircuitJS1, OpenSCAD, PyInstaller (with bootloader exception). LGPL: FreeCAD, Semgrep, SonarQube, Nix.
- **Non-OSI or mixed licenses exist inside popular AI tools.** n8n is fair-code under the Sustainable Use License. Open WebUI uses a custom license. LiteLLM, Langfuse and Mastra mix a permissive core with enterprise directories under separate commercial terms. MinerU adds terms to Apache-2.0. PurpleLlama uses the Llama 3.2 Community License. GitHub reports NOASSERTION for several (n8n, Flowise, Open WebUI, WiX).
- **Abandoned or superseded repositories should not be adopted.** AutoGen (archived), Flowise (archived), Aider (stalled since May 2026), Roo Code (stalled since May 2026), Continue (read-only), MetaGPT (stalled since January 2026), SWE-agent (superseded by mini-swe-agent), LLM Guard (archived), Coqui TTS (inactive since February 2024), STORM (stale since September 2025), GroundingDINO (stale since August 2024), SimulIDE GitHub fork (stale since 2021), atopile (slowed since March 2026), Daytona (unmaintained since June 2026), lamaalrajih/kicad-mcp (stale since October 2025), contextform/freecad-mcp (no license file).
- **Two repositories have no license file at all.** `contextform/freecad-mcp` and `daytonaio/daytona` (root). No license means no grant of reuse rights by default. Daytona's README also says it is no longer maintained. Neither should be copied.
- **Dagsmith's best open-source additions are small.** `faster-whisper`, `silero-vad`, `tesseract`, `kicad-happy`, `gitleaks`, `pip-audit`, Ruff, mypy, pre-commit, `zizmor`, `actionlint`, coverage via `coverage.py`, `hypothesis`, `mutmut`, and `Velopack` or Inno Setup. None requires a GPU-heavy or multi-service stack.
- **Most multi-agent frameworks duplicate Dagsmith Core.** No framework in category B is recommended as a replacement. LangGraph and Pydantic AI contain the two most transferable patterns: interrupt/checkpoint state and deferred tools awaiting approval.
- **Hardware is the binding constraint for knowledge and simulation tools.** Large document-VLM stacks, vector/RAG platforms, RAGFlow, Langfuse, Gazebo/ROS 2 and vLLM are not reasonable on 16 GB RAM plus a 4 GB laptop GPU alongside Dagsmith's existing services.

---

## 2. Repository catalog

Column key: **Fit** assumes Windows 11, Ryzen 7 5700U, 16 GB RAM, RTX 3050 Ti Laptop 4 GB VRAM, 512 GB SSD. "Integration" is effort to use the project in or with Dagsmith: Low, Medium, High, or n/a. Verdict uses BUILD / INTEGRATE / REUSE / REFERENCE / DEFER / AVOID.

### 2.1 Multi-agent orchestration and durable workflow

| Repository | License | Activity (2026-12-30) | Architecture and dependencies | Interface | Fit on workstation | Security and production notes | Integration and verdict |
|---|---|---|---|---|---|---|---|
| `langchain-ai/langgraph` | MIT | latest release 2026-12-29; commits 2026-12-30 | Python graph orchestration; checkpointers for in-memory/SQLite/Postgres; interrupts, streaming, subgraphs; depends on LangChain core ecosystem | Python API, LangGraph CLI, LangGraph Platform (commercial separately) | Fits; pure Python plus SQLite | Durable state and HITL are mature; large dependency surface; platform features are a hosted product | High. **REFERENCE / DEFER**. Study checkpoint and interrupt design; do not replace Core. |
| `crewAIInc/crewAI` | MIT | 1.15.56, 2026-12-27 | Python (>=3.10,<3.14) role/task crews and Flows; large dependency tree | Python API, CLI | Fits, but dependency footprint adds memory | Role abstractions do not add enforcement; must not be treated as a security boundary | Medium. **REFERENCE**. |
| `ag2ai/ag2` | Apache-2.0 | v1.4.4, 2026-12-18 | Community continuation of AutoGen; group chats and tools | Python API | Fits | No unique safety advantage for Dagsmith | Medium. **REFERENCE / DEFER**. |
| `microsoft/autogen` | LICENSE: CC-BY-4.0; LICENSE-CODE: MIT | repository **archived**; last release python-v0.7.5, 2025-09-30; last commit 2026-11-12 | Research multi-agent framework | Python API | n/a | Superseded; archive blocks normal maintenance | n/a. **AVOID** for new work. |
| `microsoft/agent-framework` | MIT | python-1.29.0, 2026-12-18; commits 2026-12-30 | Microsoft's successor to Semantic Kernel and AutoGen; agents, workflows, Azure integration | Python/.NET API, Azure and OpenAI integrations | Fits for Python | Microsoft-maintained; cloud-oriented; new API surface | Medium. **REFERENCE**. |
| `microsoft/semantic-kernel` | MIT | python-1.48.0, 2026-12-08 | Plugin/planner framework; README says it is now Microsoft Agent Framework | Python/.NET API | Fits | In transition; avoid new adoption | **AVOID** new adoption; follow MAF instead. |
| `openai/openai-agents-python` | MIT | v0.30.0, 2026-12-24 | Agents, handoffs, guardrails, sessions and tracing; sandbox agents documented | Python API; OpenAI-compatible and other providers | Fits | HITL approval flow is documented; guardrails are library-level policy, not a sandbox; tracing can export to OpenAI unless disabled | Low to medium. **REFERENCE** for approval and guardrail patterns. |
| `google/adk-python` | Apache-2.0 | v1.40.0, 2026-12-18 | Agent Development Kit 2.0; workflow agents and evaluation; Google ecosystem bias | Python API, `adk` CLI, web UI | Fits | Vendor-oriented; adds dependencies | Medium. **REFERENCE**. |
| `pydantic/pydantic-ai` | MIT | commits 2026-12-30; exact latest release not captured | Typed agent loop with Pydantic validation; docs include deferred tools and HITL patterns | Python API and CLI | Fits; Dagsmith already uses Pydantic 2.14 | Typed outputs reduce malformed-action risk; no OS sandbox | Low to medium. **REFERENCE**; borrow deferred-tool design. |
| `run-llama/llama_index` | MIT | v0.14.26, 2026-11-13 | RAG framework: indexes, retrievers, query engines, integrations | Python/TS API, CLI | Fits only for small local indexes | Adds a second knowledge stack; embeddings may load extra models | High. **DEFER**; Dagsmith uses SQLite FTS5. |
| `huggingface/smolagents` | Apache-2.0 | v1.26.2, 2026-12-24 | Small code-writing agent library (~small core); tool and Python execution abstractions | Python API | Fits | Code-execution agents need a sandbox; model-generated code is untrusted | Low. **REFERENCE** for minimalism. |
| `FoundationAgents/MetaGPT` | MIT | last release 2025-03-09; last commit 2026-01-21 | Role-based "software company" multi-agent simulation | Python API | Fits | Stale; not production | n/a. **AVOID**. |
| `mastra-ai/mastra` | Apache-2.0 core except `ee/` under commercial terms | latest release 2026-12-18; commits 2026-12-30 | TypeScript agent/workflow framework | TypeScript API; Node runtime | Adds a Node service; frontend already has Node | Mixed licensing; a second language runtime for agent logic | High. **REFERENCE** only. |
| `temporalio/sdk-python` and `temporalio/temporal` | MIT (both) | Python SDK 1.38.0, 2026-12-09 | Durable-execution server in Go plus language SDK workers; event history, retries, timers | SDK + gRPC API; Temporal CLI | Server adds a persistent daemon; feasible but unnecessary for one user | Strong durability model; requires running and patching another service; auth/TLS configuration matters if exposed | High. **REFERENCE / DEFER**. |
| `PrefectHQ/prefect` | Apache-2.0 | release feed active 2026-12-30 | Python workflow orchestration with server/workers | Python API, CLI, REST | Server + workers; moderate | Extra service and database; not a safety boundary | High. **DEFER**. |
| `dagster-io/dagster` | Apache-2.0 | 1.13.35, 2026-12-18 | Asset-oriented data orchestrator | Python API, web UI, Dagster CLI | Daemon plus metadata DB | Heavy for the need | High. **DEFER**. |
| `apache/airflow` | Apache-2.0 | provider releases active 2026-12-24 | DAG scheduler with scheduler, webserver and database | Python API, CLI, REST | Heavy JVM-free but multi-service Python stack | Not an agent sandbox; operator code runs with privileges | High. **DEFER**. |
| `n8n-io/n8n` | Sustainable Use License (fair-code); `ee/` under enterprise terms; GitHub license NOASSERTION | v2, 2026-12-30 | Node/TypeScript visual workflow automation with AI nodes | Web UI, webhooks, CLI, REST | Node service plus database | Not OSI open source; self-host terms restrict certain business uses; credential store is a target | High. **DEFER**. |
| `langgenius/dify` | Apache-2.0 | v1.21.1, 2026-12-25 | Python/TypeScript LLM application platform; RAG and agents; Docker Compose stack | Web UI, HTTP API | Multi-container stack (API, worker, DB, Redis, vector store) does not fit alongside the lab | Large attack surface; duplicate knowledge and agent stores | High. **REFERENCE / DEFER**. |
| `FlowiseAI/Flowise` | Mixed: enterprise directories commercial; rest not verified; GitHub license NOASSERTION | repository **archived**; last release 2026-07-29; last commit 2026-08-13 | Visual LLM app builder on Node | Web UI, REST | n/a | Archived; license unclear at root | n/a. **AVOID**. |

### 2.2 Software engineering agents

| Repository | License | Activity (2026-12-30) | Architecture and dependencies | Interface | Fit on workstation | Security and production notes | Integration and verdict |
|---|---|---|---|---|---|---|---|
| `OpenHands/OpenHands` | MIT | commits 2026-12-29; active | V1 SDK split: `openhands-sdk`, `openhands-tools`, `openhands-workspace`, `openhands-agent-server`; local process vs Docker/remote workspace; Docker socket needed for container sandbox | Web UI, CLI, Python SDK, REST/WebSocket, MCP | Runs on Docker Desktop/WSL2; model inference external or local | Documented confirmation policies (`AlwaysConfirm`, `NeverConfirm`, `ConfirmRisky`) and security analyzer; Docker socket is powerful; enterprise has commercial components | High. **REFERENCE** for worker architecture; optional external worker later. |
| `openai/codex` | Apache-2.0 | 0.181.0-alpha.34, 2026-12-28 | Rust terminal coding agent; cloud variant separate; local modes | CLI, IDE extension, MCP, headless modes | Lightweight client; model calls need account/API | Local OS sandboxing; exact Windows sandbox behaviour **not verified**; pre-release alpha numbering | Low as developer tool. **REFERENCE / REUSE** by maintainer, not embedded. |
| `anthropics/claude-code` | Proprietary; "© Anthropic PBC. All rights reserved." | v2.1.358, 2026-12-24 | Terminal and IDE coding agent; MCP | CLI, IDE, MCP | Lightweight | Closed source; permissions and sandbox implementation not auditable here; subscription/API cost | Medium. **REFERENCE** for feature comparison only. |
| `cline/cline` | Apache-2.0 | v4.1.30, 2026-12-16 | VS Code extension plus CLI, including headless mode for CI/CD; MCP | VS Code UI, CLI, MCP | Node/VS Code | Approval prompts and checkpoints are UX controls, not a hard sandbox; model sends repository context | Medium. **REFERENCE**. |
| `block/goose` | Apache-2.0 | v1.64.0, 2026-12-17 | Rust CLI/desktop agent; MCP-native; ACP support noted as in progress | CLI, desktop, MCP | Native binary; light | Permission modes; extensions are MCP servers and inherit their risks | Medium. **REFERENCE**. |
| `google-gemini/gemini-cli` | Apache-2.0 | nightly 2026-12-18 | Terminal agent; MCP; sandboxing options | CLI, MCP | Node; sandbox on Windows **not verified** | Cloud model dependency for normal use; free tier tied to Google account | Medium. **REFERENCE**. |
| `QwenLM/qwen-code` | Apache-2.0 | v0.35.0, 2026-12-30 | Terminal agent derived from Gemini CLI lineage; OpenAI-compatible endpoints; MCP | CLI, MCP | Node | Can target local Ollama endpoint; 4 GB GPU limits model quality for whole-repo edits | Medium. **REFERENCE**. |
| `sst/opencode` | MIT | v2.7.0, 2026-12-29 | Terminal coding agent with client/server design; MCP | CLI, server API, MCP | Node/Bun | Permission prompts; server mode must be bound to localhost and authenticated | Medium. **REFERENCE**. |
| `Kilo-Org/kilocode` | MIT | JetBrains 7.2.1, 2026-12-28; README says `main` takes no new features, work moves to `v2` branch | VS Code/JetBrains/CLI coding agent | IDE, CLI | Node/IDE | Upstream transition; feature focus moving | Medium. **REFERENCE**. |
| `Aider-AI/aider` | Apache-2.0 | last release 2026-02-12; last commit 2026-05-22 | Python terminal pair programmer; git-native diff/commit loop | CLI | Light Python install | No sandbox; user reviews diffs; repository content leaves to chosen model | Low. **REFERENCE**; stalled. |
| `RooCodeInc/Roo-Code` | Apache-2.0 | last commit 2026-05-15 | VS Code extension agent | VS Code UI, MCP | Node | Inactive since May 2026 | n/a. **AVOID**. |
| `continuedev/continue` | Apache-2.0 | last commit 2026-07-21; README says repository is read-only and no longer actively maintained | IDE extension + CLI | IDE, CLI | - | Read-only upstream | n/a. **AVOID**. |
| `SWE-agent/SWE-agent` | MIT | last commit 2026-07-16; README says superseded by mini-swe-agent | Research coding-agent harness | CLI, Python | Docker-based | Research tool; evaluation-oriented | n/a. **AVOID**; follow mini-swe-agent. |
| `SWE-agent/mini-swe-agent` | MIT | v3.1.0, 2026-12-18 | Minimal coding-agent harness in Python | CLI, Python API | Light; needs Docker for isolation | Small code base is auditable; still needs sandbox and approval gates | Low to medium. **REFERENCE** for a small worker. |
| `SWE-bench/SWE-bench` | MIT | v5.0.1, 2026-08-18 | Benchmark harness and datasets; Docker evaluation | Python, CLI | Heavy disk and container use; not a workstation default | Benchmark tasks execute untrusted repository code in Docker | High. **DEFER**. |

### 2.3 CI/CD, quality, release, packaging and supply chain

| Repository / service | License | Activity (2026-12-30) | Architecture and dependencies | Interface | Fit on workstation | Security and production notes | Integration and verdict |
|---|---|---|---|---|---|---|---|
| **GitHub Actions** | Hosted service proprietary; `actions/checkout` MIT (LICENSE verified) | Hosted | YAML workflows on GitHub-hosted or self-hosted runners; public repository can use standard hosted runners | Web/API, workflow YAML, CLI `gh` | No local runtime needed | `GITHUB_TOKEN` permissions, OIDC, third-party action pinning, `pull_request_target` risk; do not self-host a runner on the dev workstation | Low. **REUSE** as primary CI. |
| `nektos/act` | MIT | v0.2.99, 2026-11-27 | Go tool runs GitHub workflows locally in Docker | CLI | Docker already installed | Fidelity to hosted runners is incomplete; untrusted workflow code runs on local Docker | Low. **REFERENCE** for local workflow testing. |
| `dagger/dagger` | Apache-2.0 | v1.0.0, 2026-12-21 | Container-based pipeline engine with Go/Python/TypeScript SDKs | CLI, SDKs | Docker-based | New 1.0; adds abstraction and daemon over CI | Medium. **DEFER**. |
| `jenkinsci/jenkins` | MIT (plugin licenses separate) | 2.596, 2026-12-22 | Java servlet CI server with plugin ecosystem | Web UI, CLI, REST, Groovy pipelines | JVM service holds RAM; not needed | Plugin supply chain and patching are recurring work | High. **DEFER**. |
| `woodpecker-ci/woodpecker` | Apache-2.0 | 3.21.0, 2026-11-25 | Lightweight Go CI with Docker-based agents; Forgejo/Gitea/GitHub integration | YAML, web UI, CLI | Light container service | Self-hosted runner executes repo code; keep on dedicated machine or container | Medium. **REFERENCE** if forge moves to Gitea/Forgejo. |
| `go-gitea/gitea` | MIT | active | Self-hosted Git forge with Actions-compatible CI | Web, Git HTTP/SSH, API | Go binary + DB | Self-hosted forge becomes a credential and availability target | Medium. **DEFER**. |
| `forgejo/forgejo` | GPL-3.0 (Codeberg LICENSE verified) | active | Community fork of Gitea | Web, Git, API, Actions | Go binary + DB | Copyleft; not needed on GitHub | Medium. **DEFER**. |
| `pre-commit/pre-commit` | MIT | v4.7.0, 2026-10-13 | Python git-hook framework; fetches hook environments | CLI, `.pre-commit-config.yaml` | Light; downloads envs | Hooks run with user privileges; pin hook repo revisions and review new hooks | Low. **REUSE** in repo. |
| `astral-sh/ruff` | MIT | 0.17.8, 2026-12-17 | Rust Python linter/formatter; single binary via pip/uv | CLI, LSP | Very light | Development only; no runtime risk | Low. **INTEGRATE** in pre-commit and CI. |
| `python/mypy` | MIT | v2.5.0; date not captured | Python static type checker in Python | CLI, daemon, LSP | Light | Slow on large code; Dagsmith backend is small | Low. **INTEGRATE**. |
| `eslint/eslint` | MIT | active; version not captured | JavaScript/TypeScript linter | CLI, editor integration | Node dev dependency | Development only | Low. **REFERENCE**; TypeScript compiler already gates frontend. |
| `nedbat/coverage.py` | Apache-2.0 | 7.18.1, 2026-12-17 | Python coverage measurement | CLI, API | Light | Coverage is evidence, not proof of safety | Low. **INTEGRATE** in CI report. |
| `boxed/mutmut` | BSD-style (LICENSE verified) | 3.10.0; date not captured | Python mutation testing | CLI | CPU-heavy for repeated runs; fine on subsets | Slow; use on safety-critical modules only | Low. **REFERENCE**; optional scheduled job. |
| `HypothesisWorks/hypothesis` | MPL-2.0 (LICENSE.txt verified) | active | Property-based testing for Python | Python API, pytest plugin | Light | Generated inputs can hit filesystem; constrain strategies | Low. **INTEGRATE** for parsers and safety invariants. |
| `microsoft/playwright` | Apache-2.0 | v1.66.1; date not captured | Browser automation for end-to-end tests | Node/Python API, CLI | Browser binaries use disk; runs headless | Test browser runs untrusted web content; keep separate test profile | Medium. **REFERENCE**; frontend already has Vitest. |
| `pytest-dev/pytest` | MIT (LICENSE verified) | active; already installed 9.2.0 | Python test runner | CLI, Python API | Light | Baseline. | **REUSE**. |
| `vitest-dev/vitest` | MIT (LICENSE verified) | active; already installed 5.1.2 | Vite-native JS/TS test runner | CLI, API | Light | Baseline. | **REUSE**. |
| `conventional-changelog/commitlint` | MIT (license.md verified) | active | Commit-message linter for Conventional Commits | CLI, config | Node dev dependency | Enforces message format only | Low. **REFERENCE**; use commitizen or commitlint, not both. |
| `commitizen-tools/commitizen` | MIT (LICENSE verified) | v4.21.3; date not captured | Commit prompt, bump and changelog tool | CLI | Python dev dependency | Can edit changelog and bump versions; restrict to maintainer workflow | Low. **INTEGRATE** if Conventional Commits adopted. |
| `semantic-release/semantic-release` | MIT (LICENSE verified) | v26.0.3, 2026-12-18 | Automated version and release from commit history | CLI, Node API | Node CI only | Needs repository write token; limit token to release job and protected branch | Medium. **DEFER**; manual semver fine for one maintainer. |
| `googleapis/release-please` | Apache-2.0 | v17.13.1; date not captured | Release PRs and changelog automation | GitHub Action, CLI | Hosted CI | Needs repository write permissions | Medium. **DEFER**. |
| `changesets/changesets` | MIT | active | Changeset-based monorepo versioning | CLI, Node | Node | Not needed for single-package layout | **DEFER**. |
| `orhun/git-cliff` | Dual MIT OR Apache-2.0 (LICENSE-MIT and LICENSE-APACHE verified) | v2.14.2; date not captured | Rust changelog generator from git history | CLI | Single binary | Reads git history only | Low. **REFERENCE**; current hand-written changelog is fine. |
| `astral-sh/uv` | Apache-2.0 | 0.14.0, 2026-12-17 | Rust Python package and project manager with lockfiles | CLI | Very light | Lockfile must be committed; package indexes are a supply-chain input | Low. **INTEGRATE** to replace loose requirements for CI and reproducibility. |
| `pypa/hatch` | MIT | active | Python project/build environment manager | CLI | Light | Alternative to uv; do not adopt both | **REFERENCE**. |
| `gitleaks/gitleaks` | MIT | v8.30.1, 2026-03-21; README says feature complete, security patches only | Go secret scanner for git history and working tree | CLI, pre-commit hook | Single binary | History scan finds already-leaked secrets; rotate on finding | Low. **INTEGRATE** in pre-commit and CI. |
| `Yelp/detect-secrets` | Apache-2.0 | v1.5.0, 2024-05-06; last commit 2026-04-02 | Python secret scanner with baseline workflow | CLI | Light | Slow release cadence | Low. **REFERENCE**. |
| `trufflesecurity/trufflehog` | **AGPL-3.0** | v3.101.0, 2026-12-22 | Secret scanner including verification | CLI, Go library | Single binary | AGPL; network verification calls send hashes to providers by default behaviour? Exact modes not verified; do not embed | Medium. **AVOID** for in-product use; separate optional tool only. |
| `pypa/pip-audit` | Apache-2.0 | v2.10.1, 2026-06-10 | Audits Python environments against vulnerability databases | CLI | Light | Queries vulnerability services; needs outbound network in CI | Low. **INTEGRATE**. |
| `google/osv-scanner` | Apache-2.0 | v2.8.1, 2026-12-22 | Multi-ecosystem vulnerability scanner using OSV | CLI | Single binary | Network query to OSV; lockfile support varies by ecosystem | Low. **INTEGRATE** candidate. |
| `anchore/syft` | Apache-2.0 | v1.58.0, 2026-12-16 | SBOM generator for filesystems and containers | CLI, Go library | Single binary | SBOM may enumerate sensitive paths; store as release artifact | Low. **INTEGRATE** at release. |
| `aquasecurity/trivy` | Apache-2.0 | v0.77.0, 2026-12-01 | Vulnerability, misconfiguration and SBOM scanner | CLI, Go library | Larger binary; fine | Vulnerability DB update needs network | Low. **DEFER**; no container images shipped yet. |
| `CycloneDX/cyclonedx-python` | Apache-2.0 | v9.0.2, 2026-12-01 | SBOM generation in CycloneDX format | CLI, Python API | Light | Pin schema version; validate before release | Low. **INTEGRATE** candidate. |
| `ossf/scorecard` | Apache-2.0 | v5.7.0, 2026-11-19 | Repository security posture checks | CLI, GitHub Action | Light | Needs GitHub token for API calls | Low. **REFERENCE** after CI exists. |
| **SLSA** (`slsa-framework/slsa`) | Community Specification License 1.0 | v1.2, 2025-11-24 | Supply-chain levels specification, not a tool | Spec | n/a | Defines provenance expectations | n/a. **REFERENCE**. |
| `sigstore/cosign` | Apache-2.0 | v3.1.7, 2026-12-17 | Artifact signing and verification; Sigstore transparency | CLI, Go library | Single binary | Keyless mode depends on OIDC and transparency log; verify policy carefully | Medium. **DEFER** until releases are signed. |
| `in-toto/in-toto` | Apache-2.0 | v3.1.0-rc, 2026-05-04 | Supply-chain layout and attestation framework | Python/Go tooling | Light | Integration effort; pre-1.0 tooling status | High. **DEFER**. |
| `zizmorcore/zizmor` | MIT | v1.34.0; date not captured | Static security analysis for GitHub Actions workflows | CLI | Single binary | Audits workflow files only | Low. **INTEGRATE** in CI. |
| `rhysd/actionlint` | MIT | v1.7.12; date not captured | GitHub Actions workflow linter | CLI | Single binary | Static syntax and expression checks | Low. **INTEGRATE** in pre-commit and CI. |
| **Dependabot** | Hosted GitHub service (proprietary); terms not read | Hosted | Automated dependency updates for GitHub repositories | GitHub UI/config, API | No local runtime | Dependabot PRs are code changes and need review and CI; public repo use reported free by GitHub docs (search summary) | Low. **REUSE**. |
| `renovatebot/renovate` | **AGPL-3.0** (`license` file verified) | 45.60.0, 2026-12-30 | Dependency update bot, runs via GitHub App, self-hosted or Mend hosted | Config file, bot PRs | Node service if self-hosted | AGPL self-hosted service; Dependabot already covers the need | Medium. **AVOID** for now. |
| `semgrep/semgrep` | **LGPL-2.1** | v1.190.0, 2026-12-17 | Static analysis engine with rules; Pro rules and cloud service separate | CLI, CI, API | Python/OCaml install; moderate | OSS engine license LGPL; rule registry licensing per rule; code upload only if cloud features enabled | Low as dev tool. **REFERENCE**; use only if CodeQL is unavailable. |
| `PyCQA/bandit` | Apache-2.0 | 1.9.4; date not captured | Python security linter | CLI | Light | Rule-based; false positives | Low. **REFERENCE**; can run beside Ruff security rules. |
| **SonarQube Community Build** (`SonarSource/sonarqube`) | LGPL-3.0 (`LICENSE.txt` verified; edition terms not reviewed) | active | Java server for code quality and security analysis | Server, scanners, CI | JVM server; heavy for one repository | Server and database to operate; scanner sends source to server | High. **DEFER**. |
| `velopack/velopack` | MIT | 1.3.39; date not captured | Windows installer and delta auto-update framework | CLI, .NET/other SDKs | Windows-native; light | Update feed must be signed and authenticated; auto-update is a code-execution channel | Medium. **INTEGRATE** candidate for installer/update later. |
| `pyinstaller/pyinstaller` | GPL-2.0-or-later with bootloader exception (`COPYING.txt` verified) | active | Freezes Python programs into Windows executables | CLI, Python API | Build-time only | Bootloader exception matters; bundling GPL tools or data still needs review; antivirus false positives common | Medium. **DEFER**; heavier license file than Velopack/Inno. |
| `beeware/briefcase` | BSD-3 | active | Cross-platform packaging and app scaffolding | CLI | Downloads platform toolchains | Not Windows-specific; extra tooling layer | Medium. **REFERENCE**. |
| **Inno Setup** (`jrsoftware/issrc`) | Free source-available license (not OSI); `license.txt` verified: use, alter, redistribute allowed with copyright/notice conditions | 7.2.0 preview era; date not captured | Windows installer compiler | IDE/compiler, scripts | Windows-native; light | Installer runs with privileges; sign the installer | Low. **REUSE** as alternative to Velopack. |
| **WiX Toolset** (`wixtoolset/wix`) | GitHub license NOASSERTION; exact license **not verified** | active | Windows Installer XML authoring | CLI, .NET | Windows-native | License needs checking before redistribution | Medium. **DEFER**. |

### 2.4 Specification and process frameworks

These are prompt and workflow conventions, not runtime dependencies. They are reference material for a thin in-product SDLC module.

| Repository | License | Activity (2026-12-30) | What it is | Fit | Security and production notes | Verdict |
|---|---|---|---|---|---|---|
| `github/spec-kit` | MIT | 1.5.1; date not captured | Spec-driven development toolkit and templates; slash commands for coding agents | Documentation and templates only | Prompt templates can carry injected instructions if taken from untrusted sources; review before adding | **REFERENCE** for change-request and acceptance-criteria fields. |
| `bmad-code-org/BMAD-METHOD` | MIT | v7.3.0, 2026-12-23 | Agile agent workflow with role definitions and artifacts | Markdown templates and agents | Large prompt surface; not an enforcement layer | **REFERENCE**. |
| `Fission-AI/OpenSpec` | MIT | v2.5.0, 2026-12-29 | Lightweight spec and change-proposal workflow | Markdown conventions and CLI | Not an approval boundary | **REFERENCE**. |
| `buildermethods/agent-os` | MIT | v3.0, 2026-01-20; last commit 2026-10-07 | Product/agent operating system prompts and structure | Templates | Slower activity | **REFERENCE**. |
| `adr-tools` (`npryce/adr-tools`) | License not verified | dormant since 2020 | Architecture Decision Record CLI | n/a | Dormant | **AVOID**; Dagsmith already has `decisions`. |

### 2.5 EDA, CAD, simulation, embedded and robotics

| Repository | License | Activity (2026-12-30) | Architecture and dependencies | Interface | Fit on workstation | Security and production notes | Integration and verdict |
|---|---|---|---|---|---|---|---|
| `KiCad/kicad-source-mirror` | GPL-3.0-or-later | 11.0.0-rc1, 2026-12-15 | C++/wxWidgets EDA suite | GUI, `kicad-cli`, Python `pcbnew` | Installed and used; 11 rc not adopted | GPL: keep as separate program (D6); opening untrusted projects parses complex files | Done. **REUSE**; no Python API linking. |
| `ngspice` (SourceForge/GitHub mirrors) | Modified BSD (Dagsmith registry) | upstream version not re-fetched | SPICE simulator; DLL used by KiCad | CLI, shared library | Already installed via KiCad 47 | Strict netlist subset blocks include/control cards (L46) | Done. **REUSE**. |
| `ra3xdh/qucs_s` | GPL-2.0 (GitHub API) | latest release 26.1.1 (April 2026); repository pushed 2026-12-29 | C++/Qt6 GUI driving ngspice, Xyce, SpiceOpus, Qucsator | GUI only; headless CLI **not verified** | Usable for humans; no automation need | GPL-2.0; no CLI reduces value as a backend | Low. **REFERENCE**. |
| `Xyce` (Sandia; GitHub mirror) | GPL-3.0 **(search summary; not re-verified)** | active | Parallel SPICE-class simulator | CLI | Large install; circuits small | GPL-3.0; co-simulation not needed | Low. **DEFER**. |
| `pfalstad/circuitjs1` | GPL-2.0 (GitHub API) | repository pushed 2026-12-30 | Java/browser circuit simulator | Browser app; headless API **not verified** | Interactive only | GPL-2.0 | Low. **REFERENCE**. |
| `SimulIDE/SimulIDE` | GPL-3.0 (GitHub API) | last push 2021-11-04; not archived | C++/Qt circuit and microcontroller simulator (GitHub fork) | GUI | Windows binary; fork stale | GPL-3.0; upstream ownership of current release not verified | Low. **DEFER**. |
| `wokwi/wokwi-cli` | MIT (repository); service proprietary | release feed v0.29.1, 2026-10-23; later commit message references v0.30.0, 2026-12-19; version tag discrepancy not resolved | CLI client to Wokwi cloud simulation; token required; CI features lint, expect-text, screenshots, VCD, coverage, heap; experimental `mcp` command | CLI, experimental MCP | Light client; simulation runs in cloud | Firmware is uploaded to Wokwi cloud and not stored per vendor docs; cloud availability and account terms apply; token must live in keychain | Medium. **DEFER**; opt-in only. |
| `tscircuit/tscircuit` | MIT | v0.0.3395, 2026-12-30 | TypeScript/React circuit-as-code, schematic/PCB/preview, autorouter | npm SDK, CLI, browser | Node; adds second EDA stack | Generated files are untrusted inputs to KiCad; sandbox previews if ever used | High. **REFERENCE**. |
| `atopile/atopile` | MIT | v0.14.1004, 2026-02-12; last commit 2026-03-11 | `.ato` hardware description language compiling to netlist/KiCad | CLI, VS Code extension | Python/env; stalled | Slow activity; no adoption | Medium. **DEFER**. |
| `devbisme/skidl` | MIT | 3.1.0, 2026-12-20 | Python circuit description to netlist | Python API | Light | Netlist output still needs validation | Low. **REFERENCE**. |
| `aklofas/kicad-happy` | MIT | v3.0.3, 2026-12-20 | Python KiCad design review; README says works without KiCad and no required packages; CI present | Python API/CLI? exact entry points not verified | Light, pure Python | Static review, not electrical simulation; validate findings against KiCad ERC | Low. **INTEGRATE candidate** after spike. |
| `blwfish/kicad-mcp` | MIT | v0.19.0, 2026-12-12 | MCP server for KiCad schematic/layout/routing | MCP, Python | Runs beside KiCad | MCP tool surface needs admission policy; runs with user privileges | Medium. **REFERENCE**. |
| `mixelpixx/KiCad-MCP-Server` | MIT | v2.10.0, 2026-12-03; MCP 2025-06-18 spec | MCP server for KiCad automation | MCP | Requires KiCad | Same MCP risk; server permissions unspecified | Medium. **REFERENCE**. |
| `lamaalrajih/kicad-mcp` | MIT | last commit 2025-10-17 | Earlier MCP server | MCP | - | Stale | n/a. **REFERENCE**. |
| `neka-nat/freecad-mcp` | MIT | v0.1.35, 2026-12-24 | MCP control of FreeCAD, scripts, inspection, FEM | MCP | Requires FreeCAD | MCP server can execute CAD scripting; constrain tools | Medium. **REFERENCE**; prefer `freecadcmd` under runner. |
| `contextform/freecad-mcp` | **No license file** | last commit 2025-08-15 | FreeCAD MCP | MCP | - | No legal reuse right; stale | n/a. **AVOID**. |
| `ahujasid/blender-mcp` (now `mcp-for-blender`) | GPL-3.0 | last commit 2026-12-29 | Third-party MCP bridge to Blender | MCP | Blender install needed | GPL-3.0; executes Blender Python; untrusted scene files | Medium. **REFERENCE**. |
| `CadQuery/cadquery` | Apache-2.0 | active | Python parametric CAD on OCCT | Python API, CLI | Heavy CAD kernel; FreeCAD already covers need | CAD kernel parses files; run sandboxed | Medium. **REFERENCE**. |
| `gumyr/build123d` | Apache-2.0 | active | Python parametric CAD API on OCCT | Python API | Similar weight | Same as CadQuery | Medium. **REFERENCE**. |
| `openscad/openscad` | GPL-2.0 with CGAL exception (COPYING verified) | active | Script-based solid CAD | CLI, GUI | Medium install | GPL separate program only | Low. **REFERENCE**. |
| `FreeCAD/FreeCAD` | LGPL-2.1 | weekly dev build 2026-12-30 | C++/Qt CAD with Python console | GUI, `freecadcmd`, macros | Installed for self-test 26.3.0; light headless use | LGPL: Python macros are fine; macro execution is code | Done for self-test. **INTEGRATE** via headless scripts when geometry work starts. |
| `blender/blender` | GPL-3.0 (COPYING) | v5.2.6, 2026-12-14 | C/C++ 3D suite with Python API | GUI, `blender --background --python` | Large install; usable in small scenes | GPL separate process only; Python scripts run arbitrary code | Medium. **DEFER**. |
| `ros2/ros2` | Per-package; core packages Apache-2.0; repository root has no license file | `release-lyrical-20261217` | Distributed robotics middleware, CLI, client libraries | CLI, rclpy/rclcpp, DDS | High Windows friction and install size; DDS opens network discovery | Network middleware expands attack surface; isolate DDS domain | High. **DEFER** until robot exists. |
| `gazebosim/gz-sim` | Apache-2.0 | `gz-sim10_10.8.0`, 2026-12-23 | Robotics simulator using Gazebo transport | GUI, CLI, library | Existing research says one-command start fails on Windows; heavy | Physics server opens transport ports | High. **DEFER**. |
| `google-deepmind/mujoco` | Apache-2.0 | active | Physics engine with Python bindings | Python API, C API | Light for rigid-body scenes | Parses model files; run sandboxed | Low. **REFERENCE** if dynamics needed. |
| `OpenFOAM/OpenFOAM-dev` | GPL-3.0-or-later (COPYING verified) | active | CFD solvers and meshing | CLI | Linux-first; Windows via WSL/container | GPL separate process; heavy compute | High. **DEFER**. |
| `platformio/platformio-core` | Apache-2.0 | 6.2.0, 2026-09-05 | Python embedded build system, libraries and upload | `pio` CLI, Python API | Already installed and used | Downloads toolchains and libraries; telemetry disabled in Dagsmith config; pins matter | Done. **REUSE**. |
| `arduino/arduino-cli` | GPL-3.0 | v1.6.1, 2026-12-17 | Go CLI for Arduino cores, compile and upload | CLI | Already self-tested 1.6.1 without core | GPL; do not bundle in installer; upload needs approval | Low. **REUSE as separate program**. |
| `opencv/opencv` | Apache-2.0 | 5.1.0, 2026-11-07 | C++/Python computer vision library | Python/C++ API | Moderate wheels; no model needed for classic CV | Decoding untrusted images is an attack surface | Low. **DEFER** until camera work resumes. |

### 2.6 AI runtime, knowledge, documents, voice and research

| Repository | License | Activity (2026-12-30) | Architecture and dependencies | Interface | Fit on workstation | Security and production notes | Integration and verdict |
|---|---|---|---|---|---|---|---|
| `ollama/ollama` | MIT | v0.41.0-rc1, 2026-12-30 | Local model server; llama.cpp lineage not re-verified; already used | HTTP API, CLI | 7B Q4 tight on 4 GB VRAM; 3-4B Q4 fits better | Binds localhost by default? Binding must be checked; model downloads are supply-chain events; pin digests | Done. **REUSE**. |
| `ggml-org/llama.cpp` | MIT | b13816, 2026-12-30 | C/C++ LLM inference | CLI, server, library | CPU/partial GPU | Untrusted GGUF files are parsed; use trusted sources and hashes | Low. **REFERENCE**. |
| `vllm-project/vllm` | Apache-2.0 | v0.36.0, 2026-12-25 | High-throughput GPU inference server | HTTP OpenAI-compatible API, CLI | Not suitable: Linux/CUDA serving stack on 4 GB laptop GPU | Multi-user server needs auth and isolation | High. **DEFER**. |
| `BerriAI/litellm` | MIT core; `litellm/enterprise/` under separate commercial terms | v1.117.0-rc.1, 2026-12-30 | Unified OpenAI-compatible LLM proxy and SDK | HTTP API, Python SDK | Python service; adds latency | Proxy concentrates provider keys; mixed license in repo | Medium. **REFERENCE**; Dagsmith has one provider module. |
| `open-webui/open-webui` | Custom "Open WebUI License"; GitHub license NOASSERTION | v0.14.3, 2026-12-18 | Self-hosted chat UI for Ollama/OpenAI APIs | Web UI, HTTP API | Node/Python service | Custom license has branding/endorsement conditions; accounts and model access must be locked down | Medium. **REFERENCE**. |
| `asg017/sqlite-vec` | Apache-2.0 | v0.1.10-alpha.4, 2026-05-18 | SQLite virtual-table vector search extension | SQL, Python bindings | Fits inside existing SQLite | Pre-1.0 alpha; loads native extension into process; pin version | Low. **DEFER** until semantic recall is proven necessary. |
| `qdrant/qdrant` | Apache-2.0 | v1.21.0, 2026-12-21 | Vector database server | HTTP/gRPC API, client SDKs | Separate Rust service | Adds service and storage; D7 says no vector DB | High. **DEFER**. |
| `chroma-core/chroma` | Apache-2.0 | release 2026-10-22; commits 2026-11-28 | Embedded/client-server vector store | Python/JS API | Embedded mode light, server heavier | Extra dependency and data directory; D7 | Medium. **DEFER**. |
| `infiniflow/ragflow` | Apache-2.0 | nightly 2026-12-30 | Document-centric RAG engine; deep parsing | Web UI, API | Multi-container stack with models; too heavy | Uploaded documents and API keys in a complex stack | High. **DEFER**. |
| `pgvector/pgvector` | PostgreSQL License | v1.0.0 | Vector extension for Postgres | SQL | Requires Postgres; Dagsmith uses SQLite | Postgres not tested in Dagsmith | High. **REFERENCE**. |
| `facebookresearch/faiss` | MIT | active | Similarity-search library | Python/C++ API | CPU or GPU; library only | Not needed for one library; C++ build friction on Windows | **REFERENCE**. |
| `UKPLab/sentence-transformers` | Apache-2.0 | v6.3.0 | Embedding model library on PyTorch | Python API | Torch dependency; 30-110M models fit on CPU | Downloads models; pin revision/hash | Medium. **REFERENCE**. |
| `docling-project/docling` | MIT | v2.159.2, 2026-12-23 | PDF/office conversion with ML layout/table models | Python API, CLI | Torch models compete with 4 GB GPU and 16 GB RAM; CPU slow | Parses complex untrusted files; model downloads | High. **DEFER**. |
| `datalab-to/marker` | Apache-2.0 | v2.2.1, 2026-12-07 | PDF/office to Markdown/JSON with ML models | Python API, CLI | Same Torch/model burden | Model downloads; file parsing | High. **DEFER**. |
| `opendatalab/MinerU` | Apache-2.0 with additional terms | 4.5.8, 2026-12-30 | PDF/office parsing with deep models | CLI, Python API | Same burden | Additional terms need review | High. **DEFER**. |
| `Unstructured-IO/unstructured` | Apache-2.0 | 0.27.40, 2026-12-20 | Document partitioning and chunking | Python API, CLI | Light for basic formats; optional heavy extras | Parses untrusted files; optional external services | Medium. **REFERENCE**. |
| `microsoft/markitdown` | MIT | 0.1.10, 2026-12-03 | Converts many formats to Markdown | Python API, CLI | Light; optional dependencies per format | README warns it performs I/O with the privileges of the current process; only run on untrusted files inside sandbox | Low. **REFERENCE** / sandbox-only ingestion. |
| `tesseract-ocr/tesseract` | Apache-2.0 | 5.5.6, 2026-12-19 | Classic CPU OCR engine | CLI, library | Light and CPU-friendly; Windows builds exist | Parses untrusted images; OCR text must be tagged as machine-generated evidence | Low. **INTEGRATE** to close L10/L35. |
| `PaddlePaddle/PaddleOCR` | Apache-2.0 | v3.8.0, 2026-12-03 | Deep-learning OCR | Python API, CLI | Paddle runtime and models; heavier than Tesseract | Model downloads; untrusted images | High. **DEFER**. |
| `SYSTRAN/faster-whisper` | MIT | 1.2.1, 2025-10-31; commits 2026-12-21 | Whisper on CTranslate2; CPU/GPU | Python API | `base`/`small` int8 fit easily (estimate); avoid `large-v3` | Model download; pin revision and verify SHA-256; audio is local | Low. **INTEGRATE** (planned L33). |
| `ggml-org/whisper.cpp` | MIT | v1.9.6, 2026-11-30 | C/C++ Whisper inference | CLI, library, server | CPU-friendly | Model download; local | Low. **REFERENCE** as fallback. |
| `hexgrad/kokoro` | Apache-2.0 | last commit 2025-08-06 | 82M open-weight TTS model and reference code | Python API | Already used in container | Model weights and account security are the risk; Nov 2026 takeover demonstration is documented in Kokoro-FastAPI README | Done. **REUSE** with pinned revision and hashes. |
| `remsky/Kokoro-FastAPI` | Apache-2.0 | v0.11.1, 2026-12-29 | FastAPI wrapper for Kokoro-82M; CPU/GPU images; OpenAI-compatible speech endpoint; hard-coded model hash validation; falls back to mirror | HTTP API, Docker | Already in use in some form; CPU image fits | README documents Nov 2026 hexgrad/Kokoro-82M Hugging Face takeover demonstration and hash-checking response; pin image by digest | Low. **REUSE practice**: adopt hash verification and digest pinning. |
| `snakers4/silero-vad` | MIT | v6.3, 2026-11-23 | Lightweight ONNX voice activity detection | Python API | Tiny, CPU | Local audio only | Low. **INTEGRATE** with STT. |
| `OHF-Voice/piper1-gpl` | **GPL-3.0** | v1.9.3, 2026-12-28 | Fast local neural TTS | CLI, HTTP, Python | Light | GPL-3.0; old `rhasspy/piper` was MIT and archived. Separate process only if ever used | Medium. **REFERENCE**. |
| `coqui-ai/TTS` | MPL-2.0 | last commit 2024-02-10 | Research TTS toolkit | Python API, CLI | Heavy | Inactive | n/a. **AVOID**. |
| `assafelovic/gpt-researcher` | Apache-2.0 | v3.9.1, 2026-12-27 | Web research agent producing reports | Python API, CLI | Needs network and model calls; feasible but adds web attack surface | Prompt injection from web pages; needs network policy absent in current runner (L5) | High. **DEFER**. |
| `Future-House/paper-qa` | Apache-2.0 | v2026.08.12 | Scientific RAG with citations | Python API, CLI | Embedding + model calls; moderate | Citations help, but retrieval text is untrusted input | High. **REFERENCE**. |
| `stanford-oval/storm` | MIT | last commit 2025-09-30; stale | Article-generation research system | Python API | - | Stale | n/a. **AVOID**. |
| `firecrawl/firecrawl` | **AGPL-3.0** | v2.11.992, 2026-12-30 | Web scraping API, self-hosted or cloud | REST API, SDK, MCP? MCP not verified | Cloud use sends URLs off-machine; self-host stack is heavy | AGPL; cloud egress; prompt injection from pages | High. **DEFER**. |
| `unclecode/crawl4ai` | Apache-2.0 | v0.9.7, 2026-12-24 | Headless-browser scraping to Markdown | Python API, CLI | Chromium download; memory moderate | Network egress, SSRF, prompt injection; run isolated with domain allowlist | High. **DEFER**. |
| `ultralytics/ultralytics` | **AGPL-3.0** | v8.4.267, 2026-12-30 | YOLO detection/segmentation models | Python API, CLI | Models small; GPU optional | AGPL; avoid embedding; model downloads | Medium. **AVOID** unless licensed. |
| `IDEA-Research/GroundingDINO` | Apache-2.0 | last commit 2024-08-12 | Open-set object detection research code | Python API | Torch dependency | Stale | n/a. **AVOID**. |

### 2.7 Security, governance, sandboxing and evaluation

| Repository | License | Activity (2026-12-30) | Architecture and dependencies | Interface | Fit on workstation | Security and production notes | Integration and verdict |
|---|---|---|---|---|---|---|---|
| `open-policy-agent/opa` | Apache-2.0 | v1.23.3, 2026-12-16 | Go policy engine, Rego language; embeddable or daemon | CLI, Go library, REST | Single binary; light | Policy-as-code is auditable; policy edits are code changes; a second runtime for one user | Medium. **DEFER**. |
| `cedar-policy/cedar` | Apache-2.0 | v4.16.0, 2026-12-16 | Rust policy language and authorizer with bindings | Rust/other libraries, CLI | Library or service | Formal policy model; integration work | High. **REFERENCE**. |
| `casbin/casbin` | Apache-2.0 | Go 3.12.0, 2026-12-13 | Authorization library (RBAC/ABAC); multiple ports | Go library, model files | Library | Designed for multi-user access control; Dagsmith has no user model | Medium. **DEFER**. |
| `microsoft/agent-governance-toolkit` | MIT | v5.0.0, 2026-07-27 | Governance SDK: policy enforcement, identity, sandboxing, agent reliability features; README claims "one pip install, any framework" and OWASP Agentic Top 10 mapping | Python SDK, CLI | Fits Python | Vendor claims not independently tested; adopting a governance SDK adds a trust layer beside Dagsmith's code-defined safety | Medium. **REFERENCE** as threat checklist. |
| `microsoft/presidio` | MIT | 2.2.366; date not captured | PII detection/anonymization | Python API, Docker | spaCy models; moderate | Local analysis; model downloads | Low. **REFERENCE** if PII scrubbing before cloud calls is needed. |
| `google/gvisor` | Apache-2.0 | 20261230.0 | User-space application kernel for Linux containers | `runsc` runtime | Linux only; not applicable on Windows without Linux VM | Stronger isolation than runc; not a Windows control | High. **DEFER**. |
| `firecracker-microvm/firecracker` | Apache-2.0 | v1.19.0, 2026-12-17 | MicroVM monitor using KVM | API, CLI | Linux/KVM only; not on Windows | Strong isolation boundary; not deployable here | High. **DEFER**. |
| `e2b-dev/E2B` | Apache-2.0 | python-sdk 2.68.1, 2026-12-23 | Cloud sandboxes; self-host on Firecracker/Kubernetes | Python/JS SDK, API | Cloud by default; self-host needs Linux/KVM | Code leaves the machine in cloud mode; self-host is heavy | High. **DEFER**. |
| `daytonaio/daytona` | **No license file at root**; README says no longer maintained as of June 2026, moved to private codebase | README unmaintained | Development sandbox manager | CLI, API | n/a | No license; unmaintained | n/a. **AVOID**. |
| `langfuse/langfuse` | MIT except `ee/` under commercial terms | v4.107.0, 2026-12-29 | LLM observability built on ClickHouse and other services | Web UI, SDKs, OTLP endpoint | Multi-service stack; too heavy for workstation | Traces contain prompts and tool outputs; data governance needed | High. **DEFER**. |
| `promptfoo/promptfoo` | MIT-style permissive text | 0.128.0, 2026-12-13 | Prompt evaluation and red-team CLI/library | CLI, Node library, CI action | Node; light for API models; local model tests slower | Red-team probes include harmful prompts; keep results private | Low. **INTEGRATE candidate** for prompt-injection regression evals. |
| `NVIDIA/garak` | Apache-2.0 | v0.18.0, 2026-12-04 | LLM vulnerability scanner with probes and detectors | CLI, Python API | Python; CPU/GPU depending on probes | Generates adversarial prompts; safe offline against local models | Medium. **REFERENCE** for periodic red-team runs. |
| `Azure/PyRIT` | MIT | last commit 2026-03-25 | Microsoft risk-identification toolkit for generative AI | Python API | Python | Activity slower; may mirror internal repo? **not verified** | Medium. **REFERENCE**. |
| `protectai/llm-guard` | MIT | repository **archived**; last release 2025-05-19 | Input/output scanning | Python API, API server | - | Archived | n/a. **AVOID**. |
| `meta-llama/PurpleLlama` | **Llama 3.2 Community License** (not OSI) | last commit 2026-12-23 | Model-based safety classifiers and benchmarks | Python | Model downloads | License has acceptable-use and redistribution terms; do not bundle | Medium. **REFERENCE**. |
| `NVIDIA/NeMo-Guardrails` | Apache-2.0 | v0.25.0, 2026-11-19 | Runtime guardrail DSL and dialog flows | Python API, CLI | Python; moderate | DSL is another policy layer; models may call external services | Medium. **REFERENCE**. |
| `guardrails-ai/guardrails` | Apache-2.0 | v0.11.0, 2026-08-14 | Output validation and structured-generation framework | Python API, CLI | Light | Validation library, not a sandbox | Low. **REFERENCE**. |
| `invariantlabs-ai/mcp-scan` (branded **Snyk Agent Scan**) | Apache-2.0 | v0.7.6, 2026-12-24 | Scans agents, MCP servers and skills for prompt injection and vulnerabilities; README says no npm package is published | CLI; distribution per README | Python/uvx and standalone binary; light | Scans untrusted server definitions; read findings before installing any server | Low. **REFERENCE** if MCP is added. |
| `modelcontextprotocol/modelcontextprotocol` | Spec repository: MIT before 2026-07-28 release; Apache-2.0 from that release | active | MCP specification and schema | Spec, schema | Documentation | Security guidance: OAuth 2.1 for HTTP, audience-bound tokens, no token passthrough; tool descriptions and results are untrusted | Documentation. **REFERENCE** for admission policy. |
| `iterative/dvc` | Apache-2.0 | 3.68.0, 2026-12-25 | Data/model version control over git | CLI, Python API | Light, but Dagsmith artifacts already versioned in SQLite/git | Remote storage credentials are sensitive | Medium. **REFERENCE**. |
| `NixOS/nix` | LGPL-2.1 | 2.36.1, 2026-12-13 | Reproducible package and system builds | CLI, language | Windows support weak; WSL needed | Strong reproducibility, high learning and setup cost | High. **DEFER**. |

---

## 3. Cross-repository findings

### 3.1 Architecture patterns worth borrowing

1. **Explicit interrupt/checkpoint state.** LangGraph pairs `interrupt` with a checkpointer so a paused workflow resumes from durable state. Dagsmith already has durable tasks and "waits for you" semantics; the pattern to borrow is a typed, versioned suspended state per approval, not a framework.
2. **Deferred tools that await approval.** Pydantic AI and OpenAI Agents SDK document tools that pause for approval before execution. This maps cleanly to Dagsmith's `decisions` table with one-time, version-bound approvals.
3. **Risk-tiered confirmation.** OpenHands' confirmation policies (`AlwaysConfirm`, `NeverConfirm`, `ConfirmRisky`) plus a security analyzer suggest a future default for Dagsmith tools: classify each tool call by risk, auto-allow read-only, confirm writes and hardware, never allow self-approval.
4. **Separated workspace runtime.** OpenHands splits SDK, tools, workspace and agent server. Dagsmith's single runner is simpler, but any autonomous coding worker should use the same boundary: agent loop cannot touch host directly; workspace runtime executes; event stream records.
5. **Hash-pinned model and image releases.** Kokoro-FastAPI now validates model hashes and refuses to start on mismatch. This is directly applicable to Dagsmith's Ollama models, Kokoro model and any future STT/OCR model.
6. **Thin CI with local-style checks.** Ruff, pre-commit, gitleaks, pip-audit, zizmor and actionlint are single-purpose, permissive, and work on Windows and Linux. They are lower risk than adopting a CI server.

### 3.2 Maintenance risk

| Risk class | Repositories |
|---|---|
| Archived | `microsoft/autogen`, `FlowiseAI/Flowise`, `protectai/llm-guard`, `coqui-ai/TTS` (inactive, not archived at check), `rhasspy/piper` (archived, led to `piper1-gpl`) |
| Stalled or slow | `Aider-AI/aider`, `RooCodeInc/Roo-Code`, `continuedev/continue` (read-only), `FoundationAgents/MetaGPT`, `SWE-agent/SWE-agent` (superseded), `stanford-oval/storm`, `IDEA-Research/GroundingDINO`, `atopile/atopile`, `SimulIDE/SimulIDE`, `lamaalrajih/kicad-mcp`, `contextform/freecad-mcp`, `daytonaio/daytona`, `asg017/sqlite-vec` (alpha), `PyRIT` (last commit March 2026) |
| Renamed or rebranded | `ahujasid/blender-mcp` to `mcp-for-blender`; `invariantlabs-ai/mcp-scan` to Snyk Agent Scan; `microsoft/semantic-kernel` to Microsoft Agent Framework direction |
| License ambiguity | Flowise (root terms unclear), WiX (GitHub NOASSERTION), Open WebUI (custom, not OSI), n8n (fair-code), MinerU (Apache-2.0 plus terms), LiteLLM/Langfuse/Mastra (enterprise directories), PurpleLlama (community license) |

### 3.3 Dependency and platform weight

| Weight | Useful examples | Consequence on this workstation |
|---|---|---|
| Single binary or small CLI | Ruff, uv, gitleaks, zizmor, actionlint, cosign, Dependabot (hosted), Syft, OSV-Scanner, Ollama, whisper.cpp, Tesseract | Low disk and RAM; safe defaults. |
| Python library or small service | LangGraph, Pydantic AI, faster-whisper, Silero VAD, kicad-happy, SKiDL, promptfoo (Node) | Adds Python/Node packages but no daemon; pin versions. |
| Docker or multi-service stack | OpenHands, Dify, n8n, RAGFlow, Langfuse, vLLM, Gazebo, ROS 2 | Competes for 16 GB RAM and WSL2 memory; avoid alongside Dagsmith and a browser. |
| GPU/ML model stack | Docling, Marker, MinerU, PaddleOCR, Ultralytics, vLLM, 7B+ local LLM | Needs VRAM beyond 4 GB or long CPU waits; defer. |

### 3.4 Interface availability

| Interface | Repositories relevant to Dagsmith |
|---|---|
| CLI only | Ruff, gitleaks, pip-audit, OSV-Scanner, Syft, zizmor, actionlint, Tesseract, whisper.cpp, `kicad-cli`, `freecadcmd`, `pio`, `arduino-cli`, `ccx` |
| HTTP API / local server | Ollama, Kokoro-FastAPI, vLLM, LiteLLM, Open WebUI, Dify, n8n, LangGraph Platform (commercial), OpenHands agent server, GitHub/GitLab APIs. GitHub Actions, Wokwi |
| MCP | OpenHands, Codex, Cline, goose, Gemini CLI, Qwen Code, opencode, Kilo Code, kicad MCP servers, `neka-nat/freecad-mcp`, mcp-for-blender, wokwi-cli (experimental), Snyk Agent Scan (scanner). MCP is not a safety boundary; each server needs its own trust review. |
| Python API/library | LangGraph, CrewAI, Pydantic AI, OpenAI Agents SDK, smolagents, SKiDL, kicad-happy, faster-whisper, Silero VAD, OpenHands SDK, promptfoo (Node API), garak, PyRIT |
| Spec/documentation only | SLSA, MCP spec, Spec Kit, BMAD, OpenSpec, agent-os |

### 3.5 License flags that affect packaging

- **Do not bundle into a Dagsmith installer without separate legal analysis:** KiCad, Blender, Arduino CLI, Qucs-S, CircuitJS1, OpenSCAD, SimulIDE, Xyce, Forgejo, `piper1-gpl`, and any AGPL tool (Renovate, TruffleHog, Firecrawl, Ultralytics).
- **Network copyleft caution:** AGPL tools (Renovate, TruffleHog, Firecrawl, Ultralytics) trigger source-offer obligations if modified and offered as a network service. Running them as separate unmodified developer tools is different from embedding them.
- **Weak copyleft:** FreeCAD (LGPL-2.1), Semgrep (LGPL-2.1), SonarQube (LGPL-3.0), Nix (LGPL-2.1), Hypothesis (MPL-2.0). Separate-process use is compatible with Dagsmith D6; modifications to those projects must be handled under their licenses.
- **Repository has no root license (verified independently):** `marianodags/dagsmith` via GitHub API (`license: null`). Before distributing builds or accepting outside code, the owner should choose a license. MIT or Apache-2.0 matches the dependency mix; Apache-2.0 adds an explicit patent grant.

---

## 4. Repository-level recommendations for Dagsmith

### 4.1 Adopt now or next

| Repository | Action | Reason |
|---|---|---|
| `pre-commit/pre-commit`, `astral-sh/ruff`, `python/mypy`, `gitleaks/gitleaks`, `pypa/pip-audit` | **INTEGRATE** in repo and CI | Low effort, permissive licenses, catch common defects and secrets. |
| GitHub Actions with `zizmorcore/zizmor` and `rhysd/actionlint` | **REUSE** + **INTEGRATE** | Repository already on GitHub; static workflow checks improve supply-chain posture. |
| `actions/checkout` (pin SHA) and `pytest`, `vitest` already present | **REUSE** | No migration needed. |
| `HypothesisWorks/hypothesis`, `coverage.py`, `mutmut` | **INTEGRATE** selectively | Property tests for parsers/safety invariants; mutation testing only on safety-critical modules. |
| `velopack/velopack` or Inno Setup | **INTEGRATE / REUSE** later | Closes phase 10 installer gap with MIT or free source-available license; both Windows-native. |
| `tesseract-ocr/tesseract` | **INTEGRATE** | Closes OCR gap with CPU-only, Apache-2.0 engine. Tag OCR text separately from verbatim PDF quotes. |
| `SYSTRAN/faster-whisper` and `snakers4/silero-vad` | **INTEGRATE** | Closes STT gap; both permissive, lightweight, local. Pin revisions and hashes. |
| `aklofas/kicad-happy` | **INTEGRATE candidate** after spike | Pure Python, permissive, independent review; verify output quality and overlap with KiCad ERC. |
| `promptfoo/promptfoo` | **INTEGRATE candidate** | Automated injection/regression tests for assistant and auditor. |
| `gitleaks` | **INTEGRATE** | Pre-commit and history scan; `detect-secrets` is slower-moving. |

### 4.2 Keep as reference only

LangGraph, CrewAI, AG2, Microsoft Agent Framework, OpenAI Agents SDK, Google ADK, Pydantic AI, smolagents, OpenHands, Codex CLI, Cline, goose, Qwen Code, opencode, Kilo Code, mini-swe-agent, Spec Kit, BMAD, OpenSpec, tscircuit, SKiDL, kicad-mcp servers, FreeCAD MCP servers, CadQuery, build123d, OPA, Cedar, AGT, Snyk Agent Scan, Semgrep (until CodeQL availability changes), promptfoo, garak, Presidio.

### 4.3 Defer or avoid

- **Defer:** Temporal, Prefect, Dagster, Airflow, Dify, RAGFlow, LlamaIndex, Qdrant, Chroma, sqlite-vec, Docling, Marker, MinerU, PaddleOCR, OpenCV, ROS 2, Gazebo, MuJoCo, Blender, OpenFOAM, Wokwi CLI, GitHub Copilot-style cloud agents, Jenkins, GitLab CI, Woodpecker, Dagger, Tekton, Argo CD, Langfuse, DVC, Nix, OPA, Cedar, Casbin, E2B, gVisor, Firecracker, SonarQube, Renovate, TruffleHog, Crawl4AI, Firecrawl, GPT Researcher.
- **Avoid:** archived or unlicensed repositories: `contextform/freecad-mcp`, `daytonaio/daytona`, `FlowiseAI/Flowise`, `microsoft/autogen` (for new work), `continuedev/continue`, `RooCodeInc/Roo-Code`, `protectai/llm-guard`, `coqui-ai/TTS`, `lamaalrajih/kicad-mcp`, `stanford-oval/storm`, `SIMetrix`? proprietary not repository, `Ultralytics` embedding, `piper1-gpl` embedding, `TruffleHog` embedding.

### 4.4 Integration sequence

1. Repository gate: license, SECURITY/CONTRIBUTING, pre-commit, Ruff, mypy, gitleaks, pip-audit, GitHub Actions, zizmor, actionlint, Dependabot, CodeQL (or Semgrep if private).
2. Packaging: Velopack or Inno Setup, signed GitHub Release, SBOM via CycloneDX; defer auto-update verification work until an installer exists.
3. SDLC subsystem: implement change request, verification and release records using existing artifact/decision/audit tables; use Spec Kit/OpenSpec field ideas only.
4. Knowledge and voice: Tesseract, faster-whisper, Silero VAD; pin model hashes.
5. Engineering: real QSPICE/LTspice validation against known circuits; FreeCAD headless scripts; kicad-happy spike.
6. Governance: MCP admission policy and prompt-injection regression tests; no policy engine adoption.

---

## 5. Sources checked (accessed 2026-12-30)

### 5.1 Dagsmith local and GitHub

- Local: `README.md`, `docs/ARCHITECTURE.md`, `docs/OPEN_SOURCE_RESEARCH.md`, `docs/SAFETY_AND_SECURITY.md`, `docs/LIMITATIONS_REGISTER.md`, `docs/IMPLEMENTATION_ROADMAP.md`, `docs/TOOL_INTEGRATIONS.md`, `docs/electronics/EDA_TOOL_REGISTRY.md`, `docs/CHANGELOG.md`, `backend/requirements.txt`, `backend/requirements-tools.txt`, `frontend/package.json`, `backend/dagsmith/knowledge.py`, repository tree.
- GitHub REST: `https://api.github.com/repos/marianodags/dagsmith`.

### 5.2 License, release and commit sources

Each repository below was checked at its GitHub page. License text was fetched at `https://raw.githubusercontent.com/<owner>/<repo>/HEAD/<license-file>`; release and commit activity at `https://github.com/<owner>/<repo>/releases.atom` and `https://github.com/<owner>/<repo>/commits.atom`.

- Orchestration: `https://github.com/langchain-ai/langgraph`, `https://github.com/crewAIInc/crewAI`, `https://github.com/ag2ai/ag2`, `https://github.com/microsoft/autogen`, `https://github.com/microsoft/agent-framework`, `https://github.com/microsoft/semantic-kernel`, `https://github.com/openai/openai-agents-python`, `https://github.com/google/adk-python`, `https://github.com/pydantic/pydantic-ai`, `https://github.com/run-llama/llama_index`, `https://github.com/huggingface/smolagents`, `https://github.com/FoundationAgents/MetaGPT`, `https://github.com/mastra-ai/mastra`, `https://github.com/temporalio/sdk-python`, `https://github.com/temporalio/temporal`, `https://github.com/PrefectHQ/prefect`, `https://github.com/dagster-io/dagster`, `https://github.com/apache/airflow`, `https://github.com/n8n-io/n8n`, `https://github.com/langgenius/dify`, `https://github.com/FlowiseAI/Flowise`.
- Coding agents: `https://github.com/OpenHands/OpenHands`, `https://github.com/openai/codex`, `https://github.com/anthropics/claude-code`, `https://github.com/cline/cline`, `https://github.com/block/goose`, `https://github.com/google-gemini/gemini-cli`, `https://github.com/QwenLM/qwen-code`, `https://github.com/sst/opencode`, `https://github.com/Kilo-Org/kilocode`, `https://github.com/Aider-AI/aider`, `https://github.com/RooCodeInc/Roo-Code`, `https://github.com/continuedev/continue`, `https://github.com/SWE-agent/SWE-agent`, `https://github.com/SWE-agent/mini-swe-agent`, `https://github.com/SWE-bench/SWE-bench`.
- CI/CD and quality: `https://github.com/actions/checkout`, `https://github.com/nektos/act`, `https://github.com/dagger/dagger`, `https://github.com/jenkinsci/jenkins`, `https://github.com/woodpecker-ci/woodpecker`, `https://github.com/go-gitea/gitea`, `https://codeberg.org/forgejo/forgejo`, `https://github.com/pre-commit/pre-commit`, `https://github.com/astral-sh/ruff`, `https://github.com/python/mypy`, `https://github.com/eslint/eslint`, `https://github.com/nedbat/coverage.py`, `https://github.com/boxed/mutmut`, `https://github.com/HypothesisWorks/hypothesis`, `https://github.com/microsoft/playwright`, `https://github.com/pytest-dev/pytest`, `https://github.com/vitest-dev/vitest`, `https://github.com/conventional-changelog/commitlint`, `https://github.com/commitizen-tools/commitizen`, `https://github.com/semantic-release/semantic-release`, `https://github.com/googleapis/release-please`, `https://github.com/changesets/changesets`, `https://github.com/orhun/git-cliff`, `https://github.com/astral-sh/uv`, `https://github.com/pypa/hatch`, `https://github.com/gitleaks/gitleaks`, `https://github.com/Yelp/detect-secrets`, `https://github.com/trufflesecurity/trufflehog`, `https://github.com/pypa/pip-audit`, `https://github.com/google/osv-scanner`, `https://github.com/anchore/syft`, `https://github.com/aquasecurity/trivy`, `https://github.com/CycloneDX/cyclonedx-python`, `https://github.com/ossf/scorecard`, `https://github.com/sigstore/cosign`, `https://github.com/in-toto/in-toto`, `https://github.com/zizmorcore/zizmor`, `https://github.com/rhysd/actionlint`, `https://github.com/renovatebot/renovate`, `https://github.com/semgrep/semgrep`, `https://github.com/PyCQA/bandit`, `https://github.com/SonarSource/sonarqube`, `https://github.com/velopack/velopack`, `https://github.com/pyinstaller/pyinstaller`, `https://github.com/beeware/briefcase`, `https://github.com/jrsoftware/issrc`, `https://github.com/wixtoolset/wix`. SLSA specification: `https://slsa.dev/spec/v1.2/`.
- Process frameworks: `https://github.com/github/spec-kit`, `https://github.com/bmad-code-org/BMAD-METHOD`, `https://github.com/Fission-AI/OpenSpec`, `https://github.com/buildermethods/agent-os`, `https://github.com/npryce/adr-tools`.
- Engineering: `https://github.com/KiCad/kicad-source-mirror`, `https://github.com/ra3xdh/qucs_s`, `https://github.com/pfalstad/circuitjs1`, `https://github.com/SimulIDE/SimulIDE`, `https://github.com/wokwi/wokwi-cli`, `https://github.com/tscircuit/tscircuit`, `https://github.com/atopile/atopile`, `https://github.com/devbisme/skidl`, `https://github.com/aklofas/kicad-happy`, `https://github.com/blwfish/kicad-mcp`, `https://github.com/mixelpixx/KiCad-MCP-Server`, `https://github.com/lamaalrajih/kicad-mcp`, `https://github.com/neka-nat/freecad-mcp`, `https://github.com/contextform/freecad-mcp`, `https://github.com/ahujasid/blender-mcp`, `https://github.com/CadQuery/cadquery`, `https://github.com/gumyr/build123d`, `https://github.com/openscad/openscad`, `https://github.com/FreeCAD/FreeCAD`, `https://github.com/blender/blender`, `https://github.com/ros2/ros2`, `https://github.com/gazebosim/gz-sim`, `https://github.com/google-deepmind/mujoco`, `https://github.com/OpenFOAM/OpenFOAM-dev`, `https://github.com/platformio/platformio-core`, `https://github.com/arduino/arduino-cli`, `https://github.com/opencv/opencv`. Xyce license was a search summary from Sandia/Xyce material, not fetched from a repository file.
- AI, knowledge and voice: `https://github.com/ollama/ollama`, `https://github.com/ggml-org/llama.cpp`, `https://github.com/vllm-project/vllm`, `https://github.com/BerriAI/litellm`, `https://github.com/open-webui/open-webui`, `https://github.com/asg017/sqlite-vec`, `https://github.com/qdrant/qdrant`, `https://github.com/chroma-core/chroma`, `https://github.com/infiniflow/ragflow`, `https://github.com/pgvector/pgvector`, `https://github.com/facebookresearch/faiss`, `https://github.com/UKPLab/sentence-transformers`, `https://github.com/docling-project/docling`, `https://github.com/datalab-to/marker`, `https://github.com/opendatalab/MinerU`, `https://github.com/Unstructured-IO/unstructured`, `https://github.com/microsoft/markitdown`, `https://github.com/tesseract-ocr/tesseract`, `https://github.com/PaddlePaddle/PaddleOCR`, `https://github.com/SYSTRAN/faster-whisper`, `https://github.com/ggml-org/whisper.cpp`, `https://github.com/hexgrad/kokoro`, `https://github.com/remsky/Kokoro-FastAPI`, `https://github.com/snakers4/silero-vad`, `https://github.com/OHF-Voice/piper1-gpl`, `https://github.com/rhasspy/piper`, `https://github.com/coqui-ai/TTS`, `https://github.com/assafelovic/gpt-researcher`, `https://github.com/Future-House/paper-qa`, `https://github.com/stanford-oval/storm`, `https://github.com/firecrawl/firecrawl`, `https://github.com/unclecode/crawl4ai`, `https://github.com/ultralytics/ultralytics`, `https://github.com/IDEA-Research/GroundingDINO`.
- Security and governance: `https://github.com/open-policy-agent/opa`, `https://github.com/cedar-policy/cedar`, `https://github.com/casbin/casbin`, `https://github.com/microsoft/agent-governance-toolkit`, `https://github.com/microsoft/presidio`, `https://github.com/google/gvisor`, `https://github.com/firecracker-microvm/firecracker`, `https://github.com/e2b-dev/E2B`, `https://github.com/daytonaio/daytona`, `https://github.com/langfuse/langfuse`, `https://github.com/promptfoo/promptfoo`, `https://github.com/NVIDIA/garak`, `https://github.com/Azure/PyRIT`, `https://github.com/protectai/llm-guard`, `https://github.com/meta-llama/PurpleLlama`, `https://github.com/NVIDIA/NeMo-Guardrails`, `https://github.com/guardrails-ai/guardrails`, `https://github.com/invariantlabs-ai/mcp-scan`, `https://github.com/modelcontextprotocol/modelcontextprotocol`, `https://github.com/iterative/dvc`, `https://github.com/NixOS/nix`.

### 5.3 Documentation pages read

- OpenHands security guide: `https://docs.openhands.dev/sdk/guides/security.md`
- LangGraph interrupts: `https://docs.langchain.com/oss/python/langgraph/interrupts`
- OpenAI Agents SDK human-in-the-loop: `https://openai.github.io/openai-agents-python/human_in_the_loop/`
- Pydantic AI deferred tools: `https://ai.pydantic.dev/deferred-tools/`
- Microsoft Agent Framework overview: `https://learn.microsoft.com/en-us/agent-framework/overview/agent-framework-overview`
- MCP authorization and security: `https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization`, `https://modelcontextprotocol.io/specification/draft/basic/authorization/security-considerations`
- OWASP MCP Security Cheat Sheet: `https://cheatsheetseries.owasp.org/cheatsheets/MCP_Security_Cheat_Sheet.html`
- Kokoro-FastAPI README note (Nov 2026 model takeover demonstration): `https://github.com/remsky/Kokoro-FastAPI`
- Wokwi CI documentation and terms (search summary): `https://docs.wokwi.com/wokwi-ci/cli-usage`, `https://docs.wokwi.com/wokwi-ci/getting-started`, `https://wokwi.com/pricing`, `https://wokwi.com/license`
- GitHub CodeQL action: `https://github.com/github/codeql-action`; GitHub Docs on billing and code scanning (search summary)
- Inno Setup license text: `https://raw.githubusercontent.com/jrsoftware/issrc/HEAD/license.txt`
- PyInstaller licensing: `https://raw.githubusercontent.com/pyinstaller/pyinstaller/HEAD/COPYING.txt`

### 5.4 Items not verified

- Exact current EULA clauses for LTspice, QSPICE, TINA-TI and Proteus.
- Xyce license from a primary Sandia page (search summary only).
- ROS 2 per-package license files (core Apache-2.0 known by convention, not re-checked here).
- WiX Toolset and Flowise root license terms.
- PyRIT repository activity relative to any upstream mirror.
- Wokwi CLI release tag discrepancy (v0.29.1 release feed vs. v0.30.0 commit text).
- `basedpyright` repository path and license (raw fetch returned 404; omitted from recommendations).
- Buildkite, AllSpice, Circuit Mind, CELUS, Flux, Quilter, Zoo pricing and API terms.
- Pricing and tier details for hosted GitHub Actions beyond public-repository availability reported in GitHub docs search summaries.
