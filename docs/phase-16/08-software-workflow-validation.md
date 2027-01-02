# Phase 16H — Software workflow validation

**Repository:** `main` at `a98d6dee18ea1149fd7a3e514fcf3e1b8784a210` (the requested `b593113b3c3d50ad4826f0044efd814dd3726ac7` is an ancestor).  
**Method:** Read-only review of the software lifecycle, Code Lab, repository workflow, and existing tests. No sample project was created, no generated program was run, and no user repository or project data was changed.

## Workflow findings

| Stage | Implementation and status | Evidence and limits |
|---|---|---|
| Requirements | **Implemented; end-to-end generation not verified.** Software/hybrid projects have versioned product briefs, requirements, acceptance criteria, stories, risks, decisions, milestones, and trace links. | `backend/dagsmith/sdlc.py:1007-1467`; `backend/tests/test_sdlc.py` covers validation, stable requirement keys, gate evidence, risks, stage transitions, trace links, and stale evidence. A real model-backed requirements workflow was not run. |
| Architecture and planning | **Implemented as records and gated lifecycle state.** Gate transitions depend on required records and a human decision. Later lifecycle templates do not report a pass without evidence. | `backend/dagsmith/sdlc.py:3`, `:381-430`, `:1375-1409`; `backend/tests/test_sdlc.py::test_other_gate_templates_do_not_fake_a_pass` and `::test_stages_open_in_order_and_one_at_a_time`. Full product planning through a configured model was not verified. |
| Code generation | **Implemented in Code Lab; generated output remains unverified until run.** A program version can be authored by the user or requested from a model and stores its files, request, notes, and run history. | `backend/dagsmith/code_lab.py:1-43`, `:123-166`. No sample program was generated in this audit. |
| File management | **Implemented with separate boundaries.** Code Lab stores versioned program text. Repository proposals are held in Dagsmith’s own bare copy; the linked working folder is not checked out or edited by the proposal flow. | `backend/dagsmith/repositories.py:1-4`, `:147-176`, `:621-745`; `backend/tests/test_repositories.py::test_a_repository_is_only_read` and `::test_a_change_is_tested_approved_applied_and_taken_back`. Tests use temporary repositories. |
| Test generation and execution | **Implemented; real container execution not established in this audit.** Code Lab runs only after an explicit request. The repository workflow records test results against a revision. Non-live tests use a fake Docker runner; live tests exercise an installed Docker environment. | `backend/dagsmith/code_lab.py:165-184`, `backend/dagsmith/sandbox.py:1-4`, `:186-256`, `backend/dagsmith/repositories.py:871-896`; `backend/tests/test_sandbox.py` covers refusal, isolation arguments, result parsing, timeout and cleanup with fakes. Its Docker integration cases are marked `live` and were not run. |
| Debugging support | **Implemented as a model-assisted follow-up.** A failed Code Lab run can be included in a fix request; the fix creates a new version. It is not evidence that a fix is correct. | `frontend/src/pages/CodeLab.tsx:33-40`, `:129-145`; `backend/dagsmith/code_lab.py:103-110`. No model-backed debug session was run. |
| Documentation and lifecycle records | **Implemented as saved artifacts/records; some lifecycle areas are record-only.** Gate evaluation can be stale when its underlying evidence changes. | `backend/dagsmith/sdlc.py:434-474`, `:1375-1467`; `backend/tests/test_sdlc.py::test_a_passed_gate_is_stale_when_anything_it_rests_on_changes`. Deployment and operations are not shown as executable workflows by this review. |

## Test evidence

- Existing coverage is in `backend/tests/test_sdlc.py`, `backend/tests/test_repositories.py`, `backend/tests/test_sandbox.py`, and `frontend/src/pages/code.test.tsx`.
- Repository tests construct temporary Git repositories and a fake Docker runner. They establish deterministic workflow behavior in those test conditions, not a successful real Docker integration.
- The live Docker tests are excluded by the documented non-live suite marker and were not run as part of this review.
- The exact CI backend partitions were started with isolated temporary homes but did not complete: core stopped at 39%, REST at 54%, and firmware stalled at `test_python_and_cpp_read_the_same_lines_in_the_same_way` beyond the test’s expected subprocess timeout. Each was stopped without a final pytest summary. Therefore the associated backend workflow tests are **not fully verified**; no generated sample software project was exercised end to end.

## Acceptance limits

This review did not create a sample software project or exercise the full user workflow from requirements through generated files, test execution, debugging, and stored artifacts. The end-to-end workflow is therefore **partially implemented and not end-to-end verified**. No application claim of passing tests should be based on generated tests alone; execution evidence must come from the recorded runner result. No private repository, existing project files, or user database were used for this phase.
