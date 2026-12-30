# Microfactory: electronics

Phase 3. Nobody has built, wired or measured any of this. All numbers, parts, sources, simulations, risks and bench steps stand in Dagsmith under Microfactory, Electronics. They come from one table of wires, `backend/dagsmith/microfactory_circuit.py`, so drawing, sums, simulation and board cannot differ.

```mermaid
flowchart LR
  A[Bought 12 V adapter] --> F[Fuse, reverse and spike protection]
  F --> L[5 V for the controller] --> C[ESP32]
  F --> S{{Emergency stop}}
  S --> D[Motor driver] --> M[Belt motor]
  S --> P[5 V for the servo] --> V[Chute servo]
  S -. button and voltage behind it .-> C
  C -. on, speed .-> D
  C -. angle .-> V
  B[Five light beams] -.-> C
  M -. encoder .-> C
```

The stop cuts motor and servo itself, without a program. The controller stays on and says what happened.

## How far each part was checked

| Part | Level | By what |
|---|---|---|
| Numbers from makers | Read | Dagsmith looks up each quoted line again. What stands only in a drawing says "not confirmed" |
| Power budget, heat, limits, levels | Calculated | Formulas, with warnings where a margin is thin |
| Wiring | Calculated | Dagsmith's rules, and KiCad's electrical rule check |
| Protection, stop, beams, filters, motor start, servo load | Simulated | ngspice, each value beside a formula. The models are generic |
| Board | Rule checked | KiCad. Not reviewed by a person |
| Anything on a bench | Not done | A person, in the order of the bench steps |

A rule-checked board is not ready to be made. A person who knows boards must review it first.

## What the checks found, and what was changed

- The stop signal reached 4.0 V if the adapter fails high. A clamp diode holds it near 3.5 V of 3.6 V.
- The rail behind the stop kept its charge for about 14 s, so a welded contact could not be told from a slow one. A resistor empties it.
- A light beam's plug fitted the socket of the stop, and its lamp then bridged the button. The stop has screws now.
- The motor plug could be turned around. It is keyed now.
- The driver's limit was above the motor's stall current. It is below now, but it never switches off: the firmware must notice a jam.

## Known limits of this design

- The adapter protects itself by trying again and again, so on a dead short the fuse may never open. Pull the plug.
- The maker of the light sensors promises no current at a distance. Keep lamp and sensor close, and measure every pair.
- The slowest motor its maker allows just reaches the belt speed.
- The ESP32 goes dark before it can report a lost supply. The firmware must wait for a person after every start.
- The driver chip has no heat vias under it.

## For the next phases

- Phase 4: 30 mm roller. Fix the distance between lamp and sensor.
- Phase 5: the encoder gives about three times the steps of the twin, `STOP_SETTLE_MS` is the wait before a contact is called welded, and the second stop signal is not in the twin yet.
