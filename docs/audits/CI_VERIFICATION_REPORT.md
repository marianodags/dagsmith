# CI verification

The Windows workflow in `.github/workflows/ci.yml` was parsed locally with PyYAML. [Matrix output](results/ci-matrix.txt) records 45 test files. The core, firmware and rest shards have 4, 5 and 36 files respectively, with no overlap or omission. The check includes the new isolation test file.

Reproduce from the repository root with `python docs/audits/verify_ci_matrix.py` using Python with PyYAML installed. The script checks file assignment only.

The workflow includes a temporary-home migration smoke check, non-live pytest selection and JUnit uploads with `if: always()`. Frontend commands include typecheck, tests and build. Local selected checks passed. The full workflow was not run on GitHub Actions. Dependency vulnerability checks were not performed.

Actual artifact upload, hosted environment behavior and failure propagation remain unverified.
