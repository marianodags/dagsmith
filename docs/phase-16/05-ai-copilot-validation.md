# Phase 16E — AI Copilot validation

**Repository:** `main` at `a98d6dee18ea1149fd7a3e514fcf3e1b8784a210` (one commit after the requested `b593113b3c3d50ad4826f0044efd814dd3726ac7` reference).  
**Scope:** Static inspection of the Copilot/provider implementation and existing tests. No external AI request, provider credential access, or real-project operation was performed.

## Decision

**INCONCLUSIVE — the configured local-model, end-to-end workflow was not verified.** `ollama list` was attempted locally, but Ollama reported that its Windows instance could not initialize because access was denied and timed out waiting for the server. No model inventory or usable local service was established. No paid or remote provider was used as a substitute.

The source and existing tests show guarded Copilot logic, context selection, citation handling, timeout/error responses, and approval boundaries. Those checks do not prove that a real configured model can understand the representative request, produce a useful plan, or complete a stored project workflow on this workstation.

## Workflow findings

| Step | Implementation evidence | Phase 16 result |
|---|---|---|
| Idea | `backend/dagsmith/assistant.py` classifies `explore_idea`, supplies selected project context and an idea-specific instruction, then returns model text. | Implemented in source; runtime unavailable. The idea path itself does not create a project. |
| Requirements and planning | `Choice` is a closed Pydantic intent schema. `_respond` routes project creation and planning to Python functions; `Context` can retrieve focused project artifacts and matching local document passages. | Static behavior inspected; not exercised with a live model. |
| User approval | `needs_click` refuses approval, hardware, deletion, settings, key, and purchase requests from chat. Spoken project creation and planning return server-stored, one-use proposals that expire after five minutes; `/assistant/messages/{id}/confirm` performs the separate click action. | Guard and proposal code inspected. This is not evidence of physical approval or hardware execution. Typed create and first-plan requests follow their direct request path; no consequential hardware action is available from Copilot chat. |
| Artifact generation | Planning delegates to the existing `core.begin` workflow after checking for a default model and project folder. The assistant does not claim planning succeeded if the model/provider path fails. | Not run; no model/provider availability was verified. |
| Project storage | Conversations and messages are persisted; generated project work is delegated to the existing project/planning service. | No real-project write was attempted. Storage success was not tested end to end. |

## Context, evidence, and provider behavior

- `assistant._project_data` selects current-round artifacts, applies focus-specific ordering, limits results and context size, and retrieves matching project-local or shared library passages. Research notes include their stored verification/confidence fields.
- `assistant._answer` treats stored context as data, escapes `<` before placing it in a delimited block, asks the model to separate evidence, assumptions, and suggestions, and only renders supplied reference IDs. Unknown references are replaced with `[unavailable reference]`.
- Copilot messages record the response source. Provider output is not itself proof that a generated artifact, test, simulation, or physical operation succeeded.
- `providers.complete` tries configured role/default models and may try additional fitting models only from selected/allowed providers. `auto_pick` controls additional provider selection; an external provider can therefore receive prompts when explicitly configured or enabled. No such prompt was sent in this audit.
- Provider code bounds the request lifetime, handles timeouts and provider errors, tracks model health, and redacts provider errors. Provider keys are accessed through the Windows keyring implementation; this audit did not read credentials or inspect real provider records.

## Existing test evidence

The repository contains tests in `backend/tests/test_assistant.py`, `test_copilot_context.py`, and `test_providers.py` for rule-based refusals, proposal expiry/one-use confirmation, stop behavior, context filtering, reference validation, model-unavailable behavior, provider key redaction, timeouts, retry/fallback, and a live Ollama model-list check. The assistant/context/provider unit tests use scripted or monkeypatched provider behavior; the Ollama test is marked `live` and skips when Ollama is unavailable.

These tests were inspected but not executed by this report author. Root’s Phase 16B report records local suite execution separately. The live Ollama check was not run here because the service failed to start.

## Remaining verification

1. Start Ollama under the intended Windows account and verify a compatible local model is available.
2. In an isolated `DAGSMITH_HOME`, run the supported Copilot flow with the actual local model and a disposable sample project. Record whether assumptions, missing requirements, evidence labels, and unavailable-model behavior are truthful.
3. Verify a generated plan and resulting records in that isolated workspace. Do not send private project context to an external provider without explicit approval.

No conclusion is made about response quality, local model compatibility, or end-to-end persistence until those checks pass.
