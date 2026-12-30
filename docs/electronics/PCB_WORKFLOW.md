# From circuit to board

Dagsmith makes a schematic and has it checked. It does not make a board.

## What works today

| Step | Who does it | State |
|---|---|---|
| Wiring from checked parts, tested against design rules | Dagsmith | Supported |
| KiCad schematic and netlist, in `electronics/kicad/` of the project | Dagsmith | Supported |
| Electrical rule check of the schematic (`kicad-cli sch erc`) | KiCad, started by Dagsmith | Supported, when KiCad is installed |
| Simulation of the pump switch | ngspice, started by Dagsmith | Supported, with generic part models |

## What does not work today

| Step | State |
|---|---|
| Footprints. None are chosen, and pin numbers are pin names | Unavailable. Set both yourself in KiCad |
| Board layout, placing parts, routing | Unavailable. Draw it yourself in KiCad |
| Board rule check (`kicad-cli pcb drc`) | Unavailable. KiCad has it, Dagsmith does not use it |
| Gerber, drill and placement files | Unavailable. KiCad can export them, Dagsmith does not |
| Ordering a board | Unavailable |

## If you draw the board yourself

1. Open `circuit.kicad_sch` in KiCad.
2. Replace each symbol with a real one that has the right pin numbers, and choose its footprint from the datasheet.
3. Run the electrical rule check again. Your changes were not checked by Dagsmith.
4. Draw the board. Make the wires of the pump and the supply wide enough for their current.
5. Run KiCad's board rule check and repair every error.
6. Export the Gerber and drill files, and look at them in a viewer.
7. Let a person who knows boards look at it before you order.

A passed rule check means that the drawing breaks no rule. It does not mean that the circuit works.

## Other board tools

Proteus and Altium Designer are listed in the registry. Dagsmith cannot start them, and it assumes no license for them. KiCad can open Altium and Eagle files. Altium has an importer for KiCad files.
