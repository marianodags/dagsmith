# Risks and limitations

| ID | Limitation or risk | Effect | Plan |
|---|---|---|---|
| L1 | Only soil moisture, a small screen and a 5 V pump on an ESP32 reach compiled firmware | Other ideas get plans, calculations and documents, not a design to build | More parts and firmware blocks |
| L2 | First load of the 7B local model took about 2 minutes on this computer | First request looks stuck | Limit is 300 s; use a cloud or smaller model |
| L3 | Anthropic and OpenAI not tested with real keys | A format change would show only in use | Test when a key is added |
| L5 | The program runner does not limit memory, files or network | Only Dagsmith's own programs are run, never code from a model or a project | A real sandbox before generated code may run |
| L6 | No authentication beyond one token | One person on one computer only | When needed |
| L7 | Language models invent facts | Wrong part values could damage hardware | Specs must quote a stored source; rules and calculations check them |
| L8 | Models are weak at drawing schematics and boards | Generated layouts may be wrong | Template circuits first, KiCad rule checks, human review |
| L9 | Simulation differs from real hardware | A pass can still fail on the bench | Evidence states stay separate |
| L10 | Some datasheets are scans without text | Cannot be quoted automatically | Mark as unverified, ask for another source |
| L11 | No price or stock source connected | The shopping list has no costs | Distributor API keys |
| L12 | Backups are made when you click, not by themselves | Data loss if forgotten | A schedule, if you want it |
| L14 | Ollama gives this model only 4,096 tokens of space by default | Long ideas or plans can be cut off | Raise `OLLAMA_CONTEXT_LENGTH`, or use a cloud model |
| L15 | Safety topics are found by English word rules | Other languages and unusual words are missed; some projects get a topic they do not need | Extra care in human review |
| L16 | Stop cannot recall a request already sent to a model | That request may still cost tokens; its answer is thrown away | Accept |
| L17 | A plan is a model's proposal | It can be wrong or incomplete | Marked as proposed; the auditor judges each requirement |
| L20 | Nothing was built, powered or measured | Every result is on paper or on this PC | The bench test list, done by you |
| L21 | The pump's start current is assumed to be 3 times its running current | A larger surge could reset the board or blow the fuse | Measure it on the bench |
| L22 | The board maker's page gives no limit for the 3.3 V pin | 25 mA should be small, but it is not confirmed | Measure the pin under load |
| L23 | Requirement verdicts in the audit are a model's opinion. Code checks that the quote for "covered" is real, not that it proves the requirement | They can be wrong | Shown as opinion with the quote, so you can judge it; the rule checks are separate |
| L24 | `main.cpp` is compiled but not run by any test | Sensor reading, pin, flash memory and display code could still fail | Bench tests |
| L25 | Stop does not end a compile already running | It finishes, and its result is thrown away | Accept |
| L26 | The circuit cannot be edited in Dagsmith | A change needs a new plan, and the parts come from a fixed list | More blocks |
| L18 | Free gateway models come and go. On 28 December 2026, 12 of 32 strong ones answered a one-word test; others were rate limited or timed out | A task can fail or wait for reasons outside Dagsmith | The default model is the spare; use Try again; a paid key is steadier |
| L19 | FreeLLMAPI passes text to many outside companies | Private ideas leave this computer | Keep secret inventions on Ollama |
| L27 | ngspice is not installed on the computer this was made on. KiCad checks the schematic only when it is installed | The circuit was never simulated, and there is no board layout | Install ngspice |
| L28 | No board was ever connected | Loading firmware and listening are tested with stand-ins only | First real try with the pump unplugged |
| L29 | Two boards of the same type without serial numbers look the same | An approval cannot tell them apart if they swap places on one USB socket | Connect one board at a time |
| L30 | Fuse limits are the usual ones for slow-blow fuses, from a standard, not from your fuse | It could blow at start or open late | Check the fuse's datasheet, measure the start current |
| L31 | The soil in the simulation is invented | Passing it says the logic is sound, not that your plant gets enough water | The first watched day |
| L32 | A reset during a run is not counted as a failed run | A pump that resets the board each time never locks, but it always rests in between | Watch for restarts on the bench |
| L33 | Speech to text is not installed | Talking does not work yet, typing does | Settings shows the steps |
| L34 | Reading aloud needs your KokoroTTS server | Without it answers are text only. The first answer can take ten seconds | Start its container |
| L35 | Scanned pages have no text recognition | They cannot be searched or quoted | Add a PDF with real text |
| L36 | The assistant refuses approvals and hardware by English word rules, and then by a model's choice | An odd sentence can be misread. It can never approve anything, whatever it understands | Clicks decide |
| L37 | Keys are recognised by shape | An unusual key typed into a message is stored and can be in a backup | Type keys only in Settings |
| L38 | Screens were checked in one browser on one computer | Others may look different | Report what you see |
| L39 | A calculation that you try again after the audit does not change that audit | The audit still names it as failed or missing | Plan again, or read both |
| L40 | While a task waits for a rate limit, the screen says only "Working" | It can look stuck for up to 15 minutes | "Stop" works at any time |
| L41 | Screens were not tried with a screen reader or at 200 % zoom | Something may be hard to use there | Report what you see |
| L42 | The daily pump limit counts seconds, not water, and it cannot see a leak below the limit. After a restart, earlier pumping counts as just now | A small leak can go on. Many restarts in a day can lock the pump early | Use a tray and a small tank. Look for a leak before you send RUN |
| L43 | The 3D pictures are symbols. The simulation keeps about 200 points per situation | No real sizes or places, and single pump runs cannot be seen, only how long it ran in a stretch | Read the wiring table and the chart |
