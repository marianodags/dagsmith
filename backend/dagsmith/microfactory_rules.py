"""What the Microfactory's electronics must obey: parts, calculations, wiring rules, safety and bench steps. Everything reads microfactory_circuit.WIRING.

Nobody has built or measured any of this. A number comes from FACT (a maker's page) or from ASSUMED, and the text says which.
"""
import math

from . import microfactory, twin
from .calculators import belt_tension
from .microfactory_circuit import (BEAMS, C_BULK, C_MOTOR, C_SERVO, FUSE_A, R_BLEED, R_BOTTOM, R_DARK, R_ENC_BOTTOM, R_ENC_TOP, R_HEAD, R_ILIM, R_LED, R_RAIL_BOTTOM, R_RAIL_TOP, R_SUP_BOTTOM, R_SUP_TOP, STOP_SETTLE_MS, V5, V33, VIN, WIRING)
from .power_supply import _calc, _farad, _nets, _ohm, _part, fact

# --- parts, with what their makers say ---

MOTOR_SPECS = "https://www.pololu.com/product/4885/specs"
PARTS = [
    _part("motor", "Pololu 4885, 47:1 25Dx67L mm LP 12V gear motor with 48 CPR encoder", "Drives the conveyor belt",
          "https://www.pololu.com/product/4885",
          fact("No-load speed", "120 rpm at 12 V, typical, +/-20%", "", "No-load speed @ 12V: | 120 rpm", url=MOTOR_SPECS),
          fact("No-load current", "0.060 A at 12 V with encoder, typical, +/-50%", "", "No-load current @ 12V: | 0.060 A", url=MOTOR_SPECS),
          fact("Stall current", "0.90 A at 12 V, theoretical extrapolation, no tolerance given", "", "Stall current @ 12V: | 0.90 A", url=MOTOR_SPECS),
          fact("Stall torque", "4.8 kg.cm at 12 V = 0.47 Nm (converted), theoretical extrapolation", "", "Stall torque @ 12V: | 4.8 kg·cm", url=MOTOR_SPECS),
          fact("Torque at best efficiency", "0.73 kg.cm = 0.072 Nm (converted) at 99 rpm and 0.16 A", "", "Torque at max efficiency: | 0.73 kg·cm", url=MOTOR_SPECS),
          fact("Gear ratio", "46.85:1", "", "Gear ratio: | 46.85:1", url=MOTOR_SPECS),
          fact("Encoder counts per output turn", "2248.86, counting both edges of both channels", "", "which provides 2248.86 counts per revolution of the gearbox’s output shaft"),
          fact("Encoder counts, one edge of one channel", "12 per motor-shaft turn, so 562.2 per output turn (calculated)", "", "results in 12 counts per revolution of the motor shaft"),
          fact("Encoder supply range", "3.5 V to 20 V, at most 10 mA. The ESP32 3.3 V rail is below the stated minimum", "", "between 3.5 and 20 V and draws a maximum of 10 mA"),
          fact("Encoder output high level", "Equal to encoder Vcc, so 5 V when fed from 5 V: must be shifted down for the ESP32", "", "The A and B outputs are square waves from 0 V to Vcc"),
          fact("Wire colours", "Red and black motor, green encoder GND, blue encoder Vcc, yellow A, white B", "", "Blue | encoder Vcc (3.5 V to 20 V)"),
          fact("Continuous load advice", "Use 25% or less of the stall current, so about 0.22 A (calculated)", "", "brushed DC motor operation is 25% or less of the stall current"),
          fact("Encoder output type (push-pull, or open collector with pull-up) and drive strength", "Not found: the page and PDF only show square waves from 0 V to Vcc. Measure before choosing divider resistors", confirmed=False)),
    _part("motor_driver", "TI DRV8871 (DRV8871DDAR, 8-pin HSOP PowerPAD)", "Switches the conveyor motor",
          "https://www.ti.com/lit/ds/symlink/drv8871.pdf",
          fact("Supply range VM", "6.5 V to 45 V recommended", 4, "VM Power supply voltage 6.5 45 V"),
          fact("VM absolute maximum", "50 V", 3, "Power supply voltage (VM) –0.3 50 V"),
          fact("Peak output current", "3.6 A, limited by heat and PCB", 4, "Ipeak Peak output current(2) 0 3.6 A"),
          fact("Current limit formula", "ITRIP (A) = VILIM (kV) / RILIM (kohm), Equation 1. The equation is garbled in text extraction; the worked example confirms it (64/32 = 2)", 9, "if RILIM = 32 kΩ, the DRV8871 device limits motor current to 2 A"),
          fact("VILIM constant min / typ / max", "59 / 64 / 69 kV at IOUT = 1 A", 5, "IOUT = 1 A 59 64 69 kV"),
          fact("Smallest RILIM", "15 kohm", 9, "The minimum allowed RILIM is 15 kΩ"),
          fact("Input low threshold VIL", "0.5 V maximum", 5, "VIL Input logic low voltage 0.5 V"),
          fact("Input high threshold VIH", "1.5 V minimum", 5, "VIH Input logic high voltage 1.5 V"),
          fact("Highest input voltage", "5.5 V recommended, 7 V absolute maximum", 4, "VI Logic input voltage (IN1, IN2) 0 5.5 V"),
          fact("Internal pulldowns on IN1 and IN2", "100 kohm to GND, typical", 5, "RPD Pulldown resistance To GND 100 kΩ"),
          fact("Both inputs low", "Motor coasts, bridge is High-Z, sleep after about 1 ms. This is coasting, not braking", 8, "0 0 High-Z High-Z Coast; H-bridge disabled to High-Z (sleep entered after 1 ms)"),
          fact("Bypass capacitor", "0.1 uF from VM to ground, plus bulk", 3, "Connect a 0.1-µF bypass capacitor to ground, as well as sufficient bulk capacitance"),
          fact("Bulk capacitor", "47 uF in the typical application drawing. TI says the right size needs system testing", 11, "47 µF0.1 µF"),
          fact("Pin 1 GND", "Logic ground", 3, "GND 1 PWR Logic ground"),
          fact("Pins 2 and 3", "2 = IN2, 3 = IN1", 3, "1GND 2IN2 3IN1 4ILIM"),
          fact("Pin 4 ILIM", "Resistor to ground", 3, "ILIM 4 I Current limit control Connect a resistor to ground"),
          fact("Pin 5 VM", "Motor supply", 3, "VM 5 PWR 6.5-V to 45-V power supply"),
          fact("Pins 6, 7 and 8", "6 = OUT1, 7 = PGND, 8 = OUT2", 3, "6 OUT1 5 VM Thermal Pad 8 OUT2 7 PGND"),
          fact("Thermal pad", "Connect to board ground, with large ground areas and vias", 3, "Connect to board ground. For good thermal dissipation, use large ground planes"),
          fact("Thermal resistance, junction to ambient", "41.1 C/W (TI figure for its test board; yours will differ)", 4, "RθJA Junction-to-ambient thermal resistance 41.1 °C/W"),
          fact("RDS(on) high side typ / max", "307 / 360 mohm at VM = 24 V, 1 A", 5, "fPWM = 25 kHz 307 360 mΩ"),
          fact("RDS(on) low side typ / max", "258 / 320 mohm at VM = 24 V, 1 A", 5, "fPWM = 25 kHz 258 320 mΩ"),
          fact("Undervoltage lockout, falling", "Triggers at 6.1 V typ, 6.4 V max", 5, "VM falls until UVLO triggers 6.1 6.4")),
    _part("servo", "FEETECH FS5106B standard servo (Pololu item 3425)", "Turns the sorting chute",
          "https://www.pololu.com/file/0J1432/FS5106B-specs.pdf",
          fact("Stall current", "1.8 A at 4.8 V, 2.2 A at 6 V (about 1.9 A at 5 V by interpolation). Maker sheet A/0 of 2021-07-29. An older sheet still online (V1.0, Octopart) says 0.98 and 1.1 A: do not design from it", 3, "Stall Current (at locked) 1.8A 2.2A"),
          fact("Stall torque", "4.8 kg.cm at 4.8 V, 6 kg.cm at 6 V = 0.47 / 0.59 Nm (converted)", 3, "Stall Torque (at locked) 4.8kg.cm 6kg.cm"),
          fact("Rated torque", "1.6 kg.cm at 4.8 V, 2 kg.cm at 6 V = 0.16 / 0.20 Nm (converted): the continuous figure", 3, "1.6kg.cm 2kg.cm"),
          fact("Rated current", "600 mA at 4.8 V, 800 mA at 6 V", 3, "Rated Current 600mA 800mA"),
          fact("Current while moving without load", "140 mA at 4.8 V, 160 mA at 6 V", 3, "( no load) 140mA 160mA"),
          fact("Input voltage range", "4 V to 8.4 V", 3, "Input Voltage 4V-8.4V"),
          fact("Signal high level", "2 V to 5 V, so a 3.3 V ESP32 pin is enough. Pololu also says it works with 3.3 V", 7, "Signal high Voltage 2V-5V"),
          fact("Signal low level", "0 to 0.45 V", 7, "Signal Low Voltage 0.0V-0.45V"),
          fact("Pulse range", "500 to 2500 us for 180 +/-5 degrees", 7, "Pulse Width 500us-2500us"),
          fact("Pulse period", "20 ms", 7, "Signal Period 20ms"),
          fact("Wire order", "1 = signal, 2 = Vcc, 3 = GND", 4, "Pin Definition 1 Signal 2 Vcc 3 GND")),
    _part("regulator_logic", "Pololu D36V28F5, 5 V step-down (item 3782)", "12 V to 5 V for the ESP32",
          "https://www.pololu.com/product/3782",
          fact("Input range", "5.3 V to 50 V, plus dropout", "", "Input voltage: 5.3 V to 50 V"),
          fact("Output voltage", "5 V, 4% accuracy", "", "Output voltage: 5 V with 4% accuracy"),
          fact("Continuous output current, stated", "2.5 A to 4 A depending on input voltage, typical", "", "Typical maximum continuous output current: 2.5 A to 4 A"),
          fact("Continuous output current at 12 V in", "About 4.0 A, read by eye from the maker's graph (typical, room temperature, still air). A picture, so no line can prove it", confirmed=False),
          fact("Reverse-voltage protection", "Yes, to -40 V", "", "reverse voltage protection up to 40 V"),
          fact("Pins", "EN, VIN, GND, GND, VOUT in that order along the edge, PG inboard beside EN. Order read from the maker's bottom-view photo", "", "power good (PG), enable (EN), input voltage (VIN), output voltage (VOUT)"),
          fact("Enable pin", "On by default; EN below 1.2 V turns it off. Pulled up to VIN by 100 kohm, so never tie EN to an ESP32 pin", "", "reducing the voltage on the EN pin below 1.2 V"),
          fact("Board size", "17.8 x 20.3 x 8.8 mm", "", "(17.8 mm × 20.3 mm × 8.8 mm)")),
    _part("beam_sensor", "TT Electronics OPB100Z (OPB100-EZ emitter + OPB100-SZ phototransistor)", "Five light beams across the belt and bins",
          "https://www.ttelectronics.com/TTElectronics/media/ProductFiles/Datasheet/OPB100.pdf",
          fact("On-state collector current", "5 mA minimum at VCE = 5 V and light of 1.7 mW/cm2. The test is stated as light intensity, NOT as LED current and distance", 2, "Collector Current 5 - - mA VCE = 5 V, EE = 1.7 mw/cm2"),
          fact("Guaranteed collector current at a given LED current and distance", "Not found: only a typical curve is given", confirmed=False),
          fact("Typical collector current, LED at 20 mA", "About 8.7 mA at 1 in, 2.3 mA at 2 in, 1.0 mA at 3 in, 0.54 mA at 4 in, 0.24 mA at 6 in, 0.08 mA at 12 in. Measured off the plotted curve, typical only", 3, "Output Current vs. Distance"),
          fact("Typical collector current, LED at 50 mA", "About 17.9 mA at 1 in, 5.0 mA at 2 in, 2.2 mA at 3 in, 1.3 mA at 4 in, 0.59 mA at 6 in, 0.20 mA at 12 in. Measured off the plotted curve, typical only", 3, "Typical Output Current (mA) IF=20 mA IF=50 mA"),
          fact("VCE(sat)", "0.4 V maximum at IC = 400 uA, 1.7 mW/cm2", 2, "Collector-Emitter Saturation Voltage - - 0.4 V IC = 400 μA"),
          fact("Collector dark current", "100 nA maximum at VCE = 10 V", 2, "ICEO Collector Dark Current - - 100 nA"),
          fact("LED forward voltage", "1.0 V min, 1.7 V max at 20 mA; no typical value in the table", 2, "VF Forward Voltage 1.0 - 1.7 V IF = 20 mA"),
          fact("LED maximum current", "100 mA DC", 2, "Forward DC Current 100 mA"),
          fact("LED maximum reverse voltage", "2 V: a swapped LED is easily damaged", 2, "Reverse DC Voltage 2 V"),
          fact("LED wires", "Red = anode, black = cathode (read by eye from the drawing on page 1). Check with a meter", "1", confirmed=False),
          fact("Phototransistor wires", "White = collector, green = emitter (read by eye from the drawing on page 1). Check with a meter", "1", confirmed=False)),
    _part("reverse_mosfet", "onsemi FDS4435BZ P-channel MOSFET, SO-8", "Reverse polarity protection on the 12 V input",
          "https://www.onsemi.com/pdf/datasheet/fds4435bz-d.pdf",
          fact("VDS maximum", "-30 V", 1, "VDS Drain to Source Voltage −30 V"),
          fact("VGS maximum", "+/-25 V", 1, "VGS Gate to Source Voltage ±25 V"),
          fact("RDS(on) at -10 V", "16 mohm typ, 20 mohm max at -8.8 A, 25 C. At 5 A: up to 0.10 V and 0.5 W (calculated)", 2, "VGS = −10 V, ID = −8.8 A 16 20 m"),
          fact("RDS(on) at -10 V, 125 C", "22 mohm typ, 28 mohm max", 2, "VGS = −10 V, ID = −8.8 A, TJ = 125°C 22 28"),
          fact("Continuous drain current", "-8.8 A at 25 C on the note 1a board", 1, "8.8 A, 20 m"),
          fact("Thermal resistance, junction to ambient", "50 C/W on the note 1a board", 1, "Ambient (Note 1a) 50"),
          fact("Pinout", "Pins 1, 2, 3 = source, 4 = gate, 5 to 8 = drain. From the electrical connection drawing, by the position of its labels", 1, "81 72 63 54 D D D D S S S G")),
    _part("tvs", "Vishay SMBJ15A, one-directional, 600 W, SMB", "Clamps spikes on the 12 V rail",
          "https://www.vishay.com/docs/88392/smbj.pdf",
          fact("Stand-off voltage", "15 V, leakage 1 uA max", 2, "(+)SMBJ15A LM BM 16.7 18.5 1.0 15 1.0"),
          fact("Breakdown voltage", "16.7 V min, 18.5 V max at 1 mA. Chosen over SMBJ13A (14.4 V min) because the adapter may reach 16.2 V before it shuts down", 2, "(+)SMBJ15A LM BM 16.7 18.5 1.0"),
          fact("Clamping voltage and current", "24.4 V max at 24.6 A (10/1000 us pulse)", 2, "1.0 15 1.0 24.6 24.4 0.088"),
          fact("Polarity", "The band marks the cathode, which goes to +12 V", 1, "for unidirectional types the band denotes cathode")),
    _part("emergency_stop", "Siemens SIRIUS ACT 3SU1100-1HB20-1PG0, 22 mm, 40 mm red mushroom, rotate to unlatch, 2 NC, screw terminals", "Cuts motor power directly",
          "https://assets.new.siemens.com/siemens/assets/api/uuid:eb294845-7df8-4167-924d-f74f878be33e/version:1565640995/chapter-11-pilot-devices.pdf",
          fact("Contacts", "0 NO, 2 NC, marked EMERGENCY STOP", 40, "0 2 EMERGENCY STOP 5 3SU1100-1HB20-1PG0"),
          fact("DC-13 (inductive) rating at 24 V", "3 A. Table for the 3SU1400 contact modules, not a line for this button article itself", 36, "At DC-13 - At 24 V A 3"),
          fact("DC-12 (resistive) rating at 24 V", "10 A. Same contact module table", 36, "At DC-12 - At 24 V A 10"),
          fact("Rating at 12 V DC", "Not found: the table starts at 24 V", confirmed=False),
          fact("Direct (positive) opening", "Yes, IEC 60947-5-1 Annex K", 40, "Positive opening according to IEC 60947-5-1, Annex K"),
          fact("Emergency stop standards", "ISO 13850 and IEC 60947-5-5", 40, "in accordance with ISO 13850 and IEC 60947-5-5"),
          fact("Latching", "Positive latching, rotate to release", 40, "With red mushroom, diameter 40 mm, with positive latching"),
          fact("Article's own current data sheet", "Not read: Siemens' data sheet server refused access. The source is Siemens Canada's 2019 catalogue; check the article is still sold", confirmed=False)),
    _part("adapter", "Mean Well GST60A12-P1J, 12 V 5 A 60 W desktop adapter", "Isolated mains to 12 V supply",
          "https://www.meanwell.com/Upload/PDF/GST60A/GST60A-SPEC.PDF",
          fact("Output", "12 V, 5 A, 60 W. Matched to the 12 V column of an eight-column table by its order", 2, "0 ~ 5A 60W 60W 60W 60W"),
          fact("Output voltage tolerance", "+/-3.0% (11.64 to 12.36 V, calculated); includes line and load. Fourth column = 12 V", 2, "VOLTAGE TOLERANCE Note.4 LINE REGULATION Note.5 LOAD REGULATION ±5.0% ±5.0% ±5.0% ±3.0%"),
          fact("Isolation, input to output", "3 kVAC withstand", 2, "I/P-O/P:3KVAC I/P-FG:2KVAC O/P-FG:0.5KVAC"),
          fact("Safety approval", "UL62368-1, TUV BS EN/EN62368-1; page 1 also shows IEC62368-1", 2, "UL62368-1, CSA C22.2 No.62368-1, TUV BS EN/EN62368-1"),
          fact("Output minus and mains earth", "Not connected", 3, "-V not connected to AC FG"),
          fact("Overload point", "105 to 150% of rated power, so about 5.25 to 7.5 A at 12 V (calculated)", 2, "105 ~ 150% rated output power"),
          fact("Overcurrent behaviour", "Hiccup, recovers by itself when the fault is gone", 2, "Hiccup mode, recovers automatically after fault condition is removed"),
          fact("Overvoltage shutdown", "12.6 to 16.2 V for the 12 V model (matched by column order); shuts down until power is cycled", 2, "7.8 ~ 10.2V 9.4 ~ 12.2V 12.6 ~ 16.2V"),
          fact("Plug", "P1J barrel, 5.5 mm outside, 2.1 mm inside, 11 mm long, centre positive", 3, "P1J 2.1 5.5 Pin Assignment C\"+\""),
          fact("Current rating of the plug or a matching jack", "Not found in this sheet: choose a jack rated 5 A or more", confirmed=False)),
    _part("esp32_chip", "Espressif ESP32 (chip datasheet v5.3)", "Pin and ADC limits of the controller",
          "https://www.espressif.com/sites/default/files/documentation/esp32_datasheet_en.pdf",
          fact("ADC1 channel 0", "GPIO36", 14, "GPIO36, ADC1_CH0"),
          fact("ADC1 channel 1", "GPIO37, not on the DevKitC V4 header", 14, "GPIO37, ADC1_CH1"),
          fact("ADC1 channel 2", "GPIO38, not on the DevKitC V4 header", 14, "GPIO38, ADC1_CH2"),
          fact("ADC1 channel 3", "GPIO39", 14, "GPIO39, ADC1_CH3"),
          fact("ADC1 channel 4", "GPIO32", 14, "GPIO32, ADC1_CH4"),
          fact("ADC1 channel 5", "GPIO33", 14, "GPIO33, ADC1_CH5"),
          fact("ADC1 channel 6", "GPIO34", 14, "GPIO34, ADC1_CH6"),
          fact("ADC1 channel 7", "GPIO35", 14, "GPIO35, ADC1_CH7"),
          fact("ADC useful range at highest attenuation", "150 to 2450 mV (Atten = 3, 11 dB; named 12 dB in newer ESP-IDF)", 44, "Atten = 3, effective measurement range of 150 ∼ 2450 mV"),
          fact("ADC total error at highest attenuation", "+/-60 mV after calibration with eFuse Vref", 44, "range of 150 ∼ 2450 mV ⚶60 60 mV"),
          fact("Supply pin absolute maximum", "3.6 V", 51, "Allowed input voltage ⚶0.3 3.6 V"),
          fact("Highest GPIO input", "VDD + 0.3 V, so 3.6 V at 3.3 V (calculated). From the DC characteristics table", 52, "VIH High-level input voltage 0.75 × VDD 1 — VDD 1 + 0.3 V"),
          fact("GPIO input absolute maximum", "Not found: the absolute maximum table lists only supply pins, total output current and storage temperature. Use VDD + 0.3 V as the limit", confirmed=False),
          fact("GPIO 34 to 39", "Input only, no internal pull resistors", 61, "GPIO pins 34-39 are input-only")),
    _part("controller_board", "ESP32-DevKitC V4", "Controller board",
          "https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html",
          fact("Only one power option at once", "Exactly one of USB, 5V + GND, or 3V3 + GND. Unplug the 5 V supply before connecting USB", "", "The power supply must be provided using one and only one of the options"),
          fact("What happens otherwise", "Damage to the board or the supply", "", "otherwise the board and/or the power supply source can be damaged"),
          fact("Power option used here", "5V and GND header pins", "", "5V and GND header pins"),
          fact("ADC1 pins on the header", "GPIO36, 39, 34, 35, 32, 33: six pins for the five beam sensors", "", "GPIO33, ADC1_CH5")),
]

# --- numbers from the makers, and the ones we assume ---

# value, unit, and the part and fact in PARTS it comes from. Typical values and values read off a curve say so there.
FACT = {
    "adapter_v": (12.0, "V", "adapter", "Output"), "adapter_a": (5.0, "A", "adapter", "Output"), "adapter_error": (0.03, "", "adapter", "Output voltage tolerance"),
    "overload_low": (5.25, "A", "adapter", "Overload point"), "overload_high": (7.5, "A", "adapter", "Overload point"), "shutdown_v": (16.2, "V", "adapter", "Overvoltage shutdown"),
    "clamp_v": (24.4, "V", "tvs", "Clamping voltage and current"),
    "q1_ohm": (0.028, "Ω", "reverse_mosfet", "RDS(on) at -10 V, 125 C"), "q1_kw": (50, "°C/W", "reverse_mosfet", "Thermal resistance, junction to ambient"), "q1_gate": (25, "V", "reverse_mosfet", "VGS maximum"),
    "stop_a": (3, "A", "emergency_stop", "DC-13 (inductive) rating at 24 V"),
    "motor_free": (0.060, "A", "motor", "No-load current"), "motor_stall": (0.90, "A", "motor", "Stall current"), "motor_torque": (0.47, "Nm", "motor", "Stall torque"), "motor_rpm": (120, "rpm", "motor", "No-load speed"),
    "motor_share": (0.25, "", "motor", "Continuous load advice"), "enc_turn": (562.2, "", "motor", "Encoder counts, one edge of one channel"), "enc_ma": (10, "mA", "motor", "Encoder supply range"),
    "vilim_low": (59, "kV", "motor_driver", "VILIM constant min / typ / max"), "vilim_usual": (64, "kV", "motor_driver", "VILIM constant min / typ / max"), "vilim_high": (69, "kV", "motor_driver", "VILIM constant min / typ / max"), "driver_a": (3.6, "A", "motor_driver", "Peak output current"),
    "rds_high": (0.360, "Ω", "motor_driver", "RDS(on) high side typ / max"), "rds_low": (0.320, "Ω", "motor_driver", "RDS(on) low side typ / max"), "driver_kw": (41.1, "°C/W", "motor_driver", "Thermal resistance, junction to ambient"),
    "driver_off": (6.1, "V", "motor_driver", "Undervoltage lockout, falling"), "driver_high": (1.5, "V", "motor_driver", "Input high threshold VIH"),
    "servo_move": (0.16, "A", "servo", "Current while moving without load"), "servo_48": (1.8, "A", "servo", "Stall current"), "servo_60": (2.2, "A", "servo", "Stall current"), "servo_max": (8.4, "V", "servo", "Input voltage range"), "servo_rated": (0.16, "Nm", "servo", "Rated torque"), "servo_high": (2.0, "V", "servo", "Signal high level"),
    "buck_error": (0.04, "", "regulator_logic", "Output voltage"), "buck_a": (2.5, "A", "regulator_logic", "Continuous output current, stated"), "buck_in": (5.3, "V", "regulator_logic", "Input range"),
    "led_low": (1.0, "V", "beam_sensor", "LED forward voltage"), "led_high": (1.7, "V", "beam_sensor", "LED forward voltage"), "led_ma": (100, "mA", "beam_sensor", "LED maximum current"),
    "vce": (0.4, "V", "beam_sensor", "VCE(sat)"), "near_20": (1.0, "mA", "beam_sensor", "Typical collector current, LED at 20 mA"), "near_50": (2.2, "mA", "beam_sensor", "Typical collector current, LED at 50 mA"),
    "far_20": (0.24, "mA", "beam_sensor", "Typical collector current, LED at 20 mA"), "far_50": (0.59, "mA", "beam_sensor", "Typical collector current, LED at 50 mA"),
    "adc_top": (2.45, "V", "esp32_chip", "ADC useful range at highest attenuation"), "adc_error": (0.060, "V", "esp32_chip", "ADC total error at highest attenuation"), "vih": (0.75, "", "esp32_chip", "Highest GPIO input"),
    "pin_max": (3.6, "V", "esp32_chip", "Highest GPIO input"),
}
# These come from no page we read. Every calculation that uses one says "assumed".
ASSUMED = {
    "wires": (0.1, "V", "lost in fuse, plug and wires"), "v33_error": (0.03, "", "error of the 3.3 V supply on the ESP32 board"), "efficiency": (0.85, "", "of both converters"),
    "esp_normal": (0.25, "A", "ESP32 board without Wi-Fi"), "esp_worst": (0.5, "A", "ESP32 board with Wi-Fi peaks"), "room": (40, "°C", "air inside the case"), "hot": (1.5, "", "driver resistance when hot, against 25 °C"),
    "tj": (150, "°C", "highest chip temperature"), "fuse_holds": (1.5, "", "x rating, slow 5 x 20 mm fuse"), "fuse_opens": (2.1, "", "x rating, within minutes"), "vil": (0.25, "", "x 3.3 V, read as off"),
    "elko": (0.2, "", "error of the big capacitors"), "plug_a": (3, "A", "one pin of a small plug or pin header"), "schottky": (0.24, "V", "drop of D4 at 0.1 mA"), "pull_up": (10_000, "Ω", "in the encoder, if it has only that"),
}
R_ERROR = 0.01  # the resistors are ordered with 1 %
NEAR_MM, FAR_MM = 76, 152  # 3 and 6 inches, two points of the maker's curve. The design does not fix the distance yet
PIN_MAX = FACT["pin_max"][0]


def _n(key: str) -> float:
    return (FACT if key in FACT else ASSUMED)[key][0]


def _say(key: str) -> str:
    value, unit = (FACT if key in FACT else ASSUMED)[key][:2]
    text = f"{value * 100:.3g} %" if key.endswith("_error") and not unit or key in ("elko", "efficiency") else f"{value:g} {unit}".strip()
    return text if key in FACT else f"{text}, assumed"


def _value(ref: str) -> float:
    """Ohm or farad of a part, as it stands in the wiring."""
    return next(c.get("ohm") or c["farad"] for c in WIRING if c["ref"] == ref)


def divider(volts: float, top: float, bottom: float, error: float = 0) -> float:
    """The voltage in the middle. `error` > 0 gives the highest one with these tolerances, < 0 the lowest."""
    return volts * bottom * (1 + error) / (bottom * (1 + error) + top * (1 - error))


def beam_volts(head: float) -> dict[str, float]:
    """Highest and lowest signal of a light beam. R_DARK lies across the phototransistor, and `head` in series with both."""
    e, high, low = R_ERROR, V33 * (1 + _n("v33_error")), V33 * (1 - _n("v33_error"))
    return {"clear_high": divider(high, head, R_BOTTOM, e), "clear_low": divider(low - _n("vce"), head, R_BOTTOM, -e), "dark_high": divider(high, head + R_DARK, R_BOTTOM, e), "dark_low": divider(low, head + R_DARK, R_BOTTOM, -e)}


def _counts(volts: float) -> float:
    return volts * 4095 / V33


def _belt() -> tuple[float, float]:
    """Roller speed and torque that the belt asks for, with its reserve."""
    first = {c["name"]: c["value"] for c in microfactory.calculations()}
    return first["Roller speed"], first["Torque with reserve"]


def _motor_amps(nm: float) -> float:
    return _n("motor_free") + nm / _n("motor_torque") * (_n("motor_stall") - _n("motor_free"))


def _trip() -> dict[str, float]:
    """Lowest, usual and highest motor current at which the driver steps in. The usual one uses 64 kV."""
    return {"low": _n("vilim_low") * 1000 / (R_ILIM * (1 + R_ERROR)), "usual": _n("vilim_usual") * 1000 / R_ILIM, "high": _n("vilim_high") * 1000 / (R_ILIM * (1 - R_ERROR))}


def _motor_nm(amps: float) -> float:
    return (amps - _n("motor_free")) / (_n("motor_stall") - _n("motor_free")) * _n("motor_torque")


def _currents() -> dict[str, dict[str, float]]:
    """Amperes on each rail. Worst is the motor and the servo blocked at the same moment, at the lowest supply."""
    v, eff, v5high = _n("adapter_v"), _n("efficiency"), V5 * (1 + _n("buck_error"))
    volts = {"normal": v, "worst": v * (1 - _n("adapter_error")) - _n("wires")}
    lamp = {"normal": (V5 - (_n("led_low") + _n("led_high")) / 2) / R_LED, "worst": (v5high - _n("led_low")) / (R_LED * (1 - R_ERROR))}
    out = {"lamp": lamp, "five": {c: _n(f"esp_{c}") + len(BEAMS) * lamp[c] + _n("enc_ma") / 1000 for c in volts},
           "motor": {"normal": _motor_amps(_belt()[1] / 3), "worst": _n("motor_stall") * (1 + _n("adapter_error"))},
           "servo": {"normal": _n("servo_move"), "worst": _n("servo_48") + (_n("servo_60") - _n("servo_48")) * (v5high - 4.8) / 1.2}}
    out["safe"] = {c: out["motor"][c] + out["servo"][c] * V5 / eff / volts[c] + volts[c] / R_BLEED for c in volts}
    out["total"] = {c: out["safe"][c] + out["five"][c] * V5 / eff / volts[c] for c in volts}
    return out


def supply() -> dict[str, int]:
    """What the 12 V adapter must give at the worst moment, and what it can give."""
    return {"needs_ma": math.ceil(_currents()["total"]["worst"] * 1000), "gives_ma": round(_n("adapter_a") * 1000)}


def electrical() -> dict:
    """What the Electrical Engineer hands over: (textbook calculation, what for, {input: (value, basis, where it comes from)})."""
    amps, vlow, vhigh = _currents(), _n("adapter_v") * (1 - _n("adapter_error")) - _n("wires"), V5 * (1 + _n("buck_error"))
    total, safe, servo, five, motor = amps["total"], amps["safe"], amps["servo"], amps["five"], amps["motor"]
    trip, hot = _trip()["high"], (_n("rds_high") + _n("rds_low")) * _n("hot")
    own = lambda value, where: (value, "circuit", f"The circuit: {where}")
    guess = lambda value, why: (value, "assumed", why)
    maker = lambda value, text: (value, "maker", text)
    factor = guess(1.25, "A usual reserve")
    # Read on 2026-12-30.
    plug = "JST, series XH: 3 A with AWG 22 wire, 250 V. https://www.jst-mfg.com/product/index.php?series=277"
    pin = "Harwin M20-9990346, a common 3-pin header: 3 A for each contact. The circuit names no maker. https://www.harwin.com/products/M20-9990346"
    screw = "Phoenix Contact MKDS 1,5 with 2 screws: 17.5 A, 400 V. The one with 4 screws was not read. https://docs.rs-online.com/ad04/A700000010893326.pdf"
    rail = lambda volts, normal, worst, source, where: {"rail_v": own(volts, "voltage of the rail"), "steady_a": own(normal, "normal work"), "extra_a": own(worst - normal, "the worst moment, less normal work"), "headroom_factor": factor, "source_a": own(source, where)}
    join = lambda load, what, volts, amp, rated, text: {"load_a": own(load, what), "pins": own(1, "one pin for each wire"), "headroom_factor": factor, "pin_a": maker(amp, text), "supply_v": own(volts, "highest voltage in normal work"), "rated_v": rated}
    v12 = _n("adapter_v") * (1 + _n("adapter_error"))
    return {
        "calculations": [
            ("fuse_size", "F1, the only way in for the 12 V", {
                "load_a": own(total["normal"], "current on +12 V in normal work"), "headroom_factor": factor, "start_a": own(total["worst"], "motor and servo starting at once take as much as when both are blocked"),
                "start_factor": guess(_n("fuse_holds"), "No fuse is chosen. A slow 5 x 20 mm fuse by Littelfuse, series 218, holds 150 % for at least 60 minutes. https://cdn-reichelt.de/documents/datenblatt/C400/218-SERIES_ENG_TDS.pdf"),
                "fuse_a": own(FUSE_A, "F1, slow-blow"), "wire_limit_a": maker(3, f"The weakest plug behind it, J3 and J4. No wire is chosen. {plug}")}),
            ("motor_start", "M1, the belt motor, at the highest supply", {
                "rated_v": own(_n("adapter_v"), "the maker's values are for 12 V"), "stall_a": own(_n("motor_stall"), "blocked current from the maker's page"), "supply_v": own(v12, "adapter at its highest"), "series_ohm": guess(0, "Wires and driver left out, so the current comes out higher"),
                "limit_a": own(trip, "highest current limit that R9 sets in the driver"), "part_a": own(_n("driver_a"), "peak current of the driver U4")}),
            ("switch_contact", "S1, emergency stop, motor and servo blocked at once", {"load_a": own(safe["worst"], "current through the stop contact at the worst moment"), "headroom_factor": factor,
                                                                                    "contact_a": own(_n("stop_a"), "S1, the maker's DC-13 rating at 24 V. None is given for 12 V")}),
            ("connector_pin", "J2, screws to the emergency stop", join(safe["worst"], "current through the stop contact at the worst moment", v12, 17.5, maker(400, screw), screw)),
            ("connector_pin", "J3, plug of the belt motor, motor blocked", join(motor["worst"], "blocked motor at the highest supply, without the driver's limit", v12, 3, maker(250, plug), plug)),
            ("connector_pin", "J4, plug of the servo, servo blocked", join(servo["worst"], "blocked servo at the highest 5 V", vhigh, 3, guess(50, "Harwin's page gives no voltage. Far above the 5 V here"), pin)),
            ("cable_voltage_drop", "Wires to the emergency stop and back", {"supply_v": own(vlow, "lowest supply voltage"), "current_a": own(safe["worst"], "current through the stop contact at the worst moment"),
                                                                            "length_m": guess(0.5, "The case is not designed yet"), "area_mm2": guess(0.75, "Our choice. The circuit names no wire"),
                                                                            "resistivity_ohm_mm2_per_m": guess(0.0175, "Copper at room temperature"),
                                                                            "max_drop_percent": own(100 * _n("wires") / _n("adapter_v"), "it counts on 0.1 V lost in fuse, plug and wires together")}),
            ("rail_budget", "+12 V from the adapter", rail(_n("adapter_v"), total["normal"], total["worst"], _n("adapter_a"), "PS1, the adapter")),
            ("rail_budget", "+5 V for controller, lamps and encoder", rail(V5, five["normal"], five["worst"], _n("buck_a"), "U2, the lowest its maker states")),
            ("rail_budget", "+5 V for the servo", rail(V5, servo["normal"], servo["worst"], _n("buck_a"), "U3, the lowest its maker states")),
            ("junction_temperature", "U4, the motor driver, at its highest current limit for long", {
                "heat_w": guess(trip**2 * hot, f"{trip:.2f} A, the highest limit in the circuit, through {hot:.2f} Ω: the maker's highest resistance x {_n('hot')} for a hot chip"), "ambient_c": guess(_n("room"), "Air inside the case"),
                "junction_case_k_per_w": own(_n("driver_kw"), "chip to air, on the maker's test board"), "case_sink_k_per_w": own(0, "already in the value above"), "sink_air_k_per_w": own(0, "already in the value above"), "max_junction_c": guess(_n("tj"), "Usual for such chips")}),
            ("led_resistor", f"Lamps of the {len(BEAMS)} light beams, brightest case", {"supply_v": own(vhigh, "highest voltage of the 5 V"), "forward_v": own(_n("led_low"), "lowest lamp voltage from the data sheet"),
                                                                                     "resistor_ohm": own(R_LED, "R20 and its equals"), "led_limit_ma": own(_n("led_ma"), "highest lamp current from the data sheet"),
                                                                                     "resistor_rating_w": own(0.25, "1/4 W resistors")}),
        ],
        "warnings": [f"With motor and servo blocked at once the machine takes {total['worst']:.2f} A, more than the {FUSE_A:g} A printed on the fuse. The circuit counts on a slow fuse that holds {_n('fuse_holds')} times its rating. That is usual, but check it on the data sheet of the fuse you buy.",
                     f"The fuse opens at about {_n('fuse_opens') * FUSE_A:.1f} A within minutes, so it does not guard a plug pin that takes only {_n('plug_a')} A. Use plugs and wires for 5 A or more."],
        "open": [f"Which wire is used? The circuit names none. Its maker must allow more than {_n('fuse_opens') * FUSE_A:.1f} A for minutes, and {total['worst']:.2f} A for long. Until then its temperature is not calculated",
                 "What temperature does the insulation of that wire stand, and how warm does it get in the case?",
                 "Which fuse is bought? Only its maker's curve says how long it holds the start and when it opens",
                 "How much current do the empty capacitors take when the adapter is plugged in? It is short, and nobody has measured it"],
        "not_covered": ["Wire lengths and thickness are assumed, because the case is not designed yet. Measure and calculate again.",
                        "The servo's current under its real load was never measured. The blocked current of its maker is used instead.",
                        "There is only one fuse, so no second one has to fit with it. The adapter's own limit is electronic.",
                        "Signals, sensors and the way the machine stops are calculated in the circuit itself.",
                        "The mains side is a bought, closed adapter. Nothing here is a plan for mains wiring."]}


def mechanical() -> dict:
    """What the Mechanical Engineer hands over, in the same form."""
    first, made = {c["name"]: c["value"] for c in microfactory.calculations()}, {c["name"]: c["value"] for c in calculations()}
    own = lambda value, where: (value, "design", f"The design: {where}")
    guess = lambda value, why: (value, "assumed", why)
    angles = sorted(twin.BINS.values())
    turn = angles[-1] - angles[0]
    slow, small = made["Motor speed, slowest motor and lowest supply"], first["Roller speed"] * microfactory.ROLLER_MM / 25
    volts = (_n("adapter_v") * (1 - _n("adapter_error")) - _n("wires")) / _n("adapter_v")
    weak = _n("motor_rpm") * 0.8 * (volts - first["Torque with reserve"] * 25 / microfactory.ROLLER_MM / _n("motor_torque"))
    roller, speed, mass, friction = own(microfactory.ROLLER_MM, "roller"), own(twin.SPEED, "belt speed"), guess(0.35, "Belt and objects, not weighed"), guess(0.5, "Belt on a smooth plate, not measured")
    reserve, steady = guess(3, "Our reserve for bearings, belt tension and dirt"), own(_motor_nm(_n("motor_share") * _n("motor_stall")), "torque at 25 % of the blocked current, the most its maker advises for long")
    way, pause = twin.END - twin.ENTRY, (1.5 * twin.SPEED / twin.ACCEL * 1000 + twin.SETTLE + twin.ANSWER + twin.CHUTE_TIME + 300) / 1000
    tension = {"pull_n": guess(first["Belt pull"], "Mass x gravity x friction. Mass and friction are assumed"), "reserve_factor": reserve, "grip_friction": guess(0.3, "Belt on the roller. Lower than under the belt, to be careful"), "wrap_deg": own(180, "two equal rollers"), "slack_n": guess(5, "Our proposal for setting the tension")}
    side = belt_tension(**{k: v[0] for k, v in tension.items()})["roller_load_n"]
    return {
        "calculations": [
            ("conveyor_flow", "One object at a time, from the entry beam to the end of the belt", {
                "speed_mm_s": speed, "roller_mm": roller, "length_mm": own(way, "entry beam to the end"), "object_mm": own(twin.SIZE, "size of an object"), "spacing_mm": own(way, "the next one waits until the last one has fallen"),
                "pause_s": own(pause, "starting and braking, the longest wait for one answer of the camera, the chute and the pause after each object"), "min_gap_mm": guess(twin.SIZE, "One object, our choice"), "needed_per_min": own(8, "requirement R15")}),
            ("belt_drive", "Sorting belt with the slowest motor its maker allows", {
                "roller_mm": roller, "speed_mm_s": speed, "mass_kg": mass, "friction": friction,
                "reserve_factor": reserve, "motor_rpm": own(slow, "Pololu 4885, 20 % slower than usual, at the lowest supply and this load"),
                "motor_torque_nm": steady,
                "braking_mm_s2": own(twin.ACCEL, "braking by the controller"), "max_stop_mm": own(twin.SIZE, "one object, so it stays in place")}),
            ("dc_motor", "Belt motor at the lowest supply, slowest motor", {
                "free_rpm": own(_n("motor_rpm") * 0.8, "Pololu 4885, 120 rpm less 20 %"), "stall_nm": own(_n("motor_torque"), "Pololu 4885, at its output shaft"), "free_a": own(_n("motor_free"), "Pololu 4885"), "stall_a": own(_n("motor_stall"), "Pololu 4885"),
                "supply_percent": own(100 * volts, "12 V less 3 % and 0.1 V in the wires"), "load_nm": guess(first["Torque with reserve"], "Belt pull with a reserve of 3. Mass, friction and reserve are assumed"), "gear_ratio": own(1, "the maker's values are behind the gear, and the roller sits on the motor's shaft"),
                "efficiency_percent": own(100, "already in the maker's values"), "usable_nm": steady, "needed_rpm": own(first["Roller speed"], "roller speed")}),
            ("belt_start", "Sorting belt from standstill", {
                "mass_kg": mass, "friction": friction, "breakaway_factor": guess(1.5, "A belt that stood still sticks more. Not measured"), "speedup_mm_s2": own(twin.ACCEL, "speeding up in the twin"), "roller_mm": roller, "roller_kg": guess(0.1, "The rollers are not designed yet"),
                "rollers": own(2, "two rollers"), "motor_nm": own(_motor_nm(_trip()["low"]), "torque at the driver's lowest current limit")}),
            ("belt_tension", "Grip of the belt on the driven roller", tension),
            ("swing_arm", f"Chute. Bins at {', '.join(f'{a}°' for a in angles[:-1])} and {angles[-1]}°, so a turn is {', '.join(str(b - angles[0]) for b in angles[1:-1])} or {turn}°", {
                "arm_kg": guess(0.06, "The chute is not designed yet"), "arm_mm": guess(120, "The chute is not designed yet"), "load_kg": guess(0.05, "One light object, not weighed"), "travel_deg": own(turn, "from the first bin to the last"),
                "speed_deg_s": own(twin.CHUTE_SPEED, "turning speed in the twin, not from the servo's maker"), "speedup_ms": guess(100, "A servo decides this itself"), "reserve_factor": guess(2, "Our reserve for the bearing"),
                "servo_torque_nm": own(_n("servo_rated"), "FS5106B, rated torque at 4.8 V"), "max_turn_ms": own(twin.CHUTE_TIME, "the wait before the belt starts again")}),
        ],
        "warnings": [f"The roller has {microfactory.ROLLER_MM} mm, also if the plan says 25 mm. With 25 mm the roller must turn {small:.0f} times a minute, and the slowest motor would give about {weak:.0f}.",
                     f"The way to stop is for the controller's soft stop. After the emergency stop nothing brakes, and the belt can roll about {made['Belt rolls on after the stop, fastest motor']:.0f} mm. The guards must allow for it."],
        "open": ["How steep is the chute? The design gives no slope, only the angles to which it turns. An object slides by itself only if the slope is steeper than atan(friction), and the friction of your objects is not measured",
                 "How wide is the inside of the chute, and how fast may an object reach the bin? Both are missing in the design",
                 f"What sideways load may the motor's 4 mm shaft take? The belt pulls each roller with about {side:.0f} N at the proposed tension, and Pololu's page gives no limit. Bearings of its own for the roller avoid the question",
                 "Thickness and steel of the roller's shaft, and the distance between its bearings, are missing. Bending and twisting of the shaft are not calculated until then",
                 "No bearing is chosen. Its life needs the load rating C from its maker",
                 "What pull may the belt take? No belt is chosen"],
        "not_covered": ["Shapes, mounting and guards are not designed yet.", "Whether objects jam, bridge or roll in the chute cannot be calculated. Test it with the real objects.",
                        "The motor's rotor and gear also have to speed up. Pololu's page gives no inertia for them.",
                        "Weigh belt, objects and chute, measure the friction and calculate again."]}


def calculations() -> list[dict]:
    def ok(good: bool, otherwise: str = "fail") -> str:
        return "pass" if good else otherwise

    v, eff, e = _n("adapter_v"), _n("efficiency"), R_ERROR
    vlow, vhigh = v * (1 - _n("adapter_error")) - _n("wires"), v * (1 + _n("adapter_error"))
    v5low, v5high = V5 * (1 - _n("buck_error")), V5 * (1 + _n("buck_error"))
    need_rpm, need_nm = _belt()
    amps = _currents()
    low_text = f"{vlow:.2f} V: 12 V - 3 % - {_say('wires')} lost in wires"
    five, servo, drive, safe, total, stall = amps["five"], amps["servo"], amps["motor"], amps["safe"], amps["total"], amps["motor"]["worst"]
    led_high, led_low = amps["lamp"]["worst"], (v5low - _n("led_high")) / (R_LED * (1 + e))
    ready = V33 / _value("R15")
    small = (len(BEAMS) * V33 / (R_HEAD + R_BOTTOM) + V33 / _value("R2") + V33 / _value("R14") + ready) * 1000
    hold, opens = _n("fuse_holds") * FUSE_A, _n("fuse_opens") * FUSE_A
    # driver and Q1
    trip = _trip()
    rds = (_n("rds_high") + _n("rds_low")) * _n("hot")
    chip = lambda a: _n("room") + a**2 * rds * _n("driver_kw")
    q1 = lambda a: _n("room") + a**2 * _n("q1_ohm") * _n("q1_kw")
    # levels
    beam = beam_volts(R_HEAD)
    adc = _counts(_n("adc_error"))
    light = {k: _n(f"{k}_20") + (_n(f"{k}_50") - _n(f"{k}_20")) * (led_low * 1000 - 20) / 30 for k in ("near", "far")}
    need_ma = beam["clear_high"] / R_BOTTOM * 1000
    share = R_SUP_BOTTOM / (R_SUP_TOP + R_SUP_BOTTOM)
    seen = lambda volts, side: divider(volts, R_SUP_TOP, R_SUP_BOTTOM, side * e) / share + side * _n("adc_error") / share
    vih = _n("vih") * V33 * (1 + _n("v33_error"))
    high_text = f"{vih:.2f} V: 0.75 x (3.3 V + 3 %, assumed). At exactly 3.3 V it is {_n('vih') * V33:.3f} V"
    rail_low = divider(twin.SUPPLY[0] / 1000, R_RAIL_TOP, R_RAIL_BOTTOM, -e)
    rail_16, rail_clamp = (divider(x, R_RAIL_TOP, R_RAIL_BOTTOM) for x in (_n("shutdown_v"), _n("clamp_v")))
    into = lambda top, bottom, pin: ((_n("clamp_v") - pin) / top - pin / bottom) * 1e6
    held = V33 + _n("schottky")
    enc_low, enc_high = divider(v5low, R_ENC_TOP, R_ENC_BOTTOM, -e), divider(v5high, R_ENC_TOP, R_ENC_BOTTOM, e)
    enc_weak = divider(v5low, R_ENC_TOP + _n("pull_up"), R_ENC_BOTTOM, -e)
    signal = V33 * (1 - _n("v33_error")) * min(_value(low) / (_value(low) + _value(up)) for up, low in (("R7", "R8"), ("R12", "R13")))
    # times
    big, dark = 1 + _n("elko"), R_HEAD + R_DARK
    beam_ms = 5000 * max(_value(f"C{10 + i}") for i in range(len(BEAMS))) * R_BOTTOM * dark / (R_BOTTOM + dark)
    supply_ms = 5000 * _value("C3") * R_SUP_TOP * share
    fall = lambda ohm: ohm * C_MOTOR * big * math.log(divider(vhigh, R_RAIL_TOP, R_RAIL_BOTTOM) / (_n("vil") * V33))
    rail_ohm = 1 / (1 / R_BLEED + 1 / (R_RAIL_TOP + R_RAIL_BOTTOM))
    joule = lambda c, a, b: c * (a * a - b * b) / 2
    # The rolling belt turns the motor, which then feeds the rail like a big capacitor that friction empties.
    fast = _n("motor_rpm") * 1.2 * vhigh / v / 60 * math.pi * microfactory.ROLLER_MM  # mm/s, fastest motor at full signal
    coast = fast / twin.ACCEL
    rolling = lambda volts: coast * (1 - volts / vhigh)
    friction, wheel, watt = _n("motor_free"), _n("motor_free") * coast / vhigh + C_MOTOR * big, V5 * servo["normal"] / eff
    fed = wheel * ((vhigh - _n("buck_in")) / friction - watt / friction**2 * math.log((friction * vhigh + watt) / (friction * _n("buck_in") + watt)))
    rail_off = _n("vil") * V33 * (R_RAIL_TOP + R_RAIL_BOTTOM) / R_RAIL_BOTTOM
    settle = rolling(rail_off) + fall(rail_ohm)
    still_ms = 1000 * (joule(C_MOTOR * big, vhigh, _n("buck_in")) * eff + joule(C_SERVO * big, v5high, 0)) / (V5 * servo["normal"])
    chute_ms = 1000 * (fed + joule(C_SERVO * big, v5high, 0) / (V5 * servo["normal"]))
    logic_ms = 1000 * joule(C_BULK * (1 - _n("elko")), vlow, _n("buck_in")) * eff / (V5 * five["worst"])
    # belt
    rpm = lambda free, nm, volts: free * (volts / v - nm / _n("motor_torque"))
    usual, slow = rpm(_n("motor_rpm"), need_nm, v), rpm(_n("motor_rpm") * 0.8, need_nm, vlow)
    pulses = _n("enc_turn") / (math.pi * microfactory.ROLLER_MM)
    conv = {"Converters": _say("efficiency")}
    return [
        *(_calc(f"Current on +5 V, {case}", "ESP32 + 5 lamps + encoder", {"ESP32": _say(f"esp_{case}"), "Lamps": f"{amps['lamp'][case] * 1000:.0f} mA each", "Encoder": _say("enc_ma")}, five[case], "A", f"{_say('buck_a')}, the lowest its maker states", ok(five[case] < _n("buck_a"))) for case in five),
        *(_calc(f"Current on +5 V of the servo, {case}", text, {"Servo": f"{servo[case]:.2f} A"}, servo[case], "A", f"{_say('buck_a')}, the lowest its maker states", ok(servo[case] < _n("buck_a")), note)
          for case, text, note in (("normal", "Moving without a load", ""), ("worst", "Blocked: 1.8 A at 4.8 V, 2.2 A at 6 V, read in between at 5.2 V", "An older sheet of the maker says half as much. The newer one counts"))),
        *(_calc(f"Current through the stop button's contact, {case}", "Motor + servo x 5 V / (efficiency x Vin) + Vin / R16", {"Motor": f"{drive[case]:.2f} A", "Servo": f"{servo[case]:.2f} A", "Vin": low_text if case == "worst" else _say("adapter_v")} | conv, safe[case], "A", f"{_say('stop_a')}, DC-13, at 24 V", ok(safe[case] < _n("stop_a")),
                note) for case, note in (("normal", ""), ("worst", "Motor and servo blocked at the same moment. The rating is from the maker's table of contact modules, and none is given for 12 V"))),
        *(_calc(f"Current on +12 V, {case}", "Behind the stop + 5 V load x 5 V / (efficiency x Vin)", {"Behind the stop": f"{safe[case]:.2f} A", "5 V load": f"{five[case]:.2f} A", "Vin": low_text if case == "worst" else _say("adapter_v")} | conv, total[case], "A", f"{_say('adapter_a')} from the adapter", ok(total[case] < _n("adapter_a"))) for case in total),
        _calc("Current that our parts take from +3.3 V", "5 beams + stop + reset + ready lamp", {"Beams": f"{V33 / (R_HEAD + R_BOTTOM) * 1000:.2f} mA each", "Lamp": f"{ready * 1000:.0f} mA at most"}, small, "mA", "Not known", "warn", "Little against the ESP32 itself, but what the 3.3 V regulator on its board can spare was not read"),
        _calc("Current through one pin of a plug, worst", "The largest of stop button, servo and motor", {"Stop button J2": f"{safe['worst']:.2f} A", "Servo J4": f"{servo['worst']:.2f} A", "Motor J3": f"{stall:.2f} A"}, max(safe["worst"], servo["worst"]), "A", _say("plug_a"),
              "fail" if max(safe["worst"], servo["worst"]) >= _n("plug_a") else "warn", "No maker's page for the plugs was read"),
        _calc("The fuse holds", "1.5 x rating / worst current", {"Rating": f"{FUSE_A} A", "1.5": "assumed for a slow fuse", "Worst current": f"{total['worst']:.2f} A"}, hold / total["worst"], "times", "1.2 or more", ok(hold / total["worst"] >= 1.2)),
        _calc("The fuse opens on a long overload", "Lowest overload of the adapter / (2.1 x rating)", {"Overload": f"{_n('overload_low')} to {_n('overload_high')} A", "2.1": "assumed for a slow fuse", "Rating": f"{FUSE_A} A"}, _n("overload_low") / opens, "times", "1.2 or more", ok(_n("overload_low") / opens >= 1.2, "warn"),
              f"The fuse needs {opens:.1f} A for minutes. A longer overload below that is left to the adapter"),
        _calc("The fuse opens on a dead short", "What the adapter gives before it switches off and tries again", {"Fuse opens at": f"{opens:.2f} A, assumed, within minutes"}, _n("overload_high"), "A", "How long each try lasts is not known", "warn", "It may never open, whatever its rating. The adapter cuts itself off and tries again until a person pulls the plug"),
        _calc("Motor current limit, highest", "69 kV / (R9 - 1 %)", {"R9": _ohm(R_ILIM)}, trip["high"], "A", f"{_say('driver_a')}, the driver's peak", ok(trip["high"] < _n("driver_a"))),
        _calc("Motor current limit against a blocked motor", "69 kV / (R9 - 1 %), against stall current x highest voltage", {"R9": _ohm(R_ILIM), "Blocked": f"{stall:.2f} A"}, trip["high"], "A", f"Below {stall:.2f} A, or it cannot act", ok(trip["high"] < stall, "warn"),
              f"It holds a blocked motor at {trip['low']:.2f} to {trip['high']:.2f} A but does not switch it off. The firmware must do that when the encoder pulses stop"),
        _calc("Torque left at the lowest limit", "(Lowest limit - free current) / (stall - free) x stall torque, against the belt with its reserve", {"Lowest limit": f"{trip['low']:.2f} A", "Belt with reserve": f"{need_nm} Nm"}, _motor_nm(trip["low"]), "Nm", f"Above {need_nm} Nm", ok(_motor_nm(trip["low"]) > need_nm)),
        _calc("Current left for the belt under that limit", "Lowest limit / current at three times the load", {"At three times the load": f"{_motor_amps(need_nm):.2f} A"}, trip["low"] / _motor_amps(need_nm), "times", "2 or more", ok(trip["low"] / _motor_amps(need_nm) >= 2)),
        _calc("Driver chip, motor blocked for long", "Room + I² x R x Rth", {"I": f"{stall:.2f} A", "R": f"{rds:.2f} Ω: 0.68 Ω at 25 °C x {_say('hot')}", "Rth": f"{_say('driver_kw')} on the maker's test board", "Room": _say("room")}, chip(stall), "°C", _say("tj"), ok(chip(stall) < _n("tj")), "Losses from switching 20,000 times a second are not in it"),
        _calc("Driver chip at its highest current limit", "The same", {"I": f"{trip['high']:.2f} A", "Loss": f"{trip['high']**2 * rds:.2f} W"}, chip(trip["high"]), "°C", _say("tj"), "fail" if chip(trip["high"]) >= _n("tj") else ok(chip(trip["high"]) < _n("tj") - 30, "warn"),
              "Your board cools worse than the maker's if its copper is smaller"),
        _calc("Q1 at the worst current", "Room + I² x R x Rth", {"I": f"{total['worst']:.2f} A", "R": f"{_say('q1_ohm')}, hot", "Rth": f"{_say('q1_kw')} on the maker's test board", "Room": _say("room")}, q1(total["worst"]), "°C", _say("tj"), ok(q1(total["worst"]) < _n("tj"))),
        _calc("Q1 at the adapter's highest overload", "The same", {"I": _say("overload_high")}, q1(_n("overload_high")), "°C", _say("tj"), ok(q1(_n("overload_high")) < _n("tj"))),
        _calc("Gate voltage of Q1 in a spike", "Clamp voltage of D1, as if the zener diode were missing", {"D1": _say("clamp_v")}, _n("clamp_v"), "V", _say("q1_gate"), ok(_n("clamp_v") < _n("q1_gate")), "D2 keeps it near 15 V"),
        _calc("Big capacitors in a spike", "Clamp voltage of D1", {"D1": _say("clamp_v")}, _n("clamp_v"), "V", "25 V, printed on C1 and C4", ok(_n("clamp_v") < 25), "Just inside, at the largest pulse D1 is made for. Parts for 35 V leave more room"),
        _calc("Lamp current of a light beam, highest", "(5.2 V - 1.0 V) / (R20 - 1 %)", {"R20": _ohm(R_LED), "Lamp": f"{_n('led_low')} to {_n('led_high')} V, stated at 20 mA"}, led_high * 1000, "mA", _say("led_ma"), ok(led_high * 1000 < _n("led_ma") / 2)),
        _calc("Heat in its resistor", "I² x R20", {"R20": _ohm(R_LED)}, led_high**2 * R_LED * 1000, "mW", "250 mW", ok(led_high**2 * R_LED < 0.2), "It gets hot to the touch"),
        *(_calc(f"Light for a clear beam at {mm} mm", "Current at the lowest lamp current / current that is needed", {"Current": f"{light[k]:.2f} mA, typical, read between two curves", "Lowest lamp current": f"{led_low * 1000:.0f} mA", "Needed": f"{need_ma:.2f} mA", "Distance": f"{mm} mm, assumed"},
                light[k] / need_ma, "times", "2 or more", "warn" if light[k] / need_ma >= 1 else "fail", note) for k, mm, note in (
                    ("near", NEAR_MM, "Enough on paper, but the maker guarantees no current at a distance. Measure every pair"), ("far", FAR_MM, "Too little to rely on. Keep lamp and sensor closer than this"))),
        _calc("Clear beam, lowest reading", "(3.3 V - 3 % - 0.4 V) x R30 / (R30 + head) - ADC error", {"R30": _ohm(R_BOTTOM), "Head": _ohm(R_HEAD), "ADC error": _say("adc_error"), "3.3 V error": _say("v33_error")}, _counts(beam["clear_low"]) - adc, "counts", f"Above {twin.BLOCKED}", ok(_counts(beam["clear_low"]) - adc > twin.BLOCKED + 200)),
        _calc("Clear beam, highest reading", "(3.3 V + 3 %) x R30 / (R30 + head) + ADC error", {"R30": _ohm(R_BOTTOM), "Head": _ohm(R_HEAD)}, _counts(beam["clear_high"]) + adc, "counts", f"Below {twin.VALID[1]}", ok(_counts(beam["clear_high"]) + adc < twin.VALID[1]),
              "A count here is 3.3 V / 4095. The firmware must work it out from calibrated millivolts, because raw readings differ"),
        _calc("Clear beam inside the range the ADC measures well", "(3.3 V + 3 %) x R30 / (R30 + head)", {"R30": _ohm(R_BOTTOM), "Head": _ohm(R_HEAD), "3.3 V error": _say("v33_error")}, beam["clear_high"], "V", _say("adc_top"), ok(beam["clear_high"] <= _n("adc_top"), "warn"),
              f"At exactly 3.3 V it is {divider(V33, R_HEAD, R_BOTTOM):.2f} V"),
        _calc("Sensor wire shorted to 3.3 V", "Reading at the end of the range", {}, twin.VALID[1] * V33 / 4095, "V", f"{_say('adc_top')} is where the ADC measures well", "warn", f"The limit of {twin.VALID[1]} counts lies outside that range. Try on the bench that a short really reads above it"),
        _calc("Blocked beam, highest reading", "(3.3 V + 3 %) x R30 / (R30 + head + 27 kΩ) + ADC error", {"R30": _ohm(R_BOTTOM), "Head": _ohm(R_HEAD)}, _counts(beam["dark_high"]) + adc, "counts", f"Below {twin.BLOCKED}", ok(_counts(beam["dark_high"]) + adc < twin.BLOCKED - 200), "In the dark. Sunlight on the sensor lifts it"),
        _calc("Blocked beam, lowest reading", "(3.3 V - 3 %) x R30 / (R30 + head + 27 kΩ) - ADC error", {"R30": _ohm(R_BOTTOM), "Head": _ohm(R_HEAD)}, _counts(beam["dark_low"]) - adc, "counts", f"Above {twin.VALID[0]}, or it counts as unplugged", ok(_counts(beam["dark_low"]) - adc > twin.VALID[0] + 100)),
        *(_calc(f"Supply signal at {volts:g} V", "Vin x R6 / (R5 + R6)", {"R5": _ohm(R_SUP_TOP), "R6": _ohm(R_SUP_BOTTOM)}, volts * share, "V", f"{limit:g} V, {why}", ok(volts * share <= limit)) for volts, limit, why in
          ((9.0, _n("adc_top"), "where the ADC measures well"), (10.8, _n("adc_top"), "where the ADC measures well"), (13.2, _n("adc_top"), "where the ADC measures well"), (_n("shutdown_v"), PIN_MAX, "the pin's limit. The ADC is no longer exact there"))),
        _calc("Supply signal while D1 holds a spike", "Clamp voltage x R6 / (R5 + R6)", {"D1": _say("clamp_v")}, _n("clamp_v") * share, "V", f"{PIN_MAX} V", ok(_n("clamp_v") * share <= PIN_MAX, "warn"),
              f"C3 needs {supply_ms / 5:.1f} ms to follow, so a spike of less than 1 ms stays below the limit. A longer one pushes at most {into(R_SUP_TOP, R_SUP_BOTTOM, PIN_MAX):.0f} µA into the pin"),
        _calc("False alarm at the lowest good supply", "Reading with the worst resistors and ADC", {"Supply": low_text, "ADC error": _say("adc_error")}, seen(vlow, -1), "V", f"Above {twin.SUPPLY[0] / 1000} V", ok(seen(vlow, -1) > twin.SUPPLY[0] / 1000)),
        _calc("False alarm at the highest good supply", "The same", {"Supply": f"{vhigh:.2f} V"}, seen(vhigh, 1), "V", f"Below {twin.SUPPLY[1] / 1000} V", ok(seen(vhigh, 1) < twin.SUPPLY[1] / 1000)),
        _calc("Rail signal at the lowest supply", "10.8 V x R4 / (R3 + R4), worst resistors", {"R3": _ohm(R_RAIL_TOP), "R4": _ohm(R_RAIL_BOTTOM)}, rail_low, "V", high_text, ok(rail_low > vih)),
        _calc("Rail signal at the adapter's worst fault", "3.3 V + drop of D4", {"Adapter shuts down at": _say("shutdown_v"), "Drop of D4": _say("schottky"), "Without D4": f"{rail_16:.2f} V"}, held, "V", f"{PIN_MAX} V", "warn" if held <= PIN_MAX else "fail",
              f"The datasheet of D4 was not read, and the margin is small. While D1 holds a spike ({rail_clamp:.1f} V without D4), D4 carries {into(R_RAIL_TOP, R_RAIL_BOTTOM, held):.0f} µA"),
        _calc("Encoder signal, lowest, if the encoder drives its wire", "4.8 V x R11 / (R10 + R11), worst resistors", {"R10": _ohm(R_ENC_TOP), "R11": _ohm(R_ENC_BOTTOM)}, enc_low, "V", high_text, ok(enc_low > vih)),
        _calc("Encoder signal, lowest, if it only has a pull-up", "4.8 V x R11 / (pull-up + R10 + R11), worst resistors", {"Pull-up": "10 kΩ, assumed", "R10": _ohm(R_ENC_TOP), "R11": _ohm(R_ENC_BOTTOM)}, enc_weak, "V", high_text, ok(enc_weak > vih),
              f"Its maker does not say which one it is. Up to {(v5low * R_ENC_BOTTOM / vih - R_ENC_TOP - R_ENC_BOTTOM) / 1000:.0f} kΩ would work. Measure it"),
        _calc("Encoder signal, highest", "5.2 V x R11 / (R10 + R11), worst resistors", {"R10": _ohm(R_ENC_TOP), "R11": _ohm(R_ENC_BOTTOM)}, enc_high, "V", f"{PIN_MAX} V", ok(enc_high <= PIN_MAX)),
        _calc("Signal level at driver and servo", "(3.3 V - 3 %) x R8 / (R7 + R8), and the same with R12 and R13", {"R7, R12": f"{_ohm(_value('R7'))}, {_ohm(_value('R12'))}", "R8, R13": f"{_ohm(_value('R8'))}, {_ohm(_value('R13'))}", "3.3 V error": _say("v33_error")}, signal, "V", f"{_say('servo_high')} for the servo, {_say('driver_high')} for the driver", ok(signal > max(_n("servo_high"), _n("driver_high")))),
        _calc("Light beam filter, time to settle", "5 x C10 x (R30 beside the head's resistors)", {"C10": _farad(_value("C10"))}, beam_ms, "ms", f"{twin.STEP} ms, one step of the controller", ok(beam_ms < twin.STEP)),
        _calc("Supply filter, time to settle", "5 x C3 x (R5 beside R6)", {"C3": _farad(_value("C3"))}, supply_ms, "ms", "50 ms, before a fault is reported", ok(supply_ms < 50)),
        _calc("Rail signal after the stop is pressed", "Time that the rolling belt holds it up + (R16 beside R3 + R4) x C4 x ln(signal / 0.83 V)", {"Belt": f"{rolling(rail_off):.2f} s, braking {twin.ACCEL} mm/s² assumed", "C4": f"{_farad(C_MOTOR)} + 20 %, assumed", "R16": _ohm(R_BLEED), "Read as off": "0.25 x 3.3 V, assumed"},
              settle, "s", f"{STOP_SETTLE_MS / 1000:g} s, the wait of the firmware", ok(settle < STOP_SETTLE_MS / 1000), "Only after that wait may it call the contact welded. The capacitors inside the servo's converter are not counted"),
        _calc("Heat in R16 at the adapter's worst fault", "Vin² / R16", {"Vin": _say("shutdown_v"), "R16": _ohm(R_BLEED)}, _n("shutdown_v") ** 2 / R_BLEED * 1000, "mW", "250 mW", ok(_n("shutdown_v") ** 2 / R_BLEED < 0.2), f"{vhigh**2 / R_BLEED * 1000:.0f} mW with a good adapter"),
        _calc("Belt rolls on after the stop, fastest motor", "Speed² / (2 x braking)", {"Speed": f"{fast:.0f} mm/s at full signal, for {coast:.2f} s", "Braking": f"{twin.ACCEL} mm/s², assumed"}, fast**2 / (2 * twin.ACCEL), "mm", "Not set. The guards must allow for it", "warn", f"The driver does not brake. At {twin.SPEED} mm/s it is {twin.SPEED**2 / (2 * twin.ACCEL):.0f} mm. Measure it"),
        _calc("Rail stays over 6.1 V after the stop, belt rolling", "Rolling time x (1 - 6.1 V / Vin)", {"Rolling time": f"{coast:.2f} s, assumed", "Vin": f"{vhigh:.2f} V"}, 1000 * rolling(_n("driver_off")), "ms", f"{STOP_SETTLE_MS} ms, the wait of the firmware", ok(1000 * rolling(_n("driver_off")) < STOP_SETTLE_MS), "The rolling belt drives the motor as a generator. The supply gives nothing any more"),
        _calc("Chute moves on after the stop, belt rolling", "Energy of belt, C4 and C6, against friction and servo", {"Rolling time": f"{coast:.2f} s, assumed", "C4, C6": "+ 20 %, assumed", "Servo": f"{servo['normal']:.2f} A"} | conv, chute_ms, "ms", "100 ms, our own limit", ok(chute_ms < 100, "warn"),
              f"Up to {chute_ms * twin.CHUTE_SPEED / 1000:.0f}° at the speed of the twin. The twin moves only one of them at a time: with the belt still it is {still_ms:.0f} ms and {still_ms * twin.CHUTE_SPEED / 1000:.0f}°"),
        _calc("Controller runs on out of C1 when the supply fails", "C1 x (Vin² - 5.3²) / 2 x efficiency / logic power", {"C1": f"{_farad(C_BULK)} - 20 %, assumed"} | conv, logic_ms, "ms", "50 ms to report it", ok(logic_ms > 50, "warn"), "It goes off before it can report the supply. So the firmware must wait for a person after every start"),
        _calc("Motor speed, usual motor", "Free speed x (1 - load / stall torque)", {"Free": f"{_say('motor_rpm')} ± 20 %", "Load": f"{need_nm} Nm, three times the assumed one"}, usual, "rpm", f"{need_rpm} rpm for {twin.SPEED} mm/s", ok(usual > need_rpm)),
        _calc("Motor speed, slowest motor and lowest supply", "The same with 96 rpm", {"Supply": low_text}, slow, "rpm", f"{need_rpm} rpm", ok(slow > need_rpm, "warn"),
              f"The belt then runs at {twin.SPEED * slow / need_rpm:.0f} mm/s. The margin is small, and losses in the rollers are not counted"),
        _calc("Motor torque", "Stall torque / torque with reserve", {"Stall": f"{_say('motor_torque')}, worked out by its maker, not measured"}, _n("motor_torque") / need_nm, "times", "2 or more", ok(_n("motor_torque") / need_nm >= 2)),
        _calc("Motor current at three times the load", "Free current + load / stall torque x (stall - free)", {"Free": _say("motor_free"), "Stall": _say("motor_stall")}, _motor_amps(need_nm), "A", f"{_n('motor_share') * _n('motor_stall'):.3f} A, a quarter of the stall current", ok(_motor_amps(need_nm) < _n("motor_share") * _n("motor_stall"))),
        _calc("Encoder pulses for each millimetre", "562.2 / (pi x roller)", {"Counted": "One edge of one channel", "Roller": f"{microfactory.ROLLER_MM} mm"}, pulses, "pulses", f"{twin.PULSES} in the twin", ok(abs(pulses - twin.PULSES) < 0.1, "warn"), "The firmware must divide, or every distance is wrong"),
    ]


# --- wiring ---

OUTPUTS = {"MOTOR", "SERVO", "LAMP", "TX"}
INPUTS = {*BEAMS, "SUPPLY", "STOP_OK", "RAIL_OK", "ENC", "RESET", "RX"}
MOVES = {"+12V_SAFE", "+5V_SERVO", "M+", "M-"}  # power for things that move
VOLTS = {"VJACK": 13.2, "VFUSED": 13.2, "+12V": 13.2, "+12V_SAFE": 13.2, "QG": 13.2, "M+": 13.2, "M-": 13.2, "+5V": 5.25, "+5V_SERVO": 5.25, "ENC_RAW": 5.25}  # highest normal voltage of each net above 3.3 V
GROUNDS = {"PS1": "-", "U1": "GND", "U2": "G G2", "U3": "G G2", "U4": "G PGND EP", "M1": "G", "M2": "G", "J12": "G", "D3": "K"} | {f"B{i + 1}": "K" for i in range(len(BEAMS))}


def _ways(c: dict) -> list[tuple]:
    """The pairs of nets between which this part can pass current. The button's power contact counts as open."""
    pairs = {"pmos": [(a, b) for a in c["pins"] for b in c["pins"] if a[0] == "D" and b[0] == "S"], "converter": [("IN", "OUT")], "driver": [("VM", "OUT1"), ("VM", "OUT2")], "stop": [("21", "22")], "beam": [("V", "S")], "clamp": [("A", "K")],
             "supply": []}.get(c["kind"]) or ([tuple(c["pins"])] if len(c["pins"]) == 2 else [])
    return [(c["pins"].get(a), c["pins"].get(b)) for a, b in pairs]


def _live(components: list[dict]) -> set[str]:
    """Nets that still get power while the emergency stop is pressed. Only the clamp counts as one-way, so a wrong part is rather found than missed."""
    ways = [w for c in components if c["kind"] != "supply" for a, b in _ways(c) if "GND" not in (a, b) for w in ([(a, b)] if c["kind"] == "clamp" else [(a, b), (b, a)])]
    live = {"VJACK", "+3V3"}
    while more := {b for a, b in ways if a in live} - live:
        live |= more
    return live


def wiring_rules(components: list[dict] | None = None) -> list[dict]:
    """KiCad cannot know what this machine is for, so these rules read the wiring for what matters here."""
    components = WIRING if components is None else components
    nets, by = _nets(components), {c["ref"]: c for c in components}

    def pin(ref: str, name: str) -> str | None:
        return by[ref]["pins"].get(name) if ref in by else None

    def on(net: str) -> set[str]:
        return {ref for ref, _ in nets.get(net, ())}

    def ohms(a: str, b: str) -> list[float]:
        return [c["ohm"] for c in components if c["kind"] == "resistor" and set(c["pins"].values()) == {a, b}]

    def within(a: str, b: str, low: float, high: float) -> bool:
        """The resistors between two nets, together, are neither missing nor far from what they must do."""
        found = ohms(a, b)
        return bool(found) and low <= 1 / sum(1 / o for o in found) <= high

    def farads(net: str) -> list[float]:
        """Capacitors from this net to ground, the right way round."""
        return [c["farad"] for c in components if c["kind"] == "capacitor" and list(c["pins"].values()) == [net, "GND"]]

    def only(net: str, *refs: str) -> bool:
        return on(net) == set(refs)

    def too_high(net: str) -> bool:
        """A wire or part brings more than 3.3 V to this net. A resistor may, when a second one to ground divides it."""
        if net in VOLTS or net == pin("M1", "A"):  # the encoder gives 5 V
            return True
        down = 1 / sum(1 / o for o in low) if (low := ohms(net, "GND")) else 0
        for c in components:
            for a, b in _ways(c):
                other = b if a == net else a
                if net in (a, b) and other in VOLTS and (c["kind"] != "resistor" or not down or VOLTS[other] * down / (down + c["ohm"]) > PIN_MAX):
                    return True
        return False

    gpio = {int(p[4:]): net for p, net in by["U1"]["pins"].items() if p.startswith("GPIO")}
    where = {net: n for n, net in gpio.items()}
    live = _live(components)
    held = lambda gate, signal, series, load: within(gate, "GND", 1_000, 47_000) and within(signal, gate, 100, 1_000) and only(signal, "U1", series) and pin(load, "IN1" if load == "U4" else "SIG") == gate and len(on(gate)) == 3
    beams = [f"B{i + 1}" for i, net in enumerate(BEAMS) if not (
        pin(f"B{i + 1}", "S") == net and pin(f"B{i + 1}", "V") == "+3V3" and ohms(net, "GND") and farads(net) and ohms("+5V", pin(f"B{i + 1}", "A") or "") and len(on(pin(f"B{i + 1}", "A") or "")) == 2 and 32 <= where.get(net, 0) <= 39)]
    lone = [n for n, x in nets.items() if len(x) < 2]
    loose = [f"{ref} {p}" for ref, names in GROUNDS.items() for p in names.split() if pin(ref, p) != "GND"]
    bare = [n for n in ("+12V", "+12V_SAFE", "+5V", "+5V_SERVO") if max(farads(n), default=0) < 47e-6]
    sockets = {c.get("board") or c["ref"]: c["footprint"] for c in components if c.get("board") or c["kind"] == "connector"}
    fits = [f"{j} and {k}" for j in ("J2", "J3") for k, shape in sockets.items() if k != j and shape == sockets.get(j)] + ["J4 and J12"] * (sockets.get("J4") == sockets.get("J12"))
    high = [n for n in gpio.values() if too_high(n)]
    rules = [
        ("Every net joins at least two pins", not lone, ", ".join(lone) or f"{len(nets)} nets"),
        ("Every ground pin is on ground", not loose, ", ".join(loose) or "Adapter, controller, converters, driver, motor, servo, lamp, serial plug and beams"),
        ("Every ampere passes the fuse", only("VJACK", "PS1", "F1") and only("VFUSED", "F1", "Q1") and pin("PS1", "+") == "VJACK" and [c["ref"] for c in components if c["kind"] == "supply"] == ["PS1"], "Adapter, fuse, then Q1. There is no other way in"),
        ("A swapped supply is blocked", all(pin("Q1", d) == "VFUSED" for d in ("D", "D6", "D7", "D8")) and all(pin("Q1", s) == "+12V" for s in ("S", "S2", "S3")) and pin("Q1", "G") == "QG" and within("QG", "GND", 1_000, 100_000) and pin("D2", "K") == "+12V" and pin("D2", "A") == "QG",
         "The drain of Q1 looks at the supply, a resistor pulls its gate down, and a zener diode limits the gate voltage"),
        ("The spike guard sits behind that transistor", pin("D1", "K") == "+12V" and pin("D1", "A") == "GND", "So a swapped supply does not drive current through it"),
        ("Everything that moves hangs behind the stop button", pin("U4", "VM") == "+12V_SAFE" and pin("U3", "IN") == "+12V_SAFE" and pin("U3", "OUT") == "+5V_SERVO" == pin("M2", "V") and pin("S1", "11") == "+12V" and pin("S1", "12") == "+12V_SAFE",
         "The motor driver and the servo's converter get their power from the button's first contact"),
        ("Nothing leads around the stop button", not live & MOVES, ", ".join(sorted(live & MOVES)) or "With the button pressed, no part brings power to the motor or servo side"),
        ("The controller keeps its power when the stop is pressed", pin("U2", "IN") == "+12V" and pin("U2", "OUT") == "+5V" == pin("U1", "5V") and "+5V" in live, "So it can still say what happened"),
        ("A cut wire to the stop button reads as pressed", pin("S1", "21") == "+3V3" and pin("S1", "22") == "STOP_OK" and within("STOP_OK", "GND", 1_000, 47_000) and only("STOP_OK", "S1", "R2", "U1"), "The second contact gives 3.3 V, and a resistor pulls the signal down without it"),
        ("The rail is measured behind the stop contact", len(ohms("+12V_SAFE", "RAIL_OK")) == 1 == len(ohms("RAIL_OK", "GND")) and on("RAIL_OK") - {"D4"} == {"R3", "R4", "U1"}, "Pressed, but the rail stays up: then the contact is welded"),
        ("The rail signal is held near 3.3 V", pin("D4", "A") == "RAIL_OK" and pin("D4", "K") == "+3V3", "D4 leads what is too much to the 3.3 V supply, if the adapter fails high"),
        ("The capacitors behind the stop are emptied", any(o <= 4_700 for o in ohms("+12V_SAFE", "GND")), "R16 does it, so a good contact does not look welded for long"),
        ("The motor stays off while the ESP32 starts", held("MOTOR_IN", "MOTOR", "R7", "U4"), "A resistor holds the driver's input down"),
        ("The servo gets no signal while the ESP32 starts", held("SERVO_IN", "SERVO", "R12", "M2"), "A resistor holds the signal wire down"),
        ("The belt cannot run backwards", pin("U4", "IN2") == "GND" and pin("U4", "OUT1") == "M+" == pin("M1", "M+") and pin("U4", "OUT2") == "M-" == pin("M1", "M-"), "The second input of the driver is tied to ground"),
        ("The motor current has a limit", len(ohms("ILIM", "GND")) == 1 and only("ILIM", "U4", "R9") and pin("U4", "ILIM") == "ILIM", "R9 sets it"),
        ("Every light beam is complete", not beams, ", ".join(beams) or "Each has a resistor for its lamp, one to ground, a filter, 3.3 V and an ADC1 pin"),
        ("Every signal has a pin of its own", set(gpio.values()) == OUTPUTS | INPUTS and len(where) == len(gpio), f"{len(gpio)} signals"),
        ("No pin that matters while the ESP32 starts, for its flash or its USB", not {0, 1, 2, 3, 5, 12, 15, *range(6, 12)} & set(gpio), f"GPIO {', '.join(map(str, sorted(gpio)))}"),
        ("Pins that can only read are only read", not any(n >= 34 and net in OUTPUTS for n, net in gpio.items()), "GPIO 34, 35, 36 and 39 have no output"),
        ("The supply divider ends on ADC1", 32 <= where.get("SUPPLY", 0) <= 39 and len(ohms("+12V", "SUPPLY")) == 1 == len(ohms("SUPPLY", "GND")) and bool(farads("SUPPLY")), "It measures in front of the stop button"),
        ("No pin of the ESP32 sees 5 V or 12 V", not high, ", ".join(high) or "Every higher voltage goes through a divider first"),
        ("The encoder goes through its divider", pin("M1", "A") == "ENC_RAW" and pin("M1", "VCC") == "+5V" and only("ENC_RAW", "M1", "R10") and bool(ohms("ENC_RAW", "ENC") and ohms("ENC", "GND")), "The encoder works at 5 V, the ESP32 at 3.3 V"),
        ("A loose reset wire is not a reset", within("+3V3", "RESET", 1_000, 47_000) and 10e-9 <= sum(farads("RESET")) <= 1e-6 and set(by.get("S2", {"pins": {}})["pins"].values()) == {"RESET", "GND"}, "A resistor holds the signal up"),
        ("The ready lamp has its resistor", within("LAMP", "LAMP_A", 150, 2_000) and pin("D3", "A") == "LAMP_A", "R15 limits the current of the pin"),
        ("No other plug fits the stop button, the motor or the serial cable", {"J2", "J3", "J4", "J12"} <= set(sockets) and not fits, ", ".join(fits) or "A light beam at J2 would lead around the stop through its lamp, so J2 has screws"),
        ("The USB plug of the ESP32 is not needed", pin("J12", "RX") == "RX" and pin("J12", "TX") == "TX" and {"RX", "TX"} <= set(where) and set(by.get("J12", {"pins": {}})["pins"].values()) == {"RX", "TX", "GND"}, "J12 carries the serial line and no power"),
        ("Every power net has a capacitor", not bare and max(farads("+12V_SAFE"), default=0) >= 100e-6 and min(farads("+12V_SAFE"), default=1) <= 1e-6, ", ".join(bare) or "The driver has a big and a small one. Those for 3.3 V are on the ESP32 board"),
    ]
    return [{"name": name, "passed": bool(good), "detail": detail} for name, good, detail in rules]


# --- shopping list, bench and safety ---

def bom() -> list[dict]:
    rows: dict[tuple, dict] = {}
    makers = {p["id"]: p["name"] for p in PARTS}
    for c in WIRING:
        name = makers[c["part"]] if c["kind"] == "beam" else c["name"]
        row = rows.setdefault((name, c["footprint"] if not c["board"] else ""), {"refs": [], "name": name, "count": 0})
        row["refs"].append(c["ref"])
        row["count"] += 1
    extra = [("Beam heads", f"Resistor {_ohm(R_HEAD)}, 1 %, 1/4 W", len(BEAMS)), ("Beam heads", f"Resistor {_ohm(R_DARK)}, 1 %, 1/4 W", len(BEAMS)), ("Sockets", "19-pin socket, 2.54 mm, for the ESP32 board", 2), ("Serial", "Isolated USB serial adapter, 3.3 V", 1),
             ("Plugs", "Plugs, pins and wire for J2 to J11, rated for 3 A or more at J2 to J4", 1), ("Case", "Guard over belt, rollers and chute", 1)]
    return [*rows.values(), *({"refs": [ref], "name": name, "count": count} for ref, name, count in extra)]


BENCH = [
    ("No power, nothing plugged in. Measure from +12V, +12V_SAFE, +5V, +5V_SERVO and +3V3 to ground, and from +12V to +12V_SAFE at J2", "No short anywhere. +12V and +12V_SAFE are not joined without the button"),
    ("Connect the emergency stop button to the screws of J2. Measure its two contacts, then press it", "Below 1 Ω each when released, open when pressed"),
    ("ESP32 board out of its sockets. Load the firmware over its USB plug, then unplug USB before you put the board back", "Never two supplies at the same time"),
    ("ESP32 still out, motor, servo and beams unplugged. Use a lab supply with + and - swapped, 12 V, limit 100 mA, instead of the adapter", "Almost no current, and 0 V on +12V. If not, Q1 is wrong: stop here"),
    ("Switch off. Bring 3.3 V from a second lab supply, limit 50 mA, to the 3V3 hole. Keep it on for all steps without the ESP32, and always switch it on first", "A few mA. Without it, D4 leads the rail signal into the empty 3.3 V net, and GPIO14 reads near 1 V"),
    ("Now the right way round: 12 V, limit 100 mA, stop released", "No steady limit. 12 V on +12V and +12V_SAFE, 4.8 to 5.2 V on +5V and +5V_SERVO"),
    ("Measure the holes of GPIO33, GPIO14 and GPIO23 in the ESP32 sockets", f"{VIN * R_SUP_BOTTOM / (R_SUP_TOP + R_SUP_BOTTOM):.2f} V, {VIN * R_RAIL_BOTTOM / (R_RAIL_TOP + R_RAIL_BOTTOM):.2f} V and 0 V. No hole of a GPIO may show more than 3.3 V"),
    ("Press the stop. Watch +12V_SAFE, +5V_SERVO and the hole of GPIO14", f"All fall to near 0 V. GPIO14 is below 0.8 V within {STOP_SETTLE_MS / 1000:g} s. +5V stays"),
    ("Measure the hole of GPIO27 with the stop released and pressed. Switch off, loosen the wire at pole 4 of J2, switch on and measure again", "3.3 V when released, 0 V when pressed, and 0 V with the loose wire"),
    ("Switch off. Fasten that wire again, release the stop and switch on. Repeat the last two measurements with the stop", "12 V on +12V_SAFE and 3.3 V on GPIO27, and both go away when you press. Go on only then"),
    ("Raise the 12 V limit to 300 mA. Plug in one light beam after the other. Measure its signal clear, blocked and unplugged, at the real distance and in the brightest light of the room",
     f"Clear {divider(V33 - 0.4, R_HEAD, R_BOTTOM):.1f} to {divider(V33, R_HEAD, R_BOTTOM):.1f} V, blocked {divider(V33, R_HEAD + R_DARK, R_BOTTOM):.1f} V, unplugged 0 V. Something else means too little light, or sunlight"),
    ("Pull only the lamp wire of a beam", "It reads like a blocked beam. The controller cannot tell the two apart"),
    ("Switch off. Plug in the motor, belt off its rollers. Switch on with the limit at 1.5 A, the stop released and the GPIO25 hole empty. Measure +12V_SAFE", "12 V, and the motor stands still"),
    ("Bring the 3.3 V to the GPIO25 hole as well", "It turns forwards, 96 to 144 turns a minute, near 0.06 A more. On an oscilloscope the GPIO23 hole jumps between 0 V and 2.6 to 3.3 V: write the high value down"),
    ("Press the stop while it runs", "The motor rolls out and does not brake. While it turns it feeds +12V_SAFE itself, so with a belt that may stay over 6 V for some tenths of a second. Later, with the belt on, measure how far it still goes"),
    ("Release the stop with the 3.3 V still on GPIO25", "The motor starts again at once. This shows that the button alone does not stop a restart. Only the program can, so test that too"),
    ("Switch off, unplug the motor and take the 3.3 V off GPIO25. Plug in the servo without the chute, and switch on with the stop released", "4.8 to 5.2 V on +5V_SERVO. The servo may twitch once and then stands still"),
    ("Give the GPIO26 hole pulses of 1 to 2 ms, 3.3 V high, 50 times a second, from a servo tester or a generator", "The servo follows. No part gets hot"),
    ("Press the stop while the servo moves, then release it with the pulses still on", "It stops, and its shaft turns by hand. After the release it jumps to its place at once: keep your fingers out"),
    ("Switch off and remove the 3.3 V supply. Put the ESP32 in, plug in motor, servo and beams, connect only the isolated serial adapter at J12, and switch on the 12 V", "The motor and servo do not move while it starts. Readings on the PC agree with your meter: supply within 0.5 V"),
    ("Try every fault of the twin with the firmware: pull each sensor, block the belt for a moment, cut the host, press the stop, cut and return the 12 V", f"The machine stops, names the fault and waits for the reset button. Blocked belt: near {_trip()['usual']:.1f} A for less than half a second"),
    ("Let it sort for an hour. Measure the motor, the driver, Q1, both converters and the lamp resistors", "Nothing above 70 °C, our own limit"),
    ("Only now use the 12 V adapter, and repeat the stop and fault tests", "The same results"),
]
SAFETY = {
    "needs_a_qualified_person": ["Anything on the mains side. Never open the adapter and never replace it with an open supply or a transformer.",
                                 "A check of the emergency stop, the guards and the moving parts by someone who knows machine safety, before anyone uses the machine.",
                                 "The first power-on, and every bench test below, with someone who knows how to work on electronics."],
    "danger": ["The stop button has one power contact. If it welds, or a crushed cable joins its two wires, pressing it does not stop the belt. Pull the adapter plug.",
               "Pressing the stop does not brake. The belt rolls out and the chute may still turn a little. Keep fingers, hair and sleeves away from rollers and chute.",
               "This is no safety system for a machine that could hurt someone. It is meant for a light belt with harmless objects."],
    "risks": [{"risk": "The power contact of the stop welds", "effect": "Motor and servo keep their power", "measure": "The second contact still tells the controller, which can switch its signals off. The rail signal lets a program see the weld, but the controller in the twin does not read it yet"},
              {"risk": "The stop is released", "effect": "Power returns to the motor at once", "measure": "The program must hold its signals off until the reset button. The circuit alone does not do it"},
              {"risk": "Fingers between belt and roller, or in the chute", "effect": f"A pinch. At its current limit the motor gives up to {_motor_nm(_trip()['high']):.2f} Nm, about {_motor_nm(_trip()['high']) * 2000 / microfactory.ROLLER_MM:.0f} N at a {microfactory.ROLLER_MM} mm roller", "measure": "Guards over rollers and chute. The 0.4 s stall check needs a working program"},
              {"risk": "The motor is blocked", "effect": f"The driver holds it near {_trip()['usual']:.2f} A, below the {_n('motor_stall'):.2f} A of a blocked motor. It stays on, pushes and gets hot", "measure": "The firmware must see it from the missing encoder pulses and switch off. Nothing in the circuit does it"},
              {"risk": "The motor driver U4 fails as a short", "effect": "The belt runs without a signal and without a current limit", "measure": "The firmware cannot stop it. Only the stop button or the adapter plug does"},
              {"risk": "The servo's converter U3 fails as a short", "effect": f"{VIN:g} V reach a servo that is made for {_n('servo_max')} V at most. It may move, burn or smoke", "measure": "Nothing in the circuit notices it. Only the stop button or the adapter plug helps"},
              {"risk": "Two plugs of the same size are swapped: J5 to J9, or J10 and J11", "effect": "A bin counts as another one, or the reset button does nothing", "measure": "Label plugs and sockets, and try each beam and the button before use"},
              {"risk": "A short circuit", "effect": "The adapter switches off and tries again, and the fuse may never open", "measure": "Pull the plug and find the short. The fuse is there for a stronger supply"},
              {"risk": "The ESP32 hangs", "effect": "A signal that was on stays on until its watchdog restarts it", "measure": "The stop button works without the ESP32. After a restart, resistors hold both signals off"},
              {"risk": "The supply drops for a moment", "effect": "The ESP32 restarts and has reported nothing", "measure": "The firmware must wait for the reset button after every start"},
              {"risk": "The lamp wire of a light beam breaks", "effect": "It reads as blocked, not as a fault", "measure": "The machine stops for another reason: a stuck entry, or an object in the wrong bin. The report may name the wrong cause"},
              {"risk": "Strong infrared light, such as sunlight, on a sensor", "effect": "A blocked beam may read as clear", "measure": "A cover over each beam, and a test in the brightest light of the room"},
              {"risk": "A cable at the stop button is crushed", "effect": "12 V may reach the 3.3 V wire in the same cable and destroy the ESP32", "measure": "Lead the two pairs in separate cables"},
              {"risk": "USB and the 12 V supply at the same time", "effect": "The ESP32 board or the PC can be damaged", "measure": "The USB plug stays empty. Use the isolated adapter at J12"},
              {"risk": "Someone works on it with the plug in", "effect": "The belt may move, and +12V stays on with the stop pressed", "measure": "Pull the adapter plug first. The stop is not a switch for repairs"}],
}
NOT_COVERED = ["Nobody has built or measured it. Every number here is calculated.",
               "Inputs marked assumed come from no maker: the current of the ESP32 board, the converters' efficiency, the error of the 3.3 V supply, the behaviour of the fuse, the current of a plug's pin, the air in the case and the load of the belt.",
               "Most motor and sensor numbers are typical, not guaranteed. The light at the sensor is read off a curve.",
               "The rail signal is wired, but no program compares it with the stop button yet.",
               "The rules read the wiring. They cannot see a bad solder joint, a wrong track, a swapped cable or a wrong part.",
               "Radio noise (EMC), noise from the motor in the sensor wires, and the peak when capacitors charge were not checked.",
               "No standard for machine safety was checked, and no performance level is claimed for the stop."]
