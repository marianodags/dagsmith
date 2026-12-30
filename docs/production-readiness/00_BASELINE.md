# Baseline

Taken 2026-12-31, before any change of this audit. Every line was read or run on this PC.

| Item | Observed |
|---|---|
| Repository | `main` at `62e3e5e`, equal to `origin/main`. 28 uncommitted entries (15 changed files, 13 new paths): software lifecycle, CI workflow, command palette. They were kept as they are |
| License | No `LICENSE` file. The owner has to choose one |
| Size | Backend 20,629 lines of Python in `backend/dagsmith`; frontend 12,073 lines of TypeScript |
| Shape | One FastAPI process on 127.0.0.1 with SQLite, serving a built React page. Own task queue in `core.py`, 22 agents |
| Runtime here | Python 3.11.9, Node 26.15.0, Git 2.56.1. The README asks for Python 3.11+ and Node 24+ |
| PC | Windows 11 build 26300, 15.7 GB RAM (1.9 GB free while tests ran), 68 GB free on C: |
| Tests collected | Backend 1,988 in 43 files (57 marked `live`), frontend 200 in 29 files |
| Lint | No linter is set up. Static checks are `tsc --noEmit` and `python -m compileall` |
| CI | `.github/workflows/ci.yml` exists only in the working tree. It has never run on GitHub |
| Real database | Schema `0009`, `PRAGMA integrity_check` ok, read only. The code is at `0011`, so the next real start migrates it |
| Projects in it | Smart irrigation (TESTING) and Microfactory (BLOCKED: T6 and T12 failed, T8, T9, T10 blocked) |
| Running at the time | Dagsmith itself off. FreeLLMAPI gateway up on 31415, KokoroTTS up on 7860 |
| Not reachable | GitHub Actions results (`gh` is not logged in). No board, motor or sensor is connected or was used |

Earlier baseline by the owner: [PHASE0_AUDIT_BASELINE.md](../research/competitive-analysis/PHASE0_AUDIT_BASELINE.md). It was written before `sdlc.py`, so its line "No SDLC tables" is out of date.

## Commands used

```
git status --short; git diff --stat
cd backend; ../.venv/Scripts/python.exe -m pytest --collect-only -q
cd frontend; npm test; npm run typecheck
python -c "sqlite3.connect('file:data/dagsmith.db?mode=ro', uri=True)" (schema version and integrity)
```

Results are in [03_TEST_RESULTS.md](03_TEST_RESULTS.md).
