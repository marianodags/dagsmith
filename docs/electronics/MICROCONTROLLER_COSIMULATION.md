# Firmware and circuit together

Co-simulation means that the real compiled firmware runs in a simulated chip, and that chip sits in a simulated circuit. **Dagsmith cannot do this today, with any tool.**

"The simulator supports microcontrollers" is not enough. Each of these steps must be shown for the exact chip:

| Step | Question | Dagsmith today |
|---|---|---|
| 1. Compiled | Did the firmware compile for this chip? | Yes, for the ESP32, with PlatformIO |
| 2. Loaded | Did the simulator take the file? | No |
| 3. Processor supported | Is the exact chip on the maker's list? | Looked up in the table below, not tried |
| 4. Peripherals supported | Do the ADC, timers, I2C and Wi-Fi that you use work there? | No |
| 5. Executed | Did the instructions run? | No |
| 6. Behaviour seen | Did the pins do the right thing in the circuit? | No |
| 7. Limits | What is missing or simplified? | Written down below, from the makers' pages |

## Which chip runs where

From pages read on 2026-12-29. Nothing of this was tried here. "Not confirmed" means that no page that was read names it.

| Chip | Proteus | SimulIDE | Tinkercad |
|---|---|---|---|
| ESP32 | Not confirmed | Not on the list | Missing, according to others |
| ESP32-S3 | Partly: MicroPython only | Not on the list | Missing, according to others |
| ESP32-C3, S2, C6 and others | Not confirmed | Not on the list | Missing, according to others |
| ATmega328P (Arduino Uno R3) | Supported: the list says ATMEGA328 and Arduino Uno | Partly: the family is listed, not the exact chip | Supported: Arduino is listed |
| ATmega168, ATmega2560 | Supported | Partly: the family is listed | Not confirmed |
| STM32F103C8 (Blue Pill) | Supported | Not on the list | Not confirmed |
| Raspberry Pi Pico | Partly: MicroPython | Not on the list | Missing, according to others |
| ATtiny | Not confirmed | Partly: the family is listed | Partly: according to others |

- Proteus with an ESP32-S3 has no Bluetooth, DAC, I2S or touch. Its maker says that sleep modes are missing with MicroPython.
- Dagsmith's firmware is written in C++. For the ESP32 no tool in the registry is confirmed to run that.
- CRUMB Advanced is announced with AVR, ESP32 and Pico for 8 January 2027. It is not released yet.
- The full TINA of DesignSoft names many microcontrollers. That is not confirmed for the free TINA-TI.
- KiCad, ngspice, LTspice, QSPICE, SIMetrix and SIMPLIS: no page that was read confirms that they run firmware.

## What to do instead

1. **Logic tests on this PC.** Dagsmith compiles the project's own pump decisions with Zig C++ and runs them against invented soil, with a blocked pump, an empty tank and a broken sensor. This is not the chip.
2. **The circuit alone.** ngspice simulates the pump switch. A voltage source takes the place of the pin. This is not the firmware.
3. **The bench.** Load the firmware on a real board, with a current limit on the supply and without water at first. Measure the pins and the pump.

Steps 1 and 2 together are still no co-simulation. Only step 3 shows how the chip, the firmware and the circuit work together.
