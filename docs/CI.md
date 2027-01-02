# Continuous integration

`.github/workflows/ci.yml` runs the automatic checks on GitHub Actions. The local `check.cmd` runs the same check steps after dependencies are already installed; CI also runs `pip install` and `npm ci` first. Neither deploys, publishes, commits, releases or touches real hardware.

## Triggers and permissions

- Runs on pushes to `main`, pull requests targeting `main` or `software-lifecycle-readiness`, and manual `workflow_dispatch`.
- `permissions: contents: read` only. No repository secrets are required.
- One run per ref; a newer run cancels the older one for the same ref.
- Jobs run on `windows-latest` because Dagsmith targets Windows: Windows keychain, Job Objects, paths and project-folder checks are part of the product.

## Jobs

### Backend tests and migrations

Three jobs side by side: `core`, `firmware` and `rest`. `rest` runs every file that the other two do not name, so a new test file is always included.

1. Checkout, Python 3.11, pip cache keyed on `backend/requirements.txt`.
2. Install `backend/requirements.txt`, then `python -m pip check`.
3. Syntax check: `python -m compileall -q dagsmith tests`.
4. Migration smoke check against a temporary `DAGSMITH_HOME`:
   `python -c "from dagsmith import db; db.migrate(); print('migrations applied')"`.
5. Non-live tests: `python -m pytest -q -m "not live" --junitxml=test-results.xml`.
6. Upload `backend/test-results.xml` as artifact `backend-test-results-<part>` with `if: always()`.

### Frontend checks and build

1. Checkout, Node 24, npm cache keyed on `frontend/package-lock.json`.
2. `npm ci`.
3. Dependency audit: `npm audit --omit=dev --audit-level=high`.
4. Type check: `npm run typecheck`.
5. Tests: `npm test`.
6. Production build: `npm run build` (runs `tsc --noEmit` again, then Vite).

## Local equivalents

From the repository root on Windows, after installing dependencies:

```powershell
# Everything CI checks for the automatic checks
.\check.cmd

# Clean setup first (same install steps as CI; needs network access)
cd backend
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
cd ..
npm --prefix frontend ci

# Backend, with a clear failure per step
cd backend
..\.venv\Scripts\python.exe -m pip check
..\.venv\Scripts\python.exe -m compileall -q dagsmith tests
$env:DAGSMITH_HOME = Join-Path $env:TEMP 'dagsmith-migration-check'
..\.venv\Scripts\python.exe -c "from dagsmith import db; db.migrate(); print('migrations applied')"
$env:PYTHONUTF8 = '1'
..\.venv\Scripts\python.exe -m pytest -q -m "not live"
cd ..

# Frontend
cd frontend
npm audit --omit=dev --audit-level=high
npm run typecheck
npm test
npm run build
```

`check.cmd` uses the temporary `%TEMP%\dagsmith-migration-check` folder as `DAGSMITH_HOME`, so the smoke migration never touches your real database. It does not install packages and does not run `live` tests. Pytest runs with `-rs`, so skipped tests show their reasons. A skipped test (for example Docker sandbox tests when Docker is missing) is not a pass.

`@pytest.mark.live` tests are excluded in CI because they use real programs and services on the developer machine. Run them on demand with:

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q -m live
```

They skip when a tool is missing. A skipped live test is not a pass.

## Action pinning

Actions are pinned by commit SHA; the tag is in the comment. Update the SHA and comment together after checking the upstream release.

| Action | Version | Commit |
|---|---|---|
| `actions/checkout` | v6 | `d23441a48e516b6c34aea4fa41551a30e30af803` |
| `actions/setup-python` | v6 | `ece7cb06caefa5fff74198d8649806c4678c61a1` |
| `actions/setup-node` | v6 | `249970729cb0ef3589644e2896645e5dc5ba9c38` |
| `actions/upload-artifact` | v5 | `330a01c490aca151604b8cf639adc76d48f6c5d4` |

## Known limits

- Backend dependency consistency is checked with `pip check`; backend CVE scanning is not yet a hard CI gate. An OSV query on 2026-12-30 found `Pillow==13.0.0` affected by `GHSA-rr9w-vmjp-9cg9` with no fixed release published on PyPI at that time. Track the advisory and upgrade when a fixed release is available; do not add a scanner that silently accepts it.
- Firmware compilation and desktop engineering tools (PlatformIO, Zig, KiCad, ngspice, CalculiX, Docker, Arduino CLI) are not installed on the GitHub runner. Their mocked tests run in the backend job; real-tool checks remain `live` and run on a workstation with the tools installed.
- No linter is configured in this repository yet. Python syntax/import compilation, TypeScript type checking and tests are the current static checks.
- The workflow does not run on a schedule, deploy anything, or publish packages.
