"""The Microfactory's circuit board, in the form of pcb.py. WIRING says what is joined, this file only says where each part sits and how wide the tracks are.

No model writes any of this, and nobody has checked or built the board.
"""
from .microfactory_circuit import SOCKET, WIRING
from .power_supply import _ROW_LEFT, _ROW_RIGHT

# Pads that carry little current on nets that also carry a lot. Q1 3 is the third source pad: the wide track lies over it, but the router cannot end a wide track between two legs.
_THIN = {"+12V": ["Q1 3", "D2 1", "R5 1"], "+12V_SAFE": ["R3 1", "R16 1"], "GND": ["U4 1", "U4 2"]}
# x and y of pad 1 (or of the middle of a chip) in mm, and the turn. Connectors, the ESP32, the fuse, U4 and C5 were set by hand, the rest was moved by a search for short wires, then checked by KiCad.
_SPOTS = {
    "J1": [112.4, 16.3, 90], "J2": [112.4, 38.2, 90], "J3": [113.4, 57.4, 90], "J4": [115, 64.9, 0], "J5": [5, 10.8, 270], "J6": [5, 24.45, 270], "J7": [5, 38.1, 270],
    "J8": [5, 51.75, 270], "J9": [5, 65.4, 270], "J10": [28, 81.6, 0], "J11": [39.5, 81.6, 0], "J12": [51.5, 81.6, 0], "J20": [40.64, 4.572, 0], "J21": [66.04, 4.572, 0],
    "C1": [100.6, 30.226, 90], "C2": [38.608, 70.866, 90], "C3": [36.322, 33.782, 90], "C4": [100.076, 41.656, 90], "C5": [100.33, 53.594, 0], "C6": [109.474, 64.516, 180], "C7": [49.53, 76.2, 180],
    "C10": [36.322, 6.096, 180], "C11": [36.322, 10.668, 180], "C12": [36.322, 15.24, 180], "C13": [36.322, 19.812, 180], "C14": [36.322, 24.384, 180], "D1": [76.2, 28.956, 270], "D2": [88.646, 26.67, 180],
    "D4": [44.45, 24.892, 270], "F1": [100, 7.6, 180], "Q1": [78.232, 19.558, 90], "R1": [82.804, 22.352, 0], "R2": [54.61, 28.956, 90], "R3": [86.614, 45.72, 180], "R4": [30.734, 32.512, 270],
    "R5": [45.72, 46.99, 90], "R6": [35.56, 37.084, 270], "R7": [49.784, 44.45, 0], "R8": [95.25, 54.356, 180], "R9": [91.44, 50.546, 90], "R10": [71.12, 39.878, 90], "R11": [75.438, 35.052, 0],
    "R12": [50.8, 29.972, 270], "R13": [72.39, 58.166, 270], "R14": [59.69, 26.162, 270], "R15": [67.056, 54.61, 270], "R16": [86.868, 50.546, 180], "R20": [21.336, 10.922, 180], "R21": [21.336, 24.384, 180],
    "R22": [21.336, 38.1, 180], "R23": [21.336, 51.816, 180], "R24": [21.336, 65.278, 180], "R30": [11.176, 18.288, 0], "R31": [11.176, 32.004, 0], "R32": [11.176, 45.72, 0], "R33": [11.176, 59.182, 0],
    "R34": [11.176, 72.898, 0], "U2": [45.466, 60.706, 0], "U3": [99.06, 74.422, 180], "U4": [97.601, 48.641, 0]}


def board_spec() -> dict:
    """Light beams on the left, the ESP32 in the middle with its antenna at the top edge, and all that carries motor current on the right."""
    parts = []
    for c in WIRING:
        if c["ref"] == "U1":
            for ref, side, row in (("J20", "left", _ROW_LEFT), ("J21", "right", _ROW_RIGHT)):
                parts.append({"ref": ref, "value": f"Socket for the {side} row of the ESP32-DevKitC V4 (antenna up)", "footprint": SOCKET, "pads": {str(i): c["pins"][pin] for i, pin in enumerate(row, 1) if pin in c["pins"]}, "at": _SPOTS[ref]})
            continue
        ref = c["board"] or c["ref"]
        value = f"Connector for: {c['name']}" if c["board"] else c["name"]
        parts.append({"ref": ref, "value": value, "footprint": c["footprint"], "pads": {pad: c["pins"][pin] for pin, pad in c["pads"].items()}, "at": _SPOTS[ref]})
    # Degrees from the same IPC-2221 formula as pcb.width_for
    widths = {**dict.fromkeys(("VJACK", "VFUSED", "+12V"), (2.8, "5.25 A, the most the adapter surely gives, warms it by 11 C. The 2.96 mm for 10 C does not fit between the pins of U2")),
              "+12V_SAFE": (1.4, "The widest that fits between the legs of U4. 2.5 A warms it by 6 C, 5.25 A by 34 C"),
              "GND": (1.4, "The widest that fits between the legs of U4. Most of the current flows in the ground area on the back"),
              **dict.fromkeys(("M+", "M-"), (1.0, "R9 limits the motor to 0.85 A at most, which warms it by less than 3 C. The 3.6 A peak of U4 would warm it by 25 C")),
              "+5V_SERVO": (1.4, "10 C warmer at 3 A. The servo takes 2.2 A when it is blocked"), "+5V": (0.5, "1 A for the ESP32 and the light beams needs 0.31 mm")}
    return {"name": "Microfactory controller", "width_mm": 118, "height_mm": 86, "parts": parts,
            "nets": {net: {"width_mm": mm, "why": why, "thin": _THIN.get(net, [])} for net, (mm, why) in widths.items()},
            "notes": ["Thin tracks of 0.3 mm go to these pads on the wide nets, because they carry little current: " + ", ".join(pad for pads in _THIN.values() for pad in pads) + ". Check by eye that the wide track covers all three source legs of Q1.",
                      "U4 gets rid of its heat through the metal pad below it. There are no heat vias under that pad: it is joined to the ground area on the back by one via beside the chip only. Measure how hot U4 gets with a blocked motor.",
                      "+12V_SAFE is 1.4 mm wide, not the 2.96 mm for 5.25 A. If a short circuit makes the fuse open slowly, this track gets about 34 C warmer.",
                      "U2 and U3 are Pololu D36V28F5 modules, 17.8 x 20.3 mm. Each lies flat with its parts up, over the free area beside its pins. Nothing may stand there.",
                      "Check the pin order of U2 and U3 on the module you bought before you solder: EN, VIN, GND, GND, VOUT from pad 1 to pad 5. It was read from the maker's picture. EN and the extra PG hole stay open.",
                      "J3 is keyed. The motor comes with a plain plug, so its wires need a new JST XH plug: red to pad 1, then black, green, blue, yellow. Pad 6 is not used. Check each wire with a meter before the first power: swapped wires put motor voltage on the encoder.",
                      "J4 can also be turned around. Pad 1 is the square one and takes the signal wire of the servo.",
                      "J1: pad 1, the lower one, is plus. The board has no + and - marks, so add them.",
                      "The antenna end of the ESP32 board is at the top edge. Keep metal away from it. Its USB plug ends less than 2 mm from the module U2, and it stays empty.",
                      "Solder the resistors and D4 under the ESP32 board first, and check that nothing there is higher than the sockets.",
                      "J2 carries all the current of motor and servo. Its four screws, from pad 1: 11, 12, 21, 22 of the button. Nothing else may ever be joined there."]}
