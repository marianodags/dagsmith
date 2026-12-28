# Database design

SQLite now, through SQLAlchemy, with no SQLite-only column types so PostgreSQL stays possible. PostgreSQL has not been tested.

Dagsmith runs Alembic migrations at every start. To add tables: edit `db.py`, then run `alembic revision --autogenerate -m "name"` in `backend`, read the result, and test it. A test fails if models and migrations differ. Back up `data/dagsmith.db` before upgrading.

## Built

0001: `projects`, `ai_providers`, `model_configurations`, `ai_calls`, `audit_logs`, `settings`

0002: `engineering_tasks`, `task_dependencies`, `artifacts`, and `ai_calls.task_id`

0003: `decisions`, your yes or no to one exact artifact version. It cannot be changed afterwards.

0004: `conversations`, `messages`, `knowledge_documents`, `knowledge_chunks` with a full-text index, `physical_approvals`, `bench_results`

`audit_logs` also serves as the system event feed. Large files stay in the project folder.

## Planned, each with the phase that uses it

| Phase | Tables |
|---|---|
| Later | `engineering_decisions`, `risk_assessments`. Simulations and tests live in their artifacts |

Differences from the prompt's list: `artifacts` holds one row per version, so it replaces `artifact_versions`. `ai_calls` plus the attempt count on each task replace `agent_runs`. Requirements live inside the plan artifact until phase 6 needs to link them to tests. `agents`, `agent_capabilities`, `tools` and `tool_permissions` live in code, because a permission that sits in an editable table is weaker than one in reviewed code. `users` and `project_members` wait until more than one person uses Dagsmith.
