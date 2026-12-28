# Safety and security

## Built and tested

| Risk | Control |
|---|---|
| Another web page drives the local API | Listens on 127.0.0.1 only, needs a per-install token, rejects unknown host names |
| A model runs arbitrary commands | One runner, no shell, arguments as a list, programs chosen by code |
| A tool hangs or floods output | Time limit that stops the whole process tree, 200 KB output limit |
| Keys leak | Windows keychain; never returned by the API; child programs do not inherit them; logs are redacted |
| A key goes to the wrong server | Changing a provider address deletes its key; environment keys go only to the official host; HTTPS is required off this computer |
| A project folder runs code through Git | Git hooks are turned off |
| Firmware is made for a circuit nobody checked | The orchestrator starts nothing that builds on a circuit until you approve that exact version. Models have no way to approve |
| Model text runs as code | Models choose blocks and limits only. The PC runs logic tests only when their code matches Dagsmith's own copy |
| A document from the internet misleads Dagsmith | Only fixed addresses are read. Their text is searched for known lines, never given to a model |
| Unapproved physical action | `PHYSICAL_ACTUATION`, `POWER_CONTROL` and `HIGH_RISK_OPERATION` are always refused until the approval engine for physical work exists |

Redaction catches common key shapes only. It is a second line of defence, not the first.

## Still to build

- Approval engine for physical work: each approval is tied to the exact file hash, device and port, works once, and expires.
- Memory limits and a real sandbox for running generated code. The current runner limits time and output, not files or network.
- Uploaded file checks, and marking retrieved text as untrusted data so a document cannot give orders.

## Hardware rules for later phases

Before any physical action: power isolated, supply voltage and current limit confirmed, wiring checked, movement clear, operator present, emergency stop within reach. A GPIO pin never drives a motor, relay or pump directly.

**A software stop button does not replace a physical emergency stop.** Dagsmith never certifies a design. Mains voltage, battery packs, structures, vehicles and propulsion need a qualified professional.
