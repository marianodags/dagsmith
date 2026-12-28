# Dagsmith Engineering Laboratory

A personal, local-first engineering lab: describe an invention, let specialist agents design it, run real tools, and keep the evidence.

**Status: Phases 1 and 2 work, and half of phase 3. For small ESP32 watering projects Dagsmith goes from idea to checked parts, wiring, compiled firmware and an audit. Nothing has been tested on real hardware.** See the [roadmap](docs/IMPLEMENTATION_ROADMAP.md).

> **Do not build the watering design on real parts yet.** A review found that the pump can start by itself right after a board reset. The fix is in progress.

## Start

Double-click `start.cmd`. Your browser opens Dagsmith with a private link. If it does not, copy the link from the window.

## What works today

- Create, edit and archive invention projects. Each has its own folder and a Git revision per change.
- Plan a project: Dagsmith states what it understood, asks questions, and writes requirements, tasks and risks. Stop, retry and plan again; old versions are kept.
- Design a small ESP32 waterer: parts with datasheet lines, wiring, parts list, firmware and a bench test list. You approve the circuit before firmware is written. Dagsmith never loads firmware onto a board.
- Add Anthropic, OpenAI, Ollama or OpenAI-compatible providers. Keys go to the Windows keychain.
- Choose a default model and test it with a real request. Tokens are counted; cost appears once you enter prices.
- See which engineering tools are installed, and how to add the missing ones.
- Every change is written to an audit log.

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
cd backend; ..\.venv\Scripts\python.exe -m pytest
npm --prefix frontend test
npm --prefix frontend run build
```

Tests marked `live` use real programs on this computer. All others use mocks.

## Your data

`data/` holds the database and the access token. `projects/` holds your work. Copy both to back up. API keys are not in either one.
Set `DAGSMITH_HOME` to keep them somewhere else.

## Documents

[Architecture](docs/ARCHITECTURE.md) · [Agents](docs/AGENT_ARCHITECTURE.md) · [Workflows](docs/ENGINEERING_WORKFLOWS.md) · [Tools](docs/TOOL_INTEGRATIONS.md) · [Voice](docs/VOICE_ARCHITECTURE.md) · [Safety](docs/SAFETY_AND_SECURITY.md) · [Database](docs/DATABASE_DESIGN.md) · [Roadmap](docs/IMPLEMENTATION_ROADMAP.md) · [Tests](docs/TEST_STRATEGY.md) · [Limitations](docs/LIMITATIONS_REGISTER.md) · [Open-source research](docs/OPEN_SOURCE_RESEARCH.md) · [Changelog](docs/CHANGELOG.md)
