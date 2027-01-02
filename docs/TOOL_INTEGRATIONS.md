# Tool integrations

Dagsmith drives Git, PlatformIO, Zig, KiCad, ngspice, CalculiX and, with your approval, esptool. This list was checked on 2026-12-29.

The table is a historical machine snapshot. Check the Tools page for current availability. Embedded Studio uses the existing ngspice integration for a simplified DC estimate. Its source handoff does not compile firmware. Saved PCB handoffs can include an OpenSCAD enclosure source and available KiCad exports. See [Embedded Studio](electronics/EMBEDDED_STUDIO.md) and [PCB workflow](electronics/PCB_WORKFLOW.md).

| Tool | On this computer | Use |
|---|---|---|
| Git | 2.56.1 | In use |
| Node.js | 26.15.0 | Frontend builds |
| Ollama | 0.40.22. Its server was not running at the check | In use when it runs |
| PlatformIO | 6.2.0, ESP32 and AVR platforms installed | In use: compiles ESP32 firmware. The first build downloads libraries and takes minutes; `data/pio-cache` makes later ones faster. Usage reports to PlatformIO are off. It is never asked to upload |
| Zig C++ | 0.17.1 | In use: compiles the firmware logic tests and the soil simulation that run on this PC |
| KiCad | 10.0.9 | In use: checks the electrical rules of the schematic Dagsmith writes in `electronics/kicad/`. There is no board layout |
| ngspice | 47, comes with KiCad as `ngspice.dll` | In use: the pump switch, and every circuit in the electronics lab. See [SPICE](electronics/SPICE_INTEGRATION.md) |
| FreeCAD | 26.3.0 | Self-test only. No agent uses it yet |
| CalculiX | 2.23, comes with FreeCAD as `ccx.exe` | In use: the Mechanical Engineer's bar fixed at one end, with two meshes beside the formula |
| Arduino CLI | 1.6.1, no board core installed | Self-test only |
| Docker | 29.8.2, installed for one user and not on PATH | Self-test only. KokoroTTS runs in your own container |
| KokoroTTS | Your own Docker container on port 7860 | Reads answers aloud with the voice `am_liam`. `DAGSMITH_KOKORO_PORT` and `DAGSMITH_KOKORO_VOICE` change that |
| faster-whisper | Not installed | Speech to text |
| ESP-IDF, ROS 2, Gazebo, OpenCV, Wokwi CLI | Not installed | Later, when a project needs them |

A tool counts as ready only when it started and its version could be read.

## Self-tests

`POST /api/tools/{id}/check` runs one small, fixed job with a known answer. `GET /api/tool-checks` shows the newest result of each tool. Results are kept in the table `tool_checks`, and each run leaves a line in the safety log. The tests use a temporary folder, no project and no board, and they download nothing.

| Tool | Test |
|---|---|
| Git | Saves a file in a temporary repository and reads it back |
| Node.js | Adds the numbers 1 to 100 |
| Zig | Compiles and runs a tiny program |
| PlatformIO | Reads its version and looks in its folder for the ESP32 platform. It does not build |
| KiCad | Must accept a correct schematic and flag one with two supplies on the same wire |
| ngspice | A charging capacitor against the formula, within 0.5% |
| CalculiX | A steel cantilever against F L³ / (3 E I), within 2%. A coarse mesh is run too: it bends about 72% too little |
| FreeCAD | Makes a box, saves it as STEP and reads its volume back |
| Docker | Asks the server for its version. No container, no download |
| Arduino CLI | Lists board cores with its internet access blocked, because its first start downloads tools without asking |
| Ollama | Asks the running server for its version and models |

The other 16 electronics tools and their real state are in the [tool registry](electronics/EDA_TOOL_REGISTRY.md).

ESP-IDF, ROS 2, Gazebo, OpenCV and Wokwi CLI have no self-test. A passed test shows that the tool works here. It says nothing about your design.

## How a tool is started

Each adapter is ordinary Python code. It finds the program, builds the argument list itself and calls `safety.run_tool` with a safety class and a time limit. There are no declared input and output schemas. A model never supplies a command line.

ngspice from KiCad is a library, not a program. `ngspice_run.py` loads it in a process of its own and prints what ngspice says. An installed `ngspice_con` program is used first.

## When a tool is missing

- **KiCad or ngspice:** the task goes on. The files are written, and the report says that nobody checked or simulated them. If only the firmware logic ran, the report's state is `logic_simulated`, not `simulated`.
- **PlatformIO or Zig:** the task that needs it fails and says what is missing.

A test that used a stand-in is never reported as a live integration.

## What the circuit simulation proves

It uses generic models for the transistor and the diode, and a pump whose shaft is held. It shows whether the idea of the circuit holds: with the diode the peak at switch-off is about 5.5 V, without it about 496 V. It does not prove your exact parts.
