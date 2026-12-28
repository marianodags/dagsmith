# Safety and security

## Built and tested

| Risk | Control |
|---|---|
| Another web page drives the local API | Listens on 127.0.0.1 only, needs a per-install token, rejects unknown host names |
| A model runs arbitrary commands | One runner, no shell, arguments as a list, programs chosen by code |
| A tool hangs or floods output | Time limit that stops the whole process tree, 200 KB output limit |
| Keys leak | Windows keychain; never returned by the API; child programs do not inherit them; logs are redacted |
| A key goes to the wrong server | Changing a provider address deletes its key; environment keys go only to the official host; HTTPS is required off this computer |
| A project folder runs code through Git | Hooks and file watchers are off, and a project with unusual Git settings is not touched |
| A file placed in a project joins a build | Firmware is compiled in a private folder that holds only Dagsmith's own files |
| Firmware is made for a circuit nobody checked | The orchestrator starts nothing that builds on a circuit until you approve that exact version. Models have no way to approve |
| Model text runs as code | Models choose blocks and limits only. The PC runs logic tests only when their code matches Dagsmith's own copy |
| A document from the internet misleads Dagsmith | Only fixed addresses are read. Their text is searched for known lines, never given to a model |
| Unapproved physical action | See below. `POWER_CONTROL` and `HIGH_RISK_OPERATION` are always refused |
| A document gives orders | Library text goes to a model as marked data, and an answer counts only with an exact quote. No model answer can start, approve or delete anything |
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

## Still to build

- Memory limits and a real sandbox for running generated code. The current runner limits time and output, not files or network.

## Hardware rules

Before any physical action: power isolated, supply voltage and current limit confirmed, wiring checked, movement clear, operator present, emergency stop within reach. A GPIO pin never drives a motor, relay or pump directly.

**A software stop button does not replace a physical emergency stop.** Dagsmith never certifies a design. Mains voltage, battery packs, structures, vehicles and propulsion need a qualified professional.
