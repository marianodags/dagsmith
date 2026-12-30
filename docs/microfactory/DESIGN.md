# Microfactory: requirements and architecture

Written by `backend/dagsmith/microfactory.py`. Change it there.

A desktop machine for light, harmless objects. A person puts one on a belt, a camera names its colour, and a chute turns to the right bin. What it does not know goes to a bin of its own. Low voltage only. Nothing was built or measured.

## Requirements

| Number | It must | Good when | Shown by |
|---|---|---|---|
| R1 | Notice an object at the entry and take one at a time | Every object put in is counted once, also when the sensor gives a false pulse. A second one that comes too early is noticed and never recorded as another one | normal, F13, F18 |
| R2 | Name red, green and blue objects from the picture | Each reaches the bin of its colour | normal |
| R3 | Never guess | Other colours, and pictures that are too dark, go to the unknown bin | F02, F03 |
| R4 | Check where the object fell | A wrong bin stops the machine and is reported | F07 |
| R5 | Record every object | Number, time, wanted bin and real bin are stored | normal |
| R6 | Notice a broken or unplugged sensor | Reported, and the belt stands still 0.4 s after the report | F04, F05 |
| R7 | Notice a belt that does not move, and an object that does not arrive | The same | F06, F12 |
| R8 | Stop when the host, its answers or the camera are missing | The same | F01, F08, F09 |
| R9 | Cope with a late answer | It asks again, and the old answer changes nothing | F14 |
| R10 | Refuse unknown, damaged and old commands | Each is refused, and the machine goes on | F10 |
| R11 | Stop when the supply voltage is wrong | Reported under 10.8 V and over 13.2 V | F11 |
| R12 | An emergency stop that needs no program | The belt stops while the controller hangs | F15, F17 |
| R13 | Never start again without a person | It stays off until the reset button, and refuses a reset while it can see the cause | F04, F05, F08, F11, F15, F16 |
| R14 | Isolated low voltage only | 12 V DC from a bought, certified supply. No mains work | Not shown yet |
| R15 | Sort at least 8 objects a minute | Measured in the twin over a full load | normal |

## Architecture

```
person -> entry beam -> belt -> camera -> belt -> chute -> four bins with beams
                |        ^        |                 ^          |
                v        |        v                 |          v
             controller (ESP32) <==USB frames==> host (Dagsmith, vision, records)
emergency stop: cuts motor and servo power itself, the controller only reads it
```

| Part | Made of | What it gives or takes |
|---|---|---|
| Entry | Light beam across the belt, a ready lamp | Analog value, 0 to 4095. Clear near 2800, blocked near 1000. Under 300 or over 3700 means a fault |
| Belt | 12 V gear motor with encoder, motor driver, two rollers | On or off, and 2 counted steps for each millimetre. The encoder gives more, so the firmware divides |
| Camera and vision | Camera over the belt, program on the PC | Asked with CLASSIFICATION_REQUEST, answers with CLASSIFICATION_RESULT: start, request, colour, how sure in percent |
| Chute | One servo turns a chute to four bins | 30, 70, 110 or 150 degrees. It gives no feedback, so the bin sensors check it |
| Bins | Four bins, each with a light beam | The same analog value as the entry |
| Controller | ESP32, state machine, watchdog | Decides alone when a motor moves |
| Host | Dagsmith on the PC | Numbered text frames with a checksum over the USB cable |
| Power and stop | 12 V supply, fuse, emergency stop button with two contacts | The button cuts motor and servo power itself. The controller only reads it |

States: IDLE, OBJECT_DETECTED, INSPECTING, CLASSIFYING, SORTING, TRANSPORTING, VERIFYING, COMPLETED, EMPTYING, FAULT, EMERGENCY_STOP.

## Frames

`~version|type|number|length|fields*checksum`, one line of plain text, CRC-16. There is no word that moves a motor or servo.

| Way | Word | Fields | Rule |
|---|---|---|---|
| Host to controller | STATUS | 1 works, 0 does not | Every 250 ms. After 1 s without a 1 the machine stops |
| Host to controller | CLASSIFICATION_RESULT | start, request, colour, percent | Counts once, and only for the open request of this start. Under 70 percent means unknown |
| Host to controller | RESET_REQUEST |  | Always refused. Only a person at the machine can reset it |
| Controller to host | READY | start, firmware version | After each start, until ACK |
| Controller to host | CLASSIFICATION_REQUEST | start, request, object | Again after 0.8 s, three times at most |
| Controller to host | STATUS | state, object, wanted bin, real bin | Every 250 ms. With COMPLETED it is the record, repeated until ACK |
| Controller to host | FAULT | code, detail | Repeated every 0.5 s until ACK |
| Both ways | ACK | frame number | Ends the repeating |
| Both ways | NACK | frame number, reason | A refused frame, such as DAMAGED, OLD or STALE |

## Faults

| Code | Meaning | What a person does |
|---|---|---|
| E_SENSOR | A sensor gives a value that no working sensor gives | Check the plug and wire of the named sensor |
| E_ENTRY_STUCK | The entry beam stays blocked although the belt moved | Clean the entry sensor and check that nothing sits in its beam |
| E_STALL | The motor is switched on but the belt does not move | Switch off, then free the belt and check the motor, its driver and the encoder |
| E_JAM | The object did not reach a bin in time | Switch off, then take the object out and check the chute |
| E_SORT | An object fell into a bin where none was expected | Look for a second object that was put in too early. Then check the servo, its plug and its horn |
| E_LOST | The camera sees no object where one should lie | Look for the object on the belt and check the camera's view |
| E_CAMERA | The host reports that the camera gives no picture | Check the camera's cable and restart the vision service |
| E_VISION_TIMEOUT | No answer from the vision service after three requests | Check the host program and the cable |
| E_LINK | The host is silent | Check the USB cable and that the host program runs |
| E_POWER | The supply voltage is outside its limits | Measure the supply and look for a short circuit |
| E_WATCHDOG | The controller hung and was restarted | Read the log before that moment and report the software fault |

## Decisions

| Chosen | Instead of | Why |
|---|---|---|
| One servo with a chute at the end of the belt | Four pushers along the belt need four actuators and more sensors | The fewest moving parts that reach four bins |
| The belt stops under the camera | A picture of a moving object | Simple light, no blur. It costs speed, which version 2 can win back |
| Colour rules, no trained model | A small neural network | Every answer can be explained, and there is no data set yet |
| The host can only name a colour | Commands for motor and servo | Whoever takes over the PC still cannot drive the machine |
| Sensors that give a range, not only on and off | Switch sensors | A cut wire looks different from a clear beam |
| USB cable | Wi-Fi | Nobody else is on the cable, so no login is needed yet |

## Numbers from makers and shops

Read on 2026-12-30. These are candidates, not a parts list.

| What | Value | Source | Page | Meaning here |
|---|---|---|---|---|
| Motor driver TI DRV8871, supply | 6.5 to 45 V | https://www.ti.com/lit/ds/symlink/drv8871.pdf | page 1 | Fits 12 V |
| Motor driver TI DRV8871, peak current | 3.6 A | https://www.ti.com/lit/ds/symlink/drv8871.pdf | page 1 | Its limit is set to about 0.8 A, just under what the motor draws when it is blocked |
| Motor driver TI DRV8871, protection | Undervoltage, overcurrent, overtemperature | https://www.ti.com/lit/ds/symlink/drv8871.pdf | page 1 | Helps, but does not replace the fuse |
| Gear motor Pololu 4885 at 12 V | 120 turns a minute, 0.06 A without load, 0.90 A and 0.47 Nm blocked | https://www.pololu.com/product/4885 |  | Chosen in phase 3 instead of a far stronger one. With a tolerance of 20 % the slowest still reaches the belt speed |
| Light beam pair TT Electronics OPB100, lamp current | 100 mA at most | https://www.ttelectronics.com/TTElectronics/media/ProductFiles/Datasheet/OPB100.pdf | page 2 | It runs at about 35 mA with a 100 ohm resistor |
| Servo FEETECH FS5106B | 4 to 8.4 V, 1.8 A blocked at 4.8 V and 2.2 A at 6 V | https://www.pololu.com/file/0J1432/FS5106B-specs.pdf | page 3 | Chosen in phase 3, because its maker gives the blocked current. The twin turns at 250 degrees a second |

## First calculations

| What | Formula | Inputs | Value | Note |
|---|---|---|---|---|
| Roller speed | belt speed / (pi x roller) | 120 mm/s design, 30 mm roller | 76.4 turns a minute | The motor gives 120, and 96 at its worst tolerance |
| Belt pull | mass x 9.81 x friction | 0.35 kg of belt and objects assumed, friction 0.5 assumed | 1.72 N |  |
| Torque with reserve | 3 x pull x roller / 2 | Reserve 3 assumed | 0.0773 Nm | The motor gives 0.47 Nm when blocked, 6 times as much |
| Power at the belt | 3 x pull x speed | The same | 0.618 W | Without losses in gear and driver |
| Way to stop | speed² / (2 x braking) | 400 mm/s² design | 18.0 mm | Under the 24 mm size of an object |

## Not covered

- No part was built, wired or measured. Every number from the twin is simulated
- The twin's camera draws clean pictures with some noise. Real light, shadows and dirt are harder
- The motor in the twin follows a simple ramp. It has no current, heat or load
- An object put in while the ready lamp is off is noticed, and the machine stops when it falls. Right behind the first one it can still land in a wrong bin. Two objects that touch look like one
- After a reset the controller trusts that a person cleared the belt. It cannot see an object between the beams
- The PC program was tested with drawn pictures only. Two objects in one picture are noticed, but sizes and damage are not judged
- The Machine page runs the rules in Python. They use shorter frames, and after power-up they start without a press. The ESP32 program waits for a person. Its compiled logic passed the same fault scenarios on this PC, never on a board
- No standard was checked. A person who knows machine safety must review the design before anything is built
