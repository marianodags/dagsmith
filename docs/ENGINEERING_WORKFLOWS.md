# Engineering workflows

**Built:** intake, concepts, planning, calculations, documents, and for small ESP32 watering projects: research, circuit, your approval, firmware, simulation, logic tests and audit. The status follows planning, approval and rejection; you set the others by hand.

Idea → brief → plan → concepts and parts → circuit → **you approve** → firmware → simulation and tests → audit → documents. Loading it on a board needs **a second approval**, in the Safety Center. After a no, change the description and plan again.

| Phase | Output | Status shown |
|---|---|---|
| 1 Intake | InventionBrief, first requirements | IDEA |
| 2 Research | ResearchReport, DatasheetReference | RESEARCHING |
| 3 Feasibility | Options, cost, risks | FEASIBILITY_REVIEW |
| 4 Architecture | SystemArchitecture, interfaces | PLANNING |
| 5 Detailed design | Circuit, mechanical, firmware, BOM | DESIGNING |
| 6 Digital prototype | Real builds and simulations | IMPLEMENTING, SIMULATING, TESTING |
| 7 Iteration | Diagnosis and new versions | REVISING |
| 8 Review | Independent audit, traceability | TESTING |
| 9 Physical preparation | Assembly, wiring, safety checks | AWAITING_APPROVAL |
| 10 Closeout | Final documents and package | COMPLETED |

Rules: phase 5 needs human approval of the circuit before firmware starts. There is no automatic iteration loop: a failed task stays failed with its reason until you retry it or plan again. Tasks that need it become `blocked`. Without PlatformIO or Zig the task that needs them fails. Without KiCad or ngspice the simulation task still finishes, and its report says what was not checked or not simulated.

## Demonstrations

1. **Smart irrigation** (first prompt): ESP32, soil sensor, OLED, pump. Small, one discipline. Best first end-to-end test.
2. **Gesture-controlled robotic arm** (second prompt): adds mechanical, vision and robotics. The main demonstration.
