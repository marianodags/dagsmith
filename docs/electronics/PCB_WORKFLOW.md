# From circuit to board

Dagsmith draws the schematic of a checked circuit and can make a two-layer board from the same wiring. It never orders a board, and no board from it was ever built.

## Steps

| Step | Who does it | State |
|---|---|---|
| Wiring from checked parts, tested against design rules | Dagsmith | Supported |
| KiCad schematic and netlist, in `electronics/kicad/` of the project | Dagsmith | Supported |
| Electrical rule check of the schematic (`kicad-cli sch erc`) | KiCad, started by Dagsmith | Supported, when KiCad is installed |
| Simulation of the pump switch | ngspice, started by Dagsmith | Supported, with generic part models |
| Footprints and places of the parts | Dagsmith, from KiCad's library | Supported for the watering circuit, the power supply and the Microfactory |
| Track widths | Dagsmith, IPC-2221 formula for 10 °C warmer | Calculated, not measured |
| Tracks and ground area, two layers | Dagsmith's own simple router, because KiCad has none | Supported. A dense board can end as "not routed" |
| Board rule check (`kicad-cli pcb drc`) | KiCad, started by Dagsmith | Supported |
| Gerber, drill, position and parts files, layer drawing, picture | KiCad, started by Dagsmith | Supported, only for a board without errors |
| Ordering a board | Nobody | Unavailable |

Open Electronics, then Board, and choose a project. A board can be made before you approved its circuit, and it says so then.

## What a board without errors does not prove

- The check uses KiCad's usual limits, not those of a factory. Load the limits of your board maker into KiCad and check again.
- The schematic has pin names and the board has pad numbers, so KiCad cannot compare the two. The pads come from the same checked wiring, and a person must compare them.
- Heat, radio noise and mechanical fit were not checked.
- The watering board has no protection against a reversed 5 V supply.
- The power supply board needs a factory that can make 0.15 mm gaps and 0.2 mm tracks. KiCad warns that the name of Q1 is cut off at the edge.
- The two rows for the ESP32 board are 25.4 mm apart, as in Espressif's drawing. Copies of that board can differ, so measure yours.

## If you draw the board yourself

1. Open `circuit.kicad_sch` in KiCad.
2. Replace each symbol with a real one that has the right pin numbers, and choose its footprint from the datasheet.
3. Run the electrical rule check again. Your changes were not checked by Dagsmith.
4. Draw the board. Make the wires of the pump and the supply wide enough for their current.
5. Run KiCad's board rule check and repair every error.
6. Export the Gerber and drill files, and look at them in a viewer.
7. Let a person who knows boards look at it before you order.

A passed rule check means that the drawing breaks no rule. It does not mean that the circuit works.

## Enclosure handoff

Open the project workspace’s Case view or expand **Prepare enclosure handoff** on a saved board. Enter board thickness, maximum height above the board, standoff height, clearances, wall and floor thickness in millimetres. The board outline dimensions come from the saved PCB. Optional mounting coordinates use the board’s top-left corner as the origin. Enter one x,y pair per line and supply post and bore diameters.

Preview shows the tray plan and an isometric outline. The ZIP contains OpenSCAD source, a dimension and provenance record, a README and the saved KiCad files. For a rule-checked board, available Gerber, position, layer and parts exports are included. The handoff is generated on demand and is not saved as a new project record.

The tray has no lid, connector cutouts or cable clearances. Verify mounting positions against the actual board and check materials, tolerances, thermal behavior and physical fit independently. A tray without mounts needs a separate support design. A KiCad rule check does not validate the enclosure.

OpenSCAD source can be inspected in OpenSCAD. Its [official documentation](https://files.openscad.org/documentation/) describes rendering and STL export. Dagsmith has not rendered or validated the generated source with OpenSCAD here. [FreeCAD](https://www.freecad.org/features/) remains an external parametric CAD option. No FreeCAD enclosure export is integrated.

## Other board tools

Proteus and Altium Designer are listed in the registry. Dagsmith cannot start them, and it assumes no license for them. KiCad can open Altium and Eagle files. Altium has an importer for KiCad files.
