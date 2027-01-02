# Risks and limitations

| ID | Limitation or risk | Effect | Plan |
|---|---|---|---|
| L1 | Only soil moisture, a small screen and a 5 V pump on an ESP32 reach compiled firmware | Other ideas get plans, calculations and documents, not a design to build | More parts and firmware blocks |
| L2 | First load of the 7B local model took about 2 minutes on this computer | First request looks stuck | Limit is 300 s; use a cloud or smaller model |
| L3 | Anthropic and OpenAI not tested with real keys | A format change would show only in use | Test when a key is added |
| L5 | The program runner limits time, output, memory and the number of processes. It does not limit files or network | Trusted programs only. Written code runs in the [sandbox](SAFETY_AND_SECURITY.md) instead, never here | None planned |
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
| L25 | Stop ends the programs of a task, but a job on a board goes on | The board can keep working | The hand switch or the plug |
| L26 | The circuit cannot be edited in Dagsmith | A change needs a new plan, and the parts come from a fixed list | More blocks |
| L18 | Free gateway models come and go. On 28 December 2026, 12 of 32 strong ones answered a one-word test; others were rate limited or timed out | A task can fail or wait for reasons outside Dagsmith | The default model is the spare; use Try again; a paid key is steadier |
| L19 | FreeLLMAPI passes text to many outside companies | Private ideas leave this computer | Keep secret inventions on Ollama |
| L27 | The simulations use generic models of the parts, and heat on the board is not computed | Your exact transistor, diode or pump can behave differently | Copy the maker's `.model` lines into the electronics lab, then measure |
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
| L39 | A result that you make again after the audit, or a bench test that you report, does not change that audit | The audit still shows the state of its own time | Do the audit and the documents again in the plan |
| L40 | While a task waits for a rate limit, the screen says only "Working" | It can look stuck for up to 15 minutes | "Stop" works at any time |
| L41 | Screens were not tried with a screen reader or at 200 % zoom | Something may be hard to use there | Report what you see |
| L42 | The daily pump limit counts seconds, not water, and it cannot see a leak below the limit. After a restart, earlier pumping counts as just now | A small leak can go on. Many restarts in a day can lock the pump early | Use a tray and a small tank. Look for a leak before you send RUN |
| L43 | The 3D pictures are symbols. The simulation keeps about 200 points per situation | No real sizes or places, and single pump runs cannot be seen, only how long it ran in a stretch | Read the wiring table and the chart |
| L44 | Of 18 electronics tools only ngspice and KiCad work here. The adapters for LTspice and QSPICE were tested with made-up result files only | A run in them could be read wrongly | Install one, run the known circuits, compare |
| L45 | When two simulators agree, both can be wrong in the same way | False trust | Measure |
| L46 | The electronics lab reads a strict list of SPICE lines. Files, scripts, `.include`, `.lib`, `.step` and A parts are refused | Many netlists from the internet must be changed first | The message names the line and the reason |
| L47 | No simulator here runs firmware together with a circuit. Exact ESP32 support was not confirmed for any of the listed tools | The code and the circuit are only checked apart | See [co-simulation](electronics/MICROCONTROLLER_COSIMULATION.md) |
| L48 | CalculiX computes only a straight bar fixed at one end, and no stress | Every other mechanical shape is only a formula | More shapes when a project needs them |
| L49 | A bench result is what you typed. Dagsmith did not see it | A wrong entry counts | Write the measured value and the unit |
| L50 | Other accounts on this computer may be able to read the project folder on the Desktop | Private work could be read | Move it into your own user folder, or change its rights |
| L51 | Specialists see up to 6 passages of your library for a task, found by words and not by meaning. The words of a quote are checked, not whether they are true or fit | A useful page can be missed, or a wrong one quoted | Read the quote in the result. Search the library yourself |
| L52 | The sandbox is a Docker container, not a machine of its own. Code can crash on purpose and leave a crash file in the Temp folder | A flaw in Docker or its kernel could open it | Read the code before you run it. See [safety](SAFETY_AND_SECURITY.md) |
| L53 | The code lab writes small Python programs with the standard library only. What a program saves is thrown away, only its text output is kept | No packages, no other languages, no result files | Print what you need |
| L54 | Boards are made for Dagsmith's own circuits only, with a simple router. A person must compare the pads with the schematic | A dense board can stay unfinished, and nothing was ever built | See [board workflow](electronics/PCB_WORKFLOW.md) |
| L55 | The part browser shows KiCad's own libraries, which volunteers make | A pin, footprint or value can be wrong | Check the maker's datasheet |
| L56 | The power supply exists on paper only. If its pass transistor shorts, 15 V reaches the output and nothing stops it. The heat sink value and the transistor's safe area are not confirmed | It could destroy what you connect | Read its safety review, and let someone who knows power electronics do the first power-on |
| L57 | In the watering circuit only the pump has a fuse. The 5 V wire to the ESP32 board has none, and its diode costs up to 0.55 V | A short on the board can heat the diode. A weak supply can leave the board short of voltage | Check for a short before the first power, and measure the 5V pin at pump start |
| L58 | Dagsmith designs no enclosure, and the display shows no USB or supply mode | You choose the box yourself | A plan lists it as not covered |
| L59 | The Microfactory is a design and a simulation. In the twin the camera, motor, sensors and times are invented. The firmware's logic runs against it on this PC, never on an ESP32 | A fault test that holds says nothing about real parts | Phase 4, then the bench |
| L60 | The Microfactory cannot see an object between its beams. One put in while the ready lamp is off, or left on the belt after a reset, is noticed only when it falls | It can land in a wrong bin first | Clear the belt before each reset. A second beam or a gate in version 2 |
| L61 | For the Microfactory the specialists hand over one fixed design with its own firmware and PC program, and change nothing in it. The chute's slope, the roller shaft, the bearings and the belt's pull limit are not designed | Their plan lists that work as not covered | See the [capability matrix](microfactory/CAPABILITY_MATRIX.md) |
| L62 | The Microfactory's circuit is calculated, simulated with generic models and rule checked. Its thinnest margins are the stop signal (about 3.5 of 3.6 V), the light of the beams and the slowest motor | A real part at the edge of its tolerance may not work | The bench steps, in their order. See [electronics](microfactory/ELECTRONICS.md) |
| L63 | On a dead short the Microfactory's fuse may never open, because the adapter cuts itself off and tries again | Parts and tracks stay warm until someone acts | Pull the plug. First power only with a bench supply that limits the current |
| L64 | The vision rules were measured on pictures that the same code draws. Real light, dirt and lenses are untested | It can be wrong on real objects | Take your own pictures and look at each answer before you trust it |
| L65 | The Microfactory's slowest motor has 0.2 % speed to spare, its servo supply 3.4 %, and the chute turns in 580 of 600 ms | A real machine may not keep up | Measure these three first. The Components page lists a faster motor |
| L66 | Requirements are matched to checks by their words | New wording often gives NOT TESTED although a proof exists | Never the other way round. Add a rule in `verdicts.py` |
| L67 | "Verified" for a component means that each quoted number stands on the maker's page. Some numbers are missing there, such as the current a wire may carry, or the DC rating of the fuse | A part can be verified and still be wrong for you | The page names what is missing. Safety parts need your review |
| L68 | Dagsmith knows chat models by their names, and only uses others by itself if the provider states their size | It can skip a good model or pick a weak one | Choose the model of a role yourself. The result says which one answered |
| L69 | There is no safety checklist for loading the Microfactory's firmware | Dagsmith refuses to load it | Write one when the machine exists |
| L70 | The software lifecycle has few test tools | Only Python tests with `unittest` run, in a container without other packages. Tests in other languages are counted in a note and not run. Tested code runs beside the test runner and could fake a pass, and each result says so | Read the diff before you approve. Run your own CI for the rest |
| L71 | Dagsmith deploys nothing | The gates for CI/CD, deployment, operations, maintenance and feedback cannot pass. A release is a local file with checksums | Deploy yourself. Do not let an agent or a voice order do it |
| L72 | The research documents about the lifecycle describe a plan, and only a part of it is built | A table, page or role named there may not exist | [production-readiness](production-readiness/13_FINAL_READINESS_REPORT.md) says what works |
| L73 | Academic library quotes are checked word-for-word against stored document chunks on the selected page | The check proves the words exist there, not that the source is true, current or suitable. Manual references and imported project artifacts are not quote-checked. A reference whose library document is deleted keeps its stored quote but cannot be checked again | Read the quoted passage and verify the source yourself |
| L74 | Academic exports are local files only, and the PDF uses built-in Times fonts with Windows Latin (cp1252) characters | Other scripts may need HTML print. There is no online citation lookup, plagiarism check, institution template or submission. Draft text is model output, and citations only use references already added to the paper | Review every draft and reference before export |
| L75 | Embedded Studio supports the button/LED reference on curated ESP32 and Nano pins | Passing digital checks does not establish firmware compilation, component ratings or physical operation | Review the exact board and parts before controlled bench validation |
| L76 | Studio DC simulation uses an ideal fixed LED drop | The model omits the button, GPIO impedance, temperature and tolerances | Treat agreement with the formula as a model check only |
| L77 | Enclosure handoffs use saved PCB dimensions and user-entered clearances | CAD rendering and physical fit remain unverified | Check dimensions and fit independently |
| L78 | Project research notes record sources and confidence | A local quote match does not establish the claim. External references remain unverified | Review the original source before relying on a claim |
