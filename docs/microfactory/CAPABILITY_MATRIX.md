# Microfactory: what Dagsmith can really do for it

Phase 0, written on 2026-12-30, with changes from phase 3 and from the repair after the [failed tasks](FAILURE_REPORT.md). The live list is on the Agents page, from `registry.py`. Checked in the running Dagsmith and in its code. "Works" means that it ran here. It never means that a part was built.

## Tools

| Tool | State on this PC | Use in this project |
|---|---|---|
| KiCad 10.0.9 | Works: schematic and board checks, Gerber files | Used in phase 3 |
| ngspice 47 | Works, compared with formulas | Used in phase 3 |
| PlatformIO 6.2.0, Zig 0.17.1 | Work: the sorter's ESP32 program compiles, and its logic runs on the PC | Used in phase 5 |
| Docker 29.8.2 | Works: sandbox for written Python | Trying out code |
| CalculiX 2.23 | Works for one shape, a bar fixed at one end | Phase 4, partly |
| FreeCAD 26.3.0 | Installed. Dagsmith does not use it | Phase 4 needs a new link to it |
| Arduino CLI 1.6.1 | Installed, not used | Not needed beside PlatformIO |
| LTspice, QSPICE | Not installed. The adapters were only tried with made-up files | You must accept their licences first |
| OpenCV | Not installed | Not needed: numpy and Pillow do the picture rules |
| ESP-IDF | Not installed | Not needed beside PlatformIO |
| ROS 2, Gazebo | Not installed | Left out. One belt and one servo do not need them |

## Platform

| Need | State | What is missing |
|---|---|---|
| Understand a request, write requirements and tasks, choose agents | Works with a real model | It does not sort requests by size or set a budget |
| Task order, stop, retry, restart, versions | Works, tested | |
| Agents hand over structured results | Works | |
| Agents check each other | One auditor. Code gives each requirement a verdict from evidence, also without any AI model | No review between two specialists |
| Quotes from your own documents | Works since today for every specialist that asks a model | |
| Research | Works for the watering parts and for this machine. 40 sourced components with a choice by rule | It cannot look up a new part by itself |
| Circuit agent | Two circuit families: a plant waterer and this sorting machine | It invents no third one |
| Firmware agent | The plant waterer and this sorting machine: tested, compiled, run against the twin | It writes no new program. Never on a board |
| Mechanical agent | Fixed formulas, also for conveyor, belt grip, shafts, bearings, chutes and motors | No shapes, no CAD |
| Robotics and vision agents | Fixed formulas. The Vision section looks at pictures by fixed rules | No trained model, no real photos tested |
| Simulation agent | Pump and soil, and the sorter's compiled logic in the digital twin | |
| Cybersecurity agent | None | The safety rules are code, checked by tests |
| Physical actions | Locked: only loading firmware and listening, each with your approval | Motors and servos have no way in at all |
| Screens | Work on real data | |

## What this means

Dagsmith can now take this one machine from the idea to checked parts, wiring, compiled firmware, a PC program, simulated faults and a verdict for each requirement. That holds for this machine and the plant waterer only. For any other machine it stops before the work starts and names the missing ability. Nothing was built, so nothing is proven on real hardware.

## What the real run showed

On 2026-12-30 the project was created in Dagsmith, its design was put into its library, and real models planned it.

| Step | Result |
|---|---|
| Brief and plan | Done: 15 requirements, 13 tasks, 5 risks, 6 kinds of work that nobody covers |
| Quotes from the design document | 7 kept, 2 thrown out because their words are not in the document |
| Research | Failed with a clear message: no known part fits. It invented none |
| Mechanical | Failed with a clear message: no belt formula |
| Vision, electrical | Failed first at the model gateway: model not found, then its rate limit |
| Circuit, firmware, tests, systems, audit, documents | Never started, because they wait for research |

One missing specialist stopped the whole chain. Since phase 3 only a result that an agent really needs stops it, and your approval of the circuit still stops everything that builds on it.
