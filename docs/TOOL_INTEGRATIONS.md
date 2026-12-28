# Tool integrations

Dagsmith drives Git, PlatformIO and Zig. It only detects the others.

| Tool | On this computer | Plan |
|---|---|---|
| Git | Ready 2.56.1 | In use |
| Node.js | Ready 26.15.0 | Frontend builds |
| Ollama | Ready 0.40.22 | In use |
| PlatformIO | Ready 6.2.0, ESP32 and AVR platforms installed | In use: compiles ESP32 firmware. The first build downloads libraries and takes minutes; `data/pio-cache` makes later ones faster. Usage reports to PlatformIO are off. It is never asked to upload |
| Zig C++ | Ready 0.17.1 | In use: compiles the firmware logic tests that run on this PC |
| Arduino CLI, KiCad, ngspice, Wokwi CLI, FreeCAD | Not installed | Phases 5 and 6 |
| ESP-IDF, ROS 2, Gazebo, OpenCV, Docker | Not installed | Later, when a project needs them |

## Adapter contract

Each adapter declares: id, name, input and output schema, safety class, timeout, supported systems, and an availability check. It builds the argument list itself and calls `safety.run_tool`. A model may choose a tool and fill its schema. It never supplies a command line.

A missing tool makes the task fail with install help. A test that used a mock is never reported as a live integration.
