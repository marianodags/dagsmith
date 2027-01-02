"""Lifecycle documentation for the current evaluator and proposed expansion."""

# These describe the records consumed by the existing evaluators.
GATE_RECORDS = {
    "INCEPTION": (["Product brief", "Requirements and acceptance criteria", "High-risk records"],
                  "Complete brief, requirements, criteria and high-risk ownership or decisions."),
    "PLANNING": (["Accepted architecture decisions", "Approved must requirements", "Current inception gate"],
                 "Check accepted decisions, must requirements and the current inception gate."),
    "DEVELOPMENT": (["Code proposals", "Linked requirements", "Applied change"],
                    "Require an applied linked change and no pending proposals."),
    "QA": (["Applied change", "Test run", "Requirement tests or inspections"],
           "Check the newest run and must-requirement evidence for the applied commit."),
    "BUILD_RELEASE": (["Current QA gate", "Local release record"],
                      "Check the current QA gate and a matching unchanged release package."),
}

# Proposed stages are a planning map. They do not create visits or enable gates.
EXPANSION = [
    ("INCEPTION", "INCEPTION"), ("RESEARCH", "INCEPTION"), ("REQUIREMENTS", "INCEPTION"),
    ("ARCHITECTURE", "PLANNING"), ("DESIGN", "PLANNING"), ("DEVELOPMENT", "DEVELOPMENT"),
    ("INTEGRATION", None), ("SIMULATION", None), ("QA", "QA"), ("VALIDATION", None),
    ("BUILD_RELEASE", "BUILD_RELEASE"), ("DEPLOYMENT", "DEPLOYMENT"), ("OPERATIONS", "OPERATIONS"),
    ("MAINTENANCE", "MAINTENANCE"), ("FEEDBACK", "FEEDBACK"),
]


def describe(stages: list[str], supported: set[str], workstream: str) -> list[dict]:
    out = []
    for i, stage in enumerate(stages):
        enabled = stage in supported and workstream == "software"
        records, validation = GATE_RECORDS[stage] if enabled else ([], "No gate evaluator is implemented for this workstream and stage.")
        out.append({"stage": stage, "support": "gate_supported" if enabled else "record_only",
                    "entry": "Start the first stage or reopen an existing visit." if i == 0 else f"Forward from a passed, current {stages[i - 1]} gate.",
                    "records": records, "validation": validation,
                    "approval": "Human gate approval and QA confirmation required." if enabled else "No passing gate is available.",
                    "exit": "Passing the current gate permits a forward transition." if enabled and i + 1 < len(stages)
                            else "No forward transition is available." if enabled else "A passing exit is unavailable."})
    return out
