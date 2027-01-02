# Dagsmith Engineering Laboratory

A local-first engineering and software workbench. Describe a project, work with specialist agents, run supported local tools, and keep evidence and decisions together.

Dagsmith is designed for a single operator on a Windows computer. It does not deploy, publish, push code, or operate physical hardware without an explicit approval step.

**Current status:** Supported for single-operator local personal use on this Windows PC. Engineering workflows and the software/hybrid lifecycle are implemented. The lifecycle has gates for INCEPTION, PLANNING, DEVELOPMENT, QA and BUILD_RELEASE; CI/CD, deployment, operations, maintenance and feedback stages are records only and cannot pass a gate. Dagsmith does not deploy, publish, push code, or operate physical hardware. It is not a multi-user or production service. See the roadmap, limitations and production-readiness notes.

> **No physical design has been proven on real hardware yet.** Simulations, generated documents and firmware compilation are computer-based evidence, not proof that a finished machine is safe. Review designs and perform controlled bench validation before building.

## What works today

- **Projects and planning:** project folders, plans, tasks, results, approvals, history and backups.
- **Engineering workflows:** specialist-assisted research, calculations, circuit design, simulation, firmware and documentation.
- **Software and hybrid projects:** project types, product briefs, requirements, acceptance criteria, stories, risks, decisions, milestones, lifecycle stages and trace links.
- **Repository workflow:** link a local Git repository, propose changes in Dagsmith's own Git copy, inspect diffs, run sandbox tests, record a decision, and apply an approved change as a new branch. Applying does not check out, merge, push or deploy.
- **Code lab:** run supported code in an isolated Docker sandbox after an explicit action.
- **Electronics and boards:** circuit simulation and board-layout workflows, subject to local tools being installed.
- **Microfactory:** a virtual sorting-machine workflow with simulated sensors, motors, firmware and vision.
- **Knowledge and research:** add documents, search them and use cited passages in project work.
- **Academic papers:** capstone, thesis and research-paper workspace with ordered chapters, project evidence, library-quote references, citation-controlled drafting and local Markdown/HTML/DOCX/PDF exports.
- **Embedded Studio:** versioned button/LED reference designs for curated ESP32 and Arduino Nano profiles, digital checks, source handoff and an optional DC simulation.
- **Project evidence:** research notes, artifact search, a portfolio and a study guide assembled from stored project records.
- **AI providers:** configure supported API providers or local model gateways. Provider keys are stored in the Windows credential vault, not in the project database.
- **Safety and audit:** explicit approval for supported physical operations, with a record of decisions and actions.

The Agents and Tools pages show what is registered and whether a capability is available, missing or only mocked.

## Requirements

- Windows 11.
- Git.
- Python 3.11.
- Node.js 24 and npm.
- uv.
- Optional local tools listed below.

Install Git, Python, Node.js and uv using their official Windows installers or a trusted package manager. Restart PowerShell after installation so their commands are on PATH.

## Install from a clean computer

Open PowerShell:

```powershell
git clone https://github.com/marianodags/dagsmith.git
cd dagsmith

uv venv .venv --python 3.11
uv pip install --python .venv\Scripts\python.exe -r backend\requirements.txt
npm --prefix frontend ci
```

If Python 3.11 is not installed, uv can download it. This requires an internet connection. After installation, double-click `start.cmd` from the project folder. It builds the frontend, starts the backend, and opens the private local link in your browser. Keep the terminal window open. The private start link contains an access token; do not share it.

### Optional programs

| Program | Used for | If missing |
|---|---|---|
| Docker Desktop | Isolated code-lab and repository test sandbox | Sandbox execution is unavailable |
| PlatformIO | Firmware project setup and builds | Firmware build checks cannot run |
| KiCad and ngspice | Circuit and PCB design/check workflows | External-tool operations are unavailable |
| FreeCAD and CalculiX | Mechanical models and selected structural calculations | Those mechanical operations are unavailable |
| Ollama | Local model serving | Use a configured remote provider |
| ffmpeg | Camera/media conversion tasks | Those media tasks are unavailable |
| KokoroTTS server | Local text-to-speech | Read-aloud is unavailable |

A listed tool is not necessarily installed or verified. Check its status in the Tools page.

## First use

1. Start Dagsmith and open the private link printed in the terminal.
2. Open Settings → Providers and add a provider or local model gateway.
3. Choose a model for the default role. Planning refuses to start without one.
4. Create a project and choose its type. Engineering projects use the engineering workflow; software and hybrid projects use the software lifecycle.
5. Read the brief, requirements, risks and generated results. Review evidence before approving a gate or change.
6. For a software project, link a local Git repository, propose a change, run its tests in the sandbox, inspect the exact commit and decide whether to approve it.
7. Make a backup before significant updates or moving the project to another computer.

Do not enter confidential designs or credentials into a third-party model provider unless its data-handling terms are acceptable.

## Test and validate

From the repository root, after dependencies are installed:

```powershell
.\check.cmd
```

This runs the automatic checks that CI runs: Python dependency consistency, Python compile check, migration smoke check in a temporary `DAGSMITH_HOME`, non-live backend tests, frontend dependency audit, type check, tests and production build. To run groups separately:

```powershell
cd backend
..\.venv\Scripts\python.exe -m pip check
..\.venv\Scripts\python.exe -m compileall -q dagsmith tests
..\.venv\Scripts\python.exe -m pytest -q -m "not live"
cd ..
npm --prefix frontend audit --omit=dev --audit-level=high
npm --prefix frontend test
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

Tests marked live use real programs or services on the computer. Run them only when you intend to exercise those tools. A skipped live test is not a pass. GitHub Actions is configured to run these checks on Windows. See docs/CI.md.

## Back up, update and restore

Make a backup in Settings or from the repository root:

```powershell
.\.venv\Scripts\python.exe -m dagsmith.backup
```

Backups contain the database, project folders, library files and recorded change history. They do not contain the Windows credential vault or API access token. Enter provider keys again after restoring on another computer.

Before updating, back up your data and stop Dagsmith:

```powershell
git pull --ff-only
uv pip install --python .venv\Scripts\python.exe -r backend\requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
```

Start Dagsmith again. Database migrations are applied at startup. Keep the backup until you have checked that your projects open correctly.

Restore only into a new or empty folder:

```powershell
.\.venv\Scripts\python.exe -m dagsmith.backup restore .\backups\FILE.zip C:\Dagsmith-Restored
```

Set DAGSMITH_HOME to the restored folder before starting Dagsmith. Restore never overwrites a non-empty folder.

## Settings and environment variables

| Variable | Purpose |
|---|---|
| DAGSMITH_HOME | Root folder for database, data and projects |
| DAGSMITH_PORT | Local web server port (default: 8765) |
| DAGSMITH_API_TOKEN | Optional access token override |
| DAGSMITH_DATABASE_URL | Optional SQLAlchemy database URL |
| DAGSMITH_SANDBOX_IMAGE | Optional Docker image for sandbox execution |
| DAGSMITH_KOKORO_PORT, DAGSMITH_KOKORO_VOICE | KokoroTTS connection and voice |
| DAGSMITH_API | Backend URL used by the frontend development server |

Keep DAGSMITH_HOME outside the source checkout if you want to update or remove the code without touching project data.

## Remove Dagsmith

1. Make and verify a backup.
2. Stop Dagsmith and close its terminal window.
3. Remove providers in Settings first if you also want their stored credentials deleted.
4. Delete the source checkout.
5. Delete DAGSMITH_HOME only if you intend to permanently delete the database, projects, library and backups.

Deleting the source checkout alone does not delete data stored in a separate DAGSMITH_HOME.

## Documentation

Start with the [user guide](docs/USER_GUIDE.md), [architecture](docs/ARCHITECTURE.md) and [system upgrade roadmap](docs/roadmap/system-upgrade-roadmap.md). The roadmap maps milestones A–J to implemented scope and remaining acceptance work. The [test strategy](docs/TEST_STRATEGY.md) records the latest focused validation.

See docs/USER_GUIDE.md, docs/TROUBLESHOOTING.md, SECURITY.md, docs/ARCHITECTURE.md, docs/FRONTEND.md, docs/ENGINEERING_WORKFLOWS.md, docs/TOOL_INTEGRATIONS.md, docs/DATABASE_DESIGN.md, docs/IMPLEMENTATION_ROADMAP.md, docs/TEST_STRATEGY.md, docs/CI.md, docs/LIMITATIONS_REGISTER.md and docs/CHANGELOG.md.

No license has been selected for this repository. Until the owner adds a license, do not assume that the code may be redistributed or reused.
