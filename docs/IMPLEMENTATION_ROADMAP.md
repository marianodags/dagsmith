# Implementation roadmap

| Phase | State | Verified how |
|---|---|---|
| 0 Audit and architecture | Completed | These documents |
| 1 Core platform | **Completed, tested** | See below |
| 2 Dagsmith Core | **Completed, tested** | See below |
| 3 First ten specialists | **Built, tested** | Real compile, real logic tests, 32 circuits damaged on purpose. See below |
| 4 Knowledge system | **Built, tested** | Two real datasheets added, a question answered with the exact quote. No text recognition for scanned pages |
| 5 Tool integrations | **Built, tested with the real programs:** PlatformIO, Zig, Git, KiCad, ngspice, CalculiX | Each has a self-test with a known answer. 16 more electronics tools are only listed, with their state and proof |
| 6 Simulation and testing | **Firmware logic, circuits and one kind of beam are simulated** | Known circuits agree with their formulas in ngspice 47. LTspice and QSPICE adapters are written but were never tried with the real programs |
| 7 Other specialists | **Built, tested** | Fixed textbook formulas with known answers. On paper only |
| 8 Voice | **Conversation and reading aloud work** | Reading aloud was tried with a real KokoroTTS server. Speech to text needs a program and a model that are not installed, so it was tested with a stand-in |
| 9 Desktop and hardware | **Approval engine built, tested with stand-ins** | No board was ever connected, loaded or listened to |
| 10 Production readiness | **Backup and restore, tested** | No installer, no automatic updates, no sandbox |

"Built, tested" means on this computer. Nothing was built, powered or measured. See the [limitations](LIMITATIONS_REGISTER.md).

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

## Phase 3: the irrigation project

| Criterion | Result |
|---|---|
| Parts with quoted datasheet lines | Tested live: 23 of 23 facts found in the makers' documents |
| Checked circuit | Tested with 32 circuits damaged on purpose, each one caught. Rules on paper only, no simulator |
| You approve before firmware starts | Tested: a restart, a stray start, an old approval and a rejection all stay blocked |
| Firmware compiles | Tested live with PlatformIO for ESP32. Never run on a board |
| Logic tests | 26 tests, compiled and run on this PC |
| Whole chain | Run live twice through FreeLLMAPI in about 5 minutes, the second time by clicking in the browser |
| Independent audit | Tested, including changed files, moved pins and a reversed diode |

Only soil moisture, a small I2C screen and a 5 V pump on an ESP32 are supported. Other projects get a clear message, not a guess.

## Next milestone

1. **You, at the bench:** build the watering circuit, do the bench test list and report the values. This is the first real proof.
2. Install LTspice and QSPICE, and compare them with ngspice on the known circuits.
3. Install speech to text.
4. Let specialists quote your own library. Today only the assistant does.
5. More parts and firmware blocks, so projects other than watering reach compiled firmware.

## Decisions needed from you

1. LTspice and QSPICE: read and accept their licences yourself, then Dagsmith can test them.
2. `faster-whisper` and a speech model, for talking to Dagsmith.
3. A paid model key, if the free gateway's limits are too slow.
