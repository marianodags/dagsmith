# Documentation audit

Original audit checked 2026-12-31 against a working tree that was changing. The findings below are the original snapshot; line numbers and claims must be rechecked against the current tree before calling the audit complete. Documentation remediation has since started; see the progress section at the end.

## Result

- The older documents describe the engineering side well. The main gap is the software lifecycle: it exists, and many documents still call it proposed, missing or absent.
- One command block in the README fails as written (run).
- A stranger could not finish the install from the README alone.
- There is no license file, and the repository is public. Only the owner can choose one.
- 57 relative links, 1 broken. 238 outside addresses asked, 232 answered normally.
- 42 outside claims compared with sources: 33 right, 3 wrong or incomplete, 6 not confirmed or out of date.

Scripts, in `%TEMP%\dagsmith-swarm\findings\`: `doc_links.py` (links inside the project), `doc_urls.py` (outside addresses), `arch_facts.py` (counts).

## Corrections: wrong or out of date

### README.md

| Line | Wrong text | Right text |
|---|---|---|
| 7 | all planned software phases are built and tested | the engineering phases are built and tested. For software projects only the first lifecycle stage has a gate |
| 21 | Its electronics are designed, simulated and rule checked. Never built. | Its electronics and firmware are designed, simulated and checked on the PC. Never built. |
| 55 | `cd backend; ..\.venv\Scripts\python.exe -m pytest` | Add `; cd ..` at the end. Without it line 56 fails with "Could not read package.json" (run) |
| 82 | The link to CI has no separator before it | Add " · " |

Line 5, "Twenty specialist agents", is right. There are 22 with the intent engine and the planner.

Missing in "What works today": software and hybrid projects, code lab, components, vision, circuit boards, the power supply design, Ctrl+K.

### docs/ARCHITECTURE.md

| Line | Wrong text | Right text |
|---|---|---|
| 38-56 | Folder list | Add `sdlc.py`, `sdlc_domain.py`, `registry.py`, `recovery.py`, `maturity.py`, `model_health.py`, `electronics.py`, `spice.py`, `pcb.py`, `parts.py`, `components.py`, `code_lab.py`, `sandbox.py`, `camera.py`, `vision.py`, `microfactory*.py`, `verdicts.py`, `toolcheck.py`, `reference.py`, `power_supply.py`, `eda_registry.py` |
| 67 | About 200 lines | About 460 lines |
| 78 | SDLC extension (proposed, not built) | SDLC extension (first part built) |
| 84 | no lifecycle or software type | `lifecycle_type` and `project_type` exist since migration 0011 |
| 85 | no enforced stage records | Stage records exist for software and hybrid projects. Only INCEPTION has a gate |
| 86 | Requirements live inside the versioned `EngineeringPlan` | That is so for engineering. Software and hybrid projects have requirement, story, risk, decision and link records |
| 88 | no CI, build, release | A CI workflow for Dagsmith itself exists and has not run yet. No build, release or deployment records |
| 93 | No SDLC schema, API, agent role or UI exists in this checkout yet | The schema, API and a project tab exist. No agent role exists |

### docs/DATABASE_DESIGN.md

| Line | Wrong text | Right text |
|---|---|---|
| after 27 | No entry for 0011 | 0011: two columns on `projects`, and tables for briefs, requirements with versions, acceptance criteria, user stories with versions, risks, decisions, milestones, trace links, stage visits, transitions and gate results |
| 36 | SDLC Phase S1 (proposed, not built) | Built in 0011, without reviews and design changes |
| 37 | No SDLC table exists yet | Requirements, stories and trace links exist. Test plans, builds, CI runs and deployments do not |
| 39 | the newest migration is still `0010` | the newest migration is `0011_sdlc_foundation.py` |

### docs/IMPLEMENTATION_ROADMAP.md

| Line | Wrong text | Right text |
|---|---|---|
| 8, 49 | 32 circuits damaged on purpose | 38 (counted with pytest on `test_damaged_circuits_are_caught`) |
| 63 | Microfactory phases 4 to 6: mechanics, ESP32 firmware and vision | Phase 4, mechanics, is open. Firmware and vision rules exist, tested on the PC only |
| 72 | (proposed, not built) | (S1 and S2 partly built) |
| 74 | designed but **not implemented** | implemented for the first stage only |
| 79 | S1, Proposed | Partly built: migration, stages, records. No permission levels |
| 80 | S2, Proposed | Partly built: brief, requirements, stories, criteria, milestones, project types, screen. No agent roles |
| 83 | S5, Proposed | Still right for your projects. Say that CI for Dagsmith itself is separate |

### docs/LIMITATIONS_REGISTER.md

| Line | Wrong text | Right text |
|---|---|---|
| 72 (L70) | There is no dedicated SDLC subsystem yet | Only INCEPTION has a gate. The other nine stages can be recorded but never pass |
| 73 (L71) | No production deployment, CI, build/release | No deployment, build or release records. CI checks Dagsmith itself only |
| 74 (L72) | describe proposed code, not shipped code | describe more than what is built. Compare with `sdlc.py` and migration 0011 |
| 61 (L59) | Phases 4 to 6, then the bench | Phase 4, then the bench |

### docs/FRONTEND.md

| Line | Wrong text | Right text |
|---|---|---|
| 29-41 | Page table | Add `#/code` (`CodeLab.tsx`) and `#/microfactory` (`Microfactory.tsx`) |
| 31 | overview, plan, research, ... history | Add `sdlc`, for software and hybrid projects only (`Sdlc.tsx`) |
| 90-102 | Route table | Add rows for the lifecycle, code lab, Microfactory and vision, and the electronics routes for boards, parts and reference designs |
| 136 | a line in `NAV` | a line in `navigation.ts` |

### docs/TEST_STRATEGY.md

| Line | Wrong text | Right text |
|---|---|---|
| 5 | 1,964 collected: 1,907 non-live, 57 live | 2,021 collected on 2026-12-31 at 00:55, and 1,996 earlier that night. The number moves while work goes on: collect again just before a release, or drop it |
| 6 | 194 tests | 200 by [the baseline](00_BASELINE.md). Not counted again here |
| 9 | 32 tests for watering, 48 for the power supply | Name the Microfactory firmware tests too |
| 15 | 33 damaged circuits | 38 |

### docs/TOOL_INTEGRATIONS.md

| Line | Wrong text | Right text |
|---|---|---|
| 12 | There is no board layout | It also checks and exports the boards Dagsmith lays out |
| 17 | Self-test only | In use: the code lab runs written Python in it |
| 20 | OpenCV ... Later, when a project needs them | OpenCV is not needed. Vision uses numpy and Pillow |
| 5-20 | No line for ffmpeg | Add ffmpeg: takes one camera picture |

### Other documents

| Place | Wrong text | Right text |
|---|---|---|
| `docs/ENGINEERING_WORKFLOWS.md:3` | for small ESP32 watering projects | Add the Microfactory, and one line on the lifecycle for software projects |
| `docs/WORKSTATION_ASSESSMENT.md:1` | No mark that it is old | Add "Snapshot of 2026-12-29. Not kept up to date" |
| `docs/WORKSTATION_ASSESSMENT.md:69` | No text written by an AI model is run as a program today | True then. Since then the code lab runs it in Docker after a click |
| `docs/WORKSTATION_ASSESSMENT.md:92` | Not planned: automatic board layout | Built since, in `pcb.py` |
| `docs/OPEN_SOURCE_RESEARCH.md:7`, `:9`, `:10` | Review in phase 2; in phase 5 | Those phases are over. Say what was decided |
| `docs/electronics/ELECTRONICS_VALIDATION.md:75` | has 119 tests | 152 collected on 2026-12-31. The table shows 13 of 19 known circuits |
| `docs/electronics/EDA_TOOL_REGISTRY.md:18` | schematic and electrical rule check | schematic, electrical rule check, boards and board rule check |
| `docs/microfactory/CAPABILITY_MATRIX.md:14` | Installed. Dagsmith does not use it | Installed. Self-test only |
| `docs/microfactory/CAPABILITY_MATRIX.md:29` | Works since today | Works |
| `docs/microfactory/ELECTRONICS.md:50-53` | For the next phases, Phase 5 | Phase 5 firmware exists. Say which of these points it covers |
| `docs/CHANGELOG.md`, 0.5.0 | No entry | Add software lifecycle (first stage), CI workflow, command palette |

### Research folder, against the code

| Place | Wrong text | Right text |
|---|---|---|
| `REPOSITORY_AUDIT.md:7` | link `#baseline-verification` | `#10-baseline-verification` |
| `REPOSITORY_AUDIT.md:26`, `:185`, `:259` and `COMPETITIVE_PRODUCT_ANALYSIS.md:30` | 19 capabilities | 16 (`capabilities.py`) |
| `PHASE0_AUDIT_BASELINE.md:33`, `:49`, `:57`, `:174` | the SDLC subsystem, screen and routes are missing | True when written. Add a line at the top: "Written before `sdlc.py` and migration 0011" |
| `PHASE0_AUDIT_BASELINE.md:195`, `IMPLEMENTATION_ROADMAP.md:51`, `:54`, `:58` | `lifecycle.py`, `0011_lifecycle_foundation.py` | `sdlc.py`, `sdlc_domain.py`, `0011_sdlc_foundation.py`. `permissions.py` does not exist |
| `SHARED_CORE_ARCHITECTURE.md:664`, `:668` | head is `0010`; `0011_sdlc_lifecycle` | head is `0011_sdlc_foundation` |
| `COMPETITIVE_PRODUCT_ANALYSIS.md:33`, `:43`, `FEATURE_COMPARISON_MATRIX.md:6`, `SECURITY_AND_SAFETY_ASSESSMENT.md:22` | no CI | A workflow exists and has not run yet |

These research documents are dated designs. One line at the top of each, "Design of 2026-12-30. For what exists see 01_ARCHITECTURE_AUDIT.md", is better than editing them all.

## Can a clean PC follow the install?

No. By reading, not run: there was no clean PC, and nothing was installed.

| Missing in README.md:34-50 | Add |
|---|---|
| How to get Git, Node and uv | The winget lines. `capabilities.py` already holds such hints |
| How to get the project | The `git clone` line |
| That uv fetches Python 3.11 when it is missing | One sentence, because it is a download |
| `start.cmd` (line 13) needs the install first | Move Start below Install. Without `.venv` it cannot start |
| `npm install` may change locked versions | `npm --prefix frontend ci`, as CI does |
| Python packages are pinned, but the packages they bring along are not | A lock file, or say so |
| Optional programs: KiCad (brings ngspice), FreeCAD (brings CalculiX), Docker with its sandbox image, Ollama, ffmpeg | A table: program, what stops without it |
| First use | Add a provider and choose a default model. Planning refuses without one |
| Update and removal | How to update, what a migration does, back up first |

Settings by environment variable. The README names only the first:

| Name | Use |
|---|---|
| `DAGSMITH_HOME` | Folder for data and projects |
| `DAGSMITH_PORT` | Port, 8765 if not set |
| `DAGSMITH_API_TOKEN` | Your own access token |
| `DAGSMITH_DATABASE_URL` | Another database |
| `DAGSMITH_SANDBOX_IMAGE` | Another Docker image for the code lab |
| `DAGSMITH_KOKORO_PORT`, `DAGSMITH_KOKORO_VOICE` | Reading aloud |
| `DAGSMITH_API` | Backend for `npm run dev` |

## Missing documents

| Document | Why |
|---|---|
| `LICENSE` | Without one nobody else may reuse the code. The owner must choose |
| `SECURITY.md` | How to report a problem, without publishing it |
| User guide | First project from idea to documents |
| Troubleshooting | Port in use, no model chosen, Docker off, first PlatformIO build is slow |
| `CONTRIBUTING.md` | Only if others may help. `docs/TEST_STRATEGY.md` has most of it |

## Links

Inside the project: 41 files, 57 links, 1 broken (`REPOSITORY_AUDIT.md:7`, above).

Outside: 238 asked, 232 answered with 200. The other six:

| Address | Answer | Place |
|---|---|---|
| `https://github.com/nedbat/coverage.py` | 404. Now `coveragepy/coveragepy` | `FEATURE_COMPARISON_MATRIX.md:365`, `OPEN_SOURCE_REPOSITORY_ANALYSIS.md:89`, `:338` |
| `https://www.qorvo.com/products/p/QSPICE/` | 404 | `COMPETITIVE_PRODUCT_ANALYSIS.md:471` |
| DigiKey, Blender and OpenCV licence pages | 403, they refuse scripts. Not proven broken | `COMPETITIVE_PRODUCT_ANALYSIS.md:471`, `TOOL_INTEGRATION_ARCHITECTURE.md:556`, `:557` |
| `https://codeberg.org/forgejo/forgejo` | No answer in 12 seconds. Not proven broken | `FEATURE_COMPARISON_MATRIX.md:365` |

These GitHub projects moved. The old addresses still lead on: `block/goose` to `aaif-goose/goose`, `sst/opencode` to `anomalyco/opencode`, `ahujasid/blender-mcp` to `mcp-for-blender`, `gumyr/build123d` to `build123d/build123d`, `UKPLab/sentence-transformers` to `huggingface/sentence-transformers`, `casbin/casbin` to `apache/casbin`, `microsoft/presidio` to `data-privacy-stack/presidio`, `google/gvisor` to `gvisor/gvisor`, `NVIDIA/NeMo-Guardrails` to `NVIDIA-NeMo/Guardrails`, `invariantlabs-ai/mcp-scan` to `snyk/agent-scan`, `iterative/dvc` to `treeverse/dvc`. All are in `FEATURE_COMPARISON_MATRIX.md:364-368`.

## Claims about outside products

Sources: licence files and project data on GitHub, project READMEs and the makers' pages, read on 2026-12-30 and 2026-12-31. This is a plain reading, not legal advice.

### Wrong or incomplete (3)

| Claim | Place | Finding |
|---|---|---|
| adr-tools: license not verified | `OPEN_SOURCE_REPOSITORY_ANALYSIS.md:138` | GPL 3 or later, in `LICENSE.txt`. "Dormant since 2020" fits its newest commit |
| uv: Apache-2.0 | `COMPETITIVE_PRODUCT_ANALYSIS.md:327`, `FEATURE_COMPARISON_MATRIX.md:175`, `:279`, `OPEN_SOURCE_REPOSITORY_ANALYSIS.md:101` | Apache-2.0 or MIT. Both files are there |
| Daytona: no license | `COMPETITIVE_PRODUCT_ANALYSIS.md:274`, `FEATURE_COMPARISON_MATRIX.md:265`, `OPEN_SOURCE_REPOSITORY_ANALYSIS.md:18`, `:224` | True for the main branch. The README points to tag v0.190.0, which has an AGPL 3 license. The advice not to adopt it stands |

### Not confirmed or out of date (6)

| Claim | Place | Finding |
|---|---|---|
| EveryCircuit: $5 a month or $15 once, from the vendor's site | `COMPETITIVE_PRODUCT_ANALYSIS.md:104`, `:196`, `FEATURE_COMPARISON_MATRIX.md:66` | A search summary gives $14.99 once in Apple's US store. The $5 a month was not found, and the vendor's page came back empty |
| QSPICE: free, also for commercial use | `COMPETITIVE_PRODUCT_ANALYSIS.md:92`, `:184` | Only a search summary supports it. Its license was not read, as the document says |
| LTspice license terms | `COMPETITIVE_PRODUCT_ANALYSIS.md:93`, `:183` | They match the text on ltwiki. That is an old copy, not the maker's current one |
| SimulIDE: AGPL 3 in the registry, GPL 3 on GitHub | `COMPETITIVE_PRODUCT_ANALYSIS.md:97`, `eda_registry.py` | GitHub's copy is GPL 3. Which applies to today's program is open |
| Roo Code: inactive since May 2026 | `COMPETITIVE_PRODUCT_ANALYSIS.md:166`, `FEATURE_COMPARISON_MATRIX.md:131` | Now archived |
| SLSA v1.1 | `ARCHITECTURE_DECISION_RECORDS.md:340`, `:519` | v1.2 is approved. `COMPETITIVE_PRODUCT_ANALYSIS.md:322` has it right |

### Right (33)

1. CrewAI MIT. 2. AutoGen archived. 3. AG2 Apache-2.0. 4. OpenHands MIT. 5. goose Apache-2.0. 6. Renovate AGPL 3. 7. TruffleHog AGPL 3. 8. Firecrawl AGPL 3. 9. Ultralytics AGPL 3. 10. Semgrep LGPL 2.1. 11. Arduino CLI GPL 3. 12. Qucs-S GPL 2. 13. CircuitJS1 GPL 2. 14. FreeCAD LGPL 2.1. 15. Hypothesis MPL 2.0. 16. Velopack MIT. 17. Claude Code all rights reserved. 18. gitleaks MIT. 19. opencode MIT. 20. kicad-happy MIT, no KiCad needed. 21. n8n Sustainable Use License. 22. Open WebUI own license. 23. Flowise archived. 24. `contextform/freecad-mcp` without a license. 25. Continue read-only. 26. LLM Guard archived. 27. Dify Apache-2.0 (the whole file was read, no extra terms). 28. Purple Llama under the Llama 3.2 license. 29. Semantic Kernel followed by Microsoft Agent Framework. 30. SWE-agent replaced by mini-swe-agent. 31. The Kokoro account takeover in November 2026 was a demonstration, and nothing was uploaded. 32. Standard GitHub runners are free for public repositories. 33. Grounding DINO, STORM and atopile are stale, with the dates given.

One thing to watch: Pillow 13.0.0, pinned in `requirements.txt`, has a moderate advisory, GHSA-rr9w-vmjp-9cg9. It needs `ImageMath` with pictures from outside. No newer release was on PyPI on 2026-12-31.

## Not checked

- An install on a clean PC, and CI on GitHub.
- Every sentence of the 15 research documents. Only samples of their outside claims and their statements about this code were checked.
- TINA-TI, Proteus, CRUMB and the other closed products.
- The numbers inside the electronics and Microfactory documents. They were not calculated again.


## Remediation progress — 2026-12-31

This is a partial documentation pass, not closure of every finding above.

Updated in the current remediation branch:
- Reworked README installation, first-use, optional-tool, backup/restore, update, removal and environment-variable guidance.
- Added SECURITY.md with private vulnerability reporting and local-deployment/data-handling boundaries.
- Added docs/USER_GUIDE.md for project creation, lifecycle records, repository proposals, test evidence, approvals and hardware safety.
- Added docs/TROUBLESHOOTING.md for common startup, provider, Docker, tool, backup and test failures.
- Updated docs/CI.md to describe the additional readiness-branch pull-request trigger.

Still to verify or correct:
- Re-run the internal-link and external-link audits against the current tree; do not rely on the old counts above.
- Reconcile ARCHITECTURE, DATABASE_DESIGN, FRONTEND, IMPLEMENTATION_ROADMAP, LIMITATIONS_REGISTER, TEST_STRATEGY, TOOL_INTEGRATIONS and ENGINEERING_WORKFLOWS against current code.
- Recheck all research-folder dates, implementation links and license statements.
- Review workstation and electronics/Microfactory documents for stale snapshots and test counts.
- The owner still needs to choose a project license. No license file was added.
- A clean-PC installation has not been performed. The README is now more complete, but its instructions still need a real clean-machine verification.

Do not change the historical counts or mark this audit complete until the checks have been rerun and evidence is recorded.
