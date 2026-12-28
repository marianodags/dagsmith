# Risks and limitations

| ID | Limitation or risk | Effect | Plan |
|---|---|---|---|
| L1 | 15 specialists, chat, knowledge, simulation and voice are missing | Dagsmith designs only small ESP32 watering circuits | Phases 3 to 8 |
| L2 | First load of the 7B local model took about 2 minutes on this computer | First request looks stuck | Limit is 300 s; use a cloud or smaller model |
| L3 | Anthropic and OpenAI not tested with real keys | A format change would show only in use | Test when a key is added |
| L4 | Only the `default` model role can be set in the app; other roles work through the API | No per-agent choice in the UI | When you want it |
| L5 | The program runner does not limit memory, files or network | Generated code is not safely contained | Before phase 5 runs generated code |
| L6 | No authentication beyond one token | One person on one computer only | When needed |
| L7 | Language models invent facts | Wrong part values could damage hardware | Specs must quote a stored source; rules and calculations check them |
| L8 | Models are weak at drawing schematics and boards | Generated layouts may be wrong | Template circuits first, KiCad rule checks, human review |
| L9 | Simulation differs from real hardware | A pass can still fail on the bench | Evidence states stay separate |
| L10 | Some datasheets are scans without text | Cannot be quoted automatically | Mark as unverified, ask for another source |
| L11 | No price or stock source connected | Costs and availability unknown | Distributor API keys, phase 7 |
| L12 | Backup is a manual folder copy | Data loss if forgotten | Phase 10 |
| L14 | Ollama gives this model only 4,096 tokens of space by default | Long ideas or plans can be cut off | Raise `OLLAMA_CONTEXT_LENGTH`, or use a cloud model |
| L15 | Safety topics are found by English word rules | Other languages and unusual words are missed; some projects get a topic they do not need | Extra care in human review |
| L16 | Stop cannot recall a request already sent to a model | That request may still cost tokens; its answer is thrown away | Accept |
| L17 | A plan is a model's proposal | It can be wrong or incomplete | Marked as proposed; the auditor judges each requirement |
| L20 | Nothing was built, powered or measured | Every result is on paper or on this PC | The bench test list, done by you |
| L21 | The pump's start current is assumed to be 3 times its running current | A larger surge could reset the board or blow the fuse | Measure it on the bench |
| L22 | The board maker's page gives no limit for the 3.3 V pin | 25 mA should be small, but it is not confirmed | Measure the pin under load |
| L23 | Requirement verdicts in the audit are a model's opinion | They can be wrong | Shown as opinion; the rule checks are separate |
| L24 | `main.cpp` is compiled but not run by any test | Sensor reading, pin and display code could still fail | Bench tests, or Wokwi in phase 6 |
| L25 | Stop does not end a compile already running | It finishes, and its result is thrown away | Accept |
| L26 | The circuit cannot be edited in Dagsmith | A change needs a new plan, and the parts come from a fixed list | More blocks |
| L18 | Free gateway models come and go. On 28 December 2026, 12 of 32 strong ones answered a one-word test; others were rate limited or timed out | A task can fail or wait for reasons outside Dagsmith | The default model is the spare; use Try again; a paid key is steadier |
| L19 | FreeLLMAPI passes text to many outside companies | Private ideas leave this computer | Keep secret inventions on Ollama |
| L13 | The Dagsmith code itself is not in a Git repository | No history for the source | Your choice |
