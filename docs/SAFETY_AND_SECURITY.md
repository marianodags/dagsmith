# Safety and security

## Built and tested

| Risk | Control |
|---|---|
| Another web page drives the local API | Listens on 127.0.0.1 only, needs a per-install token, rejects unknown host names |
| A model runs arbitrary commands | One runner, no shell, arguments as a list, programs chosen by code |
| A tool hangs, floods output or leaves programs behind | Time limit, 200 KB output limit, and a Windows job object: 4 GB memory, 256 processes, and everything ends with it |
| Keys leak | Windows keychain; never returned by the API; child programs do not inherit them; logs are redacted |
| A key goes to the wrong server | Changing a provider address deletes its key; environment keys go only to the official host; HTTPS is required off this computer |
| A project folder runs code through Git | Hooks and file watchers are off. A project needs a Git history of its own, and one with unusual settings or links is not touched |
| A file placed in a project joins a build | Firmware is compiled in a private folder that holds only Dagsmith's own files |
| Firmware is made for a circuit nobody checked | The orchestrator starts nothing that builds on a circuit until you approve that exact version. Models have no way to approve |
| Model text runs as code | Models choose blocks and limits only. The PC runs logic tests only when their code matches Dagsmith's own copy |
| A document from the internet misleads Dagsmith | Only fixed addresses are read. Their text is searched for known lines, never given to a model |
| A netlist reads files or starts a program | It is read by a strict list, and the simulator gets a netlist that is written again from what was understood. Quotes, paths, `.include`, `.lib` and `.control` are refused. The simulator runs in a temporary folder, without your keys |
| A wrong safety class hides an upload | The runner itself refuses any command that touches a board, whatever class the caller names |
| A caller without the token fills the memory | The token is checked before the request is read, and a request may be 1 MB |
| Dagsmith is started twice | The second start stops with a message, so it cannot disturb the first |
| Unapproved physical action | See below. `POWER_CONTROL` and `HIGH_RISK_OPERATION` are always refused |
| Text goes to a company you did not choose | Dagsmith picks another model by itself only at a provider on this computer, or where you switched it on. A gateway on this computer can still pass text on, and Settings says so |
| A camera watches you | Dagsmith opens a camera only for a press of the button, for one picture, with a line in the log. No agent can do it, and a test checks that no other code calls it |
| A document gives orders | Library text goes to a model as marked data, and an answer counts only with an exact quote. Quotes are kept apart from results, so the auditor cannot take one as proof of a design. Fixed limits hold whatever a document says. No model answer can start, approve or delete anything |
| Library text leaves this computer | Passages that fit a task go to the AI model you chose. With a cloud model or gateway they leave this computer. The Knowledge page says so where you add a file |
| The Microfactory's twin reaches a real machine | It is arithmetic in one file, with no way to a port, program or network. A test looks for one. The host's frames have no word that moves a motor |
| A sentence approves something | The assistant has no such ability. It answers that a click is needed. A new plan that would drop your waiting decision needs a click too |

Redaction catches common key shapes only. It is a second line of defence, not the first.

## Physical actions

Loading firmware and listening to a board are the only two. Opening a port can restart a board, so listening counts too.

1. Dagsmith refuses to ask unless the newest circuit is approved, the firmware compiled, its logic tests passed, and the audit found no problem on paper.
2. The request names the files by SHA-256, the port, the USB chip and the serial number.
3. In the Safety Center you read the auditor's concerns, tick every check at the bench and type the project's name.
4. The approval lasts ten minutes and works once. Any change to files, circuit, plan, port or board voids it. "Stop" takes it back.
5. Starting is a second click. The program gets a private copy of the files, checked again just before.

A job that already runs cannot be stopped by software. Use the hand switch or pull the plug.

## The sandbox for written code

Code from a model, or code that you paste, runs only in a Docker container on this computer. There is no second way: without Docker or without the image, nothing runs.

- A model never starts a run. You read the files and press the button, and the request carries the hash of the files you saw.
- The container has no network, a read-only disk, no rights, a user without a name, 512 MB of memory, one processor, 64 processes and 60 seconds. It sees one folder that holds only the files of that program, and it cannot write there.
- The container is removed after every run, also after a timeout, and Dagsmith checks that it is gone. What an earlier Dagsmith left behind is removed before the next run.
- Each run is kept with its author, file hashes, image, limits, time, exit code and output.
- Tested with real attacks: network, this computer, other files, keys, a memory bomb, a process bomb, an endless loop and endless output.

Known weak places:

- A container shares the Linux kernel of Docker's virtual machine. A flaw there, or in Docker, could open it.
- Code that wants to can crash on purpose and leave a crash file of its own memory in `Temp\wsl-crashes`. It reads nothing and runs nothing on this computer, and Windows keeps only a few of them. `maxCrashDumpCount=-1` under `[wsl2]` in your `.wslconfig` turns these files off.
- Code can read the path of its folder on this computer, which holds your Windows user name. It cannot send it anywhere, but it can print it.
- The number of passed tests comes from the program's own output, so a dishonest program can fake it. Passing tests that the same model wrote prove little.

## Classes of isolation

| Class | What | Today |
|---|---|---|
| A | Reading and calculating inside Dagsmith | In use |
| B | Trusted programs with fixed arguments, on this computer, with limits | In use: compilers, KiCad, ngspice, CalculiX, Git |
| C | Generated or unknown code | Only in the locked container described above, after you pressed the button. A container is not complete isolation |
| D | Programs that change this computer, such as installing | Never by itself. You do it |
| E | A real board | Only through the approval described above |

## Hardware rules

Before any physical action: power isolated, supply voltage and current limit confirmed, wiring checked, movement clear, operator present, emergency stop within reach. A GPIO pin never drives a motor, relay or pump directly.

**A software stop button does not replace a physical emergency stop.** Dagsmith never certifies a design. Mains voltage, battery packs, structures, vehicles and propulsion need a qualified professional.
