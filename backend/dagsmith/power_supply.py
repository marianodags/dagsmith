"""Reference project: a programmable DC power supply, 0.5 to 10 V and up to 1 A.

It shows that the lab is not built around plant watering. One table of parts and wires (WIRING) makes the schematic, the
simulated circuit, the board spec and the shopping list, so they cannot differ. No model writes any of this. Nobody has built it.
"""
import math
import re
import shutil
import tempfile
import time
from collections.abc import Callable
from pathlib import Path


from . import config, firmware, reference
from .base import AgentError
from .capabilities import TOOLS_PY
from .safety import SafetyClass, ToolResult

BASE = Path(__file__).with_name("power_supply_base")
SOURCES = ("include/control.h", "include/font.h", "src/main.cpp", "test/test_control.cpp")
NAME = "Programmable DC power supply"
SUMMARY = ("0.5 to 10 V at up to 1 A. An ESP32 sets the voltage and the current limit, two analog loops hold them, and a transistor on a heat sink takes the rest. "
           "The input is a bought, certified, isolated 15 V adapter, so nothing here touches mains.")

# --- the numbers of the design ---

MIN_MV, MAX_MV, MIN_MA, MAX_MA = 500, 10_000, 100, 1000
VIN, VIN_LOW, VIN_HIGH = 15.0, 14.55, 15.45  # adapter with its 3 % tolerance
V33 = 3.3
R_BASE, R_STOP, R_EMITTER, R_SENSE = 820, 100, 0.47, 0.082
R_TOP, R_BOTTOM, R_BIAS, R_IMON, R_BLEED = 42_200, 10_000, 2_200_000, 10_000, 470
R_IN_TOP, R_IN_BOTTOM, R_NTC = 100_000, 10_000, 10_000
INA_GAIN, NTC_BETA, DAC_REF = 20, 3977, 2.048
HOT_C, COOL_C, ROOM_C, SINK_KW, PAD_KW = 75, 60, 35, 2.15, 1.0
TJ_MAX, RTH_JC = 150, 1.92
TRIM_SHARE, TRIM_MV, OVER_MA, OVER_MV = 0.035, 100, 100, 500
R3_ERROR = 0.01
LIMIT_SHARE, LIMIT_MA = 0.06, 20  # how far the real current limit may be from the set one. The firmware and the requirements use the same numbers

V_GAIN = 1 + R_TOP / R_BOTTOM + R_TOP / R_BIAS  # Vout = Vset * V_GAIN - V_BIAS
V_BIAS = V33 * R_TOP / R_BIAS
I_GAIN = 1 + R_IMON / R_BIAS  # Vimon = Iset * I_GAIN - I_BIAS
I_BIAS = V33 * R_IMON / R_BIAS
SENSE = INA_GAIN * R_SENSE  # volts for each ampere
BOARD_OHM = 1 / (1 / R_BLEED + 2 / (R_TOP + R_BOTTOM))  # what the board itself draws from the output, after the sense resistor


def vset(volts: float) -> float:
    return (volts + V_BIAS) / V_GAIN


def iset(amps: float, volts: float = 0) -> float:
    """The DAC voltage for a load current. The board's own current at that output voltage is added, as the firmware does."""
    return ((amps + volts / BOARD_OHM) * SENSE + I_BIAS) / I_GAIN


# --- parts, with what their makers say ---

READ_ON = "2026-12-30"


def fact(what: str, value: str, page: str = "", quote: str = "", confirmed: bool = True, **more) -> dict:
    """`url`: when the line stands on another page than the part's own."""
    return {"what": what, "value": value, "page": page, "quote": quote, "confirmed": confirmed, **more}


def _part(id: str, name: str, job: str, url: str, *facts: dict) -> dict:
    return {"id": id, "name": name, "job": job, "url": url, "read_on": READ_ON if url else "", "facts": list(facts)}


PARTS = [
    _part("adapter", "Mean Well GST25E15-P1J", "15 V input. It is the only part that touches mains, and it is bought ready made",
          "https://www.meanwell.com/Upload/PDF/GST25E/GST25E-SPEC.PDF",
          fact("Output", "15 V, 1.66 A, 25 W, tolerance 3 %", "2"), fact("Isolation, input to output", "4242 V DC", "2", "I/P-O/P:4242VDC"),
          fact("Safety approval", "EN 62368-1", "2", "TUV EN62368-1"), fact("Overload", "Switches off and tries again, from 110 to 150 %", "2", "Hiccup mode, recovers automatically")),
    _part("pass", "ST TIP122", "Pass transistor: it takes the voltage that the load does not get", "https://www.st.com/resource/en/datasheet/tip122.pdf",
          fact("Limits", "100 V, 5 A, 65 W with a case of 25 °C, junction 150 °C", "2"), fact("Junction to case", "1.92 °C/W", "2", "Thermal resistance, junction-to-case"),
          fact("Base-emitter voltage", "2.5 V at most at 3 A", "3", "Base-emitter on voltage"), fact("Gain", "1000 or more at 0.5 A and 3 A", "3", "DC current gain"),
          fact("Safe area for steady current", "The curve is a picture and was not read", "4", confirmed=False)),
    _part("opamp", "TI OPA2990", "Two loops: one holds the voltage, one holds the current", "https://www.ti.com/lit/ds/symlink/opa2990.pdf",
          fact("Supply", "2.7 to 40 V", "10"), fact("Input range", "From 0.2 V below to 0.2 V above its supply", "13", "Common-mode voltage range"), fact("Offset", "1.5 mV at most", "13"),
          fact("Bandwidth", "1.1 MHz", "14", "Gain-bandwidth product"), fact("Output current", "80 mA when shorted", "14", "Short-circuit current")),
    _part("sense", "TI INA180A1", "Measures the current in the + wire", "https://www.ti.com/lit/ds/symlink/ina180.pdf",
          fact("Input range", "-0.2 to 26 V, whatever its own supply is", "7", "Common-mode input voltage"), fact("Gain", "20, within 1 %", "8", "Gain error"),
          fact("Offset", "0.5 mV at most at 12 V", "8"), fact("Bandwidth", "350 kHz", "8", "Bandwidth")),
    _part("dac", "Microchip MCP4728", "Sets the voltage and the current limit", "https://ww1.microchip.com/downloads/en/DeviceDoc/22187E.pdf",
          fact("Inner reference", "2.007 to 2.089 V", "4", "Internal Voltage Reference"), fact("Gain error", "1.25 % at most", "4", "Gain Error"), fact("Offset", "20 mV at most", "4"),
          fact("When switched off", "Its outputs are pulled to ground by 1 kΩ", "25")),
    _part("adc", "TI ADS1115", "Reads the voltage, the current, the heat sink and the input", "https://www.ti.com/lit/ds/symlink/ads1115.pdf",
          fact("Resolution", "16 bit, 0.125 mV a step at ±4.096 V", "5"), fact("Gain error", "0.15 % at most", "5"), fact("Speed", "860 readings a second", "5")),
    _part("controller", "Espressif ESP32-DevKitC V4", "Runs the firmware", "https://docs.espressif.com/projects/esp-idf/en/latest/esp32/hw-reference/esp32/get-started-devkitc.html",
          fact("Power", "Only one supply at a time: USB, 5V pin or 3V3 pin", "", "one and only one of the options above")),
    _part("buck", "RECOM R-78E5.0-0.5", "Makes 5 V for the ESP32 out of 15 V", "https://recom-power.com/pdf/Innoline/R-78E-0.5.pdf",
          fact("Input and output", "7 to 28 V in, 5 V and 0.5 A out", "1"), fact("Isolation", "None", "1", "Non isolated DC-DC converter")),
    _part("schottky", "Diodes BAT54", "Lets the lower of the two loops win", "https://www.diodes.com/assets/Datasheets/ds11005.pdf",
          fact("Limits", "30 V, 200 mA", "2"), fact("Voltage drop", "0.4 V at most at 10 mA", "2"), fact("Pin order", "1 anode, 3 cathode", confirmed=False)),
    _part("tvs", "Diodes SMBJ16A", "Takes short spikes at the input. With + and - swapped it carries what the adapter gives, and the adapter cuts that itself, again and again. The fuse may never open", "https://www.diodes.com/assets/Datasheets/ds19002.pdf",
          fact("Voltages", "Quiet up to 16 V, opens from 17.8 V, holds at 26 V", "3")),
    _part("npn", "onsemi 2N3904", "Second current limit, and the clamp that holds the output off", "https://www.onsemi.com/pdf/datasheet/2n3903-d.pdf",
          fact("Base-emitter voltage", "0.65 to 0.85 V at 10 mA", "2", "Base−Emitter Saturation Voltage")),
    _part("pnp", "onsemi 2N3906", "Keeps the idle loop close, so the output does not jump after a short circuit", "https://www.onsemi.com/pdf/datasheet/2n3906-d.pdf",
          fact("Limits", "40 V, 200 mA, 5 V from emitter to base", "1")),
    _part("diode", "Diodes 1N4007", "Takes small kicks of a load. It is no protection against a battery or another supply", "https://www.diodes.com/assets/Datasheets/ds28002.pdf",
          fact("Limits", "1 A, 1000 V, 1.0 V drop", "2", "1.0A RECTIFIER")),
    _part("ntc", "Vishay NTCLE100E3103", "Measures the heat sink", "https://www.vishay.com/docs/29049/ntcle100.pdf", fact("Values", "10 kΩ at 25 °C, B 3977 K", "2")),
    _part("heatsink", "Fischer SK 92, 100 x 40 mm, or another one of 2.15 °C/W or less", "Carries the heat away", "",
          fact("Thermal resistance", "2.15 °C/W, from a search result only. The maker's page could not be opened", confirmed=False)),
    _part("oled", "OLED display 128 x 64, SSD1306, 4 pins", "Shows the values", "", fact("Address and pin order", "0x3C, and VIN and GND may be swapped on your module", confirmed=False)),
]


# --- wiring ---

_RES, _RES_1W, _RES_2W = (f"Resistor_THT:R_Axial_{x}_Horizontal" for x in ("DIN0207_L6.3mm_D2.5mm_P10.16mm", "DIN0411_L9.9mm_D3.6mm_P15.24mm", "DIN0414_L11.9mm_D4.5mm_P20.32mm"))
_CAP, _TO92, _SOT23, _DO41 = "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm", "Package_TO_SOT_THT:TO-92_Inline", "Package_TO_SOT_SMD:SOT-23", "Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal"
_XH = "Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical"
_SOCKET = "Connector_PinSocket_2.54mm:PinSocket_1x19_P2.54mm_Vertical"
# The two rows of the ESP32-DevKitC V4, as pads 1 to 19.
_ROW_LEFT = "3V3 EN GPIO36 GPIO39 GPIO34 GPIO35 GPIO32 GPIO33 GPIO25 GPIO26 GPIO27 GPIO14 GPIO12 GND GPIO13 GPIO9 GPIO10 GPIO11 5V".split()
_ROW_RIGHT = "GND GPIO23 GPIO22 GPIO1 GPIO3 GPIO21 GND GPIO19 GPIO18 GPIO5 GPIO17 GPIO16 GPIO4 GPIO0 GPIO2 GPIO15 GPIO8 GPIO7 GPIO6".split()


def _wiring() -> list[dict]:
    c: list[dict] = []

    def add(ref, kind, name, pins, footprint="", pads="", part="", board="", **more):
        """`pads`: the pad of each pin, in the order of `pins`. `board`: the connector that stands for a part outside the board."""
        c.append({"ref": ref, "kind": kind, "part": part, "name": name, "pins": pins, "footprint": footprint, "pads": dict(zip(pins, pads.split(), strict=True)) if pads else {}, "board": board, **more})

    def r(ref, ohm, a, b, note="1 %, 1/4 W", footprint=_RES):
        add(ref, "resistor", f"Resistor {_ohm(ohm)}, {note}", {"1": a, "2": b}, footprint, "1 2", ohm=ohm)

    def cap(ref, farad, a, b, note="ceramic, 50 V", footprint=_CAP, esr=0.0):
        polar = footprint != _CAP
        add(ref, "capacitor", f"Capacitor {_farad(farad)}, {note}", {"+": a, "-": b} if polar else {"1": a, "2": b}, footprint, "1 2", farad=farad, esr=esr)

    def bjt(ref, e, b, k, part, name, job):
        add(ref, "transistor", f"{name}, {job}", {"E": e, "B": b, "C": k}, _TO92, "1 2 3", part)

    add("PS1", "supply", "Isolated adapter 15 V, 1.66 A", {"+": "VJACK", "-": "GND"}, "Connector_BarrelJack:BarrelJack_Horizontal", "1 2", "adapter", "J1")
    add("F1", "fuse", "Fuse 2 A slow-blow, 5 x 20 mm, with holder", {"1": "VJACK", "2": "VCC"}, "Fuse:Fuseholder_Cylinder-5x20mm_Schurter_0031_8201_Horizontal_Open", "1 2", ma=2000)
    add("D5", "diode", "SMBJ16A, spike guard", {"K": "VCC", "A": "GND"}, "Diode_SMD:D_SMB", "1 2", "tvs")
    cap("C1", 100e-6, "VCC", "GND", "25 V", "Capacitor_THT:CP_Radial_D8.0mm_P3.50mm", 0.1)
    add("U6", "supply", "R-78E5.0-0.5, 5 V for the ESP32", {"IN": "VCC", "G": "GND", "+": "+5V"}, "Converter_DCDC:Converter_DCDC_RECOM_R-78E-0.5_THT", "1 2 3", "buck")
    add("U1", "controller", "ESP32-DevKitC V4, in two sockets", {"5V": "+5V", "GND": "GND", "3V3": "+3V3", "GPIO21": "SDA", "GPIO22": "SCL", "GPIO26": "EN", "GPIO27": "EN_SW", "GPIO16": "RX", "GPIO17": "TX"}, _SOCKET, part="controller")
    # The pass stage and the two loops
    add("Q1", "transistor", "TIP122 on the heat sink, with an insulating pad", {"B": "BQ", "C": "VCC", "E": "E1"}, "Package_TO_SOT_THT:TO-220-3_Vertical", "1 2 3", "pass")
    r("R1", R_BASE, "VCC", "BASE", "5 %, 1 W", _RES_1W)
    r("R2", R_STOP, "BASE", "BQ")
    r("R3", R_EMITTER, "E1", "SP", "1 %, 2 W", _RES_2W)
    r("R4", R_SENSE, "SP", "OUT", "1 %, 1 W, for current sensing", "Resistor_SMD:R_2512_6332Metric_Pad1.40x3.35mm_HandSolder")
    bjt("Q2", "SP", "E1", "BASE", "npn", "2N3904", "second current limit")
    add("U2", "opamp", "OPA2990, both loops", {"OUTA": "OA", "INA-": "FB", "INA+": "VSET", "V-": "GND", "INB+": "ISET", "INB-": "IFB", "OUTB": "OB", "V+": "VCC"}, "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "1 2 3 4 5 6 7 8", "opamp")
    add("D1", "diode", "BAT54, voltage loop", {"A": "BASE", "K": "OA"}, _SOT23, "1 3", "schottky")
    add("D2", "diode", "BAT54, current loop", {"A": "BASE", "K": "OB"}, _SOT23, "1 3", "schottky")
    r("R5", R_TOP, "OUT", "FB", "0.1 %")
    r("R6", R_BOTTOM, "FB", "GND", "0.1 %")
    r("R7", R_BIAS, "FB", "+3V3")
    r("R8", 100_000, "OA", "Z1")
    cap("C5", 10e-9, "Z1", "FB")
    cap("C6", 100e-12, "OA", "FB", "C0G, 50 V")
    add("U3", "amplifier", "INA180A1, current sense", {"OUT": "IMON", "G": "GND", "IN+": "SP", "IN-": "OUT", "VS": "+3V3"}, "Package_TO_SOT_SMD:SOT-23-5", "1 2 3 4 5", "sense")
    r("R9", R_IMON, "IMON", "IFB")
    r("R10", R_BIAS, "IFB", "+3V3")
    cap("C7", 3.9e-9, "OB", "IFB")
    r("R11", 1000, "OA", "EA1")
    bjt("Q3", "EA1", "BASE", "FB", "pnp", "2N3906", "holds the idle voltage loop close")
    r("R12", 1000, "OB", "EA2")
    bjt("Q4", "EA2", "BASE", "IFB", "pnp", "2N3906", "holds the idle current loop close")
    # Off unless the ESP32 and the hand switch both say on
    bjt("Q5", "GND", "OFFB", "BASE", "npn", "2N3904", "holds the output off")
    r("R13", 22_000, "VCC", "OFFB")
    bjt("Q6", "GND", "EB", "OFFB", "npn", "2N3904", "lets the output go")
    r("R14", 10_000, "EN_SW", "EB")
    r("R15", 100_000, "EN_SW", "GND")
    add("S1", "switch", "Hand switch for the output", {"1": "EN", "2": "EN_SW"}, _XH, "1 2", board="J2")
    # Output
    cap("C8", 22e-6, "OUT", "GND", "polymer, 25 V, 50 mΩ or less", "Capacitor_THT:CP_Radial_D8.0mm_P3.50mm", 0.05)
    r("R16", R_BLEED, "OUT", "GND", "5 %, 1 W", _RES_1W)
    add("D3", "diode", "1N4007, output to input", {"K": "VCC", "A": "OUT"}, _DO41, "1 2", "diode")
    add("D4", "diode", "1N4007, clamps small reverse kicks", {"K": "OUT", "A": "GND"}, _DO41, "1 2", "diode")
    add("J3", "connector", "Output terminal", {"1": "OUT", "2": "GND"}, "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal", "1 2")
    # Setting and measuring
    add("U4", "dac", "MCP4728, address 0x60", {"VDD": "+3V3", "SCL": "SCL", "SDA": "SDA", "LDAC": "GND", "VOUTA": "VSET", "VOUTB": "ISET", "VSS": "GND"}, "Package_SO:MSOP-10_3x3mm_P0.5mm", "1 2 3 4 6 7 10", "dac")
    add("U5", "adc", "ADS1115, address 0x48", {"ADDR": "GND", "G": "GND", "AIN0": "VMEAS", "AIN1": "IMEAS", "AIN2": "TEMP", "AIN3": "VIN_M", "VDD": "+3V3", "SDA": "SDA", "SCL": "SCL"}, "Package_SO:TSSOP-10_3x3mm_P0.5mm", "1 3 4 5 6 7 8 9 10", "adc")
    r("R21", R_TOP, "OUT", "VMEAS", "0.1 %")
    r("R22", R_BOTTOM, "VMEAS", "GND", "0.1 %")
    cap("C12", 100e-9, "VMEAS", "GND")
    r("R23", 1000, "IMON", "IMEAS")
    cap("C13", 100e-9, "IMEAS", "GND")
    r("R24", R_NTC, "+3V3", "TEMP")
    add("TH1", "thermistor", "10 kΩ heat sensor, clamped to the heat sink", {"1": "TEMP", "2": "GND"}, _XH, "1 2", "ntc", "J4")
    r("R25", R_IN_TOP, "VCC", "VIN_M")
    r("R26", R_IN_BOTTOM, "VIN_M", "GND")
    r("R27", 4700, "SDA", "+3V3")
    r("R28", 4700, "SCL", "+3V3")
    for ref, net in (("C16", "VCC"), ("C17", "+3V3"), ("C18", "+3V3"), ("C19", "+3V3")):
        cap(ref, 100e-9, net, "GND")
    add("DS1", "display", "OLED display 128 x 64, address 0x3C", {"VIN": "+3V3", "GND": "GND", "CLK": "SCL", "DATA": "SDA"}, "Connector_PinSocket_2.54mm:PinSocket_1x04_P2.54mm_Vertical", "1 2 3 4", "oled", "J5")
    add("J6", "connector", "Pins for an isolated 3.3 V serial adapter", {"RX": "RX", "TX": "TX", "G": "GND"}, "Connector_PinSocket_2.54mm:PinSocket_1x03_P2.54mm_Vertical", "1 2 3")
    return c


def _ohm(value: float) -> str:
    for size, letter in ((1e6, "M"), (1e3, "k")):
        if value >= size:
            return f"{value / size:g} {letter}Ω"
    return f"{value:g} Ω"


def _farad(value: float) -> str:
    size, letter = next(x for x in ((1e-6, "µ"), (1e-9, "n"), (1e-12, "p")) if value >= x[0] * 0.999)
    return f"{value / size:g} {letter}F"


WIRING = _wiring()


def circuit() -> dict:
    """The wiring in the same shape as circuit.py makes it."""
    return {"components": [{k: c[k] for k in ("ref", "kind", "part", "name", "pins")} for c in WIRING]}


def _nets(components: list[dict]) -> dict[str, set[tuple[str, str]]]:
    nets: dict[str, set] = {}
    for c in components:
        for pin, net in c["pins"].items():
            nets.setdefault(net, set()).add((c["ref"], pin))
    return nets


def wiring_rules(components: list[dict] | None = None) -> list[dict]:
    """KiCad cannot know what this circuit is for, so these rules read the wiring for what matters here."""
    components = WIRING if components is None else components
    nets, by = _nets(components), {c["ref"]: c for c in components}
    pins = by["U1"]["pins"]

    def joined(ref: str, *names: str) -> bool:
        return ref in by and set(by[ref]["pins"].values()) == set(names)

    gpio = {int(p[4:]): net for p, net in pins.items() if p.startswith("GPIO")}
    rules = [
        ("Every net joins at least two pins", all(len(x) > 1 for x in nets.values()), ", ".join(n for n, x in nets.items() if len(x) < 2) or f"{len(nets)} nets"),
        ("The output stays off when the ESP32 says nothing", joined("R15", "EN_SW", "GND") and joined("R13", "VCC", "OFFB") and by["Q5"]["pins"] == {"E": "GND", "B": "OFFB", "C": "BASE"}, "R15 pulls the on signal down, and R13 then switches Q5 on, which holds the base of the pass transistor down"),
        ("The hand switch sits in the on signal", joined("S1", "EN", "EN_SW") and not any(r != "S1" and {"EN", "EN_SW"} <= set(c["pins"].values()) for r, c in by.items() if r != "U1"), "Opening it switches the output off without the ESP32"),
        ("The on signal is not on a pin that matters while the ESP32 starts", not {0, 2, 5, 12, 15, *range(6, 12)} & set(gpio), f"GPIO {', '.join(map(str, sorted(gpio)))}"),
        ("Every ampere passes the fuse", {r for r, p in nets["VJACK"]} == {"PS1", "F1"}, "The jack joins the fuse and nothing else"),
        ("The load current passes both resistors", joined("R3", "E1", "SP") and joined("R4", "SP", "OUT") and {r for r, _ in nets["E1"]} == {"Q1", "R3", "Q2"}, "Pass transistor, 0.47 Ω, sense resistor, output"),
        ("Both bus wires have a pull-up to 3.3 V", joined("R27", "SDA", "+3V3") and joined("R28", "SCL", "+3V3"), "4.7 kΩ each"),
    ]
    return [{"name": name, "passed": ok, "detail": detail} for name, ok, detail in rules]


# --- calculations ---

def _calc(name: str, formula: str, inputs: dict[str, str], value: float, unit: str, limit: str, result: str, note: str = "") -> dict:
    return {"name": name, "formula": formula, "inputs": inputs, "value": round(value, 4), "unit": unit, "limit": limit, "result": result, "note": note}


def ntc_ohm(celsius: float) -> float:
    return 10_000 * math.exp(NTC_BETA * (1 / (celsius + 273.15) - 1 / 298.15))


def calculations() -> list[dict]:
    def ok(good: bool, otherwise: str = "fail") -> str:
        return "pass" if good else otherwise

    ref_error, dac_offset = 0.02 + 0.0125, 0.020
    top = DAC_REF * V_GAIN - V_BIAS
    top_low = 2.007 * (1 - 0.0125) * V_GAIN - V_BIAS - dac_offset * V_GAIN
    board = MAX_MV / 1000 / BOARD_OHM
    offset = (dac_offset + 0.0015 + 0.0005 * INA_GAIN) / SENSE  # DAC, op amp and sense amplifier, all wrong the same way
    amps = (MAX_MA / 1000 + board) * (1 + ref_error + 0.02) + offset

    def limit_error(ma: float) -> float:
        return (ma + board * 1000) * (ref_error + 0.02) + offset * 1000

    def promised(ma: float) -> float:
        return ma * LIMIT_SHARE + LIMIT_MA

    lowest = MAX_MA - limit_error(MAX_MA)
    seen_low = min((ma + board * 1000) * (1 - ref_error - 0.0015) - (dac_offset + 0.0015) / SENSE * 1000 - board * 1000 - ma * (1 - LIMIT_SHARE) + LIMIT_MA for ma in (MIN_MA, MAX_MA))
    base_drop = (R_BASE + R_STOP) * amps / 1000
    need = MAX_MV / 1000 + amps * (R_EMITTER + R_SENSE) + 2.5 + base_drop
    have, have12 = VIN_LOW - 0.1, 12 * 0.97 - 0.1
    heat = VIN_HIGH * amps - amps**2 * (R_EMITTER + R_SENSE)
    sink = ROOM_C + heat * SINK_KW
    second = 0.85 / (R_EMITTER * (1 - R3_ERROR))
    second_heat = VIN_HIGH * second - second**2 * (R_EMITTER + R_SENSE)
    second_tj = HOT_C + second_heat * (RTH_JC + PAD_KW)
    hot_limit = (0.65 - 0.002 * 60) / (R_EMITTER * (1 + R3_ERROR))
    warm = (0.85 - 0.002 * 60) / (R_EMITTER * (1 - R3_ERROR))
    warm_tj = HOT_C + (VIN_HIGH * warm - warm**2 * (R_EMITTER + R_SENSE)) * (RTH_JC + PAD_KW)
    case = sink + heat * PAD_KW
    allowed = (TJ_MAX - case) / RTH_JC
    before_trim = MAX_MV * (ref_error + 0.002) + dac_offset * 1000 * V_GAIN
    esp_ma = 250
    adapter = amps + VIN_LOW / R_BASE + 5 * esp_ma / 1000 / 0.82 / VIN_LOW
    ntc_mv = 1000 * V33 * ntc_ohm(HOT_C) / (ntc_ohm(HOT_C) + R_NTC)
    track = (adapter / (0.048 * 10**0.44)) ** (1 / 0.725) * 0.0254**2 / 0.035
    e = {"R4": _ohm(R_SENSE), "R3": _ohm(R_EMITTER)}
    return [
        _calc("Highest voltage the DAC can ask for", "2.048 V x (1 + R5/R6 + R5/R7) - 3.3 V x R5/R7", {"R5": _ohm(R_TOP), "R6": _ohm(R_BOTTOM), "R7": _ohm(R_BIAS)}, top, "V", "10 V or more", ok(top >= 10)),
        _calc("The same with the worst DAC", "2.007 V x 98.75 % x gain - bias - 20 mV x gain", {"Gain": f"{V_GAIN:.4f}", "Bias": f"{V_BIAS * 1000:.1f} mV"}, top_low, "V", "10 V or more", ok(top_low >= 10)),
        _calc("Largest load current in current limit", "(1 A + 10 V / board) x (1 + errors) + offsets / (20 x R4)", {"Board": f"{BOARD_OHM:.0f} Ω", "Errors": f"{(ref_error + 0.02) * 100:.2f} %"} | e, amps, "A", "Used for all worst cases below", "pass"),
        _calc("Lowest real limit when 1 A is set", "1 A - errors - offsets / (20 x R4)", {"Errors": f"{(ref_error + 0.02) * 100:.2f} %", "Offsets": "DAC 20 mV, op amp 1.5 mV, amplifier 0.5 mV x 20"} | e, lowest / 1000, "A", "0.9 A or more. 1 A is not certain", ok(lowest >= 900),
              "A load of a full 1 A may already be in the limit"),
        _calc(f"Error of the limit at {MIN_MA} mA, the lowest setting", "(I + board) x errors + offsets / (20 x R4)", {"Offsets alone": f"{offset * 1000:.1f} mA"}, limit_error(MIN_MA), "mA", f"{promised(MIN_MA):.0f} mA (6 % + 20 mA)", ok(limit_error(MIN_MA) <= promised(MIN_MA))),
        _calc("Error of the limit at 1 A", "The same", {}, limit_error(MAX_MA), "mA", f"{promised(MAX_MA):.0f} mA (6 % + 20 mA)", ok(limit_error(MAX_MA) <= promised(MAX_MA))),
        _calc("Would a limit of 20 mA work?", "The same, at 20 mA", {}, limit_error(20), "mA", "Below 20 mA", "warn", f"No. The error is as large as the setting, so {MIN_MA} mA is the lowest that is accepted"),
        _calc("Can the firmware see that the limit is at work?", "Lowest current it reads in the limit - (94 % of the set limit - 20 mA)", {"Worst of": f"{MIN_MA} mA and 1 A"}, seen_low, "mA", "More than 0 mA", ok(seen_low > 0),
              "Between the two it says NEAR LIMIT and stops correcting the voltage"),
        _calc("Input voltage needed for 10 V at full current", "10 V + I x (R3 + R4) + 2.5 V + (R1 + R2) x I / 1000", {"I": f"{amps:.3f} A", "R1": _ohm(R_BASE), "R2": _ohm(R_STOP), "Transistor": "2.5 V, gain 1000"} | e, need, "V",
              f"{have:.2f} V: adapter at its lowest, minus 0.1 V in fuse and wires", ok(need <= have), "The transistor values are the maker's worst at 3 A, so the real need is lower"),
        _calc("Would a 12 V adapter do?", "12 V x 97 % - 0.1 V, against the voltage needed", {"Needed": f"{need:.2f} V"}, have12, "V", f"{need:.2f} V or more", "warn", "No. It ends near 7.5 V output at 1 A, so this design asks for 15 V"),
        _calc("Heat in the pass transistor, output shorted", "Vin x I - I² x (R3 + R4)", {"Vin": f"{VIN_HIGH} V", "I": f"{amps:.3f} A"} | e, heat, "W", f"{allowed:.1f} W at this case temperature: ({TJ_MAX} °C - {case:.0f} °C) / {RTH_JC} °C/W", ok(heat < allowed),
              "The 65 W of the datasheet are only for a case of 25 °C. The safe-area curve was not read"),
        _calc("Heat sink temperature, shorted for hours", "Room + P x Rth", {"Room": f"{ROOM_C} °C", "P": f"{heat:.1f} W", "Rth": f"{SINK_KW} °C/W, not confirmed"}, sink, "°C", f"Below {HOT_C} °C, where the firmware switches off", ok(sink < HOT_C, "warn") if sink >= HOT_C else "warn",
              "It fits, but the heat sink value is not confirmed by its maker. Measure it"),
        _calc("Inside the pass transistor when the firmware switches off", "Tsink + P x (junction to case + pad)", {"Tsink": f"{HOT_C} °C", "Junction to case": f"{RTH_JC} °C/W", "Pad": f"{PAD_KW} °C/W, assumed"}, HOT_C + heat * (RTH_JC + PAD_KW), "°C", f"{TJ_MAX} °C", ok(HOT_C + heat * (RTH_JC + PAD_KW) < TJ_MAX)),
        _calc("Second current limit, cold parts", "0.85 V / (R3 - 1 %)", {"R3": _ohm(R_EMITTER)}, second, "A", "Below 5 A, the transistor's limit", ok(second < 5), "Works without the ESP32 and without the op amp"),
        _calc("Second current limit, hot parts", "(0.65 V - 2 mV x 60) / (R3 + 1 %)", {"R3": _ohm(R_EMITTER)}, hot_limit, "A", f"Above {amps:.3f} A, or it would get in the way", ok(hot_limit > amps) if hot_limit <= amps else "warn",
              "Only just. It also sets in softly: the simulation holds 10 V at 1 A with these worst parts, but not at 1.05 A"),
        _calc("Inside the pass transistor on the second limit only", "Tsink + P x (junction to case + pad)", {"P": f"{second_heat:.1f} W", "Tsink": f"{HOT_C} °C"}, second_tj, "°C", f"{TJ_MAX} °C", ok(second_tj < TJ_MAX, "warn"),
              f"Over the limit. It needs a broken current loop, a hot heat sink and a cold Q2. With Q2 60 °C warmer it is {warm_tj:.0f} °C. The firmware switches off after three readings, but no test proves that this is fast enough"),
        _calc("Loss in the sense resistor", "I² x R4", {"R4": _ohm(R_SENSE), "I": f"{amps:.3f} A"}, amps**2 * R_SENSE, "W", "1 W", ok(amps**2 * R_SENSE < 0.5)),
        _calc("Loss in R3 on the second limit", "I² x R3", {"R3": _ohm(R_EMITTER), "I": f"{second:.2f} A"}, second**2 * R_EMITTER, "W", "2 W", ok(second**2 * R_EMITTER < 2)),
        _calc("Loss in R1 while the output is off", "Vin² / R1", {"Vin": f"{VIN_HIGH} V", "R1": _ohm(R_BASE)}, VIN_HIGH**2 / R_BASE, "W", "1 W", ok(VIN_HIGH**2 / R_BASE < 0.5)),
        _calc("Loss in R16 if the pass transistor shorts", "Vin² / R16", {"R16": _ohm(R_BLEED)}, VIN_HIGH**2 / R_BLEED, "W", "1 W", ok(VIN_HIGH**2 / R_BLEED < 1)),
        _calc("Current the op amp must sink", "(Vin - 1.9 V) / R1", {"R1": _ohm(R_BASE)}, (VIN_HIGH - 1.9) / R_BASE * 1000, "mA", "80 mA, its short-circuit current", ok((VIN_HIGH - 1.9) / R_BASE < 0.04), "Base at 1.9 V with the output shorted"),
        _calc("Highest input of the op amp", "2.048 V x 1.02, against its supply + 0.2 V", {"Supply": f"{VIN_LOW} V"}, DAC_REF * 1.02, "V", f"{VIN_LOW + 0.2:.2f} V", ok(DAC_REF * 1.02 < VIN_LOW), "Both inputs may also go to 0 V"),
        _calc("Sense amplifier input if the pass transistor shorts", "Vin", {"Vin": f"{VIN_HIGH} V"}, VIN_HIGH, "V", "26 V", ok(VIN_HIGH < 26)),
        _calc("Sense signal on the second limit", "20 x R4 x I", {"R4": _ohm(R_SENSE), "I": f"{second:.2f} A"}, SENSE * second, "V", f"{V33 - 0.03:.2f} V, or the ESP32 could not see it", ok(SENSE * second < V33 - 0.03)),
        _calc("ADC input if the pass transistor shorts", "Vin x R22 / (R21 + R22)", {"R21": _ohm(R_TOP), "R22": _ohm(R_BOTTOM)}, VIN_HIGH * R_BOTTOM / (R_TOP + R_BOTTOM), "V", "3.3 V", ok(VIN_HIGH * R_BOTTOM / (R_TOP + R_BOTTOM) < V33)),
        _calc("Error at 10 V before the slow correction", "10 V x (DAC 3.25 % + resistors 0.2 %) + 20 mV x gain", {"Gain": f"{V_GAIN:.4f}"}, before_trim, "mV", f"{TRIM_SHARE * MAX_MV + TRIM_MV:.0f} mV of correction, {OVER_MV} mV trip", ok(before_trim <= TRIM_SHARE * MAX_MV + TRIM_MV < OVER_MV)),
        _calc("Error at 10 V after it", "10 V x (ADC 0.15 % + resistors 0.2 %)", {}, MAX_MV * 0.0035, "mV", "100 mV (1 %)", ok(MAX_MV * 0.0035 < 100), "Drift with heat is not in this number"),
        _calc("Error of the measured current at 1 A", "1 A x (amplifier 1 % + R4 1 % + ADC 0.15 %) + 0.5 mV / R4", {"R4": _ohm(R_SENSE)}, 1000 * 0.0215 + 0.5 / R_SENSE, "mA", "30 mA (3 %)", ok(1000 * 0.0215 + 0.5 / R_SENSE < 30)),
        _calc("Load on the adapter", "I + Vin / R1 + 5 V x 0.25 A / 82 % / Vin", {"ESP32 and display": f"{esp_ma} mA, assumed, no Wi-Fi", "Vin": f"{VIN_LOW} V"}, adapter, "A", "1.66 A", ok(adapter < 1.66)),
        _calc("Fuse", "Rating / largest current", {"Rating": "2 A", "Current": f"{adapter:.2f} A"}, 2 / adapter, "times", "1.25 or more", ok(2 / adapter >= 1.25), "It may never open with this adapter, not even with + and - swapped: the adapter cuts itself at 1.8 to 2.5 A. The fuse is there for a stronger supply"),
        _calc("Heat sensor signal at the switch-off point", "3.3 V x Rntc / (Rntc + R24)", {"Rntc": f"{ntc_ohm(HOT_C):.0f} Ω", "R24": _ohm(R_NTC)}, ntc_mv, "mV", "100 to 3150 mV, outside that it counts as broken", ok(100 < ntc_mv < 3150)),
        _calc("Track width for the load current", "IPC-2221, 10 °C warmer, 35 µm copper outside", {"I": f"{adapter:.2f} A"}, track, "mm", f"{POWER_MM} mm is used", ok(track < POWER_MM)),
    ]


POWER_MM = 0.8


# --- simulation ---

MODELS = """.model dpass1 NPN(IS=1e-13 BF=80 VAF=100 IKF=0.5 CJE=200p CJC=60p TF={tf1} TR=200n)
.model dpass2 NPN(IS=2e-12 BF=60 VAF=100 IKF=5 RB=1 RE=0.03 RC=0.1 CJE=800p CJC=200p TF={tf2} TR=500n)
.subckt tip122 c b e
Q1 c b m dpass1
Q2 c m e dpass2
R1 b m 7k
R2 m e 70
.ends
.model schottky D(IS=1e-7 N=1.34 RS=1 CJO=10p BV=30)
.model diode D(IS=7e-9 N=1.8 RS=0.03 CJO=15p BV=1000)
.model npn NPN(IS=7e-15 BF=200 VAF=74 CJE=4.5p CJC=3.6p TF=300p TR=240n)
.model npnhot NPN(IS=1.25e-11 BF=200 VAF=74)
.model pnp PNP(IS=1.4e-14 BF=180 VAF=19 CJE=8p CJC=9.7p TF=180p TR=42n)
.model onoff SW(RON=1m ROFF=1meg VT=0.5 VH=0.1)
.subckt opamp inp inn vp out
B1 0 x I=max(min(69.1u*(v(inp)-v(inn)),45u),-45u)+1m*max(0.02-v(out),0)-1m*max(v(out)-v(vp)+0.05,0)
C1 x 0 10p
R1 x 0 1e10
B2 y 0 V=v(x)
R2 y out 575
.ends
.subckt ina180 inp inn vs out
B1 a 0 V=max(min(20*(v(inp)-v(inn)),v(vs)-0.02),0.0005)
R1 a b 1k
C1 b 0 454.7p
E1 out 0 b 0 1
.ends"""
MODEL_NOTE = ("The transistor, op amp and sense amplifier models are our own simple ones, set to the makers' numbers. They are not the makers' models, so the real circuit will differ. "
              "Every load step ran with a normal and with a three to four times slower transistor.")
_NODE = {"GND": "0", "+3V3": "v33", "+5V": "v5"}
NOT_SIMULATED = {"PS1", "D5", "U6", "U1", "S1", "U4", "U5", "J3", "J6", "TH1", "R24", "DS1", "R27", "R28", "C17", "C18", "C19"}  # they do not act on the loops. Sources stand in for what they give


def netlist(load: str, *, volts: str = "DC 1.9", amps: str = "DC 2", vin: str = "DC 15", on: str = "DC 3.3", slow: bool = False, broken: str = "", hot_limit: bool = False) -> str:
    """The drawn wiring as a SPICE circuit. `broken` is a resistor (R5 or R9) whose loop is opened to measure how stable it is.
    `hot_limit` gives the second limit its lowest point: Q2 at the maker's lowest voltage and 60 °C warmer, and R3 1 % too high."""
    def node(net: str) -> str:
        return _NODE.get(net, net.lower())

    lines = [NAME, f"VIN vin 0 {vin}", "RF1 vin vcc 0.05", f"V33 v33 0 DC {V33}", f"VVSET vset 0 {volts}", f"VISET iset 0 {amps}", f"VEN en_sw 0 {on}"]
    for c in WIRING:
        if c["ref"] in NOT_SIMULATED or c["ref"] == "F1":
            continue
        ref, p = c["ref"], {pin: node(net) for pin, net in c["pins"].items()}
        if ref == broken:
            lines += [f"LOPEN {p['1']} opened 1e6", "COPEN opened probe 1e6", "VPROBE probe 0 DC 0 AC 1"]
            p["1"] = "opened"
        match c["kind"]:
            case "resistor":
                lines.append(f"{ref} {p['1']} {p['2']} {c['ohm'] * (1 + R3_ERROR if hot_limit and ref == 'R3' else 1):g}")
            case "capacitor":
                a, b = p.values()
                lines += [f"{ref} {a} {ref.lower()}e {c['farad']:g}", f"R{ref} {ref.lower()}e {b} {c['esr']:g}"] if c["esr"] else [f"{ref} {a} {b} {c['farad']:g}"]
            case "diode":
                lines.append(f"{ref} {p['A']} {p['K']} {c['part']}")
            case "transistor":
                lines.append(f"X{ref} {p['C']} {p['B']} {p['E']} tip122" if c["part"] == "pass" else f"{ref} {p['C']} {p['B']} {p['E']} {'npnhot' if hot_limit and ref == 'Q2' else c['part']}")
            case "opamp":
                lines += [f"X{ref}{x} {p[f'IN{x}+']} {p[f'IN{x}-']} {p['V+']} {p[f'OUT{x}']} opamp" for x in "AB"]
            case "amplifier":
                lines.append(f"X{ref} {p['IN+']} {p['IN-']} {p['VS']} {p['OUT']} ina180")
            case other:
                raise AgentError(f"{ref}: no SPICE model for {other}")
    lines += ["RWIRE out term 0.01", "VM term load DC 0", "BHEAT heat 0 V=(v(vcc)-v(e1))*i(vm)", "RHEAT heat 0 1meg", load, *MODELS.format(tf1="60n" if slow else "20n", tf2="160n" if slow else "40n").split("\n")]
    return "\n".join(lines) + "\n"


def _measure(name: str, kind: str, signal: str, low: float, high: float, expected: str, **more) -> dict:
    return {"measure": {"name": name, "kind": kind, "signal": signal} | more, "low": low, "high": high, "expected": expected}


def simulations() -> list[dict]:
    """Each circuit, how to run it, and what the formulas and the requirements say must come out."""
    ten, one, limit = f"DC {vset(10):.6f}", f"DC {vset(1):.6f}", f"DC {iset(1, 10):.6f}"
    most = 1 + 10 / BOARD_OHM  # the limit is set for 10 V. With a short the board takes nothing, so the load gets that share too
    V, A = "v(out)", "i(vm)"

    def near(value: float, percent: float) -> dict:
        return {"low": value * (1 - percent / 100), "high": value * (1 + percent / 100)}

    def tran(stop: float, step: float) -> dict:
        return {"kind": "tran", "step": step, "stop": stop, "start": 0, "max_step": step}

    runs = [
        {"id": "load", "name": "Voltage from no load to full load", "netlist": netlist("ILOAD load 0 DC 0", volts=ten, amps=limit), "analysis": {"kind": "dc", "source": "ILOAD", "start": 0, "stop": 0.98, "step": 0.02},
         "measures": [_measure("Lowest voltage", "min", V, **near(10, 0.2), expected="10 V from the formula"), _measure("Highest voltage", "max", V, **near(10, 0.2), expected="10 V from the formula"),
                      _measure("Change from no load to 0.98 A", "pp", V, 0, 0.02, "20 mV at most")]},
        {"id": "line", "name": "Voltage while the adapter goes from 14.55 to 15.45 V", "netlist": netlist("RLOAD load 0 11", volts=ten, amps=limit), "analysis": {"kind": "dc", "source": "VIN", "start": VIN_LOW, "stop": VIN_HIGH, "step": 0.05},
         "measures": [_measure("Voltage at the lowest input", "at", V, **near(10, 0.2), expected="10 V from the formula", at=VIN_LOW), _measure("Change over the whole range", "pp", V, 0, 0.02, "20 mV at most"),
                      _measure("Heat in the transistor at the highest input", "at", "v(heat)", **near((VIN_HIGH - 10 - (R_EMITTER + R_SENSE) * most) * 10 / 11, 3), expected="(Vin - 10 V - I x 0.552 Ω) x I", at=VIN_HIGH)]},
        {"id": "limit", "name": "Current limit at 1 A, output pulled from 9.5 V down to a short", "netlist": netlist("VLOAD load 0 DC 9.5", volts=ten, amps=limit, vin=f"DC {VIN_HIGH}"), "analysis": {"kind": "dc", "source": "VLOAD", "start": 0, "stop": 9.5, "step": 0.1},
         "measures": [_measure("Current at 9.5 V", "at", A, **near(most - 9.5 / BOARD_OHM, 1), expected=f"{most - 9.5 / BOARD_OHM:.3f} A from the formula", at=9.5), _measure("Current with a short", "at", A, **near(most, 1), expected=f"{most:.3f} A from the formula", at=0),
                      _measure("Most heat in the transistor", "max", "v(heat)", **near(VIN_HIGH * most - most**2 * (R_EMITTER + R_SENSE), 3), expected="Vin x I - I² x 0.552 Ω")]},
        {"id": "second", "name": "Second limit, with the current loop out of action", "netlist": netlist("VLOAD load 0 DC 5", volts=ten, amps="DC 3.3", vin=f"DC {VIN_HIGH}"), "analysis": {"kind": "dc", "source": "VLOAD", "start": 0, "stop": 5, "step": 0.1},
         "measures": [_measure("Current with a short", "at", A, 0.65 / R_EMITTER, 0.85 / R_EMITTER, "(0.65 to 0.85 V) / R3", at=0)]},
        {"id": "hot", "name": "Full load while the second limit is hot and at its lowest", "netlist": netlist("ILOAD load 0 DC 0", volts=ten, amps="DC 2", vin=f"DC {VIN_LOW}", hot_limit=True), "analysis": {"kind": "dc", "source": "ILOAD", "start": 0, "stop": 1, "step": 0.02},
         "measures": [_measure("Voltage at 1 A", "at", V, **near(10, 0.2), expected="10 V, so the second limit is not in the way", at=1)]},
        {"id": "off", "name": "Output before and while it is switched on", "netlist": netlist("RLOAD load 0 1meg", volts=f"PWL(0 0 6m 0 16m {vset(10):.6f})", amps=limit, on="PWL(0 0 5m 0 5.001m 3.3)", vin="PWL(0 0 3m 15)"), "analysis": tran(20e-3, 2e-6),
         "measures": [_measure("Highest while the adapter is plugged in", "max", V, -0.05, 0.05, "50 mV at most", to=5e-3), _measure("Jump at the on signal", "max", V, 0, 0.5, "0.5 V at most", to=6e-3, **{"from": 5e-3}),
                      _measure("Highest during and after the ramp", "max", V, 9.9, 10.1, "10 V, no more than 1 % over"), _measure("At the end", "at", V, **near(10, 0.5), expected="10 V from the formula", at=19.9e-3)]},
        {"id": "short", "name": "Short circuit for 3 ms, then open again", "netlist": netlist("RLOAD load 0 20\nSSHORT load 0 g 0 onoff\nVG g 0 PULSE(0 1 2m 1u 1u 3m 50m)", volts=ten, amps=limit), "analysis": tran(9e-3, 1e-6),
         "measures": [_measure("Current 0.1 ms after the short", "max", A, 0.9, 1.15, "Below 1.15 A", to=5e-3, **{"from": 2.1e-3}), _measure("Current at the end of the short", "at", A, **near(most, 2), expected=f"{most:.3f} A from the formula", at=4.9e-3),
                      _measure("Highest voltage after it", "max", V, 9, 10.5, "No more than 5 % over", to=9e-3, **{"from": 5e-3}),
                      _measure("Ripple of the limited current", "pp", A, 0, 0.02, "20 mA at most, so no oscillation", to=4.9e-3, **{"from": 4.7e-3})]},
        {"id": "short_low", "name": "The same at 1 V, where a jump would hurt more", "netlist": netlist("RLOAD load 0 20\nSSHORT load 0 g 0 onoff\nVG g 0 PULSE(0 1 2m 1u 1u 3m 50m)", volts=one, amps=limit), "analysis": tran(9e-3, 1e-6),
         "measures": [_measure("Highest voltage after it", "max", V, 0.9, 1.5, "0.5 V over at most", to=9e-3, **{"from": 5e-3})]},
    ]
    for slow in (False, True):
        runs.append({"id": f"step{'_slow' * slow}", "name": f"Load step between 0.1 and 0.9 A at 10 V{', slow transistor' * slow}", "netlist": netlist("RLOAD load 0 100\nSSTEP load stepped g 0 onoff\nRSTEP stepped 0 12.5\nVG g 0 PULSE(0 1 2m 1u 1u 3m 50m)", volts=ten, amps=limit, slow=slow),
                     "analysis": tran(8e-3, 1e-6), "measures": [
                         _measure("Lowest when the load comes", "min", V, 9.5, 10.05, "No more than 5 % under", to=5e-3, **{"from": 2e-3}), _measure("2 ms later", "at", V, **near(10, 1), expected="10 V within 1 %", at=4e-3),
                         _measure("Highest when the load goes", "max", V, 9.95, 10.5, "No more than 5 % over", to=8e-3, **{"from": 5e-3}),
                         _measure("Ripple with a steady load", "pp", V, 0, 0.005, "5 mV at most, so no oscillation", to=1.99e-3, **{"from": 1.9e-3})]})
    ac = {"kind": "ac", "sweep": "dec", "points": 60, "start": 10, "stop": 1e7}
    for id, name, load, broken, signal in (("margin_full", "Voltage loop with full load", "RLOAD load 0 11", "R5", V), ("margin_none", "Voltage loop with no load", "RLOAD load 0 1meg", "R5", V),
                                           ("margin_big", "Voltage loop with 1000 µF at the output", "RLOAD load 0 1meg\nCLOAD load big 1000u\nRBIG big 0 0.03", "R5", V), ("margin_short", "Current loop with a short", "RLOAD load 0 0.02", "R9", "v(imon)")):
        runs.append({"id": id, "name": f"{name}: how far from oscillating", "netlist": netlist(load, volts=ten, amps=limit, broken=broken), "analysis": ac, "margin": signal,
                     "measures": [_measure("Highest gain", "max", signal, 0, 1e9, "Not judged")]})  # a signal is only recorded when something measures it
    return runs


def loop_margins(waveforms: dict, signal: str) -> tuple[float, float, float]:
    """Crossover in Hz, phase margin in degrees and gain margin in dB. The gain margin is what is left at the end when the phase never gets there."""
    x = waveforms["x"]["values"]
    y = next(s for s in waveforms["y"] if s["name"] == signal)
    db, phase = y["values"], y["phase"]
    cross = next((i for i in range(1, len(x)) if db[i - 1] > 0 >= db[i]), None)
    if cross is None:
        raise AgentError("The loop never crosses 0 dB, so it has no margin to read")
    end = next((i for i in range(cross, len(x)) if phase[i - 1] > 0 >= phase[i] and phase[i - 1] - phase[i] < 180), len(x) - 1)
    return x[cross], phase[cross], -db[end]


def judge(run: dict, result: dict) -> list[dict]:
    """The measured values against the limits of the run."""
    if result["status"] != "ran":
        raise AgentError(result["detail"] or f"The simulation {result['status']}")
    if "margin" in run:
        hertz, phase, gain = loop_margins(result["waveforms"], run["margin"])
        rows = [("Phase margin", phase, "°", 45, 180, "45° or more"), ("Gain margin", gain, "dB", 10, 1000, "10 dB or more"), ("Speed of the loop", hertz, "Hz", 100, 1e6, "100 Hz or more")]
        return [{"name": n, "value": round(v, 4), "unit": u, "expected": e, "passed": low <= v <= high} for n, v, u, low, high, e in rows]
    values = {m["name"]: m for m in result["measurements"]}
    rows = []
    for m in run["measures"]:
        got = values[m["measure"]["name"]]
        value = got["value"]
        rows.append({"name": got["name"], "value": value, "unit": "W" if m["measure"]["signal"] == "v(heat)" else got["unit"], "expected": m["expected"], "passed": value is not None and m["low"] <= value <= m["high"]})
    return rows


# --- firmware ---

def config_h() -> str:
    pins = {net: pin.removeprefix("GPIO") for pin, net in next(c for c in WIRING if c["ref"] == "U1")["pins"].items()}
    values = {
        "PIN_SDA": pins["SDA"], "PIN_SCL": pins["SCL"], "PIN_ENABLE": pins["EN"], "PIN_SWITCH": pins["EN_SW"], "PIN_RX": pins["RX"], "PIN_TX": pins["TX"],
        "DAC_ADDRESS": "0x60", "ADC_ADDRESS": "0x48", "OLED_ADDRESS": "0x3C",
        "MIN_MV": MIN_MV, "MAX_MV": MAX_MV, "MIN_MA": MIN_MA, "MAX_MA": MAX_MA,
        "V_GAIN": f"{V_GAIN:.6f}f", "V_BIAS_MV": f"{V_BIAS * 1000:.3f}f", "I_GAIN": f"{I_GAIN:.6f}f", "I_BIAS_MV": f"{I_BIAS * 1000:.3f}f",
        "SENSE_MV_PER_MA": f"{SENSE:.4f}f", "BLEED_OHM": f"{BOARD_OHM:.2f}f", "V_DIVIDER": f"{1 + R_TOP / R_BOTTOM:.4f}f", "IN_DIVIDER": f"{1 + R_IN_TOP / R_IN_BOTTOM:.4f}f",
        "NTC_SERIES_OHM": f"{R_NTC:.1f}f", "NTC_BETA": f"{NTC_BETA:.1f}f", "HOT_C": f"{HOT_C:.1f}f", "COOL_C": f"{COOL_C:.1f}f", "IN_LOW_MV": "13500.0f", "IN_HIGH_MV": "16000.0f",
        "OVER_MA": f"{OVER_MA:.1f}f", "OVER_MV": f"{OVER_MV:.1f}f", "FOREIGN_MV": "300.0f", "RAMP_MV_PER_MS": "20.0f", "TRIM_SHARE": f"{TRIM_SHARE}f", "TRIM_MV": f"{TRIM_MV:.1f}f", "LIMIT_SHARE": f"{LIMIT_SHARE}f", "LIMIT_MA": f"{LIMIT_MA:.1f}f"}
    return "// Made by Dagsmith from the wiring of the power supply. Do not edit: change power_supply.py instead.\n#pragma once\n" + "".join(f"#define {k} {v}\n" for k, v in values.items())


def _write_sources(folder: Path) -> None:
    for name in SOURCES:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text((BASE / name).read_text("utf-8"), "utf-8", newline="\n")
    (folder / "include/config.h").write_text(config_h(), "utf-8", newline="\n")
    (folder / "platformio.ini").write_text(firmware.platformio_ini(False), "utf-8", newline="\n")


def logic_tests(tool: Callable[..., ToolResult]) -> list[dict]:
    with tempfile.TemporaryDirectory(prefix="dagsmith-test-") as temp:
        folder, exe = Path(temp), Path(temp) / "test_control.exe"
        _write_sources(folder)
        built = tool("Compile power supply logic tests", TOOLS_PY, ["-m", "ziglang", "c++", "-std=c++17", "-O1", str(folder / "test/test_control.cpp"), "-o", str(exe)], SafetyClass.BUILD_OPERATION, 600)
        if not built.ok:
            raise AgentError(f"The logic tests did not compile: {built.output[-500:]}")
        ran = tool("Run power supply logic tests", exe, [], SafetyClass.SOFTWARE_EXECUTION, 60)
    tests = [{"name": name, "passed": word == "PASS"} for word, name in re.findall(r"(?m)^(PASS|FAIL) (.+?)\r?$", ran.output)]
    if not tests or (all(t["passed"] for t in tests) and not (ran.ok and "RESULT OK" in ran.output)):
        raise AgentError(f"The logic tests did not finish: {ran.output[-300:] or 'no result'}")
    return tests


def compile_firmware(tool: Callable[..., ToolResult]) -> dict:
    folder = config.DATA / "reference" / "firmware"
    with firmware._building:
        if folder.exists():
            shutil.rmtree(folder)  # an old file must never pass for this build
        _write_sources(folder)
        built = tool("PlatformIO build of the power supply", TOOLS_PY, ["-I", "-m", "platformio", "run"], SafetyClass.BUILD_OPERATION, 1800, cwd=folder,
                     env={"PLATFORMIO_BUILD_CACHE_DIR": str(config.DATA / "pio-cache"), "PLATFORMIO_SETTING_ENABLE_TELEMETRY": "no"})
        image = folder / ".pio/build/esp32dev/firmware.bin"
        if not built.ok or not image.is_file():
            raise AgentError(f"The firmware did not compile: {'it took too long' if built.timed_out else built.output[-500:]}")
        size = image.stat().st_size
    sizes = {name.lower(): {"used": int(used), "of": int(of)} for name, used, of in re.findall(r"(RAM|Flash):.*?used (\d+) bytes from (\d+)", built.output)}
    return {"bytes": size, "board": "esp32dev", "platform": firmware.PLATFORM, **sizes}


# --- board, shopping list, papers ---

# Pads that carry a few milliamperes on nets that also carry the load current.
_THIN = {"VCC": ["U2 8", "C16 1", "R1 1", "R13 1", "R25 1"], "E1": ["Q2 2"], "SP": ["Q2 1", "U3 3"], "OUT": ["U3 4", "R5 1", "R21 1", "R16 1"],
         "GND": ["U2 4", "U3 2", "U4 4", "U4 10", "U5 1", "U5 3"], "+3V3": ["U3 5", "U4 1", "U5 8"]}
# x and y of pad 1 (or of the middle of a chip) in mm, and the turn. The power path was set by hand, the rest was moved by a search for short wires, then checked by KiCad.
_SPOTS = {
    "J1": [14, 26, 0], "F1": [20, 26, 0], "Q1": [30, 106, 180], "J7": [90, 4.5, 0], "J8": [115.4, 4.5, 0], "J5": [126, 14, 0], "J6": [126, 36, 0],
    "J2": [76, 5, 0], "J4": [104, 104, 0], "J3": [7, 60, 270], "D5": [48.26, 35.306, 270], "C1": [48.26, 25.908, 0], "U6": [77.216, 58.674, 0], "R1": [53.848, 58.928, 270],
    "R2": [35.814, 96.012, 270], "R3": [27.686, 94.234, 90], "R4": [30.734, 69.088, 0], "Q2": [27.686, 98.552, 270], "U2": [50.8, 81.28, 180], "D1": [53.594, 87.376, 270], "D2": [58.42, 85.344, 90],
    "R5": [37.846, 69.088, 270], "R6": [42.164, 94.234, 270], "R7": [22.098, 79.248, 90], "R8": [65.532, 101.854, 180], "C5": [53.086, 97.79, 90], "C6": [62.484, 92.71, 180], "U3": [29.718, 64.008, 0],
    "R9": [48.768, 65.786, 270], "R10": [44.196, 74.676, 90], "C7": [61.976, 80.518, 180], "R11": [67.31, 97.282, 180], "Q3": [48.006, 96.774, 90], "R12": [66.548, 80.264, 270], "Q4": [48.006, 89.916, 90],
    "Q5": [61.468, 74.168, 180], "R13": [70.104, 58.674, 180], "Q6": [61.976, 30.48, 270], "R14": [77.47, 29.972, 180], "R15": [78.232, 23.622, 90], "C8": [18.542, 58.674, 90], "R16": [26.416, 58.674, 90],
    "D3": [33.274, 84.074, 90], "D4": [7.112, 54.102, 90], "U4": [62.992, 66.294, 270], "U5": [66.04, 49.022, 0], "R21": [30.988, 59.182, 0], "R22": [43.434, 49.784, 180], "C12": [63.754, 44.704, 90],
    "R23": [48.768, 61.976, 90], "C13": [60.452, 50.546, 180], "R24": [67.564, 68.834, 0], "R25": [49.53, 45.974, 0], "R26": [71.882, 49.022, 0], "R27": [68.072, 24.384, 90], "R28": [85.09, 23.876, 90],
    "C16": [44.196, 83.312, 90], "C17": [25.146, 64.262, 180], "C18": [67.31, 64.262, 0], "C19": [68.326, 44.704, 90]}


def board_spec() -> dict:
    """The board in the form of pcb.py. The places follow the current: jack, fuse, pass transistor, sense resistor, output on the left, the loops in the middle, the ESP32 on the right."""
    parts = []
    for c in WIRING:
        if c["ref"] == "U1":
            for ref, row in (("J7", _ROW_LEFT), ("J8", _ROW_RIGHT)):
                parts.append({"ref": ref, "value": "Socket for one side of the ESP32-DevKitC V4", "footprint": _SOCKET, "pads": {str(i): c["pins"][pin] for i, pin in enumerate(row, 1) if pin in c["pins"]}, "at": _SPOTS[ref]})
            continue
        ref = c["board"] or c["ref"]
        value = f"Connector for: {c['name']}" if c["board"] else c["name"]
        parts.append({"ref": ref, "value": value, "footprint": c["footprint"], "pads": {pad: c["pins"][pin] for pin, pad in c["pads"].items()}, "at": _SPOTS[ref]})
    why = "Load current, about 1.4 A at most. More than twice the width that IPC-2221 asks for"
    return {"name": NAME, "width_mm": 130, "height_mm": 110, "clearance_mm": 0.15, "parts": parts,
            "nets": {net: {"width_mm": POWER_MM, "why": why, "thin": _THIN.get(net, [])} for net in ("VJACK", "VCC", "E1", "SP", "OUT", "GND")}
            | {"+5V": {"width_mm": 0.5, "why": "ESP32 supply, 0.5 A at most"}, "+3V3": {"width_mm": 0.3, "why": "Chips, display and pull-ups, well under 0.1 A", "thin": _THIN["+3V3"]}},
            "notes": ["Q1 needs a heat sink of 2.15 °C/W or less at the bottom edge of the board, with an insulating pad: its metal back carries +15 V. That back is about 0.8 mm inside the edge, so the heat sink needs a spacer or a cut in the board.",
                      "Tracks of the load current are 0.8 mm wide all the way. Only the branches to pads that carry a few milliamperes are 0.2 mm: " + ", ".join(pad for pads in _THIN.values() for pad in pads) + ".",
                      "Join R5, R21 and the sense pins of U3 straight at the pads of R4. The router does not know this, so check it by eye.",
                      "C16 to C19 must sit next to U2, U3, U4 and U5. Check it by eye.",
                      "The antenna end of the ESP32 board is at the top edge. Its USB plug stands over the parts below it, so check that the plug fits.",
                      "Two parts have legs only 0.5 mm apart, U4 and U5. They need fine soldering.", "Check the jack, the display pins and the BAT54 pins against the parts you bought."]}


def bom() -> list[dict]:
    rows: dict[tuple, dict] = {}
    makers = {p["id"]: p["name"] for p in PARTS}
    for c in WIRING:
        name = makers.get(c["part"], c["name"])
        rows.setdefault((name, c["footprint"] if not c["board"] else ""), {"refs": [], "name": name, "count": 0})
        row = rows[(name, c["footprint"] if not c["board"] else "")]
        row["refs"].append(c["ref"])
        row["count"] += 1
    extra = [("Heat sink", makers["heatsink"]), ("Insulating kit", "Insulating pad and bushing for TO-220"), ("Sockets", "Two 19-pin sockets, 2.54 mm, for the ESP32 board"), ("Serial", "Isolated USB serial adapter, 3.3 V")]
    return [*rows.values(), *({"refs": [ref], "name": name, "count": 1} for ref, name in extra)]


REQUIREMENTS = [
    {"id": "R1", "text": "No mains wiring. The input is a certified, isolated 15 V adapter", "acceptance": "The adapter's maker states isolation and EN 62368-1", "checks": ["wiring"]},
    {"id": "R2", "text": "Output from 0.5 to 10 V", "acceptance": "10 V with the worst DAC, and within 1 % after the slow correction. That works below 94 % of the set current minus 20 mA", "checks": ["calculations", "load", "hot"]},
    {"id": "R3", "text": "0.9 A with any parts, and up to 1 A with usual ones. Current limit from 100 mA to 1 A", "acceptance": "The real limit is within 6 % + 20 mA of the set one, until you measure your own board", "checks": ["calculations", "limit"]},
    {"id": "R4", "text": "Steady voltage", "acceptance": "20 mV at most between no load and 0.98 A, and between 14.55 and 15.45 V input", "checks": ["load", "line"]},
    {"id": "R5", "text": "No dangerous peaks and no oscillation", "acceptance": "5 % at most at a load step of 0.8 A, phase margin of 45° or more", "checks": ["step", "step_slow", "margin_full", "margin_none", "margin_big", "margin_short"]},
    {"id": "R6", "text": "Off at the start and after every fault", "acceptance": "Never on again without CLEAR and ON", "checks": ["off", "logic"]},
    {"id": "R7", "text": "Survives a short circuit", "acceptance": "Transistor below 150 °C inside, second limit without software", "checks": ["calculations", "limit", "second", "short", "short_low"]},
    {"id": "R8", "text": "A bad command changes nothing", "acceptance": "Refused as a whole, never read as a near value", "checks": ["logic"]},
    {"id": "R9", "text": "The program fits the ESP32", "acceptance": "It compiles, and flash and memory are not full", "checks": ["firmware"]},
    {"id": "R10", "text": "Only for loads that give no voltage themselves", "acceptance": "Never a battery or another supply on the output. The circuit does not protect against it, so this is a rule for the person", "checks": []},
]
BLOCKS = {
    "blocks": [{"id": "adapter", "name": "15 V adapter", "parts": ["PS1"]}, {"id": "input", "name": "Fuse and spike guard", "parts": ["F1", "D5", "C1"]}, {"id": "pass", "name": "Pass transistor", "parts": ["Q1", "R1", "R2", "R3", "Q2"]},
               {"id": "sense", "name": "Current sense", "parts": ["R4", "U3"]}, {"id": "loops", "name": "Voltage and current loops", "parts": ["U2", "D1", "D2", "Q3", "Q4"]}, {"id": "clamp", "name": "Off clamp and hand switch", "parts": ["Q5", "Q6", "S1"]},
               {"id": "output", "name": "Output", "parts": ["C8", "R16", "D3", "D4", "J3"]}, {"id": "buck", "name": "5 V supply", "parts": ["U6"]}, {"id": "controller", "name": "ESP32", "parts": ["U1"]},
               {"id": "dac", "name": "DAC", "parts": ["U4"]}, {"id": "adc", "name": "ADC", "parts": ["U5", "TH1"]}, {"id": "display", "name": "Display", "parts": ["DS1"]}],
    "links": [["adapter", "input", "15 V"], ["input", "pass", "15 V"], ["pass", "sense", "0 to 1 A"], ["sense", "output", "0.5 to 10 V"], ["sense", "loops", "1.64 V for each A"], ["output", "loops", "Voltage"], ["loops", "pass", "Base"], ["clamp", "pass", "Off"],
              ["input", "buck", "15 V"], ["buck", "controller", "5 V"], ["controller", "dac", "I2C"], ["dac", "loops", "Two set points"], ["controller", "clamp", "On"], ["output", "adc", "Voltage"], ["sense", "adc", "Current"], ["adc", "controller", "I2C"], ["controller", "display", "I2C"]]}
BENCH = [
    ("No power. Measure from the metal back of Q1 to the heat sink, and from the output + to -", "Q1 is insulated from the sink. The output is about 460 Ω, not a short"),
    ("ESP32 board out of its sockets. Load the firmware over USB, then unplug USB before you put the board back", "Never two supplies at the same time"),
    ("Use a lab supply at 15 V with a limit of 100 mA instead of the adapter. Hand switch off", "Below 100 mA, output below 50 mV, 5 V and 3.3 V are right"),
    ("Hand switch on, no load. Send V 5000, I 100, ON", "Slow rise to 5 V, no jump. The display agrees with your meter within 1 %"),
    ("Send OFF. Then ON, and open the hand switch. Close it again", "Off both times, and it stays off until you send ON"),
    ("Raise the lab supply's limit to 1.5 A. Send I 200 and connect a dummy load of 10 Ω, 5 W or more", "The current stays near 200 mA, and the display says LIMIT. Within 32 mA of 200 mA is right"),
    ("Check the limit: a multimeter on its 10 A range across the output, at I 100, 500 and 1000. Write the three real currents down", "Within 6 % + 20 mA of the set value. Count your own difference in when you set a limit"),
    ("Dummy load at 10 V, from 0.1 to 0.9 A. Write the voltage down", "Less than 50 mV of change. The simulation says less, but real wires have resistance"),
    ("Oscilloscope at the output. Switch 0.8 A on and off", "Within 9.5 and 10.5 V, and no ringing that goes on"),
    ("Short the output at I 100, then at I 1000. Measure the heat sink after 1, 5 and 30 minutes", "Below 75 °C, or the display says FAULT HOT and the output is off"),
    ("Warm the heat sensor with a hair dryer, and pull its plug once while the output is on", "Off each time. Nothing starts again until CLEAR and ON"),
    ("Never put a battery or another supply on the output, also not for a test", "Swapped, it sends a large current through D4 and can destroy U3. The right way round, it feeds the board through D3"),
    ("Only now use the 15 V adapter, and repeat the load, oscilloscope and short-circuit tests", "The same results"),
]
SAFETY = {
    "needs_a_qualified_person": ["Anything on the mains side. Never open the adapter and never replace it with a bare mains transformer or an open supply.",
                                 "The first power-on, and every bench test below, with someone who knows how to work on power electronics."],
    "danger": ["If the pass transistor Q1 shorts, the full 15 V reaches the output, whatever is set. OFF, the hand switch and the firmware cannot stop it. Pull the adapter plug.",
               "Never power something that 15 V would destroy or make dangerous."],
    "risks": [{"risk": "The pass transistor shorts", "effect": "15 V on the output, also when it is off", "measure": "After about a second the firmware says VOLTAGE WHILE OFF and PULL ADAPTER PLUG NOW. It cannot tell a dead transistor from an outside source, and it cannot stop either"},
              {"risk": "Heat", "effect": "The heat sink may reach 75 °C, which burns skin", "measure": "Put a guard over it. The output switches off at 75 °C"},
              {"risk": "The back of Q1 carries +15 V", "effect": "A short through the heat sink", "measure": "Insulating pad and bushing, measured before the first power-on"},
              {"risk": "USB joins the output - to the computer's ground", "effect": "Currents through the computer", "measure": "Isolated serial adapter at J6. Load firmware only with the ESP32 out of its sockets"},
              {"risk": "A battery or another supply on the output", "effect": "Swapped, nothing limits its current through D4, and U3 gets about -0.8 V where its maker allows -0.3 V. The right way round, it feeds the whole board through D3 when the adapter is unplugged, and nothing ends a charge", "measure": "Never connect one. D3 and D4 only take small kicks"},
              {"risk": "+ and - swapped at the input", "effect": "D5 carries what the adapter gives. The adapter cuts itself at 1.8 to 2.5 A and tries again, and the 2 A fuse may never open", "measure": "Pull the plug at once. Measure the plug before the first use. Whether D5 survives this for long is not known"},
              {"risk": "The ESP32 hangs", "effect": "It no longer watches the heat", "measure": "The analog limits still work, and a watchdog restarts the board with the output off"}]}
NOT_COVERED = ["Nobody has built or measured it. Simulated is not tested on a bench.", MODEL_NOTE, "The steady safe area of the TIP122 at 15 V was not read from its curve.",
               "The heat sink value is not confirmed by its maker, and the pad's 1 °C/W is an assumption.", "Radio noise (EMC), noise at the output and drift with heat were not checked.",
               "KiCad's rule check only sees most chips here as plain pins, so it finds loose wires but not a wrong chip.", "In the first 0.1 ms of a short, C8 empties into it, so the current is far above the limit. No value is given for that peak.", "Resistance of tracks, plugs and wires is not in the simulation, apart from 10 mΩ at the output."]


def design() -> dict:
    """Everything that is known without running a program."""
    return {"name": NAME, "summary": SUMMARY, "requirements": REQUIREMENTS, "blocks": BLOCKS, "parts": PARTS, "circuit": circuit(), "calculations": calculations(), "wiring_rules": wiring_rules(),
            "simulations": [{"id": s["id"], "name": s["name"], "netlist": s["netlist"], "analysis": s["analysis"]} for s in simulations()], "board_spec": board_spec(), "bom": bom(),
            "bench": [{"step": a, "expect": b, "status": "not_run"} for a, b in BENCH], "safety": SAFETY, "not_covered": NOT_COVERED}


# --- the real checks ---

def _check_logic(tool):
    tests = logic_tests(tool)
    good = sum(t["passed"] for t in tests)
    return good == len(tests), f"{good} of {len(tests)} tests passed on this computer, not on an ESP32", {"tests": tests}


def _check_firmware(tool):
    made = compile_firmware(tool)
    return True, f"{made['bytes']} bytes. It was compiled, not loaded on a board", {"firmware": made}


def checks() -> list[tuple[str, str, str, Callable | None]]:
    """(id, name, the word for a good result, the check). KiCad's rule check only reads the drawing, so it counts as calculated."""
    return [("calculations", "Calculations", "calculated", lambda tool: reference.fits(calculations())), ("wiring", "Wiring rules", "calculated", lambda tool: reference.holds(wiring_rules())), ("kicad", "KiCad electrical rule check", "calculated", reference.kicad_check(circuit())),
            *((s["id"], s["name"], "simulated", reference.simulation_check(s, judge)) for s in simulations()),
            ("logic", "Firmware logic tests", "logic_tested", _check_logic), ("firmware", "Firmware build for the ESP32", "compiled", _check_firmware),
            ("board", "Circuit board", "not_run", None), ("bench", "Bench test by a person", "not_run", None)]
