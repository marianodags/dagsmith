# Embedded studio

Open Electronics → Embedded studio. Choose an existing project, a board and pins, then check the design. A passing preview can be saved as a new project version. Saved versions can be downloaded as ZIP files.

The first reference is a momentary button controlling an indicator LED. It produces a pin-to-pin connection table, a generic bill of materials, Arduino source, PlatformIO configuration and a JSON record. The two profiles cover curated digital pins on the classic ESP32 Dev Module and classic Arduino Nano ATmega328P. Other boards, peripheral mappings and arbitrary device synthesis are outside this version.

The checks cover selected pin capabilities, distinct pins and an estimated LED current limit. The estimate assumes a 1.8 V LED drop and nominal board voltage. Check actual component ratings, board variant and pinout independently. Passing these checks establishes neither compilation nor physical operation. Dagsmith does not upload firmware or operate a board through this workflow.

## Engineering validation

The studio evaluates the reference wiring with deterministic rules for pin roles, series resistance, LED polarity, shared ground and signal shorts. Each finding records its ID, status, severity, affected item, evidence, reference and recommended correction. Findings are included in saved snapshots and exported JSON.

Failed computed checks prevent saving. Warnings and unchecked items remain visible. Power budget, logic thresholds, compilation and physical verification require additional evidence. The rules apply to the button/LED reference only and do not validate arbitrary circuits.

## Sources

- [Espressif ESP32-DevKitC-1 board documentation](https://docs.espressif.com/projects/arduino-esp32/en/latest/boards/ESP32-DevKitC-1.html)
- [Arduino Nano datasheet](https://docs.arduino.cc/resources/datasheets/A000005-datasheet.pdf)
- [PlatformIO ESP32 Dev Module](https://docs.platformio.org/en/stable/boards/espressif32/esp32dev.html)
- [PlatformIO Arduino Nano ATmega328](https://docs.platformio.org/en/stable/boards/atmelavr/nanoatmega328.html)

## Evidence and storage

The project-linked `studio_designs` rows hold immutable snapshots and version numbers. Migration `0014` adds the table. Back up the real database before starting the application with the new migration. Automated checks used temporary databases.

The pack contains the recorded design and source files. PlatformIO compilation, electrical measurement and physical behavior remain unverified. The existing watering and Microfactory workflows remain separate reference implementations.

## DC simulation

Open a saved version and choose **Prepare DC simulation** to inspect the netlist, expected current and assumptions. **Run DC simulation** uses the existing ngspice workflow and records the result under the project. The saved result links back to the source design. Failed or refused runs remain in the project’s simulation history.

The LED is an ideal fixed voltage drop in the on state. The model omits the button, GPIO impedance, temperature and part tolerances. Agreement with the calculated current only checks this simplified model. It does not establish physical behavior.

The focused local ngspice test passed for the ESP32 reference. Automated API tests used temporary databases and a simulated unavailable-tool response.
