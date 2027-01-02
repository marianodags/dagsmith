# Phase 16A — Repository baseline

**Inspection date:** 2027-01-02  
**Scope:** Read-only repository and workstation discovery. No application startup, tests, database access, Git synchronization, or hardware operations were performed.

## Repository state

| Check | Result |
|---|---|
| Repository root | `C:\Users\MARIANO\Desktop\AI Embedded Engineering Assistant` |
| Branch | `main` |
| HEAD | `b593113b3c3d50ad4826f0044efd814dd3726ac7` |
| Expected Phase 1–15 commit | Exact match |
| Pre-report working tree | Clean; no modified or untracked files |
| Local `origin/main` tracking ref | `b593113b3c3d50ad4826f0044efd814dd3726ac7` |
| Live GitHub branch state | Not queried. No fetch or pull was performed. |

The expected commit object is present locally and is contained by `main`. The local tracking ref matches HEAD. That establishes local consistency with the cached tracking ref, not current synchronization with GitHub.

## Repository structure and stack

The checkout contains `backend/`, `frontend/`, `docs/`, `.github/`, `projects/`, `data/`, `backups/`, and `marketing/`.

- Backend: Python 3.11, FastAPI, SQLAlchemy, SQLite, Alembic, and pytest.
- Frontend: React 19, TypeScript, Vite, and Vitest; npm lockfile is present.
- Startup: `start.cmd` launches `python -m dagsmith` through the project `.venv`.
- Verification: `check.cmd` runs Python dependency/compile checks, a migration smoke step, non-live backend tests, npm audit, frontend typecheck, tests, and build.
- Database schema history: migrations `0001` through `0015` are present.

## Documented capabilities and limits

The README and architecture docs describe a local, single-operator engineering and software workbench. Documented areas include project planning and records, specialist-assisted engineering, AI provider integration, embedded and electronics workflows, simulation/tool adapters, software lifecycle and repository workflows, knowledge/research, academic records, portfolio, backups, and safety approvals.

These are documented capabilities, not Phase 16 runtime findings. The README states that physical designs have not been proven on hardware and that the system is not multi-user or production service software. External tools and providers depend on local installation/configuration. The roadmap and limitations retain incomplete or deferred work.

## Persistent data locations

`backend/dagsmith/config.py` sets `DAGSMITH_HOME` to the repository root when unset. It derives `data/`, `projects/`, and a SQLite database URL for `data/dagsmith.db`. The existing checkout contains that database, an `api_token` file, three project directories (`microfactory-933ec7`, `smart-irrigation-72dd65`, and `usb-temperature-logger-375716`), and backup files under `backups/`.

Only names and file sizes were inspected. The database and project contents were not opened. Existing database data, token, projects, and backups are persistent user data. The application also has `data/boards`, `data/build`, `data/datasheets`, `data/library`, `data/pio-cache`, and `data/reference` directories.

## Documentation consistency

- `README.md` describes the current install requirements and `check.cmd` workflow.
- `docs/architecture/system-capability-audit.md` contains historical baseline observations and says the migration history is through `0013`; the checkout contains migrations through `0015`. Its historical test counts are explicitly not current verification.
- `docs/ARCHITECTURE.md` has a stale statement that migration `0013` is uncommitted and that the real database remains at `0012`; those statements do not match this commit's tracked migration files and are not verified against the database.
- `docs/production-readiness/13_FINAL_READINESS_REPORT.md`, `docs/production-readiness/14_OPEN_FIXES.md`, and other readiness/CI reports identify themselves as historical snapshots. Their prior test counts and runtime results must not be treated as current Phase 16 evidence.
- Baseline references requested for Phase 16 are present: README, architecture and capability audit, system upgrade roadmap, production readiness audit/report, and CI verification report.

## Workstation discovery

| Item | Observed |
|---|---|
| Python | `3.11.9`; project `.venv` exists |
| Node.js | `v26.15.0` |
| npm | `12.2.0` |
| uv | `0.13.14` |
| Git | `2.56.1.windows.2` |
| Ollama executable | Installed; `ollama --version` reported client `0.40.22` and could not connect to a running instance |
| Frontend dependencies/build output | `frontend/node_modules` and `frontend/dist` paths exist; contents were not validated |
| Environment templates | No `.env`, `.env.local`, or `backend/.env` file found at those paths |
| Optional tool executables | Not found on PATH in the discovery check: Docker, PlatformIO/`pio`, KiCad CLI, ngspice, FreeCAD, and ffmpeg |

No environment variable values or credentials were reported. The Ollama model inventory and provider configuration remain unverified. Process/port state, package health, startup, shutdown, migration behavior, and frontend/backend connectivity belong to later phases.

## Risks and immediate blockers

1. Persistent data is stored inside the source checkout by default. Later migration and runtime checks must use a separate test home and must not start the app against the real database.
2. `check.cmd` removes `%TEMP%\dagsmith-migration-check` recursively before its migration smoke test. That fixed-path deletion must be reviewed before running the script; Phase 16A did not run it.
3. Ollama is installed but no running server answered the version probe. Local AI verification is blocked until service availability is checked in its own phase.
4. Optional engineering executables were not detected on PATH. Workflows requiring them cannot be assumed ready.
5. Some architecture text conflicts with migration files in the expected commit. The real database schema has not been inspected, so its revision is unknown.
6. GitHub's live `main` and Actions state have not been checked. No synchronization was attempted.

## Phase 16A conclusion

The local repository is at the exact expected Phase 1–15 commit, on `main`, with a clean pre-report working tree. Its cached `origin/main` ref matches. There is no Phase 16A discrepancy that requires stopping for repository synchronization. The workstation has the documented Python/Node toolchain paths, but live services and optional engineering tools are not established as ready.

## Proposed next verification steps

After approval to continue, independently check the read-only GitHub Actions state, then inspect the existing test configuration and design an isolated test home. Do not run `check.cmd` until its fixed temporary deletion target is confirmed safe or replaced by a user-approved safe procedure. Keep the real database and project data untouched. Continue with later Windows, data, AI, engineering, security, and UI phases only with evidence recorded separately.
