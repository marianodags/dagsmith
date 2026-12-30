# Competitive Product Analysis

**Subject:** Dagsmith, local Windows 11 AI engineering laboratory
**Research date:** 2026-12-30
**Scope:** categories A-F of the research brief: (A) AI engineering platforms, AI CAD, electronics and simulation; (B) multi-agent frameworks; (C) software engineering agents; (D) engineering software integrations; (E) AI, knowledge and voice; (F) security and agent governance, including CI/CD and SDLC tooling.
**Constraint honoured:** no proposal replaces the Dagsmith Core orchestrator, the safety runner or the versioned artifact model. Dagsmith is treated as the fixed platform; this document evaluates what surrounds it.

---

## 1. Method and evidence rules

- Facts come from primary sources where possible: GitHub repository files and license texts fetched from `raw.githubusercontent.com` at the repository's default branch, GitHub REST metadata, GitHub release and commit Atom feeds, official documentation pages, and vendor pages.
- Every GitHub-derived license and activity date was read on 2026-12-30. Activity means the newest release feed entry and newest commit feed entry on that date, not a promise about the future.
- Where a claim comes from a search-result summary and the primary page was not opened, it is marked **(search summary)**.
- Where no primary source was read, the text says **not verified**.
- Pricing is volatile. Prices appear only when a vendor page or an official doc was read; otherwise the cell says **not verified**.
- License statements are a plain reading of the license files, not legal advice.

### Dagsmith baseline observed in the repository

| Item | Observed state (2026-12-30) | Source |
|---|---|---|
| Backend | FastAPI 0.169.1, Pydantic 2.14.4, SQLAlchemy 2.1.10, Alembic 1.20.1, SQLite; pinned `backend/requirements.txt` (12 packages); tools env `.venv-tools` (PlatformIO 6.2.0, ziglang 0.17.1) | `backend/requirements.txt`, `backend/requirements-tools.txt` |
| Frontend | React 19.3, Vite 8.4, TypeScript 7.1, Tailwind 4.3, three 0.188, Vitest 5.1, Testing Library 16.3 | `frontend/package.json` |
| Orchestrator | Custom, database-backed (`backend/dagsmith/core.py`); decision D2 rejects LangGraph; 22 agents per architecture doc | `docs/ARCHITECTURE.md` |
| Artifacts and approvals | Versioned JSON artifacts, immutable `decisions`, `audit_logs`, one-time approvals, `made_with` provenance; rule-based audit verdicts (PASS/FAIL/BLOCKED/NOT TESTED/NOT APPLICABLE) | `docs/DATABASE_DESIGN.md`, `docs/CHANGELOG.md` |
| Safety | One program runner; no shell; argument lists; Windows job object (4 GB, 256 processes, time, 200 KB output); Docker Python sandbox (no network, read-only, 512 MB, 1 CPU, 64 processes, 60 s); single install token; keys in Windows keychain | `docs/SAFETY_AND_SECURITY.md` |
| Knowledge | SQLite FTS5 (`porter unicode61`, `bm25`), quote text checked word for word; no vector index; no OCR | `backend/dagsmith/knowledge.py`, `docs/LIMITATIONS_REGISTER.md` |
| Voice | Own KokoroTTS container on `localhost:7860`, voice `am_liam`; faster-whisper not installed; no VAD | `docs/TOOL_INTEGRATIONS.md`, L33/L34 |
| Engineering tools | 19 capabilities listed; 18-tool EDA registry; only KiCad 10 and ngspice 47 are driven end to end; LTspice and QSPICE adapters tested only with stand-in files | `docs/TOOL_INTEGRATIONS.md`, `docs/electronics/EDA_TOOL_REGISTRY.md`, L44 |
| Tests | 43 backend test files, 27 frontend test files; `pytest` and `vitest run` exist | repository tree |
| Repository | Public GitHub repo `marianodags/dagsmith` (GitHub API: `private: false`, `license: null`, pushed 2026-12-30); 6 commits in local log; changelog version "0.5.0, not released yet" | GitHub API, `git log`, `docs/CHANGELOG.md` |
| SDLC gaps (observed) | No `.github/` workflows, no CI config, no pre-commit config, no `pyproject.toml`, no ruff/mypy/coverage config, no `LICENSE` file, no CONTRIBUTING/SECURITY policy, no release tags or automation, no dependency bot, no SAST/secret scanning, no installer or auto-update (phase 10) | repository scan |
| Hardware | Windows 11, Ryzen 7 5700U, RTX 3050 Ti Laptop 4 GB VRAM, 16 GB RAM, 512 GB SSD; Docker 29.8.2 installed (WSL2 backend) | brief, `docs/WORKSTATION_ASSESSMENT.md` |

The SDLC gap is structural, not cosmetic. Dagsmith stores requirements, plans, audit verdicts and releases of design artifacts, but it has no change-request -> branch -> verification -> release pipeline, and the repository itself has no automated gate at all. Every recommendation below targets that boundary without touching the Core design.

---

## 2. Executive summary

1. **Do not replace the Core orchestrator.** LangGraph, CrewAI, Microsoft Agent Framework, OpenAI Agents SDK and similar tools are mature, but Dagsmith already implements the hard parts that matter at single-user scale: durable task state in SQLite, dependencies, approvals tied to artifact versions, retries, restart policy and audit. LangGraph's value (checkpointers, interrupts, graph branching) duplicates existing behaviour; its durable-execution ecosystem is justified only if workflows become dynamic or multi-user.
2. **The highest-value missing layer is repository SDLC, not more AI.** Dagsmith has no CI, no pre-commit, no license, no dependency automation and no release packaging. GitHub Actions, Ruff, mypy, pre-commit, Dependabot, gitleaks, pip-audit and CodeQL are low-effort and do not consume GPU or much local RAM (GitHub-hosted standard runners for public repositories per GitHub docs search summary). This is a days-scale change with the largest risk reduction.
3. **A thin in-product SDLC subsystem is justified, built in house.** It should extend artifacts, decisions and audit logs with change requests, requirement-to-test links, pinned environment records and release gates evaluated by rules, mirroring the existing rule-based audit. Do not add Jira, GitLab, Jenkins or a spec-driven agent framework for this. Borrow patterns from GitHub Spec Kit, OpenSpec and BMAD only.
4. **Packaging and update are the second real gap.** Velopack (MIT) or Inno Setup (free license, source-available) fits the Windows desktop install/update gap. PyInstaller is GPL-2.0 with a bootloader exception and is workable but carries more license reading than Velopack. SLSA provenance and Sigstore signing are cheap to add later on GitHub Actions.
5. **Engineering tool adoption should stay narrow and license-aware.** Keep ngspice and KiCad as the only validated engines. Add kicad-happy (MIT, pure Python, no KiCad required) as an independent review layer if it is useful after a spike. Verify QSPICE (free proprietary, Windows 10/11, free for commercial use per DigiKey product page read via search summary; Qorvo license text not opened) on the known circuits already planned in the roadmap. Treat Wokwi CLI as opt-in only: it uploads firmware to Wokwi's cloud to simulate, needs an API token, and its MCP support is experimental. Do not embed GPL/AGPL tools; keep the D6 rule (separate process only).
6. **AI/voice additions should be small, pinned and local.** faster-whisper (MIT) for STT, Silero VAD (MIT) for speech segmentation, Tesseract (Apache-2.0) for scanned-datasheet OCR, and a pinned digest/model commit for the existing KokoroTTS container. The November 2026 hexgrad/Kokoro-82M account-takeover demonstration, documented in Kokoro-FastAPI's README, is a direct warning for Dagsmith's unpinned weights dependency; upstream now hard-codes model hashes.
7. **Reject heavy stacks on this hardware.** vLLM, local document-VLM stacks (Docling/Marker/MinerU with Torch models), Langfuse, RAGFlow, Dify, n8n, and Gazebo/ROS 2 full stacks do not fit comfortably in 16 GB RAM plus a 4 GB GPU alongside the existing app. They are deferred, not dismissed.
8. **Security posture is already strong for a single-user local tool; the remaining gaps are supply chain and MCP.** Dagsmith's one-runner, code-defined permission, one-time approval and data-treated-as-data rules remain the right architecture. Add CI-time secret scanning, dependency audit, SBOM generation and pinned action SHAs. If MCP is ever added, follow the MCP Authorization spec (OAuth 2.1 for HTTP transports, no token passthrough, audience-bound tokens) and the OWASP MCP Security Cheat Sheet; treat every MCP tool description and tool result as untrusted input.
9. **License risk is concentrated in a few popular tools.** Renovate, TruffleHog, Firecrawl and Ultralytics are AGPL-3.0. KiCad, Blender, Arduino CLI, Piper (current repo), CircuitJS1 and Qucs-S are GPL. n8n is fair-code (Sustainable Use License). Open WebUI uses a custom license. LiteLLM, Langfuse and Mastra mix permissive core with enterprise directories. Dagsmith is public and currently has **no license**, which by default means all rights reserved; the owner should choose one before adding third-party code or distributing builds.

---

## 3. Category A: AI engineering platforms, AI CAD, electronics and simulation

### A1. AI-first hardware platforms (commercial)

| Product | Verified facts | Fit and verdict |
|---|---|---|
| **AllSpice** (AllSpice.io) | Commercial hardware collaboration platform with design review, diffs, releases, and an AI review agent (DRCY) that checks schematics against datasheets; vendor page says it can run self-hosted with your own models and tokens, and exposes API/headless access **(search summary, vendor page not opened)** | Enterprise price point, cloud/account model, not compatible with a free local-only lab. **REFERENCE** for the "review cites datasheet page" pattern; Dagsmith's auditor already quotes evidence. |
| **Flux** | Browser ECAD with AI assistant; proprietary; free tier; no public self-host outside a partner programme **(search summary)** | Cloud only, closed format. **DEFER**. Dagsmith's KiCad files stay local and are the better long-term asset. |
| **CELUS** | Requirements -> reference schematic + BOM; free tier with AI credits, paid credits; cloud; hands off to Altium/Cadence/Siemens/Fusion/KiCad **(search summary)** | No local engine, no simulation. **REFERENCE**. |
| **Circuit Mind** (ACE, AVE) | Schematic generation and datasheet review; private cloud, on-prem or air-gapped; sales-led pricing; exports to Altium, OrCAD, System Capture, Xpedition **(search summary)** | Enterprise. **DEFER**. |
| **JITX** | Circuit as Python; generates schematic/layout; free for open-source CERN OHL-Permissive v2 designs; CLI with agent skills; exports to KiCad **(search summary)** | Interesting "design as code" reference. Closed otherwise. **REFERENCE**. |
| **Quilter, DeepPCB** | AI placement/routing services; Quilter free tier for personal/academic; self-hosted option stated **(search summary)** | No local free engine verified. **DEFER**. |
| **Traceformer (formerly SnapEDA), SnapMagic, Zoo Text-to-CAD** | Component search/data and AI-assisted CAD; exact API terms and pricing **not verified** today | Do not build on unverified APIs. **DEFER**. |

### A2. Open-source "design as code" and review tools (primary sources)

| Project | License | Activity (2026-12-30) | What it does | Verdict |
|---|---|---|---|---|
| **tscircuit** (`tscircuit/tscircuit`) | MIT | v0.0.3395, 2026-12-30; daily commits | React/TypeScript electronics-as-code: schematic, PCB, 2D/3D preview, autorouter | **REFERENCE**. Node/React pipeline fits Dagsmith's frontend but adds a second electronics stack beside KiCad. Revisit only if generated circuits must be code-diffable. |
| **atopile** (`atopile/atopile`) | MIT | v0.14.1004, 2026-02-12; last commit 2026-03-11 | `.ato` language + compiler, KiCad-native layout | **DEFER**. Activity has slowed (no commits in ~9 months). |
| **SKiDL** (`devbisme/skidl`) | MIT | release 3.1.0, 2026-12-20 | Python circuit description -> netlist for KiCad/other EDA | **REFERENCE**. Pure Python, aligns with Dagsmith's deterministic netlist writer; possible source of conventions for future generated circuits. |
| **kicad-happy** (`aklofas/kicad-happy`) | MIT | v3.0.3, 2026-12-20 | Python KiCad design review; README says no required packages and works without KiCad; CI workflow present | **INTEGRATE candidate** after a spike: independent review beside the model auditor; low dependency weight; MIT. |
| **blwfish/kicad-mcp** | MIT | v0.19.0, 2026-12-12 | MCP server driving KiCad for schematic/layout/routing | **REFERENCE**. MCP surface is not needed while Dagsmith calls KiCad CLI directly under its runner. |
| **mixelpixx/KiCad-MCP-Server** | MIT | v2.10.0, 2026-12-03 | MCP server for KiCad automation | **REFERENCE**. |
| **lamaalrajih/kicad-mcp** | MIT | last commit 2025-10-17 | Earlier KiCad MCP server | **REFERENCE**; stale. |
| **neka-nat/freecad-mcp** | MIT | v0.1.35, 2026-12-24 | MCP control of FreeCAD; scripts, inspection, FEM | **REFERENCE**. FreeCAD's own CLI remains the cleaner route under the safety runner. |
| **contextform/freecad-mcp** | **No license file** | last commit 2025-08-15 | FreeCAD MCP | **Reject** for reuse: no license grants rights. |
| **mcp-for-blender** (repo `ahujasid/blender-mcp`, formerly blender-mcp) | GPL-3.0 | last commit 2026-12-29 | Third-party MCP bridge to Blender (not made by Blender) | **REFERENCE**. GPL-3.0 plus Blender GPL; do not embed. |
| **CadQuery / build123d** | Apache-2.0 (both verified) | active projects | Python parametric CAD kernels (OCCT) | **REFERENCE**. FreeCAD remains the installed CAD tool; no second kernel needed. |
| **OpenSCAD** | GPL-2.0 with CGAL exception (COPYING verified) | active | Script-based solid CAD | **REUSE as separate program** if ever needed; do not link. |

### A3. Circuit simulators

Dagsmith's registry already tracks 18 tools and their license readings (`docs/electronics/EDA_TOOL_REGISTRY.md`, read 2026-12-29). This section adds verified vendor and repository facts and an adoption view.

| Tool | License (verified unless noted) | Automation surface | Verified facts (2026-12-30) | Fit for Dagsmith |
|---|---|---|---|---|
| **ngspice** | Modified BSD (per Dagsmith registry) | CLI batch, shared library | Installed as KiCad's `ngspice.dll` (v47); already used for netlists and the electronics lab | **REUSE** as primary engine. Keep strict netlist parser (L46). |
| **QSPICE** (Qorvo) | Free proprietary; license text not read by Dagsmith | GUI + batch; Windows only | DigiKey product page (search summary): free for commercial, educational and personal use; Windows 10 64-bit or 11; 4 GB RAM minimum, 16 GB recommended; ~100 MB disk. Qorvo's own license page was not opened, so the exact clauses remain **not verified** | **INTEGRATE candidate** after the owner reads the license. Windows-native, light install, fits hardware. Existing adapter is experimental only (stand-in files). |
| **LTspice** (Analog Devices) | Free proprietary; LTspice license restricts some uses (LTspice license text via ltwiki: not licensed for semiconductor manufacturers; redistribution allowed) | CLI batch (`-b`), netlist conversion (`-netlist`), GUI | Windows; batch mode documented; version-specific EULA **not verified** | **INTEGRATE candidate** for ADI/LT vendor models only; keep separate-process rule. The existing experimental adapter needs a real run against known circuits. |
| **Qucs-S** (`ra3xdh/qucs_s`) | GPL-2.0 (GitHub API) | GUI front end; drives ngspice, Xyce, SpiceOpus, Qucsator (README via search summary) | v26.1.1 era; last commit 2026-12-29; stars ~1.5k. Headless CLI **not verified** | **REFERENCE**. Good GUI for humans; no automation surface Dagsmith needs. |
| **Xyce** (Sandia) | GPL-3.0 **(search summary; not re-verified)** | CLI, parallel | Large-scale SPICE | **DEFER**. Dagsmith's circuits are small; install size and co-simulation value are not justified yet. |
| **Falstad / CircuitJS1** (`pfalstad/circuitjs1`) | GPL-2.0 (GitHub API) | Browser/Java app; no headless API verified | Active: commits 2026-12-29/30 | **REFERENCE** for interactive learning; not a validation engine. |
| **SimulIDE** (`SimulIDE/SimulIDE`) | GPL-3.0 on GitHub repo (Dagsmith registry lists AGPL-3; official tool license not re-verified) | GUI | GitHub fork last commit 2021-11-04 | **DEFER** (stale, no automation). |
| **Micro-Cap 12** | Freeware, no key (per vendor download page via search summary); closed source | GUI | Vendor closed in 2019; versions 10-12 free, no updates | **REFERENCE**; legacy only. |
| **TINA-TI** (TI) | Free proprietary (license text not read, per Dagsmith registry) | GUI | Vendor download; exact terms **not verified** | **DEFER**. |
| **LTspice alternatives / SIMetrix-SIMPLIS Elements** | Commercial; free Elements edition | GUI | Per Dagsmith registry: allowed at work, not with education license | **DEFER**. |
| **Proteus** (Labcenter) | Commercial | GUI + VSM co-simulation | Dagsmith registry: unavailable, commercial | **DEFER** (cost). |
| **Altium Designer** | Commercial | GUI, scripting API | Dagsmith registry: no license assumed | **DEFER**. Files could be exported, not driven. |
| **CircuitLab** | Paid service; Pro/Enterprise for commercial use (vendor membership page) | Browser only; public API **not verified** | Memberships include Pro and Enterprise tiers | **DEFER** (cloud, subscription, no local engine). |
| **EveryCircuit** | Proprietary; $5/month or $15 one-time; free tier limited to 5 components (vendor site) | Browser/mobile | No API verified | **REFERENCE** only. |
| **Tinkercad Circuits** | Proprietary service; terms not read by Dagsmith; educational | Browser | Simplified simulator + Arduino/micro:bit blocks; account required (search summary) | **REFERENCE** only. |
| **CRUMB** | Proprietary, sold on Steam (Dagsmith registry) | GUI | No automation verified | **REFERENCE** only. |

### A4. Robotics and simulation

| Tool | License | Activity | Verified constraints | Verdict |
|---|---|---|---|---|
| **ROS 2** (`ros2/ros2`) | Per-package; core packages Apache-2.0 **(API license field: none at repo root; per-package verified by repo convention only, not re-checked today)** | `release-lyrical-20261217` | Windows support exists for some distributions but is not verified for this workstation; install footprint and DDS networking are heavy | **DEFER** until a robot exists. |
| **Gazebo** (`gazebosim/gz-sim`) | Apache-2.0 | `gz-sim10_10.8.0`, 2026-12-23 | Existing Dagsmith research (2026-12-28) says the one-command start does not work on Windows | **DEFER**; keep the in-repo arithmetic digital twin (no external dependency) as the default simulation. |
| **MuJoCo** (`google-deepmind/mujoco`) | Apache-2.0 | active | Lightweight physics, Python bindings | **REFERENCE** if dynamics simulations beyond the microfactory are ever needed. |
| **OpenFOAM** | GPL-3.0-or-later (`COPYING` verified) | active | Linux-first; Windows via WSL/containers | **REFERENCE** / **DEFER**. |

---

## 4. Category B: Multi-agent frameworks

Verified facts: license from repository license file; activity from release/commit feeds on 2026-12-30.

| Framework | License | Latest release / commit | Architecture and capabilities | Assessment for Dagsmith |
|---|---|---|---|---|
| **LangGraph** (`langchain-ai/langgraph`) | MIT | releases 2026-12-29; commits 2026-12-30 (very active) | Low-level graph orchestration with checkpointers (SQLite/Postgres), interrupts/human-in-the-loop, streaming, subgraphs; LangSmith/LangGraph Platform commercial around it | **REFERENCE / DEFER**. Closest conceptual fit, but Dagsmith already stores task graph state, approvals and decisions in SQLite with its own restart policy (D9). Adopting it would replace Core, which is out of scope. Revisit only if workflow branching becomes dynamic. Study its interrupt checkpointer design. |
| **CrewAI** (`crewAIInc/crewAI`) | MIT | 1.15.56, 2026-12-27; Python >=3.10,<3.14 | Role/task crews, flows, high-level abstractions; heavy dependency tree | **REFERENCE**. Role crews are what Dagsmith's 22 fixed specialist agents already are; swapping would add dependencies without new capability. |
| **AG2** (`ag2ai/ag2`) | Apache-2.0 | v1.4.4, 2026-12-18 | Successor to AutoGen's community fork; group chats, tools | **DEFER**. No gap it fills. |
| **Microsoft Agent Framework** (`microsoft/agent-framework`) | MIT | python-1.29.0, 2026-12-18; commits 2026-12-30 | Successor to Semantic Kernel and AutoGen; agents, workflows, Azure integration, human-in-the-loop patterns | **REFERENCE**. Watch only. |
| **AutoGen** (`microsoft/autogen`) | Repo `LICENSE` is CC-BY-4.0; `LICENSE-CODE` is MIT | **Repository archived** (GitHub API, archived: true); last release python-v0.7.5, 2025-09-30 | Research framework | **Do not adopt**; archived and superseded. |
| **Semantic Kernel** | MIT | python-1.48.0, 2026-12-08 | README: "Semantic Kernel is now Microsoft Agent Framework" | **Do not adopt**. |
| **OpenAI Agents SDK** (`openai/openai-agents-python`) | MIT | v0.30.0, 2026-12-24 | Agents, handoffs, guardrails, sessions, tracing; human-in-the-loop approvals documented; sandbox agents documented | **REFERENCE**. Useful design notes for approval flow and guardrails. |
| **Google ADK** (`google/adk-python`) | Apache-2.0 | v1.40.0, 2026-12-18 | Agent Development Kit 2.0; workflow agents, evaluation | **REFERENCE**. |
| **Pydantic AI** (`pydantic/pydantic-ai`) | MIT | daily commits; 2026-12-30 | Typed agent loop; docs document deferred tools for approval flows | **REFERENCE**. Dagsmith already pins Pydantic 2.14; patterns (typed outputs, deferred tools) are worth reading. |
| **LlamaIndex** (`run-llama/llama_index`) | MIT | v0.14.26, 2026-11-13 | RAG framework, indexes, query engines | **REFERENCE / DEFER**. Dagsmith's FTS5 + exact-quote design (D7, L51) is adequate for one person's library; LlamaIndex adds an indexing stack, not needed now. |
| **smolagents** (`huggingface/smolagents`) | Apache-2.0 | v1.26.2, 2026-12-24 | Code-writing agents, ~1k lines core | **REFERENCE** for minimal surface area. Dagsmith's Code Lab already owns code execution policy. |
| **MetaGPT** (`FoundationAgents/MetaGPT`) | MIT | v0.8.2, 2025-03-09; last commit 2026-01-21 | Role-based software company simulation | **Do not adopt** (stale). |
| **Mastra** (`mastra-ai/mastra`) | Apache-2.0 except `ee/` directories (commercial license file) | releases 2026-12-18; commits 2026-12-30 | TypeScript agent/workflow framework | **REFERENCE**. Wrong runtime (TS only), mixed license. |
| **Temporal** (Python SDK `temporalio/sdk-python`; server `temporalio/temporal`) | MIT (both) | SDK 1.38.0, 2026-12-09 | Durable execution server with event history, retries, timers; requires running a Temporal server | **REFERENCE / DEFER**. Durable execution is the one thing Dagsmith's 200-line orchestrator will eventually lack if tasks grow long or distributed. A local Temporal server is a second service to operate; not justified for one user now. |
| **Prefect** | Apache-2.0 | 3.9.10.dev4 nightly, 2026-12-30 | Python data/workflow orchestration, server + workers | **DEFER**. |
| **Dagster** | Apache-2.0 | 1.13.35, 2026-12-18 | Asset-oriented orchestrator | **DEFER**. |
| **Apache Airflow** | Apache-2.0 | provider releases 2026-12-24 | DAG scheduler, scheduler/webserver/DB stack | **DEFER** (too heavy, wrong shape). |
| **n8n** | Sustainable Use License (fair-code; `.ee` requires enterprise license) | v2, 2026-12-30 | Visual workflow automation with AI nodes | **DEFER**. Fair-code is not OSI open source; a Node service; Dagsmith's agent loop belongs in Python. |
| **Dify** | Apache-2.0 (LICENSE file verified) | v1.21.1, 2026-12-25 | Visual LLM app/agent/RAG platform, Docker stack | **REFERENCE / DEFER**. Would duplicate knowledge and agent systems; heavy compose stack. |
| **Flowise** | Mixed: enterprise dirs under commercial license; rest per repository LICENSE | **Repository archived** (GitHub API); last release 2026-07-29 | Visual LLM builder | **Do not adopt** (archived). |

**Category B conclusion.** None of the frameworks offers a capability Dagsmith lacks today. The two ideas worth borrowing are (a) explicit interrupt/approval states with resumable checkpoints (LangGraph, OpenAI Agents SDK) and (b) deferred tools that pause for approval (Pydantic AI). Both fit the existing `decisions` and `artifact` tables.

---

## 5. Category C: Software engineering agents

These agents operate on repositories. Dagsmith's need is two-fold: (1) a coding worker that can implement changes to Dagsmith itself or to firmware/software inside a project folder; (2) a component for an SDLC subsystem where a change request is executed in an isolated worktree with human approval before merge. They are not competitors to the Core orchestrator; they are workers.

| Agent | License | Activity (2026-12-30) | Interfaces | Sandboxing / HITL | Fit on this workstation | Verdict |
|---|---|---|---|---|---|---|
| **OpenHands** (`OpenHands/OpenHands`) | MIT | v1.60.0 Dec 2026 (existing research); commits 2026-12-29 | Web UI, CLI, Python SDK (`openhands-sdk`, `openhands-tools`, `openhands-workspace`), REST/WebSocket agent server, MCP | Docker/remote workspaces; confirmation policies `AlwaysConfirm`, `NeverConfirm`, `ConfirmRisky`; security analyzer (docs.openhands.dev) | Docker already installed; needs Linux containers (WSL2); model cost or local model quality | **REFERENCE / DEFER**. Best open design to copy for the SDLC worker: SDK + ephemeral Docker workspace + confirmation policy. Embedding it would duplicate Dagsmith's orchestrator. Could be run as an external worker later. |
| **OpenAI Codex CLI** (`openai/codex`) | Apache-2.0 | 0.181.0-alpha.34, 2026-12-28 | Terminal agent; headless modes; MCP | Local OS sandboxing; exact Windows sandbox support **not verified** | Requires model access (OpenAI account or compatible); Rust binary | **REFERENCE / REUSE as developer tool**. Good candidate for the maintainer to use on Dagsmith's own repo, not to embed. |
| **Claude Code** (`anthropics/claude-code`) | Proprietary (Anthropic Commercial Terms) | v2.1.358, 2026-12-24 | Terminal, IDE, MCP | Permission prompts; sandbox details not verified | Subscription/API cost | **REFERENCE** (proprietary; cost). |
| **Cline** (`cline/cline`) | Apache-2.0 | v4.1.30, 2026-12-16 | IDE extension, CLI (interactive and headless), MCP | Approval prompts; checkpoints | Node/VS Code | **REFERENCE**. |
| **goose** (`block/goose`) | Apache-2.0 | v1.64.0, 2026-12-17 | CLI/desktop, MCP-native, Rust; ACP support in progress | Permission modes | Cross-platform binary | **REFERENCE**. |
| **Gemini CLI** (`google-gemini/gemini-cli`) | Apache-2.0 | v0.76.0-nightly, 2026-12-18 | Terminal, MCP | Sandbox options (Docker/Podman on Linux/macOS; Windows details not verified) | Free tier personal Google account is a cloud dependency | **REFERENCE**. |
| **Qwen Code** (`QwenLM/qwen-code`) | Apache-2.0 | v0.35.0, 2026-12-30 | Terminal, MCP | Permission prompts | Works with Qwen models and OpenAI-compatible endpoints incl. local Ollama | **REFERENCE**. Pairs with local models; quality at 7B is the limiting factor. |
| **opencode** (`sst/opencode`) | MIT | v2.7.0, 2026-12-29 | Terminal, client/server, MCP | Permission model | Node/Bun | **REFERENCE**. |
| **Kilo Code** (`Kilo-Org/kilocode`) | MIT | JetBrains 7.2.1, 2026-12-28; README: `main` takes no new features, `v2` branch | VS Code/JetBrains/CLI | Approval prompts | Node | **REFERENCE**. |
| **Aider** (`Aider-AI/aider`) | Apache-2.0 | v0.86.3.dev, 2026-02-12; last commit 2026-05-22 | Terminal pair programmer; git-native commit loop | No sandbox; user reviews diffs | Python, low footprint | **REFERENCE**. Activity has stalled since May 2026. |
| **Roo Code** (`RooCodeInc/Roo-Code`) | Apache-2.0 | v3.54.0, 2026-05-15; last commit 2026-05-15 | VS Code extension | Approval prompts | Node | **Do not adopt** (inactive since May 2026). |
| **Continue** (`continuedev/continue`) | Apache-2.0 | v2.1.0, 2026-06-19; README: repository no longer actively maintained and read-only | IDE extension + CLI | - | - | **Do not adopt** (read-only). |
| **SWE-agent** (`SWE-agent/SWE-agent`) | MIT | v1.1.0, 2025-05-22; last commit 2026-07-16 | Research harness | Docker | - | **Do not adopt**; README says development moved to **mini-swe-agent** (`SWE-agent/mini-swe-agent`, MIT, v3.1.0 2026-12-18). |
| **SWE-bench** (`SWE-bench/SWE-bench`) | MIT | v5.0.1, 2026-08-18 | Evaluation harness/dataset | Docker | Very heavy to run locally | **DEFER** as an evaluation reference, not a product component. |

**Category C conclusion.** No coding agent should be embedded into Dagsmith Core. If an autonomous coding worker is added to an SDLC subsystem, it should be a replaceable adapter that receives (a) a git worktree or clone, (b) a task brief with acceptance tests, (c) a model endpoint, and returns a diff plus logs; execution occurs in the existing Docker sandbox or a dedicated container; merge happens only through a human decision recorded in `decisions`. OpenHands' architecture is the best blueprint; a smaller path is a local agent CLI run headless with a restricted toolset, but Windows sandbox guarantees for those CLIs are unverified.

---

## 6. Category D: Engineering software integrations

Status relative to Dagsmith comes from `docs/TOOL_INTEGRATIONS.md` and `docs/electronics/EDA_TOOL_REGISTRY.md`. Integration mechanics are assessed against Dagsmith's constraints: no shell, argument lists, separate process, strict file parsers, Windows 11, and 16 GB RAM.

| Tool | Status in Dagsmith today | License and verified facts | Automation path | Integration complexity | Security notes | Verdict |
|---|---|---|---|---|---|---|
| **KiCad** (10.0.9 installed) | Partly supported: schematic + ERC; board creation with own router; no KiCad simulation | GPL-3.0-or-later (repo LICENSE); active, 11.0.0-rc1 2026-12-15 | CLI (`kicad-cli`), Python API (`pcbnew`) not used; project files are text | Already integrated for schematic and ERC | GPL: separate program rule (D6) is satisfied | **REUSE**. Extend only via CLI; do not link `pcbnew` into Dagsmith. |
| **ngspice** | In use (47 via KiCad) | Modified BSD (registry) | CLI batch; strict netlist subset | Done | Netlist parser blocks `.include`, `.lib`, `.control` (L46) | **REUSE**. |
| **LTspice** | Experimental adapter; stand-in files only (L44) | Free proprietary; batch CLI `-b`, `-netlist`; license text via ltwiki (not licensed for semiconductor manufacturers) | `LTspice -b file.cir`; parse `.log`/`.raw` | Low to medium: needs real-program validation and version pinning | EULA limits; do not redistribute installer | **INTEGRATE** only after the owner accepts the license; validate against known circuits (roadmap item 2). |
| **QSPICE** | Experimental adapter; stand-in files only | Free proprietary (DigiKey page: free incl. commercial; Windows 10/11; 100 MB; 4 GB RAM min); exact license text not read | Batch mode exists per community docs; exact CLI syntax **not verified** | Low to medium | License must be read; closed-source binary | **INTEGRATE candidate**; simplest new simulator on this workstation. |
| **TINA-TI** | Listed, unavailable | Free proprietary; terms not read | GUI; batch/CLI **not verified** | High if no CLI | Unknown license terms | **DEFER**. |
| **Proteus** | Listed, unavailable | Commercial | GUI + VSM; no CLI verified | High (cost, GUI automation) | Commercial license | **DEFER**. |
| **SimulIDE** | Listed, unavailable | GPL-3.0 (GitHub fork; registry says AGPL-3) | GUI | High (no CLI verified); upstream stale | Copyleft | **DEFER**. |
| **Falstad / CircuitJS1** | Listed, unavailable | GPL-2.0 | Browser only | n/a for automation | GPL | **REFERENCE**. |
| **Qucs (original)** | Listed, unavailable | GPL (registry) | GUI, stale | High | - | **REFERENCE**. |
| **Qucs-S** | Listed, unavailable | GPL-2.0 | GUI front end to ngspice/Xyce/SpiceOpus/Qucsator | High (no headless CLI verified) | GPL | **REFERENCE**. |
| **CircuitLab** | Listed, unavailable | Paid service (memberships; Pro for commercial) | Browser only | n/a | Cloud upload of designs | **DEFER**. |
| **Altium Designer** | Listed, unavailable | Commercial | GUI/scripting | High | Commercial | **DEFER**. |
| **Micro-Cap 12** | Listed, unavailable | Freeware, no key; closed source; unsupported since 2019 (search summary) | GUI | High; no automation verified | Unsupported binary | **REFERENCE**. |
| **CRUMB** | Listed, unavailable | Proprietary (Steam) | GUI | High | - | **REFERENCE**. |
| **Tinkercad Circuits** | Listed, unavailable | Proprietary web service; terms unread | Browser | n/a | Cloud, account | **REFERENCE**. |
| **EveryCircuit** | Listed, unavailable | Proprietary; $5/mo or $15 lifetime | Browser/mobile | n/a | Cloud | **REFERENCE**. |
| **ROS 2** | Not installed | Per-package licenses (core Apache-2.0, not re-verified today) | `ros2` CLI, rclpy, DDS | High on Windows; large install; network middleware | DDS discovery on LAN; needs isolation | **DEFER** until a robot project exists. |
| **Gazebo** | Not installed | Apache-2.0 | `gz sim` CLI, server/transport | High; Windows support per existing research does not start with one command | Physics server opens ports | **DEFER**. |
| **PlatformIO** | In use (6.2.0; ESP32 + AVR installed) | Apache-2.0 | `pio run`, `pio test` | Done | Telemetry disabled in Dagsmith config; never uploads | **REUSE**. |
| **Arduino CLI** | Self-test only (1.6.1, no core) | GPL-3.0 | `arduino-cli` compile/upload | Low for compile; board uploads need physical approval | GPL: keep as separate installed program, never bundle into an installer | **REUSE as separate program**; PlatformIO remains primary builder. |
| **ESP-IDF** | Not installed | Apache-2.0 with bundled components under other licenses **(not verified today)** | `idf.py` | Medium to high (toolchain size, Python env) | Large download | **DEFER** until an ESP-IDF project needs it. |
| **OpenCV** | Not installed | Apache-2.0 (repo LICENSE); 5.1.0, 2026-11-07 | Python bindings | Low; ~tens of MB | Native code parsing untrusted images | **DEFER** (microfactory vision already uses pure code; adopt when camera work resumes). |
| **CalculiX** | In use (2.23 via FreeCAD) | GPL (separate program; version not re-verified) | `ccx` solver | Done (one bar case) | GPL separate process | **REUSE**. |
| **FreeCAD** | Self-test only (26.3.0) | LGPL-2.1 (repo LICENSE) | `freecadcmd` console; macros | Low to medium | LGPL: linking Python macros is fine; do not redistribute modified binaries without source | **INTEGRATE candidate** for non-bar geometry via headless scripts; no agent uses it yet (observed). |
| **Blender** | Not integrated | GPL-3.0 (COPYING states GPL) | `blender --background --python` | Medium | GPL: separate program only | **DEFER** (3D visuals are symbolic today). |
| **Docker** | Installed (29.8.2), sandbox tested | Apache-2.0 (not re-verified today) | CLI/API | Done | WSL2 kernel shared; L52 caveat | **REUSE**. |

**Category D conclusion.** Dagsmith's 18-tool registry and state machine (levels 1-8) are already the right structure. The next engineering gains, in order, are: (1) validate LTspice or QSPICE with real programs against known circuits, (2) FreeCAD headless capability for geometry beyond one bar, (3) OpenCV when camera/vision work returns, (4) nothing for ROS 2/Gazebo until hardware exists.

---

## 7. Category E: AI, knowledge and voice

| Area | Product | License | Activity (2026-12-30) | Verified capability | Assessment for Dagsmith |
|---|---|---|---|---|---|
| Local LLM runtime | **Ollama** | MIT | v0.41.0-rc1, 2026-12-30 | Local model server, HTTP API; already used | **REUSE**. 4 GB VRAM means 7B Q4 partly offloaded (L2: ~2 min first load); prefer 3-4B models for speed, keep grants for larger cloud models. |
| Local LLM runtime | **llama.cpp** | MIT | b13816, 2026-12-30 | C/C++ inference; Ollama's engine lineage not verified | **REFERENCE**. No direct integration needed. |
| Serving | **vLLM** | Apache-2.0 | v0.36.0, 2026-12-25 | High-throughput GPU serving; Linux/CUDA oriented | **DEFER**. Built for multi-user GPU serving; wrong for 4 GB Windows laptop. |
| Gateway | **LiteLLM** | MIT core; `litellm/enterprise/` under separate commercial license | v1.117.0-rc.1, 2026-12-30 | Unified OpenAI-compatible proxy for 100+ LLMs | **REFERENCE**. Dagsmith's one HTTP provider module (D4) already handles two wire formats; LiteLLM adds a service and mixed license for little gain. |
| Chat UI | **Open WebUI** | Custom "Open WebUI License" (BSD-3 style with name-endorsement restriction in clause 3) | v0.14.3, 2026-12-18 | Self-hosted UI over Ollama/OpenAI APIs | **REFERENCE**. Dagsmith has its own UI; custom license adds review burden. |
| Orchestration | **Temporal / Prefect / Dagster** | MIT / Apache-2.0 / Apache-2.0 | active | Durable workflow services | **DEFER** (see Category B). |
| Embeddings / vector | **sqlite-vec** (`asg017/sqlite-vec`) | Apache-2.0 | v0.1.10-alpha.4, 2026-05-18 (pre-1.0) | SQLite extension for vector search | **DEFER**. If semantic recall is ever needed, this stays inside Dagsmith's single-file DB; pre-1.0 status argues for waiting or vendoring carefully. |
| Embeddings / vector | **Qdrant** | Apache-2.0 | v1.21.0, 2026-12-21 | Vector DB server | **DEFER**. D7 stands: FTS5 is enough for one library. |
| Embeddings / vector | **Chroma** | Apache-2.0 | latest 2026-10-22; commits 2026-11-28 | Embedded/client-server vector DB (Python/JS) | **DEFER**. Adds a dependency layer; review hardware footprint before use. |
| Embeddings / vector | **pgvector / FAISS / sentence-transformers** | PostgreSQL License / MIT / Apache-2.0 | active | Vector search in Postgres; ANN library; embedding models | **REFERENCE**. Postgres is not tested in Dagsmith (database doc). |
| RAG platform | **RAGFlow** | Apache-2.0 | nightly, 2026-12-30 | Document-centric RAG engine with deep parsing | **DEFER** (heavy stack). |
| Document conversion | **Docling** (`docling-project/docling`) | MIT | v2.159.2, 2026-12-23 | PDF/office -> structured markdown; ML layout models | **DEFER**. Torch-based models compete with the 4 GB GPU and 16 GB RAM; current `pypdf` handles text PDFs. |
| Document conversion | **Marker** (`datalab-to/marker`) | Apache-2.0 | v2.2.1, 2026-12-07 | PDF/office -> markdown/JSON; leans on ML models | **DEFER** (same hardware reason). |
| Document conversion | **MinerU** | "Apache License 2.0 ... subject to additional terms" (repo LICENSE) | 4.5.8, 2026-12-30 | PDF/office parsing | **DEFER**. Additional terms need review before any use. |
| Document conversion | **Unstructured** | Apache-2.0 | 0.27.40, 2026-12-20 | Partitioning/chunking for many formats | **REFERENCE**. |
| Document conversion | **MarkItDown** (`microsoft/markitdown`) | MIT | 0.1.10, 2026-12-03 | Many formats -> Markdown; README warns it performs I/O with process privileges | **REFERENCE**. Light option for DOCX/XLSX ingestion later, run on untrusted files only inside the sandbox. |
| OCR | **Tesseract** (`tesseract-ocr/tesseract`) | Apache-2.0 | 5.5.6, 2026-12-19 | Classic OCR, CPU, Windows builds exist | **INTEGRATE candidate**. Directly closes L10/L35 (scanned datasheets). Low RAM; deterministic; no ML runtime. |
| OCR | **PaddleOCR** | Apache-2.0 | v3.8.0, 2026-12-03 | Deep-learning OCR | **DEFER** (heavier runtime). |
| STT | **faster-whisper** (`SYSTRAN/faster-whisper`) | MIT | 1.2.1, 2025-10-31; commits 2026-12-21 | CTranslate2 Whisper; CPU/GPU | **INTEGRATE**. Already the planned choice (L33). Use `small` or `base` int8; pin model revision and verify SHA256. |
| STT | **whisper.cpp** (`ggml-org/whisper.cpp`) | MIT | v1.9.6, 2026-11-30 | C/C++ Whisper, CPU-first | **REFERENCE**. Lower-friction install option if CTranslate2 wheels misbehave on Windows. |
| TTS | **Kokoro** (`hexgrad/kokoro`, Kokoro-82M) | Apache-2.0 | last commit 2025-08-06 | Open-weight 82M TTS | **REUSE** (already running in own container). Pin the Hugging Face model commit and verify weight hashes. |
| TTS | **Kokoro-FastAPI** (`remsky/Kokoro-FastAPI`) | Apache-2.0 | v0.11.1, 2026-12-29 | Dockerized OpenAI-compatible `/v1/audio/speech`; CPU/GPU images; hard-coded model hash validation; README documents the Nov 2026 hexgrad/Kokoro-82M account-takeover demonstration | **REFERENCE / REUSE choice**. Do not run a second TTS. Adopt its hash-pinning practice and, if the owner's container already derives from it, update to a signed release image and pin by digest. |
| TTS | **Piper** (`OHF-Voice/piper1-gpl`) | GPL-3.0 | v1.9.3, 2026-12-28 | Fast local neural TTS | **REFERENCE**. GPL-3.0 argues against embedding; separate binary only. |
| TTS | **Coqui TTS** (`coqui-ai/TTS`) | MPL-2.0 | last commit 2024-02-10 | Research TTS | **Do not adopt** (unmaintained). |
| VAD | **Silero VAD** (`snakers4/silero-vad`) | MIT | v6.3, 2026-11-23 | Lightweight voice activity detection (ONNX) | **INTEGRATE** with push-to-talk/STT; tiny footprint. |
| Research automation | **GPT Researcher** (`assafelovic/gpt-researcher`) | Apache-2.0 | v3.9.1, 2026-12-27 | Automated web research reports, multi-agent | **REFERENCE / DEFER**. Web access widens the prompt-injection surface and needs a network policy the current runner deliberately lacks (L5). |
| Research automation | **PaperQA2** (`Future-House/paper-qa`) | Apache-2.0 | v2026.08.12, 2026-08-12 | Scientific RAG with citations | **REFERENCE**. Citation discipline matches Dagsmith's quote checking; not needed for one library. |
| Research automation | **STORM** (`stanford-oval/storm`) | MIT | v1.1.0, 2025-01-23; last commit 2025-09-30 | Wikipedia-style article generation | **Do not adopt** (stale). |
| Web fetch | **Crawl4AI** (`unclecode/crawl4ai`) | Apache-2.0 | v0.9.7, 2026-12-24 | Headless-browser scraping -> markdown | **DEFER**. Needs a browser and network egress; if used, isolated container + domain allowlist + untrusted-data handling. |
| Web fetch | **Firecrawl** (`firecrawl/firecrawl`) | AGPL-3.0 | v2.11.992, 2026-12-30 | Web scraping API, self-host or cloud | **DEFER**. AGPL and/or cloud egress. |
| CV | **OpenCV** | Apache-2.0 | 5.1.0, 2026-11-07 | Image processing | **DEFER** until camera work resumes (see Category D). |
| CV | **Ultralytics YOLO** | AGPL-3.0 | v8.4.267, 2026-12-30 | Object detection/segmentation | **Avoid** unless a commercial license is bought. AGPL is hostile to embedding. |
| CV | **Grounding DINO** | Apache-2.0 | last commit 2024-08-12 | Open-set detection | **Do not adopt** (stale). |

**Category E conclusion.** Keep Ollama, the existing cloud providers, SQLite FTS5 and the owner's KokoroTTS. The three justified additions are faster-whisper, Silero VAD and Tesseract; all are light, permissive and CPU-friendly. Pin every downloaded model by revision and hash; the Kokoro incident makes that concrete.

---

## 8. Category F: Security, agent governance and SDLC

### F1. Policy and permissions

| Option | License | Verified facts | Verdict for a single-user local app |
|---|---|---|---|
| **Hard-coded rules + reviewed code** (current Dagsmith model) | n/a | Safety topics and permission classes live in code, not editable tables (`docs/DATABASE_DESIGN.md`, D8) | **KEEP**. For one user, code-reviewed policy is stronger than an editable database table, and the safety runner cannot be bypassed by callers (itself refuses board commands). |
| **Open Policy Agent** (`open-policy-agent/opa`) | Apache-2.0 | v1.23.3, 2026-12-16; Rego policy engine, CLI + Go library + REST | **DEFER**. Useful if policy becomes numerous or multi-user; a second runtime for little gain now. |
| **Cedar** (`cedar-policy/cedar`) | Apache-2.0 | v4.16.0, 2026-12-16; Rust policy language with bindings | **REFERENCE**. |
| **Casbin** | Apache-2.0 | Go 3.12.0, 2026-12-13 | **DEFER** (RBAC/ABAC for multi-user; Dagsmith has no users table yet). |
| **Microsoft Agent Governance Toolkit** (`microsoft/agent-governance-toolkit`) | MIT | v5.0.0, 2026-07-27; README: policy enforcement, identity, sandboxing, SRE for agents; "One pip install, any framework"; OWASP Agentic Top 10 mapping is a vendor claim | **REFERENCE**. Useful threat checklist; adopting a whole governance SDK contradicts the thin, audited core. |

### F2. Sandboxing and isolation

| Option | License | Verified facts | Verdict |
|---|---|---|---|
| **Docker container** (current) | Docker engine Apache-2.0 (not re-verified today) | Already used: no network, read-only, 512 MB, 1 CPU, 64 pids, 60 s; tested against real attacks. Shares WSL2 kernel (L52) | **KEEP**. Cap WSL2 memory in `.wslconfig` so builds/sandbox do not starve the 16 GB host. |
| **gVisor** | Apache-2.0 | 20261230.0; Linux only | **Not applicable on Windows** without a Linux VM. **DEFER**. |
| **Firecracker** | Apache-2.0 | v1.19.0, 2026-12-17; Linux/KVM only | **Not applicable on Windows**. |
| **E2B** | Apache-2.0 | python-sdk 2.68.1, 2026-12-23; cloud sandboxes + self-host on Firecracker/K8s | **DEFER** (cloud data exposure; self-host needs Linux/KVM). |
| **Daytona** (`daytonaio/daytona`) | No license file at root | README: "no longer maintained" as of June 2026, core moved to private codebase | **Do not adopt**. |

### F3. Human-in-the-loop (HITL) patterns

| Source | Verified pattern | Relevance |
|---|---|---|
| Dagsmith (current) | Immutable one-time `decisions` bound to artifact version; approvals bound to file SHA-256, port and board; ten-minute expiry; assistant cannot approve | **KEEP**; this is stronger than most frameworks. |
| **OpenHands** | Confirmation policy (`AlwaysConfirm`, `NeverConfirm`, `ConfirmRisky`) plus a security analyzer that assigns risk (docs.openhands.dev) | Good model if Dagsmith later allows agents to call tools with side effects: risk tier per action, confirm above threshold. |
| **LangGraph** | `interrupt` + checkpointer resume (docs.langchain.com) | Maps to Dagsmith's "interrupted work waits for you" (D9). No code adoption needed. |
| **OpenAI Agents SDK** | Tool approval flow with pause/approve/resume (docs) | Reference. |
| **Pydantic AI** | Deferred tools awaiting approval (docs) | Reference. |

### F4. MCP security and tool governance

Verified from the MCP specification (modelcontextprotocol.io, revision 2025-11-25) and the OWASP MCP Security Cheat Sheet:

- Authorization is **optional** in MCP overall; for HTTP-based transports the spec defines OAuth 2.1, Protected Resource Metadata (RFC 9728), resource indicators (RFC 8707), PKCE, and requires audience-bound tokens. **Token passthrough is forbidden.** STDIO servers should not use this flow; credentials come from the environment. Source: MCP Authorization spec pages.
- Risks: tool poisoning and rug pulls (tool descriptions are model input), prompt injection via tool results, confused deputy, session hijack, malicious local servers executing with user privileges, SSRF through fetch tools, install-time code execution. OWASP cheat sheet adds: treat every MCP server as an independent trust domain, show full install command and get consent, least-privilege credentials per server, validate all inputs, do not trust tool descriptions, log all tool calls.
- Scanning: **Snyk Agent Scan** (repo `invariantlabs-ai/mcp-scan`, Apache-2.0, release snapshot 2026-12-24) scans agents, MCP servers and skills for prompt injection and vulnerabilities; README says no npm package is published; install via `uvx` or standalone binary.
- **Dagsmith relevance:** Dagsmith is not an MCP client today. If MCP is added to reach KiCad/FreeCAD/Blender servers, the minimum bar is: pinned allowlist of servers with exact command lines, stdio servers inside the Docker sandbox or restricted runner, per-server scoped credentials (never shared), tool-result text handled as untrusted data (Dagsmith already does this for library text), explicit user consent per new server/tool definition hash, and scanning with Snyk Agent Scan. Reject unvetted marketplace servers.

### F5. Prompt injection, red-teaming and guardrails

| Tool | License | Activity | Use |
|---|---|---|---|
| **garak** (`NVIDIA/garak`) | Apache-2.0 | v0.18.0, 2026-12-04 | LLM vulnerability scanner (190+ probes per README). **REFERENCE**; optional offline red-team runs against the local model and Dagsmith prompts. |
| **PyRIT** (`Azure/PyRIT`) | MIT | last commit 2026-03-25 | Microsoft's risk identification tool. **REFERENCE**. |
| **promptfoo** (`promptfoo/promptfoo`) | MIT-style license (permissive text) | 0.128.0, 2026-12-13 | Eval + red-team CLI. **INTEGRATE candidate** for regression evals of prompts and injection-resistance of the assistant/auditor; runs with any HTTP provider, fits CPU. |
| **NeMo Guardrails** (`NVIDIA/NeMo-Guardrails`) | Apache-2.0 (SPDX headers) | v0.25.0, 2026-11-19 | Runtime guardrail DSL; adds dependency/runtime. **REFERENCE**; Dagsmith's rule layer is code. |
| **Guardrails AI** | Apache-2.0 | v0.11.0, 2026-08-14 | Output validation framework. **REFERENCE**. |
| **LLM Guard** (`protectai/llm-guard`) | MIT | **archived**; last release 2025-05-19 | Input/output scanners. **Do not adopt**. |
| **PurpleLlama / Llama Guard** (`meta-llama/PurpleLlama`) | Llama 3.2 Community License (not OSI) | last commit 2026-12-23 | Model-based safety classifier. **REFERENCE**; Llama license has acceptable-use terms, avoid bundling. |

### F6. Secrets, supply chain, reproducibility

| Tool | License | Verified facts | Recommendation |
|---|---|---|---|
| **gitleaks** | MIT | v8.30.1, 2026-03-21; README: "feature complete", security patches only | **INTEGRATE** in pre-commit and CI. |
| **detect-secrets** (Yelp) | Apache-2.0 | v1.5.0, 2024-05-06; last commit 2026-04-02 | **REFERENCE** (slow). |
| **TruffleHog** | **AGPL-3.0** | v3.101.0, 2026-12-22 | **Avoid** embedding; AGPL. |
| **pip-audit** (`pypa/pip-audit`) | Apache-2.0 | v2.10.1, 2026-06-10 | **INTEGRATE** in CI for `backend/requirements.txt`. |
| **OSV-Scanner** (`google/osv-scanner`) | Apache-2.0 | v2.8.1, 2026-12-22 | **INTEGRATE candidate** if lockfile coverage across ecosystems is wanted. |
| **Dependabot** (GitHub) | GitHub-hosted service (proprietary; terms not read) | Native GitHub feature; free on public repos (GitHub docs via search) | **REUSE** for `pip`, `npm`, `github-actions`, `docker` ecosystems. |
| **Renovate** | **AGPL-3.0** | 45.60.0, 2026-12-30 | **DEFER**; AGPL self-hosted bot, and Dependabot already covers the need. |
| **Syft** (`anchore/syft`) | Apache-2.0 | v1.58.0, 2026-12-16 | **INTEGRATE** (optional) to emit SBOM at release. |
| **Trivy** | Apache-2.0 | v0.77.0, 2026-12-01 | **DEFER** (SBOM/vuln scanner; larger; no containers are published by Dagsmith). |
| **CycloneDX Python** (`CycloneDX/cyclonedx-python`) | Apache-2.0 | v9.0.2, 2026-12-01 | **INTEGRATE candidate** for SBOM in CI. |
| **OpenSSF Scorecard** | Apache-2.0 | v5.7.0, 2026-11-19 | **REFERENCE**; useful once branch protection and CI exist. |
| **SLSA** | Spec under Community Specification License 1.0 | v1.2, 2025-11-24 | **REFERENCE**; provenance for release artifacts at level 1-2 is achievable with GitHub Actions. |
| **in-toto** | Apache-2.0 | v3.1.0-rc, 2026-05-04 | **DEFER**. |
| **Sigstore cosign** | Apache-2.0 | v3.1.7, 2026-12-17 | **DEFER** until signed releases exist. |
| **DVC** | Apache-2.0 | 3.68.0, 2026-12-25 | **REFERENCE**. Dagsmith's evidence is small JSON in SQLite plus git revisions; data versioning is not the gap. |
| **Nix** | LGPL-2.1 | 2.36.1, 2026-12-13 | **DEFER** (Windows support is weak; not a fit). |
| **uv** | Apache-2.0 | 0.14.0, 2026-12-17 | **INTEGRATE** for locked, reproducible Python installs and CI speed (`uv sync --locked`). README already recommends uv. |
| **OpenTelemetry / Langfuse** | Langfuse: MIT except `ee/` (commercial) | Langfuse v4.107.0, 2026-12-29; Copyright line names ClickHouse, Inc. | **DEFER**. `ai_calls`, `audit_logs` and usage tables already exist; Langfuse adds a multi-service stack. |

### F7. CI/CD candidates

| System | License | Verified facts | Fit for Dagsmith |
|---|---|---|---|
| **GitHub Actions** | Hosted service (proprietary); `actions/checkout` is MIT; other actions and CodeQL terms not re-read | Repository already on GitHub, public (`marianodags/dagsmith`), so hosted standard runners are free for public repos (GitHub docs via search). Windows and Linux runners available. CodeQL code scanning is free for public repos; private repos need GitHub Code Security (paid). `act` (MIT, v0.2.99) runs workflows locally in Docker. zizmor (MIT, v1.34.0) and actionlint (MIT, v1.7.12) audit workflows | **REUSE (primary CI)**. No infrastructure to run; Windows runner for backend `pytest` and frontend build; Linux runner for fast lint/type/SBOM jobs. Pin third-party actions to full commit SHAs (zizmor enforces). Do not self-host a runner on the workstation: it would expose the dev machine to repository-triggered jobs. |
| **GitLab CI** | GitLab Community Edition core MIT; `ee/` commercial (LICENSE verified); hosted gitlab.com is a paid service for private projects | `.gitlab-ci.yml`, runners | **DEFER**. No reason to leave GitHub; moving would be a migration with no product benefit. |
| **Jenkins** | MIT (repo LICENSE) | 2.596, 2026-12-22; Java servlet app; plugins are separately licensed | **DEFER**. JVM + plugin patching burden is disproportionate for one developer. |
| **Woodpecker CI** | Apache-2.0 | 3.21.0, 2026-11-25; container-based pipelines, lightweight, Docker agents | **REFERENCE**. Reasonable only if Dagsmith moved to Gitea/Forgejo. |
| **Gitea Actions / Forgejo Actions** | Gitea MIT (LICENSE verified); Forgejo GPL-3.0 (Codeberg LICENSE verified) | Compatible Actions syntax | **DEFER**. |
| **Dagger** | Apache-2.0 | v1.0.0, 2026-12-21 | **DEFER**. Container-based pipeline engine; needs Docker and adds a layer over Actions. |
| **Tekton / Argo CD** | Apache-2.0 (both verified) | Kubernetes-native CI/CD and GitOps | **Not applicable**; no Kubernetes and 16 GB RAM. |
| **Buildkite** | Agent license not verified today | Hosted orchestration + agents | Not evaluated. |

**Category F conclusion.** The main security work is not buying a policy engine. It is: add supply-chain gates to the repository (gitleaks, pip-audit, Dependabot, pinned actions, zizmor/actionlint), pin models and container digests, and write down an MCP admission policy before any MCP server is allowed. Dagsmith's runtime safety model (one runner, code-defined permissions, one-time approvals, strict parsers, sandbox) already exceeds what most agent frameworks ship by default.

---

## 9. Hardware feasibility on the target workstation

Hardware: Ryzen 7 5700U (8 cores/16 threads, 15 W class), RTX 3050 Ti Laptop 4 GB VRAM, 16 GB RAM, 512 GB SSD, Windows 11. Estimates below are engineering judgement from known model sizes, marked as estimates.

| Workload | Verdict | Notes |
|---|---|---|
| Existing FastAPI + SQLite + React dev server | Fits | Baseline. |
| Kokoro-82M TTS | Fits | 82M parameters; existing container already runs; CPU or GPU. Pin image digest. |
| faster-whisper `small`/`base` int8 | Fits (estimate) | ~244M/74M params; well under 2 GB VRAM; CPU fallback acceptable for dictation. Avoid `large-v3` on 4 GB VRAM. |
| Small embedding model (if ever added) | Fits (estimate) | 30-110M params on CPU; only if `sqlite-vec` or similar is adopted. |
| 7B Q4 local LLM via Ollama | Tight | Existing experience: first load ~2 min, partial GPU offload; context limited by default (L2, L14). |
| 3-4B Q4 local LLM | Fits (estimate) | Better latency for routing/classification; useful for cheap SDLC triage tasks. |
| Codex/OpenHands/CI containers (WSL2) | Conditional | Each container consumes RAM from the same 16 GB; cap WSL2 in `.wslconfig` (e.g., 4-6 GB) and avoid running builds, Kokoro, Ollama and a browser-heavy agent at once. |
| Docling/Marker/MinerU or local VLMs | No | Torch + multi-GB weights compete with everything else; CPU inference is slow. |
| vLLM | No | Linux/CUDA serving stack, not a laptop runtime. |
| Gazebo + ROS 2 GUI | Likely no (estimate) | Windows friction documented in existing research; heavy; wait for a robot. |
| Langfuse / RAGFlow / Dify / n8n self-hosted | No / defer | Several services plus ClickHouse/Postgres/Redis; not reasonable on 16 GB alongside the lab. |
| Jenkins | No / defer | JVM service plus plugins for no gain over hosted Actions. |
| Blender (small scenes) / FreeCAD | Fits | Usable; FreeCAD headless is light. |
| Wokwi CLI | Fits | Lightweight client; cloud-side simulation (firmware uploaded). |

---

## 10. License risk register

| License class | Products in this analysis | Obligation if Dagsmith distributes builds |
|---|---|---|
| Permissive (MIT, Apache-2.0, BSD, ISC) | LangGraph, CrewAI (MIT), AG2, MAF, OpenAI Agents SDK, ADK, Pydantic AI, LlamaIndex, smolagents, OpenHands, Codex CLI, Cline, goose, Gemini CLI, Qwen Code, opencode, Kilo Code, Aider, mini-swe-agent, Ruff, uv, pre-commit, commitlint, commitizen, semantic-release, release-please, changesets, coverage.py, Playwright, pytest, Vitest, kicad-happy, kicad-mcp variants, neka-nat/freecad-mcp, tscircuit, atopile, SKiDL, PlatformIO, Arduino CLI (GPL-3.0, see below), Ollama, llama.cpp, faster-whisper, whisper.cpp, Silero VAD, Tesseract, Snyk Agent Scan, garak, promptfoo, pip-audit, OSV-Scanner, Syft, Trivy, CycloneDX, zizmor, actionlint, cosign, OpenSSF Scorecard, DVC, Temporal, Prefect, Dagster, Airflow | Keep copyright notices and license texts; Apache-2.0 adds NOTICE/patent terms. No source disclosure required. |
| Weak copyleft (LGPL/MPL) | FreeCAD (LGPL-2.1), Semgrep OSS (LGPL-2.1), Nix (LGPL-2.1), Hypothesis (MPL-2.0), SonarQube Community Build (LGPL-3.0, not evaluated in depth), Coqui TTS (MPL-2.0) | Allowed as separate tools or dev-only dependencies; modifications to the library itself must be shared. Keep them out of the shipped binary where possible. |
| Strong copyleft, separate process | KiCad (GPL-3.0+), ngspice (modified BSD, no issue), CalculiX (GPL), Arduino CLI (GPL-3.0), Qucs-S (GPL-2.0), CircuitJS1 (GPL-2.0), OpenSCAD (GPL-2.0), Blender (GPL-3.0), OpenFOAM (GPL-3.0+), Xyce (GPL-3.0, search summary), Forgejo (GPL-3.0), Semgrep? (no, LGPL) | Invoking a separate installed program is the D6 rule and is normally fine. **Do not bundle** Arduino CLI or other GPL programs inside a Dagsmith installer without legal review; download-at-user-request avoids that. |
| Strong copyleft that blocks embedding | Renovate, TruffleHog, Firecrawl, Ultralytics (all AGPL-3.0); Piper (OHF-Voice/piper1-gpl, GPL-3.0) | Avoid in-product integration; AGPL network-use clause and GPL linking argue for separate processes or avoidance. |
| Source-available / fair-code / custom | n8n (Sustainable Use License), Open WebUI (custom), Dify (Apache-2.0 per repo), Flowise (mixed + archived), LiteLLM/Langfuse/Mastra/LangGraph Platform (enterprise directories), GitLab (MIT core + commercial `ee/`), Inno Setup (free license, not OSI), WiX (NOASSERTION; exact license not verified), CodeQL terms (not re-read) | Read before redistribution. Using them as dev tools or services is different from shipping their code in Dagsmith. |
| Proprietary / closed | Claude Code, Codex cloud, Wokwi (service), LTspice, QSPICE, TINA-TI, Proteus, Altium, CircuitLab, EveryCircuit, Tinkercad, CRUMB, Micro-Cap | No code reuse; license terms govern automation and output. |

---

## 11. Adoption recommendations for Dagsmith

Ordered by value per effort. `BUILD` means thin in-house work; `INTEGRATE` means add as dependency or called service; `REUSE` means use the tool as-is; `REFERENCE` means pattern/reading only; `DEFER` means later.

### Phase S0 - repository gate (days; no Core change)

1. **BUILD**: choose and add a repository `LICENSE` (public repo with `license: null` is "all rights reserved"). If the intent is open source, MIT or Apache-2.0 match the dependency mix. Add `SECURITY.md` and `CONTRIBUTING.md` (short).
2. **REUSE GitHub Actions** as the only CI. Two workflows:
   - `ci.yml` on `ubuntu-latest`: `uv sync --locked` (after moving dependencies into `pyproject.toml` + `uv.lock`), `ruff check`, `ruff format --check`, `mypy` or `pyright`, `pytest`, `pip-audit`; frontend `npm ci`, `tsc --noEmit`, `vitest run`, `vite build` (backend tests on Linux should pass; if any test depends on Windows paths/job objects, mark it and run it on the Windows job).
   - `integration-windows.yml` on `windows-latest`: full backend `pytest` plus a live-tool smoke test gated to installed tools, because Dagsmith's job-object code and keychain are Windows-specific.
   - Set `permissions: contents: read` by default, pin every `uses:` to a commit SHA, add `concurrency` cancellation, cache uv and npm.
3. **INTEGRATE** Ruff (lint + format), mypy or Pyright for backend typing, and ESLint only if desired for frontend (tsc already runs). Add pre-commit (REUSE) with ruff, ruff-format, gitleaks, end-of-file-fixer, trailing-whitespace. Add commitlint or commitizen (REUSE one) to formalise Conventional Commits; `docs/CHANGELOG.md` is already hand-written and can be regenerated later.
4. **REUSE** Dependabot for pip, npm, github-actions and docker; **INTEGRATE** gitleaks in CI and pre-commit; **INTEGRATE** pip-audit for backend and `npm audit` for frontend; enable CodeQL (free on public repo, Python and JavaScript/TypeScript) or, if the repo ever becomes private, Semgrep OSS (LGPL engine, dev-only) as the substitute.
5. **INTEGRATE** zizmor and actionlint in CI to police the workflows themselves; add CycloneDX SBOM generation to the release job later.
6. **REUSE** GitHub branch protection / rulesets and tag the current state (`v0.5.0`) once the changelog says released. Manual semver with a changelog is adequate for one developer; defer semantic-release and release-please.

### Phase S1 - in-product SDLC subsystem (thin, rule-based)

The subsystem should live as a new module (`backend/dagsmith/sdlc/`) plus tables added through Alembic, using the existing artifact, decision and audit_logs machinery. It does not replace the Core orchestrator; tasks in the new workflow remain ordinary `engineering_tasks` with artifact types.

- **Change request artifact** (`change_request` vN): title, rationale, affected requirements (IDs), target project or Dagsmith repo, acceptance checks. Reuse plan requirement IDs and add explicit stable requirement keys to fix L66's word-matching weakness.
- **Branch/worktree binding**: each change request records base commit, working branch or git worktree path, and the produced diff hash. Extend the existing `made_with` provenance with commit SHA, dirty-tree flag, tool versions and model IDs. Do not let an agent push or merge; merge is a human action recorded in `decisions`.
- **Verification record** (`verification` vN): test command list (fixed local tools only), results, coverage, lint/type results, artifacts of evidence. In CI, attach the GitHub Actions run URL and commit SHA; locally, reuse the safety runner so command policy stays in one place.
- **Release record** (`release` vN): version, changelog excerpt, SBOM digest, artifact hashes, gate verdicts. Gate rules are code: every requirement has a linked check; any failed or missing check means BLOCKED; "not tested" is never pass (mirrors `verdicts.py` philosophy).
- **Approval gates** reuse `decisions`: approve change request -> approve merge -> approve release. One-time, version-bound.
- **Do not build**: an issue tracker, a board UI, a code hosting service, or an in-app PR review tool. Link to GitHub where needed.

### Phase S2 - packaging, release and supply chain

- **INTEGRATE Velopack** (MIT) or **REUSE Inno Setup** (free license) for a Windows installer and update feed. Given the existing `start.cmd` and Python/Node runtime, packaging the backend as a service plus the built frontend is simpler than bundling Python. PyInstaller (GPL-2.0 with bootloader exception) and Briefcase (BSD-3) are deferred.
- **INTEGRATE** GitHub Releases as the distribution channel with a signed tag, changelog and SBOM; add Sigstore/cosign or GitHub artifact attestations when releases matter (SLSA level 1-2).
- Defer auto-update until the installer exists; when added, verify update signatures and pins.

### Phase S3 - engineering and knowledge capability (only what closes known gaps)

- **INTEGRATE Tesseract** with a cached language pack in the knowledge library pipeline; mark OCR text as a separate evidence class (not a verbatim quote from the original PDF) to keep the quote-checking guarantee honest.
- **VERIFY then INTEGRATE QSPICE** (and LTspice if the owner accepts the EULA): read the license, install, run the existing known circuits, compare to formulas, and only then promote registry state above 4. Keep both as separate processes.
- **SPIKE kicad-happy** (MIT, pure Python) as a second, deterministic reviewer beside the model auditor; adopt only if its findings map cleanly to artifacts and do not duplicate KiCad ERC noise.
- **DEFER** Wokwi CLI until a firmware project needs behavioural tests beyond compiled logic tests; if adopted, require explicit approval because firmware binaries are uploaded to Wokwi's cloud, pin the CLI version, and store the token in the keychain. Treat its MCP command as experimental.
- **REFERENCE** SKiDL and tscircuit for a future "circuits as diffable text" workflow; do not add a second EDA stack now.
- **DEFER** FreeCAD headless agent integration until a project needs geometry beyond bars; `freecadcmd` is the clean path, not MCP.

### Phase S4 - voice and AI

- **INTEGRATE faster-whisper** (MIT) with a pinned model revision and SHA-256 check; start with int8 `small` on CPU or GPU, verify first-load time on 4 GB VRAM; **INTEGRATE Silero VAD** (MIT) for push-to-talk segmentation; keep the existing "no model can start listening" rule.
- **Harden Kokoro**: pin the container image by digest and pin the Kokoro-82M revision and weight hashes; document the November 2026 hexgrad account-takeover demonstration in the voice doc and note that upstream Kokoro-FastAPI now refuses to start on hash mismatch. Do not add a second TTS.
- **BUILD a small prompt-injection regression suite** (or **INTEGRATE promptfoo** MIT) with adversarial knowledge documents and tool outputs; run in CI against a fixed cheap model; assert that no model output can start, approve, delete or override safety classes. This tests the existing controls rather than trusting them.
- **DEFER** vector search (`sqlite-vec` is pre-1.0), RAG platforms, web research automation, local document VLMs, and vLLM.
- **KEEP** Ollama and the one HTTP provider module; add smaller 3-4B local models for routing/eval tasks rather than replacing the architecture.

### Phase S5 - agent governance (conditional)

- Keep the single safety runner, code-defined permissions, rule-based safety topics and immutable decisions. Do not adopt OPA/Cedar/Agent Governance Toolkit now; use the toolkit's OWASP Agentic Top 10 mapping as a checklist in `docs/SAFETY_AND_SECURITY.md`.
- Write an **MCP admission policy** now (even if no MCP server exists): allowlist with pinned commands and version/hash, stdio servers inside the sandbox, no shared tokens, no token passthrough, OAuth 2.1 only for HTTP, consent per server and per tool-definition hash, scanning with Snyk Agent Scan, tool results treated as untrusted data.
- If an autonomous coding worker is added to the SDLC subsystem, copy OpenHands' separation (agent loop, tools, workspace runtime, event stream) and confirmation policy rather than embedding OpenHands; start with a headless coding CLI in a Docker workspace producing a diff, and require a human decision to merge.

### Explicit non-recommendations

- Do not replace the Core orchestrator with LangGraph, CrewAI, AG2, MAF, OpenAI Agents SDK or Temporal.
- Do not add n8n, Dify, Flowise (archived), Open WebUI, RAGFlow, Langfuse or a vector database to this workstation.
- Do not adopt Jira, Jenkins, GitLab, Kubernetes, Tekton or Argo CD for a single-user local lab.
- Do not embed AGPL tools (Renovate, TruffleHog, Firecrawl, Ultralytics) or bundle GPL programs (Arduino CLI, KiCad, Qucs-S, Piper, Blender) into installers.
- Do not automate MCP servers without the admission policy above.

---

## 12. Sources checked (accessed 2026-12-30)

### Dagsmith repository (local, read 2026-12-30)

- `README.md`, `docs/ARCHITECTURE.md`, `docs/DATABASE_DESIGN.md`, `docs/CHANGELOG.md`, `docs/SAFETY_AND_SECURITY.md`, `docs/LIMITATIONS_REGISTER.md`, `docs/IMPLEMENTATION_ROADMAP.md`, `docs/TOOL_INTEGRATIONS.md`, `docs/electronics/EDA_TOOL_REGISTRY.md`, `docs/OPEN_SOURCE_RESEARCH.md`
- `backend/requirements.txt`, `backend/requirements-tools.txt`, `frontend/package.json`, `backend/dagsmith/knowledge.py`
- GitHub REST: `https://api.github.com/repos/marianodags/dagsmith` (public, license: null, pushed 2026-12-30)

### Primary sources opened or fetched

- GitHub license files via `https://raw.githubusercontent.com/<owner>/<repo>/HEAD/<LICENSE>` for every repository listed in section 4-8 tables (LangGraph, CrewAI, autogen `LICENSE` and `LICENSE-CODE`, AG2, agent-framework, openai-agents-python, adk-python, pydantic-ai, semantic-kernel, llama_index, smolagents, MetaGPT, mastra, temporalio/sdk-python, temporalio/temporal, Prefect, Dagster, Airflow, n8n, Dify, Flowise, Aider, SWE-agent, mini-swe-agent, openai/codex, cline, goose, continue, Roo-Code, kilocode, gemini-cli, qwen-code, opencode, SWE-bench, anthropics/claude-code, woodpecker, act, dagger, jenkins, pre-commit, renovate `license`, trufflehog, gitleaks, semgrep, bandit, ruff, kicad-source-mirror, FreeCAD, blender, SimulIDE, circuitjs1 (via GitHub API), wokwi-cli, tscircuit, atopile, skidl, kicad-happy, blwfish/kicad-mcp, mixelpixx/KiCad-MCP-Server, lamaalrajih/kicad-mcp, neka-nat/freecad-mcp, contextform/freecad-mcp, blender-mcp, ros2/ros2, gz-sim, platformio-core, arduino-cli, ollama, llama.cpp, vllm, litellm, open-webui, faster-whisper, whisper.cpp, hexgrad/kokoro, Kokoro-FastAPI, silero-vad, piper1-gpl, rhasspy/piper, coqui TTS, docling, marker, MinerU, unstructured, tesseract, PaddleOCR, ultralytics, opencv, GroundingDINO, gpt-researcher, paper-qa, storm, markitdown, firecrawl, crawl4ai, qdrant, chroma, ragflow, sqlite-vec, pgvector, faiss, sentence-transformers, OPA, Cedar, Casbin, agent-governance-toolkit, Presidio, gVisor, Firecracker, E2B, daytona, langfuse, promptfoo, garak, PyRIT, llm-guard, PurpleLlama, NeMo-Guardrails, guardrails, mcp-scan, modelcontextprotocol/modelcontextprotocol, DVC, Nix, SLSA, cosign, OSV-Scanner, Syft, Trivy, pip-audit, zizmor, actionlint, OpenSSF Scorecard, in-toto, cyclonedx-python, detect-secrets, hypothesis, mutmut, coverage.py, playwright, mypy, eslint, knip, velopack, PyInstaller, Briefcase, Inno Setup, WiX, semantic-release, release-please, commitlint, commitizen, changesets, git-cliff, uv, hatch, spec-kit, BMAD-METHOD, OpenSpec, agent-os, adr-tools, CadQuery, build123d, OpenSCAD, MuJoCo, OpenFOAM, tektoncd/pipeline, argo-cd, gitlabhq/gitlabhq, go-gitea/gitea, SonarSource/sonarqube, semgrep, forgejo on Codeberg (`https://codeberg.org/forgejo/forgejo/raw/branch/forgejo/LICENSE`).
- GitHub Atom feeds: `https://github.com/<owner>/<repo>/releases.atom` and `.../commits.atom` for the activity dates in this document.
- GitHub REST metadata (`https://api.github.com/repos/<owner>/<repo>`) for circuitjs1, forgejo (404), wix, crewAI, autogen (archived), n8n, Flowise (archived), open-webui, SimulIDE, ra3xdh/qucs_s, wokwi-cli, arduino-cli, dify.
- OpenHands docs: `https://docs.openhands.dev/sdk/guides/security.md`; architecture and SDK overview via `https://docs.openhands.dev/sdk/arch/overview` (search summary).
- LangGraph interrupts docs: `https://docs.langchain.com/oss/python/langgraph/interrupts`
- OpenAI Agents SDK human-in-the-loop docs: `https://openai.github.io/openai-agents-python/human_in_the_loop/`
- Pydantic AI deferred tools docs: `https://ai.pydantic.dev/deferred-tools/`
- Microsoft Agent Framework overview: `https://learn.microsoft.com/en-us/agent-framework/overview/agent-framework-overview`
- MCP specification: `https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization`, `https://modelcontextprotocol.io/specification/draft/basic/authorization/security-considerations`, `https://modelcontextprotocol.io/docs/2025-11-25/tutorials/security/security_best_practices`
- OWASP MCP Security Cheat Sheet: `https://cheatsheetseries.owasp.org/cheatsheets/MCP_Security_Cheat_Sheet.html`
- Kokoro-FastAPI README and Nov 2026 note: `https://github.com/remsky/Kokoro-FastAPI` (raw README fetched)
- Wokwi: `https://github.com/wokwi/wokwi-cli`, `https://docs.wokwi.com/wokwi-ci/cli-usage`, `https://docs.wokwi.com/wokwi-ci/getting-started` (search summary), `https://wokwi.com/pricing` (search summary), `https://wokwi.com/license` (search summary)
- LTspice license text: `https://ltwiki.org/LTspiceHelpXVII/LTspiceHelp/html/License_Agreement_Disclaimer.htm` (search summary); QSPICE product page: `https://www.qorvo.com/products/p/QSPICE/` (not opened; DigiKey page `https://www.digikey.com/en/resources/design-tools/qspice` read via search summary)
- GitHub CodeQL action and docs: `https://github.com/github/codeql-action`, GitHub Docs code scanning and billing pages (search summary)
- Qucs-S repository: `https://github.com/ra3xdh/qucs_s`
- AllSpice, Flux, CELUS, Circuit Mind, JITX, Quilter, EveryCircuit, CircuitLab pages: read via search summaries only; primary pages not opened, noted inline.
- BleepingComputer and related coverage of the Kokoro/Hugging Face account takeover: search summaries only; primary source is the Kokoro-FastAPI README note, which was opened.

Items explicitly left **not verified**: QSPICE license clauses; LTspice current EULA clauses for this version; TINA-TI and Proteus license terms; CircuitLab API; Wokwi CLI current version tag discrepancy (release feed shows v0.29.1 from 2026-10-23 while a later commit message says "release v0.30.0" on 2026-12-19); ROS 2 per-package license re-check; Pricing for AllSpice, Circuit Mind, CELUS, Flux, Quilter; Buildkite licensing; Zoo Text-to-CAD API terms; Zoo CLI repository (raw fetch returned 404).
