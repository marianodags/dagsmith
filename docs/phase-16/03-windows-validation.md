# Phase 16C — Windows workstation validation

## Environment observed

| Item | Result |
|---|---|
| OS | Windows 11 workstation, build family 26300 |
| Python | 3.11.9; project `.venv` interpreter exists |
| Node.js / npm | Node 26.15.0; npm 12.2.0 |
| uv | 0.13.14 (from prior read-only workstation discovery) |
| Frontend dependencies | `frontend/node_modules/vite/bin/vite.js` exists |
| Frontend output | `frontend/dist/index.html` exists after the current build |
| Ollama | Client 0.40.22; `ollama list` failed while starting the local server with Windows `Access is denied` |
| Optional engineering tools | Prior read-only discovery did not find Docker, PlatformIO, KiCad CLI, ngspice, FreeCAD, or ffmpeg on PATH |

No environment variable values, provider credentials, or API tokens were recorded.

## Startup and connectivity

- The current `start.cmd` checks for the project virtual environment, npm, and Vite dependencies; builds the frontend; then runs `python -m dagsmith`. The backend mounts `frontend/dist` and opens the private local URL.
- `npm --prefix frontend run build` completed successfully on this checkout. Vite reported the existing `index` and `stage` chunks above 500 kB.
- The migration smoke test completed in a separate temporary `DAGSMITH_HOME`; the test database had zero foreign-key violations.
- A backend process launched with a separate temporary home and port logged `Application startup complete`. Requests to that isolated process's `/api/health` and `/` endpoints timed out from the execution environment. Therefore backend reachability, frontend-to-backend communication, and the complete one-click startup path are not verified.
- The server process was stopped after the check. A clean restart and persisted-state restart test were not completed.
- Browser viewport review also could not connect to the local Vite preview. No rendered-browser or console-error sign-off is claimed.

## Safety and limitations

`check.cmd` was not run. Its fixed deletion target, `%TEMP%\dagsmith-migration-check`, already existed, and its contents were not inspected or deleted. The test command was instead run separately with pytest's isolated test-home fixture. The original database and project data were not used by startup or migration tests.

The local Ollama service did not start, so model availability and AI provider connectivity are unverified. Optional tool executables were not exercised. No firmware flashing or physical hardware operation was performed.

## Result

| Check | Status |
|---|---|
| Python/Node toolchain present | Passed |
| Frontend build | Passed, with existing large-chunk warning |
| Migration in separate temporary home | Passed |
| Backend application initialization in temporary home | Partially passed; startup completed in logs |
| API health and static frontend over HTTP | Blocked/unverified; local requests timed out |
| Frontend/backend integration | Not verified |
| Clean shutdown and restart persistence | Not tested |
| Ollama/model availability | Failed to start; unavailable during this check |
| Real database mutation | Not performed |
