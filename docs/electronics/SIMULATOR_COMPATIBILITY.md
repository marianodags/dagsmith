# Simulator compatibility

A netlist that runs in one simulator can fail or give other results in another one. The sources of these tables are in the tool registry of Dagsmith, read on 2026-12-29.

## Analyses

"Yes" means that a page that was read names it. "?" means not confirmed.

| Tool | Operating point | DC sweep | Transient | AC | Noise | More |
|---|---|---|---|---|---|---|
| ngspice | Yes | Yes | Yes | Yes | Yes | Transfer function, pole-zero, distortion, sensitivity, S-parameter |
| KiCad (window only) | Yes | Yes | Yes | Yes | Yes | Pole-zero, S-parameter, FFT. The engine is ngspice |
| LTspice | Yes | Yes | Yes | Yes | Yes | Transfer function, Fourier, frequency response of switching supplies |
| QSPICE | Yes | ? | Yes | Yes | ? | |
| SIMetrix | Yes | Yes | Yes | Yes | Yes | Transfer function, sensitivity, Monte Carlo |
| SIMPLIS | ? | ? | Yes | Yes | ? | Periodic operating point. AC works on the switching circuit |
| Micro-Cap 12 | Yes | Yes | Yes | Yes | Yes | Transfer function, distortion, stability, worst case, Monte Carlo |
| TINA-TI | Yes | Yes | Yes | Yes | Yes | Fourier |
| Qucs-S | Yes | Yes | Yes | Yes | Yes | S-parameter, harmonic balance with Xyce or QucsatorRF |
| Qucs | ? | Yes | Yes | Yes | Yes | S-parameter |
| CircuitLab | Yes | Yes | Yes | Yes | ? | |
| EveryCircuit | ? | Yes | While you watch | Yes | ? | |
| Proteus | ? | Extra option | While you watch | Extra option | Extra option | Distortion as an extra option |
| Altium Designer | ? | ? | Yes | Yes | ? | |
| Falstad, SimulIDE, Tinkercad, CRUMB | ? | ? | While you watch | ? | ? | |

Dagsmith itself runs operating point, DC sweep, transient, AC and noise.

## Dialects

| Tool | Own dialect | Also reads |
|---|---|---|
| ngspice | ngspice | PSpice, LTspice, HSPICE and Spectre in special modes. The LTspice mode knows only a part of its functions |
| LTspice | LTspice | Generic SPICE and PSpice models |
| QSPICE | QSPICE | ? |
| SIMetrix | SIMetrix | PSpice and HSPICE netlists, sometimes with a first line that names the dialect. LTspice XVII schematics |
| Micro-Cap 12 | SPICE2G | Many PSpice extensions, SPICE3, some of HSPICE |
| TINA-TI | ? | SPICE netlists that are not encrypted: .cir, .lib, .mod |
| Altium Designer | ? | PSpice and LTspice models, without LTspice's A parts |
| Qucs-S | That of the simulator it starts | SPICE models |
| Qucs | Its own, not SPICE | It can import SPICE models |
| SIMPLIS | Its own, not SPICE | It converts some SPICE models of transistors and diodes |

## Traps

- LTspice's own models of switching regulators work only in LTspice.
- Encrypted models work only where their maker meant them to.
- A `.cir` file of Micro-Cap is a schematic. In most other tools it is a netlist.
- KiCad opens LTspice schematics (`.asc`), but simulation commands can get lost.
- CircuitLab exchanges no schematics with other tools.
- LOG means log to the base 10 in SIMetrix, and to the base e in PSpice and HSPICE.
- The same netlist in two simulators is a check of the netlist and the simulators. It is no check of the models, and none of the real board.
