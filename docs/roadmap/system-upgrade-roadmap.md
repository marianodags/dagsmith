# System upgrade roadmap

## Status

Phase 0 discovery is complete at `ffb5f84` on `main`. See [system capability audit](../architecture/system-capability-audit.md) for source evidence and the EdgeTechLab comparison. The owner requested Phase 1 command-center work.

Keep the modular monolith, database-backed orchestrator, project and artifact history, existing UI and provider abstraction. Preserve human approval for consequential actions. Keep generated, compiled, simulated and physically measured evidence distinct. Any real-data migration needs a verified backup and separate owner approval.

## Implementation strategy status

This table maps the master prompt's A–J milestones to the current checkout. It records implementation scope and outstanding acceptance evidence. Historical test results retain their original scope.

| Milestone | Status | Evidence and remaining work |
|---|---|---|
| A — Repository and architecture audit | Documented | [System capability audit](../architecture/system-capability-audit.md) records the baseline. The working tree has changed since that review. |
| B — Existing system stabilization | Partial | Focused fixes and tests exist. Full current-checkout acceptance and independent security validation remain outstanding. |
| C — Command center and UX | Implemented, acceptance pending | Shared work, navigation, artifact search and keyboard interactions have automated tests. Manual responsive and accessibility acceptance remains open. |
| D — AI engineering copilot | Partial | Project context and research notes are available. Live provider quality remains dependent on the configured model and has not been checked in this pass. |
| E — Embedded Studio foundation | Implemented for reference designs | ESP32 and Nano profiles support the button/LED reference. General device synthesis and physical validation remain open. |
| F — Engineering validation | Implemented for reference scope | Deterministic findings and known-answer tests cover selected digital and electrical rules. Missing evidence stays unchecked. |
| G — Simulation integrations | Partial | Saved Studio DC plans and local ngspice validation exist. The model omits physical effects. Broader tool acceptance remains open. |
| H — PCB and mechanical handoff | Partial | Saved PCB dimensions support an enclosure handoff and source export. CAD rendering and physical fit remain unverified. |
| I — Software and educational workflows | Partial | Lifecycle records, local handoff and portfolio study views exist. Later lifecycle gates and deployment remain unimplemented. |
| J — End-to-end acceptance | In progress | [Phase 14 validation](../TEST_STRATEGY.md) records focused checks. Full Windows journeys, target compilation and physical acceptance remain unverified. |

## Milestones

| Order | Milestone | Priority | Dependency | Exit evidence |
|---|---|---|---|---|
| M0 | Confirm current baseline | Immediate | Owner approval | Isolated checks and exact results recorded against current HEAD |
| M1 | Command center and project navigation | High | M0 | Existing data drives attention items and next actions; usable loading, empty and error states |
| M2 | Project-aware copilot | High | M0, existing project context | Supported requests link to project evidence and distinguish assumptions |
| M3 | Embedded studio foundation | High | M0, component evidence | Two sourced board profiles and one additional supported reference build |
| M4 | Engineering validation | High | M3 | Deterministic findings with sources, known-answer tests and clear unchecked states |
| M5 | Simulation and project packs | Medium | M3–M4 | Reproducible outputs with inputs, tool versions, results and limitations |
| M6 | PCB and mechanical handoff | Medium | M3–M5 | Optional tool outputs tied to dimensions and artifact versions |
| M7 | Software and educational workflows | Medium | M0 | Broader local test evidence and reusable project documentation |
| M8 | Windows acceptance | High before release | Approved milestones | Recorded isolated checks, manual UX review and explicit remaining limitations |

### M0 — Confirm the baseline

Run the repository's documented checks in a verified disposable home after inspecting test isolation. Record exact commands, versions, skips and failures. Review historical readiness results as historical evidence. Confirm the current migration head on a temporary database only. Do not start against the real database.

### M1 — Command center

Reuse `CommandCenter.tsx`, `WorkProvider` and existing project routes. Check current navigation and project selection before proposing new panels. Add only demonstrated missing actions, using actual project state. Test loading, failures, keyboard navigation and narrow layouts. Do not synthesize activity or health metrics.

Project categories, contextual assistant links, task counts and recorded provider and tool status were added. Focused dashboard and API tests cover these changes. Manual responsive and keyboard acceptance remain outstanding.

### M2 — Project-aware copilot

Extend the existing assistant and provider paths. Retrieve relevant project artifacts and local knowledge, ask for missing requirements and cite source material. Keep proposed work separate from completed work. Test missing context, malformed responses, timeouts and provider unavailability with isolated substitutes. Obtain owner approval before any new external data flow.

The copilot now selects recent artifacts by subject, includes current software requirements and decisions for hybrid/software projects, and retrieves matching local library passages. Idea exploration returns a proposal without creating a project. Supplied source labels are displayed with their recorded titles and versions. A matching label does not establish that a model's claim follows from the source.

Focused tests cover context selection, source labels, idea proposals and unavailable models. Live providers, streaming, tool calling and end-to-end model quality remain unverified. No new external research service was added.

### M3 — Embedded studio foundation

The first [Embedded studio](../electronics/EMBEDDED_STUDIO.md) slice adds sourced digital board profiles, pin checks and a button-and-LED reference pack linked to a project. It uses additive migration `0014`. Existing circuit and firmware workflows remain unchanged. Focused tests cover versioning, export and migration on temporary databases. Compilation and physical validation remain unverified.

Next, reuse `circuit.py`, `components.py` and `firmware.py` to extend the component and peripheral coverage when a supported project needs it. General circuit synthesis, additional boards and firmware blocks remain planned.

### M4 — Engineering validation

Extend existing circuit checks with sourced pin capabilities, voltage ranges, shared ground and power-budget rules where data exists. Each finding should record the rule, affected item, evidence, severity and verification state. Add known-good and known-bad cases. Unsupported or missing values remain unchecked. Keep human approvals and physical measurements separate from computed results.

First slice implemented for the studio's button/LED reference. Structured findings cover pin roles, series resistance, polarity and shared ground. Power budget, logic thresholds and compilation remain unchecked. Physical verification remains separate. Existing circuit workflows retain their own checks.

### Visual workspace

The project desk now links Chat, Build, Simulate, Code, PCB, Case and Files. Build uses recorded interfaces and existing circuit drawings. Simulation and PCB views reuse existing results and workflows. Case shows matching text documents and mechanical calculations. CAD previews remain planned.

### M5 — Simulation and project packs

The Studio now prepares a DC model for a saved button/LED version and records ngspice runs in project history. A focused local ngspice test passed. The model uses an ideal fixed LED drop and omits the button and physical effects. Broader simulation integrations and project packs remain planned.

Reuse ngspice, KiCad and the existing digital twin. Evaluate an optional firmware/circuit simulator only after checking its actual board coverage and licence. Package artifacts with versions, checksums and limitations. Test unavailable tools and failed runs. Simulation remains computer evidence.

### M6 — PCB and mechanical handoff

The first handoff uses saved PCB dimensions and user-entered clearances and mounts to generate an open-tray OpenSCAD source and provenance ZIP. Available KiCad exports are included. The preview is a dimensional projection. CAD rendering and physical fit remain unverified.

Extend the existing KiCad handoff and evaluate an optional FreeCAD enclosure workflow using verified dimensions. Include source files and export metadata. Test known dimensions and missing-tool behavior. Manufacturing readiness and physical fit require separate review and physical evidence.

### M7 — Software and education

Preserve the SDLC gates, repository review and Academic workspace. Evaluate additional local test runners with explicit result provenance. Reuse trace links, academic exports and project documents for educational reports. Keep deployment and remote publishing outside this scope.

### M8 — Windows acceptance

Record current automated results and manually review the command center, project workspace and approval presentation using a disposable environment. Check optional tool availability and document missing tools. Physical validation, external service calls and release actions require separate authorization. Independent security assessment remains outstanding and outside this review.

### Phase 8 software handoff

The software lifecycle view can export a Markdown snapshot of the latest brief and requirements, architecture decisions, code proposals, recorded test runs and release records. Proposals retain their recorded requirement versions and commit IDs. The export reads stored records only and does not run tests, inspect release files, apply changes or publish releases. Existing review and release workflows remain in place. Support for additional test ecosystems remains dependent on the existing local runners.

### Phase 9 project research

Knowledge now stores project research notes with a source title, URL or local passage, retrieval date, excerpt, claim, source category and user-assessed confidence. Start a note from an answer or enter a reference manually. Relevant notes can be included in the project copilot context.

Migration `0015` adds the notes table. A local passage match confirms the excerpt occurs in the saved text. It does not establish the claim or the source's authority. External URLs are recorded without fetching them and remain unverified. Source categories and confidence are user supplied. Automatic web discovery and remote document retrieval remain unavailable in this workflow.

### Phase 10 lifecycle expansion

The lifecycle plan shows entry, required records, validation, approval and exit for the current workstreams. Software gates exist for inception, planning, development, QA and build/release. CI/CD, deployment, operations, maintenance, feedback and shared hybrid gates remain record only. The interface shows stored gate attempts and transitions for each visit.

The proposed 15-stage map is a planning reference. Research and requirements currently relate to inception, and architecture and design relate to planning. Integration, simulation and validation have no independent stage gates. No deployment, physical validation or new transitions were introduced.

### Phase 11 portfolio and study mode

Academic now offers a project portfolio preview and Markdown download. It assembles the latest recorded proposal, specifications, decisions, component and circuit records, source file hashes, tests, simulation and validation reports, and research references where available. A suggested presentation guide identifies the evidence to discuss.

Study mode explains recorded component rationale, connections, firmware mappings and decisions. Missing records remain explicit. Test reports and user-entered bench observations retain their source labels. The export does not run tests, create measurements or include source file contents. Review project material before sharing a portfolio.

### Phase 12 workspace navigation

The project workspace searches loaded artifact versions by content and metadata. Breadcrumbs return to the project list. Tabs support Home, End and arrow keys. Automated frontend checks passed, while manual browser accessibility and responsive acceptance remain open.

### Phase 13 performance observations

The shared work endpoint now batches project, task, dependency and result reads. A disposable four-project test measured 13 SELECTs before the change and enforces at most four afterward. A separate regression checks latest-round tasks, dependencies and results.

Code Lab and Microfactory now load on demand. In the local production build, the main JavaScript chunk decreased from 600.46 kB to 551.71 kB before gzip. The 615.64 kB 3D stage remains a separate on-demand chunk. Vite still reports large-chunk warnings. Artifact search now serializes loaded content once while a search is open. The status bar refreshes model settings after changes or reconnection without requesting them on each navigation.

The frontend suite passed 250 tests and the typechecked production build passed. Focused backend performance and workflow tests passed. Runtime memory, real-browser loading times and full-suite backend timings remain unmeasured. Security assessment and security-focused validation remain unverified.

## Dependencies and risks

- Board profiles and component evidence precede generic wiring and firmware blocks.
- Validation requires sourced limits. Missing data must remain visible.
- Simulation and CAD require optional tools and credible versioned inputs.
- Existing Python test results cannot establish other language support.
- Local resources are limited. Measure startup, bundle size and large-list behavior before optimizing.
- No new service, purchase, deployment or physical action is authorized by this roadmap.

## Approval gate

Review M0 and choose the next milestone. For embedded work, choose the second board and reference project after checking documentation and tool availability. Approve each implementation scope before work begins. No database migration, commit, push or physical operation is included in Phase 0.
