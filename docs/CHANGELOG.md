# Changelog

## 0.3.0, 29 December 2026

- Five specialists: Research Scientist, Electronics, Embedded, Test and Auditor.
- You approve or reject a circuit before firmware is written. One approval counts for one version only.
- ESP32 watering firmware, compiled by PlatformIO, with 17 logic tests run on this PC.
- Screens for parts, wiring, firmware, tests and audit.
- The planner now offers only specialists that exist, and lists work nobody covers.
- Files you changed by hand are committed before Dagsmith writes over them.
- Fixed after reading a live run: the pump had no fuse and no hand switch, and the auditor did not see the wiring.

## 0.2.1, 28 December 2026

- Settings no longer asks for a key for Ollama.
- First plans with real cloud models, through FreeLLMAPI.

## 0.2.0, 28 December 2026

- Phase 2: intent engine, planner, agent registry, orchestrator, versioned artifacts, safety topics by rule, plan and agent screens.
- Stop, retry, plan again, and recovery after a restart.
- Saving a project now sends only the fields you changed.

## 0.1.0, 28 December 2026

- Phase 0: audit, architecture, open-source research, risk register.
- Phase 1: projects with Git revisions, AI providers with keychain storage, retries and fallback, token counting, tool discovery, audit log, safety runner, dashboard.
- Fixed during testing: a slow local model was cut off at 120 s and then retried. The limit is now 300 s and slow answers are not retried.
