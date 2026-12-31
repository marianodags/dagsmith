# Dagsmith Engineering Laboratory

A personal, local-first engineering lab: describe an invention, let specialist agents design it, run real tools, and keep the evidence.

Twenty specialist agents research parts, draw and check circuits, write and compile firmware, simulate, test, audit and document. You approve what matters.

**Status:** Engineering workflows and an SDLC foundation are implemented. For small ESP32 watering projects Dagsmith goes from idea to checked parts, wiring, compiled firmware, tests and documents. Other engineering projects get a plan, calculations and documents. SDLC deployment and operations remain planned. See the [roadmap](docs/IMPLEMENTATION_ROADMAP.md) and [architecture](docs/ARCHITECTURE.md).

> **Nothing Dagsmith designed has been built or measured yet.** Every result is on paper or on a computer, also the simulations. Do the bench tests in order, have someone who knows electronics check the wiring, and read the [limitations](docs/LIMITATIONS_REGISTER.md) first.

## Start

Double-click `start.cmd`. Your browser opens Dagsmith with a private link. If it does not, copy the link from the window.

## What works today

- **Command center:** what runs, which agents work, what waits for you, what failed.
- **Projects:** each has its own folder with a Git revision per change. Plan, stop, retry and plan again. Old versions are kept.
- **Design a small ESP32 waterer:** parts with datasheet lines, wiring, parts list, firmware, simulation of the pump logic, tests, audit, manual. You approve the circuit before firmware is written.
- **Electronics lab:** simulate your own netlist with ngspice, see the schematic and the curves, compare runs, and try tolerances. Known circuits show how close it is to the formula.
- **Microfactory:** a virtual sorting machine with camera, belt and chute. Put objects in, break it on purpose, and see what its controller does. Its electronics are designed, simulated and rule checked. Never built.
- **Calculators** for electrical, mechanical, robotics, vision, civil, chemical, vehicle and energy work, with fixed textbook formulas. A bar fixed at one end is also computed by CalculiX.
- **Assistant:** ask how things stand, create and plan projects. Answers can be read aloud by your own KokoroTTS server. It can never approve anything.
- **Knowledge:** add documents, search them, and get answers with exact quotes. The specialists read them too, and their quotes are checked.
- **Tools:** each engineering tool has a self-test with a known answer. A tool that is only listed says so.
- **Safety Center:** loading firmware on a board or listening to one needs your approval for exact files, port and board. Never tried with a real board.
- **AI providers:** Anthropic, OpenAI, Ollama or anything OpenAI-compatible. Keys go to the Windows keychain.
- **Backup and restore**, and an audit log of every change.

## Use FreeLLMAPI or another local gateway

In Settings, choose Add a provider, type OpenAI-compatible, address `http://127.0.0.1:31415/v1`, and paste the unified key from its dashboard. Then choose the model. Free gateways pass your text to outside companies, so keep private designs off them.

## Install from scratch (Windows 11, Python 3.11+, Node 24+, Git, uv)

Run from the project folder:

```powershell
uv venv .venv --python 3.11
uv pip install --python .venv\Scripts\python.exe -r backend\requirements.txt
npm --prefix frontend install
npm --prefix frontend run build
```

Tool environment, needed to compile and test firmware. It is separate because PlatformIO pins older web libraries:

```powershell
uv venv .venv-tools --python 3.11
uv pip install --python .venv-tools\Scripts\python.exe -r backend\requirements-tools.txt
```

## Test

```powershell
cd backend; ..\.venv\Scripts\python.exe -m pytest; cd ..
npm --prefix frontend test
npm --prefix frontend run build
```

Tests marked `live` use real programs on this computer. All others use mocks.
The same automatic checks run in [CI](docs/CI.md); `check.cmd` runs the local non-live set.

## Your data

`data/` holds the database and the access token. `projects/` holds your work. API keys are in neither.
Set `DAGSMITH_HOME` to keep them somewhere else.

Make a backup in Settings, or from `backend`:

```powershell
..\.venv\Scripts\python.exe -m dagsmith.backup
```

Restore one into a new, empty folder. Nothing is overwritten:

```powershell
..\.venv\Scripts\python.exe -m dagsmith.backup restore ..\backups\FILE.zip C:\new-folder
```

## Documents

[Architecture](docs/ARCHITECTURE.md) · [Frontend](docs/FRONTEND.md) · [Agents](docs/AGENT_ARCHITECTURE.md) · [Workflows](docs/ENGINEERING_WORKFLOWS.md) · [Tools](docs/TOOL_INTEGRATIONS.md) · [Electronics tools](docs/electronics/EDA_TOOL_REGISTRY.md) · [SPICE](docs/electronics/SPICE_INTEGRATION.md) · [Voice](docs/VOICE_ARCHITECTURE.md) · [Safety](docs/SAFETY_AND_SECURITY.md) · [Database](docs/DATABASE_DESIGN.md) · [Roadmap](docs/IMPLEMENTATION_ROADMAP.md) · [Tests](docs/TEST_STRATEGY.md) [CI](docs/CI.md) · [Limitations](docs/LIMITATIONS_REGISTER.md) · [Open-source research](docs/OPEN_SOURCE_RESEARCH.md) · [Changelog](docs/CHANGELOG.md)
