"""The Microfactory's electronics as one table of parts and wires.

The schematic, the rules, the simulated circuits, the board and the shopping list all read WIRING, so they cannot differ.
No model writes any of this, and nobody has built it. The controller's limits (twin.VALID, twin.SUPPLY) are design inputs here.
"""
from .power_supply import _farad, _ohm

# --- the numbers of the design ---

VIN, V5, V33 = 12.0, 5.0, 3.3
FUSE_A = 2.0
R_ILIM = 82_000  # DRV8871: 0.71 to 0.85 A, below the motor's 0.90 A at stall, so a jammed belt heats neither chip nor motor as much
R_BOTTOM, R_HEAD, R_DARK = 10_000, 4_300, 27_000  # light beam: clear near 2800, blocked near 1000, unplugged 0 of 4095. Clear stays below 2.45 V, where the ESP32 still measures well
R_LED = 100
R_SUP_TOP, R_SUP_BOTTOM = 100_000, 22_000
R_RAIL_TOP, R_RAIL_BOTTOM = 100_000, 33_000
R_BLEED = 2_200
R_ENC_TOP, R_ENC_BOTTOM = 22_000, 39_000  # high enough that it still reads "high" if the encoder only has a 10 kohm pull-up: its maker does not say
C_MOTOR, C_SERVO, C_BULK = 220e-6, 470e-6, 470e-6
STOP_SETTLE_MS = 2000  # how long the firmware waits after a stop before it may call the button's contact welded
BEAMS = ("ENTRY", "RED", "GREEN", "BLUE", "UNKNOWN")  # J5 to J9, in the order of twin.BINS after the entry
PWM_HZ = 20_000

# --- wiring ---

_RES = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal"
_CAP, _ELKO, _ELKO10 = "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm", "Capacitor_THT:CP_Radial_D8.0mm_P3.50mm", "Capacitor_THT:CP_Radial_D10.0mm_P5.00mm"
_XH = "Connector_JST:JST_XH_B{n}B-XH-A_1x0{n}_P2.50mm_Vertical"
_SCREW = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-{n}-5.08_1x0{n}_P5.08mm_Horizontal"
SOCKET = "Connector_PinSocket_2.54mm:PinSocket_1x19_P2.54mm_Vertical"


def _wiring() -> list[dict]:
    c: list[dict] = []

    def add(ref, kind, name, pins, footprint="", pads="", part="", board="", **more):
        """`pads`: the pad of each pin, in the order of `pins`. `board`: the connector that stands for a part outside the board."""
        c.append({"ref": ref, "kind": kind, "part": part, "name": name, "pins": pins, "footprint": footprint, "pads": dict(zip(pins, pads.split(), strict=True)) if pads else {}, "board": board, **more})

    def r(ref, ohm, a, b, note="1 %, 1/4 W"):
        add(ref, "resistor", f"Resistor {_ohm(ohm)}, {note}", {"1": a, "2": b}, _RES, "1 2", ohm=ohm)

    def cap(ref, farad, a, note="ceramic, 50 V", footprint=_CAP):
        add(ref, "capacitor", f"Capacitor {_farad(farad)}, {note}", {"1": a, "2": "GND"} if footprint == _CAP else {"+": a, "-": "GND"}, footprint, "1 2", farad=farad)

    # Input: adapter, fuse, protection against swapped wires, spike guard
    add("PS1", "supply", "Mean Well GST60A12-P1J, isolated 12 V 5 A adapter", {"+": "VJACK", "-": "GND"}, _SCREW.format(n=2), "1 2", "adapter", "J1")
    add("F1", "fuse", "Fuse 2 A slow-blow, 5 x 20 mm, with holder", {"1": "VJACK", "2": "VFUSED"}, "Fuse:Fuseholder_Cylinder-5x20mm_Schurter_0031_8201_Horizontal_Open", "1 2", ma=1000 * FUSE_A)
    add("Q1", "pmos", "onsemi FDS4435BZ P-channel MOSFET, blocks a swapped supply", {"S": "+12V", "S2": "+12V", "S3": "+12V", "G": "QG", "D": "VFUSED", "D6": "VFUSED", "D7": "VFUSED", "D8": "VFUSED"},
        "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "1 2 3 4 5 6 7 8", "reverse_mosfet")
    r("R1", 10_000, "QG", "GND")
    add("D2", "zener", "15 V zener diode, 0.5 W, keeps the gate of Q1 safe", {"K": "+12V", "A": "QG"}, "Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal", "1 2")
    add("D1", "diode", "Vishay SMBJ15A spike guard", {"K": "+12V", "A": "GND"}, "Diode_SMD:D_SMB", "1 2", "tvs")
    cap("C1", C_BULK, "+12V", "25 V", _ELKO10)
    # The emergency stop cuts everything that moves. Its second contact only tells the controller.
    # Screws, not a plug: a light beam's plug in this place would join the two sides of the button.
    add("S1", "stop", "Siemens 3SU1100-1HB20-1PG0 emergency stop, two normally closed contacts", {"11": "+12V", "12": "+12V_SAFE", "21": "+3V3", "22": "STOP_OK"}, _SCREW.format(n=4), "1 2 3 4", "emergency_stop", "J2")
    r("R2", 10_000, "STOP_OK", "GND")
    r("R3", R_RAIL_TOP, "+12V_SAFE", "RAIL_OK")
    r("R4", R_RAIL_BOTTOM, "RAIL_OK", "GND")
    add("D4", "clamp", "BAT85 Schottky diode, keeps the stop signal under 3.6 V if the adapter fails high", {"K": "+3V3", "A": "RAIL_OK"}, "Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal", "1 2")
    r("R16", R_BLEED, "+12V_SAFE", "GND")  # empties the capacitors after a stop, so a welded contact shows within a second or so
    # Logic power, not cut by the stop, so the machine can still say what happened
    add("U2", "converter", "Pololu D36V28F5 step-down module, 5 V, for the controller", {"IN": "+12V", "G": "GND", "G2": "GND", "OUT": "+5V"}, "Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical", "2 3 4 5", "regulator_logic")
    cap("C2", 100e-6, "+5V", "16 V", _ELKO)
    add("U1", "controller", "ESP32-DevKitC V4 with an ESP32-WROOM-32E module, in two sockets", {
        "5V": "+5V", "GND": "GND", "3V3": "+3V3", "GPIO36": "ENTRY", "GPIO39": "RED", "GPIO34": "GREEN", "GPIO35": "BLUE", "GPIO32": "UNKNOWN", "GPIO33": "SUPPLY",
        "GPIO25": "MOTOR", "GPIO26": "SERVO", "GPIO27": "STOP_OK", "GPIO14": "RAIL_OK", "GPIO23": "ENC", "GPIO22": "RESET", "GPIO21": "LAMP", "GPIO16": "RX", "GPIO17": "TX"}, SOCKET, part="controller_board")
    r("R5", R_SUP_TOP, "+12V", "SUPPLY")
    r("R6", R_SUP_BOTTOM, "SUPPLY", "GND")
    cap("C3", 100e-9, "SUPPLY")
    # Belt motor. The second input is tied to ground, so the belt can only run forwards.
    add("U4", "driver", "TI DRV8871 motor driver", {"G": "GND", "IN2": "GND", "IN1": "MOTOR_IN", "ILIM": "ILIM", "VM": "+12V_SAFE", "OUT1": "M+", "PGND": "GND", "OUT2": "M-", "EP": "GND"},
        "Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.3mm", "1 2 3 4 5 6 7 8 9", "motor_driver")
    r("R7", 330, "MOTOR", "MOTOR_IN")
    r("R8", 10_000, "MOTOR_IN", "GND")
    r("R9", R_ILIM, "ILIM", "GND")
    cap("C4", C_MOTOR, "+12V_SAFE", "25 V, low resistance", _ELKO10)
    cap("C5", 100e-9, "+12V_SAFE")
    add("M1", "motor", "Pololu 4885 gear motor, 12 V, 120 turns a minute, with encoder", {"M+": "M+", "M-": "M-", "G": "GND", "VCC": "+5V", "A": "ENC_RAW"}, _XH.format(n=6), "1 2 3 4 5", "motor", "J3")  # keyed: turned around, a plain header would put motor voltage on the encoder
    r("R10", R_ENC_TOP, "ENC_RAW", "ENC")
    r("R11", R_ENC_BOTTOM, "ENC", "GND")
    # Chute servo, with a supply of its own behind the stop
    add("U3", "converter", "Pololu D36V28F5 step-down module, 5 V, for the servo", {"IN": "+12V_SAFE", "G": "GND", "G2": "GND", "OUT": "+5V_SERVO"}, "Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical", "2 3 4 5", "regulator_logic")
    cap("C6", C_SERVO, "+5V_SERVO", "16 V", _ELKO10)
    add("M2", "servo", "FEETECH FS5106B servo that turns the chute", {"SIG": "SERVO_IN", "V": "+5V_SERVO", "G": "GND"}, "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical", "1 2 3", "servo", "J4")
    r("R12", 330, "SERVO", "SERVO_IN")
    r("R13", 10_000, "SERVO_IN", "GND")
    # Five light beams. Two resistors sit in the sensor head, so a cut wire reads 0 and not "clear".
    for i, net in enumerate(BEAMS):
        add(f"B{i + 1}", "beam", f"Light beam {net.lower()}: OPB100Z pair. In the head, {_ohm(R_HEAD)} in series and {_ohm(R_DARK)} across the light sensor", {"A": f"LED{i + 1}", "K": "GND", "V": "+3V3", "S": net}, _XH.format(n=4), "1 2 3 4", "beam_sensor", f"J{i + 5}")
        r(f"R{20 + i}", R_LED, "+5V", f"LED{i + 1}")
        r(f"R{30 + i}", R_BOTTOM, net, "GND")
        cap(f"C{10 + i}", 100e-9, net)
    # For the person
    add("S2", "switch", "Reset button", {"1": "RESET", "2": "GND"}, _XH.format(n=2), "1 2", board="J10")
    r("R14", 10_000, "+3V3", "RESET")
    cap("C7", 100e-9, "RESET")
    add("D3", "led", "Green ready lamp, light emitting diode", {"A": "LAMP_A", "K": "GND"}, _XH.format(n=2), "1 2", board="J11")
    r("R15", 330, "LAMP", "LAMP_A")
    add("J12", "connector", "Isolated 3.3 V USB serial adapter plugs in here", {"RX": "RX", "TX": "TX", "G": "GND"}, _XH.format(n=3), "1 2 3")  # another plug than the servo, which would put 5 V on the adapter
    return c


WIRING = _wiring()


def circuit() -> dict:
    """The wiring in the same shape as circuit.py makes it."""
    return {"components": [{k: c[k] for k in ("ref", "kind", "part", "name", "pins")} for c in WIRING]}
