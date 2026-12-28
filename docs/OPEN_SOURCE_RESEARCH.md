# Open-source research

Checked 28 December 2026 from each project's GitHub page data and README. Nothing below was installed or run, except PlatformIO. Licence notes are a plain reading, not legal advice.

| Project | Licence | Latest activity | Verdict |
|---|---|---|---|
| [langgraph](https://github.com/langchain-ai/langgraph) | MIT | 1.3.6, Dec 2026 | **Not now.** Saved progress and pause-for-human are the right ideas, and we build them on our own database. Review in phase 2 |
| [OpenHands](https://github.com/OpenHands/OpenHands) | MIT | 1.60.0, Dec 2026 | **Learn from it.** A whole coding platform, overlapping with Dagsmith. Its Docker sandbox is the model for running generated code |
| [kicad-happy](https://github.com/aklofas/kicad-happy) | MIT | 3.0.3, Dec 2026 | **Reuse, best fit.** Pure Python design review, no required packages, works without KiCad. A strong base for the independent auditor in phase 5 |
| [kicad-mcp](https://github.com/blwfish/kicad-mcp) | MIT | 0.19.0, Dec 2026 | **Try in phase 5.** Drives KiCad for schematic, layout and routing. Needs KiCad; the author has only tested on a Mac |
| [electronics-agent-kit](https://github.com/o2scale/electronics-agent-kit) | MIT | Feb 2026, no release | **Read only.** Prompt files, early stage. Useful warning: models struggle to place schematic parts, so use templates |
| [freecad-mcp](https://github.com/contextform/freecad-mcp) | **None stated** | Aug 2025 | **Do not copy.** Without a licence there is no permission to reuse. Use FreeCAD's own command line |
| [FreeCAD](https://github.com/FreeCAD/FreeCAD) | LGPL-2.1 | 26.3, Dec 2026 | **Use as a program**, phase 7 |
| [ros2](https://github.com/ros2/ros2) | Per package | Aug 2026 release | **Later**, and only for a robot that needs it. The arm demonstration can start without it |
| [gz-sim](https://github.com/gazebosim/gz-sim) | Apache-2.0 | 10.0.0 | **Later.** Its README says the one-command start does not yet work on Windows |
| [platformio-core](https://github.com/platformio/platformio-core) | Apache-2.0 | 6.2.0, Sep 2026 | **Use.** Installed |
| [arduino-cli](https://github.com/arduino/arduino-cli) | GPL-3.0, or paid | 1.6.1, Dec 2026 | **Use as a separate program**, not bundled. PlatformIO covers builds first |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | MIT | Dec 2026 | **Likely choice for voice.** Item 12 of the request was cut off after "SYSTRAN"; this is its speech project and probably the one meant |

## Datasheet sources already read

These lines were found in the documents. They are notes for the phase 3 component catalogue, not yet used by any code.

| Part | Found | Source |
|---|---|---|
| ESP32-WROOM-32E | Supply 3.0 to 3.6 V; supply must deliver 0.5 A; input high maximum VDD + 0.3 V | [Espressif](https://www.espressif.com/sites/default/files/documentation/esp32-wroom-32e_esp32-wroom-32ue_datasheet_en.pdf) p. 28 |
| ESP32 | GPIO 34 to 39 are input only | [Espressif](https://www.espressif.com/sites/default/files/documentation/esp32_datasheet_en.pdf) p. 61 |
| SEN0193 soil sensor | 3.3 to 5.5 V, output 0 to 3.0 V, 5 mA | [DFRobot](https://wiki.dfrobot.com/Capacitive_Soil_Moisture_Sensor_SKU_SEN0193) |
| Adafruit 3910 pump | 5 to 6 V, 500 mA | [Adafruit](https://www.adafruit.com/product/3910) |
| AO3400A MOSFET | 30 V; under 48 mΩ at a 2.5 V gate, so 3.3 V logic can switch it | [AOS](https://www.aosmd.com/res/data_sheets/AO3400A.pdf) p. 1 |
| 1N5819 diode | 1 A average, 40 V | [ST](https://www.st.com/resource/en/datasheet/1n5819.pdf) p. 1 |
| HC-SR04 | 5 V, 15 mA | [SparkFun](https://cdn.sparkfun.com/datasheets/Sensors/Proximity/HCSR04.pdf) |

The AM2302 temperature sensor PDF gave no readable text, so nothing was recorded for it.
