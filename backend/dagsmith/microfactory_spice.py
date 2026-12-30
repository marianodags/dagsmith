"""The Microfactory's circuits in ngspice, made from WIRING and judged against formulas that use the numbers of the design.

`simulations()` has the form that power_supply.judge reads. A changed part changes the netlist but not the formula, so a mistake shows.
A run that fails shows where the design does not hold yet. Do not widen its limit, change the part.
Makers' numbers are from microfactory_rules.PARTS.
"""
import cmath
import math

from . import microfactory, twin
from .base import AgentError
from .microfactory_circuit import (
    BEAMS, C_MOTOR, C_SERVO, FUSE_A, R_BLEED, R_BOTTOM, R_DARK, R_ENC_BOTTOM, R_ENC_TOP, R_HEAD, R_ILIM, R_LED, R_RAIL_BOTTOM, R_RAIL_TOP, R_SUP_BOTTOM, R_SUP_TOP, STOP_SETTLE_MS, V5, V33, VIN, WIRING)
from .power_supply import _measure

# --- limits ---

C_FILTER = 100e-9  # the design value, so that a wrong or missing one is noticed
PIN_MAX = V33 + 0.3  # the ESP32 allows its supply + 0.3 V
LOGIC_HIGH, LOGIC_LOW = 0.75 * V33, 0.25 * V33
ADC_TOP = 2.45  # over this the ESP32 does not measure well
VGS_MAX = 25  # FDS4435BZ
UVLO = 6.1  # DRV8871: typical when falling, back again about 0.2 V higher
V_CLAMP, V_BREAK = 24.4, 17.6  # SMBJ15A: at most 24.4 V at 24.6 A, breakdown 16.7 to 18.5 V
V_ADAPTER = 16.2  # a faulty adapter may go this high before it switches itself off


# --- assumed or generic ---

LED_V, SAT, SAT_MAX, PHOTO, PHOTO_WEAK = 1.3, 0.2, 0.4, 1e-3, 0.24e-3  # light current with 20 mA in the lamp: typical at 3 and at 6 inches
SOFT = 1  # ohm, so the phototransistor's switch has no hard edge
R_ADAPTER, R_FUSE, R_CONTACT, ESR = 0.1, 0.05, 0.02, 0.1
VTO, KP = 2.5, 6.667  # 20 mohm at 10 V, the most that the FDS4435BZ may have
ZENER = 15
SCHOTTKY_IS, SCHOTTKY_N = 1.45e-8, 1.05  # 0.24 V at 0.1 mA, the most that a BAT85 may drop
BOARD_A = 0.02  # what the ESP32 board takes from its own 3.3 V
MOTOR_OHM, MOTOR_H, MOTOR_FREE = 12 / 0.9, 5e-3, 0.06  # Pololu 4885: 0.90 A blocked and 0.06 A free, at 12 V. The coil is assumed
RDS_TOP, RDS_LOW = 0.307, 0.258
EMF = VIN - MOTOR_FREE * (MOTOR_OHM + RDS_TOP + RDS_LOW)
COAST = 120 / 60 * math.pi * microfactory.ROLLER_MM / twin.ACCEL  # s from 120 turns a minute to standstill
C_INERTIA = MOTOR_FREE * COAST / EMF  # a turning mass behaves like a capacitor behind the coil
SERVO_IDLE, SERVO_MOST, SERVO_LOW = 0.005, 2.2, 4.0  # FS5106B: 2.2 A blocked, works from 4 V. What it takes at rest is assumed
BUCK_EFFICIENCY, BUCK_OHM, BUCK_H, BUCK_END = 0.85, 0.05, 1e-6, 5.4

MODEL_NOTE = ("The models are generic. The P-channel transistor is a textbook one, set to 20 mΩ at 10 V. It is not the maker's model of the FDS4435BZ. The Schottky diode is a generic one, set to the highest drop of a BAT85. The phototransistor is a switch with a voltage drop and a largest current. "
              "The motor is a resistor, a coil and a voltage that follows a simple mass. It is not a physical motor: it knows no brushes, gear play, heat or changing friction. "
              "The motor driver is an average of its fast switching. At its current limit the real one turns off for 25 µs again and again, here the average voltage falls just enough to hold the limit, so the ripple is not shown. The real circuit will differ, and nobody has built it.")
ASSUMPTIONS = [
    "The ESP32 reads 0 to 4095 evenly from 0 to 3.3 V, as the controller's limits do. The real converter is only good from 0.15 to 2.45 V, so the firmware needs its calibrated reading",
    "In the head, R_HEAD is in series with the light sensor and R_DARK across it, as the part's name says",
    f"The lamp drops {LED_V} V, inside the 1.0 to 1.7 V of its datasheet. A clear beam gives {PHOTO * 1000:g} mA of light current with 20 mA in the lamp, read from the typical curve at 3 inches (76 mm). No smallest value is guaranteed",
    f"Weak phototransistor: {SAT_MAX} V, the highest saturation voltage of its datasheet, and {PHOTO_WEAK * 1000:g} mA with 20 mA in the lamp, the typical value at 6 inches",
    f"The adapter has {R_ADAPTER} Ω with its cable, the fuse {R_FUSE} Ω, the stop contact {R_CONTACT} Ω, each electrolytic capacitor {ESR} Ω",
    f"The motor has 0.90 A blocked and 0.06 A free at 12 V, from its shop. Its coil of {MOTOR_H * 1000:g} mH is assumed. Its mass fits a belt that brakes with {twin.ACCEL} mm/s², the number of the twin",
    "While the stop is pressed the controller hangs and still asks for full speed. That is the worst case, because the stop must not need a program",
    f"The converters are {BUCK_EFFICIENCY:.0%} efficient and stop under {BUCK_END} V. The servo's converter has {BUCK_OHM} Ω and reacts like a coil of {BUCK_H * 1e6:g} µH. Its current limit, about 4 A at 12 V, is not simulated",
    f"The servo draws {SERVO_IDLE * 1000:g} mA at rest, assumed, and 2.2 A blocked, its value at 6 V. At 5 V it is less",
    f"The highest steady voltage is {V_ADAPTER} V, where the adapter switches itself off at the latest. A steady {V_CLAMP} V cannot happen with this adapter, so it is no limit here. {V_CLAMP} V is the most that the spike guard lets through, and only as a spike of about 1 ms",
    f"The 3.3 V regulator of the ESP32 board can only give current, not take it. The board's own load, assumed as {BOARD_A * 1000:g} mA, takes the 0.1 mA that the clamp diode brings. A board that draws less than 0.1 mA would let its 3.3 V rise",
    "Nobody knows if the servo's converter lets its output capacitor C6 flow back to its input. One run assumes it, through a generic diode with a small drop, with C4 and C6 20 % too big, 5.2 V on C6, and a belt with half the usual friction, the least that the motor's maker allows",
    "The maker of the encoder does not say whether its output drives 5 V itself or only has a resistor to 5 V. Both are simulated, the second with 10 kΩ",
]

MODELS = f""".model lamp D(IS=1.47e-14 N=1.8)
.model pfet PMOS(LEVEL=1 VTO={-VTO} KP={KP} W=100u L=100u)
.model zener D(IS=1e-14 BV={ZENER} IBV=5m)
.model guard D(IS=1e-12 BV={V_BREAK} IBV=1m RS=0.2)
.model body D(IS=1e-9 N=1.6)
.model schottky D(IS={SCHOTTKY_IS} N={SCHOTTKY_N})
.model uvlo SW(VT={UVLO + 0.1} VH=0.1 RON=1 ROFF=1meg)
.model onoff SW(VT=0.5 VH=0.1 RON={R_CONTACT} ROFF=100meg)
.model top SW(VT=0.5 VH=0.1 RON={RDS_TOP} ROFF=1meg)
.model low SW(VT=0.5 VH=0.1 RON={RDS_LOW} ROFF=1meg)"""


# --- netlists ---

def _node(net: str) -> str:
    return "0" if net == "GND" else net.lower().replace("+", "p").replace("-", "n")


def _at(ref: str, pin: str) -> str:
    return _node(next(c for c in WIRING if c["ref"] == ref)["pins"][pin])


def _beam(ref: str, p: dict, light: float = 1, sat: float = SAT, photo: float = PHOTO, head: float = 1, dark: float = 1) -> list[str]:
    x = ref.lower()
    return [f"D{ref} {p['A']} {x}k lamp", f"V{ref} {x}k {p['K']} DC 0", f"R{ref}H {p['V']} {x}h {R_HEAD * head:g}", f"R{ref}D {x}h {p['S']} {R_DARK * dark:g}",
            f"B{ref} {x}h {p['S']} I=max(0,min((v({x}h,{p['S']})-{sat})/{SOFT},{photo * light / 0.02:g}*v(beam)*i(v{x})))"]


def _driver(ref: str, p: dict) -> list[str]:
    """Average of the switching: the duty falls when the current reaches the limit. Under 6.1 V all four transistors open and only their diodes are left."""
    return [f"IILIM 0 {p['ILIM']} DC 1m", "VOK ok1 0 DC 1", f"SOK ok1 ok {p['VM']} 0 uvlo", "ROK ok 0 10k",
            f"BDUTY duty 0 V=max(0,min(1,(64/max(v({p['ILIM']}),1m)-i(vout))*200))", f"BOUT out 0 V=v(duty)*v({p['VM']})", f"BVM {p['VM']} 0 I=v(duty)*i(vtop)",
            "VTOP out outs DC 0", f"STOP outs {p['OUT1']} ok 0 top", f"SLOW {p['OUT2']} {p['PGND']} ok 0 low",
            f"DT1 {p['OUT1']} {p['VM']} body", f"DT2 {p['OUT2']} {p['VM']} body", f"DL1 {p['PGND']} {p['OUT1']} body", f"DL2 {p['PGND']} {p['OUT2']} body"]


def netlist(refs: str, *extra: str, swap: dict | None = None, scale: dict | None = None, beams: dict | None = None, blocked: bool = False, coil: float = MOTOR_OHM, rub: float = MOTOR_FREE) -> str:
    """The named parts of WIRING as a SPICE circuit. `swap` moves a pin to another net, for a cut or shorted wire.
    `scale` makes a resistor or capacitor differ from its value, `beams` changes a light beam, `blocked` holds the motor still, `coil` is its resistance and `rub` its friction, as a current."""
    lines, wanted = ["Microfactory"], refs.split()
    for c in WIRING:
        if (ref := c["ref"]) not in wanted:
            continue
        p = {pin: _node((swap or {}).get(f"{ref}.{pin}", net)) for pin, net in c["pins"].items()}
        match c["kind"]:
            case "resistor":
                lines.append(f"{ref} {p['1']} {p['2']} {c['ohm'] * (scale or {}).get(ref, 1):g}")
            case "capacitor":
                a, b = p.values()
                farad = c["farad"] * (scale or {}).get(ref, 1)
                lines += [f"{ref} {a} {ref.lower()}e {farad:g}", f"R{ref} {ref.lower()}e {b} {ESR}"] if "+" in p else [f"{ref} {a} {b} {farad:g}"]
            case "fuse":
                lines.append(f"R{ref} {p['1']} {p['2']} {R_FUSE}")
            case "pmos":
                lines.append(f"M{ref} {p['D']} {p['G']} {p['S']} {p['S']} pfet")
            case "zener" | "diode":
                lines.append(f"{ref} {p['A']} {p['K']} {'zener' if c['kind'] == 'zener' else 'guard'}")
            case "clamp":
                lines += [f"{ref} {p['A']} {ref.lower()}k schottky", f"V{ref} {ref.lower()}k {p['K']} DC 0"]
            case "stop":
                lines.append(f"S1 {p['11']} {p['12']} closed 0 onoff")
            case "beam":
                lines += _beam(ref, p, **(beams or {}).get(ref, {}))
            case "driver":
                lines += _driver(ref, p)
            case "motor":
                lines += [f"VOUT {p['M+']} m1a DC 0", f"RM1 m1a m1b {coil:g}", f"LM1 m1b emf {MOTOR_H:g}"]
                lines += [f"VSTILL emf {p['M-']} DC 0"] if blocked else [f"CMASS emf {p['M-']} {C_INERTIA:g}", f"BRUB emf {p['M-']} I={rub}*max(-1,min(1,v(emf,{p['M-']})/0.1))"]
            case other:
                raise AgentError(f"{ref}: no SPICE model for {other}")
    return "\n".join([*lines, *extra, *MODELS.split("\n")]) + "\n"


def _logic() -> list[str]:
    """3.3 V that can give current but not take it, with the load of the ESP32 board."""
    node = _node("+3V3")
    return [f"BREG 0 {node} I=max(0,({V33}-v({node}))*100)", f"RBOARD {node} 0 {V33 / BOARD_A:g}"]


def _buck(watts: float) -> str:
    """What the servo's converter takes from the rail behind the stop: constant power, and nothing under 5.4 V."""
    rail = _at("U3", "IN")
    return f"BU3 {rail} {_at('U3', 'G')} I={watts / BUCK_EFFICIENCY:g}/max(v({rail}),5)*max(0,min(1,(v({rail})-{BUCK_END})*10))"


# --- formulas ---

def beam_volts(clear: bool, bottom: float = R_BOTTOM, head: float = R_HEAD, dark: float = R_DARK, sat: float = SAT) -> float:
    return (V33 - sat) * bottom / (bottom + head) if clear else V33 * bottom / (bottom + head + dark)


def _counts(volts: float) -> int:
    return round(volts / V33 * 4095)


def _volts(counts: float) -> float:
    return counts * V33 / 4095


def _par(a: float, b: float) -> float:
    return a * b / (a + b)


def spike_peak(size: float, filter_s: float, fall_s: float) -> float:
    """Highest output of an RC filter when its input jumps by `size` and then falls with `fall_s`."""
    at = math.log(filter_s / fall_s) * filter_s * fall_s / (filter_s - fall_s)
    return size * fall_s / (fall_s - filter_s) * (math.exp(-at / fall_s) - math.exp(-at / filter_s))


def servo_dip(amps: float, farad: float = C_SERVO) -> float:
    """Deepest point after a current step into (R + sL) parallel to (ESR + 1/sC), from the poles of that network."""
    r, h, e, c = BUCK_OHM, BUCK_H, ESR, farad
    b, root = (r + e) * c, cmath.sqrt(((r + e) * c) ** 2 - 4 * h * c)
    s1, s2 = (-b + root) / (2 * h * c), (-b - root) / (2 * h * c)
    part = lambda s, other: (r + s * h) * (1 + s * c * e) / (h * c * s * (s - other))
    return max((amps * (r + part(s1, s2) * cmath.exp(s1 * t) + part(s2, s1) * cmath.exp(s2 * t))).real for t in (i * 1e-7 for i in range(1, 20_000)))


# --- the runs ---

def simulations() -> list[dict]:
    """Each circuit, how to run it, and what a formula or a limit says must come out."""
    low, high = map(_volts, twin.VALID)
    middle = _volts(twin.BLOCKED)
    op = {"kind": "op"}

    def near(value: float, percent: float) -> dict:
        return {"low": value - abs(value) * percent / 100, "high": value + abs(value) * percent / 100}

    def tran(stop: float, step: float) -> dict:
        return {"kind": "tran", "step": step, "stop": stop, "start": 0, "max_step": step}

    def sweep(source: str, start: float, stop: float, step: float) -> dict:
        return {"kind": "dc", "source": source, "start": start, "stop": stop, "step": step}

    def level(name: str, net: str, value: float, why: str, clear: bool, percent: float = 1, **more) -> dict:
        """Near the formula and also on the right side of the controller's limits."""
        a, b = near(value, percent).values()
        floor, top = (middle, min(high, ADC_TOP)) if clear else (low, middle)
        return _measure(name, "at", f"v({_node(net)})", max(a, floor), min(b, top), f"{value:.3f} V = {_counts(value)} of 4095 from {why}, and between {_counts(floor)} and {_counts(top)}", **more)

    # 1 to 3: light beams
    feed, light = [f"VLOGIC {_node('+3V3')} 0 DC {V33}", f"V5V {_node('+5V')} 0 DC {V5}"], "VBEAM beam 0 DC 1"
    channel = lambda i: f"B{i + 1} R{20 + i} R{30 + i} C{10 + i}"
    every, dark = " ".join(map(channel, range(len(BEAMS)))), {f"B{i + 1}": {"light": 0} for i in range(len(BEAMS))}
    shine, shade = beam_volts(True), beam_volts(False)
    why_clear, why_dark = "(3.3 V - 0.2 V) x Rground / (Rground + Rhead)", "3.3 V x Rground / (Rground + Rhead + Rdark)"
    lamp = (V5 - LED_V) / R_LED
    entry = f"v({_node(BEAMS[0])})"
    no_signal = lambda name: [_measure(name, "at", entry, -0.01, 0.01, f"0 V. The controller calls everything under {twin.VALID[0]} a fault")]
    runs = [
        {"id": "beam_clear", "name": "Five light beams, all clear", "netlist": netlist(every, *feed, light), "analysis": op,
         "measures": [*(level(f"{net} clear", net, shine, why_clear, True) for net in BEAMS), *(_measure(f"Lamp current {net}", "at", f"i(vb{i + 1})", **near(lamp, 5), expected=f"{lamp * 1000:.1f} mA from (5 V - {LED_V} V) / R, at most 100 mA") for i, net in enumerate(BEAMS))]},
        {"id": "beam_blocked", "name": "Five light beams, all blocked", "netlist": netlist(every, *feed, light, beams=dark), "analysis": op, "measures": [level(f"{net} blocked", net, shade, why_dark, False) for net in BEAMS]},
        {"id": "beam_unplugged", "name": "Entry beam with its plug pulled", "netlist": netlist("R20 R30 C10", *feed), "analysis": op, "measures": no_signal("Unplugged")},
        {"id": "beam_cut_supply", "name": "Entry beam with its 3.3 V wire cut", "netlist": netlist(channel(0), *feed, light, swap={"B1.V": "CUT"}), "analysis": op, "measures": no_signal("3.3 V wire cut")},
        {"id": "beam_cut_signal", "name": "Entry beam with its signal wire cut", "netlist": netlist(channel(0), *feed, light, swap={"B1.S": "CUT"}), "analysis": op, "measures": no_signal("Signal wire cut")},
        {"id": "beam_short", "name": "Entry beam with its signal wire on 3.3 V", "netlist": netlist(channel(0), *feed, light, f"RSHORT {_at('B1', 'V')} {_at('B1', 'S')} 0.1"), "analysis": op,
         "measures": [_measure("Signal shorted to 3.3 V", "at", entry, max(high, V33 * 0.99), V33 * 1.01, f"3.3 V = 4095. The controller calls everything over {twin.VALID[1]} a fault")]},
        {"id": "beam_cut_lamp", "name": "Entry beam with its lamp wire cut", "netlist": netlist(channel(0), *feed, light, swap={"B1.A": "CUT"}), "analysis": op,
         "measures": [level("Lamp wire cut", BEAMS[0], shade, f"{why_dark}. It looks like a blocked beam, not like a fault", False)]},
    ]
    up, down = 1.01, 0.99
    worst = {"ENTRY": ("Lowest clear", True, down, up, SAT_MAX), "RED": ("Highest clear", True, up, down, 0.1), "GREEN": ("Lowest blocked", False, down, up, 0), "BLUE": ("Highest blocked", False, up, down, 0)}
    runs.append({"id": "beam_corners", "name": "Light beam with 1 % resistors and a weak phototransistor, the worst of each side", "analysis": op,
                 "netlist": netlist(" ".join(map(channel, range(4))), *feed, light, scale={f"R{30 + i}": w[2] for i, w in enumerate(worst.values())},
                                    beams={f"B{i + 1}": {"head": h, "dark": h, "sat": sat, "light": clear, "photo": PHOTO_WEAK if sat == SAT_MAX else PHOTO} for i, (_, clear, _, h, sat) in enumerate(worst.values())}),
                 "measures": [level(name, net, beam_volts(clear, R_BOTTOM * b, R_HEAD * h, R_DARK * h, sat), "the same formula with each resistor 1 % off", clear) for net, (name, clear, b, h, sat) in worst.items()]})
    need = middle / R_BOTTOM - (V33 - middle / R_BOTTOM * (R_HEAD + R_BOTTOM)) / R_DARK  # light current that just gives BLOCKED
    ratio = lambda amps: (V33 + amps * R_DARK) * R_BOTTOM / (R_BOTTOM + R_HEAD + R_DARK)
    runs.append({"id": "beam_dirty", "name": "Light beam that gets weaker, for example from dust", "netlist": netlist(channel(0), *feed, light), "analysis": sweep("VBEAM", 0, 1, 0.005),
                 "measures": [_measure(f"With {k:.0%} of the light it needs", "at", entry, *sorted((middle, ratio(need * k) + (0.02 if k > 1 else -0.02))), f"{ratio(need * k):.2f} V. The limit is at {need * 1000:.3f} mA of light current, so stray light of that size hides an object", at=need * k / lamp * 0.02 / PHOTO) for k in (1.1, 0.9)]})
    for id, name, beams, above in (("filter_blocked", "blocked", dark, R_HEAD + R_DARK), ("filter_clear", "clear", {}, R_HEAD + SOFT)):
        corner = 1 / (2 * math.pi * _par(R_BOTTOM, above) * C_FILTER)
        runs.append({"id": id, "name": f"Filter of the light beam, {name}", "netlist": netlist(channel(0), f"{feed[0]} AC 1", feed[1], light, beams=beams), "analysis": {"kind": "ac", "sweep": "dec", "points": 50, "start": 1, "stop": 1e5},
                     "measures": [_measure("Corner frequency", "freq_3db", entry, **near(corner, 3), expected=f"{corner:.0f} Hz from 1 / (2 pi R C) with R = {_par(R_BOTTOM, above):.0f} Ω")]})
    slow = _par(R_BOTTOM, R_HEAD + R_DARK) * C_FILTER
    runs.append({"id": "beam_edge", "name": "An object enters the beam and leaves it", "netlist": netlist(channel(0), *feed, "VBEAM beam 0 PULSE(1 0 5m 1u 1u 40m 200m)"), "analysis": tran(60e-3, 20e-6),
                 "measures": [_measure("Time to fall", "fall_time", entry, **near(slow * math.log(9), 5), expected=f"{slow * math.log(9) * 1000:.2f} ms from 2.2 x R x C", to=44e-3),
                              level("10 ms after the object came", BEAMS[0], shade, why_dark, False, at=15e-3), level("10 ms after it left", BEAMS[0], shine, why_clear, True, at=55e-3)]})

    # 4 and 8: what the pins of the controller see
    supply, rail, enc = _at("R5", "2"), _at("R3", "2"), _at("R10", "2")
    share, rail_share = R_SUP_BOTTOM / (R_SUP_TOP + R_SUP_BOTTOM), R_RAIL_BOTTOM / (R_RAIL_TOP + R_RAIL_BOTTOM)
    both, tops = "R5 R6 C3 R3 R4 D4", [_at("R5", "1"), _at("R3", "1")]
    same = f"RSAME {tops[0]} {tops[1]} 0.001"  # the stop is not pressed
    runs += [
        {"id": "supply_sense", "name": "Supply measurement from 9 to 16 V", "netlist": netlist("R5 R6 C3", f"VRAIL {tops[0]} 0 DC {VIN}"), "analysis": sweep("VRAIL", 9, 16, 0.1),
         "measures": [_measure(f"Pin at {v:g} V", "at", f"v({supply})", near(v * share, 0.5)["low"], min(near(v * share, 0.5)["high"], V33), f"{v * share:.3f} V = {_counts(v * share)} of 4095 from V x 22k / 122k, never over 3.3 V", at=v) for v in (9, 10.8, 12, 13.2, 16)]},
        {"id": "rail_sense", "name": "Rail signal from 10.8 to 13.2 V", "netlist": netlist("R3 R4 D4", f"VRAIL {tops[1]} 0 DC {VIN}", *_logic()), "analysis": sweep("VRAIL", 10.8, 13.2, 0.1),
         "measures": [_measure(f"Pin at {v:g} V", "at", f"v({rail})", max(LOGIC_HIGH * 1.03, near(v * rail_share, 0.5)["low"]), min(PIN_MAX, near(v * rail_share, 0.5)["high"]), f"{v * rail_share:.3f} V from V x 33k / 133k, over {LOGIC_HIGH:.3f} V with 3 % to spare, under {PIN_MAX:.1f} V", at=v) for v in (10.8, 12, 13.2)]},
    ]

    def clamp(volts: float) -> tuple[float, float]:
        """Pin voltage and diode current while D4 holds the rail signal."""
        drop = 0.24
        for _ in range(20):
            amps = (volts - V33 - drop) / R_RAIL_TOP - (V33 + drop) / R_RAIL_BOTTOM
            drop = SCHOTTKY_N * 0.02585 * math.log(amps / SCHOTTKY_IS)
        return V33 + drop, amps

    held, into = clamp(V_ADAPTER)
    runs.append({"id": "pins_over", "name": f"The controller's pins while a faulty adapter gives {V_ADAPTER} V", "netlist": netlist(both, f"VRAIL {tops[0]} 0 DC {V_ADAPTER}", same, *_logic()), "analysis": op,
                 "measures": [_measure("Supply pin", "at", f"v({supply})", near(V_ADAPTER * share, 0.5)["low"], min(V33, near(V_ADAPTER * share, 0.5)["high"]), f"{V_ADAPTER * share:.2f} V from V x 22k / 122k, never over 3.3 V"),
                              _measure("Rail pin", "at", f"v({rail})", near(held, 0.5)["low"], min(PIN_MAX, near(held, 0.5)["high"]), f"{held:.2f} V from 3.3 V + the drop of D4, at most {PIN_MAX:.1f} V. Without D4 it would be {V_ADAPTER * rail_share:.2f} V"),
                              _measure("Current through D4", "at", "i(vd4)", **near(into, 3), expected=f"{into * 1e6:.0f} µA from (V - pin) / 100k - pin / 33k"),
                              _measure("3.3 V of the board", "at", f"v({_node('+3V3')})", **near(V33, 0.5), expected="3.3 V. The board's load takes the current, so it does not rise")]})
    fall, top = 1e-3 / math.log(2), twin.SUPPLY[1] / 1000
    peak = top * share + spike_peak((V_CLAMP - top) * share, _par(R_SUP_TOP, R_SUP_BOTTOM) * C_FILTER, fall)
    held, into = clamp(V_CLAMP)
    runs.append({"id": "pins_spike", "name": f"A spike from {top:g} to {V_CLAMP} V that halves in 1 ms", "netlist": netlist(both, f"VRAIL {tops[0]} 0 EXP({top:g} {V_CLAMP} 1m 0.1u 1.001m {fall:g})", same, *_logic()), "analysis": tran(10e-3, 5e-6),
                 "measures": [_measure("Highest at the supply pin", "max", f"v({supply})", near(peak, 2)["low"], min(V33, near(peak, 2)["high"]), f"{peak:.2f} V from the filter formula, because C3 slows it down. Never over 3.3 V"),
                              _measure("Highest at the rail pin", "max", f"v({rail})", near(held, 0.5)["low"], min(PIN_MAX, near(held, 0.5)["high"]), f"{held:.2f} V from 3.3 V + the drop of D4, at most {PIN_MAX:.1f} V"),
                              _measure("Highest current through D4", "max", "i(vd4)", **near(into, 3), expected=f"{into * 1e6:.0f} µA from (V - pin) / 100k - pin / 33k"),
                              _measure("Highest 3.3 V of the board", "max", f"v({_node('+3V3')})", **near(V33, 0.5), expected="3.3 V, it does not rise")]})
    raw = _at("R10", "1")
    for id, name, pull, enough in (("encoder", "Encoder signal, output that drives 5 V itself", 1, ""), ("encoder_pullup", "Encoder signal, output with only a 10 kΩ resistor to 5 V", 10_000, " + 10k")):
        value = lambda v: v * R_ENC_BOTTOM / (R_ENC_TOP + R_ENC_BOTTOM + pull)
        runs.append({"id": id, "name": name, "netlist": netlist("R10 R11", f"V5V {_at('M1', 'VCC')} 0 DC {V5}", f"RPULL {_at('M1', 'VCC')} {raw} {pull}"), "analysis": sweep("V5V", 4.8, 5.2, 0.05),
                     "measures": [_measure(f"High level at {v:g} V", "at", f"v({enc})", LOGIC_HIGH, PIN_MAX, f"{LOGIC_HIGH:.3f} to {PIN_MAX:.1f} V. The formula gives {value(v):.3f} V from V x R11 / (R10 + R11{enough})", at=v) for v in (4.8, 5, 5.2)]})

    # 5: the way in
    fused, power, gate = _at("Q1", "D"), _at("Q1", "S"), _at("Q1", "G")
    adapter = lambda volts: [f"VPS1 ps1 0 DC {volts:g}", f"RPS1 ps1 {_at('F1', '1')} {R_ADAPTER}"]
    way_in = "F1 Q1 R1 D2 D1 C1"
    seen = VIN - FUSE_A * (R_ADAPTER + R_FUSE)
    lost = (seen - VTO) - math.sqrt((seen - VTO) ** 2 - 2 * FUSE_A / KP)
    runs += [
        {"id": "reverse", "name": "Adapter with swapped wires", "netlist": netlist(way_in, *adapter(-VIN), f"RLOAD {power} 0 {VIN / FUSE_A:g}"), "analysis": op,
         "measures": [_measure("+12V", "at", f"v({power})", -0.1, 0.1, "Near 0 V, because the transistor and its diode block"), _measure("Current of the adapter", "at", "i(vps1)", -1e-3, 1e-3, "Under 1 mA"),
                      _measure("Voltage over Q1", "at", f"v({power},{fused})", **near(VIN, 2), expected="12 V, under the 30 V of the FDS4435BZ")]},
        {"id": "way_in", "name": "Normal supply with the fuse's rated current", "netlist": netlist(way_in, *adapter(VIN), f"ILOAD {power} 0 DC {FUSE_A}"), "analysis": op,
         "measures": [_measure("Loss over Q1", "at", f"v({fused},{power})", **near(lost, 3), expected=f"{lost * 1000:.0f} mV from I = K x ((Vgs - Vt) x V - V²/2) of the generic transistor"),
                      _measure("+12V", "at", f"v({power})", max(twin.SUPPLY[0] / 1000, near(seen - lost, 0.5)["low"]), near(seen - lost, 0.5)["high"], f"{seen - lost:.2f} V from 12 V - I x (R of adapter and fuse) - loss"),
                      _measure("Gate voltage of Q1", "at", f"v({power},{gate})", **near(seen - lost, 1), expected="The same as +12V, under 25 V")]},
        {"id": "gate_spike", "name": "Gate of Q1 up to the clamping voltage of the spike guard", "netlist": netlist("Q1 R1 D2", f"VRAIL {fused} 0 DC {VIN}", f"RLOAD {power} 0 100"), "analysis": sweep("VRAIL", VIN, V_CLAMP, 0.1),
         "measures": [_measure(f"Gate voltage at {V_CLAMP} V", "at", f"v({power},{gate})", near(ZENER, 5)["low"], min(VGS_MAX, near(ZENER, 5)["high"]), "15 V ± 5 % from the zener diode, under the 25 V of the FDS4435BZ", at=V_CLAMP)]},
    ]

    # 6 and 7: motor and emergency stop
    machine, safe = f"{way_in} S1 C4 C5 R3 R4 R16 R9 U4 M1", _at("U4", "VM")
    limit, bridge = 64_000 / R_ILIM, RDS_TOP + RDS_LOW
    path = R_ADAPTER + R_FUSE + 1 / (KP * (VIN - VTO))
    whole = path + R_CONTACT + bridge + MOTOR_OHM
    most = min(limit, VIN / whole)
    why = f"64 / R9 in kΩ. Without the limit it would be {VIN / whole:.2f} A" if limit < VIN / whole else f"12 V / (motor + way). The driver's limit of {limit:.2f} A does not act"
    ramp = (VIN - most * whole) * C_INERTIA / (most - MOTOR_FREE)  # the limit holds until the speed voltage takes over
    pressed = "VSTOP closed 0 PULSE(1 0 1m 1u 1u 10 20)"
    half = ramp + whole * C_INERTIA * math.log(2)
    runs.append({"id": "motor_start", "name": "Motor starts from standstill at full speed", "netlist": netlist(machine, *adapter(VIN), "VSTOP closed 0 DC 1") + f".ic v(emf)={most * RDS_LOW:.4f}\n", "analysis": tran(0.4, 20e-6),
                 "measures": [_measure("Highest motor current", "max", "i(vout)", **near(most, 2), expected=f"{most:.3f} A from {why}"),
                              _measure(f"Motor current after {half * 1000:.0f} ms", "at", "i(vout)", **near((most + MOTOR_FREE) / 2, 3), expected=f"{(most + MOTOR_FREE) / 2:.3f} A, halfway down: {ramp * 1000:.1f} ms at the limit, then exp(-t / RC) with the mass as C", at=half),
                              _measure("Current when the belt runs", "at", "i(vout)", **near(MOTOR_FREE, 5), expected="0.06 A, the free current of the motor", at=0.39),
                              _measure("Lowest +12V", "min", f"v({power})", max(twin.SUPPLY[0] / 1000, VIN - most * path * 1.15), VIN - most * path * 0.85, f"{VIN - most * path:.2f} V from 12 V - I x {path:.2f} Ω. The controller stops under 10.8 V")]})
    runs.append({"id": "motor_limit", "name": "Motor with a damaged coil of 1 Ω: the driver's limit acts", "netlist": netlist(machine, *adapter(VIN), "VSTOP closed 0 DC 1", blocked=True, coil=1), "analysis": tran(5e-3, 2e-6),
                 "measures": [_measure("Motor current", "at", "i(vout)", **near(limit, 3), expected=f"{limit:.3f} A from 64 / R9 in kΩ. The driver's own spread is {59_000 / R_ILIM:.2f} to {69_000 / R_ILIM:.2f} A, {'under' if 69_000 / R_ILIM < 0.9 else 'not always under'} the 0.90 A of a blocked motor", at=4.9e-3)]})
    load, servo_watts = MOTOR_OHM + bridge, V5 * SERVO_MOST / BUCK_EFFICIENCY
    start = VIN - (servo_watts / VIN + most) * (path + R_CONTACT)
    amps = min(limit, start / load)
    knee = amps * load  # over this rail voltage the driver holds its limit, so the power is constant
    gone = C_MOTOR * (start**2 - knee**2) / (2 * (servo_watts + amps**2 * load)) + load * C_MOTOR / 2 * math.log((servo_watts + knee**2 / load) / (servo_watts + UVLO**2 / load))
    decay = MOTOR_H / load * math.log(1 + start / (UVLO + 1.6))
    runs.append({"id": "stop_loaded", "name": "Emergency stop with a blocked motor and a blocked servo", "netlist": netlist(machine, *adapter(VIN), pressed, _buck(V5 * SERVO_MOST), blocked=True), "analysis": tran(12e-3, 1e-6),
                 "measures": [_measure("Motor current before the stop", "at", "i(vout)", **near(amps, 2), expected=f"{amps:.3f} A, the lower of 64 / R9 and +12V_SAFE / (motor + driver)", at=0.9e-3),
                              _measure(f"+12V_SAFE after {gone * 0.8 * 1000:.2f} ms", "at", f"v({safe})", UVLO, VIN, f"Still over 6.1 V. The formula C x (V² - Vk²) / 2P down to Vk = {knee:.1f} V, then RC/2 x ln((P + Vk²/R) / (P + 6.1²/R)), gives {gone * 1000:.2f} ms", at=1e-3 + gone * 0.8),
                              _measure(f"+12V_SAFE after {gone * 1.25 * 1000:.2f} ms", "at", f"v({safe})", 0, UVLO, "Under 6.1 V, so the driver is off", at=1e-3 + gone * 1.25),
                              _measure("Motor current 2 ms after the stop", "at", "i(vout)", -0.01, 0.01, f"0 A. The formula gives at most {(gone + decay) * 1000:.2f} ms: the rail, then L/R x ln(1 + I x R / (6.1 V + 2 diodes))", at=3e-3),
                              _measure("Highest motor current after that", "max", "i(vout)", -0.01, 0.01, "It does not come back", **{"from": 3e-3, "to": 12e-3})]})
    lasts = COAST * (1 - (UVLO + SERVO_IDLE) / EMF)
    runs.append({"id": "stop_running", "name": "Emergency stop while the belt runs free and the servo rests", "netlist": netlist(machine, *adapter(VIN), pressed, _buck(V5 * SERVO_IDLE)), "analysis": tran(COAST * 1.2, 20e-6),
                 "measures": [_measure(f"+12V_SAFE after {lasts * 0.85 * 1000:.0f} ms", "at", f"v({safe})", UVLO, VIN, f"Still over 6.1 V, because the rolling belt drives the motor as a generator. The formula coast x (1 - 6.1 / EMF) gives {lasts * 1000:.0f} ms", at=1e-3 + lasts * 0.85),
                              _measure(f"+12V_SAFE after {lasts * 1.15 * 1000:.0f} ms", "at", f"v({safe})", 0, UVLO, "Under 6.1 V, so the driver is off", at=1e-3 + lasts * 1.15),
                              _measure("Highest motor current after the stop", "max", "i(vout)", -0.01, MOTOR_FREE, "Never more than before, so nothing pushes the belt on", **{"from": 2e-3, "to": COAST * 1.2}),
                              _measure(f"Speed voltage of the motor after {COAST * 1.15:.2f} s", "at", f"v(emf,{_at('M1', 'M-')})", -0.2, 0.2, f"0 V. Friction alone stops the belt after {COAST:.2f} s", at=1e-3 + COAST * 1.15)]})
    drain = _par(R_BLEED, R_RAIL_TOP + R_RAIL_BOTTOM)
    settle = lambda volts, farad: drain * farad * math.log(volts * rail_share / LOGIC_LOW)
    opened = lambda volts, **more: netlist("C4 C5 R3 R4 R16 D4", *_logic(), **more) + f".ic v({safe})={volts} v(c4e)=0\n"
    clear, late = settle(VIN, C_MOTOR), settle(V_ADAPTER, C_MOTOR * 1.2)
    wait = STOP_SETTLE_MS / 1000
    runs += [
        {"id": "stop_rail", "name": "Rail signal after the stop, when only R16 and the divider empty C4", "netlist": opened(VIN), "analysis": tran(2, 1e-3),
         "measures": [_measure(f"Rail pin after {clear * 1000:.0f} ms", "at", f"v({rail})", **near(LOGIC_LOW, 2), expected=f"{LOGIC_LOW:.3f} V, a sure low. The formula RC x ln(12 V x 33/133 / {LOGIC_LOW:.3f} V) gives this time, with RC = {drain * C_MOTOR * 1000:.0f} ms", at=clear)]},
        {"id": "stop_settle", "name": f"The same from {V_ADAPTER} V with C4 20 % too big, at the time the firmware waits", "netlist": opened(V_ADAPTER, scale={"C4": 1.2}), "analysis": tran(2, 1e-3),
         "measures": [_measure(f"Rail pin after {late * 1000:.0f} ms", "at", f"v({rail})", **near(LOGIC_LOW, 2), expected=f"{LOGIC_LOW:.3f} V from the same formula", at=late),
                      _measure(f"Rail pin after {STOP_SETTLE_MS} ms", "at", f"v({rail})", 0, LOGIC_LOW / 2, f"At most half of {LOGIC_LOW:.3f} V, so STOP_SETTLE_MS has room for the unknown capacitors in the servo's converter", at=wait)]}]

    # The worst that a reviewer could think of: the converter lets C6 flow back, and the belt rolls long because its friction is at its lowest.
    rub, big = MOTOR_FREE / 2, 1.2
    flow = lambda volts: volts / drain * C_SERVO / (C_SERVO + C_MOTOR)
    back = V5 * 1.04 - SCHOTTKY_N * 0.02585 * math.log(flow(4) / SCHOTTKY_IS)  # from here on C6 feeds the rail
    rolls = drain * (C_INERTIA + C_MOTOR * big) * math.log((rub + (V_ADAPTER - rub * whole) / drain) / (rub + UVLO / drain))
    alone = drain * C_MOTOR * big * math.log(UVLO / back)
    feeds = drain * (C_MOTOR + C_SERVO) * big * math.log(back * rail_share / LOGIC_LOW)
    total = rolls + alone + feeds
    runs.append({"id": "stop_backfeed", "name": "The worst case: C6 flows back through the servo's converter, and the belt rolls",
                 "netlist": netlist(f"{machine} D4 C6", *adapter(V_ADAPTER), pressed, *_logic(), f"DBACK {_at('U3', 'OUT')} {_at('U3', 'IN')} schottky", scale={"C4": big, "C6": big}, rub=rub) + f".ic v({_at('U3', 'OUT')})={V5 * 1.04:g}\n",
                 "analysis": tran(wait + 0.1, 50e-6),
                 "measures": [_measure(f"Rail pin after {total * 1000:.0f} ms", "at", f"v({rail})", **near(LOGIC_LOW, 4), expected=f"{LOGIC_LOW:.3f} V, a sure low. The formula gives {rolls * 1000:.0f} ms while the belt feeds the rail down to 6.1 V, {alone * 1000:.0f} ms for C4 alone, and {feeds * 1000:.0f} ms for C4 with C6", at=1e-3 + total),
                              _measure(f"Rail pin after {STOP_SETTLE_MS / 1.2:.0f} ms", "at", f"v({rail})", 0, LOGIC_LOW, f"Under {LOGIC_LOW:.3f} V, so the {STOP_SETTLE_MS} ms of STOP_SETTLE_MS have 20 % to spare", at=1e-3 + wait / 1.2)]})

    # 9: servo
    servo = _at("M2", "V")
    step = SERVO_MOST - SERVO_IDLE
    least = V5 * 0.96
    dip, held = least - SERVO_IDLE * BUCK_OHM - servo_dip(step), least - SERVO_MOST * BUCK_OHM
    runs.append({"id": "servo_step", "name": "Servo goes from rest to blocked, converter at its lowest voltage", "netlist": netlist("C6", f"VU3 u3 0 DC {least:g}", f"RU3 u3 u3l {BUCK_OHM}", f"LU3 u3l {_at('U3', 'OUT')} {BUCK_H:g}", f"IM2 {servo} {_at('M2', 'G')} PWL(0 {SERVO_IDLE} 1m {SERVO_IDLE} 1.0001m {SERVO_MOST})"), "analysis": tran(5e-3, 0.5e-6),
                 "measures": [_measure("Lowest servo voltage", "min", f"v({servo})", max(SERVO_LOW, dip - 0.03), dip + 0.03, f"{dip:.2f} V from the poles of converter and C6. The servo works from {SERVO_LOW:g} V"),
                              _measure("Servo voltage while blocked", "at", f"v({servo})", max(SERVO_LOW, held - 0.01), held + 0.01, f"{held:.2f} V from {least:.1f} V - I x {BUCK_OHM} Ω", at=4.9e-3)]})
    return runs
