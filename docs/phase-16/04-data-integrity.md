# Phase 16D — Data integrity and existing projects

**Inspection date:** 2027-01-02  
**Repository:** `main` at `a98d6dee18ea1149fd7a3e514fcf3e1b8784a210`  
**Scope:** Storage layout, read-only integrity checks on the existing SQLite database, and safe test-home migration. No backup, migration, write, restore, or project mutation was performed against the original data.

## Storage map

`backend/dagsmith/config.py` uses the repository root as `DAGSMITH_HOME` when that variable is unset. The data directory is `data/`, project folders are under `projects/`, and the default SQLite database is `data/dagsmith.db`. `DAGSMITH_DATABASE_URL` can override the database URL; neither override variable was configured in the inspected shell.

| Data | Storage location / mechanism | Evidence |
|---|---|---|
| Projects, task plans, artifacts, decisions, lifecycle records, simulation and test records | SQLite tables in `data/dagsmith.db`; project work files in `projects/<slug>/` | `config.py:7-11`, `db.py`, `projects.py:31` |
| Conversations and messages | SQLite `conversations` and `messages` tables | `assistant.py:32-42` |
| Research notes, academic papers, AI provider/model configuration, settings | SQLite tables | `research_notes.py`, `academic.py`, `db.py` |
| Uploaded knowledge documents | `data/library/` plus document records in SQLite | `knowledge.py:189,219` |
| PCB files, firmware/build outputs, reference builds and PlatformIO cache | `data/boards/`, `data/build/`, `data/reference/builds/`, `data/pio-cache/` | `pcb.py:662`, `firmware.py:74,84`, `reference.py:87` |
| Datasheets and component metadata/checks | `data/datasheets/`, database and `data/component_checks.json` | `research.py`, `components.py:281-289` |
| Backups | `backups/` under `DAGSMITH_HOME` | `backup.py:24` |
| Local API token | `data/api_token` | `config.py:18-23` |
| Provider credentials | Windows credential vault; not in the project database | README and provider implementation |

The inspected default home contains three project rows, ten backup files, and six data subdirectories. Aggregate database counts were three projects, 130 engineering tasks, 103 artifacts, one conversation, four messages, two electronics runs, two microfactory runs, and zero research-note or academic-paper rows. Names, IDs, message contents, provider values, token contents, and project files were not read into the report.

## Read-only results

The existing database was opened with SQLite `mode=ro`.

- `PRAGMA integrity_check`: `ok`.
- `PRAGMA foreign_key_check`: zero violations.
- Recorded Alembic revision: `0015`.
- Tables present: 54.
- The existing database was not migrated or written.
- A separate migration smoke test ran under a new temporary `DAGSMITH_HOME`; migration completed and that temporary database reported zero foreign-key violations.

These checks confirm database-file and current foreign-key consistency at inspection time. They do not establish that each user project’s files are all readable or that project contents are semantically correct. No prior snapshot was available to compare project IDs, metadata, or artifact references across an update.

## Existing project files and backups

The project directory exists and contains three project folders. The database was not opened through the application, and project folders or artifacts were not opened, changed, or overwritten. The backup directory exists and contains ten files; their contents were not inspected.

The existing backup implementation (`backend/dagsmith/backup.py`) uses SQLite’s online backup API, packages the database with project folders, the knowledge library, boards, reference builds and associated Git bundles, and validates the archive before publishing it. It excludes the local API token and Windows credential vault. It includes data the operator typed into Dagsmith, so a backup contains private project and conversation information.

No backup was created. Before creating one, the operator should choose and approve the destination and handling method. A suitable option is Dagsmith’s built-in backup to a protected local folder with enough free space, followed by keeping the archive out of shared or public locations. A restore should target a separate empty folder, as the CLI enforces.

## Migration and failure-path coverage

`check.cmd` removes `%TEMP%\dagsmith-migration-check` before its smoke migration. That exact directory already existed at inspection time, so `check.cmd` was not run. A prior attempt with an alternate, inaccessible `C:\tmp` path failed before migration and did not touch the existing fixed directory or application database.

The backend test fixture sets a temporary `DAGSMITH_HOME` before importing Dagsmith and asserts the engine path is inside that home before tests that drop tables. Backup and migration failure paths have existing tests, but any such tests run only against their isolated test home. No destructive, restore, or partial-write test was run against the original database.

## Result

**Read-only database integrity: passed.** Existing records remain present at the aggregate level. Application-level file opening, real-project refresh/restart persistence, and cross-update ID stability were not exercised against the user’s data. No original data or backup was modified.
