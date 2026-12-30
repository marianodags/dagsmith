# Checks of the circuit simulation

Checked on 2026-12-29 with ngspice 47 from KiCad 10.0, on this computer. These checks show that Dagsmith and ngspice solve simple circuits as the formulas do. They prove nothing about a real circuit: the parts are simple models, and nobody measured anything.

## Known answers

Python works out each expected value from the formula in `spice_examples.py`. The simulator never supplies one. T is 300.15 K (27 degrees C), so Vt = kT/q = 25.865 mV.

| Example | Measure | Formula | Simulated | Allowed |
|---|---|---|---|---|
| Voltage divider | Output | 3.83673 V | 3.83673 V | 0.01% |
| | Current of the source | -816.327 uA | -816.327 uA | 0.01% |
| Capacitor charges | After 1 ms | 3.16060 V | 3.16060 V | 0.1% |
| | Rise time | 2.19722 ms | 2.19681 ms | 0.5% |
| RC low-pass | Corner | 1591.549 Hz | 1591.549 Hz | 0.1% |
| | Phase there | -45 degrees | -45.000 degrees | 0.1% |
| R, L and C in series | Resonance | 5032.92 Hz | 5033.0 Hz | 0.05% |
| | Voltage there | 1 V | 1.00000 V | 0.01% |
| | Upper -3 dB frequency | 5891.22 Hz | 5891.22 Hz | 0.05% |
| Inverting amplifier | Output | -0.999890 V | -0.999890 V | 0.001% |
| Half-wave rectifier | Peak | 9.28724 V | 9.28723 V | 0.05% |
| | Average | 2.83481 V | 2.84326 V | 1% |
| MOSFET and coil | Coil current | 1.17965 A | 1.17960 A | 0.1% |
| | Voltage across the MOSFET | 0.203511 V | 0.203503 V | 0.5% |
| | Peak at switch-off | 12.4206 V | 12.4309 V | 0.5% |
| Buck converter | Average against D x Vin | 6 V | 5.80616 V | 5% |
| | Average with the losses | 5.80117 V | 5.80616 V | 0.5% |
| | Lowest coil current | 1.00555 A | 1.00435 A | 1% |
| | Ripple, one period | 0.309361 A | 0.309453 A | 1% |
| CMOS inverter | Output at half of the supply | 2.5 V | 2.49892 V | 0.5% |
| | Output, low input | 5 V | 4.99994 V | 0.1% |
| | Supply minus output, high input | 5 V | 5.00000 V | 0.1% |
| NAND gate | Output for 00, 10, 01 | 5 V | 5.00000, 5.00000, 5.00005 V | 0.1% |
| | Supply minus output for 11 | 5 V | 5.00000 V | 0.1% |
| Pin lights an LED | LED current | 4.50529 mA | 4.50529 mA | 0.1% |
| | Voltage at the pin | 3.16484 V | 3.16484 V | 0.1% |
| | Average current | 2.25264 mA | 2.25071 mA | 0.5% |
| Thermistor and relay | Sensor voltage, cold | 2.5 V | 2.50001 V | 0.1% |
| | Voltage across the MOSFET, cold | 5 V | 5.00000 V | 0.1% |
| | Sensor voltage, warm | 4.00443 V | 4.00443 V | 0.1% |
| | Coil current, warm | 71.3268 mA | 71.3267 mA | 0.1% |
| | Peak at switch-off | 5.85618 V | 5.86091 V | 0.5% |
| Noise of a resistor | Density at 1 kHz | 4.07137 nV/√Hz | 4.07137 nV/√Hz | 0.1% |
| | 1 Hz to 10 kHz | 407.117 nV | 407.117 nV | 0.1% |

## Where the formulas come from

- **Divider:** Vin x R2 / (R1 + R2). SPICE counts the current into the + pin of a source, so it is negative.
- **Capacitor:** 5 V x (1 - e^(-t/RC)). Rise time: ln(9) x RC.
- **Low-pass:** 1 / (2 pi R C).
- **R, L and C:** f0 = 1 / (2 pi sqrt(LC)), Q = sqrt(L/C) / R, upper edge = f0 x (sqrt(1 + 1/(4 Q^2)) + 1/(2 Q)). The points are 1 Hz apart.
- **Amplifier:** -Vin x (R2/R1) / (1 + (1 + R2/R1)/A), A = 100000. The op-amp is an ideal controlled source.
- **Rectifier:** the peak solves v = 10 V - n Vt ln(I/Is + 1). The average is the area of (10 sin x - Vd) above 0, over a whole period. It uses the diode voltage at the peak for the whole half wave. At small currents that voltage is lower, so the simulation gives a little more. That is why 1% is allowed.
- **MOSFET and coil:** KP x ((Vgs - Vto) Vds - Vds^2/2) = (12 V - Vds) / R, solved for Vds. At switch-off the diode carries the coil current: 12 V + Vd.
- **Buck:** D x Vin forgets the diode. Its 0.4 V for half of the time lowers the output by about 0.2 V, 3%. That is why 5% is allowed there. The second value counts the losses: (D x Vin - (1 - D) x Vd) / (1 + D x Ron/R). Ripple: (Vout + Vd) x (1 - D) / (f L).
- **Logic:** the truth table. A low output is measured as the distance to the supply, because a percentage of 0 means nothing. The inverter switches at half of the supply because both MOSFETs are equally strong.
- **LED:** 3.3 V = I x (30 + 330 ohm) + Vd, solved for I. The 30 ohm of the pin is a guess. No firmware runs in it: the pin is a voltage source that switches at fixed times.
- **Thermistor:** R = 10k x e^(3950 x (1/T - 1/298.15 K)), then the divider, then the MOSFET as above with a 70 ohm coil. The temperature jumps, made by two fixed resistors and a switch.
- **Noise:** sqrt(4 k T R), and times sqrt(the width) over a range.

## One miss and its reason

The ripple of the buck converter was first 1.5% above the formula. Smaller steps did not change it. The reason was the measuring window: over 100 periods it also counted a slow swing of about 5 mA from the start. Read in one single period, the ripple fits within 0.1%. The tolerance is 1%.

## Other live checks

- Average, RMS and maximum of the rectifier agree with ngspice's own `.meas` within 0.1%.
- The pump switch gives the same four values as the project's own simulation, within 0.01%.
- The four corners of a divider with 5% parts, and a filter with two capacitors, agree with the formulas. 200 Monte Carlo runs with one seed gave the same result twice.
- Two sources against each other, a function that does not exist and an unknown parameter each end as `failed`, with a reason and without a value.
- A long simulation was stopped after 120 seconds with the status `timed_out`. This was tried once by hand.

## Tests

`tests/test_electronics.py` has 119 tests. 20 of them run the real ngspice. All passed, together with the 27 tests of `test_platform.py`. The migration was tested from an empty database and from 0005 with a row that must survive.

## Not checked

- LTspice and QSPICE: never started. Their readers were tested with files that our test wrote. Real files can differ.
- ngspice as a separate program (`ngspice_con`): not installed here.
- Models from part makers, and circuits with more than a handful of parts.
- An exported netlist was never opened in LTspice.
- Any real circuit.
