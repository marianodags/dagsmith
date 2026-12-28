# Tool integrations

Dagsmith drives Git, PlatformIO, Zig and, with your approval, esptool. It writes files for KiCad and ngspice and uses them when they are installed.

| Tool | On this computer | Plan |
|---|---|---|
| Git | Ready 2.56.1 | In use |
| Node.js | Ready 26.15.0 | Frontend builds |
| Ollama | Ready 0.40.22 | In use |
| PlatformIO | Ready 6.2.0, ESP32 and AVR platforms installed | In use: compiles ESP32 firmware. The first build downloads libraries and takes minutes; `data/pio-cache` makes later ones faster. Usage reports to PlatformIO are off. It is never asked to upload |
| Zig C++ | Ready 0.17.1 | In use: compiles the firmware logic tests that run on this PC |
| KiCad, ngspice | Not installed | Dagsmith writes `electronics/kicad/` and `simulation/pump_switch.cir`. Once installed it checks and runs them |
| KokoroTTS | Ready, your own Docker container on port 7860 | Reads answers aloud with the voice `am_liam`. `DAGSMITH_KOKORO_PORT` and `DAGSMITH_KOKORO_VOICE` change that |
| faster-whisper | Not installed | Speech to text |
| Arduino CLI, Wokwi CLI, FreeCAD | Not installed | Later |
| ESP-IDF, ROS 2, Gazebo, OpenCV, Docker | Not installed | Later, when a project needs them |

## Adapter contract

Each adapter declares: id, name, input and output schema, safety class, timeout, supported systems, and an availability check. It builds the argument list itself and calls `safety.run_tool`. A model may choose a tool and fill its schema. It never supplies a command line.

A missing tool makes the task fail with install help. A test that used a mock is never reported as a live integration.
