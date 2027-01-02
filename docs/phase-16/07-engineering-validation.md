# Phase 16G — Engineering Validation and Simulation

**Audit scope:** Read-only inspection of the deterministic validators, simulation adapters, and existing tests. No hardware was connected or activated. No physical measurements or live external simulator run were performed for this report.

## Evidence and execution

- Executed `backend/tests/test_engineering_validation.py` with the repository virtual environment: **4 passed**, with one Starlette/httpx deprecation warning. The tests exercise the Studio reference validator in-process.
- Inspected, but did not execute, the specialist, electronics, firmware simulation, EDA, PCB, and Microfactory SPICE suites. Several integration cases in those suites are explicitly marked `live` and need locally installed tools.
- The tests use the repository's isolated test configuration for database-backed cases. This report did not open or modify the workstation database.
- This check did not establish whether ngspice or KiCad is installed on the workstation, and does not report live simulator results.

## Implemented validation paths

### Embedded Studio reference design

`backend/dagsmith/studio.py` exposes two curated board profiles: classic ESP32 Dev Module (`esp32dev`) and classic Arduino Nano ATmega328P (`nanoatmega328`). The ESP32 profile lists a limited set of pins and marks GPIO34–39 as input-only/no internal pull-up. The Nano profile lists digital pins 2–12. The code itself warns that ESP32 board variants can differ. Studio accepts only these two profile IDs; it is not a general ESP32-family capability database.

`evaluate()` constructs one fixed button-and-LED topology from the input pins and resistor value, then calls `engineering_validation.validate_reference()`. That validator computes:

- **E-PIN-01/02/03:** selected LED pin is marked output-capable, button pin has a curated internal pull-up, and pins differ.
- **E-LED-01:** estimated current using `(nominal profile voltage − assumed 1.8 V LED drop) / resistor`, with a 10 mA design target.
- **E-WIRE-01:** the generated LED path includes a series resistor and no detected resistor bypass.
- **E-WIRE-02:** LED cathode returns to board ground and the anode is not grounded.
- **E-WIRE-03:** button signal/return and shared-ground relationships, with a signal-to-ground short check.
- **E-WIRE-04:** LED and button signal nets are distinct.

These are deterministic topology and arithmetic checks on the generated reference wiring. Studio's request schema does not accept arbitrary nets, components, GPIO electrical characteristics, or measured part values, so this is not a general schematic rule checker. Findings explicitly identify digital-only evidence. The LED current result assumes a fixed 1.8 V forward drop and nominal rail. **E-LED-02** asks the user to verify actual component ratings and resistor power.

The code explicitly leaves **E-POWER-01** (power budget), **E-LEVEL-01** (actual logic thresholds), and **F-BUILD-01** (firmware compilation) `not_checked`; **P-TEST-01** remains `requires_physical_verification`. A passing Studio preview therefore does not establish electrical safety, board compatibility, compilation, or physical behavior. A passing design can generate a PlatformIO project and wiring/BOM files; its generated README says compilation and upload were not verified and no upload is performed (`studio.py`, `evaluate`; `engineering_validation.py`, `validate_reference`).

### Specialized watering-circuit checks

`backend/dagsmith/circuit.py` implements checks for a constructed, specialized watering/pump circuit, not arbitrary user circuits. `build()` assembles known components and nets from researched part records; `check()` evaluates that structure and those facts. Implemented checks include:

- loose nets and common ground;
- fixed supply/controller/display/capacitor wiring;
- min/max supply voltage for known sensor, display, and motor records;
- duplicate GPIO nets, GPIO use on rails/ground, selected ESP32 boot/flash/serial pins, ADC1 for the soil sensor, output capability, GPIO voltage limits, and direct load connections;
- sensor pull-down and display I2C pull-up resistor ranges;
- pump transistor, gate limiting/pull-down, flyback diode, manual switch, fuse, board supply path, and estimated supply/load budget;
- warnings for unconfirmed researched facts and the 3.3 V current limit, which is deliberately not passed as verified.

The code uses explicit constants and curated topology assumptions, including a 20 mA project limit, a 3× motor startup factor, and a 3 A supply model. Checks are only meaningful for the known component kinds and expected circuit shape. `plan_mismatch()` scans text for voltage requests above 5.5 V; it is a text warning, not a voltage analysis of arbitrary wiring.

### Scenario coverage

| Requested scenario | Implemented behavior and evidence | Result / limit |
|---|---|---|
| 5 V signal connected to a 3.3 V-only input | The specialized circuit checker compares its known GPIO net voltage against the researched controller `gpio_max_v` and recognizes fixed rails such as `+5V`; specialist tests include moving the OLED pull-up R3 to `+5V` and expecting a voltage failure (`circuit.check`; `tests/test_specialists.py`, damaged-circuit cases). | **Covered for the specialized known wiring and represented facts.** No test establishes a generic detector for arbitrary nets/components. Studio has no arbitrary signal topology input. |
| LED without current-limiting resistor | Studio calculates estimated current from its required resistor value and emits a fixed series-topology check. Its request schema requires 100–10,000 Ω, and it creates the resistor itself. | **Partially covered.** There is no missing-resistor input path in Studio, and the check cannot verify a real selected LED or resistor rating. |
| Invalid/unsupported GPIO | Studio checks selected pin metadata in its two curated profiles. The specialized ESP32 checker handles input-only GPIO and tests GPIO reassignment to GPIO35. | **Covered within each curated profile/specialized workflow.** Not universal across ESP32 variants or board revisions. |
| ESP32 boot-strapping conflict | The specialized checker rejects GPIOs in its fixed `STRAPPING` set; tests include reassignment to GPIO12. | **Covered in the watering-circuit ESP32 rule set.** Studio's `esp32dev` profile does not independently check strap-pin conflicts for its generated LED/button reference. |
| Missing ground | Studio checks the button and LED ground relationships. Specialized circuit checks require a common GND and tests damage a sensor ground. | **Covered for modeled topologies.** Does not infer arbitrary connector/reference-ground behavior. |
| Incompatible component voltage requirements | Specialized circuit checks known sensor/display/motor voltage against researched min/max facts. | **Covered when the known part record has the expected facts.** Not a universal component compatibility engine; unknown specifications cannot be treated as validated. |
| Invalid connection references | Studio topology operates on generated terminal names; specialized circuit assembles nets from its fixed parts and checks that each net has at least two endpoints. | **Partial.** No general parser/validator for arbitrary component-pin references was established by this inspection. |
| Missing component metadata | Specialized checks read required facts directly from researched part records. Research and not-covered reporting exist, but no general safe fallback for arbitrary missing fields was established. | **Not established as a general validation rule.** A missing required fact may block computation; no claim of comprehensive graceful handling. |

Evidence tests in `backend/tests/test_engineering_validation.py` verify the Studio baseline and explicit cases for a bypassed resistor/missing ground, reversed LED polarity, and joined signal nets. Those four tests passed in this audit. The specialist damage cases above were inspected, not executed here.

## Simulation and EDA classification

### Studio DC estimate

`studio.simulation_plan()` creates a one-operating-point SPICE netlist for an ideal fixed-drop LED model based on the saved snapshot. The button, GPIO impedance, temperature, tolerances, and actual component models are omitted. `simulate_design()` submits that plan to the existing electronics run service. The plan is an assumption-based circuit model, not a physical test; this audit did not submit a simulation run.

### General SPICE workbench

`backend/dagsmith/spice.py` has a parser/normalizer, simulator adapter registry, bounded variation handling, result parsing, and a `simulate()` path that invokes a discovered external executable (or ngspice library path) in a temporary working directory. When a real tool is invoked and returns accepted output, measurements are derived from simulator result data; Dagsmith does not label a missing/failed/timed-out run as success. The registry itself distinguishes adapters whose real-tool behavior was verified from adapters whose outputs were only tested using files made to resemble simulator output, and adds a warning for an unverified real adapter.

Existing tests include deterministic parser/measurement/formula checks, fake stand-in process outputs, and `live` cases for real ngspice. Those categories are not interchangeable: stand-in tests validate adapter behavior, while the live tests are the ones that can establish a real simulator integration. No live case was run for this audit. LTspice/QSPICE adapter behavior should not be represented as verified live integration based solely on the stand-in tests.

### Firmware and pump-switch simulation

`backend/dagsmith/simulation.py` contains two separated paths:

1. Firmware logic: it compiles the project's `control.h`/`config.h` with a C++ harness and runs seven scenarios using invented soil/sensor/pump inputs. This is an executable firmware-logic test, not circuit simulation or plant validation. The implementation labels the assumptions and rejects incomplete/unparseable output.
2. Pump switch: it builds a netlist and runs ngspice when available. The netlist uses generic transistor/diode models and assumed pump, parasitic, and wiring values. If ngspice is unavailable, it records `not_run`; successful output still applies only to those assumptions.

The corresponding tests include monkeypatched tool results and separately marked live ngspice/library tests. No compiler-backed simulation or live ngspice run was performed in this Phase 16G check.

### KiCad ERC and PCB

`backend/dagsmith/eda.py` can invoke KiCad ERC in a temporary directory and parse its report; without a usable KiCad executable, the result stays `not_checked`/unavailable rather than becoming a clean check. `backend/dagsmith/pcb.py` contains deterministic placement/routing logic and then uses KiCad for board export/DRC where available. Its report parser distinguishes unrouted/errors/rule-check outcomes. Unit tests use stand-ins; real KiCad tests are marked live. A KiCad DRC result would establish only the rules included in that tool/configuration, not electrical safety or physical manufacturability. No KiCad run was performed for this report.

## Reproducibility and limitations

- Studio's current calculations are deterministic for the same input/profile and rely on hard-coded profile facts and assumptions. The four executed tests cover selected expected cases, not all rule combinations.
- SPICE outputs, when produced by a real simulator, depend on the submitted netlist, simulator/model version, and configured tolerances. Some simulator adapter tests use stand-ins. A record or exported netlist by itself is not evidence that a simulator ran.
- Firmware harness output depends on its generated scenario inputs and actual compiler/run path; it does not model the physical sensor, pump, display, watchdog, or wiring.
- Specialized circuit checks use modeled parts/researched facts and fixed design assumptions. No evidence here establishes a universal 5 V-to-3.3 V checker, arbitrary component metadata validation, or support for every ESP32 variant.
- No firmware was flashed; no circuit was powered; no physical measurement, KiCad live ERC/DRC, or live SPICE run was performed.

## Conclusion

The repository contains real deterministic checks for a small Studio reference design and a separate, more extensive set of rules for a specialized watering/pump circuit. It also contains paths that can invoke real ngspice and KiCad tools, plus executable firmware logic simulation. Those paths clearly differ from deterministic estimates, test stand-ins, and saved records. The only validation tests executed for this report were the four Studio validator tests; real simulator availability and results remain unverified. Do not interpret any software check or modeled simulation as proof of electrical safety or physical operation.
