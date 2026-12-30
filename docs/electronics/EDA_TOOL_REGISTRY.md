# Electronics tool registry

Dagsmith knows 18 electronics tools. It can start two of them, KiCad and ngspice. It has code for LTspice and QSPICE too, but that never ran with the real programs. The rest is information, so that you can choose.

The facts are in `backend/dagsmith/eda_registry.py`. Each record has the web pages it comes from. They were read on 2026-12-29. "Not confirmed" means that no page that was read says it. It does not mean "no".

## The tools

What Dagsmith can do with each one, not how good the tool is:

- **Supported**: Dagsmith starts it, and it has run here.
- **Experimental**: Dagsmith has code to start it, but only stand-in files tested that code.
- **Partly supported**: Dagsmith uses a part of it.
- **Unavailable**: Dagsmith cannot start it. You can use it yourself.

| Tool | With Dagsmith | Group | Order | License | Use at work |
|---|---|---|---|---|---|
| KiCad | Partly supported: schematic and electrical rule check | Schematic and board | 1 | GPL 3 or later | Allowed |
| ngspice | Supported: analog netlists, five analyses | SPICE | 1 | Modified BSD | Allowed |
| LTspice | Experimental | SPICE | 1 | Proprietary, free | Not confirmed for the current version |
| QSPICE | Experimental | SPICE | 1 | Free, license text not read | Allowed, according to a distributor |
| Proteus | Unavailable | Schematic and board | 1 | Commercial | Commercial price list, license text not read |
| SIMetrix | Unavailable | SPICE | 2 | Commercial, free Elements version | Allowed, not with an education license |
| SIMPLIS | Unavailable | Power | 2 | Commercial, free Elements version | Allowed, not with an education license |
| TINA-TI | Unavailable | SPICE | 2 | Free, license text not read | Not confirmed |
| SimulIDE | Unavailable | Interactive | 2 | AGPL 3 | Allowed |
| Qucs-S | Unavailable | SPICE | 3 | GPL 2 | Allowed |
| Qucs | Unavailable | SPICE | 3 | GPL | Allowed |
| Falstad / CircuitJS | Unavailable | Interactive | 3 | GPL 2 or later | Allowed |
| CircuitLab | Unavailable | Interactive | 3 | Paid service | Only with the Pro or Enterprise plan |
| Tinkercad Circuits | Unavailable | Interactive | 3 | Online service, terms not read | Not confirmed |
| EveryCircuit | Unavailable | Interactive | 4 | Proprietary service | Not allowed without written permission |
| CRUMB | Unavailable | Interactive | 4 | Proprietary, sold on Steam | Not confirmed |
| Micro-Cap 12 | Unavailable | SPICE | 4 | Free, no key | Not confirmed |
| Altium Designer | Unavailable | Schematic and board | 4 | Commercial. No license is assumed | Needs a paid license |

This is not legal advice. Read the license of a tool before you use it at work.

The interactive tools are for learning and quick tries. They are not professional validation tools.

SIMetrix and SIMPLIS are sold together, but they are two engines. SIMetrix is a SPICE simulator. SIMPLIS is not.

The maker of Micro-Cap closed in July 2019. Its website is still there and says that versions 10 to 12 are free and need no key. There are no updates and no support.

## The states

The state is worked out each time from what is seen. Nobody types it in. Each step needs all steps before it.

| State | Name | Proof |
|---|---|---|
| 1 | Not installed | Its file is not in the usual install folders |
| 2 | Detected | Its file is there |
| 3 | Version verified | The version was read |
| 4 | Integration configured | Dagsmith has an adapter for it |
| 5 | Diagnostic passed | The newest self-test passed, with the version that is installed now |
| 6 | Sample simulation passed | The newest run of each example that was tried agrees with its formula |
| 7 | Automated workflow verified | A project used it by itself: a pump switch that ran in ngspice, or a schematic that KiCad checked without errors |
| 8 | Production-ready for the documented scope | Nothing reaches this |

- KiCad and ngspice are started to read their version. For all others Dagsmith only reads the version that Windows keeps in the file.
- Only the usual install folders are searched. A program in another folder is not found. The folder names of the tools without an adapter are the usual ones as far as known. They were not tested with a real installation.
- Browser tools stay at 1. Nothing is installed, and Dagsmith does not drive them.
- Dagsmith runs no simulation in KiCad. A checked schematic counts for steps 6 and 7.
- LTspice and QSPICE stop at 4, because the self-test page has no test for them.
- An example with a changed netlist or a changed goal proves nothing and is not counted.
- A run of an example is not tied to a version. After an update of ngspice, run the self-test and the examples again.

## Choosing a tool

`POST /api/electronics/recommend` uses fixed rules, no AI. Each task has a list with the best tool first. A tool moves down when a needed analysis or file type is not confirmed for it, or when your processor is not. For a tool that you choose yourself, the answer keeps it first and says what to watch out for.

"Usable now" needs state 6 or more, and a job that Dagsmith can really start: analog and switching circuits in a SPICE simulator, and schematics in KiCad.

| Task | First choice |
|---|---|
| Analog circuit | ngspice |
| Analog and digital together | QSPICE |
| Switching power supply | SIMPLIS |
| Schematic and circuit board | KiCad |
| Firmware with its circuit | Proteus |
| Simple microcontroller trial | SimulIDE |
| Learn how a circuit works | Falstad |
| Radio frequency | Qucs-S |
| Texas Instruments models | TINA-TI |
| Old Micro-Cap files | Micro-Cap 12 |
| In the browser | CircuitLab |

## What could not be confirmed

- The current license text of LTspice, and Qorvo's page about QSPICE. Neither website answered.
- The license terms of TINA-TI, Tinkercad, CRUMB, Micro-Cap 12, Proteus and Altium.
- A command line for Proteus, TINA-TI and SimulIDE.
- Windows 11 for TINA-TI and Micro-Cap 12. KiCad lists Windows 11 as "TBD", although KiCad 10 runs here on Windows 11.
- The systems that SimulIDE runs on, and the factory file formats of Altium.
