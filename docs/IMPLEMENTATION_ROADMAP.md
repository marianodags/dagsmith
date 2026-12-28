# Implementation roadmap

| Phase | State | Verified how |
|---|---|---|
| 0 Audit and architecture | Completed | These documents |
| 1 Core platform | **Completed, tested** | See below |
| 2 Dagsmith Core | **Completed, tested** | See below |
| 3 First ten specialists | **Five of ten built and tested** | See below |
| 4 Knowledge system | Not started | |
| 5 Tool integrations | PlatformIO and Zig in use. The rest not started | |
| 6 Simulation and testing | Not started | |
| 7 Other specialists | Not started | |
| 8 Voice | Not started | |
| 9 Desktop and hardware | Not started | |
| 10 Production readiness | Not started | |

## Phase 1 acceptance

| Criterion | Result |
|---|---|
| Application starts | Tested live in a browser |
| Migrations work | Tested, including a second run and a match with the models |
| Create and retrieve a project | Tested by API and by clicking through the app |
| Provider settings stored securely | Tested with a mock keychain, plus a real store, read and delete in the Windows keychain |
| Frontend and backend work together | Tested live |
| Real AI answer | Tested live with Ollama `qwen2.5-coder:7b`. Anthropic and OpenAI were tested with mocks only, no key was available |

## Phase 2 acceptance

| Criterion | Result |
|---|---|
| Describe a project in plain words | Tested live |
| Structured plan is created | Tested live with the irrigation idea and Ollama `qwen2.5-coder:7b`: 4 requirements, 8 tasks, 198 seconds, no failed answers |
| Suitable agents are chosen | The mechanism is tested. The choice depends on the model: this small one gave no task to the Embedded Engineer for an ESP32 project, and added a daily schedule nobody asked for |
| Outputs are stored as artifacts | Tested, with versions and Git revisions |
| Failures are handled | Tested with a scripted model: bad answers, model down, stop, restart, retry |
| Plan quality with a cloud model | Tested live through FreeLLMAPI: `glm-5.3-flash` wrote 14 requirements, 15 tasks and 8 risks in 155 seconds, with a firmware task, pump protection and an audit. Read by hand, not checked by an engineer |

## Phase 3, first half: the irrigation project

| Criterion | Result |
|---|---|
| Parts with quoted datasheet lines | Tested live: 23 of 23 facts found in the makers' documents |
| Checked circuit | Tested with 21 circuits damaged on purpose, each one caught. Rules on paper only, no simulator |
| You approve before firmware starts | Tested: a restart, a stray start, an old approval and a rejection all stay blocked |
| Firmware compiles | Tested live with PlatformIO for ESP32. Never run on a board |
| Logic tests | 17 tests, compiled and run on this PC |
| Whole chain | Run live twice through FreeLLMAPI in about 5 minutes, the second time by clicking in the browser |
| Independent audit | Tested, including changed files, moved pins and a reversed diode |

Only soil moisture, a small I2C screen and a 5 V pump on an ESP32 are supported. Other projects get a clear message, not a guess.

## Next milestone

The other five specialists of phase 3 (Invention Architect, Systems, Software, Simulation, Documentation), or more parts and firmware blocks for the five that exist. You choose.

## Decisions needed from you

1. **Main AI model.** Done: FreeLLMAPI, `glm-5.3-flash` for the planner and `gpt-oss-120b` as default and spare.
2. **First demonstration.** Irrigation first, then the robotic arm, is advised.
3. **KiCad install**, before the PCB work in phase 5. It is a large download.
4. **Wokwi account and token**, if you want ESP32 circuit simulation in phase 6.
