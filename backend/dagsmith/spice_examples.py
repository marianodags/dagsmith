"""Small circuits whose answer is known from a formula. Every expected value here is worked out by Python from that formula, never by a simulator."""
import math

VT = 1.380649e-23 * 300.15 / 1.602176634e-19  # the thermal voltage at 27 degrees C, the temperature that SPICE uses

LEVEL1 = "The transistors follow the simplest MOSFET formula (LEVEL=1). No real part does exactly that"


def drop(amps: float, i_s: float, n: float = 1, ohm: float = 0) -> float:
    """Voltage across a diode at this current, from the Shockley formula."""
    return n * VT * math.log(amps / i_s + 1) + amps * ohm


def solve(f, low: float, high: float) -> float:
    """Where a falling f crosses 0."""
    for _ in range(100):
        middle = (low + high) / 2
        low, high = (middle, high) if f(middle) > 0 else (low, middle)
    return low


def m(kind: str, signal: str, name: str, expected: float | None = None, percent: float | None = None, **where) -> dict:
    return {"kind": kind, "signal": signal, "name": name, **where} | ({"expected": expected, "tolerance_percent": percent} if expected is not None else {})


def _amplifier():
    """The common-emitter amplifier: its gain at a frequency as a complex number, and its current without a signal."""
    base, feed = 12 * 10 / 57, 1 / (1 / 47e3 + 1 / 10e3)
    current = solve(lambda i: base - i / 150 * feed - drop(i, 1e-14) - i * (1 + 1 / 150) * 1000, 1e-6, 0.01)

    def gain(f: float) -> complex:
        s = 2j * math.pi * f
        into = 150 * VT / current + 151 * (100 + 1 / (1 / 900 + s * 100e-6))
        all_in = 1 / (1 / feed + 1 / into)
        amps = 150 / into * all_in / (all_in + 1 / (s * 10e-6))
        return -amps * 4.7e3 * 10e3 / (4.7e3 + 10e3 + 1 / (s * 10e-6))
    return gain, current


def _all() -> list[dict]:
    rc = 1e3 * 100e-9
    gain = 1e5  # of the op-amp
    peak = solve(lambda v: 10 - drop(v / 1000, 1e-14) - v, 5, 10)
    late = math.asin((10 - peak) / 10)  # the angle at which the diode starts to conduct
    half = (2 * 10 * math.cos(late) - (10 - peak) * (math.pi - 2 * late)) / (2 * math.pi)
    # MOSFET in its linear part: KP ((Vgs - Vto) Vds - Vds^2 / 2) = (12 - Vds) / 10
    on = solve(lambda v: (12 - v) / 10 - 2 * ((5 - 2) * v - v * v / 2), 0, 3)
    coil = (12 - on) / 10
    amps = 6 / 5
    diode = drop(amps, 1e-6, 1, 0.02)
    real = (0.5 * 12 - 0.5 * diode) / (1 + 0.5 * 0.01 / 5)
    ripple = (real + diode) * 0.5 / (100e3 * 100e-6)
    f0, q = 1 / (2 * math.pi * math.sqrt(1e-3 * 1e-6)), math.sqrt(1e-3 / 1e-6) / 10
    led = solve(lambda i: 3.3 - i * (30 + 330) - drop(i, 1e-18, 1.8), 1e-6, 0.01)
    # Thermistor: R = 10k x e^(3950 x (1/T - 1/298.15)). In the netlist the hot value is made by a second resistor beside the cold one.
    hot = 10e3 * math.exp(3950 * (1 / 333.15 - 1 / 298.15))
    beside = float(f"{1 / (1 / hot - 1 / 10e3):.6g}")
    gate = 5 * 10e3 / (10e3 + 1 / (1 / 10e3 + 1 / beside))
    held = solve(lambda v: (5 - v) / 70 - 10 * ((gate - 3) * v - v * v / 2), 0, gate - 3)
    relay = (5 - held) / 70
    noise = math.sqrt(4 * 1.380649e-23 * 300.15 * 1000)
    # High-pass: size and angle of j w RC / (1 + j w RC)
    edge = 1 / (2 * math.pi * rc)
    # Zener: past its breakdown the voltage is BV + Vt ln(I / IBV). The resistor's current is the load's and the Zener's together.
    zener = lambda volts: solve(lambda v: (volts - v) / 220 - v / 1000 - 0.02 * math.exp((v - 5.1) / VT), 0, 6)
    gain_at, collector = _amplifier()
    # Boost: over a whole period the coil's voltage is 0 on average: Vin = D I Ron + (1 - D) (Vout + Vd), with I = Vout / (R (1 - D)).
    lift = solve(lambda v: 5 - 0.6 * v / (25 * 0.4) * 0.01 - 0.4 * (v + drop(v / (25 * 0.4), 1e-6, 1, 0.02)), 5, 13)
    coil_amps = lift / (25 * 0.4)
    swing = (5 - coil_amps * 0.01) * 0.6 / (100e3 * 100e-6)
    # PWM: the MOSFET in its linear part, with the gate behind 100 ohm and 100 kohm
    pwm_gate = 5 * 100e3 / 100.1e3
    left = solve(lambda v: (12 - v) / 10 - 5 * ((pwm_gate - 2) * v - v * v / 2), 0, 2)
    load = (12 - left) / 10
    # Battery: 3000 F behind 0.1 ohm, 1 A until the charger's 4.2 V less its own 1 mohm is reached, then e^(-t / ((R + Ro) C))
    full = (4.2 - 1 * 0.101 - 3) * 3000 / 1
    fade = 0.101 * 3000
    return [
        {"id": "divider", "name": "Voltage divider", "group": "Basics", "what": "Two resistors share 12 V.",
         "netlist": "Voltage divider\nV1 in 0 DC 12\nR1 in out 10k\nR2 out 0 4.7k\n.end\n",
         "analysis": {"kind": "op"}, "measures": [m("at", "v(out)", "Output", 12 * 4.7 / 14.7, 0.01), m("at", "i(v1)", "Current of the source", -12 / 14.7e3, 0.01)],
         "formula": "Output = 12 V x R2 / (R1 + R2). The current is 12 V / (R1 + R2), and it is negative because SPICE counts current into the + pin of a source", "assumptions": ["Nothing is connected to the output"]},
        {"id": "rc-charge", "name": "A capacitor charges", "group": "Basics", "what": "1 uF charges through 1 kohm from 0 to 5 V.",
         "netlist": "Capacitor charging\nV1 in 0 PULSE(0 5 0 1n 1n 1 2)\nR1 in out 1k\nC1 out 0 1u\n.end\n",
         "analysis": {"kind": "tran", "step": 1e-5, "stop": 1e-2}, "measures": [m("at", "v(out)", "After one time constant", 5 * (1 - math.exp(-1)), 0.1, at=1e-3), m("rise_time", "v(out)", "Rise time, 10% to 90%", math.log(9) * 1e-3, 0.5)],
         "formula": "v = 5 V x (1 - e^(-t / RC)), RC = 1 ms. From 10% to 90% takes ln(9) x RC", "assumptions": ["The 90% is taken of the highest value in 10 time constants, which is 0.005% below 5 V"]},
        {"id": "rc-lowpass", "name": "RC low-pass filter", "group": "Filters", "what": "Lets low frequencies through. The corner is where the output has fallen by 3 dB.",
         "netlist": "RC low-pass\nV1 in 0 DC 0 AC 1\nR1 in out 1k\nC1 out 0 100n\n.end\n",
         "analysis": {"kind": "ac", "sweep": "dec", "points": 100, "start": 10, "stop": 1e5}, "measures": [m("freq_3db", "v(out)", "Corner frequency", 1 / (2 * math.pi * rc), 0.1), m("phase", "v(out)", "Phase at the corner", -45, 0.1, at=1 / (2 * math.pi * rc))],
         "formula": "f = 1 / (2 pi R C). There the output is 1/sqrt(2) of the input and 45 degrees late", "assumptions": ["Nothing is connected to the output"]},
        {"id": "rlc", "name": "Resonance of R, L and C in series", "group": "Filters", "what": "At one frequency the coil and the capacitor cancel each other, and all of the voltage is on the resistor.",
         "netlist": "Series resonance\nV1 in 0 DC 0 AC 1\nL1 in a 1m\nC1 a out 1u\nR1 out 0 10\n.end\n",
         "analysis": {"kind": "ac", "sweep": "lin", "points": 5001, "start": 3000, "stop": 8000},
         "measures": [m("max_at", "v(out)", "Resonance frequency", f0, 0.05), m("max", "v(out)", "Voltage at resonance", 1, 0.01), m("freq_3db", "v(out)", "Upper -3 dB frequency", f0 * (math.sqrt(1 + 1 / (4 * q * q)) + 1 / (2 * q)), 0.05)],
         "formula": "f0 = 1 / (2 pi sqrt(L C)). Q = sqrt(L / C) / R. The upper edge is f0 x (sqrt(1 + 1 / (4 Q^2)) + 1 / (2 Q))", "assumptions": ["The coil has no resistance of its own", "The points are 1 Hz apart, so the top is known to about 1 Hz"]},
        {"id": "opamp", "name": "Inverting amplifier", "group": "Amplifiers", "what": "An op-amp makes the input ten times larger and turns its sign around.",
         "netlist": "Inverting amplifier with an ideal op-amp\nV1 in 0 DC 0.1\nR1 in minus 1k\nR2 minus out 10k\nE1 out 0 0 minus 100k\n.end\n",
         "analysis": {"kind": "op"}, "measures": [m("at", "v(out)", "Output", -0.1 * 10 / (1 + 11 / gain), 0.001)],
         "formula": "Output = -Vin x (R2 / R1) / (1 + (1 + R2 / R1) / A), with A = 100000. For a perfect op-amp it is -Vin x R2 / R1",
         "assumptions": ["The op-amp is an ideal controlled source with a gain of 100000. It has no supply limits, no speed limit and no input current. A real op-amp has all of these"]},
        {"id": "rectifier", "name": "Half-wave rectifier", "group": "Power", "what": "A diode lets only the upper half of a 50 Hz sine wave through.",
         "netlist": "Half-wave rectifier\nV1 in 0 SIN(0 10 50)\nD1 in out DX\nR1 out 0 1k\n.model DX D(IS=1e-14 N=1)\n.end\n",
         "analysis": {"kind": "tran", "step": 1e-5, "stop": 0.04}, "measures": [m("max", "v(out)", "Peak", peak, 0.05), m("avg", "v(out)", "Average over one period", half, 1, **{"from": 0.02, "to": 0.04})],
         "formula": "Peak = 10 V - Vd, with Vd = n Vt ln(I / Is + 1) at the peak current. Average = the area of (10 sin x - Vd) while it is above 0, divided by a whole period",
         "assumptions": ["The formula for the average uses the diode's voltage at the peak for the whole half wave. At smaller currents it is up to 0.1 V lower, so the simulated average is a little higher. That is why 1% is allowed", "There is no smoothing capacitor"]},
        {"id": "flyback", "name": "MOSFET switches a coil", "group": "Power", "what": "The coil keeps its current going when the MOSFET turns off. The diode gives that current a way, so the voltage stays low.",
         "netlist": "MOSFET switch with flyback diode\nV1 vcc 0 DC 12\nR1 vcc a 10\nL1 a drain 1m\nD1 drain vcc DX\nM1 drain gate 0 0 MX\nV2 gate 0 PULSE(0 5 0 100n 100n 1m 10m)\n"
                    ".model DX D(IS=1e-6 N=1 RS=0.05 CJO=100p)\n.model MX NMOS(LEVEL=1 VTO=2 KP=2)\n.end\n",
         "analysis": {"kind": "tran", "step": 1e-6, "stop": 2e-3, "max_step": 5e-7},
         "measures": [m("at", "i(l1)", "Coil current when on", coil, 0.1, at=9.9e-4), m("at", "v(drain)", "Voltage left across the MOSFET", on, 0.5, at=9.9e-4), m("max", "v(drain)", "Highest voltage at switch-off", 12 + drop(coil, 1e-6, 1, 0.05), 0.5)],
         "formula": "On: KP x ((Vgs - Vto) Vds - Vds^2 / 2) = (12 V - Vds) / R. Off: 12 V + Vd, with Vd = n Vt ln(I / Is + 1) + I x Rs at the coil current",
         "assumptions": [LEVEL1, "The wires have no inductance. In a real circuit they add a short extra peak", "Without the diode the voltage would rise until something breaks"]},
        {"id": "buck", "name": "Buck converter", "group": "Power", "what": "A switch that is on half of the time makes about 6 V from 12 V.",
         "netlist": "Buck converter, 100 kHz, half of the time on\nV1 vin 0 DC 12\nS1 vin sw gate 0 SX\nV2 gate 0 PULSE(0 5 0 10n 10n 4.99u 10u)\nD1 0 sw DX\nL1 sw out 100u IC=1\nC1 out 0 100u IC=5.8\nR1 out 0 5\n"
                    ".model SX SW(VT=2.5 VH=0 RON=10m ROFF=10meg)\n.model DX D(IS=1e-6 N=1 RS=0.02)\n.end\n",
         "analysis": {"kind": "tran", "step": 1e-7, "stop": 5e-3, "start": 0, "max_step": 1e-7, "uic": True},
         "measures": [m("avg", "v(out)", "Average output against D x Vin", 6, 5, **{"from": 4e-3, "to": 5e-3}), m("avg", "v(out)", "Average output with the losses", real, 0.5, **{"from": 4e-3, "to": 5e-3}),
                      m("min", "i(l1)", "Lowest coil current", real / 5 - ripple / 2, 1, **{"from": 4e-3, "to": 5e-3}), m("pp", "i(l1)", "Ripple of the coil current in the last period", ripple, 1, **{"from": 4.99e-3, "to": 5e-3})],
         "formula": "Vout = D x Vin, D = 0.5. With the losses: Vout = (D x Vin - (1 - D) x Vd) / (1 + D x Ron / R). Ripple = (Vout + Vd) x (1 - D) / (f x L)",
         "assumptions": ["5% is allowed against D x Vin because that formula forgets the diode. Its 0.4 V for half of the time lowers the output by about 0.2 V, 3%. The second value counts the losses, so only 0.5% is allowed there",
                         "It starts near its final state, and the average is taken after 4 ms. A slow swing of about 5 mA is still left then, so the ripple is read in one single period", "The coil current never reaches 0. The formulas hold only then", "The switch is ideal, with 10 mohm"]},
        {"id": "inverter", "name": "CMOS inverter", "group": "Logic", "what": "Two MOSFETs turn a high input into a low output. Equal strengths put the switching point in the middle.",
         "netlist": "CMOS inverter\nV1 vdd 0 DC 5\nV2 in 0 DC 0\nM1 out in 0 0 NX\nM2 out in vdd vdd PX\nR1 out 0 100meg\n.model NX NMOS(LEVEL=1 VTO=1 KP=200u LAMBDA=0.05)\n.model PX PMOS(LEVEL=1 VTO=-1 KP=200u LAMBDA=0.05)\n.end\n",
         "analysis": {"kind": "dc", "source": "V2", "start": 0, "stop": 5, "step": 0.01},
         "measures": [m("at", "v(out)", "Output at half of the supply", 2.5, 0.5, at=2.5), m("at", "v(out)", "Output for a low input", 5, 0.1, at=0), m("at", "v(vdd,out)", "Supply minus output for a high input", 5, 0.1, at=5)],
         "formula": "Both MOSFETs are alike, so at Vin = Vdd / 2 the output is Vdd / 2 as well. For a low input it is Vdd, for a high input 0", "assumptions": [LEVEL1, "Hardly anything is connected to the output (100 Mohm)"]},
        {"id": "nand", "name": "NAND gate from four MOSFETs", "group": "Logic", "what": "The output is low only when both inputs are high.",
         "netlist": "NAND gate\nV1 vdd 0 DC 5\nVA a 0 PULSE(0 5 1u 10n 10n 0.99u 2u)\nVB b 0 PULSE(0 5 2u 10n 10n 1.99u 4u)\nX1 a b out vdd nand2\nC1 out 0 50f\n"
                    ".subckt nand2 a b y vdd\nM1 y a n 0 NX\nM2 n b 0 0 NX\nM3 y a vdd vdd PX\nM4 y b vdd vdd PX\n.ends\n"
                    ".model NX NMOS(LEVEL=1 VTO=1 KP=200u)\n.model PX PMOS(LEVEL=1 VTO=-1 KP=100u)\n.end\n",
         "analysis": {"kind": "tran", "step": 1e-8, "stop": 4e-6},
         "measures": [*(m("at", "v(out)", f"Output for A={a}, B={b}", 5, 0.1, at=t) for a, b, t in ((0, 0, 0.5e-6), (1, 0, 1.5e-6), (0, 1, 2.5e-6))), m("at", "v(vdd,out)", "Supply minus output for A=1, B=1", 5, 0.1, at=3.5e-6)],
         "formula": "Truth table: 5 V for 00, 10 and 01, and 0 V for 11. The last one is measured as 5 V between the supply and the output, because a tolerance in percent of 0 means nothing", "assumptions": [LEVEL1, "The load is 50 fF, like the input of another gate"]},
        {"id": "mcu-led", "name": "A microcontroller pin lights an LED", "group": "Microcontroller", "what": "A 3.3 V pin switches a red LED on and off through 330 ohm, 1000 times a second and half of the time on.",
         "netlist": "3.3 V pin drives an LED\nV1 inside 0 PULSE(0 3.3 0 1u 1u 499u 1m)\nRO inside pin 30\nR1 pin a 330\nD1 a k RED\nV2 k 0 DC 0\n.model RED D(IS=1e-18 N=1.8)\n.end\n",
         "analysis": {"kind": "tran", "step": 1e-6, "stop": 2e-3},
         "measures": [m("at", "i(v2)", "LED current when on", led, 0.1, at=2.5e-4), m("at", "v(pin)", "Voltage at the pin when on", 3.3 - 30 * led, 0.1, at=2.5e-4), m("avg", "i(v2)", "Average LED current", led / 2, 0.5, **{"from": 1e-3, "to": 2e-3})],
         "formula": "3.3 V = I x (30 + 330 ohm) + Vd, with Vd = n Vt ln(I / Is + 1), solved for I. The pin is at 3.3 V - I x 30 ohm. The average is half of I",
         "assumptions": ["No firmware runs in this. The pin is only a voltage source that turns on and off at fixed times", "The pin has an output resistance of 30 ohm. That is a guess: the datasheet of your chip gives the real one, and it changes with the current",
                         "The LED model is made up, for about 1.7 V at 4 mA. Your LED will differ", "V2 is 0 V. It is only there to measure the current"]},
        {"id": "thermistor-relay", "name": "A thermistor switches a relay", "group": "Sensors and actuators", "what": "The sensor warms from 25 to 60 degrees C, its voltage rises, a MOSFET turns the relay coil on, and later off again.",
         "netlist": f"Thermistor, MOSFET and relay coil\nV1 vcc 0 DC 5\nRT vcc sense 10k\nS1 vcc warm heat 0 SX\nRW warm sense {beside:.6g}\nR1 sense 0 10k\nV2 heat 0 PULSE(0 5 1m 1u 1u 11m 100m)\n"
                    "M1 drain sense 0 0 MX\nR2 vcc coil 70\nL1 coil drain 50m\nD1 drain vcc DX\n"
                    ".model SX SW(VT=2.5 VH=0 RON=1m ROFF=1g)\n.model MX NMOS(LEVEL=1 VTO=3 KP=10)\n.model DX D(IS=4e-9 N=1.9 RS=0.5 CJO=4p)\n.end\n",
         "analysis": {"kind": "tran", "step": 1e-5, "stop": 2e-2, "max_step": 5e-6},
         "measures": [m("at", "v(sense)", "Sensor voltage at 25 degrees C", 2.5, 0.1, at=5e-4), m("at", "v(drain)", "Voltage across the MOSFET when cold", 5, 0.1, at=5e-4), m("at", "v(sense)", "Sensor voltage at 60 degrees C", gate, 0.1, at=1.19e-2),
                      m("at", "i(l1)", "Coil current when warm", relay, 0.1, at=1.19e-2), m("max", "v(drain)", "Highest voltage at switch-off", 5 + drop(relay, 4e-9, 1.9, 0.5), 0.5)],
         "formula": "Thermistor: R = 10k x e^(3950 x (1/T - 1/298.15 K)). Sensor voltage = 5 V x 10k / (10k + R). Coil current = (5 V - Vds) / 70 ohm, with Vds from KP x ((Vgs - Vto) Vds - Vds^2 / 2). At switch-off: 5 V + the diode's voltage at the coil current",
         "assumptions": [LEVEL1, "The temperature jumps, so two fixed resistors stand for the sensor: 10 kohm cold, and another one beside it when warm. A real one needs seconds", "The threshold of 3 V is exact here. In a real MOSFET it can lie 1 V higher or lower, so a real circuit needs a comparator",
                         "The coil is only 70 ohm and 50 mH. The contact and the moving part are not in it"]},
        {"id": "noise", "name": "Noise of a resistor", "group": "Noise", "what": "Every resistor makes a small noise from the heat in it.",
         "netlist": "Thermal noise of 1 kohm\nV1 in 0 DC 0 AC 1\nR1 in out 1k\nR2 out 0 1t\n.end\n",
         "analysis": {"kind": "noise", "output": "v(out)", "source": "V1", "sweep": "dec", "points": 10, "start": 1, "stop": 1e5},
         "measures": [m("at", "onoise", "Noise density at 1 kHz", noise, 0.1, at=1000), m("total", "onoise", "Noise from 1 Hz to 10 kHz", noise * math.sqrt(9999), 0.1, **{"from": 1, "to": 10000})],
         "formula": "Density = sqrt(4 k T R), with k = 1.380649e-23 J/K and T = 300.15 K. Over a range it is that times sqrt(the width of the range)", "assumptions": ["27 degrees C", "Heat noise only. A real resistor also has noise that grows towards low frequencies"]},
        {"id": "rc-highpass", "name": "RC high-pass filter", "group": "Filters", "what": "Lets high frequencies through and stops DC. The corner is where the output has fallen by 3 dB.",
         "netlist": "RC high-pass\nV1 in 0 DC 0 AC 1\nC1 in out 100n\nR1 out 0 1k\n.end\n",
         "analysis": {"kind": "ac", "sweep": "dec", "points": 100, "start": 10, "stop": 1e5},
         "measures": [m("at", "v(out)", "Output at the corner", 1 / math.sqrt(2), 0.1, at=edge), m("phase", "v(out)", "Phase at the corner", 45, 0.1, at=edge), m("at", "v(out)", "Output ten times below the corner", 1 / math.sqrt(101), 0.1, at=edge / 10)],
         "formula": "f = 1 / (2 pi R C). Output = x / sqrt(1 + x^2), with x = frequency / f. At the corner that is 1/sqrt(2), and the output is 45 degrees early", "assumptions": ["Nothing is connected to the output", "The input is 1 V at every frequency"]},
        {"id": "zener", "name": "Zener regulator", "group": "Power", "what": "The input rises from 0 to 15 V. From about 6.2 V on, the Zener diode holds the output near 5.1 V.",
         "netlist": "Zener regulator\nV1 in 0 DC 12\nR1 in out 220\nD1 0 out DZ\nR2 out 0 1k\n.model DZ D(IS=1e-14 N=1 BV=5.1 IBV=20m)\n.end\n",
         "analysis": {"kind": "dc", "source": "V1", "start": 0, "stop": 15, "step": 0.05},
         "measures": [m("at", "v(out)", "Output at 5 V, too low to regulate", 5 * 1000 / 1220, 0.05, at=5), *(m("at", "v(out)", f"Output at {v} V", zener(v), 0.05, at=v) for v in (10, 12, 15))],
         "formula": "Below: Vin x R2 / (R1 + R2). Above: (Vin - Vz) / R1 = Vz / R2 + Iz, with Iz = IBV x e^((Vz - BV) / Vt), solved for Vz",
         "assumptions": ["The Zener model is made up: 5.1 V at 20 mA and a very sharp bend. A real one is softer, differs by 5% from part to part and moves with the temperature", "At 15 V the Zener takes about 40 mA and turns 0.2 W into heat. The model does not get warm"]},
        {"id": "common-emitter", "name": "Transistor amplifier", "group": "Amplifiers", "what": "One NPN transistor makes a small signal about 27 times larger and turns its sign around.",
         "netlist": "Common-emitter amplifier\nV2 in 0 DC 0 AC 1\nC1 in base 10u\nV1 vcc 0 DC 12\nR1 vcc base 47k\nR2 base 0 10k\nQ1 col base emit QX\nR3 vcc col 4.7k\nR4 emit mid 100\nR5 mid 0 900\nC2 mid 0 100u\nC3 col out 10u\nR6 out 0 10k\n.model QX NPN(IS=1e-14 BF=150)\n.end\n",
         "analysis": {"kind": "ac", "sweep": "dec", "points": 100, "start": 1, "stop": 1e5},
         "measures": [m("at", "v(out)", "Gain at 1 kHz", abs(gain_at(1000)), 0.2, at=1000), m("at", "v(out)", "Gain at 20 Hz", abs(gain_at(20)), 0.2, at=20), m("phase", "v(out)", "Phase at 20 Hz", math.degrees(math.atan2(gain_at(20).imag, gain_at(20).real)), 0.2, at=20)],
         "formula": f"First the current without a signal: Vb - Ib x Rb = Vbe + Ie x (R4 + R5), Vbe = Vt ln(Ic / Is), which gives Ic = {collector * 1000:.3f} mA. Then gm = Ic / Vt, and gain = -BF x Vb / Zin x (R3 beside R6), with Zin = BF / gm + (BF + 1) x Ze and every capacitor as 1 / (j 2 pi f C)",
         "assumptions": ["The input is 1 V in the calculation only. This analysis is for very small signals: a real output cannot leave the 12 V supply, so keep the real input below about 0.1 V", "The transistor is the simplest one: a fixed current gain of 150, no Early effect, no capacitances. A real one varies from part to part, and its gain falls at high frequencies"]},
        {"id": "boost", "name": "Boost converter", "group": "Power", "what": "A switch that is on for 60% of the time makes about 12 V from 5 V.",
         "netlist": "Boost converter, 100 kHz, on for 60% of the time\nV1 vin 0 DC 5\nL1 vin sw 100u IC=1.2\nS1 sw 0 gate 0 SX\nV2 gate 0 PULSE(0 5 0 10n 10n 5.99u 10u)\nD1 sw out DX\nC1 out 0 22u IC=12\nR1 out 0 25\n"
                    ".model SX SW(VT=2.5 VH=0 RON=10m ROFF=10meg)\n.model DX D(IS=1e-6 N=1 RS=0.02)\n.end\n",
         "analysis": {"kind": "tran", "step": 1e-7, "stop": 1e-2, "start": 0, "max_step": 1e-7, "uic": True},
         "measures": [m("avg", "v(out)", "Average output against Vin / (1 - D)", 12.5, 5, **{"from": 9e-3, "to": 1e-2}), m("avg", "v(out)", "Average output with the losses", lift, 0.5, **{"from": 9e-3, "to": 1e-2}),
                      m("avg", "i(l1)", "Average coil current", coil_amps, 0.5, **{"from": 9e-3, "to": 1e-2}), m("pp", "i(l1)", "Ripple of the coil current in the last period", swing, 1, **{"from": 9.99e-3, "to": 1e-2}),
                      m("pp", "v(out)", "Ripple of the output in the last period", lift / 25 * 0.6 / (100e3 * 22e-6), 2, **{"from": 9.99e-3, "to": 1e-2})],
         "formula": "Vout = Vin / (1 - D), D = 0.6. With the losses: Vin = D x I x Ron + (1 - D) x (Vout + Vd), I = Vout / (R x (1 - D)). Ripple of the coil = (Vin - I x Ron) x D / (f x L), of the output = Vout / R x D / (f x C)",
         "assumptions": ["5% is allowed against Vin / (1 - D) because that formula forgets the losses. The diode alone takes about 0.4 V. The second value counts the losses", "It starts near its final state, and the average is taken after 9 ms, eight times the 1.1 ms in which the slow swing dies away",
                         "The coil current never reaches 0. The formulas hold only then", "Nothing controls the switch here. With another load or input the output changes, and without a load it rises until a part breaks", "The capacitor has no resistance of its own. In a real circuit that makes the ripple larger"]},
        {"id": "pwm-load", "name": "MOSFET dims a load with PWM", "group": "Power", "what": "A MOSFET turns a 12 V heater or lamp on and off 1000 times a second, on for 30% of the time.",
         "netlist": "MOSFET PWM load\nV1 vcc 0 DC 12\nV2 vcc top DC 0\nR1 top drain 10\nM1 drain gate 0 0 MX\nV3 pin 0 PULSE(0 5 0 100n 100n 299.9u 1m)\nR2 pin gate 100\nR3 gate 0 100k\n.model MX NMOS(LEVEL=1 VTO=2 KP=5)\n.end\n",
         "analysis": {"kind": "tran", "step": 1e-6, "stop": 4e-3},
         "measures": [m("at", "i(v2)", "Load current when on", load, 0.1, at=1.5e-4), m("at", "v(drain)", "Voltage left across the MOSFET", left, 0.5, at=1.5e-4), m("avg", "i(v2)", "Average load current", 0.3 * load, 0.2, **{"from": 0, "to": 4e-3}), m("rms", "i(v2)", "RMS load current", math.sqrt(0.3) * load, 0.2, **{"from": 0, "to": 4e-3})],
         "formula": "On: KP x ((Vgs - Vto) Vds - Vds^2 / 2) = (12 V - Vds) / R1, Vgs = 5 V x R3 / (R2 + R3). Average = D x I, RMS = sqrt(D) x I. The heat in the load is RMS^2 x R1, so it is D times that of full power",
         "assumptions": [LEVEL1, "The load is a plain resistor. A motor or a relay is a coil and needs a diode: see the example with the coil", "A cold lamp takes many times its normal current for a moment. That is not in it", "The MOSFET has no gate capacitance here, so it switches as fast as the pin. In a real one the 100 ohm and the gate charge slow it down",
                         "V2 is 0 V. It is only there to measure the current"]},
        {"id": "battery", "name": "Charging a battery", "group": "Power", "what": "1 A until the battery is at 4.2 V, then a constant 4.2 V while the current fades away.",
         "netlist": "Battery charging, constant current then constant voltage\nB1 0 plus I={min(1,(4.2-v(plus))/1m)}\nV1 plus bat DC 0\nR1 bat cell 0.1\nC1 cell 0 3000\n.ic v(cell)=3\n.end\n",
         "analysis": {"kind": "tran", "step": 1, "stop": 4800},
         "measures": [m("at", "v(bat)", "Battery voltage after 20 minutes", 3 + 1200 / 3000 + 0.1, 0.05, at=1200), m("at", "i(v1)", "Current after 20 minutes", 1, 0.05, at=1200), m("at", "v(bat)", "Battery voltage near the end", 4.2 - 0.001 * math.exp(-(4500 - full) / fade), 0.05, at=4500),
                      m("at", "i(v1)", "Current one time constant after the change", math.exp(-1), 0.5, at=full + fade), m("avg", "i(v1)", "Average current", (full + fade * (1 - math.exp(-(4800 - full) / fade))) / 4800, 0.1, **{"from": 0, "to": 4800})],
         "formula": f"First V = 3 V + I x t / C + I x R1. The change comes at t = (4.2 V - I x (R1 + Ro) - 3 V) x C / I = {full:.0f} s. After it I = 1 A x e^(-(t - {full:.0f} s) / ((R1 + Ro) x C)), with Ro = 1 mohm of the charger",
         "assumptions": ["The battery model is very simple: a capacitor of 3000 F, which takes 1 Ah between 3.0 and 4.2 V, behind 0.1 ohm. The voltage of a real lithium cell does not rise in a straight line, and its resistance changes with charge, age and temperature. So the times here are not those of your battery",
                         "The charger is a formula, not a chip. It does not stop at a low current, does not start gently and knows no temperature", "Never charge a lithium cell from this circuit. A real charger needs a charging chip and the limits from the cell's datasheet"]},
    ]


EXAMPLES = _all()
